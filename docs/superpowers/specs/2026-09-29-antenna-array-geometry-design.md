# Aircraft Antenna Array Geometry — Design Spec

## Goal

FlightCore's existing detection model (the radar detection engine,
`docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md`)
treats the SUT and every emitter as a single point: "can this emitter's
radar see/detect the SUT" has one answer per emitter, with no concept of
*which direction* the geometry comes from relative to the aircraft
itself.

Real aircraft carry a Radar Warning Receiver (RWR) as an array of
several antennas mounted around the airframe, each covering a limited
arc — an aircraft doesn't have one omnidirectional receiver, it has
several directional ones, and the airframe itself blocks each antenna's
view outside its own arc. This spec gives the SUT and every airborne
emitter an 8-antenna array and the pure geometry needed to answer "which
antenna (if any) currently has line of sight to bearing/elevation X" —
nothing about detection probability, transmit power, or receiver
sensitivity. That's deliberate: this is sub-project **B1** of a
three-part decomposition agreed with the user during brainstorming:

- **B1 (this spec)**: the antenna array geometry itself — octants,
  dorsal/ventral mounting, elevation blind cones. Pure geometry, reusing
  existing bearing/elevation math, no new physics.
- **B2 (separate, later spec)**: the actual one-way RWR detection
  physics (a receiver picking up a transmitted signal directly is a
  fundamentally different, `1/R²` link-budget problem from the existing
  `1/R⁴` monostatic radar-equation detection engine — it needs its own
  formula, not a reuse of `fgcore/los/detection.py`), plus giving the
  SUT its own transmit radar preset so airborne emitters' arrays can
  reciprocally detect it.
- **B3 (separate, later spec)**: a dedicated circular RWR-scope UI
  widget that visualizes which octant currently has a detection.

Building B2/B3 directly on top of a single-point model would mean
redoing them once this geometry landed anyway — this is the foundation,
built first per the user's own explicit choice.

## Non-goals (explicitly out of scope for this spec)

- Any detection probability, SNR, or receiver-sensitivity math. This
  spec answers "can antenna N physically see this direction," never
  "would it actually detect a signal there."
- The SUT transmitting anything. The SUT gains no new radar-preset
  field here — that's B2's job.
- Any UI. No new column, no new widget. This spec is a pure-Python
  geometry module with no Qt/GUI code, following the same pattern as
  `fgcore/los/detection.py` and `fgcore/mapping/emitter_identity.py`
  (deliberately no Qt import, trivially unit-testable without a
  QApplication).
- Static/marine/ship emitters. They aren't aircraft and don't get an
  antenna array — they keep today's single-point LOS entirely
  unchanged.

## Antenna geometry

**8 antennas, each covering a fixed 45° azimuth octant relative to the
aircraft's own heading** — octant 0 centered on the nose (0°), then
every 45° around the full circle (45°, 90°, 135°, 180° = tail, 225°,
270°, 315°). Each octant spans ±22.5° around its center, so the 8
octants tile the full 360° with no gaps or overlaps.

**Alternating dorsal (top-mounted) / ventral (belly-mounted)
assignment**, starting at the nose: octant 0 (nose) = dorsal, octant 1
(045°) = ventral, octant 2 (090°) = dorsal, octant 3 (135°) = ventral,
octant 4 (180°, tail) = dorsal, octant 5 (225°) = ventral, octant 6
(270°) = dorsal, octant 7 (315°) = ventral. Four dorsal, four ventral,
alternating all the way around — this is a deliberately asymmetric
blind-zone pattern (confirmed with the user): a threat at a given
azimuth might be visible from above but not below, or vice versa,
depending on which specific octant that azimuth happens to fall in, the
same way real antenna placement quirks produce asymmetric real-world
blind zones.

**Elevation blind cone**: a dorsal antenna sees anything from straight
up down to **60° below** local horizontal, inclusive, and is blind
beyond that (`elevation_deg >= -60.0`); a ventral antenna sees from
straight down up to **60° above** local horizontal, inclusive
(`elevation_deg <= 60.0`) — the boundary itself counts as visible in
both cases, matching `fgcore/los/engine.py`'s own existing convention
for its equivalent boundary (`visible = actual_elevation >=
required_elevation`, not a strict `>`). 60° is a first-pass default, not
a measured or textbook value — flagged in Known Limitations below as
something to sanity-check once this is visually confirmed live, not a
constant to treat as authoritative.

## Data model

New module: `fgcore/los/antenna_array.py` (pure Python, no Qt import,
same pattern as `fgcore/los/detection.py`).

```python
from dataclasses import dataclass

NUM_OCTANTS = 8
OCTANT_WIDTH_DEG = 360.0 / NUM_OCTANTS  # 45.0
ELEVATION_BLIND_CUTOFF_DEG = 60.0

@dataclass(frozen=True)
class AntennaCoverageResult:
    """The result of asking one aircraft's antenna array whether it has
    geometric line of sight to some bearing/elevation. This is pure
    geometry - it says nothing about whether a signal would actually be
    strong enough to detect there (that's B2's job)."""

    octant_index: int       # 0-7, 0 = nose, see module docstring for the ring order
    is_dorsal: bool         # True = top-mounted (blind below), False = ventral (blind above)
    has_line_of_sight: bool # False when the elevation falls in this octant's blind cone


def octant_is_dorsal(octant_index: int) -> bool:
    """Even-indexed octants (0, 2, 4, 6 - nose/090/180/270) are dorsal;
    odd-indexed (1, 3, 5, 7 - 045/135/225/315) are ventral. See this
    module's own top docstring for why this specific alternating
    pattern (confirmed with the user during brainstorming, not an
    arbitrary implementation choice)."""
    return octant_index % 2 == 0


def resolve_octant(aircraft_heading_deg: float, target_bearing_deg: float) -> int:
    """Which of the 8 octants target_bearing_deg falls into, relative to
    the aircraft's own heading. 0 = nose-centered octant."""
    ...


def antenna_coverage(
    aircraft_lat: float,
    aircraft_lon: float,
    aircraft_height_m: float,
    aircraft_heading_deg: float,
    target_lat: float,
    target_lon: float,
    target_height_m: float,
) -> AntennaCoverageResult:
    """Resolves which octant covers the bearing to (target_lat, target_lon)
    from the aircraft's position and heading, and whether that octant's
    dorsal/ventral elevation limit currently blocks the target's actual
    elevation angle. Bearing and elevation are computed fresh here from
    lat/lon/height - see "Bearing/elevation convention" below for why
    this deliberately never reuses an AccessReading's own azimuth_deg."""
    ...
```

## Bearing/elevation convention (a known past bug class to avoid)

`fgcore/los/engine.py`'s `AccessReading.azimuth_deg` points in different
directions depending on whether `check_access_straight_line` (SUT→target)
or `check_access_from_mask` (target→SUT) produced the reading — this
exact inconsistency already had to be worked around once, in the radar
detection engine's aspect-angle calculation (see that spec's Data Flow
section). `antenna_coverage()` avoids the whole class of bug by never
touching an `AccessReading` at all: it computes bearing and elevation
itself, directly from raw lat/lon/height, using the same primitives the
radar detection engine already trusts:

- Bearing: `fgcore.mapping.geo.initial_bearing_deg(aircraft_lat,
  aircraft_lon, target_lat, target_lon)` — always "from the aircraft to
  the target," unambiguous regardless of caller.
- Relative bearing (for octant resolution):
  `fgcore.mapping.geo.angle_diff_deg(aircraft_heading_deg,
  bearing_deg) % 360.0` — `angle_diff_deg` returns a signed value in
  `(-180, 180]`; `% 360` folds it into `[0, 360)` before dividing by
  `OCTANT_WIDTH_DEG`.
- Octant index: `round(relative_bearing_deg / OCTANT_WIDTH_DEG) % NUM_OCTANTS`
  — rounding to the nearest octant center correctly bins a relative
  bearing of, say, 22.4° into octant 0 and 22.6° into octant 1, since
  each octant spans ±22.5° around its center.
- Elevation: `fgcore.los.engine.elevation_angle_deg(aircraft_height_m,
  target_height_m, range_m)` — the exact same function the terrain-LOS
  engine already uses, reused as-is rather than reimplemented; `range_m`
  from `fgcore.mapping.geo.haversine_distance_km(...) * 1000.0`.

## Data flow

This spec produces one pure function
(`fgcore.los.antenna_array.antenna_coverage`) and no integration into
`MainWindow` — wiring it into the existing 1Hz `_update_los_readings`
loop (for both the SUT and every airborne emitter, using whichever
heading value each already tracks —
`self._last_aircraft_heading_deg` for the SUT,
`self._airborne_headings[marker_id]` for airborne emitters, per
`fgcore/gui/main_window.py`'s existing state) is explicitly B2's job,
once there's an actual detection result to gate. Building the wiring
now, with nothing meaningful for it to feed yet, would just be dead code
sitting unused until B2 lands.

## Testing approach

No automated test suite in this project (confirmed pattern throughout
Stage 1c/1d/2 and the radar detection engine) — verification is a real,
throwaway Python script (`assert` + a pass marker printed at the end),
run directly against the actual module. For this spec, that means
concrete geometric cases:

- A target dead ahead (relative bearing 0°) resolves to octant 0
  (dorsal).
- A target at relative bearing 45°/135°/225°/315° resolves to the
  matching odd (ventral) octant.
- A target at relative bearing 22.4°/22.6° resolves to octant 0/1
  respectively (confirms the rounding-based bin boundary).
- A target directly above the aircraft, dead ahead (elevation ~90°,
  bearing 0° → dorsal octant 0) has `has_line_of_sight=True` (dorsal
  antennas see up).
- A target directly below the aircraft, dead ahead (elevation ~-90°,
  same octant 0/dorsal) has `has_line_of_sight=False` (beyond the 60°
  cutoff, and this exact octant is dorsal/blind-below).
- The mirror image of the previous two cases at relative bearing 45°
  (ventral octant 1) - blind above, sees below.
- A target at exactly ±60° elevation (the cutoff itself) resolves to
  visible, and just past it (±60.1°) resolves to blind, for both a
  dorsal and a ventral octant - confirms the inclusive-boundary
  convention above is actually implemented as specified, not off by the
  edge case.

## Known limitations (flagged now, not discovered live and patched later)

- **The 60° elevation cutoff is a placeholder, not a measured value.**
  Real RWR antenna blind zones vary by aircraft and antenna design; this
  number exists so the geometry has *some* concrete behavior to test
  against, not because it's authoritative. Expect to tune it once this
  is visually confirmed live.
- **No earth curvature or antenna near-field effects** — `elevation_angle_deg`
  is the same flat-triangle approximation the rest of this codebase's
  LOS engine already uses (per that module's own docstring), consistent
  with everything else here, not a new simplification introduced by
  this spec.
- **The alternating dorsal/ventral pattern is a modeling choice, not a
  specific real aircraft's documented antenna layout.** It produces
  believable asymmetric blind zones for testing purposes; it isn't a
  claim about any particular airframe's actual RWR installation.
- **This spec alone does nothing visible in the app.** It has no GUI
  and isn't wired into any existing update loop — B2 is what turns this
  geometry into an actual, visible detection result.
