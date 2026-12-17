"""Which 3D model file the viewer loads for each object (spec section 4).

FlightGear models are an .ac file, or a FlightGear XML wrapper
(<PropertyList> with a <path> to the .ac, or to another wrapper, and an
<offsets> block placing it in the aircraft frame). The viewer gets the
final .ac path plus the summed offsets of the wrappers' own top-level
<offsets> blocks. Animations, sub-models (<model> children) and their
offsets are ignored: E1 draws the static model.

Paths in a wrapper are relative to the wrapper's own folder first, then
to FG_ROOT, as FlightGear resolves them. Everything is read from local
files only and cached, since the same few models are asked for on every
scene rebuild."""

import logging
import os
import xml.etree.ElementTree as ET
from functools import lru_cache

logger = logging.getLogger(__name__)

_MAX_WRAPPER_DEPTH = 3
_OFFSET_TAGS = (("x_m", "x-m"), ("y_m", "y-m"), ("z_m", "z-m"), ("heading_deg", "heading-deg"),
                ("pitch_deg", "pitch-deg"), ("roll_deg", "roll-deg"))


def _zero_offsets() -> dict:
    """A fresh offsets dict with every _OFFSET_TAGS key (x/y/z in metres,
    heading/pitch/roll in degrees) set to 0.0, the model placement used when
    a wrapper XML has no offsets."""
    return {key: 0.0 for key, _tag in _OFFSET_TAGS}


def _read_offsets(root: ET.Element) -> dict:
    """The wrapper's top-level <offsets> values (missing or unreadable
    ones count as 0)."""
    offsets = _zero_offsets()
    block = root.find("offsets")
    if block is None:
        return offsets
    for key, tag in _OFFSET_TAGS:
        text = block.findtext(tag)
        try:
            offsets[key] = float(text) if text is not None else 0.0
        except ValueError:
            logger.warning("3D View: bad <%s> %r in a model wrapper", tag, text)
    return offsets


def _find(path: str, base_dir: str, fg_root: str) -> str | None:
    """path as an existing file: absolute as given, else relative to
    base_dir, else relative to fg_root."""
    if os.path.isabs(path):
        return path if os.path.isfile(path) else None
    for folder in (base_dir, fg_root):
        if folder:
            candidate = os.path.normpath(os.path.join(folder, path))
            if os.path.isfile(candidate):
                return candidate
    return None


def _resolve_file(path: str, fg_root: str, depth: int) -> dict | None:
    """An existing model file's result: an XML wrapper is followed (its
    offsets added to the inner result), anything else is the model."""
    if not path.lower().endswith(".xml"):
        return {"path": path.replace("\\", "/"), **_zero_offsets()}
    if depth >= _MAX_WRAPPER_DEPTH:
        logger.warning("3D View: model wrappers nested too deep at %s", path)
        return None
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as error:
        logger.warning("3D View: can't read model wrapper %s: %s", path, error)
        return None
    inner = (root.findtext("path") or "").strip()
    found = _find(inner, os.path.dirname(path), fg_root) if inner else None
    if found is None:
        logger.warning("3D View: model wrapper %s names a missing model %r", path, inner)
        return None
    result = _resolve_file(found, fg_root, depth + 1)
    if result is None:
        return None
    own = _read_offsets(root)
    return {"path": result["path"], **{key: result[key] + own[key] for key in own}}


@lru_cache(maxsize=256)
def resolve_model(path: str, fg_root: str) -> dict | None:
    """The model to draw for path (absolute, or relative to fg_root), as
    {"path", "x_m", "y_m", "z_m", "heading_deg", "pitch_deg", "roll_deg"}
    with forward slashes in path. None when path is empty or nothing
    readable is found (the viewer then draws a coloured marker)."""
    if not path:
        return None
    found = _find(path, "", fg_root)
    if found is None:
        logger.warning("3D View: model not found: %s", path)
        return None
    return _resolve_file(found, fg_root, 0)


def _set_files(aircraft_id: str, fg_root: str, extra_dir: str) -> list[str]:
    """Every <aircraft_id>-set.xml under fg_root/Aircraft/*/ and
    extra_dir/*/ (FlightGear's own aircraft layout)."""
    found = []
    for base in (os.path.join(fg_root, "Aircraft") if fg_root else "", extra_dir):
        if not base or not os.path.isdir(base):
            continue
        for folder in sorted(os.listdir(base)):
            candidate = os.path.join(base, folder, f"{aircraft_id}-set.xml")
            if os.path.isfile(candidate):
                found.append(candidate)
    return found


def _model_path_in(set_file: str, depth: int = 0) -> str | None:
    """sim/model/path from a -set.xml, following its PropertyList
    include= files (the c172p keeps it in c172p-main.xml). The file's
    own value wins over an included one's."""
    try:
        root = ET.parse(set_file).getroot()
    except (ET.ParseError, OSError):
        return None
    own = root.findtext("sim/model/path")
    if own:
        return own.strip()
    include = root.get("include")
    if include and depth < _MAX_WRAPPER_DEPTH:
        return _model_path_in(os.path.join(os.path.dirname(set_file), include), depth + 1)
    return None


@lru_cache(maxsize=16)
def sut_model(aircraft_id: str, fg_root: str, extra_dir: str) -> dict | None:
    """The launched aircraft's model: its -set.xml's sim/model/path,
    resolved like resolve_model. The path is relative to FG_ROOT
    ("Aircraft/c172p/Models/c172p.xml"); for an aircraft outside FG_ROOT
    the "Aircraft/<folder>/" part is mapped to its own folder."""
    if not aircraft_id:
        return None
    for set_file in _set_files(aircraft_id, fg_root, extra_dir):
        model_path = _model_path_in(set_file)
        if not model_path:
            continue
        candidates = [model_path]
        parts = model_path.replace("\\", "/").split("/", 2)
        if len(parts) == 3 and parts[0] == "Aircraft":
            candidates.append(os.path.join(os.path.dirname(set_file), parts[2]))
        for candidate in candidates:
            result = resolve_model(candidate, fg_root)
            if result is not None:
                return result
    logger.warning("3D View: no model found for aircraft %r", aircraft_id)
    return None
