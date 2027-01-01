"""The city allows 10 requests a second for each run. We stay below that, and requests about money go first."""

import asyncio
import heapq
from collections import deque
from itertools import count


class Limiter:
    def __init__(self, per_second: int = 8) -> None:
        self._per_second = per_second
        self._started: deque[float] = deque()  # when the last requests went out
        self._waiting: list[tuple[int, int, asyncio.Future[None]]] = []
        self._order = count()
        self._wake_up: asyncio.TimerHandle | None = None

    async def wait_for_turn(self, *, urgent: bool = False) -> None:
        turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        heapq.heappush(self._waiting, (0 if urgent else 1, next(self._order), turn))
        self._let_through()
        await turn

    def _let_through(self) -> None:
        loop = asyncio.get_running_loop()
        while self._waiting:
            while self._started and loop.time() - self._started[0] >= 1:
                self._started.popleft()
            if len(self._started) >= self._per_second:
                if self._wake_up is None or self._wake_up.when() <= loop.time():
                    self._wake_up = loop.call_at(self._started[0] + 1.001, self._let_through)
                return
            turn = heapq.heappop(self._waiting)[2]
            if not turn.done():  # the one who waited may have been cancelled
                self._started.append(loop.time())
                turn.set_result(None)
