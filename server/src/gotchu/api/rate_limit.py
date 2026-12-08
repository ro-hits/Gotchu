"""Per-visitor message rate limit, kept in memory."""

import time
from collections import OrderedDict, deque
from collections.abc import Callable

from gotchu.core.models import UsageLimits

_MINUTE = 60.0
_DAY = 86_400.0


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic, max_keys: int = 10_000) -> None:
        self._clock = clock
        self._max_keys = max_keys
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._hits)

    def allow(self, key: str, limits: UsageLimits) -> bool:
        now = self._clock()
        hits = self._hits.setdefault(key, deque())
        self._hits.move_to_end(key)
        while hits and hits[0] <= now - _DAY:
            hits.popleft()
        in_last_minute = sum(1 for t in hits if t > now - _MINUTE)
        allowed = (
            in_last_minute < limits.messages_per_minute and len(hits) < limits.messages_per_day
        )
        if allowed:
            hits.append(now)
        if len(self._hits) > self._max_keys:
            self._sweep(now)
        return allowed

    def _sweep(self, now: float) -> None:
        for hits in self._hits.values():
            while hits and hits[0] <= now - _DAY:
                hits.popleft()
        for key in [k for k, hits in self._hits.items() if not hits]:
            del self._hits[key]
        while len(self._hits) > self._max_keys:
            self._hits.popitem(last=False)
