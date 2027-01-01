"""The api process: saves events and serves the portal. It never does slow work."""

from fastapi import FastAPI
from sqlalchemy import text

from app.city.events import router as events_router
from app.config import get_settings
from app.db.session import get_engine
from app.logs import set_up_logs
from app.portal.routes import router as portal_router

set_up_logs()

# No redirects: for the city, a redirect does not count as an answer.
app = FastAPI(title="Golden Hour", redirect_slashes=False)
app.include_router(events_router)
app.include_router(portal_router, prefix="/api")


@app.get("/health")
async def health() -> dict[str, str]:
    async with get_engine().connect() as connection:
        await connection.execute(text("SELECT 1"))
    settings = get_settings()
    return {"status": "ok", "commit": settings.commit_sha, "brain": settings.brain}
