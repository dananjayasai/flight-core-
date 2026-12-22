"""terrain_user/terrain.json: the terrain imports list and the "Everywhere" edits (E2 spec 3.2).

TerrainStore reads and writes that one file. The Qt controller (fgcore/gui/terrain_edit_controller.py)
owns the lists in memory and calls save() after every change to them. Loading never raises: a missing
file is empty lists, an unreadable or invalid file is set aside as terrain.json.bad (so the user can
recover it) and gives a problem line to show, and a single bad entry is dropped with a logged reason
while the rest load. Saving writes terrain.json.tmp and swaps it in with os.replace, so a crash never
leaves a half-written file."""

import json
import logging
import math
import os
import re
from pathlib import Path

from fgcore.los.terrain_edits import validate_edit

logger = logging.getLogger(__name__)

STORE_VERSION = 1
# An import id is also a folder name under imports/, so only a plain name is accepted ("." ".." and
# anything with a separator are not).
ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _is_number(value) -> bool:
    """A real finite number (bools, NaN and infinity are not)."""
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def validate_import(entry, prefix: str) -> list[str]:
    """Every error in one import entry (empty = safe to use). An entry is {"id": str, "name": str,
    "enabled": bool, "files": [names under imports/<id>/], "sources": [original paths],
    "unit": "m" | "ft", "offset_m": number}. File names must be plain names (no folders), so an entry
    can never point outside imports/<id>/."""
    if not isinstance(entry, dict):
        return [f"{prefix} is not an object"]
    errors = []
    if not isinstance(entry.get("id"), str) or not ID_PATTERN.fullmatch(entry["id"]):
        errors.append(f"{prefix}: 'id' must be 1 to 64 letters, digits, '_' or '-'")
    if not isinstance(entry.get("name"), str) or len(entry["name"]) > 100:
        errors.append(f"{prefix}: 'name' must be a string of at most 100 characters")
    if not isinstance(entry.get("enabled"), bool):
        errors.append(f"{prefix}: 'enabled' must be true or false")
    files = entry.get("files")
    if (not isinstance(files, list) or not files
            or not all(isinstance(f, str) and f and Path(f).name == f and f not in (".", "..") for f in files)):
        errors.append(f"{prefix}: 'files' must be a non-empty list of file names")
    sources = entry.get("sources")
    if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
        errors.append(f"{prefix}: 'sources' must be a list of paths")
    if entry.get("unit") not in ("m", "ft"):
        errors.append(f"{prefix}: 'unit' must be 'm' or 'ft'")
    if not _is_number(entry.get("offset_m")):
        errors.append(f"{prefix}: 'offset_m' must be a number")
    return errors


class TerrainStore:
    """The terrain.json file of one terrain_user/ folder. delete_later holds import folders the
    controller could not delete yet (Windows refuses while a file is mapped); it is kept in the file."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.path = self.folder / "terrain.json"
        self.delete_later: list[str] = []

    def load(self) -> tuple[list[dict], list[dict], str | None]:
        """(imports, everywhere edits, problem). A missing file is empty lists and None. An unreadable or
        invalid file is renamed to terrain.json.bad and gives empty lists and a problem line for the
        user. A single bad edit or import entry is dropped with a logged reason and the rest load; the problem
        line then says how many were dropped (the next save rewrites terrain.json without them, so the user
        must be told)."""
        if not self.path.is_file():
            return [], [], None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") != STORE_VERSION:
                raise ValueError(f"unsupported version {data.get('version') if isinstance(data, dict) else data!r}")
            imports, edits = data.get("imports", []), data.get("edits", [])
            if not isinstance(imports, list) or not isinstance(edits, list):
                raise ValueError("'imports' and 'edits' must be lists")
        except (OSError, ValueError) as exc:
            bad = self.path.with_name("terrain.json.bad")
            try:
                os.replace(self.path, bad)
            except OSError:
                logger.warning("Could not set aside %s", self.path)
            logger.warning("terrain.json unusable (%s)", exc)
            return [], [], f"terrain.json could not be read ({exc}). It was set aside as terrain.json.bad."
        good_imports, good_edits, seen = [], [], set()
        for i, entry in enumerate(imports):
            errors = validate_import(entry, f"imports[{i}]")
            if errors or entry["id"] in seen:
                logger.warning("terrain.json: dropped import %d: %s", i, errors or ["duplicate id"])
                continue
            seen.add(entry["id"])
            good_imports.append(entry)
        seen = set()
        for i, entry in enumerate(edits):
            errors = validate_edit(entry, f"edits[{i}]")
            if errors or entry["id"] in seen:
                logger.warning("terrain.json: dropped edit %d: %s", i, errors or ["duplicate id"])
                continue
            seen.add(entry["id"])
            good_edits.append(entry)
        later = data.get("delete_later", [])
        self.delete_later = [s for s in later if isinstance(s, str)] if isinstance(later, list) else []
        dropped = len(imports) + len(edits) - len(good_imports) - len(good_edits)
        problem = (f"terrain.json held {dropped} invalid import or edit entr{'y' if dropped == 1 else 'ies'}, "
                   "left out (see the log for why)." if dropped else None)
        return good_imports, good_edits, problem

    def save(self, imports: list[dict], edits: list[dict]) -> None:
        """Writes {"version": 1, "imports": [...], "edits": [...], "delete_later": [...]} through
        terrain.json.tmp and os.replace. Raises OSError on failure."""
        self.folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"version": STORE_VERSION, "imports": list(imports), "edits": list(edits),
                           "delete_later": list(self.delete_later)}, indent=1)
        tmp = self.path.with_name("terrain.json.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, self.path)
