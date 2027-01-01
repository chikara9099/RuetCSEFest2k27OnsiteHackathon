from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.brain.fake import assess
from app.contracts.brain import Assessment, CaseMessage, CaseView, Decision, HoldMoney, Verdict
from app.contracts.city import Account, AccountTransfer, Bank, Customer, LimitedAccount, Transfer

NOW = datetime(2027, 1, 1, 17, tzinfo=UTC)


class OneTransfer:
    """A city with a single transfer in it."""

    async def transfer(self, ref: str) -> Transfer | None:
        return Transfer(
            ref=ref,
            at=NOW,
            amount=500,
            from_account="BC-A",
            from_bank="BCB",
            to_account="NB-B",
            to_bank="NEON",
        )

    async def account(self, account_id: str) -> Account | LimitedAccount:
        raise NotImplementedError

    async def transfers(self, account_id: str, since: datetime | None = None) -> list[AccountTransfer]:
        return []

    async def file(self, file_id: str) -> bytes:
        return b""


def test_an_unsure_decision_must_say_what_is_unsure() -> None:
    with pytest.raises(ValidationError):
        Decision(subject="NB-B", bank=Bank.NEON, verdict=Verdict.HOLD, reason="?", confidence="low")


async def test_the_fake_brain_gives_the_same_answer_twice() -> None:
    message = CaseMessage(
        id="MSG-A",
        at=NOW,
        bank=Bank.BCB,
        customer=Customer(id="C-A", name="Sample", accounts=["BC-A"]),
        text="help",
        transfer_ref="TX-A",
    )
    case = CaseView(id=uuid4(), now=NOW, run_ends_at=NOW, messages=[message])
    first = await assess(case, OneTransfer())
    assert first == await assess(case, OneTransfer())
    assert any(isinstance(goal, HoldMoney) and goal.amount == 500 for goal in first.goals)
    assert Assessment.model_validate_json(first.model_dump_json()) == first
