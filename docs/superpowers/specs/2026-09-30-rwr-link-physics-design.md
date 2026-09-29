# One-Way RWR Link Physics — Design Spec

## Goal

`fgcore/los/antenna_array.py` (sub-project B1, shipped) answers "which of
an aircraft's 8 antennas covers this bearing, and does that antenna's
elevation blind cone block it" — pure geometry, no detection physics.
This spec is sub-project **B2**: it turns that geometry into an actual
binary detection result, in both directions —

- **SUT detects emitter** — the SUT's own antenna array picks up an
  emitter's transmission (an emitter's existing radar preset already
  describes what it transmits).
- **Emitter detects SUT** — an airborne emitter's antenna array picks up
  the SUT's own transmission (the SUT currently has no transmit profile
  at all — only an RCS property for the existing *monostatic* detection
  engine — so this direction needs a new SUT-side setting).

This is a genuinely different physical mechanism from the existing
"Detection %" column (`fgcore/los/detection.py`, sub-project 1/3,
shipped): that number is **monostatic** — a radar's own transmission
reflects off the target's RCS and returns to the same radar, so power
falls off as `1/R⁴` and detection is a continuous probability
(`Pd = Pfa^(1/(1+SNR))`). An RWR is **one-way** — it just needs the
transmission to arrive with enough signal to cross a receiver's
sensitivity threshold, so power falls off as `1/R²` and, under this
project's existing simplification of a fixed transmit strength and fixed
receiver sensitivity (the same simplification the current radar presets
already make for the monostatic case), the whole link budget collapses
to a single flat maximum range — no SNR curve, just threshold-crossed or
not. **"Detection %" is not reused, replaced, or renamed anywhere in
this spec** — it stays exactly as it is, a different, still-true number
answering a different question.

**B3 (separate, later spec, still unscoped)**: a circular RWR-scope UI
widget visualizing which octant currently has a detection. This spec
only needs to make the detection result exist and be visible in the
existing table — no new widget.

## Non-goals (explicitly out of scope for this spec)

- Any change to `fgcore/los/detection.py` or the "Detection %" column's
  meaning, formula, or values.
- A continuous detection probability for the RWR link. Confirmed with
  the user: a passive receiver doesn't have a fluctuating-target
  detection-probability curve the way a monostatic radar does — this is
  binary, threshold-crossed or not.
- A derived multiplier/ratio between a preset's existing detection range
  and its new intercept range. No universal physical constant relates
  the two — it depends on unpublished, hardware-specific receiver
  sensitivity and transmit power figures. `intercept_range_km` is an
  independently-set direct value per preset, the same "spec-sheet-style,
  not independently defensible as exactly real" precedent the existing
  `reference_range_km`/`reference_rcs_m2`/`pfa` values already set.
- The B3 RWR-scope widget itself.
- Static/marine/ship emitters gaining an antenna array — unchanged from
  B1, they keep today's single-point LOS entirely.

## The gating formula

Both directions (SUT-detects-emitter, emitter-detects-SUT) use the exact
same three-part AND, with the two sides of "aircraft" and "target"
swapped:

```
detected = terrain_LOS.visible
           AND antenna_coverage.has_line_of_sight
           AND slant_range_km <= transmitter_preset.intercept_range_km
```

- **`terrain_LOS.visible`** — `fgcore.los.engine.check_access_straight_line`
  (or `check_access_from_mask` when a precomputed mask applies), exactly
  as already used for "Detection %". Confirmed with the user this should
  depend on terrain and elevation at the emitter's own location, not just
  a flat-earth check — see the engine.py fix below, which makes this
  check correctly enforce the radio horizon everywhere, not only inside
  the one small patch of real terrain data FlightCore currently ships.
- **`antenna_coverage.has_line_of_sight`** — `fgcore.los.antenna_array.antenna_coverage()`
  (B1, shipped, unchanged), called once per direction: aircraft
  lat/lon/height/heading = the *receiving* side's own aircraft state,
  target lat/lon/height = the *transmitting* side's position.
- **`slant_range_km <= transmitter_preset.intercept_range_km`** — the new
  field (below), read from the *transmitting* side's own radar preset.
  `slant_range_km` is `fgcore.mapping.geo.haversine_distance_km(...)`
  between the two positions — the same value `antenna_coverage()` and
  `check_access_straight_line` already compute internally, not a fourth
  independent distance calculation.

Both directions read from `RADAR_PRESETS` — no new preset structure, no
new "radar type" picker for emitters (the existing Add Emitter dialog's
radar-type combo already selects the preset this reuses).

## Radio horizon comes from the engine.py fix, not a new formula

Because `terrain_LOS.visible` is the same call already used for
"Detection %", and because the engine.py fix below makes that call
correctly curvature-limit visibility everywhere (not just inside the
Delhi terrain patch), the RWR detection formula above gets a correct
radio horizon **for free** — there is no separate `radio_horizon_km`
function in this spec. Fixing the shared engine once benefits both the
existing monostatic path and this new one-way path identically, which is
exactly why the fix belongs in `engine.py` rather than duplicated here.

## The engine.py fix: a real pre-existing gap, not new to B2

Reading `fgcore/los/engine.py`'s current code in full surfaced a gap that
exists today, independent of B2: outside the one small Delhi
terrain-data patch (`fgcore/los/data/delhi_elevation.npz`), FlightCore's
LOS engine currently enforces **no distance limit at all**. Two call
sites, two different symptoms of the same root cause:

**`check_access_straight_line`** (used for point-to-point checks, e.g. a
static/marine/ship emitter against the SUT):

```python
if range_m <= 0 or not elevation_grid.has_coverage(lat1, lon1):
    return AccessReading(visible=True, elevation_deg=elevation, azimuth_deg=azimuth, slant_range_km=range_km)
```

If the *first* point has no terrain coverage — true almost everywhere
outside Delhi today — this returns `visible=True` unconditionally, with
no elevation or curvature check of any kind. Separately, its ray-marching
loop skips any *individual* sample with no coverage:

```python
if not elevation_grid.has_coverage(sample_lat, sample_lon):
    continue
```

so even when the first point happens to have coverage, a target far
enough outside the Delhi patch is checked against zero real obstruction
samples and still comes back `visible=True` with no range limit, because
the loop simply runs to completion finding nothing to block it.

**Confirmed fix** (approved by the user): treat any point with no real
terrain coverage as **sea-level terrain (`terrain_height_m = 0.0`)**
instead of skipping it or short-circuiting to `visible=True`, and run it
through the exact same curvature-corrected comparison already written
for real terrain:

```python
if range_m <= 0:
    return AccessReading(visible=True, elevation_deg=elevation, azimuth_deg=azimuth, slant_range_km=range_km)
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
        return AccessReading(visible=False, elevation_deg=elevation, azimuth_deg=azimuth,
                              slant_range_km=range_km, blocking_point=(sample_lat, sample_lon))
return AccessReading(visible=True, elevation_deg=elevation, azimuth_deg=azimuth, slant_range_km=range_km)
```

Only the `not elevation_grid.has_coverage(lat1, lon1)` clause is dropped
from the early-return condition, and the per-sample `continue` becomes an
`else: terrain_height_m = 0.0` — everything else in the function,
including the curvature math itself, is untouched. This correctly
handles mixed coverage (real DEM data at some points along a ray, assumed
sea-level at others) automatically, since each sample is evaluated
independently.

**`AzElMask` (used for the SUT's or a static emitter's own fixed
position) needs no change.** Its no-terrain fallback (`has_terrain =
False` → `required_elevation_deg()` always returns `0.0`) already
produces the correct behavior today: `check_access_from_mask` compares
`elevation_angle_deg(...)` — which already subtracts
`curvature_drop_m(range_m)` from the target's height before computing the
angle — against that flat `0.0` threshold. That comparison *is* the
standard curvature-corrected horizon check; at long enough range the
curvature term pulls a same-height target's apparent elevation below 0°,
correctly failing visibility. The asymmetry was specific to
`check_access_straight_line`'s early-return and per-sample skip, not to
how "no terrain data" is handled in general — `AzElMask`'s ray-building
loop (which uses `break`, not `continue`, on missing coverage while
constructing the mask) was already doing the right thing for the same
underlying reason and is left exactly as-is.

> **Correction (added during final whole-branch review):** the claim
> above - that `AzElMask`'s no-terrain fallback "already gets this right
> today" and that its comparison "IS the standard curvature-corrected
> horizon check" - was later found to be inaccurate. Comparing against a
> flat `0.0` threshold effectively requires the target to be at or above
> the *observer's own height*, not just above ground level; this wrongly
> reports `visible=False` for a target below observer height even at
> near-zero range on flat/no-terrain ground, which is not equivalent to a
> real flat-earth radio horizon check. This is a genuine, pre-existing
> `AzElMask` limitation, left out of scope for this branch (RWR detection
> never calls `check_access_from_mask` - it only checks airborne-vs-
> airborne pairs via `check_access_straight_line`), so it does not affect
> the RWR feature this spec describes. The text above is left as-written
> for historical accuracy; see `check_access_straight_line`'s docstring in
> `fgcore/los/engine.py` for the corrected statement.

## New preset field: `intercept_range_km`

```python
@dataclass
class RadarPreset:
    name: str
    reference_range_km: float
    reference_rcs_m2: float
    pfa: float
    intercept_range_km: float
```

Added to all three existing presets. Real RWRs detect a radar's emission
well before that radar could detect a target by reflection — "hear them
before they can see you" — so each value here is set noticeably larger
than that preset's own `reference_range_km`, as an illustrative
first-pass figure in the same spirit as the existing three fields (a
believable spec-sheet number, not a value defended as measured):

```python
RADAR_PRESETS: dict[str, RadarPreset] = {
    "Long-range search radar": RadarPreset(
        name="Long-range search radar", reference_range_km=400.0,
        reference_rcs_m2=1.0, pfa=1e-6, intercept_range_km=650.0),
    "Fire-control radar": RadarPreset(
        name="Fire-control radar", reference_range_km=150.0,
        reference_rcs_m2=1.0, pfa=1e-6, intercept_range_km=280.0),
    "Short-range acquisition radar": RadarPreset(
        name="Short-range acquisition radar", reference_range_km=50.0,
        reference_rcs_m2=1.0, pfa=1e-6, intercept_range_km=100.0),
}
```

## New SUT setting: `sut_radar_preset_id`

The SUT needs a transmit profile for the "emitter detects SUT" direction
— today it only has `sut_rcs_preset_id` (its *reflective* profile, for
the monostatic engine). New setting in `fgcore/settings_store.py`,
mirroring the existing `sut_rcs_preset_id` accessor pair exactly:

```python
DEFAULT_SUT_RADAR_PRESET_ID = "Fire-control radar"

def get_sut_radar_preset_id(self) -> str:
    return self._get(_SUT_RADAR_PRESET_ID_KEY) or DEFAULT_SUT_RADAR_PRESET_ID

def set_sut_radar_preset_id(self, preset_id: str) -> None:
    self._set(_SUT_RADAR_PRESET_ID_KEY, preset_id)
```

picked from the same `RADAR_PRESETS` dict emitters already use — no new
preset list, no new dialog. A dropdown for this setting goes wherever the
existing `sut_rcs_preset_id` picker already lives in the Settings UI,
following that exact pattern.

## Data flow

New module: `fgcore/los/rwr.py` (pure Python, no Qt import, same pattern
as `antenna_array.py` and `detection.py`):

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class RwrResult:
    """Binary one-way passive-detection result: did the receiving side's
    antenna array pick up the transmitting side's signal. Distinct from
    (and independent of) the monostatic Detection % result."""
    detected: bool
    octant_index: int      # which antenna on the receiving side, from antenna_coverage()
    slant_range_km: float


def check_rwr_detection(
    receiver_lat: float, receiver_lon: float, receiver_height_m: float, receiver_heading_deg: float,
    transmitter_lat: float, transmitter_lon: float, transmitter_height_m: float,
    transmitter_preset: RadarPreset,
    elevation_grid,
) -> RwrResult:
    """One direction of RWR detection: does an array mounted on the
    receiver pick up the transmitter's preset. Call once with
    (SUT, emitter, emitter's own preset) and once with (emitter, SUT,
    sut_radar_preset_id's preset) to get both directions."""
    ...
```

Wiring into `fgcore/gui/main_window.py`'s existing 1Hz
`_update_los_readings` loop: for every airborne emitter, call
`check_rwr_detection` twice — once with the SUT as receiver and that
emitter as transmitter (using the emitter's own already-selected radar
preset), once with that emitter as receiver and the SUT as transmitter
(using the new `sut_radar_preset_id` setting's preset) — alongside the
existing monostatic `check_access_*` + `compute_detection_probability`
calls already in that loop. Static/marine/ship emitters are skipped for
both RWR directions (no antenna array, per B1's non-goals, unchanged
here).

## UI

Two new columns on the Emitters tab's main table
(`fgcore/gui/widgets/emitters_panel.py`'s `_TABLE_COLUMNS`, currently
ending with `"Detection %"`):

```python
_TABLE_COLUMNS = [
    ...,  # unchanged existing columns
    "Detection %",   # unchanged: existing monostatic result
    "SUT RWR",       # new: does the SUT passively detect this emitter
    "Emitter RWR",   # new: does this emitter passively detect the SUT
]
```

Each new column shows a simple Yes/No (or a checkmark/blank, matching
whatever the table's existing boolean-style columns already use) — this
is binary, not a percentage, deliberately visually distinct from
"Detection %" so the two different physical mechanisms aren't confused
for the same number. `_CROSS_READING_COLUMNS` (the emitter-vs-emitter
cross-reference table) is unchanged — RWR detection is specifically
about the SUT's and each airborne emitter's own antenna arrays relative
to each other, not a third cross-reference concept.

## Testing approach

No automated test suite in this project — verification is a real,
throwaway Python script (`assert` + a pass marker), matching every prior
spec's pattern. Required cases:

- **engine.py fix**: a straight-line check between two points both
  outside any real terrain coverage, at a range well inside the radio
  horizon for their heights, resolves `visible=True`; the same two
  points moved far enough apart (beyond the curvature-derived horizon for
  those heights) resolves `visible=False` with a `blocking_point` at
  the sample where the flattened line first dips below flattened sea
  level. A third case with real Delhi terrain coverage at some sample
  points and none at others still correctly blocks on a real obstruction
  found in the covered portion (regression check: the fix must not break
  the existing Delhi-patch behavior).
- **`check_rwr_detection`**: within `antenna_coverage`'s LOS cone and
  within `intercept_range_km` → detected; within the cone but beyond
  `intercept_range_km` → not detected; within range but outside the
  antenna's elevation blind cone → not detected; within range and cone
  but terrain-blocked → not detected. One case per direction (SUT as
  receiver, emitter as receiver) confirming the preset swap is correct
  (SUT's own preset used when SUT transmits, emitter's own preset used
  when the emitter transmits).
- **Settings**: `get_sut_radar_preset_id()` returns the default when
  unset, and the set value after `set_sut_radar_preset_id(...)`,
  mirroring the existing `sut_rcs_preset_id` test pattern.

## Known limitations (flagged now, not discovered live and patched later)

- **`intercept_range_km` values are illustrative, not measured.** Same
  caveat B1 gave its 60° elevation cutoff and the same caveat the
  existing `reference_range_km`/`reference_rcs_m2`/`pfa` values already
  carry — expect to tune once this is visually confirmed live.
- **Binary detection has no margin/hysteresis.** A target sitting exactly
  at the `intercept_range_km` boundary can flicker detected/undetected
  frame-to-frame as GPS/telemetry noise moves it a few meters either
  side. Not addressed here; a future refinement (outside this spec) could
  add a small hysteresis band if this proves visually distracting once
  live.
- **The engine.py fix changes behavior for every existing caller of
  `check_access_straight_line`**, not just the new RWR path — including
  the existing monostatic "Detection %" column for any pair with at
  least one point outside the Delhi patch. This is intentional (the gap
  was real and pre-existing, confirmed in scope to fix as part of B2),
  but it means "Detection %" values for emitters far from Delhi may
  change after this ships, purely because they now correctly stop being
  visible beyond the radio horizon instead of being visible at any
  distance.
