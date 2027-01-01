"""The whole Brain on a small invented city. The LLM is replaced: we say what it read."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from app.brain.assess import assess_with
from app.brain.judge import Judgement, allowed_points
from app.brain.lessons import Lesson
from app.brain.llm import Gateway
from app.brain.llm.models import Model
from app.brain.llm.openai_caller import BadAnswer, RawAnswer
from app.brain.llm.store import MemoryStore
from app.brain.read import Claims, Language, Loss, MessageKind
from app.contracts.brain import (
    AskCaller,
    Assessment,
    CallerAnswer,
    CaseMessage,
    CaseView,
    CloseCase,
    Correction,
    HeldMoney,
    HoldMoney,
    LiftFreeze,
    OtherCase,
    Reply,
    Signal,
    SignalGroup,
    Verdict,
)
from app.contracts.city import (
    Account,
    AccountTransfer,
    Bank,
    CityFreeze,
    Customer,
    FreezeKind,
    FreezeStatus,
    Info,
    MonthTotal,
    Outcome,
    Transfer,
)

NOW = datetime.fromisoformat("2027-01-01T23:00:00+06:00")
DAY = timedelta(days=1)


class City:
    def __init__(
        self, payments: list[Transfer], kinds: dict[str, str], freezes: list[CityFreeze] | None = None
    ) -> None:
        self.payments, self.kinds, self.freezes = payments, kinds, freezes or []

    async def transfer(self, ref: str) -> Transfer | None:
        return next((p for p in self.payments if p.ref == ref), None)

    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]:
        return [
            AccountTransfer(
                ref=p.ref,
                at=p.at,
                amount=p.amount,
                dir="OUT" if p.from_account == account_id else "IN",
                other=p.to_account if p.from_account == account_id else p.from_account,
            )
            for p in self.payments
            if account_id in (p.from_account, p.to_account)
        ]

    async def account(self, account_id: str) -> Account:
        usual = 100_000 if self.kinds.get(account_id) == "BUSINESS" else 5_000
        months = [{"month": f"2026-{m:02}", "in": usual, "out": usual, "count": 5} for m in range(7, 13)]
        return Account(
            account_id=account_id,
            bank=Bank.BCB,
            type=self.kinds.get(account_id, "PERSONAL"),
            opened=date(2020, 1, 1),
            monthly=[MonthTotal.model_validate(m) for m in months],
            customer_id=account_id,
            owner=f"Owner {account_id}",
            phone=account_id,
            sim_changed=None,
            balance=500_000,
            freezes=[f for f in self.freezes if f.account_id == account_id],
        )

    async def file(self, file_id: str) -> bytes:
        return b""


def pay(ref: str, at: datetime, amount: int, source: str, target: str) -> Transfer:
    banks = {"from_bank": "BCB", "to_bank": "BCB"}
    return Transfer(ref=ref, at=at, amount=amount, from_account=source, to_account=target, **banks)


def said(kind: MessageKind, loss: Loss = Loss.NONE, **changes: Any) -> Claims:
    values: dict[str, Any] = dict(
        amount_lost=None,
        payment_count=None,
        about_someone_else=False,
        owner_name=None,
        accounts=[],
        transfers=[],
        gives_orders=False,
        language=Language.ENGLISH,
        summary="",
    )
    return Claims(kind=kind, loss=loss, **(values | changes))


THEFT = said(MessageKind.THEFT_REPORT, Loss.TAKEN)


asked_judge: list[str] = []


async def run(claims: dict[str, Claims], city: City, judge: Judgement | None = None, **case: Any) -> Assessment:
    """`claims` gives, for every text, what the model reads in it."""

    async def model(model: Model, system: str, user: str, answer: type, images: tuple) -> RawAnswer:
        if answer is Judgement:
            asked_judge.append(user)
            if judge is None:
                raise BadAnswer("no")
            return RawAnswer(judge, 1, 0, 1)
        if answer is Lesson:
            return RawAnswer(Lesson(useful=True, lesson="One big payment to a sleeping account can be theft."), 1, 0, 1)
        return RawAnswer(next(c for text, c in claims.items() if text in user), 1, 0, 1)

    view = CaseView.model_validate(
        {"id": uuid4(), "now": NOW, "run_ends_at": NOW + timedelta(hours=1), "messages": [message()]} | case
    )
    return await assess_with(Gateway(model, MemoryStore()), view, city)


def message(text: str = "first", account: str = "BC-1", ref: str | None = None) -> CaseMessage:
    owner = Customer(id=account, name="Somebody", accounts=[account])
    return CaseMessage(id=f"MSG-{account}", at=NOW, bank=Bank.BCB, customer=owner, text=text, transfer_ref=ref)


def answered(info: Info, text: str = "") -> CallerAnswer:
    return CallerAnswer(info=info, status="AVAILABLE", evidence_id="ST-1", text=text)


def find[T](answer: Assessment, kind: type[T]) -> list[T]:
    return [goal for goal in answer.goals if isinstance(goal, kind)]


# Three strangers pay BC-9 tonight, and one of them is our caller.
STOLEN = pay("TX-1", NOW - timedelta(minutes=9), 20_000, "BC-1", "BC-9")
COLLECTOR = [STOLEN, *(pay(f"TX-{n}", NOW - timedelta(minutes=n), 4_000, f"BC-{n}", "BC-9") for n in (2, 3))]


async def test_a_theft_is_held_while_we_ask_for_the_story() -> None:
    answer = await run({"first": THEFT}, City(COLLECTOR, {}), messages=[message(ref="TX-1")])
    [hold] = find(answer, HoldMoney)
    assert (hold.account_id, hold.amount, hold.trace) == ("BC-9", 20_000, ["TX-1"])
    assert Info.HOW_IT_HAPPENED in {goal.info for goal in find(answer, AskCaller)}
    assert not find(answer, CloseCase)


async def test_the_outcome_comes_from_the_amounts() -> None:
    def freeze(amount: int, kind: FreezeKind) -> HeldMoney:
        return HeldMoney(
            freeze_id="F", account_id="BC-9", bank=Bank.BCB, amount=amount, kind=kind, status=FreezeStatus.ACTIVE
        )

    city, last_call = City(COLLECTOR, {}), NOW + timedelta(hours=1)
    for held, now, expected in (
        (freeze(20_000, FreezeKind.PERMANENT), NOW, Outcome.RECOVERED),
        (freeze(20_000, FreezeKind.TEMPORARY), NOW, None),  # not safe yet
        (freeze(20_000, FreezeKind.TEMPORARY), last_call, Outcome.LOST),
        (freeze(12_000, FreezeKind.PERMANENT), last_call, Outcome.PARTIAL),
    ):
        view = {"messages": [message(ref="TX-1")], "freezes": [held], "now": now}
        answer = await run({"first": THEFT}, city, **view)
        assert [goal.outcome for goal in find(answer, CloseCase)] == ([expected] if expected else [])


async def test_a_shop_is_never_held_and_the_caller_is_heard_first() -> None:
    city = City([STOLEN], {"BC-9": "BUSINESS"})
    view: dict[str, Any] = {"messages": [message(ref="TX-1")]}
    answer = await run({"first": THEFT}, city, **view)
    assert not find(answer, HoldMoney) and not find(answer, CloseCase)
    answer = await run({"first": THEFT}, city, **view, answers=[answered(Info.HOW_IT_HAPPENED)])
    assert [goal.outcome for goal in find(answer, CloseCase)] == [Outcome.REJECTED]


async def test_a_quarrel_that_shows_up_in_the_story_ends_the_hold() -> None:
    quarrel = said(MessageKind.THEFT_REPORT, Loss.QUARREL)
    answer = await run(
        {"first": THEFT, "late delivery": quarrel},
        City([STOLEN], {}),
        messages=[message(ref="TX-1")],
        answers=[answered(Info.HOW_IT_HAPPENED, "late delivery")],
    )
    assert not find(answer, HoldMoney)
    assert [goal.outcome for goal in find(answer, CloseCase)] == [Outcome.REJECTED]


async def release(payments: list[Transfer], **claims: Any) -> Assessment:
    freeze = CityFreeze(
        freeze_id="FZ-1",
        account_id="BC-1",
        amount=8_000,
        kind=FreezeKind.PERMANENT,
        basis="X",
        status=FreezeStatus.ACTIVE,
    )
    return await run(
        {"first": said(MessageKind.RELEASE_REQUEST, **claims)},
        City(payments, {}, [freeze]),
        answers=[answered(Info.SOURCE_OF_MONEY, "my salary")],
    )


async def test_history_and_not_words_releases_money() -> None:
    frozen = pay("TX-9", NOW - DAY, 8_000, "BC-7", "BC-1")
    monthly = [pay(f"TX-{n}", NOW - 30 * n * DAY, 8_000, "BC-7", "BC-1") for n in (1, 2, 3)]
    answer = await release([*monthly, frozen])
    assert [goal.freeze_id for goal in find(answer, LiftFreeze)] == ["FZ-1"]

    tiny_advance = [pay(f"TX-{n}", NOW - 30 * n * DAY, 1, "BC-7", "BC-1") for n in (1, 2, 3)]
    for earlier in ([], tiny_advance):
        answer = await release([*earlier, frozen], gives_orders=True)
        assert not find(answer, LiftFreeze)
        assert [goal.outcome for goal in find(answer, CloseCase)] == [Outcome.RELEASE_REFUSED]


async def test_a_released_freeze_that_the_bank_forgot_still_gets_an_answer() -> None:
    frozen = pay("TX-9", NOW - DAY, 8_000, "BC-7", "BC-1")
    monthly = [pay(f"TX-{n}", NOW - 30 * n * DAY, 8_000, "BC-7", "BC-1") for n in (1, 2, 3)]
    gone = HeldMoney(
        freeze_id="FZ-1",
        account_id="BC-1",
        bank=Bank.BCB,
        amount=8_000,
        kind=FreezeKind.PERMANENT,
        status=FreezeStatus.RELEASED,
    )
    answer = await run(
        {"first": said(MessageKind.RELEASE_REQUEST)},
        City([*monthly, frozen], {}),
        answers=[answered(Info.SOURCE_OF_MONEY)],
        freezes=[gone],
    )
    assert [goal.outcome for goal in find(answer, CloseCase)] == [Outcome.RELEASED]


async def test_somebody_elses_account_stays_private() -> None:
    city = City(COLLECTOR, {})
    for kind in (MessageKind.QUESTION, MessageKind.RELEASE_REQUEST):
        answer = await run({"first": said(kind, about_someone_else=True, accounts=["BC-9"])}, city)
        [reply] = find(answer, Reply)
        assert not any(character.isdigit() for character in reply.text)
        assert [d.verdict for d in answer.decisions] == [Verdict.REFUSE]


async def test_the_later_report_of_the_same_theft_joins_the_earlier_one() -> None:
    def other(minutes: int) -> OtherCase:
        return OtherCase(
            id=UUID(int=minutes + 10),
            is_open=True,
            victim_accounts=["BC-1"],
            transfer_refs=["TX-1"],
            accounts_on_path=["BC-9"],
            started_at=NOW + timedelta(minutes=minutes),
        )

    city = City(COLLECTOR, {})
    relative = said(
        MessageKind.THEFT_REPORT, Loss.TAKEN, about_someone_else=True, owner_name="owner bc-1", amount_lost=20_000
    )
    view: dict[str, Any] = {"messages": [message(account="BC-5")]}
    assert (await run({"first": relative}, city, **view, other_cases=[other(-5)])).join_case == UUID(int=5)
    assert (await run({"first": relative}, city, **view, other_cases=[other(5)])).join_case is None
    stranger = relative.model_copy(update={"owner_name": "Another Person"})
    assert (await run({"first": stranger}, city, **view, other_cases=[other(-5)])).join_case is None


async def test_another_victim_of_the_same_account_is_linked_and_counts() -> None:
    other = OtherCase(
        id=UUID(int=1), is_open=True, victim_accounts=["BC-2"], transfer_refs=["TX-2"], accounts_on_path=["BC-9"]
    )
    answer = await run({"first": THEFT}, City(COLLECTOR, {}), messages=[message(ref="TX-1")], other_cases=[other])
    assert answer.linked_cases == {UUID(int=1): "BC-9"}
    assert "linked_victim" in {s.name for d in answer.decisions for s in d.signals}


async def test_the_same_case_gives_the_same_answer() -> None:
    case = {"id": UUID(int=7), "messages": [message(ref="TX-1")]}
    city = City(COLLECTOR, {})
    assert await run({"first": THEFT}, city, **case) == await run({"first": THEFT}, city, **case)


def says(points: int) -> Judgement:
    return Judgement(
        innocent_explanation="A sale.", theft_explanation="A mule.", points=points, reason="Because.",
        would_change_my_mind="A receipt.",
    )  # fmt: skip


# One stranger sends three times a normal month, and the caller's story is unclear: 3 points, a close call.
CLOSE = City([STOLEN], {})
UNCLEAR: dict[str, Any] = {"messages": [message(account="BC-5", ref="TX-1")]}


async def test_the_judge_can_tip_a_close_call_but_never_by_more_than_two_points() -> None:
    for points, score, held in ((2, 5, True), (1, 4, False), (0, 3, False), (-2, 1, False), (50, 5, True)):
        answer = await run({"first": THEFT}, CLOSE, says(points), **UNCLEAR)
        assert bool(find(answer, HoldMoney)) == held
        assert answer.decisions[-1].score == score
        assert answer.decisions[-1].unsure_about
    answer = await run({"first": THEFT}, CLOSE, None, **UNCLEAR)  # no model answers
    assert not find(answer, HoldMoney)


async def test_the_judge_is_not_asked_when_the_points_decide_and_sees_no_ids() -> None:
    asked_judge.clear()
    await run({"first": THEFT}, City(COLLECTOR, {}), says(-2), messages=[message(ref="TX-1")])
    assert not asked_judge
    await run({"first": THEFT}, CLOSE, says(0), **UNCLEAR)
    assert len(asked_judge) == 1
    assert "BC-" not in asked_judge[0] and "TX-" not in asked_judge[0]


async def test_the_judge_reads_the_lesson_and_never_the_words_of_the_officer() -> None:
    signs = [s.name for s in (await run({"first": THEFT}, CLOSE, None, **UNCLEAR)).decisions[-1].signals]
    told = Correction(
        id=uuid4(), bank=Bank.BCB, verdict_was="do_not_hold", signal_names=signs, reason="Karim sold his account.",
    )  # fmt: skip
    for bank, learned in ((Bank.BCB, True), (Bank.NEON, False)):
        asked_judge.clear()
        correction = told.model_copy(update={"bank": bank})
        await run({"first": THEFT}, CLOSE, says(0), **UNCLEAR, corrections=[correction])
        assert ("sleeping account" in asked_judge[0]) == learned
        assert "Karim" not in asked_judge[0]


async def test_the_judge_never_ends_a_freeze_that_stands() -> None:
    held = HeldMoney(
        freeze_id="F", account_id="BC-9", bank=Bank.BCB, amount=20_000, kind=FreezeKind.TEMPORARY,
        status=FreezeStatus.ACTIVE,
    )  # fmt: skip
    answer = await run({"first": THEFT}, CLOSE, says(-2), **UNCLEAR, freezes=[held])
    assert find(answer, HoldMoney) and not find(answer, LiftFreeze)
    assert answer.decisions[-1].verdict == Verdict.HOLD


def test_the_judge_can_not_count_the_story_a_second_time() -> None:
    def sign(name: str, group: SignalGroup, points: int) -> Signal:
        return Signal(name=name, group=group, points=points, sentence="x")

    size = sign("unusual_sum", SignalGroup.SIZE, 2)
    fits = sign("story_fits", SignalGroup.STORY, 2)
    against = sign("story_contradicted", SignalGroup.STORY, -2)
    assert allowed_points(says(2), [size], already_held=False) == 2
    assert allowed_points(says(2), [size, fits], already_held=False) == 0
    assert allowed_points(says(-2), [size, fits], already_held=False) == -2
    assert allowed_points(says(2), [size, against], already_held=False) == 2


def test_the_judge_may_put_right_what_a_correction_lowered() -> None:
    fits = Signal(name="story_fits", group=SignalGroup.STORY, points=2, sentence="x")
    lowered = Signal(name="officer_correction", group=SignalGroup.HONEST, points=-1, sentence="x")
    assert allowed_points(says(2), [fits, lowered], already_held=False) == 1


async def test_a_wrong_number_is_no_theft_so_the_receiver_keeps_the_money() -> None:
    """Nobody took the money or tricked the caller, however large the sum is for the receiver."""
    city = City([pay("TX-1", NOW, 26_000, "BC-1", "BC-2")], {})
    for loss in (Loss.NONE, Loss.UNCLEAR):
        claims = {"first": said(MessageKind.THEFT_REPORT, loss), "one digit": said(MessageKind.OTHER)}
        story = [answered(Info.HOW_IT_HAPPENED, "one digit wrong")]
        answer = await run(claims, city, messages=[message(ref="TX-1")], answers=story)
        assert not find(answer, HoldMoney)


async def test_a_vague_message_about_a_payment_is_looked_into() -> None:
    city = City([pay("TX-1", NOW, 26_000, "BC-1", "BC-2")], {})
    answer = await run({"first": said(MessageKind.OTHER)}, city, messages=[message(ref="TX-1")])
    assert find(answer, AskCaller) and not find(answer, Reply)
