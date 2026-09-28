# Radar Detection Engine — Design Spec

## Goal

Today, "can X see Y" in FlightCore means pure geometry: terrain occlusion
plus elevation angle (`fgcore/los/engine.py`'s `AccessReading`), with an
unlimited effective range. `range_km` on an emitter is a cosmetic ring
drawn on the 2D map (`map_view.py:1242`) — it is never consulted by the
actual LOS computation. There is no concept of *detection* anywhere in
the app: a target a million kilometers away, with zero radar cross-
section, at the very edge of a radar's beam, reads exactly the same
"visible: true" as a large aircraft flying directly overhead a search
radar at close range.

This spec adds a real, physically-grounded detection-probability layer
on top of the existing geometric LOS check, using the same formulas
practicing radar engineers actually use — not an invented curve. It is
the first of three sub-projects (this doc's own scope is sub-project 1
only): the core engine plus a Detection % column in the existing LOS
tables. A future 2D map range-ring rework and a 3D Coverage-overlay port
are separate, later specs that consume this engine unchanged.

## Why these specific formulas (not invented ones)

**Detection probability from signal-to-noise ratio — Shnidman's
equation (1976).** A radar doesn't detect or not-detect at a hard range
cutoff; a target's radar cross-section (RCS) fluctuates as it changes
aspect, and detection is inherently probabilistic. The Swerling target
models are the standard way to characterize that fluctuation (Case 1:
scan-to-scan RCS fluctuation, complex/many-scatterer target — the
conventional choice for an aircraft-sized target, as opposed to Case 0's
non-fluctuating point target). Shnidman's equation is specifically the
published closed-form tool for relating detection probability, false-
alarm probability, and required SNR *for Swerling's fluctuating-target
cases* — Albersheim's equation (the other well-known closed-form
formula in this space) is explicitly for the *non*-fluctuating case, and
so doesn't apply once RCS varies with aspect, which this spec's Decision
2 (RCS presets) requires. Both are standard, textbook tools (M.A.
Richards, *Principles of Modern Radar*, ch. 6) implemented in real
engineering software (e.g. MATLAB's Phased Array Toolbox `shnidman`
function) — this is the field's actual practice, not an approximation
of an approximation.

**Radar presets specified the way real spec sheets are — reference
detection range at a reference RCS, not raw RF parameters.** The free-
space radar equation needs transmit power, antenna gain, wavelength,
noise floor, and system losses to compute SNR. Asking a user to enter
five obscure RF numbers per emitter is both unusable and a source of
made-up values with no grounding. Real radars are specified the way
manufacturers actually publish them: *"detects a 1 m² target at 400 km
(at 50% Pd, 1e-6 Pfa)."* Given that one number, this engine inverts the
radar equation once to derive the system's physical constant, then uses
that constant to correctly compute detection probability against a
target of *any* RCS at *any* range — the preset stays meaningful to
someone who has read an actual radar spec sheet, and the physics stays
internally consistent for every subsequent computation.

## Architecture

New module: `fgcore/los/detection.py`. Pure functions, no Cesium/JS
dependency (this sub-project's only UI surface is a Python-rendered
table column) — mirrors `fgcore/los/engine.py`'s own existing style
(pure dataclasses/functions, no I/O).

```
fgcore/los/
  engine.py          # existing - geometric LOS (unchanged)
  detection.py        # NEW - radar equation + Shnidman probability
  rcs_presets.py       # NEW - built-in aspect-dependent RCS curves
  radar_presets.py     # NEW - built-in radar-type presets
```

### Data flow

1. An `AccessReading` is computed exactly as today (geometry, unchanged).
2. If the reading is `visible` and both sides have a detection
   configuration (a radar preset on the emitter, an RCS preset on the
   SUT/aircraft), `detection.py` computes:
   - the aspect angle between the target's heading and the line from
     target to emitter,
   - the target's effective RCS at that aspect (interpolated from the
     RCS preset's curve),
   - the received SNR via the free-space radar equation, using the
     emitter's radar preset's derived system constant and the actual
     slant range from the existing `AccessReading`,
   - the detection probability via Shnidman's equation, given that SNR,
     the radar preset's Pfa, and its Swerling case.
3. `AccessReading` gains a new optional field, `detection_probability:
   float | None` (`None` when either side lacks a detection
   configuration, or when `visible` is `False` — an occluded target has
   0% detection probability by definition, but reported as `None`
   distinguishes "computed and it's exactly 0%" from "not applicable,"
   matching how `blocking_point` already uses `None` for "not relevant
   in this case").
4. If `visible` is `False`, `detection_probability` is `0.0` (not
   `None`) — terrain-blocked is a real, computed zero, distinct from
   "no detection configuration exists to compute one at all" (`None`).

### Formulas (implemented in `detection.py`)

**Free-space radar equation, expressed via a derived system constant.**
For a monostatic radar with reference detection range `R_ref` (km) at
reference RCS `σ_ref` (m²), the underlying constant `K` (SI units,
folding in transmit power, gains, wavelength, and losses) satisfies:

```
SNR_ref_required = shnidman_required_snr(Pd=0.5, Pfa_ref, swerling_case)
K = SNR_ref_required * (R_ref_m ** 4) / σ_ref
```

computed once when a radar preset is defined (or a custom one entered),
not per-tick. For any actual target at slant range `R` (m) and aspect-
dependent RCS `σ`:

```
SNR = K * σ / (R ** 4)
```

**Aspect-dependent RCS lookup.** Each RCS preset is a small table of
`(aspect_deg, rcs_m2)` pairs (aspect 0° = nose-on, 180° = tail-on,
symmetric left/right by construction — no preset needs more than the
0-180° half since real aircraft RCS patterns are approximately
symmetric fore-aft-mirrored). Linear interpolation between the nearest
two table points for any actual aspect angle. Aspect angle itself is
computed from the target's heading (already tracked telemetry for the
SUT; for an emitter target — the emitter-to-emitter detection case —
from that emitter's own heading, already tracked for airborne emitters,
or `None`/omitted for stationary ones, in which case RCS is looked up at
whatever fixed aspect the preset's `0°` entry represents, documented as
a stated simplification) and the true bearing from target to emitter.

**Detection probability.** `shnidman_required_snr(pd, pfa,
swerling_case, pulses_integrated=1)` returns the SNR (dB) needed to
achieve `pd` at `pfa` for the given Swerling case (published closed-form
polynomial approximation — see Shnidman 1976, or M.A. Richards *Principles
of Modern Radar* ch. 6 for the exact coefficients this function
implements). Rather than inverting this analytically for probability
given an actual SNR (Shnidman's own equation runs required-SNR-from-Pd,
not the reverse), `detection.py` solves for Pd from SNR via bisection
against `shnidman_required_snr` itself (monotonic in Pd, so bisection
converges reliably and needs no independent formula) — self-consistent
with the same published equation, no separate curve to validate against.

### New data model fields

`fgcore/mapping/models.py`'s `MapMarker` gains:
```python
radar_preset_id: str | None = None  # None = geometric-LOS-only, no detection modeling
radar_preset_overrides: dict | None = None  # optional per-field overrides on top of the preset
```

A new, app-level (not per-marker) concept for the SUT's own RCS
configuration — `fgcore/los/rcs_presets.py`'s `RcsPreset` plus a new
`AppSettingsStore` key (`sut_rcs_preset_id`, `sut_rcs_overrides`),
mirroring how other SUT-wide settings already persist (e.g. the auto-
start-engine checkbox from session 37). Defaults to a "generic aircraft"
preset so existing sessions get a sane detection computation without any
migration step.

Built-in presets ship as plain Python data (`RCS_PRESETS: dict[str,
RcsPreset]`, `RADAR_PRESETS: dict[str, RadarPreset]` — no new DB tables,
same pattern as `MarkerKind`'s enum-based fixed set) — starting set:

- RCS: "Small fighter" (~5 m² nose-on), "Large aircraft" (~50 m² nose-on),
  "Low-observable" (~0.1 m² nose-on) — each with a full 0-180° aspect
  curve, broadside significantly larger than nose/tail-on in all three
  (a real, well-known aspect-dependence pattern, not a made-up shape).
- Radar: "Long-range search radar" (~400km @ 1m²), "Fire-control radar"
  (~150km @ 1m², narrower implied beam — beamwidth itself is out of
  scope for this sub-project, see below), "Short-range acquisition
  radar" (~50km @ 1m²).

## Integration points (this sub-project only)

**Correction from an earlier draft of this section, caught during
implementation planning (verified directly against the code, not
assumed):** the existing Emitters-tab tables do NOT currently show any
terrain-based line-of-sight result at all. `EmitterReading`/
`CrossReading` (`fgcore/mapping/emitters.py`) are pure geometry (range/
bearing/AOA) computed fresh on every telemetry sample (10Hz) — no
`AccessReading`, no terrain, no `fgcore/los/engine.py` involvement
whatsoever. The only place `AccessReading` (real terrain occlusion)
exists today is a separate, already-throttled path,
`MainWindow._update_los_readings` (1Hz, same throttle as the Cross-
Reference table's own refresh, called from the same tick handler for
the documented reason: real terrain sampling per emitter has no benefit
running faster than a human can read a number) — which feeds only the
3D view's colored LOS lines via `Scene3DBridge.access_updated`, not any
2D table.

The corrected integration, given this:

- `fgcore/los/engine.py`: `AccessReading` gains the new
  `detection_probability` field (data-carrying only — `engine.py` stays
  purely geometric, matching its existing module docstring; nothing in
  this file calls into `detection.py` itself).
- `fgcore/gui/main_window.py`'s `_update_los_readings` (the existing 1Hz
  throttled path) is extended to also call `detection.py` after each
  `AccessReading` it already computes, and cache the resulting
  `detection_probability` values by marker id (SUT-vs-emitter) — keyed
  the same way `self._az_el_masks` already is. Emitter-vs-emitter pairs
  always get `None`: only the SUT has an RCS configuration in this
  sub-project (an emitter has a radar preset, i.e. it can detect, but no
  RCS, i.e. nothing models an emitter itself being detected by another
  emitter — a deliberate scope line, not an oversight; extending this
  later just means giving emitters their own optional RCS preset field
  too, no architecture change).
- `fgcore/gui/widgets/emitters_panel.py`: the SUT-to-emitter table
  (`_TABLE_COLUMNS`) gains a "Detection %" column appended at the end
  (preserving every existing column's fixed index, matching how "Turn
  Radius (ft)" was added previously) — `refresh()` gains a new
  `detection_by_marker_id: dict[int, float | None]` parameter, looked up
  per row by `marker.id`. The Cross-Reference table
  (`_CROSS_READING_COLUMNS`) also gains an appended "Detection %" column
  for interface consistency, always rendered `"—"` in this sub-project
  (per the scope line above) rather than omitted, so a future sub-
  project that adds emitter RCS doesn't need a column-layout change.
- `fgcore/gui/widgets/add_emitter_dialog.py`: a radar-preset picker
  (combo box: "None" + the built-in preset names) added alongside the
  existing range/mast-height fields, defaulting to "None" so existing
  workflows that don't care about this feature are unaffected. Editing
  a custom override's individual numeric fields is out of scope for
  this sub-project's UI (the data model field `radar_preset_overrides`
  exists and is wired through end to end, just not editable from the
  dialog yet) — YAGNI until a real need for it shows up; presets alone
  cover the initial use case.
- SUT RCS preset: a new combo box on `FlightGearLauncherPanel`, right
  next to the existing aircraft picker (`_aircraft_combo`) — the same
  panel that already answers "which airframe," now also answers "what
  does it look like to a radar." Persisted via two new
  `AppSettingsStore` keys (`sut_rcs_preset_id`, `sut_rcs_overrides`),
  mirroring `aircraft_id`'s existing get/set/persist pattern exactly.

## Explicitly out of scope (this sub-project)

- Antenna beamwidth / scan pattern (a radar's real "is the target even
  inside the beam right now" constraint) — presets model total power/
  gain reaching the target via the reference-range shorthand, but do not
  model a limited azimuth/elevation beam cutting off detection outside
  it. Documented as a known simplification; a real gap if a future need
  arises, not an oversight now.
- Multiple-pulse integration (`pulses_integrated` parameter exists in
  `shnidman_required_snr`'s signature for future use, but this sub-
  project always passes `1` — single-look detection, the simplest
  correct case).
- Jamming / electronic countermeasures effects on detection.
- The 2D map range-ring visualization and the 3D Coverage-overlay port
  (both separate, later specs consuming this same engine).
- Any change to the existing purely-geometric `AccessReading.visible`
  computation — detection probability is a new field alongside it, not
  a replacement.

## Testing approach

Following this project's established pattern (no committed test
framework — real, throwaway verification scripts, assert + a pass
marker):
- `shnidman_required_snr` verified against published reference tables
  (Shnidman's own paper, and M.A. Richards' textbook, both publish
  worked example SNR-vs-Pd-vs-Pfa tables for each Swerling case) —
  computed values should match published ones within the tables' own
  stated precision.
- The bisection-based SNR→Pd inversion verified by round-tripping: for a
  range of Pd values, compute required SNR via `shnidman_required_snr`,
  then confirm the inversion recovers the same Pd from that SNR.
- The radar-equation constant derivation verified by round-tripping: a
  preset's own reference range/RCS should compute back to ~50% detection
  probability at that exact range/RCS pair.
- RCS aspect interpolation verified against the preset table's own
  defined points (interpolating exactly at a table point should return
  that exact value) plus a midpoint sanity check.
- End-to-end: a known emitter/RCS-preset pair at a known range/aspect
  should produce a detection probability existing radar-range intuition
  agrees with (e.g. well inside a preset's reference range at a large
  RCS aspect → high probability; well beyond it at a small RCS aspect →
  low probability) — a real integration check, not just unit math.
