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

The 8 real-RF fields below (transmit_power_dbm through system_losses_db)
are a SEPARATE, opt-in specification - see docs/superpowers/specs/
2026-11-11-dbm-radar-link-budget-design.md. They are only ever read by
the Add Emitter dialog to pre-fill a newly-placed emitter's own editable
fields (fgcore.los.detection.compute_detection_probability_from_rf never
reads a RadarPreset directly). Their values are realistic for the named
radar class, NOT reverse-engineered to reproduce reference_range_km/
reference_rcs_m2 exactly - that spec's section 5.3 shows the real single-
pulse range these numbers give (shorter than the abstract spec, since
real spec-sheet ranges usually assume multi-pulse integration, out of
scope for this engine) and why that's an accepted, documented difference,
not a bug.
"""

from dataclasses import dataclass


@dataclass
class RadarPreset:
    name: str
    reference_range_km: float
    reference_rcs_m2: float
    pfa: float  # false-alarm probability this reference range/RCS pair is specified at
    intercept_range_km: float  # one-way RWR passive-detection range - see 2026-09-30-rwr-link-physics-design.md
    transmit_power_dbm: float
    antenna_gain_dbi: float
    frequency_mhz: float
    pulse_width_us: float
    pri_us: float
    receiver_bandwidth_mhz: float
    noise_figure_db: float
    system_losses_db: float


RADAR_PRESETS: dict[str, RadarPreset] = {
    "Long-range search radar": RadarPreset(
        name="Long-range search radar", reference_range_km=400.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=650.0,
        transmit_power_dbm=90.0, antenna_gain_dbi=35.0, frequency_mhz=1300.0,
        pulse_width_us=2.0, pri_us=1500.0, receiver_bandwidth_mhz=0.5,
        noise_figure_db=4.0, system_losses_db=0.0,
    ),
    "Fire-control radar": RadarPreset(
        name="Fire-control radar", reference_range_km=150.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=280.0,
        transmit_power_dbm=80.0, antenna_gain_dbi=38.0, frequency_mhz=9500.0,
        pulse_width_us=1.0, pri_us=500.0, receiver_bandwidth_mhz=1.0,
        noise_figure_db=4.0, system_losses_db=0.0,
    ),
    "Short-range acquisition radar": RadarPreset(
        name="Short-range acquisition radar", reference_range_km=50.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=100.0,
        transmit_power_dbm=73.0, antenna_gain_dbi=32.0, frequency_mhz=9000.0,
        pulse_width_us=0.5, pri_us=250.0, receiver_bandwidth_mhz=2.0,
        noise_figure_db=4.0, system_losses_db=0.0,
    ),
}
