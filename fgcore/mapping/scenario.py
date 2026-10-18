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
import re

from fgcore.mapping.models import MarkerKind

SCHEMA_VERSION = 1

_VALID_KINDS = {kind.value for kind in MarkerKind}
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*]')


def sanitize_scenario_name(name: str) -> str:
    """A user-typed scenario name -> a safe filename stem (no extension).
    Strips characters Windows path components can't contain; collapses
    to "scenario" if nothing printable survives, so a save never silently
    produces an empty filename."""
    cleaned = _INVALID_FILENAME_CHARS.sub("", name).strip()
    return cleaned or "scenario"


def build_scenario_dict(name: str, emitters: list[dict], sut: dict | None, background: dict | None) -> dict:
    """emitters is already a list of plain dicts (see this module's own
    docstring for the shape) - building MapMarker-to-dict conversion is
    the caller's (MainWindow's) job, since it needs live app state this
    module deliberately doesn't depend on. sut/background are omitted
    entirely (not stored as null) when there's nothing to save - see the
    design spec's own "sut is always present... simply omits teleport"
    vs. background being entirely absent distinction."""
    data: dict = {"schema_version": SCHEMA_VERSION, "name": name, "emitters": emitters}
    if sut is not None:
        data["sut"] = sut
    if background is not None:
        data["background"] = background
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
    if schema_version != SCHEMA_VERSION:
        errors.append(f"unsupported schema_version: {schema_version!r} (this version of FlightCore understands {SCHEMA_VERSION})")

    if not isinstance(data.get("name"), str):
        errors.append("missing or non-string 'name'")

    emitters = data.get("emitters")
    if not isinstance(emitters, list):
        errors.append("missing or non-list 'emitters'")
        emitters = []
    for index, emitter in enumerate(emitters):
        errors.extend(_validate_emitter(emitter, index))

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

    return errors


def _validate_emitter(emitter: object, index: int) -> list[str]:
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
    route = emitter.get("route")
    if route is not None:
        errors.extend(_validate_route(route, prefix))
    return errors


def _validate_route(route: object, prefix: str) -> list[str]:
    if not isinstance(route, dict):
        return [f"{prefix}.route is not a JSON object"]
    mode = route.get("mode")
    if mode == "pattern":
        errors = []
        if not isinstance(route.get("pattern_kind"), str):
            errors.append(f"{prefix}.route: missing or non-string 'pattern_kind'")
        if not isinstance(route.get("params"), dict):
            errors.append(f"{prefix}.route: missing or non-dict 'params'")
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


def save_scenario_file(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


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
        }
    return None
