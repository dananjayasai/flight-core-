# Radar Detection Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a real, physically-grounded detection-probability layer on top of FlightCore's existing pure-geometric line-of-sight check, and surface it as a "Detection %" column in the Emitters tab's SUT-to-emitter table.

**Architecture:** A new, self-contained `fgcore/los/` module set (`detection.py`, `rcs_presets.py`, `radar_presets.py`) computes detection probability from an exact closed-form Swerling Case 1/2 formula, given a radar preset (on the emitter) and an RCS preset (on the SUT). The existing 1Hz-throttled `MainWindow._update_los_readings` (which already computes real terrain-based `AccessReading`s for the 3D view's colored lines) is extended to also compute and cache detection probability per emitter marker; the Emitters tab's existing table looks up that cache when rendering.

**Tech Stack:** Plain Python (dataclasses, no new dependencies), PySide6 (one new combo box on two existing dialogs/panels), SQLite (two new `map_markers` columns via the existing migration pattern).

**Spec:** `docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md` (as corrected 2026-09-29, twice — once after auditing the actual Emitters-tab code revealed it has no LOS awareness at all today, and once after the exact Shnidman coefficients couldn't be independently verified and were replaced with an exact, verified closed-form result. Read the spec's own inline correction notes for why.)

## Global Constraints

- This project has **no committed automated test suite**. Verification is real, throwaway scripts (assert + a final print of a clear pass marker), run directly with `python` — not a `tests/` directory, not a test framework. Save them to your scratchpad, not the repo.
- **Detection probability formula is exact, not approximate**: `Pd = Pfa ** (1 / (1 + SNR))` (SNR as a linear ratio, not dB), and its algebraic inverse `SNR_required = ln(Pfa) / ln(Pd) - 1`. This is the single-pulse Swerling Case 1/2 result — do not substitute Shnidman's equation, Albersheim's equation, or any other approximation; this exact formula is what the spec settled on after the alternatives were rejected (verifiability and multi-pulse scope reasons — see spec).
- `detection_probability` on `AccessReading` is `None` **only** when a detection configuration (radar preset on the emitter, RCS preset on the SUT) is missing on one or both sides. Whenever both configurations exist, a real number (`0.0` to `1.0`) is always produced — including `0.0` for an occluded (`visible=False`) reading, which is a real computed physical result, not a missing value.
- Detection probability is computed **only for SUT-vs-emitter** readings in this plan. Emitter-vs-emitter readings always get `None` (only the SUT has an RCS configuration) — this is a deliberate, documented scope line from the spec, not an oversight; do not attempt to add emitter RCS in this plan.
- Aspect angle convention: 0° = nose-on (the emitter is directly in the direction the SUT is currently heading — i.e. the SUT is flying straight at it), 180° = tail-on. RCS presets only need a 0-180° curve (left/right symmetric by construction).
- No Cesium/JS changes in this plan — the only UI surface is Python-rendered (a table column, a settings combo, a dialog combo).
- Every new/modified function must have a verification script that actually runs and prints real output before being called done — no "should work," this project's own established discipline.

---

### Task 1: Exact detection-probability formulas

**Files:**
- Create: `fgcore/los/detection.py`

**Interfaces:**
- Produces: `detection_probability_from_snr(snr_linear: float, pfa: float) -> float`, `required_snr_for_pd(pd: float, pfa: float) -> float` — later tasks in this plan import both from this module.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_detection_formulas.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.los.detection import detection_probability_from_snr, required_snr_for_pd

# Case 1: known reference value, computed independently during spec-writing.
# Pfa=1e-6, Pd=0.5 -> SNR (linear) ~= 18.9316 (see spec's Testing approach section)
snr = required_snr_for_pd(pd=0.5, pfa=1e-6)
assert abs(snr - 18.9316) < 0.01, f"expected ~18.9316, got {snr}"
print(f"Case 1: required_snr_for_pd(0.5, 1e-6) = {snr:.4f} matches known reference: OK")

# Case 2: round-trip - feeding the required SNR back through the probability
# formula must recover the original Pd (they are exact algebraic inverses).
for pd_in in (0.1, 0.3, 0.5, 0.7, 0.9, 0.99):
    snr = required_snr_for_pd(pd_in, pfa=1e-6)
    pd_out = detection_probability_from_snr(snr, pfa=1e-6)
    assert abs(pd_out - pd_in) < 1e-9, f"round-trip failed for pd={pd_in}: got {pd_out}"
print("Case 2: round-trip (Pd -> required SNR -> Pd) recovers the original value for 6 Pd values: OK")

# Case 3: monotonicity - Pd must strictly increase with SNR (a real physical
# property, not just a coding convention).
snrs = [0.5, 1.0, 5.0, 10.0, 20.0, 50.0, 100.0]
pds = [detection_probability_from_snr(s, pfa=1e-6) for s in snrs]
assert all(pds[i] < pds[i + 1] for i in range(len(pds) - 1)), f"not monotonic: {pds}"
print(f"Case 3: detection_probability_from_snr is strictly increasing with SNR ({pds}): OK")

# Case 4: monotonicity the other direction - required SNR must strictly
# increase with target Pd (higher confidence needs more signal).
pds_in = [0.1, 0.3, 0.5, 0.7, 0.9, 0.99]
snrs_out = [required_snr_for_pd(p, pfa=1e-6) for p in pds_in]
assert all(snrs_out[i] < snrs_out[i + 1] for i in range(len(snrs_out) - 1)), f"not monotonic: {snrs_out}"
print(f"Case 4: required_snr_for_pd is strictly increasing with Pd ({[f'{s:.2f}' for s in snrs_out]}): OK")

# Case 5: edge behavior - Pfa itself is the "floor" Pd at SNR=0 (no signal at
# all, target is indistinguishable from a false alarm at exactly the noise
# floor - Pd = Pfa**(1/(1+0)) = Pfa**1 = Pfa).
pd_at_zero_snr = detection_probability_from_snr(0.0, pfa=1e-6)
assert abs(pd_at_zero_snr - 1e-6) < 1e-12, f"expected Pd==Pfa at SNR=0, got {pd_at_zero_snr}"
print("Case 5: at SNR=0, Pd equals Pfa exactly (the noise-floor case): OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_detection_formulas.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.detection'`

- [ ] **Step 3: Write the implementation**

`fgcore/los/detection.py`:

```python
"""Radar detection-probability engine - a physically-grounded layer on
top of fgcore.los.engine's pure-geometric line-of-sight check. See
docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md for
the full design, including two rounds of correction after the original
draft assumed things about both the codebase (the Emitters tab having no
LOS awareness) and the physics (Shnidman's equation's exact coefficients
being unverifiable from available sources) that turned out to be wrong.

The core result this module implements is EXACT, not an approximation:
for a Swerling Case 1/2 target (RCS exponentially distributed - the
standard model for a complex, many-scatterer target like an aircraft, as
opposed to Swerling 0/5's non-fluctuating point target) detected by a
single pulse with a square-law detector,

    Pd = Pfa ** (1 / (1 + SNR))                    (SNR is a LINEAR ratio, not dB)

falls directly out of the combined signal+noise power being itself
exponentially distributed with mean (1+SNR) relative to the noise-only
mean of 1: Pd = P(power > threshold) = exp(-threshold/(1+SNR)) =
[exp(-threshold)]**(1/(1+SNR)) = Pfa**(1/(1+SNR)) (since Pfa =
exp(-threshold) by the same noise-only distribution). This is a standard
textbook result (Skolnik's Introduction to Radar Systems; Richards'
Principles of Modern Radar), confirmed via this derivation and
cross-checked against a published source during this plan's own spec
work - not invented, and not an approximation needing verification
against reference tables the way Shnidman's equation would have.

Multi-pulse integration is explicitly out of scope - this formula is
specifically the single-pulse (single-look) case.
"""

import math


def detection_probability_from_snr(snr_linear: float, pfa: float) -> float:
    """Pd = Pfa ** (1 / (1 + SNR)) - see this module's own docstring for
    the derivation. snr_linear is a LINEAR power ratio (not dB) - this
    module never needs a dB representation internally, since nothing
    consuming this displays raw SNR to the user."""
    return pfa ** (1.0 / (1.0 + snr_linear))


def required_snr_for_pd(pd: float, pfa: float) -> float:
    """The algebraic inverse of detection_probability_from_snr: the
    linear SNR needed to achieve detection probability pd at false-alarm
    probability pfa. Derived by taking the log of both sides of
    Pd = Pfa**(1/(1+SNR)):  ln(Pd) = ln(Pfa)/(1+SNR)  =>  SNR = ln(Pfa)/ln(Pd) - 1.
    A closed-form expression - no bisection or numerical root-finding."""
    return math.log(pfa) / math.log(pd) - 1.0
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_detection_formulas.py`
Expected: prints Cases 1-5 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/detection.py
git commit -m "feat: exact closed-form Swerling 1/2 detection-probability formulas"
```

---

### Task 2: Aspect-dependent RCS presets

**Files:**
- Create: `fgcore/los/rcs_presets.py`

**Interfaces:**
- Produces: `RcsPreset` (dataclass: `name: str`, `aspect_curve: list[tuple[float, float]]` — `(aspect_deg, rcs_m2)` pairs sorted by `aspect_deg`, covering `0.0` to `180.0`), `RCS_PRESETS: dict[str, RcsPreset]`, `rcs_at_aspect(preset: RcsPreset, aspect_deg: float) -> float`. Later tasks consume `RCS_PRESETS` and `rcs_at_aspect`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_rcs_presets.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.los.rcs_presets import RCS_PRESETS, rcs_at_aspect

# Case 1: the three built-in presets all exist with sane names.
expected_names = {"Small fighter", "Large aircraft", "Low-observable"}
assert set(RCS_PRESETS.keys()) == expected_names, f"expected {expected_names}, got {set(RCS_PRESETS.keys())}"
print("Case 1: all 3 built-in RCS presets exist: OK")

# Case 2: every preset's curve starts at aspect 0 and ends at aspect 180,
# and is sorted.
for name, preset in RCS_PRESETS.items():
    aspects = [a for a, _ in preset.aspect_curve]
    assert aspects[0] == 0.0, f"{name}: curve must start at aspect 0, got {aspects[0]}"
    assert aspects[-1] == 180.0, f"{name}: curve must end at aspect 180, got {aspects[-1]}"
    assert aspects == sorted(aspects), f"{name}: curve must be sorted by aspect"
print("Case 2: every preset's curve spans exactly 0-180 degrees, sorted: OK")

# Case 3: interpolating exactly AT a table point returns that exact value.
fighter = RCS_PRESETS["Small fighter"]
for aspect, rcs in fighter.aspect_curve:
    result = rcs_at_aspect(fighter, aspect)
    assert abs(result - rcs) < 1e-9, f"at exact table point {aspect}, expected {rcs}, got {result}"
print("Case 3: interpolating exactly at a table point returns that exact value: OK")

# Case 4: a real, known aspect-dependence shape - broadside (90 degrees)
# RCS must be larger than BOTH nose-on (0) and tail-on (180) for every
# preset, matching the well-known real aspect-dependence pattern (an
# aircraft presents much more reflecting surface area side-on).
for name, preset in RCS_PRESETS.items():
    nose_on = rcs_at_aspect(preset, 0.0)
    tail_on = rcs_at_aspect(preset, 180.0)
    broadside = rcs_at_aspect(preset, 90.0)
    assert broadside > nose_on, f"{name}: broadside ({broadside}) should exceed nose-on ({nose_on})"
    assert broadside > tail_on, f"{name}: broadside ({broadside}) should exceed tail-on ({tail_on})"
print("Case 4: every preset shows broadside RCS exceeding nose-on and tail-on: OK")

# Case 5: midpoint interpolation - a point exactly between two table
# entries should return a value strictly between their two RCS values.
result_45 = rcs_at_aspect(fighter, 45.0)
# Find the two table points bracketing 45 degrees.
lower = max((a, r) for a, r in fighter.aspect_curve if a <= 45.0)
upper = min((a, r) for a, r in fighter.aspect_curve if a >= 45.0)
if lower[0] != upper[0]:  # 45 isn't itself an exact table point
    assert min(lower[1], upper[1]) <= result_45 <= max(lower[1], upper[1]), (
        f"interpolated value {result_45} outside bracketing range {lower}-{upper}"
    )
print("Case 5: midpoint interpolation falls within the bracketing table values: OK")

# Case 6: "Low-observable" preset has meaningfully lower RCS than the
# other two at every aspect - the whole point of that preset existing.
low_obs = RCS_PRESETS["Low-observable"]
large = RCS_PRESETS["Large aircraft"]
for aspect in (0.0, 45.0, 90.0, 135.0, 180.0):
    assert rcs_at_aspect(low_obs, aspect) < rcs_at_aspect(large, aspect), (
        f"Low-observable should be smaller than Large aircraft at aspect {aspect}"
    )
print("Case 6: Low-observable preset is smaller than Large aircraft at every checked aspect: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_rcs_presets.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.rcs_presets'`

- [ ] **Step 3: Write the implementation**

`fgcore/los/rcs_presets.py`:

```python
"""Built-in aspect-dependent radar-cross-section (RCS) presets for the
SUT/aircraft side of a detection-probability check. See
docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md's
"RCS source" decision - built-in presets + a future custom override
(the data model already carries an overrides field end to end; a UI to
edit individual numbers is deferred, YAGNI until a real need appears).

Each preset is a small (aspect_deg, rcs_m2) table covering 0 (nose-on)
to 180 (tail-on) degrees - real aircraft RCS patterns are approximately
symmetric left/right, so only this half needs representing; rcs_at_aspect
handles interpolation for any actual aspect angle. The broadside bump
(RCS peaking somewhere around 90 degrees, well above both nose-on and
tail-on) is a real, well-known aspect-dependence pattern - an aircraft
presents far more reflecting surface area side-on than nose- or
tail-on - not an invented shape.
"""

from dataclasses import dataclass


@dataclass
class RcsPreset:
    name: str
    aspect_curve: list[tuple[float, float]]  # (aspect_deg, rcs_m2), sorted, spanning 0-180


RCS_PRESETS: dict[str, RcsPreset] = {
    "Small fighter": RcsPreset(
        name="Small fighter",
        aspect_curve=[
            (0.0, 3.0), (30.0, 4.0), (60.0, 8.0), (90.0, 15.0),
            (120.0, 7.0), (150.0, 5.0), (180.0, 4.0),
        ],
    ),
    "Large aircraft": RcsPreset(
        name="Large aircraft",
        aspect_curve=[
            (0.0, 40.0), (30.0, 55.0), (60.0, 90.0), (90.0, 150.0),
            (120.0, 85.0), (150.0, 60.0), (180.0, 45.0),
        ],
    ),
    "Low-observable": RcsPreset(
        name="Low-observable",
        aspect_curve=[
            (0.0, 0.05), (30.0, 0.08), (60.0, 0.3), (90.0, 1.0),
            (120.0, 0.25), (150.0, 0.1), (180.0, 0.07),
        ],
    ),
}


def rcs_at_aspect(preset: RcsPreset, aspect_deg: float) -> float:
    """Linear interpolation between the two nearest table points for the
    given aspect angle (expected in [0, 180] - the caller is responsible
    for folding a full 0-360 bearing-based aspect into this range, since
    the curve is left/right symmetric by construction)."""
    curve = preset.aspect_curve
    if aspect_deg <= curve[0][0]:
        return curve[0][1]
    if aspect_deg >= curve[-1][0]:
        return curve[-1][1]
    for i in range(len(curve) - 1):
        a0, r0 = curve[i]
        a1, r1 = curve[i + 1]
        if a0 <= aspect_deg <= a1:
            t = (aspect_deg - a0) / (a1 - a0)
            return r0 + t * (r1 - r0)
    return curve[-1][1]  # unreachable given the bounds checks above, kept as a safe fallback
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_rcs_presets.py`
Expected: prints Cases 1-6 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/rcs_presets.py
git commit -m "feat: built-in aspect-dependent RCS presets for detection engine"
```

---

### Task 3: Radar presets + the full detection computation

**Files:**
- Create: `fgcore/los/radar_presets.py`
- Modify: `fgcore/los/detection.py` (append)

**Interfaces:**
- Consumes: `detection_probability_from_snr`, `required_snr_for_pd` (Task 1); `RcsPreset`, `rcs_at_aspect` (Task 2, used by callers, not by this task's own new code directly).
- Produces: `RadarPreset` (dataclass: `name: str`, `reference_range_km: float`, `reference_rcs_m2: float`, `pfa: float`), `RADAR_PRESETS: dict[str, RadarPreset]`, `radar_equation_constant(reference_range_km: float, reference_rcs_m2: float, pfa: float) -> float`, `compute_detection_probability(range_km: float, rcs_m2: float, radar_k: float, pfa: float) -> float`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_radar_presets_and_detection.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.detection import radar_equation_constant, compute_detection_probability

# Case 1: all 3 built-in radar presets exist.
expected_names = {"Long-range search radar", "Fire-control radar", "Short-range acquisition radar"}
assert set(RADAR_PRESETS.keys()) == expected_names, f"expected {expected_names}, got {set(RADAR_PRESETS.keys())}"
print("Case 1: all 3 built-in radar presets exist: OK")

# Case 2: the radar equation constant round-trips - a preset's own
# reference range/RCS pair must compute back to ~50% detection
# probability at that exact range/RCS (since the constant is DERIVED
# from "this range/RCS pair gives 50% Pd").
for name, preset in RADAR_PRESETS.items():
    k = radar_equation_constant(preset.reference_range_km, preset.reference_rcs_m2, preset.pfa)
    pd_at_reference = compute_detection_probability(
        preset.reference_range_km, preset.reference_rcs_m2, k, preset.pfa
    )
    assert abs(pd_at_reference - 0.5) < 1e-9, f"{name}: expected ~50% Pd at reference range/RCS, got {pd_at_reference}"
print("Case 2: every preset's own reference range/RCS computes back to exactly 50% Pd: OK")

# Case 3: monotonic with range - closer is always at least as detectable
# as farther, for the same RCS.
long_range = RADAR_PRESETS["Long-range search radar"]
k = radar_equation_constant(long_range.reference_range_km, long_range.reference_rcs_m2, long_range.pfa)
ranges_km = [10.0, 50.0, 100.0, 200.0, 400.0, 800.0]
pds = [compute_detection_probability(r, long_range.reference_rcs_m2, k, long_range.pfa) for r in ranges_km]
assert all(pds[i] > pds[i + 1] for i in range(len(pds) - 1)), f"not monotonically decreasing with range: {pds}"
print(f"Case 3: detection probability strictly decreases with range ({[f'{p:.3f}' for p in pds]}): OK")

# Case 4: monotonic with RCS - a bigger target is always at least as
# detectable as a smaller one, at the same range.
rcs_values = [0.1, 1.0, 5.0, 20.0, 100.0]
pds_by_rcs = [compute_detection_probability(long_range.reference_range_km, r, k, long_range.pfa) for r in rcs_values]
assert all(pds_by_rcs[i] < pds_by_rcs[i + 1] for i in range(len(pds_by_rcs) - 1)), (
    f"not monotonically increasing with RCS: {pds_by_rcs}"
)
print(f"Case 4: detection probability strictly increases with RCS ({[f'{p:.3f}' for p in pds_by_rcs]}): OK")

# Case 5: real intuition check - well inside the reference range at the
# reference RCS or larger gives high detection probability; well beyond
# it at a small RCS gives low detection probability.
close_and_big = compute_detection_probability(long_range.reference_range_km * 0.25, long_range.reference_rcs_m2 * 5, k, long_range.pfa)
far_and_small = compute_detection_probability(long_range.reference_range_km * 3.0, long_range.reference_rcs_m2 * 0.1, k, long_range.pfa)
assert close_and_big > 0.9, f"expected high Pd close+big, got {close_and_big}"
assert far_and_small < 0.1, f"expected low Pd far+small, got {far_and_small}"
print(f"Case 5: close+large-RCS gives high Pd ({close_and_big:.3f}), far+small-RCS gives low Pd ({far_and_small:.3f}): OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_radar_presets_and_detection.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.radar_presets'`

- [ ] **Step 3: Write the implementation**

`fgcore/los/radar_presets.py`:

```python
"""Built-in radar-type presets for the emitter side of a detection-
probability check. Specified the way real spec sheets are - "detects a
1 m^2 target at X km" - rather than raw transmit power/antenna gain/
frequency, which would need obscure RF numbers with no real grounding.
See docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md's
"Radar presets" decision for the full rationale.

reference_range_km/reference_rcs_m2 are the manufacturer-style spec
("detects THIS RCS at THIS range"), assumed to describe 50% detection
probability at the given pfa (a standard convention for how such specs
are usually quoted) - fgcore.los.detection.radar_equation_constant
inverts this into the underlying physical constant.
"""

from dataclasses import dataclass


@dataclass
class RadarPreset:
    name: str
    reference_range_km: float
    reference_rcs_m2: float
    pfa: float  # false-alarm probability this reference range/RCS pair is specified at


RADAR_PRESETS: dict[str, RadarPreset] = {
    "Long-range search radar": RadarPreset(
        name="Long-range search radar", reference_range_km=400.0, reference_rcs_m2=1.0, pfa=1e-6,
    ),
    "Fire-control radar": RadarPreset(
        name="Fire-control radar", reference_range_km=150.0, reference_rcs_m2=1.0, pfa=1e-6,
    ),
    "Short-range acquisition radar": RadarPreset(
        name="Short-range acquisition radar", reference_range_km=50.0, reference_rcs_m2=1.0, pfa=1e-6,
    ),
}
```

Append to `fgcore/los/detection.py`:

```python


def radar_equation_constant(reference_range_km: float, reference_rcs_m2: float, pfa: float) -> float:
    """Derives the radar system's own physical constant K (folding in
    transmit power, antenna gain, wavelength, and losses - see this
    module's own docstring / the spec's "Radar presets" section for why
    this is inverted from a spec-sheet-style reference range/RCS instead
    of asking for those raw RF parameters directly) from a "detects
    reference_rcs_m2 at reference_range_km" spec, assumed to describe
    50% detection probability at the given pfa - a standard convention
    for how such specs are quoted.

    Free-space radar equation: SNR = K * RCS / range_m**4. At the
    reference point, SNR must equal exactly the SNR required for 50% Pd
    at this pfa (required_snr_for_pd), so:
        required_snr_for_pd(0.5, pfa) = K * reference_rcs_m2 / reference_range_m**4
        K = required_snr_for_pd(0.5, pfa) * reference_range_m**4 / reference_rcs_m2
    """
    reference_range_m = reference_range_km * 1000.0
    snr_ref_required = required_snr_for_pd(0.5, pfa)
    return snr_ref_required * (reference_range_m ** 4) / reference_rcs_m2


def compute_detection_probability(range_km: float, rcs_m2: float, radar_k: float, pfa: float) -> float:
    """The actual per-check detection probability: applies the free-
    space radar equation (SNR = K * RCS / range_m**4) using the given
    radar's own derived constant, then converts that SNR to a detection
    probability via detection_probability_from_snr. range_km == 0 would
    divide by zero (physically meaningless - a target can't be exactly
    co-located with the radar) and is not expected to occur given real
    slant ranges; callers pass an actual computed AccessReading range."""
    range_m = range_km * 1000.0
    snr = radar_k * rcs_m2 / (range_m ** 4)
    return detection_probability_from_snr(snr, pfa)
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_radar_presets_and_detection.py`
Expected: prints Cases 1-5 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/radar_presets.py fgcore/los/detection.py
git commit -m "feat: built-in radar presets + free-space radar equation (detection engine)"
```

---

### Task 4: AccessReading gains the detection_probability field

**Files:**
- Modify: `fgcore/los/engine.py:39-50` (the `AccessReading` dataclass)

**Interfaces:**
- Produces: `AccessReading.detection_probability: float | None` (new field, default `None`). This task only adds the field — nothing in `engine.py` computes it; that happens in Task 7 (`main_window.py`), matching `engine.py`'s existing purely-geometric responsibility.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_access_reading_detection_field.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.los.engine import AccessReading

# Case 1: the field exists and defaults to None (existing call sites
# throughout the codebase construct AccessReading without this field -
# they must keep working unchanged).
reading = AccessReading(visible=True, elevation_deg=5.0, azimuth_deg=90.0, slant_range_km=10.0)
assert reading.detection_probability is None
print("Case 1: detection_probability defaults to None, existing construction still works: OK")

# Case 2: it can be set explicitly (a real number, including 0.0).
reading2 = AccessReading(
    visible=False, elevation_deg=-2.0, azimuth_deg=180.0, slant_range_km=25.0,
    blocking_point=(1.0, 2.0), detection_probability=0.0,
)
assert reading2.detection_probability == 0.0
print("Case 2: detection_probability can be explicitly set, including 0.0: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_access_reading_detection_field.py`
Expected: `TypeError: AccessReading.__init__() got an unexpected keyword argument 'detection_probability'`

- [ ] **Step 3: Write the implementation**

In `fgcore/los/engine.py`, change:

```python
@dataclass
class AccessReading:
    """Mirrors STK's own Azimuth-Elevation-Range (AER) access report shape
    (see architecture.md) - visible/occluded, the actual geometry, and
    (only when occluded) the point along the path where terrain blocks
    the line."""

    visible: bool
    elevation_deg: float
    azimuth_deg: float
    slant_range_km: float
    blocking_point: tuple[float, float] | None = None  # (lat, lon)
```

to:

```python
@dataclass
class AccessReading:
    """Mirrors STK's own Azimuth-Elevation-Range (AER) access report shape
    (see architecture.md) - visible/occluded, the actual geometry, and
    (only when occluded) the point along the path where terrain blocks
    the line."""

    visible: bool
    elevation_deg: float
    azimuth_deg: float
    slant_range_km: float
    blocking_point: tuple[float, float] | None = None  # (lat, lon)
    # Detection-probability layer (fgcore.los.detection) - None means no
    # detection configuration exists on one or both sides (this module
    # itself never sets this; it stays purely geometric - see
    # docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md).
    # A real 0.0-1.0 value, including 0.0 for an occluded reading, means
    # a configuration DOES exist and a real result was computed.
    detection_probability: float | None = None
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_access_reading_detection_field.py`
Expected: prints Cases 1-2 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/engine.py
git commit -m "feat: AccessReading gains detection_probability field"
```

---

### Task 5: MapMarker + database schema for radar presets

**Files:**
- Modify: `fgcore/mapping/models.py:43-55` (`MapMarker`)
- Modify: `fgcore/flightlog/database.py` (`_migrate`, `insert_marker`, `insert_markers`, `list_markers`)
- Modify: `fgcore/mapping/marker_store.py` (`MarkerStore.load_all`, `.add`, `.add_many`)

**Interfaces:**
- Produces: `MapMarker.radar_preset_id: str | None`, `MapMarker.radar_preset_overrides: dict | None` (new fields). `radar_preset_overrides` is stored in the database as a JSON text column (`None` stored as SQL `NULL`, a dict stored as its JSON string) - this task only wires it through end to end; no UI edits it yet (Task 9 only adds a preset-name picker, not an overrides editor - see spec's explicit scope line on this).

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_marker_radar_preset_persistence.py`:

```python
import os
import sys
import tempfile

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from fgcore.mapping.marker_store import MarkerStore
from fgcore.mapping.models import MapMarker, MarkerKind

tmp_path = tempfile.mktemp(suffix=".db")
store = MarkerStore(tmp_path)

# Case 1: a marker with a radar preset set persists and reloads correctly.
marker = MapMarker(
    kind=MarkerKind.EMITTER_STATIC, name="test-emitter", lat=28.6, lon=77.1,
    range_km=50.0, mast_height_agl_m=10.0,
    radar_preset_id="Long-range search radar",
    radar_preset_overrides={"pfa": 1e-5},
)
added = store.add(marker)
assert added.id is not None
store.close()

store2 = MarkerStore(tmp_path)
reloaded = store2.load_all()
assert len(reloaded) == 1
assert reloaded[0].radar_preset_id == "Long-range search radar"
assert reloaded[0].radar_preset_overrides == {"pfa": 1e-5}
print("Case 1: a marker with a radar preset + overrides persists and reloads correctly: OK")

# Case 2: a marker with NO radar preset (the default, existing-workflow
# case) persists and reloads as None, not a crash or a stray value.
plain_marker = MapMarker(kind=MarkerKind.EMITTER_MARINE, name="plain", lat=1.0, lon=2.0)
store2.add(plain_marker)
store2.close()

store3 = MarkerStore(tmp_path)
reloaded3 = store3.load_all()
plain_reloaded = [m for m in reloaded3 if m.name == "plain"][0]
assert plain_reloaded.radar_preset_id is None
assert plain_reloaded.radar_preset_overrides is None
print("Case 2: a marker with no radar preset reloads as None (existing workflows unaffected): OK")

store3.close()
os.remove(tmp_path)
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_marker_radar_preset_persistence.py`
Expected: `TypeError: MapMarker.__init__() got an unexpected keyword argument 'radar_preset_id'`

- [ ] **Step 3: Write the implementation**

In `fgcore/mapping/models.py`, find the `MapMarker` dataclass (fields: `kind`, `name`, `lat`, `lon`, `range_km`, `mast_height_agl_m`, `id`) and add two new fields after `mast_height_agl_m` (before `id`, to match this file's existing "id last" convention):

```python
    radar_preset_id: str | None = None
    """Which fgcore.los.radar_presets.RADAR_PRESETS entry this emitter
    uses as a detector - None means no detection modeling (geometric LOS
    only), the default for backward compatibility with markers placed
    before this field existed."""
    radar_preset_overrides: dict | None = None
    """Optional per-field overrides on top of the named preset - stored
    but not yet editable from any dialog (see this plan's Task 9 - a
    custom-parameter editing UI is deferred, YAGNI until a real need
    shows up)."""
```

In `fgcore/flightlog/database.py`'s `_migrate` function, add after the existing `mast_height_agl_m` migration block:

```python
    # radar_preset_id/radar_preset_overrides: an emitter's detection-
    # engine configuration (fgcore.los.radar_presets) - None means no
    # detection modeling, same backward-compatible default as
    # mast_height_agl_m above. radar_preset_overrides is stored as a
    # JSON text blob (NULL when there are no overrides) rather than
    # separate columns per possible override field, since the override
    # set is open-ended and this avoids a schema migration every time a
    # new overridable field is added to RadarPreset.
    if "radar_preset_id" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN radar_preset_id TEXT")
    if "radar_preset_overrides" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN radar_preset_overrides TEXT")
```

Add `import json` at the top of `fgcore/flightlog/database.py` if not already present.

Change `insert_marker`:

```python
def insert_marker(
    conn: sqlite3.Connection,
    kind: str,
    name: str,
    lat: float,
    lon: float,
    range_km: float | None,
    mast_height_agl_m: float | None = None,
    radar_preset_id: str | None = None,
    radar_preset_overrides: dict | None = None,
) -> int:
    overrides_json = json.dumps(radar_preset_overrides) if radar_preset_overrides is not None else None
    cur = conn.execute(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (kind, name, lat, lon, range_km, mast_height_agl_m, radar_preset_id, overrides_json),
    )
    conn.commit()
    return cur.lastrowid
```

Change `insert_markers` (bulk insert - leave its existing tuple-shape callers, like airport preloading, working by keeping the new fields optional-at-the-end; airport markers never set a radar preset, so this only needs the schema+SQL updated, not every caller):

```python
def insert_markers(
    conn: sqlite3.Connection,
    rows: list[tuple[str, str, float, float, float | None, float | None]],
) -> None:
    """Bulk insert of (kind, name, lat, lon, range_km, mast_height_agl_m)
    tuples in one transaction - radar_preset_id/radar_preset_overrides
    are always NULL through this path (used for preloading airport
    markers, which never have a radar preset).

    insert_marker()'s per-call commit() would mean thousands of
    individual transactions.
    """
    if not rows:
        return
    conn.executemany(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m) VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
```

(No change needed to `insert_markers`'s SQL/signature beyond what's already there — leaving this function's existing 6-column INSERT alone, since its only caller preloads airports with no radar preset. Do not add the two new columns to this function; only `insert_marker` needs them for now.)

Change `list_markers`:

```python
def list_markers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides FROM map_markers ORDER BY id"
    ).fetchall()
```

In `fgcore/mapping/marker_store.py`, change `load_all`:

```python
    def load_all(self) -> list[MapMarker]:
        rows = database.list_markers(self._conn)
        return [
            MapMarker(
                id=row["id"],
                kind=MarkerKind(row["kind"]),
                name=row["name"],
                lat=row["lat"],
                lon=row["lon"],
                range_km=row["range_km"],
                mast_height_agl_m=row["mast_height_agl_m"],
                radar_preset_id=row["radar_preset_id"],
                radar_preset_overrides=json.loads(row["radar_preset_overrides"]) if row["radar_preset_overrides"] else None,
            )
            for row in rows
        ]
```

Add `import json` at the top of `fgcore/mapping/marker_store.py` if not already present.

Change `add`:

```python
    def add(self, marker: MapMarker) -> MapMarker:
        marker_id = database.insert_marker(
            self._conn, marker.kind.value, marker.name, marker.lat, marker.lon,
            marker.range_km, marker.mast_height_agl_m,
            marker.radar_preset_id, marker.radar_preset_overrides,
        )
        marker.id = marker_id
        return marker
```

`add_many` stays unchanged (it only ever preloads airport markers, which never have a radar preset — matching `insert_markers`'s own unchanged 6-column shape above).

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_marker_radar_preset_persistence.py`
Expected: prints Cases 1-2 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/mapping/models.py fgcore/flightlog/database.py fgcore/mapping/marker_store.py
git commit -m "feat: persist emitter radar-preset configuration (MapMarker + DB schema)"
```

---

### Task 6: SUT RCS preset settings

**Files:**
- Modify: `fgcore/settings_store.py`

**Interfaces:**
- Produces: `AppSettingsStore.get_sut_rcs_preset_id() -> str`, `AppSettingsStore.set_sut_rcs_preset_id(preset_id: str) -> None`, `AppSettingsStore.get_sut_rcs_overrides() -> dict | None`, `AppSettingsStore.set_sut_rcs_overrides(overrides: dict | None) -> None`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_sut_rcs_settings.py`:

```python
import os
import sys
import tempfile

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from fgcore.settings_store import AppSettingsStore

tmp_path = tempfile.mktemp(suffix=".db")
store = AppSettingsStore(tmp_path)

# Case 1: default preset id, before anything is set - a sane out-of-the-box
# value (a real preset name from RCS_PRESETS), not an empty string.
default_id = store.get_sut_rcs_preset_id()
assert default_id == "Large aircraft", f"expected 'Large aircraft' default, got {default_id!r}"
print(f"Case 1: default SUT RCS preset is '{default_id}': OK")

# Case 2: set/get round trip for the preset id.
store.set_sut_rcs_preset_id("Small fighter")
assert store.get_sut_rcs_preset_id() == "Small fighter"
print("Case 2: set_sut_rcs_preset_id/get_sut_rcs_preset_id round trip: OK")

# Case 3: overrides default to None, then round-trip once set.
assert store.get_sut_rcs_overrides() is None
store.set_sut_rcs_overrides({"pfa": 1e-5})
assert store.get_sut_rcs_overrides() == {"pfa": 1e-5}
print("Case 3: SUT RCS overrides default to None, round-trip once set: OK")

# Case 4: clearing overrides back to None works.
store.set_sut_rcs_overrides(None)
assert store.get_sut_rcs_overrides() is None
print("Case 4: SUT RCS overrides can be cleared back to None: OK")

os.remove(tmp_path)
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_sut_rcs_settings.py`
Expected: `AttributeError: 'AppSettingsStore' object has no attribute 'get_sut_rcs_preset_id'`

- [ ] **Step 3: Write the implementation**

In `fgcore/settings_store.py`, add near the other key constants (after `_AUTO_START_ENGINE_ENABLED_KEY`):

```python
_SUT_RCS_PRESET_ID_KEY = "sut_rcs_preset_id"
_SUT_RCS_OVERRIDES_KEY = "sut_rcs_overrides"
# fgcore.los.rcs_presets.RCS_PRESETS' own "typical aircraft, nothing
# stealthy or unusually small" middle-ground preset - a reasonable
# out-of-the-box default that doesn't silently make every SUT look
# artificially hard or easy to detect before the user has picked
# anything.
DEFAULT_SUT_RCS_PRESET_ID = "Large aircraft"
```

Add near the other get/set method pairs (after `set_auto_start_engine_enabled`):

```python
    def get_sut_rcs_preset_id(self) -> str:
        """Which fgcore.los.rcs_presets.RCS_PRESETS entry represents the
        SUT/aircraft's own radar cross-section, for the detection-
        probability engine (fgcore.los.detection) - set alongside
        aircraft selection on FlightGearLauncherPanel, since both answer
        "what airframe is this" from two different angles (which one to
        launch, vs. what it looks like to a radar)."""
        return self._get(_SUT_RCS_PRESET_ID_KEY) or DEFAULT_SUT_RCS_PRESET_ID

    def set_sut_rcs_preset_id(self, preset_id: str) -> None:
        self._set(_SUT_RCS_PRESET_ID_KEY, preset_id)

    def get_sut_rcs_overrides(self) -> dict | None:
        """Optional per-field overrides on top of the named RCS preset -
        stored but not yet editable from any dialog (same deferred-UI
        scope line as MapMarker.radar_preset_overrides)."""
        raw = self._get(_SUT_RCS_OVERRIDES_KEY)
        return json.loads(raw) if raw else None

    def set_sut_rcs_overrides(self, overrides: dict | None) -> None:
        self._set(_SUT_RCS_OVERRIDES_KEY, json.dumps(overrides) if overrides is not None else "")
```

Add `import json` at the top of `fgcore/settings_store.py` if not already present.

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_sut_rcs_settings.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/settings_store.py
git commit -m "feat: persist SUT RCS preset selection (AppSettingsStore)"
```

---

### Task 7: Wire detection computation into the existing throttled LOS path

**Files:**
- Modify: `fgcore/gui/main_window.py`

**Interfaces:**
- Consumes: `detection.py`'s `compute_detection_probability`/`radar_equation_constant` (Tasks 1+3), `rcs_presets.py`'s `RCS_PRESETS`/`rcs_at_aspect` (Task 2), `radar_presets.py`'s `RADAR_PRESETS` (Task 3), `MapMarker.radar_preset_id` (Task 5), `AppSettingsStore.get_sut_rcs_preset_id` (Task 6), `angle_diff_deg`/`initial_bearing_deg` (already imported in this file).
- Produces: `MainWindow._sut_detection_by_marker_id: dict[int, float | None]` (a new instance attribute, populated by `_update_los_readings`) — Task 8 reads this to render the new table column.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_detection_wiring.py`. This drives the real `MainWindow` offscreen against a temporary database and a real terrain-covered point (the Delhi validation patch, same as this project's other 3D/terrain tests), placing one static emitter with a radar preset and setting a SUT RCS preset, then confirms a real detection probability appears in the new cache after the throttled update runs.

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

tmp_db = Path(tempfile.mktemp(suffix=".sqlite3"))
import fgcore.gui.main_window as mw
mw.DB_PATH = tmp_db

window = mw.MainWindow()

# Place a static emitter with a radar preset near the Delhi validation
# patch (the only place this project's own terrain data actually covers -
# same point used throughout Stage 1c/1d/2's own tests).
from fgcore.mapping.models import MapMarker, MarkerKind
marker = window._marker_store.add(
    MapMarker(
        kind=MarkerKind.EMITTER_STATIC, name="test-radar", lat=28.6, lon=77.1,
        range_km=50.0, mast_height_agl_m=10.0, radar_preset_id="Long-range search radar",
    )
)
window._emitter_markers = [marker]

# SUT is close by and well above local terrain (~200-260m, per this
# project's own established real-terrain figures), flying toward the
# emitter (heading pointed roughly at it) - a real, physically sane
# scenario, not an edge case.
window._last_aircraft_position = (28.62, 77.1)
window._last_aircraft_altitude_ft = 3000.0
window._last_aircraft_heading_deg = 180.0  # roughly south, toward the emitter at 28.6

window._settings_store.set_sut_rcs_preset_id("Large aircraft")

window._update_los_readings()

result = window._sut_detection_by_marker_id.get(marker.id)
assert result is not None, "expected a real detection probability, got None (missing configuration?)"
assert 0.0 <= result <= 1.0, f"expected a probability in [0,1], got {result}"
print(f"Case 1: a configured emitter + SUT produces a real detection probability ({result:.4f}): OK")

# Case 2: an emitter with NO radar preset gets None in the cache (no
# detection configuration on that side).
marker_no_preset = window._marker_store.add(
    MapMarker(kind=MarkerKind.EMITTER_STATIC, name="no-preset", lat=28.61, lon=77.1)
)
window._emitter_markers = [marker, marker_no_preset]
window._update_los_readings()
assert window._sut_detection_by_marker_id.get(marker_no_preset.id) is None
print("Case 2: an emitter with no radar preset gets None (no detection configuration): OK")

window.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_detection_wiring.py`
Expected: `AttributeError: 'MainWindow' object has no attribute '_sut_detection_by_marker_id'` (or a similar early failure — `_update_los_readings` doesn't populate any such cache yet)

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/main_window.py`, add these imports near the existing `fgcore.los.engine` import (line 90):

```python
from fgcore.los.detection import compute_detection_probability, radar_equation_constant
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RCS_PRESETS, rcs_at_aspect
```

Track the SUT's heading, alongside the other `_last_aircraft_*` fields it already tracks. First, in the connection-reset block (around line 1333-1338, alongside `self._last_aircraft_position = None` etc.), add:

```python
        self._last_aircraft_heading_deg = None
```

Then in `_on_sample` (around line 1364-1368, alongside the other `self._last_aircraft_*` assignments), add:

```python
        self._last_aircraft_heading_deg = sample.heading_deg
```

Also initialize `self._sut_detection_by_marker_id: dict[int, float | None] = {}` and cache the derived radar-equation constants per preset (computed once, not per-tick — same reasoning as `self._az_el_masks`) wherever `self._az_el_masks = {}` is currently initialized in `__init__` — search for that exact line and add both new lines immediately after it:

```python
        self._sut_detection_by_marker_id: dict[int, float | None] = {}
        self._radar_constant_cache: dict[str, float] = {}
```

Add a new helper method right before `_update_los_readings` (i.e. immediately after `_emitter_lat_lon_height_m`, which ends around line 2423):

```python
    def _radar_constant_for_preset(self, preset_name: str) -> float:
        """Cached per-preset radar-equation constant (fgcore.los.detection.
        radar_equation_constant) - derived once per distinct preset name,
        not recomputed on every detection check, matching this class's
        existing self._az_el_masks caching discipline for the same
        "expensive once, cheap forever after" reasoning."""
        if preset_name not in self._radar_constant_cache:
            preset = RADAR_PRESETS[preset_name]
            self._radar_constant_cache[preset_name] = radar_equation_constant(
                preset.reference_range_km, preset.reference_rcs_m2, preset.pfa
            )
        return self._radar_constant_cache[preset_name]

    def _compute_sut_detection_probability(
        self, marker: MapMarker, reading: "AccessReading", sut_lat: float, sut_lon: float, emitter_lat: float, emitter_lon: float,
    ) -> float | None:
        """Detection probability for one SUT-vs-emitter reading - None if
        either side lacks a detection configuration (the emitter has no
        radar_preset_id, matching MapMarker's own "None = geometric-LOS-
        only" convention). An occluded (visible=False) reading is a real
        computed 0.0, not None - see AccessReading.detection_probability's
        own docstring for why (this is fgcore/los/engine.py:39-50's newest
        field)."""
        if marker.radar_preset_id is None:
            return None
        if not reading.visible:
            return 0.0
        rcs_preset_id = self._settings_store.get_sut_rcs_preset_id()
        rcs_preset = RCS_PRESETS[rcs_preset_id]
        bearing_sut_to_emitter = initial_bearing_deg(sut_lat, sut_lon, emitter_lat, emitter_lon)
        heading = self._last_aircraft_heading_deg if self._last_aircraft_heading_deg is not None else bearing_sut_to_emitter
        aspect_deg = abs(angle_diff_deg(heading, bearing_sut_to_emitter))
        rcs_m2 = rcs_at_aspect(rcs_preset, aspect_deg)
        radar_k = self._radar_constant_for_preset(marker.radar_preset_id)
        radar_preset = RADAR_PRESETS[marker.radar_preset_id]
        return compute_detection_probability(reading.slant_range_km, rcs_m2, radar_k, radar_preset.pfa)
```

Then modify `_update_los_readings`'s SUT-vs-emitter loop (the `if self._last_aircraft_position is not None...` block) to also populate the new cache. Change:

```python
        if self._last_aircraft_position is not None and self._last_aircraft_altitude_ft is not None:
            sut_lat, sut_lon = self._last_aircraft_position
            sut_height_m = self._last_aircraft_altitude_ft * 0.3048
            for marker in self._emitter_markers:
                if marker.id is None:
                    continue
                pos = self._emitter_lat_lon_height_m(marker, elevation_grid)
                if pos is None:
                    continue
                lat, lon, height_m = pos
                if marker.kind is MarkerKind.EMITTER_AIRBORNE:
                    reading = check_access_straight_line(sut_lat, sut_lon, sut_height_m, lat, lon, height_m, elevation_grid)
                else:
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
                self._scene3d_panel.bridge.access_updated.emit(
                    "sut", f"emitter_{marker.id}", reading.visible, reading.elevation_deg,
                    reading.azimuth_deg, reading.slant_range_km,
                )
```

to:

```python
        if self._last_aircraft_position is not None and self._last_aircraft_altitude_ft is not None:
            sut_lat, sut_lon = self._last_aircraft_position
            sut_height_m = self._last_aircraft_altitude_ft * 0.3048
            for marker in self._emitter_markers:
                if marker.id is None:
                    continue
                pos = self._emitter_lat_lon_height_m(marker, elevation_grid)
                if pos is None:
                    continue
                lat, lon, height_m = pos
                if marker.kind is MarkerKind.EMITTER_AIRBORNE:
                    reading = check_access_straight_line(sut_lat, sut_lon, sut_height_m, lat, lon, height_m, elevation_grid)
                else:
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
                detection_prob = self._compute_sut_detection_probability(
                    marker, reading, sut_lat, sut_lon, lat, lon
                )
                reading.detection_probability = detection_prob
                self._sut_detection_by_marker_id[marker.id] = detection_prob
                self._scene3d_panel.bridge.access_updated.emit(
                    "sut", f"emitter_{marker.id}", reading.visible, reading.elevation_deg,
                    reading.azimuth_deg, reading.slant_range_km,
                )
```

(The emitter-vs-emitter loop below this is intentionally left unchanged — per the spec's scope line, those pairs never get a detection probability in this plan.)

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_detection_wiring.py`
Expected: prints Cases 1-2 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat: wire detection-probability computation into the existing 1Hz LOS path"
```

---

### Task 8: Detection % column in the Emitters tab

**Files:**
- Modify: `fgcore/gui/widgets/emitters_panel.py` (`_TABLE_COLUMNS`, `_CROSS_READING_COLUMNS`, `refresh`, `refresh_cross_readings`)
- Modify: `fgcore/gui/main_window.py` (the `_emitters_panel.refresh(...)` call site in `_on_sample`, and the Cross-Reference table refresh call site)

**Interfaces:**
- Consumes: `MainWindow._sut_detection_by_marker_id` (Task 7).
- Produces: a new rendered "Detection %" column in both Emitters-tab tables.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_detection_column.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.emitters_panel import EmittersPanel, _TABLE_COLUMNS, _CROSS_READING_COLUMNS
from fgcore.mapping.emitters import EmitterReading, CrossReading
from fgcore.mapping.models import MapMarker, MarkerKind

# Case 1: "Detection %" is the last column in both tables (appended, per
# the plan's "preserve every existing column's fixed index" rule).
assert _TABLE_COLUMNS[-1] == "Detection %", f"expected 'Detection %' last, got {_TABLE_COLUMNS[-1]}"
assert _CROSS_READING_COLUMNS[-1] == "Detection %", f"expected 'Detection %' last, got {_CROSS_READING_COLUMNS[-1]}"
print("Case 1: 'Detection %' is appended as the last column in both tables: OK")

panel = EmittersPanel()
marker = MapMarker(id=1, kind=MarkerKind.EMITTER_STATIC, name="e1", lat=28.6, lon=77.1)
reading = EmitterReading(marker=marker, range_km=12.3, aoa_deg=45.0)

# Case 2: a marker with a real detection probability renders as a
# percentage string.
panel.refresh([reading], detection_by_marker_id={1: 0.876})
cell_text = panel._table.item(0, len(_TABLE_COLUMNS) - 1).text()
assert cell_text == "88%", f"expected '88%%', got {cell_text!r}"
print(f"Case 2: a marker with detection_probability=0.876 renders as '{cell_text}': OK")

# Case 3: a marker with None (no detection configuration) renders as "--".
panel.refresh([reading], detection_by_marker_id={1: None})
cell_text_none = panel._table.item(0, len(_TABLE_COLUMNS) - 1).text()
assert cell_text_none == "--", f"expected '--', got {cell_text_none!r}"
print("Case 3: a marker with no detection configuration renders as '--': OK")

# Case 4: a marker missing from the dict entirely (e.g. detection was
# never computed yet) also renders as "--", not a crash.
panel.refresh([reading], detection_by_marker_id={})
cell_text_missing = panel._table.item(0, len(_TABLE_COLUMNS) - 1).text()
assert cell_text_missing == "--", f"expected '--', got {cell_text_missing!r}"
print("Case 4: a marker missing from the detection dict renders as '--' without crashing: OK")

# Case 5: the Cross-Reference table always renders "--" for Detection %
# in this plan (emitter-vs-emitter never has a detection probability -
# see this plan's Global Constraints).
marker_b = MapMarker(id=2, kind=MarkerKind.EMITTER_STATIC, name="e2", lat=28.61, lon=77.11)
cross_reading = CrossReading(
    marker_a=marker, marker_b=marker_b, range_km=1.5,
    bearing_a_to_b_deg=45.0, bearing_b_to_a_deg=225.0, aoa_from_a_deg=None, aoa_from_b_deg=None,
)
panel.refresh_cross_readings([cross_reading])
cross_cell_text = panel._cross_table.item(0, len(_CROSS_READING_COLUMNS) - 1).text()
assert cross_cell_text == "--", f"expected '--', got {cross_cell_text!r}"
print("Case 5: the Cross-Reference table's Detection % column always shows '--' (emitter-vs-emitter out of scope): OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_detection_column.py`
Expected: `AssertionError: expected 'Detection %' last, got 'Turn Radius (ft)'`

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/widgets/emitters_panel.py`, change `_TABLE_COLUMNS`:

```python
_TABLE_COLUMNS = (
    "#", "Type", "Name", "Lat", "Lon", "Altitude (ft)", "Heading (deg)", "Speed (kt)", "Range (km)", "AOA (deg)",
    "Roll (deg)", "Pitch (deg)", "Turn Radius (km)",
    # Per-emitter telnet round-trip time (how long the last position push
    # actually took) and how long ago that was - only meaningful for an
    # airborne emitter that has had a position pushed at least once; "--"
    # for a static/marine/ship row, which never goes through telnet at all.
    "Update RTT (ms)", "Data Age (ms)",
    # Shows the running pattern for an emitter right here, alongside its
    # other live data, instead of requiring a switch to the Patterns tab.
    # "--" for a static/marine/ship row or an airborne emitter with no
    # tagged pattern (manual control, or a plain hand-built route - see
    # MainWindow._on_pattern_start_requested's own comment on what
    # "tagged" means).
    "Pattern",
    # Same value as "Turn Radius (km)" above, in feet - appended rather
    # than placed next to it so every existing column's fixed numeric
    # index (used throughout this file's row-population code) stays
    # unchanged.
    "Turn Radius (ft)",
    # Session 76: probability (fgcore.los.detection) that the SUT would
    # actually be detected by this emitter's radar right now, given real
    # terrain occlusion, slant range, and the SUT's own aspect-dependent
    # RCS - "--" when either side has no detection configuration (see
    # MainWindow._compute_sut_detection_probability). Appended at the
    # end for the same fixed-index reason as "Turn Radius (ft)" above.
    "Detection %",
)
```

Change `_CROSS_READING_COLUMNS`:

```python
_CROSS_READING_COLUMNS = (
    "A", "B", "Range (km)", "Bearing A->B (deg)", "Bearing B->A (deg)", "AOA from A (deg)", "AOA from B (deg)",
    # Always "--" in this plan - emitter-vs-emitter detection probability
    # is a deliberate, documented scope line (only the SUT has an RCS
    # configuration), not an oversight. Column kept so a future
    # enhancement that adds emitter RCS doesn't need a layout change.
    "Detection %",
)
```

Change `refresh`'s signature and add the new cell at the end of its per-row loop (find the existing final `set_cell` call inside the `for row, reading in enumerate(readings):` loop and add after it — the exact surrounding code depends on what else is in that loop, but the new column is always the last index, `len(_TABLE_COLUMNS) - 1`):

```python
    def refresh(
        self, readings: list[EmitterReading], airborne_state: dict[int, dict] | None = None,
        detection_by_marker_id: dict[int, float | None] | None = None,
    ) -> None:
```

(update this method's own docstring to mention the new parameter, following its existing style) and, inside the per-row loop, after every other `set_cell` call for that row:

```python
            detection_by_marker_id = detection_by_marker_id or {}
            detection_prob = detection_by_marker_id.get(marker.id) if marker.id is not None else None
            set_cell(
                self._table, row, len(_TABLE_COLUMNS) - 1,
                f"{detection_prob * 100:.0f}%" if detection_prob is not None else "--",
            )
```

(Move the `detection_by_marker_id = detection_by_marker_id or {}` line to the top of the method, right after `airborne_state = airborne_state or {}`, rather than inside the loop — shown inline above only to make clear which dict it refers to.)

Change `refresh_cross_readings`'s per-row loop similarly, adding after its existing last `set_cell` call:

```python
            set_cell(self._cross_table, row, len(_CROSS_READING_COLUMNS) - 1, "--")
```

In `fgcore/gui/main_window.py`, update the `_emitters_panel.refresh(...)` call site in `_on_sample`:

```python
        if self._emitter_markers:
            self._emitters_panel.refresh(
                compute_emitter_readings(
                    sample.latitude_deg, sample.longitude_deg, sample.heading_deg, self._emitter_markers
                ),
                self._airborne_emitter_state,
                self._sut_detection_by_marker_id,
            )
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_detection_column.py`
Expected: prints Cases 1-5 then `ALL_CHECKS_PASSED`

Also re-run `test_detection_wiring.py` (Task 7) to confirm nothing regressed.

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/emitters_panel.py fgcore/gui/main_window.py
git commit -m "feat: Detection %% column in the Emitters tab"
```

---

### Task 9: Radar preset picker (emitter dialog) + SUT RCS preset picker

**Files:**
- Modify: `fgcore/gui/widgets/add_emitter_dialog.py`
- Modify: `fgcore/gui/widgets/map_panel.py` (`emitter_added_requested` signal + its `.emit(...)` call)
- Modify: `fgcore/gui/widgets/flightgear_launcher_panel.py` (new SUT RCS combo)
- Modify: `fgcore/gui/main_window.py` (`_on_emitter_added`, aircraft-panel wiring)

**Interfaces:**
- Produces: `AddEmitterDialog.radar_preset_id() -> str | None`; `FlightGearLauncherPanel.sut_rcs_preset_changed: Signal(str)`, `FlightGearLauncherPanel.set_sut_rcs_preset(preset_id: str) -> None`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_radar_and_rcs_pickers.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog
from fgcore.gui.widgets.flightgear_launcher_panel import FlightGearLauncherPanel

# Case 1: AddEmitterDialog defaults to no radar preset (None) - existing
# "just place an emitter" workflows unaffected.
dialog = AddEmitterDialog("test-emitter")
assert dialog.radar_preset_id() is None
print("Case 1: AddEmitterDialog defaults to no radar preset (None): OK")

# Case 2: picking a real preset by name is reflected in radar_preset_id().
index = dialog.radar_preset_combo.findText("Long-range search radar")
assert index >= 0, "expected 'Long-range search radar' to be a combo option"
dialog.radar_preset_combo.setCurrentIndex(index)
assert dialog.radar_preset_id() == "Long-range search radar"
print("Case 2: selecting a radar preset by name is reflected in radar_preset_id(): OK")

# Case 3: FlightGearLauncherPanel's SUT RCS combo defaults sanely and
# round-trips a selection.
panel = FlightGearLauncherPanel()
panel.set_sut_rcs_preset("Small fighter")
received = []
panel.sut_rcs_preset_changed.connect(lambda preset_id: received.append(preset_id))
rcs_index = panel._sut_rcs_combo.findText("Low-observable")
assert rcs_index >= 0, "expected 'Low-observable' to be a combo option"
panel._sut_rcs_combo.setCurrentIndex(rcs_index)
assert received == ["Low-observable"], received
print("Case 3: FlightGearLauncherPanel's SUT RCS combo selection fires sut_rcs_preset_changed: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_radar_and_rcs_pickers.py`
Expected: `AttributeError: 'AddEmitterDialog' object has no attribute 'radar_preset_id'`

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/widgets/add_emitter_dialog.py`, add the import and combo:

```python
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLineEdit, QVBoxLayout

from fgcore.los.radar_presets import RADAR_PRESETS
```

In `__init__`, after `self.mast_height_spin` is built, add:

```python
        self.radar_preset_combo = QComboBox()
        self.radar_preset_combo.addItem("None (geometric LOS only)", None)
        for preset_name in RADAR_PRESETS:
            self.radar_preset_combo.addItem(preset_name, preset_name)
        self.radar_preset_combo.setToolTip(
            "Which radar-type preset this emitter uses for detection-probability modeling. "
            "'None' keeps the existing purely-geometric line-of-sight check only."
        )
```

and add it to the form:

```python
        form.addRow("Radar type:", self.radar_preset_combo)
```

Add the new accessor method:

```python
    def radar_preset_id(self) -> str | None:
        return self.radar_preset_combo.currentData()
```

In `fgcore/gui/widgets/map_panel.py`, change the signal declaration:

```python
    emitter_added_requested = Signal(float, float, object, str, object, float, object)
```

and its `.emit(...)` call:

```python
        self.emitter_added_requested.emit(
            lat, lon, kind, name, dialog.range_km(), dialog.mast_height_agl_m(), dialog.radar_preset_id()
        )
```

In `fgcore/gui/main_window.py`, change `_on_emitter_added`'s signature and body:

```python
    def _on_emitter_added(
        self,
        lat: float,
        lon: float,
        kind: MarkerKind,
        name: str,
        range_km: float | None,
        mast_height_agl_m: float,
        radar_preset_id: str | None,
    ) -> None:
```

and its `MapMarker(...)` construction:

```python
        marker = self._marker_store.add(
            MapMarker(
                kind=kind, name=name, lat=lat, lon=lon, range_km=range_km,
                mast_height_agl_m=mast_height_agl_m, radar_preset_id=radar_preset_id,
            )
        )
```

In `fgcore/gui/widgets/flightgear_launcher_panel.py`, add the import and signal:

```python
from fgcore.los.rcs_presets import RCS_PRESETS
```

```python
    sut_rcs_preset_changed = Signal(str)
```

In `__init__`, immediately after the existing `self._aircraft_combo.currentTextChanged.connect(lambda text: self.aircraft_changed.emit(text.strip()))` line (right before `refresh_aircraft_btn = QPushButton("Refresh")`), add:

```python
        self._sut_rcs_combo = QComboBox()
        for preset_name in RCS_PRESETS:
            self._sut_rcs_combo.addItem(preset_name)
        self._sut_rcs_combo.setToolTip(
            "The SUT's own radar cross-section preset, used by the Emitters tab's "
            "Detection %% column to model how detectable this aircraft is."
        )
        self._sut_rcs_combo.currentTextChanged.connect(self.sut_rcs_preset_changed)
```

Then in the `action_row` layout block, change:

```python
        action_row.addWidget(QLabel("Aircraft:"))
        action_row.addWidget(self._aircraft_combo, stretch=1)
        action_row.addWidget(refresh_aircraft_btn)
```

to:

```python
        action_row.addWidget(QLabel("Aircraft:"))
        action_row.addWidget(self._aircraft_combo, stretch=1)
        action_row.addWidget(refresh_aircraft_btn)
        action_row.addWidget(QLabel("Radar profile:"))
        action_row.addWidget(self._sut_rcs_combo)
```

Add the accessor methods, mirroring `set_available_aircraft`'s own style:

```python
    def set_sut_rcs_preset(self, preset_id: str) -> None:
        index = self._sut_rcs_combo.findText(preset_id)
        if index >= 0:
            self._sut_rcs_combo.setCurrentIndex(index)
```

In `fgcore/gui/main_window.py`, wire persistence the same way `aircraft_changed` already is (find that exact connection, around line 1022, and add right after it):

```python
        self._flightgear_launcher_panel.sut_rcs_preset_changed.connect(self._settings_store.set_sut_rcs_preset_id)
```

and load the saved value on startup — find where `set_available_aircraft` is called with the saved aircraft id (around line 4135-4137) and add right after it:

```python
        self._flightgear_launcher_panel.set_sut_rcs_preset(self._settings_store.get_sut_rcs_preset_id())
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_radar_and_rcs_pickers.py`
Expected: prints Cases 1-3 then `ALL_CHECKS_PASSED`

Also re-run `test_detection_wiring.py` and `test_detection_column.py` to confirm nothing regressed.

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/add_emitter_dialog.py fgcore/gui/widgets/map_panel.py fgcore/gui/widgets/flightgear_launcher_panel.py fgcore/gui/main_window.py
git commit -m "feat: radar preset picker (Add Emitter) + SUT RCS preset picker (FlightGear launcher)"
```

---

### Task 10: Documentation

**Files:**
- Modify: `progress/HOW_TO_USE.md`
- Modify: `progress/PROGRESS_LOG.md`

**Interfaces:** none (docs only).

- [ ] **Step 1: Add a manual verification checklist to HOW_TO_USE.md**

In the existing Emitters-tab section, add a dated entry describing: the new "Detection %" column in the SUT-to-emitter table; the new "Radar type" picker in the Add Emitter dialog (default "None" keeps existing behavior unchanged); the new "Radar profile" picker next to aircraft selection on the FlightGear launcher panel (sets the SUT's own RCS preset); that detection probability is computed only for SUT-vs-emitter pairs, not emitter-vs-emitter (always shows "--" there); and a checklist covering: place a static emitter near the Delhi validation patch with a radar preset set, confirm the Detection % column shows a real changing number as the SUT flies closer/farther and turns (changing aspect), confirm it shows "--" for an emitter with "None" radar type, and confirm switching the SUT's own Radar profile preset changes the displayed percentage for the same emitter/position (a smaller-RCS preset should show a lower percentage at the same range).

- [ ] **Step 2: Add a PROGRESS_LOG.md entry**

Following this file's own established format (newest entry at the top, dated, session-numbered, real specifics), describe: this sub-project (1 of 3) of the STK-inspired radar detection engine shipped — real physically-grounded detection probability (not pure geometric LOS) for the SUT-vs-emitter case, using the exact closed-form Swerling Case 1/2 result rather than an approximation (name the real correction story: an earlier draft named Shnidman's equation, but its exact coefficients couldn't be independently verified against an authoritative source during implementation planning, and an exact alternative was found and used instead); that a second real correction was needed after auditing the actual codebase revealed the Emitters tab had no LOS awareness at all before this (pure geometry only), requiring extending the existing 1Hz-throttled `_update_los_readings` path rather than the originally-assumed "just add a column to an already-LOS-aware table"; built-in RCS presets (Small fighter/Large aircraft/Low-observable) and radar presets (Long-range search/Fire-control/Short-range acquisition), specified spec-sheet style; and that emitter-vs-emitter detection, the 2D map range-ring rework, and the 3D Coverage-overlay port are explicitly out of scope here (separate, later sub-projects/specs).

- [ ] **Step 3: Commit**

```bash
git add progress/HOW_TO_USE.md progress/PROGRESS_LOG.md
git commit -m "docs: PROGRESS_LOG + HOW_TO_USE entries for radar detection engine (sub-project 1)"
```

---

## Explicitly out of scope (per the spec)

- Emitter-vs-emitter detection probability (only the SUT has an RCS configuration in this plan).
- Multi-pulse integration (the exact formula used is specifically the single-pulse case).
- Antenna beamwidth / scan pattern modeling.
- Jamming / electronic countermeasures.
- The 2D map range-ring rework and the 3D Coverage-overlay port (separate, later specs consuming this same engine unchanged).
- A UI to edit `radar_preset_overrides`/`sut_rcs_overrides`' individual numeric fields (the data model carries them end to end; only a preset-name picker exists in this plan).
