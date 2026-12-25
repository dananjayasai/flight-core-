"""Multi-pulse radar detection probability (STK group C, spec
docs/superpowers/specs/2026-12-25-detailed-rf-design.md section 4.1).

fgcore.los.detection gives the single-pulse Swerling 1 result,
Pd = Pfa ** (1 / (1 + SNR)). This module generalises it to N pulses and
all five Swerling target models, exactly, with only the standard library.

The model: a square-law detector sums N pulse powers
Y = sum |s_i + n_i|^2, each pulse's noise power being 1 on average
(complex Gaussian noise, so |n_i|^2 is exponential with mean 1). Given
the total signal energy lambda = sum |s_i|^2, Y is a Poisson(lambda)
mixture of Gamma(N + k, 1) variables (the standard series for a
non-central chi-square), so

    P(Y > T | lambda) = sum_k Pois(k; lambda) * Q(N + k, T)

with Q the upper regularised incomplete gamma. The threshold T comes from
the noise alone: Q(N, T) = Pfa.

The target model only changes how lambda is spread around its mean N*S
(S = the per-pulse mean SNR):
- Swerling 0 (steady target): lambda = N*S exactly;
- Swerling 1 (slow, one exponential draw per look): Gamma(1, N*S);
- Swerling 2 (fast, a new exponential draw per pulse): Gamma(N, S);
- Swerling 3 (slow, 4-degree-of-freedom draw per look): Gamma(2, N*S/2);
- Swerling 4 (fast, 4-dof draw per pulse): Gamma(2N, S/2).
A Poisson whose mean is Gamma(r, theta) distributed is negative-binomial,
so every case is the same sum with different weights w_k:

    Pd = 1 - sum_k w_k * P(N + k, T)      (P = 1 - Q, the lower one)

P(N + k, T) is practically 0 once N + k is well past T, so the sum stops
at a fixed number of terms (about T + 10 sqrt(T) + 50) however strong the
signal is.

Coherent integration adds the N pulses' voltages before detection: one
look with SNR N*S. The target keeps its slow form (Swerling 2 counts as
1 and 4 as 3) - ponytail: a fast-fluctuating target really decorrelates
pulse to pulse and gains less than N from coherent integration; model the
partial coherence if a user needs that case exact.

tests/check_pulse_integration.py checks all of this against a seeded
random-pulse simulation, and that N = 1, Swerling 1 gives exactly
fgcore.los.detection.detection_probability_from_snr.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from fgcore.antennas.patterns import beamwidths_deg
from fgcore.attachments.model import SCAN_ROTATING, SCAN_SECTOR
from fgcore.attachments.rf_detail import WAVEFORM_RANGES, waveform_value
from fgcore.los.detection import detection_probability_from_snr, required_snr_for_pd

COHERENT = "coherent"
NONCOHERENT = "noncoherent"
INTEGRATIONS = (NONCOHERENT, COHERENT)
SWERLING_CASES = (0, 1, 2, 3, 4)


def _log_term(k: int, x: float) -> float:
    """log of x^k e^-x / k!, the k-th Poisson(x) probability (x > 0)."""
    return -x + k * math.log(x) - math.lgamma(k + 1)


def upper_gamma_q(n: int, x: float) -> float:
    """Q(n, x) = e^-x * sum_{k < n} x^k / k!: the chance a Gamma(n, 1)
    variable is above x (n a whole number of at least 1)."""
    if x <= 0.0:
        return 1.0
    return min(1.0, math.fsum(math.exp(_log_term(k, x)) for k in range(n)))


@lru_cache(maxsize=512)
def threshold(pfa: float, n: int) -> float:
    """The detection threshold T with Q(n, T) = pfa: noise alone crosses
    it with probability pfa. The upper bracket doubles until noise crosses
    it less often than pfa, then 100 halvings narrow T far below any
    useful precision. Cached, since a radar's (pfa, n) rarely changes."""
    low, high = 0.0, float(n) + 10.0
    while upper_gamma_q(n, high) > pfa:
        low, high = high, high * 2.0
    for _ in range(100):
        middle = 0.5 * (low + high)
        if upper_gamma_q(n, middle) > pfa:
            low = middle
        else:
            high = middle
    return 0.5 * (low + high)


def _log_weights(mean: float, shape: float | None, count: int) -> list[float]:
    """log w_k for k = 0 .. count-1. shape None: Poisson weights with this
    mean (Swerling 0). Otherwise negative-binomial weights from a
    Gamma(shape, mean / shape) mixing distribution:
    w_k = Gamma(k + r) / (Gamma(r) k!) * (1 / (1 + t))^r * (t / (1 + t))^k,
    t = mean / r. A zero mean puts all the weight on k = 0."""
    if mean <= 0.0:
        return [0.0] + [-math.inf] * (count - 1)
    if shape is None:
        return [_log_term(k, mean) for k in range(count)]
    theta = mean / shape
    log_stay = -math.log1p(theta)                 # log(1 / (1 + t))
    log_move = math.log(theta) + log_stay         # log(t / (1 + t))
    base = shape * log_stay - math.lgamma(shape)
    return [base + math.lgamma(k + shape) - math.lgamma(k + 1) + k * log_move for k in range(count)]


def pd_integrated(snr_linear: float, pfa: float, n: int = 1, integration: str = NONCOHERENT,
                  swerling: int = 1) -> float:
    """Detection probability of n pulses of per-pulse mean SNR snr_linear
    (a linear ratio, not dB) at false-alarm probability pfa, for the
    integration ("noncoherent" or "coherent") and Swerling case 0-4 given.
    See the module docstring for the maths."""
    snr = max(snr_linear, 0.0)
    if integration == COHERENT:
        snr, n = snr * n, 1
        swerling = {2: 1, 4: 3}.get(swerling, swerling)
    t = threshold(pfa, n)
    mean = n * snr
    shape = {0: None, 1: 1.0, 2: float(n), 3: 2.0, 4: 2.0 * n}[swerling]
    count = max(1, math.ceil(t + 10.0 * math.sqrt(t) + 50.0 - n))
    # P(n + k, T) for k = 0, 1, ...: start from 1 - Q(n, T) and step with
    # P(a + 1, x) = P(a, x) - x^a e^-x / a!.
    lower = 1.0 - upper_gamma_q(n, t)
    missed = 0.0
    for k, log_w in enumerate(_log_weights(mean, shape, count)):
        if lower <= 0.0:
            break
        if log_w > -745.0:                         # below that exp() is 0.0
            missed += math.exp(log_w) * lower
        lower -= math.exp(_log_term(n + k, t))
    return min(1.0, max(0.0, 1.0 - missed))


def required_snr(pd: float, pfa: float, n: int = 1, integration: str = NONCOHERENT, swerling: int = 1) -> float:
    """The per-pulse linear SNR that gives detection probability pd:
    halving in dB between -60 and +100 dB on pd_integrated, which rises
    with SNR. pd outside (pfa, 1) has no answer inside that span and gets
    the nearer end."""
    low, high = -60.0, 100.0
    for _ in range(80):
        middle = 0.5 * (low + high)
        if pd_integrated(10.0 ** (middle / 10.0), pfa, n, integration, swerling) < pd:
            low = middle
        else:
            high = middle
    return 10.0 ** (0.5 * (low + high) / 10.0)


def auto_pulses(antenna, frequency_mhz: float | None, pri_us: float, dwell_ms: float) -> int:
    """STK-style "pulses on target" for Auto (spec 4.2):
    floor(time on target * PRF), at least 1, PRF = 1e6 / pri_us.
    A rotating antenna is on the target for azimuth beamwidth / (360 /
    scan period) seconds; a sector scan (-w to +w and back once per period,
    fgcore.antennas.scan) for beamwidth / (2 * sector width / period).
    Anything else - fixed or tracking pointing, or no antenna - uses the
    typed dwell time. The count is capped at the same 10,000 a typed
    pulse count may be, so a tiny PRI with a long dwell cannot ask the
    detection maths for billions of pulses and freeze the app."""
    seconds = dwell_ms / 1000.0
    if antenna is not None and antenna.scan in (SCAN_ROTATING, SCAN_SECTOR) and antenna.scan_period_s > 0.0:
        beam_az = beamwidths_deg(antenna, frequency_mhz)[0]
        sweep = 360.0 if antenna.scan == SCAN_ROTATING else 2.0 * antenna.scan_width_deg
        if sweep > 0.0:
            seconds = beam_az / (sweep / antenna.scan_period_s)
    return min(WAVEFORM_RANGES["n_pulses"][1], max(1, math.floor(seconds * 1e6 / pri_us)))


@dataclass(frozen=True)
class Detector:
    """How one radar turns SNR into a detection probability: its
    false-alarm probability, pulses per look, integration and Swerling
    case (spec 4.1). A single pulse against Swerling 1 - every radar
    without a waveform - calls fgcore.los.detection's closed forms
    directly, so those radars give exactly the numbers they always did."""
    pfa: float
    n: int = 1
    integration: str = NONCOHERENT
    swerling: int = 1

    @property
    def single_pulse(self) -> bool:
        """True when this is today's single-pulse Swerling 1 detector."""
        return self.n == 1 and self.swerling == 1

    def pd(self, snr_linear: float) -> float:
        """Detection probability at this per-pulse linear SNR."""
        if self.single_pulse:
            return detection_probability_from_snr(snr_linear, self.pfa)
        return pd_integrated(snr_linear, self.pfa, self.n, self.integration, self.swerling)

    def required_snr(self, pd: float) -> float:
        """The per-pulse linear SNR this detector needs for pd."""
        if self.single_pulse:
            return required_snr_for_pd(pd, self.pfa)
        return required_snr(pd, self.pfa, self.n, self.integration, self.swerling)


def radar_detector(settings, antenna, preset_pfa: float, frequency_mhz: float | None) -> Detector:
    """The Detector for a RadarSettings (spec 3.1, 4.2): its waveform's
    Pfa (or preset_pfa), integration and Swerling case, and N - Auto
    (auto_pulses from the antenna's scan, frequency_mhz and the RF PRI)
    when the waveform asks for it and the radar has real RF values,
    otherwise the typed n_pulses. No waveform = Detector(preset_pfa)."""
    waveform = settings.waveform
    if waveform is None:
        return Detector(preset_pfa)
    pfa = waveform_value(waveform, "pfa")
    n = waveform_value(waveform, "n_pulses")
    if waveform_value(waveform, "pulses_auto") and settings.rf is not None:
        n = auto_pulses(antenna, frequency_mhz, settings.rf["pri_us"], waveform_value(waveform, "dwell_ms"))
    return Detector(pfa if pfa is not None else preset_pfa, n, waveform_value(waveform, "integration"),
                    waveform_value(waveform, "swerling"))
