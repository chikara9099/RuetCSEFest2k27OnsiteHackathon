from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


def new_session() -> AsyncSession:
    """Use as `async with new_session() as session, session.begin(): ...`, so work is saved whole or not at all."""
    return async_sessionmaker(get_engine(), expire_on_commit=False)()
