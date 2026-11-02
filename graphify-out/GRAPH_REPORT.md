# Graph Report - Flight Core V2  (2026-11-03)

## Corpus Check
- 125 files · ~12,849,055 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 10 file(s) not represented in the graph (top: .xml 3, (none) 2, .csv 1)

## Summary
- 2501 nodes · 4766 edges · 202 communities (153 shown, 49 thin omitted)
- Extraction: 85% EXTRACTED · 15% INFERRED · 0% AMBIGUOUS · INFERRED: 730 edges (avg confidence: 0.94)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `f74a1efb`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- database.py
- Session 28: Replay Promoted to Flight-Tab Toggle; Every Emitter Now Replays
- AirborneEmitterControlDialog
- Task 3: Wire the scope into MainWindow's dock/float pattern and 1Hz loop
- eoir.py
- pyside6_qtwidgets
- ElevationGrid
- MainWindow
- fetch_map_tiles.py
- PRD.md
- antenna_coverage
- .set_show_replay
- AppSettingsStore
- QPainter
- FlightGearLauncherPanel
- .__init__
- AutopilotPanel
- TelnetPropertyClient
- AutopilotController
- ._apply_replay_position
- MapView
- initial_bearing_deg
- console_panel.py
- MapPanel
- Traceability Matrix
- emitters.py
- FlightGearLauncher
- Global Constraints
- Radar Detection Engine — Design Spec
- Session 61 - Zoom-Out Floor Removed & Whole-Codebase Bug Sweep
- emitter_identity.py
- Session 28: Review of Sessions 25-28 Replay Fixes
- destination_point_deg
- RouteManagerPanel
- One-Way RWR Link Physics — Design Spec
- window_embed.py
- route_manager_panel.py
- EOIR (Electro-Optical/Infrared) Detection — Design Spec
- _on_pattern_fly_with_sut_requested (main_window.py)
- Global Constraints
- ScenarioSetupWindow
- ._to_latlon
- map_view.py
- action
- Global Constraints
- web_mercator.py
- FlightLogger
- ChainTracker
- FlightGearViewContainer
- marker_store.py
- ._tile_with_source_rect
- QWidget
- LoggingPanel
- fetch_srtm.py
- flightgear_launcher.py
- Cesium (CesiumJS)
- Gzip FNAME header incompatible with CesiumJS gunzip
- quantized_mesh_encoder
- Stage 1c: Real 3D Models (glTF, per-kind + custom import)
- Connecting Workflow & Five-Tab Layout
- hashlib
- set_cell
- simulate_fg.py
- exporters.py
- WaypointTargetDialog
- AddEmitterDialog
- ReplayTransportBar
- Session 38: Pure-Pursuit Corner-Cutting Root Cause Found via Closed-Loop Simulation
- patterns_panel.py
- main_window.py
- Session 21: Map-click waypoint building for emitters
- Self-hosted quantized-mesh terrain pipeline
- ReplayPanel
- flightcore_emitter_view.xml (fgcore/protocol/)
- ._on_marker_remove_requested
- Stage 2: Live Combined Visibility Surface
- TelemetrySample
- .engage_kap140_altitude
- _update_sut_pattern_guidance (main_window.py)
- EnvironmentPanel
- Session 11: DO-178C Level C foundation + repo placed under git
- controller.py
- logger.py
- MarkerKind
- ._on_airborne_emitter_tick
- recover_cursor_from_embedded_window
- bank_to_turn_radius_km
- project_onto_path_km
- ._paint_pattern_previews
- Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model
- PatternsPanel
- CoverageTracker
- pathlib
- FlightCore Exit Never Actually Stopped FlightGear Bug
- SUT Pattern Teleport + Start Marker — Design Spec
- EmittersPanel
- Bug: Sequential Blocking Telnet Round-Trips Exceed Nasal Interpolation Budget
- Session 60 - Pattern Color, Zoom Buttons, Pattern Start/Stop Logging
- load_major_airports
- CollapsibleSection
- telemetry.py
- .__init__
- ._update_los_readings
- MapMarker
- UdpTelemetryReceiver
- One-way Dependency Boundary Rule
- ._apply_default_map_background
- telnet_client.py
- scenario.py
- Python Environment Setup (venv + requirements.txt)
- Emitter (placed threat/target object)
- EmitterIdentityRegistry
- Scene3DBridge.entity_updated signal
- Memory
- Graphify Knowledge Graph
- map_panel.py
- Scenario Save/Load - Design Spec
- _CustomWaypointsCard
- _RadarCanvas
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
- .keyPressEvent
- ScenarioOptionsTree
- Optional One-Time Setup (Airport List & India Map Image)
- Install Prerequisites (FlightGear 2024.1+, Python 3.13+)
- Standalone .exe Build (PyInstaller, Not Yet Tested)
- Asset Generation Tools (Pillow, numpy for logo)
- Other Standard-Library Modules (queue, threading, csv, gzip, logging, math, time, itertools, urllib)
- sqlite3 for Flight Log/Map Storage
- Modal QMessageBox/QDialog Hangs Under Offscreen Testing
- Telnet Is Just a Plain TCP Socket
- Windows-only Constraint (window-embedding APIs)
- math
- min_achievable_turn_radius_km
- RwrScopePanel
- .reposition_aircraft
- NavigationPanel
- check_access_from_mask
- Session 54 Milestone 1 - Emitter Identity & Performance Fixes
- elevation_angle_deg
- _DecimatedTrail
- Task 8: `MainWindow` - accept an externally-built launcher/settings store, extract `set_app_mode`, add `auto_connect`
- Bug: _drain_pending fixed quiet-window race
- README.md
- SimulationStartDialog
- MapPatternParamsDialog
- Aircraft Antenna Array Geometry Implementation Plan
- flightgear_launcher_panel.py
- Open Items and Assumptions Register (Section 7)
- check_access_straight_line
- Scenario Setup Window - Design Spec
- _write_chain_log_excel
- Fast/Experimental UDP Emitter Position Feed
- fgcore/protocol/telemetry_protocol.xml
- fgcore/protocol/flightcore_emitters.nas
- MainWindow._on_airborne_emitter_tick
- ManageSessionsDialog
- .set_layer_tile_cache_dir
- .__init__
- prepare_offline_bundle.py
- Scene3DBridge.emitter_style_updated signal
- ._on_autopilot_property_result
- Chains (Multi-Hop Access) — Design Spec
- Live Latency Readouts Feature (SUT + Per-Emitter)
- export_elevation_grid.py
- Telnet Command Queue Serialization Bug (3-4s Latency Root Cause)
- flightcore_emitter_feed.xml
- ._embed_flightgear_render_window
- ConsolePanel
- .showEvent
- pyside6_qtwebchannel
- pyside6_qtwebenginecore
- pyside6_qtwebenginewidgets
- baseLayer/ImageryLayer fix (removed deprecated imageryProvider ctor option)
- shutil
- test_scene3d_no_js_errors.py
- test_scene3d_stage1b_bridge.py

## God Nodes (most connected - your core abstractions)
1. `MainWindow` - 226 edges
2. `MapView` - 113 edges
3. `MapPanel` - 54 edges
4. `AppSettingsStore` - 49 edges
5. `AutopilotController` - 45 edges
6. `MapMarker` - 43 edges
7. `EmittersPanel` - 40 edges
8. `ScenarioSetupWindow` - 39 edges
9. `MarkerKind` - 39 edges
10. `check_access_straight_line()` - 32 edges

## Surprising Connections (you probably didn't know these)
- `Nasal turn-anticipation FMS script (user reference)` --semantically_similar_to--> `waypoints_to_segments()`  [INFERRED] [semantically similar]
  progress/PROGRESS_LOG.md → fgcore/mapping/emitters.py
- `Goal` --references--> `_pattern_flight_path()`  [INFERRED]
  docs/superpowers/specs/2026-10-08-sut-pattern-teleport-design.md → fgcore/gui/main_window.py
- `Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting)` --references--> `MainWindow`  [INFERRED]
  docs/superpowers/plans/2026-09-25-stage-1c-custom-3d-models.md → fgcore/gui/main_window.py
- `Task 5: Real save-then-load round-trip verification` --references--> `MainWindow`  [INFERRED]
  docs/superpowers/plans/2026-10-18-scenario-save-load.md → fgcore/gui/main_window.py
- `Python↔JS bridge changes` --references--> `MainWindow`  [INFERRED]
  docs/superpowers/specs/2026-09-25-stage-1c-custom-3d-models-design.md → fgcore/gui/main_window.py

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

## Communities (202 total, 49 thin omitted)

### Community 0 - "database.py"
Cohesion: 0.10
Nodes (35): Connection, Task 3: glTF validation + `ModelManager`, clear_map_background(), delete_all_markers(), delete_marker(), delete_model_assignment(), delete_session(), delete_sessions_except_latest() (+27 more)

### Community 1 - "Session 28: Replay Promoted to Flight-Tab Toggle; Every Emitter Now Replays"
Cohesion: 0.13
Nodes (17): FlightLogger, FlightLogger.log_emitter_snapshot, MapView._paint_aircraft_icon (merged from _paint_aircraft + _paint_replay_position), MapView.set_replay_emitters / _paint_replay_emitters, Bug: Emitter Logging Throttle Only Logged 2 Points Bracketing an Idle Span, Bug: interpolate_recorded_trajectory Extrapolated Backward for Mid-Session Emitters, 8-Angle Code Review of Uncommitted Sessions 25-28 Diff, emitter_samples SQLite Table (fgcore/flightlog/database.py) (+9 more)

### Community 2 - "AirborneEmitterControlDialog"
Cohesion: 0.11
Nodes (8): AirborneEmitterControlDialog, _PatternGeneratorDialog, QDialog, Small picker for the three preset patterns - each is just a dimension form that…, Prompts for altitude/speed at the moment a waypoint is added via the map's…, Manual position/heading/speed control plus a waypoint-route mode and a live…, Appends one row to the route table - the shared tail end of both the manual…, WaypointAltitudeSpeedDialog

### Community 3 - "Task 3: Wire the scope into MainWindow's dock/float pattern and 1Hz loop"
Cohesion: 0.17
Nodes (6): Global Constraints, Known limitations carried from the spec (not this plan's job to resolve), RWR Scope Widget (B3) Implementation Plan, Task 1: Retain each detection's octant (`fgcore/gui/main_window.py`), Task 3: Wire the scope into MainWindow's dock/float pattern and 1Hz loop, The "Dock to Main Window" / "Pop Out" button on a _DockablePanel - reparents it…

### Community 4 - "eoir.py"
Cohesion: 0.14
Nodes (22): Global Constraints, Task 1: `fgcore/los/eoir_presets.py` + `sut_eoir_signature_preset_id` setting, Task 2: `fgcore/los/eoir.py` — the combined resolution + radiometric detection module, Task 5: SUT signature picker + "EOIR %" column + 1Hz wiring, Formulas, AddEmitterDialog - the map's right-click "Add Emitter" submenu used to ask only…, atmospheric_transmission(), check_eoir_detection() (+14 more)

### Community 5 - "pyside6_qtwidgets"
Cohesion: 0.12
Nodes (17): fgcore/gui/style.qss, A collapsible container: a clickable header that shows/hides an arbitrary body…, ManageSessionsDialog - lets the user permanently delete old flight-log sessions…, Session replay setup - pick a previously logged flight (fgcore/flightlog, the…, Compact media-player-style transport bar for session Replay, docked directly…, ScenarioOptionsTree - the setup window's left-hand panel: a categorized,…, Bug: duplicate GUI section titles, Bug: Refresh in one panel reset other panel's selection (+9 more)

### Community 6 - "ElevationGrid"
Cohesion: 0.17
Nodes (7): One mask per marker_id, built once and cached forever - ground/ marine/ship…, Delhi elevation grid (.npz), ElevationGrid, Path, ElevationGrid - loads a plain numpy elevation grid (.npz) exported offline by…, True if (lat, lon) falls inside this grid's real source data - callers must…, Nearest-neighbor ground height in meters. Silently clamps to the grid's own…

### Community 7 - "MainWindow"
Cohesion: 0.04
Nodes (8): MainWindow, QMainWindow, Builds and fully wires (but does not show) the Manage Sessions dialog - same…, Real per-command telnet round-trip time (AutopilotController. command_timed -…, A waypoint placed via the map's right-click "Add Waypoint Here"…, RwrScopePanel's range dropdown - persisted so the chosen scope range survives a…, View This Emitter (3rd Person)" - experimental, see…, Records every currently-placed emitter's position/heading/speed that's actually…

### Community 8 - "fetch_map_tiles.py"
Cohesion: 0.22
Nodes (10): lonlat_to_tile(), Which integer tile (x, y) a point falls in at an integer zoom level - used both…, Namespace, One-time offline tool: downloads a real satellite image covering India and…, main(), _parse_args(), One-time offline tool: downloads real high-resolution Web Mercator XYZ map…, _tiles_needed() (+2 more)

### Community 9 - "PRD.md"
Cohesion: 0.06
Nodes (33): AccessReading data model, One-way Dependency Direction (3D depends on core, not vice versa), Emitter Realism Fork — Decided (FGAIAircraft over per-emitter JSBSim), Known Open Fork: SUT-equivalent Emitter Telemetry, ModelAssignment dataclass, fgcore/scene3d + models3d Module Layout, Scene3DBridge (QObject), Staged Build Plan (1a-2, full) (+25 more)

### Community 10 - "antenna_coverage"
Cohesion: 0.16
Nodes (18): Global Constraints, Task 2: `intercept_range_km` preset field + `sut_radar_preset_id` setting, Task 3: `fgcore/los/rwr.py` — the one-way RWR detection module, Task 4: Wire RWR detection into the 1Hz LOS loop + "SUT RWR"/"Emitter RWR" columns, Task 5: SUT radar preset picker (Launcher panel), Testing approach, antenna_coverage(), _has_line_of_sight() (+10 more)

### Community 12 - "AppSettingsStore"
Cohesion: 0.07
Nodes (12): Task 9: `ScenarioSetupWindow`, Current map center (lat, lon) - used by ScenarioSetupWindow's "Start Scenario"…, AppSettingsStore, Path, The FlightGear model (relative to FG_ROOT, or an add-on aircraft's own…, Whether to pass --config=flightcore_emitter_view.xml when launching FlightGear…, Whether to add --generic=socket,in,...,flightcore_emitter_feed when launching…, Whether to add --prop:/sim/presets/running=true when launching FlightGear via… (+4 more)

### Community 13 - "QPainter"
Cohesion: 0.12
Nodes (11): QPointF, Draws whichever basemap layer is active (see set_map_layer) from its own on-…, One independent trail per airborne emitter - same fading-line technique as the…, Shared fading-line renderer behind _paint_trail/ _paint_emitter_trails - points…, Shared "rotated airplane glyph + halo + upright label" renderer behind…, The whole loaded session's path, drawn once at a uniform (non-fading) alpha -…, The non-SUT emitters that were present during the recorded session, not just…, Dynamic map legend listing every emitter's identity (grouped into one section… (+3 more)

### Community 15 - ".__init__"
Cohesion: 0.22
Nodes (7): _dimension_fields_for(), _PatternCard, QDoubleSpinBox, QGroupBox, Builds (key, label, spinbox) triples for kind from DIMENSION_FIELD_ SPECS, pre-…, One pattern kind's always-visible dimension form. dimension_fields is an…, _spin()

### Community 16 - "AutopilotPanel"
Cohesion: 0.08
Nodes (11): AutopilotPanel, _AxisModeRow, QGroupBox, QWidget, Loads a path (e.g. from PropertyTreePanel double-click) into the Custom…, Routes one polled telnet property value to the row that displays it., Routes an out-of-band mode engagement (Fly To / a SUT pattern, via lock_path -…, Reflects a heading-bug value set out-of-band (Fly To) in the Heading row's… (+3 more)

### Community 17 - "TelnetPropertyClient"
Cohesion: 0.15
Nodes (7): Lists path's direct children (FlightGear's `ls` command) - unlike get()/set(),…, Reads and discards whatever's waiting - used to eat FlightGear's welcome banner…, Like _drain_pending, but returns the decoded lines instead of discarding them -…, Remove/answer IAC negotiation sequences. Returns (clean_text_bytes,…, TelnetError, TelnetPropertyClient, RuntimeError

### Community 18 - "AutopilotController"
Cohesion: 0.09
Nodes (12): Task 3: `AutopilotController.set_full_freeze()`, AutopilotController, QObject, Sets only the heading bug, without touching the lock property. Aircraft with…, Engages one autopilot axis mode, or disengages that axis if mode_value is "".…, Drives FlightGear's Route Manager via its documented property command interface…, layers is up to CLOUD_LAYER_COUNT (coverage, elevation_ft, thickness_ft)…, time_of_day is one of TIME_OF_DAY_LOCAL_HOURS's keys ("morning"/… (+4 more)

### Community 19 - "._apply_replay_position"
Cohesion: 0.13
Nodes (8): Fetches session_id's telemetry AND emitter snapshots (read-only - never writes…, Updates the map/panel/transport-bar to show the main aircraft AND every…, True once a session is loaded with something to replay - either an aircraft…, The one place that actually moves the replay playhead - updates the display…, Pushes one replay ghost's position to FlightGear - key is either…, Tells FlightGear to park every currently-active replay ghost (the main…, Stop, unlike Pause, means "get out of replay mode entirely" - previously this…, Step back/forward a fixed increment (the transport bar's -10s/ +10s buttons) -…

### Community 20 - "MapView"
Cohesion: 0.05
Nodes (11): MapView, QWidget, Switches which of the three pre-fetched tile sets _paint_tiles reads from -…, Enables (or disables, if None) drawing the place-names/borders overlay…, Drops marker_id's trail entirely - called when that emitter's marker is…, Always-present, non-removable markers (e.g. bulk-loaded major airports) - see…, MainWindow calls this whenever its Live/Simulation mode toggle changes - purely…, Called once by MainWindow right after constructing both this view and its… (+3 more)

### Community 21 - "initial_bearing_deg"
Cohesion: 0.12
Nodes (20): PSAC In-Scope Components (Section 1.1), Task 7: Wire detection computation into the existing throttled LOS path, The pattern-start marker, Called from _on_sample every telemetry sample while self._sut_pattern is active…, The dedicated "Stop SUT Pattern" button - also called on natural pattern…, Sets the target the Navigation panel tracks progress toward - and actually the…, Heading Bug mode is what actually makes a generic-autopilot aircraft turn - see…, Aircraft antenna array geometry - see… (+12 more)

### Community 22 - "console_panel.py"
Cohesion: 0.11
Nodes (12): _LogRelay, QObject, _QtLogHandler, In-app console: shows Python logging output, uncaught exceptions, and anything…, Qt signal bridge: logging calls and stdout/stderr writes can happen on any…, Mirrors writes to the real stream (so a terminal, if any, still sees them) and…, Redirects stdout/stderr and the root logger here, and catches uncaught…, _StreamTee (+4 more)

### Community 23 - "MapPanel"
Cohesion: 0.07
Nodes (3): MapPanel, QWidget, MainWindow calls this once at startup with SCENARIOS_DIR (anchored to the repo…

### Community 24 - "Traceability Matrix"
Cohesion: 0.39
Nodes (8): Coding Standard Scope (In-Scope Algorithmic Modules), Traceability Tag Rule (Satisfies: REQ-ID), Software Life Cycle & Verification Strategy (Section 5), Emitter Range/AOA & Dead-Reckoning Requirements (REQ-EM-010..090), Navigation Math Requirements (REQ-NAV-*), Reverse-Documented Requirements Process, Traceability Matrix, Verified Emitter Requirements (Session 12-13 Batch)

### Community 25 - "emitters.py"
Cohesion: 0.09
Nodes (28): bisect, Integration points (this sub-project only), compute_emitter_cross_readings(), compute_emitter_readings(), compute_range_km(), CrossReading, EmitterReading, format_cycle_duration() (+20 more)

### Community 26 - "FlightGearLauncher"
Cohesion: 0.13
Nodes (6): Scenario Setup Window Implementation Plan, FlightGearLauncher, QObject, Thin QProcess wrapper - launch()/stop() plus a status_changed signal the GUI…, Called from MainWindow.closeEvent so that closing FlightCore's own window also…, ProcessError

### Community 27 - "Global Constraints"
Cohesion: 0.11
Nodes (32): Nasal turn-anticipation FMS script (user reference), Global Constraints, Task 1: `s_turn_flight_path()` + new pattern kinds in `scenario.py`'s allow-list, Task 2: Wire Standoff Orbit + S-Turn into the shared pattern dictionaries, generation branches, and the Patterns tab, Data model: the scenario file, New pattern math, S-Turn, Standoff Orbit (+24 more)

### Community 28 - "Radar Detection Engine — Design Spec"
Cohesion: 0.20
Nodes (8): Architecture, Data flow, Explicitly out of scope (this sub-project), Formulas (implemented in `detection.py`), Goal, New data model fields, Radar Detection Engine — Design Spec, Why these specific formulas (not invented ones)

### Community 29 - "Session 61 - Zoom-Out Floor Removed & Whole-Codebase Bug Sweep"
Cohesion: 0.11
Nodes (19): set_airborne_emitter_position (fgcore/autopilot/), _MIN_ZOOM constant (map_view.py), angle_diff_deg (fgcore/mapping/emitters.py), cross_track_and_along_track_km (fgcore/mapping/emitters.py), _read_line() (fgcore/network/telnet_client.py), UdpTelemetryWorker.run() (fgcore/network/), Antimeridian Longitude Interpolation Bug, cross_track_and_along_track_km Unguarded Division Fix (+11 more)

### Community 30 - "emitter_identity.py"
Cohesion: 0.24
Nodes (7): _color_for_index(), EmitterIdentity, Stable per-emitter visual identity, for every emitter kind. Each emitter gets a…, Idempotent: calling this again for a marker_id that already has an identity…, marker_id: the MapMarker.id this identity belongs to (stable for its lifetime -…, _scale(), heapq

### Community 31 - "Session 28: Review of Sessions 25-28 Replay Fixes"
Cohesion: 0.11
Nodes (19): HOW_TO_USE.md, Bug: ghost bookkeeping key discarded without real clear, Bug: emitter-only session discarded from replay, Bug: FlightLogger.flush() ignored emitter buffer size, Bug: no message that only 7 emitters get FlightGear ghosts, Bug: unguarded MarkerKind conversion in replay paint, Regression: Stop Logging no longer selects finished session, Cleanup: removed unused undecimated replay route list (+11 more)

### Community 32 - "destination_point_deg"
Cohesion: 0.11
Nodes (26): _update_sut_pattern_guidance (fgcore/gui/main_window.py), Only meaningful after exec() returns QDialog.Accepted., _arc_center_km(), _arc_position(), generate_circle_waypoints(), generate_figure8_waypoints(), generate_racetrack_waypoints(), leg_endpoint() (+18 more)

### Community 33 - "RouteManagerPanel"
Cohesion: 0.13
Nodes (5): QWidget, Called by MainWindow when the approach engages/disengages, including the…, Called by MainWindow when the route is auto-activated (e.g. right-click "Add…, Returns True if this path belonged to the route manager (so MainWindow knows…, RouteManagerPanel

### Community 34 - "One-Way RWR Link Physics — Design Spec"
Cohesion: 0.20
Nodes (9): Data flow, Goal, Known limitations (flagged now, not discovered live and patched later), New preset field: `intercept_range_km`, New SUT setting: `sut_radar_preset_id`, Non-goals (explicitly out of scope for this spec), One-Way RWR Link Physics — Design Spec, Radio horizon comes from the engine.py fix, not a new formula (+1 more)

### Community 35 - "window_embed.py"
Cohesion: 0.12
Nodes (18): ctypes, DaVinci Resolve-in-PyQt5 embedding prior art, _enumerate_top_level_windows(), find_flightgear_render_window(), _get_window_class_name(), _get_window_process_id(), Windows-only Win32 interop for embedding FlightGear's own render window inside…, Finds FlightGear's actual 3D render window among the (possibly several, e.g. a… (+10 more)

### Community 36 - "route_manager_panel.py"
Cohesion: 0.31
Nodes (8): fgcore/gui/widgets/performance_panel.py (removed session 12), Route Manager: drives FlightGear's own built-in route manager via its…, fgcore/perf/process_metrics.py, fgcore/perf/stats.py, FlightCore Progress Log, Session 12 increment 1: two-screen GUI overhaul, collapsible sidebar, Performance tab removed, Session 6 - Original Performance Tab (Removed Session 12, Cited), re

### Community 37 - "EOIR (Electro-Optical/Infrared) Detection — Design Spec"
Cohesion: 0.20
Nodes (9): Architecture, Data flow, EOIR (Electro-Optical/Infrared) Detection — Design Spec, Goal, Integration points (UI), Known limitations (flagged now, not discovered live and patched later), Non-goals (explicitly out of scope for this spec), Testing approach (+1 more)

### Community 38 - "_on_pattern_fly_with_sut_requested (main_window.py)"
Cohesion: 0.13
Nodes (18): AutopilotController.set_axis_mode, engage_kap140_altitude, _engage_fly_to_heading (main_window.py), _on_altitude_apply (main_window.py), _on_pattern_fly_with_sut_requested (main_window.py), _AxisModeRow.set_mode_selection, AutopilotPanel.set_mode_selection, Bug: Unconditional Speed Hold Stalls a Fast Already-Flying Aircraft (+10 more)

### Community 39 - "Global Constraints"
Cohesion: 0.20
Nodes (9): Explicitly out of scope (per the spec), Global Constraints, Stage 2: Live Combined Visibility Surface Implementation Plan, Task 1: Core LOS math + file wiring, Task 2: Grid construction + terrain height batch-fetch, Task 3: Per-frame cell-slice coverage update, Task 4: Ground overlay rendering, Task 5: Toggle button click handler (+1 more)

### Community 40 - "ScenarioSetupWindow"
Cohesion: 0.11
Nodes (12): Task 10: Wire `app.py` to show the setup window, add a reopen action to `MainWindow`, Re-shows the SAME ScenarioSetupWindow instance this MainWindow was opened from…, QMainWindow, Launches FlightGear through MainWindow._on_flightgear_launch_ requested, the…, Closes the in-flight probe connection. Returns whether one was open, so a probe…, FlightGear's telnet server is answering. Builds the app's one…, Stops the startup probe/readiness poll, if one is running, and closes any probe…, FlightGearLauncher.status_changed - display only (see __init__). The one other… (+4 more)

### Community 41 - "._to_latlon"
Cohesion: 0.14
Nodes (6): Shared by the drag-drop (dropEvent) and click-to-arm (mousePressEvent)…, The zoom level that fits b's Mercator pixel span into this widget's current…, The zoom-out floor: never zoom out past the point where whatever's actually on…, The zoom-in ceiling: never zoom in past the point where the active layer's own…, Zooms toward the widget's current center - shared by the +/- buttons;…, Adjusts _center_lat/_center_lon so that anchor_lat/anchor_lon keeps projecting…

### Community 42 - "map_view.py"
Cohesion: 0.12
Nodes (20): collections, contextMenuEvent() right-click menu, MarkerKind enum (emitter kinds), Custom-painted 2D map widget - either a real high-resolution world tile cache…, zoom_by()/set_locked()/fullscreen toggle, itertools, progress/HOW_TO_USE.md, Per-emitter flight trails feature (+12 more)

### Community 43 - "action"
Cohesion: 0.11
Nodes (6): action(), Switches FlightGear's active view to a chase view of airborne emitter slot -…, Switches back to the default view (0 - the aircraft's own main/ cockpit view,…, Couples the generic autopilot to the tuned ILS (NAV1 CDI Course for lateral,…, Tops off every fuel tank the aircraft actually has, to its own capacity - a…, Disables FlightGear's own weather interpolation/live-fetch when enabled, so the…

### Community 44 - "Global Constraints"
Cohesion: 0.15
Nodes (13): Explicitly out of scope (per the spec), Global Constraints, Radar Detection Engine Implementation Plan, Task 10: Documentation, Task 1: Exact detection-probability formulas, Task 4: AccessReading gains the detection_probability field, Task 6: SUT RCS preset settings, Task 9: Radar preset picker (emitter dialog) + SUT RCS preset picker (+5 more)

### Community 45 - "web_mercator.py"
Cohesion: 0.17
Nodes (12): lonlat_to_world_px(), meters_per_pixel(), Web Mercator projection + XYZ tile-index math - the same projection every…, Projects a lon/lat point to pixel coordinates in the "world image" at the given…, Inverse of lonlat_to_world_px., A tile's own geographic corners: (min_lon, min_lat, max_lon, max_lat) - used to…, Local ground resolution at a given latitude/zoom - Web Mercator's scale varies…, tile_bounds() (+4 more)

### Community 46 - "FlightLogger"
Cohesion: 0.14
Nodes (4): FlightLogger, QObject, entries: list of {"marker_id", "kind", "name", "lat", "lon", "altitude_ft",…, A pattern starting or stopping, for the SUT (marker_id=None) or a specific…

### Community 47 - "ChainTracker"
Cohesion: 0.14
Nodes (17): Global Constraints, Task 1: `ChainTracker` — the pure interval tracker, Task 2: Live readout + log table UI on the Emitters tab, Task 3: Wire `ChainTracker` into `MainWindow`'s 1Hz LOS loop, Task 4: Export the chain log to Excel/CSV, Architecture, MainWindow calls this immediately after Start/Stop/Reset and once per LOS check…, events is MainWindow's ChainTracker.all_events (closed history + whatever's… (+9 more)

### Community 48 - "FlightGearViewContainer"
Cohesion: 0.18
Nodes (6): FlightGearViewContainer, QWidget, Keeps the embedded foreign window's actual size in sync with this container's -…, Wraps FlightGear's real render window (found by…, Forwards keyboard focus to the embedded window - Qt's own focus system can't…, Called whenever this pane STOPS being the visible one (main_window.py's…

### Community 49 - "marker_store.py"
Cohesion: 0.25
Nodes (5): Persists the user's custom map background image (path + geographic bounds of…, Persists map markers (waypoints/destinations/ships/boats/emitters) to the same…, Persists small user-editable app settings (FlightGear's $FG_HOME path, needed…, json, os

### Community 50 - "._tile_with_source_rect"
Cohesion: 0.38
Nodes (4): Finds a pixmap to draw for (zoom, tile_x, tile_y) on the active layer, falling…, Shared by _load_tile_pixmap/_load_label_tile_pixmap - imagery and label overlay…, QPixmap, QRectF

### Community 51 - "QWidget"
Cohesion: 0.17
Nodes (9): Testing approach, _DockablePanel, QWidget, Shared "collapsible sections in a vertical scroll area" layout - used by the…, Launch controls plus everything that shows/drives the main aircraft's own…, Everything about the simulated targets, separate from the main aircraft's own…, A single section since EnvironmentPanel is already one cohesive form, just…, Diagnostic/lower-level tools, reached for occasionally rather than while… (+1 more)

### Community 52 - "LoggingPanel"
Cohesion: 0.19
Nodes (4): LoggingPanel, QGroupBox, Rebuilds the session combo's contents. MainWindow's _refresh_sessions feeds…, Explicitly selects session_id in the combo, if it's present - used right after…

### Community 53 - "fetch_srtm.py"
Cohesion: 0.25
Nodes (8): fetch_srtm_geotiff(), main(), Crops a lat/lon bounding box out of OpenTopography's public SRTM_GL1 mirror…, Writes a GeoTIFF crop of the given WGS84 bounding box to out_path - downsampled…, rasterio_enums, rasterio_transform, rasterio_warp, rasterio_windows

### Community 54 - "flightgear_launcher.py"
Cohesion: 0.16
Nodes (11): ConnectionSettings, MainWindow._on_autopilot_connected, MainWindow._on_flightgear_launch_requested, Embeds FlightGear's own render window inside FlightCore, once…, build_launch_args(), discover_aircraft(), Launches FlightGear as a subprocess with FlightCore's connection flags already…, Builds fgfs.exe's argument list - a pure function of its inputs, so it's… (+3 more)

### Community 55 - "Cesium (CesiumJS)"
Cohesion: 0.17
Nodes (12): CesiumJS Chosen for 3D Rendering, Self-hosted Quantized-Mesh Terrain Pipeline, QWebEngineView + QWebChannel Embedding, SRTM/DTED Terrain Elevation Choice, Cesium (CesiumJS), DTED (Digital Terrain Elevation Data), Quantized Mesh (tile format), SRTM (Shuttle Radar Topography Mission) (+4 more)

### Community 58 - "Stage 1c: Real 3D Models (glTF, per-kind + custom import)"
Cohesion: 0.15
Nodes (13): Data model, Default models, Explicitly out of scope for this spec, `fgcore/models3d/model_manager.py` (new), Goal, Module layout (additions to the existing `scene3d`/`models3d` split), Python↔JS bridge changes, Stage 1c: Real 3D Models (glTF, per-kind + custom import) (+5 more)

### Community 59 - "Connecting Workflow & Five-Tab Layout"
Cohesion: 0.06
Nodes (41): 3D Map Battlespace View (Cesium), Autopilot Panel (Heading/Altitude/Speed), Connecting Workflow & Five-Tab Layout, Emitters Tab (Setup, Table, Control Dialog, Fast Feed, Chase View), Fuel & Weather Tab, Known Limitations, 3D Line-of-Sight Lines (SUT-vs-Emitter & Emitter-vs-Emitter), 2D Map Features (Imagery, Labels, Right-Click Menu) (+33 more)

### Community 61 - "set_cell"
Cohesion: 0.15
Nodes (12): Task 8: Detection % column in the Emitters tab, Populates a live, at-a-glance list of every airborne emitter currently flying a…, Populates the Emitter Cross-Reference table - rebuilt by MainWindow every…, QColor, Shared in-place QTableWidgetItem update helper. Several live tables in this app…, Black or white, whichever contrasts better against rgb - standard relative-…, Updates one cell in place instead of replacing its QTableWidgetItem every call…, readable_text_color() (+4 more)

### Community 62 - "simulate_fg.py"
Cohesion: 0.20
Nodes (11): Event, Bug: embedded FlightGear view looked squeezed on resize, Bug: map's initial auto-fit zoom could lock wrong, Data Logging 'delay' investigated - by design, not a bug, Session 13 (cont.): Real live GUI review against simulator, Dev-only stand-in for a running FlightGear instance. Sends fake Generic…, Drops IAC negotiation-reply bytes a well-behaved client sends back after our…, run_fake_telnet_server() (+3 more)

### Community 63 - "exporters.py"
Cohesion: 0.18
Nodes (26): connect(), Path, _autosize_columns(), _emitter_rows_for_session(), export_csv(), export_excel(), export_text(), ExportResult (+18 more)

### Community 64 - "WaypointTargetDialog"
Cohesion: 0.10
Nodes (17): UI/UX flow, _SUT_PATTERN_SAFE_AGL_FT = 100ft (fgcore/gui/main_window.py), MainWindow._set_active_target, MainWindow._waypoint_queue, QDialog, QDoubleSpinBox, WaypointTargetDialog - asks for the altitude/speed the SUT should fly to reach…, _spin() (+9 more)

### Community 65 - "AddEmitterDialog"
Cohesion: 0.10
Nodes (18): Explicitly out of scope (per the spec), Global Constraints, Stage 1c: Real 3D Models Implementation Plan, Task 1: `Scene3DActorKind` + `ModelAssignment` data types, Task 2: `model_assignments` table + database.py CRUD functions, Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting), Task 5: Bundled default model asset, Task 6: `ModelAssignmentDialog` (+10 more)

### Community 66 - "ReplayTransportBar"
Cohesion: 0.22
Nodes (5): _format_hms(), QWidget, Enables/disables every control - nothing to play until a session's samples have…, Called every replay tick while playing (or after a seek/pause/ stop) to keep…, ReplayTransportBar

### Community 67 - "Session 38: Pure-Pursuit Corner-Cutting Root Cause Found via Closed-Loop Simulation"
Cohesion: 0.16
Nodes (14): main_window.py _DEFAULT_PATTERN_PARAMS (removed, stale copy), WaypointAltitudeSpeedDialog (emitters_panel.py), DEFAULT_PATTERN_DIMENSIONS / DEFAULT_PATTERN_ALTITUDE_FT / DEFAULT_PATTERN_SPEED_KT (patterns_panel.py), MapPatternParamsDialog (patterns_panel.py), Bug: Two Copies of Default Pattern Dimensions Silently Drifted Apart, Bug: Pattern Progress Tied to Wall-Clock Time, Assumes Configured Speed, Bug: Pursuit Controller Cuts the Corner (Raw Odometry, No Path Feedback), Closed-Loop Turn-Rate-Limited Simulation (Standard-Rate 3 deg/s) (+6 more)

### Community 68 - "patterns_panel.py"
Cohesion: 0.29
Nodes (7): Dedicated "Patterns" section for authoring the three preset airborne-emitter…, 4-tab GUI reorganization (Flight/Aircraft/Emitters/System), Bug: main aircraft (SUT) never actually flew to a waypoint, Custom Waypoints card (_CustomWaypointsCard), Emitter-to-emitter cross-reference table, Right-click 'Fly Pattern Here' map context menu, Session 16: SUT Fly-To fix, patterns, GUI reorg, emitter visibility

### Community 69 - "main_window.py"
Cohesion: 0.08
Nodes (33): certification/requirements/BASELINE_REQUIREMENTS.md, dataclasses, Central configuration for the FlightGear <-> Python link. These values must…, AirborneEmitterControlDialog, Live table of every emitter (static/airborne/marine/ship) added via the map's…, RwrScopePanel - a circular, plan-position radar-style scope centered on the…, Live, in-memory interval tracker for the Chains (multi-hop access) stat - see…, advance_airborne_position() (+25 more)

### Community 70 - "Session 21: Map-click waypoint building for emitters"
Cohesion: 0.40
Nodes (5): AirborneEmitterControlDialog, Chase-view-of-emitter investigation (shelved), Rationale: chase view shelved per user's 'or else dont do it', FlightGear stock Nasal/view.nas, Session 21: Map-click waypoint building for emitters

### Community 71 - "Self-hosted quantized-mesh terrain pipeline"
Cohesion: 0.20
Nodes (11): Az-El Mask technique, CesiumTerrainProvider layer.json Y-axis flip bug, FGAIAircraft direct per-frame position control mechanism, Self-hosted quantized-mesh terrain pipeline, STK Access model, architecture.md, EMITTER_REALISM_DESIGN.md, EXPLAINER.md (+3 more)

### Community 72 - "ReplayPanel"
Cohesion: 0.24
Nodes (3): QGroupBox, Restores the previously-selected session (if it's still in the new list) after…, ReplayPanel

### Community 73 - "flightcore_emitter_view.xml (fgcore/protocol/)"
Cohesion: 0.33
Nodes (6): flightcore_emitter_view.xml (fgcore/protocol/), telemetry_protocol.xml (fgcore/protocol/), Chase View Malformed XML Comment Bug (Double-Hyphen), Session 58 - Chase View Malformed XML Comment Bug, test_protocol_xml_well_formed.py, XML Double-Hyphen-in-Comment Rule (SimGear Strict Parser)

### Community 74 - "._on_marker_remove_requested"
Cohesion: 0.20
Nodes (5): Task 7: Wire `MainWindow` (ModelManager instance, "Models..." button, dialog open flow), A real gap this sub-project has to close first, Small shared lookup for pattern-event logging (database.py's…, Right-click a marker on the map, choose "Remove" - see…, Clear All Emitter Patterns" button - stops every currently-pattern-following…

### Community 75 - "Stage 2: Live Combined Visibility Surface"
Cohesion: 0.18
Nodes (10): Data flow, Explicitly out of scope for this spec, Goal, Mechanism (revised 2026-09-27, twice, after empirical API testing), Module layout, Open questions (deferred to implementation), Scope decisions (from brainstorming), Stage 2: Live Combined Visibility Surface (+2 more)

### Community 76 - "TelemetrySample"
Cohesion: 0.36
Nodes (3): QGroupBox, TelemetryPanel, TelemetrySample

### Community 77 - ".engage_kap140_altitude"
Cohesion: 0.22
Nodes (5): action(), action(), Sets the heading bug and engages the KAP 140's HDG mode, if the connected…, Sets the altitude target and engages the KAP 140's ALT mode, if the connected…, Gets the KAP 140 panel from STBY (state 5) to ACTIVE (state 6) - every mode…

### Community 78 - "_update_sut_pattern_guidance (main_window.py)"
Cohesion: 0.13
Nodes (19): _on_clear_target() (main_window.py), _on_sample (main_window.py), _update_sut_pattern_guidance (main_window.py), EmittersPanel.add_route_waypoint, _pattern_flight_path (Segment-based exact closed-form curve, session 22), Bug: Fly-To Kept Re-Commanding Bearing After Arrival, Causing Sustained Orbit, Bug: Frozen Heading Bug Target Still Commanding Bank on Ground, Bug: Heading Bug Steers by Banking, Meaningless on Ground (Runaway Turn) (+11 more)

### Community 79 - "EnvironmentPanel"
Cohesion: 0.08
Nodes (19): _CloudLayerRow, EnvironmentPanel, QDoubleSpinBox, QHBoxLayout, QWidget, Fuel & Weather tab. Fuel: a plain on/off toggle (/sim/freeze/fuel, one of…, One row of the Clouds card - coverage + base altitude + thickness for a single…, _spin() (+11 more)

### Community 80 - "Session 11: DO-178C Level C foundation + repo placed under git"
Cohesion: 0.22
Nodes (10): certification/CODING_STANDARD.md, certification/PSAC.md, TRACEABILITY.md, FlightGear Aircraft/Generic/generic-autopilot.xml, FlightGear Aircraft/Jaguar/Systems/jaguar-base.xml, FlightGear Nasal/route_manager.nas, DO-178C Level C ground-tooling scope decision, Session 11: DO-178C Level C foundation + repo placed under git (+2 more)

### Community 81 - "controller.py"
Cohesion: 0.11
Nodes (19): Static Analyzability & Determinism Rules, datetime, _Command, compute_time_warp_seconds(), Autopilot control over FlightGear's telnet property-tree interface. Property…, Pure function of its inputs (mirrors build_launch_args's own "pure, so directly…, flightcore_emitters.nas, Airborne emitter cap raised from 8 to 32 (+11 more)

### Community 82 - "logger.py"
Cohesion: 0.22
Nodes (9): WAL Journal Mode (fgcore/flightlog/database.py connect()), Background SQLite writer for telemetry samples. Samples arrive at up to…, MarkerStore Per-Call SQLite Connection Bug, Double start_session Silent-Abandon Bug, logger.stop() Thread-Wait Return Value Discarded Bug, Flight Logger Writer Thread Unhandled-Exception Bug, Session 56 - Telnet Batching & MarkerStore Connection Fix, test_telnet_batching_latency.py / test_telnet_batch_correctness.py (+1 more)

### Community 83 - "MarkerKind"
Cohesion: 0.14
Nodes (12): Final Notes, Global Constraints, Scenario Save/Load Implementation Plan, Task 1: Scenario data model, validation, and file I/O (pure Python), Task 5: Real save-then-load round-trip verification, Load flow, Testing approach, Enum (+4 more)

### Community 84 - "._on_airborne_emitter_tick"
Cohesion: 0.12
Nodes (20): MainWindow._on_airborne_emitter_edited, MainWindow._on_airborne_route_stop, A route/pattern-following emitter (state["segments"] set) evaluates its exact…, Straight-line distance from the emitter's current position to the end of its…, _segment_remaining_distance_km(), compute_bank_deg(), compute_pitch_deg(), How long segment takes to fly at speed_kt, in seconds. speed_kt <= 0 returns… (+12 more)

### Community 85 - "recover_cursor_from_embedded_window"
Cohesion: 0.29
Nodes (7): _get_window_thread_id(), Forwards keyboard focus to the embedded foreign window - Qt's own focus system…, Click-and-drag "look around" inside FlightGear's own 3D view is a standard…, recover_cursor_from_embedded_window(), set_window_focus(), Bug: Vanishing Cursor After Embedded-Window Look-Around Drag, Rationale: Win32 AttachThreadInput Needed for Cross-Thread Focus/Cursor Ops

### Community 86 - "bank_to_turn_radius_km"
Cohesion: 0.27
Nodes (8): rwr_cell_text(), airborne_state maps marker id -> {"altitude_ft", "heading_deg", "speed_kt"}…, bank_to_turn_radius_ft(), bank_to_turn_radius_km(), _bank_to_turn_radius_m(), Shared core of bank_to_turn_radius_km/_ft below - inverse of compute_bank_deg's…, bank_to_turn_radius, in kilometers - see _bank_to_turn_radius_m., bank_to_turn_radius, in feet - see _bank_to_turn_radius_m. A separate function…

### Community 87 - "project_onto_path_km"
Cohesion: 0.14
Nodes (18): _closest_point_on_arc_km(), _closest_point_on_segment_km(), project_onto_path_km(), project_onto_path_tracked_km(), _segment_start(), A straight leg's own distance_km, or an arc's arc length (radius * angle-in-…, Companion to cross_track_and_along_track_km for an ARC segment (that function…, Returns (progress_km, cross_track_km): progress_km is the arc-length distance… (+10 more)

### Community 88 - "._paint_pattern_previews"
Cohesion: 0.24
Nodes (5): QColor, Draws each active pattern's TRUE shape (a dense polyline from…, A small flag glyph at the SUT pattern's own fixed start point - distinct from…, The color an airborne emitter's marker glyph/trail/pattern preview should paint…, Color for an emitter's dashed planned-pattern outline. Using the exact same RGB…

### Community 89 - "Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model"
Cohesion: 0.16
Nodes (15): AutopilotController.view_airborne_emitter(slot), _apply_default_map_background() (main_window.py), build_launch_args, flightcore_emitters.nas (Nasal companion script), Experimental Airborne-Emitter Chase View (type="lookat" View 101), Bug: Clear Map Only Reset Custom Image, Never Restored Tile Cache, Bug: Emitter Shows on Map but Never in FlightGear (Missing/Stale Nasal Install), Bug: Raised Slot Count Not Picked Up Without Script Reinstall + Restart (+7 more)

### Community 90 - "PatternsPanel"
Cohesion: 0.17
Nodes (6): PatternsPanel, QWidget, Three pattern cards (Circle/Racetrack/Figure-8) plus a live table of every…, provider is a zero-arg callable returning (lat, lon) or None - wired by…, Called once by MainWindow right after constructing both this panel and its…, active_patterns is a list of {"marker_id", "name", "kind_label", "center_lat",…

### Community 91 - "CoverageTracker"
Cohesion: 0.10
Nodes (15): Coverage Figures of Merit Implementation Plan, Global Constraints, Task 1: `CoverageTracker` — the pure accumulator, Task 2: Start/Stop/Reset UI on the Emitters tab, Architecture, Coverage Figures of Merit — Design Spec, Data model, Goal (+7 more)

### Community 92 - "pathlib"
Cohesion: 0.13
Nodes (16): csv, main(), ScenarioSetupWindow - shown at app startup instead of going straight to…, Loads the bundled major-airports list for use as preloaded map markers when…, gzip, Entry point: launches FlightCore. See README.md for how to launch FlightGear…, pathlib, Session 1: initial feature build-out (+8 more)

### Community 93 - "FlightCore Exit Never Actually Stopped FlightGear Bug"
Cohesion: 0.33
Nodes (7): AutopilotController.stop() terminate() Fallback Hardening, MainWindow.closeEvent, FlightGearLauncher.force_stop() (kill() directly), FlightCore Exit Never Actually Stopped FlightGear Bug, Session 24 Orphan fgfs.exe Incident (Cited), Session 45 - FlightCore Exit Never Stopped FlightGear, test_exit_fixes.py

### Community 94 - "SUT Pattern Teleport + Start Marker — Design Spec"
Cohesion: 0.12
Nodes (12): Architecture, Data model, Goal, Known limitations (flagged now, not discovered live and patched later), Non-goals, Reposition mechanism (`fgcore/autopilot/controller.py`), SUT Pattern Teleport + Start Marker — Design Spec, _airborne_emitter_path() (+4 more)

### Community 95 - "EmittersPanel"
Cohesion: 0.09
Nodes (9): EmittersPanel, QWidget, Opens marker's live control dialog, or raises it if already open - shared by…, Public entry point for opening/raising marker_id's live control dialog from…, marker_id -> name for every currently-placed airborne emitter, regardless of…, Appends (lat, lon) to marker_id's control dialog route table, opening (or…, Closes the live control dialog for marker_id if one's open - called when that…, No-ops if no control dialog is currently open for marker_id - called… (+1 more)

### Community 96 - "Bug: Sequential Blocking Telnet Round-Trips Exceed Nasal Interpolation Budget"
Cohesion: 0.33
Nodes (6): AutopilotController.set_airborne_emitter_position, clear_airborne_emitter (invalidates per-slot memo), Bug: Sequential Blocking Telnet Round-Trips Exceed Nasal Interpolation Budget, _last_sent_emitter_state (per-slot memoization of last sent fields), orientation/roll-deg property (per-emitter, telnet-pushed), Session 34: Emitter 'Start Stop Start Stop' Stutter Root-Caused and Fixed

### Community 97 - "Session 60 - Pattern Color, Zoom Buttons, Pattern Start/Stop Logging"
Cohesion: 0.22
Nodes (9): pattern_events table (fgcore/flightlog/database.py), FlightLogger.log_pattern_event() (fgcore/flightlog/logger.py), _pattern_preview_color() (map_view.py), Pattern Preview Same Color As Own Trail Bug, Emitters-Tab Pattern Column (Live Status), Pattern Start/Stop Durable Log Feature, Per-Emitter Excel/CSV/Text Export Split, Session 60 - Pattern Color, Zoom Buttons, Pattern Start/Stop Logging (+1 more)

### Community 98 - "load_major_airports"
Cohesion: 0.19
Nodes (12): MainWindow._refresh_markers(), _load_cached_pixmap (unified imagery/label tile loader), MapView._marker_at, MapView.set_reference_markers() / self._reference_markers, load_major_airports(), Bug: Bundled Airport Markers Shadow User Markers in Hit-Testing, Bug: 120-Row Airport List Concatenated Into a 4x/sec Hot-Path Refresh, Bug: Airports Always Painted Last, Hiding Coincident User Markers (+4 more)

### Community 100 - "telemetry.py"
Cohesion: 0.29
Nodes (6): Named Constants With Cited Source Rule, Interface Contract Requirements (REQ-IF-*), Telemetry Interpretation Requirements (REQ-TLM-*), Telemetry sample model. FIELD_ORDER must match, in order, the <chunk> list in…, Standard coordinated-turn radius: R = V^2 / (g * tan(bank))., _turn_radius_ft()

### Community 101 - ".__init__"
Cohesion: 0.10
Nodes (7): _ConnectionBar, _FloatingPanelWindow, _FloatingWindowTitleBar, Re-scans FG_ROOT/the custom aircraft folder for *-set.xml files and repopulates…, Custom-drawn title bar for _FloatingPanelWindow - provides the drag-to-move…, Ordinary top-level window that hosts one _DockablePanel while it's undocked - a…, QVBoxLayout

### Community 102 - "._update_los_readings"
Cohesion: 0.18
Nodes (14): Final Notes for Whoever Executes This Plan, Task 3: Wire `CoverageTracker` into `MainWindow`'s 1Hz LOS loop, Chains (Multi-Hop Access) Implementation Plan, Final Notes for Whoever Executes This Plan, Integration points (UI), Semantics (accumulation, timing, pause/resume), Integration points (UI), Semantics (+6 more)

### Community 103 - "MapMarker"
Cohesion: 0.18
Nodes (8): Task 5: MapMarker + database schema for radar presets, Task 3: Data model + persistence — `MapMarker.eoir_sensor_preset_id`, insert_marker(), (lat, lon, absolute height in meters) for an emitter marker - shared by both…, MarkerStore, Path, Persists several markers' positions in one shared transaction - see…, MapMarker

### Community 104 - "UdpTelemetryReceiver"
Cohesion: 0.24
Nodes (4): QObject, Owns the worker + QThread lifecycle; this is what the GUI talks to., UdpTelemetryReceiver, UdpTelemetryWorker

### Community 105 - "One-way Dependency Boundary Rule"
Cohesion: 0.40
Nodes (5): One-way Dependency Boundary Rule, fgcore/models3d/ module, fgcore/scene3d/ module, Scene3DBridge (essentials summary), Staged Build Plan (1a-2, essentials)

### Community 106 - "._apply_default_map_background"
Cohesion: 0.29
Nodes (4): _dir_has_content(), Path, Cheap "has this been fetched at all" check shared by every…, Picks whatever real map source is actually available, in priority order, with…

### Community 107 - "telnet_client.py"
Cohesion: 0.10
Nodes (20): contextlib, list_property_children(), list_children(), Minimal client for FlightGear's telnet property-tree interface. We deliberately…, _read_multiline(), Fast, fire-and-forget UDP position feed for airborne emitters. EXPERIMENTAL -…, UDP receiver for FlightGear's Generic Protocol telemetry stream. Runs as a…, progress/INSTALL.md (+12 more)

### Community 108 - "scenario.py"
Cohesion: 0.17
Nodes (18): Task 2: Route-intent extraction from live airborne-emitter state, Task 3: Save Scenario - UI button and MainWindow wiring, Task 4: Load Scenario - validate first, then drive live entry points, build_scenario_dict(), load_scenario_file(), Scenario save/load: a scenario is a named, reloadable snapshot of the map's…, Raises json.JSONDecodeError on malformed JSON, OSError if the file can't be…, Reads one airborne emitter's live _airborne_emitter_state entry… (+10 more)

### Community 109 - "Python Environment Setup (venv + requirements.txt)"
Cohesion: 0.40
Nodes (5): Python Environment Setup (venv + requirements.txt), openpyxl (Excel Export), PySide6 (GUI Framework), Excel Export Dependency (openpyxl), Qt/GUI Dependencies (PySide6, PySide6-Addons)

### Community 110 - "Emitter (placed threat/target object)"
Cohesion: 0.50
Nodes (4): Emitter (placed threat/target object), FGAIAircraft (glossary entry), glTF (3D model format), SUT (System Under Test)

### Community 111 - "EmitterIdentityRegistry"
Cohesion: 0.12
Nodes (10): Called once by MainWindow right after constructing both this panel and its…, ObjectBrowserPanel, QTreeWidgetItem, QWidget, ObjectBrowserPanel - a live tree of everything currently placed on the map (the…, Rebuilds the whole tree from scratch - called from the same places…, EmitterIdentityRegistry, One authoritative marker_id -> EmitterIdentity mapping - see this module's own… (+2 more)

### Community 112 - "Scene3DBridge.entity_updated signal"
Cohesion: 0.50
Nodes (4): Scene3DBridge.entity_updated signal, scene.js entity smoothing (manual lerp, ENTITY_SMOOTH_DURATION_MS), scene.js updateAxisTriadPosition, Manual wall-clock lerp chosen over Cesium SampledPositionProperty/viewer.clock

### Community 113 - "Memory"
Cohesion: 0.50
Nodes (3): npx, Memory, @modelcontextprotocol/server-memory

### Community 114 - "Graphify Knowledge Graph"
Cohesion: 0.67
Nodes (3): GRAPH_REPORT.md, Graphify Knowledge Graph, graphify-out/wiki/index.md

### Community 115 - "map_panel.py"
Cohesion: 0.17
Nodes (12): _MapBoundsDialog, QDialog, Asks for the geographic coordinates of a loaded image's edges., _geo_key_value(), _parse(), Reads a GeoTIFF's embedded georeferencing (if present), with no new dependency:…, GeoKeyDirectoryTag layout: [KeyDirectoryVersion, KeyRevision, MinorRevision,…, Returns {"min_lat", "max_lat", "min_lon", "max_lon"} if path is a GeoTIFF with… (+4 more)

### Community 116 - "Scenario Save/Load - Design Spec"
Cohesion: 0.13
Nodes (11): Error handling, Open questions for the implementation plan to resolve, Save flow, Scenario Save/Load - Design Spec, Scope, UI, Why, Applies a previously-saved background. Returns False (and leaves the map… (+3 more)

### Community 118 - "_RadarCanvas"
Cohesion: 0.15
Nodes (9): QPointF, QWidget, RadarBlip, _RadarCanvas, Pixel position for one blip, or None if it's beyond the currently selected…, Called once per telemetry tick from MainWindow - replaces whatever was there…, One emitter's position as seen from the SUT, for this scope. azimuth_deg is a…, The actual circular plot (range rings + blips), split out from RwrScopePanel so… (+1 more)

### Community 119 - "interpolate_recorded_trajectory"
Cohesion: 0.67
Nodes (3): angle_diff_deg, interpolate_recorded_trajectory, flightcore_emitters.nas

### Community 120 - "scene.js cameraViewCenter"
Cohesion: 0.67
Nodes (3): scene.js cameraViewCenter, scene.js currentTriadOrigin (replaced), scene.js snapCameraToAxis

### Community 125 - "PropertyTreePanel"
Cohesion: 0.19
Nodes (8): _child_path(), PropertyTreePanel, QTreeWidgetItem, QWidget, Lazy-loading browser for FlightGear's live property tree (telnet `ls`), for…, (Re)builds just the root "/" node, collapsed with one placeholder child so it's…, PropertyNode, One line of an `ls` reply - a child of the path that was listed.

### Community 145 - ".keyPressEvent"
Cohesion: 0.23
Nodes (7): Task 4: `MapView` - generalize pattern arming so the new tree can trigger the existing `pattern_context_requested` flow, Task 5: `MapView` - Standoff Orbit target-click and Straight-Line Run two-click capture, Arms/disarms click-to-place for one emitter kind or MarkerKind.WAYPOINT - see…, Arms/disarms click-to-place for one pattern kind - the tree's equivalent of…, Arms "click an existing emitter marker to orbit it" mode - None disarms.…, Arms "click point A, then click point B" mode - None disarms and discards any…, Closest marker to pos within _MARKER_HIT_RADIUS_PX, if any - used by…

### Community 146 - "ScenarioOptionsTree"
Cohesion: 0.16
Nodes (9): Task 7: `ScenarioOptionsTree` widget, Components, `ScenarioOptionsTree` (new file: `fgcore/gui/widgets/scenario_options_tree.py`), `ScenarioSetupWindow` (new file: `fgcore/gui/widgets/scenario_setup_window.py`), Straight-Line Run interaction, QTreeWidgetItem, Deselects whichever leaf is armed, without re-emitting any armed_*_changed…, ScenarioOptionsTree (+1 more)

### Community 156 - "math"
Cohesion: 0.12
Nodes (19): Task 2: Aspect-dependent RCS presets, Task 3: Radar presets + the full detection computation, Testing approach, Cached per-preset radar-equation constant (fgcore.los.detection.…, Detection probability for one SUT-vs-emitter reading - None if either side…, compute_detection_probability(), detection_probability_from_snr(), radar_equation_constant() (+11 more)

### Community 157 - "min_achievable_turn_radius_km"
Cohesion: 0.13
Nodes (15): _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG = 25deg (fgcore/gui/main_window.py), _pattern_feasibility_note(), The smallest arc radius among segments' own turns, or None if the path has no…, Returns a human-readable note (or "" if the pattern's fine) when segments'…, _SUT_PATTERN_LOOKAHEAD_SEC (session 41, speed-scaled lookahead), _tightest_arc_radius_km(), min_achievable_turn_radius_km(), Inverse of bank_to_turn_radius_km, evaluated AT max_bank_deg - "the tightest… (+7 more)

### Community 158 - "RwrScopePanel"
Cohesion: 0.14
Nodes (11): A real gap this spec must close first, Data flow, Goal, Known limitations (flagged now, not discovered live and patched later), Rendering approach, RWR Scope Widget — Design Spec, What the widget shows, Where it lives (+3 more)

### Community 159 - ".reposition_aircraft"
Cohesion: 0.22
Nodes (10): Final Notes for Whoever Executes This Plan, Global Constraints, SUT Pattern Teleport + Start Marker Implementation Plan, Task 1: `AutopilotController.reposition_aircraft`, Task 3: Pattern-start marker on the map, Task 4: Wire Teleport + the start marker into the SUT pattern flow, Reuse (explicit, so the plan does not rebuild any of this), The actual property-write sequence for AutopilotController.… (+2 more)

### Community 160 - "NavigationPanel"
Cohesion: 0.29
Nodes (3): NavigationPanel, QGroupBox, Shows live progress toward whatever the aircraft is currently supposed to be…

### Community 161 - "check_access_from_mask"
Cohesion: 0.15
Nodes (13): The engine.py fix: a real pre-existing gap, not new to B2, The gating formula, _emitter_lat_lon_height_m helper, MainWindow._update_los_readings, AzElMask, check_access_from_mask(), Minimum elevation angle to be visible at this azimuth, linearly interpolated…, Access from a fixed ground emitter (mask.lat/lon/height_m) to a moving target -… (+5 more)

### Community 162 - "Session 54 Milestone 1 - Emitter Identity & Performance Fixes"
Cohesion: 0.33
Nodes (6): EXPORT_COLUMNS Trim (Removed wall_time/fuel/on_ground), _chased_emitter_marker_id (fgcore/gui/main_window.py), Chase-View Camera Lifecycle Bug (Removed-Emitter Slot), Emitters-Tab QTableWidgetItem-Per-Cell Performance Bug, Session 54 Milestone 1 - Emitter Identity & Performance Fixes, test_emitter_identity_and_chase_reset.py

### Community 163 - "elevation_angle_deg"
Cohesion: 0.14
Nodes (12): Aircraft Antenna Array Geometry — Design Spec, Antenna geometry, Data flow, Data model, Goal, Known limitations (flagged now, not discovered live and patched later), Non-goals (explicitly out of scope for this spec), Testing approach (+4 more)

### Community 164 - "_DecimatedTrail"
Cohesion: 0.22
Nodes (3): _DecimatedTrail, Incrementally-decimated point buffer for one flight-path trail (the aircraft's…, Appends to marker_id's own trail, creating it on first use - called every…

### Community 165 - "Task 8: `MainWindow` - accept an externally-built launcher/settings store, extract `set_app_mode`, add `auto_connect`"
Cohesion: 0.17
Nodes (6): Task 8: `MainWindow` - accept an externally-built launcher/settings store, extract `set_app_mode`, add `auto_connect`, Sets live/simulation mode from outside - called once by ScenarioSetupWindow…, Connects using whatever host/ports the connection bar already shows…, One UDP socket, opened once and reused for this sender's whole lifetime -…, slots maps slot index -> (lat_deg, lon_deg, alt_ft, heading_deg, roll_deg,…, UdpEmitterFeedSender

### Community 166 - "Bug: _drain_pending fixed quiet-window race"
Cohesion: 0.29
Nodes (7): BASELINE_REQUIREMENTS.md, Airborne emitter visibility closed with real screenshot, Bug: _drain_pending fixed quiet-window race, FlightGear stock Nasal/tanker.nas, Bug: missing 'load' node create/remove trigger for model manager, Bug: emitter model was a marker buoy, not aircraft-shaped, Session 13 (cont.): Live-tested airborne emitter visibility

### Community 167 - "README.md"
Cohesion: 0.17
Nodes (10): Doing this on a machine WITHOUT internet access, LOS elevation grid generation - setup, One-time setup (machine WITH internet access), Regenerating/expanding the LOS elevation grid, Why this needs a separate Python, FlightGear Launch/Stop Controls, Live 2D Map (Web Mercator, offline tiles), fgcore/ Project Layout (+2 more)

### Community 168 - "SimulationStartDialog"
Cohesion: 0.20
Nodes (6): Simulation Mode's "Start Scenario Here" map action (see…, QDialog, QDoubleSpinBox, SimulationStartDialog - Simulation Mode's "Start Scenario Here" map action (see…, SimulationStartDialog, _spin()

### Community 169 - "MapPatternParamsDialog"
Cohesion: 0.16
Nodes (15): Task 2: "Teleport aircraft to start" checkbox on `MapPatternParamsDialog`, Task 11: Final whole-branch trace + docs, Task 6: `MainWindow` - handlers for the two new MapView signals, Integration points (UI), Testing approach, Wiring into the SUT pattern flow, A pattern (or custom route) started from the Patterns tab -…, The main-aircraft equivalent of _on_pattern_start_requested above - pre-made… (+7 more)

### Community 170 - "Aircraft Antenna Array Geometry Implementation Plan"
Cohesion: 0.18
Nodes (10): Aircraft Antenna Array Geometry Implementation Plan, Final Notes for Whoever Executes This Plan, Global Constraints, Task 1: Octant resolution (bearing → octant + dorsal/ventral), Task 2: Elevation blind-cone check and the full `antenna_coverage` function, Task 2: `RwrScopePanel` widget (`fgcore/gui/widgets/rwr_scope_panel.py`), AntennaCoverageResult, octant_is_dorsal() (+2 more)

### Community 171 - "flightgear_launcher_panel.py"
Cohesion: 0.14
Nodes (13): AutopilotController.set_time_of_day, compute_gmt_time_string (removed, controller.py), compute_time_warp_seconds (controller.py), environment_panel.py (Fuel & Weather tab), AppSettingsStore.get/set_auto_start_engine_enabled, _browse_row(), QHBoxLayout, Launch/Stop/status controls for FlightGear itself, shown above the map on the… (+5 more)

### Community 172 - "Open Items and Assumptions Register (Section 7)"
Cohesion: 0.33
Nodes (6): Configuration Management Baseline (Section 6, 'Rev 0'), Open Items and Assumptions Register (Section 7), Relationship to the Certified Target (Section 2), Software Level (Working Assumption: Level C), Traceability Coverage Notes, Bulk 'Not Yet Verified' Status

### Community 173 - "check_access_straight_line"
Cohesion: 0.22
Nodes (8): Known limitations carried from the spec (not this plan's job to resolve), One-Way RWR Link Physics (B2) Implementation Plan, EOIR Detection Implementation Plan, Known limitations carried from the spec (not this plan's job to resolve), check_access_straight_line(), Straight-line terrain-profile check for a pair where NEITHER side is a fixed…, True 3D (slant) distance between two points, given their horizontal great-…, _true_slant_range_km()

### Community 174 - "Scenario Setup Window - Design Spec"
Cohesion: 0.22
Nodes (8): Architecture, Error handling, Open questions for the implementation plan to resolve, Problem, Reopening later, Scenario Setup Window - Design Spec, Scope, Startup flow

### Community 175 - "_write_chain_log_excel"
Cohesion: 0.28
Nodes (8): _chain_log_row(), _chain_log_rows_by_marker(), Shared row-shape for both export formats - a still-open interval's Ended cell…, Groups events - ChainTracker.all_events's own time-sorted, fully interleaved…, Writes every emitter's (and GAP's) custody intervals as one contiguous block…, One worksheet per emitter (GAP last) instead of a single "Chain Log" sheet with…, _write_chain_log_csv(), _write_chain_log_excel()

### Community 176 - "Fast/Experimental UDP Emitter Position Feed"
Cohesion: 0.25
Nodes (9): flightcore_emitters.nas (Nasal script), FLIGHTCORE_EMITTER_INTERP_DURATION_SEC (0.4s to 0.15s), Fast/Experimental UDP Emitter Position Feed, RTT/Data Age Columns Went Stale With Fast Feed Bug, Turn-Radius Smoothing-Window Mismatch Fix (Not a Math Bug), Session 57 - Fast/Experimental UDP Emitter Position Feed, Session 59 - RTT Stale Columns & Turn-Radius Smoothing Fix, test_fast_emitter_feed.py (+1 more)

### Community 177 - "fgcore/protocol/telemetry_protocol.xml"
Cohesion: 0.25
Nodes (8): Declared External Interface Paths Rule, engage_kap140_heading()/engage_kap140_altitude(), fgcore/protocol/telemetry_protocol.xml, FlightGear kap140-dlg.xml, FlightGear kap140-proprules.xml, Bendix/King KAP 140 autopilot integration, Session 3: real FlightGear connectivity root-caused and fixed, telemetry.xml double-hyphen-in-comment XML parse bug

### Community 178 - "fgcore/protocol/flightcore_emitters.nas"
Cohesion: 0.32
Nodes (8): Airborne Emitter Live Control Requirements (REQ-EM-100..130), Autopilot Command Logic Requirements (REQ-AP-*), Known Coverage Gaps in Baseline, REQ-EM-120 Visual Rendering Gap, fgcore/protocol/flightcore_emitters.nas, FlightGear Models/Maritime/Misc/MarkerBuoy.xml, FlightGear Nasal/globals.nas, FlightGear Nasal/tanker.nas

### Community 179 - "MainWindow._on_airborne_emitter_tick"
Cohesion: 0.25
Nodes (8): MarkerStore.update_positions_batch, Persists many markers' positions in ONE transaction (one commit), instead of…, update_markers_batch(), MainWindow._on_airborne_emitter_tick, MainWindow._refresh_markers, Emitters tab Cross-Reference table, Batch and throttle marker DB commits (Data Age spike root cause), Raised emitter tick rate to 20Hz to match FlightGear poll rate

### Community 180 - "ManageSessionsDialog"
Cohesion: 0.29
Nodes (4): ManageSessionsDialog, QDialog, sessions: (session_id, label, date_str) tuples - MainWindow builds these from…, The session_ids currently checked - used both by the real button click and…

### Community 181 - ".set_layer_tile_cache_dir"
Cohesion: 0.25
Nodes (6): The FINEST zoom level actually present in a basemap layer's tile cache dir -…, Enables (or disables, if None) rendering the named basemap layer…, Shortcut for set_layer_tile_cache_dir("satellite", path) - kept under its…, Finds the COARSEST zoom level actually present in a basemap layer's tile cache…, _scan_layer_content_bounds(), _scan_layer_max_zoom()

### Community 182 - ".__init__"
Cohesion: 0.25
Nodes (3): Startup: probe once for an already-running FlightGear. The launch decision…, One readiness attempt: an async TCP connect to FlightGear's telnet port…, Moves MainWindow's MapPanel out of MainWindow's "Map" _DockablePanel and into…

### Community 183 - "prepare_offline_bundle.py"
Cohesion: 0.38
Nodes (6): argparse, download_python_installer(), download_wheels(), main(), Prepares everything needed to set up the terrain-tile toolchain (see README.md…, subprocess

### Community 184 - "Scene3DBridge.emitter_style_updated signal"
Cohesion: 0.29
Nodes (7): STK GettingStarted UAV/ship/radar/satellite scenario, MainWindow._on_emitter_added, MapMarker (mast_height_agl_m, range_km), Scene3DBridge.emitter_style_updated signal, scene.js KIND_COLORS palette, Slice A: coverage-range rings chosen before LOS math engine, test_scene3d_emitter_rings.py

### Community 185 - "._on_autopilot_property_result"
Cohesion: 0.29
Nodes (3): See _EMITTER_SCRIPT_CHECK_PATH's own comment and _on_autopilot_connected's call…, See _ENGINE_RUNNING_CHECK_PATH's own comment - fires once,…, See _EMITTER_SCRIPT_SLOT_COUNT_PATH's own comment - warns when an OLDER copy of…

### Community 186 - "Chains (Multi-Hop Access) — Design Spec"
Cohesion: 0.33
Nodes (5): Chains (Multi-Hop Access) — Design Spec, Data model, Goal, Known limitations (flagged now, not discovered live and patched later), Non-goals (explicitly out of scope for this spec)

### Community 187 - "Live Latency Readouts Feature (SUT + Per-Emitter)"
Cohesion: 0.33
Nodes (6): AutopilotController.command_timed Signal, _on_command_timed (fgcore/gui/main_window.py), 4-Emitter-Cap Investigation (No Bug Found, Ruled Out), Live Latency Readouts Feature (SUT + Per-Emitter), Session 55 - Live Latency Readouts, test_latency_display.py

### Community 188 - "export_elevation_grid.py"
Cohesion: 0.40
Nodes (5): export_elevation_grid(), main(), Exports a plain numpy elevation grid (.npz) from a cached SRTM GeoTIFF (see…, numpy, rasterio

### Community 189 - "Telnet Command Queue Serialization Bug (3-4s Latency Root Cause)"
Cohesion: 0.50
Nodes (5): AutopilotController._run, AutopilotController._submit, TelnetPropertyClient.batch() context manager, TCP_NODELAY on telnet socket (connect()), Telnet Command Queue Serialization Bug (3-4s Latency Root Cause)

### Community 190 - "flightcore_emitter_feed.xml"
Cohesion: 0.40
Nodes (5): AutopilotController._last_sent_emitter_state, AutopilotController.set_airborne_emitter_position, _REPLAY_RESERVED_SLOT_COUNT (Replay Ghost Slot Split), flightcore_emitter_feed.xml, UdpEmitterFeedSender.send

### Community 192 - "ConsolePanel"
Cohesion: 0.40
Nodes (3): ConsolePanel, QWidget, Direct append, for callers that don't want to go through logging.

## Ambiguous Edges - Review These
- `Python 3.12/3.14 PATH conflict (recurring environment issue)` → `zoomOutButton copy-paste bug (both buttons zoomed in)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to
- `test_session61_bugsweep.py / test_session61_bugsweep2.py` → `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to
- `Session 6 - Original Performance Tab (Removed Session 12, Cited)` → `Live Latency Readouts Feature (SUT + Per-Emitter)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: cites

## Knowledge Gaps
- **259 isolated node(s):** `npx`, `@modelcontextprotocol/server-memory`, `Task 1: `Scene3DActorKind` + `ModelAssignment` data types`, `Task 5: Bundled default model asset`, `Task 9: `.gitignore` for custom model imports + `PROGRESS_LOG.md` entry` (+254 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1053 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **49 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `Python 3.12/3.14 PATH conflict (recurring environment issue)` and `zoomOutButton copy-paste bug (both buttons zoomed in)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `test_session61_bugsweep.py / test_session61_bugsweep2.py` and `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `Session 6 - Original Performance Tab (Removed Session 12, Cited)` and `Live Latency Readouts Feature (SUT + Per-Emitter)`?**
  _Edge tagged AMBIGUOUS (relation: cites) - confidence is low._
- **Why does `MainWindow` connect `MainWindow` to `Task 3: Wire the scope into MainWindow's dock/float pattern and 1Hz loop`, `ElevationGrid`, `AppSettingsStore`, `FlightGearLauncherPanel`, `AutopilotPanel`, `ScenarioOptionsTree`, `AutopilotController`, `._apply_replay_position`, `initial_bearing_deg`, `MapPanel`, `emitters.py`, `FlightGearLauncher`, `Global Constraints`, `math`, `RwrScopePanel`, `NavigationPanel`, `RouteManagerPanel`, `check_access_from_mask`, `elevation_angle_deg`, `Task 8: `MainWindow` - accept an externally-built launcher/settings store, extract `set_app_mode`, add `auto_connect``, `ScenarioSetupWindow`, `MapPatternParamsDialog`, `Aircraft Antenna Array Geometry Implementation Plan`, `SimulationStartDialog`, `Scenario Setup Window - Design Spec`, `ChainTracker`, `FlightLogger`, `_write_chain_log_excel`, `FlightGearViewContainer`, `QWidget`, `LoggingPanel`, `ManageSessionsDialog`, `.__init__`, `._on_autopilot_property_result`, `Stage 1c: Real 3D Models (glTF, per-kind + custom import)`, `._embed_flightgear_render_window`, `WaypointTargetDialog`, `AddEmitterDialog`, `ConsolePanel`, `ReplayTransportBar`, `main_window.py`, `ReplayPanel`, `._on_marker_remove_requested`, `Stage 2: Live Combined Visibility Surface`, `TelemetrySample`, `EnvironmentPanel`, `MarkerKind`, `._on_airborne_emitter_tick`, `PatternsPanel`, `CoverageTracker`, `pathlib`, `EmittersPanel`, `CollapsibleSection`, `.__init__`, `._update_los_readings`, `MapMarker`, `UdpTelemetryReceiver`, `._apply_default_map_background`, `scenario.py`, `EmitterIdentityRegistry`, `Scenario Save/Load - Design Spec`, `_RadarCanvas`, `PropertyTreePanel`?**
  _High betweenness centrality (0.232) - this node is a cross-community bridge._
- **Why does `MapView` connect `MapView` to `.set_show_replay`, `AppSettingsStore`, `QPainter`, `.keyPressEvent`, `ScenarioOptionsTree`, `initial_bearing_deg`, `MapPanel`, `RwrScopePanel`, `.reposition_aircraft`, `_DecimatedTrail`, `._to_latlon`, `map_view.py`, `._tile_with_source_rect`, `.set_layer_tile_cache_dir`, `MarkerKind`, `._paint_pattern_previews`, `MapMarker`, `EmitterIdentityRegistry`, `map_panel.py`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Why does `MapPanel` connect `MapPanel` to `AddEmitterDialog`, `main_window.py`, `.__init__`, `MainWindow`, `MapMarker`, `scenario.py`, `AppSettingsStore`, `.keyPressEvent`, `ScenarioOptionsTree`, `map_panel.py`, `Scenario Save/Load - Design Spec`, `initial_bearing_deg`, `MapView`, `FlightGearLauncher`, `Global Constraints`, `.reposition_aircraft`?**
  _High betweenness centrality (0.063) - this node is a cross-community bridge._
- **Are the 91 inferred relationships involving `MainWindow` (e.g. with `Global Constraints` and `Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting)`) actually correct?**
  _`MainWindow` has 91 INFERRED edges - model-reasoned connections that need verification._