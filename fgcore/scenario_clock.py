"""Scenario time for the animation toolbar (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 5). Pure, no Qt; the
monotonic time source is injectable so tests can drive it.

There are two clocks because they serve different needs:

- ScenarioClock is the UTC time shown in the toolbar and used to stamp
  Timeline intervals. It runs at the chosen speed while playing and stops
  while paused. It adopts FlightGear's own /sim/time/gmt whenever that
  drifts more than SYNC_TOLERANCE_SEC away: FlightGear is the authority,
  and the local extrapolation only smooths the display between 1 Hz polls.
- SimElapsedClock is a plain seconds counter for airborne-emitter paths,
  which are evaluated as "position after N seconds of flying". It also
  runs at the chosen speed and stops while paused, but it never jumps,
  because a jump would make every airborne emitter jump with it."""

import time
from datetime import datetime, timedelta, timezone
from typing import Callable

SPEED_STEPS: tuple[int, ...] = (1, 2, 4, 8)
SYNC_TOLERANCE_SEC = 2.0


def next_speed(current: int, direction: int) -> int:
    """The next SPEED_STEPS entry above (direction > 0) or below
    (direction < 0) current, clamped at both ends. A current value that
    isn't in SPEED_STEPS snaps to the nearest step in that direction."""
    if direction > 0:
        return next((s for s in SPEED_STEPS if s > current), SPEED_STEPS[-1])
    return next((s for s in reversed(SPEED_STEPS) if s < current), SPEED_STEPS[0])


def parse_fg_gmt(text: str) -> datetime | None:
    """FlightGear's /sim/time/gmt value (2026-12-06T06:30:05, sometimes
    quoted in the telnet reply) as an aware UTC datetime, or None if it
    doesn't parse."""
    cleaned = text.strip().strip('"').strip()
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc)


class ScenarioClock:
    """UTC scenario time. Stores an anchor (a UTC time plus the monotonic
    reading when it was taken) and extrapolates from it at `rate` while not
    paused. Every change of pause state or rate first re-anchors at the
    current reading, so time already elapsed is kept. Starts paused,
    matching a new scenario, which opens paused at its start time."""

    def __init__(self, start_utc: datetime, monotonic: Callable[[], float] = time.monotonic):
        self._monotonic = monotonic
        self._anchor_utc = start_utc
        self._anchor_mono = monotonic()
        self._rate = 1.0
        self._paused = True

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def rate(self) -> float:
        return self._rate

    def now_utc(self) -> datetime:
        if self._paused:
            return self._anchor_utc
        return self._anchor_utc + timedelta(seconds=(self._monotonic() - self._anchor_mono) * self._rate)

    def _rebase(self) -> None:
        self._anchor_utc = self.now_utc()
        self._anchor_mono = self._monotonic()

    def set_paused(self, paused: bool) -> None:
        self._rebase()
        self._paused = paused

    def set_rate(self, rate: float) -> None:
        self._rebase()
        self._rate = rate

    def set_utc(self, utc: datetime) -> None:
        self._anchor_utc = utc
        self._anchor_mono = self._monotonic()

    def sync_from_flightgear(self, fg_utc: datetime) -> bool:
        """Adopts FlightGear's clock if it differs from this clock by more
        than SYNC_TOLERANCE_SEC. /sim/time/gmt has one-second resolution
        and arrives 0.3-0.4 s late over telnet, so smaller differences are
        ignored; adopting them would make the display tick backwards.
        Returns whether the reading was adopted."""
        if abs((fg_utc - self.now_utc()).total_seconds()) <= SYNC_TOLERANCE_SEC:
            return False
        self.set_utc(fg_utc)
        return True


class SimElapsedClock:
    """Seconds of simulated flying for airborne-emitter paths: real
    monotonic seconds times `rate`, frozen while paused. Starts running at
    1x, which is today's behaviour (airborne emitters have always moved in
    real time)."""

    def __init__(self, monotonic: Callable[[], float] = time.monotonic):
        self._monotonic = monotonic
        self._base_sim = 0.0
        self._base_mono = monotonic()
        self._rate = 1.0
        self._paused = False

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def rate(self) -> float:
        return self._rate

    def now(self) -> float:
        if self._paused:
            return self._base_sim
        return self._base_sim + (self._monotonic() - self._base_mono) * self._rate

    def _rebase(self) -> None:
        self._base_sim = self.now()
        self._base_mono = self._monotonic()

    def set_paused(self, paused: bool) -> None:
        self._rebase()
        self._paused = paused

    def set_rate(self, rate: float) -> None:
        self._rebase()
        self._rate = rate
