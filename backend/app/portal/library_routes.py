"""The bank documents, read only. A bank sees its own and the City's."""

from typing import Any

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import Select, select

from app.db.session import new_session
from app.db.tables import Document
from app.portal.auth import Reader
from app.portal.case_routes import pdf
from app.portal.shapes import BankDocument, DocumentRow, Me

CITY = "CITY"
router = APIRouter(prefix="/documents")


def _visible(me: Me, *columns: Any) -> Select:
    question = select(*columns)
    return question if me.is_admin else question.where(Document.issuer.in_([me.bank, CITY]))


# Without the PDF itself: a list of 97 documents is asked for often.
ROW = (
    Document.id,
    Document.issuer,
    Document.title,
    Document.issued,
    Document.effective,
    Document.replaces,
    Document.summary,
    Document.pdf.is_not(None).label("has_pdf"),
)


@router.get("")
async def documents(me: Reader) -> list[DocumentRow]:
    async with new_session() as session:
        rows = await session.execute(_visible(me, *ROW).order_by(Document.issuer, Document.id))
        return [DocumentRow.model_validate(dict(row)) for row in rows.mappings()]


@router.get("/{document_id}")
async def document(me: Reader, document_id: str) -> BankDocument:
    async with new_session() as session:
        found = await session.execute(_visible(me, *ROW, Document.text).where(Document.id == document_id))
        if row := found.mappings().first():
            return BankDocument.model_validate(dict(row))
    raise HTTPException(404, "This document is not in your library.")


@router.get("/{document_id}/pdf")
async def document_pdf(me: Reader, document_id: str) -> Response:
    async with new_session() as session:
        if content := await session.scalar(_visible(me, Document.pdf).where(Document.id == document_id)):
            return pdf(content)
    raise HTTPException(404, "This document has no PDF in your library.")
