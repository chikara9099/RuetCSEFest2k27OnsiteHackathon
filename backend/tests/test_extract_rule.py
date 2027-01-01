"""A new rule is believed only when its words stand in the document."""

from typing import Any

from app.answers.rule_cards import Proof, Rule
from app.brain.extract_rule import NewCard, NewCards, extract_rule
from app.brain.llm import Gateway
from app.brain.llm.openai_caller import RawAnswer
from app.brain.llm.store import MemoryStore
from app.contracts.city import Bank

TEXT = "From tonight, a freeze needs a trace and the caller's statement. The limit is **40,000 Tk** for one request."


def card(**changes: Any) -> NewCard:
    values: dict[str, Any] = dict(
        action="freeze",
        evidence=["TRACE", "STATEMENT"],
        above=None,
        up_to=None,
        per_request=40_000,
        one_request_per_case=False,
        gives="PERMANENT",
        lasts_minutes=None,
        night_from=None,
        night_to=None,
        quote="a freeze needs a trace and the caller's statement",
    )
    return NewCard.model_validate(values | changes)


async def read(*cards: NewCard) -> list[Rule]:
    async def model(model: Any, system: str, user: str, answer: type, images: tuple) -> RawAnswer:
        return RawAnswer(NewCards(cards=list(cards)), 1, 0, 1)

    return await extract_rule("DW-C12", TEXT, Bank.DOEL, [], Gateway(model, MemoryStore()))


async def test_a_card_with_its_proof_is_used() -> None:
    [rule] = await read(card())
    assert (rule.document, rule.bank, rule.per_request) == ("DW-C12", Bank.DOEL, 40_000)
    assert rule.evidence == [Proof.TRACE, Proof.STATEMENT]


async def test_night_hours_become_a_night_desk() -> None:
    [rule] = await read(card(night_from="23:30", night_to="06:00"))
    assert rule.night and rule.night.channel == "NIGHT"


async def test_one_invented_or_impossible_card_spoils_them_all() -> None:
    assert await read(card(), card(quote="a police report is always needed")) == []
    assert await read(card(above=50_000, up_to=10_000)) == []
    assert await read(card(gives="TEMPORARY")) == []  # it must say how long
    assert await read(card(night_from="late", night_to="early")) == []
