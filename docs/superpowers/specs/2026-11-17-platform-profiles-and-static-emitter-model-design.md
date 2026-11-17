# Platform Profiles + Static Emitter 3D Model — Design

**Status:** Approved (conversational design, see session log). Written up for the record and to hand off to writing-plans.

## Problem

Three related asks, converged into one buildable piece of work:

1. Every "platform" (SUT and each emitter) should carry its own bundled transmitter/sensor signature, the way STK attaches independent Transmitter/Receiver/Sensor objects to a Platform — not scattered, disconnected settings.
2. Custom, genuinely-built (not reused third-party) 3D models for emitters, starting with the Static emitter (a ground radar site).
3. Those models must actually be visible inside FlightGear while flying — fully offline, no network dependency anywhere (ruling out the abandoned Cesium-based "Stage 1c" plan, which needs online map tiles).

## Current state (verified against the actual code, not assumed)

- **The SUT's own 3D model is not swappable by FlightCore at all.** It's whichever real FlightGear aircraft package is launched (`-set.xml`, FDM, panel, sounds). There is no hook to replace "what the SUT looks like" the way there is for emitters. Out of scope for any model-swap work.
- **Only `EMITTER_AIRBORNE` has any live FlightGear presence today.** `fgcore/mapping/models.py:9-18`'s own comment: "EMITTER_AIRBORNE additionally gets a live FlightGear presence... the others are map-only." `EMITTER_STATIC`, `EMITTER_MARINE`, `EMITTER_SHIP` exist only as 2D map markers feeding the LOS/detection math — FlightGear never renders them.
- **The airborne mechanism** (`fgcore/protocol/flightcore_emitters.nas`): a fixed pool of `FLIGHTCORE_EMITTER_SLOT_COUNT` (32) `/ai/models/flightcore-emitter[n]` property nodes, each driving a `/models/model[n]` scenery placement whose `*-deg-prop` indirection points at those properties. Position is pushed continuously over telnet (`AutopilotController.set_airborne_emitter_position`, `fgcore/autopilot/controller.py:494`) and smoothed client-side by a per-frame Nasal interpolation layer, because telnet round trips (~0.3-0.4s) are far slower than real motion. All 32 slots share **one** model path, `FLIGHTCORE_EMITTER_MODEL_PATH`, because FlightGear can't swap an already-loaded model's file at runtime — the only way to change it is templating a new value into the `.nas` file at install time (`MainWindow._on_install_emitter_script_requested`, `main_window.py:5423`) and reinstalling + restarting FlightGear.
- **Detection/LOS/RWR/EOIR modeling already exists and is mature** (`fgcore/los/{engine,detection,rwr,eoir}.py`), live in the Emitters tab and RWR Scope. This spec does not touch that math — it's about visual presence and signature *bundling*, not new physics.
- **Signature settings today are scattered:**
  - Per-emitter-instance (via `AddEmitterDialog`): `radar_preset_id` (its own transmit profile), `eoir_sensor_preset_id`. No per-emitter RCS — RCS only matters for "what does the illuminated target look like to radar," and the only target in this app's monostatic model is the SUT.
  - SUT-global (3 separate `AppSettingsStore` keys, set on `FlightGearLauncherPanel`): `sut_rcs_preset_id`, `sut_radar_preset_id`, `sut_eoir_signature_preset_id`.
- **`model_assignments` table** (`kind TEXT PRIMARY KEY, model_path, scale, is_default`) already exists in `database.py`, with full CRUD (`upsert_model_assignment`/`delete_model_assignment`/`list_model_assignments`), but has zero callers anywhere — dead scaffolding left over from the abandoned Cesium/glTF "Stage 1c" plan. Its shape (one row per kind) is reusable; its *purpose* (glTF for the Cesium panel) is not.

## Architecture

### 1. Platform Profile (data model)

Repurpose `model_assignments` as the Platform Profile table for the four emitter kinds, adding two nullable columns:

```sql
ALTER TABLE model_assignments ADD COLUMN radar_preset_id TEXT;
ALTER TABLE model_assignments ADD COLUMN eoir_preset_id TEXT;
```

One row per `MarkerKind` emitter value = that kind's defaults: `model_path` (now a FlightGear-native `.ac` path, not glTF), `scale`, `radar_preset_id`, `eoir_preset_id`. `AddEmitterDialog` already lets an instance override `radar_preset_id`/`eoir_sensor_preset_id`/RF params per placement — Platform Profile only changes what it pre-fills with when a kind's combo is otherwise untouched, exactly the way `_FALLBACK_RF_PRESET_NAME` already seeds RF defaults from the selected radar preset today. No behavior change for existing scenarios; this only affects what a *new* emitter starts pre-filled with.

For the SUT, there's no `model_path` to swap, so it doesn't belong in this table. Instead, the 3 existing separate `AppSettingsStore` keys get a single UI entry point — a "SUT Platform" selector on `FlightGearLauncherPanel` that sets all 3 together (still 3 keys underneath; this is a UI consolidation, not a data model change, since the keys are independently useful elsewhere and splitting them further would be a bigger, unjustified rewrite).

### 2. New "Platform Library" dialog

One new dialog, modeled directly on the abandoned `ModelAssignmentDialog` from the Stage 1c plan *minus* its Cesium/glTF-specific parts (no `report_model_load_error` bridge slot, no `.glb` validation — instead a minimal `.ac` sanity check: well-formed `AC3Db` header, at least one `OBJECT poly` with vertices). One row per emitter kind: model path (import/reset/scale) + a radar-preset combo + an eoir-preset combo, writing through `upsert_model_assignment`/`delete_model_assignment` (extended for the two new columns).

### 3. Making a kind's model actually visible in FlightGear

Two sub-pieces, because Airborne and the other three kinds are structurally different (moving vs. fixed):

**a. Per-kind model paths for Airborne (replacing the single global one).** `flightcore_emitters.nas` keeps its existing 32-slot pool and telnet-driven position mechanism untouched, but `FLIGHTCORE_EMITTER_MODEL_PATH` becomes `FLIGHTCORE_EMITTER_MODEL_PATH_AIRBORNE`, sourced from the Airborne row's `model_path` in Platform Profile instead of the old standalone `emitter_model_path` setting. `_on_install_emitter_script_requested`'s regex-substitution install step is otherwise unchanged.

**b. A new "placed object" mechanism for Static/Marine/Ship.** These are fixed (or at least not dead-reckoned) positions, so they don't need the airborne pool's continuous telnet push + client-side interpolation — a position is pushed once, when the marker is added or a scenario is loaded, and never again unless the marker moves or is deleted. New Nasal script section (added to `flightcore_emitters.nas` rather than a separate file, since both need the same install/template mechanism and FlightGear already loads everything under `$FG_HOME/Nasal/` together): a second, smaller pool of `/ai/models/flightcore-placed[n]` slots, one `FLIGHTCORE_PLACED_MODEL_PATH_<KIND>` constant per kind (`STATIC`/`MARINE`/`SHIP`), each slot holding whichever marker is currently assigned to it. `AutopilotController` gains a `set_placed_object_position(slot, kind, lat_deg, lon_deg, alt_ft, heading_deg)` one-shot method (reusing the existing `_submit`/`client.set` pattern `set_airborne_emitter_position` already uses, just without the per-tick memoization/diffing — this is a one-time push, not a 10Hz stream) and a `clear_placed_object(slot)` to free a slot when its marker is deleted. `MainWindow` owns the marker-id ↔ slot assignment table (a plain dict, capped at a fixed slot count mirroring `AIRBORNE_EMITTER_SLOT_COUNT`'s own pattern), populated on marker add/scenario load and cleared on marker delete.

### 4. The Static emitter's model itself

A procedurally-generated `.ac` (AC3D plain-text format) ground radar installation: a box/trailer base, a vertical mast, and a dish (a shallow lofted cone/paraboloid) — built the same way the earlier SUT-aircraft discussion proposed (mathematical cross-sections stitched into quad strips, not hand-typed vertices), just a much simpler shape since it has no moving parts and doesn't need to look convincing from a cockpit at close range the way a flown aircraft would. Generator lives in a new small module, `fgcore/platform_models/generate_static_emitter.py`, writes the file to `fgcore/platform_models/assets/static_emitter_ground_radar.ac`, and that path becomes the Static kind's first Platform Profile row.

## Testing

Same convention this whole project already uses (no pytest suite — see `certification/PSAC.md` §7): throwaway verification scripts with `assert` + `ALL_CHECKS_PASSED`, for everything that's pure Python (the `.ac` generator's output validated structurally — right chunk counts, valid float ranges — not pixel-rendered; the DB migration; the dialog's internal state). The in-FlightGear visual result (does the dish actually appear, in the right place, right-side up) is verified the same way every other Nasal-side feature in this project has been: a real, live FlightGear run with a screenshot, not a mock.

## Explicitly out of scope (follow-ups, not this spec)

- The radar-coverage-cone 3D visualization discussed separately — same pipeline, later.
- Custom models for Airborne/Marine/Ship — same pipeline, one kind at a time, after Static proves it end to end.
- Making Marine/Ship move — they stay static placements, matching today's behavior exactly; dead-reckoning for them is a separate, larger feature.
- Any SUT model swap — structurally not possible without replacing the whole aircraft package, which is a different kind of project.
