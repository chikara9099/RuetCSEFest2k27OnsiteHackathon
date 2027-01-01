import asyncio
from dataclasses import dataclass, field
from hashlib import sha256
from time import monotonic
from uuid import UUID

import structlog
from pydantic import BaseModel

from app.brain.llm.models import CHAIN, Model, Role
from app.brain.llm.openai_caller import Caller
from app.brain.llm.store import CallStore
from app.db.tables import LlmCall

log = structlog.get_logger()


class LlmUnavailable(Exception):
    """No model gave a usable answer. The caller must carry on without AI."""


@dataclass
class Gateway:
    call: Caller
    store: CallStore
    patience: float = 6  # seconds before we also ask the second model: less than one city minute
    deadline: float = 20  # seconds until we give up
    large_is_slower: float = 2  # the large models think longer, so they get more time
    rest: float = 30  # seconds before we ask the same question again after every model failed
    chain: dict[Role, tuple[Model, Model]] = field(default_factory=lambda: CHAIN)
    _failed_at: dict[str, float] = field(default_factory=dict)

    @staticmethod
    def _key(*parts: str) -> str:
        return sha256("\0".join(parts).encode()).hexdigest()

    async def saved[T: BaseModel](self, job: str, version: str, same_as: str, answer: type[T]) -> T | None:
        found = await self.store.find(self._key(job, version, same_as))
        return answer.model_validate(found) if found else None

    async def ask[T: BaseModel](
        self,
        role: Role,
        job: str,
        version: str,
        system: str,
        user: str,
        answer: type[T],
        case_id: UUID | None = None,
        images: tuple[bytes, ...] = (),
        same_as: str | None = None,
    ) -> T:
        """`same_as` names the question, when small changes in the text should not make it a new one."""
        pictures = [sha256(image).hexdigest() for image in images]
        key = self._key(job, version, same_as) if same_as else self._key(job, version, system, user, *pictures)
        if saved := await self.store.find(key):
            return answer.model_validate(saved)
        if monotonic() - self._failed_at.get(key, -self.rest) < self.rest:
            raise LlmUnavailable(job)

        async def attempt(model: Model) -> T:
            started = monotonic()
            record = LlmCall(case_id=case_id, job=job, model=model.name, prompt_version=version, input_hash=key)
            try:
                raw = await self.call(model, system, user, answer, images)
                record.input_tokens, record.cached_tokens = raw.input_tokens, raw.cached_tokens
                record.output_tokens = raw.output_tokens
                record.cost_usd = model.cost(raw.input_tokens, raw.cached_tokens, raw.output_tokens)
                record.output = raw.value.model_dump(mode="json")
                return answer.model_validate(record.output)
            except asyncio.CancelledError:
                record.error = "stopped: the other model was faster, or time was up"
                raise
            except Exception as problem:
                record.error = type(problem).__name__  # never the text: it could quote the caller
                log.warning("llm call failed", job=job, model=model.name, error=record.error)
                raise
            finally:
                record.milliseconds = round((monotonic() - started) * 1000)
                await asyncio.shield(self.store.save(record))

        try:
            return await self._first_good_answer([lambda m=m: attempt(m) for m in self.chain[role]], job, role)
        except LlmUnavailable:
            self._failed_at[key] = monotonic()
            raise

    async def _first_good_answer(self, attempts: list, job: str, role: Role):
        """Start the first attempt. Start the next one when it fails or is slow. Take the first good answer."""
        waiting = list(attempts)
        running: set[asyncio.Task] = set()
        slower = self.large_is_slower if role == Role.LARGE else 1
        end = monotonic() + self.deadline * slower
        try:
            while (waiting or running) and monotonic() < end:
                if waiting:
                    running.add(asyncio.create_task(waiting.pop(0)()))
                left = end - monotonic()
                done, running = await asyncio.wait(
                    running,
                    timeout=min(self.patience * slower, left) if waiting else left,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in done:
                    if task.exception() is None:
                        return task.result()
            raise LlmUnavailable(job)
        finally:
            for task in running:
                task.cancel()
            await asyncio.gather(*running, return_exceptions=True)
