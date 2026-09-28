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

**Detection probability from signal-to-noise ratio — the exact
closed-form Swerling Case 1/2 result, not an approximation.** A radar
doesn't detect or not-detect at a hard range cutoff; a target's radar
cross-section (RCS) fluctuates as it changes aspect, and detection is
inherently probabilistic. The Swerling target models are the standard
way to characterize that fluctuation (Case 1/2: an exponentially-
distributed RCS, the standard model for a complex, many-scatterer
target — the conventional choice for an aircraft, as opposed to Case
0/5's non-fluctuating point target). An earlier draft of this spec
named Shnidman's equation (1976) here — the commonly-cited published
tool for relating Pd/Pfa/SNR across all Swerling cases and multi-pulse
integration — but its exact coefficients could not be independently
verified against an authoritative source during implementation
planning (every source found was either paywalled or a non-extractable
scanned PDF), and this project does not ship a formula it can't verify
line-for-line.

Rather than risk an unverifiable set of coefficients, planning found
something better: for the single-pulse case (`pulses_integrated = 1`,
already this sub-project's committed scope — see "Explicitly out of
scope" below), Swerling Case 1/2 detection with a square-law detector
has a genuinely **exact, closed-form** relationship (not an
approximation at all) between detection probability, false-alarm
probability, and SNR:

```
Pd = Pfa ** (1 / (1 + SNR))
```

This falls directly out of the target's RCS being exponentially
distributed (Swerling 1/2's own defining assumption) combined with a
square-law detector against Gaussian noise — the combined signal+noise
power is itself exponentially distributed with mean `(1 + SNR)` relative
to the noise-only mean of 1, so `Pd = P(power > threshold) =
exp(-threshold/(1+SNR)) = [exp(-threshold)]^(1/(1+SNR)) = Pfa^(1/(1+SNR))`
(since `Pfa = exp(-threshold)` by the same noise-only distribution).
This is a standard textbook result (appears in Skolnik's *Introduction
to Radar Systems* and Richards' *Principles of Modern Radar* among
others) — confirmed independently via this derivation and cross-checked
against a published source during planning. It is *more* correct than
Shnidman's own equation would have been for this sub-project's scope,
not a downgrade: Shnidman's value is specifically for approximating
multi-pulse integration and other Swerling cases in one general-purpose
formula, neither of which this sub-project needs.

**Consequence for the architecture**: this formula is directly
invertible both directions (`Pd` from `SNR`, and `SNR` required for a
target `Pd`, algebraically — `SNR = ln(Pfa)/ln(Pd) - 1`), so
`detection.py` needs no bisection or numerical root-finding at all,
simplifying the design described below. Multi-pulse integration
remains explicitly out of scope (see below) — extending to
`pulses_integrated > 1` later is a real, separate piece of work (needing
either Shnidman's equation with independently-verified coefficients, or
the exact multi-pulse Swerling integral), not a trivial parameter bump.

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
  detection.py        # NEW - radar equation + exact Swerling 1/2 Pd formula
  rcs_presets.py       # NEW - built-in aspect-dependent RCS curves
  radar_presets.py     # NEW - built-in radar-type presets
```

### Data flow

1. An `AccessReading` is computed exactly as today (geometry, unchanged).
2. If both sides have a detection configuration (a radar preset on the
   emitter, an RCS preset on the SUT/aircraft), `detection.py` computes:
   - the aspect angle between the target's heading and the line from
     target to emitter,
   - the target's effective RCS at that aspect (interpolated from the
     RCS preset's curve),
   - the received SNR via the free-space radar equation, using the
     emitter's radar preset's derived system constant and the actual
     slant range from the existing `AccessReading`,
   - the detection probability via the exact closed-form Swerling 1/2
     result (`Pd = Pfa ** (1 / (1 + SNR))`), given that SNR and the
     radar preset's Pfa.
3. `AccessReading` gains a new optional field, `detection_probability:
   float | None`. **`None` means exactly one thing: no detection
   configuration exists on one or both sides** (matching how
   `blocking_point` already uses `None` for "not relevant in this
   case"). Whenever a configuration DOES exist, a real number is always
   computed, `0.0` to `1.0` inclusive — including when `visible` is
   `False`: an occluded target's detection probability is trivially
   `0.0` (an actual computed physical result — SNR is effectively zero
   with terrain in the way — not a missing value), so `detection.py`
   short-circuits to `0.0` without running the radar equation at all
   when `visible` is `False`, rather than skipping the field.

### Formulas (implemented in `detection.py`)

**Free-space radar equation, expressed via a derived system constant.**
For a monostatic radar with reference detection range `R_ref` (km) at
reference RCS `σ_ref` (m²), the underlying constant `K` (SI units,
folding in transmit power, gains, wavelength, and losses) satisfies:

```
SNR_ref_required = ln(Pfa_ref) / ln(0.5) - 1   # required SNR for Pd=0.5 at this Pfa (see below)
K = SNR_ref_required * (R_ref_m ** 4) / σ_ref
```

computed once when a radar preset is defined (or a custom one entered),
not per-tick. For any actual target at slant range `R` (m) and aspect-
dependent RCS `σ`:

```
SNR = K * σ / (R ** 4)
```

**Detection probability from SNR — exact, not approximate (see "Why
these specific formulas" above for the full derivation).**

```
Pd = Pfa ** (1 / (1 + SNR))
```

and its algebraic inverse, giving the SNR required to reach a target Pd
at a given Pfa (used above to derive each preset's system constant):

```
SNR_required = ln(Pfa) / ln(Pd) - 1
```

Both are plain closed-form expressions — no bisection, no numerical
root-finding, no iteration. `SNR` here is always a linear ratio (not
dB); `detection.py` never needs a dB representation internally, since
nothing in this sub-project displays raw SNR to the user (only the
final `0-100%` detection probability is shown).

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
- Multiple-pulse integration — the exact `Pd = Pfa**(1/(1+SNR))` formula
  this sub-project uses is specifically the single-pulse (single-look)
  Swerling 1/2 result; extending to multiple integrated pulses later is
  real, separate work (a genuinely different, more involved formula —
  either Shnidman's equation with independently-verified coefficients,
  or the exact multi-pulse Swerling integral), not a parameter bump.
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
- `detection_probability_from_snr`/`required_snr_for_pd` verified by
  round-tripping (they're exact algebraic inverses of each other, so for
  a range of Pd values, computing required SNR then feeding it back
  through the probability formula must recover the same Pd, to within
  floating-point precision) and against hand-computed reference values
  at a few round Pd/Pfa numbers (e.g. Pfa=1e-6, Pd=0.5 → SNR ≈ 18.93
  linear, ≈ 12.77 dB — computed independently during spec-writing and
  checked against physical intuition: this is a realistic real-world
  required-SNR figure for a fluctuating aircraft-sized target).
- Both formulas verified monotonic (Pd strictly increases with SNR;
  required SNR strictly increases with target Pd) across a swept range —
  a real correctness property of the underlying physics, not just a
  coding convention.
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
