"""The honest end of a case when the Brain has not closed it before the run ends. Plain code and plain words."""

from collections.abc import Sequence

from app.contracts.brain import CloseCase, MoneyMap, MoneyState
from app.contracts.city import FreezeKind, FreezeStatus, Outcome
from app.db.tables import FreezeRow
from app.engine.case_file import CaseFile

LATE_REPLY = (
    "We received your message, but could not finish looking into it tonight. Please contact your bank. "
    "আপনার বার্তা আমরা পেয়েছি, কিন্তু আজ রাতে যাচাই শেষ করা যায়নি। অনুগ্রহ করে আপনার ব্যাংকের সাথে যোগাযোগ করুন।"
)


def held_for_good(freezes: Sequence[FreezeRow]) -> int:
    """A freeze that is temporary or under review when the run ends counts for nothing."""
    return sum(f.amount for f in freezes if f.kind == FreezeKind.PERMANENT and f.status == FreezeStatus.ACTIVE)


def close_by_amounts(file: CaseFile, money: MoneyMap) -> CloseCase:
    stolen = sum(n.stolen_amount for n in money.nodes if n.state == MoneyState.VICTIM)
    held = held_for_good(file.freezes)
    if held and held >= stolen:
        outcome = Outcome.RECOVERED
    elif held:
        outcome = Outcome.PARTIAL
    elif any(f.status == FreezeStatus.RELEASED for f in file.freezes):
        outcome = Outcome.RELEASED
    else:
        outcome = Outcome.LOST if stolen else Outcome.REJECTED
    result = f"{held:,} Tk is frozen for good." if held else "No money is frozen."
    evidence = [e.evidence_id for e in file.evidence] or [e.ref for e in money.edges]
    return CloseCase(
        outcome=outcome,
        message_to_caller=f"We looked into your report. {result} Please contact your bank for the next steps.",
        report_to_bank=f"Closed at the end of the night from the amounts on record. Traced: {stolen:,} Tk. {result}",
        evidence=evidence,
    )
