"""Learns a little from officers: a decision that looked the same and was wrong moves the next one by a point.

One point at most, however many corrections there are, so one bad correction can't switch off the protection. It is
never a kind of sign by itself, so it can't lead to a freeze without real signs.
"""

from collections.abc import Sequence

from app.brain.signals import Level, level, total
from app.contracts.brain import Correction, Decision, Signal, SignalGroup, Verdict

CORRECTION = "officer_correction"
ALIKE = 0.5  # the share of their signs that two decisions must have in common
DIRECTION = {Verdict.HOLD.value: -1, Verdict.DO_NOT_HOLD.value: 1}


def similar(correction: Correction, decision: Decision) -> bool:
    """The same bank, the same verdict, and mostly the same signs. Never the corrected decision itself."""
    mine, theirs = {s.name for s in decision.signals}, set(correction.signal_names)
    if correction.decision_id == decision.id or correction.bank != decision.bank or not mine & theirs:
        return False
    return correction.verdict_was == decision.verdict and len(mine & theirs) / len(mine | theirs) >= ALIKE


def with_corrections(decision: Decision, corrections: Sequence[Correction]) -> Decision:
    used = [c for c in corrections if similar(c, decision)]
    points = DIRECTION.get(decision.verdict, 0)
    if not used or not points:
        return decision
    signal = Signal(
        name=CORRECTION,
        # "Story" never counts as one of the two kinds of sign that a freeze needs.
        group=SignalGroup.STORY if points > 0 else SignalGroup.HONEST,
        points=points,
        sentence=f"An officer of {decision.bank} said that a decision with the same signs was wrong: {used[-1].reason}",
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
