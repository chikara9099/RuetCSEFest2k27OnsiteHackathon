"""What the result of an action changes in our records. Each function runs inside the caller's transaction."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.client import CityClient
from app.contracts.city import BANK_OF_PREFIX, Attachment, Bank, FreezeKind, FreezeStatus, Info
from app.contracts.engine import (
    AskRequest,
    CityRequest,
    CodeRequest,
    ConfirmRequest,
    EscalateRequest,
    FreezeRequest,
    ListRequest,
    ReleaseRequest,
    WatchRequest,
)
from app.db.steps import StepKind, record_step
from app.db.tables import Action, Case, Evidence, File, FreezeRow, Message
from app.engine.bank_facts import temporary_minutes
from app.engine.rulebook import rules_of_run
from app.engine.states import NEVER_HAPPENED, WAITING, State
from app.rules.next_step import LIVE


def bank_of(account_id: str) -> Bank:
    """Every account id starts with its bank's letters."""
    return BANK_OF_PREFIX[account_id.split("-")[0]]


async def save_evidence(
    session: AsyncSession, case_id: UUID, evidence_id: str, kind: str, at: datetime, **more: Any
) -> None:
    row = insert(Evidence).values(case_id=case_id, evidence_id=evidence_id, kind=kind, at=at, **({"text": ""} | more))
    await session.execute(row.on_conflict_do_nothing(index_elements=["case_id", "evidence_id"]))


async def save_files(
    session: AsyncSession,
    case: Case,
    attachments: Sequence[Attachment],
    at: datetime,
    message_id: str | None,
    info: Info | None = None,
) -> None:
    for item in attachments:
        row = insert(File).values(run_id=case.run_id, case_id=case.id, city_file_id=item.id, name=item.name)
        await session.execute(row.on_conflict_do_nothing(index_elements=["run_id", "city_file_id"]))
        await save_evidence(session, case.id, item.id, "FILE", at, info=info, message_id=message_id)


async def save_answer(
    session: AsyncSession, case: Case, info: Info, message_id: str | None, answer: dict[str, Any], at: datetime
) -> None:
    """Something a caller told us or sent us. It is a claim."""
    evidence_id, text = answer["evidence_id"], answer.get("text") or ""
    await save_evidence(session, case.id, evidence_id, "STATEMENT", at, info=info, message_id=message_id, text=text)
    files = [Attachment.model_validate(a) for a in answer.get("attachments") or []]
    await save_files(session, case, files, at, message_id, info)
    of_message = select(Message.bank).where(Message.run_id == case.run_id, Message.city_message_id == message_id)
    record_step(
        session,
        case.id,
        StepKind.RESULT,
        f"The caller answered: {info.replace('_', ' ').lower()}",
        at=at,
        result=text if info != Info.ONE_TIME_CODE else "",
        evidence=[evidence_id, *(f.id for f in files)],
        has_caller_words=True,
        bank=await session.scalar(of_message),
    )


async def apply_result(
    session: AsyncSession,
    case: Case,
    action: Action,
    request: CityRequest,
    result: dict[str, Any],
    at: datetime,
    city: CityClient,
) -> None:
    """Safe to call again: a finished action is left alone."""
    if action.state not in WAITING:
        return
    refused = result.get("status") in {"REJECTED", "REFUSED"}
    action.state = State.FAILED if refused else State.DONE
    action.result = result
    match request:
        case FreezeRequest():
            await _freeze_result(session, case, action, request, result, at)
        case ConfirmRequest() | ReleaseRequest():
            await _change_result(session, case, action, request, result, at, city)
        case EscalateRequest():
            await _approval_result(session, case, action, request, result, at)
        case AskRequest():
            await _ask_result(session, case, request, result, at)
        case CodeRequest():
            # The code and the phone stay in the action. An officer does not need them in the timeline.
            title = "A one-time code went to the phone on the account"
            record_step(session, case.id, StepKind.RESULT, title, at=at, account_id=request.account_id)
        case WatchRequest():
            title = f"Watching {request.account_id} for new transfers"
            record_step(session, case.id, StepKind.RESULT, title, at=at, account_id=request.account_id)
        case ListRequest():
            await match_lost_requests(session, case, result.get("requests") or [], at)


def _refusal(
    session: AsyncSession, case: Case, action: Action, title: str, account: str, reason: str, at: datetime
) -> None:
    record_step(
        session, case.id, StepKind.RESULT, title, at=at, result=reason, failed=True, account_id=account,
        decision_id=action.decision_id,
    )  # fmt: skip


async def _freeze_result(
    session: AsyncSession, case: Case, action: Action, request: FreezeRequest, result: dict[str, Any], at: datetime
) -> None:
    bank = bank_of(request.account_id)
    if result["status"] != "ACCEPTED":
        _refusal(session, case, action, f"{bank} refused to hold the money", request.account_id, result["reason"], at)
        return
    lapses_at = None
    if result["kind"] == FreezeKind.TEMPORARY:
        minutes = await temporary_minutes(session, bank, await rules_of_run(session, case.run_id))
        lapses_at = at + timedelta(minutes=minutes) if minutes else None
    values = {
        "case_id": case.id,
        "account_id": request.account_id,
        "bank": bank.value,
        "amount": request.amount,
        "kind": result["kind"],
        "status": FreezeStatus.ACTIVE.value,
        "basis": request.basis,
        "lapses_at": lapses_at,
    }
    row = insert(FreezeRow).values(run_id=case.run_id, city_freeze_id=result["freeze_id"], **values)
    await session.execute(row.on_conflict_do_update(index_elements=["run_id", "city_freeze_id"], set_=values))
    how = "for a short time" if result["kind"] == FreezeKind.TEMPORARY else "for good"
    again = " again" if result.get("renewed") else ""
    record_step(
        session, case.id, StepKind.RESULT, f"{bank} holds {request.amount:,} Tk{again} {how}", at=at,
        result=f"Freeze {result['freeze_id']}", documents=[request.basis], evidence=request.evidence,
        account_id=request.account_id, decision_id=action.decision_id,
    )  # fmt: skip


async def _change_result(
    session: AsyncSession,
    case: Case,
    action: Action,
    request: ConfirmRequest | ReleaseRequest,
    result: dict[str, Any],
    at: datetime,
    city: CityClient,
) -> None:
    """The bank's own record of the freeze decides, also after a refusal: an earlier try may have worked."""
    record = await city.freeze(request.freeze_id)
    values = {"amount": record.amount, "kind": record.kind.value, "status": record.status.value, "basis": record.basis}
    if record.kind == FreezeKind.PERMANENT or record.status not in LIVE:
        values["lapses_at"] = None
    bank = bank_of(record.account_id)
    row = insert(FreezeRow).values(
        run_id=case.run_id, case_id=case.id, city_freeze_id=record.freeze_id, account_id=record.account_id,
        bank=bank.value, **values,
    )  # fmt: skip
    await session.execute(row.on_conflict_do_update(index_elements=["run_id", "city_freeze_id"], set_=values))
    confirming = isinstance(request, ConfirmRequest)
    if result["status"] != "ACCEPTED":
        title = f"{bank} refused to {'make the freeze last' if confirming else 'release the money'}"
        _refusal(session, case, action, title, record.account_id, result["reason"], at)
        return
    title = (
        f"{bank} {'now holds' if confirming else 'released'} {record.amount:,} Tk{' for good' if confirming else ''}"
    )
    record_step(
        session, case.id, StepKind.RESULT, title, at=at, result=f"Freeze {record.freeze_id}",
        documents=[request.basis] if isinstance(request, ConfirmRequest) else [], evidence=request.evidence,
        account_id=record.account_id, decision_id=action.decision_id,
    )  # fmt: skip


async def _approval_result(
    session: AsyncSession, case: Case, action: Action, request: EscalateRequest, result: dict[str, Any], at: datetime
) -> None:
    bank = bank_of(request.account_id)
    if result["status"] != "APPROVED":
        reason = result.get("reason", "REFUSED")
        _refusal(session, case, action, f"{bank} did not approve the large freeze", request.account_id, reason, at)
        return
    await save_evidence(
        session, case.id, result["evidence_id"], "APPROVAL", at, account_id=request.account_id, amount=request.amount
    )
    record_step(
        session, case.id, StepKind.RESULT, f"{bank} approved a freeze of {request.amount:,} Tk", at=at,
        evidence=[result["evidence_id"]], account_id=request.account_id, decision_id=action.decision_id,
    )  # fmt: skip


async def _ask_result(
    session: AsyncSession, case: Case, request: AskRequest, result: dict[str, Any], at: datetime
) -> None:
    if result["status"] == "AVAILABLE":
        await save_answer(session, case, request.info, request.message_id, result, at)
        return
    what = request.info.replace("_", " ").lower()
    later = result["status"] == "LATER"
    title = f"The caller will send it later: {what}" if later else f"The caller does not have it: {what}"
    record_step(session, case.id, StepKind.RESULT, title, at=at)


async def match_lost_requests(session: AsyncSession, case: Case, listed: list[dict[str, Any]], at: datetime) -> None:
    """The bank's list tells what became of a freeze request whose answer was lost.

    Requests we know about are taken off the list first. What is left over can only be a lost one.
    """
    rows = await session.scalars(
        select(Action).where(Action.case_id == case.id, Action.type == "REQUEST_FREEZE").order_by(Action.created_at)
    )
    actions = [a for a in rows if a.result != NEVER_HAPPENED]
    lost = [a for a in actions if a.state == State.UNKNOWN or (a.state == State.SENT and a.city_action_id is None)]
    left = sorted(listed, key=lambda entry: datetime.fromisoformat(entry["sent_at"]))

    def take(action: Action) -> dict[str, Any] | None:
        same = [e for e in left if all(e[k] == action.request[k] for k in ("account_id", "amount", "basis"))]
        sent_at = action.sent_at or at
        best = min(same, key=lambda e: abs(datetime.fromisoformat(e["sent_at"]) - sent_at), default=None)
        if best is not None:
            left.remove(best)
        return best

    for action in actions:
        if action not in lost:
            take(action)
    for action in lost:
        entry = take(action)
        account = action.request["account_id"]
        if entry is None:
            action.state, action.result = State.FAILED, NEVER_HAPPENED
            title = "The bank never received the request, so it is safe to send it again"
            record_step(session, case.id, StepKind.RESULT, title, at=at, account_id=account)
        elif entry["status"] == "PENDING":
            action.state = State.SENT  # without a city id: we must look again
        else:
            action.state = State.DONE if entry["status"] == "ACCEPTED" else State.FAILED
            action.result = entry
            title = "The lost request had reached the bank"
            record_step(session, case.id, StepKind.RESULT, title, at=at, account_id=account)
            await _freeze_result(session, case, action, FreezeRequest.model_validate(action.request), entry, at)
