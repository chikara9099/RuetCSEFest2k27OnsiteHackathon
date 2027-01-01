"""Learns from officers: how much is each sign worth at this bank?

Our points are the starting knowledge. Every correction is an example with a known answer, and we look for the
smallest change of the points that explains the examples (logistic regression that is pulled back to our points).
There is no stored model: it is worked out again from the corrections each time. So the order does not matter,
everybody can see where a change came from, and without a bad correction its effect is gone too.

Limits, for honest mistakes as well as for a bribed officer. LEARNING_LIMITS=off lifts the first two:
- All learning together moves a case by one point at most.
- An officer counts once for each kind of case, so fifty corrections weigh as much as one.
- It stays inside the bank of the officer.
- It is never a kind of sign by itself, so a freeze still needs two real kinds (CN-03, section 2).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from math import exp, floor

from app.brain.signals import HOLD_AT, Level, level, total
from app.contracts.brain import Correction, Decision, Signal, SignalGroup, Verdict

CORRECTION = "officer_correction"
OPINIONS = {CORRECTION, "second_look"}  # what somebody thought of a case is no sign of its own
DIRECTION = {Verdict.HOLD.value: -1, Verdict.DO_NOT_HOLD.value: 1}
MOST = 1  # point
LOOSE = 0.8  # how easily a point moves away from where it started
STEPS, STEP = 200, 0.1


@dataclass(frozen=True)
class Learning:
    on: bool = True
    limits: bool = True


def kind_of_case(correction: Correction) -> frozenset[str]:
    return frozenset(correction.signal_names) - OPINIONS


def that_count(corrections: Sequence[Correction], decision: Decision, learning: Learning) -> list[Correction]:
    """Of the same bank, about another decision, and with the limits: the newest of an officer for a kind of case."""
    mine = [
        c
        for c in corrections
        if c.bank == decision.bank and c.decision_id != decision.id and c.verdict_was in DIRECTION and kind_of_case(c)
    ]
    if not learning.limits:
        return mine
    return list({(c.officer or c.id, kind_of_case(c)): c for c in mine}.values())


def learned_weights(corrections: Sequence[Correction], now: dict[str, int]) -> dict[str, float]:
    """How many points each sign gains or loses. `now` stands in for points that a correction does not know."""
    examples = []
    for c in corrections:
        signs = kind_of_case(c)
        before = sum(c.points.get(name, now.get(name, 1)) for name in signs)
        examples.append((signs, before - (HOLD_AT - 0.5), 1.0 if DIRECTION[c.verdict_was] > 0 else 0.0))
    change = dict.fromkeys(sorted({name for signs, _, _ in examples for name in signs}), 0.0)
    step = STEP / max(1, len(examples) / 5)
    for _ in range(STEPS):
        pull = {name: -value / LOOSE for name, value in change.items()}
        for signs, before, theft in examples:
            score = before + sum(change[name] for name in signs)
            wrong_by = theft - 1 / (1 + exp(-max(-30.0, min(30.0, score))))
            for name in signs:
                pull[name] += wrong_by
        for name in change:
            change[name] += step * pull[name]
    return change


def with_corrections(
    decision: Decision, corrections: Sequence[Correction], learning: Learning = Learning()
) -> Decision:
    direction = DIRECTION.get(decision.verdict, 0)
    counted = that_count(corrections, decision, learning) if learning.on and direction else []
    now = {s.name: s.points for s in decision.signals if s.name not in OPINIONS}
    change = learned_weights(counted, now)
    exact = sum(change.get(name, 0.0) for name in now) * direction
    points = floor(max(0.0, exact) + 0.5)  # whole points, like every other sign
    if learning.limits:
        points = min(points, MOST)
    # All corrections that helped are shown, also those that the limits counted only once.
    used = [
        c
        for c in that_count(corrections, decision, Learning(limits=False))
        if c.verdict_was == decision.verdict and kind_of_case(c) & now.keys()
    ]
    if not points or not used:
        return decision
    signal = Signal(
        name=CORRECTION,
        # "Story" never counts as one of the two kinds of sign that a freeze needs.
        group=SignalGroup.STORY if direction > 0 else SignalGroup.HONEST,
        points=points * direction,
        sentence=f"An officer of {decision.bank} said that a decision with such signs was wrong: {used[-1].reason}",
    )
    signals = [*decision.signals, signal]
    return decision.model_copy(
        update={
            "signals": signals,
            "score": total(signals),
            "verdict": Verdict.HOLD if level(signals) == Level.HOLD else Verdict.DO_NOT_HOLD,
            "confidence": "medium" if decision.confidence == "high" else decision.confidence,
            "unsure_about": [*decision.unsure_about, "An officer corrected a similar decision before."],
            "corrections_used": [c.id for c in used],
        }
    )
