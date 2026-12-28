"""One PDW run (plan ruling 2): the pulse generator, the live UXG stream
and the dump, driven by the scenario's elapsed time. MainWindow builds the
radar sources and calls tick() from its emitter tick; everything else is
here. Qt-free.
"""
from __future__ import annotations

import time
from collections import deque

from fgcore.pdw.dump import PdwDump
from fgcore.pdw.pulses import PS_PER_S, PulseGenerator
from fgcore.pdw.uxg import UxgStream

# Pulses are generated this far past the lead time, so the next tick (50 ms
# later) never leaves a gap the UXG would play as silence.
EXTRA_AHEAD_S = 0.1


class PdwSession:
    """Generates windows [last end, elapsed + lead + EXTRA_AHEAD_S) and
    hands their pulses to the stream (None = record only) and the dump
    (None = no dump). T0, the scenario time at start(), is time zero of the
    stream and of the dump."""

    def __init__(self, sensitivity_dbm: float, lead_s: float, stream: UxgStream | None, dump: PdwDump | None):
        self.generator = PulseGenerator(sensitivity_dbm)
        self.lead_s, self.stream, self.dump = lead_s, stream, dump
        self.t0_ps = 0
        self._end_ps = 0
        self.running = False
        # (perf_counter time, label, power_dbm) of recent pulses, for the
        # per-radar table (pulses in the last second, last amplitude).
        self._recent: deque = deque()
        self._last_power: dict[str, float] = {}

    def start(self, elapsed_s: float) -> None:
        """Sets T0 to elapsed_s and starts the stream (UxgError when the
        UXG can't be set up; nothing is left running then)."""
        self.t0_ps = round(elapsed_s * PS_PER_S)
        self._end_ps = self.t0_ps
        self.generator.reset()
        if self.dump is not None:
            self.dump.t0_ps = self.t0_ps
        if self.stream is not None:
            self.stream.start(self.t0_ps)
        self.running = True

    def tick(self, sources, elapsed_s: float) -> None:
        """Generates the next window and passes its pulses on. A paused
        scenario's elapsed time stands still, so its windows are empty and
        the UXG plays silence (no time jump)."""
        if not self.running:
            return
        end_ps = round((elapsed_s + self.lead_s + EXTRA_AHEAD_S) * PS_PER_S)
        if end_ps <= self._end_ps:
            return
        pulses = self.generator.window(sources, self._end_ps, end_ps)
        self._end_ps = end_ps
        if self.stream is not None:
            self.stream.send(pulses)
        if self.dump is not None:
            self.dump.append(pulses)
        now = time.perf_counter()
        for pulse in pulses:
            self._last_power[pulse.label] = pulse.power_dbm
        self._recent.extend((now, pulse.label) for pulse in pulses)

    def radar_table(self) -> list[tuple[str, int, float]]:
        """(radar label, pulses generated in the last second, last amplitude
        dBm) for every radar heard so far, by label."""
        cutoff = time.perf_counter() - 1.0
        while self._recent and self._recent[0][0] < cutoff:
            self._recent.popleft()
        counts: dict[str, int] = {}
        for _t, label in self._recent:
            counts[label] = counts.get(label, 0) + 1
        return [(label, counts.get(label, 0), power) for label, power in sorted(self._last_power.items())]

    def stats(self) -> dict:
        """The stream's stats (or a record-only state) plus the dump's
        error and pulse count."""
        stats = self.stream.stats() if self.stream is not None else {"state": "recording" if self.running else "stopped"}
        if self.dump is not None:
            stats["dump_error"] = self.dump.error
            stats["dumped"] = self.dump.count
        return stats

    def stop(self) -> str:
        """Stops the stream and closes the dump; returns the dump's note
        (or "" with no dump)."""
        self.running = False
        if self.stream is not None:
            self.stream.stop()
        return self.dump.close() if self.dump is not None else ""
