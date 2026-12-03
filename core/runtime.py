"""One background asyncio loop per process, shared by the UI and the sync API.

Streamlit reruns scripts on its own threads; async clients (httpx, AsyncAzureOpenAI) are loop-bound.
Running every request on this single long-lived loop keeps connections warm and pools shared.
"""
from __future__ import annotations

import asyncio
import queue
import threading
from concurrent.futures import Future
from typing import Any, AsyncIterator, Coroutine, Iterator, TypeVar

T = TypeVar("T")
_LOOP: asyncio.AbstractEventLoop | None = None
_LOCK = threading.Lock()
_DONE = object()


def loop() -> asyncio.AbstractEventLoop:
    global _LOOP
    with _LOCK:
        if _LOOP is None or _LOOP.is_closed():
            new_loop = asyncio.new_event_loop()
            ready = threading.Event()

            def _serve() -> None:
                asyncio.set_event_loop(new_loop)
                new_loop.call_soon(ready.set)
                new_loop.run_forever()

            threading.Thread(target=_serve, name="aurix-loop", daemon=True).start()
            ready.wait()
            _LOOP = new_loop
    return _LOOP


def submit(coro: Coroutine[Any, Any, T]) -> Future:
    return asyncio.run_coroutine_threadsafe(coro, loop())


def run(coro: Coroutine[Any, Any, T], timeout: float | None = None) -> T:
    return submit(coro).result(timeout=timeout)


def iterate(agen_factory, *args: Any, **kwargs: Any) -> Iterator[Any]:
    """Consume an async generator (created on the loop) from synchronous code, item by item."""
    q: queue.Queue = queue.Queue()

    async def pump() -> None:
        try:
            agen: AsyncIterator[Any] = agen_factory(*args, **kwargs)
            async for item in agen:
                q.put(item)
        except BaseException as exc:  # noqa: BLE001 - surface to the consumer
            q.put(exc)
        finally:
            q.put(_DONE)

    submit(pump())
    while True:
        item = q.get()
        if item is _DONE:
            return
        if isinstance(item, BaseException):
            raise item
        yield item
