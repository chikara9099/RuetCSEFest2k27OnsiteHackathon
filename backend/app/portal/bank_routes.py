"""What only a bank's officer does: write notices, and say that a decision was wrong."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import new_session
from app.db.tables import CorrectionRow, DecisionRow, Notice
from app.portal.auth import BankOfficer
from app.portal.shapes import CorrectionInput, Me, NoticeInput, NoticeRow

router = APIRouter()


@router.get("/notices")
async def notices(me: BankOfficer) -> list[NoticeRow]:
    live = select(Notice).where(Notice.bank == me.bank, Notice.removed_at.is_(None))
    async with new_session() as session:
        rows = await session.scalars(live.order_by(Notice.created_at.desc()))
        return [NoticeRow(id=n.id, title=n.title, body=n.body, created_at=n.created_at) for n in rows]


async def _remove(session: AsyncSession, me: Me, notice_id: UUID) -> None:
    """The row stays, so that an answer we gave with it can still be explained."""
    notice = await session.get(Notice, notice_id, with_for_update=True)
    if notice is None or notice.bank != me.bank or notice.removed_at:
        raise HTTPException(404, "This notice no longer exists.")
    notice.removed_at = func.now()


@router.post("/notices", status_code=204)
async def add_notice(me: BankOfficer, notice: NoticeInput) -> None:
    async with new_session() as session, session.begin():
        session.add(Notice(bank=me.bank, title=notice.title, body=notice.body))


@router.put("/notices/{notice_id}", status_code=204)
async def replace_notice(me: BankOfficer, notice_id: UUID, notice: NoticeInput) -> None:
    async with new_session() as session, session.begin():
        await _remove(session, me, notice_id)
        session.add(Notice(bank=me.bank, title=notice.title, body=notice.body))


@router.delete("/notices/{notice_id}", status_code=204)
async def remove_notice(me: BankOfficer, notice_id: UUID) -> None:
    async with new_session() as session, session.begin():
        await _remove(session, me, notice_id)


@router.post("/decisions/{decision_id}/corrections", status_code=204)
async def correct(me: BankOfficer, decision_id: UUID, correction: CorrectionInput) -> None:
    async with new_session() as session, session.begin():
        decision = await session.get(DecisionRow, decision_id, with_for_update=True)
        if decision is None or decision.bank != me.bank:
            raise HTTPException(404, "This decision is not about your bank.")
        if await session.scalar(select(CorrectionRow.id).where(CorrectionRow.decision_id == decision_id)):
            raise HTTPException(409, "This decision was already corrected.")
        session.add(CorrectionRow(decision_id=decision_id, bank=me.bank, user_id=me.id, reason=correction.reason))
