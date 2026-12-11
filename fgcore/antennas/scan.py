"""Scanning antenna beams, evaluated per sweep. See
docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md, section
2.3.

Every azimuth here is in the antenna's own frame: a compass bearing on a
ground or sea platform, nose-relative on an aircraft. The caller converts
a target's compass bearing into that frame (bearing - heading on an
aircraft) before asking whether the beam swept past it. Time is the
scenario's simulated clock in seconds (the clock spinning sensors use).

- beam_azimuth: where a rotating or sector-scanning beam points at t.
- swept: did the beam pass a bearing between two ticks?
- SweepTracker: per (radar, target) memory of the last tick and the last
  paint, so MainWindow can hold a sweep's result until the next sweep.
Plain Python, no Qt."""

import math
from dataclasses import dataclass

from fgcore.attachments.model import SCAN_ROTATING, SCAN_SECTOR, AntennaSettings


def sector_scan_offset(s: AntennaSettings, t_s: float) -> float:
    """A sector scan's offset from its centre at time t_s: a triangle wave
    from -w to +w and back once per scan_period_s, w = scan_width_deg / 2.
    With phase p = (t mod T) / T it is -w + 4wp for p <= 0.5 and 3w - 4wp
    after."""
    half = s.scan_width_deg / 2.0
    phase = (t_s % s.scan_period_s) / s.scan_period_s
    return -half + 4.0 * half * phase if phase <= 0.5 else 3.0 * half - 4.0 * half * phase


def beam_azimuth(s: AntennaSettings, t_s: float) -> float:
    """The beam's azimuth (antenna frame, 0-360) at time t_s. Rotating:
    az_deg + 360 t / T, minus for counter-clockwise. Sector scan: az_deg
    plus sector_scan_offset. Fixed and track: az_deg (a track beam's
    direction comes from its target, which the caller supplies)."""
    if s.scan == SCAN_ROTATING:
        sign = 1.0 if s.scan_clockwise else -1.0
        return (s.az_deg + sign * 360.0 * t_s / s.scan_period_s) % 360.0
    if s.scan == SCAN_SECTOR:
        return (s.az_deg + sector_scan_offset(s, t_s)) % 360.0
    return s.az_deg % 360.0


def _wrap180(angle_deg: float) -> float:
    """angle_deg wrapped into [-180, 180)."""
    return ((angle_deg + 180.0) % 360.0) - 180.0


def swept(s: AntennaSettings, t_prev_s: float, t_now_s: float, half_bw_deg: float, target_az_deg: float) -> bool:
    """True when the scanning beam passed target_az_deg (antenna frame)
    between t_prev_s and t_now_s, the swept arc widened by half_bw_deg on
    each side (half the azimuth -3 dB beamwidth). No time passed (or time
    ran backwards): False. Rotating: a gap of a full period or more always
    paints; otherwise the target's angular distance from the start
    azimuth, measured in the rotation direction, must fall inside
    [-half_bw, arc + half_bw]. Sector scan: the target must lie within
    the scan width plus half_bw of the centre; a gap of a full period or
    more then paints; otherwise the swept offsets are the minimum to
    maximum of the triangle wave over the interval - its two ends plus
    any turning point (every half period) inside it - widened by half_bw.
    Fixed and track pointing never sweep: False."""
    if t_now_s <= t_prev_s:
        return False
    period = s.scan_period_s
    if s.scan == SCAN_ROTATING:
        if t_now_s - t_prev_s >= period:
            return True
        start = beam_azimuth(s, t_prev_s)
        arc = 360.0 * (t_now_s - t_prev_s) / period
        distance = (target_az_deg - start) % 360.0 if s.scan_clockwise else (start - target_az_deg) % 360.0
        return distance <= arc + half_bw_deg or distance >= 360.0 - half_bw_deg
    if s.scan == SCAN_SECTOR:
        target_offset = _wrap180(target_az_deg - s.az_deg)
        if abs(target_offset) > s.scan_width_deg / 2.0 + half_bw_deg:
            return False
        if t_now_s - t_prev_s >= period:
            return True
        offsets = [sector_scan_offset(s, t_prev_s), sector_scan_offset(s, t_now_s)]
        half_period = period / 2.0
        turn = math.floor(t_prev_s / half_period) + 1
        while turn * half_period <= t_now_s:
            # Turning points: a whole period (even index) is the -w end, a half period the +w end.
            offsets.append(-s.scan_width_deg / 2.0 if turn % 2 == 0 else s.scan_width_deg / 2.0)
            turn += 1
        return min(offsets) - half_bw_deg <= target_offset <= max(offsets) + half_bw_deg
    return False


@dataclass
class _Track:
    last_t_s: float
    paint_t_s: float | None = None
    held: object = None


class SweepTracker:
    """Per-key memory for per-sweep evaluation. A key names one radar and
    one target (MainWindow uses tuples such as ("det", attachment id,
    target id)). update() is called once per line-of-sight tick per key:
    when the beam swept past the target since the key's previous tick it
    calls evaluate() and holds the result; it returns the held result and
    its age, or (None, None) when there is no paint younger than hold_s.
    The first tick for a key, and a tick whose time is earlier than the
    key's previous tick (a scenario reset), count as a gap of one full
    period, so a target inside the scan is painted at once. Frozen time
    (the same t again) sweeps nothing and keeps holding. Every key passed
    to update() since the last prune_untouched() call is remembered, so
    MainWindow can drop the memory of radars and targets that were not
    evaluated in a tick (deleted, switched off, out of the scenario) with
    one call at the end of the tick."""

    def __init__(self) -> None:
        self._tracks: dict[object, _Track] = {}
        self._touched: set = set()

    def update(
        self, key, s: AntennaSettings, now_s: float, half_bw_deg: float, target_az_deg: float, hold_s: float, evaluate,
    ) -> tuple[object | None, float | None]:
        self._touched.add(key)
        track = self._tracks.get(key)
        if track is None or now_s < track.last_t_s:
            track = _Track(last_t_s=now_s - s.scan_period_s)
            self._tracks[key] = track
        if swept(s, track.last_t_s, now_s, half_bw_deg, target_az_deg):
            track.held = evaluate()
            track.paint_t_s = now_s
        track.last_t_s = now_s
        if track.paint_t_s is None or now_s - track.paint_t_s > hold_s:
            return None, None
        return track.held, now_s - track.paint_t_s

    def prune_untouched(self) -> None:
        """Forgets every key that update() was not called with since the
        previous prune_untouched(), then starts a new round. A radar that
        comes back (switched on again) is then painted at once, like a
        first tick."""
        for key in [key for key in self._tracks if key not in self._touched]:
            del self._tracks[key]
        self._touched = set()

    def clear(self) -> None:
        """Forgets everything (a new scenario)."""
        self._tracks.clear()
        self._touched = set()
