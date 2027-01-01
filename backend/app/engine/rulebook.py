"""Loads the rule cards that count in one run."""

from collections.abc import Sequence
from functools import lru_cache
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.answers.load_library import KNOWLEDGE
from app.answers.rule_cards import Rule, read_rules
from app.contracts.city import RuleChange
from app.db.tables import RuleCard
from app.rules.in_force import after_change, in_force


@lru_cache
def library() -> tuple[Rule, ...]:
    return tuple(read_rules(KNOWLEDGE / "rules"))


async def rules_of_run(session: AsyncSession, run_id: UUID) -> list[Rule]:
    """A withdrawn document is a card of this run with `withdrawn_at`, because the library itself never changes."""
    rows = list(await session.scalars(select(RuleCard).where(RuleCard.run_id == run_id)))
    withdrawn = {row.document_id for row in rows if row.withdrawn_at}
    of_this_run = [Rule.model_validate(row.rule) for row in rows if not row.withdrawn_at]
    return in_force(library(), withdrawn, [r for r in of_this_run if r.document not in withdrawn])


def _is_guess(card: RuleCard) -> bool:
    """Made by `after_change` from the old document, before anybody read the new one."""
    return not card.withdrawn_at and "@" in card.rule["id"]


async def unread_rules(session: AsyncSession, run_id: UUID) -> list[str]:
    """New documents of this run that we cite, but have not read yet."""
    rows = await session.scalars(select(RuleCard).where(RuleCard.run_id == run_id))
    return sorted({row.document_id for row in rows if _is_guess(row)})


async def use_what_we_read(session: AsyncSession, run_id: UUID, document_id: str, rules: Sequence[Rule]) -> None:
    """A card we read replaces our guesses about the same action. What the document leaves out stays as it was."""
    read = {rule.action for rule in rules}
    mine = select(RuleCard).where(RuleCard.run_id == run_id, RuleCard.document_id == document_id)
    for card in await session.scalars(mine):
        if _is_guess(card) and card.rule["action"] in read:
            await session.delete(card)
    session.add_all(
        RuleCard(run_id=run_id, document_id=document_id, bank=r.bank.value, rule=r.model_dump(mode="json"))
        for r in rules
    )


async def change_rule(session: AsyncSession, run_id: UUID, change: RuleChange) -> None:
    document_id = str(change.document["id"])
    for card in after_change(await rules_of_run(session, run_id), change.withdrawn, document_id):
        session.add(
            RuleCard(run_id=run_id, document_id=document_id, bank=card.bank.value, rule=card.model_dump(mode="json"))
        )
    if change.withdrawn:
        session.add(
            RuleCard(
                run_id=run_id, document_id=change.withdrawn, bank=change.bank.value, rule={}, withdrawn_at=change.at
            )
        )
