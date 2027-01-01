"""Reads what the worker saved about cases, whole runs at a time. What a reader may see of it: view_case.py."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.clock import city_now
from app.db.tables import (
    Case,
    CaseLink,
    CorrectionRow,
    DecisionRow,
    Evidence,
    File,
    FreezeRow,
    LlmCall,
    Message,
    MoneyEdgeRow,
    MoneyNodeRow,
    Run,
    Step,
    User,
)


@dataclass(frozen=True)
class CaseRecord:
    """Enough for a row in a list, and to decide whom the case concerns."""

    case: Case
    messages: Sequence[Message]
    decisions: Sequence[DecisionRow]
    freezes: Sequence[FreezeRow]
    nodes: Sequence[MoneyNodeRow]
    cost: float


@dataclass(frozen=True)
class FileRecord:
    message_id: str | None
    city_file_id: str
    name: str


@dataclass(frozen=True)
class CaseStory:
    """The rest of one case, for its own page."""

    edges: Sequence[MoneyEdgeRow]
    steps: Sequence[Step]
    files: Sequence[FileRecord]
    corrections: dict[UUID, tuple[CorrectionRow, str]]  # decision -> the correction and who wrote it
    used_reasons: dict[str, str]  # id of a correction -> what the officer wrote
    links: list[tuple[CaseRecord, str]] = field(default_factory=list)  # the other case, and the account we share


def time_of(run: Run) -> datetime | None:
    if run.status == "ENDED":
        return run.ends_at
    return city_now(run) if run.clock_city_at or run.starts_at else None


async def pick_run(session: AsyncSession, run_id: UUID | None) -> Run | None:
    if run_id:
        return await session.get(Run, run_id)
    return next(iter(await all_runs(session)), None)


async def all_runs(session: AsyncSession) -> list[Run]:
    """The judges' runs come before our own tests, and the newest comes first."""
    return list(await session.scalars(select(Run).order_by(Run.is_test, Run.created_at.desc())))


async def read_records(session: AsyncSession, which: ColumnElement[bool]) -> list[CaseRecord]:
    cases = list(await session.scalars(select(Case).where(which).order_by(Case.opened_at.desc(), Case.id)))
    ids = [case.id for case in cases]

    async def of(table: Any, *order: Any) -> defaultdict[UUID, list[Any]]:
        groups: defaultdict[UUID, list[Any]] = defaultdict(list)
        for row in await session.scalars(select(table).where(table.case_id.in_(ids)).order_by(*order)):
            groups[row.case_id].append(row)
        return groups

    messages = await of(Message, Message.at, Message.created_at)
    decisions = await of(DecisionRow, DecisionRow.at, DecisionRow.created_at)
    freezes = await of(FreezeRow, FreezeRow.created_at)
    nodes = await of(MoneyNodeRow, MoneyNodeRow.created_at)
    spent = (
        select(LlmCall.case_id, func.sum(LlmCall.cost_usd)).where(LlmCall.case_id.in_(ids)).group_by(LlmCall.case_id)
    )
    costs = {case_id: float(cost) for case_id, cost in (await session.execute(spent))}
    return [
        CaseRecord(c, messages[c.id], decisions[c.id], freezes[c.id], nodes[c.id], costs.get(c.id, 0.0))  # type: ignore[arg-type]
        for c in cases
    ]


async def files_of(session: AsyncSession, case_id: UUID) -> list[FileRecord]:
    """Without the PDF itself. A file belongs to the caller who sent it."""
    question = (
        select(Evidence.message_id, File.city_file_id, File.name)
        .join(File, (File.case_id == Evidence.case_id) & (File.city_file_id == Evidence.evidence_id))
        .where(Evidence.case_id == case_id, Evidence.kind == "FILE")
        .order_by(Evidence.at)
    )
    return [FileRecord(*row) for row in (await session.execute(question))]


async def read_story(session: AsyncSession, record: CaseRecord) -> CaseStory:
    case_id, decisions = record.case.id, [d.id for d in record.decisions]
    edges = await session.scalars(select(MoneyEdgeRow).where(MoneyEdgeRow.case_id == case_id).order_by(MoneyEdgeRow.at))
    steps = await session.scalars(select(Step).where(Step.case_id == case_id).order_by(Step.at, Step.created_at))
    given = await session.execute(
        select(CorrectionRow, User.name)
        .join(User, User.id == CorrectionRow.user_id)
        .where(CorrectionRow.decision_id.in_(decisions))
    )
    used = {UUID(i) for d in record.decisions for i in d.corrections_used}
    reasons = await session.execute(select(CorrectionRow.id, CorrectionRow.reason).where(CorrectionRow.id.in_(used)))
    links = list(
        await session.scalars(
            select(CaseLink).where(or_(CaseLink.case_id == case_id, CaseLink.other_case_id == case_id))
        )
    )
    # A link is written by the case that noticed it, but it is true for both.
    shared = {(l.other_case_id if l.case_id == case_id else l.case_id): l.account_id for l in links}  # noqa: E741
    others = await read_records(session, Case.id.in_(shared)) if shared else []
    return CaseStory(
        edges=list(edges),
        steps=list(steps),
        files=await files_of(session, case_id),
        corrections={row.decision_id: (row, name) for row, name in given},
        used_reasons={str(i): reason for i, reason in reasons},
        links=[(other, shared[other.case.id]) for other in others],
    )
