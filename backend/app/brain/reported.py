"""Step 1 of tracing: which payments did the victim lose?

Callers often name one payment when several were stolen, or name none at all. We compare what they say
with what the bank records show. Pure code: no network and no LLM.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import combinations

from app.contracts.city import CASH, AccountTransfer

SMALL = 3_000  # Taka. Smaller payments are everyday life unless something else makes them suspicious.
LOOK_BACK = timedelta(hours=24)
CLOSE_ENOUGH = 0.10  # people round: "60 thousand" may be 58,500
MOST_CANDIDATES = 12  # keeps the number of combinations small


@dataclass(frozen=True)
class Claim:
    """What the caller says they lost. It is a claim, so it only helps us choose among real payments."""

    amount: int | None = None  # "60 thousand are gone"
    count: int | None = None  # "they took money twice"


@dataclass(frozen=True)
class Reported:
    refs: tuple[str, ...]  # the payments we treat as stolen
    also_possible: tuple[str, ...]  # other unusual payments that we do not count, but should mention
    unexplained: int  # claimed Taka that we cannot find in the records


def unusual_payments(history: Sequence[AccountTransfer], reported_at: datetime) -> list[AccountTransfer]:
    """Payments of the last day that are not small and went to somebody the victim had never dealt with."""
    start = reported_at - LOOK_BACK
    known = {line.other for line in history if line.at < start}
    return [
        line
        for line in history
        if line.dir == "OUT"
        and start <= line.at <= reported_at
        and line.amount >= SMALL
        and line.other not in known
        and line.other not in (None, CASH)
    ]


def pick_reported(
    history: Sequence[AccountTransfer], reported_at: datetime, quoted_ref: str | None, claim: Claim
) -> Reported:
    """Choose the real payments that fit the claim best. A payment the caller quoted is always included."""
    quoted = [line for line in history if line.ref == quoted_ref]
    others = [line for line in unusual_payments(history, reported_at) if line.ref != quoted_ref]
    near = quoted[0].at if quoted else reported_at
    others = sorted(others, key=lambda line: (abs(line.at - near), line.ref))[:MOST_CANDIDATES]

    def misfit(chosen: Sequence[AccountTransfer]) -> tuple[int, int, int, timedelta]:
        """Smaller is better: first the amount, then the count, then fewer payments, then closer together."""
        times = [line.at for line in chosen]
        return (
            abs(sum(line.amount for line in chosen) - claim.amount) if claim.amount else 0,
            abs(len(chosen) - claim.count) if claim.count else 0,
            len(chosen),
            max(times) - min(times),
        )

    choices = [
        [*quoted, *extra] for size in range(len(others) + 1) for extra in combinations(others, size) if quoted or extra
    ]
    best: list[AccountTransfer] = quoted
    if choices and (claim.amount or claim.count):
        fit = min(choices, key=misfit)
        if claim.amount is None or misfit(fit)[0] <= claim.amount * CLOSE_ENOUGH:
            best = fit
    elif not quoted and len(others) == 1:
        best = others  # nothing was quoted or claimed, but only one payment is unusual

    missing = (claim.amount or 0) - sum(line.amount for line in best)
    return Reported(
        refs=tuple(line.ref for line in best),
        also_possible=tuple(line.ref for line in others if line not in best),
        unexplained=missing if claim.amount and missing > claim.amount * CLOSE_ENOUGH else 0,
    )
