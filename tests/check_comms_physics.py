"""Self-check of the communication-link physics in fgcore/comms (STK
parity sub-project C3): BER and required Eb/N0 against the textbook
table, noise temperature, the default link budget, relay chaining and
band overlap. Run from the repository root:

    python tests/check_comms_physics.py

It prints COMMS_PHYSICS_OK when every check passes and stops at the
first failing assert otherwise. Plain asserts, no test framework."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.comms.link_budget import (  # noqa: E402
    STATUS_DOWN, STATUS_MARGINAL, STATUS_UP, band_overlap_mhz, cn0_dbhz, combine_bent_pipe_cn0_db,
    combine_regenerative_ber, ebno_from_cn0_db, g_over_t_dbk, link_status, range_at_zero_margin_km,
    system_temperature_k,
)
from fgcore.comms.jamming import (  # noqa: E402
    JammerSource, burn_through_km, jammed_snr, jammer_dbm, jamming_in_band, j_to_s_db,
)
from fgcore.comms.modulation import MODULATIONS, ber, ber_uncoded, required_ebno_db, signal_bandwidth_hz  # noqa: E402
from fgcore.los.detection import (  # noqa: E402
    compute_detection_probability_from_rf, detection_probability_from_snr, free_space_path_loss_db,
    received_power_dbm, receiver_noise_floor_dbm, required_snr_for_pd, snr_linear_from_dbm,
)

# Required uncoded Eb/N0 (dB) at BER 1e-6 and 1e-5: spec section 2.6.
TABLE = {
    "BPSK": (10.53, 9.59), "QPSK": (10.53, 9.59), "OQPSK": (10.53, 9.59), "MSK": (10.53, 9.59),
    "8PSK": (13.95, 12.97), "16PSK": (18.44, 17.44), "DPSK": (11.18, 10.34), "FSK": (14.19, 13.35),
    "16QAM": (14.40, 13.43), "64QAM": (18.78, 17.79), "256QAM": (23.51, 22.50),
}
assert set(TABLE) == set(MODULATIONS)
for name, (at_1e6, at_1e5) in TABLE.items():
    assert abs(required_ebno_db(name, 1e-6) - at_1e6) <= 0.02, (name, required_ebno_db(name, 1e-6))
    assert abs(required_ebno_db(name, 1e-5) - at_1e5) <= 0.02, (name, required_ebno_db(name, 1e-5))
    # BER falls as Eb/N0 rises, and never exceeds a coin toss.
    values = [ber_uncoded(name, x / 2.0) for x in range(-20, 61)]
    assert all(a >= b for a, b in zip(values, values[1:])), name
    assert max(values) <= 0.5
    # Coding gain shifts the curve and the requirement by exactly its value.
    assert abs(required_ebno_db(name, 1e-6, 5.0) - (required_ebno_db(name, 1e-6) - 5.0)) < 1e-12
    assert ber(name, 7.0, 3.0) == ber_uncoded(name, 10.0)

# Automatic signal bandwidth.
assert abs(signal_bandwidth_hz("QPSK", 1e6) - 0.675e6) < 1e-6
assert signal_bandwidth_hz("MSK", 1e6) == 1.5e6
assert signal_bandwidth_hz("FSK", 1e6) == 2e6

# System temperature: NF 3 dB with no line loss and a 290 K antenna is
# about 580 K; a 2 dB line adds T0 (L - 1) and scales the receiver term by L.
t_3db = system_temperature_k(290.0, 0.0, 3.0)
assert abs(t_3db - (290.0 + 290.0 * (10 ** 0.3 - 1.0))) < 1e-9 and abs(t_3db - 578.6) < 0.1
loss = 10 ** 0.2
expected = 290.0 + 290.0 * (loss - 1.0) + loss * 290.0 * (10 ** 0.3 - 1.0)
assert abs(system_temperature_k(290.0, 2.0, 3.0) - expected) < 1e-9
assert abs(g_over_t_dbk(0.0, 580.0) - (-27.63)) < 0.01

# The default pair at 100 km (spec 3.1): EIRP 50 dBm, G/T -28 dB/K, 1000 MHz, 1 Mbit/s QPSK.
fspl = free_space_path_loss_db(100.0, 1000.0)
assert abs(fspl - 132.44) < 0.01
cn0 = cn0_dbhz(50.0, fspl, -28.0)
assert abs(cn0 - 88.16) < 0.01
ebno = ebno_from_cn0_db(cn0, 1e6)
margin = ebno - required_ebno_db("QPSK", 1e-6)
assert abs(margin - 17.63) < 0.02
assert link_status(margin, 3.0) == STATUS_UP
assert link_status(2.0, 3.0) == STATUS_MARGINAL and link_status(0.0, 3.0) == STATUS_MARGINAL
assert link_status(-0.1, 3.0) == STATUS_DOWN
# 0 dB margin is reached 10^(margin/20) times further out.
assert abs(range_at_zero_margin_km(100.0, 20.0) - 1000.0) < 1e-9

# Relays: two equal bent-pipe hops lose 3.01 dB; regenerative BERs fold.
assert abs(combine_bent_pipe_cn0_db([80.0, 80.0]) - (80.0 - 10 * math.log10(2))) < 1e-9
assert abs(combine_bent_pipe_cn0_db([80.0]) - 80.0) < 1e-9
assert abs(combine_regenerative_ber([1e-6, 1e-6]) - (2e-6 - 2e-12)) < 1e-18
assert combine_regenerative_ber([0.5, 0.5]) == 0.5

# Band overlap: full, partial, none, touching edges.
assert band_overlap_mhz(1000.0, 10.0, 1000.0, 2.0) == 2.0
assert abs(band_overlap_mhz(1000.0, 10.0, 1006.0, 4.0) - 1.0) < 1e-9
assert band_overlap_mhz(1000.0, 2.0, 1100.0, 2.0) == 0.0
assert band_overlap_mhz(1000.0, 2.0, 1002.0, 2.0) == 0.0

# C3b jamming (spec 4.1 to 4.4).
# J = 0 leaves the SNR, and so the Pd, bit-identical to the unjammed radar.
pr = received_power_dbm(80.0, 38.0, 9500.0, 60.0, 5.0, 0.0)
pn = receiver_noise_floor_dbm(1.0, 4.0)
snr = snr_linear_from_dbm(pr, pn)
assert jammed_snr(snr, 0.0) == snr
pd_unjammed, _signal = compute_detection_probability_from_rf(60.0, 5.0, 1e-6, 80.0, 38.0, 9500.0, 1.0, 4.0, 0.0)
assert detection_probability_from_snr(jammed_snr(snr, 0.0), 1e-6) == pd_unjammed
# The spec 4.1 example: the default barrage jammer (ERP 70 dBm, 10 GHz
# centre, 4000 MHz wide) against the Fire-control preset (9500 MHz, 38 dBi,
# 1 MHz, NF 4 dB) at 50 km: J = -74.0 dBm, N = -110 dBm, J/N = 36.0 dB.
j = jammer_dbm(70.0, 50.0, 9500.0, 38.0, 1.0, 4000.0)
assert abs(j - (-74.0)) < 0.05, j
assert abs(receiver_noise_floor_dbm(1.0, 4.0) - (-110.0)) < 1e-9
assert abs((j - receiver_noise_floor_dbm(1.0, 4.0)) - 36.0) < 0.05
# J/S is J minus S in dB: positive when the jamming is the stronger.
s_dbm = received_power_dbm(80.0, 38.0, 9500.0, 50.0, 5.0, 0.0)
assert abs(j_to_s_db(j, s_dbm) - (j - s_dbm)) < 1e-12 and j_to_s_db(j, s_dbm) > 0.0
# In-band sum: two equal jammers add 3.01 dB; a jammer outside the band adds nothing.
def source(attachment_id, frequency, width, self_protection=False):
    return JammerSource(attachment_id, 7, 0.0, 0.0, 50.0, 70.0, frequency, width, self_protection)
one = jamming_in_band([source(1, 10000.0, 4000.0)], 9500.0, 1.0, lambda az, el: 38.0)
two = jamming_in_band([source(1, 10000.0, 4000.0), source(2, 10000.0, 4000.0)], 9500.0, 1.0, lambda az, el: 38.0)
assert abs(two.j_dbm - one.j_dbm - 10 * math.log10(2)) < 1e-9 and set(two.by_jammer) == {1, 2}
assert jamming_in_band([source(3, 3000.0, 10.0)], 9500.0, 1.0, lambda az, el: 38.0) is None
mixed = jamming_in_band([source(1, 10000.0, 4000.0, True), source(2, 10000.0, 4000.0)], 9500.0, 1.0,
                        lambda az, el: 38.0)
assert abs(mixed.self_mw - mixed.standoff_mw) < 1e-30 and mixed.self_mw > 0.0
# Burn-through against the closed form (spec 4.4): a self-protection jammer,
# J/N >> 1, an RF radar with no losses. R_bt = sqrt(Pt G sigma / (4 pi
# ERP_inband (S/J)_req)), ERP_inband = ERP x overlap / B_j, G the radar's
# gain toward the target (the jammer on it shares that direction).
pt_dbm, gain_dbi, sigma, pfa = 80.0, 38.0, 5.0, 1e-6
erp_dbm, jam_width, rx_width = 40.0, 10.0, 1.0
range_now = 100.0
pr_now = received_power_dbm(pt_dbm, gain_dbi, 9500.0, range_now, sigma, 0.0)
noise = receiver_noise_floor_dbm(rx_width, 4.0)
j_now = jammer_dbm(erp_dbm, range_now, 9500.0, gain_dbi, rx_width, jam_width)
solved = burn_through_km(snr_linear_from_dbm(pr_now, noise), range_now, 0.0, 10 ** ((j_now - noise) / 10.0), pfa)
erp_inband_mw = 10 ** (erp_dbm / 10.0) * rx_width / jam_width
closed_m = math.sqrt(10 ** (pt_dbm / 10.0) * 10 ** (gain_dbi / 10.0) * sigma
                     / (4 * math.pi * erp_inband_mw * required_snr_for_pd(0.5, pfa)))
assert abs(solved * 1000.0 - closed_m) / closed_m < 0.005, (solved, closed_m / 1000.0)
# A stand-off jammer that stays put: Pd 0.5 exactly at the solved range.
snr_now = snr_linear_from_dbm(pr_now, noise)
standoff = burn_through_km(snr_now, range_now, 1000.0, 0.0, pfa)
at = snr_now * (range_now / standoff) ** 4
assert abs(detection_probability_from_snr(jammed_snr(at, 1000.0), pfa) - 0.5) < 1e-6
# No signal, or a Pd below 0.5 even at 1 m, gives no burn-through range.
assert burn_through_km(0.0, 50.0, 1.0, 0.0, pfa) is None
assert burn_through_km(1e-30, 50.0, 1e30, 0.0, pfa) is None

print("COMMS_PHYSICS_OK")
