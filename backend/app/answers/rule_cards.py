"""Rule cards: what each bank's documents ask for, as typed data. The files are in knowledge/rules."""

import re
from datetime import time
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from app.contracts.city import Bank, FreezeKind


class Proof(StrEnum):
    """What a request can carry. The names match `Evidence.kind`, except that a police report is a FILE there."""

    TRACE = "TRACE"
    ACCOUNT = "ACCOUNT"
    STATEMENT = "STATEMENT"
    APPROVAL = "APPROVAL"
    POLICE_REPORT = "POLICE_REPORT"


class CardPart(BaseModel):
    """A misspelled field in a card must be an error, never ignored."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Quote(CardPart):
    document: str
    text: str = Field(min_length=1)


class NightDesk(CardPart):
    """From `starts` until just before `ends`, by the city's clock when we send, the request must name this channel."""

    starts: time
    ends: time
    channel: Literal["NIGHT"]


class Rule(CardPart):
    id: str
    action: Literal["freeze", "confirm", "release"]
    bank: Bank
    document: str  # the basis to cite. A release request has no basis, so there it only explains the rule
    evidence: list[Proof] = Field(min_length=1)  # all of them
    above: int = Field(default=0, ge=0)  # the card fits amounts above this...
    up_to: int | None = Field(default=None, gt=0)  # ...up to and including this
    per_request: int | None = Field(default=None, gt=0)  # send several requests for more
    one_request_per_case: bool = False  # the bank refuses a second request for the same account in a case
    gives: FreezeKind | None = None
    lasts_minutes: int | None = Field(default=None, gt=0)  # as documented. What we measured is in bank_facts
    night: NightDesk | None = None
    quotes: list[Quote] = Field(min_length=1)

    @model_validator(mode="after")
    def fits_together(self) -> Self:
        if self.up_to is not None and self.up_to <= self.above:
            raise ValueError("up_to must be more than above")
        if (self.gives is None) != (self.action == "release"):
            raise ValueError("a freeze or confirm gives a kind of freeze, and a release gives none")
        if (self.lasts_minutes is not None) != (self.gives == FreezeKind.TEMPORARY):
            raise ValueError("lasts_minutes belongs to temporary freezes, and they all need it")
        return self


_rules = TypeAdapter(list[Rule])


def read_rules(folder: Path) -> list[Rule]:
    rules = [rule for file in sorted(folder.glob("*.json")) for rule in _rules.validate_json(file.read_bytes())]
    ids = [rule.id for rule in rules]
    if not rules or len(ids) != len(set(ids)):
        raise ValueError(f"{folder} must contain rule cards, each with its own id")
    return rules


def _plain(text: str) -> str:
    """Bold marks, line breaks and capitals differ between a PDF and a text, but the words do not."""
    return re.sub(r"\s+", " ", text.replace("**", "")).strip().casefold()


def missing_quotes(rules: list[Rule], texts: dict[str, str]) -> list[str]:
    """One sentence for each quote that is not in its document. Empty means that every card is backed by its words."""
    plain = {document_id: _plain(text) for document_id, text in texts.items()}
    return [
        f"{rule.id}: {quote.document} does not say “{quote.text}”"
        for rule in rules
        for quote in rule.quotes
        if _plain(quote.text) not in plain.get(quote.document, "")
    ]
