"""Step 2 of tracing: where is the stolen money now?

`follow` is the whole method, as pure code. `trace` only fetches bank records for it.

The rule: once stolen money reaches an account, the next money to leave that account is the stolen money,
up to the stolen amount. Nobody can tell two Taka apart, so every method needs a rule. This one fits the crew,
who pass money on within minutes. It never creates or loses a Taka, and the tests prove that.
"""

import asyncio
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from itertools import groupby

from app.brain.reported import SMALL
from app.contracts.brain import MoneyEdge, MoneyMap, MoneyNode, MoneyState
from app.contracts.city import CASH, AccountTransfer, Bank, CityReader, Transfer

MOST_ACCOUNTS = 150  # a safety stop: each account costs a lookup, and we may make about 8 a second


@dataclass(frozen=True)
class Trail:
    money_map: MoneyMap
    returned: int = 0  # Taka that came back to a victim
    complete: bool = True  # False if we stopped at MOST_ACCOUNTS


@dataclass(frozen=True)
class Frozen:
    account_id: str
    amount: int
    since: datetime | None = None


@dataclass
class _Ledger:
    """How much stolen money sits in each account while we replay the night."""

    stolen: defaultdict[str, int] = field(default_factory=lambda: defaultdict(int))
    lost: defaultdict[str, int] = field(default_factory=lambda: defaultdict(int))
    banks: dict[str, Bank | None] = field(default_factory=dict)
    edges: list[MoneyEdge] = field(default_factory=list)
    returned: int = 0


def _bank(name: str | None) -> Bank | None:
    return Bank(name) if name in Bank else None


def _in_order(transfers: Iterable[Transfer], has_stolen_money: Callable[[str], bool]) -> Iterator[Transfer]:
    """Oldest first. The city's times are whole minutes, so money can arrive and leave "at the same time".

    Inside one minute, we take payments from accounts that already hold stolen money first. That way a chain
    A -> B -> C in a single minute is followed to its end.
    """
    unique = {t.ref: t for t in transfers}.values()
    for _, same_minute in groupby(sorted(unique, key=lambda t: (t.at, t.ref)), key=lambda t: t.at):
        waiting = list(same_minute)
        while waiting:
            ready = next((t for t in waiting if has_stolen_money(t.from_account)), waiting[0])
            waiting.remove(ready)
            yield ready


def follow(
    reported: Sequence[Transfer],
    onward: Iterable[Transfer],
    *,
    honest: Collection[str] = (),
    frozen: Sequence[Frozen] = (),
) -> Trail:
    """Replay the payments in time order, and carry the stolen amount along.

    reported: the payments the victims lost
    onward:   later payments out of accounts on the path
    honest:   accounts judged honest, such as a shop. The trail ends there
    frozen:   what our freezes hold. Later payments out of the account are made with other money
    """

    def protected(account: str, at: datetime | None = None) -> int:
        """Taka that no payment can take away: at a moment, or now."""
        mine = [f for f in frozen if f.account_id == account]
        return sum(f.amount for f in mine if at is None or f.since is None or f.since <= at)

    stolen_refs = {t.ref for t in reported}
    victims = {t.from_account for t in reported}
    ends_here = victims | set(honest) | {CASH}
    book = _Ledger()

    def has_stolen_money(account: str) -> bool:
        return account in victims or book.stolen[account] > 0

    for payment in _in_order([*reported, *onward], has_stolen_money):
        source, target = payment.from_account, payment.to_account
        if payment.ref in stolen_refs:
            carried = payment.amount
            book.lost[source] += carried
            book.banks.setdefault(source, _bank(payment.from_bank))
        elif source in ends_here:
            continue
        else:
            carried = min(payment.amount, max(0, book.stolen[source] - protected(source, payment.at)))
            if carried == 0:
                continue
            book.stolen[source] -= carried
        if target in victims:
            book.returned += carried
        else:
            book.stolen[target] += carried
            book.banks.setdefault(target, _bank(payment.to_bank))
        book.edges.append(
            MoneyEdge(
                ref=payment.ref,
                at=payment.at,
                from_account=source,
                to_account=target,
                amount=payment.amount,
                stolen_amount=carried,
            )
        )

    def state(account: str, amount: int) -> MoneyState:
        if account == CASH:
            return MoneyState.CASHED
        if account in honest:
            return MoneyState.SPENT
        if amount == 0:
            return MoneyState.MOVED_ON
        return MoneyState.HELD if protected(account) >= amount else MoneyState.FREE

    nodes = [
        MoneyNode(account_id=account, bank=bank, state=MoneyState.VICTIM, stolen_amount=book.lost[account])
        if account in victims
        else MoneyNode(
            account_id=account,
            bank=bank,
            state=state(account, book.stolen[account]),
            stolen_amount=book.stolen[account],
        )
        for account, bank in book.banks.items()
    ]
    return Trail(MoneyMap(nodes=nodes, edges=book.edges), returned=book.returned)


def is_everyday(line: AccountTransfer, known: Collection[str | None]) -> bool:
    """A small payment to somebody this account knew before tonight, such as tea at the usual shop."""
    knew_before = line.dealt_before if line.dealt_before is not None else line.other in known
    return line.amount < SMALL and bool(knew_before)


async def _payments_out(account: str, since: datetime, city: CityReader) -> list[Transfer]:
    history = await city.transfers(account)
    known = {line.other for line in history if line.at < since}
    lines = [line for line in history if line.dir == "OUT" and line.at >= since]
    everyday = [line for line in lines if is_everyday(line, known)]
    # Skipping is a small allowance for the whole account, not for each payment. Otherwise a thief could send
    # 1 Taka to a hundred helpers in advance, and later drain the account to them in "everyday" amounts.
    if sum(line.amount for line in everyday) <= SMALL:
        lines = [line for line in lines if line not in everyday]
    # A bank that is not connected hides the receiver in this list, but the transfer itself shows it.
    hidden = [line.ref for line in lines if line.other is None]
    found = {ref: t for ref, t in zip(hidden, await asyncio.gather(*map(city.transfer, hidden)), strict=True) if t}
    shown = [
        Transfer(
            ref=line.ref,
            at=line.at,
            amount=line.amount,
            from_account=account,
            to_account=line.other,
            to_bank=line.other_bank,
        )
        for line in lines
        if line.other is not None
    ]
    return [*shown, *found.values()]


async def trace(
    reported: Sequence[Transfer],
    city: CityReader,
    *,
    honest: Collection[str] = (),
    frozen: Sequence[Frozen] = (),
) -> Trail:
    """Follow the money, fetch records for the new accounts it reached, and repeat until there are none."""
    if not reported:
        return Trail(MoneyMap())
    since = min(t.at for t in reported)
    skip = {CASH, *honest, *(t.from_account for t in reported)}
    onward: dict[str, list[Transfer]] = {}
    while True:
        trail = follow(reported, [t for ts in onward.values() for t in ts], honest=honest, frozen=frozen)
        nodes = [n for n in trail.money_map.nodes if n.account_id not in onward and n.account_id not in skip]
        # The biggest sums first, so that a flood of tiny payments can't push a large one out of sight.
        new = [n.account_id for n in sorted(nodes, key=lambda n: -n.stolen_amount)][: MOST_ACCOUNTS - len(onward)]
        if not new:
            return Trail(trail.money_map, trail.returned, complete=not nodes)
        onward.update(zip(new, await asyncio.gather(*(_payments_out(a, since, city) for a in new)), strict=True))
