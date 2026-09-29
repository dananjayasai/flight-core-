# One-Way RWR Link Physics (B2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn B1's antenna-array geometry into an actual binary RWR detection result in both directions (SUT detects emitter, emitter detects SUT), fix a real pre-existing radio-horizon gap in the shared LOS engine along the way, and surface the result as two new columns in the Emitters tab.

**Architecture:** A new pure-Python `fgcore/los/rwr.py` module combines three already-existing primitives — `fgcore.los.engine.check_access_straight_line` (terrain LOS, now horizon-corrected), `fgcore.los.antenna_array.antenna_coverage` (B1's octant/blind-cone geometry), and a straight range comparison against a new `intercept_range_km` preset field — into one binary AND. `MainWindow._update_los_readings` calls it twice per airborne emitter (once per direction) and feeds the results into two new `EmittersPanel` table columns, alongside the existing, unchanged "Detection %" column.

**Tech Stack:** Python 3, PySide6 (Qt) for the UI columns only — `rwr.py` itself has no Qt import.

**Spec:** `docs/superpowers/specs/2026-09-30-rwr-link-physics-design.md`

## Global Constraints

- `fgcore/los/rwr.py` has no Qt import (matches `fgcore/los/antenna_array.py` and `fgcore/los/detection.py`'s existing pattern).
- Reuse existing primitives, never reimplement: `fgcore.mapping.geo.haversine_distance_km` for range, `fgcore.los.antenna_array.antenna_coverage` for octant/blind-cone geometry, `fgcore.los.engine.check_access_straight_line` for terrain LOS + radio horizon.
- The `engine.py` fix touches only `check_access_straight_line`. `AzElMask` is not modified at all — its existing no-terrain fallback (comparing curvature-corrected elevation against a flat 0°) is already correct (see the spec's "The engine.py fix" section).
- No new preset structure, no new "radar type" picker anywhere — both new RWR directions read the same `RADAR_PRESETS` dict the existing Add Emitter dialog already populates.
- `_CROSS_READING_COLUMNS` (the emitter-vs-emitter cross-reference table) is unchanged — RWR detection is SUT-vs-emitter only, per the spec's non-goals.
- No automated test suite exists in this project. Verification is a real, throwaway Python script per task (`assert` + a final `print("ALL_CHECKS_PASSED")`), run directly with `python <script>.py`, saved to the scratchpad directory, matching every prior plan's pattern (see `docs/superpowers/plans/2026-09-29-radar-detection-engine.md` and `docs/superpowers/plans/2026-09-29-antenna-array-geometry.md`).
- Qt-touching verification scripts set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before importing `PySide6`, matching `docs/superpowers/plans/2026-09-29-radar-detection-engine.md`'s Task 8.

---

### Task 1: Fix the radio-horizon gap in `check_access_straight_line`

**Files:**
- Modify: `fgcore/los/engine.py` (`check_access_straight_line`, currently lines 130–169)

**Interfaces:**
- Consumes: nothing new — this is a self-contained fix to an existing function's own body.
- Produces: `check_access_straight_line`'s existing signature and `AccessReading` return type are unchanged. Later tasks (2, 3, 4) all rely on this function correctly enforcing a radio horizon outside real terrain coverage — this is what makes B2's gating formula radio-horizon-correct "for free," per the spec.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_engine_horizon_fix.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.los.elevation_grid import DEFAULT_ELEVATION_GRID_PATH, ElevationGrid
from fgcore.los.engine import check_access_straight_line
from fgcore.mapping.geo import destination_point_deg

grid = ElevationGrid(DEFAULT_ELEVATION_GRID_PATH)

# Both endpoints are open ocean, nowhere near the Delhi patch - has_coverage()
# is False for both today, and for every sample point along the path.
lat1, lon1 = 0.0, 0.0
height_m = 100.0  # both ends at the same height above assumed sea level

# Radio horizon for two 100m-high points (4/3-effective-earth-radius model,
# same constant curvature_drop_m already uses):
#   d = sqrt(2 * (6371000 * 4/3) * 100) ~= 41.22 km per side -> ~82.4 km total
# Case 1 (40 km, well inside the horizon) must stay visible; today, with no
# coverage at lat1/lon1, this already returns visible=True (the bug's
# "no limit at all" symptom looks identical to the correct answer at short
# range, which is exactly why Case 2 - not Case 1 - is what actually proves
# the fix).
lat2_near, lon2_near = destination_point_deg(lat1, lon1, 90.0, 40.0)
reading_near = check_access_straight_line(lat1, lon1, height_m, lat2_near, lon2_near, height_m, grid)
assert reading_near.visible, "expected visible=True at 40km (well inside the radio horizon)"
print("Case 1: 40km apart (inside horizon), both outside terrain coverage -> visible=True: OK")

# Case 2 (120 km, well beyond the ~82.4km horizon) is the real regression:
# BEFORE the fix, check_access_straight_line's `not elevation_grid.has_coverage(lat1, lon1)`
# early-return fires unconditionally and this also comes back visible=True,
# with no curvature/range limit enforced at all. AFTER the fix, it must
# correctly report visible=False.
lat2_far, lon2_far = destination_point_deg(lat1, lon1, 90.0, 120.0)
reading_far = check_access_straight_line(lat1, lon1, height_m, lat2_far, lon2_far, height_m, grid)
assert not reading_far.visible, "expected visible=False at 120km (beyond the radio horizon) - this is the bug this task fixes"
assert reading_far.blocking_point is not None, "expected a blocking_point once beyond the horizon"
print("Case 2: 120km apart (beyond horizon), both outside terrain coverage -> visible=False with a blocking_point: OK")

# Case 3 (regression check): a pair where lat1/lon1 IS inside real Delhi
# terrain coverage but lat2/lon2 is far outside it (mixed coverage along the
# ray) must not crash, and a very high, short straight line comfortably
# above both the real Delhi terrain and assumed sea level elsewhere must
# still report visible=True - proving the per-sample "assume sea level
# where uncovered" branch runs without breaking the real-terrain branch it
# sits next to.
lat_delhi, lon_delhi = 28.6, 77.1
assert grid.has_coverage(lat_delhi, lon_delhi), "test fixture assumption: 28.6,77.1 must be inside the Delhi patch"
lat2_mixed, lon2_mixed = destination_point_deg(lat_delhi, lon_delhi, 90.0, 30.0)
assert not grid.has_coverage(lat2_mixed, lon2_mixed), "test fixture assumption: 30km east of 28.6,77.1 must be outside the Delhi patch"
reading_mixed = check_access_straight_line(lat_delhi, lon_delhi, 20000.0, lat2_mixed, lon2_mixed, 20000.0, grid)
assert reading_mixed.visible, "expected visible=True for a 20km-high line over mixed real/assumed terrain, well clear of any obstruction"
print("Case 3: mixed real-Delhi-terrain + assumed-sea-level coverage along one ray, flown high -> visible=True, no crash: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_engine_horizon_fix.py`
Expected: `AssertionError: expected visible=False at 120km (beyond the radio horizon) - this is the bug this task fixes` (Case 2 is the one that actually distinguishes today's buggy behavior from the fix — Case 1 and Case 3 may already pass before the fix, since a false "always visible" looks identical to a correct "visible" at short range).

- [ ] **Step 3: Write the implementation**

In `fgcore/los/engine.py`, replace the current `check_access_straight_line` function body with:

```python
def check_access_straight_line(
    lat1: float,
    lon1: float,
    height1_m: float,
    lat2: float,
    lon2: float,
    height2_m: float,
    elevation_grid: ElevationGrid,
) -> AccessReading:
    """Straight-line terrain-profile check for a pair where NEITHER side
    is a fixed facility a mask could be precomputed for (airborne-to-
    airborne, or the SUT vs. an airborne emitter) - samples terrain along
    the direct path and checks whether any sample rises above the
    curvature-corrected line connecting the two endpoints. Any sample with
    no real terrain data (true almost everywhere outside the one small
    Delhi validation patch today) is treated as sea-level (0m) rather than
    skipped, so the curvature-corrected comparison below naturally produces
    a real radio horizon everywhere, not just inside real terrain
    coverage - fixing a real, previously-shipped gap where a target outside
    the Delhi patch had no distance limit enforced at all. AzElMask's own
    no-terrain fallback already gets this right today (comparing
    curvature-corrected elevation against a flat 0 degree threshold), so
    it is not touched here."""
    range_km = haversine_distance_km(lat1, lon1, lat2, lon2)
    azimuth = initial_bearing_deg(lat1, lon1, lat2, lon2)
    range_m = range_km * 1000.0
    elevation = elevation_angle_deg(height1_m, height2_m, range_m)
    if range_m <= 0:
        return AccessReading(visible=True, elevation_deg=elevation, azimuth_deg=azimuth, slant_range_km=range_km)

    # Standard "flattened profile" technique: subtracting curvature_drop_m
    # (evaluated at each point's own distance from point 1) from every
    # real height turns the 3D great-circle problem into a plain 2D
    # straight-line-vs-profile comparison.
    flattened_height2 = height2_m - curvature_drop_m(range_m)
    steps = max(2, int(range_km / RANGE_STEP_KM))
    for i in range(1, steps):
        t = i / steps
        sample_lat = lat1 + (lat2 - lat1) * t
        sample_lon = lon1 + (lon2 - lon1) * t
        d_m = range_m * t
        if elevation_grid.has_coverage(sample_lat, sample_lon):
            terrain_height_m = elevation_grid.height_m(sample_lat, sample_lon)
        else:
            terrain_height_m = 0.0
        flattened_terrain_m = terrain_height_m - curvature_drop_m(d_m)
        line_height_m = height1_m + (flattened_height2 - height1_m) * t
        if flattened_terrain_m > line_height_m:
            return AccessReading(
                visible=False, elevation_deg=elevation, azimuth_deg=azimuth,
                slant_range_km=range_km, blocking_point=(sample_lat, sample_lon),
            )
    return AccessReading(visible=True, elevation_deg=elevation, azimuth_deg=azimuth, slant_range_km=range_km)
```

The only real changes from the current code: the early-return condition drops `or not elevation_grid.has_coverage(lat1, lon1)` (keeping only `range_m <= 0`), and the per-sample loop replaces `if not elevation_grid.has_coverage(sample_lat, sample_lon): continue` with an `if/else` that sets `terrain_height_m = 0.0` for an uncovered sample instead of skipping it, then falls into the same `flattened_terrain_m`/`line_height_m` comparison that already existed for covered samples.

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_engine_horizon_fix.py`
Expected: prints Cases 1–3 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/engine.py
git commit -m "fix: check_access_straight_line enforces radio horizon outside real terrain coverage"
```

---

### Task 2: `intercept_range_km` preset field + `sut_radar_preset_id` setting

**Files:**
- Modify: `fgcore/los/radar_presets.py` (`RadarPreset`, `RADAR_PRESETS`)
- Modify: `fgcore/settings_store.py` (new key constant, default, and accessor pair)

**Interfaces:**
- Produces: `RadarPreset.intercept_range_km: float` (readable by any `RadarPreset` instance from `RADAR_PRESETS`); `AppSettingsStore.get_sut_radar_preset_id() -> str` / `.set_sut_radar_preset_id(preset_id: str) -> None`; module constant `DEFAULT_SUT_RADAR_PRESET_ID`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_intercept_range_and_sut_preset.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
import tempfile
from pathlib import Path

from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.settings_store import AppSettingsStore, DEFAULT_SUT_RADAR_PRESET_ID

# Case 1: every existing preset has a real intercept_range_km, strictly
# larger than its own reference_range_km (a passive receiver hears a
# transmission from farther away than that same radar could detect a
# target by reflection).
for name, preset in RADAR_PRESETS.items():
    assert hasattr(preset, "intercept_range_km"), f"{name} is missing intercept_range_km"
    assert preset.intercept_range_km > preset.reference_range_km, (
        f"{name}: intercept_range_km ({preset.intercept_range_km}) should exceed "
        f"reference_range_km ({preset.reference_range_km})"
    )
print("Case 1: every RADAR_PRESETS entry has intercept_range_km > reference_range_km: OK")

# Case 2: exact values from the spec.
expected = {
    "Long-range search radar": 650.0,
    "Fire-control radar": 280.0,
    "Short-range acquisition radar": 100.0,
}
for name, expected_km in expected.items():
    actual_km = RADAR_PRESETS[name].intercept_range_km
    assert actual_km == expected_km, f"{name}: expected intercept_range_km={expected_km}, got {actual_km}"
print("Case 2: intercept_range_km values match the spec exactly: OK")

# Case 3: SUT radar preset setting - default, then round-trip, using a
# throwaway temp database (same pattern as this project's other
# AppSettingsStore tests - never touch the real app database).
with tempfile.TemporaryDirectory() as tmpdir:
    db_path = Path(tmpdir) / "test_settings.db"
    store = AppSettingsStore(db_path)
    assert store.get_sut_radar_preset_id() == DEFAULT_SUT_RADAR_PRESET_ID, (
        f"expected default {DEFAULT_SUT_RADAR_PRESET_ID!r}, got {store.get_sut_radar_preset_id()!r}"
    )
    print(f"Case 3a: get_sut_radar_preset_id() with nothing set returns the default {DEFAULT_SUT_RADAR_PRESET_ID!r}: OK")

    store.set_sut_radar_preset_id("Short-range acquisition radar")
    assert store.get_sut_radar_preset_id() == "Short-range acquisition radar"
    print("Case 3b: set_sut_radar_preset_id(...) round-trips through get_sut_radar_preset_id(): OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_intercept_range_and_sut_preset.py`
Expected: `AttributeError: 'RadarPreset' object has no attribute 'intercept_range_km'` (or an `AssertionError` from the `hasattr` check, depending on dataclass behavior).

- [ ] **Step 3: Write the implementation**

In `fgcore/los/radar_presets.py`, add the field to `RadarPreset` and set it on every preset:

```python
@dataclass
class RadarPreset:
    name: str
    reference_range_km: float
    reference_rcs_m2: float
    pfa: float  # false-alarm probability this reference range/RCS pair is specified at
    intercept_range_km: float  # one-way RWR passive-detection range - see 2026-09-30-rwr-link-physics-design.md


RADAR_PRESETS: dict[str, RadarPreset] = {
    "Long-range search radar": RadarPreset(
        name="Long-range search radar", reference_range_km=400.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=650.0,
    ),
    "Fire-control radar": RadarPreset(
        name="Fire-control radar", reference_range_km=150.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=280.0,
    ),
    "Short-range acquisition radar": RadarPreset(
        name="Short-range acquisition radar", reference_range_km=50.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=100.0,
    ),
}
```

In `fgcore/settings_store.py`, add a new key constant near `_SUT_RCS_PRESET_ID_KEY` (line 36):

```python
_SUT_RADAR_PRESET_ID_KEY = "sut_radar_preset_id"
```

Add a new default constant near `DEFAULT_SUT_RCS_PRESET_ID` (line 48):

```python
# fgcore.los.radar_presets.RADAR_PRESETS' own middle-ground preset - the
# SUT's own transmit profile for the "emitter detects SUT" RWR direction,
# a reasonable out-of-the-box default distinct from DEFAULT_SUT_RCS_PRESET_ID
# (that one is the SUT's *reflective* profile for the existing monostatic
# detection engine - a different physical property, see
# 2026-09-30-rwr-link-physics-design.md).
DEFAULT_SUT_RADAR_PRESET_ID = "Fire-control radar"
```

Add the accessor pair right after `set_sut_rcs_preset_id` (after line 160):

```python
    def get_sut_radar_preset_id(self) -> str:
        """Which fgcore.los.radar_presets.RADAR_PRESETS entry represents
        the SUT's own transmit profile, for the "emitter detects SUT" RWR
        direction (fgcore.los.rwr.check_rwr_detection) - distinct from
        get_sut_rcs_preset_id, which is the SUT's reflective profile for
        the existing monostatic detection engine."""
        return self._get(_SUT_RADAR_PRESET_ID_KEY) or DEFAULT_SUT_RADAR_PRESET_ID

    def set_sut_radar_preset_id(self, preset_id: str) -> None:
        self._set(_SUT_RADAR_PRESET_ID_KEY, preset_id)
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_intercept_range_and_sut_preset.py`
Expected: prints Cases 1–3 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/radar_presets.py fgcore/settings_store.py
git commit -m "feat: intercept_range_km preset field and sut_radar_preset_id setting"
```

---

### Task 3: `fgcore/los/rwr.py` — the one-way RWR detection module

**Files:**
- Create: `fgcore/los/rwr.py`

**Interfaces:**
- Consumes: `fgcore.los.engine.check_access_straight_line` (Task 1's fixed version), `fgcore.los.antenna_array.antenna_coverage` (B1, shipped, unchanged — signature `antenna_coverage(aircraft_lat, aircraft_lon, aircraft_height_m, aircraft_heading_deg, target_lat, target_lon, target_height_m) -> AntennaCoverageResult` with `AntennaCoverageResult.has_line_of_sight: bool` and `.octant_index: int`), `fgcore.los.radar_presets.RadarPreset` (Task 2's `intercept_range_km` field), `fgcore.mapping.geo.haversine_distance_km`, `fgcore.los.elevation_grid.ElevationGrid`.
- Produces: `RwrResult` dataclass (`detected: bool`, `octant_index: int`, `slant_range_km: float`); `check_rwr_detection(receiver_lat, receiver_lon, receiver_height_m, receiver_heading_deg, transmitter_lat, transmitter_lon, transmitter_height_m, transmitter_preset, elevation_grid) -> RwrResult`. Task 4 calls this twice per airborne emitter (once with the SUT as receiver, once with the emitter as receiver).

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_rwr_detection.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.los.elevation_grid import DEFAULT_ELEVATION_GRID_PATH, ElevationGrid
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.geo import destination_point_deg

grid = ElevationGrid(DEFAULT_ELEVATION_GRID_PATH)
preset = RADAR_PRESETS["Short-range acquisition radar"]  # intercept_range_km=100.0

# Open ocean, far from the Delhi patch, so terrain LOS is governed purely
# by the radio-horizon fix (Task 1), not real terrain obstructions.
receiver_lat, receiver_lon, receiver_height_m = 0.0, 0.0, 5000.0
receiver_heading_deg = 0.0  # nose pointing due north

# Case 1: transmitter dead ahead (relative bearing 0 -> octant 0, dorsal),
# level with the receiver (elevation ~0, well within the dorsal blind-below
# cutoff), well inside intercept_range_km -> detected.
tx_lat, tx_lon = destination_point_deg(receiver_lat, receiver_lon, 0.0, 50.0)
from fgcore.los.rwr import check_rwr_detection, RwrResult
result = check_rwr_detection(
    receiver_lat, receiver_lon, receiver_height_m, receiver_heading_deg,
    tx_lat, tx_lon, receiver_height_m, preset, grid,
)
assert isinstance(result, RwrResult)
assert result.detected, "expected detected=True: dead ahead, in cone, in range"
assert result.octant_index == 0
print("Case 1: dead ahead, in cone, in range -> detected=True, octant_index=0: OK")

# Case 2: same bearing/geometry, but beyond intercept_range_km (150km > 100km).
tx_lat_far, tx_lon_far = destination_point_deg(receiver_lat, receiver_lon, 0.0, 150.0)
result_far = check_rwr_detection(
    receiver_lat, receiver_lon, receiver_height_m, receiver_heading_deg,
    tx_lat_far, tx_lon_far, receiver_height_m, preset, grid,
)
assert not result_far.detected, "expected detected=False: in cone, but beyond intercept_range_km"
print("Case 2: in cone, beyond intercept_range_km -> detected=False: OK")

# Case 3: transmitter dead ahead (octant 0, dorsal) but far below the
# receiver - beyond the -60 degree dorsal blind cone - well inside range.
tx_lat_below, tx_lon_below = destination_point_deg(receiver_lat, receiver_lon, 0.0, 1.0)
result_below = check_rwr_detection(
    receiver_lat, receiver_lon, receiver_height_m, receiver_heading_deg,
    tx_lat_below, tx_lon_below, 0.0, preset, grid,  # transmitter at sea level, receiver at 5000m, 1km apart -> steep negative elevation
)
assert not result_below.detected, "expected detected=False: dorsal octant, elevation beyond the -60 degree blind cone"
print("Case 3: dorsal octant, target far below the blind-cone cutoff -> detected=False: OK")

# Case 4: transmitter directly behind (relative bearing 180 -> octant 4,
# also dorsal per B1's alternating pattern), in range, level -> detected.
tx_lat_behind, tx_lon_behind = destination_point_deg(receiver_lat, receiver_lon, 180.0, 50.0)
result_behind = check_rwr_detection(
    receiver_lat, receiver_lon, receiver_height_m, receiver_heading_deg,
    tx_lat_behind, tx_lon_behind, receiver_height_m, preset, grid,
)
assert result_behind.detected, "expected detected=True: directly behind, in cone, in range"
assert result_behind.octant_index == 4
print("Case 4: directly behind, in cone, in range -> detected=True, octant_index=4: OK")

# Case 5: preset swap for the reciprocal direction - swap receiver and
# transmitter roles (emitter-as-receiver, SUT-as-transmitter), confirming
# the function has no hardcoded "SUT" or "emitter" assumption - it is
# symmetric in its two position/height/heading argument groups.
result_reciprocal = check_rwr_detection(
    tx_lat, tx_lon, receiver_height_m, 180.0,  # the former transmitter, now receiving, facing back toward the former receiver
    receiver_lat, receiver_lon, receiver_height_m, preset, grid,
)
assert result_reciprocal.detected, "expected detected=True: reciprocal call with roles swapped, still in cone/range"
print("Case 5: swapping receiver/transmitter roles (the reciprocal detection direction) still works correctly: OK")

# Case 6: terrain-blocked, not range- or cone-blocked - both sides low
# (50m), dead ahead (in cone), 200km apart (well within the Long-range
# search radar preset's 650km intercept_range_km), but well beyond the
# ~58km radio horizon for two 50m-high points - isolates the terrain-LOS
# AND clause specifically, distinct from Case 2's range clause.
low_preset = RADAR_PRESETS["Long-range search radar"]  # intercept_range_km=650.0
tx_lat_horizon, tx_lon_horizon = destination_point_deg(receiver_lat, receiver_lon, 0.0, 200.0)
result_horizon = check_rwr_detection(
    receiver_lat, receiver_lon, 50.0, receiver_heading_deg,
    tx_lat_horizon, tx_lon_horizon, 50.0, low_preset, grid,
)
assert not result_horizon.detected, "expected detected=False: in cone, well within intercept_range_km, but beyond the radio horizon"
print("Case 6: in cone, in preset range, but terrain/radio-horizon-blocked -> detected=False: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_rwr_detection.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.rwr'`

- [ ] **Step 3: Write the implementation**

Create `fgcore/los/rwr.py`:

```python
"""One-way RWR (Radar Warning Receiver) link physics - sub-project B2 of
the three-part RWR decomposition (B1: fgcore.los.antenna_array's pure
octant/blind-cone geometry, shipped; B3: a circular RWR-scope UI widget,
not yet built). See docs/superpowers/specs/2026-09-30-rwr-link-physics-design.md
for the full design.

This is a genuinely different physical mechanism from
fgcore.los.detection's monostatic (reflection-based) detection
probability: a passive receiver just needs a transmitted signal to arrive
above its sensitivity threshold, so power falls off as 1/R^2 (not the
monostatic case's 1/R^4), which - under this project's existing
simplification of a fixed transmit strength and fixed receiver
sensitivity - collapses to a flat maximum range with no continuous
detection-probability curve. Detection here is binary: threshold-crossed
or not.

No Qt import - pure Python, same pattern as fgcore.los.detection and
fgcore.los.antenna_array, trivially testable without a QApplication.
"""

from dataclasses import dataclass

from fgcore.los.antenna_array import antenna_coverage
from fgcore.los.elevation_grid import ElevationGrid
from fgcore.los.engine import check_access_straight_line
from fgcore.los.radar_presets import RadarPreset
from fgcore.mapping.geo import haversine_distance_km


@dataclass(frozen=True)
class RwrResult:
    """Binary one-way passive-detection result for one direction (one
    receiver, one transmitter). Distinct from, and independent of, the
    monostatic Detection % result - a pair can have any combination of
    the two (e.g. RWR-detected but not yet reflection-detected, or vice
    versa)."""

    detected: bool
    octant_index: int       # which of the receiver's 8 antennas this bearing falls in (fgcore.los.antenna_array)
    slant_range_km: float


def check_rwr_detection(
    receiver_lat: float,
    receiver_lon: float,
    receiver_height_m: float,
    receiver_heading_deg: float,
    transmitter_lat: float,
    transmitter_lon: float,
    transmitter_height_m: float,
    transmitter_preset: RadarPreset,
    elevation_grid: ElevationGrid,
) -> RwrResult:
    """One direction of RWR detection: does an antenna array mounted on
    the receiver pick up the transmitter's signal, given transmitter_preset
    (the TRANSMITTING side's own radar preset - its intercept_range_km is
    how far ITS transmission can be heard, regardless of which side is
    physically the SUT). Call once with (SUT, emitter, emitter's own
    preset) for "SUT detects emitter", and once with (emitter, SUT,
    the sut_radar_preset_id setting's preset) for "emitter detects SUT" -
    this function makes no assumption about which side is the SUT.

    detected = terrain LOS visible (radio-horizon-correct as of the
    check_access_straight_line fix) AND the receiver's antenna array has
    line of sight to the transmitter's bearing/elevation (B1) AND the
    transmitter is within its own preset's intercept_range_km."""
    terrain_reading = check_access_straight_line(
        receiver_lat, receiver_lon, receiver_height_m,
        transmitter_lat, transmitter_lon, transmitter_height_m,
        elevation_grid,
    )
    coverage = antenna_coverage(
        receiver_lat, receiver_lon, receiver_height_m, receiver_heading_deg,
        transmitter_lat, transmitter_lon, transmitter_height_m,
    )
    slant_range_km = haversine_distance_km(receiver_lat, receiver_lon, transmitter_lat, transmitter_lon)
    detected = (
        terrain_reading.visible
        and coverage.has_line_of_sight
        and slant_range_km <= transmitter_preset.intercept_range_km
    )
    return RwrResult(detected=detected, octant_index=coverage.octant_index, slant_range_km=slant_range_km)
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_rwr_detection.py`
Expected: prints Cases 1–6 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/rwr.py
git commit -m "feat: one-way RWR detection module (fgcore.los.rwr)"
```

---

### Task 4: Wire RWR detection into the 1Hz LOS loop + "SUT RWR"/"Emitter RWR" columns

**Files:**
- Modify: `fgcore/gui/main_window.py` (`_update_los_readings`, the `_emitters_panel.refresh(...)` call site in `_on_sample`, `__init__`'s state-dict setup)
- Modify: `fgcore/gui/widgets/emitters_panel.py` (`_TABLE_COLUMNS`, `refresh`)

**Interfaces:**
- Consumes: `fgcore.los.rwr.check_rwr_detection` / `RwrResult` (Task 3), `AppSettingsStore.get_sut_radar_preset_id()` (Task 2), `MainWindow._airborne_emitter_state[marker_id]["heading_deg"]` (existing), `MainWindow._last_aircraft_heading_deg` (existing).
- Produces: two new rendered columns, "SUT RWR" and "Emitter RWR", in the Emitters tab's main table.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_rwr_columns.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.emitters_panel import EmittersPanel, _TABLE_COLUMNS
from fgcore.mapping.emitters import EmitterReading
from fgcore.mapping.models import MapMarker, MarkerKind

# Case 1: the two new columns are appended after "Detection %", not
# inserted before it (preserves every existing column's fixed index).
assert _TABLE_COLUMNS[-3] == "Detection %", f"expected 'Detection %' third-from-last, got {_TABLE_COLUMNS[-3]}"
assert _TABLE_COLUMNS[-2] == "SUT RWR", f"expected 'SUT RWR' second-from-last, got {_TABLE_COLUMNS[-2]}"
assert _TABLE_COLUMNS[-1] == "Emitter RWR", f"expected 'Emitter RWR' last, got {_TABLE_COLUMNS[-1]}"
print("Case 1: 'SUT RWR' and 'Emitter RWR' are appended after the unchanged 'Detection %' column: OK")

panel = EmittersPanel()
marker = MapMarker(id=1, kind=MarkerKind.EMITTER_STATIC, name="e1", lat=28.6, lon=77.1)
reading = EmitterReading(marker=marker, range_km=12.3, aoa_deg=45.0)

# Case 2: a marker with both RWR directions detected renders "Yes" in both
# new columns, and Detection % is unaffected by the index shift.
panel.refresh(
    [reading], detection_by_marker_id={1: 0.5},
    sut_rwr_by_marker_id={1: True}, emitter_rwr_by_marker_id={1: True},
)
detection_cell = panel._table.item(0, len(_TABLE_COLUMNS) - 3).text()
sut_rwr_cell = panel._table.item(0, len(_TABLE_COLUMNS) - 2).text()
emitter_rwr_cell = panel._table.item(0, len(_TABLE_COLUMNS) - 1).text()
assert detection_cell == "50%", f"expected '50%%', got {detection_cell!r}"
assert sut_rwr_cell == "Yes", f"expected 'Yes', got {sut_rwr_cell!r}"
assert emitter_rwr_cell == "Yes", f"expected 'Yes', got {emitter_rwr_cell!r}"
print("Case 2: both RWR directions detected -> 'Yes'/'Yes', Detection %% column unaffected by the new indices: OK")

# Case 3: not detected renders "No", not "--" (a real computed False, same
# "real result, not a missing value" convention Detection % already uses
# for an occluded 0.0 reading).
panel.refresh(
    [reading], detection_by_marker_id={1: 0.5},
    sut_rwr_by_marker_id={1: False}, emitter_rwr_by_marker_id={1: False},
)
assert panel._table.item(0, len(_TABLE_COLUMNS) - 2).text() == "No"
assert panel._table.item(0, len(_TABLE_COLUMNS) - 1).text() == "No"
print("Case 3: both RWR directions not detected -> 'No'/'No': OK")

# Case 4: a marker missing from either dict entirely (RWR never computed
# for it - e.g. a static emitter, which has no antenna array) renders "--"
# without crashing.
panel.refresh([reading], detection_by_marker_id={1: 0.5})
assert panel._table.item(0, len(_TABLE_COLUMNS) - 2).text() == "--"
assert panel._table.item(0, len(_TABLE_COLUMNS) - 1).text() == "--"
print("Case 4: a marker missing from the RWR dicts renders '--' in both new columns without crashing: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_rwr_columns.py`
Expected: `AssertionError: expected 'Detection %' third-from-last, got 'Turn Radius (ft)'` (today "Detection %" is still the last column, at index `-1`, not `-3`).

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/widgets/emitters_panel.py`, change `_TABLE_COLUMNS` to append the two new columns after the existing "Detection %" entry:

```python
_TABLE_COLUMNS = (
    "#", "Type", "Name", "Lat", "Lon", "Altitude (ft)", "Heading (deg)", "Speed (kt)", "Range (km)", "AOA (deg)",
    "Roll (deg)", "Pitch (deg)", "Turn Radius (km)",
    "Update RTT (ms)", "Data Age (ms)",
    "Pattern",
    "Turn Radius (ft)",
    "Detection %",
    # One-way RWR passive-detection result (fgcore.los.rwr), a genuinely
    # different physical mechanism from Detection % above (which is
    # monostatic/reflection-based) - see
    # docs/superpowers/specs/2026-09-30-rwr-link-physics-design.md.
    # Binary "Yes"/"No"/"--" rather than a percentage, deliberately
    # visually distinct from Detection % so the two mechanisms aren't
    # confused for the same number. "--" for a static/marine/ship row
    # (no antenna array) or any row RWR hasn't been computed for yet.
    "SUT RWR",       # does the SUT's own antenna array passively detect this emitter
    "Emitter RWR",   # does this emitter's own antenna array passively detect the SUT
)
```

Change `refresh`'s signature to accept the two new optional dicts, and update its docstring:

```python
    def refresh(
        self, readings: list[EmitterReading], airborne_state: dict[int, dict] | None = None,
        detection_by_marker_id: dict[int, float | None] | None = None,
        sut_rwr_by_marker_id: dict[int, bool] | None = None,
        emitter_rwr_by_marker_id: dict[int, bool] | None = None,
    ) -> None:
```

(add one sentence to the existing docstring, following its established style: `sut_rwr_by_marker_id`/`emitter_rwr_by_marker_id` map marker id -> whether that direction's one-way RWR link (`fgcore.los.rwr.check_rwr_detection`) is currently detected; a marker missing from either dict — e.g. a static/marine/ship emitter, which has no antenna array — renders "--" the same as `detection_by_marker_id`'s missing-key case.)

At the top of the method body, alongside the existing `detection_by_marker_id = detection_by_marker_id or {}` line, add:

```python
        sut_rwr_by_marker_id = sut_rwr_by_marker_id or {}
        emitter_rwr_by_marker_id = emitter_rwr_by_marker_id or {}
```

Change the existing final `set_cell` call (today at the end of the per-row loop, using `len(_TABLE_COLUMNS) - 1` for "Detection %") to use the new fixed offset from the end, and add the two new cells after it:

```python
            detection_prob = detection_by_marker_id.get(marker.id) if marker.id is not None else None
            set_cell(
                self._table, row, len(_TABLE_COLUMNS) - 3,
                f"{detection_prob * 100:.0f}%" if detection_prob is not None else "--",
            )

            def rwr_cell_text(rwr_dict: dict[int, bool]) -> str:
                if marker.id is None or marker.id not in rwr_dict:
                    return "--"
                return "Yes" if rwr_dict[marker.id] else "No"

            set_cell(self._table, row, len(_TABLE_COLUMNS) - 2, rwr_cell_text(sut_rwr_by_marker_id))
            set_cell(self._table, row, len(_TABLE_COLUMNS) - 1, rwr_cell_text(emitter_rwr_by_marker_id))
```

In `fgcore/gui/main_window.py`, add two new state dicts alongside the existing `self._sut_detection_by_marker_id: dict[int, float | None] = {}` (in `__init__`, around line 841):

```python
        self._sut_rwr_by_marker_id: dict[int, bool] = {}
        self._emitter_rwr_by_marker_id: dict[int, bool] = {}
```

Clear them alongside the existing `self._sut_detection_by_marker_id.clear()` (around line 1493):

```python
        self._sut_rwr_by_marker_id.clear()
        self._emitter_rwr_by_marker_id.clear()
```

Add the import near the other `fgcore.los` imports (after `from fgcore.los.radar_presets import RADAR_PRESETS`):

```python
from fgcore.los.rwr import check_rwr_detection
```

In `_update_los_readings` (currently starting at line 2636), inside the existing `for marker in self._emitter_markers:` loop in the SUT-vs-emitter section, right after the existing `self._sut_detection_by_marker_id[marker.id] = detection_prob` line (around line 2674) and still inside the `if marker.kind is MarkerKind.EMITTER_AIRBORNE:` branch that already exists there for the straight-line check, add the two RWR calls (static/marine/ship emitters have no antenna array, so both dicts are simply never populated for them - the panel's `rwr_cell_text` helper above already renders that as "--"):

```python
                if marker.kind is MarkerKind.EMITTER_AIRBORNE:
                    reading = check_access_straight_line(sut_lat, sut_lon, sut_height_m, lat, lon, height_m, elevation_grid)
                    emitter_state = self._airborne_emitter_state.get(marker.id)
                    emitter_heading_deg = emitter_state["heading_deg"] if emitter_state else 0.0
                    sut_heading_deg = self._last_aircraft_heading_deg if self._last_aircraft_heading_deg is not None else 0.0
                    emitter_radar_preset = RADAR_PRESETS.get(marker.radar_preset_id) if marker.radar_preset_id else None
                    if emitter_radar_preset is not None:
                        sut_rwr_result = check_rwr_detection(
                            sut_lat, sut_lon, sut_height_m, sut_heading_deg,
                            lat, lon, height_m, emitter_radar_preset, elevation_grid,
                        )
                        self._sut_rwr_by_marker_id[marker.id] = sut_rwr_result.detected
                    sut_radar_preset_id = self._settings_store.get_sut_radar_preset_id()
                    sut_radar_preset = RADAR_PRESETS.get(sut_radar_preset_id)
                    if sut_radar_preset is not None:
                        emitter_rwr_result = check_rwr_detection(
                            lat, lon, height_m, emitter_heading_deg,
                            sut_lat, sut_lon, sut_height_m, sut_radar_preset, elevation_grid,
                        )
                        self._emitter_rwr_by_marker_id[marker.id] = emitter_rwr_result.detected
                else:
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
```

Update the `_emitters_panel.refresh(...)` call site in `_on_sample` (currently around line 1549):

```python
        if self._emitter_markers:
            self._emitters_panel.refresh(
                compute_emitter_readings(
                    sample.latitude_deg, sample.longitude_deg, sample.heading_deg, self._emitter_markers
                ),
                self._airborne_emitter_state,
                self._sut_detection_by_marker_id,
                self._sut_rwr_by_marker_id,
                self._emitter_rwr_by_marker_id,
            )
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_rwr_columns.py`
Expected: prints Cases 1–4 then `ALL_CHECKS_PASSED`

Also re-run `test_engine_horizon_fix.py`, `test_intercept_range_and_sut_preset.py`, and `test_rwr_detection.py` (Tasks 1–3) to confirm nothing regressed.

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/main_window.py fgcore/gui/widgets/emitters_panel.py
git commit -m "feat: wire one-way RWR detection into the 1Hz LOS loop and the Emitters tab"
```

---

### Task 5: SUT radar preset picker (Launcher panel)

**Files:**
- Modify: `fgcore/gui/widgets/flightgear_launcher_panel.py` (new combo, signal, getter/setter — mirroring the existing `_sut_rcs_combo`/`sut_rcs_preset_changed`/`set_sut_rcs_preset` exactly)
- Modify: `fgcore/gui/main_window.py` (wire the new signal to `AppSettingsStore.set_sut_radar_preset_id`, and restore the persisted value at startup)

**Interfaces:**
- Consumes: `fgcore.los.radar_presets.RADAR_PRESETS` (existing), `AppSettingsStore.get_sut_radar_preset_id`/`set_sut_radar_preset_id` (Task 2).
- Produces: `FlightGearLauncherPanel.sut_radar_preset_changed: Signal(str)`, `FlightGearLauncherPanel.set_sut_radar_preset(preset_id: str) -> None`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_sut_radar_preset_picker.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.flightgear_launcher_panel import FlightGearLauncherPanel
from fgcore.los.radar_presets import RADAR_PRESETS

panel = FlightGearLauncherPanel()

# Case 1: the combo is populated with every RADAR_PRESETS entry, same as
# the existing SUT RCS combo's own population loop.
assert panel._sut_radar_combo.count() == len(RADAR_PRESETS), (
    f"expected {len(RADAR_PRESETS)} items, got {panel._sut_radar_combo.count()}"
)
print("Case 1: SUT radar preset combo is populated with every RADAR_PRESETS entry: OK")

# Case 2: set_sut_radar_preset selects the matching item.
panel.set_sut_radar_preset("Short-range acquisition radar")
assert panel._sut_radar_combo.currentText() == "Short-range acquisition radar"
print("Case 2: set_sut_radar_preset(...) selects the matching combo item: OK")

# Case 3: an unknown preset id falls back to the first item rather than
# leaving the combo showing a stale value (same fallback convention as
# set_sut_rcs_preset).
panel.set_sut_radar_preset("Nonexistent Preset")
assert panel._sut_radar_combo.currentIndex() == 0
print("Case 3: an unknown preset id falls back to the first combo item: OK")

# Case 4: selecting an item emits sut_radar_preset_changed with its text.
received = []
panel.sut_radar_preset_changed.connect(received.append)
panel._sut_radar_combo.setCurrentIndex(1)
assert received == [list(RADAR_PRESETS.keys())[1]], f"expected a signal carrying {list(RADAR_PRESETS.keys())[1]!r}, got {received}"
print("Case 4: changing the combo emits sut_radar_preset_changed with the new preset id: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_sut_radar_preset_picker.py`
Expected: `AttributeError: 'FlightGearLauncherPanel' object has no attribute '_sut_radar_combo'`

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/widgets/flightgear_launcher_panel.py`, add the import next to the existing `from fgcore.los.rcs_presets import RCS_PRESETS`:

```python
from fgcore.los.radar_presets import RADAR_PRESETS
```

Add a new signal next to `sut_rcs_preset_changed = Signal(str)` (line 56):

```python
    sut_radar_preset_changed = Signal(str)
```

Add the new combo right after the existing `self._sut_rcs_combo` block (after line 121, `self._sut_rcs_combo.currentTextChanged.connect(self.sut_rcs_preset_changed)`):

```python
        self._sut_radar_combo = QComboBox()
        for preset_name in RADAR_PRESETS:
            self._sut_radar_combo.addItem(preset_name)
        self._sut_radar_combo.setToolTip(
            "The SUT's own transmit radar preset, used by the Emitters tab's "
            "Emitter RWR column to model how far an emitter's own antenna array "
            "can passively detect this aircraft's transmission - distinct from "
            "the reflective Radar profile picker above."
        )
        self._sut_radar_combo.currentTextChanged.connect(self.sut_radar_preset_changed)
```

Add it to `action_row`, right after the existing `Radar profile:` row (after line 156, `action_row.addWidget(self._sut_rcs_combo)`):

```python
        action_row.addWidget(QLabel("Transmit profile:"))
        action_row.addWidget(self._sut_radar_combo)
```

Add the getter/setter right after the existing `set_sut_rcs_preset` method (after line 243):

```python
    def set_sut_radar_preset(self, preset_id: str) -> None:
        index = self._sut_radar_combo.findText(preset_id)
        if index >= 0:
            self._sut_radar_combo.setCurrentIndex(index)
        else:
            _logger.warning(
                "Unknown SUT radar preset id %r - falling back to the first preset in the list.",
                preset_id,
            )
            if self._sut_radar_combo.count() > 0:
                self._sut_radar_combo.setCurrentIndex(0)
```

In `fgcore/gui/main_window.py`, wire the signal right after the existing `sut_rcs_preset_changed` connection (after line 1103):

```python
        self._flightgear_launcher_panel.sut_radar_preset_changed.connect(self._settings_store.set_sut_radar_preset_id)
```

Restore the persisted value at startup right after the existing `set_sut_rcs_preset` restore call (after line 4358):

```python
        self._flightgear_launcher_panel.set_sut_radar_preset(self._settings_store.get_sut_radar_preset_id())
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_sut_radar_preset_picker.py`
Expected: prints Cases 1–4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/flightgear_launcher_panel.py fgcore/gui/main_window.py
git commit -m "feat: SUT transmit radar preset picker (Launcher panel)"
```

---

## Known limitations carried from the spec (not this plan's job to resolve)

- `intercept_range_km` values are illustrative first-pass figures, not measured — same caveat as B1's 60° elevation cutoff and the existing `reference_range_km`/`reference_rcs_m2`/`pfa` values.
- Binary detection has no hysteresis; a target sitting exactly at `intercept_range_km` can flicker frame-to-frame. Not addressed here.
- Task 1's fix changes behavior for every existing `check_access_straight_line` caller, including the existing monostatic "Detection %" path for any pair with a point outside the Delhi patch — intentional, not a regression, per the spec's Known Limitations.
