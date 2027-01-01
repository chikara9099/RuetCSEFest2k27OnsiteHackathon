"""What the rule book answers, and the requests we send to the city."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.contracts.city import Info


class WatchRequest(BaseModel):
    type: Literal["WATCH_ACCOUNT"] = "WATCH_ACCOUNT"
    account_id: str
    minutes: int = Field(ge=5, le=30)


class AskRequest(BaseModel):
    type: Literal["ASK_CALLER"] = "ASK_CALLER"
    info: Info
    message_id: str | None = None


class CodeRequest(BaseModel):
    type: Literal["SEND_CODE"] = "SEND_CODE"
    account_id: str


class FreezeRequest(BaseModel):
    type: Literal["REQUEST_FREEZE"] = "REQUEST_FREEZE"
    account_id: str
    amount: int = Field(gt=0)
    basis: str
    evidence: list[str]
    channel: Literal["NIGHT"] | None = None


class ConfirmRequest(BaseModel):
    type: Literal["CONFIRM_FREEZE"] = "CONFIRM_FREEZE"
    freeze_id: str
    basis: str
    evidence: list[str]


class ReleaseRequest(BaseModel):
    type: Literal["RELEASE_FREEZE"] = "RELEASE_FREEZE"
    freeze_id: str
    reason: str
    evidence: list[str]


class EscalateRequest(BaseModel):
    type: Literal["ESCALATE"] = "ESCALATE"
    account_id: str
    amount: int = Field(gt=0)
    evidence: list[str]


class ListRequest(BaseModel):
    type: Literal["LIST_REQUESTS"] = "LIST_REQUESTS"


# The city refuses unknown fields and may refuse null, so send model_dump(mode="json", exclude_none=True).
CityRequest = Annotated[
    WatchRequest
    | AskRequest
    | CodeRequest
    | FreezeRequest
    | ConfirmRequest
    | ReleaseRequest
    | EscalateRequest
    | ListRequest,
    Field(discriminator="type"),
]


class Send(BaseModel):
    request: CityRequest


class Wait(BaseModel):
    for_evidence: list[str]  # in plain words, such as "the caller's statement"


class Impossible(BaseModel):
    reason: str


NextStep = Send | Wait | Impossible
