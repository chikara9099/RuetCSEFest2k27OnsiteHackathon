"""The line between Engine and Brain: the Engine sends a CaseView, the Brain answers with an Assessment."""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Protocol, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, model_validator

from app.answers.rule_cards import Rule
from app.contracts.city import (
    Attachment,
    Bank,
    CityReader,
    Customer,
    FreezeKind,
    FreezeStatus,
    Info,
    Outcome,
)

# --- What the Brain receives ---------------------------------------------------


class CaseMessage(BaseModel):
    """The text is a claim by the caller. The customer and the bank are always true."""

    id: str
    at: datetime
    bank: Bank
    customer: Customer
    text: str
    transfer_ref: str | None = None
    attachments: list[Attachment] = []


class CallerAnswer(BaseModel):
    """One thing we asked for. `evidence_id` is missing while we wait, or if the caller has nothing."""

    info: Info
    message_id: str | None = None
    status: Literal["ASKED", "AVAILABLE", "LATER", "NONE"]
    evidence_id: str | None = None
    text: str = ""
    attachments: list[Attachment] = []


class SentCode(BaseModel):
    """The code the city sent to the phone on the account. Compare it with the caller's ONE_TIME_CODE."""

    account_id: str
    code: str


class HeldMoney(BaseModel):
    freeze_id: str
    account_id: str
    bank: Bank
    amount: int
    kind: FreezeKind
    status: FreezeStatus
    since: datetime | None = None  # when the bank first accepted it. Payments after that can't carry this money away


class OtherCase(BaseModel):
    """Another case of this run, so that the Brain can spot the same theft or the same criminal account."""

    id: UUID
    is_open: bool
    victim_accounts: list[str]
    transfer_refs: list[str]
    accounts_on_path: list[str]
    started_at: datetime | None = None  # when its first message came. The later case joins the earlier one


class Correction(BaseModel):
    """An officer said that a past decision was wrong. With the limits on, it moves a score by one point at most."""

    id: UUID
    bank: Bank
    verdict_was: str
    reason: str
    signal_names: list[str]
    decision_id: UUID | None = None  # the decision that was wrong
    officer: UUID | None = None
    points: dict[str, int] = {}  # what each sign was worth then


class CaseView(BaseModel):
    """Everything we know about one case now. A message starts as its own case until the Brain joins it."""

    id: UUID
    now: datetime  # the city's clock
    run_ends_at: datetime
    messages: list[CaseMessage]
    answers: list[CallerAnswer] = []
    codes: list[SentCode] = []
    freezes: list[HeldMoney] = []  # our own, and any old one we released: the bank forgets it after that
    other_cases: list[OtherCase] = []
    corrections: list[Correction] = []


# --- What the Brain answers ----------------------------------------------------


class HoldMoney(BaseModel):
    kind: Literal["hold_money"] = "hold_money"
    account_id: str
    bank: Bank
    amount: int = Field(gt=0)  # whole Taka, only the stolen money still there
    trace: list[str] = Field(min_length=1)  # TX- ids that brought it here
    urgency: int = Field(ge=1, le=3)  # 1 = wallet, or money already moving
    decision_id: UUID


class LiftFreeze(BaseModel):
    kind: Literal["lift_freeze"] = "lift_freeze"
    freeze_id: str
    account_id: str
    bank: Bank
    reason: str
    trace: list[str] = []  # the frozen payment: BCB and OHB ask for it
    decision_id: UUID


class AskCaller(BaseModel):
    kind: Literal["ask_caller"] = "ask_caller"
    info: Info
    message_id: str | None = None  # whom to ask, when a case has several callers


class SendCode(BaseModel):
    """Send a one-time code to the phone on an account, to check who is calling (CN-02)."""

    kind: Literal["send_code"] = "send_code"
    account_id: str


class WatchAccount(BaseModel):
    kind: Literal["watch_account"] = "watch_account"
    account_id: str
    minutes: int = Field(default=30, ge=5, le=30)


class Reply(BaseModel):
    """Answers a message that needs no case."""

    kind: Literal["reply"] = "reply"
    message_id: str
    text: str


class CloseCase(BaseModel):
    """The Engine sends it only when nothing is pending."""

    kind: Literal["close_case"] = "close_case"
    outcome: Outcome
    message_to_caller: str
    report_to_bank: str
    evidence: list[str]


Goal = Annotated[
    HoldMoney | LiftFreeze | AskCaller | SendCode | WatchAccount | Reply | CloseCase,
    Field(discriminator="kind"),
]


class Verdict(StrEnum):
    HOLD = "hold"
    DO_NOT_HOLD = "do_not_hold"
    RELEASE = "release"
    KEEP_FROZEN = "keep_frozen"
    ANSWER = "answer"
    REFUSE = "refuse"


class SignalGroup(StrEnum):
    STORY = "story"
    SIZE = "size"
    SPEED = "speed"
    NETWORK = "network"
    IDENTITY = "identity"
    HONEST = "honest"


class Signal(BaseModel):
    name: str  # short and stable, such as "first_payment"
    group: SignalGroup
    points: int  # above zero points to theft, below zero to an honest account
    sentence: str  # one plain sentence for the officer
    evidence: list[str] = []


class Decision(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    subject: str  # the account, freeze or message it is about
    bank: Bank
    verdict: Verdict
    reason: str  # one or two plain sentences
    score: int | None = None
    signals: list[Signal] = []
    documents: list[str] = []
    evidence: list[str] = []
    confidence: Literal["high", "medium", "low"]
    unsure_about: list[str] = []
    corrections_used: list[UUID] = []

    @model_validator(mode="after")
    def say_what_is_unsure(self) -> Self:
        if self.confidence != "high" and not self.unsure_about:
            raise ValueError("unsure_about must not be empty unless confidence is high")
        return self


class MoneyState(StrEnum):
    VICTIM = "victim"
    HELD = "held"
    FREE = "free"
    MOVED_ON = "moved_on"
    CASHED = "cashed"
    SPENT = "spent"  # it reached an honest shop


class MoneyNode(BaseModel):
    account_id: str  # or CASH
    bank: Bank | None
    state: MoneyState
    stolen_amount: int = Field(ge=0)


class MoneyEdge(BaseModel):
    ref: str
    at: datetime
    from_account: str
    to_account: str
    amount: int
    stolen_amount: int = Field(ge=0)


class MoneyMap(BaseModel):
    nodes: list[MoneyNode] = []
    edges: list[MoneyEdge] = []


class Assessment(BaseModel):
    goals: list[Goal] = []
    decisions: list[Decision] = []
    money_map: MoneyMap = MoneyMap()
    join_case: UUID | None = None  # this message belongs to that other case
    linked_cases: dict[UUID, str] = {}  # other victims -> the criminal account we share


class ReadRule(Protocol):
    """Turns a bank's new document into rule cards. None if it can't be sure, and then the old cards go on.

    `case_id` is a case that the change touches: it carries the cost.
    """

    async def __call__(
        self, document_id: str, text: str, bank: Bank, before: Sequence[Rule], case_id: UUID | None
    ) -> list[Rule]: ...


class Assess(Protocol):
    """Safe to call again: it never changes anything in the city."""

    async def __call__(self, case: CaseView, city: CityReader) -> Assessment: ...
