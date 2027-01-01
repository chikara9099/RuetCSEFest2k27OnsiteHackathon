"""The city's time. It runs faster than ours, and its rules (such as a night desk) use its own time zone."""

from datetime import UTC, datetime, timedelta, timezone

from app.db.tables import Run

CITY_ZONE = timezone(timedelta(hours=6))


def real_now() -> datetime:
    return datetime.now(UTC)


def city_now(run: Run, real: datetime | None = None) -> datetime:
    """Before the clock starts, this is the last time we heard."""
    if run.clock_city_at is None or run.clock_real_at is None:
        return (run.starts_at or run.created_at).astimezone(CITY_ZONE)
    if not run.seconds_per_minute:
        return run.clock_city_at.astimezone(CITY_ZONE)
    passed = ((real or real_now()) - run.clock_real_at) * (60 / run.seconds_per_minute)
    now = run.clock_city_at + passed
    return (min(now, run.ends_at) if run.ends_at else now).astimezone(CITY_ZONE)


def hear_time(run: Run, city_at: datetime, real_at: datetime) -> None:
    """An event tells the time. It may have been delayed, so it can move our clock forward but never back."""
    if run.clock_city_at is None or city_at > city_now(run, real_at):
        run.clock_city_at, run.clock_real_at = city_at, real_at
