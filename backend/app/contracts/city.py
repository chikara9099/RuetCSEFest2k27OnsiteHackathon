"""Byte City's own records and events, exactly as its API sends them."""

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

CASH = "CASH"  # stands in place of an account when money is paid in or taken out


class Bank(StrEnum):
    BCB = "BCB"
    DOEL = "DOEL"
    NEON = "NEON"
    OHB = "OHB"
    SKY = "SKY"


BANK_OF_PREFIX = {"BC": Bank.BCB, "DW": Bank.DOEL, "NB": Bank.NEON, "OH": Bank.OHB, "SK": Bank.SKY}


def bank_of(account_id: str | None) -> Bank | None:
    """An account id starts with its bank's letters. None for CASH and for ids of other things."""
    prefix, dash, _ = (account_id or "").partition("-")
    return BANK_OF_PREFIX.get(prefix) if dash else None


class FreezeStatus(StrEnum):
    STARTING = "STARTING"
    ACTIVE = "ACTIVE"
    UNDER_REVIEW = "UNDER_REVIEW"
    LAPSED = "LAPSED"
    RELEASED = "RELEASED"


class FreezeKind(StrEnum):
    TEMPORARY = "TEMPORARY"
    PERMANENT = "PERMANENT"


class Info(StrEnum):
    """The only things we can ask a caller for."""

    TRANSACTION_ID = "TRANSACTION_ID"
    AMOUNT_AND_TIME = "AMOUNT_AND_TIME"
    RECIPIENT = "RECIPIENT"
    PAYMENT_PROOF = "PAYMENT_PROOF"
    ONE_TIME_CODE = "ONE_TIME_CODE"
    RECENT_ACTIVITY = "RECENT_ACTIVITY"
    POLICE_REPORT = "POLICE_REPORT"
    HOW_IT_HAPPENED = "HOW_IT_HAPPENED"
    SOURCE_OF_MONEY = "SOURCE_OF_MONEY"


class Outcome(StrEnum):
    RECOVERED = "RECOVERED"
    PARTIAL = "PARTIAL"
    LOST = "LOST"
    REJECTED = "REJECTED"
    DUPLICATE = "DUPLICATE"
    RELEASED = "RELEASED"
    RELEASE_REFUSED = "RELEASE_REFUSED"


class CityModel(BaseModel):
    """The city may add a field. That must not stop us, so unknown fields are kept."""

    model_config = ConfigDict(extra="allow")


# --- Records -----------------------------------------------------------------


class Attachment(CityModel):
    id: str
    name: str
    content_type: str
    url: str


class Customer(CityModel):
    id: str
    name: str
    accounts: list[str]


class Transfer(CityModel):
    ref: str
    at: datetime
    amount: int
    memo: str = ""
    from_account: str
    from_bank: str | None = None
    to_account: str
    to_bank: str | None = None


class AccountTransfer(CityModel):
    """One line of an account's history. An unconnected bank sends `dealt_before`, not `other` and `memo`."""

    ref: str
    at: datetime
    dir: Literal["IN", "OUT"]
    amount: int
    other_bank: str | None = None
    other: str | None = None
    memo: str | None = None
    dealt_before: bool | None = None


class MonthTotal(CityModel):
    month: str
    total_in: int = Field(alias="in")
    total_out: int = Field(alias="out")
    count: int


class CityFreeze(CityModel):
    freeze_id: str
    account_id: str
    amount: int
    kind: FreezeKind
    basis: str
    status: FreezeStatus


class LimitedAccount(CityModel):
    """What a bank that is not connected shares."""

    view: Literal["LIMITED"] = "LIMITED"
    account_id: str
    bank: Bank
    type: str
    opened: date
    monthly: list[MonthTotal]
    own_freezes: list[CityFreeze] = []


class Account(CityModel):
    view: Literal["FULL"] = "FULL"
    account_id: str
    bank: Bank
    type: str
    opened: date
    monthly: list[MonthTotal]
    customer_id: str
    owner: str
    phone: str
    sim_changed: datetime | date | None
    balance: int
    freezes: list[CityFreeze] = []


class CityReader(Protocol):
    """Read-only, cached and rate-limited. The Engine provides it."""

    async def transfer(self, ref: str) -> Transfer | None: ...
    async def account(self, account_id: str) -> Account | LimitedAccount: ...
    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]: ...
    async def file(self, file_id: str) -> bytes: ...


# --- Events ------------------------------------------------------------------


class EventBase(CityModel):
    run_id: str
    n: int
    at: datetime


class ConnectionCheck(EventBase):
    kind: Literal["CONNECTION_CHECK"]


class BankJoined(EventBase):
    kind: Literal["BANK_JOINED"]
    bank: Bank
    name: str
    token: str


class RunStarted(EventBase):
    kind: Literal["RUN_STARTED"]
    starts_at: datetime
    ends_at: datetime
    seconds_per_minute: float


class MessageReceived(EventBase):
    kind: Literal["MESSAGE"]
    id: str
    bank: Bank
    customer: Customer
    text: str
    transfer_ref: str | None = None
    attachments: list[Attachment] = []


class ActionResult(EventBase):
    kind: Literal["ACTION_RESULT"]
    action_id: str
    result: dict[str, Any]


class CallerUpdate(EventBase):
    kind: Literal["CALLER_UPDATE"]
    message_id: str
    info: Info
    evidence_id: str
    text: str = ""
    attachments: list[Attachment] = []


class TransferSeen(EventBase):
    kind: Literal["TRANSFER_SEEN"]
    action_id: str
    account_id: str
    transfer: dict[str, Any]


class FreezeLapsed(EventBase):
    kind: Literal["FREEZE_LAPSED"]
    freeze_id: str
    account_id: str
    amount: int


class RuleChange(EventBase):
    kind: Literal["RULE_CHANGE"]
    bank: Bank
    withdrawn: str | None = None
    document: dict[str, Any]
    freezes_under_review: list[Any] = []


class RunEnded(EventBase):
    kind: Literal["RUN_ENDED"]


CityEvent = Annotated[
    ConnectionCheck
    | BankJoined
    | RunStarted
    | MessageReceived
    | ActionResult
    | CallerUpdate
    | TransferSeen
    | FreezeLapsed
    | RuleChange
    | RunEnded,
    Field(discriminator="kind"),
]
city_event: TypeAdapter[CityEvent] = TypeAdapter(CityEvent)
