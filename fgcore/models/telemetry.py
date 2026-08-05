"""Telemetry sample model.

FIELD_ORDER must match, in order, the <chunk> list in
fgcore/protocol/telemetry_protocol.xml - the Generic Protocol output is a
plain comma-separated line with no field names, so position is the only
thing that ties a value to a meaning.
"""

import math
from dataclasses import dataclass, field, fields

_G_FPS2 = 32.174
_KT_TO_FPS = 1.68781
# Below this bank angle, treat the aircraft as not turning - tan(bank) is
# near zero there, which would blow the radius up toward infinity.
_MIN_BANK_DEG_FOR_TURN = 1.0

FIELD_ORDER = (
    "sim_time_sec",
    "latitude_deg",
    "longitude_deg",
    "altitude_ft",
    "altitude_agl_ft",
    "airspeed_kt",
    "groundspeed_kt",
    "vertical_speed_fps",
    "heading_deg",
    "pitch_deg",
    "roll_deg",
    "throttle",
    "rpm",
    "fuel_lbs",
    "on_ground",
)


@dataclass
class TelemetrySample:
    sim_time_sec: float
    latitude_deg: float
    longitude_deg: float
    altitude_ft: float
    altitude_agl_ft: float
    airspeed_kt: float
    groundspeed_kt: float
    vertical_speed_fps: float
    heading_deg: float
    pitch_deg: float
    roll_deg: float
    throttle: float
    rpm: float
    fuel_lbs: float
    on_ground: bool
    received_at: float = 0.0
    """Wall-clock time.time() the UDP packet was received, filled in by the receiver."""
    turn_radius_ft: float | None = field(init=False, default=None)
    """Derived from roll_deg/airspeed_kt in __post_init__ - not part of the
    FlightGear Generic Protocol stream, computed client-side."""

    def __post_init__(self) -> None:
        self.turn_radius_ft = _turn_radius_ft(self.roll_deg, self.airspeed_kt)

    @classmethod
    def from_csv_line(cls, line: str, received_at: float) -> "TelemetrySample":
        parts = line.strip().split(",")
        if len(parts) != len(FIELD_ORDER):
            raise ValueError(
                f"expected {len(FIELD_ORDER)} fields, got {len(parts)}: {line!r}"
            )
        values = dict(zip(FIELD_ORDER, parts))
        return cls(
            sim_time_sec=float(values["sim_time_sec"]),
            latitude_deg=float(values["latitude_deg"]),
            longitude_deg=float(values["longitude_deg"]),
            altitude_ft=float(values["altitude_ft"]),
            altitude_agl_ft=float(values["altitude_agl_ft"]),
            airspeed_kt=float(values["airspeed_kt"]),
            groundspeed_kt=float(values["groundspeed_kt"]),
            vertical_speed_fps=float(values["vertical_speed_fps"]),
            heading_deg=float(values["heading_deg"]),
            pitch_deg=float(values["pitch_deg"]),
            roll_deg=float(values["roll_deg"]),
            throttle=float(values["throttle"]),
            rpm=float(values["rpm"]),
            fuel_lbs=float(values["fuel_lbs"]),
            on_ground=bool(int(values["on_ground"])),
            received_at=received_at,
        )


TELEMETRY_FIELD_NAMES = tuple(f.name for f in fields(TelemetrySample))


def _turn_radius_ft(roll_deg: float, airspeed_kt: float) -> float | None:
    """Standard coordinated-turn radius: R = V^2 / (g * tan(bank))."""
    if abs(roll_deg) < _MIN_BANK_DEG_FOR_TURN:
        return None
    velocity_fps = airspeed_kt * _KT_TO_FPS
    return velocity_fps**2 / (_G_FPS2 * math.tan(math.radians(abs(roll_deg))))
