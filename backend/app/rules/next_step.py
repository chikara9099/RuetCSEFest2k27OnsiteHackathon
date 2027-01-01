from datetime import datetime

from app.contracts.brain import HoldMoney, LiftFreeze
from app.contracts.engine import NextStep
from app.db.tables import Evidence


def next_step(goal: HoldMoney | LiftFreeze, evidence: list[Evidence], at: datetime) -> NextStep:
    """What to do now for this goal, under the rules in force at this city time. TODO(A)."""
    raise NotImplementedError
