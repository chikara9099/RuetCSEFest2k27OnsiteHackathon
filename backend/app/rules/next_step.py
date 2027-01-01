"""What to ask the bank for now, so that a goal comes true. Pure code: the same situation gives the same answer."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime

from app.answers.rule_cards import NightDesk, Proof, Rule
from app.contracts.brain import HoldMoney, LiftFreeze
from app.contracts.city import FreezeKind, FreezeStatus
from app.contracts.engine import (
    CityRequest,
    ConfirmRequest,
    EscalateRequest,
    FreezeRequest,
    Impossible,
    NextStep,
    ReleaseRequest,
    Send,
    Wait,
)

LIVE = {FreezeStatus.STARTING, FreezeStatus.ACTIVE, FreezeStatus.UNDER_REVIEW}
IN_WORDS = {
    Proof.TRACE: "a transfer that leads to the account",
    Proof.ACCOUNT: "a look at the account",
    Proof.STATEMENT: "the caller's statement",
    Proof.APPROVAL: "the bank's approval",
    Proof.POLICE_REPORT: "a police report",
}


@dataclass(frozen=True)
class Item:
    """Evidence that the case already has."""

    id: str
    proof: Proof
    account_id: str | None = None  # an approval is for one account...
    amount: int = 0  # ...and up to this amount


@dataclass(frozen=True)
class Frozen:
    freeze_id: str
    account_id: str
    amount: int
    kind: FreezeKind
    status: FreezeStatus
    renew_at: datetime | None = None  # the latest safe moment to ask again for a temporary freeze


@dataclass(frozen=True)
class Asked:
    """A request we made before."""

    request: CityRequest
    waiting: bool = False  # no result yet, or we don't know whether it arrived
    accepted: bool = False
    refused: str | None = None  # the bank's reason


@dataclass(frozen=True)
class Situation:
    at: datetime  # the city's clock, in the city's time zone
    rules: Sequence[Rule]
    evidence: Sequence[Item] = ()
    asked: Sequence[Asked] = ()
    freezes: Sequence[Frozen] = ()

    def refusal(self, request: CityRequest) -> str | None:
        """Why this exact request was refused before. New evidence makes it a different request."""
        return next((a.refused for a in self.asked if a.refused and a.request == request), None)

    def waiting[T: CityRequest](self, kind: type[T]) -> list[T]:
        return [a.request for a in self.asked if a.waiting and isinstance(a.request, kind)]


def next_step(goal: HoldMoney | LiftFreeze, now: Situation) -> NextStep | None:
    """None means that there is nothing to do now: it is done, or a request is on its way."""
    return _lift(goal, now) if isinstance(goal, LiftFreeze) else _hold(goal, now)


def channel_at(night: NightDesk | None, at: datetime) -> str | None:
    if night is None:
        return None
    time = at.time()
    if night.starts > night.ends:  # the night passes midnight
        open_now = time >= night.starts or time < night.ends
    else:
        open_now = night.starts <= time < night.ends
    return night.channel if open_now else None


def _fitting(now: Situation, action: str, bank: str, amount: int) -> list[Rule]:
    """A permanent freeze comes before a temporary one."""
    fitting = [
        r
        for r in now.rules
        if r.action == action and r.bank == bank and r.above < amount and (r.up_to is None or amount <= r.up_to)
    ]
    return sorted(fitting, key=lambda r: r.gives == FreezeKind.TEMPORARY)


def _proofs(goal: HoldMoney | LiftFreeze, now: Situation, amount: int) -> dict[Proof, list[str]]:
    """All that we hold for this account. Sending more than the minimum protects us when a rule changes."""
    proofs = {Proof.TRACE: list(goal.trace), Proof.ACCOUNT: [goal.account_id]}
    for item in now.evidence:
        if item.proof == Proof.APPROVAL and (item.account_id != goal.account_id or item.amount < amount):
            continue
        proofs.setdefault(item.proof, []).append(item.id)
    return {proof: ids for proof, ids in proofs.items() if ids}


def _all_ids(proofs: dict[Proof, list[str]]) -> list[str]:
    return list(dict.fromkeys(i for ids in proofs.values() for i in ids))


def _missing(rule: Rule, proofs: dict[Proof, list[str]]) -> list[Proof]:
    return [proof for proof in rule.evidence if proof not in proofs]


def _wait_for(missing: Sequence[Proof]) -> Wait:
    return Wait(for_evidence=[IN_WORDS[proof] for proof in missing])


# --- Holding money -------------------------------------------------------------


def _hold(goal: HoldMoney, now: Situation) -> NextStep | None:
    live = [f for f in now.freezes if f.account_id == goal.account_id and f.status in LIVE]
    steps = [step for freeze in live if (step := _make_lasting(goal, freeze, now))]
    if send := next((s for s in steps if isinstance(s, Send)), None):
        return send

    on_the_way = [r for r in now.waiting(FreezeRequest) if r.account_id == goal.account_id]
    if on_the_way and any(f.kind == FreezeKind.TEMPORARY for f in live):
        return None  # a renewal: its amount is the freeze we already count
    missing = goal.amount - sum(f.amount for f in live) - sum(r.amount for r in on_the_way)
    if missing <= 0:
        return steps[0] if steps else None
    return _ask_for(goal, missing, now)


def _make_lasting(goal: HoldMoney, freeze: Frozen, now: Situation) -> NextStep | None:
    """A temporary freeze, or one whose rule changed, must be confirmed. Until we can, keep it alive."""
    if freeze.kind == FreezeKind.PERMANENT and freeze.status != FreezeStatus.UNDER_REVIEW:
        return None
    if any(r.freeze_id == freeze.freeze_id for r in now.waiting(ConfirmRequest)):
        return None
    proofs = _proofs(goal, now, freeze.amount)
    answer: NextStep | None = None
    for rule in _fitting(now, "confirm", goal.bank, freeze.amount):
        if missing := _missing(rule, proofs):
            answer = answer or _wait_for(missing)
            continue
        request = ConfirmRequest(freeze_id=freeze.freeze_id, basis=rule.document, evidence=_all_ids(proofs))
        if reason := now.refusal(request):
            answer = answer or Impossible(reason=reason)
            continue
        return Send(request=request)

    renewing = any(r.account_id == goal.account_id for r in now.waiting(FreezeRequest))
    if freeze.renew_at and now.at >= freeze.renew_at and not renewing:
        for request in _freeze_requests(goal, freeze.amount, freeze.amount, now):
            if not now.refusal(request):
                return Send(request=request)
    return answer


def _freeze_requests(goal: HoldMoney, amount: int, total: int, now: Situation) -> Iterator[FreezeRequest]:
    """Every request that the rules allow now. `total` chooses the rule, so that splitting can't dodge a limit."""
    for rule in _fitting(now, "freeze", goal.bank, total):
        proofs = _proofs(goal, now, amount)
        if not _missing(rule, proofs):
            yield FreezeRequest(
                account_id=goal.account_id,
                amount=min(amount, rule.per_request or amount),
                basis=rule.document,
                evidence=_all_ids(proofs),
                channel="NIGHT" if channel_at(rule.night, now.at) else None,
            )


def _ask_for(goal: HoldMoney, amount: int, now: Situation) -> NextStep:
    rules = _fitting(now, "freeze", goal.bank, goal.amount)
    if not rules:
        return Impossible(reason=f"No rule in force lets {goal.bank} hold this amount.")
    earlier = [
        a
        for a in now.asked
        if isinstance(a.request, FreezeRequest)
        and a.request.account_id == goal.account_id
        and (a.accepted or a.waiting)
    ]
    if earlier and all(r.one_request_per_case for r in rules):
        return Impossible(reason="This bank takes only one request for an account in a case.")

    refusals: list[str] = []
    for request in _freeze_requests(goal, amount, goal.amount, now):
        if reason := now.refusal(request):
            refusals.append(reason)
            continue
        return Send(request=request)

    proofs = _proofs(goal, now, amount)
    gaps = [missing for rule in rules if (missing := _missing(rule, proofs))]
    for missing in gaps:
        if missing == [Proof.APPROVAL]:
            return _get_approval(goal, amount, proofs, now)
    if gaps:
        return _wait_for(min(gaps, key=len))
    return Impossible(reason=refusals[0])


def _get_approval(goal: HoldMoney, amount: int, proofs: dict[Proof, list[str]], now: Situation) -> NextStep:
    if any(r.account_id == goal.account_id for r in now.waiting(EscalateRequest)):
        return _wait_for([Proof.APPROVAL])
    request = EscalateRequest(account_id=goal.account_id, amount=amount, evidence=_all_ids(proofs))
    if reason := now.refusal(request):
        return Impossible(reason=f"The bank refused to approve it: {reason}")
    return Send(request=request)


# --- Releasing money -----------------------------------------------------------


def _lift(goal: LiftFreeze, now: Situation) -> NextStep | None:
    known = next((f for f in now.freezes if f.freeze_id == goal.freeze_id), None)
    if known and known.status not in LIVE:
        return None
    if any(r.freeze_id == goal.freeze_id for r in now.waiting(ReleaseRequest)):
        return None
    if any(
        a.accepted and isinstance(a.request, ReleaseRequest) and a.request.freeze_id == goal.freeze_id
        for a in now.asked
    ):
        return None
    rules = [r for r in now.rules if r.action == "release" and r.bank == goal.bank]
    if not rules:
        return Impossible(reason=f"No rule in force lets {goal.bank} release a freeze.")
    proofs = _proofs(goal, now, 0)
    if missing := _missing(rules[0], proofs):
        return _wait_for(missing)
    request = ReleaseRequest(freeze_id=goal.freeze_id, reason=goal.reason, evidence=_all_ids(proofs))
    if reason := now.refusal(request):
        return Impossible(reason=reason)
    return Send(request=request)
