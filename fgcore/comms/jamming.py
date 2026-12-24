"""Noise jamming maths (C3b, spec sections 4.2 to 4.4): the jamming
power a victim receiver collects in its own band, a radar's Pd and J/S
under jamming, and its burn-through range. Pure functions over plain
numbers and JammerSource records; MainWindow and fgcore.comms.links
build the sources (who jams, from where, with what ERP), this module
only does the arithmetic. Plain Python, no Qt.

Sources: Adamy, *EW 101* (J/S, burn-through); Schleher, *Electronic
Warfare in the Information Age* (noise jamming in a receiver's band);
Skolnik, *Introduction to Radar Systems* (the radar equation); ITU-R
P.525 (free-space loss)."""

import math
from dataclasses import dataclass, field

from fgcore.comms.link_budget import band_overlap_mhz
from fgcore.los.detection import detection_probability_from_snr, free_space_path_loss_db, required_snr_for_pd

# Burn-through search (spec 4.4): bisection between 1 m and twice the
# radar's unjammed 0.5-Pd range along the current bearing, 60 halvings.
BURN_THROUGH_MIN_KM = 0.001
BURN_THROUGH_ITERATIONS = 60
BURN_THROUGH_PD = 0.5


@dataclass(frozen=True)
class JammerSource:
    """One enabled jammer as one victim owner sees it this tick.
    azimuth_deg / elevation_deg / range_km: from the victim owner to the
    jammer's owner (the victim antenna's gain is read in that
    direction). erp_dbm: the jammer's ERP toward the victim owner (a
    Simple jammer's eirp_dbm; a Complex one's power - line loss + its
    antenna's gain toward the victim). frequency_mhz / bandwidth_mhz:
    the jammer's centre and width. self_protection: the jammer is on
    the radar's own target, so it moves with the target in the
    burn-through search (spec 4.4); False for every other use."""
    attachment_id: int
    owner: int | None
    azimuth_deg: float
    elevation_deg: float
    range_km: float
    erp_dbm: float
    frequency_mhz: float
    bandwidth_mhz: float
    self_protection: bool = False
    # Group C (spec 4.3): the jammer's polarization dict (None = not modelled).
    polarization: dict | None = None


@dataclass
class JamTotal:
    """The jamming one victim receiver collects this tick. j_dbm: the
    total in its band, every jammer added in linear power. self_mw /
    standoff_mw: the same total split into self-protection and stand-off
    jammers, in mW, for the burn-through search. by_jammer: each
    contributing jammer's attachment id -> its own J in dBm (zero-overlap
    jammers are left out)."""
    j_dbm: float
    self_mw: float
    standoff_mw: float
    by_jammer: dict[int, float] = field(default_factory=dict)


def dbm_to_mw(dbm: float) -> float:
    """A power in dBm as mW: 10^(dBm / 10)."""
    return 10.0 ** (dbm / 10.0)


def mw_to_dbm(mw: float) -> float:
    """A power in mW as dBm: 10 log10(mW)."""
    return 10.0 * math.log10(mw)


def jammer_dbm(
    erp_dbm: float, range_km: float, victim_frequency_mhz: float, victim_gain_dbi: float,
    overlap_mhz: float, jammer_bandwidth_mhz: float,
) -> float:
    """One jammer's power in the victim's band (spec 4.2):
    J = ERP - FSPL(R, f_victim) + G_victim + 10 log10(overlap / B_j).
    The jammer spreads its ERP evenly over its own bandwidth B_j, so the
    victim collects the share that falls inside its band (overlap MHz);
    the path loss is taken at the victim's frequency, where that share
    is received."""
    return (erp_dbm - free_space_path_loss_db(range_km, victim_frequency_mhz) + victim_gain_dbi
            + 10.0 * math.log10(overlap_mhz / jammer_bandwidth_mhz))


def jamming_in_band(sources, victim_frequency_mhz: float, victim_bandwidth_mhz: float, gain_toward,
                    victim_polarization: dict | None = None) -> JamTotal | None:
    """The total jamming in a victim's band [f +- B/2] from every source
    whose band [f_j +- B_j/2] overlaps it; gain_toward(azimuth_deg,
    elevation_deg) gives the victim antenna's gain in dBi toward a
    jammer. Sources that don't overlap the band add nothing. None when
    no source overlaps, so callers can keep their unjammed path exactly
    as it was. victim_polarization: the victim's polarization dict (group C);
    each jammer loses polarization_loss_db(its polarization, the victim's)."""
    from fgcore.los.rf_environment import polarization_loss_db

    by_jammer: dict[int, float] = {}
    self_mw = standoff_mw = 0.0
    for source in sources:
        overlap = band_overlap_mhz(source.frequency_mhz, source.bandwidth_mhz, victim_frequency_mhz,
                                   victim_bandwidth_mhz)
        if overlap <= 0.0:
            continue
        j = jammer_dbm(source.erp_dbm, source.range_km, victim_frequency_mhz,
                       gain_toward(source.azimuth_deg, source.elevation_deg), overlap, source.bandwidth_mhz)
        j -= polarization_loss_db(source.polarization, victim_polarization)
        by_jammer[source.attachment_id] = j
        if source.self_protection:
            self_mw += dbm_to_mw(j)
        else:
            standoff_mw += dbm_to_mw(j)
    if not by_jammer:
        return None
    return JamTotal(mw_to_dbm(self_mw + standoff_mw), self_mw, standoff_mw, by_jammer)


def jammed_snr(snr_linear: float, j_over_n_linear: float) -> float:
    """Signal over noise plus jamming, S/(N+J) = SNR / (1 + J/N), all
    linear (spec 4.3). With J/N = 0 it returns snr_linear unchanged."""
    return snr_linear / (1.0 + j_over_n_linear)


def burn_through_km(
    snr_now: float, range_now_km: float, jn_standoff: float, jn_self_now: float, pfa: float, detector=None,
) -> float | None:
    """The range from the radar, along the current bearing, at which its
    Pd under jamming falls to 0.5 (spec 4.4). snr_now: the unjammed
    linear SNR at range_now_km; the radar equation makes it scale as
    (R_now / R)^4 along that line. jn_standoff: linear J/N from stand-off
    jammers, which stay where they are. jn_self_now: linear J/N now from
    self-protection jammers, which ride on the target and scale as
    (R_now / R)^2. Bisection on R between BURN_THROUGH_MIN_KM and twice
    the unjammed 0.5-Pd range R_now * (SNR_now / SNR_required)^(1/4),
    BURN_THROUGH_ITERATIONS halvings; Pd falls monotonically with R
    because S/(N+J) does. None when there is no signal (snr_now <= 0) or
    the Pd stays below 0.5 even at the shortest range. detector: the
    radar's fgcore.los.pulse_integration.Detector (group C) - its pd and
    required_snr replace the single-pulse formulas; None = single pulse at
    pfa, as before."""
    pd_of = detector.pd if detector is not None else (lambda snr: detection_probability_from_snr(snr, pfa))
    snr_for = detector.required_snr if detector is not None else (lambda pd: required_snr_for_pd(pd, pfa))
    if snr_now <= 0.0 or range_now_km <= 0.0:
        return None

    def pd_at(range_km: float) -> float:
        ratio = range_now_km / range_km
        snr = snr_now * ratio ** 4
        return pd_of(jammed_snr(snr, jn_standoff + jn_self_now * ratio ** 2))

    unjammed_km = range_now_km * (snr_now / snr_for(BURN_THROUGH_PD)) ** 0.25
    low, high = BURN_THROUGH_MIN_KM, max(2.0 * unjammed_km, BURN_THROUGH_MIN_KM)
    if pd_at(low) < BURN_THROUGH_PD:
        return None
    if pd_at(high) >= BURN_THROUGH_PD:
        return high
    for _ in range(BURN_THROUGH_ITERATIONS):
        middle = (low + high) / 2.0
        if pd_at(middle) >= BURN_THROUGH_PD:
            low = middle
        else:
            high = middle
    return low


def j_to_s_db(j_dbm: float, s_dbm: float) -> float:
    """J/S in dB: jamming power over signal power at the receiver, both
    dBm (positive = the jamming is stronger)."""
    return j_dbm - s_dbm
