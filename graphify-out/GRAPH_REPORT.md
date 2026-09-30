# Graph Report - Flight Core V2  (2026-10-01)

## Corpus Check
- 115 files · ~301,036 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 28 file(s) not represented in the graph (top: .terrain 13, .glb 5, .xml 3)

## Summary
- 2208 nodes · 4022 edges · 177 communities (131 shown, 46 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 405 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `07cd5da3`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- database.py
- interpolate_recorded_trajectory
- EmittersPanel
- RwrScopePanel
- AccessReading data model
- pyside6_qtcore
- FGAIAircraft / FlightGear AI-object framework
- MainWindow
- bank_to_turn_radius_km
- PRD.md
- check_access_straight_line
- .clear_emitter_trail
- AppSettingsStore
- QPainter
- FlightGearLauncherPanel
- _CustomWaypointsCard
- AutopilotPanel
- TelnetPropertyClient
- AutopilotController
- ._apply_replay_position
- MapView
- scene.js
- _StreamTee
- MapPanel
- telemetry.py
- emitters.py
- FlightGearLauncher
- Fast/Experimental UDP Emitter Position Feed
- Radar Detection Engine — Design Spec
- Session 61 - Zoom-Out Floor Removed & Whole-Codebase Bug Sweep
- EmitterIdentityRegistry
- Session 28: Review of Sessions 25-28 Replay Fixes
- Segment
- RouteManagerPanel
- One-Way RWR Link Physics — Design Spec
- window_embed.py
- map_panel.py
- UdpEmitterFeedSender
- _on_pattern_fly_with_sut_requested (main_window.py)
- viewshed.js
- ._update_sut_pattern_guidance
- ._to_pixel
- map_view.py
- action
- Global Constraints
- fetch_map_tiles.py
- FlightLogger
- Scene3DActorKind
- FlightGearViewContainer
- pathlib
- ._paint_tiles
- _DockablePanel
- LoggingPanel
- fetch_srtm.py
- flightgear_launcher.py
- Cesium (CesiumJS)
- ConsolePanel
- build_quantized_mesh.py
- Stage 1c: Real 3D Models (glTF, per-kind + custom import)
- Connecting Workflow & Five-Tab Layout
- model_manager.py
- set_cell
- simulate_fg.py
- WaypointTargetDialog
- Weight-on-Wheels Too Noisy for Safe-to-Bank Decision - Real Crash
- AddEmitterDialog
- ReplayTransportBar
- Session 38: Pure-Pursuit Corner-Cutting Root Cause Found via Closed-Loop Simulation
- patterns_panel.py
- main_window.py
- emitters_panel.py
- Self-hosted quantized-mesh terrain pipeline
- ReplayPanel
- flightcore_emitter_feed.xml
- ._on_marker_remove_requested
- Scene3DBridge
- TelemetrySample
- .engage_kap140_altitude
- _update_sut_pattern_guidance (main_window.py)
- EnvironmentPanel
- Session 12 increment 4: airborne emitter live control via Nasal + dead reckoning
- controller.py
- logger.py
- waypoints_to_segments
- ._on_airborne_emitter_tick
- recover_cursor_from_embedded_window
- initial_bearing_deg
- AirborneEmitterControlDialog
- ._paint_pattern_previews
- flightcore_emitters.nas (Nasal companion script)
- MapMarker
- ManageSessionsDialog
- route_manager_panel.py
- FlightCore Exit Never Actually Stopped FlightGear Bug
- .set_airborne_emitter_position
- Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model
- Bug: Sequential Blocking Telnet Round-Trips Exceed Nasal Interpolation Budget
- math
- ._on_autopilot_property_result
- CollapsibleSection
- fgcore/protocol/telemetry_protocol.xml
- .__init__
- ModelManager
- MarkerStore
- UdpTelemetryReceiver
- One-way Dependency Boundary Rule
- ._apply_default_map_background
- telnet_client.py
- 3D Map Battlespace View (Cesium)
- Python Environment Setup (venv + requirements.txt)
- Emitter (placed threat/target object)
- .import_custom_model
- Scene3DBridge.entity_updated signal
- Memory
- Graphify Knowledge Graph
- _MapBoundsDialog
- MapBackground
- Live Latency Readouts Feature (SUT + Per-Emitter)
- Telnet Command Queue Serialization Bug (3-4s Latency Root Cause)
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
- rcs_at_aspect
- Third-Party 3D Model Assets
- ._refresh_markers
- fgcore/protocol/flightcore_emitters.nas
- MainWindow._update_los_readings
- build_launch_args
- Aircraft Antenna Array Geometry — Design Spec
- .record_emitter_position
- .set_replay_emitters
- benchmark_telnet.py
- .set_replay_route
- WaypointAltitudeSpeedDialog
- prepare_offline_bundle.py
- _browse_row
- compute_time_warp_seconds (controller.py)
- Open Items and Assumptions Register (Section 7)
- .fly_ils_approach
- README.md
- .load_background
- _PatternGeneratorDialog

## God Nodes (most connected - your core abstractions)
1. `MainWindow` - 167 edges
2. `MapView` - 87 edges
3. `AutopilotController` - 38 edges
4. `AppSettingsStore` - 37 edges
5. `MapPanel` - 34 edges
6. `MapMarker` - 33 edges
7. `EmittersPanel` - 31 edges
8. `FlightGearLauncherPanel` - 29 edges
9. `TelnetPropertyClient` - 27 edges
10. `initial_bearing_deg()` - 26 edges

## Surprising Connections (you probably didn't know these)
- `Nasal turn-anticipation FMS script (user reference)` --semantically_similar_to--> `waypoints_to_segments()`  [INFERRED] [semantically similar]
  progress/PROGRESS_LOG.md → fgcore/mapping/emitters.py
- `Task 4: Wire RWR detection into the 1Hz LOS loop + "SUT RWR"/"Emitter RWR" columns` --references--> `rwr_cell_text()`  [INFERRED]
  docs/superpowers/plans/2026-09-30-rwr-link-physics.md → fgcore/gui/widgets/emitters_panel.py
- `Rendering approach` --references--> `MapView`  [INFERRED]
  docs/superpowers/specs/2026-09-30-rwr-scope-widget-design.md → fgcore/gui/widgets/map_view.py
- `Task 4: AccessReading gains the detection_probability field` --references--> `AccessReading`  [INFERRED]
  docs/superpowers/plans/2026-09-29-radar-detection-engine.md → fgcore/los/engine.py
- `Data flow` --references--> `AccessReading`  [INFERRED]
  docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md → fgcore/los/engine.py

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

## Communities (177 total, 46 thin omitted)

### Community 0 - "database.py"
Cohesion: 0.06
Nodes (72): Connection, Global Constraints, Task 2: `model_assignments` table + database.py CRUD functions, Task 3: glTF validation + `ModelManager`, Task 5: Bundled default model asset, clear_map_background(), connect(), delete_all_markers() (+64 more)

### Community 1 - "interpolate_recorded_trajectory"
Cohesion: 0.15
Nodes (16): FlightLogger.log_emitter_snapshot, MapView._paint_aircraft_icon (merged from _paint_aircraft + _paint_replay_position), MapView.set_replay_emitters / _paint_replay_emitters, interpolate_recorded_trajectory(), (lat, lon, altitude_ft, heading_deg, speed_kt) at position_sec into a recorded…, Bug: Emitter Logging Throttle Only Logged 2 Points Bracketing an Idle Span, Bug: interpolate_recorded_trajectory Extrapolated Backward for Mid-Session Emitters, 8-Angle Code Review of Uncommitted Sessions 25-28 Diff (+8 more)

### Community 2 - "EmittersPanel"
Cohesion: 0.12
Nodes (7): EmittersPanel, QWidget, Opens marker's live control dialog, or raises it if already open - shared by…, Public entry point for opening/raising marker_id's live control dialog from…, marker_id -> name for every currently-placed airborne emitter, regardless of…, Closes the live control dialog for marker_id if one's open - called when that…, No-ops if no control dialog is currently open for marker_id - called…

### Community 3 - "RwrScopePanel"
Cohesion: 0.12
Nodes (13): Global Constraints, Known limitations carried from the spec (not this plan's job to resolve), RWR Scope Widget (B3) Implementation Plan, Task 1: Retain each detection's octant (`fgcore/gui/main_window.py`), Task 2: `RwrScopePanel` widget (`fgcore/gui/widgets/rwr_scope_panel.py`), QColor, QPointF, QWidget (+5 more)

### Community 4 - "AccessReading data model"
Cohesion: 0.17
Nodes (12): AccessReading data model, STK Access / Az-El Mask Technique (researched), STK Screenshot/Product-Page Research (LOS lines, coverage volumes, multi-panel, timeline, batch runs), Access (STK LOS time-window concept), Az-El Mask, LOS (Line Of Sight), STK (Systems Tool Kit), 3D Battlespace Visualization View (+4 more)

### Community 5 - "pyside6_qtcore"
Cohesion: 0.12
Nodes (15): AppSettingsStore.get/set_auto_start_engine_enabled, A collapsible container: a clickable header that shows/hides an arbitrary body…, In-app console: shows Python logging output, uncaught exceptions, and anything…, Fuel & Weather tab. Fuel: a plain on/off toggle (/sim/freeze/fuel, one of…, Launch/Stop/status controls for FlightGear itself, shown above the map on the…, ManageSessionsDialog - lets the user permanently delete old flight-log sessions…, Lazy-loading browser for FlightGear's live property tree (telnet `ls`), for…, Session replay setup - pick a previously logged flight (fgcore/flightlog, the… (+7 more)

### Community 6 - "FGAIAircraft / FlightGear AI-object framework"
Cohesion: 0.20
Nodes (10): One-way Dependency Direction (3D depends on core, not vice versa), ModelAssignment dataclass, fgcore/scene3d + models3d Module Layout, Scene3DBridge (QObject), Staged Build Plan (1a-2, full), emitter_samples telemetry table, FGAIAircraft / FlightGear AI-object framework, flightcore_emitters.nas (+2 more)

### Community 7 - "MainWindow"
Cohesion: 0.05
Nodes (9): MainWindow, Builds and fully wires (but does not show) the Manage Sessions dialog - same…, Real per-command telnet round-trip time (AutopilotController. command_timed -…, Cached per-preset radar-equation constant (fgcore.los.detection.…, Groups self._sut_rwr_octant_by_marker_id (Task 1) by octant, resolving each…, Route table Apply, from the control dialog's "Start Route" button (which always…, View This Emitter (3rd Person)" - experimental, see…, Records every currently-placed emitter's position/heading/speed that's actually… (+1 more)

### Community 8 - "bank_to_turn_radius_km"
Cohesion: 0.27
Nodes (8): rwr_cell_text(), airborne_state maps marker id -> {"altitude_ft", "heading_deg", "speed_kt"}…, bank_to_turn_radius_ft(), bank_to_turn_radius_km(), _bank_to_turn_radius_m(), Shared core of bank_to_turn_radius_km/_ft below - inverse of compute_bank_deg's…, bank_to_turn_radius, in kilometers - see _bank_to_turn_radius_m., bank_to_turn_radius, in feet - see _bank_to_turn_radius_m. A separate function…

### Community 9 - "PRD.md"
Cohesion: 0.26
Nodes (7): Emitter Realism Fork — Decided (FGAIAircraft over per-emitter JSBSim), Known Open Fork: SUT-equivalent Emitter Telemetry, Read-only Telnet Diagnosis Technique, Emitter Telemetry Realism Open Question, Out of Scope: Generic Plugin-Loading System, PRD Success Criteria, Resource Cost: AI-Aircraft vs Per-Emitter JSBSim Process

### Community 10 - "check_access_straight_line"
Cohesion: 0.06
Nodes (53): dataclasses, Global Constraints, Task 1: Octant resolution (bearing → octant + dorsal/ventral), Task 2: Elevation blind-cone check and the full `antenna_coverage` function, Global Constraints, Known limitations carried from the spec (not this plan's job to resolve), One-Way RWR Link Physics (B2) Implementation Plan, Task 1: Fix the radio-horizon gap in `check_access_straight_line` (+45 more)

### Community 12 - "AppSettingsStore"
Cohesion: 0.09
Nodes (8): AppSettingsStore, Path, The FlightGear model (relative to FG_ROOT, or an add-on aircraft's own…, Whether to pass --config=flightcore_emitter_view.xml when launching FlightGear…, Whether to add --generic=socket,in,...,flightcore_emitter_feed when launching…, Whether to add --prop:/sim/presets/running=true when launching FlightGear via…, Which fgcore.los.rcs_presets.RCS_PRESETS entry represents the SUT/aircraft's…, Optional per-field overrides on top of the named RCS preset - stored but not…

### Community 13 - "QPainter"
Cohesion: 0.20
Nodes (6): One independent trail per airborne emitter - same fading-line technique as the…, Shared fading-line renderer behind _paint_trail/ _paint_emitter_trails -…, Shared "rotated airplane glyph + halo + upright label" renderer behind…, The whole loaded session's path, drawn once at a uniform (non-fading) alpha -…, Dynamic map legend listing each airborne emitter's identity, the main aircraft,…, QPainter

### Community 15 - "_CustomWaypointsCard"
Cohesion: 0.10
Nodes (13): _CustomWaypointsCard, _dimension_fields_for(), MapPatternParamsDialog, _PatternCard, QDialog, QDoubleSpinBox, QGroupBox, Builds (key, label, spinbox) triples for kind from DIMENSION_FIELD_ SPECS, pre-… (+5 more)

### Community 16 - "AutopilotPanel"
Cohesion: 0.08
Nodes (11): AutopilotPanel, _AxisModeRow, QGroupBox, QWidget, Loads a path (e.g. from PropertyTreePanel double-click) into the Custom…, Routes one polled telnet property value to the row that displays it., Routes an out-of-band mode engagement (Fly To / a SUT pattern, via lock_path -…, Reflects a heading-bug value set out-of-band (Fly To) in the Heading row's… (+3 more)

### Community 17 - "TelnetPropertyClient"
Cohesion: 0.14
Nodes (8): Suppresses set()'s per-call drain for the duration of the block, replacing it…, Lists path's direct children (FlightGear's `ls` command) - unlike get()/set(),…, Reads and discards whatever's waiting - used to eat FlightGear's welcome banner…, Like _drain_pending, but returns the decoded lines instead of discarding them -…, Remove/answer IAC negotiation sequences. Returns (clean_text_bytes,…, TelnetError, TelnetPropertyClient, RuntimeError

### Community 18 - "AutopilotController"
Cohesion: 0.10
Nodes (11): AutopilotController, _Command, QObject, Sets only the heading bug, without touching the lock property. Aircraft with…, Drives FlightGear's Route Manager via its documented property command interface…, layers is up to CLOUD_LAYER_COUNT (coverage, elevation_ft, thickness_ft)…, time_of_day is one of TIME_OF_DAY_LOCAL_HOURS's keys ("morning"/…, Result arrives asynchronously via property_result(label, value). (+3 more)

### Community 19 - "._apply_replay_position"
Cohesion: 0.11
Nodes (10): Fetches session_id's telemetry AND emitter snapshots (read-only - never writes…, Updates the map/panel/transport-bar to show the main aircraft AND every…, True once a session is loaded with something to replay - either an aircraft…, The one place that actually moves the replay playhead - updates the display…, Pushes one replay ghost's position to FlightGear - key is either…, Tells FlightGear to park every currently-active replay ghost (the main…, Stop, unlike Pause, means "get out of replay mode entirely" - previously this…, Step back/forward a fixed increment (the transport bar's -10s/ +10s buttons) -… (+2 more)

### Community 20 - "MapView"
Cohesion: 0.06
Nodes (9): MapView, QWidget, Loads a user-supplied raster image as the map background. bounds must have…, Enables (or disables, if None) rendering from a world tile cache fetched by…, Enables (or disables, if None) drawing the place-names/borders overlay…, Always-present, non-removable markers (e.g. bulk-loaded major airports) - see…, Called once by MainWindow right after constructing both this view and its…, Independent toggle for the dashed planned-pattern outlines (SUT's and every… (+1 more)

### Community 21 - "scene.js"
Cohesion: 0.11
Nodes (29): Task 8: `scene.js` - real glTF models replacing the placeholder point/line, axisTriad, cameraViewCenter(), colorForEntityId(), createAxisTriad(), currentEntityPosition(), ensureModelForEntity(), entities (+21 more)

### Community 22 - "_StreamTee"
Cohesion: 0.12
Nodes (9): _LogRelay, QObject, _QtLogHandler, Qt signal bridge: logging calls and stdout/stderr writes can happen on any…, Mirrors writes to the real stream (so a terminal, if any, still sees them) and…, Redirects stdout/stderr and the root logger here, and catches uncaught…, _StreamTee, LogRecord (+1 more)

### Community 24 - "telemetry.py"
Cohesion: 0.17
Nodes (14): Named Constants With Cited Source Rule, Coding Standard Scope (In-Scope Algorithmic Modules), Traceability Tag Rule (Satisfies: REQ-ID), Software Life Cycle & Verification Strategy (Section 5), Emitter Range/AOA & Dead-Reckoning Requirements (REQ-EM-010..090), Interface Contract Requirements (REQ-IF-*), Navigation Math Requirements (REQ-NAV-*), Reverse-Documented Requirements Process (+6 more)

### Community 25 - "emitters.py"
Cohesion: 0.10
Nodes (29): bisect, PSAC In-Scope Components (Section 1.1), _pattern_waypoints(), Turns a PatternsPanel params dict into (waypoints, center_lat, center_lon,…, Only meaningful after exec() returns QDialog.Accepted., advance_airborne_position(), advance_along_route(), generate_circle_waypoints() (+21 more)

### Community 26 - "FlightGearLauncher"
Cohesion: 0.15
Nodes (5): FlightGearLauncher, QObject, Thin QProcess wrapper - launch()/stop() plus a status_changed signal the GUI…, Called from MainWindow.closeEvent so that closing FlightCore's own window also…, ProcessError

### Community 27 - "Fast/Experimental UDP Emitter Position Feed"
Cohesion: 0.29
Nodes (8): FLIGHTCORE_EMITTER_INTERP_DURATION_SEC (0.4s to 0.15s), Fast/Experimental UDP Emitter Position Feed, RTT/Data Age Columns Went Stale With Fast Feed Bug, Turn-Radius Smoothing-Window Mismatch Fix (Not a Math Bug), Session 57 - Fast/Experimental UDP Emitter Position Feed, Session 59 - RTT Stale Columns & Turn-Radius Smoothing Fix, test_fast_emitter_feed.py, test_fast_feed_latency_display.py / investigate_turn_radius_accuracy.py

### Community 28 - "Radar Detection Engine — Design Spec"
Cohesion: 0.15
Nodes (11): Architecture, Data flow, Explicitly out of scope (this sub-project), Formulas (implemented in `detection.py`), Goal, New data model fields, Radar Detection Engine — Design Spec, Testing approach (+3 more)

### Community 29 - "Session 61 - Zoom-Out Floor Removed & Whole-Codebase Bug Sweep"
Cohesion: 0.11
Nodes (19): set_airborne_emitter_position (fgcore/autopilot/), _MIN_ZOOM constant (map_view.py), angle_diff_deg (fgcore/mapping/emitters.py), cross_track_and_along_track_km (fgcore/mapping/emitters.py), _read_line() (fgcore/network/telnet_client.py), Antimeridian Longitude Interpolation Bug, cross_track_and_along_track_km Unguarded Division Fix, Duplicate Pattern-Stopped Row Bug (+11 more)

### Community 30 - "EmitterIdentityRegistry"
Cohesion: 0.05
Nodes (36): Goal, Known limitations (flagged now, not discovered live and patched later), Rendering approach, RWR Scope Widget — Design Spec, What the widget shows, pattern_events table (fgcore/flightlog/database.py), EXPORT_COLUMNS Trim (Removed wall_time/fuel/on_ground), FlightLogger.log_pattern_event() (fgcore/flightlog/logger.py) (+28 more)

### Community 31 - "Session 28: Review of Sessions 25-28 Replay Fixes"
Cohesion: 0.12
Nodes (18): HOW_TO_USE.md, Bug: ghost bookkeeping key discarded without real clear, Bug: FlightLogger.flush() ignored emitter buffer size, Bug: no message that only 7 emitters get FlightGear ghosts, Bug: unguarded MarkerKind conversion in replay paint, Regression: Stop Logging no longer selects finished session, Cleanup: removed unused undecimated replay route list, Fix: throttle redundant emitter snapshot logging (+10 more)

### Community 32 - "Segment"
Cohesion: 0.08
Nodes (37): _update_sut_pattern_guidance (fgcore/gui/main_window.py), MapView._paint_pattern_previews, _arc_center_km(), _arc_position(), _closest_point_on_arc_km(), _closest_point_on_segment_km(), nearest_full_loop_tangent_km(), project_onto_path_km() (+29 more)

### Community 33 - "RouteManagerPanel"
Cohesion: 0.12
Nodes (5): QWidget, Called by MainWindow when the approach engages/disengages, including the…, Called by MainWindow when the route is auto-activated (e.g. right-click "Add…, Returns True if this path belonged to the route manager (so MainWindow knows…, RouteManagerPanel

### Community 34 - "One-Way RWR Link Physics — Design Spec"
Cohesion: 0.15
Nodes (11): Task 5: SUT radar preset picker (Launcher panel), Goal, Known limitations (flagged now, not discovered live and patched later), New preset field: `intercept_range_km`, New SUT setting: `sut_radar_preset_id`, Non-goals (explicitly out of scope for this spec), One-Way RWR Link Physics — Design Spec, Radio horizon comes from the engine.py fix, not a new formula (+3 more)

### Community 35 - "window_embed.py"
Cohesion: 0.13
Nodes (16): ctypes, DaVinci Resolve-in-PyQt5 embedding prior art, _enumerate_top_level_windows(), find_flightgear_render_window(), _get_window_class_name(), _get_window_process_id(), Windows-only Win32 interop for embedding FlightGear's own render window inside…, Finds FlightGear's actual 3D render window among the (possibly several, e.g. a… (+8 more)

### Community 36 - "map_panel.py"
Cohesion: 0.19
Nodes (12): fgcore/gui/style.qss, AddEmitterDialog - the map's right-click "Add Emitter" submenu used to ask only…, fgcore/gui/widgets/performance_panel.py (removed session 12), fgcore/perf/process_metrics.py, fgcore/perf/stats.py, FlightCore Progress Log, Night Glass Cockpit Theme, Map +/- Zoom Buttons Invisible Bug (QSS Padding) (+4 more)

### Community 37 - "UdpEmitterFeedSender"
Cohesion: 0.18
Nodes (3): One UDP socket, opened once and reused for this sender's whole lifetime -…, slots maps slot index -> (lat_deg, lon_deg, alt_ft, heading_deg, roll_deg,…, UdpEmitterFeedSender

### Community 38 - "_on_pattern_fly_with_sut_requested (main_window.py)"
Cohesion: 0.14
Nodes (17): engage_kap140_altitude, _engage_fly_to_heading (main_window.py), _on_altitude_apply (main_window.py), _on_pattern_fly_with_sut_requested (main_window.py), _AxisModeRow.set_mode_selection, AutopilotPanel.set_mode_selection, Bug: Unconditional Speed Hold Stalls a Fast Already-Flying Aircraft, Bug: altitude_ft Stored/Displayed but Never Commanded to Autopilot (+9 more)

### Community 39 - "viewshed.js"
Cohesion: 0.16
Nodes (25): Explicitly out of scope (per the spec), Global Constraints, Stage 2: Live Combined Visibility Surface Implementation Plan, Task 1: Core LOS math + file wiring, Task 2: Grid construction + terrain height batch-fetch, Task 3: Per-frame cell-slice coverage update, Task 4: Ground overlay rendering, Task 5: Toggle button click handler (+17 more)

### Community 40 - "._update_sut_pattern_guidance"
Cohesion: 0.14
Nodes (14): _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG = 25deg (fgcore/gui/main_window.py), Called from _on_sample every telemetry sample while self._sut_pattern is active…, The smallest arc radius among segments' own turns, or None if the path has no…, _SUT_PATTERN_LOOKAHEAD_SEC (session 41, speed-scaled lookahead), _tightest_arc_radius_km(), format_cycle_duration(), pattern_cycle_status(), PatternCycleStatus (+6 more)

### Community 41 - "._to_pixel"
Cohesion: 0.16
Nodes (6): QPointF, The non-SUT emitters that were present during the recorded session, not just…, Adjusts _center_lat/_center_lon so that anchor_lat/anchor_lon keeps projecting…, Closest marker to pos within _MARKER_HIT_RADIUS_PX, if any - used by…, _star_polygon(), QPolygonF

### Community 42 - "map_view.py"
Cohesion: 0.14
Nodes (13): collections, contextMenuEvent() right-click menu, MarkerKind enum (emitter kinds), Custom-painted 2D map widget - either a real high-resolution world tile cache…, zoom_by()/set_locked()/fullscreen toggle, itertools, Bug: replay route re-decimated on every repaint, Per-emitter flight trails feature (+5 more)

### Community 43 - "action"
Cohesion: 0.12
Nodes (6): action(), Engages one autopilot axis mode, or disengages that axis if mode_value is "".…, Switches FlightGear's active view to a chase view of airborne emitter slot -…, Switches back to the default view (0 - the aircraft's own main/ cockpit view,…, Tops off every fuel tank the aircraft actually has, to its own capacity - a…, Disables FlightGear's own weather interpolation/live-fetch when enabled, so the…

### Community 44 - "Global Constraints"
Cohesion: 0.18
Nodes (9): Explicitly out of scope (per the spec), Global Constraints, Radar Detection Engine Implementation Plan, Task 10: Documentation, Task 1: Exact detection-probability formulas, Task 4: AccessReading gains the detection_probability field, Task 6: SUT RCS preset settings, Task 9: Radar preset picker (emitter dialog) + SUT RCS preset picker (+1 more)

### Community 45 - "fetch_map_tiles.py"
Cohesion: 0.05
Nodes (45): _apply_default_map_background() (main_window.py), MainWindow._refresh_markers(), _load_cached_pixmap (unified imagery/label tile loader), MapView._marker_at, MapView.set_reference_markers() / self._reference_markers, lonlat_to_tile(), lonlat_to_world_px(), meters_per_pixel() (+37 more)

### Community 46 - "FlightLogger"
Cohesion: 0.15
Nodes (4): FlightLogger, QObject, entries: list of {"marker_id", "kind", "name", "lat", "lon", "altitude_ft",…, A pattern starting or stopping, for the SUT (marker_id=None) or a specific…

### Community 47 - "Scene3DActorKind"
Cohesion: 0.36
Nodes (5): Task 9: `.gitignore` for custom model imports + `PROGRESS_LOG.md` entry, ModelAssignmentDialog, QDialog, The kinds of things the 3D view actually renders. Deliberately narrower than…, Scene3DActorKind

### Community 48 - "FlightGearViewContainer"
Cohesion: 0.18
Nodes (6): FlightGearViewContainer, QWidget, Keeps the embedded foreign window's actual size in sync with this container's -…, Wraps FlightGear's real render window (found by…, Forwards keyboard focus to the embedded window - Qt's own focus system can't…, Called whenever this pane STOPS being the visible one (main_window.py's…

### Community 49 - "pathlib"
Cohesion: 0.12
Nodes (14): main(), Persists the user's custom map background image (path + geographic bounds of…, Persists map markers (waypoints/destinations/ships/boats/emitters) to the same…, Scene3DBridge - the ONLY Python<->JS contact surface for the 3D view (see…, Scene3DPanel - the 3D battlespace view (see PRD.md/architecture.md), a peer of…, Persists small user-editable app settings (FlightGear's $FG_HOME path, needed…, json, Entry point: launches FlightCore. See README.md for how to launch FlightGear… (+6 more)

### Community 50 - "._paint_tiles"
Cohesion: 0.23
Nodes (3): Draws whatever world tile imagery is cached on disk (fgcore/data/tile_cache/,…, Shared by _load_tile_pixmap/_load_label_tile_pixmap - imagery and label overlay…, QPixmap

### Community 51 - "_DockablePanel"
Cohesion: 0.14
Nodes (12): Testing approach, Where it lives, _DockablePanel, _FloatingPanelWindow, QWidget, Shared "collapsible sections in a vertical scroll area" layout - used by the…, Launch controls plus everything that shows/drives the main aircraft's own…, Everything about the simulated targets, separate from the main aircraft's own… (+4 more)

### Community 52 - "LoggingPanel"
Cohesion: 0.19
Nodes (4): LoggingPanel, QGroupBox, Rebuilds the session combo's contents. MainWindow's _refresh_sessions feeds…, Explicitly selects session_id in the combo, if it's present - used right after…

### Community 53 - "fetch_srtm.py"
Cohesion: 0.13
Nodes (16): argparse, Delhi elevation grid (.npz), export_elevation_grid(), main(), Exports a plain numpy elevation grid (.npz) from a cached SRTM GeoTIFF (see…, fetch_srtm_geotiff(), main(), Crops a lat/lon bounding box out of OpenTopography's public SRTM_GL1 mirror… (+8 more)

### Community 54 - "flightgear_launcher.py"
Cohesion: 0.17
Nodes (9): Central configuration for the FlightGear <-> Python link. These values must…, MainWindow._on_autopilot_connected, MainWindow._on_flightgear_launch_requested, Embeds FlightGear's own render window inside FlightCore, once…, discover_aircraft(), Launches FlightGear as a subprocess with FlightCore's connection flags already…, Scans <fg_root>/Aircraft/*/*-set.xml (mirroring how FlightGear's own launcher…, Aircraft selection picker (discover_aircraft) (+1 more)

### Community 55 - "Cesium (CesiumJS)"
Cohesion: 0.17
Nodes (12): CesiumJS Chosen for 3D Rendering, Self-hosted Quantized-Mesh Terrain Pipeline, QWebEngineView + QWebChannel Embedding, SRTM/DTED Terrain Elevation Choice, Cesium (CesiumJS), DTED (Digital Terrain Elevation Data), Quantized Mesh (tile format), SRTM (Shuttle Radar Topography Mission) (+4 more)

### Community 56 - "ConsolePanel"
Cohesion: 0.40
Nodes (3): ConsolePanel, QWidget, Direct append, for callers that don't want to go through logging.

### Community 57 - "build_quantized_mesh.py"
Cohesion: 0.23
Nodes (11): build_tile_mesh(), build_tileset(), main(), Builds a self-hosted Cesium quantized-mesh terrain tile set from a cached SRTM…, (min_lon, min_lat, max_lon, max_lat) for tile (z, x, y) under Cesium's…, Samples a (GRID_SIZE+1)x(GRID_SIZE+1) regular grid of heights from band over…, tile_bounds(), tiles_covering_bounds() (+3 more)

### Community 58 - "Stage 1c: Real 3D Models (glTF, per-kind + custom import)"
Cohesion: 0.16
Nodes (12): Data model, Default models, Explicitly out of scope for this spec, `fgcore/models3d/model_manager.py` (new), Goal, Module layout (additions to the existing `scene3d`/`models3d` split), Stage 1c: Real 3D Models (glTF, per-kind + custom import), Storage (+4 more)

### Community 59 - "Connecting Workflow & Five-Tab Layout"
Cohesion: 0.06
Nodes (38): Autopilot Panel (Heading/Altitude/Speed), Connecting Workflow & Five-Tab Layout, Emitters Tab (Setup, Table, Control Dialog, Fast Feed, Chase View), Fuel & Weather Tab, Known Limitations, 2D Map Features (Imagery, Labels, Right-Click Menu), Map / FlightGear View / Replay / 3D Map Toggle, Navigation Panel & Fly-To Tracking (+30 more)

### Community 60 - "model_manager.py"
Cohesion: 0.18
Nodes (10): Exception, ModelAssignmentDialog - lets the user, per Scene3DActorKind, see the current 3D…, Enum, Data types for Stage 1c's per-kind 3D model assignment. See…, InvalidModelError, ModelManager - resolves which glTF model + scale each Scene3DActorKind uses…, Raised when a file offered for import isn't a usable glTF binary., hashlib (+2 more)

### Community 61 - "set_cell"
Cohesion: 0.17
Nodes (10): Task 8: Detection % column in the Emitters tab, Populates a live, at-a-glance list of every airborne emitter currently flying a…, Populates the Emitter Cross-Reference table - rebuilt by MainWindow every…, active_patterns is a list of {"marker_id", "name", "kind_label", "center_lat",…, QColor, Black or white, whichever contrasts better against rgb - standard relative-…, Updates one cell in place instead of replacing its QTableWidgetItem every call…, readable_text_color() (+2 more)

### Community 62 - "simulate_fg.py"
Cohesion: 0.18
Nodes (11): Event, Fast, fire-and-forget UDP position feed for airborne emitters. EXPERIMENTAL -…, Data Logging 'delay' investigated - by design, not a bug, Session 13 (cont.): Real live GUI review against simulator, Dev-only stand-in for a running FlightGear instance. Sends fake Generic…, Drops IAC negotiation-reply bytes a well-behaved client sends back after our…, run_fake_telnet_server(), run_udp_sender() (+3 more)

### Community 63 - "WaypointTargetDialog"
Cohesion: 0.25
Nodes (5): action(), QDialog, QDoubleSpinBox, _spin(), WaypointTargetDialog

### Community 64 - "Weight-on-Wheels Too Noisy for Safe-to-Bank Decision - Real Crash"
Cohesion: 0.20
Nodes (11): _SUT_PATTERN_SAFE_AGL_FT = 100ft (fgcore/gui/main_window.py), MainWindow._set_active_target, MainWindow._waypoint_queue, Weight-on-Wheels Too Noisy for Safe-to-Bank Decision - Real Crash, Fly-To Never Engaged Speed Hold/Altitude Hold Bug, Session 43 - Original Ground-Spin Fix, Session 44 - Ground-Spin Fix Correction (Heading Bug Must Actively Disengage), Session 48 - Weight-on-Wheels Noisy Signal Crash (+3 more)

### Community 65 - "AddEmitterDialog"
Cohesion: 0.13
Nodes (12): STK GettingStarted UAV/ship/radar/satellite scenario, MainWindow._on_emitter_added, AddEmitterDialog, QDialog, QDoubleSpinBox, _spin(), MapMarker (mast_height_agl_m, range_km), Scene3DBridge.emitter_style_updated signal (+4 more)

### Community 66 - "ReplayTransportBar"
Cohesion: 0.22
Nodes (5): _format_hms(), QWidget, Enables/disables every control - nothing to play until a session's samples have…, Called every replay tick while playing (or after a seek/pause/ stop) to keep…, ReplayTransportBar

### Community 67 - "Session 38: Pure-Pursuit Corner-Cutting Root Cause Found via Closed-Loop Simulation"
Cohesion: 0.16
Nodes (14): main_window.py _DEFAULT_PATTERN_PARAMS (removed, stale copy), WaypointAltitudeSpeedDialog (emitters_panel.py), DEFAULT_PATTERN_DIMENSIONS / DEFAULT_PATTERN_ALTITUDE_FT / DEFAULT_PATTERN_SPEED_KT (patterns_panel.py), MapPatternParamsDialog (patterns_panel.py), Bug: Two Copies of Default Pattern Dimensions Silently Drifted Apart, Bug: Pattern Progress Tied to Wall-Clock Time, Assumes Configured Speed, Bug: Pursuit Controller Cuts the Corner (Raw Odometry, No Path Feedback), Closed-Loop Turn-Rate-Limited Simulation (Standard-Rate 3 deg/s) (+6 more)

### Community 68 - "patterns_panel.py"
Cohesion: 0.22
Nodes (9): Dedicated "Patterns" section for authoring the three preset airborne-emitter…, 4-tab GUI reorganization (Flight/Aircraft/Emitters/System), Bug: embedded FlightGear view looked squeezed on resize, Bug: map's initial auto-fit zoom could lock wrong, Bug: main aircraft (SUT) never actually flew to a waypoint, Custom Waypoints card (_CustomWaypointsCard), Emitter-to-emitter cross-reference table, Right-click 'Fly Pattern Here' map context menu (+1 more)

### Community 69 - "main_window.py"
Cohesion: 0.14
Nodes (17): WaypointTargetDialog - asks for the altitude/speed the SUT should fly to reach…, UDP receiver for FlightGear's Generic Protocol telemetry stream. Runs as a…, Session 13 precedent: push registered emitters on reconnect, Bug: emitter-only session discarded from replay, Bug: replay ghost never cleared on disconnect, Bug: ghost state lost on disconnect, never resynced, Bug: re-enabling ghost toggle didn't show immediately, Bug: replay extrapolated before first real sample (+9 more)

### Community 70 - "emitters_panel.py"
Cohesion: 0.12
Nodes (15): AirborneEmitterControlDialog, AirborneEmitterControlDialog, Live table of every emitter (static/airborne/marine/ship) added via the map's…, MarkerKind, Enum, Active Routes overview table, Bug: adding 2nd waypoint jumped Navigation target prematurely, Chase-view-of-emitter investigation (shelved) (+7 more)

### Community 71 - "Self-hosted quantized-mesh terrain pipeline"
Cohesion: 0.20
Nodes (11): Az-El Mask technique, CesiumTerrainProvider layer.json Y-axis flip bug, FGAIAircraft direct per-frame position control mechanism, Self-hosted quantized-mesh terrain pipeline, STK Access model, architecture.md, EMITTER_REALISM_DESIGN.md, EXPLAINER.md (+3 more)

### Community 72 - "ReplayPanel"
Cohesion: 0.24
Nodes (3): QGroupBox, Restores the previously-selected session (if it's still in the new list) after…, ReplayPanel

### Community 73 - "flightcore_emitter_feed.xml"
Cohesion: 0.22
Nodes (9): _REPLAY_RESERVED_SLOT_COUNT (Replay Ghost Slot Split), flightcore_emitter_feed.xml, flightcore_emitter_view.xml (fgcore/protocol/), telemetry_protocol.xml (fgcore/protocol/), flightcore_emitters.nas (Nasal script), Chase View Malformed XML Comment Bug (Double-Hyphen), Session 58 - Chase View Malformed XML Comment Bug, test_protocol_xml_well_formed.py (+1 more)

### Community 74 - "._on_marker_remove_requested"
Cohesion: 0.17
Nodes (5): Task 7: Wire `MainWindow` (ModelManager instance, "Models..." button, dialog open flow), Small shared lookup for pattern-event logging (database.py's…, Builds and fully wires (but does not show) the 3D Models dialog - kept separate…, Right-click a marker on the map, choose "Remove" - see…, Clear All Emitter Patterns" button - stops every currently-pattern-following…

### Community 75 - "Scene3DBridge"
Cohesion: 0.08
Nodes (25): Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting), Python↔JS bridge changes, Data flow, Explicitly out of scope for this spec, Goal, Module layout, Open questions (deferred to implementation), Scope decisions (from brainstorming) (+17 more)

### Community 76 - "TelemetrySample"
Cohesion: 0.24
Nodes (3): QGroupBox, TelemetryPanel, TelemetrySample

### Community 77 - ".engage_kap140_altitude"
Cohesion: 0.22
Nodes (5): action(), action(), Sets the heading bug and engages the KAP 140's HDG mode, if the connected…, Sets the altitude target and engages the KAP 140's ALT mode, if the connected…, Gets the KAP 140 panel from STBY (state 5) to ACTIVE (state 6) - every mode…

### Community 78 - "_update_sut_pattern_guidance (main_window.py)"
Cohesion: 0.13
Nodes (20): AutopilotController.set_axis_mode, _on_clear_target() (main_window.py), _on_sample (main_window.py), _update_sut_pattern_guidance (main_window.py), EmittersPanel.add_route_waypoint, _pattern_flight_path (Segment-based exact closed-form curve, session 22), Bug: Fly-To Kept Re-Commanding Bearing After Arrival, Causing Sustained Orbit, Bug: Frozen Heading Bug Target Still Commanding Bank on Ground (+12 more)

### Community 79 - "EnvironmentPanel"
Cohesion: 0.13
Nodes (7): _CloudLayerRow, EnvironmentPanel, QDoubleSpinBox, QHBoxLayout, QWidget, One row of the Clouds card - coverage + base altitude + thickness for a single…, _spin()

### Community 80 - "Session 12 increment 4: airborne emitter live control via Nasal + dead reckoning"
Cohesion: 0.18
Nodes (13): certification/requirements/BASELINE_REQUIREMENTS.md, certification/CODING_STANDARD.md, certification/PSAC.md, TRACEABILITY.md, FlightGear Aircraft/Generic/generic-autopilot.xml, FlightGear Aircraft/Jaguar/Systems/jaguar-base.xml, FlightGear Nasal/route_manager.nas, DO-178C Level C ground-tooling scope decision (+5 more)

### Community 81 - "controller.py"
Cohesion: 0.11
Nodes (19): Static Analyzability & Determinism Rules, datetime, compute_time_warp_seconds(), Autopilot control over FlightGear's telnet property-tree interface. Property…, Pure function of its inputs (mirrors build_launch_args's own "pure, so directly…, flightcore_emitters.nas, Airborne emitter cap raised from 8 to 32, Bug: clear_airborne_emitter never hid the model (+11 more)

### Community 82 - "logger.py"
Cohesion: 0.22
Nodes (9): WAL Journal Mode (fgcore/flightlog/database.py connect()), Background SQLite writer for telemetry samples. Samples arrive at up to…, MarkerStore Per-Call SQLite Connection Bug, Double start_session Silent-Abandon Bug, logger.stop() Thread-Wait Return Value Discarded Bug, Flight Logger Writer Thread Unhandled-Exception Bug, Session 56 - Telnet Batching & MarkerStore Connection Fix, test_telnet_batching_latency.py / test_telnet_batch_correctness.py (+1 more)

### Community 83 - "waypoints_to_segments"
Cohesion: 0.07
Nodes (25): Nasal turn-anticipation FMS script (user reference), _pattern_feasibility_note(), _pattern_flight_path(), A pattern (or custom route) started from the Patterns tab -…, The main-aircraft equivalent of _on_pattern_start_requested above - pre-made…, The dedicated "Stop SUT Pattern" button - also called on natural pattern…, The map's right-click "Fly Pattern Here" (MapView. contextMenuEvent) - "right-…, Builds the actual flight path (see fgcore/mapping/emitters.py's… (+17 more)

### Community 84 - "._on_airborne_emitter_tick"
Cohesion: 0.14
Nodes (18): MainWindow._on_airborne_emitter_edited, MainWindow._on_airborne_route_stop, A route/pattern-following emitter (state["segments"] set) evaluates its exact…, Straight-line distance from the emitter's current position to the end of its…, _segment_remaining_distance_km(), compute_bank_deg(), compute_pitch_deg(), position_at_elapsed_time() (+10 more)

### Community 85 - "recover_cursor_from_embedded_window"
Cohesion: 0.29
Nodes (7): _get_window_thread_id(), Forwards keyboard focus to the embedded foreign window - Qt's own focus system…, Click-and-drag "look around" inside FlightGear's own 3D view is a standard…, recover_cursor_from_embedded_window(), set_window_focus(), Bug: Launch-Time Input Lockout (SetFocus Cross-Thread Restriction), Rationale: Win32 AttachThreadInput Needed for Cross-Thread Focus/Cursor Ops

### Community 86 - "initial_bearing_deg"
Cohesion: 0.07
Nodes (35): Aircraft Antenna Array Geometry Implementation Plan, Final Notes for Whoever Executes This Plan, Task 7: Wire detection computation into the existing throttled LOS path, Task 4: Wire RWR detection into the 1Hz LOS loop + "SUT RWR"/"Emitter RWR" columns, Integration points (this sub-project only), Data flow, A real gap this spec must close first, Data flow (+27 more)

### Community 87 - "AirborneEmitterControlDialog"
Cohesion: 0.29
Nodes (3): AirborneEmitterControlDialog, Manual position/heading/speed control plus a waypoint-route mode and a live…, Appends one row to the route table - the shared tail end of both the manual…

### Community 88 - "._paint_pattern_previews"
Cohesion: 0.32
Nodes (4): QColor, Draws each active pattern's TRUE shape (a dense polyline from…, The color an airborne emitter's marker glyph/trail/pattern preview should paint…, Color for an emitter's dashed planned-pattern outline. Using the exact same RGB…

### Community 89 - "flightcore_emitters.nas (Nasal companion script)"
Cohesion: 0.32
Nodes (8): AutopilotController.view_airborne_emitter(slot), build_launch_args, flightcore_emitters.nas (Nasal companion script), Experimental Airborne-Emitter Chase View (type="lookat" View 101), Bug: Emitter Shows on Map but Never in FlightGear (Missing/Stale Nasal Install), Bug: Raised Slot Count Not Picked Up Without Script Reinstall + Restart, /sim/flightcore/script-slot-count property, Session 35: Map Pattern-Stop Actions, Stale Emitter-Script Slot Diagnostic, Experimental Chase View

### Community 90 - "MapMarker"
Cohesion: 0.31
Nodes (3): Task 5: MapMarker + database schema for radar presets, MapMarker, flush_current()

### Community 91 - "ManageSessionsDialog"
Cohesion: 0.29
Nodes (4): ManageSessionsDialog, QDialog, sessions: (session_id, label, date_str) tuples - MainWindow builds these from…, The session_ids currently checked - used both by the real button click and…

### Community 92 - "route_manager_panel.py"
Cohesion: 0.18
Nodes (12): csv, Route Manager: drives FlightGear's own built-in route manager via its…, load_major_airports(), Loads the bundled major-airports list for use as preloaded map markers when…, gzip, Session 1: initial feature build-out, re, _haversine_m() (+4 more)

### Community 93 - "FlightCore Exit Never Actually Stopped FlightGear Bug"
Cohesion: 0.33
Nodes (7): AutopilotController.stop() terminate() Fallback Hardening, MainWindow.closeEvent, FlightGearLauncher.force_stop() (kill() directly), FlightCore Exit Never Actually Stopped FlightGear Bug, Session 24 Orphan fgfs.exe Incident (Cited), Session 45 - FlightCore Exit Never Stopped FlightGear, test_exit_fixes.py

### Community 94 - ".set_airborne_emitter_position"
Cohesion: 0.29
Nodes (4): _airborne_emitter_path(), action(), Moves airborne emitter slot (0..AIRBORNE_EMITTER_SLOT_COUNT-1) to the given…, Parks a slot back at 0,0 (mid-ocean - the model's own range animation hides…

### Community 95 - "Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model"
Cohesion: 0.29
Nodes (7): FlightLogger, Bug: 16-Sided Polygon Waypoints Too Short for 1.5km Arrival Threshold, Emitter Model Path Setting (custom aircraft model for airborne emitters), FlightLogger Batching (1s/50-sample flush) Reviewed - No Change Needed, _pattern_waypoints (16-sided polygon generator, replaced), Rationale: FlightLogger's Two Separate Commits Deliberately Not Merged, Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model

### Community 96 - "Bug: Sequential Blocking Telnet Round-Trips Exceed Nasal Interpolation Budget"
Cohesion: 0.33
Nodes (6): AutopilotController.set_airborne_emitter_position, clear_airborne_emitter (invalidates per-slot memo), Bug: Sequential Blocking Telnet Round-Trips Exceed Nasal Interpolation Budget, _last_sent_emitter_state (per-slot memoization of last sent fields), orientation/roll-deg property (per-emitter, telnet-pushed), Session 34: Emitter 'Start Stop Start Stop' Stutter Root-Caused and Fixed

### Community 97 - "math"
Cohesion: 0.15
Nodes (11): RwrScopePanel - a circular, cockpit-style RWR (Radar Warning Receiver) scope: 8…, Shared in-place QTableWidgetItem update helper. Several live tables in this app…, radar_equation_constant(), Radar detection-probability engine - a physically-grounded layer on top of…, The algebraic inverse of detection_probability_from_snr: the linear SNR needed…, Derives the radar system's own physical constant K (folding in transmit power,…, required_snr_for_pd(), math (+3 more)

### Community 98 - "._on_autopilot_property_result"
Cohesion: 0.29
Nodes (3): See _EMITTER_SCRIPT_CHECK_PATH's own comment and _on_autopilot_connected's call…, See _ENGINE_RUNNING_CHECK_PATH's own comment - fires once,…, See _EMITTER_SCRIPT_SLOT_COUNT_PATH's own comment - warns when an OLDER copy of…

### Community 100 - "fgcore/protocol/telemetry_protocol.xml"
Cohesion: 0.22
Nodes (9): Declared External Interface Paths Rule, engage_kap140_heading()/engage_kap140_altitude(), fgcore/protocol/telemetry_protocol.xml, FlightGear kap140-dlg.xml, FlightGear kap140-proprules.xml, Bendix/King KAP 140 autopilot integration, Session 3: real FlightGear connectivity root-caused and fixed, Session 4: aircraft icon + Fly To autopilot conflict fix (+1 more)

### Community 101 - ".__init__"
Cohesion: 0.13
Nodes (7): Task 3: Wire the scope into MainWindow's dock/float pattern and 1Hz loop, _ConnectionBar, Re-scans FG_ROOT/the custom aircraft folder for *-set.xml files and repopulates…, The "Dock to Main Window" / "Pop Out" button on a _DockablePanel - reparents it…, NavigationPanel, QGroupBox, Shows live progress toward whatever the aircraft is currently supposed to be…

### Community 102 - "ModelManager"
Cohesion: 0.29
Nodes (8): Task 1: `Scene3DActorKind` + `ModelAssignment` data types, Task 6: `ModelAssignmentDialog`, UI/UX flow, ModelAssignment, ModelManager, A model_assignments row -> the absolute path to hand Cesium. A default row…, (absolute model path, scale) for kind - the absolute path is resolved here, at…, _resolve_row_path()

### Community 103 - "MarkerStore"
Cohesion: 0.17
Nodes (5): Explicitly out of scope (per the spec), Stage 1c: Real 3D Models Implementation Plan, MarkerStore, Path, Persists several markers' positions in one shared transaction - see…

### Community 104 - "UdpTelemetryReceiver"
Cohesion: 0.31
Nodes (4): QObject, Owns the worker + QThread lifecycle; this is what the GUI talks to., UdpTelemetryReceiver, UdpTelemetryWorker

### Community 105 - "One-way Dependency Boundary Rule"
Cohesion: 0.40
Nodes (5): One-way Dependency Boundary Rule, fgcore/models3d/ module, fgcore/scene3d/ module, Scene3DBridge (essentials summary), Staged Build Plan (1a-2, essentials)

### Community 106 - "._apply_default_map_background"
Cohesion: 0.29
Nodes (4): _dir_has_content(), Path, Cheap "has this been fetched at all" check shared by every…, Picks whatever real map source is actually available, in priority order, with…

### Community 107 - "telnet_client.py"
Cohesion: 0.11
Nodes (22): contextlib, list_property_children(), list_children(), Minimal client for FlightGear's telnet property-tree interface. We deliberately…, _read_multiline(), UdpTelemetryWorker.run() (fgcore/network/), progress/HOW_TO_USE.md, progress/INSTALL.md (+14 more)

### Community 108 - "3D Map Battlespace View (Cesium)"
Cohesion: 0.20
Nodes (11): CesiumTerrainProvider Zoom-Pyramid Gotcha (--min-zoom must be 0), Terrain Tile Generation Pipeline, 3D Map Axis View-Snap Controls (X/Y/Z), CESIUM_BASE_URL Manual Override, CesiumJS Loaded from jsDelivr CDN, QWebChannel Integration (qrc qwebchannel.js), Self-Hosting CesiumJS (Deferred Follow-up), 3D Map Zoom Controls (+/-) (+3 more)

### Community 109 - "Python Environment Setup (venv + requirements.txt)"
Cohesion: 0.40
Nodes (5): Python Environment Setup (venv + requirements.txt), openpyxl (Excel Export), PySide6 (GUI Framework), Excel Export Dependency (openpyxl), Qt/GUI Dependencies (PySide6, PySide6-Addons)

### Community 110 - "Emitter (placed threat/target object)"
Cohesion: 0.50
Nodes (4): Emitter (placed threat/target object), FGAIAircraft (glossary entry), glTF (3D model format), SUT (System Under Test)

### Community 111 - ".import_custom_model"
Cohesion: 0.36
Nodes (6): Path, Deletes the custom .glb a non-default row points at, if it lives under…, Checks path is a well-formed .glb container with at least one mesh. Raises…, Absolute on-disk path -> the repo-relative POSIX string actually persisted in…, _to_stored_path(), _validate_glb()

### Community 112 - "Scene3DBridge.entity_updated signal"
Cohesion: 0.50
Nodes (4): Scene3DBridge.entity_updated signal, scene.js entity smoothing (manual lerp, ENTITY_SMOOTH_DURATION_MS), scene.js updateAxisTriadPosition, Manual wall-clock lerp chosen over Cesium SampledPositionProperty/viewer.clock

### Community 113 - "Memory"
Cohesion: 0.50
Nodes (3): npx, Memory, @modelcontextprotocol/server-memory

### Community 114 - "Graphify Knowledge Graph"
Cohesion: 0.67
Nodes (3): GRAPH_REPORT.md, Graphify Knowledge Graph, graphify-out/wiki/index.md

### Community 115 - "_MapBoundsDialog"
Cohesion: 0.29
Nodes (3): _MapBoundsDialog, QDialog, Asks for the geographic coordinates of a loaded image's edges.

### Community 116 - "MapBackground"
Cohesion: 0.33
Nodes (3): MapBackground, MapBackgroundStore, Path

### Community 117 - "Live Latency Readouts Feature (SUT + Per-Emitter)"
Cohesion: 0.33
Nodes (6): AutopilotController.command_timed Signal, _on_command_timed (fgcore/gui/main_window.py), 4-Emitter-Cap Investigation (No Bug Found, Ruled Out), Live Latency Readouts Feature (SUT + Per-Emitter), Session 55 - Live Latency Readouts, test_latency_display.py

### Community 118 - "Telnet Command Queue Serialization Bug (3-4s Latency Root Cause)"
Cohesion: 0.50
Nodes (5): AutopilotController._run, AutopilotController._submit, TelnetPropertyClient.batch() context manager, TCP_NODELAY on telnet socket (connect()), Telnet Command Queue Serialization Bug (3-4s Latency Root Cause)

### Community 119 - "interpolate_recorded_trajectory"
Cohesion: 0.67
Nodes (3): angle_diff_deg, interpolate_recorded_trajectory, flightcore_emitters.nas

### Community 120 - "scene.js cameraViewCenter"
Cohesion: 0.67
Nodes (3): scene.js cameraViewCenter, scene.js currentTriadOrigin (replaced), scene.js snapCameraToAxis

### Community 125 - "PropertyTreePanel"
Cohesion: 0.21
Nodes (7): _child_path(), PropertyTreePanel, QWidget, (Re)builds just the root "/" node, collapsed with one placeholder child so it's…, PropertyNode, One line of an `ls` reply - a child of the path that was listed., QTreeWidgetItem

### Community 156 - "rcs_at_aspect"
Cohesion: 0.43
Nodes (6): Task 2: Aspect-dependent RCS presets, Task 3: Radar presets + the full detection computation, Built-in aspect-dependent radar-cross-section (RCS) presets for the…, Linear interpolation between the two nearest table points for the given aspect…, rcs_at_aspect(), RcsPreset

### Community 157 - "Third-Party 3D Model Assets"
Cohesion: 0.29
Nodes (6): Cesium_Air.glb, dutch_ship_medium.glb, military_fighterjet.glb, military_tank.glb, ocean_buoy.glb, Third-Party 3D Model Assets

### Community 160 - "fgcore/protocol/flightcore_emitters.nas"
Cohesion: 0.22
Nodes (11): Airborne Emitter Live Control Requirements (REQ-EM-100..130), Autopilot Command Logic Requirements (REQ-AP-*), Known Coverage Gaps in Baseline, REQ-EM-120 Visual Rendering Gap, AutopilotController._last_sent_emitter_state, AutopilotController.set_airborne_emitter_position, fgcore/protocol/flightcore_emitters.nas, UdpEmitterFeedSender.send (+3 more)

### Community 161 - "MainWindow._update_los_readings"
Cohesion: 0.33
Nodes (6): _emitter_lat_lon_height_m helper, MainWindow._update_los_readings, Scene3DBridge.access_updated signal, LOS Slice B scope: SUT-vs-emitter first, emitter-vs-emitter later, test_los_emitter_vs_emitter.py, test_los_wiring_python.py

### Community 162 - "build_launch_args"
Cohesion: 0.40
Nodes (4): ConnectionSettings, build_launch_args(), Builds fgfs.exe's argument list - a pure function of its inputs, so it's…, FlightGear Launch/Stop Controls

### Community 163 - "Aircraft Antenna Array Geometry — Design Spec"
Cohesion: 0.25
Nodes (7): Aircraft Antenna Array Geometry — Design Spec, Antenna geometry, Data flow, Data model, Goal, Non-goals (explicitly out of scope for this spec), Testing approach

### Community 166 - "benchmark_telnet.py"
Cohesion: 0.15
Nodes (13): BASELINE_REQUIREMENTS.md, Airborne emitter visibility closed with real screenshot, Bug: _drain_pending fixed quiet-window race, FlightGear stock Nasal/tanker.nas, Bug: missing 'load' node create/remove trigger for model manager, Bug: emitter model was a marker buoy, not aircraft-shaped, Session 13 (cont.): Live-tested airborne emitter visibility, Session 14: Telnet reply-desync race fixed for real (+5 more)

### Community 168 - "WaypointAltitudeSpeedDialog"
Cohesion: 0.33
Nodes (4): QDialog, Prompts for altitude/speed at the moment a waypoint is added via the map's…, Appends (lat, lon) to marker_id's control dialog route table, opening (or…, WaypointAltitudeSpeedDialog

### Community 169 - "prepare_offline_bundle.py"
Cohesion: 0.47
Nodes (5): download_python_installer(), download_wheels(), main(), Prepares everything needed to set up the terrain-tile toolchain (see README.md…, subprocess

### Community 170 - "_browse_row"
Cohesion: 0.40
Nodes (4): _browse_row(), QHBoxLayout, QLineEdit, QPushButton

### Community 171 - "compute_time_warp_seconds (controller.py)"
Cohesion: 0.33
Nodes (7): AutopilotController.set_time_of_day, compute_gmt_time_string (removed, controller.py), compute_time_warp_seconds (controller.py), environment_panel.py (Fuel & Weather tab), Bug: /sim/time/gmt Guess Was Wrong; Correct Property Is /sim/time/warp, Session 37: Auto Start Engine(s) Option; Morning/Noon/Evening/Night Presets (Original, Later Fixed), Session 40: Time of Day Presets Used Wrong FlightGear Property

### Community 172 - "Open Items and Assumptions Register (Section 7)"
Cohesion: 0.33
Nodes (6): Configuration Management Baseline (Section 6, 'Rev 0'), Open Items and Assumptions Register (Section 7), Relationship to the Certified Target (Section 2), Software Level (Working Assumption: Level C), Traceability Coverage Notes, Bulk 'Not Yet Verified' Status

### Community 174 - "README.md"
Cohesion: 0.22
Nodes (8): _airborne_emitter_state, AutopilotController.set_airborne_emitter_position, Direct Control Mode (external position writes), Live 2D Map (Web Mercator, offline tiles), fgcore/ Project Layout, SQLite Flight Logging & Export, Telemetry via FlightGear Generic Protocol over UDP, Telnet Property-Tree Autopilot Control

## Ambiguous Edges - Review These
- `Live Latency Readouts Feature (SUT + Per-Emitter)` → `Session 6 - Original Performance Tab (Removed Session 12, Cited)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: cites
- `Python 3.12/3.14 PATH conflict (recurring environment issue)` → `zoomOutButton copy-paste bug (both buttons zoomed in)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to
- `test_session61_bugsweep.py / test_session61_bugsweep2.py` → `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to

## Knowledge Gaps
- **249 isolated node(s):** `npx`, `@modelcontextprotocol/server-memory`, `imageryProvider`, `viewer`, `INDIA_BOUNDS` (+244 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 925 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **46 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `Live Latency Readouts Feature (SUT + Per-Emitter)` and `Session 6 - Original Performance Tab (Removed Session 12, Cited)`?**
  _Edge tagged AMBIGUOUS (relation: cites) - confidence is low._
- **What is the exact relationship between `Python 3.12/3.14 PATH conflict (recurring environment issue)` and `zoomOutButton copy-paste bug (both buttons zoomed in)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `test_session61_bugsweep.py / test_session61_bugsweep2.py` and `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **Why does `MainWindow` connect `MainWindow` to `database.py`, `EmittersPanel`, `RwrScopePanel`, `check_access_straight_line`, `AppSettingsStore`, `FlightGearLauncherPanel`, `_CustomWaypointsCard`, `AutopilotPanel`, `AutopilotController`, `._apply_replay_position`, `MapPanel`, `FlightGearLauncher`, `EmitterIdentityRegistry`, `._refresh_markers`, `RouteManagerPanel`, `Aircraft Antenna Array Geometry — Design Spec`, `UdpEmitterFeedSender`, `._update_sut_pattern_guidance`, `FlightLogger`, `Scene3DActorKind`, `FlightGearViewContainer`, `pathlib`, `_DockablePanel`, `LoggingPanel`, `ConsolePanel`, `Stage 1c: Real 3D Models (glTF, per-kind + custom import)`, `WaypointTargetDialog`, `ReplayTransportBar`, `main_window.py`, `emitters_panel.py`, `ReplayPanel`, `._on_marker_remove_requested`, `Scene3DBridge`, `TelemetrySample`, `EnvironmentPanel`, `waypoints_to_segments`, `._on_airborne_emitter_tick`, `initial_bearing_deg`, `MapMarker`, `ManageSessionsDialog`, `._on_autopilot_property_result`, `CollapsibleSection`, `.__init__`, `ModelManager`, `MarkerStore`, `UdpTelemetryReceiver`, `._apply_default_map_background`, `MapBackground`, `PropertyTreePanel`?**
  _High betweenness centrality (0.196) - this node is a cross-community bridge._
- **Why does `MapView` connect `MapView` to `map_panel.py`, `.record_emitter_position`, `.set_replay_emitters`, `.set_replay_route`, `emitters_panel.py`, `._to_pixel`, `map_view.py`, `.clear_emitter_trail`, `QPainter`, `._paint_tiles`, `_MapBoundsDialog`, `MapPanel`, `._paint_pattern_previews`, `MapMarker`, `EmitterIdentityRegistry`?**
  _High betweenness centrality (0.110) - this node is a cross-community bridge._
- **Why does `3D Map Battlespace View (Cesium)` connect `3D Map Battlespace View (Cesium)` to `Connecting Workflow & Five-Tab Layout`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._
- **Are the 57 inferred relationships involving `MainWindow` (e.g. with `Global Constraints` and `Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting)`) actually correct?**
  _`MainWindow` has 57 INFERRED edges - model-reasoned connections that need verification._