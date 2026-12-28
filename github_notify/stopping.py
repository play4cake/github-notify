"""A quick stop on SIGTERM and SIGINT.

The signal sets the stop flag. Outside of the network the main loop sees the flag at its next check and ends.
While the main thread waits for GitHub, Telegram or the gateway (up to 15 s per request, and a pass or the weekly
summary makes dozens of requests), the wait is dropped at once with Stopping, so the container stops in a second
and not after its stop timeout with SIGKILL. A dropped request breaks nothing: the state is written only after
an answer, and a message that was not marked as sent stays in the queue and goes after the start.
Stopping is a BaseException, so `except Exception` of the main loop and `except GHError` do not catch it.
"""
from __future__ import annotations

import contextlib
import signal
import threading


class Stopping(BaseException):
    """The process is stopped while it waits for the network."""


_depth = 0          # > 0: the main thread waits for the network now


@contextlib.contextmanager
def network():
    """A network wait that a signal may drop. Does nothing in other threads (signals go to the main thread)."""
    global _depth
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    _depth += 1
    try:
        yield
    finally:
        _depth -= 1


def install(stop: threading.Event) -> None:
    """SIGTERM and SIGINT: set the stop flag; if the main thread waits for the network, drop the wait."""
    def handler(signum, frame):
        stop.set()
        if _depth:
            raise Stopping(signal.Signals(signum).name)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, handler)
