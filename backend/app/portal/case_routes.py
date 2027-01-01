"""Cases, freezes and callers' files, for officers and the admin."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BeforeValidator
from sqlalchemy import select

from app.db.session import new_session
from app.db.tables import Case, File, Run
from app.portal.auth import Reader
from app.portal.records import all_runs, files_of, pick_run, read_records, read_story, time_of
from app.portal.shapes import CaseDetail, CaseRow, Freeze, RunRow
from app.portal.view_case import view_case, view_freezes, view_row, viewer_of

# The page sends an empty run_id before it knows one. Then we take the run that matters most now.
RunId = Annotated[UUID | None, BeforeValidator(lambda value: value or None), Query()]
NOT_YOURS = "This case does not exist, or it does not concern your bank."

router = APIRouter()


@router.get("/runs")
async def runs(me: Reader) -> list[RunRow]:
    async with new_session() as session:
        return [
            RunRow(
                id=run.id,
                city_run_id=run.city_run_id,
                is_test=run.is_test,
                status=run.status,
                starts_at=run.starts_at,
                ends_at=run.ends_at,
                city_now=time_of(run),
                connected_banks=run.connected_banks,
            )
            for run in await all_runs(session)
        ]


@router.get("/cases")
async def cases(me: Reader, run_id: RunId = None) -> list[CaseRow]:
    async with new_session() as session:
        run = await pick_run(session, run_id)
        records = await read_records(session, Case.run_id == run.id) if run else []
        return [row for record in records if run and (row := view_row(record, me, time_of(run)))]


@router.get("/cases/{case_id}")
async def one_case(me: Reader, case_id: UUID) -> CaseDetail:
    async with new_session() as session:
        for record in await read_records(session, Case.id == case_id):
            run = await session.get_one(Run, record.case.run_id)
            # Look at the door before we read what is behind it.
            if viewer_of(record, me) and (
                detail := view_case(record, await read_story(session, record), me, time_of(run))
            ):
                return detail
    raise HTTPException(404, NOT_YOURS)


@router.get("/freezes")
async def freezes(me: Reader, run_id: RunId = None) -> list[Freeze]:
    async with new_session() as session:
        run = await pick_run(session, run_id)
        records = await read_records(session, Case.run_id == run.id) if run else []
        return [freeze for record in records for freeze in view_freezes(record, me)]


def pdf(content: bytes) -> Response:
    """Opened in a browser tab, so it must never be taken for a web page."""
    headers = {"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff", "Cache-Control": "private"}
    return Response(content, media_type="application/pdf", headers=headers)


@router.get("/files/{file_id}")
async def caller_file(me: Reader, file_id: str, case_id: UUID) -> Response:
    """Only the bank of the caller who sent it may open a file."""
    async with new_session() as session:
        for record in await read_records(session, Case.id == case_id):
            first = record.messages[0].city_message_id if record.messages else None
            mine = {m.city_message_id for m in record.messages if m.bank == me.bank}
            sent = {f.city_file_id for f in await files_of(session, case_id) if (f.message_id or first) in mine}
            content = await session.scalar(
                select(File.content).where(File.case_id == case_id, File.city_file_id == file_id)
            )
            if file_id in sent and content:
                return pdf(content)
    raise HTTPException(404, "This file does not exist, or it did not come from your customer.")
