"""Digital modulation: bit error rate (BER) against Eb/N0, the Eb/N0 a
target BER needs, and the bandwidth a signal occupies. See
docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md,
sections 2.5 to 2.7.

Every BER formula is the standard AWGN result with Gray coding (Sklar,
Digital Communications; Proakis, Digital Communications): coherent
BPSK, QPSK, OQPSK and MSK share Q(sqrt(2 Eb/N0)); M-PSK and square
M-QAM use the usual nearest-neighbour approximations; DPSK and
non-coherent binary FSK have exact exponential forms. Q(x) comes from
math.erfc, so there is no SciPy dependency. Plain Python, no Qt."""

import math

MODULATIONS = (
    "BPSK", "QPSK", "OQPSK", "8PSK", "16PSK", "MSK", "DPSK", "FSK", "16QAM", "64QAM", "256QAM",
)
# Bits carried by one symbol (log2 of the constellation size M).
BITS_PER_SYMBOL = {
    "BPSK": 1, "QPSK": 2, "OQPSK": 2, "8PSK": 3, "16PSK": 4, "MSK": 1, "DPSK": 1, "FSK": 1,
    "16QAM": 4, "64QAM": 6, "256QAM": 8,
}
# Raised-cosine roll-off used for the automatic bandwidth of the PSK,
# OQPSK, DPSK and QAM signals: bandwidth = symbol rate x (1 + ROLLOFF).
ROLLOFF = 0.35
# The required-Eb/N0 search interval in dB and its number of halvings:
# 80 halvings of a 70 dB interval leave an error far below 1e-15 dB.
_SEARCH_LOW_DB = -10.0
_SEARCH_HIGH_DB = 60.0
_SEARCH_STEPS = 80


def q_function(x: float) -> float:
    """The Gaussian tail probability Q(x) = 0.5 * erfc(x / sqrt(2))."""
    return 0.5 * math.erfc(x / math.sqrt(2.0))


def ber_uncoded(modulation: str, ebno_db: float) -> float:
    """Bit error rate of an uncoded signal at ebno_db (Eb/N0 in dB).
    gamma is the linear Eb/N0 and k the bits per symbol:
    BPSK/QPSK/OQPSK/MSK  Q(sqrt(2 gamma));
    8PSK/16PSK           (2/k) Q(sqrt(2 k gamma) sin(pi/M));
    DPSK                 0.5 exp(-gamma);
    FSK (non-coherent)   0.5 exp(-gamma/2);
    16/64/256QAM         (4/k)(1 - 1/sqrt(M)) Q(sqrt(3 k gamma / (M - 1))).
    The result is clamped to 0.5 (a coin toss), which the approximate
    M-PSK and M-QAM forms can exceed at very low Eb/N0. Raises KeyError
    for an unknown modulation name."""
    k = BITS_PER_SYMBOL[modulation]
    gamma = 10.0 ** (ebno_db / 10.0)
    if modulation in ("BPSK", "QPSK", "OQPSK", "MSK"):
        ber = q_function(math.sqrt(2.0 * gamma))
    elif modulation in ("8PSK", "16PSK"):
        m = 2 ** k
        ber = (2.0 / k) * q_function(math.sqrt(2.0 * k * gamma) * math.sin(math.pi / m))
    elif modulation == "DPSK":
        ber = 0.5 * math.exp(-gamma)
    elif modulation == "FSK":
        ber = 0.5 * math.exp(-gamma / 2.0)
    else:
        m = 2 ** k
        ber = (4.0 / k) * (1.0 - 1.0 / math.sqrt(m)) * q_function(math.sqrt(3.0 * k * gamma / (m - 1)))
    return min(ber, 0.5)


def ber(modulation: str, ebno_db: float, coding_gain_db: float = 0.0) -> float:
    """Bit error rate with forward error correction modelled as a flat
    coding gain: the uncoded curve evaluated at ebno_db + coding_gain_db.
    ponytail: a flat shift of the uncoded curve; a real coded curve is
    steeper. Replace with tabulated curves per named code if that matters."""
    return ber_uncoded(modulation, ebno_db + coding_gain_db)


def required_ebno_db(modulation: str, target_ber: float, coding_gain_db: float = 0.0) -> float:
    """The Eb/N0 (dB) at which the link just reaches target_ber: the
    uncoded curve is inverted by bisection over -10..60 dB (BER falls
    monotonically as Eb/N0 rises), then the coding gain is subtracted.
    A target the curve never reaches in that interval returns the
    interval's end (60 dB, or -10 dB for a target above every BER)."""
    low, high = _SEARCH_LOW_DB, _SEARCH_HIGH_DB
    for _ in range(_SEARCH_STEPS):
        middle = (low + high) / 2.0
        if ber_uncoded(modulation, middle) > target_ber:
            low = middle
        else:
            high = middle
    return high - coding_gain_db


def signal_bandwidth_hz(modulation: str, data_rate_bps: float) -> float:
    """The bandwidth a signal occupies, used as the receiver's noise
    bandwidth when its bandwidth is automatic: MSK 1.5 x data rate,
    non-coherent FSK 2 x data rate, every other modulation its symbol
    rate (data rate / bits per symbol) x (1 + ROLLOFF).
    ponytail: textbook rules of thumb, not a filter design; only C/N
    reads this (Eb/N0, BER and margin do not)."""
    if modulation == "MSK":
        return 1.5 * data_rate_bps
    if modulation == "FSK":
        return 2.0 * data_rate_bps
    return data_rate_bps / BITS_PER_SYMBOL[modulation] * (1.0 + ROLLOFF)
