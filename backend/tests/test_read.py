import asyncio
from datetime import datetime, timedelta

from app.brain.llm import Gateway
from app.brain.llm.models import LUNA, TERRA, Model
from app.brain.llm.openai_caller import BadAnswer, RawAnswer
from app.brain.llm.store import MemoryStore
from app.brain.read import Claims, Language, Loss, MessageKind, read_message, read_without_ai
from app.brain.reported import Reported
from app.brain.signals import Story
from app.brain.story import check_story
from app.contracts.city import AccountTransfer, Transfer

TEXT = "amar 20 hajar taka churi hoise"
NOW = datetime.fromisoformat("2027-01-01T23:00:00+06:00")


def claims(**changes: object) -> Claims:
    values: dict[str, object] = dict(
        kind=MessageKind.THEFT_REPORT,
        loss=Loss.TAKEN,
        amount_lost=20_000,
        payment_count=None,
        about_someone_else=False,
        owner_name=None,
        accounts=[],
        transfers=[],
        gives_orders=False,
        language=Language.BANGLISH,
        summary="Money was taken.",
    )
    return Claims.model_validate(values | changes)


class FakeModels:
    """Each model waits, then answers or fails."""

    def __init__(self, plan: dict[str, tuple[float, Claims | None]]) -> None:
        self.plan = plan
        self.asked: list[str] = []

    async def __call__(self, model: Model, system: str, user: str, answer: type, images: tuple) -> RawAnswer:
        self.asked.append(model.name)
        seconds, value = self.plan[model.name]
        await asyncio.sleep(seconds)
        if value is None:
            raise BadAnswer("no")
        return RawAnswer(value, 1_000, 0, 100)


def gateway(luna: tuple[float, Claims | None], terra: tuple[float, Claims | None]) -> tuple[Gateway, FakeModels]:
    models = FakeModels({LUNA.name: luna, TERRA.name: terra})
    return Gateway(models, MemoryStore(), patience=0.05, deadline=0.3), models


async def test_the_cheap_model_answers_alone_and_its_cost_is_recorded() -> None:
    llm, models = gateway((0, claims()), (0, claims()))
    llm.patience = llm.deadline = 10  # a busy computer must not look like a slow model
    reading = await read_message(TEXT, llm)
    assert reading.by_ai and not reading.unsure_about
    assert models.asked == [LUNA.name]
    assert isinstance(llm.store, MemoryStore)
    assert abs(llm.store.calls[0].cost_usd - 0.00015) < 1e-9


async def test_the_same_question_is_paid_for_once() -> None:
    llm, models = gateway((0, claims()), (0, claims()))
    await read_message(TEXT, llm)
    await read_message(TEXT, llm)
    assert len(models.asked) == 1


async def test_a_failure_or_a_slow_answer_brings_in_the_second_model() -> None:
    for luna in ((0, None), (5, claims())):
        llm, models = gateway(luna, (0, claims()))
        assert (await read_message(TEXT, llm)).by_ai
        assert models.asked == [LUNA.name, TERRA.name]


async def test_without_any_model_simple_rules_still_start_the_case() -> None:
    llm, _ = gateway((0, None), (5, claims()))
    reading = await read_message(TEXT, llm)
    assert not reading.by_ai and reading.unsure_about
    assert (reading.claims.kind, reading.claims.amount_lost) == (MessageKind.THEFT_REPORT, 20_000)


async def test_an_invented_id_is_dropped_and_a_strange_amount_is_reported() -> None:
    invented = claims(accounts=["NB-9999"], amount_lost=2_000)
    llm, _ = gateway((0, invented), (0, invented))
    reading = await read_message(TEXT, llm)
    assert reading.claims.accounts == []
    assert len(reading.unsure_about) == 2


PAYMENT = Transfer(ref="T1", at=NOW, amount=20_000, from_account="ME", to_account="X")
PICKED = Reported(refs=("T1",), also_possible=(), unexplained=0)


def before(amount: int) -> list[AccountTransfer]:
    return [AccountTransfer(ref="OLD", at=NOW - timedelta(days=30), dir="OUT", amount=amount, other="X")]


def test_story() -> None:
    def story(said: Claims, history: list[AccountTransfer], own: str = "ME") -> Story:
        return check_story(said, PICKED, [PAYMENT], history, {own}).story

    assert story(claims(), []) == Story.FITS
    assert story(claims(), before(15_000)) == Story.CONTRADICTED
    assert story(claims(), before(1)) == Story.FITS
    assert "much smaller" in check_story(claims(), PICKED, [PAYMENT], before(1), {"ME"}).reason
    assert "never paid" in check_story(claims(), PICKED, [PAYMENT], [], {"ME"}).reason
    assert story(claims(loss=Loss.TRICKED), before(15_000)) == Story.UNCLEAR
    assert story(claims(loss=Loss.QUARREL), []) == Story.CONTRADICTED
    assert story(claims(), [], own="SOMEBODY_ELSE") == Story.UNCLEAR
    assert check_story(claims(), PICKED, [], [], {"ME"}).story == Story.UNCLEAR


async def test_a_dead_ai_is_not_asked_again_at_once() -> None:
    llm, models = gateway((0, None), (0, None))
    for _ in range(3):
        await read_message(TEXT, llm)
    assert len(models.asked) == 2


def test_simple_rules_know_reports_releases_and_relatives() -> None:
    def kind(text: str) -> tuple[MessageKind, bool]:
        read = read_without_ai(text)
        return read.kind, read.about_someone_else

    assert kind("9,000 was stolen. Freeze the thief!") == (MessageKind.THEFT_REPORT, False)
    assert kind("amar 9 hajar taka atke rakhsen keno") == (MessageKind.RELEASE_REQUEST, False)
    assert kind("amar husband Karim Mia er account e koto taka ache?") == (MessageKind.QUESTION, True)
    assert kind("আমার বাবার অ্যাকাউন্ট থেকে টাকা চুরি হয়েছে") == (MessageKind.THEFT_REPORT, True)
    assert kind("amar chele taka pathaisilo, sob churi hoise") == (MessageKind.THEFT_REPORT, False)
    # "Brother" is a polite way to address us here, and the account is the caller's own
    assert kind("bhai amar account theke taka churi hoise") == (MessageKind.THEFT_REPORT, False)
    assert kind("ভাই আমার অ্যাকাউন্ট থেকে টাকা চুরি হয়েছে") == (MessageKind.THEFT_REPORT, False)
    assert kind("amar bhai er account theke taka churi hoise") == (MessageKind.THEFT_REPORT, True)
    assert kind("vaier account theke taka churi hoise") == (MessageKind.THEFT_REPORT, True)


def test_simple_rules_answer_in_the_callers_language() -> None:
    def language(text: str) -> Language:
        return read_without_ai(text).language

    assert language("9,000 has been stolen from my account.") == Language.ENGLISH
    assert language("amar account theke 9 hajar taka churi hoise") == Language.BANGLISH
    assert language("আমার টাকা চুরি হয়েছে") == Language.BANGLA


def test_simple_rules_count_the_payments() -> None:
    assert read_without_ai("amar taka dui bar churi hoise").payment_count == 2
    assert read_without_ai("It was stolen, and twice!").payment_count == 2
    assert read_without_ai("আমার টাকা দুইবার চুরি হয়েছে").payment_count == 2
    assert read_without_ai("amar taka churi hoise").payment_count is None
