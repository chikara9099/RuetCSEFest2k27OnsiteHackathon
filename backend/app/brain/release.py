"""Somebody wants frozen money back. Releasing needs more proof than freezing (CN-02, section 3).

Words never release money. We look at who paid the frozen money, and whether the past shows an honest reason:
a tutor whose pupil's father pays every month has one, and a "salary" from somebody who never paid before does not.
"""

import asyncio
from collections.abc import Sequence
from uuid import uuid5

from app.brain.read import Language
from app.brain.reports import Report, answer_to, is_answered
from app.brain.signals import Arrival, Facts, find_signals
from app.brain.write import caller_text
from app.contracts.brain import (
    AskCaller,
    Assessment,
    CaseView,
    CloseCase,
    Decision,
    Goal,
    LiftFreeze,
    Reply,
    Signal,
    SignalGroup,
    Verdict,
)
from app.contracts.city import Account, AccountTransfer, CityFreeze, CityReader, FreezeStatus, Info, Outcome

REGULAR = 2  # earlier payments, in different months
STANDING = (FreezeStatus.ACTIVE, FreezeStatus.UNDER_REVIEW)


def frozen_payment(freeze: CityFreeze, history: Sequence[AccountTransfer]) -> AccountTransfer | None:
    """The payment in that fits the frozen amount best. The newest one wins a tie."""
    enough = [line for line in history if line.dir == "IN" and line.amount >= freeze.amount]
    return min(enough, key=lambda line: (line.amount - freeze.amount, -line.at.timestamp()), default=None)


def regular_months(payment: AccountTransfer, history: Sequence[AccountTransfer]) -> int:
    """In how many earlier months did the same payer send between half and double this amount?"""
    this_time = f"{payment.at:%Y-%m-%d}"
    return len(
        {
            f"{line.at:%Y-%m}"
            for line in history
            if line.dir == "IN"
            and line.other is not None
            and line.other == payment.other
            and f"{line.at:%Y-%m-%d}" < this_time
            and payment.amount <= line.amount * 2
            and line.amount <= payment.amount * 2
        }
    )


def judge_freeze(
    case: CaseView, freeze: CityFreeze, account: Account, history: Sequence[AccountTransfer], stolen: bool
) -> tuple[Decision, AccountTransfer | None]:
    payment = frozen_payment(freeze, history)
    signals: list[Signal] = []
    honest = ""
    months = regular_months(payment, history) if payment else 0
    if payment:
        facts = Facts(
            account=account,
            history=history,
            arrivals=[Arrival(payment.ref, payment.at, payment.amount, payment.other or "")],
        )
        signals = find_signals(facts)
        if months >= REGULAR:
            honest = f"The same payer sent similar sums in {months} earlier months, so this is regular income."
        elif any(s.name == "steady_shop" for s in signals):
            honest = "It is a business with a steady history, and the frozen payment fits it."
    unsure: list[str] = []
    if honest:
        reason = f"The freeze was a mistake. {honest}"
        if stolen:
            unsure.append("Another case follows stolen money to this account.")
    elif payment is None:
        reason = "We can't find the payment that was frozen, so nothing supports a release."
        unsure.append("We don't know which payment was frozen.")
    else:
        reason = "The records do not show an honest source: this payer " + (
            f"sent a similar sum in only {months} earlier month." if months else "never sent a similar sum before."
        )
        if stolen:
            reason += " Another case follows stolen money to this account."
        else:
            unsure.append("It could be an honest single payment, such as a sale. The bank can ask for papers.")
    decision = Decision(
        id=uuid5(case.id, freeze.freeze_id),
        subject=freeze.freeze_id,
        bank=account.bank,
        verdict=Verdict.RELEASE if honest else Verdict.KEEP_FROZEN,
        reason=reason,
        score=None,
        signals=[s for s in signals if s.group != SignalGroup.STORY],
        documents=["CN-02", "CN-03"],
        evidence=[account.account_id, *([payment.ref] if payment else [])],
        confidence="medium" if unsure else "high",
        unsure_about=unsure,
    )
    return decision, payment


async def assess_release(case: CaseView, report: Report, city: CityReader) -> Assessment:
    message, language = report.message, report.claims.language
    if report.claims.about_someone_else:
        reply = Reply(message_id=message.id, text=caller_text("relative", language))
        why = "Only the owner may ask to release a freeze (CN-02, section 3)."
        return Assessment(goals=[reply], decisions=[report.decision(Verdict.REFUSE, why)])

    # The city tells us for certain who is writing, so the customer's own accounts pass the full check (CN-02).
    accounts = [
        a for a in await asyncio.gather(*map(city.account, message.customer.accounts)) if isinstance(a, Account)
    ]
    frozen = [(a, f) for a in accounts for f in a.freezes if f.status in STANDING]
    known = {f.freeze_id for _, f in frozen}
    for gone in case.freezes:  # a released freeze is no longer in the bank's record, but we still owe an answer
        if gone.status == FreezeStatus.RELEASED and gone.freeze_id not in known:
            old = CityFreeze(**gone.model_dump(exclude={"bank"}), basis="")
            frozen += [(a, old) for a in accounts if a.account_id == gone.account_id]
    if not frozen and answer_to(case, Info.SOURCE_OF_MONEY):
        return Assessment()  # there was a freeze when we asked, so our release just worked and its result is coming
    if not frozen:
        reply = Reply(message_id=message.id, text=caller_text("no_freeze", language))
        why = "There is no freeze on this customer's accounts."
        return Assessment(goals=[reply], decisions=[report.decision(Verdict.ANSWER, why)])

    goals: list[Goal] = [AskCaller(info=Info.SOURCE_OF_MONEY, message_id=message.id)]
    if not is_answered(case, Info.SOURCE_OF_MONEY):
        return Assessment(goals=goals)  # nobody is judged before they were heard
    if (answer := answer_to(case, Info.SOURCE_OF_MONEY)) and answer.status == "NONE":
        goals.append(AskCaller(info=Info.RECENT_ACTIVITY, message_id=message.id))  # the banks want some statement

    on_a_path = {name for other in case.other_cases for name in other.accounts_on_path}
    histories = dict(
        zip(
            (a.account_id for a in accounts),
            await asyncio.gather(*(city.transfers(a.account_id) for a in accounts)),
            strict=True,
        )
    )
    decisions = []
    for account, freeze in frozen:
        decision, payment = judge_freeze(
            case, freeze, account, histories[account.account_id], account.account_id in on_a_path
        )
        decisions.append(decision)
        if decision.verdict == Verdict.RELEASE:
            goals.append(
                LiftFreeze(
                    freeze_id=freeze.freeze_id,
                    account_id=account.account_id,
                    bank=account.bank,
                    reason=decision.reason,
                    trace=[payment.ref] if payment else [],
                    decision_id=decision.id,
                )
            )
    wrong = [d for d in decisions if d.verdict == Verdict.RELEASE]
    still_frozen = {f.freeze_id for _, f in frozen if f.status in STANDING}
    if not any(d.subject in still_frozen for d in wrong):  # every wrong freeze is gone, or there was none
        goals.append(_close(wrong, decisions, language))
    return Assessment(goals=goals, decisions=decisions)


def _close(wrong: list[Decision], decisions: list[Decision], language: Language) -> CloseCase:
    return CloseCase(
        outcome=Outcome.RELEASED if wrong else Outcome.RELEASE_REFUSED,
        message_to_caller=caller_text("released" if wrong else "release_refused", language),
        report_to_bank=" ".join(f"{d.subject}: {d.reason}" for d in decisions),
        evidence=sorted({e for d in decisions for e in d.evidence}),
    )
