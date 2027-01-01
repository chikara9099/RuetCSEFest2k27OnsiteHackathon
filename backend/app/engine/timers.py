"""Alarms on the city's clock. They live in the database, so a restart can't lose one."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.tables import Timer

SWEEP_BEFORE_END = timedelta(minutes=4)  # then every open case gets its honest outcome


async def set_timer(session: AsyncSession, run_id: UUID, case_id: UUID | None, kind: str, due_at: datetime) -> None:
    """Setting the same alarm twice changes nothing."""
    same = select(Timer.id).where(
        Timer.run_id == run_id,
        Timer.case_id == case_id,
        Timer.kind == kind,
        Timer.due_at == due_at,
        Timer.fired_at.is_(None),
    )
    if await session.scalar(same.limit(1)) is None:
        session.add(Timer(run_id=run_id, case_id=case_id, kind=kind, due_at=due_at))


async def take_due(session: AsyncSession, run_id: UUID, now: datetime) -> list[Timer]:
    waiting = select(Timer).where(Timer.run_id == run_id, Timer.fired_at.is_(None), Timer.due_at <= now)
    due = list(await session.scalars(waiting))
    for timer in due:
        timer.fired_at = now
    return due
