"""Rolling latency/timing statistics for the Performance tab.

Plain data structure with no Qt dependency, so it can be unit-tested and
reasoned about on its own - the widget just reads a snapshot() from it.
"""

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class StatsSnapshot:
    count: int
    last_ms: float
    min_ms: float
    mean_ms: float
    p95_ms: float
    max_ms: float

    @classmethod
    def empty(cls) -> "StatsSnapshot":
        return cls(count=0, last_ms=0.0, min_ms=0.0, mean_ms=0.0, p95_ms=0.0, max_ms=0.0)


class RollingStats:
    """Fixed-size rolling window of timing samples, in seconds in, ms out.

    Bounded deque rather than an ever-growing list - a Performance tab left
    open for hours shouldn't leak memory or have "min" permanently pinned to
    a value from an hour ago.
    """

    def __init__(self, window_size: int = 200):
        self._samples: deque[float] = deque(maxlen=window_size)

    def record(self, elapsed_sec: float) -> None:
        self._samples.append(elapsed_sec * 1000.0)

    def reset(self) -> None:
        self._samples.clear()

    def snapshot(self) -> StatsSnapshot:
        if not self._samples:
            return StatsSnapshot.empty()
        ordered = sorted(self._samples)
        n = len(ordered)
        p95_index = min(n - 1, int(n * 0.95))
        return StatsSnapshot(
            count=n,
            last_ms=self._samples[-1],
            min_ms=ordered[0],
            mean_ms=sum(ordered) / n,
            p95_ms=ordered[p95_index],
            max_ms=ordered[-1],
        )
