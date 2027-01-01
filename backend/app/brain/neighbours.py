"""What the accounts next to one account did with the stolen money: the graph around it, one step each way.

Accounts are the points of the graph and payments are the arrows. Code reads it from records that we already have,
so it costs no extra lookup. Only the AI judge sees it, for close calls. It gives no points of its own.
"""

from collections.abc import Mapping, Sequence

from app.brain.signals import TONIGHT, Connection, normal_month
from app.contracts.brain import MoneyEdge
from app.contracts.city import CASH, Account, AccountTransfer, LimitedAccount

MOST = 6  # neighbours, the largest sums first


def connections(
    name: str,
    edges: Sequence[MoneyEdge],
    accounts: Mapping[str, Account | LimitedAccount],
    histories: Mapping[str, Sequence[AccountTransfer]],
    linked_victims: Mapping[str, int],
) -> list[Connection]:
    """`accounts` and `histories` hold every account on the trail, but not the victims."""
    sums: dict[str, int] = {}
    for e in edges:
        other = e.to_account if e.from_account == name else e.from_account if e.to_account == name else None
        if other is not None and other in accounts and other != name:
            sums[other] = sums.get(other, 0) + e.stolen_amount
    nearest = sorted(sums, key=lambda n: (-sums[n], n))[:MOST]
    return [_describe(n, name, edges, accounts[n], histories[n], linked_victims.get(n, 0)) for n in nearest]


def _regular(name: str, other: str, edges: Sequence[MoneyEdge], earlier: Sequence[AccountTransfer]) -> bool:
    """Two similar payments before tonight, in different months. Small payments in advance don't make a friend."""
    tonight = max(e.amount for e in edges if {e.from_account, e.to_account} == {name, other})
    similar = [line for line in earlier if line.other == name and line.amount * 4 >= tonight]
    return len({f"{line.at:%Y-%m}" for line in similar}) >= 2


def _describe(
    other: str,
    name: str,
    edges: Sequence[MoneyEdge],
    account: Account | LimitedAccount,
    history: Sequence[AccountTransfer],
    linked: int,
) -> Connection:
    came = min(e.at for e in edges if e.to_account == other) if any(e.to_account == other for e in edges) else None
    first = came or min(e.at for e in edges if e.from_account == other)
    usual = normal_month(account, first)
    normally = f"gets about {usual:,} Tk in a normal month" if usual else "has no past months"
    kinds, says = [], [f"{account.type.lower()} account, opened {account.opened:%B %Y}, {normally}"]

    def add(kind: str, sentence: str) -> None:
        kinds.append(kind)
        says.append(sentence)

    earlier = [line for line in history if line.at < first - TONIGHT]
    together = sum(line.other == name for line in earlier)
    if together:
        add("knew", f"{together} payments between the two before tonight")
    if _regular(name, other, edges, earlier):
        # A brother who needs cash says nothing about his sister. In our tests, the AI read that as a chain of helpers.
        says.append("they often deal with each other in such sums, so what it did next says nothing about this account")
        return Connection(other, "; ".join(says), tuple(kinds))
    known = {line.other for line in earlier} | {name}
    tonight = [line for line in history if line.at >= first - TONIGHT and line.dir == "IN"]
    strangers = {
        line.other or line.ref
        for line in tonight
        if not (line.dealt_before if line.dealt_before is not None else line.other in known)
    }
    if strangers:
        add("strangers", f"{len(strangers)} other people paid it for the first time tonight")
    out = [e for e in edges if e.from_account == other and e.to_account != name]
    for kind, lines, where in (
        ("cashed", [e for e in out if e.to_account == CASH], "took {} Tk of this money out as cash"),
        ("passed_on", [e for e in out if e.to_account != CASH], "passed {} Tk of this money on"),
    ):
        if lines:
            minutes = round((min(e.at for e in lines) - first).total_seconds() / 60)
            add(kind, where.format(f"{sum(e.stolen_amount for e in lines):,}") + f", starting {minutes} minutes later")
    if not out:
        says.append("has not moved this money")
    if linked:
        add("other_case", "money from another theft report reached it too")
    return Connection(other, "; ".join(says), tuple(kinds))
