from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID

import pytest

from app.answers.load_library import KNOWLEDGE
from app.answers.rule_cards import Proof, read_rules
from app.contracts.brain import HoldMoney, LiftFreeze
from app.contracts.city import Bank, FreezeKind, FreezeStatus
from app.contracts.engine import ConfirmRequest, EscalateRequest, FreezeRequest, Impossible, ReleaseRequest, Send, Wait
from app.rules.next_step import Asked, Frozen, Item, Situation, next_step

EVENING = datetime.fromisoformat("2027-01-01T23:00:00+06:00")
NOW = Situation(at=EVENING, rules=read_rules(KNOWLEDGE / "rules"))
STATEMENT, POLICE = Item("ST-1", Proof.STATEMENT), Item("F-1", Proof.POLICE_REPORT)
PREFIX = {Bank.BCB: "BC-1", Bank.DOEL: "DW-1", Bank.NEON: "NB-1", Bank.OHB: "OH-1", Bank.SKY: "SK-1"}


def goal(bank: Bank, amount: int) -> HoldMoney:
    return HoldMoney(
        account_id=PREFIX[bank], bank=bank, amount=amount, trace=["TX-1"], urgency=1, decision_id=UUID(int=1)
    )


def freeze_request(step: object) -> FreezeRequest:
    assert isinstance(step, Send) and isinstance(step.request, FreezeRequest), step
    return step.request


def frozen(kind: FreezeKind, amount: int, **more: object) -> Frozen:
    return replace(Frozen("FZ-1", "NB-1", amount, kind, FreezeStatus.ACTIVE), **more)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("time", "channel"), [("23:29", None), ("23:30", "NIGHT"), ("00:10", "NIGHT"), ("05:59", "NIGHT"), ("06:00", None)]
)
def test_old_harbour_night_desk(time: str, channel: str | None) -> None:
    hour, minute = map(int, time.split(":"))
    now = replace(NOW, at=EVENING.replace(hour=hour, minute=minute))
    request = freeze_request(next_step(goal(Bank.OHB, 9_000), now))
    assert (request.channel, request.basis) == (channel, "OH-M05")
    assert "OH-1" in request.evidence


def test_neon_needs_more_above_25000() -> None:
    assert freeze_request(next_step(goal(Bank.NEON, 25_000), NOW)).basis == "NB-M03"
    assert isinstance(next_step(goal(Bank.NEON, 25_001), NOW), Wait)
    with_story = replace(NOW, evidence=[STATEMENT])
    assert freeze_request(next_step(goal(Bank.NEON, 25_001), with_story)).basis == "NB-C14"
    with_police = replace(NOW, evidence=[STATEMENT, POLICE])
    assert freeze_request(next_step(goal(Bank.NEON, 25_001), with_police)).basis == "NB-M03"


def test_doel_takes_50000_at_a_time() -> None:
    first = freeze_request(next_step(goal(Bank.DOEL, 50_001), NOW))
    assert first.amount == 50_000
    second = freeze_request(next_step(goal(Bank.DOEL, 50_001), replace(NOW, asked=[Asked(first, waiting=True)])))
    assert second.amount == 1


def test_byte_city_wants_approval_above_100000() -> None:
    assert freeze_request(next_step(goal(Bank.BCB, 100_000), NOW)).amount == 100_000
    step = next_step(goal(Bank.BCB, 100_001), NOW)
    assert isinstance(step, Send) and isinstance(step.request, EscalateRequest)
    assert isinstance(next_step(goal(Bank.BCB, 100_001), replace(NOW, asked=[Asked(step.request, waiting=True)])), Wait)
    approved = replace(NOW, evidence=[Item("AP-1", Proof.APPROVAL, "BC-1", 100_001)])
    assert "AP-1" in freeze_request(next_step(goal(Bank.BCB, 100_001), approved)).evidence
    too_small = replace(NOW, evidence=[Item("AP-1", Proof.APPROVAL, "BC-1", 100_000)])
    assert not isinstance(getattr(next_step(goal(Bank.BCB, 100_001), too_small), "request", None), FreezeRequest)


def test_byte_city_takes_one_accepted_request_only() -> None:
    first = freeze_request(next_step(goal(Bank.BCB, 5_000), NOW))
    held = Frozen("FZ-1", "BC-1", 5_000, FreezeKind.PERMANENT, FreezeStatus.ACTIVE)
    now = replace(NOW, asked=[Asked(first, accepted=True)], freezes=[held])
    assert next_step(goal(Bank.BCB, 5_000), now) is None
    assert isinstance(next_step(goal(Bank.BCB, 8_000), now), Impossible)


def test_the_same_refused_request_is_never_repeated() -> None:
    first = freeze_request(next_step(goal(Bank.NEON, 9_000), NOW))
    refused = replace(NOW, asked=[Asked(first, refused="EVIDENCE_MISSING")])
    retry = next_step(goal(Bank.NEON, 9_000), refused)
    assert isinstance(retry, Wait | Impossible)
    assert isinstance(next_step(goal(Bank.NEON, 9_000), replace(refused, evidence=[STATEMENT])), Send)


def test_a_temporary_freeze_is_confirmed_or_renewed() -> None:
    due = EVENING + timedelta(minutes=10)
    now = replace(NOW, evidence=[STATEMENT], freezes=[frozen(FreezeKind.TEMPORARY, 40_000, renew_at=due)])
    assert isinstance(next_step(goal(Bank.NEON, 40_000), now), Wait)
    assert freeze_request(next_step(goal(Bank.NEON, 40_000), replace(now, at=due))).amount == 40_000
    step = next_step(goal(Bank.NEON, 40_000), replace(now, evidence=[STATEMENT, POLICE]))
    assert isinstance(step, Send) and isinstance(step.request, ConfirmRequest)


def test_money_that_is_held_needs_nothing() -> None:
    assert next_step(goal(Bank.NEON, 9_000), replace(NOW, freezes=[frozen(FreezeKind.PERMANENT, 9_000)])) is None


def test_a_release_waits_for_its_proof() -> None:
    lift = LiftFreeze(freeze_id="FZ-1", account_id="NB-1", bank=Bank.NEON, reason="A salary.", decision_id=UUID(int=1))
    assert isinstance(next_step(lift, NOW), Wait)
    step = next_step(lift, replace(NOW, evidence=[STATEMENT]))
    assert isinstance(step, Send) and isinstance(step.request, ReleaseRequest)
