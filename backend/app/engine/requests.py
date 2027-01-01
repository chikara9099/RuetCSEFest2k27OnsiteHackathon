"""Sends one request to the city: write it down, send it, record the answer."""

from typing import Any
from uuid import UUID

import structlog
from pydantic import TypeAdapter
from sqlalchemy import func, select

from app.city.client import CityClient, DidNotHappen, MayHaveHappened, Refused, Started
from app.city.clock import city_now
from app.contracts.engine import (
    AskRequest,
    CityRequest,
    CodeRequest,
    ConfirmRequest,
    EscalateRequest,
    FreezeRequest,
    ListRequest,
    ReleaseRequest,
    WatchRequest,
)
from app.db.session import new_session
from app.db.steps import StepKind, record_step
from app.db.tables import Action, Case, Event, Run
from app.engine.results import apply_result
from app.engine.states import NEVER_HAPPENED, State

log = structlog.get_logger()
city_request: TypeAdapter[CityRequest] = TypeAdapter(CityRequest)
SAME_KEY_TRIES = 3


def describe(request: CityRequest) -> tuple[str, str | None]:
    """One plain sentence for the officer, and the account it is about."""
    match request:
        case FreezeRequest(account_id=account, amount=amount):
            return f"Asked to hold {amount:,} Tk in {account}", account
        case ConfirmRequest(freeze_id=freeze):
            return f"Asked to make freeze {freeze} last", None
        case ReleaseRequest(freeze_id=freeze):
            return f"Asked to release freeze {freeze}", None
        case EscalateRequest(account_id=account, amount=amount):
            return f"Asked the bank to approve a freeze of {amount:,} Tk in {account}", account
        case AskRequest(info=info):
            return f"Asked the caller: {info.replace('_', ' ').lower()}", None
        case CodeRequest(account_id=account):
            return f"Asked for a one-time code to the phone of {account}", account
        case WatchRequest(account_id=account):
            return f"Asked to hear about transfers on {account}", account
        case ListRequest():
            return "Asked which freeze requests the banks received", None


def _target(request: CityRequest) -> str:
    for name in ("account_id", "freeze_id", "info"):
        if value := getattr(request, name, None):
            return str(value)
    return "case"


async def send(
    city: CityClient,
    case_id: UUID,
    request: CityRequest,
    *,
    decision_id: UUID | None = None,
    account_id: str | None = None,
) -> bool:
    """True if the city has it, or may have it. False if it certainly did not happen."""
    async with new_session() as session, session.begin():
        case = await session.get_one(Case, case_id)
        run = await session.get_one(Run, case.run_id)
        assert case.city_case_id
        # A number, because the same wish may return: a renewal, or a new try after the bank was down.
        name = f"{request.type}:{_target(request)}"
        earlier = select(func.count()).where(Action.case_id == case_id, Action.intent.startswith(f"{name}:"))
        number = (await session.scalar(earlier) or 0) + 1
        action = Action(
            case_id=case_id,
            intent=f"{name}:{number}",
            type=request.type,
            request=request.model_dump(mode="json"),
            attempts=1,
            sent_at=city_now(run),
            decision_id=decision_id,
        )
        session.add(action)
        title, about = describe(request)
        record_step(
            session,
            case_id,
            StepKind.REQUEST,
            title,
            at=city_now(run),
            documents=[basis] if (basis := getattr(request, "basis", None)) else [],
            evidence=getattr(request, "evidence", []),
            account_id=about or account_id,
            decision_id=decision_id,
        )
    return await deliver(city, action.id, case.city_case_id, request)


async def deliver(city: CityClient, action_id: UUID, city_case_id: str, request: CityRequest) -> bool:
    """A lost freeze request is never repeated here: not every bank recognises the key, so we must look first.

    Repeating any other request does no harm.
    """
    tries = 1 if isinstance(request, FreezeRequest) else SAME_KEY_TRIES
    answer: Started | DidNotHappen | MayHaveHappened | Refused = MayHaveHappened()
    for attempt in range(1, tries + 1):
        try:
            answer = await city.act(city_case_id, request, action_id)
        except MayHaveHappened as problem:
            answer = problem
            if attempt < tries:
                continue
        except (DidNotHappen, Refused) as problem:
            answer = problem
        break
    return await _record_answer(city, action_id, request, answer)


async def _record_answer(
    city: CityClient, action_id: UUID, request: CityRequest, answer: Started | DidNotHappen | MayHaveHappened | Refused
) -> bool:
    async with new_session() as session, session.begin():
        action = await session.get_one(Action, action_id)
        case = await session.get_one(Case, action.case_id)
        run = await session.get_one(Run, case.run_id)
        now = city_now(run)
        _, account_id = describe(request)

        def problem(title: str, result: str) -> None:
            log.warning("request failed", action=str(action_id), type=request.type, result=result)
            record_step(
                session, case.id, StepKind.PROBLEM, title, at=now, result=result, failed=True, account_id=account_id
            )

        match answer:
            case Started():
                action.state, action.city_action_id, action.ready_at = State.SENT, answer.action_id, answer.ready_at
                await _apply_early_result(session, case, action, request, city)
            case DidNotHappen():
                action.state, action.result = State.FAILED, NEVER_HAPPENED
                problem("The bank is down, so the request did not happen", str(answer))
                return False
            case MayHaveHappened():
                is_freeze = isinstance(request, FreezeRequest)
                action.state = State.UNKNOWN if is_freeze else State.FAILED
                action.result = None if is_freeze else NEVER_HAPPENED
                problem("No answer came, so we can't tell whether the request worked", str(answer))
            case Refused():
                action.state = State.FAILED
                action.result = {"status": "REFUSED", "reason": answer.code}
                problem("The city refused the request", answer.code)
    return True


async def _apply_early_result(session: Any, case: Case, action: Action, request: CityRequest, city: CityClient) -> None:
    """On a fast clock, the result event can be handled before we have written down the action's id."""
    early = select(Event).where(
        Event.run_id == case.run_id,
        Event.kind == "ACTION_RESULT",
        Event.body["action_id"].astext == action.city_action_id,
        Event.processed_at.is_not(None),
    )
    if event := await session.scalar(early):
        await apply_result(session, case, action, request, event.body["result"], event.at, city)
