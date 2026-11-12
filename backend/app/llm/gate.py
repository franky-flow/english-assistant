import asyncio
from collections import deque
from collections.abc import AsyncIterator


class Gate:
    """FIFO concurrency limiter that reports queue position while waiting.

    Usage:
        async for position in gate.wait_turn():
            ...  # tell the client it is queued
        try:
            ...  # use the slot
        finally:
            gate.release()

    ``release`` is synchronous so it is safe in ``finally`` blocks during cancellation.
    """

    def __init__(self, capacity: int, poll_s: float = 2.0):
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self.capacity = capacity
        self.poll_s = poll_s
        self.active = 0
        self._waiters: deque[asyncio.Future[None]] = deque()

    @property
    def waiting(self) -> int:
        return len(self._waiters)

    async def wait_turn(self) -> AsyncIterator[int]:
        if self.active < self.capacity and not self._waiters:
            self.active += 1
            return
        fut: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._waiters.append(fut)
        owned = False
        try:
            last = None
            while not fut.done():
                pos = self._waiters.index(fut) + 1
                if pos != last:
                    last = pos
                    yield pos
                try:
                    await asyncio.wait_for(asyncio.shield(fut), timeout=self.poll_s)
                except TimeoutError:
                    pass
            owned = True
        finally:
            if not owned:
                if fut in self._waiters:
                    self._waiters.remove(fut)
                elif fut.done():
                    # The slot was handed to us but the caller went away.
                    self.release()

    def release(self) -> None:
        while self._waiters:
            fut = self._waiters.popleft()
            if not fut.done():
                fut.set_result(None)  # hand the slot over; active count unchanged
                return
        self.active -= 1
