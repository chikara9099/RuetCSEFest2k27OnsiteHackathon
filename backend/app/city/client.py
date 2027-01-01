"""Every call to one run of the city, with the three kinds of failure that matter when money is involved."""

import asyncio
from datetime import datetime
from time import monotonic
from typing import Any
from uuid import UUID

import httpx
from pydantic import BaseModel

from app.city.limiter import Limiter
from app.contracts.brain import CloseCase
from app.contracts.city import (
    Account,
    AccountTransfer,
    Bank,
    CityEvent,
    CityFreeze,
    LimitedAccount,
    Transfer,
    city_event,
)
from app.contracts.engine import CityRequest

TRIES = 4
MONEY = {"REQUEST_FREEZE", "CONFIRM_FREEZE", "RELEASE_FREEZE", "ESCALATE", "LIST_REQUESTS"}


class DidNotHappen(Exception):
    """The bank is down, or we never reached the city. It is safe to send again."""


class MayHaveHappened(Exception):
    """No answer came. Look before sending again."""


class Refused(Exception):
    """The city understood the request and said no. The same request would be refused again."""

    def __init__(self, code: str, body: dict[str, Any]) -> None:
        super().__init__(code)
        self.code = code
        self.body = body


class Started(BaseModel):
    action_id: str
    ready_at: datetime


def _body(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


class CityClient:
    """Also the `CityReader` of the Brain. Accounts change all the time, so they are remembered only briefly."""

    def __init__(self, http: httpx.AsyncClient, run_id: str, remember_for: float = 2) -> None:
        self._http = http
        self._run = f"/v1/runs/{run_id}"
        self._limiter = Limiter()
        self._remember_for = remember_for
        self._transfers: dict[str, Transfer] = {}
        self._recent: dict[str, tuple[float, Any]] = {}

    # --- sending ---

    async def _call(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        *,
        urgent: bool = False,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        for attempt in range(TRIES):
            await self._limiter.wait_for_turn(urgent=urgent)
            try:
                response = await self._http.request(method, self._run + path, json=json, headers=headers)
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as problem:
                raise DidNotHappen(type(problem).__name__) from problem
            except httpx.TransportError as problem:
                raise MayHaveHappened(type(problem).__name__) from problem
            if response.status_code == 429:
                await asyncio.sleep(0.3 * 2**attempt)
                continue
            if response.status_code == 503:
                raise DidNotHappen(_body(response).get("error", "503"))
            if response.status_code >= 500:
                raise MayHaveHappened(_body(response).get("error", str(response.status_code)))
            if response.status_code >= 400:
                raise Refused(_body(response).get("error", str(response.status_code)), _body(response))
            return response
        raise DidNotHappen("SLOW_DOWN")

    async def _get(self, path: str) -> httpx.Response:
        """Reading changes nothing, so any failure can simply be tried again."""
        for attempt in range(TRIES - 1):
            try:
                return await self._call("GET", path)
            except (DidNotHappen, MayHaveHappened):
                await asyncio.sleep(0.2 * 2**attempt)
        return await self._call("GET", path)

    async def connect(self, bank: Bank, token: str) -> None:
        await self._call("POST", f"/banks/{bank}/connect", {"token": token}, urgent=True)

    async def reply(self, message_id: str, text: str) -> None:
        await self._call("POST", f"/messages/{message_id}/reply", {"message": text})

    async def open_case(self, message_ids: list[str]) -> str:
        try:
            response = await self._call("POST", "/cases", {"message_ids": message_ids}, urgent=True)
        except Refused as refusal:
            # We opened it before, but lost the answer or were restarted.
            if refusal.code == "MESSAGE_IN_CASE" and (case_id := refusal.body.get("case_id")):
                return case_id
            raise
        return response.json()["case_id"]

    async def add_message(self, case_id: str, message_id: str) -> None:
        try:
            await self._call("POST", f"/cases/{case_id}/messages", {"message_id": message_id}, urgent=True)
        except Refused as refusal:
            if refusal.code != "MESSAGE_IN_CASE" or refusal.body.get("case_id") != case_id:
                raise

    async def act(self, case_id: str, request: CityRequest, key: UUID) -> Started:
        response = await self._call(
            "POST",
            f"/cases/{case_id}/actions",
            request.model_dump(mode="json", exclude_none=True),
            urgent=request.type in MONEY,
            headers={"Idempotency-Key": str(key)},
        )
        return Started.model_validate_json(response.content)

    async def close(self, case_id: str, closing: CloseCase) -> None:
        try:
            await self._call("POST", f"/cases/{case_id}/close", closing.model_dump(mode="json", exclude={"kind"}))
        except Refused as refusal:
            if refusal.code != "CASE_CLOSED":
                raise

    # --- reading ---

    async def now(self) -> datetime:
        return datetime.fromisoformat((await self._get("")).json()["at"])

    async def inbox(self, after: int) -> list[CityEvent]:
        return [city_event.validate_python(e) for e in (await self._get(f"/inbox?after={after}")).json()["events"]]

    async def freeze(self, freeze_id: str) -> CityFreeze:
        record = (await self._get(f"/freezes/{freeze_id}")).json()
        return CityFreeze.model_validate(record | {"basis": record.get("basis") or ""})

    async def transfer(self, ref: str) -> Transfer | None:
        if ref not in self._transfers:
            try:
                response = await self._get(f"/transfers/{ref}")
            except Refused as refusal:
                if refusal.code == "TRANSFER_NOT_FOUND":  # perhaps it has not happened yet
                    return None
                raise
            self._transfers[ref] = Transfer.model_validate_json(response.content)
        return self._transfers[ref]

    async def account(self, account_id: str) -> Account | LimitedAccount:
        record = await self._recently(f"/accounts/{account_id}")
        for freeze in [*record.get("freezes", []), *record.get("own_freezes", [])]:
            freeze["basis"] = freeze.get("basis") or ""
        return (Account if record["view"] == "FULL" else LimitedAccount).model_validate(record)

    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]:
        record = await self._recently(f"/accounts/{account_id}/transfers")
        lines = [AccountTransfer.model_validate(line) for line in record["transfers"]]
        return [line for line in lines if since is None or line.at >= since]

    async def file(self, file_id: str) -> bytes:
        return (await self._get(f"/files/{file_id}")).content

    async def _recently(self, path: str) -> dict[str, Any]:
        at, record = self._recent.get(path, (0.0, None))
        if record is None or monotonic() - at > self._remember_for:
            record = (await self._get(path)).json()
            self._recent[path] = (monotonic(), record)
        return record

    def forget(self, account_id: str) -> None:
        """Money just moved there."""
        self._recent.pop(f"/accounts/{account_id}", None)
        self._recent.pop(f"/accounts/{account_id}/transfers", None)
