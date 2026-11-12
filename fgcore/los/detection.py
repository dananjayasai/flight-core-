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
    slant ranges; callers pass an actual computed AccessReading range.
    Clamped to a 1m floor anyway as cheap insurance - this runs inside
    the same 1Hz LOS tick as the pre-existing 3D-view LOS lines, so an
    uncaught ZeroDivisionError here would have a disproportionate blast
    radius (killing that whole tick, not just this one reading)."""
    range_m = max(range_km * 1000.0, 1.0)
    snr = radar_k * rcs_m2 / (range_m ** 4)
    return detection_probability_from_snr(snr, pfa)


# --------------------------------------------------------------------------
# Real-RF link-budget path (opt-in - see docs/superpowers/specs/2026-11-11-
# dbm-radar-link-budget-design.md). Every function above this point is
# unchanged and still used by any emitter whose new MapMarker RF fields are
# None. These functions are the real-physics sibling, used only when all 8
# fields are set.

_C_M_PER_S = 2.99792458e8  # speed of light


def wavelength_m(frequency_mhz: float) -> float:
    """Carrier wavelength from frequency in MHz."""
    return _C_M_PER_S / (frequency_mhz * 1e6)


def received_power_dbm(
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    range_km: float, rcs_m2: float, system_losses_db: float,
) -> float:
    """Standard monostatic radar range equation, in dB form:
    Pr[dBm] = Pt + 2G + 20*log10(lambda) + 10*log10(sigma)
              - 30*log10(4*pi) - 40*log10(R[m]) - L
    Monostatic (one antenna, Gt=Gr=G) matches every emitter in this
    codebase today - no bistatic geometry exists elsewhere to generalize
    from. range_km is floored the same way compute_detection_probability
    already floors it (1m), for the same reason (a same-tick zero-range
    read must not raise ValueError from log10(0))."""
    range_m = max(range_km * 1000.0, 1.0)
    lam = wavelength_m(frequency_mhz)
    return (
        transmit_power_dbm + 2 * antenna_gain_dbi + 20 * math.log10(lam)
        + 10 * math.log10(rcs_m2) - 30 * math.log10(4 * math.pi)
        - 40 * math.log10(range_m) - system_losses_db
    )


def receiver_noise_floor_dbm(receiver_bandwidth_mhz: float, noise_figure_db: float) -> float:
    """Thermal noise floor: Pn = -174 dBm/Hz (at 290K) + 10*log10(B_Hz) + NF."""
    return -174.0 + 10 * math.log10(receiver_bandwidth_mhz * 1e6) + noise_figure_db


def snr_linear_from_dbm(received_power_dbm_val: float, noise_floor_dbm: float) -> float:
    """SNR in dB is the subtraction; converted here to the LINEAR ratio
    detection_probability_from_snr requires (same convention as every
    other caller of that function - see its own docstring)."""
    return 10.0 ** ((received_power_dbm_val - noise_floor_dbm) / 10.0)


def compute_detection_probability_from_rf(
    range_km: float, rcs_m2: float, pfa: float,
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    receiver_bandwidth_mhz: float, noise_figure_db: float, system_losses_db: float,
) -> tuple[float, float]:
    """The real-RF sibling of compute_detection_probability. Returns
    (detection_probability, received_power_dbm) - the second value is
    what the Emitters tab's "Signal (dBm)" column shows (Task 5); the
    first goes through detection_probability_from_snr UNCHANGED, the
    exact same function the existing radar_k-based path already uses."""
    pr = received_power_dbm(transmit_power_dbm, antenna_gain_dbi, frequency_mhz, range_km, rcs_m2, system_losses_db)
    pn = receiver_noise_floor_dbm(receiver_bandwidth_mhz, noise_figure_db)
    snr = snr_linear_from_dbm(pr, pn)
    return detection_probability_from_snr(snr, pfa), pr


# --------------------------------------------------------------------------
# One-way link budget (opt-in - see docs/superpowers/specs/2026-11-12-pdw-
# export-design.md). A PDW represents a pulse the SUT's receiver intercepts
# DIRECTLY from the emitter - no RCS term, no round trip, R^2 free-space
# falloff instead of the monostatic equation's R^4. A genuinely different
# physical mechanism from received_power_dbm above - do not conflate them.

def free_space_path_loss_db(range_km: float, frequency_mhz: float) -> float:
    """Standard free-space path loss, range in km and frequency in MHz:
    FSPL[dB] = 20*log10(range_km) + 20*log10(frequency_mhz) + 32.44
    (the well-known constant for these specific units - independently
    re-derivable from FSPL[dB] = 20*log10(4*pi*d/lambda)). range_km is
    floored the same way received_power_dbm already floors range (a
    same-row zero-range read must not raise ValueError from log10(0))."""
    range_km = max(range_km, 0.001)  # 1m floor, in km
    return 20 * math.log10(range_km) + 20 * math.log10(frequency_mhz) + 32.44


def received_power_dbm_one_way(
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    range_km: float, system_losses_db: float, receiver_gain_dbi: float = 0.0,
) -> float:
    """One-way link budget (emitter transmits, SUT's receiver intercepts
    directly) - the physical mechanism a PDW represents, distinct from
    received_power_dbm's monostatic round-trip reflection equation above.
    Pr[dBm] = Pt + Gt + Gr - FSPL - L. receiver_gain_dbi defaults to 0.0
    (omnidirectional) - no SUT receive-antenna gain setting exists
    anywhere in this app today; a documented simplification, not an
    oversight (see the spec's own scope section)."""
    return (
        transmit_power_dbm + antenna_gain_dbi + receiver_gain_dbi
        - free_space_path_loss_db(range_km, frequency_mhz) - system_losses_db
    )
