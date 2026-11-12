import asyncio
from contextlib import aclosing

import pytest

from app.llm.gate import Gate


async def acquire(gate: Gate, positions: list[int] | None = None) -> None:
    async with aclosing(gate.wait_turn()) as it:
        async for p in it:
            if positions is not None:
                positions.append(p)


async def test_free_slot_is_immediate():
    gate = Gate(1)
    await acquire(gate)
    assert gate.active == 1
    gate.release()
    assert gate.active == 0


async def test_fifo_and_positions():
    gate = Gate(1, poll_s=0.01)
    await acquire(gate)  # slot taken
    order: list[str] = []
    pos_b: list[int] = []
    pos_c: list[int] = []

    async def worker(name, positions):
        await acquire(gate, positions)
        order.append(name)
        await asyncio.sleep(0.02)
        gate.release()

    b = asyncio.create_task(worker("b", pos_b))
    await asyncio.sleep(0.01)
    c = asyncio.create_task(worker("c", pos_c))
    await asyncio.sleep(0.03)
    assert gate.waiting == 2
    gate.release()
    await asyncio.gather(b, c)
    assert order == ["b", "c"]
    assert pos_b == [1]
    assert pos_c[0] == 2 and pos_c[-1] == 1  # moves up when b gets the slot
    assert gate.active == 0 and gate.waiting == 0


async def test_cancelled_waiter_leaves_queue():
    gate = Gate(1, poll_s=0.01)
    await acquire(gate)
    t = asyncio.create_task(acquire(gate))
    await asyncio.sleep(0.03)
    assert gate.waiting == 1
    t.cancel()
    with pytest.raises(asyncio.CancelledError):
        await t
    assert gate.waiting == 0
    gate.release()
    assert gate.active == 0


async def test_slot_handed_to_cancelled_waiter_is_released():
    gate = Gate(1, poll_s=10)  # waiter is parked inside wait_for when the slot arrives
    await acquire(gate)
    t = asyncio.create_task(acquire(gate))
    await asyncio.sleep(0.01)
    gate.release()  # hands the slot to t's future...
    t.cancel()  # ...but t is cancelled before it resumes
    with pytest.raises(asyncio.CancelledError):
        await t
    assert gate.active == 0 and gate.waiting == 0
