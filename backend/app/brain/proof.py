"""Does a caller's file agree with the bank records? Pure code.

A file is never proof by itself: anybody can edit a picture. It helps us find the real payment, and the record decides.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from app.brain.read_file import FileClaims
from app.contracts.city import AccountTransfer

SAME_MOMENT = timedelta(minutes=2)


class Proof(StrEnum):
    MATCHES = "matches"  # the payment exists and every detail agrees
    LIKELY = "likely"  # the id is missing or misread, but only one payment fits the rest
    DIFFERS = "differs"  # the payment exists, but the file says something else about it
    NOT_FOUND = "not_found"  # no payment of this customer fits


@dataclass(frozen=True)
class FileCheck:
    proof: Proof
    ref: str | None  # the real payment the file is about
    reasons: tuple[str, ...]


def check_file(claims: FileClaims, history: Sequence[AccountTransfer], own_accounts: Collection[str]) -> FileCheck:
    """`history` holds the lines of the customer's own accounts."""
    paid = [line for line in history if line.dir == "OUT"]
    wrong_owner = (
        [f"The file names {claims.from_account}, which is not this customer's account."]
        if claims.from_account and claims.from_account not in own_accounts
        else []
    )
    for line in paid:
        if line.ref == claims.transfer:
            differences = [*wrong_owner, *_differences(claims, line)]
            if differences:
                return FileCheck(Proof.DIFFERS, line.ref, tuple(differences))
            return FileCheck(Proof.MATCHES, line.ref, ("The file agrees with the bank record.",))

    fitting = [line for line in paid if not _differences(claims, line) and _details(claims) >= 2]
    if len(fitting) == 1 and not wrong_owner:
        why = f"The id {claims.transfer} is not in the records" if claims.transfer else "The file shows no transfer id"
        return FileCheck(Proof.LIKELY, fitting[0].ref, (f"{why}, but only {fitting[0].ref} fits the other details.",))
    return FileCheck(Proof.NOT_FOUND, None, (*wrong_owner, "No payment of this customer fits the file."))


def _details(claims: FileClaims) -> int:
    """How much the file says besides the transfer id. One detail, such as 5,000 Tk, could fit by chance."""
    return sum(value is not None for value in (claims.amount, claims.to_account, claims.paid_at))


def _differences(claims: FileClaims, line: AccountTransfer) -> list[str]:
    found = []
    if claims.amount is not None and claims.amount != line.amount:
        found.append(f"The file says {claims.amount:,} Tk, but the record says {line.amount:,} Tk.")
    if claims.to_account and line.other and claims.to_account != line.other:
        found.append(f"The file says the money went to {claims.to_account}, but the record says {line.other}.")
    if claims.paid_on and claims.paid_on != line.at.date():
        found.append(f"The file says {claims.paid_on:%d/%m/%Y}, but the record says {line.at:%d/%m/%Y}.")
    if claims.paid_at:
        said = line.at.replace(hour=claims.paid_at.hour, minute=claims.paid_at.minute, second=0, microsecond=0)
        gap = abs(said - line.at)
        if min(gap, timedelta(days=1) - gap) > SAME_MOMENT:
            found.append(f"The file says {claims.paid_at:%H:%M}, but the record says {line.at:%H:%M}.")
    return found
