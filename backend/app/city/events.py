"""The event API. The city calls it, and it must answer within 5 seconds."""

from secrets import compare_digest
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from app.config import get_settings
from app.contracts.city import CityEvent, ConnectionCheck

router = APIRouter()


def check_key(authorization: str) -> None:
    key = get_settings().city_key.get_secret_value()
    if not key or not compare_digest(authorization.encode(), f"Bearer {key}".encode()):
        raise HTTPException(401, "Wrong or missing key")


@router.post("/events")
async def receive_event(event: CityEvent, authorization: Annotated[str, Header()] = "") -> dict[str, str]:
    check_key(authorization)
    if isinstance(event, ConnectionCheck):
        return {"status": "ok"}
    # TODO(A): find or create the run, save the event (ignore a repeated one), NOTIFY the worker.
    # Until then we must not answer 200: that would tell the city that we kept the event.
    raise HTTPException(503, "Saving events is not built yet")
