from collections.abc import Sequence
from datetime import datetime, timedelta
from random import Random

from hypothesis import given
from hypothesis import strategies as st

from app.brain.trace import Frozen, Trail, follow, trace
from app.contracts.brain import MoneyState
from app.contracts.city import CASH, Account, AccountTransfer, LimitedAccount, Transfer

START = datetime.fromisoformat("2027-01-01T23:00:00+06:00")


def pay(ref: str, minute: int, amount: int, source: str, target: str) -> Transfer:
    at = START + timedelta(minutes=minute)
    return Transfer(ref=ref, at=at, amount=amount, from_account=source, to_account=target, to_bank="NEON")


def where(trail: Trail) -> dict[str, tuple[MoneyState, int]]:
    return {n.account_id: (n.state, n.stolen_amount) for n in trail.money_map.nodes}


THEFT = pay("T1", 0, 85_000, "VICTIM", "A")


def test_money_that_splits_is_followed_to_both_ends() -> None:
    trail = follow([THEFT], [pay("T2", 3, 50_000, "A", "B"), pay("T3", 4, 35_000, "A", "C")])
    assert where(trail) == {
        "VICTIM": (MoneyState.VICTIM, 85_000),
        "A": (MoneyState.MOVED_ON, 0),
        "B": (MoneyState.FREE, 50_000),
        "C": (MoneyState.FREE, 35_000),
    }


def test_honest_money_in_the_same_account_is_not_called_stolen() -> None:
    trail = follow([THEFT], [pay("T2", 5, 100_000, "A", "B")])
    assert trail.money_map.edges[-1].stolen_amount == 85_000


def test_what_left_before_the_theft_is_not_ours() -> None:
    assert "B" not in where(follow([THEFT], [pay("T0", -5, 9_000, "A", "B")]))


def test_cash_is_lost_and_an_honest_shop_ends_the_trail() -> None:
    onward = [pay("T2", 1, 10_000, "A", CASH), pay("T3", 2, 5_000, "A", "SHOP"), pay("T4", 3, 5_000, "SHOP", "B")]
    result = where(follow([THEFT], onward, honest={"SHOP"}))
    assert result[CASH] == (MoneyState.CASHED, 10_000)
    assert result["SHOP"] == (MoneyState.SPENT, 5_000)
    assert "B" not in result


def test_a_chain_inside_one_minute_is_followed_whatever_the_order_of_ids() -> None:
    onward = [pay("T9", 0, 85_000, "A", "B"), pay("T5", 0, 85_000, "B", "C")]
    assert where(follow([THEFT], onward))["C"] == (MoneyState.FREE, 85_000)


def test_money_sent_back_to_the_victim_is_no_longer_missing() -> None:
    assert follow([THEFT], [pay("T2", 1, 5_000, "A", "VICTIM")]).returned == 5_000


def test_payments_after_a_freeze_carry_no_frozen_money() -> None:
    early, late = pay("T2", 5, 20_000, "A", "B"), pay("T3", 30, 9_000, "A", "C")
    places = where(follow([THEFT], [early, late], frozen=[Frozen("A", 65_000, THEFT.at + timedelta(minutes=10))]))
    assert places["A"] == (MoneyState.HELD, 65_000)
    assert places["B"] == (MoneyState.FREE, 20_000)
    assert "C" not in places


def test_held_only_when_all_of_it_is_held() -> None:
    assert where(follow([THEFT], [], frozen=[Frozen("A", 85_000)]))["A"][0] == MoneyState.HELD
    assert where(follow([THEFT], [], frozen=[Frozen("A", 50_000)]))["A"][0] == MoneyState.FREE


PEOPLE = ["VICTIM", "A", "B", "C", "D", CASH]
payments = st.lists(
    st.tuples(st.integers(-3, 9), st.integers(1, 90_000), st.sampled_from(PEOPLE[:-1]), st.sampled_from(PEOPLE)),
    max_size=25,
)


@given(payments, st.integers(1, 3), st.randoms(use_true_random=False))
def test_no_taka_is_created_or_lost(rows: list[tuple[int, int, str, str]], thefts: int, random: Random) -> None:
    """Thousands of random nights: what was lost is exactly what we can point at."""
    onward = [pay(f"T{i}", *row) for i, row in enumerate(rows) if row[2] != row[3]]
    reported = [pay(f"R{i}", i, 1_000 * (i + 1), "VICTIM", "AB"[i % 2]) for i in range(thefts)]
    trail = follow(reported, onward)
    lost = sum(n.stolen_amount for n in trail.money_map.nodes if n.state == MoneyState.VICTIM)
    found = sum(n.stolen_amount for n in trail.money_map.nodes if n.state != MoneyState.VICTIM)
    assert lost == sum(t.amount for t in reported) == found + trail.returned
    assert all(0 < e.stolen_amount <= e.amount for e in trail.money_map.edges)
    # The order in which records arrive, or getting one twice, changes nothing.
    shuffled = [*onward, *onward]
    random.shuffle(shuffled)
    assert follow(reported, shuffled) == trail


class SmallCity:
    """Bank records for the tests. Accounts named H... belong to a bank that is not connected."""

    def __init__(self, transfers: Sequence[Transfer]) -> None:
        self.all = {t.ref: t for t in transfers}

    async def transfer(self, ref: str) -> Transfer | None:
        return self.all.get(ref)

    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]:
        hidden = account_id.startswith("H")
        return [
            AccountTransfer(
                ref=t.ref,
                at=t.at,
                dir="OUT" if t.from_account == account_id else "IN",
                amount=t.amount,
                other=None if hidden else (t.to_account if t.from_account == account_id else t.from_account),
                dealt_before=False if hidden else None,
            )
            for t in self.all.values()
            if account_id in (t.from_account, t.to_account)
        ]

    async def account(self, account_id: str) -> Account | LimitedAccount:
        raise NotImplementedError

    async def file(self, file_id: str) -> bytes:
        raise NotImplementedError


async def test_the_trail_continues_through_a_bank_that_is_not_connected() -> None:
    first = pay("T1", 0, 9_000, "VICTIM", "H1")
    trail = await trace([first], SmallCity([first, pay("T2", 2, 9_000, "H1", "B"), pay("T3", 4, 9_000, "B", CASH)]))
    assert where(trail)[CASH] == (MoneyState.CASHED, 9_000)


async def test_small_payments_to_known_people_are_skipped_but_not_to_strangers() -> None:
    city = SmallCity(
        [
            THEFT,
            pay("OLD", -60, 200, "A", "TEA"),
            pay("T2", 2, 300, "A", "TEA"),
            pay("T3", 3, 300, "A", "STRANGER"),
        ]
    )
    result = where(await trace([THEFT], city))
    assert "TEA" not in result
    assert result["STRANGER"] == (MoneyState.FREE, 300)


def drain_through_helpers(count: int, each: int) -> list[Transfer]:
    """A paid every helper 1 Taka last week, so the helpers look like old acquaintances."""
    before = [pay(f"OLD{i}", -9_000, 1, "A", f"HELPER{i}") for i in range(count)]
    return [*before, *(pay(f"S{i}", 2, each, "A", f"HELPER{i}") for i in range(count))]


async def test_many_small_payments_can_not_hide_a_large_sum() -> None:
    theft = pay("T1", 0, 6_700, "VICTIM", "A")
    trail = await trace([theft], SmallCity([theft, *drain_through_helpers(100, 67)]))
    helpers = [n for n in trail.money_map.nodes if n.account_id.startswith("HELPER")]
    assert (len(helpers), sum(n.stolen_amount for n in helpers), trail.complete) == (100, 6_700, True)


async def test_a_flood_of_accounts_makes_the_trail_incomplete_but_never_hides_the_largest_sum() -> None:
    flood = [pay(f"S{i}", 2, 10, "A", f"X{i}") for i in range(400)]
    big = [pay("BIG", 3, 50_000, "A", "B"), pay("NEXT", 4, 50_000, "B", "C")]
    trail = await trace([THEFT], SmallCity([THEFT, *flood, *big]))
    assert not trail.complete
    assert where(trail)["C"] == (MoneyState.FREE, 50_000)
