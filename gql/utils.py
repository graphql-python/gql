"""Utilities to manipulate several python objects."""

import asyncio
import sys
from typing import Awaitable, List, Optional, TypeVar

T = TypeVar("T")


# From this response in Stackoverflow
# http://stackoverflow.com/a/19053800/1072990
def to_camel_case(snake_str):
    components = snake_str.split("_")
    # We capitalize the first letter of each component except the first one
    # with the 'title' method and join them together.
    return components[0] + "".join(x.title() if x else "_" for x in components[1:])


def str_first_element(errors: List) -> str:
    try:
        first_error = errors[0]
    except (KeyError, TypeError):
        first_error = errors

    return str(first_error)


async def wait_for(aw: Awaitable[T], timeout: Optional[float]) -> T:
    """Same as :func:`asyncio.wait_for`, without losing a cancellation.

    On Python < 3.12, asyncio.wait_for ignores a cancellation of the calling task
    if the awaitable completes at the same time: it returns its result or raises
    its exception instead of raising CancelledError.

    :raises asyncio.TimeoutError: if the awaitable did not complete in time
    """
    if timeout is None:
        return await aw

    if timeout <= 0:
        # Fail immediately if the awaitable is not done yet, like asyncio.wait_for.
        # This case does not lose a cancellation on any Python version.
        return await asyncio.wait_for(aw, timeout)

    if sys.version_info >= (3, 11):
        # Like asyncio.wait_for on Python >= 3.12
        async with asyncio.timeout(timeout):
            return await aw

    return await _wait_for_in_task(aw, timeout)  # pragma: no cover


async def _wait_for_in_task(aw: Awaitable[T], timeout: float) -> T:
    """Implementation of wait_for for Python 3.10, which has no asyncio.timeout.

    Run the awaitable in a separate task, like asyncio.wait_for on Python 3.10,
    but always raise CancelledError if the calling task is cancelled.
    """
    task = asyncio.ensure_future(aw)

    try:
        done, _ = await asyncio.wait({task}, timeout=timeout)
    except asyncio.CancelledError:
        task.cancel()
        await asyncio.wait({task})
        if not task.cancelled():
            # Retrieve the exception to avoid an "exception was never retrieved" log
            task.exception()
        raise

    if not done:
        task.cancel()
        await asyncio.wait({task})
        if task.cancelled():
            raise asyncio.TimeoutError()

    return task.result()
