"""Propagation effects of STK group C (spec
docs/superpowers/specs/2026-12-25-detailed-rf-design.md sections 4.3-4.5):
polarization mismatch between a sender and a receiver, rain loss along a
path (ITU-R P.838-3) and constant-gamma ground clutter. Pure Python, no Qt.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from fgcore.attachments.rf_detail import POL_LINEAR, clutter_errors, polarization_value
from fgcore.los.rcs_presets import scenario_rcs_errors


def polarization_loss_db(sender: dict | None, receiver: dict | None) -> float:
    """The loss in dB (0 or more) from the polarization mismatch between a
    sender and a receiver (spec 4.3), each a polarization dict or None:
    - either side None (not modelled): 0;
    - linear vs linear: -10 log10(cos^2 of the tilt difference), so the
      same tilt loses nothing and horizontal vs vertical loses everything;
    - linear vs circular: 3 dB (half the power);
    - same-hand circular: 0; opposite hands: everything.
    "Everything" is never deeper than the receiver's cross-pol leakage
    floor (its floor_db, -60 dB by default): real antennas always leak a
    little of the other polarization."""
    if sender is None or receiver is None:
        return 0.0
    floor = -polarization_value(receiver, "floor_db")
    sender_type = polarization_value(sender, "type")
    receiver_type = polarization_value(receiver, "type")
    if sender_type == POL_LINEAR and receiver_type == POL_LINEAR:
        difference = math.radians(polarization_value(sender, "tilt_deg") - polarization_value(receiver, "tilt_deg"))
        coupling = math.cos(difference) ** 2
        loss = -10.0 * math.log10(coupling) if coupling > 0.0 else math.inf
    elif POL_LINEAR in (sender_type, receiver_type):
        loss = 10.0 * math.log10(2.0)
    else:
        loss = 0.0 if sender_type == receiver_type else math.inf
    return min(loss, floor)


# -- rain (spec 4.4) -----------------------------------------------------------

# Scenario RF Environment limits and the values a new page starts with.
RF_ENVIRONMENT_RANGES = {"rain_rate_mm_h": (0.0, 300.0), "rain_top_km": (0.0, 20.0)}
DEFAULT_RF_ENVIRONMENT = {"rain": False, "rain_rate_mm_h": 25.0, "rain_top_km": 5.0}

# ITU-R P.838-3 coefficients for horizontal polarization: the rain's
# specific attenuation is gamma = k * R^alpha dB/km (R in mm/h), with
#   log10(k) = sum a_j exp(-((log10 f - b_j) / c_j)^2) + m_k log10 f + c_k
#   alpha    = sum a_j exp(-((log10 f - b_j) / c_j)^2) + m_a log10 f + c_a
# for f in GHz. Each tuple is (a_j, b_j, c_j).
# Transcribed, not read from a copy of the recommendation:
# tests/check_rf_environment.py checks the formula against the
# recommendation's own table at 1, 4, 10, 20 and 30 GHz (all agree to
# within 1% in k and 0.001 in alpha).
_K_TERMS = ((-5.33980, -0.10008, 1.13098), (-0.35351, 1.26970, 0.45400),
            (-0.23789, 0.86036, 0.15354), (-0.94158, 0.64552, 0.16817))
_K_M, _K_C = -0.18961, 0.71147
_ALPHA_TERMS = ((-0.14318, 1.82442, -0.55187), (0.29591, 0.77564, 0.19822),
                (0.32177, 0.63773, 0.13164), (-5.37610, -0.96230, 1.47828),
                (16.1721, -3.29980, 3.43990))
_ALPHA_M, _ALPHA_C = 0.67849, -1.95537


@dataclass(frozen=True)
class RfEnvironment:
    """The scenario's RF settings (Scenario Properties > RF): one rain rate
    over the whole scenario up to a rain top height (rate 0 = no rain),
    plus the scenario defaults of group D2 - rcs, the scenario RCS dict
    (rcs_presets.resolve_rcs), and clutter, the ground a radar on
    "Scenario default" uses (rf_detail.clutter_gamma_db); None = never set."""
    rain_rate_mm_h: float
    rain_top_km: float
    rcs: dict | None = None
    clutter: dict | None = None

    @staticmethod
    def from_dict(data: dict | None) -> "RfEnvironment | None":
        """The environment from a scenario's meta["rf_environment"] dict, or
        None when there is none. Rain off gives a rain rate of 0."""
        if not data:
            return None
        rate = float(data.get("rain_rate_mm_h", DEFAULT_RF_ENVIRONMENT["rain_rate_mm_h"])) if data.get("rain") else 0.0
        return RfEnvironment(rate, float(data.get("rain_top_km", DEFAULT_RF_ENVIRONMENT["rain_top_km"])),
                             data.get("rcs"), data.get("clutter"))


def rf_environment_errors(data: dict | None) -> dict[str, str]:
    """Field key -> message for a meta["rf_environment"] dict; never raises.
    None (no environment) is fine."""
    if data is None:
        return {}
    if not isinstance(data, dict):
        return {"rf_environment": "Must be a table of settings."}
    errors = {}
    if not isinstance(data.get("rain", False), bool):
        errors["rf_environment.rain"] = "Must be on or off."
    for key, (low, high) in RF_ENVIRONMENT_RANGES.items():
        value = data.get(key, DEFAULT_RF_ENVIRONMENT[key])
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            errors[f"rf_environment.{key}"] = f"Must be between {low:g} and {high:g}."
    errors.update({f"rf_environment.{key}": message for key, message in scenario_rcs_errors(data.get("rcs")).items()})
    errors.update({f"rf_environment.{key}": message
                   for key, message in clutter_errors(data.get("clutter"), scenario=True).items()})
    return errors


def _gaussians(terms, log_f: float) -> float:
    return sum(a * math.exp(-((log_f - b) / c) ** 2) for a, b, c in terms)


def rain_coefficients(frequency_mhz: float) -> tuple[float, float]:
    """(k, alpha) of ITU-R P.838-3, horizontal polarization, at a frequency."""
    log_f = math.log10(frequency_mhz / 1000.0)
    k = 10.0 ** (_gaussians(_K_TERMS, log_f) + _K_M * log_f + _K_C)
    alpha = _gaussians(_ALPHA_TERMS, log_f) + _ALPHA_M * log_f + _ALPHA_C
    return k, alpha


def rain_loss_db(env: RfEnvironment | None, frequency_mhz: float, range_km: float,
                 height_a_m: float, height_b_m: float) -> float:
    """One-way rain loss in dB along a straight path of range_km between two
    ends at heights above sea level height_a_m and height_b_m: the specific
    attenuation k * R^alpha times the length of the path below the rain top
    (both ends below: the whole path; both above: none; one each side: the
    share below, by height). 0 with no environment, no rain or under 1 GHz
    (rain barely affects such long waves)."""
    if env is None or env.rain_rate_mm_h <= 0.0 or frequency_mhz < 1000.0 or range_km <= 0.0:
        return 0.0
    top_m = env.rain_top_km * 1000.0
    low, high = sorted((height_a_m, height_b_m))
    if low >= top_m:
        return 0.0
    fraction = 1.0 if high <= top_m else (top_m - low) / (high - low)
    k, alpha = rain_coefficients(frequency_mhz)
    return k * env.rain_rate_mm_h ** alpha * range_km * fraction


# -- ground clutter (spec 4.5) ---------------------------------------------------

_LIGHT_M_S = 299792458.0


def clutter_grazing_deg(radar_agl_m: float, range_km: float) -> float | None:
    """The grazing angle in degrees at which the radar's beam meets the
    ground at the target's slant range, asin(h / R); None when the radar is
    not above the ground or the range is not beyond its height (no clutter
    patch at that range)."""
    range_m = range_km * 1000.0
    if radar_agl_m <= 0.0 or range_m <= radar_agl_m:
        return None
    return math.degrees(math.asin(radar_agl_m / range_m))


def clutter_to_signal(gamma_db: float, radar_agl_m: float, range_km: float, beam_az_deg: float,
                      beam_el_deg: float, pulse_width_us: float, clutter_gain_dbi: float,
                      target_gain_dbi: float, rcs_m2: float) -> float:
    """Linear clutter-to-signal ratio C/S of constant-gamma ground clutter
    in the target's range cell (spec 4.5):
    - grazing angle psi = asin(h / R) (clutter_grazing_deg; 0 when None);
    - reflectivity sigma0 = 10^(gamma/10) sin(psi);
    - cell area = the smaller of the pulse-limited R theta_az (c tau / 2) /
      cos(psi) and the beam-limited pi/4 (R theta_az)(R theta_el) / sin(psi);
    - C/S = sigma0 * area * G_c^2 / (rcs * G_t^2), with G_c the antenna's
      gain toward the ground patch and G_t toward the target."""
    grazing = clutter_grazing_deg(radar_agl_m, range_km)
    if grazing is None or rcs_m2 <= 0.0:
        return 0.0
    psi = math.radians(grazing)
    range_m = range_km * 1000.0
    theta_az, theta_el = math.radians(beam_az_deg), math.radians(beam_el_deg)
    pulse_limited = range_m * theta_az * (_LIGHT_M_S * pulse_width_us * 1e-6 / 2.0) / math.cos(psi)
    beam_limited = math.pi / 4.0 * (range_m * theta_az) * (range_m * theta_el) / math.sin(psi)
    sigma0 = 10.0 ** (gamma_db / 10.0) * math.sin(psi)
    gain_ratio = 10.0 ** ((clutter_gain_dbi - target_gain_dbi) / 5.0)   # (G_c / G_t)^2
    return sigma0 * min(pulse_limited, beam_limited) * gain_ratio / rcs_m2
