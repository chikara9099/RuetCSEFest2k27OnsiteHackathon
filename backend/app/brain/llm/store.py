"""Keeps every call: for the cost of a case, and so that the same question is never paid for twice."""

from typing import Any, Protocol

from sqlalchemy import select

from app.db.session import new_session
from app.db.tables import LlmCall


class CallStore(Protocol):
    async def find(self, input_hash: str) -> dict[str, Any] | None: ...
    async def save(self, call: LlmCall) -> None: ...


class DatabaseStore:
    async def find(self, input_hash: str) -> dict[str, Any] | None:
        question = select(LlmCall.output).where(LlmCall.input_hash == input_hash, LlmCall.output.is_not(None)).limit(1)
        async with new_session() as session:
            return await session.scalar(question)

    async def save(self, call: LlmCall) -> None:
        async with new_session() as session, session.begin():
            session.add(call)


class MemoryStore:
    """For tests and tools."""

    def __init__(self) -> None:
        self.calls: list[LlmCall] = []

    async def find(self, input_hash: str) -> dict[str, Any] | None:
        return next((c.output for c in self.calls if c.input_hash == input_hash and c.output), None)

    async def save(self, call: LlmCall) -> None:
        self.calls.append(call)
