"""Saves the city's events. An event is saved once, in the run it belongs to."""

from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.clock import hear_time, real_now
from app.config import get_settings
from app.contracts.city import BankJoined, CityEvent, RunStarted
from app.db.tables import Event, Run

TEST_RUNNER_HOSTS = {"localhost", "127.0.0.1", "host.docker.internal", "test-runner"}


def fingerprint(token: str) -> str:
    return sha256(token.encode()).hexdigest()[:16]


async def find_run(session: AsyncSession, event: CityEvent) -> Run:
    """R-1 is used again by every new server. Only a bank's token tells an old R-1 from a new one.

    Tokens arrive one by one, so the first token names the run, and the next ones join it while it is JOINING.
    """
    city_url = get_settings().city_url
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"{city_url} {event.run_id}"))))
    same_name = select(Run).where(Run.city_url == city_url, Run.city_run_id == event.run_id)
    newest = await session.scalar(same_name.order_by(Run.created_at.desc()).limit(1))
    if not isinstance(event, BankJoined):
        return newest or await _new_run(session, city_url, event, "no-token")

    knows_token = same_name.join(Event, Event.run_id == Run.id).where(
        Event.kind == "BANK_JOINED", Event.body["token"].astext == event.token
    )
    if known := await session.scalar(knows_token.limit(1)):
        return known
    if newest and newest.status == "JOINING":
        number_taken = select(Event.id).where(Event.run_id == newest.id, Event.n == event.n)
        if await session.scalar(number_taken) is None:
            return newest
    return await _new_run(session, city_url, event, fingerprint(event.token))


async def _new_run(session: AsyncSession, city_url: str, event: CityEvent, print_: str) -> Run:
    run = Run(
        city_url=city_url,
        city_run_id=event.run_id,
        fingerprint=print_,
        is_test=urlsplit(city_url).hostname in TEST_RUNNER_HOSTS,
        connected_banks=[],
    )
    session.add(run)
    await session.flush()
    return run


async def add_event(session: AsyncSession, run: Run, event: CityEvent, *, live: bool = True) -> bool:
    """False if we already had it. An event read from the inbox is old, so it doesn't tell the time."""
    saved: UUID | None = await session.scalar(
        insert(Event)
        .values(run_id=run.id, n=event.n, kind=event.kind, at=event.at, body=event.model_dump(mode="json"))
        .on_conflict_do_nothing(index_elements=["run_id", "n"])
        .returning(Event.id)
    )
    if saved is None:
        return False
    if isinstance(event, RunStarted):
        run.starts_at, run.ends_at = event.starts_at, event.ends_at
        run.seconds_per_minute = event.seconds_per_minute
    if live and run.seconds_per_minute:
        hear_time(run, event.at, real_now())
    return True
