"""Radar detection-probability engine - a physically-grounded layer on
top of fgcore.los.engine's pure-geometric line-of-sight check. See
docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md for
the full design, including two rounds of correction after the original
draft assumed things about both the codebase (the Emitters tab having no
LOS awareness) and the physics (Shnidman's equation's exact coefficients
being unverifiable from available sources) that turned out to be wrong.

The core result this module implements is EXACT, not an approximation:
for a Swerling Case 1/2 target (RCS exponentially distributed - the
standard model for a complex, many-scatterer target like an aircraft, as
opposed to Swerling 0/5's non-fluctuating point target) detected by a
single pulse with a square-law detector,

    Pd = Pfa ** (1 / (1 + SNR))                    (SNR is a LINEAR ratio, not dB)

falls directly out of the combined signal+noise power being itself
exponentially distributed with mean (1+SNR) relative to the noise-only
mean of 1: Pd = P(power > threshold) = exp(-threshold/(1+SNR)) =
[exp(-threshold)]**(1/(1+SNR)) = Pfa**(1/(1+SNR)) (since Pfa =
exp(-threshold) by the same noise-only distribution). This is a standard
textbook result (Skolnik's Introduction to Radar Systems; Richards'
Principles of Modern Radar), confirmed via this derivation and
cross-checked against a published source during this plan's own spec
work - not invented, and not an approximation needing verification
against reference tables the way Shnidman's equation would have.

Multi-pulse integration is explicitly out of scope - this formula is
specifically the single-pulse (single-look) case.
"""

import math


def detection_probability_from_snr(snr_linear: float, pfa: float) -> float:
    """Pd = Pfa ** (1 / (1 + SNR)) - see this module's own docstring for
    the derivation. snr_linear is a LINEAR power ratio (not dB) - this
    module never needs a dB representation internally, since nothing
    consuming this displays raw SNR to the user."""
    return pfa ** (1.0 / (1.0 + snr_linear))


def required_snr_for_pd(pd: float, pfa: float) -> float:
    """The algebraic inverse of detection_probability_from_snr: the
    linear SNR needed to achieve detection probability pd at false-alarm
    probability pfa. Derived by taking the log of both sides of
    Pd = Pfa**(1/(1+SNR)):  ln(Pd) = ln(Pfa)/(1+SNR)  =>  SNR = ln(Pfa)/ln(Pd) - 1.
    A closed-form expression - no bisection or numerical root-finding."""
    return math.log(pfa) / math.log(pd) - 1.0
