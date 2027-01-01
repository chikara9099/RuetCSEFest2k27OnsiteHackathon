"""Looks at everything we know about a case and says what should be true, and why.

It never acts, and it may be called again at any moment: the same case gives the same answer. The Engine compares the
goals with what it already did and sends only what is missing.
"""

from functools import cache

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
from app.contracts.city import CityReader


@cache
def _gateway() -> Gateway:
    return Gateway(openai_caller(get_settings().openai_api_key.get_secret_value()), DatabaseStore())


async def assess(case: CaseView, city: CityReader) -> Assessment:
    return await assess_with(_gateway(), case, city)


async def assess_with(llm: Gateway, case: CaseView, city: CityReader) -> Assessment:
    reports = await read_reports(case, llm)
    kinds = [report.claims.kind for report in reports]
    if MessageKind.THEFT_REPORT in kinds:
        return await assess_theft(case, reports, city, llm)
    if MessageKind.RELEASE_REQUEST in kinds:
        return await assess_release(case, reports[kinds.index(MessageKind.RELEASE_REQUEST)], city)
    answers = [_answer(report) for report in reports]
    return Assessment(goals=[reply for reply, _ in answers], decisions=[decision for _, decision in answers])


def _answer(report: Report) -> tuple[Reply, Decision]:
    """Messages that need no case."""
    claims, message = report.claims, report.message
    if claims.about_someone_else:
        text, verdict, why = "relative", Verdict.REFUSE, "They ask about somebody else's account (CN-02, section 2.3)."
    elif claims.kind in (MessageKind.THANKS, MessageKind.SPAM):
        text, verdict, why = claims.kind.value, Verdict.ANSWER, "The message needs no work."
    else:
        text, verdict, why = "question", Verdict.ANSWER, "It is an ordinary question."
    return Reply(message_id=message.id, text=caller_text(text, claims.language)), report.decision(verdict, why)
