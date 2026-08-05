"""OS-level CPU/memory readouts for the Performance tab - this app's own
process, and (best-effort, by name match) FlightGear's fgfs process if it's
running locally. There's no cross-platform, dependency-free way to read GPU
utilization, so that's intentionally not attempted here - FlightGear's own
self-reported frame rate/frame time (see AutopilotController's
FG_PERF_PATHS) is the closest available proxy for "is rendering keeping up."
"""

from dataclasses import dataclass

import psutil

_FGFS_PROCESS_NAMES = ("fgfs.exe", "fgfs")


@dataclass(frozen=True)
class ProcessMetrics:
    found: bool
    cpu_percent: float = 0.0
    memory_mb: float = 0.0


class ProcessMetricsReader:
    """Wraps psutil.Process objects, which need one throwaway cpu_percent()
    call before their first real reading means anything (it measures usage
    *since the previous call*, not an instant value)."""

    def __init__(self):
        self._own = psutil.Process()
        self._own.cpu_percent()  # prime it; first real read happens on read_own()
        self._fgfs: psutil.Process | None = None

    def read_own(self) -> ProcessMetrics:
        try:
            return ProcessMetrics(
                found=True,
                cpu_percent=self._own.cpu_percent(),
                memory_mb=self._own.memory_info().rss / (1024 * 1024),
            )
        except psutil.Error:
            return ProcessMetrics(found=False)

    def read_flightgear(self) -> ProcessMetrics:
        if self._fgfs is None or not self._fgfs.is_running():
            self._fgfs = self._find_fgfs()
            if self._fgfs is not None:
                self._fgfs.cpu_percent()  # prime, same reason as __init__
                return ProcessMetrics(found=True)  # first read is always 0.0; next poll is real
        if self._fgfs is None:
            return ProcessMetrics(found=False)
        try:
            return ProcessMetrics(
                found=True,
                cpu_percent=self._fgfs.cpu_percent(),
                memory_mb=self._fgfs.memory_info().rss / (1024 * 1024),
            )
        except psutil.Error:
            self._fgfs = None
            return ProcessMetrics(found=False)

    @staticmethod
    def _find_fgfs() -> psutil.Process | None:
        for proc in psutil.process_iter(["name"]):
            if (proc.info.get("name") or "").lower() in _FGFS_PROCESS_NAMES:
                return proc
        return None
