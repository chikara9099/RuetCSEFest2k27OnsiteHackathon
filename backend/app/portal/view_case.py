"""The only way anybody gets to see a case. Routes return what these functions build, never raw rows.

A case concerns a bank if its customer wrote, or if the money touched an account there. It needs enough to justify a
freeze on its own customer, and no more: seeing a record is not permission to share it (CN-02, section 1).
"""

import re
from datetime import datetime, timedelta

from pydantic import BaseModel

from app.contracts.brain import MoneyState
from app.contracts.city import bank_of
from app.db.steps import StepKind
from app.db.tables import DecisionRow, FreezeRow, Step
from app.portal.records import CaseRecord, CaseStory
from app.portal.shapes import (
    CallerFile,
    CallerMessage,
    CaseDetail,
    CaseRow,
    DecisionCard,
    Freeze,
    GivenCorrection,
    LinkRow,
    MapEdge,
    MapNode,
    Me,
    Money,
    MoneyMapView,
    StepRow,
    UsedCorrection,
    Viewer,
)
from app.rules.next_step import LIVE

URGENT = timedelta(minutes=8)
_ACCOUNT = re.compile(r"\b(?:BC|DW|NB|OH|SK)-(\d+)\b")


def viewer_of(record: CaseRecord, me: Me) -> Viewer | None:
    """None if the case does not concern this reader."""
    if me.is_admin:
        return "admin"
    if any(message.bank == me.bank for message in record.messages):
        return "caller_bank"
    touched = any(item.bank == me.bank for item in (*record.nodes, *record.freezes))
    return "path_bank" if touched else None


def mask[T: BaseModel](shown: T, me: Me) -> T:
    """Other banks' accounts keep their last two digits, wherever they are written, free text included."""
    if me.is_admin:
        return shown

    def hide(found: re.Match[str]) -> str:
        return found[0] if bank_of(found[0]) == me.bank else f"••{found[1][-2:]}"

    return type(shown).model_validate_json(_ACCOUNT.sub(hide, shown.model_dump_json()))


def _may_read(decision: DecisionRow, me: Me) -> bool:
    """A bank reads the reasons for its own accounts and its own customers only."""
    return me.is_admin or decision.bank == me.bank


def _money(record: CaseRecord) -> Money:
    def total(state: MoneyState) -> int:
        return sum(n.stolen_amount for n in record.nodes if n.state == state)

    return Money(
        stolen=total(MoneyState.VICTIM),
        held=total(MoneyState.HELD),
        free=total(MoneyState.FREE),
        cashed=total(MoneyState.CASHED),
        spent=total(MoneyState.SPENT),
    )


def _urgent(record: CaseRecord, money: Money, now: datetime | None) -> list[str]:
    if record.case.status != "OPEN" or now is None:
        return []
    ending = [
        f"A temporary freeze of {f.amount:,} Tk ends soon"
        for f in record.freezes
        if f.status in LIVE and f.lapses_at and f.lapses_at - now <= URGENT
    ]
    return [*ending, f"{money.free:,} Tk of stolen money is not held"] if money.free else ending


def _row(record: CaseRecord, me: Me, now: datetime | None) -> dict:
    case, money = record.case, _money(record)
    return {
        "id": case.id,
        "city_case_id": case.city_case_id,
        "status": case.status,
        "outcome": case.outcome,
        "opened_at": case.opened_at,
        "closed_at": case.closed_at,
        "summary": case.summary or ("We are looking into this." if case.status == "OPEN" else "No money to follow."),
        "money": money,
        "urgent": _urgent(record, money, now),
        "unsure": list(dict.fromkeys(u for d in record.decisions if _may_read(d, me) for u in d.unsure_about)),
        "llm_cost_usd": record.cost,
    }


def view_row(record: CaseRecord, me: Me, now: datetime | None) -> CaseRow | None:
    return mask(CaseRow.model_validate(_row(record, me, now)), me) if viewer_of(record, me) else None


def _freeze(freeze: FreezeRow, record: CaseRecord) -> Freeze:
    return Freeze(
        id=freeze.id,
        city_freeze_id=freeze.city_freeze_id,
        case_id=freeze.case_id,
        city_case_id=record.case.city_case_id,
        account=freeze.account_id,
        bank=freeze.bank,
        amount=freeze.amount,
        kind=freeze.kind,
        status=freeze.status,
        basis=freeze.basis,
        lapses_at=freeze.lapses_at,
    )


def view_freezes(record: CaseRecord, me: Me) -> list[Freeze]:
    """For the freezes page: only those on the reader's own accounts."""
    return [_freeze(f, record) for f in record.freezes if me.is_admin or f.bank == me.bank]


def _step(step: Step, record: CaseRecord, me: Me, readable: set) -> StepRow:
    """What the caller said, and why we judged somebody else's customer, stays with their own bank."""
    my_caller = any(m.bank == me.bank for m in record.messages)
    only_mine = my_caller and {m.bank for m in record.messages} == {me.bank}
    hears_caller = only_mine or (my_caller and step.bank == me.bank)
    hidden = step.has_caller_words and not hears_caller
    other_decision = step.kind == StepKind.DECISION and step.decision_id not in readable
    other_report = step.kind == StepKind.CLOSE and not (me.is_admin or my_caller)
    return StepRow(
        id=step.id,
        at=step.at,
        kind=step.kind,
        title=step.title,
        reason="" if other_decision or other_report else step.reason,
        result="" if hidden or other_decision else step.result,
        failed=step.failed,
        caller_words_hidden=hidden,
        documents=step.documents,
        evidence=[] if other_decision else step.evidence,
    )


def _decision(decision: DecisionRow, story: CaseStory, me: Me) -> DecisionCard:
    given = story.corrections.get(decision.id)
    return DecisionCard(
        id=decision.id,
        at=decision.at,
        subject=decision.subject,
        bank=decision.bank,
        verdict=decision.verdict,
        reason=decision.reason,
        score=decision.score,
        signals=decision.signals,
        documents=decision.documents,
        evidence=decision.evidence,
        confidence=decision.confidence,
        unsure_about=decision.unsure_about,
        corrections_used=[
            UsedCorrection.model_validate({"id": i, "reason": story.used_reasons[i]})
            for i in decision.corrections_used
            if i in story.used_reasons
        ],
        correction=GivenCorrection(reason=given[0].reason, by=given[1], at=given[0].created_at) if given else None,
        can_correct=given is None and decision.bank == me.bank,
    )


def _money_map(record: CaseRecord, story: CaseStory) -> MoneyMapView:
    ids = {node.account_id: node.id for node in record.nodes}
    return MoneyMapView(
        nodes=[
            MapNode(id=n.id, account=n.account_id, bank=n.bank, state=n.state, stolen_amount=n.stolen_amount)
            for n in record.nodes
        ],
        edges=[
            MapEdge(
                ref=e.ref,
                at=e.at,
                from_node=ids[e.from_account],
                to_node=ids[e.to_account],
                amount=e.amount,
                stolen_amount=e.stolen_amount,
            )
            for e in story.edges
            if e.from_account in ids and e.to_account in ids
        ],
    )


def view_case(record: CaseRecord, story: CaseStory, me: Me, now: datetime | None) -> CaseDetail | None:
    """What this reader may see of a case, or None if the case does not concern them (PLAN.md, section 10)."""
    viewer = viewer_of(record, me)
    if viewer is None:
        return None
    knows_caller = viewer == "caller_bank"
    first = record.messages[0].city_message_id if record.messages else None
    readable = {d.id for d in record.decisions if _may_read(d, me)}
    links = [(other, account, viewer_of(other, me) is not None) for other, account in story.links]
    detail = CaseDetail(
        **_row(record, me, now),
        viewer=viewer,
        city_now=now,
        message_to_caller=record.case.message_to_caller if knows_caller else None,
        report_to_bank=record.case.report_to_bank if knows_caller else None,
        messages=[
            CallerMessage(
                id=m.city_message_id,
                at=m.at,
                bank=m.bank,
                customer_name=m.customer_name,
                text=m.text,
                reply=m.reply,
                files=[
                    CallerFile(id=f.city_file_id, name=f.name)
                    for f in story.files
                    if (f.message_id or first) == m.city_message_id
                ],
            )
            for m in record.messages
            if m.bank == me.bank
        ],
        decisions=[_decision(d, story, me) for d in record.decisions if d.id in readable],
        freezes=[_freeze(f, record) for f in record.freezes],
        money_map=_money_map(record, story),
        steps=[_step(s, record, me, readable) for s in story.steps],
        links=[
            LinkRow(
                case_id=other.case.id,
                city_case_id=other.case.city_case_id if can_open else None,
                account=account,
                can_open=can_open,
            )
            for other, account, can_open in links
        ],
    )
    return mask(detail, me)
