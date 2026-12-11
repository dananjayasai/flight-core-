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
from fgcore.comms.modulation import MODULATIONS, ber, ber_uncoded, required_ebno_db, signal_bandwidth_hz  # noqa: E402
from fgcore.los.detection import free_space_path_loss_db  # noqa: E402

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

print("COMMS_PHYSICS_OK")
