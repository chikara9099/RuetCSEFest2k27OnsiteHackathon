"""The admin panel: banks, activity, failures and LLM cost across all banks."""

from collections import Counter
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.city import Bank
from app.db.session import new_session
from app.db.tables import AuditLog, BankAccess, Case, CorrectionRow, DecisionRow, LlmCall, Step, User
from app.portal.auth import Admin
from app.portal.case_routes import RunId
from app.portal.records import pick_run, read_records, time_of
from app.portal.shapes import (
    ActivityItem,
    BankRow,
    CaseCost,
    CorrectionRowView,
    CostLine,
    Costs,
    LearnInput,
    Me,
    Money,
    Officer,
    Overview,
)
from app.portal.view_case import view_row

NEWEST = 200
router = APIRouter(prefix="/admin")


async def _failures(session: AsyncSession, run_id: UUID) -> Counter[str | None]:
    """Failed steps for each bank. None counts those that belong to no bank."""
    question = select(Step.bank, func.count()).join(Case).where(Case.run_id == run_id, Step.failed).group_by(Step.bank)
    return Counter({bank: count for bank, count in await session.execute(question)})


@router.get("/overview")
async def overview(me: Admin, run_id: RunId = None) -> Overview:
    async with new_session() as session:
        run = await pick_run(session, run_id)
        records = await read_records(session, Case.run_id == run.id) if run else []
        failures = await _failures(session, run.id) if run else Counter()
    rows = [row for record in records if run and (row := view_row(record, me, time_of(run)))]
    return Overview(
        open_cases=sum(row.status == "OPEN" for row in rows),
        urgent_cases=sum(bool(row.urgent) for row in rows),
        unsure_cases=sum(bool(row.unsure) for row in rows),
        closed_cases=sum(row.status != "OPEN" for row in rows),
        money=Money(**{name: sum(getattr(row.money, name) for row in rows) for name in Money.model_fields}),
        llm_cost_usd=sum(row.llm_cost_usd for row in rows),
        failures=failures.total(),
    )


@router.get("/banks")
async def banks(me: Admin, run_id: RunId = None) -> list[BankRow]:
    async with new_session() as session:
        run = await pick_run(session, run_id)
        records = await read_records(session, Case.run_id == run.id) if run else []
        failures = await _failures(session, run.id) if run else Counter()
        access = {bank.id: bank for bank in await session.scalars(select(BankAccess))}
        officers = {u.bank: u for u in await session.scalars(select(User).order_by(User.created_at.desc())) if u.bank}
    touched = Counter(
        bank for r in records for bank in {item.bank for item in (*r.messages, *r.nodes, *r.freezes)} if bank
    )
    return [
        BankRow(
            id=bank.id,
            name=bank.name,
            status=bank.status,
            connected=run is not None and bank.id in run.connected_banks,
            officer=Officer(name=who.name, email=who.email) if (who := officers.get(bank.id)) else None,
            cases=touched[bank.id],
            failures=failures[bank.id],
        )
        for name in Bank
        if (bank := access.get(name.value))
    ]


async def _set_status(me: Me, bank_id: Bank, status: str) -> None:
    """It opens or closes the portal only. The worker never reads this status."""
    async with new_session() as session, session.begin():
        bank = await session.get(BankAccess, bank_id.value, with_for_update=True)
        if bank is None or bank.status == "NOT_SIGNED_UP":
            raise HTTPException(409, "This bank has not signed up yet.")
        session.add(
            AuditLog(user_id=me.id, bank=bank.id, what=status.lower(), details={"before": bank.status, "after": status})
        )
        bank.status = status


@router.post("/banks/{bank_id}/approve", status_code=204)
async def approve(me: Admin, bank_id: Bank) -> None:
    await _set_status(me, bank_id, "APPROVED")


@router.post("/banks/{bank_id}/suspend", status_code=204)
async def suspend(me: Admin, bank_id: Bank) -> None:
    await _set_status(me, bank_id, "SUSPENDED")


@router.get("/corrections")
async def corrections(me: Admin) -> list[CorrectionRowView]:
    """What the system learns from, and who said it."""
    question = (
        select(CorrectionRow, DecisionRow, User.name)
        .join(DecisionRow, DecisionRow.id == CorrectionRow.decision_id)
        .join(User, User.id == CorrectionRow.user_id)
        .order_by(CorrectionRow.created_at.desc())
        .limit(NEWEST)
    )
    async with new_session() as session:
        rows = (await session.execute(question)).all()
    return [
        CorrectionRowView(
            id=row.id,
            bank=row.bank,
            officer=name,
            at=row.created_at,
            verdict_was=decision.verdict,
            signs=[s["name"] for s in decision.signals],
            reason=row.reason,
            learning=row.ignored_at is None,
        )
        for row, decision, name in rows
    ]


@router.put("/corrections/{correction_id}/learning", status_code=204)
async def learn_or_ignore(me: Admin, correction_id: UUID, choice: LearnInput) -> None:
    """The correction stays on record. We only stop (or start again) learning from it, from the next decision on."""
    async with new_session() as session, session.begin():
        row = await session.get(CorrectionRow, correction_id, with_for_update=True)
        if row is None:
            raise HTTPException(404, "This correction does not exist.")
        row.ignored_at = None if choice.learning else func.now()
        what = "learn from a correction" if choice.learning else "ignore a correction"
        session.add(AuditLog(user_id=me.id, bank=row.bank, what=what, details={"correction": str(row.id)}))


@router.get("/activity")
async def activity(me: Admin, run_id: RunId = None) -> list[ActivityItem]:
    """The newest steps, and every failure however old it is."""
    async with new_session() as session:
        run = await pick_run(session, run_id)
        if run is None:
            return []
        newest = (
            select(Step.id)
            .join(Case)
            .where(Case.run_id == run.id)
            .order_by(Step.at.desc(), Step.created_at.desc())
            .limit(NEWEST)
        )
        question = (
            select(Step, Case.city_case_id)
            .join(Case)
            .where(Case.run_id == run.id, or_(Step.failed, Step.id.in_(newest)))
            .order_by(Step.at.desc(), Step.created_at.desc())
        )
        return [
            ActivityItem(
                id=step.id,
                at=step.at,
                case_id=step.case_id,
                city_case_id=city_case_id,
                bank=step.bank,
                kind=step.kind,
                title=step.title,
                result="" if step.has_caller_words else step.result,
                failed=step.failed,
            )
            for step, city_case_id in (await session.execute(question))
        ]


@router.get("/costs")
async def costs(me: Admin, run_id: RunId = None) -> Costs:
    async with new_session() as session:
        run = await pick_run(session, run_id)
        question = (
            select(LlmCall.job, LlmCall.model, LlmCall.cost_usd, LlmCall.error, LlmCall.case_id)
            .join(Case)
            .where(Case.run_id == (run.id if run else None))
        )
        calls = (await session.execute(question)).all()
        cases = list(await session.scalars(select(Case).where(Case.run_id == (run.id if run else None))))

    def line(name: str, mine: list) -> CostLine:
        return CostLine(name=name, calls=len(mine), cost_usd=sum(float(c.cost_usd) for c in mine))

    def by(column: str) -> list[CostLine]:
        names = {getattr(call, column) for call in calls}
        lines = [line(name, [c for c in calls if getattr(c, column) == name]) for name in names]
        return sorted(lines, key=lambda one: -one.cost_usd)

    each = [(case, line("", [c for c in calls if c.case_id == case.id])) for case in cases]
    return Costs(
        total_usd=sum(float(c.cost_usd) for c in calls),
        calls=len(calls),
        failed_calls=sum(c.error is not None for c in calls),
        by_job=by("job"),
        by_model=by("model"),
        by_case=[
            CaseCost(
                case_id=case.id,
                city_case_id=case.city_case_id,
                summary=case.summary,
                calls=cost.calls,
                cost_usd=cost.cost_usd,
            )
            for case, cost in sorted(each, key=lambda pair: -pair[1].cost_usd)
        ],
    )
