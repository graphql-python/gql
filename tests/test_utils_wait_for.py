import asyncio

import pytest

from gql.utils import _wait_for_in_task, wait_for

# Test the public function and the Python 3.10 implementation on all Python versions
implementations = pytest.mark.parametrize(
    "wait_for_impl", [wait_for, _wait_for_in_task], ids=["wait_for", "in_task"]
)


@pytest.mark.asyncio
@implementations
async def test_wait_for_returns_result(wait_for_impl):
    async def coro():
        await asyncio.sleep(0)
        return "result"

    assert await wait_for_impl(coro(), 1) == "result"


@pytest.mark.asyncio
@implementations
async def test_wait_for_raises_exception(wait_for_impl):
    async def coro():
        await asyncio.sleep(0)
        raise ConnectionRefusedError("refused")

    with pytest.raises(ConnectionRefusedError, match="refused"):
        await wait_for_impl(coro(), 1)


@pytest.mark.asyncio
async def test_wait_for_without_timeout():
    async def coro():
        await asyncio.sleep(0)
        return "result"

    assert await wait_for(coro(), None) == "result"


@pytest.mark.asyncio
async def test_wait_for_zero_timeout():
    """With a timeout of 0, fail immediately if the awaitable is not done yet"""
    loop = asyncio.get_running_loop()

    done = loop.create_future()
    done.set_result("result")
    assert await wait_for(done, 0) == "result"

    event = asyncio.Event()
    with pytest.raises(asyncio.TimeoutError):
        await wait_for(event.wait(), 0)


@pytest.mark.asyncio
@implementations
async def test_wait_for_timeout_cancels_awaitable(wait_for_impl):
    cancelled = False

    async def coro():
        nonlocal cancelled
        try:
            await asyncio.Future()
        except asyncio.CancelledError:
            cancelled = True
            raise

    with pytest.raises(asyncio.TimeoutError):
        await wait_for_impl(coro(), 0.01)

    assert cancelled


@pytest.mark.asyncio
@implementations
async def test_wait_for_timeout_with_awaitable_ignoring_cancellation(wait_for_impl):
    """If the awaitable ignores the cancellation at the timeout, return its result"""

    async def coro():
        try:
            await asyncio.Future()
        except asyncio.CancelledError:
            return "result"

    assert await wait_for_impl(coro(), 0.01) == "result"


@pytest.mark.asyncio
@implementations
@pytest.mark.parametrize("outcome", ["result", "exception"])
async def test_wait_for_does_not_lose_cancellation(wait_for_impl, outcome):
    """The cancellation of the caller must not be lost if the awaitable completes
    at the same time, as asyncio.wait_for does on Python < 3.12."""
    loop = asyncio.get_running_loop()
    inner = loop.create_future()
    outer = asyncio.create_task(wait_for_impl(inner, 10))
    await asyncio.sleep(0)

    # The awaitable completes and the caller is cancelled in the same iteration
    if outcome == "result":
        inner.set_result("connected")
    else:
        inner.set_exception(ConnectionRefusedError())
    outer.cancel()

    with pytest.raises(asyncio.CancelledError):
        await outer


@pytest.mark.asyncio
@implementations
async def test_wait_for_cancellation_waits_for_awaitable(wait_for_impl):
    """If the caller is cancelled, the awaitable is cancelled and has finished
    when CancelledError is raised."""
    entered = asyncio.Event()
    events = []

    async def coro():
        entered.set()
        try:
            await asyncio.Future()
        except asyncio.CancelledError:
            await asyncio.sleep(0)
            events.append("cleanup done")
            raise ConnectionError("failed during the cancellation")

    outer = asyncio.create_task(wait_for_impl(coro(), 10))
    await entered.wait()
    outer.cancel()

    with pytest.raises((asyncio.CancelledError, ConnectionError)):
        await outer

    assert events == ["cleanup done"]
