"""A Brain without judgement, for building the Engine. It believes everyone, so never deploy it for judging."""

from uuid import uuid5

from app.contracts.brain import (
    AskCaller,
    Assessment,
    CaseView,
    CloseCase,
    Decision,
    Goal,
    HoldMoney,
    Reply,
    Verdict,
)
from app.contracts.city import CASH, Bank, CityReader, FreezeStatus, Info, Outcome


async def assess(case: CaseView, city: CityReader) -> Assessment:
    message = case.messages[0]
    transfer = await city.transfer(message.transfer_ref) if message.transfer_ref else None
    if transfer is None or transfer.to_account == CASH or transfer.to_bank is None:
        return Assessment(goals=[Reply(message_id=message.id, text="We received your message.")])

    account_id = transfer.to_account
    decision = Decision(
        id=uuid5(case.id, account_id),  # the same answer every time, as the loop expects
        subject=account_id,
        bank=Bank(transfer.to_bank),
        verdict=Verdict.HOLD,
        reason="Fake Brain: holds the quoted transfer without judging it.",
        evidence=[transfer.ref],
        confidence="low",
        unsure_about=["Everything. This is the fake Brain."],
    )
    goals: list[Goal] = [
        AskCaller(info=Info.HOW_IT_HAPPENED),
        HoldMoney(
            account_id=account_id,
            bank=Bank(transfer.to_bank),
            amount=transfer.amount,
            trace=[transfer.ref],
            urgency=1,
            decision_id=decision.id,
        ),
    ]
    if any(f.account_id == account_id and f.status == FreezeStatus.ACTIVE for f in case.freezes):
        goals.append(
            CloseCase(
                outcome=Outcome.RECOVERED,
                message_to_caller="The money is held.",
                report_to_bank="The reported transfer is frozen.",
                evidence=[transfer.ref],
            )
        )
    return Assessment(goals=goals, decisions=[decision])
