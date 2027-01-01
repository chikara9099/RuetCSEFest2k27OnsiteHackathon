"""Keeps every active run going: events in order, alarms on time, and one loop for each case.

Everything that matters is in the database, so this process can be killed at any moment.
"""

import asyncio
from datetime import timedelta
from uuid import UUID

import httpx
import structlog
from sqlalchemy import exists, or_, select

from app.brain import get_brain, get_rule_reader
from app.city.client import CityClient
from app.city.clock import city_now, real_now
from app.config import get_settings
from app.contracts.brain import Assess, ReadRule
from app.contracts.city import FreezeStatus, RuleChange, city_event
from app.db.session import new_session
from app.db.tables import Case, Event, FreezeRow, Run
from app.engine.advance import CaseLoop
from app.engine.happenings import TooEarly, apply_event
from app.engine.recovery import catch_up, settle_interrupted
from app.engine.rulebook import rules_of_run, unread_rules, use_what_we_read
from app.engine.timers import set_timer, take_due

log = structlog.get_logger()
PAUSE = 0.2  # real seconds between two looks at the database
WAIT_FOR_MISSING_EVENT = timedelta(seconds=3)


class RunLoop:
    def __init__(self, run_id: UUID, city: CityClient, brain: Assess, read_rule: ReadRule | None = None) -> None:
        self.run_id = run_id
        self._city = city
        self._cases = CaseLoop(city, brain)
        self._working: dict[UUID, asyncio.Task[None]] = {}
        self._look_again: set[UUID] = set()
        self._read_rule = read_rule
        self._reading: dict[str, asyncio.Task[None]] = {}  # every new document is read once

    async def start(self) -> bool:
        """False if the city no longer knows this run."""
        if not await catch_up(self.run_id, self._city):
            async with new_session() as session, session.begin():
                (await session.get_one(Run, self.run_id)).status = "ENDED"
            return False
        await settle_interrupted(self.run_id)
        await self._read_new_rules()
        await self._wake_open_cases()
        return True

    async def play(self) -> None:
        over = False
        while not over:
            over = await self.tick()
            await asyncio.sleep(PAUSE)
        await asyncio.gather(*self._working.values(), return_exceptions=True)

    async def tick(self) -> bool:
        """True when the run is over and every event is handled."""
        while await self._next_event():
            pass
        async with new_session() as session, session.begin():
            run = await session.get_one(Run, self.run_id)
            over = run.status == "ENDED"
            due = [] if over or run.starts_at is None else await take_due(session, run.id, city_now(run))
            waiting = await session.scalar(
                select(Event.id).where(Event.run_id == run.id, Event.processed_at.is_(None)).limit(1)
            )
        for timer in due:
            if timer.case_id:
                self.wake(timer.case_id)
            else:
                await self._wake_open_cases()
        return over and waiting is None

    async def _next_event(self) -> bool:
        """Events are handled in the order of their numbers, each in one transaction."""
        waiting = select(Event).where(Event.run_id == self.run_id, Event.processed_at.is_(None))
        async with new_session() as session:
            row = await session.scalar(waiting.order_by(Event.n).limit(1))
            if row is None:
                return False
            before = select(Event.id).where(Event.run_id == self.run_id, Event.n == row.n - 1)
            in_order = row.n <= 1 or await session.scalar(before) is not None
        if not in_order:
            if real_now() - row.created_at < WAIT_FOR_MISSING_EVENT:
                return False
            await catch_up(self.run_id, self._city)
        try:
            async with new_session() as session, session.begin():
                row = await session.scalar(waiting.order_by(Event.n).limit(1).with_for_update())
                assert row is not None
                run = await session.get_one(Run, self.run_id)
                to_wake = await apply_event(session, run, row, city_event.validate_python(row.body), self._city)
                row.processed_at = real_now()
        except TooEarly:
            return False
        if row.kind == "RULE_CHANGE":
            await self._read_new_rules()
        for case_id in to_wake:
            self.wake(case_id)
        return True

    # --- a bank's new rule: act on it at once, and read it meanwhile ---

    async def _read_new_rules(self) -> None:
        if self._read_rule is None:
            return
        async with new_session() as session:
            for document_id in await unread_rules(session, self.run_id):
                if document_id not in self._reading:
                    self._reading[document_id] = asyncio.create_task(self._read_one(document_id, self._read_rule))

    async def _read_one(self, document_id: str, read_rule: ReadRule) -> None:
        """If anything goes wrong, we keep our guess: the old rule under the new name."""
        try:
            async with new_session() as session:
                announced = select(Event.body).where(
                    Event.run_id == self.run_id,
                    Event.kind == "RULE_CHANGE",
                    Event.body["document"]["id"].astext == document_id,
                )
                change = RuleChange.model_validate(await session.scalar(announced.limit(1)))
                before = [r for r in await rules_of_run(session, self.run_id) if r.document == document_id]
                # Its cost belongs to a case with money at that bank, or else to the first case of the run.
                at_bank = exists().where(FreezeRow.case_id == Case.id, FreezeRow.bank == change.bank.value)
                cases = select(Case.id).where(Case.run_id == self.run_id).order_by(at_bank.desc(), Case.opened_at)
                case_id = await session.scalar(cases.limit(1))
            if not (text := change.document.get("body")):
                return
            if rules := await read_rule(document_id, text, change.bank, before, case_id):
                async with new_session() as session, session.begin():
                    await use_what_we_read(session, self.run_id, document_id, rules)
                await self._wake_open_cases()
                await self._wake_cases_under_review()
            log.info("read a new rule", document=document_id, cards=len(rules))
        except Exception:
            log.exception("could not read a new rule", document=document_id)

    async def _wake_cases_under_review(self) -> None:
        """A closed case too: if the bank refused to confirm after our guess, the new cards may put it right."""
        async with new_session() as session:
            waiting = select(FreezeRow.case_id).join(Case, Case.id == FreezeRow.case_id)
            waiting = waiting.where(Case.run_id == self.run_id, FreezeRow.status == FreezeStatus.UNDER_REVIEW.value)
            for case_id in await session.scalars(waiting.distinct()):
                if case_id:
                    self.wake(case_id)

    # --- one task for each case, so that a slow one never holds up the others ---

    def wake(self, case_id: UUID) -> None:
        if case_id in self._working:
            self._look_again.add(case_id)
            return
        task = asyncio.create_task(self._work_on(case_id))
        self._working[case_id] = task
        task.add_done_callback(lambda _: self._done(case_id))

    def _done(self, case_id: UUID) -> None:
        self._working.pop(case_id, None)
        if case_id in self._look_again:
            self._look_again.discard(case_id)
            self.wake(case_id)

    async def _work_on(self, case_id: UUID) -> None:
        try:
            if other := await self._cases.advance(case_id):
                self.wake(other)
        except Exception:
            log.exception("case failed, will try again", case=str(case_id))
            async with new_session() as session, session.begin():
                if await session.get(Case, case_id):
                    run = await session.get_one(Run, self.run_id)
                    await set_timer(session, run.id, case_id, "retry", city_now(run) + timedelta(minutes=1))

    async def _wake_open_cases(self) -> None:
        async with new_session() as session:
            cases = await session.scalars(select(Case.id).where(Case.run_id == self.run_id, Case.status == "OPEN"))
            for case_id in cases:
                self.wake(case_id)


async def _play(run_id: UUID, city_run_id: str, http: httpx.AsyncClient) -> None:
    run = RunLoop(run_id, CityClient(http, city_run_id), get_brain(), get_rule_reader())
    log.info("run started", run=city_run_id)
    if await run.start():
        await run.play()
    log.info("run over", run=city_run_id)


async def active_runs() -> list[Run]:
    unhandled = exists().where(Event.run_id == Run.id, Event.processed_at.is_(None))
    question = select(Run).where(Run.city_url == get_settings().city_url, or_(Run.status != "ENDED", unhandled))
    async with new_session() as session:
        return list(await session.scalars(question))


async def run_forever() -> None:
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.city_key.get_secret_value()}"}
    playing: dict[UUID, asyncio.Task[None]] = {}
    async with httpx.AsyncClient(base_url=settings.city_url, headers=headers, timeout=15) as http:
        while True:
            for run_id in [r for r, task in playing.items() if task.done()]:
                if problem := playing.pop(run_id).exception():
                    log.error("run stopped, starting it again", run=str(run_id), problem=type(problem).__name__)
            try:
                for run in await active_runs():
                    if run.id not in playing:
                        playing[run.id] = asyncio.create_task(_play(run.id, run.city_run_id, http))
            except Exception:  # the database may be restarting
                log.exception("could not read the runs")
            await asyncio.sleep(1)
