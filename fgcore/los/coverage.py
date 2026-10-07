"""Live, in-memory accumulator for the Coverage Figures of Merit stat -
see docs/superpowers/specs/2026-10-07-coverage-figures-of-merit-design.md.
Pure Python, no Qt: MainWindow owns one CoverageTracker instance and
feeds it one record_tick() call per LOS check; this module has no
knowledge of emitters, markers, or detection mechanisms - MainWindow
computes the single "covered" boolean and hands it over already
resolved."""


class CoverageTracker:
    """Tracks, across a manually start/stop-controlled window, how much
    of the elapsed wall-clock time the SUT was "covered" (as determined
    by the caller) versus not. Start/Stop is pause/resume - stopping and
    starting again continues adding to the same total; reset() is the
    only way to zero it. See the design spec's "Semantics" section for
    the full reasoning."""

    def __init__(self) -> None:
        self._running = False
        self._total_elapsed_sec = 0.0
        self._covered_sec = 0.0

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def total_elapsed_sec(self) -> float:
        return self._total_elapsed_sec

    @property
    def covered_sec(self) -> float:
        return self._covered_sec

    @property
    def coverage_fraction(self) -> float:
        """0.0 when total_elapsed_sec==0 (nothing recorded yet) rather
        than raising a divide-by-zero - there's no meaningful fraction
        of zero elapsed time, and "not covered" is a more honest
        default than "fully covered" for a stat nobody has started."""
        if self._total_elapsed_sec == 0.0:
            return 0.0
        return self._covered_sec / self._total_elapsed_sec

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def reset(self) -> None:
        self._total_elapsed_sec = 0.0
        self._covered_sec = 0.0

    def record_tick(self, covered: bool, elapsed_sec: float) -> None:
        """A no-op while stopped, so callers never need to guard this
        call themselves - this is what makes a FlightGear disconnect
        (no new ticks arrive at all) and the manual Stop button behave
        identically from this class's point of view."""
        if not self._running:
            return
        self._total_elapsed_sec += elapsed_sec
        if covered:
            self._covered_sec += elapsed_sec
