"""Decides what should be true, and why. Owner: B (chikara9099).

To build here:
- llm/         the only code that calls OpenAI: typed answers, backup model, timeout, cost record
- read.py      read_message and read_file: claims, never facts
- trace.py     follow the money (pure code)
- signals.py   the points table of PLAN.md, section 5 (pure code)
- judge.py     close calls, by the large model
- write.py     texts for the caller and the bank, from allowed facts only
- assess.py    puts these together

The Brain never changes anything in the city.
"""

from app.config import get_settings
from app.contracts.brain import Assess, ReadRule


def get_brain() -> Assess:
    """The Engine gets its Brain here and does not know which one it is."""
    if get_settings().brain == "real":
        from app.brain.assess import assess

        return assess
    from app.brain.fake import assess as fake_assess

    return fake_assess


def get_rule_reader() -> ReadRule | None:
    """The fake Brain can't read."""
    if get_settings().brain == "real":
        from app.brain.assess import read_rule

        return read_rule
    return None
