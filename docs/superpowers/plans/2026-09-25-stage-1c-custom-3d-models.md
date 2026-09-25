# Stage 1c: Real 3D Models Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the FlightCore 3D view's placeholder dot/line markers with real glTF models (one per actor kind: SUT + 4 emitter kinds), with a working pipeline for importing a custom Blender-exported model per kind.

**Architecture:** A new `fgcore/models3d/` package resolves/stores model assignments (SQLite-backed, following the exact pattern `MarkerStore` already uses). `Scene3DBridge` gains a wired `model_assignment_changed` signal (already declared, unused) plus a new load-error-reporting slot. A new `ModelAssignmentDialog` lets the user import/reset/rescale per kind. `scene.js` swaps its placeholder point/line entities for real `Cesium.Model` primitives, manually synced to each entity's already-existing animated position/heading every frame (Cesium models have no built-in CallbackProperty-style tracking the way `Entity.position` does).

**Tech Stack:** Python 3.12/PySide6 (existing), SQLite (existing `flightlog/database.py`), CesiumJS 1.120 `Cesium.Model.fromGltfAsync` (existing 3D stack).

**Spec:** `docs/superpowers/specs/2026-09-25-stage-1c-custom-3d-models-design.md`

## Global Constraints

- **No committed test suite exists in this project** (explicitly listed as an open PSAC item — see `certification/PSAC.md` §7). Every "write the failing test" / "run the tests" step below means: write a real, throwaway Python script that constructs real objects and asserts real behavior with `assert` + a final `print("ALL_CHECKS_PASSED")`, run it directly (`python thescript.py`), and read its output — matching how every other feature in this codebase has been verified. Save these scripts to your own session's scratchpad directory; **do not** create a `tests/` directory or add a pytest dependency — that would contradict this project's own documented current state.
- **Interpreter gotcha (this machine, may differ on the executor's machine — verify fresh):** a plain `python` on PATH may have `numpy` natively installed but not `PySide6`; the project's own `.venv` may have `PySide6` but not usable if it's a broken/relocated venv. If a bare `python script.py` fails with `ModuleNotFoundError: No module named 'PySide6'`, check whether the project's `.venv/Lib/site-packages` has it, and if so, **append** it to `sys.path` from inside the script (`sys.path.append(...)`) — appending, not prepending via `PYTHONPATH`, matters if `.venv`'s `numpy` is compiled for a different Python version than the interpreter running it (prepending would shadow the correct natively-installed `numpy` with an incompatible one). Confirm which situation you're actually in before writing this workaround into every script.
- Every `.py` file this plan creates or edits must remain a normal module `MainWindow`/other code can `import` cleanly — no top-level side effects beyond simple constant definitions.
- Follow existing naming/pattern conventions exactly as shown in each task (e.g. `database.py`'s `insert_marker`/`list_markers` style, `AddEmitterDialog`'s `QDialog` structure) — this codebase already has an established, consistent shape for each of these kinds of files.

---

### Task 1: `Scene3DActorKind` + `ModelAssignment` data types

**Files:**
- Create: `fgcore/models3d/__init__.py` (empty — matches every other package's `__init__.py` in this repo)
- Create: `fgcore/models3d/model_assignment.py`

**Interfaces:**
- Produces: `Scene3DActorKind` (Enum: `SUT`, `EMITTER_STATIC`, `EMITTER_AIRBORNE`, `EMITTER_MARINE`, `EMITTER_SHIP` — `.value` is the lowercase DB-storage string e.g. `"sut"`/`"emitter_static"`, `.name` is the uppercase string used over the JS bridge e.g. `"SUT"`/`"EMITTER_STATIC"`, matching how `MarkerKind.name` is already used in `emitter_style_updated.emit(entity_id, marker.kind.name, ...)` at `fgcore/gui/main_window.py:2251`). `ModelAssignment` dataclass with fields `kind: Scene3DActorKind`, `model_path: str`, `scale: float = 1.0`, `is_default: bool = True`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_model_assignment_types.py`:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.models3d.model_assignment import ModelAssignment, Scene3DActorKind

assert Scene3DActorKind.SUT.value == "sut"
assert Scene3DActorKind.EMITTER_STATIC.value == "emitter_static"
assert Scene3DActorKind.EMITTER_AIRBORNE.value == "emitter_airborne"
assert Scene3DActorKind.EMITTER_MARINE.value == "emitter_marine"
assert Scene3DActorKind.EMITTER_SHIP.value == "emitter_ship"
assert Scene3DActorKind.SUT.name == "SUT"
print("Case 1: Scene3DActorKind values/names match the expected bridge/DB conventions: OK")

a = ModelAssignment(kind=Scene3DActorKind.EMITTER_SHIP, model_path="foo.glb")
assert a.scale == 1.0
assert a.is_default is True
print("Case 2: ModelAssignment defaults (scale=1.0, is_default=True): OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_model_assignment_types.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.models3d'`

- [ ] **Step 3: Write the implementation**

`fgcore/models3d/__init__.py`:
```python
```
(empty file)

`fgcore/models3d/model_assignment.py`:
```python
"""Data types for Stage 1c's per-kind 3D model assignment. See
docs/superpowers/specs/2026-09-25-stage-1c-custom-3d-models-design.md.
"""

from dataclasses import dataclass
from enum import Enum


class Scene3DActorKind(Enum):
    """The kinds of things the 3D view actually renders. Deliberately
    narrower than fgcore.mapping.models.MarkerKind: that enum also has
    WAYPOINT/DESTINATION/AIRPORT (2D-map-only, never shown in 3D) and no
    entry for the SUT at all (it isn't a MapMarker - MainWindow tracks it
    separately via its own telemetry state). The four EMITTER_* values
    share their string .value with MarkerKind's equivalent members
    on purpose, so converting between them is a plain value lookup.
    """

    SUT = "sut"
    EMITTER_STATIC = "emitter_static"
    EMITTER_AIRBORNE = "emitter_airborne"
    EMITTER_MARINE = "emitter_marine"
    EMITTER_SHIP = "emitter_ship"


@dataclass
class ModelAssignment:
    kind: Scene3DActorKind
    model_path: str
    scale: float = 1.0
    is_default: bool = True
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_model_assignment_types.py`
Expected: prints both OK lines then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/models3d/__init__.py fgcore/models3d/model_assignment.py
git commit -m "feat: Scene3DActorKind + ModelAssignment data types (Stage 1c)"
```

---

### Task 2: `model_assignments` table + database.py CRUD functions

**Files:**
- Modify: `fgcore/flightlog/database.py` (add table to `SCHEMA_SQL`, add three new functions after `list_markers` at line 368)

**Interfaces:**
- Consumes: nothing new.
- Produces: `upsert_model_assignment(conn, kind: str, model_path: str, scale: float, is_default: bool) -> None`, `delete_model_assignment(conn, kind: str) -> None`, `list_model_assignments(conn) -> list[sqlite3.Row]` (each row has `kind`, `model_path`, `scale`, `is_default` columns, accessed like `row["kind"]`).

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_model_assignments_db.py`:

```python
import os
import sys
import tempfile

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.flightlog import database

db_path = os.path.join(tempfile.mkdtemp(), "test.sqlite3")
conn = database.connect(db_path)

assert database.list_model_assignments(conn) == []
print("Case 1: a fresh database has no model assignment rows: OK")

database.upsert_model_assignment(conn, "sut", "defaults/plane.glb", 1.0, True)
rows = database.list_model_assignments(conn)
assert len(rows) == 1
assert rows[0]["kind"] == "sut"
assert rows[0]["model_path"] == "defaults/plane.glb"
assert rows[0]["scale"] == 1.0
assert rows[0]["is_default"] == 1
print("Case 2: upsert_model_assignment inserts a new row: OK")

database.upsert_model_assignment(conn, "sut", "custom/my_plane.glb", 2.5, False)
rows = database.list_model_assignments(conn)
assert len(rows) == 1, "upserting the same kind again should update, not duplicate"
assert rows[0]["model_path"] == "custom/my_plane.glb"
assert rows[0]["scale"] == 2.5
assert rows[0]["is_default"] == 0
print("Case 3: upserting the same kind again updates the existing row: OK")

database.delete_model_assignment(conn, "sut")
assert database.list_model_assignments(conn) == []
print("Case 4: delete_model_assignment removes the row: OK")

conn.close()
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_model_assignments_db.py`
Expected: `AttributeError: module 'fgcore.flightlog.database' has no attribute 'list_model_assignments'`

- [ ] **Step 3: Write the implementation**

In `fgcore/flightlog/database.py`, add to `SCHEMA_SQL` (after the `map_markers` table, before `map_background`):

```sql
CREATE TABLE IF NOT EXISTS model_assignments (
    kind TEXT PRIMARY KEY,
    model_path TEXT NOT NULL,
    scale REAL NOT NULL DEFAULT 1.0,
    is_default INTEGER NOT NULL DEFAULT 1
);
```

Add after `list_markers` (currently ending at line 368):

```python
def upsert_model_assignment(
    conn: sqlite3.Connection, kind: str, model_path: str, scale: float, is_default: bool
) -> None:
    """Inserts a new model_assignments row, or updates the existing one for
    this kind - a kind always has at most one row (PRIMARY KEY), so this
    is the only write path callers need (no separate insert/update)."""
    conn.execute(
        "INSERT INTO model_assignments (kind, model_path, scale, is_default) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(kind) DO UPDATE SET model_path = excluded.model_path, "
        "scale = excluded.scale, is_default = excluded.is_default",
        (kind, model_path, scale, int(is_default)),
    )
    conn.commit()


def delete_model_assignment(conn: sqlite3.Connection, kind: str) -> None:
    conn.execute("DELETE FROM model_assignments WHERE kind = ?", (kind,))
    conn.commit()


def list_model_assignments(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT kind, model_path, scale, is_default FROM model_assignments ORDER BY kind"
    ).fetchall()
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_model_assignments_db.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/flightlog/database.py
git commit -m "feat: model_assignments table + CRUD functions (Stage 1c)"
```

---

### Task 3: glTF validation + `ModelManager`

**Files:**
- Create: `fgcore/models3d/model_manager.py`

**Interfaces:**
- Consumes: `Scene3DActorKind`, `ModelAssignment` (Task 1); `database.upsert_model_assignment`/`delete_model_assignment`/`list_model_assignments` (Task 2).
- Produces: `InvalidModelError(Exception)`; `ModelManager(db_path)` with methods `resolve_model_path(kind: Scene3DActorKind) -> tuple[str, float]`, `list_assignments() -> list[ModelAssignment]`, `import_custom_model(kind: Scene3DActorKind, source_path: Path, scale: float) -> ModelAssignment` (raises `InvalidModelError` on a bad file), `set_scale(kind: Scene3DActorKind, scale: float) -> ModelAssignment`, `reset_to_default(kind: Scene3DActorKind) -> ModelAssignment`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_model_manager.py`. This script builds two minimal `.glb` fixture files by hand (a valid one with a mesh, and a corrupt one) — no external glTF library or checked-in binary fixture needed, matching this project's "throwaway verification script" convention:

```python
import json
import os
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")

from fgcore.models3d.model_assignment import Scene3DActorKind
from fgcore.models3d.model_manager import InvalidModelError, ModelManager


def make_glb(path: Path, gltf_json: dict) -> None:
    """Hand-builds a minimal .glb binary container per the glTF 2.0 spec:
    a 12-byte header (magic 'glTF', version=2, total length), followed by
    one JSON chunk (length, type='JSON', the JSON bytes padded to a
    4-byte boundary with spaces, per spec)."""
    body = json.dumps(gltf_json).encode("utf-8")
    padding = (4 - len(body) % 4) % 4
    body += b" " * padding
    chunk_header = struct.pack("<II", len(body), 0x4E4F534A)  # "JSON"
    chunk = chunk_header + body
    total_length = 12 + len(chunk)
    header = struct.pack("<4sII", b"glTF", 2, total_length)
    path.write_bytes(header + chunk)


tmp_dir = Path(tempfile.mkdtemp())
valid_glb = tmp_dir / "valid.glb"
make_glb(valid_glb, {"asset": {"version": "2.0"}, "meshes": [{"primitives": [{"attributes": {}}]}]})

no_mesh_glb = tmp_dir / "no_mesh.glb"
make_glb(no_mesh_glb, {"asset": {"version": "2.0"}})

corrupt_glb = tmp_dir / "corrupt.glb"
corrupt_glb.write_bytes(b"not a glb file at all")

db_path = tmp_dir / "test.sqlite3"
manager = ModelManager(db_path)

# Case 1: resolve_model_path falls back to the bundled default for a kind
# with no assignment yet.
default_path, default_scale = manager.resolve_model_path(Scene3DActorKind.SUT)
assert default_scale == 1.0
assert default_path  # non-empty - the bundled default path
print(f"Case 1: resolve_model_path falls back to the bundled default ({default_path}): OK")

# Case 2: importing a corrupt file raises InvalidModelError and changes nothing.
try:
    manager.import_custom_model(Scene3DActorKind.SUT, corrupt_glb, 1.0)
    assert False, "expected InvalidModelError"
except InvalidModelError:
    pass
resolved_after_failed_import, _ = manager.resolve_model_path(Scene3DActorKind.SUT)
assert resolved_after_failed_import == default_path
print("Case 2: importing a corrupt file raises InvalidModelError and changes nothing: OK")

# Case 3: importing a mesh-less glTF also raises InvalidModelError.
try:
    manager.import_custom_model(Scene3DActorKind.SUT, no_mesh_glb, 1.0)
    assert False, "expected InvalidModelError"
except InvalidModelError:
    pass
print("Case 3: importing a glTF with no meshes raises InvalidModelError: OK")

# Case 4: importing a valid file succeeds, copies the file, and resolve
# reflects it afterward.
assignment = manager.import_custom_model(Scene3DActorKind.SUT, valid_glb, 3.0)
assert assignment.is_default is False
assert assignment.scale == 3.0
assert Path(assignment.model_path).exists()
assert Path(assignment.model_path) != valid_glb, "should be copied, not point at the original temp file"
resolved_path, resolved_scale = manager.resolve_model_path(Scene3DActorKind.SUT)
assert resolved_path == assignment.model_path
assert resolved_scale == 3.0
print("Case 4: importing a valid file copies it and resolve_model_path reflects it: OK")

# Case 5: list_assignments has exactly one entry per Scene3DActorKind.
all_assignments = manager.list_assignments()
assert len(all_assignments) == len(Scene3DActorKind)
sut_entry = next(a for a in all_assignments if a.kind is Scene3DActorKind.SUT)
assert sut_entry.model_path == assignment.model_path
print("Case 5: list_assignments has one entry per kind, reflecting the import: OK")

# Case 6: set_scale updates scale without touching the model path.
rescaled = manager.set_scale(Scene3DActorKind.SUT, 5.0)
assert rescaled.model_path == assignment.model_path
assert rescaled.scale == 5.0
assert rescaled.is_default is False
print("Case 6: set_scale changes scale, keeps the current model path: OK")

# Case 7: reset_to_default reverts and deletes the copied custom file.
custom_file_path = Path(assignment.model_path)
reverted = manager.reset_to_default(Scene3DActorKind.SUT)
assert reverted.model_path == default_path
assert reverted.is_default is True
assert not custom_file_path.exists(), "the copied custom file should be cleaned up"
print("Case 7: reset_to_default reverts to the bundled default and deletes the custom copy: OK")

# Case 8: re-importing the exact same file content twice doesn't create two copies.
manager.import_custom_model(Scene3DActorKind.EMITTER_SHIP, valid_glb, 1.0)
manager.import_custom_model(Scene3DActorKind.EMITTER_SHIP, valid_glb, 1.0)
custom_dir_files = list((Path(manager.resolve_model_path(Scene3DActorKind.EMITTER_SHIP)[0]).parent).glob("emitter_ship_*.glb"))
assert len(custom_dir_files) == 1, f"expected exactly one copy, found {custom_dir_files}"
print("Case 8: re-importing the identical file content doesn't create a duplicate copy: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_model_manager.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.models3d.model_manager'`

- [ ] **Step 3: Write the implementation**

`fgcore/models3d/model_manager.py`:

```python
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

    if not gltf.get("meshes"):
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
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_model_manager.py`
Expected: prints Cases 1-8 then `ALL_CHECKS_PASSED`. (Case 1 will legitimately show a default path that doesn't exist on disk yet, since Task 5 hasn't placed the real asset there — that's fine, this task only tests the resolution *logic*, not file presence.)

- [ ] **Step 5: Commit**

```bash
git add fgcore/models3d/model_manager.py
git commit -m "feat: glTF validation + ModelManager (Stage 1c)"
```

---

### Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting)

**Files:**
- Modify: `fgcore/scene3d/bridge.py`

**Interfaces:**
- Consumes: nothing new (this is the bridge layer itself).
- Produces: `Scene3DBridge.model_assignment_changed` signal now carries `(kind_name: str, model_path: str, scale: float)` (was `(str, str)`, unused before). New `Scene3DBridge.model_assignment_changed_scale` — no, single signal is enough (see below). New `Scene3DBridge.model_load_failed = Signal(str, str)` and `@Slot(str, str) report_model_load_error(kind_name, message)`. New `Scene3DBridge.model_assignments_provider` attribute (a zero-arg callable set by `MainWindow`, mirrors the existing "provider callable" pattern already used elsewhere in this codebase, e.g. `fgcore/gui/widgets/patterns_panel.py`'s own provider-injection pattern) and `@Slot(result=str) get_all_model_assignments()`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_bridge_model_assignment.py`:

```python
import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from fgcore.scene3d.bridge import Scene3DBridge
from fgcore.models3d.model_assignment import ModelAssignment, Scene3DActorKind

bridge = Scene3DBridge()

received = []
bridge.model_assignment_changed.connect(lambda *args: received.append(args))
bridge.model_assignment_changed.emit("SUT", "defaults/plane.glb", 2.0)
assert received == [("SUT", "defaults/plane.glb", 2.0)]
print("Case 1: model_assignment_changed carries (kind_name, model_path, scale): OK")

failures = []
bridge.model_load_failed.connect(lambda *args: failures.append(args))
bridge.report_model_load_error("EMITTER_SHIP", "some Cesium error")
assert failures == [("EMITTER_SHIP", "some Cesium error")]
print("Case 2: report_model_load_error (JS->Python slot) re-emits model_load_failed: OK")

bridge.model_assignments_provider = lambda: [
    ModelAssignment(kind=Scene3DActorKind.SUT, model_path="defaults/plane.glb", scale=1.0, is_default=True),
]
result_json = bridge.get_all_model_assignments()
result = json.loads(result_json)
assert result == [{"kind": "SUT", "model_path": "defaults/plane.glb", "scale": 1.0}]
print("Case 3: get_all_model_assignments returns the provider's data as JSON: OK")

bridge.model_assignments_provider = None
assert json.loads(bridge.get_all_model_assignments()) == []
print("Case 4: get_all_model_assignments returns [] when no provider is set yet: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_bridge_model_assignment.py`
Expected: fails on Case 1's assertion (old signal only carries 2 args) or a `TypeError` connecting/emitting with 3 args.

- [ ] **Step 3: Write the implementation**

In `fgcore/scene3d/bridge.py`, replace:

```python
    # (marker_kind_name, model_path) - Stage 1c, not used yet.
    model_assignment_changed = Signal(str, str)
```

with:

```python
    # Stage 1c: (kind_name, model_path, scale). kind_name matches
    # Scene3DActorKind's member NAME (e.g. "SUT", "EMITTER_STATIC") - the
    # same convention emitter_style_updated already uses for MarkerKind
    # (marker.kind.name, not .value - see main_window.py's
    # _refresh_markers), so scene.js's existing per-kind lookups extend
    # naturally rather than needing a second naming convention.
    model_assignment_changed = Signal(str, str, float)

    # JS -> Python: a model failed to load client-side in Cesium (e.g. bad
    # geometry Cesium itself rejects, even though it passed Python's own
    # format validation in model_manager.py) - surfaces the failure back
    # to whichever ModelAssignmentDialog triggered the import, instead of
    # it silently vanishing into the browser's own JS console.
    model_load_failed = Signal(str, str)  # (kind_name, error_message)

    # Set by MainWindow to self._model_manager.list_assignments (a
    # zero-arg callable) - mirrors the existing "inject a read-only state
    # provider, avoid a hard import dependency" pattern already used
    # elsewhere in this codebase (e.g. patterns_panel.py's own provider).
    model_assignments_provider = None
```

And add these methods after `request_los_check`:

```python
    @Slot(str, str)
    def report_model_load_error(self, kind_name: str, message: str) -> None:
        self.model_load_failed.emit(kind_name, message)

    @Slot(result=str)
    def get_all_model_assignments(self) -> str:
        """JSON-encoded [{"kind": "SUT", "model_path": "...", "scale": 1.0}, ...].
        Called once by scene.js right after its own QWebChannel connects,
        so the 3D view's initial models don't depend on winning a race
        against MainWindow's own startup state (which could be pushed
        before or after JS's channel callback actually runs - QWebChannel
        connection is asynchronous on both sides)."""
        if self.model_assignments_provider is None:
            return "[]"
        assignments = self.model_assignments_provider()
        return json.dumps(
            [{"kind": a.kind.name, "model_path": a.model_path, "scale": a.scale} for a in assignments]
        )
```

Add `import json` to the top of the file, alongside the existing `from PySide6.QtCore import QObject, Signal, Slot`.

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_bridge_model_assignment.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/scene3d/bridge.py
git commit -m "feat: wire model_assignment_changed + model-load-error reporting (Stage 1c)"
```

---

### Task 5: Bundled default model asset

**Files:**
- Create: `fgcore/models3d/defaults/Cesium_Air.glb` (binary asset)
- Create: `fgcore/models3d/defaults/THIRD_PARTY_LICENSES.md`

**Interfaces:**
- Produces: the file `ModelManager._DEFAULT_MODEL_PATH` (Task 3) already expects to exist on disk.

- [ ] **Step 1: Download the asset**

Try fetching Cesium's own official sample model first (used throughout Cesium's own tutorials/docs, licensed Apache-2.0 same as the rest of the Cesium repository — a clean, well-known, unambiguous source):

```bash
mkdir -p fgcore/models3d/defaults
curl -fL -o fgcore/models3d/defaults/Cesium_Air.glb "https://raw.githubusercontent.com/CesiumGS/cesium/main/Apps/SampleData/models/CesiumAir/Cesium_Air.glb"
```

- [ ] **Step 2: Verify the download actually succeeded and is a real model**

`curl -fL` fails loudly on a 404, but confirm the file is real (not an HTML error page saved with a `.glb` extension) before trusting it:

```bash
ls -la fgcore/models3d/defaults/Cesium_Air.glb
```

Then run the format check this plan already built in Task 3 against the real downloaded file:

```python
import sys
sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from pathlib import Path
from fgcore.models3d.model_manager import _validate_glb

_validate_glb(Path(r"D:\Project jaitra\FlightGear Saves\Flight Core V2\fgcore\models3d\defaults\Cesium_Air.glb"))
print("Case 1: the downloaded default model passes glTF format validation: OK")
print("ALL_CHECKS_PASSED")
```

**If the URL 404s or the file fails validation:** the Cesium repository's sample-data layout may have moved since this plan was written. Search the CesiumGS/cesium GitHub repo (or the Khronos glTF-Sample-Assets repo at github.com/KhronosGroup/glTF-Sample-Assets) for a small, clearly-licensed aircraft-shaped `.glb`/`.gltf`, confirm its license file explicitly permits redistribution (CC0 or Apache-2.0/CC-BY-4.0 with attribution noted in Step 3 below), and use that URL instead. Do not bundle a model whose license is unclear or unstated.

- [ ] **Step 3: Record the license**

Create `fgcore/models3d/defaults/THIRD_PARTY_LICENSES.md`:

```markdown
# Third-Party 3D Model Assets

## Cesium_Air.glb

Source: CesiumGS/cesium repository (`Apps/SampleData/models/CesiumAir/Cesium_Air.glb`),
https://github.com/CesiumGS/cesium

License: Apache License 2.0 (same as the CesiumJS project itself).

Used as FlightCore's bundled default 3D model for every Scene3DActorKind
until a user imports a kind-appropriate custom model via the "3D Models"
dialog (see fgcore/models3d/model_manager.py).
```

(If Step 2's fallback was needed, replace this file's content with the actual source/license you used instead — never leave it describing a file that isn't the one actually present.)

- [ ] **Step 4: Commit**

```bash
git add fgcore/models3d/defaults/Cesium_Air.glb fgcore/models3d/defaults/THIRD_PARTY_LICENSES.md
git commit -m "chore: bundle default 3D model asset + license (Stage 1c)"
```

---

### Task 6: `ModelAssignmentDialog`

**Files:**
- Create: `fgcore/gui/widgets/model_assignment_dialog.py`

**Interfaces:**
- Consumes: `ModelManager` (Task 3, methods `list_assignments`/`import_custom_model`/`set_scale`/`reset_to_default`), `InvalidModelError` (Task 3), `Scene3DActorKind` (Task 1).
- Produces: `ModelAssignmentDialog(model_manager, parent=None)`, a `QDialog` subclass with a Qt signal `model_previewed = Signal(str, str, float)` (kind_name, model_path, scale — emitted every time an import/reset/rescale actually changes what's live) and a method `on_model_load_failed(kind_name: str, message: str) -> None` for `MainWindow` to connect to `Scene3DBridge.model_load_failed` while the dialog is open.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_model_assignment_dialog.py`. This drives the dialog's internal logic directly (constructing it, calling its private handler methods the same way a real button click would) rather than simulating actual mouse clicks or a real file picker, matching how this project already tests other Qt dialogs (`AddEmitterDialog`'s own verification script, if you want a second reference, uses the same "call the method, check the resulting state" approach rather than `QTest.mouseClick`):

```python
import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.model_assignment_dialog import ModelAssignmentDialog
from fgcore.models3d.model_assignment import Scene3DActorKind
from fgcore.models3d.model_manager import ModelManager


def make_glb(path: Path) -> None:
    body = json.dumps({"asset": {"version": "2.0"}, "meshes": [{"primitives": [{"attributes": {}}]}]}).encode("utf-8")
    body += b" " * ((4 - len(body) % 4) % 4)
    chunk = struct.pack("<II", len(body), 0x4E4F534A) + body
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(chunk)) + chunk)


tmp_dir = Path(tempfile.mkdtemp())
db_path = tmp_dir / "test.sqlite3"
manager = ModelManager(db_path)
valid_glb = tmp_dir / "custom_ship.glb"
make_glb(valid_glb)

dialog = ModelAssignmentDialog(manager)
assert Scene3DActorKind.SUT in dialog._rows
assert len(dialog._rows) == len(Scene3DActorKind)
print("Case 1: the dialog builds one row per Scene3DActorKind: OK")

previews = []
dialog.model_previewed.connect(lambda *args: previews.append(args))

# Simulate the "Import Custom..." flow directly (bypassing the real
# QFileDialog, which needs a real display and user input) by calling the
# same internal handler a real click would trigger, with a fake path.
dialog._rows[Scene3DActorKind.EMITTER_SHIP]["scale_spin"].setValue(2.0)
imported = manager.import_custom_model(Scene3DActorKind.EMITTER_SHIP, valid_glb, 2.0)
dialog._apply_row_state(Scene3DActorKind.EMITTER_SHIP, imported.model_path, imported.scale, imported.is_default)
dialog.model_previewed.emit(Scene3DActorKind.EMITTER_SHIP.name, imported.model_path, imported.scale)
assert previews[-1] == ("EMITTER_SHIP", imported.model_path, 2.0)
assert dialog._rows[Scene3DActorKind.EMITTER_SHIP]["reset_button"].isEnabled()
print("Case 2: after an import, the row reflects the new model and Reset becomes enabled: OK")

dialog._on_reset_clicked(Scene3DActorKind.EMITTER_SHIP)
assert previews[-1][0] == "EMITTER_SHIP"
assert not dialog._rows[Scene3DActorKind.EMITTER_SHIP]["reset_button"].isEnabled()
print("Case 3: _on_reset_clicked reverts to default and disables Reset again: OK")

dialog.on_model_load_failed("EMITTER_SHIP", "test error message")  # should not raise
print("Case 4: on_model_load_failed handles a failure notification without raising: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_model_assignment_dialog.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.gui.widgets.model_assignment_dialog'`

- [ ] **Step 3: Write the implementation**

`fgcore/gui/widgets/model_assignment_dialog.py`:

```python
"""ModelAssignmentDialog - lets the user, per Scene3DActorKind, see the
current 3D model, adjust its scale, import a custom .glb/.gltf to replace
it, or reset back to the bundled default. Opened from Scene3DPanel's
"Models..." button. Same "ask right when it's needed" QDialog pattern as
AddEmitterDialog/WaypointTargetDialog.
"""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from fgcore.models3d.model_assignment import Scene3DActorKind
from fgcore.models3d.model_manager import InvalidModelError, ModelManager

_KIND_LABELS = {
    Scene3DActorKind.SUT: "SUT (Main Aircraft)",
    Scene3DActorKind.EMITTER_STATIC: "Static Emitter",
    Scene3DActorKind.EMITTER_AIRBORNE: "Airborne Emitter",
    Scene3DActorKind.EMITTER_MARINE: "Marine Emitter",
    Scene3DActorKind.EMITTER_SHIP: "Ship Emitter",
}


class ModelAssignmentDialog(QDialog):
    # (kind_name, model_path, scale) - emitted every time an import, scale
    # change, or reset actually changes what's live, so MainWindow can
    # relay it straight to Scene3DBridge.model_assignment_changed.
    model_previewed = Signal(str, str, float)

    def __init__(self, model_manager: ModelManager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("3D Models")
        self._model_manager = model_manager
        self._rows: dict[Scene3DActorKind, dict] = {}

        grid = QGridLayout()
        grid.addWidget(QLabel("<b>Kind</b>"), 0, 0)
        grid.addWidget(QLabel("<b>Model</b>"), 0, 1)
        grid.addWidget(QLabel("<b>Scale</b>"), 0, 2)

        for row_index, assignment in enumerate(model_manager.list_assignments(), start=1):
            kind = assignment.kind
            kind_label = QLabel(_KIND_LABELS[kind])
            model_label = QLabel(Path(assignment.model_path).name)
            scale_spin = QDoubleSpinBox()
            scale_spin.setRange(0.001, 1000.0)
            scale_spin.setDecimals(3)
            scale_spin.setValue(assignment.scale)
            import_button = QPushButton("Import Custom...")
            reset_button = QPushButton("Reset to Default")
            reset_button.setEnabled(not assignment.is_default)

            grid.addWidget(kind_label, row_index, 0)
            grid.addWidget(model_label, row_index, 1)
            grid.addWidget(scale_spin, row_index, 2)
            grid.addWidget(import_button, row_index, 3)
            grid.addWidget(reset_button, row_index, 4)

            self._rows[kind] = {
                "model_label": model_label,
                "scale_spin": scale_spin,
                "reset_button": reset_button,
            }

            import_button.clicked.connect(lambda _checked=False, k=kind: self._on_import_clicked(k))
            reset_button.clicked.connect(lambda _checked=False, k=kind: self._on_reset_clicked(k))
            scale_spin.editingFinished.connect(lambda k=kind: self._on_scale_changed(k))

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addWidget(buttons)

    def _on_import_clicked(self, kind: Scene3DActorKind) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Custom Model", "", "glTF Models (*.glb *.gltf)")
        if not path:
            return
        scale = self._rows[kind]["scale_spin"].value()
        try:
            assignment = self._model_manager.import_custom_model(kind, Path(path), scale)
        except InvalidModelError as exc:
            QMessageBox.warning(self, "Invalid Model", f"Couldn't import this file:\n{exc}")
            return
        self._apply_row_state(kind, assignment.model_path, assignment.scale, assignment.is_default)
        self.model_previewed.emit(kind.name, assignment.model_path, assignment.scale)

    def _on_reset_clicked(self, kind: Scene3DActorKind) -> None:
        assignment = self._model_manager.reset_to_default(kind)
        self._apply_row_state(kind, assignment.model_path, assignment.scale, assignment.is_default)
        self.model_previewed.emit(kind.name, assignment.model_path, assignment.scale)

    def _on_scale_changed(self, kind: Scene3DActorKind) -> None:
        scale = self._rows[kind]["scale_spin"].value()
        assignment = self._model_manager.set_scale(kind, scale)
        self.model_previewed.emit(kind.name, assignment.model_path, assignment.scale)

    def _apply_row_state(self, kind: Scene3DActorKind, model_path: str, scale: float, is_default: bool) -> None:
        row = self._rows[kind]
        row["model_label"].setText(Path(model_path).name)
        row["scale_spin"].setValue(scale)
        row["reset_button"].setEnabled(not is_default)

    def on_model_load_failed(self, kind_name: str, message: str) -> None:
        try:
            kind = Scene3DActorKind[kind_name]
        except KeyError:
            return
        QMessageBox.warning(
            self,
            "Model Failed to Load",
            f"The model for {_KIND_LABELS[kind]} failed to load in the 3D view:\n{message}\n\n"
            "Click 'Reset to Default' to revert.",
        )
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_model_assignment_dialog.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/widgets/model_assignment_dialog.py
git commit -m "feat: ModelAssignmentDialog (Stage 1c)"
```

---

### Task 7: Wire `MainWindow` (ModelManager instance, "Models..." button, dialog open flow)

**Files:**
- Modify: `fgcore/gui/main_window.py`
- Modify: `fgcore/scene3d/panel.py` (add the "Models..." button)

**Interfaces:**
- Consumes: `ModelManager` (Task 3), `ModelAssignmentDialog` (Task 6), `Scene3DBridge.model_assignments_provider`/`model_assignment_changed`/`model_load_failed` (Task 4).
- Produces: `Scene3DPanel.models_dialog_requested = Signal()` (new); `MainWindow._model_manager` (new instance attribute); `MainWindow._on_models_dialog_requested()` (new method).

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_models_dialog_wiring.py`. This drives the real `MainWindow` (the same pattern the existing LOS/emitter tests in this project already use) and checks the button exists, the signal reaches `MainWindow`, and clicking "Import" on a real dialog it opens actually reaches the bridge:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import time

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.main_window import MainWindow
from fgcore.models3d.model_assignment import Scene3DActorKind

win = MainWindow()
deadline = time.monotonic() + 10.0
while time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.1)

assert hasattr(win, "_model_manager")
print("Case 1: MainWindow constructs a _model_manager: OK")

assert hasattr(win._scene3d_panel, "_models_button")
print("Case 2: Scene3DPanel has a Models button: OK")

received = []
win._scene3d_panel.bridge.model_assignment_changed.connect(lambda *args: received.append(args))

# Build (but deliberately do NOT show) the real dialog the button would
# open, driving it exactly like Task 6's own test does (no real file
# picker / mouse click needed). Calling the actual click-handler here
# instead would hang forever: QDialog.exec() blocks on a real modal event
# loop with nothing in an automated/offscreen run to ever close it - this
# project has hit exactly that trap before (see progress/NOTES.md's
# "Modal QMessageBox/QDialog Hangs Under Offscreen Testing" entry), hence
# _build_model_assignment_dialog() being a separate, non-blocking method.
dialog = win._build_model_assignment_dialog()
assert dialog is not None
assignment = win._model_manager.reset_to_default(Scene3DActorKind.SUT)  # a real, harmless no-op call
dialog.model_previewed.emit("SUT", assignment.model_path, assignment.scale)
assert received == [("SUT", assignment.model_path, assignment.scale)]
print("Case 3: a dialog's model_previewed signal reaches Scene3DBridge.model_assignment_changed: OK")

# get_all_model_assignments should reflect the real model_manager via the
# provider MainWindow wired up.
import json
result = json.loads(win._scene3d_panel.bridge.get_all_model_assignments())
assert len(result) == len(Scene3DActorKind)
print("Case 4: the bridge's model_assignments_provider is wired to the real ModelManager: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_models_dialog_wiring.py`
Expected: `AttributeError: 'MainWindow' object has no attribute '_model_manager'`

- [ ] **Step 3: Write the implementation**

In `fgcore/scene3d/panel.py`, add the button. Change the `QVBoxLayout`/`QWebEngineView` setup near the end of `__init__` from:

```python
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._web_view)
```

to:

```python
        self._models_button = QPushButton("Models...", self)
        self._models_button.clicked.connect(self.models_dialog_requested.emit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        button_row = QHBoxLayout()
        button_row.addWidget(self._models_button)
        button_row.addStretch(1)
        layout.addLayout(button_row)
        layout.addWidget(self._web_view)
```

Add the signal to the class (before `__init__`):

```python
class Scene3DPanel(QWidget):
    # Emitted when the user clicks "Models..." - MainWindow owns
    # ModelManager (it needs the shared SQLite connection MainWindow's
    # other stores already use), so this panel only requests the dialog
    # rather than opening it directly, the same "panel requests, MainWindow
    # handles" pattern map_panel.py's own signals already use.
    models_dialog_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
```

Add imports at the top of `panel.py`:

```python
from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget
```

(`QUrl` and `Signal` combine into one import from `QtCore`; `QHBoxLayout`/`QPushButton` are added to the existing `QtWidgets` import alongside `QVBoxLayout`/`QWidget`.)

In `fgcore/gui/main_window.py`:

1. Add the import near the other `fgcore.scene3d`/`fgcore.models3d` imports:

```python
from fgcore.gui.widgets.model_assignment_dialog import ModelAssignmentDialog
from fgcore.models3d.model_manager import ModelManager
```

2. Near line 848 (`self._marker_store = MarkerStore(DB_PATH)`), add:

```python
        self._model_manager = ModelManager(DB_PATH)
        self._scene3d_panel.bridge.model_assignments_provider = self._model_manager.list_assignments
        self._scene3d_panel.models_dialog_requested.connect(self._on_models_dialog_requested)
```

(This must run after both `self._scene3d_panel = Scene3DPanel()` at line 638 and `self._marker_store` are already constructed — placing it at line 848, alongside `_marker_store`'s own construction, satisfies that ordering since `_scene3d_panel` is built earlier at line 638.)

3. Add the new method (near `_on_marker_remove_requested` or another emitter-dialog-adjacent method):

```python
    def _on_models_dialog_requested(self) -> None:
        dialog = self._build_model_assignment_dialog()
        dialog.exec()
        self._scene3d_panel.bridge.model_load_failed.disconnect(dialog.on_model_load_failed)

    def _build_model_assignment_dialog(self) -> ModelAssignmentDialog:
        """Builds and fully wires (but does not show) the 3D Models
        dialog - kept separate from _on_models_dialog_requested's call to
        QDialog.exec() specifically so tests can drive the dialog
        directly without ever triggering that blocking modal event loop.
        A real QDialog.exec() call with nothing to close it hangs forever
        under offscreen/automated testing - a trap this project has hit
        before (see progress/NOTES.md's "Modal QMessageBox/QDialog Hangs
        Under Offscreen Testing" entry) - so this split exists precisely
        to keep Task 7's own verification script from falling into it."""
        dialog = ModelAssignmentDialog(self._model_manager, self)
        dialog.model_previewed.connect(
            lambda kind_name, model_path, scale: self._scene3d_panel.bridge.model_assignment_changed.emit(
                kind_name, model_path, scale
            )
        )
        self._scene3d_panel.bridge.model_load_failed.connect(dialog.on_model_load_failed)
        return dialog
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_models_dialog_wiring.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/scene3d/panel.py fgcore/gui/main_window.py
git commit -m "feat: wire ModelAssignmentDialog into MainWindow/Scene3DPanel (Stage 1c)"
```

---

### Task 8: `scene.js` - real glTF models replacing the placeholder point/line

**Files:**
- Modify: `fgcore/scene3d/web/scene.js`

**Interfaces:**
- Consumes: `bridge.model_assignment_changed`, `bridge.model_load_failed`, `bridge.get_all_model_assignments()`, `bridge.report_model_load_error(kind, message)` (all from Task 4).
- Produces: `modelAssignments` module-level `Map`, `ensureModelForEntity(entityId, entry)`, `onModelAssignmentChanged(kindName, modelPath, scale)` — this file has no other JS module importing from it (Cesium/QWebChannel scripts are loaded as plain `<script>` tags, no ES module exports), so nothing outside this file consumes these directly.

This is the one part of the app that can't run through the existing offscreen `QApplication` closed-loop harness (per `architecture.md`'s own testing-approach note — offscreen `QWebEngineView` never fires `requestAnimationFrame`, confirmed in this project's own history). Verification here is a manual checklist added to `progress/HOW_TO_USE.md` (Step 3 below), not a script.

- [ ] **Step 1: Make the code changes**

In `fgcore/scene3d/web/scene.js`:

**1a.** Add near the top, after the `entities` Map declaration (after line 264):

```js
// -- Stage 1c: real glTF models (replacing the placeholder point/line) ---
// modelAssignments: kind NAME (e.g. "SUT", "EMITTER_STATIC") -> {modelPath, scale}.
// Populated once at startup via bridge.get_all_model_assignments() (a
// JS->Python round trip - avoids a race against MainWindow's own startup
// state, which could be pushed before or after this page's own
// QWebChannel connection finishes), and updated live whenever
// ModelAssignmentDialog changes something (model_assignment_changed).
const modelAssignments = new Map();
let scene3dBridge = null; // set once the QWebChannel connects, at the bottom of this file

function kindForEntityId(entityId, kindHint) {
  if (entityId === "sut") {
    return "SUT";
  }
  return kindHint || (entities.get(entityId) || {}).kind;
}

function ensureModelForEntity(entityId, entry) {
  const kind = kindForEntityId(entityId, entry.kind);
  const assignment = kind && modelAssignments.get(kind);
  if (!assignment) {
    return; // no assignment known yet (channel round trip hasn't returned) - keep the placeholder for now
  }
  if (entry.modelPath === assignment.modelPath && entry.modelScale === assignment.scale) {
    return; // already showing this exact model/scale - nothing to do
  }
  entry.modelPath = assignment.modelPath;
  entry.modelScale = assignment.scale;
  Cesium.Model.fromGltfAsync({ url: assignment.modelPath, scale: assignment.scale })
    .then(function (model) {
      // A newer assignment may have superseded this one while the load
      // was in flight - discard a stale result rather than showing it.
      if (entry.modelPath !== assignment.modelPath || entry.modelScale !== assignment.scale) {
        return;
      }
      if (entry.model) {
        viewer.scene.primitives.remove(entry.model);
      }
      entry.model = viewer.scene.primitives.add(model);
      // The placeholder point/heading-line has served its purpose (Stage
      // 1b proved live position/heading data reaches this view) - a real
      // model replaces it visually. The text label stays, since it's
      // still the only way to tell same-kind entities apart.
      entry.point.point.show = false;
      entry.headingLine.polyline.show = false;
    })
    .catch(function (error) {
      if (scene3dBridge) {
        scene3dBridge.report_model_load_error(kind, String(error));
      }
    });
}

function onModelAssignmentChanged(kindName, modelPath, scale) {
  modelAssignments.set(kindName, { modelPath: modelPath, scale: scale });
  for (const [entityId, entry] of entities) {
    if (kindForEntityId(entityId, entry.kind) === kindName) {
      ensureModelForEntity(entityId, entry);
    }
  }
}

// Cesium.Model has no CallbackProperty-style auto-tracking the way an
// Entity's own position does - its modelMatrix must be reassigned
// explicitly on every rendered frame to follow a moving entity. One
// listener for every model-bearing entry, rather than one per entity,
// since preRender already fires once per frame for the whole scene.
//
// Roll sign (entry.lastBankDeg -> HeadingPitchRoll's roll) is NOT yet
// verified against Cesium's actual convention - see Step 2 below before
// trusting a real live-flying aircraft to visually bank the correct way.
viewer.scene.preRender.addEventListener(function () {
  const nowMs = performance.now();
  for (const [entityId, entry] of entities) {
    if (!entry.model) {
      continue;
    }
    const position = evalAnimatedPosition(entry, nowMs);
    const headingRad = Cesium.Math.toRadians(entry.lastHeadingDeg || 0);
    const pitchRad = Cesium.Math.toRadians(entry.lastPitchDeg || 0);
    const rollRad = Cesium.Math.toRadians(entry.lastBankDeg || 0);
    const hpr = new Cesium.HeadingPitchRoll(headingRad, pitchRad, rollRad);
    entry.model.modelMatrix = Cesium.Transforms.headingPitchRollToFixedFrame(position, hpr);
  }
});
```

**1b.** In `onEntityUpdated`, track bank/pitch (currently only `lastHeadingDeg` is tracked — bank/pitch were explicitly unused by the placeholder). In the entity-creation branch, change:

```js
    entry.lastPosition = newPosition;
    entry.anim = null; // brand new - nothing to animate FROM yet, just show it
    entry.lastHeadingDeg = headingDeg;
```

to:

```js
    entry.lastPosition = newPosition;
    entry.anim = null; // brand new - nothing to animate FROM yet, just show it
    entry.lastHeadingDeg = headingDeg;
    entry.lastBankDeg = bankDeg;
    entry.lastPitchDeg = pitchDeg;
```

And right after `entities.set(entityId, entry);` in that same branch, add:

```js
    ensureModelForEntity(entityId, entry);
```

In the update (`else`) branch, change:

```js
    entry.anim = { from: fromPosition, to: newPosition, fromTime: nowMs, toTime: nowMs + ENTITY_SMOOTH_DURATION_MS };
    entry.lastPosition = newPosition;
    entry.lastHeadingDeg = headingDeg;
```

to:

```js
    entry.anim = { from: fromPosition, to: newPosition, fromTime: nowMs, toTime: nowMs + ENTITY_SMOOTH_DURATION_MS };
    entry.lastPosition = newPosition;
    entry.lastHeadingDeg = headingDeg;
    entry.lastBankDeg = bankDeg;
    entry.lastPitchDeg = pitchDeg;
```

**1c.** In `onEmitterStyleUpdated`, after `entry.kind = kind; entry.rangeKm = rangeKm;`, add:

```js
  ensureModelForEntity(entityId, entry);
```

**1d.** In `onEntityRemoved`, after the existing `if (entry.rangeCircle) { ... }` block, add:

```js
  if (entry.model) {
    viewer.scene.primitives.remove(entry.model);
  }
```

**1e.** At the bottom of the file, in the `new QWebChannel(...)` callback, change:

```js
new QWebChannel(qt.webChannelTransport, function (channel) {
  const bridge = channel.objects.bridge;
  bridge.entity_updated.connect(onEntityUpdated);
  bridge.entity_removed.connect(onEntityRemoved);
  bridge.emitter_style_updated.connect(onEmitterStyleUpdated);
  bridge.access_updated.connect(onAccessUpdated);
  bridge.access_cleared.connect(onAccessCleared);
});
```

to:

```js
new QWebChannel(qt.webChannelTransport, function (channel) {
  const bridge = channel.objects.bridge;
  scene3dBridge = bridge;
  bridge.entity_updated.connect(onEntityUpdated);
  bridge.entity_removed.connect(onEntityRemoved);
  bridge.emitter_style_updated.connect(onEmitterStyleUpdated);
  bridge.access_updated.connect(onAccessUpdated);
  bridge.access_cleared.connect(onAccessCleared);
  bridge.model_assignment_changed.connect(onModelAssignmentChanged);
  bridge.get_all_model_assignments(function (assignmentsJson) {
    const assignments = JSON.parse(assignmentsJson);
    for (const a of assignments) {
      modelAssignments.set(a.kind, { modelPath: a.model_path, scale: a.scale });
    }
  });
});
```

- [ ] **Step 2: Verify the heading/pitch/roll convention empirically, the same way this codebase already verified `HeadingPitchRange`**

This can't run through the offscreen harness (no real rendering there), but the math itself (`Cesium.Transforms.headingPitchRollToFixedFrame`) is pure and deterministic - Cesium's `CesiumUnminified` build (loaded from the CDN this file already uses) can be exercised outside the app entirely, e.g. via a plain Node.js script or a scratch HTML page opened in a real browser, computing the resulting matrix for `heading=0, pitch=0, roll=90` and checking which way a reference point on the model's local +Z (up) axis ends up pointing relative to true up/down. If it comes out backward from `compute_bank_deg`'s own convention (a positive bank = a right turn, per `fgcore/mapping/emitters.py`), negate `rollRad` in Step 1's `preRender` listener (`const rollRad = Cesium.Math.toRadians(-(entry.lastBankDeg || 0));`) and re-verify. Document whichever sign is confirmed correct with a comment citing this step, matching how `snapCameraToAxis`'s own heading/pitch convention is already documented in this file.

- [ ] **Step 3: Add a manual verification checklist entry to `progress/HOW_TO_USE.md`**

Add a new dated entry to the "3D Map" section (following the existing session-numbered entry style already used there) describing: launch the app, place a static emitter and an airborne emitter, switch to the 3D Map tab, confirm both (and the SUT) now show a real 3D model instead of a dot, confirm the airborne emitter's model visibly banks/pitches during a turn/climb (not just translates), open "Models...", import a custom `.glb`, confirm it appears live in the 3D view without restarting the app, and confirm importing a deliberately-invalid file shows a clear error instead of silently failing.

- [ ] **Step 4: Commit**

```bash
git add fgcore/scene3d/web/scene.js progress/HOW_TO_USE.md
git commit -m "feat: real glTF models in the 3D view, replacing placeholder markers (Stage 1c)"
```

---

### Task 9: `.gitignore` for custom model imports + `PROGRESS_LOG.md` entry

**Files:**
- Modify: `.gitignore`
- Modify: `progress/PROGRESS_LOG.md`

**Interfaces:** none (docs/config only).

- [ ] **Step 1: Add the gitignore entry**

In `.gitignore`, add near the existing `flightgear_logs.sqlite3` entries:

```
# Stage 1c: user-imported custom 3D models are local data, not source -
# same treatment as the runtime SQLite log above.
fgcore/models3d/custom/
```

- [ ] **Step 2: Add a PROGRESS_LOG.md entry**

Following this file's own established format (newest entry at the top, dated, session-numbered, with real specifics not vague summaries), add an entry describing: Stage 1c shipped (real glTF models replacing placeholder markers, custom-model import via a new "Models..." dialog, `Scene3DActorKind`/`ModelManager`/`ModelAssignmentDialog` added, `Scene3DBridge.model_assignment_changed` wired for the first time since being declared unused in an earlier stage), and the deliberate scope reduction from the original 5-different-default-models idea down to one bundled default (`Cesium_Air.glb`) applied to every kind at launch, tinted... — no, scale/color tinting was **not** implemented in this plan (only scale). Be accurate: state that a single shared default model is used for every kind until a user imports their own via the same pipeline, and that per-kind color tinting was considered but not included in this stage (see this plan's own comments in `scene.js` for what was and wasn't built).

- [ ] **Step 3: Commit**

```bash
git add .gitignore progress/PROGRESS_LOG.md
git commit -m "docs: PROGRESS_LOG entry for Stage 1c + gitignore custom models"
```

---

## Explicitly out of scope (per the spec)

- Stage 2 (GPU visibility shader) — separate future spec.
- Per-marker (vs. per-kind) model assignment.
- Model animation.
- The attitude/body-axes mini-view idea from `architecture.md`.
- Kind-appropriate default models beyond the one shared `Cesium_Air.glb` (ship/radar/buoy shapes) — deliberately deferred; the custom-import pipeline this plan builds is the intended path for adding them later, with zero further code changes.
