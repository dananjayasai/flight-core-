# Emitter Facing/Sector Detection + Realistic SUT Perception - Design Spec

## Context

Three related requests converged into one topic across this session:

1. "all emitters shld have its own AOA like for airborne emitter is the nose of its aircraft" - only Airborne emitters have a heading at all; Static/Marine/Ship are stationary map markers with no orientation concept, so `compute_emitter_cross_readings` always returns `None` for their AOA columns.
2. "radar... has to be accurate" (the long-standing, previously-unscoped item) - resolved, through discussion, into: Static/Marine/Ship emitters should have a real facing direction and field-of-regard, and detection should actually respect it, not treat every emitter as omnidirectional.
3. "SUT shld have its own AOA and shld be realistic as a real flight" - investigation found the SUT's own receive-side realism (the existing 8-octant antenna-array model, already correct and already shipped) is only ever exercised against Airborne emitters, and - a bigger finding - the RWR Scope widget shows every emitter's exact geometric position regardless of whether RWR detection actually succeeded, for every kind including Airborne.

In-scope decisions already made with the user during brainstorming:
- The facing/sector mechanism applies to Static/Marine/Ship only - Airborne keeps today's behavior unchanged (it already has a heading, used elsewhere, but never a transmit/receive sector limit - that stays out of scope).
- Sector width is configurable per emitter in the Add Emitter dialog, not a single global constant.
- The new facing/sector should actually gate detection (both the monostatic reflection probability and the RWR passive-intercept check), not just report a display-only AOA number.
- The RWR Scope widget should stop showing a blip at all when RWR hasn't actually detected it - for every emitter kind, including Airborne (a real, confirmed behavior change, not just new coverage for the 3 new kinds).

## Goals

1. **Static/Marine/Ship emitters get a real facing direction and sector width.** New optional `MapMarker` fields (`facing_deg`, `sector_width_deg`), settable in the Add Emitter dialog (shown only for these three kinds), defaulting to values that reproduce today's exact omnidirectional behavior if left untouched.
2. **That facing/sector actually gates detection** for these three kinds: the monostatic reflection-probability number (`_compute_sut_detection_probability`) and the "emitter detects SUT" direction of the existing RWR passive-intercept check - outside the sector, detection is a hard no regardless of range/RCS/line-of-sight, the same way "no line of sight" already is.
3. **The SUT's own realistic perception** (the already-shipped 8-octant antenna-array model) starts applying to every emitter kind for the "SUT detects emitter" RWR direction, not just Airborne - this needs no new data (that direction never used the transmitter's own heading) and no new mechanism, only widening which kinds the existing `_update_los_readings` loop calls it for.
4. **The RWR Scope widget only shows what's actually been intercepted.** Today it's handed every emitter's raw geometric blip unconditionally; it will instead only receive blips for markers where `_sut_rwr_by_marker_id` reads `True` - for all four kinds, a genuine behavior change for Airborne too, confirmed with the user as the correct fix for "realistic as a real flight," not an accidental side effect.
5. **Emitter-vs-emitter AOA works for Static/Marine/Ship too**, closing the exact gap the user's first request named - `compute_emitter_cross_readings` already returns `None` for any marker missing from its `headings` dict purely because nothing but Airborne ever populated one; once Static/Marine/Ship have a real `facing_deg`, they populate it too, with zero changes to that function itself.

## Non-goals

- Airborne emitters get no new facing/sector concept, and the SUT's own radar/antenna continues using the existing octant model unchanged - this plan only widens *which kinds* that model is already exercised against, never its own geometry.
- No elevation/dorsal-ventral blind-cone concept for Static/Marine/Ship - that model is specifically aircraft-mount geometry (see `fgcore/los/antenna_array.py`'s own docstring) and doesn't fit a ground/sea-based radar. Their new sector check is a plain horizontal azimuth window, nothing vertical.
- No change to the Emitters tab's own table-building code (`emitters_panel.py`) - it already reads `sut_rwr_by_marker_id`/`emitter_rwr_by_marker_id` and renders "--" for any marker missing from either dict; once the computation feeding those dicts widens, the existing, unmodified table starts showing real values for the new kinds automatically.
- No change to `fgcore/los/antenna_array.py`'s own geometry functions - they stay exactly as shipped, reused as-is for the one direction (SUT-as-receiver) that already fits every kind without modification.

## Architecture

### 1. Data model: `MapMarker` gains `facing_deg`/`sector_width_deg`

In `fgcore/mapping/models.py`:

```python
facing_deg: float | None = None
"""Compass bearing this emitter's own sensor faces, 0=north - Static/
Marine/Ship only (Airborne uses its own tracked heading_deg instead,
see MainWindow._airborne_emitter_state; this field is always None for
an Airborne marker). None means omnidirectional - the default, for
backward compatibility with every emitter placed before this field
existed, and for any emitter whose sector was never narrowed."""
sector_width_deg: float | None = None
"""Full angular width of this emitter's field of regard, centered on
facing_deg - e.g. 120 covers 60 degrees either side. None (or a
missing facing_deg) means omnidirectional, matching today's existing
behavior exactly. Static/Marine/Ship only, same convention as
facing_deg above."""
```

### 2. New geometry predicate: `fgcore/mapping/geo.py`

```python
def bearing_within_sector(facing_deg: float, sector_width_deg: float, bearing_deg: float) -> bool:
    """True if bearing_deg falls within sector_width_deg (the FULL
    width, centered on facing_deg) of the facing direction - e.g.
    facing_deg=90, sector_width_deg=120 covers bearings 30..150.
    sector_width_deg >= 360 always returns True (omnidirectional)
    regardless of the other two arguments - the explicit short-circuit
    avoids relying on angle_diff_deg's exact behavior at the 180-degree
    boundary for the one case that's supposed to mean "everywhere."
    Uses the same shared angle_diff_deg this module's own AOA/heading-
    error math already uses, for the identical reason: one shared
    wraparound implementation, not a second one that could silently
    disagree."""
    if sector_width_deg >= 360.0:
        return True
    return abs(angle_diff_deg(facing_deg, bearing_deg)) <= sector_width_deg / 2.0
```

### 3. Add Emitter dialog: new fields, Static/Marine/Ship only

`AddEmitterDialog` (`fgcore/gui/widgets/add_emitter_dialog.py`) currently takes only `default_name: str` - it needs the real `MarkerKind` too, to decide whether to show the new fields. `MapPanel._on_emitter_context` (the sole call site) already has `kind` in scope - it currently constructs `AddEmitterDialog(kind.display_name, self)`; this becomes `AddEmitterDialog(kind, self)`, with the dialog reading `kind.display_name` itself for its window title.

New fields, shown only when `kind is not MarkerKind.EMITTER_AIRBORNE` (i.e. for all three ground/sea kinds - using a negative check against the one excluded kind, rather than listing the three included ones, so this automatically keeps working if a fifth emitter kind is ever added):

```python
self.facing_spin = _spin(0.0, 359.9, 1, 0.0)
self.sector_width_spin = _spin(1.0, 360.0, 1, 360.0)
```

Defaulting to `0.0`/`360.0` (omnidirectional) so an emitter placed without touching these fields behaves exactly as every emitter does today. Added to the form only for the non-Airborne case; `facing_deg()`/`sector_width_deg()` accessor methods return `None` for Airborne (so `_on_emitter_added` never writes a meaningless value onto an Airborne marker) and the real spinbox values otherwise.

### 4. Gating monostatic detection (`main_window.py`)

`_compute_sut_detection_probability` currently computes the SUT's own RCS aspect angle from the SUT-to-emitter bearing, with no consideration of the emitter's own facing at all. It gains a sector check for the three applicable kinds, using the REVERSE bearing (emitter-to-SUT - the direction the emitter's own sensor would need to be looking) computed fresh via `initial_bearing_deg`, not derived as a 180-degree complement of the already-computed SUT-to-emitter bearing (great-circle reciprocal bearings aren't exact 180-degree complements except along special paths - this project's own `CrossReading` already computes both directions independently for the identical reason, not by deriving one from the other):

```python
if marker.kind is not MarkerKind.EMITTER_AIRBORNE and marker.facing_deg is not None and marker.sector_width_deg is not None:
    bearing_emitter_to_sut = initial_bearing_deg(emitter_lat, emitter_lon, sut_lat, sut_lon)
    if not bearing_within_sector(marker.facing_deg, marker.sector_width_deg, bearing_emitter_to_sut):
        return 0.0
```

Placed immediately after the existing `if not reading.visible: return 0.0` check (the sector gate is conceptually the same kind of hard "no" as "no line of sight" - both short-circuit to a real, computed `0.0`, never `None`, matching `AccessReading.detection_probability`'s own existing documented convention that an occluded reading is a real `0.0`, not an absence of data).

### 5. Gating the RWR "emitter detects SUT" direction, and widening "SUT detects emitter" to every kind (`main_window.py`'s `_update_los_readings`)

Today, `_update_los_readings` only calls `check_rwr_detection` (the RWR passive-intercept check) inside the `if marker.kind is MarkerKind.EMITTER_AIRBORNE:` branch - the `else` branch (Static/Marine/Ship) never computes RWR at all, for either direction. This changes to:

- **"SUT detects emitter"** (SUT is the receiver): reuses `check_rwr_detection` completely unchanged, for every kind including the three new ones - this direction never used the transmitting side's own heading at all (confirmed by reading its real signature: the transmitter contributes only position/height/preset), so it already works correctly for Static/Marine/Ship with zero new code beyond calling it from the `else` branch too, using the SUT's own existing heading exactly as the Airborne branch already does.
- **"emitter detects SUT"** (the emitter is the receiver): for Airborne, unchanged (still goes through `check_rwr_detection`'s own aircraft-style antenna-array geometry, using `_airborne_emitter_state`'s tracked heading). For Static/Marine/Ship, this does NOT call `check_rwr_detection` at all (its antenna-array geometry is aircraft-mount-specific and doesn't fit a ground/sea radar) - instead, a direct, simpler check: terrain line-of-sight (`check_access_from_mask`'s own `visible`, which this branch already computes) AND `bearing_within_sector` (using the SAME bearing-emitter-to-SUT value Section 4 already needs - compute it once, use it for both the monostatic gate and this RWR gate) AND slant range within the emitter's own radar preset's `intercept_range_km` (mirroring `check_rwr_detection`'s own threshold check, since this is deliberately the same physical mechanism, just without an antenna-array geometry term that doesn't apply here).

```python
else:
    mask = self._get_az_el_mask(marker, elevation_grid)
    reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
    if marker.facing_deg is not None and marker.sector_width_deg is not None:
        bearing_emitter_to_sut = initial_bearing_deg(lat, lon, sut_lat, sut_lon)
        in_sector = bearing_within_sector(marker.facing_deg, marker.sector_width_deg, bearing_emitter_to_sut)
    else:
        in_sector = True
    sut_radar_preset_id = self._settings_store.get_sut_radar_preset_id()
    sut_radar_preset = RADAR_PRESETS.get(sut_radar_preset_id)
    if sut_radar_preset is not None:
        self._emitter_rwr_by_marker_id[marker.id] = (
            reading.visible and in_sector and reading.slant_range_km <= sut_radar_preset.intercept_range_km
        )
    emitter_radar_preset = RADAR_PRESETS.get(marker.radar_preset_id) if marker.radar_preset_id else None
    if emitter_radar_preset is not None:
        sut_rwr_result = check_rwr_detection(
            sut_lat, sut_lon, sut_height_m, sut_heading_deg,
            lat, lon, height_m, emitter_radar_preset, elevation_grid,
        )
        self._sut_rwr_by_marker_id[marker.id] = sut_rwr_result.detected
```

(This is written against the plan's own reading of the real current `else` branch and will be re-verified against the actual file before the implementation plan finalizes the exact diff - the real variable names (`lat`/`lon`/`sut_heading_deg`/etc.) must match what the surrounding, unchanged code in this same method already uses.)

### 6. The RWR Scope widget only shows detected blips

`MainWindow`'s existing `radar_blips[marker.id] = RadarBlip(...)` assignment (built unconditionally for every emitter, both branches) is unchanged - `radar_blips`/`self._radar_blips_by_marker_id` keeps meaning "every emitter's raw geometric position," since other things may still want that (none currently do, but this dict isn't being narrowed at its source - only what gets handed to the Scope widget). The one call site that hands this to the widget:

```python
self._rwr_scope_panel.set_blips(self._radar_blips_by_marker_id)
```

becomes:

```python
self._rwr_scope_panel.set_blips(
    {mid: blip for mid, blip in self._radar_blips_by_marker_id.items() if self._sut_rwr_by_marker_id.get(mid)}
)
```

A marker missing from `_sut_rwr_by_marker_id` entirely (no radar preset configured on either side) is correctly excluded by `.get(mid)` defaulting to `None`/falsy - "never configured to be detectable" and "configured but not currently detected" both correctly mean "don't show it," which is the right behavior for a scope that's supposed to represent what the SUT can actually tell is out there.

### 7. Emitter-vs-emitter AOA for Static/Marine/Ship

`compute_emitter_cross_readings` (`fgcore/mapping/emitters.py`) is unchanged - it already treats any marker id present in its `airborne_headings` argument as "has a known heading," regardless of kind. The one call site (`main_window.py`, the Cross-Reference table refresh) widens what it builds:

```python
emitter_headings = {marker_id: state["heading_deg"] for marker_id, state in self._airborne_emitter_state.items()}
for marker in self._emitter_markers:
    if marker.id is not None and marker.facing_deg is not None:
        emitter_headings[marker.id] = marker.facing_deg
readings = compute_emitter_cross_readings(self._emitter_markers, emitter_headings)
```

(The parameter is still named `airborne_headings` in `compute_emitter_cross_readings`'s own signature - out of scope to rename, since the function's behavior and docstring already describe it generically as "markers whose heading is actually known," the name itself is the only slightly stale part, not worth a rename that touches an otherwise-unchanged, already-correct function.)

### 8. Scenario save/load

`fgcore/mapping/scenario.py`'s `_validate_emitter` gains two new OPTIONAL fields, matching the existing convention for every other optional emitter field (`range_km`, `mast_height_agl_m`, etc. - present and numeric, or simply absent):

```python
for optional_numeric_field in ("facing_deg", "sector_width_deg"):
    value = emitter.get(optional_numeric_field)
    if value is not None and not isinstance(value, (int, float)):
        errors.append(f"{prefix}: '{optional_numeric_field}' must be numeric if present")
```

`MainWindow`'s own save/load glue (gathering a `MapMarker` into a dict on save, reconstructing one on load) includes these two fields the same way it already includes every other optional `MapMarker` field - omitted from the saved dict when `None` (matching `build_scenario_dict`'s own documented "omits entirely, not stored as null" convention elsewhere), present and read back when set.

## Error handling

- A `facing_deg`/`sector_width_deg` pair where one is set and the other is `None` (e.g. a hand-edited scenario file, or a future code path that only sets one) is treated as "omnidirectional" (the `in_sector = True` fallback in Section 5, and an equivalent `marker.facing_deg is not None and marker.sector_width_deg is not None` guard in Section 4) - never a crash, never a silent wrong-direction gate from a partially-set pair.
- `sector_width_deg` outside `[1.0, 360.0]` is prevented at the UI layer (spinbox range) - no server-side clamping needed beyond what `bearing_within_sector`'s own `>= 360.0` check already handles gracefully for any value at or above the ceiling.
- Loading a scenario file saved before this feature existed: both fields are simply absent from the JSON, `_validate_emitter` raises no error for their absence (they're optional), and the reconstructed `MapMarker` gets the dataclass's own `None` defaults - omnidirectional, identical to today's current behavior.

## Testing approach

No automated test suite - real, throwaway `QT_QPA_PLATFORM=offscreen` Python scripts, matching every other plan in this project:

- `bearing_within_sector`: hand-worked cases (facing=0/width=120 includes bearing=50, excludes bearing=70; facing=350/width=40 correctly wraps across the 0/360 boundary to include bearing=5; width=360 is always True regardless of the other two arguments).
- `_compute_sut_detection_probability`: a Static emitter with a narrow sector facing away from the SUT returns exactly `0.0`; the same emitter with the SUT inside its sector returns the same real probability as before this change (confirmed by also running the omnidirectional case, i.e. `facing_deg`/`sector_width_deg` left `None`, and checking the two agree when the sector happens to be wide enough to include the SUT's actual bearing).
- `_update_los_readings`'s widened Static/Marine/Ship branch: a throwaway scenario with a Static emitter and a radar preset on both sides - confirm `_sut_rwr_by_marker_id`/`_emitter_rwr_by_marker_id` both get real entries now (not missing keys), and that narrowing the emitter's sector away from the SUT flips `_emitter_rwr_by_marker_id`'s entry to `False` without affecting `_sut_rwr_by_marker_id`'s entry (the two directions are independent, as designed).
- RWR Scope filtering: construct a `_radar_blips_by_marker_id` with one marker present and one marker present in the blips dict but `False`/missing in `_sut_rwr_by_marker_id` - confirm only the detected one reaches `set_blips`.
- Cross-reference AOA: a Static emitter with a real `facing_deg` now gets a real `aoa_from_a_deg`/`aoa_from_b_deg` instead of `None`, verified against a hand-worked bearing/`angle_diff_deg` example (the same "verify by hand" standard `compute_aoa_deg` itself already documents).
- The final whole-branch review must trace at least one full tick of `_update_los_readings` for a Static emitter with a radar preset, both with and without a narrowed sector, since no individual task's test drives the real tick loop end to end the way last session's "Scenario Plan" and "Pattern UX" reviews each caught a real integration-only bug that no task-scoped test could have seen.

## Reuse (binding - the plan must not rebuild any of this)

- `angle_diff_deg`, `initial_bearing_deg` (`fgcore/mapping/geo.py`) - `bearing_within_sector` is a thin new function built directly on the first; the emitter-to-SUT bearing is computed via the second, fresh, never derived as a reciprocal of an already-computed bearing.
- `check_rwr_detection`/`fgcore.los.rwr` - reused completely unchanged for "SUT detects emitter" (every kind) and for "emitter detects SUT" (Airborne only, unchanged).
- `fgcore.los.antenna_array`'s octant/dorsal-ventral geometry - untouched, never applied to a ground/sea emitter's own receiving side (that would be physically wrong for a non-aircraft mount).
- `compute_emitter_cross_readings` (`fgcore/mapping/emitters.py`) - unchanged; only the dict its one call site builds gets richer.
- `emitters_panel.py`'s existing table-building code and its `sut_rwr_by_marker_id`/`emitter_rwr_by_marker_id`/"--"-for-missing-key convention - unchanged; it already does the right thing once the dicts it reads are populated for more kinds.
- `RwrScopePanel.set_blips`'s own signature and the `RadarBlip` dataclass - unchanged; only what gets passed to `set_blips` is filtered, at the one call site in `MainWindow`.
- `MapMarker`'s existing "optional field, `None` = not set, backward compatible" convention (already used by `range_km`, `mast_height_agl_m`, `radar_preset_id`, etc.) - `facing_deg`/`sector_width_deg` follow it exactly, not a new convention.
- `AddEmitterDialog`'s existing structure/style (`_spin` helper, `QFormLayout`, conditional fields already used for `teleport_checkbox`-style kind-dependent visibility elsewhere in this codebase) - the two new fields are added the same way, not a new dialog.

## Open questions for the implementation plan to resolve

1. Confirm by reading the real current `_update_los_readings` method the exact local variable names in scope at the point Section 5's new code needs them (`lat`/`lon`/`height_m` for the emitter's position, `sut_heading_deg`, the exact existing variable holding the Static/Marine/Ship `else` branch's `reading` object) - this spec's Section 5 code block is written from the summary of that method captured during brainstorming, not a fresh read at plan-writing time, and must be reconciled against the real file before the plan finalizes its exact diff.
2. Confirm `AddEmitterDialog`'s exact current constructor signature and form-building code (read fresh at plan-writing time) before specifying the exact insertion points for the two new fields and the `kind`-instead-of-`display_name` parameter change - and grep every call site (there is one known: `MapPanel._on_emitter_context`) to confirm nothing else constructs this dialog and would need updating too.
3. Confirm `MainWindow`'s scenario-save-to-dict and scenario-load-from-dict glue code's real current structure (read fresh) before specifying the exact lines that add `facing_deg`/`sector_width_deg` to the saved/reconstructed `MapMarker`.
