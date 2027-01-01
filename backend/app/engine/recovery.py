"""After a start: find out what we missed, and what we were doing when we stopped."""

from uuid import UUID

import structlog
from sqlalchemy import func, select

from app.city.client import CityClient, Refused
from app.city.inbox import add_event, fingerprint
from app.contracts.city import BankJoined
from app.contracts.engine import FreezeRequest
from app.db.session import new_session
from app.db.tables import Action, Case, Event, Run
from app.engine.requests import city_request
from app.engine.states import NEVER_HAPPENED, State

log = structlog.get_logger()


async def catch_up(run_id: UUID, city: CityClient) -> bool:
    """Reads the events we don't have yet. False if the city no longer knows this run."""
    async with new_session() as session:
        run = await session.get_one(Run, run_id)
        numbers = set(await session.scalars(select(Event.n).where(Event.run_id == run_id)))
    # The last number before the first gap. Events after the gap come again, and that does no harm.
    after = 0
    while after + 1 in numbers:
        after += 1
    try:
        if not await _is_same_run(run, city):
            return False
        missed = await city.inbox(after)
    except Refused as refusal:
        if refusal.code == "RUN_NOT_FOUND":
            return False
        raise
    async with new_session() as session, session.begin():
        run = await session.get_one(Run, run_id)
        added = [await add_event(session, run, event, live=False) for event in missed]
        if run.seconds_per_minute and run.clock_city_at is None:
            run.clock_city_at, run.clock_real_at = await city.now(), await session.scalar(select(func.now()))
    if any(added):
        log.info("read missed events", run=run.city_run_id, count=sum(added))
    return True


async def _is_same_run(run: Run, city: CityClient) -> bool:
    """A new Test Runner also has an R-1. Its first token is different."""
    first = next((e for e in await city.inbox(0) if isinstance(e, BankJoined)), None)
    return first is None or run.fingerprint == "no-token" or await _knows(run, first)


async def _knows(run: Run, event: BankJoined) -> bool:
    if run.fingerprint == fingerprint(event.token):
        return True
    async with new_session() as session:  # the tokens may have reached us in another order
        found = select(Event.id).where(Event.run_id == run.id, Event.body["token"].astext == event.token)
        return await session.scalar(found.limit(1)) is not None


async def settle_interrupted(run_id: UUID) -> None:
    """We stopped between writing a request down and recording its answer, so it may have happened.

    A freeze is looked up before it is sent again. Repeating anything else does no harm.
    """
    async with new_session() as session, session.begin():
        rows = await session.scalars(
            select(Action).join(Case).where(Case.run_id == run_id, Action.state == State.SAVED)
        )
        for action in rows:
            if isinstance(city_request.validate_python(action.request), FreezeRequest):
                action.state = State.UNKNOWN
            else:
                action.state, action.result = State.FAILED, NEVER_HAPPENED
