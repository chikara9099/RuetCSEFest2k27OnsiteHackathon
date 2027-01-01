import json
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import ValidationError

from app.answers import load_library
from app.answers.rule_cards import Proof, Rule, missing_quotes, read_rules
from app.contracts.city import Bank

RULES = read_rules(load_library.KNOWLEDGE / "rules")
CITY = "http://city.test"


def document(document_id: str, body: str | None = "Some words.") -> dict[str, object]:
    return {
        "id": document_id,
        "issuer": "BCB",
        "title": "A title",
        "issued": "2026-01-01",
        "effective": "2026-02-01",
        "replaces": None,
        "body": body,
        "attachment": None,
    }


def page(documents: list[dict[str, object]], total: int, next_path: str | None = None) -> httpx.Response:
    return httpx.Response(200, json={"documents": documents, "total": total, "next": next_path})


def matching(bank: Bank, action: str, amount: int) -> set[str]:
    return {
        rule.id
        for rule in RULES
        if rule.bank == bank and rule.action == action and rule.above < amount and amount <= (rule.up_to or amount)
    }


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(load_library, "SECONDS_BETWEEN_CALLS", 0)


def test_every_bank_can_freeze_and_release() -> None:
    for action in ("freeze", "release"):
        assert {rule.bank for rule in RULES if rule.action == action} == set(Bank)


@pytest.mark.parametrize(
    ("bank", "action", "amount", "expected"),
    [
        (Bank.BCB, "freeze", 100_000, {"BCB-freeze"}),
        (Bank.BCB, "freeze", 100_001, {"BCB-freeze-approved"}),
        (Bank.NEON, "freeze", 25_000, {"NEON-freeze", "NEON-freeze-temporary"}),
        (Bank.NEON, "freeze", 25_001, {"NEON-freeze-police", "NEON-freeze-temporary"}),
        (Bank.NEON, "confirm", 25_000, {"NEON-confirm"}),
        (Bank.NEON, "confirm", 25_001, {"NEON-confirm-police"}),
    ],
)
def test_amount_limits_include_the_last_taka(bank: Bank, action: str, amount: int, expected: set[str]) -> None:
    assert matching(bank, action, amount) == expected


def test_no_card_cites_a_document_that_allows_no_freeze() -> None:
    cited = {rule.document for rule in RULES if rule.action != "release"}
    assert cited == {"BC-M04", "DW-C11", "NB-M03", "NB-C14", "OH-M05", "SK-M01"}


def test_a_quote_must_be_in_its_own_document() -> None:
    rule = Rule.model_validate(
        {
            "id": "X",
            "action": "release",
            "bank": "BCB",
            "document": "D-1",
            "evidence": [Proof.TRACE],
            "quotes": [{"document": "D-1", "text": "needs a trace"}],
        }
    )
    assert missing_quotes([rule], {"D-1": "It needs\na **trace**."}) == []
    assert len(missing_quotes([rule], {"D-1": "It needs nothing.", "D-2": "needs a trace"})) == 1


def test_a_misspelled_field_is_an_error(tmp_path: Path) -> None:
    card = RULES[0].model_dump(mode="json") | {"upto": 5}
    (tmp_path / "bank.json").write_text(json.dumps([card]), encoding="utf-8")
    with pytest.raises(ValidationError):
        read_rules(tmp_path)


@respx.mock
async def test_reads_every_page() -> None:
    respx.get(f"{CITY}/v1/documents", params={"limit": 50, "offset": 50}).mock(page([document("D-2")], 2))
    respx.get(f"{CITY}/v1/documents", params={"limit": 50}).mock(
        page([document("D-1")], 2, "/v1/documents?limit=50&offset=50")
    )
    async with httpx.AsyncClient(base_url=CITY) as city:
        assert [item.id for item in await load_library.fetch_documents(city)] == ["D-1", "D-2"]


@respx.mock
@pytest.mark.parametrize("answer", [page([document("D-1")], 2), page([], 0), page([document("SCAN-1", None)], 1)])
async def test_an_incomplete_library_is_refused(answer: httpx.Response) -> None:
    respx.get(f"{CITY}/v1/documents").mock(answer)
    async with httpx.AsyncClient(base_url=CITY) as city:
        with pytest.raises(load_library.LibraryError):
            await load_library.fetch_documents(city)
