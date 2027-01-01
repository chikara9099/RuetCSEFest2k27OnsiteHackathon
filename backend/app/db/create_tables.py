"""Creates missing tables. It never changes an existing one: after a schema change, run `docker compose down -v`.

WARNING: that command deletes all records. Never use it on the server after the evaluation run.
"""

import asyncio

from app.db.session import get_engine
from app.db.tables import Base


async def create_tables() -> None:
    async with get_engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(create_tables())
