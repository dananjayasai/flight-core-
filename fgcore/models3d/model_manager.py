"""ModelManager - resolves which glTF model + scale each Scene3DActorKind
uses right now, and handles validating/importing/reverting a user's
custom model. Holds its own persistent sqlite3 connection, opened once
for the app's lifetime - the same pattern fgcore/mapping/marker_store.py's
MarkerStore already uses, for the same reason (avoid a fresh
open+schema+migrate cycle on every call).
"""

import hashlib
import json
import shutil
import struct
from pathlib import Path

from fgcore.flightlog import database
from fgcore.models3d.model_assignment import ModelAssignment, Scene3DActorKind

# fgcore/models3d/model_manager.py -> repo root. model_assignments.model_path
# is stored relative to this (the spec's "relative to the repo root").
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULTS_DIR = Path(__file__).resolve().parent / "defaults"
_CUSTOM_DIR = Path(__file__).resolve().parent / "custom"

# Session 78: kind-appropriate default shapes, replacing the single
# Cesium_Air.glb every kind used to share (see defaults/
# THIRD_PARTY_LICENSES.md for each file's source/license) - the exact
# same import_custom_model() this file already provided is still how a
# user swaps any of these for their own model, with zero code changes.
#
# EMITTER_STATIC/EMITTER_AIRBORNE use actual military-styled models
# (a tank, a fighter jet) - the first two kinds a free/redistributable
# source (OpenGameArt) actually had in an already-exported format
# (COLLADA/.dae, OBJ) rather than Blender-source-only (.blend), which
# would have needed a local Blender install to convert and wasn't
# available in this environment. EMITTER_MARINE/EMITTER_SHIP still use
# their civilian-shaped session-78 defaults (buoy, sailing ship) -
# genuine military ship/submarine models were found (also CC0) but only
# as .blend, so they're not usable here yet; swap them via "Models..."
# the same way as any other kind if/when a converted one becomes
# available.
_DEFAULT_MODEL_PATHS: dict[Scene3DActorKind, str] = {
    Scene3DActorKind.SUT: str(_DEFAULTS_DIR / "Cesium_Air.glb"),
    Scene3DActorKind.EMITTER_STATIC: str(_DEFAULTS_DIR / "military_tank.glb"),
    Scene3DActorKind.EMITTER_AIRBORNE: str(_DEFAULTS_DIR / "military_fighterjet.glb"),
    Scene3DActorKind.EMITTER_MARINE: str(_DEFAULTS_DIR / "ocean_buoy.glb"),
    Scene3DActorKind.EMITTER_SHIP: str(_DEFAULTS_DIR / "dutch_ship_medium.glb"),
}

_GLTF_MAGIC = b"glTF"
_JSON_CHUNK_TYPE = 0x4E4F534A  # "JSON" as a little-endian uint32


class InvalidModelError(Exception):
    """Raised when a file offered for import isn't a usable glTF binary."""


def _validate_glb(path: Path) -> None:
    """Checks path is a well-formed .glb container with at least one
    mesh. Raises InvalidModelError with a human-readable reason on
    failure. Hand-rolled (no external glTF library dependency) - the
    binary container header is a tiny, stable part of the glTF 2.0 spec:
    a 12-byte header (magic, version, total length), then one or more
    chunks, each (length, type, data), with the JSON chunk always first.
    """
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise InvalidModelError(f"could not read file: {exc}") from exc

    if len(data) < 20:
        raise InvalidModelError("file is too small to be a valid .glb")
    magic, version, total_length = struct.unpack_from("<4sII", data, 0)
    if magic != _GLTF_MAGIC:
        raise InvalidModelError("not a .glb file (missing 'glTF' magic bytes)")
    if version != 2:
        raise InvalidModelError(f"unsupported glTF binary version: {version} (only version 2 is supported)")
    if total_length > len(data):
        raise InvalidModelError("file is truncated (declared length exceeds actual file size)")

    chunk_length, chunk_type = struct.unpack_from("<II", data, 12)
    if chunk_type != _JSON_CHUNK_TYPE:
        raise InvalidModelError("malformed .glb: first chunk is not the required JSON chunk")
    json_bytes = data[20 : 20 + chunk_length]
    try:
        gltf = json.loads(json_bytes)
    except json.JSONDecodeError as exc:
        raise InvalidModelError(f"malformed .glb: JSON chunk is not valid JSON: {exc}") from exc

    meshes = gltf.get("meshes") if isinstance(gltf, dict) else None
    if not isinstance(meshes, list) or not meshes:
        raise InvalidModelError("glTF file has no meshes - nothing to render")


def _to_stored_path(absolute_path: Path) -> str:
    """Absolute on-disk path -> the repo-relative POSIX string actually
    persisted in model_assignments.model_path (per the spec). Never
    stores this machine's absolute directory layout, so moving/renaming
    the project folder doesn't break every persisted row."""
    return Path(absolute_path).resolve().relative_to(_REPO_ROOT).as_posix()


def _resolve_row_path(row) -> str:
    """A model_assignments row -> the absolute path to hand Cesium. A
    default row always resolves to that row's own kind's entry in
    _DEFAULT_MODEL_PATHS directly - its stored model_path is
    informational only and never trusted, so the default-vs-custom
    distinction rests solely on the is_default flag, not on string
    equality against an absolute path. A custom row's stored path is
    repo-relative; an absolute one (written by an early Stage 1c dev
    build, before paths were made relative) is still honoured as-is
    rather than silently dropped."""
    if row["is_default"]:
        return _DEFAULT_MODEL_PATHS[Scene3DActorKind(row["kind"])]
    stored = Path(row["model_path"])
    return str(stored if stored.is_absolute() else _REPO_ROOT / stored)


class ModelManager:
    def __init__(self, db_path):
        self._conn = database.connect(db_path)
        _CUSTOM_DIR.mkdir(parents=True, exist_ok=True)

    def _row_for(self, kind: Scene3DActorKind):
        for row in database.list_model_assignments(self._conn):
            if row["kind"] == kind.value:
                return row
        return None

    def resolve_model_path(self, kind: Scene3DActorKind) -> tuple[str, float]:
        """(absolute model path, scale) for kind - the absolute path is
        resolved here, at the point of use, never stored."""
        row = self._row_for(kind)
        if row is None:
            return _DEFAULT_MODEL_PATHS[kind], 1.0
        return _resolve_row_path(row), row["scale"]

    def list_assignments(self) -> list[ModelAssignment]:
        rows_by_kind = {row["kind"]: row for row in database.list_model_assignments(self._conn)}
        result = []
        for actor_kind in Scene3DActorKind:
            row = rows_by_kind.get(actor_kind.value)
            if row is None:
                result.append(ModelAssignment(kind=actor_kind, model_path=_DEFAULT_MODEL_PATHS[actor_kind], scale=1.0, is_default=True))
            else:
                result.append(
                    ModelAssignment(
                        kind=actor_kind,
                        model_path=_resolve_row_path(row),
                        scale=row["scale"],
                        is_default=bool(row["is_default"]),
                    )
                )
        return result

    def _delete_custom_file(self, row, keep: Path | None = None) -> None:
        """Deletes the custom .glb a non-default row points at, if it
        lives under _CUSTOM_DIR and isn't `keep` (the file about to
        replace it, when the same bytes are re-imported)."""
        if row is None or row["is_default"]:
            return
        old_path = Path(_resolve_row_path(row)).resolve()
        if keep is not None and old_path == Path(keep).resolve():
            return
        if old_path.is_relative_to(_CUSTOM_DIR):
            old_path.unlink(missing_ok=True)

    def import_custom_model(self, kind: Scene3DActorKind, source_path: Path, scale: float) -> ModelAssignment:
        source_path = Path(source_path)
        _validate_glb(source_path)
        digest = hashlib.sha256(source_path.read_bytes()).hexdigest()[:8]
        dest_path = _CUSTOM_DIR / f"{kind.value}_{digest}.glb"
        if not dest_path.exists():
            shutil.copyfile(source_path, dest_path)
        # Replacing an earlier custom model for this kind - remove its
        # now-unreferenced file rather than orphaning it on disk.
        self._delete_custom_file(self._row_for(kind), keep=dest_path)
        database.upsert_model_assignment(self._conn, kind.value, _to_stored_path(dest_path), scale, False)
        return ModelAssignment(kind=kind, model_path=str(dest_path), scale=scale, is_default=False)

    def set_scale(self, kind: Scene3DActorKind, scale: float) -> ModelAssignment:
        row = self._row_for(kind)
        if row is None or row["is_default"]:
            default_path = _DEFAULT_MODEL_PATHS[kind]
            database.upsert_model_assignment(self._conn, kind.value, _to_stored_path(Path(default_path)), scale, True)
            return ModelAssignment(kind=kind, model_path=default_path, scale=scale, is_default=True)
        # Custom row: keep its stored (repo-relative) path exactly as-is.
        database.upsert_model_assignment(self._conn, kind.value, row["model_path"], scale, False)
        return ModelAssignment(kind=kind, model_path=_resolve_row_path(row), scale=scale, is_default=False)

    def reset_to_default(self, kind: Scene3DActorKind) -> ModelAssignment:
        self._delete_custom_file(self._row_for(kind))
        database.delete_model_assignment(self._conn, kind.value)
        return ModelAssignment(kind=kind, model_path=_DEFAULT_MODEL_PATHS[kind], scale=1.0, is_default=True)
