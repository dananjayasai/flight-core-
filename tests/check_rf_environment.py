"""Checks fgcore.los.rf_environment (STK group C, spec 4.3-4.5):

1. Polarization mismatch loss: the linear / circular table and the
   receiver's cross-pol leakage floor.

Run: python tests/check_rf_environment.py  -> prints RF_ENVIRONMENT_OK
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.los.rf_environment import (
    RfEnvironment, clutter_grazing_deg, clutter_to_signal, polarization_loss_db, rain_coefficients, rain_loss_db,
    rf_environment_errors,
)


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


H = {"type": "linear", "tilt_deg": 0.0}
V = {"type": "linear", "tilt_deg": 90.0}
RHC, LHC = {"type": "rhc"}, {"type": "lhc"}

# 1. Polarization.
assert polarization_loss_db(None, V) == 0.0 and polarization_loss_db(H, None) == 0.0
assert polarization_loss_db(H, H) == 0.0 and polarization_loss_db(RHC, RHC) == 0.0
assert close(polarization_loss_db(H, {"type": "linear", "tilt_deg": 45.0}), 10 * math.log10(2))   # cos^2 45 = 1/2
assert close(polarization_loss_db(H, {"type": "linear", "tilt_deg": 60.0}), -10 * math.log10(0.25))
assert close(polarization_loss_db(H, RHC), 10 * math.log10(2)) and close(polarization_loss_db(LHC, V), 10 * math.log10(2))
assert polarization_loss_db(H, V) == 60.0                         # cross-pol: the default -60 dB floor
assert polarization_loss_db(RHC, LHC) == 60.0
assert polarization_loss_db(H, dict(V, floor_db=-25.0)) == 25.0   # the RECEIVER's floor applies
assert polarization_loss_db(dict(H, floor_db=-10.0), V) == 60.0
assert close(polarization_loss_db({"type": "linear", "tilt_deg": -30.0}, {"type": "linear", "tilt_deg": 30.0}),
             -10 * math.log10(0.25))
print("ok polarization loss table and leakage floor")

# 2. Rain: ITU-R P.838-3 horizontal k and alpha against the recommendation's
# own table at five frequencies (the formula's constants are transcribed).
for ghz, k_table, alpha_table in ((1, 0.0000259, 0.9691), (4, 0.0001071, 1.6009), (10, 0.01217, 1.2571),
                                  (20, 0.09164, 1.0568), (30, 0.2403, 0.9485)):
    k, alpha = rain_coefficients(ghz * 1000.0)
    assert abs(k / k_table - 1) < 0.01 and abs(alpha - alpha_table) < 0.001, (ghz, k, alpha)
env = RfEnvironment(25.0, 5.0)
gamma = rain_coefficients(10000.0)[0] * 25.0 ** rain_coefficients(10000.0)[1]
assert close(rain_loss_db(env, 10000.0, 40.0, 100.0, 3000.0), gamma * 40.0)            # both ends below the top
assert rain_loss_db(env, 10000.0, 40.0, 6000.0, 9000.0) == 0.0                         # both above
assert close(rain_loss_db(env, 10000.0, 40.0, 1000.0, 9000.0), gamma * 40.0 * 0.5)     # half the climb below 5 km
assert rain_loss_db(None, 10000.0, 40.0, 0.0, 0.0) == 0.0
assert rain_loss_db(env, 900.0, 40.0, 0.0, 0.0) == 0.0                                 # under 1 GHz: none
# Rain off still gives an environment (it carries the scenario RCS and
# clutter defaults, group D2) with no rain in it.
assert RfEnvironment.from_dict(None) is None and RfEnvironment.from_dict({"rain": False, "rain_rate_mm_h": 9}).rain_rate_mm_h == 0.0
assert RfEnvironment.from_dict({"rain": True, "rain_rate_mm_h": 12.5, "rain_top_km": 3}) == RfEnvironment(12.5, 3.0)
assert rf_environment_errors(None) == {} and rf_environment_errors({"rain": True, "rain_rate_mm_h": 25.0}) == {}
assert set(rf_environment_errors({"rain": "yes", "rain_rate_mm_h": 400, "rain_top_km": True})) == {
    "rf_environment.rain", "rf_environment.rain_rate_mm_h", "rf_environment.rain_top_km"}
assert rf_environment_errors([1]) == {"rf_environment": "Must be a table of settings."}
print(f"ok rain: P.838-3 table values, path below the top ({gamma:.3f} dB/km at 10 GHz, 25 mm/h)")

# 3. Clutter, against numbers worked by hand: radar 100 m up, target 10 km
# away, 1.5 x 3 degree beam, 1 us pulse, gamma -15 dB, 5 m2 target, gains equal.
assert clutter_grazing_deg(0.0, 10.0) is None and clutter_grazing_deg(100.0, 0.05) is None
psi = math.asin(100.0 / 10000.0)
assert close(clutter_grazing_deg(100.0, 10.0), math.degrees(psi))
pulse_cell = 10000.0 * math.radians(1.5) * (299792458.0 * 1e-6 / 2.0) / math.cos(psi)        # about 39 000 m2
beam_cell = math.pi / 4 * (10000.0 * math.radians(1.5)) * (10000.0 * math.radians(3.0)) / math.sin(psi)
sigma0 = 10 ** -1.5 * math.sin(psi)
expected = sigma0 * min(pulse_cell, beam_cell) / 5.0
got = clutter_to_signal(-15.0, 100.0, 10.0, 1.5, 3.0, 1.0, 30.0, 30.0, 5.0)
assert close(got, expected, 1e-12) and pulse_cell < beam_cell, (got, expected)
# A 20 dB lower gain toward the ground than toward the target cuts C/S by 40 dB (two-way).
assert close(clutter_to_signal(-15.0, 100.0, 10.0, 1.5, 3.0, 1.0, 10.0, 30.0, 5.0), expected * 1e-4, 1e-12)
assert clutter_to_signal(-15.0, 100.0, 0.05, 1.5, 3.0, 1.0, 30.0, 30.0, 5.0) == 0.0
print(f"ok clutter: grazing {math.degrees(psi):.3f} deg, cell {pulse_cell:.0f} m2, C/S {10 * math.log10(got):.1f} dB")

print("RF_ENVIRONMENT_OK")
