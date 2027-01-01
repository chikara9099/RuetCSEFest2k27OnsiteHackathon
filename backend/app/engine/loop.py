import asyncio


async def run_forever() -> None:
    """TODO(A): take waiting events and due timers from the database, and run the loop for their cases."""
    await asyncio.Event().wait()
