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
