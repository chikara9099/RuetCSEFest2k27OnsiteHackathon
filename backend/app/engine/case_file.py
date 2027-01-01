"""Reads everything we know about a case: once in the Brain's words, and once in the rule book's."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.answers.rule_cards import Proof, Rule
from app.city.clock import city_now
from app.contracts.brain import (
    CallerAnswer,
    CaseMessage,
    CaseView,
    Correction,
    HeldMoney,
    MoneyState,
    OtherCase,
    SentCode,
)
from app.contracts.city import CASH, Attachment, Bank, Customer, FreezeKind, FreezeStatus, Info
from app.contracts.engine import AskRequest
from app.db.tables import (
    Action,
    Case,
    CorrectionRow,
    DecisionRow,
    Evidence,
    File,
    FreezeRow,
    Message,
    MoneyEdgeRow,
    MoneyNodeRow,
    Run,
)
from app.engine.bank_facts import RENEW_BEFORE
from app.engine.requests import city_request
from app.engine.rulebook import rules_of_run
from app.engine.states import NEVER_HAPPENED, WAITING
from app.rules.next_step import Asked, Frozen, Item, Situation


@dataclass(frozen=True)
class CaseFile:
    """One consistent reading of the tables."""

    run: Run
    case: Case
    messages: Sequence[Message]
    evidence: Sequence[Evidence]
    files: Sequence[File]
    actions: Sequence[Action]
    freezes: Sequence[FreezeRow]
    rules: list[Rule]

    @property
    def now(self) -> datetime:
        return city_now(self.run)

    def asked(self) -> list[Asked]:
        return [
            Asked(
                request=city_request.validate_python(action.request),
                waiting=action.state in WAITING,
                accepted=(action.result or {}).get("status") == "ACCEPTED",
                refused=(action.result or {}).get("reason"),
            )
            for action in self.actions
            if action.result != NEVER_HAPPENED
        ]

    def situation(self, at: datetime | None = None) -> Situation:
        return Situation(
            at=at or self.now,
            rules=self.rules,
            evidence=[item for row in self.evidence if (item := _item(row))],
            asked=self.asked(),
            freezes=[
                Frozen(
                    freeze_id=f.city_freeze_id,
                    account_id=f.account_id,
                    amount=f.amount,
                    kind=FreezeKind(f.kind),
                    status=FreezeStatus(f.status),
                    renew_at=f.lapses_at - RENEW_BEFORE if f.lapses_at else None,
                )
                for f in self.freezes
            ],
        )


def _item(row: Evidence) -> Item | None:
    if row.kind == "FILE":
        return Item(row.evidence_id, Proof.POLICE_REPORT) if row.info == Info.POLICE_REPORT else None
    if row.kind == "APPROVAL":
        return Item(row.evidence_id, Proof.APPROVAL, row.account_id, row.amount or 0)
    return Item(row.evidence_id, Proof.STATEMENT) if row.kind == "STATEMENT" else None


async def read_case(session: AsyncSession, case_id: UUID) -> CaseFile | None:
    case = await session.get(Case, case_id)
    if case is None:  # it was joined with another case
        return None
    return CaseFile(
        run=await session.get_one(Run, case.run_id),
        case=case,
        messages=list(
            await session.scalars(
                select(Message).where(Message.case_id == case_id).order_by(Message.at, Message.created_at)
            )
        ),
        evidence=list(await session.scalars(select(Evidence).where(Evidence.case_id == case_id).order_by(Evidence.at))),
        files=list(await session.scalars(select(File).where(File.case_id == case_id))),
        actions=list(
            await session.scalars(select(Action).where(Action.case_id == case_id).order_by(Action.created_at))
        ),
        freezes=list(await session.scalars(select(FreezeRow).where(FreezeRow.case_id == case_id))),
        rules=await rules_of_run(session, case.run_id),
    )


# --- For the Brain ---------------------------------------------------------------


async def view_for_brain(session: AsyncSession, file: CaseFile) -> CaseView:
    return CaseView(
        id=file.case.id,
        now=file.now,
        run_ends_at=file.run.ends_at or file.now,
        messages=[
            CaseMessage(
                id=m.city_message_id,
                at=m.at,
                bank=Bank(m.bank),
                customer=Customer(id=m.customer_id, name=m.customer_name, accounts=m.customer_accounts),
                text=m.text,
                transfer_ref=m.transfer_ref,
                attachments=_attachments(file, m.city_message_id, None),
            )
            for m in file.messages
        ],
        answers=_answers(file),
        codes=[
            SentCode(account_id=a.request["account_id"], code=a.result["code"])
            for a in file.actions
            if a.type == "SEND_CODE" and a.result and "code" in a.result
        ],
        freezes=[
            HeldMoney(
                freeze_id=f.city_freeze_id,
                account_id=f.account_id,
                bank=Bank(f.bank),
                amount=f.amount,
                kind=FreezeKind(f.kind),
                status=FreezeStatus(f.status),
                since=_held_since(file, f.city_freeze_id),
            )
            for f in file.freezes
        ],
        other_cases=await _other_cases(session, file.case),
        corrections=await _corrections(session),
    )


def _held_since(file: CaseFile, freeze_id: str) -> datetime | None:
    """When the bank first accepted it. A renewal keeps the id, so the earliest answer counts."""
    mine = [a for a in file.actions if a.type == "REQUEST_FREEZE" and (a.result or {}).get("freeze_id") == freeze_id]
    return min((a.ready_at for a in mine if a.ready_at), default=None)


def _attachments(file: CaseFile, message_id: str | None, info: Info | None) -> list[Attachment]:
    ids = {e.evidence_id for e in file.evidence if e.kind == "FILE" and e.message_id == message_id and e.info == info}
    return [
        Attachment(
            id=f.city_file_id,
            name=f.name,
            content_type="application/pdf",
            url=f"/v1/runs/{file.run.city_run_id}/files/{f.city_file_id}",
        )
        for f in file.files
        if f.city_file_id in ids
    ]


def _answers(file: CaseFile) -> list[CallerAnswer]:
    """What came in, and then what we asked for and do not have."""
    first = file.messages[0].city_message_id if file.messages else None
    came = [e for e in file.evidence if e.kind == "STATEMENT" and e.info]
    answers = [
        CallerAnswer(
            info=Info(e.info or ""),
            message_id=e.message_id or first,
            status="AVAILABLE",
            evidence_id=e.evidence_id,
            text=e.text,
            attachments=_attachments(file, e.message_id, Info(e.info or "")),
        )
        for e in came
    ]
    have = {(a.info, a.message_id) for a in answers}
    for action in file.actions:
        request = city_request.validate_python(action.request)
        if not isinstance(request, AskRequest) or action.result == NEVER_HAPPENED:
            continue
        key = (request.info, request.message_id or first)
        if key in have:
            continue
        status: Literal["ASKED", "LATER", "NONE"] = "ASKED"
        if action.state not in WAITING:
            status = "LATER" if (action.result or {}).get("status") == "LATER" else "NONE"
        answers.append(CallerAnswer(info=key[0], message_id=key[1], status=status))
        have.add(key)
    return answers


async def _other_cases(session: AsyncSession, case: Case) -> list[OtherCase]:
    others = {
        c.id: c for c in await session.scalars(select(Case).where(Case.run_id == case.run_id, Case.id != case.id))
    }
    messages = list(await session.scalars(select(Message).where(Message.case_id.in_(others))))
    nodes = list(await session.scalars(select(MoneyNodeRow).where(MoneyNodeRow.case_id.in_(others))))
    edges = list(await session.scalars(select(MoneyEdgeRow).where(MoneyEdgeRow.case_id.in_(others))))
    victims = {(n.case_id, n.account_id) for n in nodes if n.state == MoneyState.VICTIM}

    def reported(case_id: UUID) -> list[str]:
        """What the caller quoted, and what the Brain found when they quoted nothing or too little."""
        quoted = [m.transfer_ref for m in messages if m.case_id == case_id and m.transfer_ref]
        found = [e.ref for e in edges if e.case_id == case_id and (case_id, e.from_account) in victims]
        return list(dict.fromkeys([*quoted, *found]))

    return [
        OtherCase(
            id=other.id,
            is_open=other.status == "OPEN",
            victim_accounts=[n.account_id for n in nodes if n.case_id == other.id and n.state == MoneyState.VICTIM],
            transfer_refs=reported(other.id),
            started_at=other.opened_at,
            accounts_on_path=[
                n.account_id
                for n in nodes
                if n.case_id == other.id and n.state != MoneyState.VICTIM and n.account_id != CASH
            ],
        )
        for other in others.values()
    ]


async def _corrections(session: AsyncSession) -> list[Correction]:
    rows = await session.execute(
        select(CorrectionRow, DecisionRow)
        .join(DecisionRow, DecisionRow.id == CorrectionRow.decision_id)
        .where(CorrectionRow.ignored_at.is_(None))
        .order_by(CorrectionRow.created_at)
    )
    return [
        Correction(
            id=correction.id,
            bank=Bank(correction.bank),
            verdict_was=decision.verdict,
            reason=correction.reason,
            signal_names=[s["name"] for s in decision.signals],
            decision_id=decision.id,
            officer=correction.user_id,
            points={s["name"]: s["points"] for s in decision.signals},
        )
        for correction, decision in rows
    ]
