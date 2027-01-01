"""Does the AI judge decide better when it sees the accounts next to the one in question?

uv run python -m tools.check_graph [new] [hard] [fresh] [old]

Invented close calls, each asked with and without the connections. The money is traced by the real tracer.
Traps: honest people whose neighbours look bad. Rule for keeping it: more crew caught, and no more honest people held.
"""

import asyncio
import sys
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from uuid import uuid4

from app.brain.judge import allowed_points, second_look
from app.brain.llm import Gateway
from app.brain.llm.openai_caller import openai_caller
from app.brain.llm.store import MemoryStore
from app.brain.signals import HOLD_AT, Facts, Level, find_signals, level, total
from app.brain.suspects import collect_facts
from app.brain.trace import trace
from app.config import get_settings
from app.contracts.city import CASH, Account, AccountTransfer, Bank, MonthTotal, Transfer
from tools.check_judge import NOW, REPORTED, SCENES, Row, Scene

ME = "me"
TIMES = 3
Pay = tuple[float, str, str, int, str]  # days ago (or minutes, if below 0), from, to, Taka, memo
BUSINESS = {"shop", "wood", "hospital", "wholesaler"}


@dataclass(frozen=True)
class Net:
    """A scene of check_judge.py, with what happened around it."""

    scene: Scene
    around: list[Pay] = field(default_factory=list)
    linked: dict[str, int] = field(default_factory=dict)  # accounts that money of another victim reached


def each_month(amount: int, source: str, target: str, memo: str) -> list[Pay]:
    return [(30 * n + 3, source, target, amount, memo) for n in range(1, 6)]


USUAL = [(30 * n + 2, "OUT", 4_500, CASH, "") for n in range(1, 6)]
TOLD = "The caller says that money left their account and is not sure how."


def scene(name: str, honest: bool, rows: list[Row], memo: str = "", story: str = TOLD) -> Scene:
    return Scene(name, honest, story, [*USUAL, (-40, "IN", 16_000, REPORTED, memo), *rows], 5_000)


NEW: list[Net] = [
    Net(scene("half goes to a collector who cashes it", False, [(-34, "OUT", 9_000, "a", "")]),
        [(-60, "s1", "a", 7_000, ""), (-52, "s2", "a", 11_000, ""), (-45, "s3", "a", 8_000, ""),
         (-31, "a", CASH, 9_000, "")]),
    Net(scene("two helpers bring it back together", False,
              [(-35, "OUT", 5_000, "a", ""), (-34, "OUT", 5_500, "b", "")]),
        [(-31, "a", "c", 5_000, ""), (-30, "b", "c", 5_400, ""), (-27, "c", CASH, 10_400, "")]),
    Net(scene("half goes to an account of another case", False, [(-33, "OUT", 8_500, "a", "")]),
        [(-90, "s1", "a", 20_000, ""), (-29, "a", "c", 8_500, "")], {"a": 1}),
    Net(scene("a memo of a sale, then on to a cash-out", False, [(-36, "OUT", 10_000, "a", "")], "phone bikri"),
        [(-55, "s1", "a", 9_000, ""), (-33, "a", CASH, 10_000, "")]),
    Net(scene("seller buys new stock", True, [(20, "IN", 2_500, "s1", "cover ar charger"),
                                              (-20, "OUT", 9_000, "wholesaler", "mal kena")], "phone bikri"),
        [*each_month(3_000, ME, "wholesaler", "mal"), (-70, "s2", "wholesaler", 6_000, "mal")]),
    Net(scene("trap: pays the rent, the landlord takes cash", True, [(-25, "OUT", 9_500, "a", "bhara 2 mash")],
              "laptop bikri"),
        [*each_month(4_700, ME, "a", "basa bhara"), (-21, "a", CASH, 9_500, "")]),
    Net(scene("trap: sold a phone, bought one from a bad account", True, [(40, "IN", 3_000, "s8", "purono phone"),
                                                                          (-15, "OUT", 9_000, "a", "used phone")],
              "phone bikri"),
        [(-50, "s1", "a", 8_000, ""), (-48, "s2", "a", 9_000, ""), (-12, "a", CASH, 9_000, "")]),
    Net(scene("trap: pays back the brother, who needs cash", True, [(-22, "OUT", 10_000, "a", "dhar shodh")],
              "gorur dam"),
        [(25, "a", ME, 10_000, "dhar"), (80, "a", ME, 2_000, "eid"), (-16, "a", CASH, 10_000, "")]),
]  # fmt: skip
# Written after the first result, to try to break it: honest people without one helpful memo, and lying callers.
LIE = "A thief took the money after a fake call. The caller describes a theft, and the records match."


def lie(name: str, rows: list[Row]) -> Scene:
    """The points for the story stay out, so that only the judge can hold this money by mistake."""
    return scene(name, True, rows, story=LIE)


HARD: list[Net] = [
    Net(scene("no memo: pays a friend it often pays, who takes cash", True, [(-25, "OUT", 9_000, "a", "")]),
        [*each_month(3_500, ME, "a", ""), (-20, "a", CASH, 9_000, "")]),
    Net(scene("no memo: seller with earlier buyers pays a bad account", True,
              [(25, "IN", 9_000, "b1", ""), (60, "IN", 12_000, "b2", ""), (-10, "OUT", 8_000, "a", "")]),
        [(-50, "s1", "a", 8_000, ""), (-5, "a", CASH, 8_000, "")]),
    Net(lie("lying caller: seller pays the brother, who takes cash", [(-20, "OUT", 7_000, "a", "")]),
        [*each_month(2_000, ME, "a", ""), (-12, "a", CASH, 7_000, "")]),
    Net(lie("lying caller: seller buys from a stranger with many buyers", [(-15, "OUT", 7_000, "a", "")]),
        [(-50, "s1", "a", 4_000, ""), (-48, "s2", "a", 5_000, "")]),
    Net(lie("lying caller: seller pays rent to a landlord in another case", [(-25, "OUT", 7_500, "a", "")]),
        [*each_month(3_700, ME, "a", "")], {"a": 1}),
]  # fmt: skip
# Written after the last change of neighbours.py, and not used to change it again.
FRESH: list[Net] = [
    Net(lie("lying caller: pays the usual carpenter, who buys wood", [(-28, "OUT", 8_000, "a", "")]),
        [*each_month(3_000, ME, "a", ""), (-15, "a", "wood", 7_500, "")]),
    Net(lie("lying caller: sends money to two parents, who take cash",
            [(-30, "OUT", 4_000, "a", ""), (-29, "OUT", 4_000, "b", "")]),
        [*each_month(2_500, ME, "a", ""), *each_month(2_500, ME, "b", ""), (-20, "a", CASH, 4_000, ""),
         (-9, "b", CASH, 4_000, "")]),
    Net(lie("lying caller: pays a hospital", [(-30, "OUT", 9_000, "hospital", "")]), []),
    Net(scene("no memo: pays a new landlord, who keeps it", True, [(-22, "OUT", 9_000, "a", "")]),
        [(50, "t1", "a", 5_000, ""), (20, "t1", "a", 5_000, "")]),
    Net(scene("no memo: lends to a friend met before", True, [(-18, "OUT", 7_000, "a", "")]),
        [(70, "a", ME, 5_000, ""), (35, ME, "a", 4_000, ""), (-6, "a", CASH, 7_000, "")]),
    Net(scene("helper made known by tiny payments", False, [(-35, "OUT", 9_000, "a", "")]),
        [*each_month(50, ME, "a", ""), (-50, "s1", "a", 9_000, ""), (-32, "a", CASH, 9_000, "")]),
    Net(scene("sends on to a splitter", False, [(-33, "OUT", 9_500, "a", "")]),
        [(-30, "a", "c", 3_000, ""), (-29, "a", "d", 3_000, ""), (-28, "a", "e", 3_500, ""),
         (-25, "c", CASH, 3_000, ""), (-24, "d", CASH, 3_000, "")]),
    Net(scene("a fitting memo, to a collector of many strangers", False, [(-37, "OUT", 9_000, "a", "dhar shodh")],
              "gorur dam"),
        [(-80, "s1", "a", 8_000, ""), (-75, "s2", "a", 9_500, ""), (-60, "s3", "a", 7_000, ""),
         (-34, "a", CASH, 9_000, "")], {"a": 1}),
]  # fmt: skip
# The scenes of check_judge.py: accounts that the crew paid cash the money out, and shops keep it.
OLD = [
    Net(s, [(when + 3, who, CASH, amount, "") for when, way, amount, who, _ in s.rows
            if way == "OUT" and who.startswith("new") and when < 0])
    for s in SCENES
]  # fmt: skip


class City:
    def __init__(self, net: Net) -> None:
        self.net = net
        rows = [
            (when, who, ME, amount, memo) if way == "IN" else (when, ME, who, amount, memo)
            for when, way, amount, who, memo in net.scene.rows
        ]
        self.payments = [
            Transfer(
                ref=f"TX-{i}", at=NOW + timedelta(minutes=w) if w < 0 else NOW - timedelta(days=w), amount=amount,
                from_account=a, to_account=b, memo=memo, from_bank="BCB", to_bank=None if b == CASH else "BCB",
            )
            for i, (w, a, b, amount, memo) in enumerate([*rows, *net.around])
        ]  # fmt: skip

    async def transfer(self, ref: str) -> Transfer | None:
        return next((p for p in self.payments if p.ref == ref), None)

    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]:
        mine = [p for p in self.payments if account_id in (p.from_account, p.to_account)]
        return [
            AccountTransfer(ref=p.ref, at=p.at, amount=p.amount, memo=p.memo,
                            dir="OUT" if p.from_account == account_id else "IN",
                            other=p.to_account if p.from_account == account_id else p.from_account)
            for p in sorted(mine, key=lambda p: p.at)
        ]  # fmt: skip

    async def account(self, account_id: str) -> Account:
        me, s = account_id == ME, self.net.scene
        usual = s.usual if me else 90_000 if account_id in BUSINESS else 6_000
        past = [7, 8] if me and s.asleep else range(7, 13)
        months = [{"month": f"2026-{m:02}", "in": usual, "out": usual, "count": 6} for m in past]
        return Account(
            account_id=account_id, bank=Bank.BCB, type="BUSINESS" if account_id in BUSINESS else "PERSONAL",
            opened=date(2021, 5, 1), monthly=[MonthTotal.model_validate(m) for m in months],
            customer_id=account_id, owner="O", phone=account_id, balance=90_000,
            sim_changed=NOW - timedelta(days=1) if me and s.new_sim else None,
        )  # fmt: skip

    async def file(self, file_id: str) -> bytes:
        return b""


async def facts_of(net: Net) -> Facts:
    city = City(net)
    reported = [p for p in city.payments if p.from_account == REPORTED]
    trail = await trace(reported, city)
    facts = await collect_facts(trail, city, net.scene.belief, net.linked)
    return next(f for f in facts if f.account.account_id == ME)


async def main(only: list[str]) -> None:
    store = MemoryStore()
    llm = Gateway(openai_caller(get_settings().openai_api_key.get_secret_value()), store, patience=50, deadline=55)

    async def one(net: Net, facts: Facts) -> bool | None:
        signals = find_signals(facts)
        looked = await second_look(llm, uuid4(), facts, signals, net.scene.story, wait=True)
        if looked is None:
            return None
        return total(signals) + allowed_points(looked, signals, already_held=False) >= HOLD_AT

    jobs, where = [], []
    for group, nets in (("new", NEW), ("hard", HARD), ("fresh", FRESH), ("old", OLD)):
        for net in nets:
            facts = await facts_of(net)
            signals = find_signals(facts)
            if level(signals) != Level.CLOSE_CALL:
                print(f"NOT A CLOSE CALL: {net.scene.name} {[(s.name, s.points) for s in signals]}")
                continue
            if only and group not in only:
                continue
            for shown in (False, True):
                if group == "old" and shown and not facts.connections:
                    continue  # the same question as without
                for _ in range(TIMES):
                    jobs.append(one(net, facts if shown else replace(facts, connections=())))
                    where.append((group, net.scene, shown))
    results = list(zip(where, await asyncio.gather(*jobs), strict=True))
    for group in dict.fromkeys(g for g, _, _ in where):
        both = {s.name for (g, s, shown), _ in results if g == group and shown}
        print(f"\n{group} scenes that have neighbours: {len(both)}")
        for shown in (False, True):
            mine = [(s, held) for (g, s, x), held in results if g == group and x == shown and s.name in both]
            harmed = Counter(s.name for s, held in mine if s.honest and held)
            missed = Counter(s.name for s, held in mine if not s.honest and not held)
            honest = sum(s.honest for s, _ in mine)
            print("  WITH" if shown else "  without")
            print(f"          honest held {harmed.total()} of {honest} {dict(harmed) or ''}")
            print(f"          crew missed {missed.total()} of {len(mine) - honest} {dict(missed) or ''}")
    print(f"\nno answer {sum(h is None for _, h in results)} of {len(results)}, ", end="")
    print(f"${sum(c.cost_usd or 0 for c in store.calls):.3f} for {len(store.calls)} calls")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
