"""Checks fgcore.los.rf_environment (STK group C, spec 4.3-4.5):

1. Polarization mismatch loss: the linear / circular table and the
   receiver's cross-pol leakage floor.

Run: python tests/check_rf_environment.py  -> prints RF_ENVIRONMENT_OK
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.los.rf_environment import polarization_loss_db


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

print("RF_ENVIRONMENT_OK")
