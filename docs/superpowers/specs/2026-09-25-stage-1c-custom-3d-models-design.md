# Stage 1c: Real 3D Models (glTF, per-kind + custom import)

Companion to `architecture.md`'s staged build plan. Stage 1a (panel/terrain),
1b (bridge/live entities), and 1d (line-of-sight, extended to
emitter-vs-emitter) are already built and live. This spec covers **Stage
1c**: replacing the placeholder dot/line 3D markers with real glTF models,
one per actor kind, with support for importing a custom Blender-exported
model per kind.

Stage 2 (GPU shader-based live visibility-surface overlay) is explicitly
**out of scope** for this spec — it will get its own design once Stage 1c
ships and is verified, per the user's own preference to sequence these
one at a time rather than design both together.

## Goal

Every entity currently rendered as a dot/line placeholder in the 3D view
(the SUT, and every static/airborne/marine/ship emitter) instead renders as
a real glTF model at its live position/orientation, matching the marker
colors/kinds already used on the 2D map. The user can, per kind, replace
the bundled default model with their own `.glb`/`.gltf` file exported from
Blender (or anywhere else that produces valid glTF).

## Data model

`architecture.md`'s original sketch keyed `ModelAssignment` on the existing
`MarkerKind` enum (`fgcore/mapping/models.py`). That enum also contains
`WAYPOINT`, `DESTINATION`, and `AIRPORT` — 2D-map-only marker kinds that
never appear in the 3D view — and has no entry at all for the SUT, which
isn't a `MapMarker` (it's tracked separately via `MainWindow`'s own
telemetry state, not the marker store). Reusing `MarkerKind` directly would
mean either meaningless model-assignment rows for map-only kinds, or no way
to assign the SUT a model at all.

**Resolution**: a new, narrower enum scoped to exactly the things the 3D
view renders:

```python
# fgcore/models3d/model_assignment.py (new)
from enum import Enum
from dataclasses import dataclass

class Scene3DActorKind(Enum):
    SUT = "sut"
    EMITTER_STATIC = "emitter_static"
    EMITTER_AIRBORNE = "emitter_airborne"
    EMITTER_MARINE = "emitter_marine"
    EMITTER_SHIP = "emitter_ship"

@dataclass
class ModelAssignment:
    kind: Scene3DActorKind
    model_path: str       # path to a .glb, relative to the repo root
    scale: float = 1.0    # Blender exports often need a uniform scale correction
    is_default: bool = True  # False once a custom model has been imported for this kind
```

The four `EMITTER_*` values map 1:1 onto the existing `MarkerKind.EMITTER_*`
values (same string values, so conversion between the two is a lookup by
name, not a new mapping table) — `Scene3DActorKind` simply adds `SUT` and
drops the three map-only kinds.

### Storage

A new `model_assignments` table in the existing SQLite database
(`fgcore/flightlog/database.py`), added via the same `_migrate()` /
`PRAGMA table_info` pattern already used for every other schema change in
this file (e.g. the recent `mast_height_agl_m` column addition):

```sql
CREATE TABLE IF NOT EXISTS model_assignments (
    kind TEXT PRIMARY KEY,       -- Scene3DActorKind.value
    model_path TEXT NOT NULL,
    scale REAL NOT NULL DEFAULT 1.0,
    is_default INTEGER NOT NULL DEFAULT 1
);
```

No row for a kind means "use the bundled default" — rows only exist for
kinds with a non-default assignment, or once a user has explicitly touched
that kind's scale even without changing the model file.

## `fgcore/models3d/model_manager.py` (new)

The one place that resolves "what model, at what scale, does this kind use
right now" and handles the custom-import flow:

- `resolve_model_path(kind: Scene3DActorKind) -> tuple[str, float]` — looks
  up the DB row; falls back to the bundled default path + scale 1.0 if none
  exists.
- `import_custom_model(kind: Scene3DActorKind, source_path: Path, scale: float) -> ModelAssignment`
  — validates `source_path` is a well-formed glTF binary (checks the `glTF`
  magic bytes and JSON-chunk header, and that it contains at least one mesh
  — see Validation below), copies it into `fgcore/models3d/custom/` under a
  collision-safe name (e.g. `{kind.value}_{sha256[:8]}.glb`, so re-importing
  an unchanged file doesn't create duplicate copies on disk), upserts the DB
  row with `is_default=False`, and returns the new `ModelAssignment`.
  Raises a specific `InvalidModelError` (with a human-readable reason) on
  validation failure — never silently accepts a bad file.
- `reset_to_default(kind: Scene3DActorKind) -> None` — deletes the DB row
  (if present) and removes the copied custom file from
  `fgcore/models3d/custom/` if one exists for that kind.
- `list_assignments() -> list[ModelAssignment]` — one entry per
  `Scene3DActorKind`, resolved (default-filled) for the Models dialog to
  display.

### Validation

Two layers, matching the "basic + actually load it" preference:

1. **Format check** (synchronous, in `model_manager.py`, before the file is
   ever copied or shown to Cesium): parse the `.glb` container header (12-byte
   header + JSON chunk), confirm it declares at least one `mesh` in its
   `meshes` array. Rejects non-glTF files, truncated files, and glTF files
   with no actual geometry (e.g. a scene graph with only cameras/lights)
   immediately, with a clear error message.
2. **Live load check** (asynchronous, client-side): once the format check
   passes and the assignment is saved, the model is immediately assigned live
   (see UI flow below) so a file that parses fine but Cesium's renderer
   itself rejects (e.g. an unsupported extension) fails visibly right away,
   not on the next app restart.

### Default models

Bundled at `fgcore/models3d/defaults/`. Sourced from Cesium's own public
sample-glTF assets and/or the Khronos glTF-Sample-Assets repository — both
are explicitly published for reuse in exactly this kind of context (Cesium
ships/links several of them directly in its own official docs and demos).
Each individual model's license is checked before bundling (some are CC0,
some CC-BY-4.0 requiring attribution); any attribution required goes in a
new `fgcore/models3d/defaults/THIRD_PARTY_LICENSES.md`. Five default models
needed: a generic jet aircraft (`SUT` and `EMITTER_AIRBORNE`), a ship
(`EMITTER_SHIP`), a radar/ground-installation shape (`EMITTER_STATIC`), and
a buoy-like shape (`EMITTER_MARINE`).

## Python↔JS bridge changes

`Scene3DBridge` already declares `model_assignment_changed = Signal(str, str)`
(added in an earlier stage but never wired to anything — confirmed via the
knowledge graph as an isolated node with zero edges). This stage wires it
for real:

```python
class Scene3DBridge(QObject):
    ...
    model_assignment_changed = Signal(str, str, float)
    # (kind: str, model_path: str, scale: float) - existing signal, scale param added

    # JS -> Python: reports a client-side Cesium model-load failure
    @Slot(str, str)
    def report_model_load_error(self, kind: str, message: str) -> None: ...
```

`report_model_load_error` re-emits as a new Qt signal
(`model_load_failed = Signal(str, str)`) that `MainWindow`/the
`ModelAssignmentDialog` connects to, so a live load failure can be surfaced
in the dialog (see UI flow) rather than only logged to the console.

## UI/UX flow

A **"Models…"** button in the existing 3D tab (`Scene3DPanel`) opens a new
`ModelAssignmentDialog` (`fgcore/gui/widgets/model_assignment_dialog.py`,
following the same `QDialog` pattern as `AddEmitterDialog`/
`WaypointTargetDialog`): one row per `Scene3DActorKind`, showing:

- The kind's label (SUT, Static Emitter, Airborne Emitter, Marine Emitter,
  Ship Emitter).
- The current model's filename (bundled default or custom).
- A scale `QDoubleSpinBox`, pre-filled from the current assignment.
- An **"Import Custom…"** button — opens a file picker filtered to
  `*.glb;*.gltf`.
- A **"Reset to Default"** button, enabled only when the row isn't already
  on its default.

On **Import**:
1. `model_manager.import_custom_model(...)` runs (format validation → copy
   → DB upsert). A validation failure shows an inline error in the dialog
   and does not change anything live.
2. On success, `MainWindow` emits `Scene3DBridge.model_assignment_changed`
   immediately — `scene.js` swaps that entity's live Cesium model right
   away, so the user sees the real result in the 3D view without closing
   the dialog.
3. If Cesium's own load fails client-side, `scene.js` calls
   `bridge.report_model_load_error(kind, message)`; the dialog (still open)
   shows the error and offers a one-click "Revert to Default" that calls
   `reset_to_default` and re-emits `model_assignment_changed` with the
   default path.

On **Scale change** (no new file, just adjusting the spinbox): the same
upsert + `model_assignment_changed` emit path runs, so scale corrections
also preview live.

Models resolved at every `Scene3DPanel` startup via
`model_manager.list_assignments()`, applied as each entity is first created
in `scene.js` (replacing the current placeholder-primitive construction
path) — no behavior change for a kind that has never been customized, since
`resolve_model_path` transparently returns the bundled default.

## Module layout (additions to the existing `scene3d`/`models3d` split)

```
fgcore/
  models3d/
    model_assignment.py     # Scene3DActorKind, ModelAssignment, model_manager.py's data types
    model_manager.py        # resolve/import/reset/list - the only place that touches model_assignments table + files on disk
    defaults/                # bundled .glb files + THIRD_PARTY_LICENSES.md
    custom/                  # user-imported .glb copies (gitignored, like the runtime SQLite DB)
  gui/widgets/
    model_assignment_dialog.py   # new QDialog, opened from Scene3DPanel's "Models..." button
  scene3d/
    bridge.py                # model_assignment_changed signal gains a scale param; new report_model_load_error slot + model_load_failed signal
    web/scene.js              # entity creation swaps placeholder geometry for Cesium.Model.fromGltfAsync(...); listens for model_assignment_changed; calls report_model_load_error on load rejection
```

`fgcore/models3d/custom/` is added to `.gitignore` the same way the runtime
`flightgear_logs.sqlite3` already is — user-imported assets are local data,
not source.

## Testing approach

Same discipline as the rest of the codebase — real tests, not "should work":

- `model_manager.py`: unit tests using a small fixture minimal-valid `.glb`
  (checked into a test-fixtures folder) and a deliberately corrupt/truncated
  file — cover `import_custom_model` success, format-validation rejection,
  `resolve_model_path` fallback-to-default behavior, `reset_to_default`
  cleanup, and the collision-safe re-import-same-file case.
- `model_assignments` DB migration: standard pattern test, matching the
  existing `_migrate()` test style for prior schema additions (e.g. the
  `mast_height_agl_m` column test).
- `Scene3DBridge`: construct, connect a recording slot to
  `model_assignment_changed` and `model_load_failed`, assert both fire with
  correct arguments through the real `MainWindow` → dialog → bridge path
  (not just unit-tested in isolation), following this project's established
  "verify through the real code path, not just the math" discipline.
- The actual Cesium/JS model-loading and load-failure-reporting path is the
  one part that can't run through the existing offscreen `QApplication`
  closed-loop harness (per `architecture.md`'s existing testing-approach
  note) — it gets a manual verification checklist entry added to
  `progress/HOW_TO_USE.md` once this stage ships, plus a best-effort
  headless-browser smoke test if practical (mirroring how Stage 1a/1b's own
  JS-side testing was handled).
- No change to any existing test in the current regression suite is
  expected — this is additive, and placeholder rendering for any kind
  without a live entity yet is unaffected.

## Explicitly out of scope for this spec

- Stage 2 (GPU shader-based visibility surface) — separate future spec, by
  the user's own choice to sequence these one at a time.
- Per-marker (as opposed to per-kind) model assignment — architecture.md's
  original Stage 1 scope is explicitly per-kind; per-marker customization
  (e.g. a different ship model per individual ship emitter) is a possible
  future refinement, not committed to here.
- Model animation (e.g. articulated control surfaces, rotating radar
  dishes) — this stage covers static-mesh models at live position/
  orientation only, matching how the existing placeholder entities already
  behave.
- The attitude/body-axes mini-view idea from `architecture.md`'s "More STK
  ideas" section — explicitly flagged there as depending on Stage 1c
  existing first, not part of Stage 1c itself.
