"""Which rule cards count in a run: the library's, changed by what the banks announced in that run."""

from collections.abc import Sequence

from app.answers.rule_cards import Rule


def after_change(rules: Sequence[Rule], withdrawn: str | None, new_document: str) -> list[Rule]:
    """The cards of a new document, before anybody has read it.

    We keep what the old document asked for and cite the new one. Requests carry all the evidence we have, so they
    usually meet a stricter rule too, and the bank's answer tells us when they don't.
    """
    cards: list[Rule] = []
    for old in (r for r in rules if r.document == withdrawn):
        renamed = old.model_copy(update={"id": f"{old.id}@{new_document}", "document": new_document})
        cards.append(renamed)
        has_confirm = any(r.action == "confirm" and r.bank == old.bank and r.document == withdrawn for r in rules)
        if old.action == "freeze" and not has_confirm:
            # Freezes made under the old document must be confirmed, also at a bank that had no such step before.
            confirm = {"id": f"{renamed.id}-confirm", "action": "confirm", "gives": "PERMANENT", "lasts_minutes": None}
            cards.append(Rule.model_validate(renamed.model_dump() | confirm))
    return cards


def in_force(library: Sequence[Rule], withdrawn: set[str], of_this_run: Sequence[Rule]) -> list[Rule]:
    """The newest cards come first: a freeze under review must be confirmed under the new document."""
    return [*of_this_run, *(r for r in library if r.document not in withdrawn)]
