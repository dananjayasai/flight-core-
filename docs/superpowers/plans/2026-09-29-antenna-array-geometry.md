# Aircraft Antenna Array Geometry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give any aircraft-type entity (the SUT, or an airborne emitter) an 8-antenna RWR-style array: pure geometry that answers "which octant covers this bearing, and does that octant's dorsal/ventral elevation limit block this elevation" - no detection physics, no GUI.

**Architecture:** One new pure-Python module, `fgcore/los/antenna_array.py`, with no Qt import and no dependency on `MainWindow` - same isolation pattern as `fgcore/los/detection.py`. It reuses existing bearing/elevation primitives (`fgcore.mapping.geo.initial_bearing_deg`, `fgcore.mapping.geo.angle_diff_deg`, `fgcore.los.engine.elevation_angle_deg`) rather than reimplementing geometry this codebase already has, tested, and trusts.

**Tech Stack:** Python 3, no new dependencies.

**Spec:** `docs/superpowers/specs/2026-09-29-antenna-array-geometry-design.md`

## Global Constraints

- No Qt/PySide6 import anywhere in `fgcore/los/antenna_array.py` - it must be importable and testable without a `QApplication`, matching `fgcore/los/detection.py` and `fgcore/mapping/emitter_identity.py`.
- 8 octants, each 45° wide, centered on 0°/45°/90°/135°/180°/225°/270°/315° relative to the aircraft's own heading (0° = nose).
- Alternating dorsal/ventral starting at the nose: octant 0 = dorsal, 1 = ventral, 2 = dorsal, 3 = ventral, 4 = dorsal, 5 = ventral, 6 = dorsal, 7 = ventral (even index = dorsal, odd = ventral).
- Elevation blind cone: dorsal antennas are visible for `elevation_deg >= -60.0` (inclusive), blind below that. Ventral antennas are visible for `elevation_deg <= 60.0` (inclusive), blind above that.
- No automated test suite exists in this project. Verification is a real, throwaway Python script per task: plain `assert` statements plus a final `print("ALL_CHECKS_PASSED")` (or per-case `print(...): OK` lines), run directly with `python <script>.py` - not pytest, no test framework, no fixtures. Match the style already used throughout `docs/superpowers/plans/2026-09-29-radar-detection-engine.md`'s own verification scripts.

---

### Task 1: Octant resolution (bearing → octant + dorsal/ventral)

**Files:**
- Create: `fgcore/los/antenna_array.py`
- Verify: a throwaway script (see Step 2) - not a permanent test file, this project has no test suite.

**Interfaces:**
- Consumes: nothing from earlier tasks (this is the first task).
- Produces (used by Task 2):
  - `NUM_OCTANTS: int` (module constant, value `8`)
  - `OCTANT_WIDTH_DEG: float` (module constant, value `45.0`)
  - `ELEVATION_BLIND_CUTOFF_DEG: float` (module constant, value `60.0`)
  - `octant_is_dorsal(octant_index: int) -> bool`
  - `resolve_octant(aircraft_heading_deg: float, target_bearing_deg: float) -> int`

- [ ] **Step 1: Create the module with constants and the two pure functions**

Create `fgcore/los/antenna_array.py`:

```python
"""Aircraft antenna array geometry - see
docs/superpowers/specs/2026-09-29-antenna-array-geometry-design.md.

Gives any aircraft-type entity (the SUT, or an airborne emitter) an
8-antenna RWR-style array: pure geometry answering "which octant covers
this bearing, and does that octant's dorsal/ventral elevation limit
block this elevation." No detection physics, no GUI - deliberately no
Qt/PySide6 import, same isolation as fgcore/los/detection.py, so this
is testable without a QApplication.

Ring layout (8 octants, each 45 deg wide, centered on the aircraft's own
heading): octant 0 = nose (0 deg), then every 45 deg around the full
circle - 1=045, 2=090, 3=135, 4=180 (tail), 5=225, 6=270, 7=315.
Dorsal (top-mounted, blind below) and ventral (belly-mounted, blind
above) alternate starting at the nose: even octant index = dorsal, odd =
ventral. This specific alternating pattern was confirmed with the user
during brainstorming (see the design spec's own "Antenna geometry"
section) - it produces a deliberately asymmetric blind-zone pattern,
not a symmetric one.
"""

from dataclasses import dataclass

from fgcore.los.engine import elevation_angle_deg
from fgcore.mapping.geo import angle_diff_deg, haversine_distance_km, initial_bearing_deg

NUM_OCTANTS = 8
OCTANT_WIDTH_DEG = 360.0 / NUM_OCTANTS  # 45.0
# First-pass default, not a measured/textbook value - see the design
# spec's "Known limitations" section. A dorsal antenna sees down to
# (and including) this many degrees below local horizontal; a ventral
# antenna sees up to (and including) this many degrees above it.
ELEVATION_BLIND_CUTOFF_DEG = 60.0


@dataclass(frozen=True)
class AntennaCoverageResult:
    """The result of asking one aircraft's antenna array whether it has
    geometric line of sight to some bearing/elevation. This is pure
    geometry - it says nothing about whether a signal would actually be
    strong enough to detect there (a separate, later sub-project's job).

    octant_index: 0-7, 0 = nose - see this module's own top docstring
    for the ring order.
    is_dorsal: True = top-mounted (blind below), False = ventral (blind
    above).
    has_line_of_sight: False when the target's elevation falls in this
    octant's blind cone.
    """

    octant_index: int
    is_dorsal: bool
    has_line_of_sight: bool


def octant_is_dorsal(octant_index: int) -> bool:
    """Even-indexed octants (0, 2, 4, 6 - nose/090/180/270) are dorsal;
    odd-indexed (1, 3, 5, 7 - 045/135/225/315) are ventral. See this
    module's own top docstring for why this specific alternating
    pattern (confirmed with the user during brainstorming, not an
    arbitrary implementation choice)."""
    return octant_index % 2 == 0


def resolve_octant(aircraft_heading_deg: float, target_bearing_deg: float) -> int:
    """Which of the 8 octants target_bearing_deg falls into, relative to
    the aircraft's own heading. 0 = nose-centered octant.

    angle_diff_deg returns a signed value in (-180, 180]; folding that
    into [0, 360) before dividing by OCTANT_WIDTH_DEG and rounding to
    the nearest octant center correctly bins a relative bearing of, say,
    22.4 deg into octant 0 and 22.6 deg into octant 1, since each octant
    spans +/-22.5 deg around its center.
    """
    relative_bearing_deg = angle_diff_deg(aircraft_heading_deg, target_bearing_deg) % 360.0
    return round(relative_bearing_deg / OCTANT_WIDTH_DEG) % NUM_OCTANTS
```

- [ ] **Step 2: Write and run the verification script**

Create `verify_task1_octant_resolution.py` (repo root, or wherever you're running from - this is throwaway, not committed as a permanent test):

```python
import sys
sys.path.insert(0, ".")

from fgcore.los.antenna_array import NUM_OCTANTS, OCTANT_WIDTH_DEG, octant_is_dorsal, resolve_octant

assert NUM_OCTANTS == 8
assert OCTANT_WIDTH_DEG == 45.0
print("Case 1: constants match the spec (8 octants, 45 deg wide): OK")

assert [octant_is_dorsal(i) for i in range(8)] == [True, False, True, False, True, False, True, False]
print("Case 2: dorsal/ventral alternates starting dorsal at octant 0: OK")

# Nose-centered bearing (heading 0, target bearing 0) resolves to octant 0
assert resolve_octant(0.0, 0.0) == 0
print("Case 3: dead-ahead bearing resolves to octant 0 (nose): OK")

# Every other octant, heading 0
expected_octants = {0.0: 0, 45.0: 1, 90.0: 2, 135.0: 3, 180.0: 4, 225.0: 5, 270.0: 6, 315.0: 7}
for bearing, expected in expected_octants.items():
    actual = resolve_octant(0.0, bearing)
    assert actual == expected, f"bearing {bearing}: expected octant {expected}, got {actual}"
print("Case 4: every octant center (0/45/.../315 deg) resolves to its own index: OK")

# Rounding boundary: 22.4 -> octant 0, 22.6 -> octant 1
assert resolve_octant(0.0, 22.4) == 0
assert resolve_octant(0.0, 22.6) == 1
print("Case 5: the 22.4/22.6 deg rounding boundary falls on the correct side: OK")

# Relative to a non-zero heading (heading 90, bearing 90 -> dead ahead -> octant 0)
assert resolve_octant(90.0, 90.0) == 0
# heading 90, bearing 135 -> 45 deg right of nose -> octant 1
assert resolve_octant(90.0, 135.0) == 1
print("Case 6: resolution is relative to aircraft heading, not absolute bearing: OK")

# Wraparound: heading 350, bearing 10 -> +20 deg relative (through north) -> still octant 0
assert resolve_octant(350.0, 10.0) == 0
print("Case 7: wraparound across 0/360 deg resolves correctly (uses angle_diff_deg's shortest path): OK")

print("ALL_CHECKS_PASSED")
```

Run: `python verify_task1_octant_resolution.py`
Expected output: every `Case N: ... : OK` line, then `ALL_CHECKS_PASSED`, no assertion errors.

- [ ] **Step 3: Commit**

```bash
git add fgcore/los/antenna_array.py
git commit -m "feat: antenna array octant resolution (bearing -> octant, dorsal/ventral)"
```

---

### Task 2: Elevation blind-cone check and the full `antenna_coverage` function

**Files:**
- Modify: `fgcore/los/antenna_array.py` (add to the module Task 1 created)

**Interfaces:**
- Consumes: `NUM_OCTANTS`, `OCTANT_WIDTH_DEG`, `ELEVATION_BLIND_CUTOFF_DEG`, `AntennaCoverageResult`, `octant_is_dorsal`, `resolve_octant` (all from Task 1, same file).
- Produces: `antenna_coverage(aircraft_lat, aircraft_lon, aircraft_height_m, aircraft_heading_deg, target_lat, target_lon, target_height_m) -> AntennaCoverageResult` - the spec's public entry point; no later task in this plan consumes it further (wiring it into `MainWindow` is a separate, later sub-project per the spec's own "Data flow" section).

- [ ] **Step 1: Add the elevation-visibility helper and `antenna_coverage`**

Append to `fgcore/los/antenna_array.py`:

```python
def _has_line_of_sight(is_dorsal: bool, elevation_deg: float) -> bool:
    """Whether this octant's dorsal/ventral elevation limit currently
    blocks elevation_deg. Both boundaries are inclusive (>=/<=, not a
    strict >/<), matching fgcore/los/engine.py's own existing convention
    for its equivalent boundary (visible = actual_elevation >=
    required_elevation)."""
    if is_dorsal:
        return elevation_deg >= -ELEVATION_BLIND_CUTOFF_DEG
    return elevation_deg <= ELEVATION_BLIND_CUTOFF_DEG


def antenna_coverage(
    aircraft_lat: float,
    aircraft_lon: float,
    aircraft_height_m: float,
    aircraft_heading_deg: float,
    target_lat: float,
    target_lon: float,
    target_height_m: float,
) -> AntennaCoverageResult:
    """Resolves which octant covers the bearing to (target_lat,
    target_lon) from the aircraft's position and heading, and whether
    that octant's dorsal/ventral elevation limit currently blocks the
    target's actual elevation angle.

    Bearing and elevation are computed fresh here from lat/lon/height,
    never from an existing AccessReading - see the design spec's
    "Bearing/elevation convention" section for why: AccessReading's own
    azimuth_deg points in different directions depending on which of
    fgcore.los.engine's two check functions produced it, an
    inconsistency the radar detection engine's aspect-angle calculation
    already had to work around once (see
    docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md).
    """
    target_bearing_deg = initial_bearing_deg(aircraft_lat, aircraft_lon, target_lat, target_lon)
    range_km = haversine_distance_km(aircraft_lat, aircraft_lon, target_lat, target_lon)
    elevation_deg = elevation_angle_deg(aircraft_height_m, target_height_m, range_km * 1000.0)

    octant_index = resolve_octant(aircraft_heading_deg, target_bearing_deg)
    is_dorsal = octant_is_dorsal(octant_index)
    return AntennaCoverageResult(
        octant_index=octant_index,
        is_dorsal=is_dorsal,
        has_line_of_sight=_has_line_of_sight(is_dorsal, elevation_deg),
    )
```

- [ ] **Step 2: Write and run the verification script**

Create `verify_task2_antenna_coverage.py`:

```python
import sys
sys.path.insert(0, ".")

from fgcore.los.antenna_array import ELEVATION_BLIND_CUTOFF_DEG, antenna_coverage
from fgcore.los.antenna_array import _has_line_of_sight  # internal helper, exact-boundary tests

assert ELEVATION_BLIND_CUTOFF_DEG == 60.0
print("Case 1: elevation cutoff constant matches the spec (60 deg): OK")

# Exact-boundary tests against the internal helper directly, since
# reverse-engineering lat/lon/height that produce an EXACT elevation
# angle (given elevation_angle_deg's own curvature correction) is
# unnecessarily fragile - these test the boundary rule itself precisely.
assert _has_line_of_sight(is_dorsal=True, elevation_deg=-60.0) is True
assert _has_line_of_sight(is_dorsal=True, elevation_deg=-60.1) is False
assert _has_line_of_sight(is_dorsal=False, elevation_deg=60.0) is True
assert _has_line_of_sight(is_dorsal=False, elevation_deg=60.1) is False
print("Case 2: the 60/60.1 deg elevation boundary is inclusive exactly as specified: OK")

assert _has_line_of_sight(is_dorsal=True, elevation_deg=90.0) is True
assert _has_line_of_sight(is_dorsal=True, elevation_deg=0.0) is True
assert _has_line_of_sight(is_dorsal=False, elevation_deg=-90.0) is True
assert _has_line_of_sight(is_dorsal=False, elevation_deg=0.0) is True
print("Case 3: dorsal sees everything from level up to straight up, ventral level down to straight down: OK")

# End-to-end: aircraft at the equator/prime-meridian origin, heading due
# north (0 deg), level flight. A target dead ahead, same altitude, is
# nose-centered (octant 0, dorsal) and level (elevation ~0 deg) - well
# within the cutoff regardless of curvature correction at this range.
result = antenna_coverage(
    aircraft_lat=0.0, aircraft_lon=0.0, aircraft_height_m=1000.0, aircraft_heading_deg=0.0,
    target_lat=0.5, target_lon=0.0, target_height_m=1000.0,
)
assert result.octant_index == 0
assert result.is_dorsal is True
assert result.has_line_of_sight is True
print("Case 4: dead-ahead, level target is in octant 0 (dorsal) and visible: OK")

# Same aircraft/heading, but the target is almost directly above it (a
# small horizontal offset so bearing/octant are still well-defined) and
# far higher in altitude - elevation is steeply positive (near +90 deg),
# well within the dorsal cutoff (dorsal sees all the way up) - this is
# the spec's own "directly above, dead ahead" case exercised through the
# real antenna_coverage() pipeline, not just the internal boundary rule.
result = antenna_coverage(
    aircraft_lat=0.0, aircraft_lon=0.0, aircraft_height_m=0.0, aircraft_heading_deg=0.0,
    target_lat=0.005, target_lon=0.0, target_height_m=10000.0,
)
assert result.octant_index == 0
assert result.is_dorsal is True
assert result.has_line_of_sight is True
print("Case 4b: steeply-above target in a dorsal (nose) octant is visible: OK")

# Same aircraft/heading, but the target is almost directly below it (a
# small horizontal offset so bearing/octant are still well-defined) and
# far lower in altitude - elevation is steeply negative (near -90 deg),
# well past the dorsal cutoff, and octant 0 is dorsal -> blind.
result = antenna_coverage(
    aircraft_lat=0.0, aircraft_lon=0.0, aircraft_height_m=10000.0, aircraft_heading_deg=0.0,
    target_lat=0.005, target_lon=0.0, target_height_m=0.0,
)
assert result.octant_index == 0
assert result.is_dorsal is True
assert result.has_line_of_sight is False
print("Case 5: steeply-below target in a dorsal (nose) octant is blind: OK")

# Same steeply-below geometry, but rotate the aircraft's heading so this
# same target now sits at relative bearing 45 deg (octant 1, ventral) -
# octant 1 SEES below -> visible (mirror image of Case 5).
result = antenna_coverage(
    aircraft_lat=0.0, aircraft_lon=0.0, aircraft_height_m=10000.0, aircraft_heading_deg=315.0,
    target_lat=0.005, target_lon=0.0, target_height_m=0.0,
)
assert result.octant_index == 1
assert result.is_dorsal is False
assert result.has_line_of_sight is True
print("Case 6: the same steeply-below geometry in a ventral octant is visible: OK")

print("ALL_CHECKS_PASSED")
```

Run: `python verify_task2_antenna_coverage.py`
Expected output: every `Case N: ... : OK` line, then `ALL_CHECKS_PASSED`, no assertion errors.

Note on Case 6's heading value: the target's true bearing from the aircraft in this coordinate pair is very close to 0 deg (it's almost due north with only a tiny longitude-independent offset). A heading of 315 deg gives a relative bearing of `angle_diff_deg(315, ~0)` = +45 deg, which should resolve to octant 1. If printing `result.octant_index` while developing this test shows something other than 1, print the actual computed bearing and adjust `aircraft_heading_deg` until the relative bearing lands on 45 deg - the point of the case is "same elevation geometry as Case 5, different (ventral) octant," not this specific heading number.

- [ ] **Step 3: Commit**

```bash
git add fgcore/los/antenna_array.py
git commit -m "feat: antenna array elevation blind-cone check and antenna_coverage()"
```

---

## Final Notes for Whoever Executes This Plan

This plan deliberately stops here. Per the design spec's own "Data flow" section, wiring `antenna_coverage()` into `MainWindow`'s existing 1Hz `_update_los_readings` loop (for the SUT via `self._last_aircraft_heading_deg` and for airborne emitters via `self._airborne_headings[marker_id]`), any detection-probability physics for what a live antenna would actually pick up, and any GUI (table column, RWR scope widget) are **explicitly out of scope** - separate, later sub-projects (B2 and B3) that this geometry is the foundation for, not something to add here even if it looks like a small next step once Task 2 is done.
