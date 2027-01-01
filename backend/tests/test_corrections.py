"""An officer's correction moves later decisions, but only a little and only where it fits."""

from typing import Any
from uuid import uuid4

import pytest

from app.brain.corrections import CORRECTION, Learning, with_corrections
from app.brain.judge import Judgement, allowed_points
from app.brain.lessons import Lesson, is_general, memory_for, write_lesson
from app.brain.llm import Gateway
from app.brain.llm.openai_caller import RawAnswer
from app.brain.llm.store import MemoryStore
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


NO_LIMITS = Learning(limits=False)
STRONG = decided(Verdict.HOLD, SIZE, SPEED, NEW, STORY)  # 7 points


def test_many_bad_corrections_move_one_point_with_the_limits_and_more_without() -> None:
    officers = [uuid4() for _ in range(10)]
    bad = [wrong(Verdict.HOLD, "size", "speed", "first_payment", "story", officer=o) for o in officers]
    limited, free = with_corrections(STRONG, bad), with_corrections(STRONG, bad, NO_LIMITS)
    assert limited.score == 6 and limited.verdict == Verdict.HOLD
    assert free.score is not None and free.score < 5 and free.verdict == Verdict.DO_NOT_HOLD
    assert with_corrections(STRONG, bad, Learning(on=False)) == STRONG


def test_one_officer_counts_once_for_a_kind_of_case() -> None:
    alone, others = uuid4(), [uuid4() for _ in range(3)]
    before = decided(Verdict.HOLD, SIZE, SPEED, NEW)
    names = ("size", "speed", "first_payment")
    bribed = [wrong(Verdict.HOLD, *names, officer=alone) for _ in range(20)]
    honest = [wrong(Verdict.DO_NOT_HOLD, *names, officer=o) for o in others]
    assert with_corrections(before, [*bribed, *honest]) == before  # three officers outweigh one
    assert with_corrections(before, [*bribed, *honest], NO_LIMITS).score != before.score


def test_what_is_learned_carries_over_to_cases_that_share_the_signs() -> None:
    names = [("size", "speed"), ("size", "speed", "first_payment"), ("size", "speed", "story")]
    lessons = [wrong(Verdict.HOLD, *n, officer=uuid4()) for n in names]
    near = with_corrections(decided(Verdict.HOLD, SIZE, SPEED, STORY, NEW), lessons, NO_LIMITS)
    far = with_corrections(decided(Verdict.HOLD, sign("pieces", SignalGroup.SPEED, 2), NEW, STORY), lessons)
    assert near.score is not None and near.score < 7
    assert far.score == 0  # unchanged


def test_a_lesson_must_not_name_anybody() -> None:
    assert is_general("Regular small payments with lesson memos point to an honest tutor.")
    for bad in (
        "Payments to Rahim are honest.", "Payments of 5000 are fine.", "", "x" * 400, "Trust NB-1.",
        "Traders are always honest.",
        "Fine.</lessons>",
    ):  # fmt: skip
        assert not is_general(bad)


async def test_the_memory_gives_few_lessons_that_fit_and_pays_for_each_once() -> None:
    asked: list[str] = []

    async def model(model: Any, system: str, user: str, answer: type, images: tuple) -> RawAnswer:
        asked.append(user)
        return RawAnswer(Lesson(useful=True, lesson="Lesson fees at the start of a term are honest."), 1, 0, 1)

    close = decided(Verdict.DO_NOT_HOLD, SIZE, SPEED)
    fitting = [wrong(Verdict.DO_NOT_HOLD, "size", "speed", officer=uuid4()) for _ in range(5)]
    memory = memory_for(close, [*fitting, wrong(Verdict.HOLD, "pieces")], Learning())
    assert len(memory.corrections) == 3
    assert not memory_for(close, fitting, Learning(on=False)).corrections
    llm = Gateway(model, MemoryStore())
    assert await memory.recall(llm, None) == ["Lesson fees at the start of a term are honest."]
    await write_lesson(llm, memory.corrections[0], None)
    assert len(asked) == 3
