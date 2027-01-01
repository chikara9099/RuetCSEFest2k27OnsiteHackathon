from datetime import date, datetime, timedelta
from typing import Any
from uuid import uuid4

from hypothesis import given
from hypothesis import strategies as st

from app.brain.signals import Arrival, Facts, Level, Story, find_signals, level
from app.brain.suspects import collect_facts, decide
from app.brain.trace import trace
from app.contracts.brain import Signal, SignalGroup, Verdict
from app.contracts.city import Account, AccountTransfer, LimitedAccount, Transfer
from tests.test_trace import SmallCity, drain_through_helpers, pay

NOW = datetime.fromisoformat("2027-01-01T23:00:00+06:00")
PAST = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]


def account(name: str = "X", usual: int = 10_000, months: list[str] = PAST, **changes: Any) -> Account:
    monthly = [{"month": m, "in": usual, "out": usual, "count": 9} for m in months]
    record = dict(account_id=name, bank="NEON", type="PERSONAL", opened=date(2020, 1, 1), monthly=monthly)
    record |= dict(customer_id="C", owner="O", phone=f"phone of {name}", sim_changed=None, balance=0)
    return Account.model_validate(record | changes)


def line(ref: str, minute: float, amount: int, direction: str, other: str) -> AccountTransfer:
    at = NOW + timedelta(minutes=minute)
    return AccountTransfer.model_validate(dict(ref=ref, at=at, amount=amount, dir=direction, other=other))


def facts(who: Account, *extra: AccountTransfer, amount: int = 40_000, **changes: Any) -> Facts:
    history = [line("T1", 0, amount, "IN", "VICTIM"), *extra]
    values: dict[str, Any] = dict(story=Story.FITS) | changes
    return Facts(account=who, history=history, arrivals=[Arrival("T1", NOW, amount, "VICTIM")], **values)


def names(f: Facts) -> set[str]:
    return {s.name for s in find_signals(f)}


def test_a_sudden_large_sum_from_a_stranger_is_held() -> None:
    f = facts(account())
    assert names(f) == {"story_fits", "unusual_sum", "first_payment"}
    assert level(find_signals(f)) == Level.HOLD


def test_an_honest_shop_is_never_held_even_if_the_caller_sounds_convincing() -> None:
    shop = account(type="BUSINESS", usual=90_000)
    f = facts(shop, line("OLD", -60 * 24 * 40, 30_000, "IN", "VICTIM"))
    assert {"paid_before", "steady_shop"} <= names(f)
    assert level(find_signals(f), adjustment=2) == Level.NO


def test_paying_one_taka_in_advance_does_not_make_a_friend() -> None:
    f = facts(account(), line("OLD", -60 * 24 * 40, 1, "IN", "VICTIM"))
    assert "paid_before" not in names(f)


def test_spending_a_small_payment_quickly_is_normal_life() -> None:
    f = facts(account(usual=40_000), line("T2", 10, 3_000, "OUT", "SHOP"), amount=3_000)
    assert "passed_on" not in names(f)
    assert level(find_signals(f)) == Level.WATCH


def test_money_from_a_regular_payer_does_not_make_the_night_unusual() -> None:
    regular = [line("OLD", -60 * 24 * 40, 30_000, "IN", "EMPLOYER"), line("T2", 1, 30_000, "IN", "EMPLOYER")]
    f = facts(account(), *regular, amount=3_700)
    assert "unusual_sum" not in names(f)
    assert level(find_signals(f)) == Level.WATCH


def test_an_account_that_wakes_up_after_months() -> None:
    """The city leaves out silent months instead of sending zeros."""
    assert "woke_up" in names(facts(account(months=["2026-07", "2026-08"])))
    assert "woke_up" not in names(facts(account()))


def test_a_new_sim_alone_is_not_a_sign() -> None:
    lost_phone = account(usual=90_000, sim_changed=date(2026, 12, 31))
    f = facts(lost_phone, line("OLD", -60 * 24 * 40, 40_000, "IN", "VICTIM"))
    assert "new_sim" not in names(f)
    assert "new_sim" in names(facts(account(sim_changed=date(2026, 12, 31))))


signals = st.builds(
    Signal, name=st.just("s"), group=st.sampled_from(SignalGroup), points=st.integers(-3, 3), sentence=st.just(".")
)


@given(st.lists(signals), st.integers(-2, 2))
def test_one_group_of_signs_can_never_hold_money(found: list[Signal], adjustment: int) -> None:
    """Whatever the points, the story or the large model say."""
    groups = {s.group for s in found if s.points > 0 and s.group != SignalGroup.STORY}
    if len(groups) < 2:
        assert level(found, adjustment) != Level.HOLD


class CityOfStrangers(SmallCity):
    async def account(self, account_id: str) -> Account | LimitedAccount:
        return account(account_id, usual=50_000)


async def test_a_hundred_small_pieces_are_caught_at_both_ends() -> None:
    """100 helpers get 67 Taka each, after 1 Taka in advance to look familiar."""
    theft: Transfer = pay("T1", 0, 6_700, "VICTIM", "A")
    city = CityOfStrangers([theft, *drain_through_helpers(100, 67)])
    found = await collect_facts(await trace([theft], city), city, Story.FITS)
    decisions = [decide(uuid4(), f) for f in found]
    sender = next(f for f in found if f.account.account_id == "A")
    assert "split_up" in names(sender)
    assert len(decisions) == 101
    assert all(d.verdict == Verdict.HOLD for d in decisions)
