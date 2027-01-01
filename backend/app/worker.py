"""The worker process: Engine + Brain. Killing it at any moment must lose nothing."""

import asyncio

import structlog

from app.config import get_settings
from app.engine.loop import run_forever
from app.logs import set_up_logs

log = structlog.get_logger()

if __name__ == "__main__":
    set_up_logs()
    log.info("worker started", brain=get_settings().brain)
    asyncio.run(run_forever())
