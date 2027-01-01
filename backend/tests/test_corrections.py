"""An officer's correction moves later decisions, but only a little and only where it fits."""

from uuid import uuid4

import pytest

from app.brain.corrections import CORRECTION, with_corrections
from app.brain.judge import Judgement, allowed_points
from app.brain.signals import Level, level
from app.contracts.brain import Correction, Decision, Signal, SignalGroup, Verdict
from app.contracts.city import Bank


def sign(name: str, group: SignalGroup, points: int) -> Signal:
    return Signal(name=name, group=group, points=points, sentence=name)


SIZE, SPEED = sign("size", SignalGroup.SIZE, 2), sign("speed", SignalGroup.SPEED, 2)
NEW, STORY = sign("first_payment", SignalGroup.NETWORK, 1), sign("story", SignalGroup.STORY, 2)


def decided(verdict: Verdict, *signals: Signal) -> Decision:
    return Decision(
        subject="NB-1", bank=Bank.NEON, verdict=verdict, reason="r", score=0, signals=list(signals), confidence="high"
    )


def wrong(verdict: Verdict, *names: str, bank: Bank = Bank.NEON, **more) -> Correction:
    return Correction(id=uuid4(), bank=bank, verdict_was=verdict, reason="A known shop.", signal_names=[*names], **more)


def test_a_wrong_hold_makes_the_next_one_a_close_call() -> None:
    before = decided(Verdict.HOLD, SIZE, SPEED, NEW)
    corrections = [wrong(Verdict.HOLD, "size", "speed") for _ in range(5)]
    after = with_corrections(before, corrections)
    assert after.score == 4 and after.verdict == Verdict.DO_NOT_HOLD  # one point, not five
    assert level(after.signals) == Level.CLOSE_CALL
    assert after.corrections_used == [c.id for c in corrections]


def test_a_missed_theft_tips_the_next_one_but_needs_real_signs() -> None:
    missed = wrong(Verdict.DO_NOT_HOLD, "size", "speed")
    assert with_corrections(decided(Verdict.DO_NOT_HOLD, SIZE, SPEED), [missed]).score == 5
    one_kind = with_corrections(decided(Verdict.DO_NOT_HOLD, SIZE, STORY), [wrong(Verdict.DO_NOT_HOLD, "size")])
    assert one_kind.verdict == Verdict.DO_NOT_HOLD


def test_only_similar_decisions_change() -> None:
    before = decided(Verdict.HOLD, SIZE, SPEED, NEW)
    for other in (
        wrong(Verdict.HOLD, "size", "speed", bank=Bank.BCB),
        wrong(Verdict.DO_NOT_HOLD, "size", "speed"),
        wrong(Verdict.HOLD, "pieces"),
        wrong(Verdict.HOLD, "size", "speed", decision_id=before.id),  # it does not correct itself
    ):
        assert with_corrections(before, [other]) == before


@pytest.mark.parametrize(("points", "expected"), [(2, 0), (-2, -2)])
def test_a_correction_does_not_use_up_the_second_look(points: int, expected: int) -> None:
    looked = Judgement(innocent_explanation="", theft_explanation="", points=points, reason="", would_change_my_mind="")
    helped = sign(CORRECTION, SignalGroup.STORY, 1)
    assert allowed_points(looked, [STORY, helped], already_held=False) == expected
