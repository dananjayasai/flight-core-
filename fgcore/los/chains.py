"""Live, in-memory interval tracker for the Chains (multi-hop access)
stat - see docs/superpowers/specs/2026-10-08-chains-multi-hop-access-
design.md. Pure Python, no Qt: MainWindow owns one ChainTracker instance
and feeds it one record_tick() call per LOS check (or a pause() call
when ticking itself pauses); this module has no knowledge of emitters,
markers, or detection mechanisms - MainWindow computes the set of
currently-covering marker ids and hands it over already resolved,
alongside a label for each one."""

from dataclasses import dataclass
from typing import Callable

_GAP_LABEL = "GAP"


@dataclass
class ChainEvent:
    """marker_id: None for the synthetic GAP interval (see record_tick's
    own docstring). label: the emitter's per-kind identity ("A1"/"S1"/
    "M1"/"SH1"/..., see fgcore.mapping.emitter_identity) or "GAP".
    started_at/ended_at: wall-clock time.time() values (matching
    MainWindow._last_sut_sample_received_at's own convention, NOT
    time.monotonic()) - ended_at is None while the interval is still
    open."""

    marker_id: int | None
    label: str
    started_at: float
    ended_at: float | None


class ChainTracker:
    """Tracks, across a manually start/stop/reset-controlled window
    (shared with CoverageTracker - this class has no is_running concept
    of its own, see the design spec's Architecture section), which
    specific emitter(s) have custody of the SUT at any moment, as a set
    of open/closed time intervals - one per emitter that's ever covered,
    plus a synthetic "GAP" interval open exactly when nothing is."""

    def __init__(self) -> None:
        self._open: dict[int | None, ChainEvent] = {}
        self._closed: list[ChainEvent] = []

    @property
    def open_events(self) -> list[ChainEvent]:
        return list(self._open.values())

    @property
    def closed_events(self) -> list[ChainEvent]:
        return list(self._closed)

    @property
    def all_events(self) -> list[ChainEvent]:
        """Closed history followed by whatever's still open, in the
        order each interval started - the shape both the log table and
        the export need."""
        return sorted(self._closed + list(self._open.values()), key=lambda e: e.started_at)

    def record_tick(
        self, covered_marker_ids: set[int], label_for: "Callable[[int], str]", now: float,
    ) -> None:
        """covered_marker_ids: every marker id currently covering the
        SUT by ANY detection mechanism (MainWindow has already resolved
        this - see the design spec's Semantics section for the exact
        per-mechanism check). label_for: resolves a marker id to its
        display label; called only for ids that are newly opening an
        interval, never for ids already open."""
        currently_open_marker_ids = {marker_id for marker_id in self._open if marker_id is not None}
        newly_covering = covered_marker_ids - currently_open_marker_ids
        no_longer_covering = currently_open_marker_ids - covered_marker_ids
        for marker_id in no_longer_covering:
            self._close(marker_id, now)

        for marker_id in newly_covering:
            self._open[marker_id] = ChainEvent(marker_id, label_for(marker_id), now, None)

        gap_is_open = None in self._open
        if covered_marker_ids:
            if gap_is_open:
                self._close(None, now)
        else:
            if not gap_is_open:
                self._open[None] = ChainEvent(None, _GAP_LABEL, now, None)

    def pause(self, now: float) -> None:
        """Force-closes every currently-open interval (including an
        open GAP) at the given time, without opening anything new -
        called whenever ticking itself pauses (Stop, Disconnect, or a
        stale-telemetry tick - see the design spec's Semantics section
        for why all three need this, and why pausing closes intervals
        rather than silently leaving them open across the gap). A
        no-op when nothing is open."""
        for marker_id in list(self._open.keys()):
            self._close(marker_id, now)

    def reset(self) -> None:
        """Discards everything, open and closed, with no attempt to
        close anything first - there's nothing meaningful to record
        about an interval the user is explicitly asking to forget."""
        self._open.clear()
        self._closed.clear()

    def _close(self, marker_id: int | None, now: float) -> None:
        event = self._open.pop(marker_id)
        event.ended_at = now
        self._closed.append(event)
