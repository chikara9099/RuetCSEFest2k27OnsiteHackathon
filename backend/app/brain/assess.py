"""Looks at everything we know about a case and says what should be true, and why.

It never acts, and it may be called again at any moment: the same case gives the same answer. The Engine compares the
goals with what it already did and sends only what is missing.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from functools import cache
from uuid import UUID

from app.answers.answer_question import DatabaseShelf, Shelf, answer_question
from app.answers.rule_cards import Rule
from app.brain.extract_rule import extract_rule
from app.brain.llm import Gateway
from app.brain.llm.openai_caller import openai_caller
from app.brain.llm.store import DatabaseStore
from app.brain.read import MessageKind
from app.brain.release import assess_release
from app.brain.reports import Report, read_reports
from app.brain.theft import assess_theft
from app.brain.write import caller_text
from app.config import get_settings
from app.contracts.brain import Assessment, CaseView, Decision, Reply, Verdict
from app.contracts.city import Bank, CityReader


@cache
def _gateway() -> Gateway:
    return Gateway(openai_caller(get_settings().openai_api_key.get_secret_value()), DatabaseStore())


async def assess(case: CaseView, city: CityReader) -> Assessment:
    return await assess_with(_gateway(), case, city, DatabaseShelf())


async def read_rule(
    document_id: str, text: str, bank: Bank, before: Sequence[Rule], case_id: UUID | None
) -> list[Rule]:
    return await extract_rule(document_id, text, bank, before, _gateway(), case_id)


async def assess_with(llm: Gateway, case: CaseView, city: CityReader, shelf: Shelf | None = None) -> Assessment:
    reports = await read_reports(case, llm)
    kinds = [report.claims.kind for report in reports]
    if MessageKind.THEFT_REPORT in kinds:
        return await assess_theft(case, reports, city, llm)
    if MessageKind.RELEASE_REQUEST in kinds:
        return await assess_release(case, reports[kinds.index(MessageKind.RELEASE_REQUEST)], city)
    answers = await asyncio.gather(*(_answer(report, case, shelf, llm) for report in reports))
    return Assessment(goals=[reply for reply, _ in answers], decisions=[decision for _, decision in answers])


async def _answer(report: Report, case: CaseView, shelf: Shelf | None, llm: Gateway) -> tuple[Reply, Decision]:
    """Messages that need no case."""
    claims, message = report.claims, report.message
    if claims.about_someone_else:
        text, verdict, why = "relative", Verdict.REFUSE, "They ask about somebody else's account (CN-02, section 2.3)."
    elif claims.kind in (MessageKind.THANKS, MessageKind.SPAM):
        text, verdict, why = claims.kind.value, Verdict.ANSWER, "The message needs no work."
    elif shelf and (
        found := await answer_question(message.text, claims.language, message.bank, case.now, shelf, llm, case.id)
    ):
        notices = f" The bank's own notice: {', '.join(found.notices)}." if found.notices else ""
        why = f"It is an ordinary question, and the bank's papers answer it.{notices}"
        return Reply(message_id=message.id, text=found.text), report.decision(Verdict.ANSWER, why, found.documents)
    else:
        report = replace(report, unsure_about=(*report.unsure_about, "We found no sure answer in the bank's papers."))
        text, verdict, why = "question", Verdict.ANSWER, "It is an ordinary question."
    return Reply(message_id=message.id, text=caller_text(text, claims.language)), report.decision(verdict, why)
