# EOIR Detection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a third, physically distinct detection mechanism (electro-optical/infrared) alongside the existing monostatic radar and RWR systems — an airborne emitter equipped with an EOIR sensor detecting the SUT via resolution (Johnson criteria) and radiometric/atmospheric (Bouguer's law) gates, both independently verified real formulas.

**Architecture:** A new, self-contained `fgcore/los/eoir.py` combines the already-shipped, now-corrected `check_access_straight_line` (terrain LOS + true 3D slant range) with two new preset dataclasses (`fgcore/los/eoir_presets.py`, mirroring `radar_presets.py`'s own shape exactly) into one binary-AND, continuous-probability result. A new `MapMarker.eoir_sensor_preset_id` field (with its own DB column/migration) and a new `sut_eoir_signature_preset_id` setting feed it; a new "EOIR %" column surfaces it on the Emitters tab.

**Tech Stack:** Python 3 (pure functions, `fgcore/los/eoir.py` has no Qt import), PySide6 for the UI tasks only.

**Spec:** `docs/superpowers/specs/2026-10-06-eoir-detection-design.md`

## Global Constraints

- `fgcore/los/eoir.py` has no Qt import — testable standalone, offscreen, matching `detection.py`/`rwr.py`.
- `n50 = 1.0` (Johnson criteria 50%-detection cycle count) and `DEFAULT_VISIBILITY_M = 23000.0` (Koschmieder-law reference visibility) are fixed constants in this plan, not user-configurable — the spec's own explicit v1 simplification.
- This is **emitter detects SUT only** — no "SUT detects emitter" direction, no ground/marine/ship EOIR sensors (airborne emitters only). Do not build either.
- Reuse, never reimplement: `check_access_straight_line` for terrain LOS + true slant range, `haversine_distance_km`/`destination_point_deg` from `fgcore.mapping.geo` if any geometry is needed beyond what `check_access_straight_line` already returns.
- No automated test suite exists in this project — verification is a real, throwaway Python script per task (`assert` + a final `print("ALL_CHECKS_PASSED")`), matching every prior plan's pattern. Qt-touching scripts set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before importing `PySide6`.
- Every new preset's numeric values are illustrative first-pass figures (same convention as the existing RCS/radar presets) — use the exact values given in each task, do not tune them.

---

### Task 1: `fgcore/los/eoir_presets.py` + `sut_eoir_signature_preset_id` setting

**Files:**
- Create: `fgcore/los/eoir_presets.py`
- Modify: `fgcore/settings_store.py` (new key constant, default, accessor pair)

**Interfaces:**
- Produces: `EoirSensorPreset` (fields: `name`, `reference_range_km`, `reference_characteristic_size_m`, `reference_radiant_intensity_w_per_sr`), `EOIR_SENSOR_PRESETS: dict[str, EoirSensorPreset]`; `EoirSignaturePreset` (fields: `name`, `characteristic_size_m`, `radiant_intensity_w_per_sr`), `EOIR_SIGNATURE_PRESETS: dict[str, EoirSignaturePreset]`; `AppSettingsStore.get_sut_eoir_signature_preset_id() -> str` / `.set_sut_eoir_signature_preset_id(preset_id: str) -> None`; module constant `DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_eoir_presets.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
import tempfile
from pathlib import Path

from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS, EOIR_SIGNATURE_PRESETS
from fgcore.settings_store import AppSettingsStore, DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID

# Case 1: both preset dicts have the exact entries/fields the spec gives.
assert set(EOIR_SENSOR_PRESETS.keys()) == {"IR search and track", "Optical tracking station"}
irst = EOIR_SENSOR_PRESETS["IR search and track"]
assert irst.reference_range_km == 50.0
assert irst.reference_characteristic_size_m == 10.0
assert irst.reference_radiant_intensity_w_per_sr == 500.0
optical = EOIR_SENSOR_PRESETS["Optical tracking station"]
assert optical.reference_range_km == 100.0
print("Case 1: EOIR_SENSOR_PRESETS has the exact entries/values from the spec: OK")

assert set(EOIR_SIGNATURE_PRESETS.keys()) == {"Small aircraft", "Large aircraft", "Low-signature"}
large = EOIR_SIGNATURE_PRESETS["Large aircraft"]
assert large.characteristic_size_m == 20.0
assert large.radiant_intensity_w_per_sr == 600.0
low_sig = EOIR_SIGNATURE_PRESETS["Low-signature"]
assert low_sig.radiant_intensity_w_per_sr == 60.0
print("Case 2: EOIR_SIGNATURE_PRESETS has the exact entries/values from the spec: OK")

# Case 3: SUT EOIR signature setting - default, then round-trip, using a
# throwaway temp database (never touch the real app database).
with tempfile.TemporaryDirectory() as tmpdir:
    db_path = Path(tmpdir) / "test_settings.db"
    store = AppSettingsStore(db_path)
    assert store.get_sut_eoir_signature_preset_id() == DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID
    assert DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID == "Large aircraft"
    print(f"Case 3a: get_sut_eoir_signature_preset_id() with nothing set returns the default {DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID!r}: OK")

    store.set_sut_eoir_signature_preset_id("Low-signature")
    assert store.get_sut_eoir_signature_preset_id() == "Low-signature"
    print("Case 3b: set_sut_eoir_signature_preset_id(...) round-trips through get_sut_eoir_signature_preset_id(): OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_eoir_presets.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.eoir_presets'`

- [ ] **Step 3: Write the implementation**

Create `fgcore/los/eoir_presets.py`:

```python
"""Built-in presets for EOIR (electro-optical/infrared) detection - the
sensor side (fgcore.los.eoir's "emitter detects SUT" check) and the
target-signature side (the SUT's own IR/visual signature, mirroring how
fgcore.los.rcs_presets/radar_presets split "what detects" from "what's
detected"). See docs/superpowers/specs/2026-10-06-eoir-detection-design.md
for the full derivation.

Specified the way real spec sheets are - "detects a target THIS big with
THIS much radiant intensity at THIS range" - rather than raw sensor
parameters (angular resolution, noise-equivalent irradiance), the same
convention fgcore.los.radar_presets already established. fgcore.los.eoir
inverts this once per preset into the underlying ifov_rad/nei_threshold
values, exactly mirroring how radar_presets.py's reference_range_km/
reference_rcs_m2 get inverted into a single K constant.
"""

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
    "Small aircraft": EoirSignaturePreset(
        name="Small aircraft", characteristic_size_m=8.0, radiant_intensity_w_per_sr=200.0,
    ),
    "Large aircraft": EoirSignaturePreset(
        name="Large aircraft", characteristic_size_m=20.0, radiant_intensity_w_per_sr=600.0,
    ),
    "Low-signature": EoirSignaturePreset(
        name="Low-signature", characteristic_size_m=8.0, radiant_intensity_w_per_sr=60.0,
    ),
}
```

In `fgcore/settings_store.py`, add a new key constant near `_SUT_RADAR_PRESET_ID_KEY`:

```python
_SUT_EOIR_SIGNATURE_PRESET_ID_KEY = "sut_eoir_signature_preset_id"
```

Add a new default constant near `DEFAULT_SUT_RADAR_PRESET_ID`:

```python
# fgcore.los.eoir_presets.EOIR_SIGNATURE_PRESETS' own middle-ground
# preset - the SUT's own IR/visual signature for EOIR detection
# (fgcore.los.eoir), distinct from DEFAULT_SUT_RADAR_PRESET_ID (transmit
# strength, for RWR) and DEFAULT_SUT_RCS_PRESET_ID (reflective radar
# cross-section) - three different physical properties, three different
# settings.
DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID = "Large aircraft"
```

Add the accessor pair right after `set_sut_radar_preset_id`:

```python
    def get_sut_eoir_signature_preset_id(self) -> str:
        """Which fgcore.los.eoir_presets.EOIR_SIGNATURE_PRESETS entry
        represents the SUT's own IR/visual signature, for
        fgcore.los.eoir.check_eoir_detection - distinct from
        get_sut_radar_preset_id (RWR transmit profile) and
        get_sut_rcs_preset_id (monostatic radar reflective profile)."""
        return self._get(_SUT_EOIR_SIGNATURE_PRESET_ID_KEY) or DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID

    def set_sut_eoir_signature_preset_id(self, preset_id: str) -> None:
        self._set(_SUT_EOIR_SIGNATURE_PRESET_ID_KEY, preset_id)
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_eoir_presets.py`
Expected: prints Cases 1-3 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/eoir_presets.py fgcore/settings_store.py
git commit -m "feat: EOIR sensor/signature presets and sut_eoir_signature_preset_id setting"
```

---

### Task 2: `fgcore/los/eoir.py` — the combined resolution + radiometric detection module

**Files:**
- Create: `fgcore/los/eoir.py`

**Interfaces:**
- Consumes: `fgcore.los.engine.check_access_straight_line` (shipped, now true-3D-slant-range-correct), `fgcore.los.eoir_presets.EoirSensorPreset`/`EoirSignaturePreset` (Task 1).
- Produces: `EoirResult` (fields: `detected: bool`, `detection_probability: float`, `cycles_resolved: float`, `slant_range_km: float`); `check_eoir_detection(sensor_lat, sensor_lon, sensor_height_m, target_lat, target_lon, target_height_m, sensor_preset, target_preset, elevation_grid) -> EoirResult`. Task 5 calls this once per airborne emitter per tick.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_eoir_detection.py`:

```python
import sys
import math
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.los.elevation_grid import DEFAULT_ELEVATION_GRID_PATH, ElevationGrid
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS, EOIR_SIGNATURE_PRESETS
from fgcore.mapping.geo import destination_point_deg

grid = ElevationGrid(DEFAULT_ELEVATION_GRID_PATH)

from fgcore.los.eoir import check_eoir_detection, johnson_pd, atmospheric_transmission, EoirResult

# Case 1: Johnson Pd(n) has the formula's own defining property - exactly
# 0.5 at n == n50.
assert abs(johnson_pd(1.0, n50=1.0) - 0.5) < 1e-9, f"expected Pd(n50)=0.5, got {johnson_pd(1.0, n50=1.0)}"
print("Case 1: johnson_pd(n50, n50=n50) == 0.5 exactly (the formula's defining property): OK")

# Case 2: Pd is monotonically increasing in n.
samples = [johnson_pd(n, n50=1.0) for n in (0.1, 0.5, 1.0, 2.0, 5.0, 10.0)]
assert all(samples[i] < samples[i + 1] for i in range(len(samples) - 1)), f"expected strictly increasing Pd, got {samples}"
assert samples[0] < 0.1 and samples[-1] > 0.95, f"expected near-0 well below n50 and near-1 well above it, got {samples}"
print(f"Case 2: johnson_pd is monotonically increasing, near 0 well below n50 and near 1 well above it: OK")

# Case 3: atmospheric transmission is 1.0 at zero range, decreasing with
# range, matching Bouguer's law + Koschmieder's law exactly by hand
# computation (not just re-running the same code).
assert atmospheric_transmission(0.0, visibility_m=23000.0) == 1.0
tau_10km = atmospheric_transmission(10000.0, visibility_m=23000.0)
beta = 3.912 / 23000.0
expected_tau_10km = math.exp(-beta * 10000.0)
assert abs(tau_10km - expected_tau_10km) < 1e-9, f"expected {expected_tau_10km}, got {tau_10km}"
assert 0.0 < tau_10km < 1.0
print(f"Case 3: atmospheric_transmission(0)=1.0, matches hand-computed Bouguer/Koschmieder value at 10km ({tau_10km:.6f}): OK")

# Case 4: preset derivation round-trips, tested in ISOLATION from
# atmosphere (the spec's own design: derivation assumes clear air, but
# a live detection always applies real atmosphere - two different
# things, not a round-trip through the full pipeline). The original
# version of this test called check_eoir_detection() at the sensor's
# 50km reference range with DEFAULT_VISIBILITY_M=23000.0, where real
# atmospheric transmission is tau~=0.0002 - catastrophically attenuating
# the signal and making a Pd~=0.5 assertion fail for reasons unrelated
# to the derivation math being tested. Fixed during implementation
# (Task 2) by testing the two derivation helpers directly instead.
sensor = EOIR_SENSOR_PRESETS["IR search and track"]
from fgcore.los.eoir import _derive_ifov_rad, _derive_nei_threshold
ifov_rad = _derive_ifov_rad(sensor)
reference_range_m = sensor.reference_range_km * 1000.0
gsd_m = reference_range_m * ifov_rad
n_at_reference = sensor.reference_characteristic_size_m / (2.0 * gsd_m)
assert abs(n_at_reference - 1.0) < 1e-9, (
    f"expected n~=n50 (1.0) exactly at the sensor's own reference range/size, got {n_at_reference}"
)
print("Case 4a: resolution gate derivation round-trips exactly at the sensor's own reference point: OK")

nei_threshold = _derive_nei_threshold(sensor)
signal_in_clear_air_at_reference = sensor.reference_radiant_intensity_w_per_sr / (reference_range_m ** 2)
assert abs(signal_in_clear_air_at_reference - nei_threshold) < 1e-9, (
    f"expected signal to exactly reach the NEI threshold in clear air at the reference point, "
    f"got signal={signal_in_clear_air_at_reference}, threshold={nei_threshold}"
)
print("Case 4b: radiometric gate derivation round-trips exactly in clear air at the sensor's own reference point: OK")

# Case 5: combined gate - a target resolvable (large characteristic
# size) but radiometrically far too dim (tiny radiant intensity) must
# NOT leak the resolution gate's own nonzero Pd through.
from fgcore.los.eoir_presets import EoirSignaturePreset as _Sig
big_but_dim = _Sig(name="big-but-dim", characteristic_size_m=1000.0, radiant_intensity_w_per_sr=0.0001)
near_lat, near_lon = destination_point_deg(0.0, 0.0, 0.0, 5.0)
result_dim = check_eoir_detection(0.0, 0.0, 10000.0, near_lat, near_lon, 10000.0, sensor, big_but_dim, grid)
assert result_dim.detection_probability == 0.0, f"expected 0.0 when the radiometric gate fails regardless of resolution, got {result_dim.detection_probability}"
assert not result_dim.detected
print("Case 5: a resolvable-but-radiometrically-dim target is NOT detected (radiometric gate correctly suppresses the resolution gate's own Pd): OK")

# Case 6: the OTHER direction of the combined gate - a target bright
# enough to pass the radiometric gate easily, but far too SMALL to
# resolve (tiny characteristic_size_m) must get a low detection_probability
# from the resolution gate, not a false "detected" from signal strength
# alone passing the radiometric check.
bright_but_tiny = _Sig(name="bright-but-tiny", characteristic_size_m=0.01, radiant_intensity_w_per_sr=1_000_000.0)
result_tiny = check_eoir_detection(0.0, 0.0, 10000.0, near_lat, near_lon, 10000.0, sensor, bright_but_tiny, grid)
assert result_tiny.cycles_resolved < 0.1, f"expected n well below n50 for a tiny target, got {result_tiny.cycles_resolved}"
assert result_tiny.detection_probability < 0.1, (
    f"expected a low Pd for an unresolvable target even though it's radiometrically bright, got {result_tiny.detection_probability}"
)
print("Case 6: a radiometrically-bright-but-unresolvably-small target gets a low Pd from the resolution gate, not a false detection from signal strength alone: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_eoir_detection.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.los.eoir'`

- [ ] **Step 3: Write the implementation**

Create `fgcore/los/eoir.py`:

```python
"""EOIR (Electro-Optical/Infrared) detection - a target's own physical
visibility/thermal signature, limited by resolvable size at range
(Johnson criteria) and by atmospheric attenuation vs. sensor noise floor
(Bouguer's law), combined as two independent AND-gated checks. A
genuinely different physics from fgcore.los.detection's monostatic
radar-equation Pd (RCS/reflection, 1/R^4) and fgcore.los.rwr's one-way
threshold (transmitted power, 1/R^2, binary) - this is neither: no
transmission involved at all, just the target's own signature versus
range, atmosphere, and sensor resolution.

Explicitly NOT a reproduction of the real NVESD "TTP metric" production
IRST/FLIR performance software (NVTherm, ACQUIRE) uses internally - that
model's coefficients are proprietary/empirical and not independently
verifiable from public sources, the same problem that ruled out
Shnidman's equation for the monostatic radar sub-project. This combines
two separately-real, separately-verified formulas (Johnson criteria;
Bouguer's/Koschmieder's laws) via a defensible AND-gate instead. See
docs/superpowers/specs/2026-10-06-eoir-detection-design.md.

No Qt import - pure Python, same pattern as fgcore.los.detection and
fgcore.los.rwr, trivially testable without a QApplication.
"""

import math
from dataclasses import dataclass

from fgcore.los.elevation_grid import ElevationGrid
from fgcore.los.engine import check_access_straight_line
from fgcore.los.eoir_presets import EoirSensorPreset, EoirSignaturePreset

# Koschmieder-law reference visibility for a "standard clear day" - a
# fixed v1 constant, not weather-linked (see the spec's Non-goals).
DEFAULT_VISIBILITY_M = 23000.0

# Johnson criteria cycles-for-50%-detection - the more commonly-cited
# modern convention; some sources cite 0.75 instead (a real, documented
# point of literature disagreement, not resolved here - see the spec).
DETECTION_N50 = 1.0


@dataclass(frozen=True)
class EoirResult:
    """Combined EOIR detection result. detection_probability is the
    resolution gate's own continuous Pd(n) - forced to 0.0 whenever the
    radiometric gate fails, regardless of n (a real computed result,
    same "0.0 is real, not missing" convention fgcore.los.detection
    already uses for an occluded monostatic reading)."""

    detected: bool
    detection_probability: float
    cycles_resolved: float
    slant_range_km: float


def johnson_pd(n: float, n50: float = DETECTION_N50) -> float:
    """Johnson criteria detection-probability sigmoid - the standard
    resolution-based EO/IR detection curve. n is how many resolution
    cycles actually fall across the target; n50 is how many are needed
    for 50% detection probability. Pd(n50) == 0.5 exactly, by
    construction of this formula (x**E == 1 at x=1, for any E, so both
    branches below agree there).

    Computed piecewise rather than as a single x**E / (1 + x**E)
    expression: for ratio > 1, x**E can be astronomically large well
    before it should, overflowing a float - computing 1 / (1 + x**-E)
    instead for that branch keeps every intermediate value in (0, 1],
    mathematically identical but overflow-free all the way to
    ratio=inf (which correctly evaluates to Pd=1.0, needed for the
    point-blank-range case in check_eoir_detection below)."""
    if n <= 0:
        return 0.0
    ratio = n / n50
    exponent = 2.7 + 0.7 * ratio
    if ratio <= 1.0:
        x_e = ratio ** exponent
        return x_e / (1.0 + x_e)
    x_neg_e = ratio ** (-exponent)
    return 1.0 / (1.0 + x_neg_e)


def atmospheric_transmission(range_m: float, visibility_m: float = DEFAULT_VISIBILITY_M) -> float:
    """Bouguer's law (tau = e^(-beta*R)), with the extinction coefficient
    beta derived from an assumed visibility via Koschmieder's law
    (beta = 3.912 / visibility) - both real, standard, independently
    verified atmospheric-optics relations (see the spec's sources)."""
    beta = 3.912 / visibility_m
    return math.exp(-beta * range_m)


def _derive_ifov_rad(sensor: EoirSensorPreset) -> float:
    """From a sensor preset's own spec-sheet reference point (detects a
    target THIS big at THIS range, at the 50%-detection n50 cycle
    count) - mirrors radar_presets.py's own K-constant derivation from
    reference_range_km/reference_rcs_m2."""
    reference_range_m = sensor.reference_range_km * 1000.0
    return sensor.reference_characteristic_size_m / (2.0 * reference_range_m * DETECTION_N50)


def _derive_nei_threshold(sensor: EoirSensorPreset) -> float:
    """From the same reference point, assuming clear air (tau=1) at
    derivation time - atmosphere is applied only when evaluating an
    actual live detection, never baked into the preset itself."""
    reference_range_m = sensor.reference_range_km * 1000.0
    return sensor.reference_radiant_intensity_w_per_sr / (reference_range_m ** 2)


def check_eoir_detection(
    sensor_lat: float,
    sensor_lon: float,
    sensor_height_m: float,
    target_lat: float,
    target_lon: float,
    target_height_m: float,
    sensor_preset: EoirSensorPreset,
    target_preset: EoirSignaturePreset,
    elevation_grid: ElevationGrid,
) -> EoirResult:
    """One direction of EOIR detection: does an EOIR sensor at
    (sensor_lat, sensor_lon, sensor_height_m) detect a target with
    target_preset's own IR/visual signature at (target_lat, target_lon,
    target_height_m), given sensor_preset's own resolution/sensitivity
    (derived once per call from its reference spec-sheet point - cheap,
    no caching needed at this call rate).

    detected = terrain LOS visible (occluded means no sensor sees
    through terrain, EO/IR or otherwise) AND the radiometric gate passes
    (signal above the sensor's noise floor, after atmospheric
    attenuation) - detection_probability is then the resolution gate's
    own Johnson Pd(n), or 0.0 if either of the above fails."""
    terrain_reading = check_access_straight_line(
        sensor_lat, sensor_lon, sensor_height_m,
        target_lat, target_lon, target_height_m,
        elevation_grid,
    )
    if not terrain_reading.visible:
        return EoirResult(detected=False, detection_probability=0.0, cycles_resolved=0.0, slant_range_km=terrain_reading.slant_range_km)

    slant_range_m = terrain_reading.slant_range_km * 1000.0

    ifov_rad = _derive_ifov_rad(sensor_preset)
    gsd_m = slant_range_m * ifov_rad
    # gsd_m==0 only at zero range, where the target is fully resolved -
    # correction (added during final whole-branch review): the original
    # fallback here was 0.0 (0% resolved), inconsistent with the
    # radiometric gate's own symmetric zero-range handling below
    # (signal falls back to float("inf"), not 0.0). Fixed to match.
    n = target_preset.characteristic_size_m / (2.0 * gsd_m) if gsd_m > 0 else float("inf")

    nei_threshold = _derive_nei_threshold(sensor_preset)
    tau = atmospheric_transmission(slant_range_m)
    signal = target_preset.radiant_intensity_w_per_sr * tau / (slant_range_m ** 2) if slant_range_m > 0 else float("inf")
    radiometric_gate_passes = signal >= nei_threshold

    detection_probability = johnson_pd(n) if radiometric_gate_passes else 0.0
    return EoirResult(
        detected=detection_probability >= 0.5,
        detection_probability=detection_probability,
        cycles_resolved=n,
        slant_range_km=terrain_reading.slant_range_km,
    )
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_eoir_detection.py`
Expected: prints Cases 1-6 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/eoir.py
git commit -m "feat: EOIR detection module (fgcore.los.eoir) - Johnson criteria + radiometric gates"
```

---

### Task 3: Data model + persistence — `MapMarker.eoir_sensor_preset_id`

**Files:**
- Modify: `fgcore/mapping/models.py` (`MapMarker`)
- Modify: `fgcore/flightlog/database.py` (migration, `insert_marker`, `list_markers`)
- Modify: `fgcore/mapping/marker_store.py` (`load_all`, `add`)

**Interfaces:**
- Produces: `MapMarker.eoir_sensor_preset_id: str | None = None` (new field), persisted end to end through `MarkerStore`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_eoir_marker_persistence.py`:

```python
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.marker_store import MarkerStore

with tempfile.TemporaryDirectory() as tmpdir:
    db_path = Path(tmpdir) / "test_markers.db"
    store = MarkerStore(db_path)

    # Case 1: a marker with an eoir_sensor_preset_id round-trips through
    # add() + load_all() correctly.
    marker = store.add(MapMarker(
        kind=MarkerKind.EMITTER_AIRBORNE, name="eoir-test", lat=28.6, lon=77.1,
        eoir_sensor_preset_id="IR search and track",
    ))
    assert marker.id is not None
    loaded = store.load_all()
    loaded_marker = next(m for m in loaded if m.id == marker.id)
    assert loaded_marker.eoir_sensor_preset_id == "IR search and track", (
        f"expected 'IR search and track', got {loaded_marker.eoir_sensor_preset_id!r}"
    )
    print("Case 1: a marker's eoir_sensor_preset_id round-trips through add()/load_all(): OK")

    # Case 2: a marker with NO eoir_sensor_preset_id (the default) loads
    # back as None, not a crash or a stringified "None".
    marker2 = store.add(MapMarker(kind=MarkerKind.EMITTER_STATIC, name="no-eoir", lat=28.61, lon=77.11))
    loaded2 = store.load_all()
    loaded_marker2 = next(m for m in loaded2 if m.id == marker2.id)
    assert loaded_marker2.eoir_sensor_preset_id is None
    print("Case 2: a marker with no EOIR sensor loads back as None: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_eoir_marker_persistence.py`
Expected: `TypeError: MapMarker.__init__() got an unexpected keyword argument 'eoir_sensor_preset_id'`

- [ ] **Step 3: Write the implementation**

In `fgcore/mapping/models.py`, add the new field to `MapMarker` right after `radar_preset_overrides`:

```python
    eoir_sensor_preset_id: str | None = None
    """Which fgcore.los.eoir_presets.EOIR_SENSOR_PRESETS entry this
    emitter uses as an EOIR sensor - None means no EOIR detection
    modeling (the default, for backward compatibility with markers
    placed before this field existed). Independent of radar_preset_id -
    an emitter can have a radar preset, an EOIR sensor preset, both, or
    neither."""
```

In `fgcore/flightlog/database.py`, add the migration right after the existing `radar_preset_overrides` migration block:

```python
    # eoir_sensor_preset_id: an emitter's EOIR (electro-optical/
    # infrared) sensor configuration (fgcore.los.eoir_presets) -
    # independent of radar_preset_id (a genuinely different detection
    # mechanism), same backward-compatible None default as the fields
    # above.
    if "eoir_sensor_preset_id" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN eoir_sensor_preset_id TEXT")
```

Update `insert_marker` to accept and persist the new field:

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
    eoir_sensor_preset_id: str | None = None,
) -> int:
    overrides_json = json.dumps(radar_preset_overrides) if radar_preset_overrides is not None else None
    cur = conn.execute(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides, eoir_sensor_preset_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (kind, name, lat, lon, range_km, mast_height_agl_m, radar_preset_id, overrides_json, eoir_sensor_preset_id),
    )
    conn.commit()
    return cur.lastrowid
```

Update `list_markers`'s SELECT to include the new column:

```python
def list_markers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides, eoir_sensor_preset_id FROM map_markers ORDER BY id"
    ).fetchall()
```

In `fgcore/mapping/marker_store.py`, update `load_all` to read the new column:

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
                eoir_sensor_preset_id=row["eoir_sensor_preset_id"],
            )
            for row in rows
        ]
```

Update `add` to pass the new field through:

```python
    def add(self, marker: MapMarker) -> MapMarker:
        marker_id = database.insert_marker(
            self._conn, marker.kind.value, marker.name, marker.lat, marker.lon,
            marker.range_km, marker.mast_height_agl_m,
            marker.radar_preset_id, marker.radar_preset_overrides,
            marker.eoir_sensor_preset_id,
        )
        marker.id = marker_id
        return marker
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_eoir_marker_persistence.py`
Expected: prints Cases 1-2 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/mapping/models.py fgcore/flightlog/database.py fgcore/mapping/marker_store.py
git commit -m "feat: persist MapMarker.eoir_sensor_preset_id end to end"
```

---

### Task 4: Add Emitter dialog + map signal + `_on_emitter_added`

**Files:**
- Modify: `fgcore/gui/widgets/add_emitter_dialog.py`
- Modify: `fgcore/gui/widgets/map_panel.py` (`emitter_added_requested` signal + its `.emit(...)` call)
- Modify: `fgcore/gui/main_window.py` (`_on_emitter_added`)

**Interfaces:**
- Consumes: `fgcore.los.eoir_presets.EOIR_SENSOR_PRESETS` (Task 1), `MapMarker.eoir_sensor_preset_id` (Task 3).
- Produces: `AddEmitterDialog.eoir_sensor_preset_id() -> str | None`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_add_emitter_eoir_field.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS

dialog = AddEmitterDialog("Test Emitter")

# Case 1: the combo is populated with "None" plus every EOIR_SENSOR_PRESETS entry.
assert dialog.eoir_sensor_combo.count() == len(EOIR_SENSOR_PRESETS) + 1
assert dialog.eoir_sensor_combo.itemText(0) == "None (no EOIR sensor)"
print("Case 1: the EOIR sensor combo is populated with 'None' plus every preset: OK")

# Case 2: default selection ("None") returns None.
assert dialog.eoir_sensor_preset_id() is None
print("Case 2: the default selection returns None: OK")

# Case 3: selecting a real preset returns its name.
index = dialog.eoir_sensor_combo.findText("IR search and track")
assert index >= 0
dialog.eoir_sensor_combo.setCurrentIndex(index)
assert dialog.eoir_sensor_preset_id() == "IR search and track"
print("Case 3: selecting a real preset returns its name: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_add_emitter_eoir_field.py`
Expected: `AttributeError: 'AddEmitterDialog' object has no attribute 'eoir_sensor_combo'`

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/widgets/add_emitter_dialog.py`, add the import:

```python
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
```

Add the new combo right after the existing `radar_preset_combo` block:

```python
        self.eoir_sensor_combo = QComboBox()
        self.eoir_sensor_combo.addItem("None (no EOIR sensor)", None)
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_sensor_combo.addItem(preset_name, preset_name)
        self.eoir_sensor_combo.setToolTip(
            "Which EOIR (electro-optical/infrared) sensor preset this emitter uses to "
            "passively detect the SUT by its own visual/thermal signature - a genuinely "
            "different mechanism from Radar type (no transmission involved at all). "
            "'None' means no EOIR sensor on this emitter."
        )
```

Add it to the form layout, right after the existing "Radar type:" row:

```python
        form.addRow("EOIR sensor:", self.eoir_sensor_combo)
```

Add the getter right after `radar_preset_id`:

```python
    def eoir_sensor_preset_id(self) -> str | None:
        return self.eoir_sensor_combo.currentData()
```

In `fgcore/gui/widgets/map_panel.py`, update the signal's declared signature and docstring comment:

```python
    emitter_added_requested = Signal(float, float, object, str, object, float, object, object)
    # lat, lon, MarkerKind, name, range_km (float or None), mast_height_agl_m,
    # radar_preset_id (str or None), eoir_sensor_preset_id (str or None)
```

Update the `.emit(...)` call in `_on_emitter_context`:

```python
        self.emitter_added_requested.emit(
            lat, lon, kind, name, dialog.range_km(), dialog.mast_height_agl_m(),
            dialog.radar_preset_id(), dialog.eoir_sensor_preset_id(),
        )
```

In `fgcore/gui/main_window.py`, update `_on_emitter_added`'s signature and the `MapMarker(...)` construction:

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
        eoir_sensor_preset_id: str | None,
    ) -> None:
```

(leave the existing docstring in place, just extend the parameter list) and:

```python
        marker = self._marker_store.add(
            MapMarker(
                kind=kind, name=name, lat=lat, lon=lon, range_km=range_km,
                mast_height_agl_m=mast_height_agl_m, radar_preset_id=radar_preset_id,
                eoir_sensor_preset_id=eoir_sensor_preset_id,
            )
        )
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_add_emitter_eoir_field.py`
Expected: prints Cases 1-3 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/add_emitter_dialog.py fgcore/gui/widgets/map_panel.py fgcore/gui/main_window.py
git commit -m "feat: EOIR sensor picker in the Add Emitter dialog"
```

---

### Task 5: SUT signature picker + "EOIR %" column + 1Hz wiring

**Files:**
- Modify: `fgcore/gui/widgets/flightgear_launcher_panel.py`
- Modify: `fgcore/gui/widgets/emitters_panel.py` (`_TABLE_COLUMNS`, `refresh`)
- Modify: `fgcore/gui/main_window.py` (`_update_los_readings`, `_on_sample`, `__init__`/clear-block, startup restore)

**Interfaces:**
- Consumes: `fgcore.los.eoir.check_eoir_detection`/`EoirResult` (Task 2), `AppSettingsStore.get_sut_eoir_signature_preset_id()` (Task 1), `MapMarker.eoir_sensor_preset_id` (Task 3/4).
- Produces: a new rendered "EOIR %" column; `FlightGearLauncherPanel.sut_eoir_signature_changed: Signal(str)` / `.set_sut_eoir_signature(preset_id: str) -> None`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_eoir_wiring.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.flightgear_launcher_panel import FlightGearLauncherPanel
from fgcore.gui.widgets.emitters_panel import EmittersPanel, _TABLE_COLUMNS
from fgcore.mapping.emitters import EmitterReading
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.los.eoir_presets import EOIR_SIGNATURE_PRESETS

# Case 1: the SUT signature combo on the launcher panel is populated and wired.
panel = FlightGearLauncherPanel()
assert panel._sut_eoir_combo.count() == len(EOIR_SIGNATURE_PRESETS)
panel.set_sut_eoir_signature("Low-signature")
assert panel._sut_eoir_combo.currentText() == "Low-signature"
received = []
panel.sut_eoir_signature_changed.connect(received.append)
panel._sut_eoir_combo.setCurrentIndex(0)
assert received == [list(EOIR_SIGNATURE_PRESETS.keys())[0]]
print("Case 1: the SUT EOIR signature combo is populated, settable, and emits on change: OK")

# Case 2: "EOIR %" is appended after "Emitter RWR", the last existing column.
assert _TABLE_COLUMNS[-2] == "Emitter RWR"
assert _TABLE_COLUMNS[-1] == "EOIR %"
print("Case 2: 'EOIR %' is appended after the unchanged 'Emitter RWR' column: OK")

emitters_panel = EmittersPanel()
marker = MapMarker(id=1, kind=MarkerKind.EMITTER_AIRBORNE, name="e1", lat=28.6, lon=77.1)
reading = EmitterReading(marker=marker, range_km=12.3, aoa_deg=45.0)

# Case 3: a real probability renders as a percentage; a missing/None
# entry renders "--", matching Detection %'s own established convention.
emitters_panel.refresh([reading], eoir_by_marker_id={1: 0.876})
cell = emitters_panel._table.item(0, len(_TABLE_COLUMNS) - 1).text()
assert cell == "88%", f"expected '88%%', got {cell!r}"
emitters_panel.refresh([reading], eoir_by_marker_id={})
cell_missing = emitters_panel._table.item(0, len(_TABLE_COLUMNS) - 1).text()
assert cell_missing == "--", f"expected '--', got {cell_missing!r}"
print("Case 3: 'EOIR %' renders a real probability as a percentage, '--' when missing: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_eoir_wiring.py`
Expected: `AttributeError: 'FlightGearLauncherPanel' object has no attribute '_sut_eoir_combo'`

- [ ] **Step 3: Write the implementation**

In `fgcore/gui/widgets/flightgear_launcher_panel.py`, add the import next to the existing `from fgcore.los.radar_presets import RADAR_PRESETS`:

```python
from fgcore.los.eoir_presets import EOIR_SIGNATURE_PRESETS
```

Add a new signal next to `sut_radar_preset_changed`:

```python
    sut_eoir_signature_changed = Signal(str)
```

Add the new combo right after the existing `_sut_radar_combo` block:

```python
        self._sut_eoir_combo = QComboBox()
        for preset_name in EOIR_SIGNATURE_PRESETS:
            self._sut_eoir_combo.addItem(preset_name)
        self._sut_eoir_combo.setToolTip(
            "The SUT's own IR/visual signature preset, used by the Emitters tab's "
            "EOIR % column to model how detectable this aircraft is to an EOIR sensor - "
            "a genuinely different property from Radar profile/Transmit profile."
        )
        self._sut_eoir_combo.currentTextChanged.connect(self.sut_eoir_signature_changed)
```

Add it to `action_row`, right after the existing "Transmit profile:" row:

```python
        action_row.addWidget(QLabel("IR/Visual signature:"))
        action_row.addWidget(self._sut_eoir_combo)
```

Add the getter/setter right after `set_sut_radar_preset`:

```python
    def set_sut_eoir_signature(self, preset_id: str) -> None:
        index = self._sut_eoir_combo.findText(preset_id)
        if index >= 0:
            self._sut_eoir_combo.setCurrentIndex(index)
        else:
            _logger.warning(
                "Unknown SUT EOIR signature preset id %r - falling back to the first preset in the list.",
                preset_id,
            )
            if self._sut_eoir_combo.count() > 0:
                self._sut_eoir_combo.setCurrentIndex(0)
```

In `fgcore/gui/widgets/emitters_panel.py`, append the new column:

```python
_TABLE_COLUMNS = (
    ..., # unchanged existing columns through "Emitter RWR"
    "Detection %",
    "SUT RWR",
    "Emitter RWR",
    # One-way-signature EOIR detection (fgcore.los.eoir) - a third,
    # physically distinct detection mechanism (resolution + radiometric/
    # atmospheric, no transmission involved at all) from both Detection %
    # (monostatic radar) and SUT RWR/Emitter RWR (one-way RF). Airborne-
    # only, "--" for Static/Marine/Ship. See
    # docs/superpowers/specs/2026-10-06-eoir-detection-design.md.
    "EOIR %",
)
```

Change `refresh`'s signature to accept the new dict:

```python
    def refresh(
        self, readings: list[EmitterReading], airborne_state: dict[int, dict] | None = None,
        detection_by_marker_id: dict[int, float | None] | None = None,
        sut_rwr_by_marker_id: dict[int, bool] | None = None,
        emitter_rwr_by_marker_id: dict[int, bool] | None = None,
        eoir_by_marker_id: dict[int, float | None] | None = None,
    ) -> None:
```

At the top of the method body, alongside the existing `emitter_rwr_by_marker_id = emitter_rwr_by_marker_id or {}` line:

```python
        eoir_by_marker_id = eoir_by_marker_id or {}
```

After the existing `set_cell(self._table, row, len(_TABLE_COLUMNS) - 1, rwr_cell_text(emitter_rwr_by_marker_id))` line - note this line's own index shifts from `-1` to `-2` now that a new column follows it, and the two RWR lines above it shift from `-3`/`-2` to `-4`/`-3`; the "Detection %" line shifts from `-3` to `-4` too:

```python
            detection_prob = detection_by_marker_id.get(marker.id) if marker.id is not None else None
            set_cell(
                self._table, row, len(_TABLE_COLUMNS) - 4,
                f"{detection_prob * 100:.0f}%" if detection_prob is not None else "--",
            )

            set_cell(self._table, row, len(_TABLE_COLUMNS) - 3, rwr_cell_text(sut_rwr_by_marker_id))
            set_cell(self._table, row, len(_TABLE_COLUMNS) - 2, rwr_cell_text(emitter_rwr_by_marker_id))

            eoir_prob = eoir_by_marker_id.get(marker.id) if marker.id is not None else None
            set_cell(
                self._table, row, len(_TABLE_COLUMNS) - 1,
                f"{eoir_prob * 100:.0f}%" if eoir_prob is not None else "--",
            )
```

In `fgcore/gui/main_window.py`, add the import near the other `fgcore.los` imports:

```python
from fgcore.los.eoir import check_eoir_detection
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS, EOIR_SIGNATURE_PRESETS
```

Add the new state dict alongside the existing `self._emitter_rwr_by_marker_id: dict[int, bool] = {}` in `__init__`:

```python
        self._eoir_by_marker_id: dict[int, float | None] = {}
```

Clear it alongside the existing two, at the same clear-and-rebuild spot:

```python
        self._eoir_by_marker_id.clear()
```

In `_update_los_readings`, inside the existing `if marker.kind is MarkerKind.EMITTER_AIRBORNE:` branch, right after the existing `if sut_radar_preset is not None:` block (the Emitter RWR check), add:

```python
                    eoir_sensor_preset = EOIR_SENSOR_PRESETS.get(marker.eoir_sensor_preset_id) if marker.eoir_sensor_preset_id else None
                    if eoir_sensor_preset is not None:
                        sut_eoir_signature_id = self._settings_store.get_sut_eoir_signature_preset_id()
                        sut_eoir_signature = EOIR_SIGNATURE_PRESETS.get(sut_eoir_signature_id)
                        if sut_eoir_signature is not None:
                            eoir_result = check_eoir_detection(
                                lat, lon, height_m, sut_lat, sut_lon, sut_height_m,
                                eoir_sensor_preset, sut_eoir_signature, elevation_grid,
                            )
                            self._eoir_by_marker_id[marker.id] = eoir_result.detection_probability
```

(This hoists `sut_eoir_signature_id`/`sut_eoir_signature` inside the per-marker loop rather than above it, unlike `sut_radar_preset` - acceptable here since it's only resolved when `eoir_sensor_preset` is already not None, i.e. rarely on every tick for every marker; hoisting it above the loop as a further optimization is reasonable future cleanup, not required for this task.)

Update the `_emitters_panel.refresh(...)` call site in `_on_sample`:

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
                self._eoir_by_marker_id,
            )
```

Wire the new signal right after the existing `sut_radar_preset_changed` connection:

```python
        self._flightgear_launcher_panel.sut_eoir_signature_changed.connect(self._settings_store.set_sut_eoir_signature_preset_id)
```

Restore the persisted value at startup right after the existing `set_sut_radar_preset` restore call:

```python
        self._flightgear_launcher_panel.set_sut_eoir_signature(self._settings_store.get_sut_eoir_signature_preset_id())
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_eoir_wiring.py`
Expected: prints Cases 1-3 then `ALL_CHECKS_PASSED`

Also re-run `test_eoir_presets.py`, `test_eoir_detection.py`, `test_eoir_marker_persistence.py`, and `test_add_emitter_eoir_field.py` (Tasks 1-4) to confirm nothing regressed.

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/flightgear_launcher_panel.py fgcore/gui/widgets/emitters_panel.py fgcore/gui/main_window.py
git commit -m "feat: wire EOIR detection into the 1Hz LOS loop and the Emitters tab"
```

---

## Known limitations carried from the spec (not this plan's job to resolve)

- `n50=1.0` and the 23km visibility constant are both real-but-contested/fixed-not-weather-linked v1 simplifications, same caveat as every other preset/constant in this project.
- "SUT detects emitter" and ground/marine/ship EOIR sensors are both natural, narrow follow-ups, not built here.
- All preset numeric values are illustrative first-pass figures.
- This is a from-first-principles two-gate combination, not the proprietary NVESD TTP model.
