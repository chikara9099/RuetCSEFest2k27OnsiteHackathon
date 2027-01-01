"""The worker process: Engine + Brain. Killing it at any moment must lose nothing."""

import asyncio

import structlog

from app.config import get_settings
from app.engine.loop import run_forever

log = structlog.get_logger()

if __name__ == "__main__":
    log.info("worker started", brain=get_settings().brain)
    asyncio.run(run_forever())
