"""Shows our trail for every message of a run that was played on the Test Runner. It only reads.

uv run python -m tools.show_trace R-1 [--amount 60000] [--count 2]
"""

import argparse
import asyncio
from datetime import datetime

import httpx

from app.brain.reported import Claim, pick_reported
from app.brain.trace import trace
from app.config import get_settings
from app.contracts.city import Account, AccountTransfer, LimitedAccount, Transfer


class RunReader:
    """A plain reader for development. The worker uses the Engine's client instead."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.calls = 0

    async def get(self, path: str) -> httpx.Response:
        while True:
            self.calls += 1
            response = await self.client.get(path)
            if response.status_code != 429:
                return response
            await asyncio.sleep(0.3)

    async def transfer(self, ref: str) -> Transfer | None:
        response = await self.get(f"transfers/{ref}")
        return None if response.status_code == 404 else Transfer.model_validate(response.raise_for_status().json())

    async def account(self, account_id: str) -> Account | LimitedAccount:
        record = (await self.get(f"accounts/{account_id}")).raise_for_status().json()
        return (Account if record["view"] == "FULL" else LimitedAccount).model_validate(record)

    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]:
        record = (await self.get(f"accounts/{account_id}/transfers")).raise_for_status().json()
        return [AccountTransfer.model_validate(line) for line in record["transfers"]]

    async def file(self, file_id: str) -> bytes:
        return (await self.get(f"files/{file_id}")).raise_for_status().content


async def show(run: str, claim: Claim, city_url: str, key: str) -> None:
    headers = {"Authorization": f"Bearer {key}"}
    async with httpx.AsyncClient(base_url=f"{city_url}/v1/runs/{run}/", headers=headers, timeout=10) as client:
        city = RunReader(client)
        events = (await city.get("inbox?after=0")).raise_for_status().json()["events"]
        for message in (e for e in events if e["kind"] == "MESSAGE"):
            at = datetime.fromisoformat(message["at"])
            print(f"\n[{at:%H:%M}] {message['text'][:110]}")
            quoted = await city.transfer(message["transfer_ref"]) if message["transfer_ref"] else None
            accounts = [quoted.from_account] if quoted else message["customer"]["accounts"]
            history = [line for a in accounts for line in await city.transfers(a)]
            picked = pick_reported(history, at, message["transfer_ref"], claim)
            reported = [t for ref in picked.refs if (t := await city.transfer(ref))]
            if not reported:
                print(f"  no start: {len(picked.also_possible)} unusual payments")
                continue
            trail = await trace(reported, city)
            for e in trail.money_map.edges:
                print(f"  {e.at:%H:%M} {e.from_account} -> {e.to_account}  {e.stolen_amount:,} of {e.amount:,}")
            for n in trail.money_map.nodes:
                print(f"    {n.account_id:8} {n.state:9} {n.stolen_amount:>8,}")
            print(f"    not counted: {len(picked.also_possible)}, unexplained: {picked.unexplained:,}")
        print(f"\n{city.calls} lookups")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run")
    parser.add_argument("--amount", type=int)
    parser.add_argument("--count", type=int)
    parser.add_argument("--city-url", default=get_settings().city_url.replace("host.docker.internal", "127.0.0.1"))
    args = parser.parse_args()
    key = get_settings().city_key.get_secret_value()
    asyncio.run(show(args.run, Claim(args.amount, args.count), args.city_url, key))
