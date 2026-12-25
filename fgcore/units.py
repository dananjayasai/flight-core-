"""Display units for the open scenario (group D spec section 3).

FlightCore stores every number in one fixed unit and never changes it:
distances in km, flight altitudes in ft, ground heights in m, speeds in kt,
positions in decimal degrees. What a person sees and types follows the
scenario's Units (Scenario Properties > Basic > Units). This module holds
those units and turns stored numbers into shown ones and back. It has no Qt
in it; fgcore/gui/unit_widgets.py builds the widgets on top.

The quantities, and the unit each uses:

- distance: km, nmi or mi (the Distance choice).
- altitude (flight altitudes: SUT, routes, aircraft, rain top): ft, except
  m when the Altitude choice is "All metres".
- height (ground: mast heights, ground elevation, terrain): m, except ft
  when the Altitude choice is "All feet". So the default choice "Feet in the
  air, metres on the ground" keeps today's mix.
- climb: ft/min when altitudes are in ft, m/s when they are in m.
- short (short distances shown in metres today, e.g. "within 120 m"): m
  with km distances, ft with nmi or mi.
- speed: kt, km/h, m/s or mph (the Speed choice).
- position: "decimal", "dms" or "mgrs" (the Position choice; fmt_position).

Conversions: 1 nmi = 1.852 km, 1 mi = 1.609344 km, 1 ft = 0.3048 m,
1 kt = 1.852 km/h = 0.514444 m/s = 1.150779 mph, 1 ft/min = 0.00508 m/s.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

# The allowed values of each choice, the default first.
CHOICES: dict[str, tuple[str, ...]] = {
    "distance": ("km", "nmi", "mi"),
    "altitude": ("mixed", "metres", "feet"),
    "speed": ("kt", "km/h", "m/s", "mph"),
    "position": ("decimal", "dms", "mgrs"),
}

# How many of each unit make one of its family's base unit, per family:
# lengths in metres, speeds in knots, climb rates in m/s. Climb has its own
# table because its "m/s" is not the speed "m/s" (that one is converted to
# knots).
_LENGTH_M = {"km": 1000.0, "nmi": 1852.0, "mi": 1609.344, "m": 1.0, "ft": 0.3048}
_SPEED_KT = {"kt": 1.0, "km/h": 1.0 / 1.852, "m/s": 1.0 / 0.514444, "mph": 1.0 / 1.150779}
_CLIMB_MS = {"m/s": 1.0, "ft/min": 0.00508}

# Decimal places a number in each unit is shown with by default.
_DECIMALS = {"km": 2, "nmi": 2, "mi": 2, "m": 0, "ft": 0, "kt": 0, "km/h": 0, "m/s": 1, "mph": 0,
             "ft/min": 0}


@dataclass(frozen=True)
class Units:
    """One scenario's unit choices (CHOICES' keys; each value one of its
    CHOICES entries)."""
    distance: str = "km"
    altitude: str = "mixed"
    speed: str = "kt"
    position: str = "decimal"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: object) -> "Units":
        """The Units a scenario's "units" block describes: defaults for
        None, for anything units_errors rejects, and for missing keys;
        unknown keys are ignored."""
        if not isinstance(data, dict) or units_errors(data):
            return DEFAULT_UNITS
        return cls(**{key: data[key] for key in CHOICES if key in data})


DEFAULT_UNITS = Units()
# The open scenario's units (set_current); one global because FlightCore has
# one open scenario. ponytail: pass Units explicitly if that ever changes.
_current = DEFAULT_UNITS


def units_errors(data: object) -> dict[str, str]:
    """Problems with a scenario's "units" block, by key: {} for None (never
    set) and for a good block; "units" when it isn't a mapping; the
    choice's key when its value isn't one of CHOICES."""
    if data is None:
        return {}
    if not isinstance(data, dict):
        return {"units": f"must be a mapping, got {data!r}"}
    errors = {}
    for key, allowed in CHOICES.items():
        if key in data and data[key] not in allowed:
            errors[key] = f"must be one of {', '.join(allowed)}, got {data[key]!r}"
    return errors


def unit_of(quantity: str, units: Units | None = None) -> str:
    """The unit quantity is shown in under units (default: the current
    ones). See the module docstring for the quantities."""
    units = units or _current
    altitude_m = units.altitude == "metres"
    if quantity == "distance":
        return units.distance
    if quantity == "altitude":
        return "m" if altitude_m else "ft"
    if quantity == "height":
        return "ft" if units.altitude == "feet" else "m"
    if quantity == "climb":
        return "m/s" if altitude_m else "ft/min"
    if quantity == "short":
        return "m" if units.distance == "km" else "ft"
    if quantity == "speed":
        return units.speed
    if quantity == "position":
        return units.position
    raise ValueError(f"unknown quantity {quantity!r}")


def convert(value: float, from_unit: str, to_unit: str, quantity: str | None = None) -> float:
    """value in from_unit expressed in to_unit. Both must be in one family
    (lengths, speeds, or climb rates); quantity "climb" picks the climb
    table, which is also used when either unit is ft/min."""
    if from_unit == to_unit:
        return value
    if quantity == "climb" or "ft/min" in (from_unit, to_unit):
        table = _CLIMB_MS
    elif from_unit in _LENGTH_M:
        table = _LENGTH_M
    else:
        table = _SPEED_KT
    return value * table[from_unit] / table[to_unit]


def to_display(value: float, quantity: str, stored_in: str, units: Units | None = None) -> float:
    """A stored number (in stored_in) as the number shown for quantity."""
    return convert(value, stored_in, unit_of(quantity, units), quantity)


def from_display(value: float, quantity: str, stored_in: str, units: Units | None = None) -> float:
    """A shown (or typed) number for quantity as the number to store, in stored_in."""
    return convert(value, unit_of(quantity, units), stored_in, quantity)


def decimals(unit: str) -> int:
    """Decimal places a number in unit is shown with by default."""
    return _DECIMALS.get(unit, 2)


def fmt(value: float | None, quantity: str, stored_in: str, units: Units | None = None,
        places: int | None = None) -> str:
    """A stored number written for people: the shown number with its unit,
    e.g. fmt(1.852, "distance", "km") is "1.00 nmi" with nmi chosen. None
    (no value) is "--". places overrides the unit's usual decimals."""
    if value is None:
        return "--"
    unit = unit_of(quantity, units)
    shown = convert(value, stored_in, unit, quantity)
    return f"{shown:.{decimals(unit) if places is None else places}f} {unit}"


def fmt_round(value: float, quantity: str, stored_in: str, units: Units | None = None) -> str:
    """A round stored number (a ring or range preset) written with at most
    two decimals and no trailing zeros: "10 km", "5.4 nmi"."""
    unit = unit_of(quantity, units)
    return f"{round(convert(value, stored_in, unit, quantity), 2):g} {unit}"


def fmt_position(lat: float, lon: float, units: Units | None = None) -> str:
    """A position written in the Position choice: "12.97123, 77.59456"
    (decimal), "12°58'16.4\"N, 77°35'40.4\"E" (dms) or an MGRS reference
    (falling back to decimal outside MGRS's latitudes)."""
    from fgcore.mapping.mgrs import format_dms, latlon_to_mgrs

    choice = unit_of("position", units)
    if choice == "dms":
        return f"{format_dms(lat, True)}, {format_dms(lon, False)}"
    if choice == "mgrs":
        reference = latlon_to_mgrs(lat, lon)
        if reference is not None:
            return reference
    return f"{lat:.5f}, {lon:.5f}"


def current() -> Units:
    """The open scenario's units."""
    return _current


def set_current(units: Units) -> None:
    """Makes units the open scenario's units (fgcore.gui.unit_widgets.
    apply_units also tells every widget)."""
    global _current
    _current = units
