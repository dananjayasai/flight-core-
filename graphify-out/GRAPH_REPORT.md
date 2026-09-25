# Graph Report - Flight Core V2  (2026-09-25)

## Corpus Check
- 95 files · ~231,997 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 23 file(s) not represented in the graph (top: .terrain 13, .xml 3, (none) 2)

## Summary
- 1889 nodes · 3265 edges · 156 communities (111 shown, 45 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 143 edges (avg confidence: 0.88)
- Token cost: 0 input · 1,237,837 output

## Community Hubs (Navigation)
- Flight Log Database
- Airborne Emitter Control & Logging
- Airborne Emitter Control Dialog
- Autopilot Controller Core
- Pattern Events & Patterns Panel
- App Launch & Settings Wiring
- Line-of-Sight Update Loop
- MainWindow Event Handlers
- Emitters & Patterns Panels
- 3D/LOS Architecture Decisions
- Emitter Path Geometry Math
- MapView Clear/Reset Methods
- App Settings Store
- Map Rendering/Paint Methods
- FlightGear Launcher Panel
- Custom Waypoints Card
- Autopilot Panel UI
- Telnet Property Client
- Autopilot Controller Properties
- Session Replay Playback
- MapView Camera & View Controls
- 3D Scene.js Rendering
- In-App Console Panel
- Map Panel Container
- Certification Docs (PSAC/Standard)
- Pattern Start/Fly Handlers
- Autopilot Controller & Coding Rules
- Telnet Client Core
- Marker Store (SQLite)
- Session 61 Bug Sweep
- SUT Pattern Guidance Bugs
- Replay Ghost Bugs
- Airborne Emitter Tick Loop
- Route Manager Panel
- Pattern Waypoint Generation
- FlightGear Window Embedding
- Config & Elevation Grid
- HOW_TO_USE Bug Fix Log
- Autopilot Mode Engagement Bugs
- Flight Path Generation (Patterns)
- Route Manager & Airports Data
- SUT Target & Pattern Guidance
- MapView Widget Core
- Environment/Weather Actions
- Property Tree Panel
- Web Mercator Projection Math
- Flight Logger Core
- Pattern Params & Pursuit Bugs
- FlightGear View Container
- Map Tile Loading & Painting
- Path Projection Math
- MainWindow Tab Builders
- Logging Panel UI
- Quantized-Mesh Terrain Build
- Map Tile Fetch Tools
- 3D/Terrain Tech Choices
- UDP Telemetry Receiver
- Scene3D Bridge & Panel
- Scene3D LOS Wiring & Terrain Fixes
- HOW_TO_USE App Overview
- STK-Style LOS/Terrain Concepts
- README Project Overview
- Dev Simulator & Fast UDP Feed
- Pattern-Entry Lookahead Fix
- Ground-Spin & Fly-To Bugs
- Add Emitter Dialog
- Replay Transport Bar
- SRTM Terrain Fetch Tooling
- Session 16 GUI Reorg & Bugs
- DO-178C Certification Foundation
- SQLite Logging Reliability Fixes
- UDP Emitter Feed Sender
- Replay Panel UI
- 3D Map Setup & Controls
- Engineering Notes & Gotchas
- KAP 140 Autopilot Integration
- Telemetry Model & Turn Radius
- KAP 140 Mode Activation
- Marker/Airport Rendering Bugs
- Cloud Layer UI Row
- Telemetry Panel UI
- Nasal Emitter Script Bugs
- HOW_TO_USE Panels Overview
- Early Project Decisions & Docs
- KAP 140 Investigation Notes
- Window Embedding Focus Fixes
- Marker Removal & Pattern Clear
- Environment Panel UI
- Pattern Preview Rendering
- HOW_TO_USE Map/Replay Features
- Elevation Grid Export Tool
- Airborne Emitter Visibility Fix
- Coverage-Ring Visual (Slice A)
- App Exit / Orphan Process Fix
- Airborne Emitter Slot Control
- Time of Day Presets
- Map Background Loading
- Emitter/Waypoint Add Handlers
- Autopilot/Emitter Script Checks
- Collapsible Section Widget
- Map Bounds Dialog
- Navigation Panel UI
- Waypoint Target Dialog
- Offline Bundle Prep Script
- Closed-Form Flight Path Fix
- 3D Module Boundary Rule
- App Entry Point
- Connection Bar UI
- Chase-View Investigation (Shelved)
- Python Dependencies
- Glossary Terms
- Cloud Layers Control
- 3D Entity Motion Smoothing
- MCP Memory Server Config
- Graphify Knowledge Graph
- Autopilot Command Runner
- Wind Setting Action
- Airborne Emitter View Switch
- Map Marker Hit Testing
- Heading Interpolation Helpers
- 3D Camera Axis Snap
- Misc Environment/UI Bugs
- India Base Map Asset
- LOS Line Cleanup on Removal
- Replay Stop Handler
- Map Background Load/Apply
- LOS Engine Package
- Telemetry Protocol XML Bug
- 3D Stack Summary
- Bounded Complexity Rule
- Explicit Control Flow Rule
- PSAC Out-of-Scope Components
- PSAC Scope & Applicability
- Autopilot Controller Module
- Checkbox Check Icon
- FlightCore App Logo
- Entity Removed Signal
- Model Assignment Signal
- LOS Check Request Stub
- Optional One-Time Setup
- Install Prerequisites
- Standalone Exe Build
- Asset Generation Tools
- Standard Library Modules
- SQLite Storage Dependency
- Offscreen Testing Dialog Hang
- Telnet Plain TCP Socket Note
- Windows-Only Constraint

## God Nodes (most connected - your core abstractions)
1. `MainWindow` - 131 edges
2. `MapView` - 86 edges
3. `AutopilotController` - 38 edges
4. `MapPanel` - 34 edges
5. `EmittersPanel` - 29 edges
6. `MapMarker` - 29 edges
7. `AppSettingsStore` - 29 edges
8. `TelnetPropertyClient` - 27 edges
9. `FlightGearLauncherPanel` - 26 edges
10. `initial_bearing_deg()` - 21 edges

## Surprising Connections (you probably didn't know these)
- `Nasal turn-anticipation FMS script (user reference)` --semantically_similar_to--> `waypoints_to_segments()`  [INFERRED] [semantically similar]
  progress/PROGRESS_LOG.md → fgcore/mapping/emitters.py
- `Bug: Vanishing Cursor After Embedded-Window Look-Around Drag` --references--> `recover_cursor_from_embedded_window()`  [EXTRACTED]
  progress/PROGRESS_LOG.md → fgcore/launcher/window_embed.py
- `ElevationGrid` --references--> `Delhi elevation grid (.npz)`  [EXTRACTED]
  fgcore/los/elevation_grid.py → progress/PROGRESS_LOG.md
- `_pattern_flight_path (Segment-based exact closed-form curve, session 22)` --calls--> `position_at_elapsed_time()`  [EXTRACTED]
  progress/PROGRESS_LOG.md → fgcore/mapping/emitters.py
- `project_onto_path_km()` --shares_data_with--> `laps_completed (lap-wrap detection)`  [EXTRACTED]
  fgcore/mapping/emitters.py → progress/PROGRESS_LOG.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Line-of-sight computation pipeline** — fgcore_los_engine_azelmask, fgcore_los_engine_check_access_straight_line, fgcore_los_elevation_grid_elevationgrid, fgcore_gui_main_window_update_los_readings, fgcore_scene3d_bridge_access_updated [INFERRED 0.85]
- **Realistic emitter motion ramp system** — fgcore_mapping_emitters_step_bank_deg_toward, fgcore_mapping_emitters_step_altitude_ft_toward, fgcore_mapping_emitters_compute_pitch_deg, fgcore_gui_main_window_on_airborne_emitter_tick [INFERRED 0.85]
- **Terrain pipeline debugging chain (session 68)** — fgcore_scene3d_terrain_prep_fetch_srtm, fgcore_scene3d_terrain_prep_build_quantized_mesh, concept_cesium_layer_json_y_flip, fgcore_scene3d_panel_scene3dpanel [INFERRED 0.80]
- **Pattern Start/Stop Event Logging System** — fgcore_flightlog_database_pattern_events_table, fgcore_flightlog_logger_log_pattern_event, progress_progress_log_session61_pattern_running_flag [EXTRACTED 1.00]
- **Closed-Loop-Simulation-Verified Pursuit Guidance Smoothness Fixes** — progress_progress_log_session46_lookahead_hunting_bug, progress_progress_log_session47_tangent_capture_feature, progress_progress_log_session51_figure8_lock_bug [INFERRED 0.85]
- **Multi-Session Emitter Latency Reduction Effort** — progress_progress_log_session55_latency_readouts_feature, progress_progress_log_session56_telnet_serialization_bug, progress_progress_log_session57_udp_fast_feed_feature [EXTRACTED 1.00]
- **Recurring 'Autopilot Axis Never Commanded' Bug Across Speed/Altitude/Heading** — progress_progress_log_bug_sut_speed_hold_never_engaged, progress_progress_log_bug_sut_altitude_never_engaged, progress_progress_log_bug_speed_hold_unconditional_stall, progress_progress_log_concept_axis_engagement_gap_pattern [INFERRED 0.85]
- **SUT Pursuit-Guidance Evolution: Polygon to Curve to Cross-Track Correction** — progress_progress_log_bug_sut_polygon_flyto_broken, progress_progress_log_bug_pattern_wallclock_assumption, progress_progress_log_bug_pursuit_cutting_corner, fgcore_mapping_emitters_project_onto_path_km [EXTRACTED 1.00]
- **Physical-Regime-Assumption Bugs: Heading Bug and Fly-To Misbehave Outside Assumed Flight Regime** — progress_progress_log_bug_heading_bug_ground_spin, progress_progress_log_bug_heading_bug_frozen_target_ground_spin, progress_progress_log_bug_flyto_never_disengages_after_arrival, progress_progress_log_bug_speed_hold_unconditional_stall [INFERRED 0.80]
- **Telnet/Nasal performance and freeze incident chain** — progress_progress_log_bug_telnet_queue_backlog, progress_progress_log_bug_per_frame_property_lookup_by_name, progress_progress_log_bug_non_atomic_telnet_writes_heading_freeze [INFERRED 0.80]
- **Exact closed-form flight path rewrite across Python and Nasal** — fgcore_mapping_emitters, flightcore_emitters, fgcore_gui_main_window [INFERRED 0.85]
- **Session Replay ghost push pipeline** — fgcore_gui_widgets_replay_panel, fgcore_autopilot_controller, fgcore_gui_main_window [INFERRED 0.80]
- **DO-178C Level C certification foundation (session 11)** — progress_progress_log_session_11, certification_psac, certification_baseline_requirements, certification_traceability, certification_coding_standard [EXTRACTED 1.00]
- **Airborne emitter dead-reckon-to-Nasal-to-telnet control pipeline** — fgcore_mapping_geo_destination_point_deg, fgcore_mapping_emitters_advance_airborne_position, fgcore_protocol_flightcore_emitters, fgcore_autopilot_controller_set_airborne_emitter_position [EXTRACTED 1.00]
- **FlightGear window embedding investigation, ruled out then corrected** — progress_progress_log_session_12_increment_1, progress_progress_log_session_13_fg_embedded_view, fgcore_launcher_window_embed [INFERRED 0.85]
- **STK as Cross-Document Design Benchmark** — architecture_stk_access_model, explainer_stk, prd_stk_comparison [INFERRED 0.85]
- **Emitter Realism Fork Decision and Cost Accounting** — architecture_emitter_realism_fork_decision, emitter_realism_design_doc, system_requirements_ai_aircraft_resource_cost [EXTRACTED 1.00]
- **3D Module Scaffolding and Boundary Rule** — architecture_scene3d_module_layout, architecture_essentials_scene3d_module, architecture_dependency_boundary_rule [INFERRED 0.85]
- **** — certification_requirements_baseline_requirements_emitter_range_aoa_requirements, certification_coding_standard_traceability_tag_rule, certification_traceability_matrix [EXTRACTED 1.00]

## Communities (156 total, 45 thin omitted)

### Community 0 - "Flight Log Database"
Cohesion: 0.06
Nodes (62): Connection, clear_map_background(), connect(), delete_all_markers(), delete_marker(), end_session(), fetch_session_emitter_samples(), fetch_session_pattern_events() (+54 more)

### Community 1 - "Airborne Emitter Control & Logging"
Cohesion: 0.05
Nodes (46): FlightLogger, FlightLogger.log_emitter_snapshot, AutopilotController.set_airborne_emitter_position, AutopilotController.view_airborne_emitter(slot), clear_airborne_emitter (invalidates per-slot memo), _apply_default_map_background() (main_window.py), MapView._paint_aircraft_icon (merged from _paint_aircraft + _paint_replay_position), MapView.set_replay_emitters / _paint_replay_emitters (+38 more)

### Community 2 - "Airborne Emitter Control Dialog"
Cohesion: 0.05
Nodes (17): AirborneEmitterControlDialog, EmittersPanel, _PatternGeneratorDialog, QDialog, QWidget, Prompts for altitude/speed at the moment a waypoint is added via the map's…, Manual position/heading/speed control plus a waypoint-route mode and a live…, Appends one row to the route table - the shared tail end of both the manual… (+9 more)

### Community 3 - "Autopilot Controller Core"
Cohesion: 0.05
Nodes (33): AutopilotController.command_timed Signal, AutopilotController._run, AutopilotController._submit, AutopilotController._last_sent_emitter_state, AutopilotController.set_airborne_emitter_position, ConnectionSettings, _on_command_timed (fgcore/gui/main_window.py), build_launch_args() (+25 more)

### Community 4 - "Pattern Events & Patterns Panel"
Cohesion: 0.05
Nodes (31): pattern_events table (fgcore/flightlog/database.py), EXPORT_COLUMNS Trim (Removed wall_time/fuel/on_ground), FlightLogger.log_pattern_event() (fgcore/flightlog/logger.py), _chased_emitter_marker_id (fgcore/gui/main_window.py), Called once by MainWindow right after constructing both this panel and its…, _pattern_preview_color() (map_view.py), PatternsPanel, QWidget (+23 more)

### Community 5 - "App Launch & Settings Wiring"
Cohesion: 0.08
Nodes (25): MainWindow._on_autopilot_connected, MainWindow._on_flightgear_launch_requested, AppSettingsStore.get/set_auto_start_engine_enabled, fgcore/gui/style.qss, AddEmitterDialog - the map's right-click "Add Emitter" submenu used to ask only…, A collapsible container: a clickable header that shows/hides an arbitrary body…, Fuel & Weather tab. Fuel: a plain on/off toggle (/sim/freeze/fuel, one of…, Launch/Stop/status controls for FlightGear itself, shown above the map on the… (+17 more)

### Community 6 - "Line-of-Sight Update Loop"
Cohesion: 0.08
Nodes (28): _emitter_lat_lon_height_m helper, Lazily loaded (not eagerly in __init__, since most sessions may never place a…, One mask per marker_id, built once and cached forever - ground/ marine/ship…, (lat, lon, absolute height in meters) for an emitter marker - shared by both…, Line-of-sight (fgcore.los.engine), throttled to _LOS_CHECK_INTERVAL_SEC (called…, MainWindow._update_los_readings, ElevationGrid, Path (+20 more)

### Community 7 - "MainWindow Event Handlers"
Cohesion: 0.06
Nodes (6): MainWindow, Real per-command telnet round-trip time (AutopilotController. command_timed -…, Route table Apply, from the control dialog's "Start Route" button (which always…, View This Emitter (3rd Person)" - experimental, see…, Records every currently-placed emitter's position/heading/speed that's actually…, QMainWindow

### Community 8 - "Emitters & Patterns Panels"
Cohesion: 0.08
Nodes (29): Live table of every emitter (static/airborne/marine/ship) added via the map's…, airborne_state maps marker id -> {"altitude_ft", "heading_deg", "speed_kt"}…, Populates the Emitter Cross-Reference table - rebuilt by MainWindow every…, Dedicated "Patterns" section for authoring the three preset airborne-emitter…, active_patterns is a list of {"marker_id", "name", "kind_label", "center_lat",…, QColor, Shared in-place QTableWidgetItem update helper. Several live tables in this app…, Black or white, whichever contrasts better against rgb - standard relative-… (+21 more)

### Community 9 - "3D/LOS Architecture Decisions"
Cohesion: 0.07
Nodes (29): AccessReading data model, One-way Dependency Direction (3D depends on core, not vice versa), Emitter Realism Fork — Decided (FGAIAircraft over per-emitter JSBSim), Known Open Fork: SUT-equivalent Emitter Telemetry, ModelAssignment dataclass, fgcore/scene3d + models3d Module Layout, Scene3DBridge (QObject), Staged Build Plan (1a-2, full) (+21 more)

### Community 10 - "Emitter Path Geometry Math"
Cohesion: 0.11
Nodes (33): bisect, PSAC In-Scope Components (Section 1.1), advance_along_route(), _arc_center_km(), _closest_point_on_arc_km(), _closest_point_on_segment_km(), compute_aoa_deg(), compute_emitter_cross_readings() (+25 more)

### Community 11 - "MapView Clear/Reset Methods"
Cohesion: 0.07
Nodes (7): MapView, QWidget, Appends to marker_id's own trail, creating it on first use - called every…, Drops marker_id's trail entirely - called when that emitter's marker is…, Hides every replay-related layer (route, position, replayed emitters) at once…, The full recorded path for the currently-loaded replay session - set once when…, entries: marker_id -> (lat, lon, heading_deg, kind_value, name) for every…

### Community 12 - "App Settings Store"
Cohesion: 0.11
Nodes (6): AppSettingsStore, Path, Whether to pass --config=flightcore_emitter_view.xml when launching FlightGear…, Whether to add --generic=socket,in,...,flightcore_emitter_feed when launching…, Whether to add --prop:/sim/presets/running=true when launching FlightGear via…, The FlightGear model (relative to FG_ROOT, or an add-on aircraft's own…

### Community 13 - "Map Rendering/Paint Methods"
Cohesion: 0.13
Nodes (10): One independent trail per airborne emitter - same fading-line technique as the…, Shared fading-line renderer behind _paint_trail/ _paint_emitter_trails -…, Shared "rotated airplane glyph + halo + upright label" renderer behind…, The whole loaded session's path, drawn once at a uniform (non-fading) alpha -…, The non-SUT emitters that were present during the recorded session, not just…, Dynamic map legend listing each airborne emitter's identity, the main aircraft,…, _star_polygon(), QPainter (+2 more)

### Community 14 - "FlightGear Launcher Panel"
Cohesion: 0.07
Nodes (7): _browse_row(), FlightGearLauncherPanel, QGroupBox, QHBoxLayout, Repopulates the aircraft combo (called by MainWindow after scanning FG_ROOT/the…, QLineEdit, QPushButton

### Community 15 - "Custom Waypoints Card"
Cohesion: 0.10
Nodes (13): _CustomWaypointsCard, _dimension_fields_for(), MapPatternParamsDialog, _PatternCard, QDialog, QDoubleSpinBox, QGroupBox, Builds (key, label, spinbox) triples for kind from DIMENSION_FIELD_ SPECS, pre-… (+5 more)

### Community 16 - "Autopilot Panel UI"
Cohesion: 0.08
Nodes (11): AutopilotPanel, _AxisModeRow, QGroupBox, QWidget, Loads a path (e.g. from PropertyTreePanel double-click) into the Custom…, Routes one polled telnet property value to the row that displays it., Routes an out-of-band mode engagement (Fly To / a SUT pattern, via lock_path -…, Reflects a heading-bug value set out-of-band (Fly To) in the Heading row's… (+3 more)

### Community 17 - "Telnet Property Client"
Cohesion: 0.14
Nodes (8): Suppresses set()'s per-call drain for the duration of the block, replacing it…, Lists path's direct children (FlightGear's `ls` command) - unlike get()/set(),…, Reads and discards whatever's waiting - used to eat FlightGear's welcome banner…, Like _drain_pending, but returns the decoded lines instead of discarding them -…, Remove/answer IAC negotiation sequences. Returns (clean_text_bytes,…, TelnetError, TelnetPropertyClient, RuntimeError

### Community 18 - "Autopilot Controller Properties"
Cohesion: 0.12
Nodes (10): AutopilotController, _Command, QObject, Sets only the heading bug, without touching the lock property. Aircraft with…, Engages one autopilot axis mode, or disengages that axis if mode_value is "".…, Drives FlightGear's Route Manager via its documented property command interface…, time_of_day is one of TIME_OF_DAY_LOCAL_HOURS's keys ("morning"/…, Result arrives asynchronously via property_result(label, value). (+2 more)

### Community 19 - "Session Replay Playback"
Cohesion: 0.11
Nodes (10): Fetches session_id's telemetry AND emitter snapshots (read-only - never writes…, Updates the map/panel/transport-bar to show the main aircraft AND every…, True once a session is loaded with something to replay - either an aircraft…, The one place that actually moves the replay playhead - updates the display…, Pushes one replay ghost's position to FlightGear - key is either…, Tells FlightGear to park every currently-active replay ghost (the main…, Stop, unlike Pause, means "get out of replay mode entirely" - previously this…, Step back/forward a fixed increment (the transport bar's -10s/ +10s buttons) -… (+2 more)

### Community 20 - "MapView Camera & View Controls"
Cohesion: 0.08
Nodes (7): Loads a user-supplied raster image as the map background. bounds must have…, Enables (or disables, if None) rendering from a world tile cache fetched by…, Enables (or disables, if None) drawing the place-names/borders overlay…, Always-present, non-removable markers (e.g. bulk-loaded major airports) - see…, Called once by MainWindow right after constructing both this view and its…, Independent toggle for the dashed planned-pattern outlines (SUT's and every…, Zooms toward the widget's current center - shared by the +/- buttons;…

### Community 21 - "3D Scene.js Rendering"
Cohesion: 0.13
Nodes (22): axisTriad, cameraViewCenter(), colorForEntityId(), createAxisTriad(), currentEntityPosition(), entities, evalAnimatedPosition(), headingEndpoint() (+14 more)

### Community 22 - "In-App Console Panel"
Cohesion: 0.10
Nodes (12): ConsolePanel, _LogRelay, QObject, QWidget, _QtLogHandler, Direct append, for callers that don't want to go through logging., Qt signal bridge: logging calls and stdout/stderr writes can happen on any…, Mirrors writes to the real stream (so a terminal, if any, still sees them) and… (+4 more)

### Community 24 - "Certification Docs (PSAC/Standard)"
Cohesion: 0.13
Nodes (22): Coding Standard Scope (In-Scope Algorithmic Modules), Traceability Tag Rule (Satisfies: REQ-ID), Configuration Management Baseline (Section 6, 'Rev 0'), Open Items and Assumptions Register (Section 7), Relationship to the Certified Target (Section 2), Software Level (Working Assumption: Level C), Software Life Cycle & Verification Strategy (Section 5), Airborne Emitter Live Control Requirements (REQ-EM-100..130) (+14 more)

### Community 25 - "Pattern Start/Fly Handlers"
Cohesion: 0.11
Nodes (18): _pattern_feasibility_note(), A pattern (or custom route) started from the Patterns tab -…, The main-aircraft equivalent of _on_pattern_start_requested above - pre-made…, The map's right-click "Fly Pattern Here" (MapView. contextMenuEvent) - "right-…, Returns a human-readable note (or "" if the pattern's fine) when segments'…, MapView._paint_pattern_previews, _arc_position(), min_achievable_turn_radius_km() (+10 more)

### Community 26 - "Autopilot Controller & Coding Rules"
Cohesion: 0.14
Nodes (16): Static Analyzability & Determinism Rules, datetime, compute_time_warp_seconds(), Autopilot control over FlightGear's telnet property-tree interface. Property…, Pure function of its inputs (mirrors build_launch_args's own "pure, so directly…, fgcore/gui/widgets/performance_panel.py (removed session 12), fgcore/perf/process_metrics.py, fgcore/perf/stats.py (+8 more)

### Community 27 - "Telnet Client Core"
Cohesion: 0.13
Nodes (17): contextlib, list_property_children(), list_children(), Minimal client for FlightGear's telnet property-tree interface. We deliberately…, _read_multiline(), UdpTelemetryWorker.run() (fgcore/network/), Bug: _drain_pending fixed quiet-window race, Known open items / not yet verified live (log section) (+9 more)

### Community 28 - "Marker Store (SQLite)"
Cohesion: 0.15
Nodes (7): Enum, MarkerStore, Path, Persists map markers (waypoints/destinations/ships/boats/emitters) to the same…, Persists several markers' positions in one shared transaction - see…, MapMarker, MarkerKind

### Community 29 - "Session 61 Bug Sweep"
Cohesion: 0.11
Nodes (20): set_airborne_emitter_position (fgcore/autopilot/), _MIN_ZOOM constant (map_view.py), angle_diff_deg (fgcore/mapping/emitters.py), cross_track_and_along_track_km (fgcore/mapping/emitters.py), _read_line() (fgcore/network/telnet_client.py), Antimeridian Longitude Interpolation Bug, cross_track_and_along_track_km Unguarded Division Fix, Duplicate Pattern-Stopped Row Bug (+12 more)

### Community 30 - "SUT Pattern Guidance Bugs"
Cohesion: 0.13
Nodes (20): AutopilotController.set_axis_mode, _on_clear_target() (main_window.py), _on_sample (main_window.py), _update_sut_pattern_guidance (main_window.py), EmittersPanel.add_route_waypoint, _pattern_flight_path (Segment-based exact closed-form curve, session 22), Bug: Fly-To Kept Re-Commanding Bearing After Arrival, Causing Sustained Orbit, Bug: Frozen Heading Bug Target Still Commanding Bank on Ground (+12 more)

### Community 31 - "Replay Ghost Bugs"
Cohesion: 0.14
Nodes (18): In-app console: shows Python logging output, uncaught exceptions, and anything…, AirborneEmitterControlDialog, logging, Session 13 precedent: push registered emitters on reconnect, Bug: emitter-only session discarded from replay, Bug: replay ghost never cleared on disconnect, Bug: ghost state lost on disconnect, never resynced, Bug: re-enabling ghost toggle didn't show immediately (+10 more)

### Community 32 - "Airborne Emitter Tick Loop"
Cohesion: 0.14
Nodes (18): MainWindow._on_airborne_emitter_edited, MainWindow._on_airborne_route_stop, A route/pattern-following emitter (state["segments"] set) evaluates its exact…, Straight-line distance from the emitter's current position to the end of its…, _segment_remaining_distance_km(), compute_bank_deg(), compute_pitch_deg(), position_at_elapsed_time() (+10 more)

### Community 33 - "Route Manager Panel"
Cohesion: 0.12
Nodes (5): QWidget, Called by MainWindow when the approach engages/disengages, including the…, Called by MainWindow when the route is auto-activated (e.g. right-click "Add…, Returns True if this path belonged to the route manager (so MainWindow knows…, RouteManagerPanel

### Community 34 - "Pattern Waypoint Generation"
Cohesion: 0.16
Nodes (17): certification/requirements/BASELINE_REQUIREMENTS.md, _pattern_waypoints(), Turns a PatternsPanel params dict into (waypoints, center_lat, center_lon,…, Only meaningful after exec() returns QDialog.Accepted., advance_airborne_position(), generate_circle_waypoints(), generate_figure8_waypoints(), generate_racetrack_waypoints() (+9 more)

### Community 35 - "FlightGear Window Embedding"
Cohesion: 0.13
Nodes (16): ctypes, DaVinci Resolve-in-PyQt5 embedding prior art, _enumerate_top_level_windows(), find_flightgear_render_window(), _get_window_class_name(), _get_window_process_id(), Windows-only Win32 interop for embedding FlightGear's own render window inside…, Finds FlightGear's actual 3D render window among the (possibly several, e.g. a… (+8 more)

### Community 36 - "Config & Elevation Grid"
Cohesion: 0.13
Nodes (9): dataclasses, Central configuration for the FlightGear <-> Python link. These values must…, ElevationGrid - loads a plain numpy elevation grid (.npz) exported offline by…, MapBackground, MapBackgroundStore, Path, Persists the user's custom map background image (path + geographic bounds of…, Persists small user-editable app settings (FlightGear's $FG_HOME path, needed… (+1 more)

### Community 37 - "HOW_TO_USE Bug Fix Log"
Cohesion: 0.12
Nodes (18): HOW_TO_USE.md, Bug: ghost bookkeeping key discarded without real clear, Bug: FlightLogger.flush() ignored emitter buffer size, Bug: no message that only 7 emitters get FlightGear ghosts, Bug: unguarded MarkerKind conversion in replay paint, Regression: Stop Logging no longer selects finished session, Cleanup: removed unused undecimated replay route list, Fix: throttle redundant emitter snapshot logging (+10 more)

### Community 38 - "Autopilot Mode Engagement Bugs"
Cohesion: 0.14
Nodes (17): engage_kap140_altitude, _engage_fly_to_heading (main_window.py), _on_altitude_apply (main_window.py), _on_pattern_fly_with_sut_requested (main_window.py), _AxisModeRow.set_mode_selection, AutopilotPanel.set_mode_selection, Bug: Unconditional Speed Hold Stalls a Fast Already-Flying Aircraft, Bug: altitude_ft Stored/Displayed but Never Commanded to Autopilot (+9 more)

### Community 39 - "Flight Path Generation (Patterns)"
Cohesion: 0.16
Nodes (15): Nasal turn-anticipation FMS script (user reference), _pattern_flight_path(), Builds the actual flight path (see fgcore/mapping/emitters.py's…, The airborne-emitter equivalent of _pattern_waypoints - turns a PatternsPanel…, circle_flight_path(), figure8_flight_path(), racetrack_flight_path(), Start (lat, lon, heading_deg) plus a single constant-radius arc Segment tracing… (+7 more)

### Community 40 - "Route Manager & Airports Data"
Cohesion: 0.17
Nodes (13): csv, Route Manager: drives FlightGear's own built-in route manager via its…, load_major_airports(), Loads the bundled major-airports list for use as preloaded map markers when…, gzip, math, Session 1: initial feature build-out, re (+5 more)

### Community 41 - "SUT Target & Pattern Guidance"
Cohesion: 0.16
Nodes (10): Called from _on_sample every telemetry sample while self._sut_pattern is active…, The dedicated "Stop SUT Pattern" button - also called on natural pattern…, Sets the target the Navigation panel tracks progress toward - and actually the…, Heading Bug mode is what actually makes a generic-autopilot aircraft turn - see…, pattern_cycle_status(), PatternCycleStatus, Live pattern-timing/cycle-count info for both airborne emitters and SUT.…, See PatternCycleStatus's own docstring for the fields and why this needs no new… (+2 more)

### Community 42 - "MapView Widget Core"
Cohesion: 0.14
Nodes (13): collections, contextMenuEvent() right-click menu, MarkerKind enum (emitter kinds), Custom-painted 2D map widget - either a real high-resolution world tile cache…, zoom_by()/set_locked()/fullscreen toggle, itertools, Bug: replay route re-decimated on every repaint, Per-emitter flight trails feature (+5 more)

### Community 43 - "Environment/Weather Actions"
Cohesion: 0.13
Nodes (5): action(), Switches FlightGear's active view to a chase view of airborne emitter slot -…, Couples the generic autopilot to the tuned ILS (NAV1 CDI Course for lateral,…, Tops off every fuel tank the aircraft actually has, to its own capacity - a…, Disables FlightGear's own weather interpolation/live-fetch when enabled, so the…

### Community 44 - "Property Tree Panel"
Cohesion: 0.21
Nodes (7): _child_path(), PropertyTreePanel, QWidget, (Re)builds just the root "/" node, collapsed with one placeholder child so it's…, PropertyNode, One line of an `ls` reply - a child of the path that was listed., QTreeWidgetItem

### Community 45 - "Web Mercator Projection Math"
Cohesion: 0.15
Nodes (14): lonlat_to_tile(), lonlat_to_world_px(), meters_per_pixel(), Web Mercator projection + XYZ tile-index math - the same projection every…, Projects a lon/lat point to pixel coordinates in the "world image" at the given…, Inverse of lonlat_to_world_px., Which integer tile (x, y) a point falls in at an integer zoom level - used both…, A tile's own geographic corners: (min_lon, min_lat, max_lon, max_lat) - used to… (+6 more)

### Community 46 - "Flight Logger Core"
Cohesion: 0.14
Nodes (4): FlightLogger, QObject, entries: list of {"marker_id", "kind", "name", "lat", "lon", "altitude_ft",…, A pattern starting or stopping, for the SUT (marker_id=None) or a specific…

### Community 47 - "Pattern Params & Pursuit Bugs"
Cohesion: 0.16
Nodes (14): main_window.py _DEFAULT_PATTERN_PARAMS (removed, stale copy), WaypointAltitudeSpeedDialog (emitters_panel.py), DEFAULT_PATTERN_DIMENSIONS / DEFAULT_PATTERN_ALTITUDE_FT / DEFAULT_PATTERN_SPEED_KT (patterns_panel.py), MapPatternParamsDialog (patterns_panel.py), Bug: Two Copies of Default Pattern Dimensions Silently Drifted Apart, Bug: Pattern Progress Tied to Wall-Clock Time, Assumes Configured Speed, Bug: Pursuit Controller Cuts the Corner (Raw Odometry, No Path Feedback), Closed-Loop Turn-Rate-Limited Simulation (Standard-Rate 3 deg/s) (+6 more)

### Community 48 - "FlightGear View Container"
Cohesion: 0.18
Nodes (6): FlightGearViewContainer, QWidget, Keeps the embedded foreign window's actual size in sync with this container's -…, Wraps FlightGear's real render window (found by…, Forwards keyboard focus to the embedded window - Qt's own focus system can't…, Called whenever this pane STOPS being the visible one (main_window.py's…

### Community 49 - "Map Tile Loading & Painting"
Cohesion: 0.19
Nodes (4): Adjusts _center_lat/_center_lon so that anchor_lat/anchor_lon keeps projecting…, Draws whatever world tile imagery is cached on disk (fgcore/data/tile_cache/,…, Shared by _load_tile_pixmap/_load_label_tile_pixmap - imagery and label overlay…, QPixmap

### Community 50 - "Path Projection Math"
Cohesion: 0.16
Nodes (14): project_onto_path_km(), project_onto_path_tracked_km(), _segment_start(), A straight leg's own distance_km, or an arc's arc length (radius * angle-in-…, Returns (progress_km, cross_track_km): progress_km is the arc-length distance…, Stateful counterpart to project_onto_path_km, needed because a plain "check…, segment_length_km(), Figure-8 Stuck Re-Flying Loop 1 Forever Bug (+6 more)

### Community 51 - "MainWindow Tab Builders"
Cohesion: 0.27
Nodes (6): QWidget, Shared "collapsible sections in a vertical scroll area" layout - used by the…, Launch controls plus everything that shows/drives the main aircraft's own…, Everything about the simulated targets, separate from the main aircraft's own…, A single section since EnvironmentPanel is already one cohesive form, just…, Diagnostic/lower-level tools, reached for occasionally rather than while…

### Community 52 - "Logging Panel UI"
Cohesion: 0.19
Nodes (4): LoggingPanel, QGroupBox, Rebuilds the session combo's contents. MainWindow's _refresh_sessions feeds…, Explicitly selects session_id in the combo, if it's present - used right after…

### Community 53 - "Quantized-Mesh Terrain Build"
Cohesion: 0.21
Nodes (12): build_tile_mesh(), build_tileset(), main(), Builds a self-hosted Cesium quantized-mesh terrain tile set from a cached SRTM…, (min_lon, min_lat, max_lon, max_lat) for tile (z, x, y) under Cesium's…, Samples a (GRID_SIZE+1)x(GRID_SIZE+1) regular grid of heights from band over…, tile_bounds(), tiles_covering_bounds() (+4 more)

### Community 54 - "Map Tile Fetch Tools"
Cohesion: 0.22
Nodes (10): Namespace, Label Tile Cache (Esri Reference/World_Boundaries_and_Places, --layer labels), Session 31: Map-Accuracy Investigation, Deep India Tile Cache (Zoom 0-12), Place-Name and Airport Labels, One-time offline tool: downloads a real satellite image covering India and…, main(), _parse_args(), One-time offline tool: downloads real high-resolution Web Mercator XYZ map…, _tiles_needed() (+2 more)

### Community 55 - "3D/Terrain Tech Choices"
Cohesion: 0.17
Nodes (12): CesiumJS Chosen for 3D Rendering, Self-hosted Quantized-Mesh Terrain Pipeline, QWebEngineView + QWebChannel Embedding, SRTM/DTED Terrain Elevation Choice, Cesium (CesiumJS), DTED (Digital Terrain Elevation Data), Quantized Mesh (tile format), SRTM (Shuttle Radar Topography Mission) (+4 more)

### Community 56 - "UDP Telemetry Receiver"
Cohesion: 0.23
Nodes (6): QObject, UDP receiver for FlightGear's Generic Protocol telemetry stream. Runs as a…, Owns the worker + QThread lifecycle; this is what the GUI talks to., UdpTelemetryReceiver, UdpTelemetryWorker, time

### Community 57 - "Scene3D Bridge & Panel"
Cohesion: 0.17
Nodes (9): Scene3DBridge - the ONLY Python<->JS contact surface for the 3D view (see…, _LoggingWebEnginePage, Scene3DPanel - the 3D battlespace view (see PRD.md/architecture.md), a peer of…, Routes the embedded page's own JavaScript console output (errors included) into…, os, pyside6_qtwebchannel, pyside6_qtwebenginecore, pyside6_qtwebenginewidgets (+1 more)

### Community 58 - "Scene3D LOS Wiring & Terrain Fixes"
Cohesion: 0.20
Nodes (10): QObject, Scene3DBridge, QWidget, Scene3DPanel, Gzip FNAME header incompatible with CesiumJS gunzip, Removed gzip compression and added no-cache QWebEngineProfile, baseLayer/ImageryLayer fix (removed deprecated imageryProvider ctor option), Slot (+2 more)

### Community 59 - "HOW_TO_USE App Overview"
Cohesion: 0.18
Nodes (12): Connecting Workflow & Five-Tab Layout, Fuel & Weather Tab, Night Glass Cockpit Theme, System Tab (Property Tree, Data Logging, Console), Telemetry Panel & Latency Readouts, Running FlightCore (python main.py), Running FlightGear/FlightCore Across Two Machines, Verifying the Install (simulate_fg.py) (+4 more)

### Community 60 - "STK-Style LOS/Terrain Concepts"
Cohesion: 0.20
Nodes (11): Az-El Mask technique, CesiumTerrainProvider layer.json Y-axis flip bug, FGAIAircraft direct per-frame position control mechanism, Self-hosted quantized-mesh terrain pipeline, STK Access model, architecture.md, EMITTER_REALISM_DESIGN.md, EXPLAINER.md (+3 more)

### Community 61 - "README Project Overview"
Cohesion: 0.18
Nodes (9): _airborne_emitter_state, AutopilotController.set_airborne_emitter_position, Direct Control Mode (external position writes), FlightGear Launch/Stop Controls, Live 2D Map (Web Mercator, offline tiles), fgcore/ Project Layout, SQLite Flight Logging & Export, Telemetry via FlightGear Generic Protocol over UDP (+1 more)

### Community 62 - "Dev Simulator & Fast UDP Feed"
Cohesion: 0.22
Nodes (9): Event, Fast, fire-and-forget UDP position feed for airborne emitters. EXPERIMENTAL -…, Dev-only stand-in for a running FlightGear instance. Sends fake Generic…, Drops IAC negotiation-reply bytes a well-behaved client sends back after our…, run_fake_telnet_server(), run_udp_sender(), _strip_incoming_iac(), socket (+1 more)

### Community 63 - "Pattern-Entry Lookahead Fix"
Cohesion: 0.18
Nodes (11): _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG = 25deg (fgcore/gui/main_window.py), The smallest arc radius among segments' own turns, or None if the path has no…, _SUT_PATTERN_LOOKAHEAD_SEC (session 41, speed-scaled lookahead), _tightest_arc_radius_km(), _update_sut_pattern_guidance (fgcore/gui/main_window.py), Pattern-Entry Lookahead Hunting/Oscillation Bug (~80deg Swept Arc), Tangent-Point Pattern-Entry Capture Phase, Session 46 - Pattern-Entry Hunting/Oscillation Fix (+3 more)

### Community 64 - "Ground-Spin & Fly-To Bugs"
Cohesion: 0.20
Nodes (11): _SUT_PATTERN_SAFE_AGL_FT = 100ft (fgcore/gui/main_window.py), MainWindow._set_active_target, MainWindow._waypoint_queue, Weight-on-Wheels Too Noisy for Safe-to-Bank Decision - Real Crash, Fly-To Never Engaged Speed Hold/Altitude Hold Bug, Session 43 - Original Ground-Spin Fix, Session 44 - Ground-Spin Fix Correction (Heading Bug Must Actively Disengage), Session 48 - Weight-on-Wheels Noisy Signal Crash (+3 more)

### Community 65 - "Add Emitter Dialog"
Cohesion: 0.18
Nodes (6): AddEmitterDialog, QDialog, QDoubleSpinBox, _spin(), Add Emitter dialog never exposed range/height controls, flush_current()

### Community 66 - "Replay Transport Bar"
Cohesion: 0.22
Nodes (5): _format_hms(), QWidget, Enables/disables every control - nothing to play until a session's samples have…, Called every replay tick while playing (or after a seek/pause/ stop) to keep…, ReplayTransportBar

### Community 67 - "SRTM Terrain Fetch Tooling"
Cohesion: 0.20
Nodes (10): fetch_srtm_geotiff(), main(), Crops a lat/lon bounding box out of OpenTopography's public SRTM_GL1 mirror…, Writes a GeoTIFF crop of the given WGS84 bounding box to out_path., Offline Bundle Workflow (prepare_offline_bundle.py), Separate Python 3.12 Environment for Terrain Tooling, .venv-terrain312 Environment, rasterio (+2 more)

### Community 68 - "Session 16 GUI Reorg & Bugs"
Cohesion: 0.18
Nodes (11): 4-tab GUI reorganization (Flight/Aircraft/Emitters/System), Aircraft selection picker (discover_aircraft), Bug: embedded FlightGear view looked squeezed on resize, Bug: map's initial auto-fit zoom could lock wrong, Bug: main aircraft (SUT) never actually flew to a waypoint, Custom Waypoints card (_CustomWaypointsCard), Data Logging 'delay' investigated - by design, not a bug, Emitter-to-emitter cross-reference table (+3 more)

### Community 69 - "DO-178C Certification Foundation"
Cohesion: 0.22
Nodes (10): certification/CODING_STANDARD.md, certification/PSAC.md, TRACEABILITY.md, FlightGear Aircraft/Generic/generic-autopilot.xml, FlightGear Aircraft/Jaguar/Systems/jaguar-base.xml, FlightGear Nasal/route_manager.nas, DO-178C Level C ground-tooling scope decision, Session 11: DO-178C Level C foundation + repo placed under git (+2 more)

### Community 70 - "SQLite Logging Reliability Fixes"
Cohesion: 0.22
Nodes (9): WAL Journal Mode (fgcore/flightlog/database.py connect()), Background SQLite writer for telemetry samples. Samples arrive at up to…, MarkerStore Per-Call SQLite Connection Bug, Double start_session Silent-Abandon Bug, logger.stop() Thread-Wait Return Value Discarded Bug, Flight Logger Writer Thread Unhandled-Exception Bug, Session 56 - Telnet Batching & MarkerStore Connection Fix, test_telnet_batching_latency.py / test_telnet_batch_correctness.py (+1 more)

### Community 71 - "UDP Emitter Feed Sender"
Cohesion: 0.20
Nodes (3): One UDP socket, opened once and reused for this sender's whole lifetime -…, slots maps slot index -> (lat_deg, lon_deg, alt_ft, heading_deg, roll_deg,…, UdpEmitterFeedSender

### Community 72 - "Replay Panel UI"
Cohesion: 0.24
Nodes (3): QGroupBox, Restores the previously-selected session (if it's still in the new list) after…, ReplayPanel

### Community 73 - "3D Map Setup & Controls"
Cohesion: 0.20
Nodes (10): CesiumTerrainProvider Zoom-Pyramid Gotcha (--min-zoom must be 0), Terrain Tile Generation Pipeline, 3D Map Axis View-Snap Controls (X/Y/Z), CESIUM_BASE_URL Manual Override, CesiumJS Loaded from jsDelivr CDN, QWebChannel Integration (qrc qwebchannel.js), 3D Map Zoom Controls (+/-), 3D Map Battlespace View (Cesium) (+2 more)

### Community 74 - "Engineering Notes & Gotchas"
Cohesion: 0.22
Nodes (10): Self-Hosting CesiumJS (Deferred Follow-up), Explicitly Avoided Dependencies (web framework, ORM, telnetlib, psutil, online tiles), psutil Removed (Session 12, Performance Tab Deleted), Standard-Library Networking (socket for Telnet/UDP), Background Test Scripts Exit Code 127 After Success (Session 13), FlightGear Install Paths Reference (This Machine), ls Reply Format & Two Real Telnet Client Bugs (Session 13), _drain_pending Never Discarded Text Buffer (Stray Reply Bug) (+2 more)

### Community 75 - "KAP 140 Autopilot Integration"
Cohesion: 0.22
Nodes (9): Declared External Interface Paths Rule, engage_kap140_heading()/engage_kap140_altitude(), fgcore/protocol/telemetry_protocol.xml, FlightGear kap140-dlg.xml, FlightGear kap140-proprules.xml, Bendix/King KAP 140 autopilot integration, Session 3: real FlightGear connectivity root-caused and fixed, Session 4: aircraft icon + Fly To autopilot conflict fix (+1 more)

### Community 76 - "Telemetry Model & Turn Radius"
Cohesion: 0.25
Nodes (7): Named Constants With Cited Source Rule, Interface Contract Requirements (REQ-IF-*), Telemetry Interpretation Requirements (REQ-TLM-*), Telemetry sample model. FIELD_ORDER must match, in order, the <chunk> list in…, Standard coordinated-turn radius: R = V^2 / (g * tan(bank))., _turn_radius_ft(), Session 2: GUI overhaul, performance, turn radius, Fly To v1

### Community 77 - "KAP 140 Mode Activation"
Cohesion: 0.22
Nodes (5): action(), action(), Sets the heading bug and engages the KAP 140's HDG mode, if the connected…, Sets the altitude target and engages the KAP 140's ALT mode, if the connected…, Gets the KAP 140 panel from STBY (state 5) to ACTIVE (state 6) - every mode…

### Community 78 - "Marker/Airport Rendering Bugs"
Cohesion: 0.28
Nodes (9): MainWindow._refresh_markers(), _load_cached_pixmap (unified imagery/label tile loader), MapView._marker_at, MapView.set_reference_markers() / self._reference_markers, Bug: Bundled Airport Markers Shadow User Markers in Hit-Testing, Bug: 120-Row Airport List Concatenated Into a 4x/sec Hot-Path Refresh, Bug: Airports Always Painted Last, Hiding Coincident User Markers, Bug: fetch_map_tiles.py Docstring Examples Had Mismatched Imagery/Label Zoom Ranges (+1 more)

### Community 79 - "Cloud Layer UI Row"
Cohesion: 0.28
Nodes (5): _CloudLayerRow, QDoubleSpinBox, QHBoxLayout, One row of the Clouds card - coverage + base altitude + thickness for a single…, _spin()

### Community 80 - "Telemetry Panel UI"
Cohesion: 0.28
Nodes (3): QGroupBox, TelemetryPanel, TelemetrySample

### Community 81 - "Nasal Emitter Script Bugs"
Cohesion: 0.22
Nodes (9): flightcore_emitters.nas, Airborne emitter cap raised from 8 to 32, Bug: disconnect mid-playback jumped replay position, Bug: per-frame property lookup by name caused freeze, flightcore_environment memory note, FlightGear Nasal/local_weather/compat_layer.nas, Lesson: per-frame Nasal cost can grow with session traffic, Orphaned fgfs.exe process surviving app close (+1 more)

### Community 82 - "HOW_TO_USE Panels Overview"
Cohesion: 0.28
Nodes (9): Autopilot Panel (Heading/Altitude/Speed), Emitters Tab (Setup, Table, Control Dialog, Fast Feed, Chase View), Navigation Panel & Fly-To Tracking, Patterns Tab (Circle/Racetrack/Figure-8, Pursuit Guidance), Airborne Emitter Control Script Install (Step 7), Fly-To Never Issued an Autopilot Command (Session 16), KAP 140 vs Generic Autopilot Lock Conflict, KAP 140 Showed FAIL (Cold-and-Dark Start) (+1 more)

### Community 83 - "Early Project Decisions & Docs"
Cohesion: 0.22
Nodes (9): progress/HOW_TO_USE.md, progress/INSTALL.md, progress/NOTES.md, Eventual C++/Qt port decision (Python-first prototyping), India-scoped map/airport data decision, Session 10: renamed to FlightCore, logo, India map fetched, automated launcher, Session 13 (phase 1): C++/Qt port decision, FlightGear launch/stop screen, property-tree browser, README.md (+1 more)

### Community 84 - "KAP 140 Investigation Notes"
Cohesion: 0.25
Nodes (9): NOTES.md, Jaguar test aircraft (no KAP140), KAP140 stuck at panel state 4 without BARO press, kap140-proprules.xml, Unresolved: KAP140 state==state-old gate mystery, Session 17: KAP140 root-caused deeper; uncommanded spin found, Session 18: Fuel & Weather tab, world tiles committed, Finding: aircraft spinning independent of autopilot (c172p) (+1 more)

### Community 85 - "Window Embedding Focus Fixes"
Cohesion: 0.29
Nodes (7): _get_window_thread_id(), Forwards keyboard focus to the embedded foreign window - Qt's own focus system…, Click-and-drag "look around" inside FlightGear's own 3D view is a standard…, recover_cursor_from_embedded_window(), set_window_focus(), Bug: Launch-Time Input Lockout (SetFocus Cross-Thread Restriction), Rationale: Win32 AttachThreadInput Needed for Cross-Thread Focus/Cursor Ops

### Community 86 - "Marker Removal & Pattern Clear"
Cohesion: 0.25
Nodes (3): Small shared lookup for pattern-event logging (database.py's…, Right-click a marker on the map, choose "Remove" - see…, Clear All Emitter Patterns" button - stops every currently-pattern-following…

### Community 88 - "Pattern Preview Rendering"
Cohesion: 0.32
Nodes (4): QColor, Draws each active pattern's TRUE shape (a dense polyline from…, The color an airborne emitter's marker glyph/trail/pattern preview should paint…, Color for an emitter's dashed planned-pattern outline. Using the exact same RGB…

### Community 89 - "HOW_TO_USE Map/Replay Features"
Cohesion: 0.29
Nodes (8): Known Limitations, 2D Map Features (Imagery, Labels, Right-Click Menu), Map / FlightGear View / Replay / 3D Map Toggle, Session Replay Feature, Route Manager Panel, Embedded FlightGear View Squeezed on Resize (Session 16), FlightGear Window Embedding Wrongly Ruled Out, Then Confirmed (Session 13), Map Projection Switch: Plate-Carrée to Web Mercator (Session 13)

### Community 90 - "Elevation Grid Export Tool"
Cohesion: 0.33
Nodes (6): argparse, Delhi elevation grid (.npz), export_elevation_grid(), main(), Exports a plain numpy elevation grid (.npz) from a cached SRTM GeoTIFF (see…, numpy

### Community 91 - "Airborne Emitter Visibility Fix"
Cohesion: 0.29
Nodes (7): BASELINE_REQUIREMENTS.md, Airborne emitter visibility closed with real screenshot, FlightGear stock Nasal/tanker.nas, Bug: missing 'load' node create/remove trigger for model manager, Bug: emitter model was a marker buoy, not aircraft-shaped, Session 13 (cont.): Live-tested airborne emitter visibility, Finding: unpiloted test aircraft entered uncommanded spiral dive

### Community 92 - "Coverage-Ring Visual (Slice A)"
Cohesion: 0.29
Nodes (7): STK GettingStarted UAV/ship/radar/satellite scenario, MainWindow._on_emitter_added, MapMarker (mast_height_agl_m, range_km), Scene3DBridge.emitter_style_updated signal, scene.js KIND_COLORS palette, Slice A: coverage-range rings chosen before LOS math engine, test_scene3d_emitter_rings.py

### Community 93 - "App Exit / Orphan Process Fix"
Cohesion: 0.33
Nodes (7): AutopilotController.stop() terminate() Fallback Hardening, MainWindow.closeEvent, FlightGearLauncher.force_stop() (kill() directly), FlightCore Exit Never Actually Stopped FlightGear Bug, Session 24 Orphan fgfs.exe Incident (Cited), Session 45 - FlightCore Exit Never Stopped FlightGear, test_exit_fixes.py

### Community 94 - "Airborne Emitter Slot Control"
Cohesion: 0.29
Nodes (4): _airborne_emitter_path(), action(), Moves airborne emitter slot (0..AIRBORNE_EMITTER_SLOT_COUNT-1) to the given…, Parks a slot back at 0,0 (mid-ocean - the model's own range animation hides…

### Community 95 - "Time of Day Presets"
Cohesion: 0.33
Nodes (7): AutopilotController.set_time_of_day, compute_gmt_time_string (removed, controller.py), compute_time_warp_seconds (controller.py), environment_panel.py (Fuel & Weather tab), Bug: /sim/time/gmt Guess Was Wrong; Correct Property Is /sim/time/warp, Session 37: Auto Start Engine(s) Option; Morning/Noon/Evening/Night Presets (Original, Later Fixed), Session 40: Time of Day Presets Used Wrong FlightGear Property

### Community 96 - "Map Background Loading"
Cohesion: 0.29
Nodes (4): _dir_has_content(), Path, Cheap "has this been fetched at all" check shared by every…, Picks whatever real map source is actually available, in priority order, with…

### Community 98 - "Autopilot/Emitter Script Checks"
Cohesion: 0.29
Nodes (3): See _EMITTER_SCRIPT_CHECK_PATH's own comment and _on_autopilot_connected's call…, See _ENGINE_RUNNING_CHECK_PATH's own comment - fires once,…, See _EMITTER_SCRIPT_SLOT_COUNT_PATH's own comment - warns when an OLDER copy of…

### Community 100 - "Map Bounds Dialog"
Cohesion: 0.29
Nodes (3): _MapBoundsDialog, QDialog, Asks for the geographic coordinates of a loaded image's edges.

### Community 101 - "Navigation Panel UI"
Cohesion: 0.29
Nodes (3): NavigationPanel, QGroupBox, Shows live progress toward whatever the aircraft is currently supposed to be…

### Community 102 - "Waypoint Target Dialog"
Cohesion: 0.33
Nodes (5): QDialog, QDoubleSpinBox, WaypointTargetDialog - asks for the altitude/speed the SUT should fly to reach…, _spin(), WaypointTargetDialog

### Community 103 - "Offline Bundle Prep Script"
Cohesion: 0.47
Nodes (5): download_python_installer(), download_wheels(), main(), Prepares everything needed to set up the terrain-tile toolchain (see README.md…, subprocess

### Community 104 - "Closed-Form Flight Path Fix"
Cohesion: 0.33
Nodes (6): Old advance_along_route tick-based drift bug, Bug: emitter models had no motion interpolation in FlightGear view, Rationale: closed-form evaluation avoids tick-accumulated drift, position_at_elapsed_time closed-form evaluator, Segment class (straight/arc flight leg), Session 23: Exact closed-form flight paths + Nasal smoothing

### Community 105 - "3D Module Boundary Rule"
Cohesion: 0.40
Nodes (5): One-way Dependency Boundary Rule, fgcore/models3d/ module, fgcore/scene3d/ module, Scene3DBridge (essentials summary), Staged Build Plan (1a-2, essentials)

### Community 106 - "App Entry Point"
Cohesion: 0.60
Nodes (3): main(), Entry point: launches FlightCore. See README.md for how to launch FlightGear…, sys

### Community 108 - "Chase-View Investigation (Shelved)"
Cohesion: 0.40
Nodes (5): AirborneEmitterControlDialog, Chase-view-of-emitter investigation (shelved), Rationale: chase view shelved per user's 'or else dont do it', FlightGear stock Nasal/view.nas, Session 21: Map-click waypoint building for emitters

### Community 109 - "Python Dependencies"
Cohesion: 0.40
Nodes (5): Python Environment Setup (venv + requirements.txt), openpyxl (Excel Export), PySide6 (GUI Framework), Excel Export Dependency (openpyxl), Qt/GUI Dependencies (PySide6, PySide6-Addons)

### Community 110 - "Glossary Terms"
Cohesion: 0.50
Nodes (4): Emitter (placed threat/target object), FGAIAircraft (glossary entry), glTF (3D model format), SUT (System Under Test)

### Community 112 - "3D Entity Motion Smoothing"
Cohesion: 0.50
Nodes (4): Scene3DBridge.entity_updated signal, scene.js entity smoothing (manual lerp, ENTITY_SMOOTH_DURATION_MS), scene.js updateAxisTriadPosition, Manual wall-clock lerp chosen over Cesium SampledPositionProperty/viewer.clock

### Community 113 - "MCP Memory Server Config"
Cohesion: 0.50
Nodes (3): npx, Memory, @modelcontextprotocol/server-memory

### Community 114 - "Graphify Knowledge Graph"
Cohesion: 0.67
Nodes (3): GRAPH_REPORT.md, Graphify Knowledge Graph, graphify-out/wiki/index.md

### Community 119 - "Heading Interpolation Helpers"
Cohesion: 0.67
Nodes (3): angle_diff_deg, interpolate_recorded_trajectory, flightcore_emitters.nas

### Community 120 - "3D Camera Axis Snap"
Cohesion: 0.67
Nodes (3): scene.js cameraViewCenter, scene.js currentTriadOrigin (replaced), scene.js snapCameraToAxis

## Ambiguous Edges - Review These
- `zoomOutButton copy-paste bug (both buttons zoomed in)` → `Python 3.12/3.14 PATH conflict (recurring environment issue)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to
- `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles` → `test_session61_bugsweep.py / test_session61_bugsweep2.py`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: conceptually_related_to
- `Session 6 - Original Performance Tab (Removed Session 12, Cited)` → `Live Latency Readouts Feature (SUT + Per-Emitter)`  [AMBIGUOUS]
  progress/PROGRESS_LOG.md · relation: cites

## Knowledge Gaps
- **205 isolated node(s):** `npx`, `@modelcontextprotocol/server-memory`, `imageryProvider`, `viewer`, `INDIA_BOUNDS` (+200 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 805 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **45 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `zoomOutButton copy-paste bug (both buttons zoomed in)` and `Python 3.12/3.14 PATH conflict (recurring environment issue)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `Session 54 Milestone 3 - Planned Patterns & Replay Map Toggles` and `test_session61_bugsweep.py / test_session61_bugsweep2.py`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `Session 6 - Original Performance Tab (Removed Session 12, Cited)` and `Live Latency Readouts Feature (SUT + Per-Emitter)`?**
  _Edge tagged AMBIGUOUS (relation: cites) - confidence is low._
- **Why does `MainWindow` connect `MainWindow Event Handlers` to `Airborne Emitter Control Dialog`, `Autopilot Controller Core`, `Pattern Events & Patterns Panel`, `Line-of-Sight Update Loop`, `App Settings Store`, `FlightGear Launcher Panel`, `Custom Waypoints Card`, `Autopilot Panel UI`, `Autopilot Controller Properties`, `Session Replay Playback`, `In-App Console Panel`, `Map Panel Container`, `Pattern Start/Fly Handlers`, `Marker Store (SQLite)`, `Replay Ghost Bugs`, `Airborne Emitter Tick Loop`, `Route Manager Panel`, `Config & Elevation Grid`, `Flight Path Generation (Patterns)`, `SUT Target & Pattern Guidance`, `Property Tree Panel`, `Flight Logger Core`, `FlightGear View Container`, `MainWindow Tab Builders`, `Logging Panel UI`, `UDP Telemetry Receiver`, `Scene3D LOS Wiring & Terrain Fixes`, `Replay Transport Bar`, `UDP Emitter Feed Sender`, `Replay Panel UI`, `Telemetry Panel UI`, `Marker Removal & Pattern Clear`, `Environment Panel UI`, `Map Background Loading`, `Emitter/Waypoint Add Handlers`, `Autopilot/Emitter Script Checks`, `Collapsible Section Widget`, `Navigation Panel UI`, `Waypoint Target Dialog`, `App Entry Point`, `Connection Bar UI`?**
  _High betweenness centrality (0.165) - this node is a cross-community bridge._
- **Why does `MapView` connect `MapView Clear/Reset Methods` to `Map Bounds Dialog`, `App Launch & Settings Wiring`, `Pattern Events & Patterns Panel`, `MapView Widget Core`, `Map Rendering/Paint Methods`, `Map Tile Loading & Painting`, `MapView Camera & View Controls`, `Map Marker Hit Testing`, `Map Panel Container`, `Pattern Preview Rendering`, `Marker Store (SQLite)`?**
  _High betweenness centrality (0.086) - this node is a cross-community bridge._
- **Why does `AutopilotController` connect `Autopilot Controller Properties` to `MainWindow Event Handlers`, `UDP Emitter Feed Sender`, `Environment/Weather Actions`, `KAP 140 Mode Activation`, `Cloud Layers Control`, `Telnet Property Client`, `Autopilot Command Runner`, `Wind Setting Action`, `Airborne Emitter View Switch`, `Autopilot Controller & Coding Rules`, `Airborne Emitter Slot Control`, `Replay Ghost Bugs`?**
  _High betweenness centrality (0.082) - this node is a cross-community bridge._
- **Are the 35 inferred relationships involving `MainWindow` (e.g. with `AutopilotController` and `FlightLogger`) actually correct?**
  _`MainWindow` has 35 INFERRED edges - model-reasoned connections that need verification._