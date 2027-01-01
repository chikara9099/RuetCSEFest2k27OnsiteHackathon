import os
from collections.abc import AsyncIterator, Iterator

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings, get_settings
from app.db import session as db
from app.db.tables import Base

TEST_DATABASE = os.environ.get("TEST_DATABASE", "golden_test")
_fresh: set[str] = set()  # databases whose tables we already made in this process


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Tests never use the real .env values: the environment wins over the file."""
    monkeypatch.setenv("CITY_KEY", "test-key")
    monkeypatch.setenv("BRAIN", "fake")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def database(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    """A separate database, so that a test can never touch real records."""
    url = make_url(Settings().database_url)
    admin = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with admin.connect() as connection:
            if not await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": TEST_DATABASE}
            ):
                await connection.execute(text(f'CREATE DATABASE "{TEST_DATABASE}"'))
    except (OSError, SQLAlchemyError) as problem:
        pytest.skip(f"no database: {type(problem).__name__}")
    finally:
        await admin.dispose()
    test_url = url.set(database=TEST_DATABASE).render_as_string(hide_password=False)
    monkeypatch.setenv("DATABASE_URL", test_url)
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    async with db.get_engine().begin() as connection:
        if TEST_DATABASE not in _fresh:  # a table may have changed since the last time
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)
            _fresh.add(TEST_DATABASE)
        tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
        await connection.execute(text(f"TRUNCATE {tables}"))
    yield
    await db.get_engine().dispose()
    db.get_engine.cache_clear()
