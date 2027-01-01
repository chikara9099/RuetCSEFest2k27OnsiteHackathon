"""The loop of one case: what do we know, what should be true, what is missing, send it.

It is safe to run at any moment and any number of times. When nothing is missing, it sends nothing.
"""

import asyncio
from collections.abc import Sequence
from datetime import timedelta
from uuid import UUID

import structlog

from app.city.client import CityClient
from app.contracts.brain import (
    AskCaller,
    Assess,
    Assessment,
    CloseCase,
    Goal,
    HoldMoney,
    LiftFreeze,
    Reply,
    SendCode,
    WatchAccount,
)
from app.contracts.city import FreezeKind, FreezeStatus
from app.contracts.engine import (
    AskRequest,
    CityRequest,
    CodeRequest,
    ConfirmRequest,
    FreezeRequest,
    Impossible,
    ListRequest,
    Send,
    Wait,
    WatchRequest,
)
from app.db.session import new_session
from app.db.steps import StepKind, record_step
from app.db.tables import Action, Case, File, Message
from app.engine.case_file import CaseFile, read_case, view_for_brain
from app.engine.closing import LATE_REPLY, close_by_amounts
from app.engine.joining import join, may_join
from app.engine.opinion import save_opinion, step_once
from app.engine.requests import send
from app.engine.states import NEVER_HAPPENED, WAITING, CaseStatus, State
from app.engine.timers import SWEEP_BEFORE_END, set_timer
from app.rules.next_step import LIVE, next_step

log = structlog.get_logger()
BRAIN_TIME = 60  # real seconds
MOST_REQUESTS = 20  # for one goal at one time: a safety stop
LOOK_AGAIN = timedelta(minutes=3)  # for a ghost request, and for money that is not held yet
NEAR_A_NIGHT_DESK = timedelta(minutes=1)


class CaseLoop:
    def __init__(self, city: CityClient, brain: Assess) -> None:
        self._city = city
        self._brain = brain
        self._membership = asyncio.Lock()  # opening and joining cases must not overlap

    async def advance(self, case_id: UUID) -> UUID | None:
        """Returns another case that must look again, if this one was joined with it."""
        file = await self._read(case_id)
        if file is None or file.run.status != "RUNNING" or file.case.status == CaseStatus.ANSWERED:
            return None
        await self._download_files(file)
        opinion = await self._ask_brain(file)
        if opinion.join_case and await self._join(case_id, opinion.join_case):
            return opinion.join_case
        async with new_session() as session, session.begin():
            file = await read_case(session, case_id)
            assert file is not None
            await save_opinion(session, file, opinion)
        await self._pursue(file, opinion)
        return None

    # --- 1. What do we know? ---

    async def _read(self, case_id: UUID) -> CaseFile | None:
        async with new_session() as session:
            return await read_case(session, case_id)

    async def _download_files(self, file: CaseFile) -> None:
        for row in file.files:
            if row.content is None:
                content = await self._city.file(row.city_file_id)
                async with new_session() as session, session.begin():
                    (await session.get_one(File, row.id)).content = content

    # --- 2. What should be true? ---

    async def _ask_brain(self, file: CaseFile) -> Assessment:
        """Without an opinion we still look after the requests and freezes we already have."""
        async with new_session() as session:
            view = await view_for_brain(session, file)
        try:
            async with asyncio.timeout(BRAIN_TIME):
                return await self._brain(view, self._city)
        except Exception as problem:
            log.exception("the brain failed", case=str(file.case.id))
            async with new_session() as session, session.begin():
                title = "We could not judge this case yet, and will try again"
                await step_once(session, file, StepKind.PROBLEM, title, type(problem).__name__, None)
                await set_timer(session, file.run.id, file.case.id, "retry", file.now + timedelta(minutes=1))
            return Assessment()

    async def _join(self, case_id: UUID, other_id: UUID) -> bool:
        async with self._membership, new_session() as session, session.begin():
            file, other = await read_case(session, case_id), await session.get(Case, other_id)
            if file is None or other is None or not may_join(file, other):
                return False
            await join(session, file, other, self._city)
            title = "Another message about the same matter joined this case"
            record_step(session, other_id, StepKind.MESSAGE, title, at=file.now)
            return True

    # --- 3 and 4. What is missing? Send it. ---

    async def _pursue(self, file: CaseFile, opinion: Assessment) -> None:
        goals, case_id = opinion.goals, file.case.id
        closed = file.case.status == CaseStatus.CLOSED
        last_call = file.run.ends_at is not None and file.now >= file.run.ends_at - SWEEP_BEFORE_END
        money = sorted((g for g in goals if isinstance(g, HoldMoney)), key=lambda g: g.urgency)
        lifts = [g for g in goals if isinstance(g, LiftFreeze)]
        questions = [] if closed or last_call else [r for g in goals if (r := _question(g))]

        for goal in goals:
            if isinstance(goal, Reply):
                await self._reply(case_id, goal.message_id, goal.text)
        if not closed and any(not isinstance(g, Reply) for g in goals):
            await self._open_in_city(case_id)
        only_confirm = closed or last_call
        results = await asyncio.gather(
            *(self._move_money(case_id, goal, only_confirm) for goal in [*money, *lifts]),
            *(self._ask(case_id, request) for request in questions),
        )
        if closed:
            await self._set_alarms(case_id, looking=False)
            return
        await self._look_for_lost_requests(case_id)
        settled = all(results)
        if last_call or settled:
            await self._finish(case_id, opinion, last_call)
        await self._set_alarms(case_id, looking=bool(money))

    async def _open_in_city(self, case_id: UUID) -> None:
        async with self._membership, new_session() as session, session.begin():
            file = await read_case(session, case_id)
            if file is None or file.case.city_case_id:
                return
            file.case.city_case_id = await self._city.open_case([m.city_message_id for m in file.messages])

    async def _move_money(self, case_id: UUID, goal: HoldMoney | LiftFreeze, only_confirm: bool) -> bool:
        """True if this goal needs nothing more."""
        for _ in range(MOST_REQUESTS):
            file = await self._read(case_id)
            if file is None:
                return True
            step = next_step(goal, file.situation(await self._exact_time(file, goal)))
            match step:
                case None:
                    return True
                case Send(request=request):
                    if only_confirm and not isinstance(request, ConfirmRequest):
                        return True
                    if isinstance(request, FreezeRequest):
                        await self._city.account(goal.account_id)  # the city must see that we checked the account
                    if not await send(
                        self._city, case_id, request, decision_id=goal.decision_id, account_id=goal.account_id
                    ):
                        await self._try_later(file, goal.account_id)
                        return False
                case Wait(for_evidence=missing):
                    await self._note(file, f"{goal.bank} needs more proof first", ", ".join(missing), goal.account_id)
                    return False
                case Impossible(reason=reason):
                    await self._note(file, f"{goal.bank} will not do this", reason, goal.account_id)
                    return True
        log.error("too many requests for one goal", case=str(case_id))
        return False

    async def _exact_time(self, file: CaseFile, goal: HoldMoney | LiftFreeze):
        """Our clock is an estimate. Next to the edge of a night desk, a few seconds decide, so we ask the city."""
        now = file.now
        for night in (r.night for r in file.rules if r.bank == goal.bank and r.night):
            for edge in (night.starts, night.ends):
                if abs(now - now.replace(hour=edge.hour, minute=edge.minute, second=0)) <= NEAR_A_NIGHT_DESK:
                    return (await self._city.now()).astimezone(now.tzinfo)
        return now

    async def _try_later(self, file: CaseFile, account_id: str) -> None:
        """Growing waits while a bank is down: half a minute, one, two, and then every four."""
        failures = sum(a.result == NEVER_HAPPENED and a.request.get("account_id") == account_id for a in file.actions)
        wait = timedelta(minutes=min(0.5 * 2**failures, 4))
        async with new_session() as session, session.begin():
            await set_timer(session, file.run.id, file.case.id, "bank-down", file.now + wait)

    async def _ask(self, case_id: UUID, request: CityRequest) -> bool:
        """Each thing is asked once. A watch is asked again when it has ended."""
        file = await self._read(case_id)
        if file is not None and not _already_asked(file, request) and not await send(self._city, case_id, request):
            await self._try_later(file, getattr(request, "account_id", ""))
        return True

    async def _look_for_lost_requests(self, case_id: UUID) -> None:
        file = await self._read(case_id)
        if file is None:
            return
        unknown = [a for a in file.actions if a.state == State.UNKNOWN]
        ghosts = [a for a in file.actions if a.state == State.SENT and a.city_action_id is None]
        looks = [a for a in file.actions if a.type == "LIST_REQUESTS"]
        if not (unknown or ghosts) or any(a.state in WAITING for a in looks):
            return
        looked_at = max((a.sent_at for a in looks if a.sent_at and a.result != NEVER_HAPPENED), default=None)
        if unknown or looked_at is None or file.now >= looked_at + LOOK_AGAIN:
            await send(self._city, case_id, ListRequest())
        async with new_session() as session, session.begin():
            await set_timer(session, file.run.id, case_id, "lost-request", file.now + LOOK_AGAIN)

    async def _reply(self, case_id: UUID, message_id: str, text: str) -> None:
        file = await self._read(case_id)
        message = next((m for m in file.messages if m.city_message_id == message_id), None) if file else None
        if file is None or message is None or message.reply is not None:
            return
        await self._city.reply(message_id, text)
        async with new_session() as session, session.begin():
            (await session.get_one(Message, message.id)).reply = text
            record_step(
                session,
                case_id,
                StepKind.CLOSE,
                "Answered the customer",
                at=file.now,
                result=text,
                has_caller_words=True,
                bank=message.bank,
            )

    async def _finish(self, case_id: UUID, opinion: Assessment, last_call: bool) -> None:
        file = await self._read(case_id)
        if file is None:
            return
        closing = next((g for g in opinion.goals if isinstance(g, CloseCase)), None)
        if file.case.city_case_id is None:
            unanswered = [m for m in file.messages if m.reply is None]
            if last_call:
                for message in unanswered:
                    await self._reply(case_id, message.city_message_id, LATE_REPLY)
            elif unanswered or not opinion.goals:
                return
            await self._end(file, CaseStatus.ANSWERED, None)
            return
        if not last_call and (closing is None or _unsettled(file)):
            return
        closing = closing or close_by_amounts(file, opinion.money_map)
        await self._city.close(file.case.city_case_id, closing)
        await self._end(file, CaseStatus.CLOSED, closing)

    async def _end(self, file: CaseFile, status: CaseStatus, closing: CloseCase | None) -> None:
        async with new_session() as session, session.begin():
            case = await session.get_one(Case, file.case.id)
            case.status, case.closed_at = status, file.now
            if closing:
                case.outcome = closing.outcome
                case.message_to_caller, case.report_to_bank = closing.message_to_caller, closing.report_to_bank
                record_step(
                    session, case.id, StepKind.CLOSE, f"Closed the case: {closing.outcome.replace('_', ' ').lower()}",
                    at=file.now, reason=closing.report_to_bank, evidence=closing.evidence,
                )  # fmt: skip

    async def _set_alarms(self, case_id: UUID, *, looking: bool) -> None:
        """Renew a short freeze in time. While money may still move, look again even if nobody tells us anything."""
        file = await self._read(case_id)
        if file is None:
            return
        async with new_session() as session, session.begin():
            for freeze in file.situation().freezes:
                if freeze.status in LIVE and freeze.renew_at and freeze.renew_at > file.now:
                    await set_timer(session, file.run.id, case_id, "renew", freeze.renew_at)
            if looking and file.case.status == CaseStatus.OPEN:
                due = (file.now + LOOK_AGAIN).replace(second=0, microsecond=0)
                await set_timer(session, file.run.id, case_id, "look-again", due)

    async def _note(self, file: CaseFile, title: str, reason: str, account_id: str) -> None:
        async with new_session() as session, session.begin():
            await step_once(session, file, StepKind.RULE, title, reason, account_id)


def _question(goal: Goal) -> CityRequest | None:
    match goal:
        case AskCaller(info=info, message_id=message_id):
            return AskRequest(info=info, message_id=message_id)
        case SendCode(account_id=account_id):
            return CodeRequest(account_id=account_id)
        case WatchAccount(account_id=account_id, minutes=minutes):
            return WatchRequest(account_id=account_id, minutes=minutes)
        case _:
            return None


def _already_asked(file: CaseFile, request: CityRequest) -> bool:
    first = file.messages[0].city_message_id if file.messages else None

    def same(action: Action) -> bool:
        if action.type != request.type or action.result == NEVER_HAPPENED:
            return False
        if isinstance(request, AskRequest):
            who = action.request.get("message_id") or first
            return action.request["info"] == request.info and who == (request.message_id or first)
        if isinstance(request, WatchRequest):
            ends_at = (action.result or {}).get("ends_at")
            over = ends_at is not None and ends_at <= file.now.isoformat()
            return action.request["account_id"] == request.account_id and not over
        return action.request.get("account_id") == getattr(request, "account_id", None)

    return any(same(action) for action in file.actions)


def _unsettled(file: CaseFile) -> bool:
    """A result is still on its way, or a freeze could still end by itself."""
    waiting: Sequence[Action] = [a for a in file.actions if a.state in WAITING and a.type != "WATCH_ACCOUNT"]
    return bool(waiting) or any(
        f.status == FreezeStatus.UNDER_REVIEW or (f.kind == FreezeKind.TEMPORARY and f.status in LIVE)
        for f in file.freezes
    )
