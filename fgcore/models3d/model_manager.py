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

_DEFAULTS_DIR = Path(__file__).resolve().parent / "defaults"
_CUSTOM_DIR = Path(__file__).resolve().parent / "custom"

# One bundled default for every kind for now (Cesium's own official
# Cesium_Air.glb sample model - see defaults/THIRD_PARTY_LICENSES.md for
# its license). Kind-appropriate shapes (ship/radar/buoy) are a
# straightforward follow-up: the exact same import_custom_model() this
# file provides is how they'd be swapped in later, with zero code changes.
_DEFAULT_MODEL_PATH = str(_DEFAULTS_DIR / "Cesium_Air.glb")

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


class ModelManager:
    def __init__(self, db_path):
        self._conn = database.connect(db_path)
        _CUSTOM_DIR.mkdir(parents=True, exist_ok=True)

    def resolve_model_path(self, kind: Scene3DActorKind) -> tuple[str, float]:
        for row in database.list_model_assignments(self._conn):
            if row["kind"] == kind.value:
                return row["model_path"], row["scale"]
        return _DEFAULT_MODEL_PATH, 1.0

    def list_assignments(self) -> list[ModelAssignment]:
        rows_by_kind = {row["kind"]: row for row in database.list_model_assignments(self._conn)}
        result = []
        for actor_kind in Scene3DActorKind:
            row = rows_by_kind.get(actor_kind.value)
            if row is None:
                result.append(ModelAssignment(kind=actor_kind, model_path=_DEFAULT_MODEL_PATH, scale=1.0, is_default=True))
            else:
                result.append(
                    ModelAssignment(
                        kind=actor_kind,
                        model_path=row["model_path"],
                        scale=row["scale"],
                        is_default=bool(row["is_default"]),
                    )
                )
        return result

    def import_custom_model(self, kind: Scene3DActorKind, source_path: Path, scale: float) -> ModelAssignment:
        source_path = Path(source_path)
        _validate_glb(source_path)
        digest = hashlib.sha256(source_path.read_bytes()).hexdigest()[:8]
        dest_path = _CUSTOM_DIR / f"{kind.value}_{digest}.glb"
        if not dest_path.exists():
            shutil.copyfile(source_path, dest_path)
        database.upsert_model_assignment(self._conn, kind.value, str(dest_path), scale, False)
        return ModelAssignment(kind=kind, model_path=str(dest_path), scale=scale, is_default=False)

    def set_scale(self, kind: Scene3DActorKind, scale: float) -> ModelAssignment:
        current_path, _ = self.resolve_model_path(kind)
        is_default = current_path == _DEFAULT_MODEL_PATH
        database.upsert_model_assignment(self._conn, kind.value, current_path, scale, is_default)
        return ModelAssignment(kind=kind, model_path=current_path, scale=scale, is_default=is_default)

    def reset_to_default(self, kind: Scene3DActorKind) -> ModelAssignment:
        for row in database.list_model_assignments(self._conn):
            if row["kind"] == kind.value and row["model_path"] != _DEFAULT_MODEL_PATH:
                old_path = Path(row["model_path"])
                if old_path.is_relative_to(_CUSTOM_DIR):
                    old_path.unlink(missing_ok=True)
        database.delete_model_assignment(self._conn, kind.value)
        return ModelAssignment(kind=kind, model_path=_DEFAULT_MODEL_PATH, scale=1.0, is_default=True)
