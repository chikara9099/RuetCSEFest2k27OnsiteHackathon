"""The event API. The city calls it, and it must answer within 5 seconds. So it only saves: the worker does the work."""

from secrets import compare_digest
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from app.city.inbox import add_event, find_run
from app.config import get_settings
from app.contracts.city import CityEvent, ConnectionCheck
from app.db.session import new_session

router = APIRouter()


def check_key(authorization: str) -> None:
    key = get_settings().city_key.get_secret_value()
    if not key or not compare_digest(authorization.encode(), f"Bearer {key}".encode()):
        raise HTTPException(401, "Wrong or missing key")


@router.post("/events")
async def receive_event(event: CityEvent, authorization: Annotated[str, Header()] = "") -> dict[str, str]:
    """If saving fails, the city gets an error and sends the event again."""
    check_key(authorization)
    if not isinstance(event, ConnectionCheck):
        async with new_session() as session, session.begin():
            await add_event(session, await find_run(session, event), event)
    return {"status": "ok"}
