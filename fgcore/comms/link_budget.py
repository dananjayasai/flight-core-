"""Communication link budget arithmetic: receiver noise temperature and
G/T, C/N0, Eb/N0, C/N, link status, relay chaining and frequency-band
overlap. See docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md,
sections 2.3 to 2.9.

Powers are in dBm, so Boltzmann's constant is -198.6 dBm/K/Hz
(-228.6 dBW/K/Hz + 30). The noise temperature of a lossy line ahead of
a receiver follows Pozar, Microwave Engineering (cascade formula); the
budget follows Sklar, Digital Communications. Plain Python, no Qt."""

import math

BOLTZMANN_DBM_PER_K_HZ = -198.6
T0_K = 290.0

STATUS_UP = "Up"
STATUS_MARGINAL = "Marginal"
STATUS_DOWN = "Down"


def system_temperature_k(antenna_temp_k: float, line_loss_db: float, noise_figure_db: float) -> float:
    """System noise temperature referred to the antenna terminal, for an
    antenna (temperature T_a) feeding a lossy line (loss L) and then a
    receiver (noise figure F): T_sys = T_a + T0 (L - 1) + L T0 (F - 1),
    with L and F as linear ratios and T0 = 290 K. The line loss is
    counted here, in the noise, and must not also be subtracted from the
    signal."""
    loss = 10.0 ** (line_loss_db / 10.0)
    figure = 10.0 ** (noise_figure_db / 10.0)
    return antenna_temp_k + T0_K * (loss - 1.0) + loss * T0_K * (figure - 1.0)


def g_over_t_dbk(gain_dbi: float, system_temp_k: float) -> float:
    """Receiver figure of merit G/T in dB/K: gain in dBi minus
    10 log10 of the system temperature in kelvin."""
    return gain_dbi - 10.0 * math.log10(system_temp_k)


def cn0_dbhz(eirp_dbm: float, path_loss_db: float, gt_dbk: float) -> float:
    """Carrier-to-noise-density ratio C/N0 in dB-Hz:
    EIRP - path loss + G/T - k, with k = -198.6 dBm/K/Hz."""
    return eirp_dbm - path_loss_db + gt_dbk - BOLTZMANN_DBM_PER_K_HZ


def ebno_from_cn0_db(cn0_db: float, data_rate_bps: float) -> float:
    """Eb/N0 in dB: C/N0 minus 10 log10 of the data rate in bit/s."""
    return cn0_db - 10.0 * math.log10(data_rate_bps)


def cn_from_cn0_db(cn0_db: float, bandwidth_hz: float) -> float:
    """C/N in dB: C/N0 minus 10 log10 of the noise bandwidth in Hz."""
    return cn0_db - 10.0 * math.log10(bandwidth_hz)


def link_status(margin_db: float, marginal_below_db: float) -> str:
    """Up when the margin is at least marginal_below_db, Marginal when it
    is 0 or more but below that, Down when it is negative."""
    if margin_db >= marginal_below_db:
        return STATUS_UP
    if margin_db >= 0.0:
        return STATUS_MARGINAL
    return STATUS_DOWN


def combine_bent_pipe_cn0_db(cn0_values_db: list[float]) -> float:
    """End-to-end C/N0 of hops chained through bent-pipe (amplify and
    forward) relays: each hop's noise adds, so the linear inverses add,
    1 / (C/N0)_end = sum of 1 / (C/N0)_hop. Two equal hops lose 3.01 dB."""
    inverse_sum = sum(10.0 ** (-value / 10.0) for value in cn0_values_db)
    return -10.0 * math.log10(inverse_sum)


def combine_regenerative_ber(bers: list[float]) -> float:
    """End-to-end BER of segments joined by regenerative (decode and
    forward) relays: a bit arrives wrong when an odd number of segments
    flip it, so the segments fold pairwise as p = p1 (1 - p2) + p2 (1 - p1)."""
    total = 0.0
    for value in bers:
        total = total * (1.0 - value) + value * (1.0 - total)
    return total


def band_overlap_mhz(centre1_mhz: float, width1_mhz: float, centre2_mhz: float, width2_mhz: float) -> float:
    """Width in MHz of the overlap of two bands given as centre and full
    width; 0 when they do not overlap or only touch at an edge."""
    low = max(centre1_mhz - width1_mhz / 2.0, centre2_mhz - width2_mhz / 2.0)
    high = min(centre1_mhz + width1_mhz / 2.0, centre2_mhz + width2_mhz / 2.0)
    return max(0.0, high - low)


def range_at_zero_margin_km(range_km: float, margin_db: float) -> float:
    """The free-space range at which a link with margin_db at range_km
    would have exactly 0 dB margin: path loss grows 20 dB per decade of
    range, so the range scales by 10^(margin / 20)."""
    return range_km * 10.0 ** (margin_db / 20.0)
