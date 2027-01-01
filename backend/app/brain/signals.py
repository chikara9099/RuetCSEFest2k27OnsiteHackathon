"""Step 3: does an account on the trail look like the crew, or like an honest person?

Every sign gives points, for or against, with one sentence an officer can read. Pure code: no network, no LLM.
The points come from the bank documents and were tuned with tools/check_scoring.py (PLAN.md, section 5).

Two rules protect honest people:
- One sign proves nothing (CN-03, section 2). We hold money only if signs from at least two groups agree,
  and the caller's story is not one of them.
- Honest signs take points away, and weigh more than any single suspicious sign.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from statistics import median

from app.contracts.brain import Signal, SignalGroup
from app.contracts.city import Account, AccountTransfer, Bank, LimitedAccount

HOLD_AT = 5
LOOK_CLOSER_AT = 3
TONIGHT = timedelta(hours=5)
SOON = timedelta(hours=1)
SIM_DAYS = timedelta(hours=72)  # CN-02, section 4
MANY_PIECES = 5  # stolen money split over this many accounts is no longer ordinary shopping
SERVES_STRANGERS = ("BUSINESS", "AGENT")

DOCUMENTS = {  # where each sign comes from
    "story_fits": ("CN-03",),
    "story_contradicted": ("NB-M03",),
    "unusual_sum": ("CN-03",),
    "passed_on": ("CN-03", "BC-C08"),
    "split_up": ("CN-03",),
    "one_of_many_pieces": ("CN-03",),
    "victim_paid_several": (),
    "first_payment": ("CN-03",),
    "several_strangers": ("CN-03", "DW-M02"),
    "came_through": ("CN-03",),
    "linked_victim": (),
    "woke_up": ("BC-C08",),
    "new_sim": ("CN-02", "BC-C08"),
    "shared_phone": ("BC-C08",),
    "paid_before": ("NB-M03", "OH-M05"),
    "steady_shop": ("CN-03",),
    "semester_fee": ("NB-C16",),
    "second_look": (),
    "officer_correction": (),
}


class Story(StrEnum):
    FITS = "fits"  # describes theft or a trick, and the facts we checked match
    UNCLEAR = "unclear"
    CONTRADICTED = "contradicted"  # such as "I never paid them" about somebody they paid before


class Level(StrEnum):
    HOLD = "hold"
    CLOSE_CALL = "close_call"  # the large model may tip it
    WATCH = "watch"  # only one group of signs, so nothing could justify a hold
    NO = "no"


@dataclass(frozen=True)
class Arrival:
    """Stolen money reaching the account."""

    ref: str
    at: datetime
    amount: int
    from_account: str


@dataclass(frozen=True)
class Connection:
    """A neighbour on the path of the money, and what it did."""

    account: str
    sentence: str
    kinds: tuple[str, ...] = ()


@dataclass(frozen=True)
class Facts:
    """Everything the points depend on. Collected by suspects.py, so that this file stays pure."""

    account: Account | LimitedAccount
    history: Sequence[AccountTransfer]
    arrivals: Sequence[Arrival]
    story: Story = Story.UNCLEAR
    victim_paid_several: bool = False  # several new payees within 10 minutes, and this is one
    came_through: bool = False  # the previous account on the path passed it straight on
    pieces_sent: int = 0  # to how many accounts it passed stolen money within an hour
    one_of_many_pieces: bool = False
    linked_victims: int = 0
    shares_phone_with: Sequence[str] = field(default_factory=tuple)
    pays_university: bool = False
    connections: Sequence[Connection] = ()  # gives no points: only the AI judge reads it


def normal_month(account: Account | LimitedAccount, now: datetime) -> int | None:
    """The median of its past active months. The city leaves out months without any payment."""
    past = [m.total_in for m in account.monthly if m.month < f"{now:%Y-%m}"]
    return round(median(past)) if past else None


def _from_a_regular(line: AccountTransfer, earlier: Sequence[AccountTransfer]) -> bool:
    """Did this payer send a comparable sum before? Sending 1 Taka in advance does not make a friend."""
    if line.dealt_before is not None:
        return line.dealt_before  # a bank that is not connected tells us only this
    return any(old.dir == "IN" and old.other == line.other and old.amount * 3 >= line.amount for old in earlier)


def _knew_the_sender(facts: Facts, tonight: datetime) -> tuple[bool, bool]:
    """(dealt before, dealt before in a similar way)."""
    refs = {a.ref for a in facts.arrivals}
    senders = {a.from_account for a in facts.arrivals}
    dealt = any(line.dealt_before for line in facts.history if line.ref in refs)
    earlier = [line for line in facts.history if line.at < tonight and line.other in senders]
    largest = max((a.amount for a in facts.arrivals), default=0)
    return dealt or bool(earlier), any(line.dir == "IN" and line.amount * 3 >= largest for line in earlier)


def _share_passed_on(lines: Sequence[AccountTransfer]) -> float:
    """How much of tonight's money left again within an hour of an arrival."""
    arrived = [line for line in lines if line.dir == "IN"]
    left = sum(
        line.amount
        for line in lines
        if line.dir == "OUT" and any(timedelta(0) <= line.at - came.at <= SOON for came in arrived)
    )
    total = sum(line.amount for line in arrived)
    return left / total if total else 0.0


def _months_silent(account: Account | LimitedAccount, now: datetime) -> int:
    past = [m.month for m in account.monthly if m.month < f"{now:%Y-%m}" and m.count > 0]
    last = date.fromisoformat(f"{max(past)}-01") if past else account.opened
    return (now.year - last.year) * 12 + now.month - last.month - 1


def find_signals(facts: Facts) -> list[Signal]:
    account, first = facts.account, min(a.at for a in facts.arrivals)
    tonight = first - TONIGHT
    lines = [line for line in facts.history if line.at >= tonight]
    incoming = [line for line in lines if line.dir == "IN"]
    refs = [a.ref for a in facts.arrivals]
    serves_strangers = account.type.upper() in SERVES_STRANGERS
    signals: list[Signal] = []

    def add(name: str, group: SignalGroup, points: int, sentence: str, evidence: Sequence[str] = ()) -> None:
        signals.append(
            Signal(
                name=name,
                group=group,
                points=points,
                sentence=sentence,
                evidence=list(evidence or [account.account_id]),
            )
        )

    # Size
    usual = normal_month(account, first)
    earlier = [line for line in facts.history if line.at < tonight]
    # Money from a regular payer, such as an employer, is not a sign of theft however large it is.
    unfamiliar = sum(line.amount for line in incoming if not _from_a_regular(line, earlier))
    times = unfamiliar / usual if usual else None
    if times is not None and times >= 2:
        sentence = f"Tonight new payers sent it {times:.1f} times what it gets in a normal month."
        add("unusual_sum", SignalGroup.SIZE, 2 if times >= 3 else 1, sentence)

    # Speed
    share = _share_passed_on(lines)
    if share >= 0.8 and (times is None or times >= 0.5):
        add("passed_on", SignalGroup.SPEED, 2, f"{min(share, 1):.0%} of tonight's money left within an hour.")
    elif facts.pieces_sent >= MANY_PIECES:
        add(
            "split_up", SignalGroup.SPEED, 2, f"It split stolen money over {facts.pieces_sent} accounts within an hour."
        )
    if facts.victim_paid_several:
        add("victim_paid_several", SignalGroup.SPEED, 2, "The victim paid several new people within 10 minutes.", refs)
    if facts.one_of_many_pieces:
        add("one_of_many_pieces", SignalGroup.SPEED, 1, "It got one of many small pieces of the stolen money.", refs)

    # Network
    dealt_before, in_a_similar_way = _knew_the_sender(facts, tonight)
    if not dealt_before:
        add("first_payment", SignalGroup.NETWORK, 1, "The sender had never paid this account before.", refs)
    known = {line.other for line in facts.history if line.at < tonight} | {a.from_account for a in facts.arrivals}
    strangers = {
        line.other or line.ref
        for line in incoming
        if line.ref not in refs and not (line.dealt_before if line.dealt_before is not None else line.other in known)
    }
    if len(strangers) >= 2 and not serves_strangers:
        sentence = f"{len(strangers)} other strangers also paid it for the first time tonight."
        add("several_strangers", SignalGroup.NETWORK, 2, sentence)
    if facts.came_through:
        add(
            "came_through",
            SignalGroup.NETWORK,
            2,
            "The money came through an account that passed it straight on.",
            refs,
        )
    if facts.linked_victims:
        sentence = f"Money of {facts.linked_victims} other victim(s) reached this account too."
        add("linked_victim", SignalGroup.NETWORK, 3, sentence)

    # Identity. A new SIM or a shared phone alone means little, so they only count next to another sign.
    suspicious = bool(signals)
    if _months_silent(account, first) >= 3:
        add("woke_up", SignalGroup.IDENTITY, 1, "It was silent for at least three months, then active tonight.")
    if suspicious and isinstance(account, Account):
        if _changed_lately(account.sim_changed, first):
            add("new_sim", SignalGroup.IDENTITY, 1, "Its SIM was changed in the last 72 hours.")
        elif facts.shares_phone_with:
            others = ", ".join(facts.shares_phone_with)
            add("shared_phone", SignalGroup.IDENTITY, 1, f"It shares a phone number with {others} on the same trail.")

    # Honest
    if in_a_similar_way:
        add("paid_before", SignalGroup.HONEST, -3, "The sender paid this account before, in a similar way.", refs)
    past = [m.total_in for m in account.monthly if m.month < f"{first:%Y-%m}"]
    steady = len(past) >= 3 and max(past) <= 3 * min(past)
    if serves_strangers and steady and times is not None and times < 2:
        add("steady_shop", SignalGroup.HONEST, -3, "It is a business with a steady history, and this payment fits it.")
    season = first.month == 12 or first.date() <= date(2027, 1, 31)
    if facts.pays_university and account.bank == Bank.NEON and account.type.upper() == "STUDENT" and season:
        add("semester_fee", SignalGroup.HONEST, -2, "It is a student account paying a university in the fee season.")

    # Story
    if facts.story == Story.FITS:
        add("story_fits", SignalGroup.STORY, 2, "The caller describes a theft, and the records match.", refs)
    elif facts.story == Story.CONTRADICTED:
        add("story_contradicted", SignalGroup.STORY, -2, "The caller's story does not match the records.", refs)
    return signals


def _changed_lately(changed: datetime | date | None, now: datetime) -> bool:
    if changed is None:
        return False
    moment = changed if isinstance(changed, datetime) else datetime.combine(changed, time(), now.tzinfo)
    return timedelta(0) <= now - moment <= SIM_DAYS


def total(signals: Sequence[Signal]) -> int:
    return sum(s.points for s in signals)


def level(signals: Sequence[Signal], adjustment: int = 0) -> Level:
    """`adjustment` comes from the large model (at most 2) or an officer's correction (at most 1)."""
    score = total(signals) + adjustment
    groups = {s.group for s in signals if s.points > 0 and s.group != SignalGroup.STORY}
    if score < LOOK_CLOSER_AT:
        return Level.NO
    if len(groups) < 2:
        return Level.WATCH
    return Level.HOLD if score >= HOLD_AT else Level.CLOSE_CALL
