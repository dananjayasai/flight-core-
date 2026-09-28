# Graph Report - Flight Core V2  (2026-09-28)

## Corpus Check
- 102 files · ~261,047 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 24 file(s) not represented in the graph (top: .terrain 13, .xml 3, (none) 2)

## Summary
- 2045 nodes · 3622 edges · 159 communities (119 shown, 40 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 256 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `b0d6b83e`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- database.py
- Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model
- EmittersPanel
- Telnet Command Queue Serialization Bug (3-4s Latency Root Cause)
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
- Session 12 increment 1: two-screen GUI overhaul, collapsible sidebar, Performance tab removed
- benchmark_telnet.py
- MapMarker
- Session 61 - Zoom-Out Floor Removed & Whole-Codebase Bug Sweep
- Session 30: Waypoints for Any Airborne Emitter; Fly-To Never-Disengages Orbit Bug
- main_window.py
- ._on_airborne_emitter_tick
- RouteManagerPanel
- destination_point_deg
- window_embed.py
- background.py
- Session 28: Review of Sessions 25-28 Replay Fixes
- _on_pattern_fly_with_sut_requested (main_window.py)
- viewshed.js
- build_airport_list.py
- ._update_sut_pattern_guidance
- map_view.py
- action
- PropertyTreePanel
- fetch_map_tiles.py
- FlightLogger
- Scene3DActorKind
- FlightGearViewContainer
- ._paint_tiles
- project_onto_path_km
- .__init__
- LoggingPanel
- build_quantized_mesh.py
- flightgear_launcher.py
- Cesium (CesiumJS)
- UdpTelemetryReceiver
- Scene3DPanel
- Stage 1c: Real 3D Models (glTF, per-kind + custom import)
- Connecting Workflow & Five-Tab Layout
- model_manager.py
- README.md
- simulate_fg.py
- PatternsPanel
- WaypointTargetDialog
- AddEmitterDialog
- ReplayTransportBar
- Session 60 - Pattern Color, Zoom Buttons, Pattern Start/Stop Logging
- patterns_panel.py
- Session 11: DO-178C Level C foundation + repo placed under git
- logger.py
- UdpEmitterFeedSender
- ReplayPanel
- 3D Map Battlespace View (Cesium)
- ls Reply Format & Two Real Telnet Client Bugs (Session 13)
- Scene3DBridge
- TelemetrySample
- .engage_kap140_altitude
- _update_sut_pattern_guidance (main_window.py)
- EnvironmentPanel
- .__init__
- controller.py
- Patterns Tab (Circle/Racetrack/Figure-8, Pursuit Guidance)
- telnet_client.py
- ._on_pattern_start_requested
- recover_cursor_from_embedded_window
- ._on_sample
- Self-hosted quantized-mesh terrain pipeline
- ._paint_pattern_previews
- Map / FlightGear View / Replay / 3D Map Toggle
- Session 54 Milestone 1 - Emitter Identity & Performance Fixes
- ManageSessionsDialog
- _PatternCard
- FlightCore Exit Never Actually Stopped FlightGear Bug
- .set_airborne_emitter_position
- export_elevation_grid.py
- MapPatternParamsDialog
- Bug: embedded FlightGear view looked squeezed on resize
- ._on_autopilot_property_result
- CollapsibleSection
- Bug: _drain_pending fixed quiet-window race
- NavigationPanel
- ModelManager
- MarkerStore
- emitters.py
- One-way Dependency Boundary Rule
- fetch_srtm.py
- ConsolePanel
- waypoints_to_segments
- Python Environment Setup (venv + requirements.txt)
- Emitter (placed threat/target object)
- compute_time_warp_seconds (controller.py)
- Scene3DBridge.entity_updated signal
- Memory
- Graphify Knowledge Graph
- ._run_one
- ._apply_default_map_background
- _MapBoundsDialog
- ._marker_at
- interpolate_recorded_trajectory
- scene.js cameraViewCenter
- Python 3.12/3.14 PATH conflict (recurring environment issue)
- India Satellite Base Map
- MainWindow._on_marker_remove_requested
- MainWindow._on_replay_stop_requested
- Session 9: India-scoped map, live navigation readout, trail/layout fixes, offline map background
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
- Session 21: Map-click waypoint building for emitters
- Third-Party 3D Model Assets

## God Nodes (most connected - your core abstractions)
1. `MainWindow` - 149 edges
2. `MapView` - 86 edges
3. `AutopilotController` - 38 edges
4. `MapPanel` - 34 edges
5. `MapMarker` - 31 edges
6. `AppSettingsStore` - 30 edges
7. `EmittersPanel` - 29 edges
8. `TelnetPropertyClient` - 27 edges
9. `FlightGearLauncherPanel` - 26 edges
10. `Scene3DActorKind` - 23 edges

## Surprising Connections (you probably didn't know these)
- `Nasal turn-anticipation FMS script (user reference)` --semantically_similar_to--> `waypoints_to_segments()`  [INFERRED] [semantically similar]
  progress/PROGRESS_LOG.md → fgcore/mapping/emitters.py
- `Data flow` --references--> `AccessReading`  [INFERRED]
  docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md → fgcore/los/engine.py
- `Storage` --references--> `_migrate()`  [INFERRED]
  docs/superpowers/specs/2026-09-25-stage-1c-custom-3d-models-design.md → fgcore/flightlog/database.py
- `Testing approach` --references--> `_migrate()`  [INFERRED]
  docs/superpowers/specs/2026-09-25-stage-1c-custom-3d-models-design.md → fgcore/flightlog/database.py
- `Global Constraints` --references--> `insert_marker()`  [INFERRED]
  docs/superpowers/plans/2026-09-25-stage-1c-custom-3d-models.md → fgcore/flightlog/database.py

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

## Communities (159 total, 40 thin omitted)

### Community 0 - "database.py"
Cohesion: 0.06
Nodes (66): Connection, Task 2: `model_assignments` table + database.py CRUD functions, clear_map_background(), connect(), delete_all_markers(), delete_marker(), delete_model_assignment(), delete_session() (+58 more)

### Community 1 - "Session 33: SUT Pursuit/Lookahead Guidance Replaces Polygon Fly-To; Bank Angle; Custom Model"
Cohesion: 0.05
Nodes (44): FlightLogger, FlightLogger.log_emitter_snapshot, AutopilotController.set_airborne_emitter_position, AutopilotController.view_airborne_emitter(slot), clear_airborne_emitter (invalidates per-slot memo), main_window.py _DEFAULT_PATTERN_PARAMS (removed, stale copy), WaypointAltitudeSpeedDialog (emitters_panel.py), DEFAULT_PATTERN_DIMENSIONS / DEFAULT_PATTERN_ALTITUDE_FT / DEFAULT_PATTERN_SPEED_KT (patterns_panel.py) (+36 more)

### Community 2 - "EmittersPanel"
Cohesion: 0.06
Nodes (16): AirborneEmitterControlDialog, EmittersPanel, _PatternGeneratorDialog, QDialog, QWidget, Prompts for altitude/speed at the moment a waypoint is added via the map's…, Manual position/heading/speed control plus a waypoint-route mode and a live…, Appends one row to the route table - the shared tail end of both the manual… (+8 more)

### Community 3 - "Telnet Command Queue Serialization Bug (3-4s Latency Root Cause)"
Cohesion: 0.06
Nodes (33): AutopilotController.command_timed Signal, AutopilotController._run, AutopilotController._submit, AutopilotController._last_sent_emitter_state, AutopilotController.set_airborne_emitter_position, _on_command_timed (fgcore/gui/main_window.py), TelnetPropertyClient.batch() context manager, TCP_NODELAY on telnet socket (connect()) (+25 more)

### Community 4 - "EmitterIdentityRegistry"
Cohesion: 0.14
Nodes (11): Called once by MainWindow right after constructing both this panel and its…, _color_for_index(), EmitterIdentity, EmitterIdentityRegistry, Stable per-airborne-emitter visual identity. Each airborne emitter gets a…, Idempotent: calling this again for a marker_id that already has an identity…, Called when an emitter is removed - purely a memory-bound cleanup (an all-…, Called on disconnect/relaunch - matches every OTHER piece of per-session… (+3 more)

### Community 5 - "pyside6_qtcore"
Cohesion: 0.08
Nodes (24): AppSettingsStore.get/set_auto_start_engine_enabled, fgcore/gui/style.qss, AddEmitterDialog - the map's right-click "Add Emitter" submenu used to ask only…, In-app console: shows Python logging output, uncaught exceptions, and anything…, Launch/Stop/status controls for FlightGear itself, shown above the map on the…, Embeds FlightGear's own render window inside FlightCore, once…, ManageSessionsDialog - lets the user permanently delete old flight-log sessions…, Scene3DBridge - the ONLY Python<->JS contact surface for the 3D view (see… (+16 more)

### Community 6 - "ElevationGrid"
Cohesion: 0.06
Nodes (35): Mechanism (revised 2026-09-27, twice, after empirical API testing), Explicitly out of scope (this sub-project), Goal, Integration points (this sub-project only), Radar Detection Engine — Design Spec, Testing approach, Why these specific formulas (not invented ones), _emitter_lat_lon_height_m helper (+27 more)

### Community 7 - "MainWindow"
Cohesion: 0.06
Nodes (6): MainWindow, Real per-command telnet round-trip time (AutopilotController. command_timed -…, Route table Apply, from the control dialog's "Start Route" button (which always…, View This Emitter (3rd Person)" - experimental, see…, Records every currently-placed emitter's position/heading/speed that's actually…, QMainWindow

### Community 8 - "emitters_panel.py"
Cohesion: 0.07
Nodes (30): certification/requirements/BASELINE_REQUIREMENTS.md, AirborneEmitterControlDialog, Live table of every emitter (static/airborne/marine/ship) added via the map's…, airborne_state maps marker id -> {"altitude_ft", "heading_deg", "speed_kt"}…, Populates a live, at-a-glance list of every airborne emitter currently flying a…, Populates the Emitter Cross-Reference table - rebuilt by MainWindow every…, active_patterns is a list of {"marker_id", "name", "kind_label", "center_lat",…, QColor (+22 more)

### Community 9 - "PRD.md"
Cohesion: 0.07
Nodes (29): AccessReading data model, One-way Dependency Direction (3D depends on core, not vice versa), Emitter Realism Fork — Decided (FGAIAircraft over per-emitter JSBSim), Known Open Fork: SUT-equivalent Emitter Telemetry, ModelAssignment dataclass, fgcore/scene3d + models3d Module Layout, Scene3DBridge (QObject), Staged Build Plan (1a-2, full) (+21 more)

### Community 10 - "initial_bearing_deg"
Cohesion: 0.09
Nodes (30): Static Analyzability & Determinism Rules, _update_sut_pattern_guidance (fgcore/gui/main_window.py), _arc_center_km(), _closest_point_on_arc_km(), compute_aoa_deg(), compute_emitter_cross_readings(), compute_emitter_readings(), compute_range_km() (+22 more)

### Community 11 - "MapView"
Cohesion: 0.07
Nodes (7): MapView, QWidget, Appends to marker_id's own trail, creating it on first use - called every…, Drops marker_id's trail entirely - called when that emitter's marker is…, Hides every replay-related layer (route, position, replayed emitters) at once…, The full recorded path for the currently-loaded replay session - set once when…, entries: marker_id -> (lat, lon, heading_deg, kind_value, name) for every…

### Community 12 - "AppSettingsStore"
Cohesion: 0.11
Nodes (6): AppSettingsStore, Path, Whether to pass --config=flightcore_emitter_view.xml when launching FlightGear…, Whether to add --generic=socket,in,...,flightcore_emitter_feed when launching…, Whether to add --prop:/sim/presets/running=true when launching FlightGear via…, The FlightGear model (relative to FG_ROOT, or an add-on aircraft's own…

### Community 13 - "QPainter"
Cohesion: 0.13
Nodes (10): One independent trail per airborne emitter - same fading-line technique as the…, Shared fading-line renderer behind _paint_trail/ _paint_emitter_trails -…, Shared "rotated airplane glyph + halo + upright label" renderer behind…, The whole loaded session's path, drawn once at a uniform (non-fading) alpha -…, The non-SUT emitters that were present during the recorded session, not just…, Dynamic map legend listing each airborne emitter's identity, the main aircraft,…, _star_polygon(), QPainter (+2 more)

### Community 14 - "FlightGearLauncherPanel"
Cohesion: 0.07
Nodes (7): _browse_row(), FlightGearLauncherPanel, QGroupBox, QHBoxLayout, Repopulates the aircraft combo (called by MainWindow after scanning FG_ROOT/the…, QLineEdit, QPushButton

### Community 16 - "AutopilotPanel"
Cohesion: 0.08
Nodes (11): AutopilotPanel, _AxisModeRow, QGroupBox, QWidget, Loads a path (e.g. from PropertyTreePanel double-click) into the Custom…, Routes one polled telnet property value to the row that displays it., Routes an out-of-band mode engagement (Fly To / a SUT pattern, via lock_path -…, Reflects a heading-bug value set out-of-band (Fly To) in the Heading row's… (+3 more)

### Community 17 - "TelnetPropertyClient"
Cohesion: 0.14
Nodes (8): Suppresses set()'s per-call drain for the duration of the block, replacing it…, Lists path's direct children (FlightGear's `ls` command) - unlike get()/set(),…, Reads and discards whatever's waiting - used to eat FlightGear's welcome banner…, Like _drain_pending, but returns the decoded lines instead of discarding them -…, Remove/answer IAC negotiation sequences. Returns (clean_text_bytes,…, TelnetError, TelnetPropertyClient, RuntimeError

### Community 18 - "AutopilotController"
Cohesion: 0.10
Nodes (10): AutopilotController, _Command, QObject, Sets only the heading bug, without touching the lock property. Aircraft with…, Drives FlightGear's Route Manager via its documented property command interface…, layers is up to CLOUD_LAYER_COUNT (coverage, elevation_ft, thickness_ft)…, time_of_day is one of TIME_OF_DAY_LOCAL_HOURS's keys ("morning"/…, Result arrives asynchronously via property_result(label, value). (+2 more)

### Community 19 - "._apply_replay_position"
Cohesion: 0.12
Nodes (8): Fetches session_id's telemetry AND emitter snapshots (read-only - never writes…, Updates the map/panel/transport-bar to show the main aircraft AND every…, True once a session is loaded with something to replay - either an aircraft…, The one place that actually moves the replay playhead - updates the display…, Pushes one replay ghost's position to FlightGear - key is either…, Tells FlightGear to park every currently-active replay ghost (the main…, Stop, unlike Pause, means "get out of replay mode entirely" - previously this…, Step back/forward a fixed increment (the transport bar's -10s/ +10s buttons) -…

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
Cohesion: 0.09
Nodes (3): MapPanel, QWidget, Applies a previously-saved background. Returns False (and leaves the map…

### Community 24 - "Traceability Matrix"
Cohesion: 0.10
Nodes (28): Declared External Interface Paths Rule, Coding Standard Scope (In-Scope Algorithmic Modules), Traceability Tag Rule (Satisfies: REQ-ID), Configuration Management Baseline (Section 6, 'Rev 0'), PSAC In-Scope Components (Section 1.1), Open Items and Assumptions Register (Section 7), Relationship to the Certified Target (Section 2), Software Level (Working Assumption: Level C) (+20 more)

### Community 25 - "Segment"
Cohesion: 0.12
Nodes (23): _pattern_flight_path(), The airborne-emitter equivalent of _pattern_waypoints - turns a PatternsPanel…, Straight-line distance from the emitter's current position to the end of its…, _segment_remaining_distance_km(), MapView._paint_pattern_previews, _arc_position(), circle_flight_path(), figure8_flight_path() (+15 more)

### Community 26 - "Session 12 increment 1: two-screen GUI overhaul, collapsible sidebar, Performance tab removed"
Cohesion: 0.21
Nodes (11): A collapsible container: a clickable header that shows/hides an arbitrary body…, fgcore/gui/widgets/performance_panel.py (removed session 12), fgcore/perf/process_metrics.py, fgcore/perf/stats.py, FlightCore Progress Log, QWindow.fromWinId()/createWindowContainer foreign-window embedding technique, Night Glass Cockpit Theme, Session 12 increment 1: two-screen GUI overhaul, collapsible sidebar, Performance tab removed (+3 more)

### Community 27 - "benchmark_telnet.py"
Cohesion: 0.40
Nodes (5): Session 5: latency investigation + Performance tab groundwork, main(), Measures real round-trip latency of TelnetPropertyClient against a running…, _stats_ms(), statistics

### Community 28 - "MapMarker"
Cohesion: 0.16
Nodes (10): Architecture, Data flow, Formulas (implemented in `detection.py`), New data model fields, load_major_airports(), Loads the bundled major-airports list for use as preloaded map markers when…, Persists map markers (waypoints/destinations/ships/boats/emitters) to the same…, MapMarker (+2 more)

### Community 29 - "Session 61 - Zoom-Out Floor Removed & Whole-Codebase Bug Sweep"
Cohesion: 0.10
Nodes (21): set_airborne_emitter_position (fgcore/autopilot/), _MIN_ZOOM constant (map_view.py), angle_diff_deg (fgcore/mapping/emitters.py), cross_track_and_along_track_km (fgcore/mapping/emitters.py), _read_line() (fgcore/network/telnet_client.py), UdpTelemetryWorker.run() (fgcore/network/), Antimeridian Longitude Interpolation Bug, cross_track_and_along_track_km Unguarded Division Fix (+13 more)

### Community 30 - "Session 30: Waypoints for Any Airborne Emitter; Fly-To Never-Disengages Orbit Bug"
Cohesion: 0.40
Nodes (5): EmittersPanel.add_route_waypoint, Bug: Fly-To Kept Re-Commanding Bearing After Arrival, Causing Sustained Orbit, Session 30: Waypoints for Any Airborne Emitter; Fly-To Never-Disengages Orbit Bug, test_flyto_disengage_on_arrival.py, test_waypoint_to_emitter_no_dialog.py

### Community 31 - "main_window.py"
Cohesion: 0.16
Nodes (16): Route Manager: drives FlightGear's own built-in route manager via its…, Session 13 precedent: push registered emitters on reconnect, Bug: emitter-only session discarded from replay, Bug: ghost state lost on disconnect, never resynced, Bug: re-enabling ghost toggle didn't show immediately, Bug: replay extrapolated before first real sample, Bug: dashed target line survived marker removal, Bug: target set while disconnected never reached FlightGear (+8 more)

### Community 32 - "._on_airborne_emitter_tick"
Cohesion: 0.14
Nodes (17): MainWindow._on_airborne_emitter_edited, MainWindow._on_airborne_emitter_tick, MainWindow._on_airborne_route_stop, A route/pattern-following emitter (state["segments"] set) evaluates its exact…, MainWindow._refresh_markers, Emitters tab Cross-Reference table, compute_bank_deg(), compute_pitch_deg() (+9 more)

### Community 33 - "RouteManagerPanel"
Cohesion: 0.12
Nodes (5): QWidget, Called by MainWindow when the approach engages/disengages, including the…, Called by MainWindow when the route is auto-activated (e.g. right-click "Add…, Returns True if this path belonged to the route manager (so MainWindow knows…, RouteManagerPanel

### Community 34 - "destination_point_deg"
Cohesion: 0.23
Nodes (12): _pattern_waypoints(), Turns a PatternsPanel params dict into (waypoints, center_lat, center_lon,…, Only meaningful after exec() returns QDialog.Accepted., generate_circle_waypoints(), generate_figure8_waypoints(), generate_racetrack_waypoints(), leg_endpoint(), Waypoints evenly spaced around a circle of radius_km centered on (center_lat,… (+4 more)

### Community 35 - "window_embed.py"
Cohesion: 0.13
Nodes (16): ctypes, DaVinci Resolve-in-PyQt5 embedding prior art, _enumerate_top_level_windows(), find_flightgear_render_window(), _get_window_class_name(), _get_window_process_id(), Windows-only Win32 interop for embedding FlightGear's own render window inside…, Finds FlightGear's actual 3D render window among the (possibly several, e.g. a… (+8 more)

### Community 36 - "background.py"
Cohesion: 0.18
Nodes (6): MapBackground, MapBackgroundStore, Path, Persists the user's custom map background image (path + geographic bounds of…, Persists small user-editable app settings (FlightGear's $FG_HOME path, needed…, os

### Community 37 - "Session 28: Review of Sessions 25-28 Replay Fixes"
Cohesion: 0.11
Nodes (18): Session replay setup - pick a previously logged flight (fgcore/flightlog, the…, HOW_TO_USE.md, Bug: ghost bookkeeping key discarded without real clear, Bug: FlightLogger.flush() ignored emitter buffer size, Bug: no message that only 7 emitters get FlightGear ghosts, Bug: unguarded MarkerKind conversion in replay paint, Bug: Refresh in one panel reset other panel's selection, Regression: Stop Logging no longer selects finished session (+10 more)

### Community 38 - "_on_pattern_fly_with_sut_requested (main_window.py)"
Cohesion: 0.14
Nodes (17): engage_kap140_altitude, _engage_fly_to_heading (main_window.py), _on_altitude_apply (main_window.py), _on_pattern_fly_with_sut_requested (main_window.py), _AxisModeRow.set_mode_selection, AutopilotPanel.set_mode_selection, Bug: Unconditional Speed Hold Stalls a Fast Already-Flying Aircraft, Bug: altitude_ft Stored/Displayed but Never Commanded to Autopilot (+9 more)

### Community 39 - "viewshed.js"
Cohesion: 0.16
Nodes (25): Explicitly out of scope (per the spec), Global Constraints, Stage 2: Live Combined Visibility Surface Implementation Plan, Task 1: Core LOS math + file wiring, Task 2: Grid construction + terrain height batch-fetch, Task 3: Per-frame cell-slice coverage update, Task 4: Ground overlay rendering, Task 5: Toggle button click handler (+17 more)

### Community 40 - "build_airport_list.py"
Cohesion: 0.24
Nodes (8): csv, gzip, _haversine_m(), main(), parse_airports(), flush_current(), Path, One-time offline tool: parse FlightGear's apt.dat(.gz) airport database and…

### Community 41 - "._update_sut_pattern_guidance"
Cohesion: 0.14
Nodes (14): _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG = 25deg (fgcore/gui/main_window.py), Called from _on_sample every telemetry sample while self._sut_pattern is active…, The smallest arc radius among segments' own turns, or None if the path has no…, _SUT_PATTERN_LOOKAHEAD_SEC (session 41, speed-scaled lookahead), _tightest_arc_radius_km(), format_cycle_duration(), pattern_cycle_status(), PatternCycleStatus (+6 more)

### Community 42 - "map_view.py"
Cohesion: 0.17
Nodes (11): collections, contextMenuEvent() right-click menu, MarkerKind enum (emitter kinds), Custom-painted 2D map widget - either a real high-resolution world tile cache…, zoom_by()/set_locked()/fullscreen toggle, itertools, Bug: replay route re-decimated on every repaint, Per-emitter flight trails feature (+3 more)

### Community 43 - "action"
Cohesion: 0.11
Nodes (7): action(), Engages one autopilot axis mode, or disengages that axis if mode_value is "".…, Switches FlightGear's active view to a chase view of airborne emitter slot -…, Switches back to the default view (0 - the aircraft's own main/ cockpit view,…, Couples the generic autopilot to the tuned ILS (NAV1 CDI Course for lateral,…, Tops off every fuel tank the aircraft actually has, to its own capacity - a…, Disables FlightGear's own weather interpolation/live-fetch when enabled, so the…

### Community 44 - "PropertyTreePanel"
Cohesion: 0.19
Nodes (8): _child_path(), PropertyTreePanel, QWidget, Lazy-loading browser for FlightGear's live property tree (telnet `ls`), for…, (Re)builds just the root "/" node, collapsed with one placeholder child so it's…, PropertyNode, One line of an `ls` reply - a child of the path that was listed., QTreeWidgetItem

### Community 45 - "fetch_map_tiles.py"
Cohesion: 0.05
Nodes (45): main(), _apply_default_map_background() (main_window.py), MainWindow._refresh_markers(), _load_cached_pixmap (unified imagery/label tile loader), MapView._marker_at, MapView.set_reference_markers() / self._reference_markers, lonlat_to_tile(), lonlat_to_world_px() (+37 more)

### Community 46 - "FlightLogger"
Cohesion: 0.15
Nodes (4): FlightLogger, QObject, entries: list of {"marker_id", "kind", "name", "lat", "lon", "altitude_ft",…, A pattern starting or stopping, for the SUT (marker_id=None) or a specific…

### Community 47 - "Scene3DActorKind"
Cohesion: 0.16
Nodes (12): Explicitly out of scope (per the spec), Global Constraints, Stage 1c: Real 3D Models Implementation Plan, Task 1: `Scene3DActorKind` + `ModelAssignment` data types, Task 5: Bundled default model asset, Task 7: Wire `MainWindow` (ModelManager instance, "Models..." button, dialog open flow), Task 9: `.gitignore` for custom model imports + `PROGRESS_LOG.md` entry, Builds and fully wires (but does not show) the 3D Models dialog - kept separate… (+4 more)

### Community 48 - "FlightGearViewContainer"
Cohesion: 0.18
Nodes (6): FlightGearViewContainer, QWidget, Keeps the embedded foreign window's actual size in sync with this container's -…, Wraps FlightGear's real render window (found by…, Forwards keyboard focus to the embedded window - Qt's own focus system can't…, Called whenever this pane STOPS being the visible one (main_window.py's…

### Community 49 - "._paint_tiles"
Cohesion: 0.19
Nodes (4): Adjusts _center_lat/_center_lon so that anchor_lat/anchor_lon keeps projecting…, Draws whatever world tile imagery is cached on disk (fgcore/data/tile_cache/,…, Shared by _load_tile_pixmap/_load_label_tile_pixmap - imagery and label overlay…, QPixmap

### Community 50 - "project_onto_path_km"
Cohesion: 0.13
Nodes (20): _closest_point_on_segment_km(), project_onto_path_km(), project_onto_path_tracked_km(), _segment_start(), A straight leg's own distance_km, or an arc's arc length (radius * angle-in-…, Returns (progress_km, cross_track_km): progress_km is the arc-length distance…, Shared per-segment "closest point" logic for BOTH straight and arc segments,…, Stateful counterpart to project_onto_path_km, needed because a plain "check… (+12 more)

### Community 51 - ".__init__"
Cohesion: 0.18
Nodes (8): _ConnectionBar, QWidget, Shared "collapsible sections in a vertical scroll area" layout - used by the…, Launch controls plus everything that shows/drives the main aircraft's own…, Everything about the simulated targets, separate from the main aircraft's own…, A single section since EnvironmentPanel is already one cohesive form, just…, Diagnostic/lower-level tools, reached for occasionally rather than while…, Re-scans FG_ROOT/the custom aircraft folder for *-set.xml files and repopulates…

### Community 52 - "LoggingPanel"
Cohesion: 0.19
Nodes (4): LoggingPanel, QGroupBox, Rebuilds the session combo's contents. MainWindow's _refresh_sessions feeds…, Explicitly selects session_id in the combo, if it's present - used right after…

### Community 53 - "build_quantized_mesh.py"
Cohesion: 0.23
Nodes (11): build_tile_mesh(), build_tileset(), main(), Builds a self-hosted Cesium quantized-mesh terrain tile set from a cached SRTM…, (min_lon, min_lat, max_lon, max_lat) for tile (z, x, y) under Cesium's…, Samples a (GRID_SIZE+1)x(GRID_SIZE+1) regular grid of heights from band over…, tile_bounds(), tiles_covering_bounds() (+3 more)

### Community 54 - "flightgear_launcher.py"
Cohesion: 0.09
Nodes (16): dataclasses, ConnectionSettings, Central configuration for the FlightGear <-> Python link. These values must…, MainWindow._on_autopilot_connected, MainWindow._on_flightgear_launch_requested, build_launch_args(), discover_aircraft(), FlightGearLauncher (+8 more)

### Community 55 - "Cesium (CesiumJS)"
Cohesion: 0.17
Nodes (12): CesiumJS Chosen for 3D Rendering, Self-hosted Quantized-Mesh Terrain Pipeline, QWebEngineView + QWebChannel Embedding, SRTM/DTED Terrain Elevation Choice, Cesium (CesiumJS), DTED (Digital Terrain Elevation Data), Quantized Mesh (tile format), SRTM (Shuttle Radar Topography Mission) (+4 more)

### Community 56 - "UdpTelemetryReceiver"
Cohesion: 0.19
Nodes (6): QObject, UDP receiver for FlightGear's Generic Protocol telemetry stream. Runs as a…, Owns the worker + QThread lifecycle; this is what the GUI talks to., UdpTelemetryReceiver, UdpTelemetryWorker, time

### Community 57 - "Scene3DPanel"
Cohesion: 0.20
Nodes (9): _LoggingWebEnginePage, QWidget, Routes the embedded page's own JavaScript console output (errors included) into…, Scene3DPanel, QWebEnginePage, Gzip FNAME header incompatible with CesiumJS gunzip, Removed gzip compression and added no-cache QWebEngineProfile, baseLayer/ImageryLayer fix (removed deprecated imageryProvider ctor option) (+1 more)

### Community 58 - "Stage 1c: Real 3D Models (glTF, per-kind + custom import)"
Cohesion: 0.25
Nodes (6): Data model, Explicitly out of scope for this spec, Goal, Module layout (additions to the existing `scene3d`/`models3d` split), Stage 1c: Real 3D Models (glTF, per-kind + custom import), Storage

### Community 59 - "Connecting Workflow & Five-Tab Layout"
Cohesion: 0.18
Nodes (12): Connecting Workflow & Five-Tab Layout, Fuel & Weather Tab, Night Glass Cockpit Theme, System Tab (Property Tree, Data Logging, Console), Telemetry Panel & Latency Readouts, Running FlightCore (python main.py), Running FlightGear/FlightCore Across Two Machines, Verifying the Install (simulate_fg.py) (+4 more)

### Community 60 - "model_manager.py"
Cohesion: 0.12
Nodes (17): Task 3: glTF validation + `ModelManager`, Default models, `fgcore/models3d/model_manager.py` (new), Validation, Exception, ModelAssignmentDialog - lets the user, per Scene3DActorKind, see the current 3D…, Enum, Data types for Stage 1c's per-kind 3D model assignment. See… (+9 more)

### Community 61 - "README.md"
Cohesion: 0.18
Nodes (9): _airborne_emitter_state, AutopilotController.set_airborne_emitter_position, Direct Control Mode (external position writes), FlightGear Launch/Stop Controls, Live 2D Map (Web Mercator, offline tiles), fgcore/ Project Layout, SQLite Flight Logging & Export, Telemetry via FlightGear Generic Protocol over UDP (+1 more)

### Community 62 - "simulate_fg.py"
Cohesion: 0.28
Nodes (8): Event, Session 1: initial feature build-out, Dev-only stand-in for a running FlightGear instance. Sends fake Generic…, Drops IAC negotiation-reply bytes a well-behaved client sends back after our…, run_fake_telnet_server(), run_udp_sender(), _strip_incoming_iac(), threading

### Community 63 - "PatternsPanel"
Cohesion: 0.20
Nodes (5): PatternsPanel, QWidget, Three pattern cards (Circle/Racetrack/Figure-8) plus a live table of every…, provider is a zero-arg callable returning (lat, lon) or None - wired by…, Called once by MainWindow right after constructing both this panel and its…

### Community 64 - "WaypointTargetDialog"
Cohesion: 0.10
Nodes (17): action(), _SUT_PATTERN_SAFE_AGL_FT = 100ft (fgcore/gui/main_window.py), MainWindow._set_active_target, MainWindow._waypoint_queue, QDialog, QDoubleSpinBox, WaypointTargetDialog - asks for the altitude/speed the SUT should fly to reach…, _spin() (+9 more)

### Community 65 - "AddEmitterDialog"
Cohesion: 0.14
Nodes (12): STK GettingStarted UAV/ship/radar/satellite scenario, MainWindow._on_emitter_added, AddEmitterDialog, QDialog, QDoubleSpinBox, _spin(), MapMarker (mast_height_agl_m, range_km), Scene3DBridge.emitter_style_updated signal (+4 more)

### Community 66 - "ReplayTransportBar"
Cohesion: 0.16
Nodes (8): _format_hms(), QWidget, Compact media-player-style transport bar for session Replay, docked directly…, Enables/disables every control - nothing to play until a session's samples have…, Called every replay tick while playing (or after a seek/pause/ stop) to keep…, ReplayTransportBar, Session 27: Replay transport controls moved under map, skip_requested(delta_seconds) transport control

### Community 67 - "Session 60 - Pattern Color, Zoom Buttons, Pattern Start/Stop Logging"
Cohesion: 0.22
Nodes (9): pattern_events table (fgcore/flightlog/database.py), FlightLogger.log_pattern_event() (fgcore/flightlog/logger.py), _pattern_preview_color() (map_view.py), Pattern Preview Same Color As Own Trail Bug, Emitters-Tab Pattern Column (Live Status), Pattern Start/Stop Durable Log Feature, Per-Emitter Excel/CSV/Text Export Split, Session 60 - Pattern Color, Zoom Buttons, Pattern Start/Stop Logging (+1 more)

### Community 68 - "patterns_panel.py"
Cohesion: 0.25
Nodes (8): Dedicated "Patterns" section for authoring the three preset airborne-emitter…, 4-tab GUI reorganization (Flight/Aircraft/Emitters/System), Aircraft selection picker (discover_aircraft), Bug: main aircraft (SUT) never actually flew to a waypoint, Custom Waypoints card (_CustomWaypointsCard), Emitter-to-emitter cross-reference table, Right-click 'Fly Pattern Here' map context menu, Session 16: SUT Fly-To fix, patterns, GUI reorg, emitter visibility

### Community 69 - "Session 11: DO-178C Level C foundation + repo placed under git"
Cohesion: 0.15
Nodes (13): certification/CODING_STANDARD.md, engage_kap140_heading()/engage_kap140_altitude(), FlightGear Aircraft/Generic/generic-autopilot.xml, FlightGear Aircraft/Jaguar/Systems/jaguar-base.xml, FlightGear kap140-dlg.xml, FlightGear kap140-proprules.xml, FlightGear Nasal/route_manager.nas, DO-178C Level C ground-tooling scope decision (+5 more)

### Community 70 - "logger.py"
Cohesion: 0.22
Nodes (9): WAL Journal Mode (fgcore/flightlog/database.py connect()), Background SQLite writer for telemetry samples. Samples arrive at up to…, MarkerStore Per-Call SQLite Connection Bug, Double start_session Silent-Abandon Bug, logger.stop() Thread-Wait Return Value Discarded Bug, Flight Logger Writer Thread Unhandled-Exception Bug, Session 56 - Telnet Batching & MarkerStore Connection Fix, test_telnet_batching_latency.py / test_telnet_batch_correctness.py (+1 more)

### Community 71 - "UdpEmitterFeedSender"
Cohesion: 0.20
Nodes (3): One UDP socket, opened once and reused for this sender's whole lifetime -…, slots maps slot index -> (lat_deg, lon_deg, alt_ft, heading_deg, roll_deg,…, UdpEmitterFeedSender

### Community 72 - "ReplayPanel"
Cohesion: 0.24
Nodes (3): QGroupBox, Restores the previously-selected session (if it's still in the new list) after…, ReplayPanel

### Community 73 - "3D Map Battlespace View (Cesium)"
Cohesion: 0.20
Nodes (10): CesiumTerrainProvider Zoom-Pyramid Gotcha (--min-zoom must be 0), Terrain Tile Generation Pipeline, 3D Map Axis View-Snap Controls (X/Y/Z), CESIUM_BASE_URL Manual Override, CesiumJS Loaded from jsDelivr CDN, QWebChannel Integration (qrc qwebchannel.js), 3D Map Zoom Controls (+/-), 3D Map Battlespace View (Cesium) (+2 more)

### Community 74 - "ls Reply Format & Two Real Telnet Client Bugs (Session 13)"
Cohesion: 0.22
Nodes (10): Self-Hosting CesiumJS (Deferred Follow-up), Explicitly Avoided Dependencies (web framework, ORM, telnetlib, psutil, online tiles), psutil Removed (Session 12, Performance Tab Deleted), Standard-Library Networking (socket for Telnet/UDP), Background Test Scripts Exit Code 127 After Success (Session 13), FlightGear Install Paths Reference (This Machine), ls Reply Format & Two Real Telnet Client Bugs (Session 13), _drain_pending Never Discarded Text Buffer (Stray Reply Bug) (+2 more)

### Community 75 - "Scene3DBridge"
Cohesion: 0.13
Nodes (16): Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting), Python↔JS bridge changes, Data flow, Explicitly out of scope for this spec, Goal, Module layout, Open questions (deferred to implementation), Scope decisions (from brainstorming) (+8 more)

### Community 76 - "TelemetrySample"
Cohesion: 0.17
Nodes (8): Named Constants With Cited Source Rule, QGroupBox, TelemetryPanel, Telemetry sample model. FIELD_ORDER must match, in order, the <chunk> list in…, Standard coordinated-turn radius: R = V^2 / (g * tan(bank))., TelemetrySample, _turn_radius_ft(), Session 2: GUI overhaul, performance, turn radius, Fly To v1

### Community 77 - ".engage_kap140_altitude"
Cohesion: 0.25
Nodes (5): action(), action(), Sets the heading bug and engages the KAP 140's HDG mode, if the connected…, Sets the altitude target and engages the KAP 140's ALT mode, if the connected…, Gets the KAP 140 panel from STBY (state 5) to ACTIVE (state 6) - every mode…

### Community 78 - "_update_sut_pattern_guidance (main_window.py)"
Cohesion: 0.17
Nodes (15): AutopilotController.set_axis_mode, _on_clear_target() (main_window.py), _on_sample (main_window.py), _update_sut_pattern_guidance (main_window.py), _pattern_flight_path (Segment-based exact closed-form curve, session 22), Bug: Frozen Heading Bug Target Still Commanding Bank on Ground, Bug: Heading Bug Steers by Banking, Meaningless on Ground (Runaway Turn), Bug: Vanishing Cursor After Embedded-Window Look-Around Drag (+7 more)

### Community 79 - "EnvironmentPanel"
Cohesion: 0.08
Nodes (18): _CloudLayerRow, EnvironmentPanel, QDoubleSpinBox, QHBoxLayout, QWidget, Fuel & Weather tab. Fuel: a plain on/off toggle (/sim/freeze/fuel, one of…, One row of the Clouds card - coverage + base altitude + thickness for a single…, _spin() (+10 more)

### Community 80 - ".__init__"
Cohesion: 0.46
Nodes (4): _dimension_fields_for(), QDoubleSpinBox, Builds (key, label, spinbox) triples for kind from DIMENSION_FIELD_ SPECS, pre-…, _spin()

### Community 81 - "controller.py"
Cohesion: 0.12
Nodes (18): datetime, compute_time_warp_seconds(), Autopilot control over FlightGear's telnet property-tree interface. Property…, Pure function of its inputs (mirrors build_launch_args's own "pure, so directly…, flightcore_emitters.nas, Airborne emitter cap raised from 8 to 32, Bug: clear_airborne_emitter never hid the model, Bug: disconnect mid-playback jumped replay position (+10 more)

### Community 82 - "Patterns Tab (Circle/Racetrack/Figure-8, Pursuit Guidance)"
Cohesion: 0.28
Nodes (9): Autopilot Panel (Heading/Altitude/Speed), Emitters Tab (Setup, Table, Control Dialog, Fast Feed, Chase View), Navigation Panel & Fly-To Tracking, Patterns Tab (Circle/Racetrack/Figure-8, Pursuit Guidance), Airborne Emitter Control Script Install (Step 7), Fly-To Never Issued an Autopilot Command (Session 16), KAP 140 vs Generic Autopilot Lock Conflict, KAP 140 Showed FAIL (Cold-and-Dark Start) (+1 more)

### Community 83 - "telnet_client.py"
Cohesion: 0.14
Nodes (14): certification/PSAC.md, contextlib, list_property_children(), list_children(), Minimal client for FlightGear's telnet property-tree interface. We deliberately…, _read_multiline(), progress/INSTALL.md, progress/NOTES.md (+6 more)

### Community 84 - "._on_pattern_start_requested"
Cohesion: 0.13
Nodes (10): _pattern_feasibility_note(), A waypoint placed via the map's right-click "Add Waypoint Here"…, A static/airborne/marine/ship emitter placed via the map's right-click "Add…, A pattern (or custom route) started from the Patterns tab -…, The main-aircraft equivalent of _on_pattern_start_requested above - pre-made…, The map's right-click "Fly Pattern Here" (MapView. contextMenuEvent) - "right-…, Returns a human-readable note (or "" if the pattern's fine) when segments'…, Unrealistic Configured Speed Pins Throttle, Crashes on Ground Roll (+2 more)

### Community 85 - "recover_cursor_from_embedded_window"
Cohesion: 0.29
Nodes (7): _get_window_thread_id(), Forwards keyboard focus to the embedded foreign window - Qt's own focus system…, Click-and-drag "look around" inside FlightGear's own 3D view is a standard…, recover_cursor_from_embedded_window(), set_window_focus(), Bug: Launch-Time Input Lockout (SetFocus Cross-Thread Restriction), Rationale: Win32 AttachThreadInput Needed for Cross-Thread Focus/Cursor Ops

### Community 86 - "._on_sample"
Cohesion: 0.14
Nodes (6): Small shared lookup for pattern-event logging (database.py's…, Right-click a marker on the map, choose "Remove" - see…, The dedicated "Stop SUT Pattern" button - also called on natural pattern…, Clear All Emitter Patterns" button - stops every currently-pattern-following…, Sets the target the Navigation panel tracks progress toward - and actually the…, Heading Bug mode is what actually makes a generic-autopilot aircraft turn - see…

### Community 87 - "Self-hosted quantized-mesh terrain pipeline"
Cohesion: 0.20
Nodes (11): Az-El Mask technique, CesiumTerrainProvider layer.json Y-axis flip bug, FGAIAircraft direct per-frame position control mechanism, Self-hosted quantized-mesh terrain pipeline, STK Access model, architecture.md, EMITTER_REALISM_DESIGN.md, EXPLAINER.md (+3 more)

### Community 88 - "._paint_pattern_previews"
Cohesion: 0.32
Nodes (4): QColor, Draws each active pattern's TRUE shape (a dense polyline from…, The color an airborne emitter's marker glyph/trail/pattern preview should paint…, Color for an emitter's dashed planned-pattern outline. Using the exact same RGB…

### Community 89 - "Map / FlightGear View / Replay / 3D Map Toggle"
Cohesion: 0.29
Nodes (8): Known Limitations, 2D Map Features (Imagery, Labels, Right-Click Menu), Map / FlightGear View / Replay / 3D Map Toggle, Session Replay Feature, Route Manager Panel, Embedded FlightGear View Squeezed on Resize (Session 16), FlightGear Window Embedding Wrongly Ruled Out, Then Confirmed (Session 13), Map Projection Switch: Plate-Carrée to Web Mercator (Session 13)

### Community 90 - "Session 54 Milestone 1 - Emitter Identity & Performance Fixes"
Cohesion: 0.33
Nodes (6): EXPORT_COLUMNS Trim (Removed wall_time/fuel/on_ground), _chased_emitter_marker_id (fgcore/gui/main_window.py), Chase-View Camera Lifecycle Bug (Removed-Emitter Slot), Emitters-Tab QTableWidgetItem-Per-Cell Performance Bug, Session 54 Milestone 1 - Emitter Identity & Performance Fixes, test_emitter_identity_and_chase_reset.py

### Community 91 - "ManageSessionsDialog"
Cohesion: 0.20
Nodes (5): Builds and fully wires (but does not show) the Manage Sessions dialog - same…, ManageSessionsDialog, QDialog, sessions: (session_id, label, date_str) tuples - MainWindow builds these from…, The session_ids currently checked - used both by the real button click and…

### Community 92 - "_PatternCard"
Cohesion: 0.33
Nodes (3): _PatternCard, QGroupBox, One pattern kind's always-visible dimension form. dimension_fields is an…

### Community 93 - "FlightCore Exit Never Actually Stopped FlightGear Bug"
Cohesion: 0.33
Nodes (7): AutopilotController.stop() terminate() Fallback Hardening, MainWindow.closeEvent, FlightGearLauncher.force_stop() (kill() directly), FlightCore Exit Never Actually Stopped FlightGear Bug, Session 24 Orphan fgfs.exe Incident (Cited), Session 45 - FlightCore Exit Never Stopped FlightGear, test_exit_fixes.py

### Community 94 - ".set_airborne_emitter_position"
Cohesion: 0.29
Nodes (4): _airborne_emitter_path(), action(), Moves airborne emitter slot (0..AIRBORNE_EMITTER_SLOT_COUNT-1) to the given…, Parks a slot back at 0,0 (mid-ocean - the model's own range animation hides…

### Community 95 - "export_elevation_grid.py"
Cohesion: 0.22
Nodes (8): argparse, Delhi elevation grid (.npz), ElevationGrid - loads a plain numpy elevation grid (.npz) exported offline by…, export_elevation_grid(), main(), Exports a plain numpy elevation grid (.npz) from a cached SRTM GeoTIFF (see…, numpy, rasterio

### Community 96 - "MapPatternParamsDialog"
Cohesion: 0.40
Nodes (4): MapPatternParamsDialog, QDialog, Lets "Fly Pattern Here" (map right-click) set pattern size without a trip to…, Just the size/shape fields (params still needs center_lat/lon merged in by the…

### Community 97 - "Bug: embedded FlightGear view looked squeezed on resize"
Cohesion: 0.50
Nodes (4): Bug: embedded FlightGear view looked squeezed on resize, Bug: map's initial auto-fit zoom could lock wrong, Data Logging 'delay' investigated - by design, not a bug, Session 13 (cont.): Real live GUI review against simulator

### Community 98 - "._on_autopilot_property_result"
Cohesion: 0.29
Nodes (3): See _EMITTER_SCRIPT_CHECK_PATH's own comment and _on_autopilot_connected's call…, See _ENGINE_RUNNING_CHECK_PATH's own comment - fires once,…, See _EMITTER_SCRIPT_SLOT_COUNT_PATH's own comment - warns when an OLDER copy of…

### Community 100 - "Bug: _drain_pending fixed quiet-window race"
Cohesion: 0.20
Nodes (10): BASELINE_REQUIREMENTS.md, TRACEABILITY.md, Airborne emitter visibility closed with real screenshot, Bug: _drain_pending fixed quiet-window race, FlightGear stock Nasal/tanker.nas, Bug: missing 'load' node create/remove trigger for model manager, Bug: emitter model was a marker buoy, not aircraft-shaped, Session 13 (cont.): Live-tested airborne emitter visibility (+2 more)

### Community 101 - "NavigationPanel"
Cohesion: 0.29
Nodes (3): NavigationPanel, QGroupBox, Shows live progress toward whatever the aircraft is currently supposed to be…

### Community 102 - "ModelManager"
Cohesion: 0.23
Nodes (12): Task 6: `ModelAssignmentDialog`, Testing approach, UI/UX flow, ModelAssignment, ModelManager, Path, (absolute model path, scale) for kind - the absolute path is resolved here, at…, Deletes the custom .glb a non-default row points at, if it lives under… (+4 more)

### Community 103 - "MarkerStore"
Cohesion: 0.20
Nodes (3): MarkerStore, Path, Persists several markers' positions in one shared transaction - see…

### Community 104 - "emitters.py"
Cohesion: 0.14
Nodes (17): bisect, advance_airborne_position(), advance_along_route(), interpolate_recorded_trajectory(), Range/AOA (Angle of Arrival) computation for the four emitter kinds…, One logged snapshot - either the main aircraft's own telemetry, or one…, (lat, lon, altitude_ft, heading_deg, speed_kt) at position_sec into a recorded…, Dead-reckons an airborne emitter's position forward by elapsed_sec at a… (+9 more)

### Community 105 - "One-way Dependency Boundary Rule"
Cohesion: 0.40
Nodes (5): One-way Dependency Boundary Rule, fgcore/models3d/ module, fgcore/scene3d/ module, Scene3DBridge (essentials summary), Staged Build Plan (1a-2, essentials)

### Community 106 - "fetch_srtm.py"
Cohesion: 0.22
Nodes (9): fetch_srtm_geotiff(), main(), Crops a lat/lon bounding box out of OpenTopography's public SRTM_GL1 mirror…, Writes a GeoTIFF crop of the given WGS84 bounding box to out_path., Offline Bundle Workflow (prepare_offline_bundle.py), Separate Python 3.12 Environment for Terrain Tooling, .venv-terrain312 Environment, rasterio_warp (+1 more)

### Community 107 - "ConsolePanel"
Cohesion: 0.40
Nodes (3): ConsolePanel, QWidget, Direct append, for callers that don't want to go through logging.

### Community 108 - "waypoints_to_segments"
Cohesion: 0.25
Nodes (8): Nasal turn-anticipation FMS script (user reference), Builds the actual flight path (see fgcore/mapping/emitters.py's…, min_achievable_turn_radius_km(), Converts a plain hand-built waypoint list (Custom Waypoints card, or the…, Inverse of bank_to_turn_radius_km, evaluated AT max_bank_deg - "the tightest…, waypoints_to_segments(), _pattern_feasibility_note, Fillet custom waypoint corners with closed-form arcs instead of live anticipation

### Community 109 - "Python Environment Setup (venv + requirements.txt)"
Cohesion: 0.40
Nodes (5): Python Environment Setup (venv + requirements.txt), openpyxl (Excel Export), PySide6 (GUI Framework), Excel Export Dependency (openpyxl), Qt/GUI Dependencies (PySide6, PySide6-Addons)

### Community 110 - "Emitter (placed threat/target object)"
Cohesion: 0.50
Nodes (4): Emitter (placed threat/target object), FGAIAircraft (glossary entry), glTF (3D model format), SUT (System Under Test)

### Community 111 - "compute_time_warp_seconds (controller.py)"
Cohesion: 0.33
Nodes (7): AutopilotController.set_time_of_day, compute_gmt_time_string (removed, controller.py), compute_time_warp_seconds (controller.py), environment_panel.py (Fuel & Weather tab), Bug: /sim/time/gmt Guess Was Wrong; Correct Property Is /sim/time/warp, Session 37: Auto Start Engine(s) Option; Morning/Noon/Evening/Night Presets (Original, Later Fixed), Session 40: Time of Day Presets Used Wrong FlightGear Property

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

### Community 117 - "_MapBoundsDialog"
Cohesion: 0.29
Nodes (3): _MapBoundsDialog, QDialog, Asks for the geographic coordinates of a loaded image's edges.

### Community 119 - "interpolate_recorded_trajectory"
Cohesion: 0.67
Nodes (3): angle_diff_deg, interpolate_recorded_trajectory, flightcore_emitters.nas

### Community 120 - "scene.js cameraViewCenter"
Cohesion: 0.67
Nodes (3): scene.js cameraViewCenter, scene.js currentTriadOrigin (replaced), scene.js snapCameraToAxis

### Community 125 - "Session 9: India-scoped map, live navigation readout, trail/layout fixes, offline map background"
Cohesion: 0.47
Nodes (6): progress/HOW_TO_USE.md, India-scoped map/airport data decision, Known open items / not yet verified live (log section), Session 10: renamed to FlightCore, logo, India map fetched, automated launcher, Session 9: India-scoped map, live navigation readout, trail/layout fixes, offline map background, scratchpad/make_flightcore_logo.py

### Community 156 - "Session 21: Map-click waypoint building for emitters"
Cohesion: 0.40
Nodes (5): AirborneEmitterControlDialog, Chase-view-of-emitter investigation (shelved), Rationale: chase view shelved per user's 'or else dont do it', FlightGear stock Nasal/view.nas, Session 21: Map-click waypoint building for emitters

## Ambiguous Edges - Review These
- `Python 3.12/3.14 PATH conflict (recurring environment issue)` → `zoomOutButton copy-paste bug (both buttons zoomed in)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to
- `Session 6 - Original Performance Tab (Removed Session 12, Cited)` → `Live Latency Readouts Feature (SUT + Per-Emitter)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: cites
- `test_session61_bugsweep.py / test_session61_bugsweep2.py` → `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to

## Knowledge Gaps
- **229 isolated node(s):** `npx`, `@modelcontextprotocol/server-memory`, `imageryProvider`, `viewer`, `INDIA_BOUNDS` (+224 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 860 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **40 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `Python 3.12/3.14 PATH conflict (recurring environment issue)` and `zoomOutButton copy-paste bug (both buttons zoomed in)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `Session 6 - Original Performance Tab (Removed Session 12, Cited)` and `Live Latency Readouts Feature (SUT + Per-Emitter)`?**
  _Edge tagged AMBIGUOUS (relation: cites) - confidence is low._
- **What is the exact relationship between `test_session61_bugsweep.py / test_session61_bugsweep2.py` and `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **Why does `MainWindow` connect `MainWindow` to `EmittersPanel`, `EmitterIdentityRegistry`, `ElevationGrid`, `AppSettingsStore`, `FlightGearLauncherPanel`, `AutopilotPanel`, `AutopilotController`, `._apply_replay_position`, `MapPanel`, `MapMarker`, `main_window.py`, `._on_airborne_emitter_tick`, `RouteManagerPanel`, `background.py`, `._update_sut_pattern_guidance`, `PropertyTreePanel`, `fetch_map_tiles.py`, `FlightLogger`, `Scene3DActorKind`, `FlightGearViewContainer`, `.__init__`, `LoggingPanel`, `flightgear_launcher.py`, `UdpTelemetryReceiver`, `Scene3DPanel`, `Stage 1c: Real 3D Models (glTF, per-kind + custom import)`, `PatternsPanel`, `WaypointTargetDialog`, `ReplayTransportBar`, `UdpEmitterFeedSender`, `ReplayPanel`, `Scene3DBridge`, `TelemetrySample`, `EnvironmentPanel`, `._on_pattern_start_requested`, `._on_sample`, `ManageSessionsDialog`, `MapPatternParamsDialog`, `._on_autopilot_property_result`, `CollapsibleSection`, `NavigationPanel`, `ModelManager`, `MarkerStore`, `emitters.py`, `ConsolePanel`, `waypoints_to_segments`, `._apply_default_map_background`?**
  _High betweenness centrality (0.192) - this node is a cross-community bridge._
- **Why does `AutopilotController` connect `AutopilotController` to `MainWindow`, `UdpEmitterFeedSender`, `action`, `.engage_kap140_altitude`, `controller.py`, `TelnetPropertyClient`, `._run_one`, `.set_airborne_emitter_position`, `main_window.py`?**
  _High betweenness centrality (0.085) - this node is a cross-community bridge._
- **Why does `MapView` connect `MapView` to `EmitterIdentityRegistry`, `pyside6_qtcore`, `map_view.py`, `QPainter`, `._paint_tiles`, `._invalidate_static`, `_MapBoundsDialog`, `._marker_at`, `MapPanel`, `._paint_pattern_previews`, `MapMarker`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Are the 47 inferred relationships involving `MainWindow` (e.g. with `Global Constraints` and `Task 4: `Scene3DBridge` wiring (model_assignment_changed + load-error reporting)`) actually correct?**
  _`MainWindow` has 47 INFERRED edges - model-reasoned connections that need verification._