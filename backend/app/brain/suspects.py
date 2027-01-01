"""Collects the facts about every account on a trail, scores it, and writes down a decision with its reasons."""

import asyncio
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import timedelta
from uuid import UUID, uuid5

from app.brain.neighbours import connections
from app.brain.reported import SMALL
from app.brain.signals import DOCUMENTS, MANY_PIECES, SOON, Arrival, Facts, Level, Story, find_signals, level, total
from app.brain.trace import Trail
from app.contracts.brain import Decision, MoneyEdge, MoneyState, Signal, Verdict
from app.contracts.city import CASH, Account, CityReader, LimitedAccount

BURST = timedelta(minutes=10)


def _passed_straight_on(edge: MoneyEdge, edges: Sequence[MoneyEdge]) -> bool:
    """Did the sender of this payment get the stolen money less than an hour earlier?"""
    return any(e.to_account == edge.from_account and timedelta(0) <= edge.at - e.at <= SOON for e in edges)


def _pieces(source: str, edges: Sequence[MoneyEdge]) -> int:
    """The most accounts that `source` paid with stolen money inside one hour."""
    paid = [e for e in edges if e.from_account == source and e.to_account != CASH]
    return max((len({e.to_account for e in paid if timedelta(0) <= e.at - p.at <= SOON}) for p in paid), default=0)


async def collect_facts(
    trail: Trail, city: CityReader, story: Story, linked_victims: Mapping[str, int] | None = None
) -> list[Facts]:
    edges = trail.money_map.edges
    victims = {n.account_id for n in trail.money_map.nodes if n.state == MoneyState.VICTIM}
    names = [n.account_id for n in trail.money_map.nodes if n.account_id not in victims | {CASH}]
    accounts = await asyncio.gather(*map(city.account, names))
    histories = await asyncio.gather(*map(city.transfers, names))
    phones: defaultdict[str, list[str]] = defaultdict(list)
    for account in accounts:
        if isinstance(account, Account):
            phones[account.phone].append(account.account_id)

    by_name, lines = dict(zip(names, accounts, strict=True)), dict(zip(names, histories, strict=True))
    universities = {a.account_id for a in accounts if a.type.upper() in ("UNIVERSITY", "COLLEGE")}

    def facts(name: str, account: Account | LimitedAccount, history: Sequence) -> Facts:
        into = [e for e in edges if e.to_account == name]
        first = min(e.at for e in into)
        from_victims = [e for e in edges if e.from_account in victims and e.amount >= SMALL]
        burst = {e.to_account for e in from_victims if abs(e.at - first) <= BURST}
        onward = [e for e in into if e.from_account not in victims]
        same_phone = phones[account.phone] if isinstance(account, Account) else []
        return Facts(
            account=account,
            history=history,
            arrivals=[Arrival(e.ref, e.at, e.stolen_amount, e.from_account) for e in into],
            story=story,
            victim_paid_several=name in burst and len(burst) >= 2,
            came_through=any(_passed_straight_on(e, edges) for e in onward),
            pieces_sent=_pieces(name, edges),
            one_of_many_pieces=any(_pieces(e.from_account, edges) >= MANY_PIECES for e in onward),
            linked_victims=(linked_victims or {}).get(name, 0),
            shares_phone_with=[other for other in same_phone if other != name],
            pays_university=any(e.from_account == name and e.to_account in universities for e in edges),
            connections=connections(name, edges, by_name, lines, linked_victims or {}),
        )

    return [facts(*row) for row in zip(names, accounts, histories, strict=True)]


def decide(case_id: UUID, facts: Facts) -> Decision:
    """The code's own decision. The large model looks at close calls afterwards."""
    signals = find_signals(facts)
    result = level(signals)
    account = facts.account
    unsure: list[str] = []
    if isinstance(account, LimitedAccount):
        unsure.append("This bank is not connected, so we can't see the owner, the phone or the balance.")
    if not [m for m in account.monthly if m.month < f"{facts.arrivals[0].at:%Y-%m}"]:
        unsure.append("The account has no past months to compare with.")
    if result == Level.CLOSE_CALL:
        unsure.append("The signs are mixed, so this is a close call.")
    if result == Level.WATCH:
        unsure.append("All signs are of one kind, and one kind of sign proves nothing.")
    return Decision(
        id=uuid5(case_id, account.account_id),
        subject=account.account_id,
        bank=account.bank,
        verdict=Verdict.HOLD if result == Level.HOLD else Verdict.DO_NOT_HOLD,
        reason=_reason(signals, result),
        score=total(signals),
        signals=signals,
        documents=sorted({d for s in signals for d in DOCUMENTS[s.name]}),
        evidence=[*(a.ref for a in facts.arrivals), account.account_id],
        confidence="low" if result == Level.CLOSE_CALL else "medium" if unsure else "high",
        unsure_about=unsure,
    )


def _reason(signals: Sequence[Signal], result: Level) -> str:
    """The two strongest sentences on the side that won."""
    side = [s for s in signals if (s.points > 0) == (result != Level.NO)]
    strongest = sorted(side, key=lambda s: -abs(s.points))[:2]
    return " ".join(s.sentence for s in strongest) or "We found no sign of the crew."
