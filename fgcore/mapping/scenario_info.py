"""Scenario metadata for the STK-style workspace (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, sections 1-2): name,
description, folder, the scenario time period in UTC, the SUT aircraft and
where the SUT starts.

Pure data and functions, no Qt. Stored in a scenario file as an optional
top-level "meta" object (scenario_meta_dict / scenario_info_from_dict).
Files written before this existed have no "meta"; scenario_info_from_dict
fills in defaults for them, so they keep loading."""

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from fgcore.mapping.scenario import sanitize_scenario_name
from fgcore.mapping.object_graphics import ObjectGraphics, graphics_from_dict, graphics_to_dict
from fgcore.mapping.scenario_route import RouteWaypoint, route_from_list, route_to_list, validate_route

DEFAULT_PERIOD = timedelta(hours=2)
START_MODES = ("runway", "airborne")
RECENT_SCENARIOS_MAX = 8
_HALF_HOUR = timedelta(minutes=30)


def default_start_utc(now: datetime | None = None) -> datetime:
    """The current UTC time rounded UP to the next whole or half hour,
    seconds dropped. A time already exactly on :00 or :30 is kept as is."""
    if now is None:
        now = datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)
    floor = now.replace(minute=0 if now.minute < 30 else 30, second=0, microsecond=0)
    return floor if floor == now else floor + _HALF_HOUR


def default_stop_utc(start: datetime) -> datetime:
    return start + DEFAULT_PERIOD


@dataclass(frozen=True)
class StartPosition:
    """Where the SUT starts. mode "runway": on the ground at airport_icao,
    on `runway` (blank = FlightGear picks the active runway); lat/lon hold
    the airport reference point from our airport list, used only for map
    centring. mode "airborne": in the air at lat/lon with the given
    altitude, speed and heading."""

    mode: str = "runway"
    airport_icao: str = ""
    runway: str = ""
    lat: float | None = None
    lon: float | None = None
    altitude_ft: float = 0.0
    speed_kt: float = 0.0
    heading_deg: float = 0.0


def _default_start() -> datetime:
    return default_start_utc()


@dataclass
class ScenarioInfo:
    name: str
    description: str = ""
    folder: str = ""
    start_utc: datetime = field(default_factory=_default_start)
    stop_utc: datetime = field(default_factory=lambda: default_stop_utc(_default_start()))
    sut_aircraft: str = ""
    start_position: StartPosition = field(default_factory=StartPosition)
    # The SUT's route after the airborne start (scenario_route.py). Empty
    # = no route: Start Scenario only un-pauses.
    route: tuple[RouteWaypoint, ...] = ()
    # The SUT's 2D/3D Graphics settings (object_graphics.py); None = today's look.
    sut_graphics: ObjectGraphics | None = None
    # The scenario's RF Environment (Scenario Properties > RF Environment):
    # {"rain": bool, "rain_rate_mm_h", "rain_top_km"}; None = never set (no rain).
    rf_environment: dict | None = None
    # The scenario's display units (Scenario Properties > Basic > Units,
    # fgcore/units.py): {"distance", "altitude", "speed", "position"};
    # None = never set (today's km / ft-and-m / kt / decimal degrees).
    units: dict | None = None
    # The 3D View's layer switches (Scenario Properties > 3D Graphics >
    # Global Attributes, scene_feed.DEFAULT_LAYERS minus "edit"); None =
    # never set (the 3D toolbar keeps its last app-wide switches).
    view3d_layers: dict | None = None
    # The scenario's label fonts (Scenario Properties > 2D/3D Graphics >
    # Fonts, fgcore/fonts.py): {"2d": {...}, "3d": {...}}; None = never set
    # (the default fonts).
    fonts: dict | None = None

    def file_path(self) -> str:
        """The .json file this scenario saves to: its folder plus its name
        made safe as a file name (sanitize_scenario_name)."""
        return os.path.join(self.folder, f"{sanitize_scenario_name(self.name)}.json")


def validate_scenario_info(info: ScenarioInfo) -> dict[str, str]:
    """Every problem with info, keyed by the field it belongs to, so a form
    can show each message under its own field. Empty dict = valid."""
    errors: dict[str, str] = {}
    if not info.name.strip():
        errors["name"] = "Enter a scenario name."
    if not info.folder.strip():
        errors["folder"] = "Choose a folder to save the scenario in."
    if info.stop_utc <= info.start_utc:
        errors["stop_utc"] = "Stop time must be after the start time."
    position = info.start_position
    if position.mode == "runway":
        if not position.airport_icao.strip():
            errors["airport"] = "Choose an airport."
    elif position.mode == "airborne":
        if position.lat is None or position.lon is None:
            errors["start_point"] = "Choose a start point."
        if position.altitude_ft <= 0.0:
            errors["altitude_ft"] = "An airborne start needs an altitude above 0 ft."
        if position.speed_kt < 0.0:
            errors["speed_kt"] = "Speed can't be negative."
        if not 0.0 <= position.heading_deg < 360.0:
            errors["heading_deg"] = "Heading must be between 0 and 359.9 degrees."
    else:
        errors["start_point"] = f"Unknown start mode {position.mode!r}."
    route_error = validate_route(info.route, position.mode)
    if route_error is not None:
        errors["route"] = route_error
    return errors


def format_utc(dt: datetime) -> str:
    """Display form used by the animation toolbar: 06 Dec 2026 06:30:00 UTC."""
    return dt.astimezone(timezone.utc).strftime("%d %b %Y %H:%M:%S UTC")


def iso_utc(dt: datetime) -> str:
    """Storage form: 2026-12-06T06:30:00Z."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(text: str) -> datetime:
    """Reads iso_utc's form back (a trailing Z or an explicit offset).
    Raises ValueError for anything else."""
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"time {text!r} has no UTC offset")
    return dt.astimezone(timezone.utc)


def scenario_meta_dict(info: ScenarioInfo) -> dict:
    """The "meta" object written into a scenario file."""
    position = info.start_position
    return {
        "description": info.description,
        "start_utc": iso_utc(info.start_utc),
        "stop_utc": iso_utc(info.stop_utc),
        "sut_aircraft": info.sut_aircraft,
        "start_position": {
            "mode": position.mode, "airport_icao": position.airport_icao, "runway": position.runway,
            "lat": position.lat, "lon": position.lon, "altitude_ft": position.altitude_ft,
            "speed_kt": position.speed_kt, "heading_deg": position.heading_deg,
        },
        "route": route_to_list(info.route),
        **({"sut_graphics": graphics_to_dict(info.sut_graphics)} if info.sut_graphics is not None else {}),
        **({"rf_environment": dict(info.rf_environment)} if info.rf_environment is not None else {}),
        **({"units": dict(info.units)} if info.units is not None else {}),
        **({"view3d_layers": dict(info.view3d_layers)} if info.view3d_layers is not None else {}),
        **({"fonts": dict(info.fonts)} if info.fonts is not None else {}),
    }


def _number_or(value: object, default: float | None) -> float | None:
    """value as a float if it is a real number (a bool is not one),
    otherwise default. Lets a hand-edited file with a bad field load with
    that field's default instead of raising."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return float(value)


def _text(value: object) -> str:
    """value if it is a string, otherwise the empty string."""
    return value if isinstance(value, str) else ""


def scenario_info_from_dict(data: dict, path: str) -> ScenarioInfo:
    """Builds a ScenarioInfo from an already-validated scenario dict and the
    file it was read from (its folder becomes info.folder). A file without
    "meta" gets the default period starting now; if it has a "sut" block
    (older files store the SUT's live position there), that becomes an
    airborne start position, otherwise a runway start with no airport yet."""
    meta = data.get("meta")
    folder = os.path.dirname(path)
    if isinstance(meta, dict):
        p = meta.get("start_position")
        if not isinstance(p, dict):
            p = {}
        defaults = StartPosition()
        start_position = StartPosition(
            mode=p.get("mode") if p.get("mode") in START_MODES else defaults.mode,
            airport_icao=_text(p.get("airport_icao")), runway=_text(p.get("runway")),
            lat=_number_or(p.get("lat"), None), lon=_number_or(p.get("lon"), None),
            altitude_ft=_number_or(p.get("altitude_ft"), defaults.altitude_ft),
            speed_kt=_number_or(p.get("speed_kt"), defaults.speed_kt),
            heading_deg=_number_or(p.get("heading_deg"), defaults.heading_deg),
        )
        try:
            start_utc = parse_iso_utc(meta["start_utc"])
            stop_utc = parse_iso_utc(meta["stop_utc"])
        except (KeyError, TypeError, ValueError, AttributeError):
            start_utc = default_start_utc()
            stop_utc = default_stop_utc(start_utc)
        return ScenarioInfo(
            name=data["name"], description=_text(meta.get("description")), folder=folder,
            start_utc=start_utc, stop_utc=stop_utc,
            sut_aircraft=_text(meta.get("sut_aircraft")), start_position=start_position,
            route=route_from_list(meta.get("route")),
            sut_graphics=graphics_from_dict(meta.get("sut_graphics")),
            rf_environment=dict(meta["rf_environment"]) if isinstance(meta.get("rf_environment"), dict) else None,
            units=dict(meta["units"]) if isinstance(meta.get("units"), dict) else None,
            view3d_layers=dict(meta["view3d_layers"]) if isinstance(meta.get("view3d_layers"), dict) else None,
            fonts=dict(meta["fonts"]) if isinstance(meta.get("fonts"), dict) else None,
        )
    start = default_start_utc()
    sut = data.get("sut")
    if isinstance(sut, dict):
        start_position = StartPosition(
            mode="airborne", lat=sut["lat"], lon=sut["lon"], altitude_ft=float(sut["altitude_ft"]),
            speed_kt=float(sut["speed_kt"]), heading_deg=float(sut["heading_deg"]) % 360.0,
        )
    else:
        start_position = StartPosition()
    return ScenarioInfo(
        name=data["name"], folder=folder, start_utc=start, stop_utc=default_stop_utc(start),
        start_position=start_position,
    )
