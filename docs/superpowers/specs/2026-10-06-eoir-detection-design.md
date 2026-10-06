# EOIR (Electro-Optical/Infrared) Detection — Design Spec

## Goal

FlightCore has two detection mechanisms today: a monostatic radar
engine (`fgcore/los/detection.py` — a radar's own transmission
reflecting off a target's RCS, `1/R⁴` falloff, continuous Pd via the
exact Swerling 1/2 closed form) and a one-way RWR system
(`fgcore/los/rwr.py` — a receiver picking up another transmitter's
signal directly, `1/R²` falloff, binary threshold). Both are
fundamentally *radio-frequency* models — power, antennas, wavelength.

EOIR is a genuinely different detection physics: an electro-optical or
infrared sensor doesn't transmit anything and doesn't care about RCS —
it detects a target's own physical visibility or thermal signature,
limited by the target's apparent size at range and by how much of that
signature survives the atmosphere between them. This spec adds that
third, physically distinct detection mechanism, following this
project's own established discipline: use real, independently-verified
formulas, not invented curves, and flag every simplification explicitly
rather than silently baking it in.

This is the fourth sub-project in the STK-feature-research line (after
B1 antenna array geometry, B2 RWR link physics, B3 the RWR scope
widget, all shipped) — a new, independent mechanism, not a continuation
of the RWR decomposition.

## Why these specific formulas (not invented ones)

**Two real, independently-documented EOIR performance models exist in
the literature, and they measure genuinely different things:**

1. **Johnson criteria (resolution-based)** — a target is detected once
   enough of the sensor's resolution elements ("cycles") fall across
   it. This depends on the target's physical size, the range, and the
   sensor's angular resolution — not signal strength at all. Published
   by John Johnson (1958, US Army Night Vision Lab) and still the
   standard reference framework for EO/IR sensor performance
   (confirmed via multiple independent sources, including a 2020s
   "Johnson criteria revisited" paper examining its continued
   validity).
2. **Radiometric/noise-threshold model** — a target's radiant intensity
   falls off with range (inverse-square) and with atmospheric
   attenuation (Bouguer's law, `τ(R) = e^(-βR)`, a standard,
   independently-verified atmospheric-optics relation), compared
   against the sensor's noise floor.

**These are not interchangeable — a real detection needs both to be
true.** A target can be radiometrically bright enough to register a
signal while still being too small/far to *resolve* as anything (a
sub-pixel hot point, not a recognizable shape) — and conversely, a
large target can be geometrically resolvable while its actual
signature is too weak to register above the noise/atmospheric
attenuation at all (a cold, low-contrast target at long range). This
spec models **both as independent gates**, combined with AND —
**explicitly not** a reproduction of the real NVESD "TTP metric" that
production IRST/FLIR performance-prediction software (NVTherm, ACQUIRE)
actually uses internally, since that model's curve-fit coefficients are
proprietary/empirical and not independently verifiable from public
sources — the same "unverifiable coefficients" problem that already
ruled out Shnidman's equation for the radar sub-project. This is an
honest, from-first-principles combination of two separately real,
separately verified formulas, not a claim to the industry-standard
model.

**Johnson N50 value — a real, documented point of literature
disagreement, not silently resolved.** The classic cycle counts for
50% probability are commonly cited as either **1.0** or **0.75**
cycles for the "Detection" discrimination level, depending on source
and decade. This spec uses **1.0** (the more commonly-cited modern
convention) — flagged here, not papered over, exactly the same honesty
standard this project already applies to the real-vs-invented formula
choice.

## Non-goals (explicitly out of scope for this spec)

- **SUT detects emitter** (the reverse direction). This spec builds
  only "emitter detects SUT" — an EOIR-equipped emitter (an IR-guided
  seeker, an optical tracking station) visually/thermally detecting
  the SUT, mirroring B2's own precedent of shipping one direction
  first.
- **Live-weather-linked atmosphere.** v1 uses one fixed, documented
  "standard clear day" visibility constant, not a value tied to the
  Fuel & Weather tab's actual settings.
- **Sensor pointing / field-of-regard.** Assumes the sensor can
  instantly point at the SUT, the same simplification the radar
  sub-project already made for antenna beamwidth.
- **Ground/marine/ship EOIR sensors.** Airborne-only in this spec,
  matching B2's own airborne-only v1 scope for RWR — a static/marine/
  ship EOIR sensor (e.g. a vehicle-mounted thermal tracker) is a
  natural, narrow follow-up, not a redesign.
- **Reproducing the real NVESD TTP metric** (see above) — this is a
  from-first-principles two-gate combination, not that model.

## Architecture

New module: `fgcore/los/eoir.py`. Pure functions, no Qt import, same
pattern as `fgcore/los/detection.py`/`fgcore/los/rwr.py`.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class EoirResult:
    """Combined EOIR detection result for one direction (emitter
    detects SUT). detection_probability is the resolution-gate's own
    continuous Pd(n) - 0.0 whenever the radiometric gate fails,
    regardless of n (a real computed result, same "0.0 is a real
    answer, not a missing one" convention detection.py already uses for
    an occluded monostatic reading)."""
    detected: bool               # detection_probability >= 0.5, the same "detected" threshold convention as a coin-flip Pd
    detection_probability: float # 0.0-1.0
    cycles_resolved: float       # n - how many Johnson cycles actually resolved, for diagnostics/display
    slant_range_km: float
```

### Data flow

1. `check_access_straight_line` (existing, already radio-horizon- and
   true-3D-slant-range-correct) gives terrain visibility and true
   slant range — reused exactly as B2 reuses it. `detected=False`,
   `detection_probability=0.0` immediately if occluded (no sensor sees
   through terrain, EO/IR or otherwise).
2. **Resolution gate**: `GSD_m = slant_range_m * sensor.ifov_rad`;
   `n = target.characteristic_size_m / (2 * GSD_m)`;
   `Pd(n)` via the Johnson sigmoid (exact formula below).
3. **Radiometric gate**: `tau = exp(-beta * slant_range_m)`;
   `signal = target.radiant_intensity_w_per_sr * tau / slant_range_m**2`;
   pass/fail against `sensor.nei_threshold`.
4. `detection_probability = Pd(n)` if the radiometric gate passes, else
   `0.0`.

## Formulas

**Resolution (Johnson criteria):**
```
GSD_m = slant_range_m * ifov_rad
n = characteristic_size_m / (2 * GSD_m)
Pd(n) = (n/n50)^(2.7 + 0.7*(n/n50)) / (1 + (n/n50)^(0.27 + 0.7*(n/n50)))
n50 = 1.0  # see "Why these specific formulas" above for the documented alternative (0.75)
```

> **Correction (added during final whole-branch review):** the formula
> above - copied verbatim from the original web research during
> brainstorming - has mismatched exponents (numerator `2.7+0.7x`,
> denominator `0.27+0.7x`), which was never caught because `Pd(n50)==0.5`
> holds regardless of this mismatch (both sides reduce to `x^1=x` at
> `x=1`). Verified directly: this makes `Pd` exceed 1.0 for any `n>n50`
> and overflow for `n` large enough (a realistic close-range geometry
> reaches it). The implementation uses the SAME exponent on both sides
> instead (the standard logistic-style curve, `Pd = x^E / (1+x^E)`,
> `E = 2.7+0.7x`), computed piecewise to stay overflow-free up to
> `n=infinity`. Kept here for history; see `fgcore/los/eoir.py`'s
> `johnson_pd` for the actual shipped formula.

**Atmospheric transmission (Bouguer's law), with the extinction
coefficient derived from a fixed assumed visibility via Koschmieder's
law (a real, standard, independently-verified atmospheric-optics
relation):**
```
beta = 3.912 / visibility_m          # Koschmieder's law
tau = exp(-beta * slant_range_m)     # Bouguer's law
```
v1 uses a single fixed constant, `DEFAULT_VISIBILITY_M = 23000.0` (23km,
a commonly-cited "standard clear day" reference value) — not
user-configurable or weather-linked (see Non-goals).

**Radiometric threshold:**
```
signal_w_per_m2 = radiant_intensity_w_per_sr * tau / slant_range_m**2
detected_radiometrically = signal_w_per_m2 >= nei_threshold_w_per_m2
```

**Deriving a sensor preset's `ifov_rad`/`nei_threshold_w_per_m2` from
one spec-sheet-style reference point** (mirroring exactly how
`radar_presets.py` derives its `K` constant from `reference_range_km`/
`reference_rcs_m2` — a preset is defined by "detects THIS reference
target at THIS reference range," not raw sensor parameters):
```
ifov_rad = reference_characteristic_size_m / (2 * reference_range_m * n50)
nei_threshold_w_per_m2 = reference_radiant_intensity_w_per_sr / reference_range_m**2
```
(The reference point assumes clear air — `tau=1` — at derivation time,
consistent with how the radar sub-project's own reference range/RCS
pair isn't itself weather-adjusted; atmosphere is applied only when
evaluating an actual live detection, not baked into the preset.)

## Data model

**New `fgcore/los/eoir_presets.py`**, mirroring `radar_presets.py`/
`rcs_presets.py` exactly — plain Python dicts, no new DB table:

```python
from dataclasses import dataclass

@dataclass
class EoirSensorPreset:
    name: str
    reference_range_km: float
    reference_characteristic_size_m: float
    reference_radiant_intensity_w_per_sr: float

EOIR_SENSOR_PRESETS: dict[str, EoirSensorPreset] = {
    "IR search and track": EoirSensorPreset(
        name="IR search and track", reference_range_km=50.0,
        reference_characteristic_size_m=10.0, reference_radiant_intensity_w_per_sr=500.0,
    ),
    "Optical tracking station": EoirSensorPreset(
        name="Optical tracking station", reference_range_km=100.0,
        reference_characteristic_size_m=10.0, reference_radiant_intensity_w_per_sr=500.0,
    ),
}

@dataclass
class EoirSignaturePreset:
    name: str
    characteristic_size_m: float
    radiant_intensity_w_per_sr: float

EOIR_SIGNATURE_PRESETS: dict[str, EoirSignaturePreset] = {
    "Small aircraft": EoirSignaturePreset(name="Small aircraft", characteristic_size_m=8.0, radiant_intensity_w_per_sr=200.0),
    "Large aircraft": EoirSignaturePreset(name="Large aircraft", characteristic_size_m=20.0, radiant_intensity_w_per_sr=600.0),
    "Low-signature": EoirSignaturePreset(name="Low-signature", characteristic_size_m=8.0, radiant_intensity_w_per_sr=60.0),
}
```

(Exact numeric values above are illustrative first-pass figures, the
same "spec-sheet-style, not independently defended as measured"
convention the existing RCS/radar presets already carry — expect
tuning once visually confirmed live, same as every preset in this
project.)

`MapMarker` gains `eoir_sensor_preset_id: str | None = None` (emitter-
side, mirroring `radar_preset_id` exactly — `None` = no EOIR sensor on
this emitter). New `AppSettingsStore` key `sut_eoir_signature_preset_id`
(mirroring `sut_rcs_preset_id`/`sut_radar_preset_id` exactly, same
`self._get(KEY) or DEFAULT` pattern), default `"Large aircraft"`.

## Integration points (UI)

- `fgcore/gui/widgets/add_emitter_dialog.py`: a new "EOIR sensor"
  combo ("None" + preset names), alongside the existing "Radar type"
  combo, defaulting to "None".
- `fgcore/gui/widgets/flightgear_launcher_panel.py`: a new "IR/Visual
  signature" combo next to the existing "Radar profile"/"Transmit
  profile" combos, mirroring their exact wiring pattern (signal,
  setter, fallback-to-first-item-on-unknown-id).
- `fgcore/gui/widgets/emitters_panel.py`: new "EOIR %" column on the
  main Emitters-tab table (airborne-only, "--" for static/marine/ship —
  no sensor array), appended after the existing "Emitter RWR" column
  (preserving every existing column's fixed index, the same convention
  every prior column addition in this file has followed).
- `fgcore/gui/main_window.py`: `_update_los_readings`'s existing 1Hz
  airborne-emitter loop gains one more `check_access_straight_line`-fed
  call (reusing the already-computed terrain reading, not a fourth
  independent terrain check) into a new `fgcore.los.eoir.check_eoir_detection`,
  cached in a new `self._eoir_by_marker_id: dict[int, EoirResult]`,
  cleared/rebuilt the same way the existing RWR dicts already are.

## Known limitations (flagged now, not discovered live and patched later)

- `n50=1.0` is a real but contested literature value (0.75 also
  commonly cited).
- Fixed 23km visibility, not weather-linked.
- No sensor field-of-regard/pointing constraint.
- This is a from-first-principles two-gate combination, not the
  proprietary NVESD TTP model real IRST/FLIR performance software uses.
- "SUT detects emitter" and ground/marine/ship EOIR sensors are both
  natural, narrow follow-ups, not built here.
- All preset numeric values are illustrative first-pass figures.

## Testing approach

No automated test suite in this project — verification is a real,
throwaway Python script (`assert` + a pass marker), matching every
prior spec's pattern. Required cases:

- **Johnson Pd(n)**: `Pd(n50) == 0.5` exactly (the formula's own
  defining property); monotonically increasing in `n`; a target
  resolved at many multiples of `n50` approaches `1.0`; a target far
  below `n50` approaches `0.0`.
- **Atmospheric transmission**: `tau` at `range=0` is `1.0`;
  monotonically decreasing with range; a hand-computed reference value
  at a round visibility/range pair, cross-checked against the
  Koschmieder/Bouguer formulas independently (not just re-running the
  same code).
- **Preset derivation round-trip**: a preset's own
  `reference_range_km`/`reference_characteristic_size_m` should, when
  evaluated through the derived `ifov_rad`, produce `n == n50` exactly
  at that exact reference range (the same "round-trips to the defining
  point" check the radar sub-project's own `K`-constant derivation
  uses) — and the reference radiant intensity should produce a signal
  exactly at `nei_threshold_w_per_m2` at that same reference range, in
  clear air.
- **Combined gate**: a target resolvable (large `n`) but radiometrically
  too dim (fails the NEI threshold) results in `detected=False`,
  `detection_probability=0.0` — not the resolution gate's own nonzero
  `Pd(n)` leaking through. A target bright enough radiometrically but
  too small/far to resolve (`n` well below `n50`) results in a low
  `detection_probability`, not a false "detected" from signal strength
  alone.
- **End-to-end**: a known sensor/signature preset pair, well inside
  both the reference range and a reasonable atmosphere, at a favorable
  aspect, produces a high detection probability; well beyond either
  gate's effective range produces a low one — a real integration check
  against physical intuition, not just isolated unit math.
