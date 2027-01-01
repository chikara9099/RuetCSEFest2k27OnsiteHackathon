from datetime import datetime, timedelta

from app.brain.reported import Claim, pick_reported
from app.contracts.city import AccountTransfer

NOW = datetime.fromisoformat("2027-01-01T23:10:00+06:00")


def paid(ref: str, amount: int, to: str, minutes_ago: float = 5) -> AccountTransfer:
    return AccountTransfer(ref=ref, at=NOW - timedelta(minutes=minutes_ago), dir="OUT", amount=amount, other=to)


THREE = [paid("TX-A", 20_000, "P"), paid("TX-B", 22_000, "Q", 4), paid("TX-C", 18_000, "R", 3)]


def test_one_named_but_the_total_needs_three() -> None:
    assert set(pick_reported(THREE, NOW, "TX-A", Claim(amount=60_000)).refs) == {"TX-A", "TX-B", "TX-C"}


def test_taken_twice() -> None:
    assert set(pick_reported(THREE[:2], NOW, "TX-A", Claim(count=2)).refs) == {"TX-A", "TX-B"}


def test_an_exact_claim_leaves_other_payments_alone() -> None:
    result = pick_reported(THREE, NOW, "TX-A", Claim(amount=20_000))
    assert result.refs == ("TX-A",)
    assert set(result.also_possible) == {"TX-B", "TX-C"}


def test_without_a_claim_we_take_only_the_quoted_payment_and_mention_the_rest() -> None:
    result = pick_reported(THREE, NOW, "TX-A", Claim())
    assert result.refs == ("TX-A",)
    assert len(result.also_possible) == 2


def test_no_id_but_the_amount_fits() -> None:
    assert pick_reported(THREE, NOW, None, Claim(amount=18_000)).refs == ("TX-C",)


def test_no_id_and_several_unusual_payments_means_we_do_not_guess() -> None:
    assert pick_reported(THREE, NOW, None, Claim()).refs == ()


def test_a_payee_from_before_is_not_suspicious() -> None:
    history = [paid("TX-OLD", 9_000, "LANDLORD", 60 * 24 * 30), paid("TX-RENT", 9_000, "LANDLORD")]
    assert pick_reported(history, NOW, None, Claim(amount=9_000)).refs == ()


def test_money_we_cannot_find_is_reported_as_unexplained() -> None:
    result = pick_reported(THREE[:1], NOW, "TX-A", Claim(amount=60_000))
    assert result.refs == ("TX-A",)
    assert result.unexplained == 40_000
