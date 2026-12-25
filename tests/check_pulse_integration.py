"""Checks fgcore.los.pulse_integration (STK group C, spec 4.1-4.2):

1. N = 1, Swerling 1 equals today's single-pulse formula exactly.
2. Every Swerling case, N = 1 / 4 / 10, non-coherent and coherent, agrees
   with a seeded random-pulse simulation of the square-law detector.
3. required_snr inverts pd_integrated.
4. auto_pulses for rotating, sector-scan and fixed antennas.
5. Speed: a radar tick's worth of calls stays cheap.

Run: python tests/check_pulse_integration.py  -> prints PULSE_INTEGRATION_OK
"""

import math
import random
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.attachments.model import SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, default_radar_antenna
from fgcore.los.detection import detection_probability_from_snr
from fgcore.los.pulse_integration import (
    COHERENT, NONCOHERENT, auto_pulses, pd_integrated, required_snr, threshold,
)

# 1. Single pulse, Swerling 1 = Pfa^(1/(1+SNR)).
for snr in (0.0, 0.3, 2.0, 25.0, 1e5):
    for pfa in (1e-8, 1e-6, 1e-3, 0.05):
        new, old = pd_integrated(snr, pfa), detection_probability_from_snr(snr, pfa)
        assert abs(new - old) < 1e-9, (snr, pfa, new, old)
print("ok single pulse matches today's formula")


def simulate(snr: float, pfa: float, n: int, integration: str, case: int, trials: int, rng: random.Random) -> float:
    """Fraction of trials a square-law detector crosses the threshold.
    Noise per pulse: complex Gaussian with mean power 1. Signal power per
    pulse: snr times the target's draw (case 0 none, 1/3 one draw per look,
    2/4 a new draw per pulse; 1/2 exponential, 3/4 Gamma(2, 1/2))."""
    t = threshold(pfa, 1 if integration == COHERENT else n)
    sigma = math.sqrt(0.5)
    hits = 0
    for _ in range(trials):
        def draw():
            if case in (1, 2):
                return rng.expovariate(1.0)
            if case in (3, 4):
                return rng.gammavariate(2.0, 0.5)
            return 1.0
        look = draw()
        if integration == COHERENT:
            amplitude = math.sqrt(snr * look)
            re = sum(amplitude + rng.gauss(0.0, sigma) for _ in range(n))
            im = sum(rng.gauss(0.0, sigma) for _ in range(n))
            y = (re * re + im * im) / n
        else:
            y = 0.0
            for _ in range(n):
                power = snr * (draw() if case in (2, 4) else look)
                re = math.sqrt(power) + rng.gauss(0.0, sigma)
                im = rng.gauss(0.0, sigma)
                y += re * re + im * im
        hits += y > t
    return hits / trials


# 2. Simulation agreement. 20000 trials give a standard error under 0.0036;
# 0.02 is more than five of those.
rng = random.Random(20261225)
PFA = 1e-3
for integration in (NONCOHERENT, COHERENT):
    for case in (0, 1, 2, 3, 4):
        if integration == COHERENT and case in (2, 4):
            # By definition coherent integration treats 2 as 1 and 4 as 3 (spec 4.1).
            for n in (4, 10):
                assert pd_integrated(3.0, PFA, n, COHERENT, case) == pd_integrated(3.0, PFA, n, COHERENT, case - 1)
            continue
        for n in (1, 4, 10):
            for target_pd in (0.3, 0.8):
                snr = required_snr(target_pd, PFA, n, integration, case)
                exact = pd_integrated(snr, PFA, n, integration, case)
                assert abs(exact - target_pd) < 1e-6, (integration, case, n, exact)
                simulated = simulate(snr, PFA, n, integration, case, 20000, rng)
                assert abs(simulated - exact) < 0.02, (integration, case, n, target_pd, simulated, exact)
print("ok exact Pd agrees with a random-pulse simulation (Swerling 0-4, N 1/4/10, both integrations)")

# Integration helps: more pulses need less SNR per pulse, coherent more so.
assert required_snr(0.5, 1e-6, 10) < required_snr(0.5, 1e-6, 1)
assert required_snr(0.5, 1e-6, 10, COHERENT) < required_snr(0.5, 1e-6, 10)
print("ok more pulses need less SNR")

# 3. required_snr inverts pd_integrated (also at a large N).
for n in (1, 32, 500):
    snr = required_snr(0.9, 1e-6, n, NONCOHERENT, 1)
    assert abs(pd_integrated(snr, 1e-6, n, NONCOHERENT, 1) - 0.9) < 1e-6
print("ok required_snr inverts pd_integrated")

# 4. Auto pulses. Gaussian beam 2 deg wide (the default radar antenna's
# beamwidth may differ, so it is set here).
beam = replace(default_radar_antenna(), model="gaussian", gaussian_input="beamwidth",
               beamwidth_az_deg=2.0, beamwidth_el_deg=2.0)
rotating = replace(beam, scan=SCAN_ROTATING, scan_period_s=10.0)
# 2 deg / (360 deg / 10 s) = 0.0556 s on target; PRI 1000 us -> 1000 Hz -> 55 pulses.
assert auto_pulses(rotating, 3000.0, 1000.0, 50.0) == 55, auto_pulses(rotating, 3000.0, 1000.0, 50.0)
sector = replace(beam, scan=SCAN_SECTOR, scan_period_s=4.0, scan_width_deg=90.0)
# sweep 180 deg per 4 s = 45 deg/s; 2 / 45 = 0.0444 s -> 44 pulses.
assert auto_pulses(sector, 3000.0, 1000.0, 50.0) == 44, auto_pulses(sector, 3000.0, 1000.0, 50.0)
fixed = replace(beam, scan=SCAN_FIXED)
assert auto_pulses(fixed, 3000.0, 1000.0, 50.0) == 50           # 50 ms dwell * 1000 Hz
assert auto_pulses(None, 3000.0, 1000.0, 50.0) == 50
assert auto_pulses(fixed, 3000.0, 1e6, 0.5) == 1                # never below one pulse
assert auto_pulses(fixed, 3000.0, 0.01, 100000.0) == 10000      # capped like a typed count
print("ok auto pulse counts")

# 5. Speed: 3000 calls (many radars x targets per tick) in well under 2 s.
start = time.perf_counter()
for i in range(3000):
    pd_integrated(5.0 + i * 0.01, 1e-6, 20, NONCOHERENT, i % 5)
elapsed = time.perf_counter() - start
assert elapsed < 2.0, elapsed
print(f"ok speed: 3000 calls in {elapsed:.2f} s")

print("PULSE_INTEGRATION_OK")
