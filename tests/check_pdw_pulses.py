"""Check for fgcore/pdw/pulses.py (PDW live stream spec 2.1, 4): PRI
spacing across windows, merge order, amplitude against the link budget,
scan bursts, line-of-sight and sensitivity cuts, pause, sources leaving and
returning, pdw_rate and busiest. Prints PDW_PULSES_OK.

Run from the repo root:  python tests/check_pdw_pulses.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fgcore.attachments.model import (  # noqa: E402
    MODEL_GAUSSIAN, SCAN_ROTATING, AntennaSettings, Attachment, AttachmentType, RadarSettings,
)
from fgcore.los.attachment_detection import EndState, antenna_boresight, beam_gain, target_az_el_range  # noqa: E402
from fgcore.los.detection import free_space_path_loss_db  # noqa: E402
from fgcore.pdw.pulses import (  # noqa: E402
    PS_PER_S, PulseGenerator, RadarSource, busiest, pdw_rate, radar_source, received_power_dbm,
)

MS = PS_PER_S // 1000


def source(key, pri_us, power=-50.0):
    """A test source with a constant (or callable) power."""
    power_at = power if callable(power) else (lambda _t: power)
    return RadarSource(key, f"R{key}", 9400.0, pri_us, 1.0, power_at)


# 1. PRI spacing is exact across window boundaries (1000 us PRI, 7 windows of 0.3 ms .. 2.1 ms).
gen = PulseGenerator(-90.0)
toas = []
edges = [0, 300_000_000, 1_300_000_000, 1_300_000_000, 2_100_000_000, 5_000_000_000]
for t0, t1 in zip(edges, edges[1:]):
    toas += [p.toa_ps for p in gen.window([source(1, 1000.0)], t0, t1)]
assert toas == [0, 1_000_000_000, 2_000_000_000, 3_000_000_000, 4_000_000_000], toas

# 2. Two radars merge in time order.
gen = PulseGenerator(-90.0)
merged = gen.window([source(1, 300.0), source(2, 700.0)], 0, 2 * MS)
assert [p.toa_ps for p in merged] == sorted(p.toa_ps for p in merged)
assert {p.source_key for p in merged} == {1, 2} and len(merged) == 7 + 3, len(merged)

# 3. Amplitude = transmit power + gain - FSPL + extra gains (sector antenna: the RF gain).
rf = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 30.0, "frequency_mhz": 9400.0, "pulse_width_us": 1.0,
      "pri_us": 1000.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 3.0, "system_losses_db": 2.0}
radar = Attachment(AttachmentType.RADAR, "Radar", radar=RadarSettings("Fire-control radar", rf=rf,
                   gains_losses=[{"name": "cable", "db": -1.5}]), id=11, owner_marker_id=5)
tx = EndState(12.9, 77.6, 900.0, None, False)
sut = EndState(13.2, 77.6, 3000.0, 0.0, True)
_az, _el, range_km = target_az_el_range(tx, sut)
expected = 80.0 + 30.0 - free_space_path_loss_db(range_km, 9400.0) - 1.5
got = received_power_dbm(radar, None, tx, sut, 0.0, None, None)
assert abs(got - expected) < 1e-9, (got, expected)

# ...and a rotating pattern antenna gives the pattern's gain at that pulse's own boresight.
antenna = AntennaSettings(model=MODEL_GAUSSIAN, beamwidth_az_deg=3.0, beamwidth_el_deg=10.0, peak_gain_dbi=30.0,
                          scan=SCAN_ROTATING, scan_period_s=4.0)
az, el, range_km = target_az_el_range(tx, sut)
for t_s in (0.0, 0.7, 2.0):
    gain = beam_gain(antenna, 9400.0, antenna_boresight(antenna, tx, t_s, None), az, el).gain_dbi
    want = 80.0 + gain - free_space_path_loss_db(range_km, 9400.0) - 1.5
    assert abs(received_power_dbm(radar, antenna, tx, sut, t_s, None, None) - want) < 1e-9

# 4. The rotating radar is heard in bursts, once per 4 s scan, when its beam crosses the SUT (north).
src = radar_source(radar, antenna, "Site / Radar", tx, sut, None, None)
gen = PulseGenerator(-60.0)
heard = gen.window([src], 0, 12 * PS_PER_S)
bursts = [heard[0].toa_ps] + [b.toa_ps for a, b in zip(heard, heard[1:]) if b.toa_ps - a.toa_ps > PS_PER_S]
# The beam starts at azimuth 0, on the SUT, so t = 0 is the tail of a pass;
# then a pass every scan period.
assert len(bursts) == 4 and bursts[0] == 0, bursts
gaps = [(b - a) / PS_PER_S for a, b in zip(bursts[1:], bursts[2:])]
assert all(abs(g - 4.0) < 0.01 for g in gaps), gaps
assert len(heard) < 12_000 / 10, "only the beam's pass over the SUT is heard"

# 5. No power (out of sight) gives no pulses; below sensitivity is cut.
gen = PulseGenerator(-70.0)
assert gen.window([source(1, 100.0, lambda _t: None)], 0, MS) == []
assert gen.window([source(2, 100.0, -70.5)], 0, MS) == []
assert len(gen.window([source(3, 100.0, -69.5)], 0, MS)) == 10

# 6. Pause: the same window end again gives nothing, then spacing continues.
gen = PulseGenerator(-90.0)
first = gen.window([source(1, 400.0)], 0, MS)
assert gen.window([source(1, 400.0)], MS, MS) == []
after = gen.window([source(1, 400.0)], MS, 2 * MS)
assert [p.toa_ps for p in first + after] == [i * 400_000_000 for i in range(5)]

# 7. A source that leaves forgets its counter and restarts at the window start.
gen = PulseGenerator(-90.0)
gen.window([source(1, 300.0)], 0, MS)
gen.window([], MS, 2 * MS)
back = gen.window([source(1, 300.0)], 2 * MS + 5, 3 * MS)
assert back[0].toa_ps == 2 * MS + 5

# 8. pdw_rate and busiest.
srcs = [source(1, 1000.0), source(2, 10.0), source(3, 250.0), source(4, 2000.0)]
assert math.isclose(pdw_rate(srcs), 1000 + 100_000 + 4000 + 500)
assert busiest(srcs, 2) == [("R2", 100_000.0), ("R3", 4000.0)]
# An unusable PRI (NaN, negative, zero) fails closed: infinite rate, no pulses.
for bad in (float("nan"), -5.0, 0.0):
    assert pdw_rate([source(9, bad)]) == math.inf
    assert PulseGenerator(-200.0).window([source(9, bad)], 0, PS_PER_S) == []

print("PDW_PULSES_OK")
