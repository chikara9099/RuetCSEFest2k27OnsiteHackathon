"""Puts a message that started as its own case into the case it belongs to."""

from uuid import UUID

from sqlalchemy import delete, or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.client import CityClient
from app.db.tables import (
    Case,
    CaseLink,
    DecisionRow,
    Evidence,
    File,
    LlmCall,
    Message,
    MoneyEdgeRow,
    MoneyNodeRow,
    Step,
    Timer,
)
from app.engine.case_file import CaseFile


def may_join(file: CaseFile, other: Case | None) -> bool:
    """Only into an older open case, so that two cases can never join each other. A case that acted stays."""
    return (
        other is not None
        and other.run_id == file.case.run_id
        and other.status == "OPEN"
        and file.case.city_case_id is None
        and (other.opened_at, other.created_at) < (file.case.opened_at, file.case.created_at)
    )


async def join(session: AsyncSession, file: CaseFile, other: Case, city: CityClient) -> None:
    if other.city_case_id:
        for message in file.messages:
            await city.add_message(other.city_case_id, message.city_message_id)
    case_id: UUID = file.case.id
    for table in (Message, File, Evidence, DecisionRow, Step, LlmCall, Timer):
        await session.execute(update(table).where(table.case_id == case_id).values(case_id=other.id))
    for table in (MoneyNodeRow, MoneyEdgeRow):
        await session.execute(delete(table).where(table.case_id == case_id))
    await session.execute(delete(CaseLink).where(or_(CaseLink.case_id == case_id, CaseLink.other_case_id == case_id)))
    await session.execute(delete(Case).where(Case.id == case_id))
