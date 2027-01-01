"""Does the caller's story fit the bank's records? Pure code: the LLM reads the claims, and this compares them.

"Fits" never means "true". It only means that nothing in the records speaks against it.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from app.brain.read import Claims, Loss, MessageKind
from app.brain.reported import LOOK_BACK, Reported
from app.brain.signals import Story
from app.contracts.city import AccountTransfer, Transfer


@dataclass(frozen=True)
class StoryCheck:
    story: Story
    reason: str
    unsure_about: tuple[str, ...] = ()


def check_story(
    claims: Claims,
    picked: Reported,
    payments: Sequence[Transfer],
    history: Sequence[AccountTransfer],
    own_accounts: Collection[str],
) -> StoryCheck:
    """`payments` are the picked ones, and `history` is the record of the account they left."""
    if claims.loss == Loss.QUARREL:
        return StoryCheck(Story.CONTRADICTED, "It is a quarrel over goods or delivery, which is not theft.")
    if claims.kind != MessageKind.THEFT_REPORT:
        return StoryCheck(Story.UNCLEAR, "The message does not report a theft.")
    if claims.loss == Loss.NONE:  # such as a wrong number: the receiver did nothing wrong
        return StoryCheck(Story.UNCLEAR, "The caller does not say that anybody took the money or tricked them.")
    if not payments:
        return StoryCheck(Story.UNCLEAR, "We could not find the payment in the records.")
    if any(p.from_account not in own_accounts for p in payments):
        return StoryCheck(Story.UNCLEAR, "The payment left somebody else's account, so the owner must confirm it.")

    paid_before = False
    for payment in payments:
        earlier = [
            line
            for line in history
            if line.dir == "OUT" and line.other == payment.to_account and line.at < payment.at - LOOK_BACK
        ]
        paid_before = paid_before or bool(earlier)
        if any(line.amount * 3 >= payment.amount for line in earlier):
            if claims.loss == Loss.TAKEN:
                reason = f"They say they did not pay, but they paid {payment.to_account} before in a similar way."
                return StoryCheck(Story.CONTRADICTED, reason)
            return StoryCheck(Story.UNCLEAR, f"They have paid {payment.to_account} before in a similar way.")

    unsure = []
    if picked.unexplained:
        unsure.append(f"The caller claims {picked.unexplained:,} Tk more than we can find in the records.")
    if picked.also_possible:
        unsure.append(f"{len(picked.also_possible)} other unusual payment(s) left the account that day.")
    receiver = "somebody they had paid only much smaller sums" if paid_before else "somebody they had never paid"
    return StoryCheck(Story.FITS, f"The payment is real and went to {receiver}.", tuple(unsure))
