"""Scenario save/load: a scenario is a named, reloadable snapshot of the
map's current state (emitters + presets, each airborne emitter's route/
pattern, the SUT's starting state, the loaded background) saved as one
JSON file under scenarios/.

Deliberately plain Python with no Qt/PySide6 import - this module owns
the schema, validation, and file I/O only. fgcore/gui/main_window.py owns
gathering live state into this shape on Save and reconstructing it by
calling its own existing entry points on Load (see this project's design
spec, docs/superpowers/specs/2026-10-18-scenario-save-load-design.md,
for why loading must drive those same live code paths rather than a
parallel "scenario replay" implementation - that's what makes a loaded
scenario automatically get the same real LOS/detection math live mode
has).
"""

import json
import os
import math
import re
from datetime import datetime

from fgcore.attachments.model import RF_FIELD_NAMES, attachment_to_dict, legacy_attachments, validate_attachment_dict
from fgcore.mapping.models import MarkerKind
from fgcore.los.rf_environment import rf_environment_errors
from fgcore.fonts import fonts_errors
from fgcore.units import units_errors
from fgcore.view3d.scene_feed import view3d_layers_errors
from fgcore.mapping.object_graphics import graphics_from_dict, graphics_to_dict
from fgcore.mapping.planned_route import flyable as planned_route_flyable
from fgcore.mapping.planned_route import planned_route_from_dict

# Version 2 stores each emitter's radars and sensors as an "attachments"
# list and the SUT's as a top-level "sut_attachments" list. Version 1 files
# (flat radar/EOIR/RF fields per emitter) are still read; see
# emitter_attachment_dicts. Version 3 (C2) keeps version 2's layout; a
# radar's dict carries `antenna` or `antenna_link` instead of
# `facing_deg`/`sector_width_deg`. Older radar dicts convert to a sector
# antenna in `attachment_from_dict`. Version 4 (C3a) adds Transmitter and
# Receiver attachments; a receiver's `link_from` owner is `"sut"` or
# `"marker:<save_id>"`. Version 5 (E2) adds a top-level `terrain_edits`
# list: the "This scenario" elevation edits (fgcore/los/terrain_edits.py).
# Versions 1-4 load with no edits. Version 6 (routes and positions) adds
# two optional emitter keys: "planned_route" (an airborne emitter's planned
# route, fgcore/mapping/planned_route.planned_route_to_dict) and
# "altitude_msl_m" (a Facility's fixed antenna altitude). Versions 1-5
# load with neither. Version 7 (per-object graphics) adds an optional
# "graphics" per emitter and meta["sut_graphics"]
# (fgcore/mapping/object_graphics.graphics_to_dict). Versions 1-6 load with
# none: every object keeps today's look. Version 8 (detailed RF) adds an
# optional meta["rf_environment"] ({"rain", "rain_rate_mm_h",
# "rain_top_km"}, fgcore/los/rf_environment.py) and the radar / transmitter
# / receiver / antenna group C keys inside attachments. Versions 1-7 load
# with no rain and every radar single-pulse, as before. Version 9
# (scenario-wide settings, group D) adds an optional meta["units"]
# (fgcore/units.py: distance, altitude, speed, position). Versions 1-8
# load with today's units.
SCHEMA_VERSION = 9
SUPPORTED_SCHEMA_VERSIONS = (1, 2, 3, 4, 5, 6, 7, 8, 9)

# Only the four emitter kinds are ever saveable/loadable as a scenario
# emitter entry - a waypoint/destination/airport marker is map-only
# navigation state, not an emitter, and was never meant to round-trip
# through a scenario file (see MainWindow._build_scenario_data's
# own marker.kind.is_emitter filter, which this must stay in sync with).
_VALID_KINDS = {kind.value for kind in MarkerKind if kind.is_emitter}
# The only pattern_kind strings _pattern_waypoints/_pattern_flight_path
# (fgcore/gui/main_window.py) actually understand - anything else falls
# through their if/elif chain into the figure8 branch and KeyErrors on a
# missing loop_diameter_km, which must be caught here, before any live
# map mutation, rather than there.
_VALID_PATTERN_KINDS = {"circle", "racetrack", "figure8", "custom", "standoff_orbit", "s_turn"}
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*]')


def sanitize_scenario_name(name: str) -> str:
    """A user-typed scenario name -> a safe filename stem (no extension).
    Strips characters Windows path components can't contain; collapses
    to "scenario" if nothing printable survives, so a save never silently
    produces an empty filename."""
    cleaned = _INVALID_FILENAME_CHARS.sub("", name).strip()
    return cleaned or "scenario"


def build_scenario_dict(name: str, emitters: list[dict], sut: dict | None, background: dict | None,
                        meta: dict | None = None, sut_attachments: list[dict] | None = None,
                        terrain_edits: list[dict] | None = None) -> dict:
    """emitters is already a list of plain dicts (see this module's own
    docstring for the shape) - building MapMarker-to-dict conversion is
    the caller's (MainWindow's) job, since it needs live app state this
    module deliberately doesn't depend on. sut/background are omitted
    entirely (not stored as null) when there's nothing to save - see the
    design spec's own "sut is always present... simply omits teleport"
    vs. background being entirely absent distinction. meta is the optional
    scenario metadata object from fgcore.mapping.scenario_info.scenario_meta_dict;
    omitted when None, so a file without it looks exactly like before.
    sut_attachments is the SUT's own attachment dict list, stored top-level
    (not inside "sut", which is omitted before telemetry arrives); omitted
    when None. terrain_edits is the scenario's own elevation edit list
    (version 5); always written, empty when there are none."""
    data: dict = {"schema_version": SCHEMA_VERSION, "name": name, "emitters": emitters}
    if sut is not None:
        data["sut"] = sut
    if background is not None:
        data["background"] = background
    if meta is not None:
        data["meta"] = meta
    if sut_attachments is not None:
        data["sut_attachments"] = sut_attachments
    data["terrain_edits"] = list(terrain_edits or [])
    return data


def validate_scenario_dict(data: object) -> list[str]:
    """Returns every validation error found (not just the first), so a
    single bad scenario file's report is useful in one pass. Empty list
    means data is safe to act on. Never raises - a malformed/wrong-typed
    value anywhere just becomes one more entry in the returned list."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["scenario file is not a JSON object"]

    schema_version = data.get("schema_version")
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        errors.append(f"unsupported schema_version: {schema_version!r} (this version of FlightCore understands {', '.join(map(str, SUPPORTED_SCHEMA_VERSIONS))})")

    if not isinstance(data.get("name"), str):
        errors.append("missing or non-string 'name'")

    emitters = data.get("emitters")
    if not isinstance(emitters, list):
        errors.append("missing or non-list 'emitters'")
        emitters = []
    for index, emitter in enumerate(emitters):
        errors.extend(_validate_emitter(emitter, index, schema_version))

    sut = data.get("sut")
    if sut is not None:
        if not isinstance(sut, dict):
            errors.append("'sut' must be an object")
        else:
            errors.extend(_validate_latlon(sut, "sut"))
            for field in ("altitude_ft", "heading_deg", "speed_kt"):
                if not isinstance(sut.get(field), (int, float)):
                    errors.append(f"sut: missing or non-numeric '{field}'")

    background = data.get("background")
    if background is not None:
        if not isinstance(background, dict):
            errors.append("'background' must be an object")
        else:
            if not isinstance(background.get("image_path"), str):
                errors.append("background: missing or non-string 'image_path'")
            for field in ("min_lat", "max_lat", "min_lon", "max_lon"):
                if not isinstance(background.get(field), (int, float)):
                    errors.append(f"background: missing or non-numeric '{field}'")

    meta = data.get("meta")
    if meta is not None:
        errors.extend(_validate_meta(meta))

    sut_attachments = data.get("sut_attachments")
    if sut_attachments is not None:
        if not isinstance(sut_attachments, list):
            errors.append("'sut_attachments' must be a list")
        else:
            for index, item in enumerate(sut_attachments):
                errors.extend(validate_attachment_dict(item, f"sut_attachments[{index}]"))

    # Version 5: the scenario's own terrain edits, each checked like a terrain.json edit.
    terrain_edits = data.get("terrain_edits")
    if terrain_edits is not None:  # checked whatever the version: a stray key must not reach the bake unchecked
        if not isinstance(terrain_edits, list):
            errors.append("'terrain_edits' must be a list")
        else:
            from fgcore.los.terrain_edits import validate_edit  # lazy: keeps this module's import light
            seen: set = set()
            for index, edit in enumerate(terrain_edits):
                prefix = f"terrain_edits[{index}]"
                problems = validate_edit(edit, prefix)
                errors.extend(problems)
                edit_id = edit.get("id") if isinstance(edit, dict) else None
                if not problems:  # an entry already refused is not also counted as a duplicate
                    if edit_id in seen:
                        errors.append(f"{prefix}: duplicate id {edit_id!r}")
                    seen.add(edit_id)
    return errors


def emitter_attachment_dicts(emitter: dict) -> list[dict]:
    """The attachment dicts for one validated scenario emitter entry: the
    entry's own "attachments" list when it has one (every version 2 entry;
    _validate_emitter also validates one found in a version 1 entry), or a
    version 1 entry's flat radar/EOIR/RF/facing/sector fields converted
    with fgcore.attachments.model.legacy_attachments (unknown preset names
    are dropped, as the version 1 loader always did). An Aircraft entry's
    flat facing/sector are dropped there (airborne=True), because the old
    code never applied them to an Aircraft's radar."""
    if emitter.get("attachments") is not None:
        return list(emitter["attachments"])
    rf_values = {name: emitter.get(name) for name in RF_FIELD_NAMES}
    rf = rf_values if rf_values["transmit_power_dbm"] is not None else None
    return [
        attachment_to_dict(attachment)
        for attachment in legacy_attachments(
            emitter.get("radar_preset_id"), emitter.get("eoir_sensor_preset_id"),
            emitter.get("facing_deg"), emitter.get("sector_width_deg"), rf,
            airborne=emitter.get("kind") == MarkerKind.EMITTER_AIRBORNE.value,
        )
    ]


def _validate_emitter(emitter: object, index: int, schema_version: int) -> list[str]:
    prefix = f"emitters[{index}]"
    if not isinstance(emitter, dict):
        return [f"{prefix} is not a JSON object"]
    errors: list[str] = []
    kind = emitter.get("kind")
    if kind not in _VALID_KINDS:
        errors.append(f"{prefix}: unknown kind {kind!r}")
    if not isinstance(emitter.get("name"), str):
        errors.append(f"{prefix}: missing or non-string 'name'")
    errors.extend(_validate_latlon(emitter, prefix))
    # facing_deg/sector_width_deg are optional (None/absent means
    # omnidirectional, same backward-compatible convention as every
    # other optional emitter field below) - present and numeric, or
    # simply absent, is all that's required.
    # Version 2 entries keep only facing_deg (the platform heading); the
    # sector width lives inside each radar attachment.
    for optional_numeric_field in (("facing_deg", "sector_width_deg") if schema_version == 1 else ("facing_deg",)):
        value = emitter.get(optional_numeric_field)
        if value is None:
            continue
        # bool is a subclass of int, so isinstance(value, (int, float))
        # is True for True/False too - reject it explicitly before the
        # numeric check below would otherwise let it through.
        # math.isfinite also rejects JSON NaN and Infinity, which Python's
        # json module reads as floats: a NaN facing would otherwise reach
        # the map's coverage wedge as a NaN centre.
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            errors.append(f"{prefix}: '{optional_numeric_field}' must be numeric if present")
        elif optional_numeric_field == "sector_width_deg" and not (0 < value <= 360):
            errors.append(f"{prefix}: 'sector_width_deg' must be > 0 and <= 360 if present")
    # E3: an optional "viewshed" object {"on": bool, "mode": sut|msl|agl, "height_m": 0..30000}.
    viewshed = emitter.get("viewshed")
    if viewshed is not None:
        height = viewshed.get("height_m") if isinstance(viewshed, dict) else None
        if not (isinstance(viewshed, dict) and isinstance(viewshed.get("on"), bool)
                and viewshed.get("mode") in ("sut", "msl", "agl")
                and isinstance(height, (int, float)) and not isinstance(height, bool)
                and math.isfinite(height) and 0 <= height <= 30000):
            errors.append(f"{prefix}: viewshed must be {{on: bool, mode: sut|msl|agl, height_m: 0-30000}} if present")
    # Version 6: an optional "planned_route" (airborne only) and
    # "altitude_msl_m". The route must pass the Route page's own checks
    # (ranges, pattern kind, fields and size limits), except that a route
    # whose acceleration no longer fits a dragged leg still loads (its
    # timeline spreads that speed change over the leg instead).
    planned = emitter.get("planned_route")
    if planned is not None:
        route = planned_route_from_dict(planned)
        numbers = [] if route is None else [
            value for w in route.waypoints
            for value in (w.lat, w.lon, w.altitude_ft, w.speed_kt, w.turn_radius_km, w.accel_kts) if value is not None
        ]
        if kind != MarkerKind.EMITTER_AIRBORNE.value:
            errors.append(f"{prefix}: only an airborne emitter can have a planned_route")
        elif route is None or not all(math.isfinite(v) for v in numbers) or not planned_route_flyable(route):
            errors.append(f"{prefix}: planned_route is not a valid planned route")
    altitude_msl_m = emitter.get("altitude_msl_m")
    if altitude_msl_m is not None and (
        isinstance(altitude_msl_m, bool) or not isinstance(altitude_msl_m, (int, float))
        or not math.isfinite(altitude_msl_m) or not -500.0 <= altitude_msl_m <= 30000.0
    ):
        errors.append(f"{prefix}: 'altitude_msl_m' must be a number from -500 to 30000 if present")
    errors.extend(_validate_graphics(emitter.get("graphics"), f"{prefix}: graphics"))
    # An optional "description" holds the object's free-text notes
    # (sub-project D); absent means none.
    description = emitter.get("description")
    if description is not None and not isinstance(description, str):
        errors.append(f"{prefix}: 'description' must be a string if present")
    # An optional integer "save_id" records the marker's database id at save
    # time, so the loader can re-point sensor targets at the reloaded ids.
    save_id = emitter.get("save_id")
    if save_id is not None and (isinstance(save_id, bool) or not isinstance(save_id, int)):
        errors.append(f"{prefix}: 'save_id' must be an integer if present")
    if schema_version >= 2:
        attachments = emitter.get("attachments")
        if not isinstance(attachments, list):
            errors.append(f"{prefix}: missing or non-list 'attachments'")
        else:
            for item_index, item in enumerate(attachments):
                errors.extend(validate_attachment_dict(item, f"{prefix}.attachments[{item_index}]"))
    else:
        # emitter_attachment_dicts reads an entry's "attachments" list
        # whenever it is present, so a version 1 entry that carries one
        # anyway is validated the same way as a version 2 entry. Otherwise
        # a malformed list would pass here and raise during loading, after
        # the old scenario had already been cleared.
        attachments = emitter.get("attachments")
        if attachments is not None:
            if not isinstance(attachments, list):
                errors.append(f"{prefix}: 'attachments' must be a list if present")
            else:
                for item_index, item in enumerate(attachments):
                    errors.extend(validate_attachment_dict(item, f"{prefix}.attachments[{item_index}]"))
        # transmit_power_dbm and friends: all-8-or-none (see docs/superpowers/
        # specs/2026-11-11-dbm-radar-link-budget-design.md section 5.2 - a
        # partially-filled set can't produce a real dBm number). Absent
        # entirely is valid (today's existing behavior, pre-dating this
        # feature); present, every one of the 8 must be numeric and present.
        rf_field_names = RF_FIELD_NAMES
        rf_values = {name: emitter.get(name) for name in rf_field_names}
        rf_present_count = sum(1 for v in rf_values.values() if v is not None)
        if 0 < rf_present_count < len(rf_field_names):
            errors.append(f"{prefix}: real-RF fields must all be present or all absent, not a partial set")
        elif rf_present_count == len(rf_field_names):
            for name, value in rf_values.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    errors.append(f"{prefix}: '{name}' must be numeric")
            if isinstance(rf_values["frequency_mhz"], (int, float)) and not isinstance(rf_values["frequency_mhz"], bool) and rf_values["frequency_mhz"] <= 0:
                errors.append(f"{prefix}: 'frequency_mhz' must be > 0")
            if isinstance(rf_values["pulse_width_us"], (int, float)) and not isinstance(rf_values["pulse_width_us"], bool) and rf_values["pulse_width_us"] <= 0:
                errors.append(f"{prefix}: 'pulse_width_us' must be > 0")
            if (
                isinstance(rf_values["pri_us"], (int, float)) and not isinstance(rf_values["pri_us"], bool)
                and isinstance(rf_values["pulse_width_us"], (int, float)) and not isinstance(rf_values["pulse_width_us"], bool)
                and rf_values["pri_us"] <= rf_values["pulse_width_us"]
            ):
                errors.append(f"{prefix}: 'pri_us' must be greater than 'pulse_width_us' (a pulse can't be longer than its own repetition interval)")
    route = emitter.get("route")
    if route is not None:
        # Only an airborne emitter can actually fly a route/pattern live
        # (_on_pattern_start_requested hardcodes EMITTER_AIRBORNE on the
        # marker it creates) - a marine/static/ship emitter with a route
        # would silently turn into an airborne one on load otherwise.
        if kind != MarkerKind.EMITTER_AIRBORNE.value:
            errors.append(f"{prefix}: a non-airborne emitter ({kind!r}) cannot have a route")
        errors.extend(_validate_route(route, prefix))
    return errors


def _validate_route(route: object, prefix: str) -> list[str]:
    if not isinstance(route, dict):
        return [f"{prefix}.route is not a JSON object"]
    mode = route.get("mode")
    if mode == "pattern":
        errors = []
        pattern_kind = route.get("pattern_kind")
        if pattern_kind not in _VALID_PATTERN_KINDS:
            errors.append(f"{prefix}.route: unknown pattern_kind {pattern_kind!r}")
        params = route.get("params")
        if not isinstance(params, dict):
            errors.append(f"{prefix}.route: missing or non-dict 'params'")
        else:
            if not isinstance(params.get("altitude_ft"), (int, float)):
                errors.append(f"{prefix}.route: params missing or non-numeric 'altitude_ft'")
            if not isinstance(params.get("speed_kt"), (int, float)):
                errors.append(f"{prefix}.route: params missing or non-numeric 'speed_kt'")
            if not isinstance(params.get("repeat"), bool):
                errors.append(f"{prefix}.route: params missing or non-bool 'repeat'")
        return errors
    if mode == "waypoints":
        errors = []
        points = route.get("points")
        valid_points = (
            isinstance(points, list) and len(points) > 0
            and all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in points)
        )
        if not valid_points:
            errors.append(f"{prefix}.route: 'points' must be a non-empty list of [lat, lon] pairs")
        if not isinstance(route.get("repeat"), bool):
            errors.append(f"{prefix}.route: missing or non-bool 'repeat'")
        if not isinstance(route.get("speed_kt"), (int, float)):
            errors.append(f"{prefix}.route: missing or non-numeric 'speed_kt'")
        if not isinstance(route.get("altitude_ft"), (int, float)):
            errors.append(f"{prefix}.route: missing or non-numeric 'altitude_ft'")
        return errors
    return [f"{prefix}.route: unknown mode {mode!r}"]


def _validate_latlon(obj: dict, prefix: str) -> list[str]:
    errors = []
    lat = obj.get("lat")
    lon = obj.get("lon")
    if not isinstance(lat, (int, float)) or not (-90.0 <= lat <= 90.0):
        errors.append(f"{prefix}: lat out of range or missing: {lat!r}")
    if not isinstance(lon, (int, float)) or not (-180.0 <= lon <= 180.0):
        errors.append(f"{prefix}: lon out of range or missing: {lon!r}")
    return errors


_ICAO_RE = re.compile(r"^[A-Za-z0-9]{2,8}$")
_RUNWAY_RE = re.compile(r"^[A-Za-z0-9]{1,4}$")


def _validate_meta(meta: object) -> list[str]:
    """Checks the optional "meta" object (fgcore.mapping.scenario_info):
    both times must be ISO-8601 UTC and stop must be after start; the
    start position, if present, must be an object with a known mode.
    Parses times with datetime.fromisoformat directly rather than
    importing scenario_info, which imports this module."""
    if not isinstance(meta, dict):
        return ["'meta' must be an object"]
    errors: list[str] = []
    times = {}
    for key in ("start_utc", "stop_utc"):
        value = meta.get(key)
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("no UTC offset")
            times[key] = parsed
        except ValueError:
            errors.append(f"meta: '{key}' is not an ISO-8601 UTC time: {value!r}")
    if len(times) == 2 and times["stop_utc"] <= times["start_utc"]:
        errors.append("meta: stop_utc must be after start_utc")
    position = meta.get("start_position")
    if position is not None:
        if not isinstance(position, dict):
            errors.append("meta: 'start_position' must be an object")
        elif position.get("mode") not in ("runway", "airborne"):
            errors.append(f"meta: start_position mode must be 'runway' or 'airborne', not {position.get('mode')!r}")
        else:
            # Numeric fields must be real numbers (a bool is not one); lat and
            # lon may also be null, meaning "not chosen yet".
            for key in ("lat", "lon", "altitude_ft", "speed_kt", "heading_deg"):
                if key not in position:
                    continue
                value = position[key]
                if value is None and key in ("lat", "lon"):
                    continue
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    errors.append(f"meta: start_position '{key}' must be a number: {value!r}")
            # The airport and runway reach FlightGear's telnet server, so a
            # non-empty one must look like a real identifier. Empty is fine.
            for key, pattern in (("airport_icao", _ICAO_RE), ("runway", _RUNWAY_RE)):
                value = position.get(key)
                if isinstance(value, str) and value and not pattern.fullmatch(value):
                    errors.append(f"meta: start_position '{key}' is not a valid identifier: {value!r}")
    errors.extend(_validate_graphics(meta.get("sut_graphics"), "meta: sut_graphics"))
    errors.extend(f"meta: {key}: {message}" for key, message in rf_environment_errors(meta.get("rf_environment")).items())
    errors.extend(f"meta: units: {key}: {message}" for key, message in units_errors(meta.get("units")).items())
    errors.extend(f"meta: {key}: {message}" for key, message in view3d_layers_errors(meta.get("view3d_layers")).items())
    errors.extend(f"meta: {key}: {message}" for key, message in fonts_errors(meta.get("fonts")).items())
    # The free-text fields must be strings when present.
    for key in ("description", "sut_aircraft"):
        if key in meta and not isinstance(meta[key], str):
            errors.append(f"meta: '{key}' must be a string: {meta[key]!r}")
    return errors


def _validate_graphics(value: object, where: str) -> list[str]:
    """An optional graphics object (version 7) must be one graphics_from_dict
    keeps whole: a field it drops (unknown, wrong type or out of range, such
    as colour "red"), a contour it drops (an 11th ring, a 1e9 km ring, a
    duplicate) or label text it shortens is reported instead of silently
    lost. Contour order doesn't matter (they are sorted on reading)."""
    if value is None:
        return []
    graphics = graphics_from_dict(value)
    kept = graphics_to_dict(graphics) if graphics is not None else None
    if kept is None or set(kept) != set(value) or (
        "contours_km" in value and len(kept["contours_km"]) != len(value["contours_km"])
    ) or ("label_text" in value and kept["label_text"] != value["label_text"]):
        return [f"{where} has a setting that is unknown, of the wrong type or out of range"]
    return []


def save_scenario_file(path: str, data: dict) -> None:
    """Writes the scenario to <path>.tmp and swaps it in with os.replace, so a failure part-way leaves
    the old file intact (a scenario now holds user-authored terrain edits) and no .tmp behind."""
    tmp = f"{path}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def load_scenario_file(path: str) -> dict:
    """Raises json.JSONDecodeError on malformed JSON, OSError if the file
    can't be read - the caller (MainWindow's load handler) is responsible
    for catching these and showing a message, not this function."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def route_intent_from_state(state: dict) -> dict | None:
    """Reads one airborne emitter's live _airborne_emitter_state entry
    (fgcore/gui/main_window.py) and returns its route/pattern in
    saveable form, or None if it isn't currently flying one.

    segments is the "is this actually flying right now" signal (not
    pattern_running/pattern_kind - see _on_airborne_route_stop's own
    comment: pattern_kind/pattern_params are never cleared when a
    pattern stops, so checking them alone would report a stopped
    pattern as still active)."""
    if state.get("segments") is None:
        return None
    if state.get("pattern_running") and state.get("pattern_kind") is not None:
        return {"mode": "pattern", "pattern_kind": state["pattern_kind"], "params": state.get("pattern_params") or {}}
    waypoints = state.get("pending_route_waypoints")
    # speed_kt > 0 guard: _on_airborne_route_stop unconditionally zeroes
    # speed_kt on any stop (pattern or waypoint route) but - unlike
    # pattern_running for a tagged pattern - never clears
    # pending_route_waypoints/segments for a hand-built waypoint route,
    # so without this check a STOPPED custom route would be reported as
    # still actively flying.
    if waypoints and state.get("speed_kt", 0) > 0:
        return {
            "mode": "waypoints",
            "points": [[lat, lon] for lat, lon in waypoints],
            "repeat": bool(state.get("route_repeat", False)),
            "speed_kt": float(state.get("route_speed_kt", 0.0)),
            # Needed on load so the reconstructed emitter comes back at
            # its real saved altitude instead of _on_emitter_added's
            # hardcoded 3000ft default (see MainWindow._on_scenario_
            # load_requested's waypoints-mode branch).
            "altitude_ft": float(state.get("altitude_ft", 0.0)),
        }
    return None
