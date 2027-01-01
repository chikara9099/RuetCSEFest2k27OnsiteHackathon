"""Invented sample rows for building the portal: `docker compose exec api python -m app.portal.seed`. Local only."""

import asyncio
from datetime import datetime, timedelta

from sqlalchemy import select

from app.contracts.city import Bank
from app.db.session import get_engine, new_session
from app.db.steps import StepKind, record_step
from app.db.tables import (
    BankAccess,
    Case,
    DecisionRow,
    FreezeRow,
    LlmCall,
    Message,
    MoneyEdgeRow,
    MoneyNodeRow,
    Run,
)

BANK_NAMES = {
    Bank.BCB: "Byte City Bank",
    Bank.DOEL: "Doel Wallet",
    Bank.NEON: "Neon Bank",
    Bank.OHB: "Old Harbour Bank",
    Bank.SKY: "Skyline Bank",
}
START = datetime.fromisoformat("2027-01-01T23:00:00+06:00")


def minute(number: int) -> datetime:
    return START + timedelta(minutes=number)


async def seed() -> None:
    async with new_session() as session, session.begin():
        if await session.scalar(select(Run).where(Run.city_url == "seed")):
            print("The sample rows are already there.")
            return
        for bank, name in BANK_NAMES.items():
            if await session.get(BankAccess, bank.value) is None:
                session.add(BankAccess(id=bank.value, name=name))

        run = Run(
            city_url="seed",
            city_run_id="R-0",
            fingerprint="seed",
            is_test=True,
            status="ENDED",
            starts_at=START,
            ends_at=minute(60),
            seconds_per_minute=9,
            connected_banks=["BCB", "NEON"],
        )
        session.add(run)
        await session.flush()
        case = Case(
            run_id=run.id,
            city_case_id="K-SAMPLE",
            opened_at=minute(1),
            summary="A customer was tricked into sending 20,000 Tk. It is at Neon Bank, held for a short time.",
        )
        session.add(case)
        await session.flush()
        decision = DecisionRow(
            case_id=case.id,
            at=minute(2),
            subject="NB-SAMPLE",
            bank="NEON",
            verdict="hold",
            reason="The money came from a stranger, and the account never receives this much.",
            score=5,
            signals=[
                {
                    "name": "first_payment",
                    "group": "network",
                    "points": 1,
                    "sentence": "This sender never paid the account before.",
                    "evidence": ["TX-SAMPLE"],
                },
                {
                    "name": "size",
                    "group": "size",
                    "points": 2,
                    "sentence": "Tonight's money is 4 times a normal month.",
                    "evidence": ["NB-SAMPLE"],
                },
                {
                    "name": "story",
                    "group": "story",
                    "points": 2,
                    "sentence": "The caller describes a trick, and the transfer matches.",
                    "evidence": ["ST-SAMPLE"],
                },
            ],
            documents=["NB-M03"],
            evidence=["TX-SAMPLE", "NB-SAMPLE"],
            confidence="medium",
            unsure_about=["The account is only four months old, so its normal month is uncertain."],
        )
        session.add(decision)
        await session.flush()
        session.add_all(
            [
                Message(
                    run_id=run.id,
                    case_id=case.id,
                    city_message_id="MSG-SAMPLE",
                    at=minute(0),
                    bank="BCB",
                    customer_id="C-SAMPLE",
                    customer_name="Sample Customer",
                    customer_accounts=["BC-SAMPLE"],
                    text="Someone tricked me. I sent 20,000 Tk.",
                    transfer_ref="TX-SAMPLE",
                ),
                FreezeRow(
                    run_id=run.id,
                    case_id=case.id,
                    city_freeze_id="FZ-SAMPLE",
                    account_id="NB-SAMPLE",
                    bank="NEON",
                    amount=20000,
                    kind="TEMPORARY",
                    status="ACTIVE",
                    basis="NB-M03",
                    lapses_at=minute(28),
                ),
                MoneyNodeRow(case_id=case.id, account_id="BC-SAMPLE", bank="BCB", state="victim", stolen_amount=20000),
                MoneyNodeRow(case_id=case.id, account_id="NB-SAMPLE", bank="NEON", state="held", stolen_amount=20000),
                MoneyEdgeRow(
                    case_id=case.id,
                    ref="TX-SAMPLE",
                    at=minute(-5),
                    from_account="BC-SAMPLE",
                    to_account="NB-SAMPLE",
                    amount=20000,
                    stolen_amount=20000,
                ),
                LlmCall(
                    case_id=case.id,
                    job="read_message",
                    model="gpt-6-luna",
                    prompt_version="1",
                    input_hash="sample",
                    input_tokens=900,
                    output_tokens=200,
                    cost_usd=0.00019,
                    milliseconds=1200,
                ),
            ]
        )
        record_step(
            session,
            case.id,
            StepKind.MESSAGE,
            "A customer reported a theft",
            at=minute(0),
            result="Someone tricked me. I sent 20,000 Tk.",
            has_caller_words=True,
        )
        record_step(
            session,
            case.id,
            StepKind.DECISION,
            "Hold 20,000 Tk at Neon Bank",
            at=minute(2),
            reason=decision.reason,
            documents=["NB-M03"],
            evidence=["TX-SAMPLE"],
            account_id="NB-SAMPLE",
            decision_id=decision.id,
        )
        record_step(
            session,
            case.id,
            StepKind.PROBLEM,
            "Neon Bank did not answer",
            at=minute(3),
            result="We looked at its request list before sending again.",
            failed=True,
            account_id="NB-SAMPLE",
        )
        record_step(
            session,
            case.id,
            StepKind.RESULT,
            "Neon Bank froze 20,000 Tk",
            at=minute(8),
            evidence=["FZ-SAMPLE"],
            account_id="NB-SAMPLE",
        )
    await get_engine().dispose()
    print("Sample rows added.")


if __name__ == "__main__":
    asyncio.run(seed())
