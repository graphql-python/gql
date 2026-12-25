"""Utilities to manipulate several python objects."""

import asyncio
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

    # Like asyncio.wait_for on Python >= 3.12
    async with asyncio.timeout(timeout):
        return await aw
