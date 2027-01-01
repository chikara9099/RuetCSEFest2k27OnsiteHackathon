"""The Engine against a small simulated city and a real database. Skipped when there is no database.

To run parts side by side, give each its own TEST_DATABASE name.
"""

import asyncio
from collections.abc import Callable, Sequence
from datetime import timedelta
from typing import Any
from uuid import uuid5

import httpx
import pytest
from sqlalchemy import func, select

from app.answers.rule_cards import Proof, Quote, Rule
from app.brain.fake import assess as believe_everyone
from app.city import clock, inbox
from app.city.client import CityClient
from app.city.inbox import add_event, find_run
from app.contracts.brain import Assess, Assessment, CaseView, HoldMoney, ReadRule, Reply
from app.contracts.city import Bank, FreezeKind, city_event
from app.db import session as db
from app.db.tables import Action, Case, Event, FreezeRow, Run, Step
from app.engine import happenings
from app.engine.loop import RunLoop
from tests.fake_city import START, FakeCity


class Night:
    """Plays the city minute by minute, and gives the Engine time to finish its work in between."""

    def __init__(self, brain: Assess = believe_everyone) -> None:
        self.city = FakeCity()
        self.brain = brain
        self.read_rule: ReadRule | None = None
        self.delivered = 0
        self.loop: RunLoop | None = None
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(self.city.handle), base_url="http://city.test")

    def client(self) -> CityClient:
        client = CityClient(self.http, "R-1", remember_for=0)
        client._limiter._per_second = 10_000
        return client

    async def deliver(self) -> None:
        for body in self.city.events[self.delivered :]:
            event = city_event.validate_python(body)
            async with db.new_session() as session, session.begin():
                await add_event(session, await find_run(session, event), event)
        self.delivered = len(self.city.events)

    async def restart(self) -> None:
        async with db.new_session() as session:
            run_id = await session.scalar(select(Run.id))
        assert run_id
        self.loop = RunLoop(run_id, self.client(), self.brain, self.read_rule)
        assert await self.loop.start()

    async def work(self) -> None:
        if self.loop is None:
            await self.restart()
        assert self.loop
        await self.loop.tick()
        await asyncio.gather(*self.loop._reading.values())
        while self.loop._working:
            await asyncio.gather(*self.loop._working.values())
            await asyncio.sleep(0)

    async def play(self, minutes: int) -> None:
        await self.deliver()
        await self.work()
        for _ in range(minutes):
            self.city.pass_minute()
            await self.deliver()
            await self.work()


@pytest.fixture
def start_night(database: None, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Night]:
    def start(brain: Assess = believe_everyone) -> Night:
        night = Night(brain)
        # One city minute is 9 real seconds, so our clock follows the city's exactly.
        real = lambda: START + (night.city.now - START) * (9 / 60)  # noqa: E731
        monkeypatch.setattr(clock, "real_now", real)
        monkeypatch.setattr(inbox, "real_now", real)
        return night

    return start


async def rows(table: Any) -> list[Any]:
    async with db.new_session() as session:
        return list(await session.scalars(select(table).order_by(table.created_at)))


def hold(account: str, amount: int, bank: Bank = Bank.NEON) -> Assess:
    async def brain(case: CaseView, city: Any) -> Assessment:
        goal = HoldMoney(
            account_id=account, bank=bank, amount=amount, trace=["TX-1"], urgency=1, decision_id=uuid5(case.id, "x")
        )
        from app.contracts.brain import AskCaller, Decision, Verdict
        from app.contracts.city import Info

        decision = Decision(
            id=goal.decision_id, subject=account, bank=bank, verdict=Verdict.HOLD, reason="test", confidence="high"
        )
        return Assessment(goals=[AskCaller(info=Info.HOW_IT_HAPPENED), goal], decisions=[decision])

    return brain


async def test_a_theft_is_held_and_the_case_closes(start_night: Callable[..., Night]) -> None:
    night = start_night()
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(10)
    assert len(night.city.sent("REQUEST_FREEZE")) == 1
    request = night.city.sent("REQUEST_FREEZE")[0]
    assert request["basis"] == "NB-M03" and "TX-1" in request["evidence"]
    assert night.city.cases["K-1"]["closed"]["outcome"] == "RECOVERED"
    [case] = await rows(Case)
    assert case.status == "CLOSED"
    assert {"message", "decision", "request", "result", "close"} <= {s.kind for s in await rows(Step)}


async def test_a_repeated_event_changes_nothing(start_night: Callable[..., Night]) -> None:
    night = start_night()
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(1)
    night.delivered = 0
    await night.play(10)
    assert len(await rows(Event)) == len(night.city.events)
    assert len(await rows(Case)) == 1
    assert len(night.city.sent("REQUEST_FREEZE")) == 1


async def test_a_message_without_a_theft_is_answered(start_night: Callable[..., Night]) -> None:
    night = start_night()
    night.city.begin()
    night.city.message(1, None)
    await night.play(1)
    assert "MSG-1" in night.city.replies and not night.city.cases
    assert [c.status for c in await rows(Case)] == ["ANSWERED"]


@pytest.mark.parametrize("pending_looks", [1, 8])
async def test_a_ghost_freeze_is_adopted_and_never_doubled(
    start_night: Callable[..., Night], pending_looks: int
) -> None:
    """The bank answered 504, but the freeze worked. No result event ever comes."""
    night = start_night()
    night.city.trouble = ["ghost"]
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(6 + pending_looks + 4)
    assert len(night.city.freezes) == 1
    assert len(night.city.sent("REQUEST_FREEZE")) == 1
    assert [f.city_freeze_id for f in await rows(FreezeRow)] == ["FZ-1"]
    assert night.city.cases["K-1"]["closed"]["outcome"] == "RECOVERED"


async def test_a_request_that_was_really_lost_is_sent_again(start_night: Callable[..., Night]) -> None:
    night = start_night()
    night.city.trouble = ["lost"]
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(15)
    assert len(night.city.freezes) == 1
    assert night.city.cases["K-1"]["closed"]["outcome"] == "RECOVERED"


async def test_a_bank_that_is_down_is_asked_again(start_night: Callable[..., Night]) -> None:
    night = start_night()
    night.city.trouble = ["down", "down"]
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(20)
    assert len(night.city.freezes) == 1
    assert len([a for a in await rows(Action) if a.type == "REQUEST_FREEZE"]) == 3
    assert not night.city.sent("LIST_REQUESTS")


async def test_a_restart_while_sending_does_not_freeze_twice(
    start_night: Callable[..., Night], monkeypatch: pytest.MonkeyPatch
) -> None:
    """We were killed after the bank got the request, and before we wrote down its answer."""
    monkeypatch.setattr(happenings, "LET_REQUEST_FINISH", timedelta(0))  # the test's clock is too fast to wait
    night = start_night()
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(1)
    async with db.new_session() as session, session.begin():
        action = await session.scalar(select(Action).where(Action.type == "REQUEST_FREEZE"))
        assert action
        action.state, action.city_action_id, action.ready_at = "SAVED", None, None
    await night.restart()
    await night.play(12)
    assert len(night.city.sent("REQUEST_FREEZE")) == 1
    assert night.city.cases["K-1"]["closed"]["outcome"] == "RECOVERED"


async def test_events_missed_while_we_were_down_are_read_again(start_night: Callable[..., Night]) -> None:
    night = start_night()
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(1)
    for _ in range(7):
        night.city.pass_minute()
    night.delivered = len(night.city.events)  # the results never reached us
    await night.restart()
    await night.play(2)
    assert night.city.cases["K-1"]["closed"]["outcome"] == "RECOVERED"


async def test_a_temporary_freeze_never_lapses_while_we_wait(start_night: Callable[..., Night]) -> None:
    night = start_night(hold("NB-2", 50_000))
    night.city.kind = "TEMPORARY"
    night.city.answers["POLICE_REPORT"] = {"status": "NONE"}
    night.city.begin()
    night.city.message(1, "TX-1", amount=50_000)
    await night.play(50)
    requests = night.city.sent("REQUEST_FREEZE")
    assert len(requests) >= 3 and {r["basis"] for r in requests} == {"NB-C14"}
    assert all(r["amount"] == 50_000 for r in requests)
    assert not [e for e in night.city.events if e["kind"] == "FREEZE_LAPSED"]
    assert len(await rows(FreezeRow)) == 1


async def test_a_rule_change_confirms_the_freeze_even_after_closing(start_night: Callable[..., Night]) -> None:
    night = start_night()
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(12)
    assert night.city.cases["K-1"]["closed"]
    night.city.freezes["FZ-1"]["status"] = "UNDER_REVIEW"
    document = {"id": "NB-C99", "issuer": "NEON", "title": "New", "body": "# New"}
    night.city.emit("RULE_CHANGE", bank="NEON", withdrawn="NB-M03", document=document, freezes_under_review=["FZ-1"])
    await night.play(5)
    [confirm] = night.city.sent("CONFIRM_FREEZE")
    assert confirm["basis"] == "NB-C99"
    assert [f.status for f in await rows(FreezeRow)] == ["ACTIVE"]
    assert len(night.city.sent("REQUEST_FREEZE")) == 1


async def test_a_new_rule_is_read_and_then_used(start_night: Callable[..., Night]) -> None:
    seen: list[tuple[str, int]] = []

    async def read(document_id: str, text: str, bank: Bank, before: Sequence[Rule], case_id: Any) -> list[Rule]:
        seen.append((text, len(before)))
        quotes = [Quote(document=document_id, text=text)]
        return [
            Rule(
                id="new", action="freeze", bank=bank, document=document_id, evidence=[Proof.TRACE], per_request=15_000,
                gives=FreezeKind.PERMANENT, quotes=quotes,
            )
        ]  # fmt: skip

    night = start_night(hold("NB-2", 20_000))
    night.read_rule = read
    night.city.begin()
    document = {"id": "NB-C99", "issuer": "NEON", "title": "New", "body": "At most 15,000 Tk."}
    night.city.emit("RULE_CHANGE", bank="NEON", withdrawn="NB-M03", document=document, freezes_under_review=[])
    await night.play(1)
    night.city.message(1, "TX-1")
    await night.play(10)
    assert [text for text, _ in seen] == ["At most 15,000 Tk."] and seen[0][1] > 0
    sent = [(r["basis"], r["amount"]) for r in night.city.sent("REQUEST_FREEZE")]
    assert sent == [("NB-C99", 15_000), ("NB-C99", 5_000)]
    await night.restart()  # the cards are in the database, so the rule is not lost
    await night.play(2)
    assert len(night.city.sent("REQUEST_FREEZE")) == 2


async def test_the_end_of_the_run_closes_everything(start_night: Callable[..., Night]) -> None:
    async def broken(case: CaseView, city: Any) -> Assessment:
        raise RuntimeError("no idea")

    night = start_night(broken)
    night.city.begin(minutes=20)
    night.city.message(1, "TX-1")
    await night.play(21)
    assert "MSG-1" in night.city.replies
    assert not [c for c in await rows(Case) if c.status == "OPEN"]
    assert [r.status for r in await rows(Run)] == ["ENDED"]


async def test_a_large_sum_gets_approval_first(start_night: Callable[..., Night]) -> None:
    night = start_night(hold("BC-9", 130_000, Bank.BCB))
    night.city.begin()
    night.city.message(1, "TX-1", to="BC-9", bank="BCB", amount=130_000)
    await night.play(18)
    assert len(night.city.sent("ESCALATE")) == 1
    [request] = night.city.sent("REQUEST_FREEZE")
    assert "AP-1" in request["evidence"] and request["amount"] == 130_000


async def test_two_messages_about_one_theft_become_one_case(start_night: Callable[..., Night]) -> None:
    async def same_transfer(case: CaseView, city: Any) -> Assessment:
        for other in case.other_cases:
            earlier = other.started_at is not None and other.started_at < case.messages[0].at  # as the real Brain does
            if earlier and case.messages[0].transfer_ref in other.transfer_refs:
                return Assessment(join_case=other.id, goals=[Reply(message_id=case.messages[0].id, text="Thanks")])
        return await believe_everyone(case, city)

    night = start_night(same_transfer)
    night.city.begin()
    night.city.message(1, "TX-1")
    await night.play(1)
    night.city.message(2, "TX-1")
    await night.play(10)
    assert list(night.city.cases) == ["K-1"]
    assert night.city.cases["K-1"]["messages"] == ["MSG-1", "MSG-2"]
    assert len(night.city.freezes) == 1


async def test_a_new_server_with_the_same_run_id_is_a_new_run(start_night: Callable[..., Night]) -> None:
    night = start_night()
    night.city.begin()
    await night.play(1)
    other = FakeCity()
    other.emit("BANK_JOINED", bank="NEON", name="Neon Bank", token="token-2")
    event = city_event.validate_python(other.events[0])
    async with db.new_session() as session, session.begin():
        assert await add_event(session, await find_run(session, event), event)
    async with db.new_session() as session:
        assert await session.scalar(select(func.count()).select_from(Run)) == 2
    assert night.city.now == START + timedelta(minutes=1)
