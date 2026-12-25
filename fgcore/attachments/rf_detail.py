"""The detailed RF settings of STK group C (spec
docs/superpowers/specs/2026-12-25-detailed-rf-design.md section 3): the
plain-dict shapes a radar's waveform and clutter, and any radar /
transmitter / receiver's polarization and extra gains and losses, are
stored in, their defaults, and their checks.

Each setting is None (today's behaviour) or a dict / list in the shape
below. The dicts may be partial: a missing key takes the default in the
matching DEFAULT_* dict, read through the *_value helpers, so a file
written by a later version with fewer or more keys still loads. The
*_errors functions take whatever JSON a file held and never raise: they
return field -> message, the field being "<setting>.<key>" so a form can
put the message under the right box.
"""

from __future__ import annotations

import math

INTEGRATION_NONCOHERENT = "noncoherent"
INTEGRATION_COHERENT = "coherent"
PRF_INPUTS = ("prf", "range", "velocity")
PW_INPUTS = ("width", "duty")

# Waveform (spec 3.1). None as a whole = 1 pulse, non-coherent, Swerling 1,
# the preset's Pfa: exactly the single-pulse result FlightCore had before.
DEFAULT_WAVEFORM = {
    "n_pulses": 1,
    "pulses_auto": False,
    "dwell_ms": 50.0,
    "integration": INTEGRATION_NONCOHERENT,
    "swerling": 1,
    "pfa": None,
    "prf_input": "prf",
    "pw_input": "width",
}
WAVEFORM_RANGES = {"n_pulses": (1, 10000), "dwell_ms": (0.01, 100000.0), "pfa": (1e-12, 0.1)}

# Typical constant-gamma ground reflectivities in dB (spec 4.5), the user
# can override any of them per radar with gamma_db.
GROUND_GAMMA_DB = {
    "sea_calm": -40.0,
    "sea_rough": -25.0,
    "desert": -20.0,
    "farmland": -15.0,
    "woods": -12.0,
    "hills": -10.0,
    "mountains_city": -5.0,
}
GROUND_LABELS = {
    "sea_calm": "Sea, calm", "sea_rough": "Sea, rough", "desert": "Desert", "farmland": "Farmland",
    "woods": "Woods", "hills": "Hills", "mountains_city": "Mountains / city",
}
# A radar on GROUND_SCENARIO uses the scenario's ground (Scenario
# Properties > RF > Radar Clutter, group D2); new radars start on it.
GROUND_SCENARIO = "scenario"
# The ground a scenario that never set one uses.
SCENARIO_DEFAULT_GROUND = "farmland"
DEFAULT_CLUTTER = {"ground": GROUND_SCENARIO, "gamma_db": None, "cancellation_db": 0.0}
CLUTTER_RANGES = {"gamma_db": (-60.0, 10.0), "cancellation_db": (0.0, 80.0)}

POL_LINEAR = "linear"
POL_RHC = "rhc"
POL_LHC = "lhc"
POLARIZATION_TYPES = (POL_LINEAR, POL_RHC, POL_LHC)
DEFAULT_POLARIZATION = {"type": POL_LINEAR, "tilt_deg": 0.0, "floor_db": -60.0}
POLARIZATION_RANGES = {"tilt_deg": (-90.0, 90.0), "floor_db": (-100.0, 0.0)}

MAX_GAINS_LOSSES = 20
MAX_GAIN_LOSS_NAME = 40
GAIN_LOSS_RANGE = (-100.0, 100.0)


def _is_number(value) -> bool:
    """A finite int or float, and not a bool (bool is an int subclass). An
    int too large for a float (10**400 from a file) makes math.isfinite
    raise OverflowError, so that counts as not a number."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _value(setting: dict | None, defaults: dict, key: str):
    """setting[key] when the setting has it, else the default."""
    if setting is not None and key in setting:
        return setting[key]
    return defaults[key]


def waveform_value(waveform: dict | None, key: str):
    """One waveform setting, defaulted (spec 3.1)."""
    return _value(waveform, DEFAULT_WAVEFORM, key)


def clutter_value(clutter: dict | None, key: str):
    """One clutter setting, defaulted (spec 3.1)."""
    return _value(clutter, DEFAULT_CLUTTER, key)


def polarization_value(polarization: dict | None, key: str):
    """One polarization setting, defaulted (spec 3.4)."""
    return _value(polarization, DEFAULT_POLARIZATION, key)


def clutter_gamma_db(clutter: dict, scenario: dict | None = None) -> float:
    """The clutter's gamma in dB: its own override, else its ground type's.
    A radar on GROUND_SCENARIO takes the scenario's clutter instead
    (scenario = rf_environment["clutter"]: its override, else its ground;
    None = SCENARIO_DEFAULT_GROUND)."""
    gamma = clutter_value(clutter, "gamma_db")
    if gamma is not None:
        return gamma
    ground = clutter_value(clutter, "ground")
    if ground == GROUND_SCENARIO:
        scenario = scenario or {}
        if scenario.get("gamma_db") is not None:
            return scenario["gamma_db"]
        ground = scenario.get("ground", SCENARIO_DEFAULT_GROUND)
    return GROUND_GAMMA_DB[ground]


def gains_losses_total(rows: list | None) -> float:
    """The sum of a gains/losses list's dB values (0 for None or empty)."""
    return math.fsum(row["db"] for row in rows) if rows else 0.0


def _range_error(errors: dict, field: str, value, minimum, maximum, whole: bool = False) -> None:
    """Add field -> message when value is not a number in [minimum, maximum]
    (a whole number when whole is true)."""
    if whole:
        valid = isinstance(value, int) and not isinstance(value, bool) and minimum <= value <= maximum
    else:
        valid = _is_number(value) and minimum <= value <= maximum
    if not valid:
        errors[field] = f"Must be {'a whole number ' if whole else ''}between {minimum:g} and {maximum:g}."


def waveform_errors(waveform) -> dict[str, str]:
    """Problems in a radar's waveform: None, or a dict whose present keys
    are n_pulses 1..10000 (whole), pulses_auto true/false, dwell_ms
    0.01..100000, integration noncoherent/coherent, swerling 0..4 (whole),
    pfa null or 1e-12..0.1, prf_input prf/range/velocity, pw_input
    width/duty."""
    if waveform is None:
        return {}
    if not isinstance(waveform, dict):
        return {"waveform": "Waveform must be an object or null."}
    errors: dict[str, str] = {}
    if "n_pulses" in waveform:
        _range_error(errors, "waveform.n_pulses", waveform["n_pulses"], *WAVEFORM_RANGES["n_pulses"], whole=True)
    if "pulses_auto" in waveform and not isinstance(waveform["pulses_auto"], bool):
        errors["waveform.pulses_auto"] = "Must be true or false."
    if "dwell_ms" in waveform:
        _range_error(errors, "waveform.dwell_ms", waveform["dwell_ms"], *WAVEFORM_RANGES["dwell_ms"])
    if "integration" in waveform and waveform["integration"] not in (INTEGRATION_NONCOHERENT, INTEGRATION_COHERENT):
        errors["waveform.integration"] = "Integration must be coherent or non-coherent."
    if "swerling" in waveform:
        _range_error(errors, "waveform.swerling", waveform["swerling"], 0, 4, whole=True)
    if waveform.get("pfa") is not None:
        _range_error(errors, "waveform.pfa", waveform["pfa"], *WAVEFORM_RANGES["pfa"])
    if "prf_input" in waveform and waveform["prf_input"] not in PRF_INPUTS:
        errors["waveform.prf_input"] = "Pulse rate must be given as PRF, unambiguous range or velocity."
    if "pw_input" in waveform and waveform["pw_input"] not in PW_INPUTS:
        errors["waveform.pw_input"] = "Pulse length must be given as width or duty factor."
    return errors


def clutter_errors(clutter, scenario: bool = False) -> dict[str, str]:
    """Problems in a radar's clutter: None, or a dict whose present keys
    are ground (a GROUND_GAMMA_DB key, or GROUND_SCENARIO for a radar),
    gamma_db null or -60..10 and cancellation_db 0..80. scenario=True
    checks the scenario's own clutter, which can't point at itself."""
    if clutter is None:
        return {}
    if not isinstance(clutter, dict):
        return {"clutter": "Clutter must be an object or null."}
    errors: dict[str, str] = {}
    # Type first: a list or dict from a file is unhashable and would raise in the dict lookup.
    grounds = GROUND_GAMMA_DB if scenario else (*GROUND_GAMMA_DB, GROUND_SCENARIO)
    if "ground" in clutter and not (isinstance(clutter["ground"], str) and clutter["ground"] in grounds):
        errors["clutter.ground"] = "Unknown ground type."
    if clutter.get("gamma_db") is not None:
        _range_error(errors, "clutter.gamma_db", clutter["gamma_db"], *CLUTTER_RANGES["gamma_db"])
    if "cancellation_db" in clutter:
        _range_error(errors, "clutter.cancellation_db", clutter["cancellation_db"], *CLUTTER_RANGES["cancellation_db"])
    return errors


def polarization_errors(polarization) -> dict[str, str]:
    """Problems in a polarization: None, or a dict whose present keys are
    type linear/rhc/lhc, tilt_deg -90..90 and floor_db -100..0."""
    if polarization is None:
        return {}
    if not isinstance(polarization, dict):
        return {"polarization": "Polarization must be an object or null."}
    errors: dict[str, str] = {}
    if "type" in polarization and polarization["type"] not in POLARIZATION_TYPES:
        errors["polarization.type"] = "Polarization must be linear, right-hand or left-hand circular."
    for key in ("tilt_deg", "floor_db"):
        if key in polarization:
            _range_error(errors, f"polarization.{key}", polarization[key], *POLARIZATION_RANGES[key])
    return errors


def gains_losses_errors(rows) -> dict[str, str]:
    """Problems in a gains/losses list: None, or at most 20 objects each
    with a "name" of at most 40 characters and a "db" of -100..100. One
    message for the whole list, naming the first bad row."""
    if rows is None:
        return {}
    if not isinstance(rows, list):
        return {"gains_losses": "Gains and losses must be a list or null."}
    if len(rows) > MAX_GAINS_LOSSES:
        return {"gains_losses": f"At most {MAX_GAINS_LOSSES} gains and losses."}
    for number, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            return {"gains_losses": f"Row {number} is not an object."}
        name = row.get("name")
        if not isinstance(name, str) or len(name) > MAX_GAIN_LOSS_NAME:
            return {"gains_losses": f"Row {number}: the name must be text of at most {MAX_GAIN_LOSS_NAME} characters."}
        db = row.get("db")
        if not (_is_number(db) and GAIN_LOSS_RANGE[0] <= db <= GAIN_LOSS_RANGE[1]):
            return {"gains_losses": f"Row {number}: the value must be between -100 and 100 dB."}
    return {}
