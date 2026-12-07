"""TimelineModel - the data behind the Timeline dock (docs/superpowers/
specs/2026-12-06-stk-style-workspace-design.md, section 6). Pure logic,
no Qt.

Each live detection pass (MainWindow._update_los_readings) reports, per
emitter, whether that emitter detects the SUT and whether the SUT's RWR
detects that emitter, stamped with the scenario clock's UTC. The model
keeps one row per emitter (in the order emitters first appear) and turns
each run of consecutive "on" samples into one interval [first on-sample,
last on-sample].

A bar stays open from one sample to the next until a sample says "off",
the emitter is missing from a sample (it was deleted), or pause() is
called (telemetry went stale, FlightGear disconnected, or a replay is
showing). So a gap in the data is never drawn as a solid bar. While the
scenario is paused the clock doesn't move, so samples arrive with the
same time and open bars simply don't grow."""

from dataclasses import dataclass, field
from datetime import datetime

Interval = tuple[datetime, datetime]
_DETECT, _RWR = 0, 1


@dataclass(frozen=True)
class TimelineRow:
    marker_id: int
    name: str
    detect: tuple[Interval, ...]
    rwr: tuple[Interval, ...]


@dataclass
class _Row:
    name: str
    # intervals[channel] is a list of [start, end]; open[channel] says
    # whether the last interval is still being extended.
    intervals: tuple[list[list[datetime]], list[list[datetime]]] = field(default_factory=lambda: ([], []))
    open: list[bool] = field(default_factory=lambda: [False, False])


class TimelineModel:
    def __init__(self):
        self._rows: dict[int, _Row] = {}
        # Changes whenever rows() would return something different, so the
        # view can skip rebuilding when nothing changed. record() bumps it
        # only for a new row, a rename, a new interval or an open interval
        # growing; a repeat sample (paused clock) or an "off" sample leaves
        # rows() the same and doesn't bump it.
        self.revision = 0

    def record(self, t: datetime, samples: dict[int, tuple[str, bool, bool]]) -> None:
        """samples: {marker_id: (name, emitter_detects_sut, sut_rwr_detects_emitter)}
        for every emitter in this detection pass."""
        for marker_id, row in self._rows.items():
            if marker_id not in samples:
                row.open = [False, False]
        changed = False
        for marker_id, (name, detected, rwr) in samples.items():
            row = self._rows.get(marker_id)
            if row is None:
                row = self._rows[marker_id] = _Row(name)
                changed = True
            if row.name != name:
                row.name = name
                changed = True
            for channel, on in ((_DETECT, detected), (_RWR, rwr)):
                intervals = row.intervals[channel]
                if not on:
                    row.open[channel] = False
                elif row.open[channel]:
                    # max(): a small backwards step of the clock (it adopts
                    # FlightGear's time) never shrinks a bar.
                    new_end = max(intervals[-1][1], t)
                    if new_end != intervals[-1][1]:
                        intervals[-1][1] = new_end
                        changed = True
                else:
                    intervals.append([t, t])
                    row.open[channel] = True
                    changed = True
        if changed:
            self.revision += 1

    def pause(self) -> None:
        """Closes every open bar; the next "on" sample starts a new one."""
        for row in self._rows.values():
            row.open = [False, False]

    def clear(self) -> None:
        self._rows.clear()
        self.revision += 1

    def rows(self) -> list[TimelineRow]:
        return [
            TimelineRow(
                marker_id, row.name,
                tuple((a, b) for a, b in row.intervals[_DETECT]),
                tuple((a, b) for a, b in row.intervals[_RWR]),
            )
            for marker_id, row in self._rows.items()
        ]
