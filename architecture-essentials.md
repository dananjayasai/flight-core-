# FlightCore 3D — Essentials

> **REMOVED (session 95):** the Cesium-based 3D battlespace view described
> in this document was deleted from the app - it depended on live internet
> access (a CDN-loaded CesiumJS library plus live satellite imagery), which
> conflicted with this project's offline-first requirement. This file is
> kept as a historical record of the original design rationale, not a
> description of current behavior. `fgcore/scene3d/` and `fgcore/models3d/`
> no longer exist; the LOS elevation-grid tooling that used to live under
> `fgcore/scene3d/terrain_prep/` was relocated to
> `fgcore/los/terrain_prep/` (it feeds real detection math, unrelated to
> 3D visualization) - see that folder's own README.md.

One-page outline. Full rationale lives in `architecture.md`; product intent
in `PRD.md`. Read this file first when picking the work back up.

## Stack (one line each)

- **Rendering**: CesiumJS (WebGL globe engine, free, PBR/shadows).
- **Embedding**: QWebEngineView + QWebChannel (standard Qt way to host a
  web view and bridge Python↔JS) — one new tab in the existing app.
- **Terrain**: SRTM data, which IS DTED Level 1 (90m) / Level 2 (30m),
  self-hosted as Cesium quantized-mesh tiles (no Cesium ion dependency).
- **Models**: glTF (`.glb`) — Cesium's best format, also Blender's native
  export target, so custom user models need no conversion.
- **Line-of-sight**: Stage 1 = CPU terrain-profile check (a line, colored
  by occlusion). Stage 2 = GPU shader live visibility surface (the part
  that actually beats STK's static report-table output).

## Data models

- **Existing** `MapMarker` / `_airborne_emitter_state` (unchanged) —
  the 3D view only READS these, never owns a second copy.
- **New** `ModelAssignment(kind, model_path, scale)` — per-kind (not yet
  per-individual-emitter) custom model mapping, stored in SQLite like
  everything else in `flightlog/database.py`.
- **New** `Scene3DBridge` (QObject) — the ONLY Python↔JS contact surface:
  `entity_updated` / `entity_removed` / `model_assignment_changed` signals
  out, `request_los_check(id_a, id_b)` slot in.

## Modules and boundaries

```
fgcore/scene3d/       NEW - all 3D code lives here
  bridge.py             Python<->JS contact point
  panel.py              the tab widget hosting QWebEngineView
  model_manager.py      kind -> .glb resolution + custom import
  terrain_prep/         offline tooling (not run at app startup)
  los/                  Stage 1 CPU check, Stage 2 GPU shader
  web/                  index.html, scene.js, los.js (the Cesium side)
fgcore/models3d/      NEW - ModelAssignment dataclass + DB glue
```

**Rule**: dependency direction is one-way. `scene3d/`/`models3d/` may read
`fgcore/mapping/`, `fgcore/network/`, `fgcore/flightlog/` — nothing in
those existing packages may import from `scene3d/`/`models3d/`. This is
what keeps the module cleanly liftable into a real plugin later without a
rewrite.

## Staged build plan

1. 1a — Cesium tab renders, India terrain + imagery, camera controls.
2. 1b — SUT + emitters render as default 3D models at live positions.
3. 1c — custom model import per marker kind.
4. 1d — Stage 1 line-of-sight (straight line, terrain-occlusion colored).
5. 2 — GPU shader live visibility-surface overlay.

Ship and verify each stage before starting the next.

## Known open fork (do not start without a separate decision)

Full SUT-equivalent telemetry for emitters (throttle/RPM/fuel/etc.) is
either (a) more fields on the current kinematic model, or (b) emitters
becoming real FlightGear AI aircraft with JSBSim/YASim dynamics. (b) is a
much bigger change than the 3D-map work and needs its own brainstorming
pass first. See `PRD.md` and `architecture.md` for the full framing.
