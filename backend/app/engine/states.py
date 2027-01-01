"""The states of an action (see `Action` in the tables), and how we write down that one came to nothing."""

from enum import StrEnum


class State(StrEnum):
    SAVED = "SAVED"  # written down. We may have been stopped while sending it
    SENT = "SENT"  # the city has it. Without a city id it is a ghost: no result event will come
    UNKNOWN = "UNKNOWN"  # no answer came, so it may have happened
    DONE = "DONE"
    FAILED = "FAILED"


WAITING = {State.SAVED, State.SENT, State.UNKNOWN}
NEVER_HAPPENED = {"status": "NEVER_HAPPENED"}  # it may be sent again


class CaseStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    ANSWERED = "ANSWERED"  # a reply was enough
