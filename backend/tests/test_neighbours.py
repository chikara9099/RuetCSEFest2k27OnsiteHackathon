"""The graph around an account: what its neighbours did with the stolen money."""

from uuid import uuid4

from app.brain.judge import facts_as_text
from app.brain.neighbours import connections
from app.brain.signals import find_signals
from app.brain.suspects import collect_facts
from app.brain.trace import trace
from tools.check_graph import FRESH, ME, NEW, City, Net, facts_of


def called(part: str) -> Net:
    return next(n for n in [*NEW, *FRESH] if part in n.scene.name)


async def test_it_says_what_the_neighbour_did() -> None:
    [collector] = (await facts_of(called("collector"))).connections
    assert collector.kinds == ("strangers", "cashed")
    assert "3 other people" in collector.sentence and "9,000 Tk" in collector.sentence
    [other] = (await facts_of(called("another case"))).connections
    assert "other_case" in other.kinds and "passed_on" in other.kinds
    [landlord] = (await facts_of(called("landlord"))).connections
    assert landlord.kinds == ("knew",) and "5 payments between the two" in landlord.sentence  # its cash is its own


async def test_tiny_payments_in_advance_hide_nothing() -> None:
    [helper] = (await facts_of(called("tiny payments"))).connections
    assert helper.kinds == ("knew", "strangers", "cashed")


async def test_it_gives_no_points_and_shows_no_account() -> None:
    facts = await facts_of(called("half goes to a collector"))
    signals = find_signals(facts)
    assert not {s.name for s in signals} & {"cashed", "strangers"}
    text = facts_as_text(facts, signals, "")
    near = text.split("ACCOUNTS NEXT TO IT")[1]
    assert near.splitlines()[1].startswith("person ") and "a:" not in near


async def test_the_graph_works_from_both_ends_and_is_empty_without_neighbours() -> None:
    net = called("collector")
    city = City(net)
    trail = await trace([p for p in city.payments if p.from_account == "victim"], city)
    by_name = {f.account.account_id: f for f in await collect_facts(trail, city, net.scene.belief)}
    assert [c.account for c in by_name["a"].connections] == [ME]
    assert connections(str(uuid4()), trail.money_map.edges, {}, {}, {}) == []
