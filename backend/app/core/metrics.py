"""How long requests take, by route. The slowest twentieth (P95) shows what an average hides."""
from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque

KEEP, ENOUGH = 500, 40  # latest requests kept for each route, and how many are needed before a figure means anything
SLOW_MS, QUIET_SECONDS = 5000, 600


class Latency:
    def __init__(self):
        self._ms: dict[str, deque] = defaultdict(lambda: deque(maxlen=KEEP))
        self._warned: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _p(values: list[int], share: float) -> int:
        return values[max(0, math.ceil(len(values) * share) - 1)]

    def add(self, route: str, ms: int) -> int | None:
        """Returns the P95 when the route has become slow, at most once in ten minutes."""
        with self._lock:
            q = self._ms[route]
            q.append(ms)
            if ms < SLOW_MS or len(q) < ENOUGH:
                return None
            p95, t = self._p(sorted(q), 0.95), time.monotonic()
            if p95 < SLOW_MS or t - self._warned.get(route, -QUIET_SECONDS) < QUIET_SECONDS:
                return None
            self._warned[route] = t
            return p95

    def report(self) -> dict[str, dict[str, int]]:
        with self._lock:
            rows = {k: sorted(v) for k, v in self._ms.items() if v}
        out = {k: {"requests": len(v), "median_ms": self._p(v, 0.5), "p95_ms": self._p(v, 0.95)} for k, v in rows.items()}
        return dict(sorted(out.items(), key=lambda x: -x[1]["p95_ms"]))


latency = Latency()
