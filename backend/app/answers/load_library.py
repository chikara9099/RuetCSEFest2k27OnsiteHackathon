"""Loads the bank documents and the rule cards: `python -m app.answers.load_library`. Safe to run again."""

import argparse
import asyncio
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import httpx
import pypdfium2
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.answers.rule_cards import Rule, missing_quotes, read_rules
from app.config import get_settings
from app.contracts.city import Attachment
from app.db.session import get_engine, new_session
from app.db.tables import Document, RuleCard

# The repository's folder on a laptop, and the mounted /knowledge in the container.
KNOWLEDGE = Path(__file__).resolve().parents[3] / "knowledge"
SECONDS_BETWEEN_CALLS = 0.12  # the city allows 10 document requests a second


class CityDocument(BaseModel):
    """A document as the city sends it: with `body`, or with a PDF behind `attachment`."""

    id: str
    issuer: str
    title: str
    issued: date | None = None
    effective: date | None = None
    replaces: str | None = None
    body: str | None = None
    attachment: Attachment | None = None


class DocumentPage(BaseModel):
    documents: list[CityDocument]
    total: int
    next: str | None


class LibraryError(Exception):
    """The library is not complete, so nothing was saved."""


async def _get(city: httpx.AsyncClient, path: str) -> httpx.Response:
    response = await city.get(path)
    response.raise_for_status()
    await asyncio.sleep(SECONDS_BETWEEN_CALLS)
    return response


async def _list_documents(city: httpx.AsyncClient) -> list[CityDocument]:
    found: list[CityDocument] = []
    path: str | None = "/v1/documents?limit=50"
    total = 0
    while path:
        page = DocumentPage.model_validate_json((await _get(city, path)).content)
        found += page.documents
        total, path = page.total, page.next
    if not found or len({document.id for document in found}) != total:
        raise LibraryError(f"The city has {total} documents, but sent {len(found)}.")
    return found


def pdf_text(pdf: bytes) -> str:
    """Empty for a scan."""
    document = pypdfium2.PdfDocument(pdf)
    try:
        pages = [page.get_textpage().get_text_bounded() for page in document]
    finally:
        document.close()
    return "\n\n".join(pages).replace("\r\n", "\n").strip()


def _typed_text(document_id: str) -> str:
    """The text that a person typed from a scan. The id comes from outside, so it must name a file in this folder."""
    files = {file.stem: file for file in (KNOWLEDGE / "documents").glob("*.md")}
    if document_id not in files:
        raise LibraryError(f"{document_id} is a scan. Type its text into knowledge/documents/{document_id}.md")
    return files[document_id].read_text(encoding="utf-8").strip()


async def fetch_documents(city: httpx.AsyncClient) -> list[Document]:
    documents: list[Document] = []
    for item in await _list_documents(city):
        pdf = (await _get(city, item.attachment.url)).content if item.attachment else None
        text = item.body or (pdf_text(pdf) if pdf else "") or _typed_text(item.id)
        documents.append(
            Document(
                id=item.id,
                issuer=item.issuer,
                title=item.title,
                issued=item.issued,
                effective=item.effective,
                replaces=item.replaces,
                text=text,
                pdf=pdf,
            )
        )
    return documents


async def save_library(session: AsyncSession, documents: Sequence[Document], rules: Sequence[Rule]) -> None:
    """Cards with a run_id belong to a rule change of that run, so they stay."""
    for document in documents:
        await session.merge(document)
    await session.execute(delete(RuleCard).where(RuleCard.run_id.is_(None)))
    session.add_all(
        RuleCard(document_id=rule.document, bank=rule.bank.value, rule=rule.model_dump(mode="json")) for rule in rules
    )


async def is_loaded() -> bool:
    """The library is saved whole or not at all, and it never changes."""
    async with new_session() as session:
        found = bool(await session.scalar(select(func.count()).select_from(Document)))
    await get_engine().dispose()
    return found


async def load_library() -> None:
    settings = get_settings()
    rules = read_rules(KNOWLEDGE / "rules")
    headers = {"Authorization": f"Bearer {settings.city_key.get_secret_value()}"}
    async with httpx.AsyncClient(base_url=settings.city_url, headers=headers, timeout=20) as city:
        documents = await fetch_documents(city)
    if missing := missing_quotes(rules, {document.id: document.text for document in documents}):
        raise LibraryError("\n".join(missing))
    async with new_session() as session, session.begin():
        await save_library(session, documents, rules)
    await get_engine().dispose()
    print(f"Saved {len(documents)} documents and {len(rules)} rule cards.")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--if-missing", action="store_true", help="do nothing if the documents are already there")
    if parser.parse_args().if_missing and await is_loaded():
        print("The documents are already there.")
        return
    await load_library()


if __name__ == "__main__":
    asyncio.run(main())
