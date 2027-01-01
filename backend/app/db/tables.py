"""Every table of the system. Our own ids are UUIDs. Ids from the city are text and only unique inside one run."""

from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Numeric, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Json = dict[str, Any]


class Base(DeclarativeBase):
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        str: Text,
        int: BigInteger,
        Json: JSONB,
        list[str]: JSONB,
        list[Json]: JSONB,
    }


class HasId:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


# --- What the city sent (A) --------------------------------------------------


class Run(HasId, Base):
    """R-1 is reused by every new server, so a run is city URL + run id + fingerprint of its bank tokens."""

    __tablename__ = "runs"
    __table_args__ = (UniqueConstraint("city_url", "city_run_id", "fingerprint"),)
    city_url: Mapped[str]
    city_run_id: Mapped[str]
    fingerprint: Mapped[str]
    is_test: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(default="JOINING")
    starts_at: Mapped[datetime | None]
    ends_at: Mapped[datetime | None]
    seconds_per_minute: Mapped[float | None]
    # city_now = clock_city_at + (now - clock_real_at) * 60 / seconds_per_minute
    clock_city_at: Mapped[datetime | None]
    clock_real_at: Mapped[datetime | None]
    connected_banks: Mapped[list[str]] = mapped_column(default=list)


class Event(HasId, Base):
    """Every event as it came. The unique pair makes a repeated event harmless."""

    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("run_id", "n"),
        Index("ix_events_waiting", "run_id", "n", postgresql_where="processed_at IS NULL"),
    )
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    n: Mapped[int]
    kind: Mapped[str]
    at: Mapped[datetime]
    body: Mapped[Json]
    processed_at: Mapped[datetime | None]


# --- The case file (A) -------------------------------------------------------


class Case(HasId, Base):
    __tablename__ = "cases"
    __table_args__ = (UniqueConstraint("run_id", "city_case_id"),)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"), index=True)
    city_case_id: Mapped[str | None]  # empty until we open it in the city
    status: Mapped[str] = mapped_column(default="OPEN")  # OPEN, CLOSED, ANSWERED (a reply was enough)
    opened_at: Mapped[datetime]
    closed_at: Mapped[datetime | None]
    summary: Mapped[str] = mapped_column(default="")
    outcome: Mapped[str | None]
    message_to_caller: Mapped[str | None]
    report_to_bank: Mapped[str | None]


class Message(HasId, Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("run_id", "city_message_id"),)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    case_id: Mapped[UUID | None] = mapped_column(ForeignKey("cases.id"), index=True)
    city_message_id: Mapped[str]
    at: Mapped[datetime]
    bank: Mapped[str]
    customer_id: Mapped[str]
    customer_name: Mapped[str]
    customer_accounts: Mapped[list[str]]
    text: Mapped[str]
    transfer_ref: Mapped[str | None]
    reply: Mapped[str | None]


class Evidence(HasId, Base):
    """Something that may support a request: a looked-up account, a trace, a statement, a file or an approval."""

    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("case_id", "evidence_id"),)
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"))
    evidence_id: Mapped[str]
    kind: Mapped[str]  # TRACE, ACCOUNT, STATEMENT, FILE, APPROVAL
    info: Mapped[str | None]  # what we asked for, such as POLICE_REPORT
    message_id: Mapped[str | None]  # the caller who gave it
    account_id: Mapped[str | None]
    amount: Mapped[int | None]
    text: Mapped[str] = mapped_column(default="")
    at: Mapped[datetime]


class File(HasId, Base):
    __tablename__ = "files"
    __table_args__ = (UniqueConstraint("run_id", "city_file_id"),)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    case_id: Mapped[UUID | None] = mapped_column(ForeignKey("cases.id"), index=True)
    city_file_id: Mapped[str]
    name: Mapped[str]
    content: Mapped[bytes | None]
    reading: Mapped[Json | None]  # what the Brain read in it


class Step(HasId, Base):
    """The timeline an officer reads. Write it only through app.db.steps.record_step."""

    __tablename__ = "steps"
    __table_args__ = (Index("ix_steps_case_at", "case_id", "at", "created_at"),)
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"))
    at: Mapped[datetime]  # the city's clock
    kind: Mapped[str]
    title: Mapped[str]
    reason: Mapped[str] = mapped_column(default="")
    result: Mapped[str] = mapped_column(default="")
    failed: Mapped[bool] = mapped_column(default=False)
    account_id: Mapped[str | None]
    bank: Mapped[str | None]  # whose account, customer or failure it is about. view_case decides by it
    has_caller_words: Mapped[bool] = mapped_column(default=False)
    documents: Mapped[list[str]] = mapped_column(default=list)
    evidence: Mapped[list[str]] = mapped_column(default=list)
    decision_id: Mapped[UUID | None] = mapped_column(ForeignKey("decisions.id"))


# --- What the Brain decided (B) ----------------------------------------------


class DecisionRow(HasId, Base):
    __tablename__ = "decisions"
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"), index=True)
    at: Mapped[datetime]
    subject: Mapped[str]
    bank: Mapped[str]
    verdict: Mapped[str]
    reason: Mapped[str]
    score: Mapped[int | None]
    signals: Mapped[list[Json]]
    documents: Mapped[list[str]]
    evidence: Mapped[list[str]]
    confidence: Mapped[str]
    unsure_about: Mapped[list[str]]
    corrections_used: Mapped[list[str]] = mapped_column(default=list)


class MoneyNodeRow(HasId, Base):
    __tablename__ = "money_nodes"
    __table_args__ = (
        UniqueConstraint("case_id", "account_id"),
        Index("ix_money_nodes_account", "account_id"),
    )
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"))
    account_id: Mapped[str]
    bank: Mapped[str | None]
    state: Mapped[str]
    stolen_amount: Mapped[int]


class MoneyEdgeRow(HasId, Base):
    __tablename__ = "money_edges"
    __table_args__ = (UniqueConstraint("case_id", "ref"),)
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"))
    ref: Mapped[str]
    at: Mapped[datetime]
    from_account: Mapped[str]
    to_account: Mapped[str]
    amount: Mapped[int]
    stolen_amount: Mapped[int]


class CaseLink(HasId, Base):
    """Two victims whose money went to the same criminal account."""

    __tablename__ = "case_links"
    __table_args__ = (UniqueConstraint("case_id", "other_case_id", "account_id"),)
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"))
    other_case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"))
    account_id: Mapped[str]


class LlmCall(HasId, Base):
    """One call to OpenAI. The sum of cost_usd over a case is the case's LLM cost."""

    __tablename__ = "llm_calls"
    case_id: Mapped[UUID | None] = mapped_column(ForeignKey("cases.id"), index=True)
    job: Mapped[str]
    model: Mapped[str]
    prompt_version: Mapped[str]
    input_hash: Mapped[str] = mapped_column(index=True)  # the same input is never paid for twice
    output: Mapped[Json | None]
    input_tokens: Mapped[int] = mapped_column(default=0)
    cached_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6, asdecimal=False), default=0)
    milliseconds: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None]


# --- What we asked the city to do (A) ------------------------------------------


class Action(HasId, Base):
    """Saved BEFORE it is sent. Its id is the Idempotency-Key.

    SAVED -> SENT (202) -> DONE, or SAVED -> UNKNOWN (no answer): look at LIST_REQUESTS before sending again.
    """

    __tablename__ = "actions"
    __table_args__ = (UniqueConstraint("case_id", "intent"),)
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"))
    intent: Mapped[str]  # the same wish gives the same text, so it is never sent twice
    city_action_id: Mapped[str | None] = mapped_column(index=True)
    type: Mapped[str]
    request: Mapped[Json]
    state: Mapped[str] = mapped_column(default="SAVED")  # SAVED, SENT, UNKNOWN, DONE, FAILED
    attempts: Mapped[int] = mapped_column(default=0)
    sent_at: Mapped[datetime | None]
    ready_at: Mapped[datetime | None]
    result: Mapped[Json | None]
    decision_id: Mapped[UUID | None] = mapped_column(ForeignKey("decisions.id"))


class FreezeRow(HasId, Base):
    __tablename__ = "freezes"
    __table_args__ = (UniqueConstraint("run_id", "city_freeze_id"),)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    case_id: Mapped[UUID | None] = mapped_column(ForeignKey("cases.id"), index=True)
    city_freeze_id: Mapped[str]
    account_id: Mapped[str]
    bank: Mapped[str]
    amount: Mapped[int]
    kind: Mapped[str]
    status: Mapped[str]
    basis: Mapped[str]
    lapses_at: Mapped[datetime | None]  # our estimate, for temporary freezes


class Timer(HasId, Base):
    """Wakes a case at a city time: renew a freeze, list a ghost request again, sweep before the end."""

    __tablename__ = "timers"
    __table_args__ = (Index("ix_timers_waiting", "run_id", "due_at", postgresql_where="fired_at IS NULL"),)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id"))
    case_id: Mapped[UUID | None] = mapped_column(ForeignKey("cases.id"))
    kind: Mapped[str]
    due_at: Mapped[datetime]  # the city's clock
    fired_at: Mapped[datetime | None]


# --- Library and rules (A, C) --------------------------------------------------


class Document(Base):
    """The bank documents, the same in every run."""

    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(primary_key=True)
    issuer: Mapped[str]
    title: Mapped[str]
    issued: Mapped[date | None]
    effective: Mapped[date | None]
    replaces: Mapped[str | None]
    text: Mapped[str]
    summary: Mapped[str] = mapped_column(default="")
    pdf: Mapped[bytes | None]


class RuleCard(HasId, Base):
    """One freeze rule as data. run_id is empty for the library, and set for a rule change of that run only."""

    __tablename__ = "rule_cards"
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("runs.id"), index=True)
    document_id: Mapped[str]
    bank: Mapped[str]
    rule: Mapped[Json]
    withdrawn_at: Mapped[datetime | None]


class BankFact(HasId, Base):
    """What we measured, such as how long a temporary freeze really lasts. The API beats the document."""

    __tablename__ = "bank_facts"
    __table_args__ = (UniqueConstraint("bank", "name"),)
    bank: Mapped[str]
    name: Mapped[str]
    documented: Mapped[str | None]
    observed: Mapped[str | None]


# --- The portal (C) ------------------------------------------------------------


class BankAccess(Base):
    """A bank's access to the portal only. The worker must never read this table."""

    __tablename__ = "banks"
    id: Mapped[str] = mapped_column(primary_key=True)  # BCB, DOEL, NEON, OHB, SKY
    name: Mapped[str]
    status: Mapped[str] = mapped_column(default="NOT_SIGNED_UP")  # WAITING, APPROVED, SUSPENDED


class User(HasId, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str]  # ADMIN or OFFICER
    bank: Mapped[str | None] = mapped_column(ForeignKey("banks.id"))  # empty for an admin


class LoginSession(HasId, Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime]


class Notice(HasId, Base):
    """Helps to answer questions. The rule book must never read this table."""

    __tablename__ = "notices"
    bank: Mapped[str] = mapped_column(ForeignKey("banks.id"), index=True)
    title: Mapped[str]
    body: Mapped[str]
    removed_at: Mapped[datetime | None]


class CorrectionRow(HasId, Base):
    __tablename__ = "corrections"
    decision_id: Mapped[UUID] = mapped_column(ForeignKey("decisions.id"))
    bank: Mapped[str]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str]
    ignored_at: Mapped[datetime | None]  # an admin decided that we must not learn from it


class AuditLog(HasId, Base):
    """What people did in the portal, such as approving a bank."""

    __tablename__ = "audit_log"
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    bank: Mapped[str | None]
    what: Mapped[str]
    details: Mapped[Json] = mapped_column(default=dict)
