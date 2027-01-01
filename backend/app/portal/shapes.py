"""What the portal API answers. frontend/src/lib/types.ts has the same types; keep the two in step."""

from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.contracts.city import Bank

Role = Literal["ADMIN", "OFFICER"]
Viewer = Literal["caller_bank", "path_bank", "admin"]


NO_NUL = r"^[^\x00]*$"  # Postgres can't store that character


def words(shortest: int, longest: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=shortest, max_length=longest, pattern=NO_NUL)


Email = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=200, pattern=r"^[^@\s\x00]+@[^@\s\x00]+$")
]

# --- What people send ----------------------------------------------------------


class SignIn(BaseModel):
    # An email, or a plain name such as "admin"
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=200, pattern=NO_NUL)]
    password: Annotated[str, StringConstraints(max_length=200)]


class SignUp(SignIn):
    email: Email
    bank: Bank
    name: Annotated[str, words(1, 100)]
    password: Annotated[str, StringConstraints(min_length=10, max_length=200)]


class NoticeInput(BaseModel):
    title: Annotated[str, words(1, 120)]
    body: Annotated[str, words(1, 1000)]


class CorrectionInput(BaseModel):
    reason: Annotated[str, words(10, 1000)]


class LearnInput(BaseModel):
    learning: bool


# --- What they get -------------------------------------------------------------


class Me(BaseModel):
    id: UUID
    name: str
    email: str
    role: Role
    bank: Bank | None
    bank_status: str | None

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"


class RunRow(BaseModel):
    id: UUID
    city_run_id: str
    is_test: bool
    status: str
    starts_at: datetime | None
    ends_at: datetime | None
    city_now: datetime | None
    connected_banks: list[str]


class Money(BaseModel):
    """Whole Taka. `stolen` is what the victims lost; the others say where it is now."""

    stolen: int = 0
    held: int = 0
    free: int = 0
    cashed: int = 0
    spent: int = 0


class CaseRow(BaseModel):
    id: UUID
    city_case_id: str | None
    status: str
    outcome: str | None
    opened_at: datetime
    closed_at: datetime | None
    summary: str
    money: Money
    urgent: list[str]
    unsure: list[str]
    llm_cost_usd: float


class CallerFile(BaseModel):
    id: str
    name: str


class CallerMessage(BaseModel):
    id: str
    at: datetime
    bank: str
    customer_name: str
    text: str
    reply: str | None
    files: list[CallerFile]


class UsedCorrection(BaseModel):
    id: UUID
    reason: str


class GivenCorrection(BaseModel):
    reason: str
    by: str
    at: datetime


class DecisionCard(BaseModel):
    id: UUID
    at: datetime
    subject: str
    bank: str
    verdict: str
    reason: str
    score: int | None
    signals: list[dict[str, Any]]
    documents: list[str]
    evidence: list[str]
    confidence: str
    unsure_about: list[str]
    corrections_used: list[UsedCorrection]
    correction: GivenCorrection | None
    can_correct: bool


class Freeze(BaseModel):
    id: UUID
    city_freeze_id: str
    case_id: UUID | None
    city_case_id: str | None
    account: str
    bank: str
    amount: int
    kind: str
    status: str
    basis: str
    lapses_at: datetime | None


class MapNode(BaseModel):
    """`id` is ours, because two masked accounts can look the same."""

    id: UUID
    account: str
    bank: str | None
    state: str
    stolen_amount: int


class MapEdge(BaseModel):
    ref: str
    at: datetime
    from_node: UUID
    to_node: UUID
    amount: int
    stolen_amount: int


class MoneyMapView(BaseModel):
    nodes: list[MapNode]
    edges: list[MapEdge]


class StepRow(BaseModel):
    id: UUID
    at: datetime
    kind: str
    title: str
    reason: str
    result: str
    failed: bool
    caller_words_hidden: bool
    documents: list[str]
    evidence: list[str]


class LinkRow(BaseModel):
    case_id: UUID
    city_case_id: str | None
    account: str
    can_open: bool


class CaseDetail(CaseRow):
    viewer: Viewer
    city_now: datetime | None
    message_to_caller: str | None
    report_to_bank: str | None
    messages: list[CallerMessage]
    decisions: list[DecisionCard]
    freezes: list[Freeze]
    money_map: MoneyMapView
    steps: list[StepRow]
    links: list[LinkRow]


class DocumentRow(BaseModel):
    id: str
    issuer: str
    title: str
    issued: date | None
    effective: date | None
    replaces: str | None
    summary: str
    has_pdf: bool


class BankDocument(DocumentRow):
    text: str


class NoticeRow(BaseModel):
    id: UUID
    title: str
    body: str
    created_at: datetime


class Officer(BaseModel):
    name: str
    email: str


class BankRow(BaseModel):
    id: str
    name: str
    status: str
    connected: bool
    officer: Officer | None
    cases: int
    failures: int


class Overview(BaseModel):
    open_cases: int
    urgent_cases: int
    unsure_cases: int
    closed_cases: int
    money: Money
    llm_cost_usd: float
    failures: int


class ActivityItem(BaseModel):
    id: UUID
    at: datetime
    case_id: UUID
    city_case_id: str | None
    bank: str | None
    kind: str
    title: str
    result: str
    failed: bool


class CostLine(BaseModel):
    name: str
    calls: int
    cost_usd: float


class CaseCost(BaseModel):
    case_id: UUID
    city_case_id: str | None
    summary: str
    calls: int
    cost_usd: float


class Costs(BaseModel):
    total_usd: float
    calls: int
    failed_calls: int
    by_job: list[CostLine]
    by_model: list[CostLine]
    by_case: list[CaseCost]


class CorrectionRowView(BaseModel):
    """For the admin: one correction, and whether we learn from it."""

    id: UUID
    bank: str
    officer: str
    at: datetime
    verdict_was: str
    signs: list[str]
    reason: str
    learning: bool
