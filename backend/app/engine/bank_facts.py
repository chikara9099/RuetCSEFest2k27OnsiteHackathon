"""How long a temporary freeze really lasts. Until we have seen one end, we trust only half of the document's time."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.answers.rule_cards import Rule
from app.contracts.city import Bank
from app.db.tables import BankFact

LASTS = "temporary_freeze_minutes"
RENEW_BEFORE = timedelta(minutes=8)  # a renewal takes about 6 minutes to be accepted


async def temporary_minutes(session: AsyncSession, bank: str, rules: list[Rule]) -> int | None:
    observed = select(BankFact.observed).where(BankFact.bank == bank, BankFact.name == LASTS)
    if measured := await session.scalar(observed):
        return int(measured)
    documented = [r.lasts_minutes for r in rules if r.bank == bank and r.lasts_minutes]
    return min(documented) // 2 if documented else None


async def saw_freeze_end(session: AsyncSession, bank: Bank, since: datetime, until: datetime) -> None:
    minutes = round((until - since).total_seconds() / 60)
    if minutes < 1:
        return
    fact = insert(BankFact).values(bank=bank.value, name=LASTS, observed=str(minutes))
    await session.execute(fact.on_conflict_do_update(index_elements=["bank", "name"], set_={"observed": str(minutes)}))
