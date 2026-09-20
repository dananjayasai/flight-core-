# FlightCore 3D — Architecture

Companion to `PRD.md` (what/why) and `architecture-essentials.md` (the
condensed cheat-sheet version of this document). This file is the full
technical record: stack choices with rationale, data models, module
layout, data flow, and the staged build plan.

## Stack

| Concern | Choice | Why |
|---|---|---|
| 3D rendering | **CesiumJS** (Apache 2.0, free) | The only mature WebGL globe engine with built-in terrain streaming, glTF model support, and a real 2024/2025-era PBR/IBL/shadow pipeline — this is what actually lets the scene look better than STK's own dated 3D view, which was the point of the exercise. |
| Embedding in FlightCore | **QWebEngineView** + **QWebChannel** | Qt's own standard mechanism for hosting a web-rendered view inside a native PySide6 app and bridging Python↔JS. No separate process, no separate window — it's a tab/panel like any other in the existing `QTabWidget`-based layout. |
| Terrain elevation | **SRTM, distributed in DTED format** (Level 1 = 90m/3 arc-sec, Level 2 = 30m/1 arc-sec) | This is not a substitute for DTED — USGS/NASA distribute SRTM data natively in DTED format at these levels, globally, for free. Level 0 (near-1km) is used only as a coarse fallback/low-zoom base layer. |
| Terrain hosting | **Self-hosted quantized-mesh tiles** (converted from the DTED/SRTM source via an open tool such as CTOD), served locally alongside the rest of the app | Cesium ion (the paid hosting service) is NOT required — it has a free tier that's fine for prototyping, but self-hosting keeps the India-scoped dataset fully offline-capable and avoids an external service dependency for a defense-context app. |
| Imagery | Whatever open satellite basemap is already acceptable for the 2D map's regional scope, draped via Cesium's standard imagery-layer API | Reuses a decision already made elsewhere in the app rather than introducing a second one. |
| 3D models | **glTF** (`.glb`), Cesium's native and best-supported format | Also Blender's own standard export target — so "let the user bring a custom Blender model" and "the format Cesium renders best" are the same format, no conversion step needed. |
| Line-of-sight, Stage 1 | **Az-El horizon mask per ground-based emitter** (STK's own actual technique — see below), plus a straight-line terrain-profile check for the airborne-to-airborne/SUT case | Matches how the real tool does it, not a guess — see "How STK actually does this" below. |
| Line-of-sight, Stage 2 | GPU shader-based real-time viewshed (terrain-height-vs-line-of-sight comparison per pixel) | Published, proven technique; this is the piece that actually exceeds STK's report-based output by being a live, continuously-updating visual surface instead of a static computed table. |

### How STK actually does this (researched, not assumed)

STK's core concept is **Access**: a computed time interval during which an
unbroken line exists between two objects — a start time and a stop time,
not just a single yes/no snapshot. It has two distinct fidelity modes for
ground-based sensors/emitters, and the difference matters for
performance, not just accuracy:

1. **Line Of Sight constraint (simple mode)**: treats the ground as
   locally flat at the facility's own altitude — a positive elevation
   angle to the target means access. No terrain data needed at all; this
   is the cheap default.
2. **Az-El Mask (terrain-aware mode)**: for a fixed ground facility, STK
   casts rays outward at each azimuth ONCE, records the minimum
   elevation angle terrain allows at that azimuth, and stores this as a
   precomputed horizon mask. Checking access to any target afterward is
   then just: compute the target's azimuth/elevation from the facility
   (cheap trigonometry), look up the mask's required elevation at that
   azimuth (interpolated between the nearest two precomputed rays), and
   compare — no per-check terrain sampling at all.

**This directly shapes FlightCore's own design, not just STK's**: a
ground/marine/ship emitter's position is fixed (or changes rarely
relative to how often airborne emitters move past it), so precomputing
its own Az-El horizon mask once (recomputed only if its position/terrain
changes) and doing a cheap lookup against every moving airborne target
every tick is both the historically-proven approach AND the fast one —
avoiding the O(targets × terrain samples) cost a naive
"ray-trace-every-pair-every-tick" design would otherwise pay, consistent
with this project's own established discipline of profiling before
assuming a design is fast enough. The straight-line terrain-profile
check (original Stage 1 plan) remains the right tool specifically for
the airborne-to-airborne or SUT-to-airborne case, where neither endpoint
is a fixed facility a mask could be precomputed for.

**Data model addition**: an `AccessReading` (visible/occluded,
elevation-deg, azimuth-deg, slant-range-km, and — when occluded — the
blocking point) mirrors STK's own Azimuth-Elevation-Range (AER) access
report shape, both for on-screen readout and for a future exported log,
the same way `emitter_samples` already logs telemetry.

## Data models

### Python side (existing app, extended)

No changes to the existing `MapMarker`/`emitter_state` models are required
to *display* an emitter in 3D — the 3D view is a consumer of state that
already exists (`fgcore/mapping/models.py`'s `MapMarker`, and the
per-emitter dict already tracked in `MainWindow._airborne_emitter_state`).

One new, additive concept:

```python
# fgcore/models3d/model_assignment.py (new)
@dataclass
class ModelAssignment:
    kind: MarkerKind          # which marker kind this applies to (Stage 1: per-kind, not per-marker)
    model_path: str           # path to a .glb file, either a bundled default or a user-imported custom one
    scale: float = 1.0        # some Blender exports need a uniform scale correction
```

Persisted the same way marker/emitter data already is — a small table in
the existing SQLite database (`flightlog/database.py`), not a new storage
system.

### Python↔JS bridge (new)

A single, small `QWebChannel`-exposed object, `Scene3DBridge`, is the ONLY
contact surface between the existing app and the Cesium view:

```python
class Scene3DBridge(QObject):
    # Python -> JS (Qt signals the JS side connects to)
    entity_updated = Signal(str, float, float, float, float, float, float)
    # (entity_id, lat, lon, alt_ft, heading_deg, bank_deg, pitch_deg)
    entity_removed = Signal(str)
    model_assignment_changed = Signal(str, str)  # (kind, model_path)

    # JS -> Python (a slot JS calls directly)
    @Slot(str, str, result=str)
    def request_los_check(self, entity_id_a: str, entity_id_b: str) -> str: ...
```

This mirrors the same "push only what changed" pattern the 2D map and the
emitter tick loop already use — the bridge is a thin relay, not a second
copy of application state.

### JS/Cesium side (new)

A per-entity map (`entityId -> Cesium.Entity`) is the only state the JS
side keeps; every update comes from `entity_updated`. No independent
simulation or physics runs in JS — Cesium only renders what Python tells
it, exactly like the existing 2D map's Leaflet layer does today.

## Module layout and boundaries

```
fgcore/
  scene3d/                      # NEW — everything 3D-specific lives here
    bridge.py                   # Scene3DBridge (QObject) - the only Python/JS contact point
    panel.py                    # Scene3DPanel(QWidget) - hosts QWebEngineView, wires the bridge, added as one new tab
    model_manager.py            # resolves MarkerKind -> .glb path; handles custom-model import/validation
    terrain_prep/                # offline tooling, not run at app startup
      fetch_srtm.py              # downloads/caches SRTM DTED tiles for the configured region
      build_quantized_mesh.py    # converts cached DTED tiles to Cesium quantized-mesh via CTOD
    los/
      terrain_profile.py         # Stage 1: CPU line-of-sight against sampled terrain height
      viewshed_shader.glsl       # Stage 2: GPU visibility-surface shader (added when Stage 1 is solid)
    web/
      index.html                 # the Cesium page loaded into QWebEngineView
      scene.js                   # entity map, bridge listeners, camera controls
      los.js                     # Stage 1/2 client-side glue
  models3d/
    model_assignment.py          # ModelAssignment dataclass + DB read/write
```

**Boundaries** (what nothing outside `scene3d/`+`models3d/` may do, and vice
versa):

- `scene3d/` reads `MainWindow._airborne_emitter_state` and the
  `MarkerStore` the same way the existing 2D map code does — through
  read-only accessors, never by holding its own second copy of truth.
- Nothing in `fgcore/mapping/`, `fgcore/network/`, or `fgcore/flightlog/`
  imports anything from `scene3d/` — the dependency direction is one-way
  (3D depends on core state; core state has zero knowledge 3D exists).
  This is what makes "this could become a real plugin later" true without
  a rewrite: the whole `scene3d/` package could be lifted out behind a
  plugin-loader interface later by changing only how `MainWindow`
  instantiates `Scene3DPanel`, not anything inside the package.
- `terrain_prep/` scripts are offline/one-time tooling (run manually or via
  a menu action, not on every app launch) — the app ships with
  already-converted tiles, not a live conversion pipeline.

## Data flow (Stage 1)

```
FlightGear (telnet/UDP) -> existing telemetry/emitter-tick code (unchanged)
    -> MainWindow._airborne_emitter_state / MarkerStore (unchanged, existing source of truth)
        -> Scene3DPanel polls/connects to the same update path the 2D map already uses
            -> Scene3DBridge.entity_updated.emit(...)
                -> QWebChannel -> scene.js -> Cesium.Entity position/orientation updated

User selects two entities/points in the 3D view
    -> scene.js calls bridge.request_los_check(id_a, id_b)
        -> Python: los/terrain_profile.py samples cached terrain tiles between the two points
            -> returns visible/occluded (+ the occluding point, for drawing) back to JS
                -> scene.js draws the line, colored green/red
```

Stage 2 replaces the last two blocks with a per-frame GPU shader pass
instead of a discrete request/response — everything upstream of that is
unchanged.

## Testing approach

Same discipline as the rest of the codebase: no "should work," verify with
real code.

- `model_assignment.py` and the DB migration: standard unit tests, same
  pattern as every other `flightlog/database.py` migration.
- `terrain_profile.py`: unit tests against terrain profiles with a known,
  hand-computed visible/occluded answer (e.g., a flat plane with one
  known obstruction) — not against live FlightGear, since this is pure
  geometry/data lookup.
- `Scene3DBridge`: tested the same way the app already tests Qt
  signal-emitting code — construct it, connect a recording slot, assert
  the right signal/args fire when the underlying state changes.
- The Cesium/JS side is the one part of this app that isn't Python and
  can't run through the existing `QApplication`-based closed-loop harness
  — it gets its own lightweight manual verification checklist (documented
  in `progress/HOW_TO_USE.md` once Stage 1 is working) plus, if practical,
  a headless browser smoke test.
- No change to any existing test in the current 80+ script regression
  suite is expected — this is additive.

## Emitter realism fork — decided

Flagged in `PRD.md`'s open questions and resolved on 2026-09-20: real
JSBSim/YASim flight dynamics per emitter (each one its own FlightGear
process, networked via multiplayer) would give literally identical
fidelity to the SUT, but caps out at a handful of simultaneous emitters
on realistic hardware — a hard per-process resource ceiling, not a
tuning problem — incompatible with the app's current 20-30+ emitter
scale. **Decision: use FlightGear's own built-in AI-aircraft subsystem
(`FGAIAircraft`/the AI-models manager) instead**, staying inside the
single existing FlightGear process. This is independent of the 3D-map
work in this document; see `EMITTER_REALISM_DESIGN.md` for the concrete
mechanism, since it's substantial enough to need its own spec, self-
review, and approval before implementation — not yet built.

## Staged build plan

1. **Stage 1a**: `Scene3DPanel` tab exists, embeds Cesium, shows the
   India-region terrain tiles + imagery, camera controls work. No
   entities yet.
2. **Stage 1b**: `Scene3DBridge` wired; SUT and every emitter render as
   default glTF models at live positions/orientations.
3. **Stage 1c**: custom model import (per-kind) via `model_manager.py`.
4. **Stage 1d**: Stage 1 line-of-sight (straight line + terrain occlusion
   check) between any two selected entities/points.
5. **Stage 2**: GPU shader-based live visibility-surface overlay.

Each stage ships independently and is verified before the next starts,
matching the project's existing incremental-delivery pattern.
