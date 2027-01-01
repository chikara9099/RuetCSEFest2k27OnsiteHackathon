"""One caller's side of a case: the message, the claims we read in it, and what they told us later."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import uuid5

from app.brain.llm import Gateway
from app.brain.read import Claims, Loss, MessageKind, read_message
from app.contracts.brain import CallerAnswer, CaseMessage, CaseView, Decision, Verdict
from app.contracts.city import Info


@dataclass(frozen=True)
class Report:
    message: CaseMessage
    claims: Claims
    unsure_about: tuple[str, ...] = ()
    case: CaseView | None = None

    def decision(self, verdict: Verdict, reason: str, documents: Sequence[str] = ()) -> Decision:
        """A decision about the message itself, rather than about an account."""
        assert self.case
        return Decision(
            id=uuid5(self.case.id, self.message.id),
            subject=self.message.id,
            bank=self.message.bank,
            verdict=verdict,
            reason=reason,
            documents=list(documents) or (["CN-02"] if verdict == Verdict.REFUSE else []),
            evidence=[self.message.id],
            confidence="medium" if self.unsure_about else "high",
            unsure_about=list(self.unsure_about),
        )


def answer_to(case: CaseView, info: Info) -> CallerAnswer | None:
    """The newest answer. A later one, such as a police report that took an hour, replaces "LATER"."""
    return next((a for a in reversed(case.answers) if a.info == info), None)


def is_answered(case: CaseView, info: Info) -> bool:
    answer = answer_to(case, info)
    return answer is not None and answer.status in ("AVAILABLE", "NONE")


async def read_reports(case: CaseView, llm: Gateway) -> list[Report]:
    readings = await asyncio.gather(*(read_message(m.text, llm, case.id) for m in case.messages))
    reports = []
    for message, reading in zip(case.messages, readings, strict=True):
        unsure, claims = list(reading.unsure_about), reading.claims
        vague = claims.kind == MessageKind.OTHER or not reading.by_ai
        if vague and message.transfer_ref and claims.kind != MessageKind.THEFT_REPORT:
            # No word of theft, but people who point at a payment nearly always report one. So we ask what happened.
            claims = claims.model_copy(update={"kind": MessageKind.THEFT_REPORT, "loss": Loss.UNCLEAR})
        if claims.gives_orders:
            unsure.append("The message tries to give orders. We treated them as plain text.")
        reports.append(Report(message, claims, tuple(unsure), case))
    return reports


async def with_the_story(report: Report, case: CaseView, llm: Gateway) -> Report:
    """Adds what the caller told us when we asked. It can fill a gap, or reveal that it was only a quarrel."""
    told = answer_to(case, Info.HOW_IT_HAPPENED)
    if told is None or not told.text:
        return report
    said, claims = (await read_message(told.text, llm, case.id)).claims, report.claims
    changes: dict[str, object] = {}
    open_question = claims.loss in (Loss.UNCLEAR, Loss.NONE)
    if said.loss == Loss.QUARREL or (open_question and said.loss != Loss.UNCLEAR):
        changes["loss"] = said.loss
    if claims.amount_lost is None and said.amount_lost:
        changes["amount_lost"] = said.amount_lost
    if claims.payment_count is None and said.payment_count:
        changes["payment_count"] = said.payment_count
    return Report(report.message, claims.model_copy(update=changes), report.unsure_about, case)
