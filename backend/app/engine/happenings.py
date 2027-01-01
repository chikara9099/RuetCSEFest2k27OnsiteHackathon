"""Writes one event of the city into the case file, and says which cases must look again."""

from datetime import timedelta
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.client import CityClient, Refused
from app.city.clock import real_now
from app.contracts.city import (
    ActionResult,
    Bank,
    BankJoined,
    CallerUpdate,
    CityEvent,
    FreezeLapsed,
    FreezeStatus,
    MessageReceived,
    RuleChange,
    RunEnded,
    RunStarted,
    TransferSeen,
)
from app.db.steps import StepKind, record_step
from app.db.tables import Action, Case, Event, FreezeRow, Message, Run
from app.engine.bank_facts import saw_freeze_end
from app.engine.requests import city_request
from app.engine.results import apply_result, save_answer, save_files
from app.engine.rulebook import change_rule
from app.engine.timers import SWEEP_BEFORE_END, set_timer

log = structlog.get_logger()
LET_REQUEST_FINISH = timedelta(seconds=3)


class TooEarly(Exception):
    """The result came before we wrote down the request it belongs to. Try again in a moment."""


async def apply_event(session: AsyncSession, run: Run, row: Event, event: CityEvent, city: CityClient) -> set[UUID]:
    match event:
        case BankJoined():
            await _connect(run, event, city)
        case RunStarted():
            run.status = "RUNNING"
            await set_timer(session, run.id, None, "sweep", event.ends_at - SWEEP_BEFORE_END)
        case MessageReceived():
            return {await _new_message(session, run, event)}
        case ActionResult():
            return await _action_result(session, run, row, event, city)
        case CallerUpdate():
            return await _caller_update(session, run, event)
        case TransferSeen():
            return await _transfer_seen(session, run, event, city)
        case FreezeLapsed():
            return await _freeze_lapsed(session, run, event)
        case RuleChange():
            return await _rule_change(session, run, event)
        case RunEnded():
            run.status, run.ends_at = "ENDED", event.at
        case _:
            pass
    return set()


async def _connect(run: Run, event: BankJoined, city: CityClient) -> None:
    try:
        await city.connect(event.bank, event.token)
    except Refused as refusal:
        log.warning("bank not connected", run=run.city_run_id, bank=event.bank, reason=refusal.code)
        return
    run.connected_banks = sorted({*run.connected_banks, event.bank.value})


async def _new_message(session: AsyncSession, run: Run, event: MessageReceived) -> UUID:
    """Every message starts as its own case. The Brain decides whether it belongs to another one."""
    case = Case(run_id=run.id, opened_at=event.at)
    session.add(case)
    await session.flush()
    session.add(
        Message(
            run_id=run.id,
            case_id=case.id,
            city_message_id=event.id,
            at=event.at,
            bank=event.bank.value,
            customer_id=event.customer.id,
            customer_name=event.customer.name,
            customer_accounts=event.customer.accounts,
            text=event.text,
            transfer_ref=event.transfer_ref,
        )
    )
    await save_files(session, case, event.attachments, event.at, event.id)
    record_step(
        session, case.id, StepKind.MESSAGE, f"A customer of {event.bank} wrote", at=event.at, result=event.text,
        evidence=[event.transfer_ref] if event.transfer_ref else [], has_caller_words=True, bank=event.bank.value,
    )  # fmt: skip
    return case.id


async def _action_of(session: AsyncSession, run: Run, city_action_id: str) -> tuple[Action, Case] | None:
    question = (
        select(Action, Case).join(Case).where(Case.run_id == run.id, Action.city_action_id == city_action_id).limit(1)
    )
    found = (await session.execute(question)).first()
    return (found[0], found[1]) if found else None


async def _action_result(
    session: AsyncSession, run: Run, row: Event, event: ActionResult, city: CityClient
) -> set[UUID]:
    found = await _action_of(session, run, event.action_id)
    if found is None:
        if real_now() - row.created_at < LET_REQUEST_FINISH:
            raise TooEarly
        log.warning("result of an unknown action", run=run.city_run_id, action=event.action_id)
        return set()
    action, case = found
    await apply_result(
        session, case, action, city_request.validate_python(action.request), event.result, event.at, city
    )
    return {case.id}


async def _caller_update(session: AsyncSession, run: Run, event: CallerUpdate) -> set[UUID]:
    of_message = select(Case).join(Message, Message.case_id == Case.id)
    case = await session.scalar(of_message.where(Message.run_id == run.id, Message.city_message_id == event.message_id))
    if case is None:
        return set()
    await save_answer(session, case, event.info, event.message_id, event.model_dump(mode="json"), event.at)
    return {case.id}


async def _transfer_seen(session: AsyncSession, run: Run, event: TransferSeen, city: CityClient) -> set[UUID]:
    city.forget(event.account_id)
    found = await _action_of(session, run, event.action_id)
    if found is None:
        return set()
    amount, went = event.transfer["amount"], "left" if event.transfer["dir"] == "OUT" else "reached"
    record_step(
        session, found[1].id, StepKind.LOOKUP, f"{amount:,} Tk {went} {event.account_id} while we watched",
        at=event.at, evidence=[event.transfer["ref"]], account_id=event.account_id,
    )  # fmt: skip
    return {found[1].id}


async def _freeze(session: AsyncSession, run: Run, freeze_id: str) -> FreezeRow | None:
    return await session.scalar(
        select(FreezeRow).where(FreezeRow.run_id == run.id, FreezeRow.city_freeze_id == freeze_id)
    )


async def _freeze_lapsed(session: AsyncSession, run: Run, event: FreezeLapsed) -> set[UUID]:
    freeze = await _freeze(session, run, event.freeze_id)
    if freeze is None or freeze.case_id is None:
        return set()
    freeze.status, freeze.lapses_at = FreezeStatus.LAPSED.value, None
    last_accepted = await session.scalar(
        select(Action.ready_at)
        .where(Action.case_id == freeze.case_id, Action.result["freeze_id"].astext == event.freeze_id)
        .where(Action.type == "REQUEST_FREEZE", Action.ready_at.is_not(None))
        .order_by(Action.ready_at.desc())
        .limit(1)
    )
    if last_accepted:
        await saw_freeze_end(session, Bank(freeze.bank), last_accepted, event.at)
    record_step(
        session, freeze.case_id, StepKind.PROBLEM, f"The short freeze of {event.amount:,} Tk ended", at=event.at,
        reason="Nobody could confirm it in time, so the money is free again.", failed=True,
        account_id=event.account_id,
    )  # fmt: skip
    return {freeze.case_id}


async def _rule_change(session: AsyncSession, run: Run, event: RuleChange) -> set[UUID]:
    await change_rule(session, run.id, event)
    touched: set[UUID] = set()
    for item in event.freezes_under_review:
        freeze = await _freeze(session, run, item if isinstance(item, str) else item["freeze_id"])
        if freeze is None or freeze.case_id is None:
            continue
        freeze.status = FreezeStatus.UNDER_REVIEW.value
        touched.add(freeze.case_id)
        record_step(
            session, freeze.case_id, StepKind.RULE, f"{event.bank} changed its rule, so the freeze must be confirmed",
            at=event.at, reason=f"{event.document['id']} now applies.", documents=[str(event.document["id"])],
            account_id=freeze.account_id, bank=event.bank.value,
        )  # fmt: skip
    open_cases = select(Case.id).where(Case.run_id == run.id, Case.status == "OPEN")
    return touched | set(await session.scalars(open_cases))
