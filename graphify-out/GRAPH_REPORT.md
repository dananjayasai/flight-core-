# Graph Report - Flight Core V2  (2026-09-29)

## Corpus Check
- 106 files · ~276,840 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 24 file(s) not represented in the graph (top: .terrain 13, .xml 3, (none) 2)

## Summary
- 2104 nodes · 3769 edges · 154 communities (113 shown, 41 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 303 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `2a20be47`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- database.py
- Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model
- EmittersPanel
- benchmark_telnet.py
- EmitterIdentityRegistry
- pyside6_qtcore
- ElevationGrid
- MainWindow
- emitters_panel.py
- PRD.md
- initial_bearing_deg
- MapView
- AppSettingsStore
- QPainter
- FlightGearLauncherPanel
- _CustomWaypointsCard
- AutopilotPanel
- TelnetPropertyClient
- AutopilotController
- ._apply_replay_position
- ._invalidate_static
- scene.js
- _StreamTee
- MapPanel
- Traceability Matrix
- Segment
- console_panel.py
- FlightGearLauncher
- Radar Detection Engine — Design Spec
- Session 61 - Zoom-Out Floor Removed & Whole-Codebase Bug Sweep
- Global Constraints
- Session 28: Review of Sessions 25-28 Replay Fixes
- ._on_airborne_emitter_tick
- RouteManagerPanel
- destination_point_deg
- window_embed.py
- panel.py
- ._update_los_readings
- _on_pattern_fly_with_sut_requested (main_window.py)
- viewshed.js
- _tightest_arc_radius_km
- ._paint_tiles
- map_view.py
- action
- math
- fetch_map_tiles.py
- FlightLogger
- ModelAssignmentDialog
- FlightGearViewContainer
- ._to_latlon
- project_onto_path_km
- QWidget
- LoggingPanel
- build_quantized_mesh.py
- flightgear_launcher.py
- Cesium (CesiumJS)
- ._compute_sut_detection_probability
- Scene3DPanel
- Stage 1c: Real 3D Models (glTF, per-kind + custom import)
- Connecting Workflow & Five-Tab Layout
- model_manager.py
- set_cell
- simulate_fg.py
- WaypointTargetDialog
- Weight-on-Wheels Too Noisy for Safe-to-Bank Decision - Real Crash
- AddEmitterDialog
- ReplayTransportBar
- Session 36: SUT Patterns 'Going in Circles' - Wall-Clock Assumption Root Cause
- patterns_panel.py
- main_window.py
- logger.py
- AzElMask
- ReplayPanel
- ._marker_name
- Scene3DBridge
- TelemetrySample
- .engage_kap140_altitude
- _update_sut_pattern_guidance (main_window.py)
- EnvironmentPanel
- Session 4: aircraft icon + Fly To autopilot conflict fix
- controller.py
- waypoints_to_segments
- ._on_pattern_start_requested
- recover_cursor_from_embedded_window
- ._on_sample
- AirborneEmitterControlDialog
- ._paint_pattern_previews
- Session 54 Milestone 1 - Emitter Identity & Performance Fixes
- ManageSessionsDialog
- FlightCore Exit Never Actually Stopped FlightGear Bug
- .set_airborne_emitter_position
- ._on_autopilot_property_result
- CollapsibleSection
- fgcore/protocol/flightcore_emitters.nas
- .__init__
- Scene3DActorKind
- MapMarker
- emitters.py
- One-way Dependency Boundary Rule
- Session 21: Map-click waypoint building for emitters
- telnet_client.py
- Python Environment Setup (venv + requirements.txt)
- Emitter (placed threat/target object)
- Scene3DBridge.entity_updated signal
- Memory
- Graphify Knowledge Graph
- ._apply_default_map_background
- interpolate_recorded_trajectory
- scene.js cameraViewCenter
- Python 3.12/3.14 PATH conflict (recurring environment issue)
- India Satellite Base Map
- MainWindow._on_marker_remove_requested
- MainWindow._on_replay_stop_requested
- PropertyTreePanel
- los/__init__.py
- Telemetry Protocol File Setup (telemetry.xml)
- 3D Stack Summary (Cesium/QWebEngineView/SRTM/glTF/LOS)
- Bounded Complexity Rule (~40 Lines)
- Explicit Control Flow Rule (Exceptions for I/O Failure Only)
- PSAC Out-of-Scope Components (Section 1.2)
- PSAC Scope and Applicability
- AutopilotController (fgcore/autopilot/)
- Checkbox Check Icon
- FlightCore App Logo
- Scene3DBridge.entity_removed signal
- Scene3DBridge.model_assignment_changed signal
- Scene3DBridge.request_los_check (stub)
- Optional One-Time Setup (Airport List & India Map Image)
- Install Prerequisites (FlightGear 2024.1+, Python 3.13+)
- Standalone .exe Build (PyInstaller, Not Yet Tested)
- Asset Generation Tools (Pillow, numpy for logo)
- Other Standard-Library Modules (queue, threading, csv, gzip, logging, math, time, itertools, urllib)
- sqlite3 for Flight Log/Map Storage
- Modal QMessageBox/QDialog Hangs Under Offscreen Testing
- Telnet Is Just a Plain TCP Socket
- Windows-only Constraint (window-embedding APIs)
- Third-Party 3D Model Assets
- PatternsPanel
- UdpEmitterFeedSender
- KAP140 stuck at panel state 4 without BARO press
- route_manager_panel.py
- compute_time_warp_seconds (controller.py)
- Open Items and Assumptions Register (Section 7)
- ._run_one

## God Nodes (most connected - your core abstractions)
1. `MainWindow` - 156 edges
2. `MapView` - 86 edges
3. `AutopilotController` - 38 edges
4. `AppSettingsStore` - 35 edges
5. `MapPanel` - 34 edges
6. `MapMarker` - 33 edges
7. `EmittersPanel` - 29 edges
8. `FlightGearLauncherPanel` - 28 edges
9. `TelnetPropertyClient` - 27 edges
10. `initial_bearing_deg()` - 23 edges

## Surprising Connections (you probably didn't know these)
- `Nasal turn-anticipation FMS script (user reference)` --semantically_similar_to--> `waypoints_to_segments()`  [INFERRED] [semantically similar]
  progress/PROGRESS_LOG.md → fgcore/mapping/emitters.py
- `Data flow` --references--> `AccessReading`  [INFERRED]
  docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md → fgcore/los/engine.py
- `Task 3: Radar presets + the full detection computation` --references--> `RadarPreset`  [INFERRED]
  docs/superpowers/plans/2026-09-29-radar-detection-engine.md → fgcore/los/radar_presets.py
- `Task 5: MapMarker + database schema for radar presets` --references--> `_migrate()`  [INFERRED]
  docs/superpowers/plans/2026-09-29-radar-detection-engine.md → fgcore/flightlog/database.py
- `Storage` --references--> `_migrate()`  [INFERRED]
  docs/superpowers/specs/2026-09-25-stage-1c-custom-3d-models-design.md → fgcore/flightlog/database.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Airborne emitter dead-reckon-to-Nasal-to-telnet control pipeline** — fgcore_mapping_geo_destination_point_deg, fgcore_mapping_emitters_advance_airborne_position, fgcore_protocol_flightcore_emitters, fgcore_autopilot_controller_set_airborne_emitter_position [EXTRACTED 1.00]
- **DO-178C Level C certification foundation (session 11)** — progress_progress_log_session_11, certification_psac, certification_baseline_requirements, certification_traceability, certification_coding_standard [EXTRACTED 1.00]
- **Multi-Session Emitter Latency Reduction Effort** — progress_progress_log_session55_latency_readouts_feature, progress_progress_log_session56_telnet_serialization_bug, progress_progress_log_session57_udp_fast_feed_feature [EXTRACTED 1.00]
- **Emitter Realism Fork Decision and Cost Accounting** — architecture_emitter_realism_fork_decision, emitter_realism_design_doc, system_requirements_ai_aircraft_resource_cost [EXTRACTED 1.00]
- **SUT Pursuit-Guidance Evolution: Polygon to Curve to Cross-Track Correction** — progress_progress_log_bug_sut_polygon_flyto_broken, progress_progress_log_bug_pattern_wallclock_assumption, progress_progress_log_bug_pursuit_cutting_corner, fgcore_mapping_emitters_project_onto_path_km [EXTRACTED 1.00]
- **Pattern Start/Stop Event Logging System** — fgcore_flightlog_database_pattern_events_table, fgcore_flightlog_logger_log_pattern_event, progress_progress_log_session61_pattern_running_flag [EXTRACTED 1.00]
- **** — certification_requirements_baseline_requirements_emitter_range_aoa_requirements, certification_coding_standard_traceability_tag_rule, certification_traceability_matrix [EXTRACTED 1.00]
- **Physical-Regime-Assumption Bugs: Heading Bug and Fly-To Misbehave Outside Assumed Flight Regime** — progress_progress_log_bug_heading_bug_ground_spin, progress_progress_log_bug_heading_bug_frozen_target_ground_spin, progress_progress_log_bug_flyto_never_disengages_after_arrival, progress_progress_log_bug_speed_hold_unconditional_stall [INFERRED 0.80]
- **Terrain pipeline debugging chain (session 68)** — fgcore_scene3d_terrain_prep_fetch_srtm, fgcore_scene3d_terrain_prep_build_quantized_mesh, concept_cesium_layer_json_y_flip, fgcore_scene3d_panel_scene3dpanel [INFERRED 0.80]
- **Telnet/Nasal performance and freeze incident chain** — progress_progress_log_bug_telnet_queue_backlog, progress_progress_log_bug_per_frame_property_lookup_by_name, progress_progress_log_bug_non_atomic_telnet_writes_heading_freeze [INFERRED 0.80]
- **Session Replay ghost push pipeline** — fgcore_gui_widgets_replay_panel, fgcore_autopilot_controller, fgcore_gui_main_window [INFERRED 0.80]
- **FlightGear window embedding investigation, ruled out then corrected** — progress_progress_log_session_12_increment_1, progress_progress_log_session_13_fg_embedded_view, fgcore_launcher_window_embed [INFERRED 0.85]
- **Recurring 'Autopilot Axis Never Commanded' Bug Across Speed/Altitude/Heading** — progress_progress_log_bug_sut_speed_hold_never_engaged, progress_progress_log_bug_sut_altitude_never_engaged, progress_progress_log_bug_speed_hold_unconditional_stall, progress_progress_log_concept_axis_engagement_gap_pattern [INFERRED 0.85]
- **Realistic emitter motion ramp system** — fgcore_mapping_emitters_step_bank_deg_toward, fgcore_mapping_emitters_step_altitude_ft_toward, fgcore_mapping_emitters_compute_pitch_deg, fgcore_gui_main_window_on_airborne_emitter_tick [INFERRED 0.85]
- **Line-of-sight computation pipeline** — fgcore_los_engine_azelmask, fgcore_los_engine_check_access_straight_line, fgcore_los_elevation_grid_elevationgrid, fgcore_gui_main_window_update_los_readings, fgcore_scene3d_bridge_access_updated [INFERRED 0.85]
- **Closed-Loop-Simulation-Verified Pursuit Guidance Smoothness Fixes** — progress_progress_log_session46_lookahead_hunting_bug, progress_progress_log_session47_tangent_capture_feature, progress_progress_log_session51_figure8_lock_bug [INFERRED 0.85]
- **3D Module Scaffolding and Boundary Rule** — architecture_scene3d_module_layout, architecture_essentials_scene3d_module, architecture_dependency_boundary_rule [INFERRED 0.85]
- **Exact closed-form flight path rewrite across Python and Nasal** — fgcore_mapping_emitters, flightcore_emitters, fgcore_gui_main_window [INFERRED 0.85]
- **STK as Cross-Document Design Benchmark** — architecture_stk_access_model, explainer_stk, prd_stk_comparison [INFERRED 0.85]

## Communities (154 total, 41 thin omitted)

### Community 0 - "database.py"
Cohesion: 0.06
Nodes (66): Connection, Task 2: `model_assignments` table + database.py CRUD functions, clear_map_background(), connect(), delete_all_markers(), delete_marker(), delete_model_assignment(), delete_session() (+58 more)

### Community 1 - "Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model"
Cohesion: 0.05
Nodes (46): FlightLogger, FlightLogger.log_emitter_snapshot, AutopilotController.set_airborne_emitter_position, AutopilotController.view_airborne_emitter(slot), clear_airborne_emitter (invalidates per-slot memo), _apply_default_map_background() (main_window.py), MapView._paint_aircraft_icon (merged from _paint_aircraft + _paint_replay_position), MapView.set_replay_emitters / _paint_replay_emitters (+38 more)

### Community 2 - "EmittersPanel"
Cohesion: 0.11
Nodes (8): EmittersPanel, QWidget, Opens marker's live control dialog, or raises it if already open - shared by…, Public entry point for opening/raising marker_id's live control dialog from…, marker_id -> name for every currently-placed airborne emitter, regardless of…, Appends (lat, lon) to marker_id's control dialog route table, opening (or…, Closes the live control dialog for marker_id if one's open - called when that…, No-ops if no control dialog is currently open for marker_id - called…

### Community 3 - "benchmark_telnet.py"
Cohesion: 0.15
Nodes (13): BASELINE_REQUIREMENTS.md, Airborne emitter visibility closed with real screenshot, Bug: _drain_pending fixed quiet-window race, FlightGear stock Nasal/tanker.nas, Bug: missing 'load' node create/remove trigger for model manager, Bug: emitter model was a marker buoy, not aircraft-shaped, Session 13 (cont.): Live-tested airborne emitter visibility, Session 14: Telnet reply-desync race fixed for real (+5 more)

### Community 4 - "EmitterIdentityRegistry"
Cohesion: 0.14
Nodes (11): Called once by MainWindow right after constructing both this panel and its…, _color_for_index(), EmitterIdentity, EmitterIdentityRegistry, Stable per-airborne-emitter visual identity. Each airborne emitter gets a…, Idempotent: calling this again for a marker_id that already has an identity…, Called when an emitter is removed - purely a memory-bound cleanup (an all-…, Called on disconnect/relaunch - matches every OTHER piece of per-session… (+3 more)

### Community 5 - "pyside6_qtcore"
Cohesion: 0.14
Nodes (14): fgcore/gui/style.qss, AddEmitterDialog - the map's right-click "Add Emitter" submenu used to ask only…, A collapsible container: a clickable header that shows/hides an arbitrary body…, ManageSessionsDialog - lets the user permanently delete old flight-log sessions…, Session replay setup - pick a previously logged flight (fgcore/flightlog, the…, Compact media-player-style transport bar for session Replay, docked directly…, Bug: duplicate GUI section titles, Bug: Refresh in one panel reset other panel's selection (+6 more)

### Community 6 - "ElevationGrid"
Cohesion: 0.13
Nodes (16): Mechanism (revised 2026-09-27, twice, after empirical API testing), ElevationGrid, Path, ElevationGrid - loads a plain numpy elevation grid (.npz) exported offline by…, True if (lat, lon) falls inside this grid's real source data - callers must…, Nearest-neighbor ground height in meters. Silently clamps to the grid's own…, check_access_from_mask(), check_access_straight_line() (+8 more)

### Community 7 - "MainWindow"
Cohesion: 0.05
Nodes (8): MainWindow, Builds and fully wires (but does not show) the Manage Sessions dialog - same…, Real per-command telnet round-trip time (AutopilotController. command_timed -…, Route table Apply, from the control dialog's "Start Route" button (which always…, View This Emitter (3rd Person)" - experimental, see…, Records every currently-placed emitter's position/heading/speed that's actually…, The "Dock to Main Window" / "Pop Out" button on a _DockablePanel - reparents it…, QMainWindow

### Community 8 - "emitters_panel.py"
Cohesion: 0.16
Nodes (15): Integration points (this sub-project only), AirborneEmitterControlDialog, Live table of every emitter (static/airborne/marine/ship) added via the map's…, airborne_state maps marker id -> {"altitude_ft", "heading_deg", "speed_kt"}…, bank_to_turn_radius_ft(), bank_to_turn_radius_km(), _bank_to_turn_radius_m(), CrossReading (+7 more)

### Community 9 - "PRD.md"
Cohesion: 0.06
Nodes (33): AccessReading data model, One-way Dependency Direction (3D depends on core, not vice versa), Emitter Realism Fork — Decided (FGAIAircraft over per-emitter JSBSim), Known Open Fork: SUT-equivalent Emitter Telemetry, ModelAssignment dataclass, fgcore/scene3d + models3d Module Layout, Scene3DBridge (QObject), Staged Build Plan (1a-2, full) (+25 more)

### Community 10 - "initial_bearing_deg"
Cohesion: 0.11
Nodes (26): Static Analyzability & Determinism Rules, Called from _on_sample every telemetry sample while self._sut_pattern is active…, _update_sut_pattern_guidance (fgcore/gui/main_window.py), advance_along_route(), _arc_center_km(), _closest_point_on_arc_km(), nearest_full_loop_tangent_km(), Advances an airborne emitter one tick along a waypoint route, built entirely… (+18 more)

### Community 11 - "MapView"
Cohesion: 0.07
Nodes (7): MapView, QWidget, Appends to marker_id's own trail, creating it on first use - called every…, Drops marker_id's trail entirely - called when that emitter's marker is…, Hides every replay-related layer (route, position, replayed emitters) at once…, The full recorded path for the currently-loaded replay session - set once when…, entries: marker_id -> (lat, lon, heading_deg, kind_value, name) for every…

### Community 12 - "AppSettingsStore"
Cohesion: 0.10
Nodes (7): AppSettingsStore, Path, Whether to pass --config=flightcore_emitter_view.xml when launching FlightGear…, Whether to add --generic=socket,in,...,flightcore_emitter_feed when launching…, Whether to add --prop:/sim/presets/running=true when launching FlightGear via…, Optional per-field overrides on top of the named RCS preset - stored but not…, The FlightGear model (relative to FG_ROOT, or an add-on aircraft's own…

### Community 13 - "QPainter"
Cohesion: 0.15
Nodes (8): One independent trail per airborne emitter - same fading-line technique as the…, Shared fading-line renderer behind _paint_trail/ _paint_emitter_trails -…, Shared "rotated airplane glyph + halo + upright label" renderer behind…, The whole loaded session's path, drawn once at a uniform (non-fading) alpha -…, The non-SUT emitters that were present during the recorded session, not just…, Dynamic map legend listing each airborne emitter's identity, the main aircraft,…, QPainter, QPointF

### Community 14 - "FlightGearLauncherPanel"
Cohesion: 0.07
Nodes (8): Task 9: Radar preset picker (emitter dialog) + SUT RCS preset picker, _browse_row(), FlightGearLauncherPanel, QGroupBox, QHBoxLayout, Repopulates the aircraft combo (called by MainWindow after scanning FG_ROOT/the…, QLineEdit, QPushButton

### Community 15 - "_CustomWaypointsCard"
Cohesion: 0.13
Nodes (9): _CustomWaypointsCard, _dimension_fields_for(), _PatternCard, QDoubleSpinBox, QGroupBox, Builds (key, label, spinbox) triples for kind from DIMENSION_FIELD_ SPECS, pre-…, One pattern kind's always-visible dimension form. dimension_fields is an…, A hand-built waypoint route, separate from the three generated presets above.… (+1 more)

### Community 16 - "AutopilotPanel"
Cohesion: 0.08
Nodes (11): AutopilotPanel, _AxisModeRow, QGroupBox, QWidget, Loads a path (e.g. from PropertyTreePanel double-click) into the Custom…, Routes one polled telnet property value to the row that displays it., Routes an out-of-band mode engagement (Fly To / a SUT pattern, via lock_path -…, Reflects a heading-bug value set out-of-band (Fly To) in the Heading row's… (+3 more)

### Community 17 - "TelnetPropertyClient"
Cohesion: 0.14
Nodes (8): Suppresses set()'s per-call drain for the duration of the block, replacing it…, Lists path's direct children (FlightGear's `ls` command) - unlike get()/set(),…, Reads and discards whatever's waiting - used to eat FlightGear's welcome banner…, Like _drain_pending, but returns the decoded lines instead of discarding them -…, Remove/answer IAC negotiation sequences. Returns (clean_text_bytes,…, TelnetError, TelnetPropertyClient, RuntimeError

### Community 18 - "AutopilotController"
Cohesion: 0.11
Nodes (10): AutopilotController, QObject, Sets only the heading bug, without touching the lock property. Aircraft with…, Engages one autopilot axis mode, or disengages that axis if mode_value is "".…, Drives FlightGear's Route Manager via its documented property command interface…, layers is up to CLOUD_LAYER_COUNT (coverage, elevation_ft, thickness_ft)…, time_of_day is one of TIME_OF_DAY_LOCAL_HOURS's keys ("morning"/…, Result arrives asynchronously via property_result(label, value). (+2 more)

### Community 19 - "._apply_replay_position"
Cohesion: 0.11
Nodes (10): Fetches session_id's telemetry AND emitter snapshots (read-only - never writes…, Updates the map/panel/transport-bar to show the main aircraft AND every…, True once a session is loaded with something to replay - either an aircraft…, The one place that actually moves the replay playhead - updates the display…, Pushes one replay ghost's position to FlightGear - key is either…, Tells FlightGear to park every currently-active replay ghost (the main…, Stop, unlike Pause, means "get out of replay mode entirely" - previously this…, Step back/forward a fixed increment (the transport bar's -10s/ +10s buttons) -… (+2 more)

### Community 20 - "._invalidate_static"
Cohesion: 0.08
Nodes (7): Loads a user-supplied raster image as the map background. bounds must have…, Enables (or disables, if None) rendering from a world tile cache fetched by…, Enables (or disables, if None) drawing the place-names/borders overlay…, Always-present, non-removable markers (e.g. bulk-loaded major airports) - see…, Called once by MainWindow right after constructing both this view and its…, Independent toggle for the dashed planned-pattern outlines (SUT's and every…, Zooms toward the widget's current center - shared by the +/- buttons;…

### Community 21 - "scene.js"
Cohesion: 0.11
Nodes (29): Task 8: `scene.js` - real glTF models replacing the placeholder point/line, axisTriad, cameraViewCenter(), colorForEntityId(), createAxisTriad(), currentEntityPosition(), ensureModelForEntity(), entities (+21 more)

### Community 22 - "_StreamTee"
Cohesion: 0.12
Nodes (9): _LogRelay, QObject, _QtLogHandler, Qt signal bridge: logging calls and stdout/stderr writes can happen on any…, Mirrors writes to the real stream (so a terminal, if any, still sees them) and…, Redirects stdout/stderr and the root logger here, and catches uncaught…, _StreamTee, LogRecord (+1 more)

### Community 23 - "MapPanel"
Cohesion: 0.06
Nodes (9): _MapBoundsDialog, MapPanel, QDialog, QWidget, Asks for the geographic coordinates of a loaded image's edges., Applies a previously-saved background. Returns False (and leaves the map…, MapBackground, MapBackgroundStore (+1 more)

### Community 24 - "Traceability Matrix"
Cohesion: 0.27
Nodes (12): Coding Standard Scope (In-Scope Algorithmic Modules), Traceability Tag Rule (Satisfies: REQ-ID), Software Life Cycle & Verification Strategy (Section 5), Airborne Emitter Live Control Requirements (REQ-EM-100..130), Autopilot Command Logic Requirements (REQ-AP-*), Emitter Range/AOA & Dead-Reckoning Requirements (REQ-EM-010..090), Known Coverage Gaps in Baseline, Navigation Math Requirements (REQ-NAV-*) (+4 more)

### Community 25 - "Segment"
Cohesion: 0.12
Nodes (23): _pattern_flight_path(), The airborne-emitter equivalent of _pattern_waypoints - turns a PatternsPanel…, Straight-line distance from the emitter's current position to the end of its…, _segment_remaining_distance_km(), MapView._paint_pattern_previews, _arc_position(), circle_flight_path(), figure8_flight_path() (+15 more)

### Community 26 - "console_panel.py"
Cohesion: 0.17
Nodes (8): AppSettingsStore.get/set_auto_start_engine_enabled, ConsolePanel, QWidget, In-app console: shows Python logging output, uncaught exceptions, and anything…, Direct append, for callers that don't want to go through logging., Launch/Stop/status controls for FlightGear itself, shown above the map on the…, logging, typing

### Community 27 - "FlightGearLauncher"
Cohesion: 0.05
Nodes (33): AutopilotController.command_timed Signal, AutopilotController._run, AutopilotController._submit, AutopilotController._last_sent_emitter_state, AutopilotController.set_airborne_emitter_position, ConnectionSettings, _on_command_timed (fgcore/gui/main_window.py), build_launch_args() (+25 more)

### Community 28 - "Radar Detection Engine — Design Spec"
Cohesion: 0.20
Nodes (8): Architecture, Data flow, Explicitly out of scope (this sub-project), Formulas (implemented in `detection.py`), Goal, New data model fields, Radar Detection Engine — Design Spec, Why these specific formulas (not invented ones)

### Community 29 - "Session 61 - Zoom-Out Floor Removed & Whole-Codebase Bug Sweep"
Cohesion: 0.06
Nodes (32): set_airborne_emitter_position (fgcore/autopilot/), pattern_events table (fgcore/flightlog/database.py), FlightLogger.log_pattern_event() (fgcore/flightlog/logger.py), _MIN_ZOOM constant (map_view.py), _pattern_preview_color() (map_view.py), angle_diff_deg (fgcore/mapping/emitters.py), cross_track_and_along_track_km (fgcore/mapping/emitters.py), _read_line() (fgcore/network/telnet_client.py) (+24 more)

### Community 30 - "Global Constraints"
Cohesion: 0.28
Nodes (8): Explicitly out of scope (per the spec), Global Constraints, Radar Detection Engine Implementation Plan, Task 1: Exact detection-probability formulas, Task 4: AccessReading gains the detection_probability field, Task 6: SUT RCS preset settings, AccessReading, Mirrors STK's own Azimuth-Elevation-Range (AER) access report shape (see…

### Community 31 - "Session 28: Review of Sessions 25-28 Replay Fixes"
Cohesion: 0.12
Nodes (17): HOW_TO_USE.md, Bug: ghost bookkeeping key discarded without real clear, Bug: no message that only 7 emitters get FlightGear ghosts, Bug: unguarded MarkerKind conversion in replay paint, Regression: Stop Logging no longer selects finished session, Cleanup: removed unused undecimated replay route list, Fix: throttle redundant emitter snapshot logging, _interpolate_replay_sample linear interpolation (+9 more)

### Community 32 - "._on_airborne_emitter_tick"
Cohesion: 0.14
Nodes (17): MainWindow._on_airborne_emitter_edited, MainWindow._on_airborne_emitter_tick, MainWindow._on_airborne_route_stop, A route/pattern-following emitter (state["segments"] set) evaluates its exact…, MainWindow._refresh_markers, Emitters tab Cross-Reference table, compute_bank_deg(), compute_pitch_deg() (+9 more)

### Community 33 - "RouteManagerPanel"
Cohesion: 0.13
Nodes (5): QWidget, Called by MainWindow when the approach engages/disengages, including the…, Called by MainWindow when the route is auto-activated (e.g. right-click "Add…, Returns True if this path belonged to the route manager (so MainWindow knows…, RouteManagerPanel

### Community 34 - "destination_point_deg"
Cohesion: 0.19
Nodes (14): _pattern_waypoints(), Turns a PatternsPanel params dict into (waypoints, center_lat, center_lon,…, Only meaningful after exec() returns QDialog.Accepted., advance_airborne_position(), generate_circle_waypoints(), generate_figure8_waypoints(), generate_racetrack_waypoints(), leg_endpoint() (+6 more)

### Community 35 - "window_embed.py"
Cohesion: 0.12
Nodes (18): ctypes, DaVinci Resolve-in-PyQt5 embedding prior art, _enumerate_top_level_windows(), find_flightgear_render_window(), _get_window_class_name(), _get_window_process_id(), Windows-only Win32 interop for embedding FlightGear's own render window inside…, Finds FlightGear's actual 3D render window among the (possibly several, e.g. a… (+10 more)

### Community 36 - "panel.py"
Cohesion: 0.20
Nodes (8): Scene3DBridge - the ONLY Python<->JS contact surface for the 3D view (see…, Scene3DPanel - the 3D battlespace view (see PRD.md/architecture.md), a peer of…, Persists small user-editable app settings (FlightGear's $FG_HOME path, needed…, json, os, pyside6_qtwebchannel, pyside6_qtwebenginecore, pyside6_qtwebenginewidgets

### Community 37 - "._update_los_readings"
Cohesion: 0.22
Nodes (6): Task 10: Documentation, Task 7: Wire detection computation into the existing throttled LOS path, Lazily loaded (not eagerly in __init__, since most sessions may never place a…, (lat, lon, absolute height in meters) for an emitter marker - shared by both…, Line-of-sight (fgcore.los.engine), throttled to _LOS_CHECK_INTERVAL_SEC (called…, Which fgcore.los.rcs_presets.RCS_PRESETS entry represents the SUT/aircraft's…

### Community 38 - "_on_pattern_fly_with_sut_requested (main_window.py)"
Cohesion: 0.14
Nodes (17): engage_kap140_altitude, _engage_fly_to_heading (main_window.py), _on_altitude_apply (main_window.py), _on_pattern_fly_with_sut_requested (main_window.py), _AxisModeRow.set_mode_selection, AutopilotPanel.set_mode_selection, Bug: Unconditional Speed Hold Stalls a Fast Already-Flying Aircraft, Bug: altitude_ft Stored/Displayed but Never Commanded to Autopilot (+9 more)

### Community 39 - "viewshed.js"
Cohesion: 0.16
Nodes (25): Explicitly out of scope (per the spec), Global Constraints, Stage 2: Live Combined Visibility Surface Implementation Plan, Task 1: Core LOS math + file wiring, Task 2: Grid construction + terrain height batch-fetch, Task 3: Per-frame cell-slice coverage update, Task 4: Ground overlay rendering, Task 5: Toggle button click handler (+17 more)

### Community 40 - "_tightest_arc_radius_km"
Cohesion: 0.29
Nodes (7): _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG = 25deg (fgcore/gui/main_window.py), The smallest arc radius among segments' own turns, or None if the path has no…, _SUT_PATTERN_LOOKAHEAD_SEC (session 41, speed-scaled lookahead), _tightest_arc_radius_km(), Pattern-Entry Lookahead Hunting/Oscillation Bug (~80deg Swept Arc), Session 46 - Pattern-Entry Hunting/Oscillation Fix, test_lookahead_arc_cap.py

### Community 41 - "._paint_tiles"
Cohesion: 0.43
Nodes (3): Draws whatever world tile imagery is cached on disk (fgcore/data/tile_cache/,…, Shared by _load_tile_pixmap/_load_label_tile_pixmap - imagery and label overlay…, QPixmap

### Community 42 - "map_view.py"
Cohesion: 0.12
Nodes (15): collections, contextMenuEvent() right-click menu, MarkerKind enum (emitter kinds), Custom-painted 2D map widget - either a real high-resolution world tile cache…, _star_polygon(), zoom_by()/set_locked()/fullscreen toggle, MarkerKind, Enum (+7 more)

### Community 43 - "action"
Cohesion: 0.11
Nodes (6): action(), Switches FlightGear's active view to a chase view of airborne emitter slot -…, Switches back to the default view (0 - the aircraft's own main/ cockpit view,…, Couples the generic autopilot to the tuned ILS (NAV1 CDI Course for lateral,…, Tops off every fuel tank the aircraft actually has, to its own capacity - a…, Disables FlightGear's own weather interpolation/live-fetch when enabled, so the…

### Community 44 - "math"
Cohesion: 0.21
Nodes (11): Testing approach, compute_detection_probability(), detection_probability_from_snr(), radar_equation_constant(), Radar detection-probability engine - a physically-grounded layer on top of…, Pd = Pfa ** (1 / (1 + SNR)) - see this module's own docstring for the…, The algebraic inverse of detection_probability_from_snr: the linear SNR needed…, Derives the radar system's own physical constant K (folding in transmit power,… (+3 more)

### Community 45 - "fetch_map_tiles.py"
Cohesion: 0.05
Nodes (48): csv, main(), MainWindow._refresh_markers(), _load_cached_pixmap (unified imagery/label tile loader), MapView._marker_at, MapView.set_reference_markers() / self._reference_markers, load_major_airports(), Loads the bundled major-airports list for use as preloaded map markers when… (+40 more)

### Community 46 - "FlightLogger"
Cohesion: 0.15
Nodes (4): FlightLogger, QObject, entries: list of {"marker_id", "kind", "name", "lat", "lon", "altitude_ft",…, A pattern starting or stopping, for the SUT (marker_id=None) or a specific…

### Community 47 - "ModelAssignmentDialog"
Cohesion: 0.16
Nodes (9): Explicitly out of scope (per the spec), Global Constraints, Stage 1c: Real 3D Models Implementation Plan, Task 5: Bundled default model asset, Task 7: Wire `MainWindow` (ModelManager instance, "Models..." button, dialog open flow), Task 9: `.gitignore` for custom model imports + `PROGRESS_LOG.md` entry, Builds and fully wires (but does not show) the 3D Models dialog - kept separate…, ModelAssignmentDialog (+1 more)

### Community 48 - "FlightGearViewContainer"
Cohesion: 0.18
Nodes (6): FlightGearViewContainer, QWidget, Keeps the embedded foreign window's actual size in sync with this container's -…, Wraps FlightGear's real render window (found by…, Forwards keyboard focus to the embedded window - Qt's own focus system can't…, Called whenever this pane STOPS being the visible one (main_window.py's…

### Community 50 - "project_onto_path_km"
Cohesion: 0.13
Nodes (20): _closest_point_on_segment_km(), project_onto_path_km(), project_onto_path_tracked_km(), _segment_start(), A straight leg's own distance_km, or an arc's arc length (radius * angle-in-…, Returns (progress_km, cross_track_km): progress_km is the arc-length distance…, Shared per-segment "closest point" logic for BOTH straight and arc segments,…, Stateful counterpart to project_onto_path_km, needed because a plain "check… (+12 more)

### Community 51 - "QWidget"
Cohesion: 0.15
Nodes (10): _DockablePanel, _FloatingPanelWindow, QWidget, Shared "collapsible sections in a vertical scroll area" layout - used by the…, Launch controls plus everything that shows/drives the main aircraft's own…, Everything about the simulated targets, separate from the main aircraft's own…, A single section since EnvironmentPanel is already one cohesive form, just…, Diagnostic/lower-level tools, reached for occasionally rather than while… (+2 more)

### Community 52 - "LoggingPanel"
Cohesion: 0.19
Nodes (4): LoggingPanel, QGroupBox, Rebuilds the session combo's contents. MainWindow's _refresh_sessions feeds…, Explicitly selects session_id in the combo, if it's present - used right after…

### Community 53 - "build_quantized_mesh.py"
Cohesion: 0.05
Nodes (45): argparse, Az-El Mask technique, CesiumTerrainProvider layer.json Y-axis flip bug, FGAIAircraft direct per-frame position control mechanism, Self-hosted quantized-mesh terrain pipeline, STK Access model, architecture.md, EMITTER_REALISM_DESIGN.md (+37 more)

### Community 54 - "flightgear_launcher.py"
Cohesion: 0.13
Nodes (11): dataclasses, Central configuration for the FlightGear <-> Python link. These values must…, MainWindow._on_autopilot_connected, MainWindow._on_flightgear_launch_requested, Embeds FlightGear's own render window inside FlightCore, once…, discover_aircraft(), Launches FlightGear as a subprocess with FlightCore's connection flags already…, Scans <fg_root>/Aircraft/*/*-set.xml (mirroring how FlightGear's own launcher… (+3 more)

### Community 55 - "Cesium (CesiumJS)"
Cohesion: 0.17
Nodes (12): CesiumJS Chosen for 3D Rendering, Self-hosted Quantized-Mesh Terrain Pipeline, QWebEngineView + QWebChannel Embedding, SRTM/DTED Terrain Elevation Choice, Cesium (CesiumJS), DTED (Digital Terrain Elevation Data), Quantized Mesh (tile format), SRTM (Shuttle Radar Topography Mission) (+4 more)

### Community 56 - "._compute_sut_detection_probability"
Cohesion: 0.24
Nodes (8): Task 2: Aspect-dependent RCS presets, Task 3: Radar presets + the full detection computation, Cached per-preset radar-equation constant (fgcore.los.detection.…, Detection probability for one SUT-vs-emitter reading - None if either side…, Built-in aspect-dependent radar-cross-section (RCS) presets for the…, Linear interpolation between the two nearest table points for the given aspect…, rcs_at_aspect(), RcsPreset

### Community 57 - "Scene3DPanel"
Cohesion: 0.20
Nodes (9): _LoggingWebEnginePage, QWidget, Routes the embedded page's own JavaScript console output (errors included) into…, Scene3DPanel, QWebEnginePage, Gzip FNAME header incompatible with CesiumJS gunzip, Removed gzip compression and added no-cache QWebEngineProfile, baseLayer/ImageryLayer fix (removed deprecated imageryProvider ctor option) (+1 more)

### Community 58 - "Stage 1c: Real 3D Models (glTF, per-kind + custom import)"
Cohesion: 0.18
Nodes (9): Data model, Default models, Explicitly out of scope for this spec, `fgcore/models3d/model_manager.py` (new), Goal, Module layout (additions to the existing `scene3d`/`models3d` split), Stage 1c: Real 3D Models (glTF, per-kind + custom import), Storage (+1 more)

### Community 59 - "Connecting Workflow & Five-Tab Layout"
Cohesion: 0.05
Nodes (46): CesiumTerrainProvider Zoom-Pyramid Gotcha (--min-zoom must be 0), 3D Map Axis View-Snap Controls (X/Y/Z), CESIUM_BASE_URL Manual Override, CesiumJS Loaded from jsDelivr CDN, QWebChannel Integration (qrc qwebchannel.js), Self-Hosting CesiumJS (Deferred Follow-up), 3D Map Zoom Controls (+/-), 3D Map Battlespace View (Cesium) (+38 more)

### Community 60 - "model_manager.py"
Cohesion: 0.14
Nodes (15): Exception, ModelAssignmentDialog - lets the user, per Scene3DActorKind, see the current 3D…, Enum, Data types for Stage 1c's per-kind 3D model assignment. See…, InvalidModelError, Path, ModelManager - resolves which glTF model + scale each Scene3DActorKind uses…, Raised when a file offered for import isn't a usable glTF binary. (+7 more)

### Community 61 - "set_cell"
Cohesion: 0.20
Nodes (9): Task 8: Detection % column in the Emitters tab, Populates a live, at-a-glance list of every airborne emitter currently flying a…, Populates the Emitter Cross-Reference table - rebuilt by MainWindow every…, QColor, Black or white, whichever contrasts better against rgb - standard relative-…, Updates one cell in place instead of replacing its QTableWidgetItem every call…, readable_text_color(), set_cell() (+1 more)

### Community 62 - "simulate_fg.py"
Cohesion: 0.15
Nodes (12): Event, FlightGear Launch/Stop Controls, Live 2D Map (Web Mercator, offline tiles), fgcore/ Project Layout, SQLite Flight Logging & Export, Telemetry via FlightGear Generic Protocol over UDP, Dev-only stand-in for a running FlightGear instance. Sends fake Generic…, Drops IAC negotiation-reply bytes a well-behaved client sends back after our… (+4 more)

### Community 63 - "WaypointTargetDialog"
Cohesion: 0.22
Nodes (6): action(), QDialog, QDoubleSpinBox, WaypointTargetDialog - asks for the altitude/speed the SUT should fly to reach…, _spin(), WaypointTargetDialog

### Community 64 - "Weight-on-Wheels Too Noisy for Safe-to-Bank Decision - Real Crash"
Cohesion: 0.20
Nodes (11): _SUT_PATTERN_SAFE_AGL_FT = 100ft (fgcore/gui/main_window.py), MainWindow._set_active_target, MainWindow._waypoint_queue, Weight-on-Wheels Too Noisy for Safe-to-Bank Decision - Real Crash, Fly-To Never Engaged Speed Hold/Altitude Hold Bug, Session 43 - Original Ground-Spin Fix, Session 44 - Ground-Spin Fix Correction (Heading Bug Must Actively Disengage), Session 48 - Weight-on-Wheels Noisy Signal Crash (+3 more)

### Community 65 - "AddEmitterDialog"
Cohesion: 0.13
Nodes (12): STK GettingStarted UAV/ship/radar/satellite scenario, MainWindow._on_emitter_added, AddEmitterDialog, QDialog, QDoubleSpinBox, _spin(), MapMarker (mast_height_agl_m, range_km), Scene3DBridge.emitter_style_updated signal (+4 more)

### Community 66 - "ReplayTransportBar"
Cohesion: 0.22
Nodes (5): _format_hms(), QWidget, Enables/disables every control - nothing to play until a session's samples have…, Called every replay tick while playing (or after a seek/pause/ stop) to keep…, ReplayTransportBar

### Community 67 - "Session 36: SUT Patterns 'Going in Circles' - Wall-Clock Assumption Root Cause"
Cohesion: 0.22
Nodes (10): main_window.py _DEFAULT_PATTERN_PARAMS (removed, stale copy), WaypointAltitudeSpeedDialog (emitters_panel.py), DEFAULT_PATTERN_DIMENSIONS / DEFAULT_PATTERN_ALTITUDE_FT / DEFAULT_PATTERN_SPEED_KT (patterns_panel.py), MapPatternParamsDialog (patterns_panel.py), Bug: Two Copies of Default Pattern Dimensions Silently Drifted Apart, Bug: Pattern Progress Tied to Wall-Clock Time, Assumes Configured Speed, Bug: Pursuit Controller Cuts the Corner (Raw Odometry, No Path Feedback), Closed-Loop Turn-Rate-Limited Simulation (Standard-Rate 3 deg/s) (+2 more)

### Community 68 - "patterns_panel.py"
Cohesion: 0.10
Nodes (19): MapPatternParamsDialog, QDialog, Dedicated "Patterns" section for authoring the three preset airborne-emitter…, Lets "Fly Pattern Here" (map right-click) set pattern size without a trip to…, Just the size/shape fields (params still needs center_lat/lon merged in by the…, Shared in-place QTableWidgetItem update helper. Several live tables in this app…, 4-tab GUI reorganization (Flight/Aircraft/Emitters/System), Bug: embedded FlightGear view looked squeezed on resize (+11 more)

### Community 69 - "main_window.py"
Cohesion: 0.15
Nodes (18): Active Routes overview table, Session 13 precedent: push registered emitters on reconnect, Bug: emitter-only session discarded from replay, Bug: ghost state lost on disconnect, never resynced, Bug: re-enabling ghost toggle didn't show immediately, Bug: adding 2nd waypoint jumped Navigation target prematurely, Bug: replay extrapolated before first real sample, Bug: dashed target line survived marker removal (+10 more)

### Community 70 - "logger.py"
Cohesion: 0.16
Nodes (11): WAL Journal Mode (fgcore/flightlog/database.py connect()), Background SQLite writer for telemetry samples. Samples arrive at up to…, Persists the user's custom map background image (path + geographic bounds of…, Persists map markers (waypoints/destinations/ships/boats/emitters) to the same…, Bug: FlightLogger.flush() ignored emitter buffer size, MarkerStore Per-Call SQLite Connection Bug, logger.stop() Thread-Wait Return Value Discarded Bug, Flight Logger Writer Thread Unhandled-Exception Bug (+3 more)

### Community 71 - "AzElMask"
Cohesion: 0.17
Nodes (10): _emitter_lat_lon_height_m helper, One mask per marker_id, built once and cached forever - ground/ marine/ship…, MainWindow._update_los_readings, AzElMask, Minimum elevation angle to be visible at this azimuth, linearly interpolated…, A precomputed horizon mask for one fixed ground-based emitter: the minimum…, Scene3DBridge.access_updated signal, LOS Slice B scope: SUT-vs-emitter first, emitter-vs-emitter later (+2 more)

### Community 72 - "ReplayPanel"
Cohesion: 0.24
Nodes (3): QGroupBox, Restores the previously-selected session (if it's still in the new list) after…, ReplayPanel

### Community 75 - "Scene3DBridge"
Cohesion: 0.13
Nodes (16): Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting), Python↔JS bridge changes, Data flow, Explicitly out of scope for this spec, Goal, Module layout, Open questions (deferred to implementation), Scope decisions (from brainstorming) (+8 more)

### Community 76 - "TelemetrySample"
Cohesion: 0.09
Nodes (15): Named Constants With Cited Source Rule, Interface Contract Requirements (REQ-IF-*), Telemetry Interpretation Requirements (REQ-TLM-*), QGroupBox, TelemetryPanel, Telemetry sample model. FIELD_ORDER must match, in order, the <chunk> list in…, Standard coordinated-turn radius: R = V^2 / (g * tan(bank))., TelemetrySample (+7 more)

### Community 77 - ".engage_kap140_altitude"
Cohesion: 0.22
Nodes (5): action(), action(), Sets the heading bug and engages the KAP 140's HDG mode, if the connected…, Sets the altitude target and engages the KAP 140's ALT mode, if the connected…, Gets the KAP 140 panel from STBY (state 5) to ACTIVE (state 6) - every mode…

### Community 78 - "_update_sut_pattern_guidance (main_window.py)"
Cohesion: 0.13
Nodes (20): AutopilotController.set_axis_mode, _on_clear_target() (main_window.py), _on_sample (main_window.py), _update_sut_pattern_guidance (main_window.py), EmittersPanel.add_route_waypoint, _pattern_flight_path (Segment-based exact closed-form curve, session 22), Bug: Fly-To Kept Re-Commanding Bearing After Arrival, Causing Sustained Orbit, Bug: Frozen Heading Bug Target Still Commanding Bank on Ground (+12 more)

### Community 79 - "EnvironmentPanel"
Cohesion: 0.12
Nodes (9): _CloudLayerRow, EnvironmentPanel, QDoubleSpinBox, QHBoxLayout, QWidget, Fuel & Weather tab. Fuel: a plain on/off toggle (/sim/freeze/fuel, one of…, One row of the Clouds card - coverage + base altitude + thickness for a single…, _spin() (+1 more)

### Community 80 - "Session 4: aircraft icon + Fly To autopilot conflict fix"
Cohesion: 0.33
Nodes (6): engage_kap140_heading()/engage_kap140_altitude(), FlightGear kap140-dlg.xml, FlightGear kap140-proprules.xml, Bendix/King KAP 140 autopilot integration, Session 3: real FlightGear connectivity root-caused and fixed, Session 4: aircraft icon + Fly To autopilot conflict fix

### Community 81 - "controller.py"
Cohesion: 0.11
Nodes (19): datetime, _Command, compute_time_warp_seconds(), Autopilot control over FlightGear's telnet property-tree interface. Property…, Pure function of its inputs (mirrors build_launch_args's own "pure, so directly…, flightcore_emitters.nas, Airborne emitter cap raised from 8 to 32, Bug: clear_airborne_emitter never hid the model (+11 more)

### Community 83 - "waypoints_to_segments"
Cohesion: 0.25
Nodes (8): Nasal turn-anticipation FMS script (user reference), Builds the actual flight path (see fgcore/mapping/emitters.py's…, min_achievable_turn_radius_km(), Converts a plain hand-built waypoint list (Custom Waypoints card, or the…, Inverse of bank_to_turn_radius_km, evaluated AT max_bank_deg - "the tightest…, waypoints_to_segments(), _pattern_feasibility_note, Fillet custom waypoint corners with closed-form arcs instead of live anticipation

### Community 84 - "._on_pattern_start_requested"
Cohesion: 0.13
Nodes (10): _pattern_feasibility_note(), A waypoint placed via the map's right-click "Add Waypoint Here"…, A static/airborne/marine/ship emitter placed via the map's right-click "Add…, A pattern (or custom route) started from the Patterns tab -…, The main-aircraft equivalent of _on_pattern_start_requested above - pre-made…, The map's right-click "Fly Pattern Here" (MapView. contextMenuEvent) - "right-…, Returns a human-readable note (or "" if the pattern's fine) when segments'…, Unrealistic Configured Speed Pins Throttle, Crashes on Ground Roll (+2 more)

### Community 85 - "recover_cursor_from_embedded_window"
Cohesion: 0.29
Nodes (7): _get_window_thread_id(), Forwards keyboard focus to the embedded foreign window - Qt's own focus system…, Click-and-drag "look around" inside FlightGear's own 3D view is a standard…, recover_cursor_from_embedded_window(), set_window_focus(), Bug: Launch-Time Input Lockout (SetFocus Cross-Thread Restriction), Rationale: Win32 AttachThreadInput Needed for Cross-Thread Focus/Cursor Ops

### Community 86 - "._on_sample"
Cohesion: 0.15
Nodes (4): Right-click a marker on the map, choose "Remove" - see…, The dedicated "Stop SUT Pattern" button - also called on natural pattern…, Sets the target the Navigation panel tracks progress toward - and actually the…, Heading Bug mode is what actually makes a generic-autopilot aircraft turn - see…

### Community 87 - "AirborneEmitterControlDialog"
Cohesion: 0.11
Nodes (8): AirborneEmitterControlDialog, _PatternGeneratorDialog, QDialog, Prompts for altitude/speed at the moment a waypoint is added via the map's…, Manual position/heading/speed control plus a waypoint-route mode and a live…, Appends one row to the route table - the shared tail end of both the manual…, Small picker for the three preset patterns - each is just a dimension form that…, WaypointAltitudeSpeedDialog

### Community 88 - "._paint_pattern_previews"
Cohesion: 0.32
Nodes (4): QColor, Draws each active pattern's TRUE shape (a dense polyline from…, The color an airborne emitter's marker glyph/trail/pattern preview should paint…, Color for an emitter's dashed planned-pattern outline. Using the exact same RGB…

### Community 90 - "Session 54 Milestone 1 - Emitter Identity & Performance Fixes"
Cohesion: 0.33
Nodes (6): EXPORT_COLUMNS Trim (Removed wall_time/fuel/on_ground), _chased_emitter_marker_id (fgcore/gui/main_window.py), Chase-View Camera Lifecycle Bug (Removed-Emitter Slot), Emitters-Tab QTableWidgetItem-Per-Cell Performance Bug, Session 54 Milestone 1 - Emitter Identity & Performance Fixes, test_emitter_identity_and_chase_reset.py

### Community 91 - "ManageSessionsDialog"
Cohesion: 0.29
Nodes (4): ManageSessionsDialog, QDialog, sessions: (session_id, label, date_str) tuples - MainWindow builds these from…, The session_ids currently checked - used both by the real button click and…

### Community 93 - "FlightCore Exit Never Actually Stopped FlightGear Bug"
Cohesion: 0.33
Nodes (7): AutopilotController.stop() terminate() Fallback Hardening, MainWindow.closeEvent, FlightGearLauncher.force_stop() (kill() directly), FlightCore Exit Never Actually Stopped FlightGear Bug, Session 24 Orphan fgfs.exe Incident (Cited), Session 45 - FlightCore Exit Never Stopped FlightGear, test_exit_fixes.py

### Community 94 - ".set_airborne_emitter_position"
Cohesion: 0.29
Nodes (4): _airborne_emitter_path(), action(), Moves airborne emitter slot (0..AIRBORNE_EMITTER_SLOT_COUNT-1) to the given…, Parks a slot back at 0,0 (mid-ocean - the model's own range animation hides…

### Community 98 - "._on_autopilot_property_result"
Cohesion: 0.29
Nodes (3): See _EMITTER_SCRIPT_CHECK_PATH's own comment and _on_autopilot_connected's call…, See _ENGINE_RUNNING_CHECK_PATH's own comment - fires once,…, See _EMITTER_SCRIPT_SLOT_COUNT_PATH's own comment - warns when an OLDER copy of…

### Community 100 - "fgcore/protocol/flightcore_emitters.nas"
Cohesion: 0.15
Nodes (17): certification/requirements/BASELINE_REQUIREMENTS.md, certification/CODING_STANDARD.md, Declared External Interface Paths Rule, certification/PSAC.md, PSAC In-Scope Components (Section 1.1), TRACEABILITY.md, fgcore/protocol/flightcore_emitters.nas, fgcore/protocol/telemetry_protocol.xml (+9 more)

### Community 101 - ".__init__"
Cohesion: 0.18
Nodes (5): _ConnectionBar, Re-scans FG_ROOT/the custom aircraft folder for *-set.xml files and repopulates…, NavigationPanel, QGroupBox, Shows live progress toward whatever the aircraft is currently supposed to be…

### Community 102 - "Scene3DActorKind"
Cohesion: 0.24
Nodes (13): Task 1: `Scene3DActorKind` + `ModelAssignment` data types, Task 3: glTF validation + `ModelManager`, Task 6: `ModelAssignmentDialog`, Testing approach, UI/UX flow, ModelAssignment, The kinds of things the 3D view actually renders. Deliberately narrower than…, Scene3DActorKind (+5 more)

### Community 103 - "MapMarker"
Cohesion: 0.21
Nodes (5): Task 5: MapMarker + database schema for radar presets, MarkerStore, Path, Persists several markers' positions in one shared transaction - see…, MapMarker

### Community 104 - "emitters.py"
Cohesion: 0.11
Nodes (23): bisect, active_patterns is a list of {"marker_id", "name", "kind_label", "center_lat",…, compute_aoa_deg(), compute_emitter_cross_readings(), compute_emitter_readings(), compute_range_km(), format_cycle_duration(), pattern_cycle_status() (+15 more)

### Community 105 - "One-way Dependency Boundary Rule"
Cohesion: 0.40
Nodes (5): One-way Dependency Boundary Rule, fgcore/models3d/ module, fgcore/scene3d/ module, Scene3DBridge (essentials summary), Staged Build Plan (1a-2, essentials)

### Community 106 - "Session 21: Map-click waypoint building for emitters"
Cohesion: 0.40
Nodes (5): AirborneEmitterControlDialog, Chase-view-of-emitter investigation (shelved), Rationale: chase view shelved per user's 'or else dont do it', FlightGear stock Nasal/view.nas, Session 21: Map-click waypoint building for emitters

### Community 107 - "telnet_client.py"
Cohesion: 0.12
Nodes (19): contextlib, list_property_children(), list_children(), Minimal client for FlightGear's telnet property-tree interface. We deliberately…, _read_multiline(), progress/HOW_TO_USE.md, progress/INSTALL.md, progress/NOTES.md (+11 more)

### Community 109 - "Python Environment Setup (venv + requirements.txt)"
Cohesion: 0.40
Nodes (5): Python Environment Setup (venv + requirements.txt), openpyxl (Excel Export), PySide6 (GUI Framework), Excel Export Dependency (openpyxl), Qt/GUI Dependencies (PySide6, PySide6-Addons)

### Community 110 - "Emitter (placed threat/target object)"
Cohesion: 0.50
Nodes (4): Emitter (placed threat/target object), FGAIAircraft (glossary entry), glTF (3D model format), SUT (System Under Test)

### Community 112 - "Scene3DBridge.entity_updated signal"
Cohesion: 0.50
Nodes (4): Scene3DBridge.entity_updated signal, scene.js entity smoothing (manual lerp, ENTITY_SMOOTH_DURATION_MS), scene.js updateAxisTriadPosition, Manual wall-clock lerp chosen over Cesium SampledPositionProperty/viewer.clock

### Community 113 - "Memory"
Cohesion: 0.50
Nodes (3): npx, Memory, @modelcontextprotocol/server-memory

### Community 114 - "Graphify Knowledge Graph"
Cohesion: 0.67
Nodes (3): GRAPH_REPORT.md, Graphify Knowledge Graph, graphify-out/wiki/index.md

### Community 116 - "._apply_default_map_background"
Cohesion: 0.29
Nodes (4): _dir_has_content(), Path, Cheap "has this been fetched at all" check shared by every…, Picks whatever real map source is actually available, in priority order, with…

### Community 119 - "interpolate_recorded_trajectory"
Cohesion: 0.67
Nodes (3): angle_diff_deg, interpolate_recorded_trajectory, flightcore_emitters.nas

### Community 120 - "scene.js cameraViewCenter"
Cohesion: 0.67
Nodes (3): scene.js cameraViewCenter, scene.js currentTriadOrigin (replaced), scene.js snapCameraToAxis

### Community 125 - "PropertyTreePanel"
Cohesion: 0.19
Nodes (8): _child_path(), PropertyTreePanel, QWidget, Lazy-loading browser for FlightGear's live property tree (telnet `ls`), for…, (Re)builds just the root "/" node, collapsed with one placeholder child so it's…, PropertyNode, One line of an `ls` reply - a child of the path that was listed., QTreeWidgetItem

### Community 162 - "PatternsPanel"
Cohesion: 0.20
Nodes (5): PatternsPanel, QWidget, Three pattern cards (Circle/Racetrack/Figure-8) plus a live table of every…, provider is a zero-arg callable returning (lat, lon) or None - wired by…, Called once by MainWindow right after constructing both this panel and its…

### Community 165 - "UdpEmitterFeedSender"
Cohesion: 0.22
Nodes (5): Fast, fire-and-forget UDP position feed for airborne emitters. EXPERIMENTAL -…, One UDP socket, opened once and reused for this sender's whole lifetime -…, slots maps slot index -> (lat_deg, lon_deg, alt_ft, heading_deg, roll_deg,…, UdpEmitterFeedSender, socket

### Community 166 - "KAP140 stuck at panel state 4 without BARO press"
Cohesion: 0.25
Nodes (9): NOTES.md, Jaguar test aircraft (no KAP140), KAP140 stuck at panel state 4 without BARO press, kap140-proprules.xml, Unresolved: KAP140 state==state-old gate mystery, Session 17: KAP140 root-caused deeper; uncommanded spin found, Session 18: Fuel & Weather tab, world tiles committed, Finding: aircraft spinning independent of autopilot (c172p) (+1 more)

### Community 168 - "route_manager_panel.py"
Cohesion: 0.19
Nodes (12): fgcore/gui/widgets/performance_panel.py (removed session 12), Route Manager: drives FlightGear's own built-in route manager via its…, fgcore/perf/process_metrics.py, fgcore/perf/stats.py, FlightGear Aircraft/Generic/generic-autopilot.xml, FlightGear Aircraft/Jaguar/Systems/jaguar-base.xml, FlightGear Nasal/route_manager.nas, FlightCore Progress Log (+4 more)

### Community 171 - "compute_time_warp_seconds (controller.py)"
Cohesion: 0.33
Nodes (7): AutopilotController.set_time_of_day, compute_gmt_time_string (removed, controller.py), compute_time_warp_seconds (controller.py), environment_panel.py (Fuel & Weather tab), Bug: /sim/time/gmt Guess Was Wrong; Correct Property Is /sim/time/warp, Session 37: Auto Start Engine(s) Option; Morning/Noon/Evening/Night Presets (Original, Later Fixed), Session 40: Time of Day Presets Used Wrong FlightGear Property

### Community 172 - "Open Items and Assumptions Register (Section 7)"
Cohesion: 0.33
Nodes (6): Configuration Management Baseline (Section 6, 'Rev 0'), Open Items and Assumptions Register (Section 7), Relationship to the Certified Target (Section 2), Software Level (Working Assumption: Level C), Traceability Coverage Notes, Bulk 'Not Yet Verified' Status

## Ambiguous Edges - Review These
- `Python 3.12/3.14 PATH conflict (recurring environment issue)` → `zoomOutButton copy-paste bug (both buttons zoomed in)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to
- `Session 6 - Original Performance Tab (Removed Session 12, Cited)` → `Live Latency Readouts Feature (SUT + Per-Emitter)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: cites
- `test_session61_bugsweep.py / test_session61_bugsweep2.py` → `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to

## Knowledge Gaps
- **231 isolated node(s):** `npx`, `@modelcontextprotocol/server-memory`, `imageryProvider`, `viewer`, `INDIA_BOUNDS` (+226 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 881 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **41 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `Python 3.12/3.14 PATH conflict (recurring environment issue)` and `zoomOutButton copy-paste bug (both buttons zoomed in)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `Session 6 - Original Performance Tab (Removed Session 12, Cited)` and `Live Latency Readouts Feature (SUT + Per-Emitter)`?**
  _Edge tagged AMBIGUOUS (relation: cites) - confidence is low._
- **What is the exact relationship between `test_session61_bugsweep.py / test_session61_bugsweep2.py` and `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **Why does `MainWindow` connect `MainWindow` to `EmittersPanel`, `EmitterIdentityRegistry`, `ElevationGrid`, `initial_bearing_deg`, `AppSettingsStore`, `FlightGearLauncherPanel`, `AutopilotPanel`, `AutopilotController`, `._apply_replay_position`, `MapPanel`, `console_panel.py`, `FlightGearLauncher`, `._on_airborne_emitter_tick`, `RouteManagerPanel`, `PatternsPanel`, `._update_los_readings`, `UdpEmitterFeedSender`, `map_view.py`, `fetch_map_tiles.py`, `FlightLogger`, `ModelAssignmentDialog`, `FlightGearViewContainer`, `QWidget`, `LoggingPanel`, `._compute_sut_detection_probability`, `Scene3DPanel`, `Stage 1c: Real 3D Models (glTF, per-kind + custom import)`, `WaypointTargetDialog`, `ReplayTransportBar`, `patterns_panel.py`, `main_window.py`, `AzElMask`, `ReplayPanel`, `.closeEvent`, `._marker_name`, `Scene3DBridge`, `TelemetrySample`, `EnvironmentPanel`, `waypoints_to_segments`, `._on_pattern_start_requested`, `._on_sample`, `ManageSessionsDialog`, `._on_autopilot_property_result`, `CollapsibleSection`, `.__init__`, `Scene3DActorKind`, `MapMarker`, `._apply_default_map_background`, `PropertyTreePanel`?**
  _High betweenness centrality (0.185) - this node is a cross-community bridge._
- **Why does `MapView` connect `MapView` to `EmitterIdentityRegistry`, `pyside6_qtcore`, `MapMarker`, `._paint_tiles`, `map_view.py`, `QPainter`, `._to_latlon`, `._invalidate_static`, `MapPanel`, `._paint_pattern_previews`?**
  _High betweenness centrality (0.091) - this node is a cross-community bridge._
- **Why does `MapMarker` connect `MapMarker` to `EmittersPanel`, `main_window.py`, `._update_los_readings`, `MainWindow`, `AzElMask`, `emitters_panel.py`, `pyside6_qtcore`, `map_view.py`, `MapView`, `fetch_map_tiles.py`, `emitters.py`, `logger.py`, `._to_latlon`, `._invalidate_static`, `MapPanel`, `._compute_sut_detection_probability`, `Stage 1c: Real 3D Models (glTF, per-kind + custom import)`, `Radar Detection Engine — Design Spec`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._
- **Are the 48 inferred relationships involving `MainWindow` (e.g. with `Global Constraints` and `Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting)`) actually correct?**
  _`MainWindow` has 48 INFERRED edges - model-reasoned connections that need verification._