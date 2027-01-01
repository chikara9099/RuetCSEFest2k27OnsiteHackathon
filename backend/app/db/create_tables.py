"""Creates missing tables, and adds the columns that came later. It never removes anything, so records stay safe.

For any other schema change on a laptop, run `docker compose down -v`. WARNING: that deletes all records. Never use it
on the server.
"""

import asyncio

from sqlalchemy import text

from app.db.session import get_engine
from app.db.tables import Base

ADDED_LATER = (
    "ALTER TABLE steps ADD COLUMN IF NOT EXISTS bank TEXT",
    "ALTER TABLE corrections ADD COLUMN IF NOT EXISTS ignored_at TIMESTAMPTZ",
)


async def create_tables() -> None:
    async with get_engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        for change in ADDED_LATER:
            await connection.execute(text(change))
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(create_tables())
