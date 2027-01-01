"""Saves what the Brain thinks. It is asked again after every event, so only what changed becomes a new step."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.brain import Assessment, MoneyMap, MoneyState
from app.contracts.city import bank_of
from app.db.steps import StepKind, record_step
from app.db.tables import CaseLink, DecisionRow, MoneyEdgeRow, MoneyNodeRow, Step
from app.engine.case_file import CaseFile

VERDICTS = {
    "hold": "Decided to hold the money",
    "do_not_hold": "Decided not to hold the money",
    "release": "Decided to release the money",
    "keep_frozen": "Decided to keep the money frozen",
    "answer": "Decided to answer",
    "refuse": "Decided to refuse the request",
}

WITHOUT_MONEY = {  # the summary of a case with no money to follow. Like `summarise`, it tells nothing about the caller
    "hold": "A customer reported a theft.",
    "do_not_hold": "A customer reported a theft, but we found no payment to follow.",
    "release": "A customer asked us to end a freeze. It was a mistake, so we end it.",
    "keep_frozen": "A customer asked us to end a freeze, but the records do not support it.",
    "answer": "A customer wrote, and a reply was enough.",
    "refuse": "A customer asked for something that we may not do or tell.",
}


async def save_opinion(session: AsyncSession, file: CaseFile, opinion: Assessment) -> None:
    case_id, now = file.case.id, file.now
    for decision in opinion.decisions:
        before = await session.get(DecisionRow, decision.id)
        values = decision.model_dump(mode="json", exclude={"id"})
        changed = before is None or before.verdict != decision.verdict.value or before.score != decision.score
        if before is None:
            session.add(DecisionRow(id=decision.id, case_id=case_id, at=now, **values))
            await session.flush()
        else:
            for name, value in values.items():
                setattr(before, name, value)
            if changed:
                before.at = now
        if changed:
            record_step(
                session, case_id, StepKind.DECISION, VERDICTS[decision.verdict], at=now, reason=decision.reason,
                result="" if decision.score is None else f"Score {decision.score}", documents=decision.documents,
                evidence=decision.evidence, decision_id=decision.id,
                account_id=decision.subject if bank_of(decision.subject) else None, bank=decision.bank.value,
            )  # fmt: skip
    await _save_money_map(session, case_id, opinion.money_map)
    for other, account in opinion.linked_cases.items():
        link = insert(CaseLink).values(case_id=case_id, other_case_id=other, account_id=account)
        await session.execute(link.on_conflict_do_nothing())
    if opinion.money_map.nodes:
        file.case.summary = summarise(opinion.money_map)
    elif opinion.decisions and not file.case.summary:
        file.case.summary = WITHOUT_MONEY[opinion.decisions[0].verdict]


async def _save_money_map(session: AsyncSession, case_id: UUID, money: MoneyMap) -> None:
    """An empty map means that the Brain had nothing to say, not that the money is gone."""
    if not money.nodes:
        return
    await session.execute(delete(MoneyNodeRow).where(MoneyNodeRow.case_id == case_id))
    await session.execute(delete(MoneyEdgeRow).where(MoneyEdgeRow.case_id == case_id))
    session.add_all(MoneyNodeRow(case_id=case_id, **n.model_dump(mode="json")) for n in money.nodes)
    session.add_all(MoneyEdgeRow(case_id=case_id, **e.model_dump()) for e in money.edges)


def summarise(money: MoneyMap) -> str:
    """Every bank on the path reads this, so it names no person, no account and nothing the caller wrote."""

    def total(state: MoneyState) -> int:
        return sum(n.stolen_amount for n in money.nodes if n.state == state)

    banks = sorted({n.bank for n in money.nodes if n.bank and n.state not in {MoneyState.VICTIM}})
    first = f"{total(MoneyState.VICTIM):,} Tk was reported lost"
    first += f" and was traced to {', '.join(banks)}." if banks else "."
    parts = [
        f"{amount:,} Tk {words}"
        for state, words in (
            (MoneyState.HELD, "is held"),
            (MoneyState.FREE, "is not held"),
            (MoneyState.CASHED, "was taken out as cash"),
            (MoneyState.SPENT, "reached an honest shop"),
        )
        if (amount := total(state))
    ]
    return f"{first} {', '.join(parts)}." if parts else first


async def step_once(
    session: AsyncSession, file: CaseFile, kind: StepKind, title: str, reason: str, account: str | None
) -> None:
    """For things that stay true for a while, such as waiting for a police report."""
    same = select(Step.id).where(Step.case_id == file.case.id, Step.title == title, Step.reason == reason)
    if await session.scalar(same.limit(1)) is None:
        record_step(session, file.case.id, kind, title, at=file.now, reason=reason, account_id=account)
