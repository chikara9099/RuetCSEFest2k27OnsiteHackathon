"""Plays problems on a local Test Runner with the real Brain, to test the Brain before and without the Engine.

uv run python -m tools.play http://127.0.0.1:12027 D5 test-4 --speed 2

The small driver below knows just enough of the bank rules to carry out goals. The real rules live in the rule book.
"""

import argparse
import asyncio
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx

from app.brain.assess import assess_with
from app.brain.llm import Gateway
from app.brain.llm.openai_caller import openai_caller
from app.brain.llm.store import MemoryStore
from app.config import get_settings
from app.contracts.brain import (
    AskCaller,
    Assessment,
    CallerAnswer,
    CaseMessage,
    CaseView,
    CloseCase,
    HeldMoney,
    HoldMoney,
    LiftFreeze,
    MoneyState,
    OtherCase,
    Reply,
    WatchAccount,
)
from app.contracts.city import CASH, Attachment
from tools.show_trace import RunReader

BASIS = {"BCB": "BC-M04", "DOEL": "DW-C11", "NEON": "NB-M03", "OHB": "OH-M05", "SKY": "SK-M01"}
RENEW_AFTER = timedelta(minutes=9)


@dataclass
class Local:
    """What the driver remembers about one case."""

    messages: list[CaseMessage]
    id: UUID = field(default_factory=uuid4)
    city_id: str | None = None
    is_open: bool = True
    answers: list[CallerAnswer] = field(default_factory=list)
    freezes: dict[str, dict[str, Any]] = field(default_factory=dict)
    pending: dict[str, dict[str, Any]] = field(default_factory=dict)  # action id -> what we asked for
    done: set[str] = field(default_factory=set)
    approvals: dict[str, str] = field(default_factory=dict)
    refused: dict[str, int] = field(default_factory=dict)
    last: Assessment = field(default_factory=Assessment)


class Driver:
    def __init__(self, client: httpx.AsyncClient, run: str, problem: str, llm: Gateway) -> None:
        self.http, self.run, self.problem, self.llm = client, run, problem, llm
        self.reader = RunReader(client)
        self.cases: list[Local] = []
        self.basis = dict(BASIS)
        self.changed: set[str] = set()
        self.seen = 0
        self.log: list[str] = []
        self.now = self.ends = datetime.fromisoformat("2027-01-01T00:00:00+06:00")

    def say(self, text: str) -> None:
        self.log.append(f"  [{self.now:%H:%M}] {text}")

    async def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        response = await self.http.post(path, json=body)
        for _ in range(20):
            if response.status_code != 429:
                break
            await asyncio.sleep(0.3)
            response = await self.http.post(path, json=body)
        if response.is_error:
            self.say(f"!! {path} {response.status_code} {response.text[:160]}")
        return response.json()

    async def play(self) -> str:
        while True:
            state = (await self.reader.get(str(self.http.base_url).rstrip("/"))).raise_for_status().json()
            if state["status"] == "ENDED":
                break
            if at := state.get("at"):
                self.now = datetime.fromisoformat(at)
            for event in (await self.reader.get(f"inbox?after={self.seen}")).raise_for_status().json()["events"]:
                self.seen = max(self.seen, event["n"])
                await self.take(event)
            await asyncio.gather(*(self.step(case) for case in self.cases if case.is_open))
            if self.cases and not any(c.is_open for c in self.cases) and self.problem.startswith("D"):
                await self.post("stop", {})
                break
            await asyncio.sleep(0.4)
        return "\n".join([f"\n=== {self.problem} ({self.run})", *self.log, *self.summary()])

    async def take(self, event: dict[str, Any]) -> None:
        kind = event["kind"]
        if kind == "BANK_JOINED":
            await self.post(f"banks/{event['bank']}/connect", {"token": event["token"]})
        elif kind == "RUN_STARTED":
            self.ends = datetime.fromisoformat(event["ends_at"])
        elif kind == "MESSAGE":
            self.cases.append(Local([CaseMessage.model_validate(event)]))
            self.say(f"MESSAGE {event['customer']['accounts']} {event['text'][:90]}")
        elif kind == "CALLER_UPDATE":
            case = next(c for c in self.cases if any(m.id == event["message_id"] for m in c.messages))
            case.answers.append(CallerAnswer.model_validate({**event, "status": "AVAILABLE"}))
            self.say(f"later answer {event['info']}")
        elif kind == "RULE_CHANGE":
            self.basis[event["bank"]] = event["document"]["id"]
            self.changed.add(event["bank"])
            self.say(f"RULE CHANGE at {event['bank']}: {event['document']['id']}")

    # --- one step of one case ---------------------------------------------------

    async def view(self, case: Local) -> CaseView:
        for freeze_id, freeze in case.freezes.items():
            freeze |= (await self.reader.get(f"freezes/{freeze_id}")).raise_for_status().json()
        return CaseView(
            id=case.id,
            now=self.now,
            run_ends_at=self.ends,
            messages=case.messages,
            answers=case.answers,
            freezes=[HeldMoney.model_validate(f) for f in case.freezes.values()],
            other_cases=[self.other(c) for c in self.cases if c is not case],
        )

    def other(self, case: Local) -> OtherCase:
        nodes, edges = case.last.money_map.nodes, case.last.money_map.edges
        victims = [n.account_id for n in nodes if n.state == MoneyState.VICTIM]
        return OtherCase(
            id=case.id,
            is_open=case.is_open,
            victim_accounts=victims,
            transfer_refs=[e.ref for e in edges if e.from_account in victims],
            accounts_on_path=[n.account_id for n in nodes if n.account_id not in (*victims, CASH)],
            started_at=min(m.at for m in case.messages),
        )

    async def step(self, case: Local) -> None:
        for action_id, asked in list(case.pending.items()):
            result = (await self.reader.get(f"actions/{action_id}")).raise_for_status().json()["result"]
            if result is not None:
                del case.pending[action_id]
                self.finish(case, asked, result)
        try:
            case.last = answer = await assess_with(self.llm, await self.view(case), self.reader)
        except Exception:
            self.say("!! the Brain failed: " + traceback.format_exc()[-700:])
            case.is_open = False
            return
        if answer.join_case:
            target = next(c for c in self.cases if c.id == answer.join_case)
            target.messages += case.messages
            if target.city_id:
                for message in case.messages:
                    await self.post(f"cases/{target.city_id}/messages", {"message_id": message.id})
            case.is_open = False
            self.say(f"joined the case of {target.messages[0].customer.accounts}")
            return
        for goal in answer.goals:
            await self.pursue(case, goal)

    def finish(self, case: Local, asked: dict[str, Any], result: dict[str, Any]) -> None:
        kind, account = asked["type"], asked.get("account_id", "")
        if kind == "ASK_CALLER":
            case.answers = [a for a in case.answers if not (a.info == asked["info"] and a.status == "ASKED")]
            case.answers.append(CallerAnswer.model_validate({"info": asked["info"], **result}))
            self.say(f"{asked['info']}: {result['status']} {result.get('text', '')[:110]}")
        elif kind == "ESCALATE" and result["status"] == "APPROVED":
            case.approvals[account] = result["evidence_id"]
        elif kind != "WATCH_ACCOUNT":
            self.say(f"{kind} {account or asked.get('freeze_id')} {asked.get('amount', '')} -> {result}")
            if result["status"] != "ACCEPTED":
                case.refused[account] = case.refused.get(account, 0) + 1
            elif kind == "RELEASE_FREEZE":
                case.freezes.setdefault(asked["freeze_id"], asked["freeze"])
            elif kind == "REQUEST_FREEZE":
                new = {"bank": asked["bank"], "amount": asked["amount"], "account_id": account, "since": self.now}
                case.freezes[result["freeze_id"]] = {**new, **case.freezes.get(result["freeze_id"], {})}
                case.freezes[result["freeze_id"]]["asked_at"] = self.now

    async def act(self, case: Local, body: dict[str, Any], **remember: Any) -> None:
        sent = await self.post(f"cases/{await self.open_in_the_city(case)}/actions", body)
        if "action_id" in sent:
            case.pending[sent["action_id"]] = body | remember

    async def pursue(self, case: Local, goal: Any) -> None:
        if isinstance(goal, AskCaller):
            if not any(a.info == goal.info for a in case.answers):
                case.answers.append(CallerAnswer(info=goal.info, status="ASKED"))
                body = {"type": "ASK_CALLER", "info": goal.info.value, "message_id": goal.message_id}
                await self.act(case, {k: v for k, v in body.items() if v})
        elif isinstance(goal, WatchAccount):
            if f"watch {goal.account_id}" not in case.done:
                case.done.add(f"watch {goal.account_id}")
                await self.act(case, {"type": "WATCH_ACCOUNT", "account_id": goal.account_id, "minutes": goal.minutes})
        elif isinstance(goal, Reply):
            await self.post(f"messages/{goal.message_id}/reply", {"message": goal.text})
            self.say(f"REPLY {goal.text[:120]}")
            case.is_open = False
        elif isinstance(goal, LiftFreeze):
            if goal.freeze_id not in case.done:
                case.done.add(goal.freeze_id)
                evidence = [goal.account_id, *goal.trace, *self.statements(case)]
                body = {"type": "RELEASE_FREEZE", "freeze_id": goal.freeze_id, "reason": goal.reason}
                freeze = (await self.reader.get(f"freezes/{goal.freeze_id}")).raise_for_status().json()
                await self.act(case, {**body, "evidence": evidence}, freeze={**freeze, "bank": goal.bank.value})
        elif isinstance(goal, HoldMoney):
            await self.hold(case, goal)
        elif isinstance(goal, CloseCase) and all(p["type"] == "WATCH_ACCOUNT" for p in case.pending.values()):
            await self.close(case, goal)

    async def open_in_the_city(self, case: Local) -> str:
        if case.city_id is None:
            case.city_id = (await self.post("cases", {"message_ids": [m.id for m in case.messages]}))["case_id"]
        return str(case.city_id)

    async def close(self, case: Local, goal: CloseCase) -> None:
        await self.post(
            f"cases/{await self.open_in_the_city(case)}/close", goal.model_dump(mode="json", exclude={"kind"})
        )
        self.say(f"CLOSED {goal.outcome.value}: {goal.message_to_caller} || {goal.report_to_bank[:420]}")
        case.is_open = False

    def statements(self, case: Local) -> list[str]:
        files = [f for a in case.answers for f in a.attachments]
        return [*(a.evidence_id for a in case.answers if a.evidence_id), *(f.id for f in files)]

    def police(self, case: Local) -> list[Attachment]:
        return [f for a in case.answers if a.info == "POLICE_REPORT" for f in a.attachments]

    async def hold(self, case: Local, goal: HoldMoney) -> None:
        account, bank = goal.account_id, goal.bank.value
        if any(p.get("account_id") == account and p["type"] != "WATCH_ACCOUNT" for p in case.pending.values()):
            return
        if any(p.get("freeze_id") in case.freezes for p in case.pending.values()) or case.refused.get(account, 0) > 2:
            return
        standing = {
            i: f
            for i, f in case.freezes.items()
            if f["account_id"] == account and f["status"] not in ("LAPSED", "RELEASED")
        }
        evidence = [*goal.trace, account, *self.statements(case)]
        for freeze_id, freeze in standing.items():
            review = freeze["status"] == "UNDER_REVIEW"
            if review or (freeze["kind"] == "TEMPORARY" and self.police(case)):
                basis = self.basis[bank] if review or bank in self.changed else freeze["basis"]
                body = {"type": "CONFIRM_FREEZE", "freeze_id": freeze_id, "basis": basis, "evidence": evidence}
                return await self.act(case, body)
        missing = goal.amount - sum(f["amount"] for f in standing.values())
        renew = [f for f in standing.values() if f["kind"] == "TEMPORARY" and self.now - f["asked_at"] > RENEW_AFTER]
        if missing <= 0 and not renew:
            return
        amount, basis = goal.amount if renew else missing, self.basis[bank]
        if bank == "NEON" and amount > 25_000 and bank not in self.changed and not self.police(case):
            basis = "NB-C14"
        if (basis in ("NB-C14", "SK-M01") or bank in self.changed) and not self.statements(case):
            return
        if bank == "BCB" and amount > 100_000:
            if account not in case.approvals:
                body = {"type": "ESCALATE", "account_id": account, "amount": amount, "evidence": goal.trace}
                return await self.act(case, body)
            evidence.append(case.approvals[account])
        if bank == "DOEL":
            amount = min(amount, 50_000)
        body = {"type": "REQUEST_FREEZE", "account_id": account, "amount": amount, "basis": basis}
        late = self.now.strftime("%H:%M") >= "23:30" or self.now.hour < 6
        if bank == "OHB" and late and bank not in self.changed:
            body["channel"] = "NIGHT"
        self.say(f"freeze {account} {amount:,} under {basis}")
        await self.act(case, {**body, "evidence": evidence}, bank=bank)

    def summary(self) -> list[str]:
        lines = []
        for case in self.cases:
            for d in case.last.decisions:
                lines.append(
                    f"  decision {d.subject} {d.verdict} {d.score} {d.confidence}: {d.reason} {d.unsure_about}"
                )
            if case.last.linked_cases:
                lines.append(f"  linked through {sorted(case.last.linked_cases.values())}")
            left = [f["status"] + " " + f["kind"] for f in case.freezes.values()]
            lines.append(f"  case of {case.messages[0].customer.accounts}: open={case.is_open} freezes={left}")
        return lines


async def main(url: str, problems: list[str], speed: int) -> None:
    settings = get_settings()
    store = MemoryStore()
    llm = Gateway(openai_caller(settings.openai_api_key.get_secret_value()), store)
    headers = {"Authorization": f"Bearer {settings.city_key.get_secret_value()}"}

    async def one(number: int, problem: str) -> str:
        base = url.replace("{n}", str(number // 2 + 1))
        async with httpx.AsyncClient(headers=headers, timeout=20) as client:
            start = {"problem": problem, "team_url": "http://host.docker.internal:9001/events/x"}
            reply = await client.post(f"{base}/v1/runs", json=start | {"seconds_per_minute": speed})
            if reply.is_error:
                return f"\n=== {problem}: could not start, {reply.text}"
            run = reply.json()["run_id"]
        async with httpx.AsyncClient(base_url=f"{base}/v1/runs/{run}/", headers=headers, timeout=20) as client:
            return await Driver(client, run, problem, llm).play()

    for done in asyncio.as_completed([one(i, p) for i, p in enumerate(problems)]):
        print(await done, flush=True)
    print(f"\nLLM calls {len(store.calls)}, ${sum(c.cost_usd or 0 for c in store.calls):.4f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="{n} in it becomes 1 for the first two problems, 2 for the next two, ...")
    parser.add_argument("problems", nargs="+")
    parser.add_argument("--speed", type=int, default=2, help="real seconds per city minute")
    args = parser.parse_args()
    asyncio.run(main(args.url, args.problems, args.speed))
