"""The one way to write a case's timeline. Use it for every lookup, decision, request and failure."""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.city import bank_of
from app.db.tables import Step


class StepKind(StrEnum):
    MESSAGE = "message"
    LOOKUP = "lookup"
    READING = "reading"
    DECISION = "decision"
    REQUEST = "request"
    RESULT = "result"
    RULE = "rule"
    PROBLEM = "problem"
    CLOSE = "close"


def record_step(
    session: AsyncSession,
    case_id: UUID,
    kind: StepKind,
    title: str,
    *,
    at: datetime,
    reason: str = "",
    result: str = "",
    failed: bool = False,
    documents: Sequence[str] = (),
    evidence: Sequence[str] = (),
    account_id: str | None = None,
    bank: str | None = None,
    has_caller_words: bool = False,
    decision_id: UUID | None = None,
) -> None:
    """Saved together with the caller's transaction. Set has_caller_words when the text quotes the caller.

    `bank` follows from the account. Give it when there is no account, such as for a customer's message.
    """
    session.add(
        Step(
            case_id=case_id,
            kind=kind,
            title=title,
            at=at,
            reason=reason,
            result=result,
            failed=failed,
            documents=list(documents),
            evidence=list(evidence),
            account_id=account_id,
            bank=bank or bank_of(account_id),
            has_caller_words=has_caller_words,
            decision_id=decision_id,
        )
    )
