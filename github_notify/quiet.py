"""EN: Quiet logs: a failure that repeats is written once, then one line when it is over.
RU: Тихие журналы: повторяющийся сбой пишется один раз, затем одна строка, когда он прошёл.
"""
from __future__ import annotations

from .logsetup import log


class Quiet:
    def _quiet_init(self) -> None:
        self._warned: dict[str, int] = {}

    def warn_once(self, key: str, msg: str) -> None:
        n = self._warned.get(key, 0)
        self._warned[key] = n + 1
        if n == 0:
            log.warning("%s", msg)
        else:
            log.debug("%s (repeat %s)", msg, n + 1)

    def recovered(self, key: str, what: str) -> None:
        n = self._warned.pop(key, 0)
        if n:
            log.info("works again: %s (failures in a row: %s)", what, n)
