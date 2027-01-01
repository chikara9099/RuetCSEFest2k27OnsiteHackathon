"""Somebody reports stolen money. Find the payment, follow it, score every account on the way, and say what to hold."""

import asyncio
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta

from app.brain.corrections import CORRECTION, Learning, with_corrections
from app.brain.judge import Judgement, allowed_points, second_look
from app.brain.lessons import memory_for
from app.brain.llm import Gateway
from app.brain.proof import FileCheck, Proof, check_file
from app.brain.read import Loss, MessageKind
from app.brain.read_file import TRANSFER, read_file
from app.brain.reported import CLOSE_ENOUGH, Claim, Reported, pick_reported
from app.brain.reports import Report, is_answered, with_the_story
from app.brain.signals import Facts, Level, Story, level, total
from app.brain.story import StoryCheck, check_story
from app.brain.suspects import collect_facts, decide
from app.brain.trace import Frozen, Trail, trace
from app.brain.write import caller_text
from app.config import get_settings
from app.contracts.brain import (
    AskCaller,
    Assessment,
    CaseView,
    CloseCase,
    Decision,
    Goal,
    HeldMoney,
    HoldMoney,
    LiftFreeze,
    MoneyMap,
    MoneyNode,
    MoneyState,
    OtherCase,
    Signal,
    SignalGroup,
    Verdict,
    WatchAccount,
)
from app.contracts.city import (
    CASH,
    Account,
    AccountTransfer,
    Bank,
    CityReader,
    FreezeKind,
    FreezeStatus,
    Info,
    Outcome,
    Transfer,
)

LAST_MINUTES = timedelta(minutes=5)  # before the run ends we close with what we have
PATIENCE = timedelta(minutes=30)  # how long we watch money that we have no reason to hold
NEON_ASKS_POLICE_ABOVE = 25_000  # asking early saves the half hour a caller needs. The rule book decides what is sent
LOOKS = 3  # an honest shop ends the trail, which can change the rest of it
STANDING = (FreezeStatus.ACTIVE, FreezeStatus.UNDER_REVIEW)


@dataclass(frozen=True)
class Found:
    """What the records say about the reported payments."""

    payments: list[Transfer]
    picked: Reported
    history: list[AccountTransfer]
    victim_accounts: set[str]
    files: list[FileCheck]
    unsure_about: list[str]


@dataclass(frozen=True)
class Judged:
    decision: Decision
    level: Level
    node: MoneyNode
    trace: list[str]


async def assess_theft(case: CaseView, reports: Sequence[Report], city: CityReader, llm: Gateway) -> Assessment:
    thefts = [r for r in reports if r.claims.kind == MessageKind.THEFT_REPORT]
    # The owner knows more than a relative, so the owner's own message leads.
    report = await with_the_story(min(thefts, key=lambda r: r.claims.about_someone_else), case, llm)
    found = await find_payments(case, report, city, llm)

    if other := await earlier_case(case, report, found, city):
        # If the Engine can't join them any more, because this case already acted, it closes this one instead.
        double = CloseCase(
            outcome=Outcome.DUPLICATE,
            message_to_caller=_text(reports, "duplicate"),
            report_to_bank="Another case already covers this theft.",
            evidence=sorted({t.ref for t in found.payments}),
        )
        return Assessment(join_case=other.id, goals=[double])

    story = check_story(report.claims, found.picked, found.payments, found.history, _own(report))
    report = replace(report, unsure_about=(*report.unsure_about, *story.unsure_about, *found.unsure_about))
    goals: list[Goal] = [AskCaller(info=Info.HOW_IT_HAPPENED, message_id=report.message.id)]
    if not found.payments:
        return _without_a_payment(case, reports, report, story, goals)

    links = linked_cases(case, found)
    trail, judged = await judge_trail(case, report, found, story, links, city, llm)
    links = {other: account for other, account in links.items() if account in {j.node.account_id for j in judged}}
    decisions = [_about_the_report(report, story, judged), *(j.decision for j in judged)]
    goals += money_goals(case, judged, trail)
    if found.picked.unexplained:
        goals.append(AskCaller(info=Info.AMOUNT_AND_TIME, message_id=report.message.id))
    at_neon = sum(j.node.stolen_amount for j in judged if _wants_hold(j) and j.decision.bank == Bank.NEON)
    if at_neon > NEON_ASKS_POLICE_ABOVE:
        goals.append(AskCaller(info=Info.POLICE_REPORT, message_id=report.message.id))
    if close := _close(case, reports, story, trail, judged):
        goals.append(close)
    return Assessment(goals=goals, decisions=decisions, money_map=trail.money_map, linked_cases=links)


# --- Finding the payment ----------------------------------------------------------


def _own(report: Report) -> list[str]:
    return report.message.customer.accounts


async def find_payments(case: CaseView, report: Report, city: CityReader, llm: Gateway) -> Found:
    message, claims = report.message, report.claims
    files = [f for f in (*message.attachments, *(f for a in case.answers for f in a.attachments))]
    contents = await asyncio.gather(*(city.file(f.id) for f in files))
    readings = await asyncio.gather(*(read_file(content, llm, case.id) for content in contents))
    unsure = [f"{file.name}: {doubt}" for file, r in zip(files, readings, strict=True) for doubt in r.unsure_about]

    told = [ref for a in case.answers for ref in TRANSFER.findall(a.text.upper())]
    named = [ref for ref in (message.transfer_ref, *claims.transfers, *told) if ref]
    known = await asyncio.gather(*map(city.transfer, dict.fromkeys(named)))
    quoted = next((t for t in known if t), None)
    victims = set() if claims.about_someone_else else set(_own(report))
    if quoted:
        victims.add(quoted.from_account)
    history = [line for lines in await asyncio.gather(*map(city.transfers, sorted(victims))) for line in lines]

    checks = [check_file(r.claims, history, victims) for r in readings if r.claims]
    for check in checks:
        if check.proof in (Proof.DIFFERS, Proof.NOT_FOUND):  # the record wins, and the officer hears about it
            unsure += check.reasons
    ref = quoted.ref if quoted else next((c.ref for c in checks if c.ref), None)
    picked = pick_reported(history, message.at, ref, Claim(claims.amount_lost, claims.payment_count))
    payments = [t for t in await asyncio.gather(*map(city.transfer, picked.refs)) if t]
    return Found(payments, picked, history, victims, checks, unsure)


# --- Other cases --------------------------------------------------------------------


def _words(name: str) -> set[str]:
    return set(re.findall(r"\w+", name.lower()))


async def earlier_case(case: CaseView, report: Report, found: Found, city: CityReader) -> OtherCase | None:
    """The earlier case about the same theft. Always the later one joins, so two cases can't join each other."""
    mine = (min(m.at for m in case.messages), str(case.id))
    refs = {t.ref for t in found.payments}
    for other in case.other_cases:
        if not other.is_open or other.started_at is None or (other.started_at, str(other.id)) >= mine:
            continue
        if refs & set(other.transfer_refs):
            return other
        if report.claims.about_someone_else and await _same_owner(report, other, city):
            return other
    return None


async def _same_owner(report: Report, other: OtherCase, city: CityReader) -> bool:
    """A relative seldom knows an account id. The owner's name and the amount together point to the case."""
    claims = report.claims
    owners = await asyncio.gather(*map(city.account, other.victim_accounts))
    named = _words(claims.owner_name or "")
    written = _words(report.message.text)

    def is_named(owner: str) -> bool:
        """We know whom we look for, so this also works when no AI could find the name in the message."""
        words = _words(owner)
        return len(words) >= 2 and (words == named or words <= written)

    same_name = any(isinstance(o, Account) and is_named(o.owner) for o in owners)
    if not (same_name or set(claims.accounts) & set(other.victim_accounts)):
        return False
    lost = sum(t.amount for t in await asyncio.gather(*map(city.transfer, other.transfer_refs)) if t)
    return claims.amount_lost is None or abs(claims.amount_lost - lost) <= lost * CLOSE_ENOUGH


def linked_cases(case: CaseView, found: Found) -> dict:
    """Other victims whose money reached an account. The caller keeps only the accounts on our own trail."""
    return {
        other.id: account
        for other in case.other_cases
        if not set(other.victim_accounts) & found.victim_accounts
        for account in other.accounts_on_path
        if account not in (CASH, *other.victim_accounts)
    }


# --- Judging the accounts -------------------------------------------------------------


async def judge_trail(
    case: CaseView,
    report: Report,
    found: Found,
    story: StoryCheck,
    links: Mapping,
    city: CityReader,
    llm: Gateway,
) -> tuple[Trail, list[Judged]]:
    learning = Learning(get_settings().learning, get_settings().learning_limits)
    frozen = [Frozen(f.account_id, f.amount, f.since) for f in case.freezes if f.status in STANDING]
    others = [o for o in case.other_cases if o.id in links]
    honest: set[str] = set()
    trail, judged, facts = Trail(MoneyMap()), [], []
    for _ in range(LOOKS):
        trail = await trace(found.payments, city, honest=honest, frozen=frozen)
        victims = {n.account_id: sum(n.account_id in o.accounts_on_path for o in others) for n in trail.money_map.nodes}
        facts = await collect_facts(trail, city, story.story, victims)
        nodes = {n.account_id: n for n in trail.money_map.nodes}
        judged = []
        for fact in facts:
            decision = with_corrections(decide(case.id, fact), case.corrections, learning)
            name = fact.account.account_id
            judged.append(Judged(decision, level(decision.signals), nodes[name], [a.ref for a in fact.arrivals]))
        shops = {j.node.account_id for j in judged if _is_honest(j)}
        if shops <= honest:
            break
        honest |= shops

    # Money that we already know we must hold can't wait for a second look at other accounts.
    standing = {f.account_id for f in case.freezes if f.status in STANDING}
    hurry = any(_wants_hold(j) and j.node.account_id not in standing for j in judged)
    told = f"{report.claims.summary} {story.reason}"

    async def look_again(one: Judged, fact: Facts) -> Judged:
        held = one.node.account_id in standing
        if one.level == Level.CLOSE_CALL and one.node.stolen_amount > 0:
            # An officer's own words stay out of the prompt: they can name people. Only the lesson goes in.
            signs = [s for s in one.decision.signals if s.name != CORRECTION]
            memory = memory_for(one.decision, case.corrections, learning)
            looked = await second_look(llm, case.id, fact, signs, told, wait=not hurry, memory=memory)
            if looked:
                one = _with_second_look(one, looked, allowed_points(looked, one.decision.signals, already_held=held))
        if held and one.level != Level.NO and one.decision.verdict != Verdict.HOLD:
            one = replace(one, decision=one.decision.model_copy(update={"verdict": Verdict.HOLD}))
        return one

    return trail, list(await asyncio.gather(*map(look_again, judged, facts)))


def _with_second_look(one: Judged, looked: Judgement, points: int) -> Judged:
    signals = list(one.decision.signals)
    if points:
        # Its sign joins the "story" group, which never counts as one of the two kinds of sign that a hold needs.
        group = SignalGroup.STORY if points > 0 else SignalGroup.HONEST
        sentence = f"Second look by the large AI: {looked.reason}"
        signals.append(Signal(name="second_look", group=group, points=points, sentence=sentence))
    result = level(signals)
    changes = {
        "signals": signals,
        "score": total(signals),
        "verdict": Verdict.HOLD if result == Level.HOLD else Verdict.DO_NOT_HOLD,
        "reason": f"It was a close call. {looked.reason}",
        "confidence": "medium" if points else "low",
        "unsure_about": [
            *one.decision.unsure_about,
            f"It could also be: {looked.innocent_explanation if points > 0 else looked.theft_explanation}",
            f"This would change our mind: {looked.would_change_my_mind}",
        ],
    }
    return replace(one, decision=one.decision.model_copy(update=changes), level=result)


def _is_honest(judged: Judged) -> bool:
    """There is a positive reason to trust it, rather than only too few signs against it."""
    return judged.level == Level.NO and any(s.name in ("steady_shop", "paid_before") for s in judged.decision.signals)


def _wants_hold(judged: Judged) -> bool:
    return judged.level == Level.HOLD and judged.node.stolen_amount > 0


def _about_the_report(report: Report, story: StoryCheck, judged: Sequence[Judged]) -> Decision:
    hold = any(_wants_hold(j) for j in judged)
    return report.decision(Verdict.HOLD if hold else Verdict.DO_NOT_HOLD, story.reason, ["CN-03"])


def money_goals(case: CaseView, judged: Sequence[Judged], trail: Trail) -> list[Goal]:
    goals: list[Goal] = []
    standing: dict[str, list[HeldMoney]] = {}
    for freeze in case.freezes:
        if freeze.status in (*STANDING, FreezeStatus.STARTING):
            standing.setdefault(freeze.account_id, []).append(freeze)
    on_the_move = {e.from_account for e in trail.money_map.edges}
    for one in judged:
        decision, node = one.decision, one.node
        freezes = standing.get(node.account_id, [])
        # Starting a freeze needs strong signs. Ending one needs a reason too, or we would switch back and forth.
        if freezes and one.level == Level.NO:
            goals += [
                LiftFreeze(
                    freeze_id=f.freeze_id,
                    account_id=f.account_id,
                    bank=f.bank,
                    reason=decision.reason,
                    trace=one.trace,
                    decision_id=decision.id,
                )
                for f in freezes
            ]
        elif node.stolen_amount > 0 and (one.level == Level.HOLD or freezes):
            wallet = decision.bank == Bank.DOEL
            goals.append(
                HoldMoney(
                    account_id=node.account_id,
                    bank=decision.bank,
                    amount=node.stolen_amount,
                    trace=one.trace,
                    urgency=1 if wallet or node.account_id in on_the_move else 2,
                    decision_id=decision.id,
                )
            )
        if node.state == MoneyState.FREE and not _is_honest(one):
            goals.append(WatchAccount(account_id=node.account_id))
    return sorted(goals, key=lambda goal: goal.urgency if isinstance(goal, HoldMoney) else 4)


# --- Closing --------------------------------------------------------------------------


def _text(reports: Sequence[Report], name: str, lost: int = 0, held: int = 0) -> str:
    """One text goes to everybody in the case. If one of them is not the owner, it must not say anything (CN-02)."""
    thefts = [r for r in reports if r.claims.kind == MessageKind.THEFT_REPORT]
    if any(r.claims.about_someone_else for r in thefts):
        name = "shared" if len(thefts) > 1 else "relative"
    return caller_text(name, thefts[0].claims.language, lost=lost, held=held)


def _without_a_payment(
    case: CaseView, reports: Sequence[Report], report: Report, story: StoryCheck, goals: list[Goal]
) -> Assessment:
    ask = (Info.TRANSACTION_ID, Info.PAYMENT_PROOF)
    goals += [AskCaller(info=info, message_id=report.message.id) for info in ask]
    last_call = case.now >= case.run_ends_at - LAST_MINUTES
    heard = all(is_answered(case, info) for info in (Info.HOW_IT_HAPPENED, *ask))
    # A relative's report waits: the owner's own message often follows, and then this case joins that one.
    if last_call or (heard and not report.claims.about_someone_else):
        quarrel = report.claims.loss == Loss.QUARREL
        goals.append(
            CloseCase(
                outcome=Outcome.REJECTED,
                message_to_caller=_text(reports, "quarrel" if quarrel else "not_found"),
                report_to_bank=story.reason,
                evidence=[report.message.id],
            )
        )
    return Assessment(goals=goals, decisions=[report.decision(Verdict.DO_NOT_HOLD, story.reason)])


def _close(
    case: CaseView, reports: Sequence[Report], story: StoryCheck, trail: Trail, judged: Sequence[Judged]
) -> CloseCase | None:
    """The outcome comes from the amounts, never from the LLM. None means that there is still something to do."""
    last_call = case.now >= case.run_ends_at - LAST_MINUTES
    lost = sum(n.stolen_amount for n in trail.money_map.nodes if n.state == MoneyState.VICTIM)
    safe_in: dict[str, int] = {}
    for f in case.freezes:
        if f.status == FreezeStatus.ACTIVE and f.kind == FreezeKind.PERMANENT:
            safe_in[f.account_id] = safe_in.get(f.account_id, 0) + f.amount
    safe = {j.node.account_id: min(j.node.stolen_amount, safe_in.get(j.node.account_id, 0)) for j in judged}
    held = sum(safe.values())
    evidence = sorted({e.ref for e in trail.money_map.edges})
    firsts = [j for j in judged if any(e.to_account == j.node.account_id for e in _first_steps(trail))]

    rejected = not held and (story.story == Story.CONTRADICTED or (bool(firsts) and all(map(_is_honest, firsts))))
    if rejected and not any(_wants_hold(j) for j in judged):
        if not (last_call or is_answered(case, Info.HOW_IT_HAPPENED)):
            return None  # nobody is turned away before they were heard
        quarrel = any(r.claims.loss == Loss.QUARREL for r in reports) or "quarrel" in story.reason
        why = " ".join(dict.fromkeys([story.reason, *(j.decision.reason for j in firsts)]))
        return CloseCase(
            outcome=Outcome.REJECTED,
            message_to_caller=_text(reports, "quarrel" if quarrel else "no_sign_of_theft"),
            report_to_bank=why,
            evidence=evidence,
        )

    for one in judged:
        loose = one.node.stolen_amount - safe[one.node.account_id]
        if loose <= 0 or _is_honest(one) or last_call:
            continue
        if _wants_hold(one) or case.now < case.messages[0].at + PATIENCE:
            return None
    outcome = Outcome.LOST if not held else Outcome.RECOVERED if held + trail.returned >= lost else Outcome.PARTIAL
    parts = [f"{held:,} of {lost:,} Tk is permanently frozen."]
    parts += [f"{j.node.account_id}: {safe[j.node.account_id]:,} Tk held. {j.decision.reason}" for j in judged]
    gone = sum(n.stolen_amount for n in trail.money_map.nodes if n.state == MoneyState.CASHED)
    if gone:
        parts.append(f"{gone:,} Tk was taken out in cash.")
    return CloseCase(
        outcome=outcome,
        message_to_caller=_text(reports, outcome.value.lower(), lost, held),
        report_to_bank=" ".join(parts),
        evidence=evidence,
    )


def _first_steps(trail: Trail) -> list:
    victims = {n.account_id for n in trail.money_map.nodes if n.state == MoneyState.VICTIM}
    return [e for e in trail.money_map.edges if e.from_account in victims]
