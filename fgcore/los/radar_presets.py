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
