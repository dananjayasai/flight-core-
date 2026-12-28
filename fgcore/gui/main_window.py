import copy
import csv
import json
import logging
import math
import os
import re
import shutil
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

from openpyxl import Workbook

from PySide6.QtCore import QByteArray, QPoint, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDockWidget,
    QFileDialog,
    QLabel,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from fgcore.autopilot.controller import (
    AIRBORNE_EMITTER_SLOT_COUNT,
    ALTITUDE_LOCK_PATH,
    ALTITUDE_MODES,
    DEFAULT_TIME_OF_DAY_LONGITUDE_DEG,
    FG_GMT_PATH,
    FULL_FREEZE_PATH,
    HEADING_BUG_PATH,
    HEADING_LOCK_PATH,
    HEADING_MODES,
    ILS_APPROACH_DECISION_HEIGHT_AGL_FT,
    PLACED_OBJECT_SLOTS_PER_KIND,
    SPEED_UP_PATH,
    ROUTE_MANAGER_CRUISE_ALTITUDE_PATH,
    ROUTE_MANAGER_CRUISE_SPEED_PATH,
    ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH,
    ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH,
    ROUTE_MANAGER_DESTINATION_AIRPORT_PATH,
    ROUTE_MANAGER_DESTINATION_RUNWAY_PATH,
    ROUTE_MANAGER_DISTANCE_REMAINING_PATH,
    ROUTE_MANAGER_ETE_PATH,
    ROUTE_MANAGER_FLIGHT_TIME_PATH,
    ROUTE_MANAGER_MAX_WAYPOINTS_PROBED,
    ROUTE_MANAGER_NEXT_WP_DIST_PATH,
    ROUTE_MANAGER_NEXT_WP_ETA_PATH,
    ROUTE_MANAGER_NEXT_WP_ID_PATH,
    ROUTE_MANAGER_ROUTE_WP_PATH_FMT,
    ROUTE_MANAGER_TOTAL_DISTANCE_PATH,
    SPEED_LOCK_PATH,
    SPEED_MODES,
    KAP140_TARGET_ALTITUDE_PATH,
    TARGET_ALTITUDE_PATH,
    TARGET_SPEED_PATH,
    AutopilotController,
    time_of_day_target_utc,
)
from fgcore.config import DEFAULT_SETTINGS
from fgcore.flightlog import database, exporters
from fgcore.flightlog.logger import FlightLogger
from fgcore.gui.widgets.animation_toolbar import REPLAY_SPEEDS, AnimationToolbar
from fgcore.gui.widgets.autopilot_panel import LIVE_POLL_PATHS as AP_LIVE_POLL_PATHS
from fgcore.gui.widgets.autopilot_panel import AutopilotPanel
from fgcore.gui.widgets.connection_settings_dialog import ConnectionSettings, ConnectionSettingsDialog
from fgcore.gui.widgets.console_panel import ConsolePanel
from fgcore.gui.widgets.emitters_panel import EmittersPanel
from fgcore.gui.widgets.environment_panel import EnvironmentPanel
from fgcore.gui.widgets.flightgear_launcher_panel import FlightGearLauncherPanel
from fgcore.gui.widgets.flightgear_view_container import FlightGearViewContainer
from fgcore.gui.icons import icon
from fgcore.gui.unit_widgets import apply_units
from fgcore.gui.widgets.logging_panel import LoggingPanel
from fgcore.gui.widgets.new_scenario_dialog import NewScenarioDialog
from fgcore.gui.widgets.map_panel import MapPanel
from fgcore.gui.widgets.map_view import JAM_LINE_STATUS, INDIA_BOUNDS, CommLinkLine, CoverageWedge
from fgcore.gui.widgets.manage_sessions_dialog import ManageSessionsDialog
from fgcore.gui.widgets.navigation_panel import NavigationPanel
from fgcore.gui.widgets.object_browser_panel import (
    SCENARIO_OBJECT_ID,
    SUT_OBJECT_ID,
    SUT_ROUTE_OBJECT_ID,
    ObjectBrowserPanel,
)
from fgcore.gui.widgets.attachment_property_pages import (
    AttachmentsPage, build_antenna_properties_window, build_radar_properties_window, build_receiver_properties_window,
    build_sensor_properties_window, build_transmitter_properties_window,
)
from fgcore.gui.widgets.object_property_pages import build_emitter_properties_window, build_map_point_properties_window
from fgcore.gui.widgets.patterns_panel import (
    DEFAULT_PATTERN_ALTITUDE_FT,
    DEFAULT_PATTERN_DIMENSIONS,
    DEFAULT_PATTERN_SPEED_KT,
    NON_REPEATABLE_PATTERN_KINDS,
    MapPatternParamsDialog,
    PatternsPanel,
)
from fgcore.gui.widgets.property_tree_panel import PropertyTreePanel
from fgcore.gui.widgets.properties_window import PropertiesWindowManager
from fgcore.gui.widgets.replay_panel import ReplayPanel
from fgcore.gui.widgets.stop_time_bar import StopTimeBar
from fgcore.gui.widgets.route_manager_panel import RouteManagerPanel
from fgcore.gui.widgets.add_emitter_dialog import DEFAULT_EMITTER_MAST_HEIGHT_M, DEFAULT_EMITTER_RANGE_KM
from fgcore.gui.widgets.insert_object_dialog import (
    ATTACHED_TYPES, DEFAULT_AIRBORNE_ALTITUDE_FT, KIND_LABELS, METHOD_AIRPORT, METHOD_ATTACH_DEFINE, METHOD_ATTACH_FILE, METHOD_DEFAULT, METHOD_MAP_CLICK, OBJECT_TYPES,
    InsertObjectDialog, methods_for_kind, unique_object_name,
)
from fgcore.gui.widgets.scenario_forms import airport_choices
from fgcore.gui.widgets.scenario_property_pages import build_scenario_properties_window, build_sut_properties_window
from fgcore.gui.widgets.sut_signature_form import SutSignatureForm
from fgcore.gui.widgets.rwr_scope_panel import RadarBlip, RwrScopePanel
from fgcore.gui.widgets.simulation_start_dialog import SimulationStartDialog
from fgcore.gui.widgets.telemetry_panel import TelemetryPanel
from fgcore.gui.widgets.timeline_view import TimelinePanel, ViewRow
from fgcore.timeline_model import TimelineModel
from fgcore.gui.widgets.waypoint_target_dialog import WaypointTargetDialog
from fgcore.launcher.flightgear_launcher import (
    FRAME_CAP_HIDDEN_HZ, FRAME_CAP_SHOWN_HZ, FlightGearLauncher, airport_known, discover_aircraft,
)
from fgcore.attachments.model import (
    POINT_FIXED, POINT_TARGETED, SCAN_FIXED, SCAN_TRACK, AntennaSettings, Attachment, AttachmentType, TARGET_SUT, antenna_from_dict,
    antenna_to_dict, attachment_from_dict, attachment_to_dict, default_antenna, default_attachment, default_jammer,
    MODEL_SECTOR, ROLE_COMM, ROLE_JAMMER, antenna_sector, antenna_settings_holder, comm_antenna, legacy_attachments, next_attachment_name,
    resolve_antenna, target_marker_id,
)
from fgcore.comms.esm import evaluate_esm
from fgcore.comms.links import LinkTick, evaluate_links, jammer_sources, owner_key, owner_ref
from fgcore.comms.report import link_budget_text
from fgcore.gui.widgets.link_budget_window import LinkBudgetWindow
from fgcore.antennas.scan import SweepTracker
from fgcore.attachments import library as attachment_library
from fgcore.los.attachment_detection import (
    REASON_INVALID, REASON_NO_SIGNATURE, AttachmentReadout, AttachmentResult, EndState, beam_direction, combine_platform,
    effective_body_mask, fov_wedge,
    is_scanning, radar_eirp_toward_dbm, radar_result, radar_rf_value, rwr_result, scan_coverage, sensor_detects,
    target_az_el_range,
)
from fgcore.los.chains import ChainEvent, ChainTracker
from fgcore.los.coverage import CoverageTracker
from fgcore.pdw_export import export_session_pdws
from fgcore.gui.widgets.export_pdw_dialog import ExportPdwDialog
from fgcore.gui.widgets.pdw_stream_panel import PdwStreamPanel
from fgcore.pdw.dump import PdwDump
from fgcore.pdw.pulses import MAX_PDW_RATE, RadarSource, busiest, pdw_rate, radar_source
from fgcore.pdw.session import PdwSession
from fgcore.pdw.uxg import UxgError, UxgStream, default_rf_studio_folder, load_rf_studio, test_connection
from fgcore.los.eoir_presets import EOIR_SIGNATURE_PRESETS
from fgcore.gui.widgets.scenery_download_dialog import SceneryDownloadDialog
from fgcore.los.dted import DEFAULT_DTED_FOLDER, TerrainLibrary, import_dted_files, level_name
from fgcore.los.elevation_grid import DEFAULT_ELEVATION_GRID_PATH, ElevationGrid
from fgcore.los.engine import AzElMask, check_access_from_mask, check_access_straight_line
from fgcore.los.layered_terrain import LayeredTerrain
from fgcore.los.mask_builder import MaskBuilder
from fgcore.los.mask_cache import MaskCache
from fgcore.los.rcs_presets import RCS_PRESETS, rcs_at_aspect, resolve_rcs
from fgcore.los.rf_environment import RfEnvironment
from fgcore.units import Units, fmt, fmt_position
from fgcore.units import current as current_units
from fgcore.units import unit_of
from fgcore.platform_models.emitter_script import PLACED_KIND_KEYS, render_emitter_script
from fgcore.platform_models.platform_profiles import PLACED_KINDS, PlatformProfileStore
from fgcore.mapping.airports import load_major_airports
from fgcore.mapping.background import MapBackground, MapBackgroundStore
from fgcore.mapping.emitter_identity import EmitterIdentityRegistry
from fgcore.mapping.emitters import (
    destination_point_deg,
    RecordedSample,
    advance_airborne_position,
    circle_flight_path,
    compute_bank_deg,
    compute_emitter_cross_readings,
    compute_emitter_readings,
    compute_pitch_deg,
    figure8_flight_path,
    generate_circle_waypoints,
    generate_figure8_waypoints,
    generate_racetrack_waypoints,
    interpolate_recorded_trajectory,
    format_cycle_duration,
    min_achievable_turn_radius_km,
    nearest_full_loop_tangent_km,
    pattern_cycle_status,
    pattern_flight_path as _pattern_flight_path,
    position_at_elapsed_time,
    project_onto_path_tracked_km,
    racetrack_flight_path,
    roll_lead_time_sec,
    s_turn_flight_path,
    sample_flight_path,
    segment_duration_sec,
    segment_length_km,
    step_altitude_ft_toward,
    step_bank_deg_toward,
    time_remaining_in_current_segment_sec,
    waypoints_to_segments,
)
from fgcore.mapping.geo import angle_diff_deg, haversine_distance_km, initial_bearing_deg
from fgcore.mapping.marker_store import MarkerStore
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.planned_route import (PlannedWaypoint, build_timeline, planned_route_from_dict,
                                          planned_route_to_dict)
from fgcore.mapping.planned_route import flyable as planned_route_flyable
from fgcore.mapping.object_graphics import graphics_from_dict, graphics_to_dict, with_changes
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition, format_utc, scenario_info_from_dict, scenario_meta_dict
from fgcore.mapping.scenario_route import RouteWaypoint, profile_targets, route_profile, validate_route
from fgcore.scenario_clock import SPEED_STEPS, ScenarioClock, SimElapsedClock, next_speed, parse_fg_gmt
from fgcore.mapping.scenario import (
    build_scenario_dict,
    emitter_attachment_dicts,
    load_scenario_file,
    route_intent_from_state,
    save_scenario_file,
    validate_scenario_dict,
)
from fgcore.models.telemetry import TelemetrySample
from fgcore.network.udp_emitter_feed import UdpEmitterFeedSender
from fgcore.network.udp_telemetry import UdpTelemetryReceiver
from fgcore.settings_store import (
    DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID, DEFAULT_SUT_RCS_PRESET_ID, AppSettingsStore,
)
from fgcore.los.body_mask import BodyMask, body_mask_to_dict
from fgcore.gui.terrain_edit_controller import TerrainEditController
from fgcore.gui.widgets.terrain_editor_panel import TerrainEditorPanel
from fgcore.gui.terrain_import_dialog import TerrainImportDialog
from fgcore.los import terrain_edits, terrain_import, terrain_text
from fgcore.view3d.beams import beam_shapes
from fgcore.view3d.controller import View3DController
from fgcore.view3d.models import resolve_model, sut_model
from fgcore.view3d.scene_feed import (KIND_NAMES, TOOL_GESTURES, EditRejected, SceneInputs, StateInputs, SutState,
                                      access_entries, build_masks, build_scene, build_state, build_terrain,
                                      build_terrain_ui, route_points, sut_route_alt_m, validate_edit,
                                      validate_route_point, validate_terrain_gesture, validate_terrain_move)
from fgcore.view3d.edit_ops import (WAYPOINT_ALT_RANGE_FT, antenna_fields, offset_point, offset_route,
                                    shift_route_altitude)
from fgcore.view3d.scene_feed import _lat_lon as lat_lon_pair
from fgcore.view3d.scene_feed import _thin as thin_points

DB_PATH = Path(__file__).resolve().parent.parent.parent / "flightgear_logs.sqlite3"
# Scenario save/load files - anchored to the repo root the same way
# DB_PATH is above, not the process's current working directory, so
# launching the app from a different working directory doesn't scatter
# scenario files or open the Load Scenario dialog in the wrong place.
SCENARIOS_DIR = Path(__file__).resolve().parent.parent.parent / "scenarios"
# Populated by running scripts/fetch_india_map.py once (needs internet on
# whatever machine runs it) - the app itself only ever reads this local
# file, never touches the network for it. See _load_persisted_background.
DEFAULT_INDIA_MAP_PATH = Path(__file__).resolve().parent.parent / "data" / "india_map.jpg"
# Populated by running scripts/fetch_map_tiles.py (needs internet on
# whatever machine runs it, same offline-app/one-time-online-script split
# as india_map.jpg above) - real high-resolution world imagery, Web
# Mercator XYZ tiles. Auto-detected the same way: present with content ->
# used automatically, no user action needed. See _load_persisted_background.
DEFAULT_TILE_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "tile_cache"
# Place-names/borders overlay (scripts/fetch_map_tiles.py --layer labels)
# - drawn on top of DEFAULT_TILE_CACHE_DIR when present, same
# auto-detect-if-content-exists treatment, but never on its own (an
# overlay is meaningless without the base imagery under it).
DEFAULT_LABEL_TILE_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "label_tile_cache"
# "Standard"/"Terrain" basemap layers (scripts/fetch_map_tiles.py --layer
# standard/terrain) - independent of DEFAULT_TILE_CACHE_DIR above, each
# auto-detected and wired the same way, so switching MapPanel's layer
# buttons to one that was never fetched still just shows map_view.py's
# own "no cached tiles" hint rather than erroring.
DEFAULT_STANDARD_TILE_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "tile_cache_standard"
DEFAULT_TERRAIN_TILE_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "tile_cache_terrain"


def _dir_has_content(path: Path) -> bool:
    """Cheap "has this been fetched at all" check shared by every
    DEFAULT_*_TILE_CACHE_DIR auto-detect below - checking just the
    top-level entries exist is enough, without an expensive recursive
    scan of every tile file at startup."""
    return path.is_dir() and next(path.iterdir(), None) is not None


# Attachment types whose names other attachments refer to (an Antenna by
# antenna_link, a Transmitter by link_from, a Receiver by relay_of): their
# names are unique per owner and type, and renaming one re-points every
# reference to it (C2 spec 1.3, C3 spec 1.4).
_REFERENCED_TYPES = (AttachmentType.ANTENNA, AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)
_AUTOPILOT_POLL_INTERVAL_MS = 1000
# Safe to run faster than 1Hz for two reasons: (1) _on_airborne_emitter_tick
# evaluates a route/pattern's exact position directly from elapsed time
# (position_at_elapsed_time) rather than accumulating small steps, so a
# higher call rate is just more exact samples of the same fixed path, not
# faster error accumulation; (2) AutopilotController._submit coalesces by
# label, so submitting more often than the telnet worker can actually keep
# up with just means FlightGear gets the freshest position once the
# worker's free, not a growing backlog.
#
# 50 (20Hz) matches ConnectionSettings.emitter_feed_rate_hz - the rate
# FlightGear's own generic-protocol INPUT reader polls the fast UDP feed
# at. There is no benefit to generating fresh positions any slower than
# the rate FlightGear is already willing to consume them (this used to be
# 250ms/4Hz, meaning FlightGear polled 5x more often than there was
# actually new data to read - the real bottleneck was never the UDP
# transport itself, which is sub-millisecond, it was how often FlightCore
# bothered to compute a new position at all). Confirmed safe by profiling
# with a full slot's worth (24) of active emitters after fixing the
# Cross-Reference table's own O(N^2) cost (see
# _CROSS_REFERENCE_REFRESH_INTERVAL_SEC): the whole tick's own p99 cost
# is under 2ms, comfortably inside a 50ms budget even in the worst case
# measured. Still doesn't by itself fix FlightGear's own 3D view
# smoothness when NOT using the fast feed (that path is telnet-round-
# trip-bound regardless of this value - see flightcore_emitters.nas for
# the real fix there).
_AIRBORNE_EMITTER_TICK_INTERVAL_MS = 50
# Poll replies for /sim/freeze/master and /sim/speed-up are ignored for
# this long after any local Play, Pause, speed or Reset: a reply can be
# older than the command just sent (the same stale-read race as the SUT
# teleport, ruling 23 of the workspace plan).
_TIME_CONTROL_SETTLE_SEC = 1.5
# FlightGear resets its clock to the real time once while it finishes
# loading, about 20-30 s after launch (measured live 2026-12-09), which
# throws away a scenario time sent when FlightCore connected. For this long
# after FlightCore sets FlightGear's clock, a polled GMT more than
# _FG_CLOCK_GUARD_TOLERANCE_SEC away from the scenario clock is treated as
# that reset and the scenario time is sent again (_on_fg_time_property).
_FG_CLOCK_GUARD_SEC = 60.0
_FG_CLOCK_GUARD_TOLERANCE_SEC = 60.0


def _format_speed(rate: float) -> str:
    """Speed label text: whole rates without decimals ("1x", "16x"),
    others with up to 3 significant digits ("0.5x", "0.25x")."""
    if abs(rate - round(rate)) < 1e-9:
        return f"{int(round(rate))}x"
    return f"{rate:.3g}x"


# How often each active emitter's position is actually persisted to
# MarkerStore (map_markers, purely for restart recovery - see
# _last_marker_persist_time's own comment) rather than every single
# _AIRBORNE_EMITTER_TICK_INTERVAL_MS tick.
_MARKER_POSITION_PERSIST_INTERVAL_SEC = 1.0
# How often the Emitters panel's Cross-Reference table (every emitter's
# range/bearing/AOA to every OTHER emitter - an O(N^2) computation) is
# actually recomputed, rather than every single airborne-emitter tick -
# see its own call site's comment for the profiling that justified this.
_CROSS_REFERENCE_REFRESH_INTERVAL_SEC = 1.0
# How often the SUT-vs-each-emitter line-of-sight check (fgcore.los.engine)
# is recomputed - same reasoning/cadence as _CROSS_REFERENCE_REFRESH_
# INTERVAL_SEC above: real terrain sampling per pair, no benefit to a
# human (or the 3D view's own colored lines) from updating faster than
# once a second.
_LOS_CHECK_INTERVAL_SEC = 1.0
# How stale self._last_sut_sample_received_at (set in _on_sample, wall-
# clock time.time()) can get before the Coverage Figures of Merit tick
# in _update_los_readings treats telemetry as having stalled rather than
# genuinely flowing - see that method's own comment for why this exists:
# a FlightGear crash/close without the user clicking Disconnect leaves
# self._last_aircraft_position frozen forever, and without this check
# coverage would keep accumulating time against that frozen, increasingly
# wrong position. 3.0s is comfortably above normal 10Hz-packet jitter
# while still catching a real stall within a few LOS-check ticks.
_COVERAGE_STALE_DATA_AGE_SEC = 3.0
# Used as an emitter's absolute height (meters, MSL-ish) when it sits
# outside real terrain coverage - matches architecture.md's own "STK
# simple mode" (flat ground at the facility's own altitude): mast_height_
# agl_m alone, since there's no real ground elevation to add it to.
_LOS_DEFAULT_MAST_HEIGHT_M = DEFAULT_EMITTER_MAST_HEIGHT_M  # same value the Position page shows
# Wedge length on the 2D map for a radar or sensor whose platform has no
# range ring and (for a sensor) no max range of its own.
_DEFAULT_WEDGE_RADIUS_KM = 50.0
# How long the 3D View keeps the SUT's and each aircraft's trail.
_VIEW3D_TRAIL_SECONDS = 300.0


class _CoverageItem(NamedTuple):
    """One enabled radar or sensor attachment, ready to draw: its owner
    (None = the SUT), where the owner is now, the attachment, a radar's
    resolved antenna, the direction it tracks or points at (None when
    unknown) and how far its coverage reaches in km. Shared by the 2D
    wedges (_coverage_wedges) and the 3D beams (view3d_state)."""
    owner_id: int | None
    observer: EndState
    attachment: Attachment
    antenna: AntennaSettings | None
    ref: tuple[float, float] | None
    radius_km: float

# The blank result _evaluate_attachment returns for a radar or sensor whose
# values made the detection maths raise: not detected, no Pd, no signal,
# reason "invalid values" (shown as the results tree's tooltip).
_INVALID_ATTACHMENT_RESULT = AttachmentResult(False, None, None, REASON_INVALID)
# _log_emitter_snapshot's throttle skips logging an emitter whose state is
# unchanged since its last snapshot, but forces one anyway at least this
# often even when nothing changed - bounds how long an idle span can go
# between two logged points to this, rather than the whole idle duration
# (see _last_logged_emitter_time's own comment for the drift this fixes).
_EMITTER_SNAPSHOT_KEEPALIVE_SEC = 2.0
# Slot 0's "active" property always exists with a real boolean value
# (0 or 1) once flightcore_emitters.nas has actually run
# flightcore_init_emitters() - checked once per connect as a proxy for
# "is the script loaded at all", since a plain telnet `set` against an
# emitter slot's properties succeeds regardless of whether anything on
# the FlightGear side is actually listening.
_EMITTER_SCRIPT_CHECK_PATH = "/ai/models/flightcore-emitter[0]/active"
# Reports whichever FLIGHTCORE_EMITTER_SLOT_COUNT the installed copy of
# flightcore_emitters.nas was built with. Re-running "Install Emitter
# Control Script" after this repo's own copy changes is a manual step
# nothing forces, so an old install can be sitting in $FG_HOME/Nasal/
# with a smaller slot count than AIRBORNE_EMITTER_SLOT_COUNT. FlightCore's
# Python side round-robins across all slots regardless, so an emitter
# assigned a slot beyond an outdated script's smaller count would
# otherwise silently never render, indistinguishable from the script
# being missing entirely without this separate check.
_EMITTER_SCRIPT_SLOT_COUNT_PATH = "/sim/flightcore/script-slot-count"
# Written by flightcore_report_placed_config() in the script: how many
# placed-object slots per kind the installed copy has, and which model
# path it was templated with for each kind. A copy that predates placed
# objects never writes them (the slots-per-kind reply won't parse), and a
# path that differs from the current Platform Profile means the model
# changed since the last install - both need a reinstall + FlightGear
# restart, and neither is otherwise visible (a placed object just never
# appears, or appears with the old model).
_EMITTER_SCRIPT_PLACED_SLOTS_PATH = "/sim/flightcore/placed-slots-per-kind"
_EMITTER_SCRIPT_PLACED_PATH_FMT = "/sim/flightcore/placed-model-path/{key}"
# "Auto Start Engine(s)" (flightgear_launcher_panel.py) is launch-args-only
# (--prop:/sim/presets/running=true) - a best-effort preset FlightGear's
# own aircraft-specific Nasal startup logic may or may not honor, with no
# feedback either way today; a checklist-gated aircraft (magnetos/mixture/
# fuel pump/starter sequencing) commonly ignores it and stays cold-and-
# dark, silently. This path + the delay below turn that into an honest,
# visible "it didn't work" instead of nothing at all - still can't force
# a generic engine start (every aircraft's own startup properties differ
# too much for one universal fix), just surfaces the failure.
_ENGINE_RUNNING_CHECK_PATH = "/engines/engine[0]/running"
_ENGINE_START_CHECK_DELAY_MS = 8000
# Session replay's own timer, independent of the airborne emitter one
# above, since replay runs whether or not any emitter exists. 100ms
# (10Hz) for a reasonably smooth scrub/playhead on the map; the
# FlightGear-side "ghost" push this drives goes through the same
# AutopilotController coalescing as everything else, so this doesn't
# reopen the queue-backlog problem.
_REPLAY_TICK_INTERVAL_MS = 100
# Slots reserved for session replay's own "ghosts" - the main aircraft's
# own replayed position, plus up to _REPLAY_EMITTER_GHOST_SLOTS-many
# emitters that were present during the recorded session, so replay can
# show every emitter that appeared in the recording, not just the
# aircraft. See _register_airborne_emitter's own comment for why real
# emitters never round-robin into any of these. A replay with more
# distinct emitters than reserved slots still shows all of them on the
# map (map display isn't slot-limited) - only the FlightGear-side 3D
# ghost is capped at this many simultaneously.
_REPLAY_GHOST_SLOT = AIRBORNE_EMITTER_SLOT_COUNT - 1
_REPLAY_EMITTER_GHOST_SLOT_COUNT = 7
_REPLAY_EMITTER_GHOST_SLOTS = list(range(_REPLAY_GHOST_SLOT - _REPLAY_EMITTER_GHOST_SLOT_COUNT, _REPLAY_GHOST_SLOT))
_REPLAY_RESERVED_SLOT_COUNT = len(_REPLAY_EMITTER_GHOST_SLOTS) + 1

# Emitter kinds shown in FlightGear as fixed "placed objects", mapped to
# their pool key in flightcore_emitters.nas / AutopilotController.
# set_placed_object (fgcore.platform_models.emitter_script.PLACED_KIND_KEYS).
# PLACED_KINDS and PLACED_KIND_KEYS are in the same order (static/marine/ship).
_PLACED_KIND_KEYS_BY_MARKER_KIND = dict(zip(PLACED_KINDS, PLACED_KIND_KEYS))
# Sentinel key for the main aircraft's own replay ghost in the unified
# _replay_ghost_slots/_replay_active_ghosts maps (see _push_replay_ghost/
# _deactivate_replay_ghosts) - distinct from any real marker_id (an int),
# so the two can share one dict/set safely.
_REPLAY_SUT_GHOST_KEY = "sut"
# "Arrived" notification threshold for the Navigation panel's target
# tracking - close enough that GPS/telemetry jitter wouldn't plausibly
# still call it "en route".
_TARGET_ARRIVAL_THRESHOLD_KM = 1.5
# How far ahead, in km of actual distance flown, _update_sut_pattern_
# guidance aims the heading bug on a pattern's own curve - a
# pursuit-guidance lead point, not the aircraft's own exact
# current-progress position (see that method's docstring for why a real,
# physically-turning aircraft needs a lead point at all). Expressed as a
# distance rather than a fixed time so the lead point tracks the same
# physical distance ahead regardless of how fast the pattern is being
# flown. 0.5km is short enough to hug the curve reasonably tightly even
# at the smallest sensible pattern radius, long enough that the lead
# point doesn't sit right on top of the aircraft's own current position
# (which would give a near-zero-distance bearing that's numerically noisy
# and wouldn't actually lead the aircraft into an upcoming turn early) -
# and, being a distance rather than a time, it means the same thing
# regardless of how fast the real aircraft actually flies.
_SUT_PATTERN_LOOKAHEAD_KM = 0.5

# The fixed _SUT_PATTERN_LOOKAHEAD_KM above is only a couple of seconds
# ahead at a fast jet's real speed, far too short a horizon for stable
# pursuit tracking (lookahead needs to scale with speed - standard
# pure-pursuit tuning fact). This is the time headway used to compute a
# speed-scaled lookahead distance instead, floored at the fixed km value
# above so slow/GA aircraft behave the same way - see
# _update_sut_pattern_guidance's own comment where it's used.
_SUT_PATTERN_LOOKAHEAD_SEC = 10.0

# Engaging Speed Hold unconditionally on every pattern start would mean an
# aircraft already flying at a real cruise speed (a Jaguar at 250kt, say)
# has its throttle immediately yanked toward whatever the pattern's own
# configured speed_kt is (Patterns panel default: 80kt) - a huge, sudden
# deceleration that can stall/depart controlled flight entirely. Below
# this groundspeed, the aircraft is taken to be stationary/taxiing and
# genuinely needs the push; at or above it, it's assumed to already be
# under way and its existing throttle/speed is left alone entirely - the
# corner-cutting fix (project_onto_path_km) already tracks the curve
# correctly at whatever real speed the aircraft actually has, with no
# need to match the pattern's own configured speed at all.
_SUT_PATTERN_STATIONARY_SPEED_KT = 20.0
# How close (km) the real aircraft must get to a teleported pattern's
# own start point before _update_sut_pattern_guidance trusts telemetry
# again - see _on_pattern_fly_with_sut_requested's own "teleport_pending"
# comment. reposition_aircraft's telnet write is asynchronous, so
# several STALE telemetry samples (10Hz - far cheaper than one ~0.3-0.4s
# telnet round trip) carrying the pre-teleport position normally arrive
# and would otherwise get processed as real route-tracking data before
# the real teleport lands.
# A scenario route ends when its furthest progress is within this of
# the path's end, or the SUT is within _SCENARIO_ROUTE_ARRIVAL_KM of the
# last waypoint after flying half the route (_update_sut_pattern_guidance).
_SCENARIO_ROUTE_END_KM = 0.1
_SCENARIO_ROUTE_ARRIVAL_KM = 0.5
_SUT_PATTERN_TELEPORT_ARRIVAL_KM = 0.1
# How long to wait for a teleport to land before giving up and falling
# back to normal capture-phase tracking from wherever the aircraft
# actually is - comfortably above the telnet layer's own real
# per-command latency, so one merely-slow round trip isn't mistaken for
# "it never landed".
_SUT_PATTERN_TELEPORT_TIMEOUT_SEC = 5.0

# Weight-on-wheels can flip false at a mere ~7-8 ft AGL and stay there for
# several seconds on a marginal bounce right at the edge of flying speed
# - not a clean, steadily-climbing takeoff. If Heading Bug re-engages and
# banks hard the instant telemetry reports "airborne" while the aircraft
# is still essentially skimming the runway, it can crash outright. Plain
# weight-on-wheels is too noisy a signal to trust alone for "safe to bank
# now" - it can read false for one bounce while genuinely still at
# ground-effect height, not real, sustained flight. altitude_agl_ft is a
# direct, real distance-to-ground measurement, immune to a single noisy
# gear-contact sample - required to clear this margin (a modest cushion
# above realistic ground-effect/bounce noise, well below any real cruise
# or pattern altitude) in addition to on_ground being false before
# Heading Bug is trusted to re-engage.
_SUT_PATTERN_SAFE_AGL_FT = 100.0

# A speed-scaled lookahead (_SUT_PATTERN_LOOKAHEAD_SEC) sizes the
# lookahead purely off real speed, with no regard for how big the pattern
# itself is. Near a small/tight circle, the same lookahead distance
# corresponds to a much larger swept angle than on a big one, and how
# fast that aim point's bearing (as seen from the aircraft) changes is
# what the autopilot's roll response actually has to track - an aim
# point sweeping a large arc ahead moves at a wildly uneven apparent rate
# as the geometry changes, driving the aircraft to hunt instead of
# holding a clean, constant bank while tracking the curve. This caps the
# lookahead (in km) at whatever value keeps the swept angle to a much
# gentler ~25 degrees on the pattern's own tightest turn - comfortably
# inside the roughly 20-30 degree lookahead angle standard pure-pursuit/L1
# guidance schemes for orbit-following actually use - while leaving a
# genuinely large pattern (where the speed-scaled lookahead is already a
# small fraction of its own radius) unaffected.
_SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG = 25.0

# How many seconds ahead the pattern guidance predicts the aircraft's own
# position before aiming at the lookahead point. A real autopilot's heading
# hold answers a new heading bug seconds late (the Jaguar's banks about 5 s
# after the bug moves: a PI heading stage, then a slow roll stage), so a bug
# aimed from where the aircraft IS arrives when it is already somewhere else;
# each correction overshoots and the aircraft weaves either side of the curve
# (measured live on a 16 km circle: +-20 deg of heading, +-30 deg of bank,
# a weave every 50 s). Aiming from where it WILL be, along its current
# heading and turn, cancels most of that lag (see _predicted_position).
_SUT_PATTERN_PREDICT_SEC = 5.0

logger = logging.getLogger(__name__)


def _predicted_position(sample: TelemetrySample, seconds: float) -> tuple[float, float]:
    """Where the aircraft will be after `seconds` if it keeps its current
    groundspeed, heading and bank: the turn rate is g * tan(bank) / speed
    (a level, coordinated turn), and the arc is approximated by one straight
    step along the heading it has halfway through. seconds <= 0 or a speed
    under 1 kt gives the sample's own position."""
    speed_ms = sample.groundspeed_kt * 0.514444  # 1 kt = 0.514444 m/s
    if seconds <= 0.0 or speed_ms < 0.5:
        return sample.latitude_deg, sample.longitude_deg
    turn_rate_deg_s = math.degrees(9.81 * math.tan(math.radians(sample.roll_deg)) / speed_ms)
    mid_heading = sample.heading_deg + turn_rate_deg_s * seconds / 2.0
    return destination_point_deg(sample.latitude_deg, sample.longitude_deg, mid_heading, speed_ms * seconds / 1000.0)


def _signed_offset_km(path_lat: float, path_lon: float, path_heading_deg: float, lat: float, lon: float) -> float:
    """How far (lat, lon) lies to the right (+) or left (-) of a path
    passing through (path_lat, path_lon) on path_heading_deg: the distance
    between the two points times the sine of the angle between the path's
    heading and the bearing to (lat, lon)."""
    distance_km = haversine_distance_km(path_lat, path_lon, lat, lon)
    if distance_km == 0.0:
        return 0.0
    angle = math.radians(initial_bearing_deg(path_lat, path_lon, lat, lon) - path_heading_deg)
    return distance_km * math.sin(angle)


def _tightest_arc_radius_km(segments: list) -> float | None:
    """The smallest arc radius among segments' own turns, or None if the
    path has no arcs at all (straight-only - not a case any of the three
    preset pattern kinds actually produce today, but kept general rather
    than assuming one exists). Shared by _pattern_feasibility_note and
    _update_sut_pattern_guidance's lookahead cap so the two can't
    independently drift on the same "what's the tightest turn in this
    pattern" question."""
    arc_radii_km = [s.radius_km for s in segments if s.kind == "arc" and s.radius_km > 0]
    return min(arc_radii_km) if arc_radii_km else None


def _pattern_waypoints(kind: str, params: dict) -> tuple[list[tuple[float, float]], float, float, str, str]:
    """Turns a PatternsPanel params dict into (waypoints, center_lat,
    center_lon, kind_label, dims_text) - shared by
    MainWindow._on_pattern_start_requested (flies it with a new airborne
    emitter) and _on_pattern_fly_with_sut_requested (flies it with the
    main aircraft instead), so the two entry points can't drift out of
    sync on what a given pattern kind actually generates.

    kind == "custom" is the odd one out: params carries a ready-made
    "waypoints" list directly (from _CustomWaypointsCard's table) instead
    of center_lat/center_lon + dimensions to generate a shape from -
    "center" for display purposes is just the first waypoint, since a
    hand-built route has no single defining center the way a preset
    pattern does."""
    if kind == "custom":
        waypoints = params["waypoints"]
        center_lat, center_lon = waypoints[0]
        return waypoints, center_lat, center_lon, "Custom", f"{len(waypoints)} custom waypoint(s)"

    center_lat = params["center_lat"]
    center_lon = params["center_lon"]
    if kind == "circle":
        diameter_km = params["diameter_km"]
        waypoints = generate_circle_waypoints(center_lat, center_lon, diameter_km / 2.0)
        return waypoints, center_lat, center_lon, "Circle", f"Diameter {diameter_km:.2f} km"
    if kind == "racetrack":
        length_km = params["length_km"]
        diameter_km = params["diameter_km"]
        waypoints = generate_racetrack_waypoints(
            center_lat, center_lon, params["orientation_deg"], length_km, diameter_km
        )
        return waypoints, center_lat, center_lon, "Racetrack", f"Length {length_km:.2f} km x Diameter {diameter_km:.2f} km"
    if kind == "figure8":
        loop_diameter_km = params["loop_diameter_km"]
        waypoints = generate_figure8_waypoints(center_lat, center_lon, params["orientation_deg"], loop_diameter_km / 2.0)
        return waypoints, center_lat, center_lon, "Figure-8", f"Loop diameter {loop_diameter_km:.2f} km"
    if kind == "standoff_orbit":
        radius_km = params["radius_km"]
        waypoints = generate_circle_waypoints(center_lat, center_lon, radius_km)
        return waypoints, center_lat, center_lon, "Standoff Orbit", f"Standoff radius {radius_km:.2f} km"
    # s_turn: no legacy polygon-approximation generator exists for this
    # kind (it's new, not a replacement of an older one) - derive the
    # display waypoints directly from the same real flight path
    # _pattern_flight_path below would build, rather than writing a
    # second, separately-approximated shape generator that could drift
    # out of sync with the real one.
    start_lat, start_lon, start_heading, segments = s_turn_flight_path(
        center_lat, center_lon, params["base_heading_deg"], params["sweep_deg"],
        params["radius_km"], int(params["repeat_count"]),
    )
    waypoints = sample_flight_path(start_lat, start_lon, start_heading, segments)
    return waypoints, center_lat, center_lon, "S-Turn", f"Sweep {params['sweep_deg']:.1f} deg x {int(params['repeat_count'])} cycles"


def _center_for_click_as_start(kind: str, click_lat: float, click_lon: float, params: dict) -> tuple[float, float]:
    """Given the point the user actually clicked and the params a pattern
    needs (minus center_lat/center_lon, which this computes), returns the
    center value that makes the pattern's own real start point land on
    click_lat/click_lon - the fix for a confirmed bug where center_lat/
    center_lon were set directly to the click, so the actual flight
    start ended up offset by the pattern's own radius/half-length
    instead of landing where the user clicked.

    Works generically for every center-based kind (circle/racetrack/
    figure8/standoff_orbit/s_turn all translate rigidly with their
    center - shifting the center by some delta shifts the computed start
    point by very nearly the same delta) by computing the path with the
    current best-guess center, measuring how far that lands the start
    point from the actual click, and shifting the guess by the opposite
    of that gap - rather than inverting each kind's own center-to-start
    formula by hand. Iterated a few times rather than once: Circle/
    Figure-8/S-Turn converge after the very first shift (their offset
    from center is purely latitudinal or zero, so it doesn't depend on
    which latitude the shift was computed at), but Racetrack's offset
    has an east-west component, and degrees of longitude per km shrink
    at higher latitudes - so a single shift computed at the click's own
    latitude slightly undershoots once the center actually moves. A few
    more iterations closes that gap to well under a meter; the extra
    cost is a few more cheap calls to _pattern_flight_path, not
    measurable against a single map click. "custom" (a plain waypoint
    list, used by Straight-Line Run and the multi-point route builder)
    has no center concept at all and never calls this - its start is
    just waypoints[0] directly."""
    center_lat, center_lon = click_lat, click_lon
    for _ in range(3):
        trial_params = dict(params)
        trial_params["center_lat"] = center_lat
        trial_params["center_lon"] = center_lon
        trial_start_lat, trial_start_lon, _start_heading, _segments = _pattern_flight_path(kind, trial_params)
        center_lat += click_lat - trial_start_lat
        center_lon += click_lon - trial_start_lon
    return center_lat, center_lon


# Commanding Speed Hold toward a target most real aircraft can never
# physically reach means the speed-with-throttle PID has no way to ever
# stop calling for more power and pins the throttle at maximum
# indefinitely. A full-power ground roll with no rudder/nosewheel
# correction (a control channel this app has never modeled at all - see
# _update_sut_pattern_guidance's own ground-handling notes) is a
# well-understood real-aviation hazard (torque/P-factor swerve) with
# nothing here to counteract it, and can produce a full crash: real
# heading swinging wildly every second while stuck at low groundspeed
# with the heading axis genuinely off, ending with every value frozen
# solid, throttle pinned at 100%, engine RPM near zero. This threshold
# catches unrealistic configured pattern speeds before they reach Speed
# Hold, since a misconfigured value well above what any real aircraft can
# achieve is a standing, worth-flagging risk rather than a one-off typo.
_UNREALISTIC_SPEED_KT_WARNING_THRESHOLD = 300.0


def _pattern_feasibility_note(segments: list, speed_kt: float) -> str:
    """Returns a human-readable note (or "" if the pattern's fine) when
    segments' tightest arc is smaller than min_achievable_turn_radius_km
    at speed_kt: a real aircraft asked to turn tighter than that will fly
    the tightest circle it actually can instead of the literal impossible
    geometry (exactly what the pursuit-guidance fix in
    _update_sut_pattern_guidance already degrades to gracefully) - this
    just surfaces that constraint up front instead of only showing up
    afterward as "why doesn't it match the shape exactly". Checks every
    arc segment (not just "the" radius) so it works the same for any
    kind, present or future, without needing to know per-kind which
    params key holds the radius.

    Also warns when speed_kt itself is unrealistically high for most
    aircraft (see _UNREALISTIC_SPEED_KT_WARNING_THRESHOLD's own comment
    for the risk this guards against) - a genuinely fast jet is a
    legitimate use of this app, so this is a warning to double-check, not
    a block, but it's worth always showing rather than only being caught
    by chance."""
    notes = []
    if speed_kt > _UNREALISTIC_SPEED_KT_WARNING_THRESHOLD:
        notes.append(
            f"{fmt(speed_kt, 'speed', 'kt')} is unusually fast for most aircraft - if this one can't actually reach it, "
            "the throttle will stay pinned at maximum, which can cause serious ground-handling problems on "
            "takeoff (this app doesn't control rudder/nosewheel steering) - double-check this is intended"
        )
    tightest_km = _tightest_arc_radius_km(segments)
    if tightest_km is not None:
        min_achievable_km = min_achievable_turn_radius_km(speed_kt)
        if tightest_km < min_achievable_km:
            notes.append(
                f"this pattern's tightest turn ({fmt(tightest_km, 'distance', 'km')} radius) is tighter than "
                f"{fmt(speed_kt, 'speed', 'kt')} can achieve without an unrealistically steep bank "
                f"(~{fmt(min_achievable_km, 'distance', 'km')} minimum) - "
                "it'll fly the tightest turn it actually can instead"
            )
    if not notes:
        return ""
    return "note: " + "; ".join(notes)


def _segment_remaining_distance_km(
    new_lat: float,
    new_lon: float,
    path_start_lat: float,
    path_start_lon: float,
    path_start_heading_deg: float,
    segments: list,
    speed_kt: float,
    segment_index: int,
) -> float | None:
    """Straight-line distance from the emitter's current position to the
    end of its current segment - the "distance to next" figure shown in
    the Active Routes/Patterns tables, now that a route is flown as
    continuous segments (see fgcore/mapping/emitters.py's Segment) rather
    than discrete waypoints - a segment's own end is the closest
    equivalent left to "the next waypoint". None only if speed_kt <= 0
    (shouldn't happen here - the tick loop already skips stopped emitters
    before this is called - but segment_duration_sec's own contract
    returns +inf for that case, so this stays consistent with it rather
    than assuming it can't happen)."""
    durations = [segment_duration_sec(s, speed_kt) for s in segments]
    if durations[segment_index] == float("inf"):
        return None
    end_of_segment_elapsed = sum(durations[: segment_index + 1])
    end_lat, end_lon, _end_heading, _end_index, _finished = position_at_elapsed_time(
        path_start_lat, path_start_lon, path_start_heading_deg, segments, speed_kt, end_of_segment_elapsed, repeat=False,
    )
    return haversine_distance_km(new_lat, new_lon, end_lat, end_lon)


# Default dimensions for the map's right-click "Fly Pattern Here" - same
# defaults PatternsPanel's own spin boxes start at, so a right-click
# shortcut and the Patterns panel agree on what "just fly a circle here"
# means without asking for numbers first. Built from patterns_panel.py's
# own DEFAULT_PATTERN_DIMENSIONS/ALTITUDE/SPEED - a single source of truth
# shared with the Patterns panel's own spin-box defaults, so the map's "Fly
# Pattern Here" shortcut can never silently drift out of sync with the
# tab. Edit patterns_panel.py's defaults (not this dict directly) to
# change the out-of-the-box pattern size. "repeat" defaults to True except
# for NON_REPEATABLE_PATTERN_KINDS (S-Turn), whose path doesn't end where
# it started - see that constant's own comment in patterns_panel.py.
_DEFAULT_PATTERN_PARAMS: dict[str, dict] = {
    kind: {
        "altitude_ft": DEFAULT_PATTERN_ALTITUDE_FT, "speed_kt": DEFAULT_PATTERN_SPEED_KT,
        "repeat": kind not in NON_REPEATABLE_PATTERN_KINDS, **dims,
    }
    for kind, dims in DEFAULT_PATTERN_DIMENSIONS.items()
}


def _format_mm_ss(total_sec: float) -> str:
    """"4m 32s"-style formatting for the Coverage Figures of Merit
    readout. Minutes can exceed 59 (e.g. "72m 03s") - there's no hour
    rollover, since a single flight session running that long is
    already an edge case better shown as a plain minute count than
    hidden behind an hour digit most of this project's own sessions
    will never reach."""
    total_sec = max(0.0, total_sec)
    minutes = int(total_sec // 60)
    seconds = int(total_sec % 60)
    return f"{minutes}m {seconds:02d}s"


def _chain_log_row(event: "ChainEvent", now: float) -> tuple[str, str, str, float]:
    """Shared row-shape for both export formats - a still-open
    interval's Ended cell is blank and its Duration is computed live
    against now rather than left blank, matching EmittersPanel.
    set_chain_log's own live-duration convention for the in-app table."""
    started_text = time.strftime("%H:%M:%S", time.localtime(event.started_at))
    ended_text = "" if event.ended_at is None else time.strftime("%H:%M:%S", time.localtime(event.ended_at))
    duration_sec = round((now if event.ended_at is None else event.ended_at) - event.started_at, 1)
    return (event.label, started_text, ended_text, duration_sec)


def _chain_log_rows_by_marker(events: list["ChainEvent"]) -> list[tuple[int | None, str, list["ChainEvent"]]]:
    """Groups events - ChainTracker.all_events's own time-sorted, fully
    interleaved order (every emitter's intervals mixed together by
    when they started, GAP intervals included) - into one (marker_id,
    label, events) entry per distinct marker_id (None for the synthetic
    GAP interval), in first-appearance order, with GAP always moved
    last regardless of when its first interval actually started (it's
    bookkeeping, not an emitter, so it reads better after the real
    ones). Each group's own events keep their original relative
    (time-ascending) order - only the GROUPING changes, not the order
    within a group.

    This is the exact same "give each source its own section instead
    of one interleaved table" treatment fgcore/flightlog/exporters.py's
    _rows_by_marker/_turn_analysis_rows_by_source already give the
    session export's Emitters/Turn-Analysis sheets - applied here
    because all_events comes back pre-sorted by time across every
    marker at once, not grouped, so the Chain Log export had been
    showing every emitter's rows jumbled together by timestamp with
    nothing but a free-text label distinguishing them."""
    order: list[int | None] = []
    groups: dict[int | None, list[ChainEvent]] = {}
    latest_label: dict[int | None, str] = {}
    for event in events:
        if event.marker_id not in groups:
            order.append(event.marker_id)
            groups[event.marker_id] = []
        groups[event.marker_id].append(event)
        latest_label[event.marker_id] = event.label  # a renamed-mid-session emitter logs under its latest name, same convention _rows_by_marker uses
    if None in order:
        order.remove(None)
        order.append(None)
    return [(marker_id, latest_label[marker_id], groups[marker_id]) for marker_id in order]


def _write_chain_log_csv(events: list["ChainEvent"], out_path: str, now: float) -> None:
    """Writes every emitter's (and GAP's) custody intervals as one
    contiguous block per source instead of interleaved by timestamp -
    CSV has no sheets to split into (unlike the Excel version below),
    so grouping the ROW ORDER itself is what "nothing should be jumbled"
    means for this format, mirroring how the session export's own Turn
    Analysis CSV stays one file with a distinguishing column rather
    than splitting into companion files."""
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(("Emitter", "Started", "Ended", "Duration (sec)"))
        for _marker_id, _label, marker_events in _chain_log_rows_by_marker(events):
            for event in marker_events:
                label, started_text, ended_text, duration_sec = _chain_log_row(event, now)
                writer.writerow((label, started_text, ended_text, f"{duration_sec:.1f}"))


def _write_chain_log_excel(events: list["ChainEvent"], out_path: str, now: float) -> None:
    """One worksheet per emitter (GAP last) instead of a single "Chain
    Log" sheet with every emitter's intervals interleaved by timestamp -
    same per-source-sheet treatment exporters.py's own Turn Analysis
    Excel export already gives its data, applied here since this export
    had been the one place in the whole app where multiple emitters'
    logged data still landed in one shared, time-interleaved table with
    no separation at all."""
    wb = Workbook()
    groups = _chain_log_rows_by_marker(events)
    if not groups:
        # No custody intervals were ever recorded - openpyxl requires at
        # least one sheet to save a valid workbook at all, so the
        # default blank one stays (just retitled/header-only), same
        # "empty but valid" result the pre-per-sheet version of this
        # function always produced for an empty events list.
        ws = wb.active
        ws.title = "Chain Log"
        ws.append(("Emitter", "Started", "Ended", "Duration (sec)"))
    else:
        wb.remove(wb.active)  # the default blank sheet Workbook() always starts with - replaced by one real sheet per source below
        # Collision guard: every real emitter's ChainEvent.label is
        # already a unique per-kind identity ("A1"/"S1"/"M1"/"SH1"/..., see
        # fgcore.mapping.emitter_identity), so this is a defensive no-op
        # for them today - kept as cheap insurance (and it's still what
        # guards the synthetic "GAP" label) rather than removed, same
        # fallback export_excel's own per-emitter sheets already use: fall
        # back to a marker-id-qualified name only once a collision
        # actually happens, so the common case keeps the shorter title.
        used_sheet_names: set[str] = set()
        for marker_id, label, marker_events in groups:
            base_name = label if marker_id is not None else "GAP"
            sheet_name = exporters._safe_sheet_name(base_name)
            if sheet_name in used_sheet_names:
                sheet_name = exporters._safe_sheet_name(f"{base_name} (E{marker_id})")
            used_sheet_names.add(sheet_name)
            ws = wb.create_sheet(sheet_name)
            ws.append(("Emitter", "Started", "Ended", "Duration (sec)"))
            for event in marker_events:
                ws.append(_chain_log_row(event, now))
            for column_cells in ws.columns:
                max_len = max(len(str(cell.value)) for cell in column_cells)
                ws.column_dimensions[column_cells[0].column_letter].width = max(10, max_len + 2)
    wb.save(str(out_path))


def _pass_speed_on(waypoints: list, index: int) -> None:
    """Deletes waypoints[index] in place. Its speed passes to the next
    waypoint when that one has none (a blank speed keeps the previous
    waypoint's), so the legs after it are flown as fast as before."""
    removed = waypoints.pop(index)
    if index < len(waypoints) and waypoints[index].speed_kt is None and removed.speed_kt is not None:
        waypoints[index] = replace(waypoints[index], speed_kt=removed.speed_kt)


class MainWindow(QMainWindow):
    # Emitted at the end of _reload_attachments; open Attachments pages
    # re-read their lists from it.
    attachments_changed = Signal()
    # Emitted after every comm link evaluation and every clear of the
    # link results; Receiver Performance pages and Link Budget windows
    # refresh from self._link_tick on it.
    comm_links_updated = Signal()
    # Emitted when the Terrain Editor dock opens (True) or closes (False): the map and 3D View show
    # the edit outlines only while it is open.
    terrain_editing_changed = Signal(bool)

    @property
    def _scenario_info(self) -> ScenarioInfo | None:
        """The open scenario's settings (None while no scenario is open)."""
        return self._scenario_info_value

    @_scenario_info.setter
    def _scenario_info(self, info: ScenarioInfo | None) -> None:
        """Stores the open scenario's settings and, when they bring other
        units (opening, closing or a Units page Apply), applies those units
        everywhere. Every place that sets self._scenario_info goes through
        here, so none of them has to remember the units."""
        self._scenario_info_value = info
        units = Units.from_dict(info.units if info is not None else None)
        if (info is None or info.units is None) and getattr(self, "_settings_store", None) is not None:
            # No scenario, or no units saved yet: the app-wide coordinate format is the position default.
            units = replace(units, position=self._settings_store.get_coordinate_format())
        if units != current_units():
            apply_units(units)
            if getattr(self, "_map_panel", None) is not None:
                self._refresh_scenario_route_map()  # its waypoint labels carry altitudes
        if getattr(self, "_map_panel", None) is not None:
            # The scenario's 2D fonts (None: no scenario or never set = the defaults).
            self._map_panel.map_view.set_fonts(info.fonts if info is not None else None)
        view3d = getattr(self, "_view3d", None)
        if info is not None and info.view3d_layers is not None and view3d is not None:
            # The scenario's 3D Global Attributes: shown on the 3D toolbar
            # (Edit stays as it is) and sent to the viewer. The emit reaches
            # _on_view3d_layers_changed too, which finds them unchanged.
            layers = {**view3d.panel.layers(), **info.view3d_layers}
            if layers != view3d.panel.layers():
                view3d.panel.set_layers(layers)
                view3d.panel.layers_changed.emit(layers)

    def __init__(
        self, parent=None, flightgear_launcher: FlightGearLauncher | None = None,
        settings_store: AppSettingsStore | None = None, welcome_window=None,
        db_path: str | Path | None = None,
    ) -> None:
        super().__init__(parent)
        # Every SQLite store this window opens uses this one path. Tests
        # pass a temporary file so they never write into the real
        # flightgear_logs.sqlite3 (see DB_PATH's own comment); the app
        # itself passes nothing and gets DB_PATH.
        self._db_path = Path(db_path) if db_path is not None else DB_PATH
        self.setWindowTitle("FlightCore")
        self.resize(1000, 860)

        self._telemetry_receiver: UdpTelemetryReceiver | None = None
        self._autopilot: AutopilotController | None = None
        # The current "where is it actually headed" target - set by a
        # Route Manager destination or a custom point added to the route,
        # cleared via the Navigation panel's Clear Target button. See
        # _set_active_target/_on_sample. 4th element is the target's own
        # map marker id, or None for a target with no marker (a Route
        # Manager airport destination) - lets _on_marker_remove_requested
        # tell whether the marker being removed is the one currently being
        # flown to, and clear the stale target line/state instead of
        # leaving it pointing at a now-removed marker.
        self._active_target: tuple[float, float, str, int | None] | None = None
        self._target_arrived_notified = False
        # Waypoints added via the map's right-click "Add Waypoint Here"
        # while a target is already active queue up here (lat, lon, name,
        # marker_id) instead of immediately overwriting _active_target:
        # the aircraft (and FlightGear's own route manager, which every
        # added waypoint is also appended to regardless of this queue) is
        # still genuinely flying toward the current target first, so the
        # Navigation panel's bearing/distance/ETA must keep tracking that
        # target rather than jumping straight to the newly added one.
        # _on_sample advances through this queue automatically on arrival
        # at the current target, the same "reach one, advance to the
        # next" pattern as the airborne emitter route-following
        # (advance_along_route) - just driven by real telemetry instead of
        # dead reckoning.
        self._waypoint_queue: list[tuple[float, float, str, int | None]] = []

        # SUT pattern-following state (see _on_pattern_fly_with_sut_
        # requested/_update_sut_pattern_guidance). Deliberately separate
        # from _active_target/_waypoint_queue above, not a variant of it:
        # those chase discrete points one at a time via an arrival
        # threshold, which is the wrong tool for tracking a continuous
        # curve (see _update_sut_pattern_guidance's own docstring for why
        # a curve needs pursuit guidance instead). Mutually exclusive with
        # _active_target - starting one clears the other (see
        # _set_active_target and _on_clear_sut_pattern) so the two
        # mechanisms never fight over the heading bug at once. None when
        # no pattern is being flown by the main aircraft.
        self._sut_pattern: dict | None = None

        # Installed before anything else constructs, so even early startup
        # errors (e.g. a failed DB open below) land in the Console section.
        self._console_panel = ConsolePanel()
        self._console_panel.install_as_global_sink()

        self._logger = FlightLogger(str(self._db_path))
        self._logger.session_started.connect(self._on_session_started)
        self._logger.session_ended.connect(self._on_session_ended)
        self._logger.error.connect(self._on_error)
        self._logger.start()

        # Host and ports for Connect (Tools > Connection Settings). Not
        # persisted: every launch starts from DEFAULT_SETTINGS, as the old
        # connection bar did.
        self._connection_settings = ConnectionSettings(
            DEFAULT_SETTINGS.fg_host, DEFAULT_SETTINGS.telemetry_udp_port, DEFAULT_SETTINGS.telnet_port,
        )

        self._telemetry_panel = TelemetryPanel()
        self._autopilot_panel = AutopilotPanel()
        self._navigation_panel = NavigationPanel()
        self._logging_panel = LoggingPanel()
        self._replay_panel = ReplayPanel()
        self._map_panel = MapPanel()
        self._route_manager_panel = RouteManagerPanel()
        self._emitters_panel = EmittersPanel()
        self._patterns_panel = PatternsPanel()
        # The PDW Stream dock (fgcore.pdw): its run, the radar sources the
        # 1 Hz line-of-sight tick rebuilds for it, RF Studio's modules and
        # the radars whose pulse maths failed (logged once each).
        self._pdw_stream_panel = PdwStreamPanel()
        self._pdw_session: PdwSession | None = None
        self._pdw_sources: list[RadarSource] = []
        self._rf_studio = None
        self._pdw_failed_radar_ids: set = set()
        self._environment_panel = EnvironmentPanel()
        self._flightgear_launcher_panel = FlightGearLauncherPanel()
        self._sut_signature_form = SutSignatureForm()
        self._flightgear_launcher = flightgear_launcher if flightgear_launcher is not None else FlightGearLauncher(self)
        self._flightgear_view_container = FlightGearViewContainer()
        # FlightGear's render-window HWND, held here when render_window_
        # found fires while this window is still hidden (the whole setup
        # phase: WelcomeWindow builds this window hidden at startup).
        # Embedding it then would reparent FlightGear's window into a
        # hidden window, and it would vanish from the screen for the whole
        # setup phase. showEvent embeds it once this window is actually
        # shown. Cleared if FlightGear stops first. See
        # _on_flightgear_render_window_found.
        self._pending_render_window_hwnd: int | None = None
        self._property_tree_panel = PropertyTreePanel()
        # Cached from the marker store each time markers change
        # (_refresh_markers) rather than re-querying the DB every telemetry
        # sample (10 Hz) just to filter out the emitter-kind markers.
        self._emitter_markers: list[MapMarker] = []
        # Single shared source of truth for every emitter's (any kind's)
        # persistent per-kind label + stable color (see fgcore/mapping/
        # emitter_identity.py's own module docstring for why one shared
        # instance, assigned in _on_emitter_added/_register_airborne_
        # emitter, rather than map_view.py/emitters_panel.py each
        # computing their own independently). A fresh instance every app
        # launch, matching every other piece of per-session emitter state
        # (this app clears its whole map at every startup already).
        self._emitter_identity_registry = EmitterIdentityRegistry()
        self._map_panel.map_view.set_identity_registry(self._emitter_identity_registry)
        self._emitters_panel.set_identity_registry(self._emitter_identity_registry)
        self._patterns_panel.set_identity_registry(self._emitter_identity_registry)
        self._settings_store = settings_store if settings_store is not None else AppSettingsStore(self._db_path)
        # The object selected in the Object Browser or on the map: a marker
        # id (>= 1) or one of the Object Browser's negative ids for the
        # scenario, SUT and SUT route rows. Drives the Edit menu.
        self._selected_object_id: int | None = None
        # One non-modal Properties window per object (spec section 4), keyed ("marker", id), "scenario" or "sut".
        self._properties_windows = PropertiesWindowManager(self)
        self._rwr_scope_panel = RwrScopePanel(on_range_changed=self._on_rwr_scope_range_changed)
        self._rwr_scope_panel.set_range_km(self._settings_store.get_rwr_scope_range_km())
        # See object_browser_panel.py's own module docstring for why this
        # panel is always live.
        self._object_browser_panel = ObjectBrowserPanel()
        self._object_browser_panel.set_identity_registry(self._emitter_identity_registry)
        browser = self._object_browser_panel
        browser.object_selected.connect(self._on_object_selected)
        browser.selection_cleared.connect(self._on_object_selection_cleared)
        browser.properties_requested.connect(self._on_object_properties_requested)
        browser.rename_requested.connect(self._on_object_rename_requested)
        browser.delete_requested.connect(self._on_object_delete_requested)
        browser.zoom_to_requested.connect(self._on_object_zoom_to_requested)
        # Radar/Sensor rows of the Object Browser: row menu actions, and the
        # platform/SUT Insert Radar / Insert Sensor / Paste Attachment.
        browser.attachment_properties_requested.connect(self._open_attachment_properties)
        browser.attachment_rename_requested.connect(self._rename_attachment)
        browser.attachment_delete_requested.connect(self._remove_attachment)
        browser.attachment_toggle_requested.connect(self._toggle_attachment)
        browser.attachment_copy_requested.connect(self._copy_attachment)
        browser.attachment_save_requested.connect(self._save_attachment_to_library)
        browser.attachment_insert_requested.connect(self._add_menu_attachment)
        browser.attachment_paste_requested.connect(self._paste_attachment)
        browser.follow_requested.connect(self._on_airborne_emitter_view_requested)
        self._map_panel.marker_selected.connect(self._on_map_marker_selected)
        # The WelcomeWindow that built this MainWindow (or None for a bare
        # MainWindow() with no welcome window in front of it, e.g. a
        # throwaway test script) - kept so Close Scenario can re-show the
        # SAME instance rather than constructing a fresh one. Deliberately
        # untyped (no "WelcomeWindow | None" annotation) to avoid a
        # circular import: welcome_window.py imports MainWindow from this
        # module.
        self._welcome_window = welcome_window
        # The open scenario (docs/superpowers/specs/2026-12-06-stk-style-
        # workspace-design.md, sections 1-2). None while the Welcome window
        # is showing. _scenario_path is None for an unsaved scenario (Quick
        # Fly). _scenario_start_pending is set when a scenario opened
        # before FlightGear was connected, so _on_autopilot_connected
        # applies the start position and time once it is.
        self._scenario_info: ScenarioInfo | None = None
        self._scenario_path: str | None = None
        self._scenario_start_pending = False
        # True while the scenario sits at its start (after
        # _apply_scenario_start, before the first play): the green Start
        # Scenario button shows, route waypoints can be dragged, and the
        # first play starts the scenario route (_begin_scenario_route).
        self._scenario_start_armed = False
        # Pick on Map was pressed on the Scenario Route page: the next
        # finished map route goes to that page instead of being flown.
        self._scenario_route_pick_pending = False
        # Planned routes (docs/superpowers/specs/2026-12-23-routes-and-
        # positions-design.md, section 5): the _sim_elapsed_clock reading
        # at which the planned emitters' flight started (t = 0 of every
        # Timeline). None = not started: they sit at their first waypoint.
        # Set by the first play at the scenario start, or on the first tick
        # when no scenario start is armed (Quick Fly).
        self._plan_start_sim: float | None = None
        # A Route page map pick in progress: (marker id, True for the
        # pattern centre / False for the waypoint list), None = none.
        self._planned_route_pick: tuple[int, bool] | None = None
        # The Facility/Ship/Marine whose Position page's Pick on Map waits for a map click, or None.
        self._position_pick_marker_id: int | None = None
        # The aircraft FlightCore last launched FlightGear with (None when
        # FlightGear was already running or hasn't been launched by us), so
        # a scenario asking for a different SUT aircraft can say a
        # FlightGear restart is needed.
        self._launched_aircraft_id: str | None = None
        self._menus: dict[str, QMenu] = {}
        self._build_file_menu()
        # marker_id -> {"slot": int, "lat": float, "lon": float,
        # "altitude_ft": float, "heading_deg": float, "speed_kt": float} -
        # live state for airborne emitters (not persisted in MapMarker,
        # which only stores lat/lon - see EmittersPanel's edit-dialog
        # comment on this known limitation). Slots wrap around past
        # AIRBORNE_EMITTER_SLOT_COUNT - _REPLAY_RESERVED_SLOT_COUNT (24 -
        # 8 slots reserved for session replay's own ghosts, see
        # _REPLAY_GHOST_SLOT/_REPLAY_EMITTER_GHOST_SLOTS) - more than 24
        # concurrently live airborne emitters will share slots, a known
        # cap.
        self._airborne_emitter_state: dict[int, dict] = {}
        self._next_airborne_slot = 0
        # slot -> marker_id, so a command_timed event (which only carries a
        # slot number, via its "airborne_emitter_set:{slot}" label) can be
        # routed back to the right emitter's own state dict for live
        # per-emitter latency display. Slots can be shared past the
        # 24-emitter cap (see the comment above) - whichever emitter
        # currently owns a slot is whichever is most likely still relevant,
        # matching that same known limitation rather than a new one.
        self._airborne_slot_to_marker_id: dict[int, int] = {}
        # Placed-object slots (Static/Marine/Ship in FlightGear - see
        # _assign_placed_slot): marker_id -> (pool key, slot index). Each
        # kind has its own pool of PLACED_OBJECT_SLOTS_PER_KIND slots.
        self._placed_slot_by_marker_id: dict[int, tuple[str, int]] = {}
        # Whether the installed emitter script answered the placed-slot
        # count query on this connection: None = no answer yet (or the
        # query failed), True = it reports slots, False = it predates
        # placed objects. Reset to None by _on_autopilot_connected.
        self._placed_script_reports_slots: bool | None = None
        # Set once the "slot query got no answer" warning has been shown
        # on this connection, so each per-kind path reply doesn't repeat it.
        self._placed_slots_unknown_warned = False
        # The fast/experimental UDP emitter-position feed (see
        # fgcore/network/udp_emitter_feed.py's own module docstring),
        # created on connect only when "Enable fast emitter position feed"
        # is on, torn down on disconnect - None means emitter positions
        # travel over telnet instead (the default, always-available path).
        self._emitter_feed_sender: UdpEmitterFeedSender | None = None
        # SUT's own UDP telemetry latency (received_at is already stamped
        # by UdpTelemetryWorker - see models/telemetry.py) - tracked
        # separately from emitter latency so each can be shown live on its
        # own. packet_interval_ms is meaningful computed right when a
        # fresh sample arrives (_on_sample); data age is NOT (it would
        # always read ~0 there, since you just received a sample) - that
        # one is refreshed independently on a timer (_poll_autopilot_state,
        # already running at 1Hz whether or not UDP telemetry itself is
        # still flowing) so it actually shows growing staleness if the
        # feed stalls.
        self._last_sut_sample_received_at: float | None = None
        # The last telemetry sample, for the 3D View's SUT pose (heading,
        # pitch and roll). None before the first sample and after
        # _disconnect, so the 3D View shows no stale access lines.
        self._last_sut_sample: TelemetrySample | None = None
        self._sut_packet_interval_ms: float | None = None
        # Last telnet round-trip time for any autopilot command NOT
        # targeting an airborne emitter (heading bug, speed/altitude hold,
        # KAP140, the 1Hz state poll, etc.) - one shared "how responsive is
        # FlightGear's telnet server right now" number for the SUT side,
        # since unlike emitters there's no single "the" SUT command to pick.
        self._last_ap_command_rtt_ms: float | None = None
        # True right after a launch with "Auto Start Engine(s)" checked, so
        # _on_autopilot_connected knows to schedule the one-shot check below.
        # Cleared the moment that check is scheduled, not when it resolves -
        # this only ever needs to fire once per launch, not once per
        # reconnect within the same FlightGear session.
        self._pending_engine_start_check = False
        # Which airborne emitter (if any) FlightGear's chase view is
        # currently following, so removing that specific emitter can reset
        # the view instead of leaving it pointed at a now-empty slot (see
        # _on_marker_remove_requested's own docstring). None means the
        # default/cockpit view.
        self._chased_emitter_marker_id: int | None = None
        # marker_id -> the (lat, lon, altitude_ft, heading_deg, speed_kt)
        # tuple last actually written to emitter_samples - lets
        # _log_emitter_snapshot skip re-logging an emitter that hasn't
        # moved since its last snapshot, since a long session with several
        # static/idle emitters would otherwise log a full row per emitter
        # on every tick regardless of whether anything changed, unlike
        # ordinary telemetry which is naturally rate-limited by real UDP
        # packet arrival. Cleared on _on_session_started so a brand new
        # session always gets at least one fresh snapshot per
        # currently-placed emitter, even one that was already sitting
        # motionless before Start Logging was clicked.
        self._last_logged_emitter_state: dict[int, tuple] = {}
        # marker_id -> time.time() the above was last actually written -
        # forces a re-log at least every _EMITTER_SNAPSHOT_KEEPALIVE_SEC
        # even when nothing changed. Without this, the throttle above
        # would only log the single tick an emitter went idle and the
        # single tick it next moved again, so replaying the idle span in
        # between would linearly interpolate a slow spurious drift between
        # those two points instead of holding position exactly - a
        # periodic keepalive bounds that drift window instead of letting
        # it span an entire, potentially very long, idle period.
        self._last_logged_emitter_time: dict[int, float] = {}
        # marker_id -> time.monotonic() this emitter's position was last
        # actually written to MarkerStore (map_markers, the restart-
        # persistence table - not the live telemetry/emitter_samples log
        # above, an entirely different concern). Throttled to
        # _MARKER_POSITION_PERSIST_INTERVAL_SEC rather than every tick:
        # this position is only ever read back on the next app launch, so
        # sub-second freshness buys nothing, while writing it every tick
        # for every active emitter means every tick pays N synchronous
        # SQLite commits (one per emitter) instead of at most one.
        self._last_marker_persist_time: dict[int, float] = {}
        # time.monotonic() the Cross-Reference table was last actually
        # recomputed - see _CROSS_REFERENCE_REFRESH_INTERVAL_SEC's own
        # comment. 0.0 so the very first tick always refreshes it.
        self._last_cross_reference_refresh_time = 0.0
        # Loaded once, lazily, the first time a LOS check actually needs
        # it (not eagerly in __init__) - False (not None) once a load has
        # been attempted, so a missing/corrupt grid file is retried at
        # most once per session rather than every single tick forever.
        self._elevation_grid: TerrainLibrary | None = None
        self._elevation_grid_load_attempted = False
        # One AzElMask per fixed ground/marine/ship emitter, keyed by
        # marker_id. The horizon tables behind them are built in the
        # background by self._mask_builder (see _get_az_el_mask), so this
        # dict holds only the finished ones; until a marker's table lands
        # here, line of sight uses the exact straight-line check for it.
        self._az_el_masks: dict[int, AzElMask] = {}
        self._body_mask_bits_cache: dict[int, tuple] = {}  # id(BodyMask) -> (mask, encoded bits), see _body_mask_bits
        self._mask_builder = MaskBuilder(MaskCache(self._db_path.parent / "mask_cache"), parent=self)
        self._mask_builder.mask_ready.connect(self._on_mask_ready)
        # Terrain imports and elevation edits (E2). _get_elevation_grid asks it to layer them over the
        # DTED library; a change drops every mask and holds new mask requests for 1 s (_mask_hold_until)
        # so a drag of several edits doesn't start a rebuild per step.
        self._terrain = TerrainEditController(self._db_path.parent / "terrain_user", self)
        self._mask_hold_until = 0.0
        self._terrain_panel = None  # the Terrain Editor panel, built with the docks; guarded until then
        self._terrain_editing = False  # the Terrain Editor dock is open (the 2D map and 3D View draw its tools)
        self._mask_batch: set[int] = set()  # markers asked for a mask since the last terrain change
        self._mask_pending: set[int] = set()  # ... of which are not finished yet (the panel's progress)
        self._terrain.terrain_changed.connect(self._on_terrain_changed)
        self._terrain.scenario_modified.connect(lambda: self._set_scenario_modified(True))
        self._terrain.status_changed.connect(lambda text: self.statusBar().showMessage(text))
        if self._terrain.problem:
            QTimer.singleShot(0, lambda: QMessageBox.warning(self, "Terrain", self._terrain.problem))
        self._sut_detection_by_marker_id: dict[int, float | None] = {}
        self._sut_rwr_by_marker_id: dict[int, bool] = {}
        self._emitter_rwr_by_marker_id: dict[int, bool] = {}
        self._signal_dbm_by_marker_id: dict[int, float | None] = {}
        self._eoir_by_marker_id: dict[int, float | None] = {}
        # Attached Radars/Sensors (docs/superpowers/specs/2026-12-10-attached-
        # objects-c1-design.md): the cached rows from the attachments table,
        # keyed by owner marker id (None = the SUT). Re-read only when an
        # attachment or platform is added, changed or removed
        # (_reload_attachments), never on the 250 ms tick.
        self._attachments_by_owner: dict[int | None, list[Attachment]] = {}
        # Copy Attachment's in-app clipboard: an attachment dict (no id, no
        # owner) or None; Paste Attachment builds a fresh copy from it.
        self._attachment_clipboard: dict | None = None
        # the antenna a copied linked radar resolved to, as antenna_to_dict; None otherwise
        self._attachment_clipboard_antenna: dict | None = None
        # the body mask a copied linked attachment used then (its Antenna's
        # mask, else its own: effective_body_mask), deep-copied; a paste that
        # embeds the antenna keeps it. None when nothing was copied.
        self._attachment_clipboard_mask: BodyMask | None = None
        # Per-tick results (rebuilt by every _update_los_readings pass):
        # each platform attachment's own readout (attachment id ->
        # AttachmentReadout), "does an SUT attachment detect this
        # platform" (marker id -> bool) and "does a geometry-only sensor on
        # this platform see the SUT" (marker id -> bool, counted by
        # Coverage).
        self._attachment_readouts: dict[int, AttachmentReadout] = {}
        # The latest comm link evaluation (fgcore.comms.links.LinkTick), None
        # before the first tick with SUT telemetry and after a disconnect or
        # Close/New; and the receiver ids already logged as "invalid values".
        self._link_tick: LinkTick | None = None
        # Open Link Budget windows by receiver attachment id (spec 3.5).
        self._link_budget_windows: dict[int, LinkBudgetWindow] = {}
        self._logged_invalid_link_ids: set[int] = set()
        # Comm attachment problems (dangling references) already logged, as
        # (attachment id, what) pairs, and whether the whole comm link
        # evaluation raised and was logged; _clear_comm_links resets both.
        self._logged_comm_problems: set[tuple[int, str]] = set()
        self._comm_links_failed = False
        # Per (radar, target) memory of the last 1 Hz tick for per-sweep
        # evaluation of scanning antennas (fgcore.antennas.scan).
        self._sweep_tracker = SweepTracker()
        self._logged_dangling_link_ids: set[int] = set()
        self._sut_detects_by_marker_id: dict[int, bool] = {}
        self._sensor_seen_by_marker_id: dict[int, bool] = {}
        # Ids of attachments whose evaluation raised in the LOS tick
        # (_evaluate_attachment), so each one is logged only once rather
        # than on every 1 Hz tick.
        self._logged_invalid_attachment_ids: set[int | None] = set()
        # RWR scope blips, one per platform radar the SUT hears, keyed by
        # attachment id.
        self._rwr_blips_by_attachment_id: dict[int, RadarBlip] = {}
        # Coverage Figures of Merit (see docs/superpowers/specs/
        # 2026-10-07-coverage-figures-of-merit-design.md) - a live,
        # manually start/stop/reset-controlled stat, not persisted.
        self._coverage_tracker = CoverageTracker()
        # The time.monotonic() of the last tick actually fed to
        # self._coverage_tracker, or None right after construction/
        # Start/Reset/disconnect - None means "the next tick should
        # contribute 0.0 elapsed seconds" rather than measuring a gap
        # back to a stale/meaningless timestamp (see
        # _on_coverage_start_requested's own comment for why this
        # matters specifically across a pause).
        self._coverage_last_tick_mono: float | None = None
        # Chains (multi-hop access, see docs/superpowers/specs/
        # 2026-10-08-chains-multi-hop-access-design.md) - shares
        # CoverageTracker's own Start/Stop/Reset session above rather
        # than having its own, and (unlike CoverageTracker) has no
        # is_running concept of its own - see _update_los_readings's
        # own comment on why MainWindow must gate its record_tick calls
        # explicitly here.
        self._chain_tracker = ChainTracker()
        self._last_los_check_time = 0.0
        # time.monotonic() the map's marker layer was last actually
        # reloaded from MarkerStore - see _refresh_markers()'s call site
        # in _on_airborne_emitter_tick for why this is throttled to
        # _MARKER_POSITION_PERSIST_INTERVAL_SEC rather than every tick.
        # 0.0 so the very first tick always refreshes it.
        self._last_marker_map_refresh_time = 0.0
        # Last-known main-aircraft lat/lon, or None before any telemetry has
        # arrived - lets PatternsPanel's "Use Aircraft Position" button read
        # a live value without subscribing to the telemetry stream itself.
        self._last_aircraft_position: tuple[float, float] | None = None
        # Last-known main-aircraft groundspeed, or None before any
        # telemetry has arrived - lets _on_pattern_fly_with_sut_requested
        # decide whether the aircraft actually needs a throttle push to
        # get moving, or is already flying at real speed and shouldn't
        # have its throttle yanked toward a possibly very different (even
        # stall-inducing) configured pattern speed.
        self._last_aircraft_groundspeed_kt: float | None = None
        # See _set_active_target's own docstring: needed there to gate its
        # one-time initial heading-bug engage the same way _on_sample's own
        # recurring engage is gated - setting a waypoint while genuinely on
        # the ground/too low must not immediately bank the aircraft
        # either, the same hazard the recurring push guards against.
        self._last_aircraft_on_ground: bool | None = None
        self._last_aircraft_agl_ft: float | None = None
        # MSL altitude/true airspeed (as opposed to the AGL/groundspeed
        # already tracked above) - only needed to pre-fill the waypoint
        # altitude/speed dialog with the aircraft's own current values, so
        # accepting it unchanged preserves today's heading-only behavior.
        self._last_aircraft_altitude_ft: float | None = None
        self._last_aircraft_airspeed_kt: float | None = None
        self._last_aircraft_heading_deg: float | None = None
        # Last telemetry pitch (nose up +) and roll (right wing down +), for the body-mask gates (E3).
        self._last_aircraft_pitch_deg = 0.0
        self._last_aircraft_roll_deg = 0.0
        # Throttles the "Fly To" heading-bug push in _on_sample to ~1/sec
        # instead of every telemetry sample (10Hz by default) - a GA
        # aircraft's bearing to a distant target doesn't change fast enough
        # to need pushing more often than that, and matches the airborne
        # emitter tick's own 1Hz cadence (_AIRBORNE_EMITTER_TICK_INTERVAL_MS).
        self._last_heading_bug_push_time = 0.0
        # See _on_sample's plain Fly-To block for why this exists: tracks
        # whether the heading axis has already been actively disengaged
        # for the current grounded stretch (so it's done once, not every
        # tick), re-armed the moment telemetry reports the aircraft
        # airborne again.
        self._flyto_heading_disengaged_for_ground = False

        # Session replay: also replays every emitter present at the
        # recorded time, not just the main aircraft. _replay_samples is
        # the main aircraft's own recorded trajectory (RecordedSample
        # list, "t" relative to the session's own first position-bearing
        # sample, so position 0 always means "the start of the flight"
        # regardless of when it was actually logged); _replay_emitter_
        # trajectories is {marker_id: {"kind", "name", "samples"}} for
        # every emitter that had at least one snapshot logged during that
        # same session (see MainWindow._log_emitter_snapshot for how those
        # get recorded in the first place). _replay_position_sec is the
        # current scrub/playhead position, seconds since the start. See
        # _on_replay_tick/_apply_replay_position for how these turn into
        # map positions and (optionally) pushed FlightGear ghosts.
        self._replay_samples: list[RecordedSample] = []
        self._replay_emitter_trajectories: dict[int, dict] = {}
        self._replay_duration_sec = 0.0
        self._replay_position_sec = 0.0
        self._replay_speed = 1.0
        self._replay_playing = False
        # +1 plays forward, -1 plays in reverse (Play in reverse on the animation toolbar).
        self._replay_direction = 1
        self._replay_drive_flightgear = True
        # Scenario time (spec section 5). _scenario_clock is the UTC shown
        # on the animation toolbar and used to stamp Timeline bars; it
        # follows FlightGear's /sim/time/gmt (_on_fg_time_property).
        # _sim_elapsed_clock times airborne-emitter paths, so they stop
        # when paused and speed up with /sim/speed-up. _live_playing and
        # _sim_speed mirror what FlightGear was last told or reported.
        self._scenario_clock = ScenarioClock(datetime.now(timezone.utc).replace(microsecond=0))
        self._sim_elapsed_clock = SimElapsedClock()
        self._sim_elapsed_clock.set_paused(True)
        self._sim_speed = 1
        self._live_playing = False
        # False after "Keep flying (no stop time)" until the scenario is
        # reset, reopened or replaced (ruling 25).
        self._stop_time_enabled = True
        # time.monotonic() of the last local Play/Pause/speed/reset, so a
        # poll reply older than it isn't taken as FlightGear's real state
        # (ruling 23).
        self._last_local_time_control = 0.0
        # time.monotonic() until which _send_fg_clock's guard against
        # FlightGear's startup clock reset is active (_FG_CLOCK_GUARD_SEC).
        self._fg_clock_guard_until = 0.0
        # FlightGear's clock minus the scenario clock. A scenario start and
        # Quick Fly show FlightGear at local noon whatever the scenario's
        # start time (_send_fg_clock(at_noon=True)), so FlightGear's clock
        # runs this far ahead of (or behind) the scenario clock. The GMT
        # poll subtracts it before comparing with the scenario clock.
        self._fg_clock_offset = timedelta(0)
        self._clock_display_timer = QTimer(self)
        self._clock_display_timer.setInterval(250)
        self._clock_display_timer.timeout.connect(self._on_clock_display_tick)
        self._clock_display_timer.start()
        # Unified ghost bookkeeping - one map/set covers both the main
        # aircraft's own replay ghost (key _REPLAY_SUT_GHOST_KEY) and every
        # replayed emitter's (key = its real marker_id), so
        # _push_replay_ghost/_deactivate_replay_ghosts/reconnect-resync
        # only need to exist once, not once per ghost kind.
        # _replay_ghost_slots always has the SUT's own entry; emitter
        # entries are added by _on_replay_session_load_requested, capped
        # at len(_REPLAY_EMITTER_GHOST_SLOTS) - see its own comment for why
        # a replay with more distinct emitters than that still shows all
        # of them on the map, just not all as FlightGear ghosts.
        self._replay_ghost_slots: dict = {_REPLAY_SUT_GHOST_KEY: _REPLAY_GHOST_SLOT}
        self._replay_active_ghosts: set = set()
        self._replay_last_tick_time = 0.0
        self._replay_timer = QTimer(self)
        self._replay_timer.setInterval(_REPLAY_TICK_INTERVAL_MS)
        self._replay_timer.timeout.connect(self._on_replay_tick)

        # Set once Fly To (or a future "ILS approach" trigger) engages a
        # coupled approach - _on_sample watches telemetry for altitude AGL
        # dropping below ILS_APPROACH_DECISION_HEIGHT_AGL_FT and disengages
        # automatically. See AutopilotController.fly_ils_approach's
        # docstring for why this exists (no aircraft-generic flare logic).
        self._ils_approach_active = False

        self._marker_store = MarkerStore(self._db_path)
        self._background_store = MapBackgroundStore(self._db_path)
        # Per-kind Platform Profiles (3D model + default radar/EOIR preset) -
        # see fgcore/platform_models/platform_profiles.py.
        self._platform_profile_store = PlatformProfileStore(self._db_path)
        # Bulk-preloaded reference data (fgcore/data/major_airports.csv),
        # always shown on the map alongside whatever the user has placed -
        # loaded once here rather than re-reading the CSV on every
        # _refresh_markers()/_lookup_airport_coords() call. Pushed to the
        # map once via set_reference_markers(), NOT folded into
        # _refresh_markers()'s own marker list - see that method's comment
        # for why (hit-testing + hot-path considerations).
        self._major_airports = load_major_airports()
        self._map_panel.set_reference_markers(self._major_airports)

        # Polls FlightGear's actual autopilot state over telnet while
        # connected, so the panel reflects reality instead of only the last
        # command we sent - see autopilot_panel.LIVE_POLL_PATHS. Started only
        # once AutopilotController.connected fires (not right after
        # .start()), so a failed telnet connect doesn't leave this quietly
        # queuing get_property() calls that nothing will ever consume.
        self._ap_poll_timer = QTimer(self)
        self._ap_poll_timer.setInterval(_AUTOPILOT_POLL_INTERVAL_MS)
        self._ap_poll_timer.timeout.connect(self._poll_autopilot_state)

        # Dead-reckons any airborne emitter with speed > 0 forward every
        # tick (fgcore/mapping/emitters.py::advance_airborne_position),
        # regardless of connection state - the local marker position still
        # advances (so the map glyph moves) while the simulation clock
        # runs (_sim_elapsed_clock: stopped while paused or disconnected,
        # faster at 2-8x); the live telnet push to FlightGear only
        # happens while connected.
        self._airborne_emitter_timer = QTimer(self)
        self._airborne_emitter_timer.setInterval(_AIRBORNE_EMITTER_TICK_INTERVAL_MS)
        self._airborne_emitter_timer.timeout.connect(self._on_airborne_emitter_tick)
        self._airborne_emitter_timer.start()
        # The measured simulated time (_sim_elapsed_clock.now() at the previous tick), not the
        # nominal interval above - a real stress test (16+ airborne
        # emitters, several dozen total) measured this timer actually
        # firing a confirmed 32% slower than its own configured interval
        # under load (GUI-thread/Qt overhead: table refresh, map
        # invalidation), which _on_airborne_emitter_tick's manually-
        # driven (non-route) branch was silently ignoring by assuming
        # exactly the nominal interval had passed every time. None until
        # the first real tick, so that one still falls back to the
        # nominal interval (nothing to measure a delta against yet).
        self._last_airborne_tick_sim_sec: float | None = None

        # Wrapped in lambdas rather than connected directly to the bound
        # methods: self._logger lives on its own QThread that runs a manual
        # queue.get() loop instead of a Qt event loop, so a direct
        # signal->bound-method connection resolves to a QueuedConnection
        # that never gets dispatched (nothing ever pumps that thread's Qt
        # event queue). Lambdas have no owning QObject for Qt to detect
        # thread affinity from, so the connection is direct/immediate
        # instead - same reasoning as the autopilot_panel wiring below.
        self._logging_panel.start_logging.connect(lambda name: self._logger.start_session(name))
        self._logging_panel.stop_logging.connect(lambda: self._logger.end_session())
        self._logging_panel.refresh_sessions_requested.connect(self._refresh_sessions)
        self._logging_panel.export_requested.connect(self._on_export_requested)
        self._logging_panel.manage_sessions_requested.connect(self._on_manage_sessions_requested)

        self._replay_panel.refresh_sessions_requested.connect(self._refresh_sessions)
        self._replay_panel.session_load_requested.connect(self._on_replay_session_load_requested)
        self._replay_panel.drive_flightgear_toggled.connect(self._on_replay_drive_flightgear_toggled)

        self._autopilot_panel.heading_apply.connect(self._on_heading_apply)
        self._autopilot_panel.altitude_apply.connect(self._on_altitude_apply)
        self._autopilot_panel.speed_apply.connect(
            lambda mode, target_path, v: self._autopilot
            and self._autopilot.set_axis_mode(SPEED_LOCK_PATH, mode, target_path, v)
        )
        self._autopilot_panel.custom_get_requested.connect(
            lambda path: self._autopilot and self._autopilot.get_property(path)
        )
        self._autopilot_panel.custom_set_requested.connect(
            lambda path, value: self._autopilot and self._autopilot.set_property(path, value)
        )

        self._map_panel.point_added_requested.connect(self._on_map_point_added)
        self._map_panel.emitter_added_requested.connect(self._on_map_emitter_added)
        self._map_panel.map_view.insert_click_requested.connect(self._on_insert_map_click)
        # Insert Object's aircraft altitude, held between Click on 2D Map and the click.
        self._pending_insert_altitude_ft = DEFAULT_AIRBORNE_ALTITUDE_FT
        self._map_panel.marker_remove_requested.connect(self._on_marker_remove_requested)
        # Map-based quick access for stopping a pattern, reusing the exact
        # same handlers the Patterns panel's own Stop SUT Pattern /
        # per-emitter stop already use.
        self._map_panel.sut_pattern_stop_requested.connect(self._on_clear_sut_pattern)
        self._map_panel.emitter_pattern_stop_requested.connect(self._on_airborne_route_stop)
        self._map_panel.background_changed.connect(self._on_background_changed)
        self._map_panel.pattern_context_requested.connect(self._on_pattern_context_requested)
        self._map_panel.standoff_orbit_target_requested.connect(self._on_standoff_orbit_target_requested)
        self._map_panel.straight_line_run_requested.connect(self._on_straight_line_run_requested)
        self._map_panel.multi_point_route_requested.connect(self._on_multi_point_route_requested)
        self._map_panel.map_view.scenario_route_point_moved.connect(self._on_scenario_route_point_moved)
        self._map_panel.map_view.planned_route_point_moved.connect(self._on_planned_route_point_moved)
        # A finished or cancelled route builder ends a Pick on Map. Finish
        # emits multi_point_route_requested first, so the pick is handled
        # before this clears it.
        self._map_panel.map_view.armed_kind_consumed.connect(self._end_scenario_route_pick)
        self._map_panel.move_sut_requested.connect(self._on_move_sut_requested)

        self._navigation_panel.clear_target_clicked.connect(self._on_clear_target)

        self._route_manager_panel.departure_set_requested.connect(self._on_route_departure_set)
        self._route_manager_panel.destination_set_requested.connect(self._on_route_destination_set)
        self._route_manager_panel.cruise_set_requested.connect(self._on_route_cruise_set)
        self._route_manager_panel.waypoint_command_requested.connect(
            lambda cmd: self._autopilot and self._autopilot.route_manager_input(cmd)
        )
        self._route_manager_panel.activate_requested.connect(
            lambda active: self._autopilot and self._autopilot.set_route_active(active)
        )
        self._route_manager_panel.refresh_requested.connect(self._on_route_refresh)
        self._route_manager_panel.ils_approach_requested.connect(self._on_ils_approach_requested)

        self._emitters_panel.fg_home_path_changed.connect(self._on_fg_home_path_changed)
        self._emitters_panel.emitter_model_path_changed.connect(self._on_emitter_model_path_changed)
        self._emitters_panel.emitter_chase_view_enabled_changed.connect(self._on_emitter_chase_view_enabled_changed)
        self._emitters_panel.emitter_feed_enabled_changed.connect(self._on_emitter_feed_enabled_changed)
        self._emitters_panel.install_script_requested.connect(self._on_install_emitter_script_requested)
        self._emitters_panel.platform_library_requested.connect(self._on_platform_library_requested)
        self._emitters_panel.airborne_emitter_edited.connect(self._on_airborne_emitter_edited)
        self._emitters_panel.airborne_route_set.connect(self._on_airborne_route_set)
        self._emitters_panel.airborne_route_start.connect(self._on_airborne_route_start)
        self._emitters_panel.airborne_route_stop.connect(self._on_airborne_route_stop)
        self._emitters_panel.coverage_start_requested.connect(self._on_coverage_start_requested)
        self._emitters_panel.coverage_stop_requested.connect(self._on_coverage_stop_requested)
        self._emitters_panel.coverage_reset_requested.connect(self._on_coverage_reset_requested)
        self._emitters_panel.chain_log_export_requested.connect(self._on_chain_log_export_requested)
        self._emitters_panel.pdw_export_requested.connect(self._on_pdw_export_requested)
        self._emitters_panel.attachment_properties_requested.connect(self._open_attachment_properties)
        self._emitters_panel.link_budget_requested.connect(self._open_link_budget)
        self._emitters_panel.airborne_emitter_view_requested.connect(self._on_airborne_emitter_view_requested)
        self._emitters_panel.airborne_emitter_view_stop_requested.connect(self._on_airborne_emitter_view_stop_requested)
        self._emitters_panel.set_fg_home_path(self._settings_store.get_fg_home_path())
        self._emitters_panel.set_emitter_model_path(self._settings_store.get_emitter_model_path())
        self._emitters_panel.set_emitter_chase_view_enabled(self._settings_store.get_emitter_chase_view_enabled())
        self._emitters_panel.set_emitter_feed_enabled(self._settings_store.get_emitter_feed_enabled())

        # "Add Route Waypoint To" lets any already-placed airborne
        # emitter's route be built by right-clicking the map instead of
        # hand-typing lat/lon into its control dialog, without first
        # needing to manually open that dialog. The provider is queried
        # fresh on every right-click (see MapView.contextMenuEvent), so it
        # always reflects whichever airborne emitters currently exist.
        self._map_panel.set_route_waypoint_targets_provider(self._emitters_panel.airborne_emitter_names)
        self._map_panel.set_platform_defaults_provider(self._platform_defaults_for_kind)
        self._map_panel.emitter_waypoint_context_requested.connect(self._emitters_panel.add_route_waypoint)

        self._patterns_panel.pattern_start_requested.connect(self._on_pattern_start_requested)
        self._patterns_panel.pattern_fly_with_sut_requested.connect(self._on_pattern_fly_with_sut_requested)
        self._patterns_panel.open_control_dialog_requested.connect(self._emitters_panel.open_control_dialog_for_marker)
        self._patterns_panel.sut_pattern_stop_requested.connect(self._on_clear_sut_pattern)
        self._patterns_panel.all_emitter_patterns_clear_requested.connect(self._on_clear_all_emitter_patterns)
        self._patterns_panel.set_aircraft_position_provider(lambda: self._last_aircraft_position)

        self._environment_panel.unlimited_fuel_toggled.connect(self._on_unlimited_fuel_toggled)
        self._environment_panel.refuel_requested.connect(self._on_refuel_requested)
        self._environment_panel.manual_weather_toggled.connect(self._on_manual_weather_toggled)
        self._environment_panel.wind_apply_requested.connect(self._on_wind_apply_requested)
        self._environment_panel.visibility_apply_requested.connect(self._on_visibility_apply_requested)
        self._environment_panel.atmosphere_apply_requested.connect(self._on_atmosphere_apply_requested)
        self._environment_panel.turbulence_apply_requested.connect(self._on_turbulence_apply_requested)
        self._environment_panel.clouds_apply_requested.connect(self._on_clouds_apply_requested)
        self._environment_panel.clear_clouds_requested.connect(self._on_clear_clouds_requested)
        self._environment_panel.time_of_day_requested.connect(self._on_time_of_day_requested)

        self._flightgear_launcher_panel.fgfs_path_changed.connect(self._settings_store.set_fgfs_exe_path)
        self._flightgear_launcher_panel.fg_root_path_changed.connect(self._settings_store.set_fg_root_path)
        # Re-scan for aircraft whenever either search path changes, so the
        # picker reflects reality instead of going stale the moment FG_ROOT
        # or the custom folder is edited.
        self._flightgear_launcher_panel.fg_root_path_changed.connect(lambda _path: self._refresh_available_aircraft())
        self._flightgear_launcher_panel.terrasync_dir_path_changed.connect(
            self._settings_store.set_terrasync_dir_path
        )
        self._flightgear_launcher_panel.airport_changed.connect(self._settings_store.set_default_airport)
        self._flightgear_launcher_panel.aircraft_changed.connect(self._settings_store.set_aircraft_id)
        # The 3D View caches these settings (see _view3d_settings).
        for changed in (self._flightgear_launcher_panel.fg_root_path_changed,
                        self._flightgear_launcher_panel.aircraft_changed,
                        self._flightgear_launcher_panel.custom_aircraft_dir_changed):
            changed.connect(self._invalidate_view3d_settings)
        self._sut_signature_form.sut_rcs_preset_changed.connect(self._settings_store.set_sut_rcs_preset_id)
        self._sut_signature_form.sut_eoir_signature_changed.connect(self._settings_store.set_sut_eoir_signature_preset_id)
        self._flightgear_launcher_panel.custom_aircraft_dir_changed.connect(self._settings_store.set_custom_aircraft_dir)
        self._flightgear_launcher_panel.custom_aircraft_dir_changed.connect(lambda _path: self._refresh_available_aircraft())
        self._flightgear_launcher_panel.refresh_aircraft_requested.connect(self._refresh_available_aircraft)
        self._flightgear_launcher_panel.auto_start_engine_changed.connect(
            self._settings_store.set_auto_start_engine_enabled
        )
        self._flightgear_launcher_panel.launch_requested.connect(self._on_flightgear_launch_requested)
        self._flightgear_launcher_panel.stop_requested.connect(self._flightgear_launcher.stop)
        self._flightgear_launcher_panel.set_fgfs_path(self._settings_store.get_fgfs_exe_path())
        self._flightgear_launcher_panel.set_fg_root_path(self._settings_store.get_fg_root_path())
        self._flightgear_launcher_panel.set_terrasync_dir_path(self._settings_store.get_terrasync_dir_path())
        self._flightgear_launcher_panel.set_airport(self._settings_store.get_default_airport())
        self._flightgear_launcher_panel.set_custom_aircraft_dir(self._settings_store.get_custom_aircraft_dir())
        self._flightgear_launcher_panel.set_auto_start_engine_enabled(self._settings_store.get_auto_start_engine_enabled())
        self._flightgear_launcher_panel.set_offline_scenery_enabled(self._settings_store.get_offline_scenery_enabled())
        self._flightgear_launcher_panel.offline_scenery_changed.connect(self._settings_store.set_offline_scenery_enabled)
        self._refresh_available_aircraft()
        self._flightgear_launcher.status_changed.connect(self._flightgear_launcher_panel.set_status)
        self._flightgear_launcher.status_changed.connect(self._on_flightgear_status_changed)
        self._flightgear_launcher.process_error.connect(self._on_error)
        self._flightgear_launcher.render_window_found.connect(self._on_flightgear_render_window_found)

        self._property_tree_panel.children_requested.connect(
            lambda path: self._autopilot and self._autopilot.list_property_children(path)
        )
        self._property_tree_panel.leaf_double_clicked.connect(
            lambda path, _value: self._autopilot_panel.set_custom_path(path)
        )

        # Timeline dock (spec section 6). _timeline_model collects bars
        # from each detection pass (_record_timeline_sample);
        # _refresh_timeline pushes them to the view at 4 Hz.
        # _timeline_shown_revision is the model revision last pushed (-1 =
        # push on the next refresh, -2 = the "no scenario" text is shown).
        self._timeline_model = TimelineModel()
        self._timeline_panel = TimelinePanel()
        self._timeline_panel.view.time_clicked.connect(self._on_timeline_time_clicked)
        self._timeline_shown_revision = -1
        # The scenario start the shown rows' offsets are measured from.
        self._timeline_shown_start = None

        self._build_workspace()

        screenshot_button = QPushButton("Screenshot")
        screenshot_button.setToolTip("Save a screenshot of the whole window")
        screenshot_button.clicked.connect(self._on_screenshot_clicked)
        self.statusBar().addPermanentWidget(screenshot_button)

        self._refresh_sessions()
        # Map markers (waypoints, static/airborne/marine/ship emitters
        # alike) are wiped once at startup, before the (now-empty) load
        # below, so every launch starts from a clean map rather than
        # carrying over placements from a previous run. Flight log
        # sessions/telemetry themselves are untouched - only map_markers
        # is cleared.
        self._marker_store.remove_all()
        self._reload_attachments()
        self._load_persisted_background()

    # -- workspace shell (spec section 3) ----------------------------------------

    _WORKSPACE_STATE_VERSION = 1

    def _build_workspace(self) -> None:
        """Builds the STK-style main window: the centre view area with the
        2D Map, 3D View and FlightGear docks (FlightGear shares a tab group
        with the 2D Map, so nothing is drawn over its embedded window), the
        side docks,
        the menus, the scenario toolbar and the status bar.

        Fuel & Weather, the Route Manager and the FlightGear launcher are
        not docks (spec section 3): each gets exactly one home, a Properties
        page. They, the SUT signature form and the emitter setup controls
        are parked in a hidden holder while no Properties window shows
        them, so Qt keeps them alive; a closing window hands them back."""
        self._hosted_widget_holder = QWidget(self)
        self._hosted_widget_holder.hide()
        holder_layout = QVBoxLayout(self._hosted_widget_holder)
        for panel in (self._environment_panel, self._route_manager_panel, self._flightgear_launcher_panel,
                      self._emitters_panel.setup_widget(), self._sut_signature_form):
            holder_layout.addWidget(panel)

        # The centre is a view area: an inner QMainWindow (no central widget
        # of its own) whose docks are the 2D Map, the 3D View and
        # FlightGear. By default the 2D Map and the 3D View sit side by
        # side, with FlightGear as a tab behind the 2D Map. Each dock can be
        # dragged to another edge of the view area or onto another dock to
        # share its tabs, and closed (View > Layout and View > 3D View bring
        # them back). Being its own QMainWindow keeps these three apart from
        # the side docks (Object Browser, Telemetry, ...). The 2D Map can
        # also float in its own window; FlightGear and the 3D View can't
        # (an embedded native window misbehaves in a floating dock; the 3D
        # View has Pop out instead).
        self._view_area = QMainWindow()
        self._view_area.setObjectName("viewArea")
        self._view_area.setWindowFlags(Qt.Widget)
        self._view_area.setDockNestingEnabled(True)
        self._view_area.setDockOptions(
            QMainWindow.AllowTabbedDocks | QMainWindow.AllowNestedDocks | QMainWindow.AnimatedDocks)
        movable_closable = QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable
        self._map_dock = QDockWidget("2D Map", self._view_area)
        self._map_dock.setObjectName("mapDock")
        self._map_dock.setFeatures(movable_closable | QDockWidget.DockWidgetFloatable)
        self._map_dock.setWidget(self._map_panel)
        self._flightgear_dock = QDockWidget("FlightGear", self._view_area)
        self._flightgear_dock.setObjectName("flightgearDock")
        self._flightgear_dock.setFeatures(movable_closable)
        self._flightgear_dock.setWidget(self._flightgear_view_container)
        # FlightGear's frame cap follows whether its tab is on screen (see _send_fg_frame_cap).
        self._flightgear_dock.visibilityChanged.connect(lambda _visible: self._send_fg_frame_cap())
        # FlightGear joins the 2D Map's tab group once the 3D View dock is
        # beside the map (see the View3DController setup below): Qt adds a
        # dock split next to a tabbed one as another tab.
        self._view_area.addDockWidget(Qt.LeftDockWidgetArea, self._map_dock)
        self._stop_time_bar = StopTimeBar()
        self._stop_time_bar.extend_requested.connect(self._on_stop_time_extend)
        self._stop_time_bar.keep_flying_requested.connect(self._on_stop_time_keep_flying)
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self._stop_time_bar)
        central_layout.addWidget(self._view_area, stretch=1)
        self.setCentralWidget(central)
        self._flightgear_view_container.launch_requested.connect(self._on_flightgear_launch_requested)

        self._docks: dict[str, QDockWidget] = {}
        left, right, bottom = Qt.LeftDockWidgetArea, Qt.RightDockWidgetArea, Qt.BottomDockWidgetArea
        self._add_dock("objectBrowserDock", "Object Browser", self._object_browser_panel, left, True, scroll=False)
        # The Terrain Editor: closed by default, its tool and values drive the 2D and 3D editing tools.
        self._terrain_panel = TerrainEditorPanel(self._terrain, self._get_elevation_grid)
        self._mask_builder.mask_failed.connect(lambda marker_id, _reason: self._mask_progress(marker_id))
        right_keys = []
        for key, title, widget, scroll in (
            ("telemetryDock", "Telemetry", self._telemetry_panel, True),
            ("autopilotDock", "Autopilot", self._autopilot_panel, True),
            ("navigationDock", "Navigation", self._navigation_panel, True),
            ("patternsDock", "Patterns", self._patterns_panel, True),
            ("emittersDock", "Emitters", self._emitters_panel, True),
            ("rwrScopeDock", "RWR Scope", self._rwr_scope_panel, False),
            ("pdwStreamDock", "PDW Stream", self._pdw_stream_panel, True),
            ("propertyTreeDock", "Property Tree", self._property_tree_panel, False),
        ):
            self._add_dock(key, title, widget, right, False, scroll=scroll)
            right_keys.append(key)
        self._init_pdw_stream()
        self._add_dock("terrainEditorDock", "Terrain Editor", self._terrain_panel, right, False, scroll=True)
        right_keys.append("terrainEditorDock")
        self._docks["terrainEditorDock"].visibilityChanged.connect(self._on_terrain_dock_visibility)
        self._connect_terrain_overlay()
        bottom_keys = []
        for key, title, widget, scroll, visible in (
            ("timelineDock", "Timeline", self._timeline_panel, False, True),
            ("loggingDock", "Data Logging", self._logging_panel, True, False),
            ("replayDock", "Replay", self._replay_panel, True, False),
            ("consoleDock", "Console", self._console_panel, False, False),
        ):
            self._add_dock(key, title, widget, bottom, visible, scroll=scroll)
            bottom_keys.append(key)
        # Docks on one side share one tab group, so opening several never
        # squeezes the central tabs more than one dock's width.
        for keys in (right_keys, bottom_keys):
            for key in keys[1:]:
                self.tabifyDockWidget(self._docks[keys[0]], self._docks[key])

        # The 3D View (fgcore/view3d): built now, started from
        # View ▸ 3D View. Its log sits next to the database.
        self._view3d_settings_cache: tuple[str, str, str, str] | None = None
        self._view3d = View3DController(self, self._settings_store,
                                        log_path=self._db_path.parent / "fc3d.log",
                                        dted_dir=DEFAULT_DTED_FOLDER, dock_host=self._view_area)
        # The 3D View dock to the right of the 2D Map, sharing the width.
        # It stays hidden until the 3D View opens (showEvent opens it if it
        # was open last time, or on a first run).
        self._view3d.panel.layers_changed.connect(self._on_view3d_layers_changed)
        view3d_dock = self._view3d.dock()
        self._view_area.splitDockWidget(self._map_dock, view3d_dock, Qt.Horizontal)
        self._view_area.resizeDocks([self._map_dock, view3d_dock], [1, 1], Qt.Horizontal)
        self._view_area.tabifyDockWidget(self._map_dock, self._flightgear_dock)
        self._map_dock.raise_()
        self._build_menus()
        # Connected after the menus: the handler checks a View > Layout action.
        self._flightgear_dock.visibilityChanged.connect(self._on_flightgear_dock_visibility)
        self._build_scenario_toolbar()
        self._build_insert_menu()
        self._build_status_bar()
        # The layout right after building is the "Reset Layout" target;
        # _restore_workspace_state then applies the user's saved layout.
        self._default_workspace_state = self.saveState(self._WORKSPACE_STATE_VERSION)
        self._default_view_area_state = self._view_area.saveState(self._WORKSPACE_STATE_VERSION)
        # The saved layout is applied on the first showEvent, not here:
        # restoreState re-shows docks saved as floating, and this window is
        # built hidden behind the Welcome window.
        self._workspace_state_restored = False
        self._docks_hidden_with_window: list[QDockWidget] = []
        QApplication.instance().focusChanged.connect(self._on_app_focus_changed)

    def _on_app_focus_changed(self, _old, new) -> None:
        """When keyboard focus moves to any FlightCore widget outside the
        FlightGear tab, release a mouse capture or hidden cursor FlightGear's
        own click-drag look-around may have left behind (see
        FlightGearViewContainer.deactivate), so a click anywhere else in
        FlightCore frees the mouse."""
        container = self._flightgear_view_container
        if new is not None and new is not container and not container.isAncestorOf(new):
            self._deactivate_flightgear_view()

    def _deactivate_flightgear_view(self) -> None:
        """Releases FlightGear's mouse capture, but only if the view was
        activated, and never while a mouse button is held: ReleaseCapture
        during a press would break a map drag. If a button is down, retries
        after a short delay until the buttons are up."""
        container = self._flightgear_view_container
        if not container.is_active:
            return
        if QGuiApplication.mouseButtons() != Qt.MouseButton.NoButton:
            QTimer.singleShot(100, self._deactivate_flightgear_view)
            return
        container.deactivate()

    def _add_dock(self, key: str, title: str, widget: QWidget, area, visible: bool, scroll: bool = True) -> QDockWidget:
        """Wraps an existing panel in a QDockWidget (tall forms inside a
        scroll area) and adds its show/hide action to the View menu. The
        dock keeps Qt's own floating behaviour: forcing window flags on a
        floating QDockWidget breaks its title bar (commit 8e59aa2b)."""
        dock = QDockWidget(title, self)
        dock.setObjectName(key)
        dock.setFeatures(
            QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable
        )
        if scroll:
            area_widget = QScrollArea()
            area_widget.setWidgetResizable(True)
            area_widget.setWidget(widget)
            dock.setWidget(area_widget)
        else:
            dock.setWidget(widget)
        self.addDockWidget(area, dock)
        dock.setVisible(visible)
        self._docks[key] = dock
        return dock

    def _build_menus(self) -> None:
        """Every menu after File, in STK's order. Later features add their
        actions to these same menus through self._menus."""
        bar = self.menuBar()
        for key, title in (
            ("edit", "&Edit"), ("view", "&View"), ("insert", "&Insert"), ("scenario", "&Scenario"),
            ("analysis", "&Analysis"), ("tools", "&Tools"), ("window", "&Window"), ("help", "&Help"),
        ):
            self._menus[key] = bar.addMenu(title)

        edit = self._menus["edit"]
        self._rename_action = edit.addAction(icon("rename"), "Rename...")
        self._rename_action.setShortcut(QKeySequence(Qt.Key_F2))
        self._rename_action.triggered.connect(lambda: self._on_object_rename_requested(self._selected_object_id))
        self._delete_action = edit.addAction(icon("delete"), "Delete")
        self._delete_action.setShortcut(QKeySequence.Delete)
        self._delete_action.triggered.connect(lambda: self._on_object_delete_requested(self._selected_object_id))
        edit.addSeparator()
        self._properties_action = edit.addAction(icon("properties"), "Properties...")
        self._properties_action.setShortcut(QKeySequence("Alt+Return"))
        self._properties_action.triggered.connect(
            lambda: self._on_object_properties_requested(self._selected_object_id)
        )
        # Menus hide action tooltips by default; Edit shows them so a
        # greyed-out entry can say why (_update_edit_actions).
        edit.setToolTipsVisible(True)
        self._update_edit_actions()

        view = self._menus["view"]
        for dock in self._docks.values():
            view.addAction(dock.toggleViewAction())
        view.addSeparator()
        self._view3d_action = view.addAction("3D View")
        self._view3d_action.setToolTip("Open the 3D View: terrain, map imagery, the SUT, every emitter and "
                                       "their coverage, docked or in its own window")
        self._view3d_action.triggered.connect(self._open_view3d)
        layout_menu = view.addMenu("Layout")
        layout_group = QActionGroup(self)
        self._layout_actions: dict[str, QAction] = {}
        for name, text, icon_name in (
            ("map", "Map", "layout_map"),
            ("flightgear", "FlightGear", "layout_3d"),
        ):
            action = layout_menu.addAction(icon(icon_name), text)
            action.setCheckable(True)
            layout_group.addAction(action)
            action.triggered.connect(lambda _checked=False, n=name: self.set_workspace_layout(n))
            self._layout_actions[name] = action
        self._layout_actions["map"].setChecked(True)
        view.addSeparator()
        self._show_coverage_action = view.addAction("Show Sensor Coverage")
        self._show_coverage_action.setCheckable(True)
        self._show_coverage_action.setChecked(True)
        self._show_coverage_action.setToolTip("Radar sectors and sensor fields of view as wedges on the 2D map")
        self._show_coverage_action.toggled.connect(self._map_panel.map_view.set_show_coverage)
        self._show_comm_links_action = view.addAction("Show Comm Links")
        self._show_comm_links_action.setCheckable(True)
        self._show_comm_links_action.setChecked(self._settings_store.get_show_comm_links())
        self._show_comm_links_action.setToolTip(
            "Communication links as lines on the 2D map: green Up, amber Marginal, red Down, dashed when "
            "terrain blocks them")
        self._map_panel.map_view.set_show_comm_links(self._show_comm_links_action.isChecked())
        self._show_comm_links_action.toggled.connect(self._on_show_comm_links_toggled)
        self._show_ridges_action = view.addAction("Show Blocking Ridges")
        self._show_ridges_action.setCheckable(True)
        self._show_ridges_action.setChecked(self._settings_store.get_show_ridges())
        self._show_ridges_action.setToolTip("An x on the 2D map where terrain blocks an emitter's view of the SUT")
        self._map_panel.map_view.set_show_ridges(self._show_ridges_action.isChecked())
        self._show_ridges_action.toggled.connect(self._on_show_ridges_toggled)

        analysis = self._menus["analysis"]
        analysis.addAction("Coverage Figures of Merit").triggered.connect(
            lambda: self._show_dock("emittersDock")
        )
        analysis.addAction("Chains").triggered.connect(lambda: self._show_dock("emittersDock"))
        analysis.addAction("Flight Log Sessions...").triggered.connect(self._on_manage_sessions_requested)
        analysis.addAction("Export PDW dump...").triggered.connect(self._on_pdw_export_requested)

        scenario_menu = self._menus["scenario"]
        scenario_menu.addAction(icon("scenario"), "Scenario Properties...").triggered.connect(
            lambda: self.open_scenario_properties()
        )
        scenario_menu.addAction(icon("sut"), "SUT Properties...").triggered.connect(
            lambda: self.open_sut_properties()
        )

        tools = self._menus["tools"]
        tools.addAction(icon("connect"), "Connection Settings...").triggered.connect(
            self._on_connection_settings_action
        )
        tools.addAction("FlightGear Settings...").triggered.connect(
            lambda: self.open_scenario_properties(page=("FlightGear",))
        )
        tools.addAction("Install Emitter Control Script").triggered.connect(self._on_install_emitter_script_requested)
        tools.addAction("Platform Library...").triggered.connect(self._on_platform_library_requested)
        self._stop_flightgear_action = tools.addAction("Stop FlightGear")
        self._stop_flightgear_action.setEnabled(False)
        self._stop_flightgear_action.setToolTip("Stop FlightGear - FlightGear isn't running")
        tools.setToolTipsVisible(True)
        self._stop_flightgear_action.triggered.connect(self._flightgear_launcher.stop)
        terrain = tools.addMenu("Terrain")
        terrain.addAction("Terrain Editor").triggered.connect(lambda: self._show_dock("terrainEditorDock"))
        terrain.addAction("Import Terrain...").triggered.connect(self._on_import_terrain_requested)
        terrain.addAction("Download Region Scenery...").triggered.connect(self._on_download_scenery_requested)
        terrain.addAction("Terrain Status...").triggered.connect(self._on_terrain_status_requested)
        tools.addSeparator()
        tools.addAction("Property Tree").triggered.connect(lambda: self._show_dock("propertyTreeDock"))
        tools.addAction("Console").triggered.connect(lambda: self._show_dock("consoleDock"))

        file_menu = self._menus["file"]
        replay_action = QAction("Open Recorded Flight (Replay)...", self)
        replay_action.triggered.connect(lambda: self._show_dock("replayDock"))
        file_menu.insertAction(self._exit_action, replay_action)
        file_menu.insertSeparator(self._exit_action)

        self._menus["window"].addAction("Reset Layout").triggered.connect(self._on_reset_layout)

        help_menu = self._menus["help"]
        help_menu.addAction(icon("help"), "How to Use FlightCore").triggered.connect(self._on_help_how_to_use)
        help_menu.addAction("About FlightCore").triggered.connect(self._on_help_about)

    def _build_scenario_toolbar(self) -> None:
        """The toolbar under the menu bar: the File menu's New, Open and
        Save actions (the same QAction objects, so shortcuts and enabled
        state stay shared)."""
        self._scenario_toolbar = QToolBar("Scenario", self)
        self._scenario_toolbar.setObjectName("scenarioToolbar")
        self._scenario_toolbar.setIconSize(QSize(20, 20))
        for action in (self._new_scenario_action, self._open_scenario_action, self._save_scenario_action):
            self._scenario_toolbar.addAction(action)
        self.addToolBar(Qt.TopToolBarArea, self._scenario_toolbar)

        self._animation_toolbar = AnimationToolbar(self)
        toolbar = self._animation_toolbar
        toolbar.reset_requested.connect(self._on_toolbar_reset)
        toolbar.play_requested.connect(self._on_toolbar_play)
        # Start Scenario is Play: the first play at the start begins the route.
        toolbar.start_scenario_requested.connect(lambda: self._set_live_playing(True))
        toolbar.reverse_requested.connect(self._on_toolbar_reverse)
        toolbar.pause_requested.connect(self._on_toolbar_pause)
        toolbar.step_requested.connect(self._on_replay_skip_requested)
        toolbar.faster_requested.connect(lambda: self._on_toolbar_speed(+1))
        toolbar.slower_requested.connect(lambda: self._on_toolbar_speed(-1))
        toolbar.seek_requested.connect(self._on_replay_seek_requested)
        toolbar.exit_replay_requested.connect(self._on_replay_stop_requested)
        self.addToolBar(Qt.TopToolBarArea, toolbar)
        # Spec section 3: Scenario > Reset to Start is the toolbar's own
        # action, so both are enabled and disabled together.
        self._menus["scenario"].addSeparator()
        self._menus["scenario"].addAction(toolbar.reset_action())

    def _build_status_bar(self) -> None:
        """Status bar, right to left: Screenshot, Connect/Disconnect,
        connection state, FlightGear process state, scenario name.
        Transient messages still use showMessage on the left."""
        self._scenario_status_label = QLabel("No scenario")
        self._fg_status_label = QLabel("FlightGear: Not Running")
        self._connection_status_label = QLabel("Not connected")
        self._connect_button = QPushButton(icon("connect"), "Connect")
        self._connect_button.clicked.connect(self._on_connect_clicked)
        bar = self.statusBar()
        for widget in (self._scenario_status_label, self._fg_status_label, self._connection_status_label,
                       self._connect_button):
            bar.addPermanentWidget(widget)

    def _update_connection_controls(self, connected: bool, telnet_up: bool = False) -> None:
        """Syncs the status bar's Connect/Disconnect button and connection
        label with the connection state. connected means Connect was clicked
        (the button then offers Disconnect); the label reads "Connecting to
        host:port..." until telnet_up says the autopilot's telnet link
        actually answered (see _on_autopilot_connected), then "Connected to
        host:port". The live time controls are enabled only once telnet is
        up, since before that nothing they send can reach FlightGear."""
        s = self._connection_settings
        self._animation_toolbar.set_live_enabled(connected and telnet_up)
        self._connect_button.setText("Disconnect" if connected else "Connect")
        self._connect_button.setIcon(icon("disconnect" if connected else "connect"))
        if not connected:
            text = "Not connected"
        elif telnet_up:
            text = f"Connected to {s.host}:{s.telnet_port}"
        else:
            text = f"Connecting to {s.host}:{s.telnet_port}..."
        self._connection_status_label.setText(text)

    def _show_dock(self, key: str) -> None:
        """Shows the named dock and brings its tab to the front."""
        dock = self._docks[key]
        dock.show()
        dock.raise_()

    def set_workspace_layout(self, name: str) -> None:
        """View > Layout: shows and raises the FlightGear dock for
        "flightgear"; any other name (the old "split" and "3d" included)
        shows and raises the 2D Map dock. A closed dock comes back where it
        was."""
        dock = self._flightgear_dock if name == "flightgear" else self._map_dock
        dock.show()
        dock.raise_()
        self._layout_actions["flightgear" if name == "flightgear" else "map"].setChecked(True)

    def _on_flightgear_dock_visibility(self, visible: bool) -> None:
        """Runs whenever the FlightGear dock comes into or out of view (its
        tab picked or left, the dock closed or reopened): out of view it
        releases the keyboard/cursor (deactivate); in view it gives the
        embedded window the keyboard (activate), and
        FlightGearViewContainer.resizeEvent resizes the embedded window.
        The View > Layout choice follows."""
        if visible:
            self._flightgear_view_container.activate()
        else:
            self._flightgear_view_container.deactivate()
        self._layout_actions["flightgear" if visible else "map"].setChecked(True)

    def _on_connection_settings_action(self) -> None:
        """Tools > Connection Settings: edits the host and ports used by the
        next Connect (read-only while connected)."""
        dialog = ConnectionSettingsDialog(
            self._connection_settings, connected=self._telemetry_receiver is not None, parent=self
        )
        if dialog.exec() == QDialog.Accepted and self._telemetry_receiver is None:
            self._connection_settings = dialog.settings()

    def _on_help_how_to_use(self) -> None:
        """Help > How to Use FlightCore: opens progress/HOW_TO_USE.md in the
        system's default viewer."""
        how_to_use = Path(__file__).resolve().parents[2] / "progress" / "HOW_TO_USE.md"
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(how_to_use))):
            self.statusBar().showMessage(f"Could not open {how_to_use}.", 8000)

    def _on_help_about(self) -> None:
        QMessageBox.about(
            self, "About FlightCore",
            "FlightCore - scenario workspace for FlightGear.\nOffline. FlightGear flies the aircraft; FlightCore "
            "plans scenarios, places emitters and analyses detection.",
        )

    def _save_workspace_state(self) -> None:
        """Stores the dock layout (positions, sizes, visibility) per user:
        the side docks and the centre view area separately."""
        self._settings_store.set_workspace_state(bytes(self.saveState(self._WORKSPACE_STATE_VERSION)))
        self._settings_store.set_view_area_state(bytes(self._view_area.saveState(self._WORKSPACE_STATE_VERSION)))

    def _restore_workspace_state(self) -> None:
        """Applies the layouts _save_workspace_state stored, if any, then
        opens the 3D View if it was open when FlightCore last quit (or on a
        first run). The restored layout may show the 3D View dock; it is
        hidden again when the 3D View is not opening, so it is never an
        empty pane."""
        state = self._settings_store.get_workspace_state()
        if state:
            self.restoreState(QByteArray(state), self._WORKSPACE_STATE_VERSION)
        view_state = self._settings_store.get_view_area_state()
        if view_state:
            self._view_area.restoreState(QByteArray(view_state), self._WORKSPACE_STATE_VERSION)
        if self._view3d.open_at_start:
            self._open_view3d()
            if not view_state:
                self._split_view_docks_evenly()
        else:
            self._view3d.dock().hide()

    def _split_view_docks_evenly(self) -> None:
        """Gives the 2D Map and the 3D View half the view area's width each.
        Runs on the next event-loop pass: the 3D View dock was hidden when
        it was split beside the map, and Qt only sizes a dock once it is
        shown."""
        def split():
            half = max(self._view_area.width() // 2, 1)
            self._view_area.resizeDocks([self._map_dock, self._view3d.dock()], [half, half], Qt.Horizontal)
        QTimer.singleShot(0, split)

    def _on_reset_layout(self) -> None:
        """Window > Reset Layout: back to the layout as first built (the
        Object Browser, the Timeline, and the 2D Map beside the 3D View
        with FlightGear as a tab behind the 2D Map)."""
        self.restoreState(self._default_workspace_state, self._WORKSPACE_STATE_VERSION)
        self._view_area.restoreState(self._default_view_area_state, self._WORKSPACE_STATE_VERSION)
        self.set_workspace_layout("map")
        self._open_view3d()
        self._split_view_docks_evenly()

    # -- connection lifecycle -------------------------------------------------

    def _on_connect_clicked(self) -> None:
        if self._telemetry_receiver is not None:
            self._disconnect()
        else:
            self._connect()

    def auto_connect(self) -> None:
        """Connects using whatever host/ports the connection settings already
        holds (DEFAULT_SETTINGS' own defaults, unless the user edits them
        in Tools > Connection Settings) without requiring a manual Connect click (user ask:
        "it should auto connect to flight gear we don't have to do it all
        time"). Called by WelcomeWindow as soon as FlightGear's
        telnet server is actually answering (its readiness poll), even
        while this window is still hidden. That builds this
        window's self._autopilot, the app's one AutopilotController, which
        the welcome window then uses to pause FlightGear.
        Also called again at hand-off (opening a scenario) if that
        poll had given up, as a last try. No-op if already connected, so
        it never builds a second controller."""
        if self._telemetry_receiver is None:
            self._connect()

    def _connect(self) -> None:
        logger.info("Connecting to FlightGear (UDP telemetry + telnet)")
        host = self._connection_settings.host
        udp_port = self._connection_settings.udp_port
        telnet_port = self._connection_settings.telnet_port

        self._telemetry_receiver = UdpTelemetryReceiver(host, udp_port)
        self._telemetry_receiver.sample_received.connect(self._on_sample)
        self._telemetry_receiver.error.connect(self._on_error)
        self._telemetry_receiver.status.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
        self._telemetry_receiver.start()

        self._autopilot = AutopilotController(host, telnet_port, DEFAULT_SETTINGS.telnet_timeout_sec)
        self._autopilot.error.connect(self._on_error)
        self._autopilot.connected.connect(self._on_autopilot_connected)
        self._autopilot.connection_lost.connect(self._on_autopilot_connection_lost)
        self._autopilot.property_result.connect(self._on_autopilot_property_result)
        # command_timed carries the real per-command telnet round-trip time
        # (measured wrapping the actual socket call - see its own emit-site
        # docstring), consumed here to show live per-command latency for
        # emitters and the SUT separately.
        self._autopilot.command_timed.connect(self._on_command_timed)
        self._autopilot.start()

        # The fast/experimental UDP emitter-position feed, opt-in (see
        # fgcore/network/udp_emitter_feed.py's own module docstring).
        # Created only when the setting is on; every emitter-position call
        # site checks self._emitter_feed_sender rather than re-reading the
        # setting each time, so a mid-session toggle only takes effect on
        # the next reconnect, same as chase view already requires a
        # FlightGear restart to take effect.
        if self._settings_store.get_emitter_feed_enabled():
            self._emitter_feed_sender = UdpEmitterFeedSender(host, DEFAULT_SETTINGS.emitter_feed_udp_port)

        self._update_connection_controls(connected=True)

    def _on_show_comm_links_toggled(self, enabled: bool) -> None:
        """View > Show Comm Links: shows or hides the map's link lines and
        remembers the choice (C3 plan ruling 8)."""
        self._map_panel.map_view.set_show_comm_links(enabled)
        self._settings_store.set_show_comm_links(enabled)

    def _on_show_ridges_toggled(self, enabled: bool) -> None:
        """View > Show Blocking Ridges: shows or hides the map's ridge x markers and remembers the choice."""
        self._map_panel.map_view.set_show_ridges(enabled)
        self._settings_store.set_show_ridges(enabled)

    def _disconnect(self) -> None:
        logger.info("Disconnecting from FlightGear")
        # Sent while the connection still exists, not after: tearing down
        # self._autopilot first would leave any active replay ghost stuck
        # at its last position in an otherwise still-running FlightGear
        # session, with nothing left to tell FlightGear to park it. Map-only
        # replay playback itself is left running - only the FlightGear-side
        # ghost needs clearing, since replay is explicitly designed to
        # keep working without a live connection.
        self._deactivate_replay_ghosts()
        self._ap_poll_timer.stop()
        # Without FlightGear the scenario can't run: stop both clocks and
        # show Play (local only, nothing is sent).
        self._set_live_playing(False, send=False)
        if self._telemetry_receiver is not None:
            self._telemetry_receiver.stop()
            self._telemetry_receiver = None
        if self._autopilot is not None:
            self._autopilot.stop()
            self._autopilot = None
        if self._emitter_feed_sender is not None:
            self._emitter_feed_sender.close()
            self._emitter_feed_sender = None
        # A chase-view selection is meaningless without the connection
        # that set it (the next connection gets a fresh AutopilotController
        # either way), and leaving it set would make
        # _on_marker_remove_requested try to "stop viewing" through an
        # autopilot that no longer exists (harmless - that method already
        # no-ops when self._autopilot is None - but stale state serving no
        # purpose is worth clearing on principle).
        self._chased_emitter_marker_id = None

        self._telemetry_panel.clear()
        self._autopilot_panel.clear_live_state()
        self._emitters_panel.clear()
        self._last_aircraft_position = None
        self._last_aircraft_groundspeed_kt = None
        # Otherwise the first tick after a reconnect would measure the
        # entire disconnected duration as elapsed time (covered or not) -
        # same reasoning as _on_coverage_start_requested's own reset,
        # applied here since a disconnect is also a kind of pause. The
        # tracker's own running/stopped state and accumulated totals are
        # untouched - only this timestamp.
        self._coverage_last_tick_mono = None
        # Chains (multi-hop access): a Disconnect is also a kind of
        # pause for this tracker, same as Stop - and it can't wait for
        # _update_los_readings's own stale-telemetry branch to reach it,
        # because that branch is skipped entirely once
        # self._last_aircraft_position goes back to None (its own outer
        # guard). Without this explicit call, an interval open at the
        # moment of a Disconnect would sit open in memory forever.
        self._chain_tracker.pause(time.time())
        # The Timeline closes its open bars too, for the same reason.
        self._timeline_model.pause()
        # Neither pause() above nor the _coverage_last_tick_mono reset a
        # few lines up actually update what's ON SCREEN - the only other
        # call site for both refresh functions lives inside
        # _update_los_readings's own aircraft-position guard, which never
        # runs again once self._last_aircraft_position just went back to
        # None. Without these two calls, the live readout and log table
        # would keep showing whatever was last true indefinitely after a
        # disconnect, even though the trackers' own internal data is
        # already correctly paused/closed. Found by the final
        # whole-branch review for Chains - and, while verifying it, the
        # identical gap turned up for Coverage Figures of Merit's own
        # readout too (a pre-existing bug from that earlier sub-project,
        # not introduced here), fixed in the same breath since it's the
        # same root cause at the same call site.
        self._refresh_coverage_readout()
        self._refresh_chain_readout()
        self._last_aircraft_on_ground = None
        self._last_aircraft_agl_ft = None
        self._last_aircraft_altitude_ft = None
        self._last_aircraft_airspeed_kt = None
        self._last_aircraft_heading_deg = None
        self._last_aircraft_pitch_deg = 0.0
        self._last_aircraft_roll_deg = 0.0
        # A previous session's Detection % values are meaningless once
        # telemetry stops - without this, the Emitters panel would keep
        # showing stale numbers until enough fresh 1Hz ticks after a
        # reconnect happened to overwrite every marker id.
        self._sut_detection_by_marker_id.clear()
        self._sut_rwr_by_marker_id.clear()
        self._emitter_rwr_by_marker_id.clear()
        self._signal_dbm_by_marker_id.clear()
        self._eoir_by_marker_id.clear()
        self._rwr_blips_by_attachment_id.clear()
        self._attachment_readouts.clear()
        self._map_panel.map_view.set_ridge_markers([])
        # Open radar windows' pattern plots drop their SUT marker with the
        # readouts, so they agree with the emptied results table.
        self._update_pattern_markers()
        self._sweep_tracker.clear()
        self._clear_comm_links()
        self._logged_dangling_link_ids.clear()
        self._sut_detects_by_marker_id.clear()
        self._sensor_seen_by_marker_id.clear()
        self._rwr_scope_panel.set_blips({})
        # A new connection starts its own latency history from scratch
        # rather than diffing against a stale timestamp from the previous
        # session.
        self._last_sut_sample_received_at = None
        self._last_sut_sample = None
        self._sut_packet_interval_ms = None
        self._last_ap_command_rtt_ms = None
        self._property_tree_panel.reset_root()
        # A trail spanning a disconnect would otherwise draw a straight
        # line jump between the old and new session's positions the next
        # time telemetry starts flowing - a fresh trail per connection is
        # less confusing than trying to bridge that gap. Same reasoning
        # extends to every emitter's own trail.
        self._map_panel.map_view.clear_trail()
        self._map_panel.map_view.clear_all_emitter_trails()
        self._ils_approach_active = False
        self._route_manager_panel.set_ils_approach_active(False)
        self._update_connection_controls(connected=False)

    # -- telemetry / logging --------------------------------------------------

    def _on_sample(self, sample: TelemetrySample) -> None:
        self._last_aircraft_position = (sample.latitude_deg, sample.longitude_deg)
        self._last_aircraft_groundspeed_kt = sample.groundspeed_kt
        self._last_aircraft_on_ground = sample.on_ground
        self._last_aircraft_agl_ft = sample.altitude_agl_ft
        self._last_aircraft_altitude_ft = sample.altitude_ft
        self._last_aircraft_airspeed_kt = sample.airspeed_kt
        self._last_aircraft_heading_deg = sample.heading_deg
        self._last_aircraft_pitch_deg = sample.pitch_deg
        self._last_aircraft_roll_deg = sample.roll_deg
        self._last_sut_sample = sample
        # Real time between consecutive UDP packets actually arriving
        # (sample.received_at is stamped by UdpTelemetryWorker at the
        # moment recvfrom() returns - see models/telemetry.py), not an
        # assumed/nominal rate. First sample of a connection has nothing to
        # diff against yet.
        if self._last_sut_sample_received_at is not None:
            self._sut_packet_interval_ms = (sample.received_at - self._last_sut_sample_received_at) * 1000.0
        self._last_sut_sample_received_at = sample.received_at
        self._refresh_sut_latency_display()
        self._telemetry_panel.update_sample(sample)
        self._logger.log_sample(sample)
        self._map_panel.map_view.set_aircraft_position(
            sample.latitude_deg, sample.longitude_deg, sample.heading_deg
        )
        if self._emitter_markers:
            self._refresh_emitters_panel(sample.latitude_deg, sample.longitude_deg, sample.heading_deg)
        # Already only the platform radars the SUT's RWR hears (one blip
        # per radar, keyed by attachment id) - see _update_los_readings.
        self._rwr_scope_panel.set_blips(dict(self._rwr_blips_by_attachment_id))
        if self._active_target is not None:
            tgt_lat, tgt_lon, tgt_name, _tgt_marker_id = self._active_target
            bearing = initial_bearing_deg(sample.latitude_deg, sample.longitude_deg, tgt_lat, tgt_lon)
            distance_km = haversine_distance_km(sample.latitude_deg, sample.longitude_deg, tgt_lat, tgt_lon)
            heading_error = angle_diff_deg(sample.heading_deg, bearing)
            # Keep the aircraft actually turning toward the target as it
            # (and the aircraft) move - see _set_active_target's docstring
            # for why this exists. Throttled to ~1/sec (not every telemetry
            # sample) via _last_heading_bug_push_time.
            #
            # Re-runs the full engage sequence every tick (not just a bare
            # HEADING_BUG_PATH set) deliberately: the KAP 140 runs a
            # ~10-real-second self-test after power-on before it's even
            # usable, and on this specific aircraft's KAP 140 config can
            # additionally get stuck needing a one-time BARO button press
            # (see _kap140_activate's docstring) - so the very first engage
            # attempt, fired the moment a waypoint is placed (likely well
            # before self-test completes on a just-launched aircraft), can
            # genuinely have nothing to press yet. Re-running the whole
            # thing every ~1s is what makes this self-healing: once
            # self-test naturally finishes, the next tick's call actually
            # catches the panel in a pressable state and completes
            # activation, without either polling for "is it ready yet"
            # separately or requiring a manual retry. Cheap to repeat once
            # already active - _kap140_activate only sleeps on the one tick
            # where a transition actually fires.
            #
            # Also gated on not sample.on_ground - see the SUT pattern
            # guidance's own identical gate below for the mechanism
            # (Heading Bug steers by banking, which is meaningless with
            # weight on wheels and can drive a real aircraft into a
            # continuous ground spin/fight instead). Same risk here for a
            # plain Fly-To started/still active while grounded. Merely
            # skipping the push isn't enough if Heading Bug was already
            # engaged before touchdown - it's actively disengaged (once per
            # grounded stretch) rather than leaving a stale target armed.
            # on_ground alone can also read false for one noisy bounce
            # while still essentially skimming the ground - see
            # _SUT_PATTERN_SAFE_AGL_FT's own comment for the hazard this
            # guards against (Heading Bug re-engaging into a hard bank the
            # instant weight-on-wheels blips false at very low AGL). A real
            # altitude_agl_ft margin is required before trusting "airborne"
            # enough to re-engage.
            if self._autopilot is not None:
                if sample.on_ground or sample.altitude_agl_ft < _SUT_PATTERN_SAFE_AGL_FT:
                    if not self._flyto_heading_disengaged_for_ground:
                        self._autopilot.set_axis_mode(HEADING_LOCK_PATH, "", None, None)
                        self._autopilot_panel.set_mode_selection(HEADING_LOCK_PATH, "Off", 0.0)
                        self._flyto_heading_disengaged_for_ground = True
                else:
                    self._flyto_heading_disengaged_for_ground = False
                    if time.monotonic() - self._last_heading_bug_push_time >= 1.0:
                        self._engage_fly_to_heading(bearing)
            # 1 kt = 1.852 km/h - below ~1 kt groundspeed there's no
            # meaningful ETA, so show "--" instead of a huge/divide-by-
            # near-zero number.
            eta_min = (distance_km / (sample.groundspeed_kt * 1.852)) * 60.0 if sample.groundspeed_kt > 1.0 else None
            self._navigation_panel.update_live(bearing, distance_km, eta_min, heading_error)
            if distance_km <= _TARGET_ARRIVAL_THRESHOLD_KM and not self._target_arrived_notified:
                self._target_arrived_notified = True
                self.statusBar().showMessage(f"Reached {tgt_name} - within {fmt(distance_km * 1000, 'short', 'm', places=0)}", 8000)
                if self._waypoint_queue:
                    # More waypoints were added while this one was still
                    # being flown to - advance tracking to the next one in
                    # the order they were added, same as FlightGear's own
                    # route manager (every waypoint was already appended
                    # to its route regardless of this queue) is doing.
                    self._set_active_target(*self._waypoint_queue.pop(0))
                else:
                    # With nothing left queued, leaving self._active_target
                    # set to the point already reached would keep the block
                    # above recomputing "bearing" toward that same fixed
                    # point and re-engaging Heading Bug toward it every ~1s
                    # forever, with no notion of "arrived, stop navigating".
                    # A fast aircraft doesn't stop at a point - it flies
                    # through it, and once past, the live bearing swings
                    # toward "behind you", so the autopilot would keep
                    # commanding a turn back around - which for a moving
                    # aircraft naturally settles into continuously orbiting
                    # the target instead of ever leveling out, i.e. a
                    # sustained non-zero bank angle that never resolves to
                    # wings-level. Clearing the target here (same "Clear
                    # Target" button the Navigation panel already has)
                    # stops the recomputation/re-engage - the autopilot
                    # keeps flying whatever heading it was last actually
                    # given (wings level, not a hard disengage), instead of
                    # continuing to chase a point already behind it.
                    self._on_clear_target()
        elif self._sut_pattern is not None:
            self._update_sut_pattern_guidance(sample)
        if self._ils_approach_active and sample.altitude_agl_ft <= ILS_APPROACH_DECISION_HEIGHT_AGL_FT:
            # Safety floor - see AutopilotController.fly_ils_approach's
            # docstring: the generic autopilot has no flare/touchdown logic
            # for most aircraft, so this hands control back before it would
            # otherwise fly the glideslope into the runway.
            self._on_ils_approach_requested(False)
            self._route_manager_panel.set_ils_approach_active(False)
            self.statusBar().showMessage(
                f"ILS approach disengaged at {fmt(sample.altitude_agl_ft, 'altitude', 'ft')} AGL - you have control", 8000
            )

    def _on_session_started(self, session_id: int, name: str) -> None:
        self._logging_panel.on_logging_started(session_id, name)
        # Forces at least one fresh emitter_samples row per currently-
        # placed emitter for this new session, even a static one whose
        # state hasn't changed since before Start Logging was clicked -
        # see _last_logged_emitter_state's own comment.
        self._last_logged_emitter_state = {}
        self._last_logged_emitter_time = {}

    def _on_session_ended(self, session_id: int) -> None:
        self._logging_panel.on_logging_stopped()
        self._refresh_sessions()
        # Overrides set_sessions' own "restore whatever was selected
        # before" behavior for this one refresh - see select_session's own
        # docstring for the regression this fixes.
        self._logging_panel.select_session(session_id)

    def _refresh_sessions(self) -> None:
        if not self._db_path.exists():
            self._logging_panel.set_sessions([])
            self._replay_panel.set_sessions([])
            self._log_sessions = []
            return
        conn = database.connect(self._db_path)
        try:
            sessions = database.list_sessions(conn)
        finally:
            conn.close()
        labeled = [(row["id"], f"#{row['id']}  {row['name']}") for row in sessions]
        self._logging_panel.set_sessions(labeled)
        # Same session list feeds Replay's own picker - one query serves
        # both rather than each panel re-fetching the same rows
        # independently. Export PDW dump... offers the same list
        # (_log_sessions).
        self._replay_panel.set_sessions(labeled)
        self._log_sessions = labeled

    def _on_manage_sessions_requested(self) -> None:
        dialog = self._build_manage_sessions_dialog()
        dialog.exec()
        dialog.deleteLater()

    def _build_manage_sessions_dialog(self) -> ManageSessionsDialog:
        """Builds and fully wires (but does not show) the Manage Sessions
        dialog - same split from .exec() as _build_model_assignment_dialog,
        so tests can drive the dialog's own logic (checked_session_ids,
        the delete_*_requested signals) without ever calling the real
        .exec()/QMessageBox.question path, which hangs under offscreen
        testing (see progress/NOTES.md's "Modal QMessageBox/QDialog Hangs
        Under Offscreen Testing" entry)."""
        if not self._db_path.exists():
            sessions_rows = []
        else:
            conn = database.connect(self._db_path)
            try:
                sessions_rows = database.list_sessions(conn)
            finally:
                conn.close()
        items = [
            (
                row["id"],
                f"#{row['id']}  {row['name']}",
                datetime.fromtimestamp(row["started_at"]).strftime("%Y-%m-%d %H:%M:%S"),
            )
            for row in sessions_rows
        ]
        dialog = ManageSessionsDialog(items, self)
        dialog.delete_selected_requested.connect(self._on_delete_sessions_selected)
        dialog.delete_except_latest_requested.connect(self._on_delete_sessions_except_latest)
        return dialog

    def _on_delete_sessions_selected(self, session_ids: list[int]) -> None:
        conn = database.connect(self._db_path)
        try:
            for session_id in session_ids:
                database.delete_session(conn, session_id)
        finally:
            conn.close()
        self._refresh_sessions()

    def _on_delete_sessions_except_latest(self, keep_count: int) -> None:
        conn = database.connect(self._db_path)
        try:
            database.delete_sessions_except_latest(conn, keep_count)
        finally:
            conn.close()
        self._refresh_sessions()

    def _on_export_requested(self, session_id: int, fmt: str, out_path: str) -> None:
        try:
            if fmt == "csv":
                result = exporters.export_csv(self._db_path, session_id, out_path)
            elif fmt == "excel":
                result = exporters.export_excel(self._db_path, session_id, out_path)
            else:
                result = exporters.export_text(self._db_path, session_id, out_path)
        except Exception as exc:  # noqa: BLE001 - surface any export failure to the user
            logger.exception("Export failed (session %s, format %s)", session_id, fmt)
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        # export_* also cover emitter snapshots and a dedicated
        # turn-analysis breakdown (see exporters.py's own header comment
        # for why). Excel folds those into extra sheets of the same file;
        # CSV/text write separate companion files instead, so this message
        # spells out exactly what else was written rather than leaving the
        # user to discover it.
        message = f"Exported {result.primary_count} telemetry samples to:\n{out_path}"
        if fmt == "excel":
            # export_excel gives each emitter its own sheet rather than one
            # shared "Emitters" sheet - see exporters.py's own comment on
            # this.
            if result.emitter_count:
                message += f"\n\n+ {result.emitter_count} emitter snapshots, one sheet per emitter"
            if result.pattern_event_count:
                message += f"\n+ {result.pattern_event_count} pattern start/stop events on the 'Pattern Events' sheet"
            if result.turn_count:
                message += f"\n+ {result.turn_count} turning-moment rows on the 'Turn Analysis' sheet"
        else:
            suffix = Path(out_path).suffix
            for extra_path in result.extra_files:
                if extra_path.endswith(f"_turns{suffix}"):
                    message += f"\n\n+ {result.turn_count} turning-moment rows in a separate file:\n{extra_path}"
                elif extra_path.endswith(f"_patterns{suffix}"):
                    message += f"\n\n+ {result.pattern_event_count} pattern start/stop events in a separate file:\n{extra_path}"
                else:
                    message += f"\n\n+ emitter snapshots in a separate file (one per emitter):\n{extra_path}"
        QMessageBox.information(self, "Export complete", message)

    # -- session replay -------------------------------------------

    def _on_replay_session_load_requested(self, session_id: int) -> None:
        """Fetches session_id's telemetry AND emitter snapshots (read-only
        - never writes a row) and lays both out for playback:
        _replay_samples is the main aircraft's own recorded trajectory,
        _replay_emitter_trajectories is one per emitter that was present
        at the time, so replay shows every emitter that appeared in the
        recording, not just the aircraft - both use "t" = seconds since
        the session's own first *position-bearing* telemetry sample, so
        position 0 always means "the start of that flight" for every
        trajectory alike, and they stay correctly synchronized with each
        other regardless of when each was actually logged in the real
        world.

        A session with no emitter_samples rows at all simply replays the
        main aircraft, nothing missing or broken about it.

        "t" must be measured from the first *position-bearing* row's
        wall_time, not simply rows[0]'s: a row can have no position
        (latitude_deg/longitude_deg can be NULL, e.g. a sample logged in
        the brief window right after Start Logging but before the first
        telemetry packet arrived), and if the very first logged row has no
        position, every kept sample's own "t" would end up shifted
        positive of zero, so evaluating position_sec=0.0 (the very first
        thing _apply_replay_position(0.0) does right after loading) would
        fall *before* the first real sample - interpolation would
        extrapolate backward past it (a negative fraction) instead of
        clamping there. Computing start_time from the first
        already-filtered sample instead means "t"=0 is always exactly the
        first real position, never negative."""
        self._on_replay_stop_requested()
        conn = database.connect(self._db_path)
        try:
            rows = database.fetch_session_samples(conn, session_id)
            emitter_rows = database.fetch_session_emitter_samples(conn, session_id)
        finally:
            conn.close()

        valid_rows = [row for row in rows if row["latitude_deg"] is not None and row["longitude_deg"] is not None]
        # start_time anchors every trajectory's own "t" (aircraft's AND
        # every emitter's) to the same zero point. Prefer the aircraft's
        # own first real position sample (matches every other session's
        # replay), but fall back to the earliest emitter sample when the
        # aircraft has none at all: a session logged with emitters running
        # a pattern but the aircraft's own FlightGear connection never
        # established (or its telemetry never got a position, e.g. still
        # on the runway with GPS not yet valid) should still replay its
        # emitter data rather than being discarded as entirely unreplayable
        # just because the aircraft has nothing to anchor to.
        if valid_rows:
            start_time = valid_rows[0]["wall_time"]
        elif emitter_rows:
            start_time = min(row["wall_time"] for row in emitter_rows)
        else:
            start_time = 0.0
        samples = [
            RecordedSample(
                t=row["wall_time"] - start_time,
                lat=row["latitude_deg"],
                lon=row["longitude_deg"],
                altitude_ft=row["altitude_ft"] or 0.0,
                heading_deg=row["heading_deg"] or 0.0,
                speed_kt=row["groundspeed_kt"] or 0.0,
            )
            for row in valid_rows
        ]

        # Grouped by marker_id, in the order the SQL's own "ORDER BY
        # marker_id, wall_time" already delivers them - deterministic, so
        # the same session always assigns the same emitters to the same
        # (capped) FlightGear ghost slots.
        emitter_trajectories: dict[int, dict] = {}
        for row in emitter_rows:
            entry = emitter_trajectories.setdefault(
                row["marker_id"], {"kind": row["kind"], "name": row["name"], "samples": []}
            )
            entry["samples"].append(RecordedSample(
                t=row["wall_time"] - start_time,
                lat=row["lat"],
                lon=row["lon"],
                altitude_ft=row["altitude_ft"] or 0.0,
                heading_deg=row["heading_deg"] or 0.0,
                speed_kt=row["speed_kt"] or 0.0,
            ))

        if len(samples) < 2 and not emitter_trajectories:
            QMessageBox.warning(
                self, "Replay",
                "That session doesn't have enough recorded position samples to replay "
                "(need at least 2 aircraft samples, or at least one recorded emitter).",
            )
            self._replay_samples = []
            self._replay_emitter_trajectories = {}
            self._replay_duration_sec = 0.0
            self._replay_panel.clear_readout()
            self._map_panel.clear_replay()
            return

        # Fewer than 2 aircraft samples means no aircraft trajectory to
        # replay (see above) - still replay every emitter on its own; no
        # SUT ghost/route/map marker gets shown, only the aircraft-position
        # half of "everything" is unavailable, not all of it.
        self._replay_samples = samples if len(samples) >= 2 else []
        self._replay_emitter_trajectories = emitter_trajectories
        self._replay_duration_sec = max(
            (self._replay_samples[-1].t if self._replay_samples else 0.0),
            max((t["samples"][-1].t for t in emitter_trajectories.values()), default=0.0),
        )
        # Rebuilt fresh each load, always keeping the SUT's own fixed
        # entry - only the first _REPLAY_EMITTER_GHOST_SLOTS-many emitters
        # (by the deterministic order above) get an actual FlightGear
        # ghost slot; every emitter still gets shown on the map regardless
        # (see set_replay_emitters, not slot-limited).
        self._replay_ghost_slots = {_REPLAY_SUT_GHOST_KEY: _REPLAY_GHOST_SLOT}
        self._replay_ghost_slots.update(zip(emitter_trajectories.keys(), _REPLAY_EMITTER_GHOST_SLOTS))
        self._map_panel.set_replay_route([(s.lat, s.lon) for s in self._replay_samples])
        self._animation_toolbar.set_mode("replay", self._replay_panel.selected_session_label())
        self._show_replay_timeline()
        self._animation_toolbar.set_speed_text(f"{self._replay_speed:g}x")
        self._replay_direction = 1
        self._show_replay_state(0.0, False)
        self._apply_replay_position(0.0)
        emitter_note = f"{len(emitter_trajectories)} emitter(s)"
        if not self._replay_samples:
            emitter_note += " (no aircraft position recorded this session - emitters only)"
        if len(emitter_trajectories) > _REPLAY_EMITTER_GHOST_SLOT_COUNT:
            # Every emitter still shows on the 2D map regardless (see
            # _display_replay_position) - only the FlightGear-side 3D ghost
            # is capped, so surface that here rather than leaving a user
            # who placed more emitters than the cap to wonder why some
            # never move in the 3D view.
            emitter_note += f" ({_REPLAY_EMITTER_GHOST_SLOT_COUNT} shown in FlightGear's 3D view, rest map-only)"
        self.statusBar().showMessage(
            f"Loaded replay session #{session_id} - {len(self._replay_samples)} aircraft samples, "
            f"{emitter_note}, {self._replay_duration_sec:.0f}s",
            7000,
        )

    def _display_replay_position(self, position_sec: float) -> tuple[tuple, dict]:
        """Updates the map/panel/transport-bar to show the main aircraft
        AND every replayed emitter's interpolated position at position_sec
        - the "update the UI" half of _apply_replay_position, deliberately
        kept separate from any FlightGear ghost push (see that method, and
        _on_replay_stop_requested which wants position 0 shown here
        without reactivating any ghost it just told FlightGear to park).

        Returns (sut_state, emitter_states) - sut_state is (lat, lon, alt,
        heading, speed_kt), or None if this session has no recorded
        aircraft trajectory (self._replay_samples is empty - an
        emitter-only replay, see _on_replay_session_load_requested);
        emitter_states is {marker_id: (lat, lon, alt, heading, speed_kt)} -
        handed back rather than silently discarded so _apply_replay_
        position doesn't have to interpolate every trajectory a second
        time just to push it to FlightGear too."""
        sut_state = None
        if self._replay_samples:
            sut_state = interpolate_recorded_trajectory(self._replay_samples, position_sec)
            lat, lon, alt, heading, speed_kt = sut_state
            self._map_panel.set_replay_position(lat, lon, heading)
            self._replay_panel.update_readout(lat, lon, alt, heading, speed_kt)
        self._show_replay_state(position_sec, self._replay_playing)

        emitter_states = {}
        emitter_positions = {}
        for marker_id, trajectory in self._replay_emitter_trajectories.items():
            state = interpolate_recorded_trajectory(trajectory["samples"], position_sec)
            emitter_states[marker_id] = state
            emitter_positions[marker_id] = (state[0], state[1], state[3], trajectory["kind"], trajectory["name"])
        self._map_panel.set_replay_emitters(emitter_positions)
        return sut_state, emitter_states

    def _replay_has_data(self) -> bool:
        """True once a session is loaded with something to replay - either
        an aircraft trajectory, or at least one emitter trajectory (a
        session logged with no aircraft position at all but real recorded
        emitters is still fully replayable, since the emitters themselves
        are perfectly good data). Every replay control (Play/seek/skip/the
        Drive-FlightGear toggle/the actual tick) gates on this, not on
        self._replay_samples alone, so an emitter-only session is fully
        controllable, not just displayed at position 0 and then stuck."""
        return bool(self._replay_samples or self._replay_emitter_trajectories)

    def _apply_replay_position(self, position_sec: float) -> None:
        """The one place that actually moves the replay playhead - updates
        the display (_display_replay_position) and, if enabled and
        connected, pushes every current ghost (the main aircraft's own
        plus every replayed emitter's, up to _REPLAY_EMITTER_GHOST_SLOTS
        of the latter) to FlightGear. Called from the playback timer, from
        a manual scrub/skip, and once right after a session loads (so the
        map/panel show something before Play is ever pressed)."""
        if not self._replay_has_data():
            return
        self._replay_position_sec = max(0.0, min(position_sec, self._replay_duration_sec))
        sut_state, emitter_states = self._display_replay_position(self._replay_position_sec)
        if sut_state is not None:
            lat, lon, alt, heading, _speed_kt = sut_state
            self._push_replay_ghost(_REPLAY_SUT_GHOST_KEY, lat, lon, alt, heading)
        for marker_id, (e_lat, e_lon, e_alt, e_heading, _e_speed) in emitter_states.items():
            self._push_replay_ghost(marker_id, e_lat, e_lon, e_alt, e_heading)

    def _push_replay_ghost(self, key, lat: float, lon: float, altitude_ft: float, heading_deg: float) -> None:
        """Pushes one replay ghost's position to FlightGear - key is
        either _REPLAY_SUT_GHOST_KEY (the main aircraft's own replay) or
        an emitter's real marker_id. No-ops quietly if replay isn't set to
        drive FlightGear, nothing's connected, or key has no assigned slot
        (an emitter beyond the reserved-slot cap - still shown on the map,
        just never pushed to FlightGear - see _REPLAY_EMITTER_GHOST_SLOTS'
        own comment)."""
        if not (self._replay_drive_flightgear and self._autopilot is not None):
            return
        slot = self._replay_ghost_slots.get(key)
        if slot is None:
            return
        self._autopilot.set_airborne_emitter_position(slot, lat, lon, altitude_ft, heading_deg)
        self._replay_active_ghosts.add(key)

    def _deactivate_replay_ghosts(self) -> None:
        """Tells FlightGear to park every currently-active replay ghost
        (the main aircraft's own plus any replayed emitters) back at 0,0 -
        only actually drops a key from _replay_active_ghosts once its
        clear is really sent.

        If self._autopilot is None (not connected), the whole method
        no-ops rather than clearing the flag anyway: with no connection
        the clear_airborne_emitter call can't be sent, so FlightGear's own
        slot is never actually told to park, and _replay_active_ghosts
        must keep the key so a later reconnect has something to catch up
        on. _on_autopilot_connected's own resync loop only covers real
        registered emitters (self._airborne_emitter_state), which never
        contains a replay ghost, so leaving the key set here is what lets
        _on_autopilot_connected's own replay resync finish the job once a
        connection exists again."""
        if self._autopilot is None:
            return
        for key in list(self._replay_active_ghosts):
            slot = self._replay_ghost_slots.get(key)
            # Discard only alongside an actual clear send. A key with no
            # current slot isn't reachable via today's call graph, since a
            # reload always deactivates against the old _replay_ghost_slots
            # before rebuilding it - but the whole point of this function
            # is not to rely on "not reachable today" (see its own
            # docstring).
            if slot is not None:
                self._autopilot.clear_airborne_emitter(slot)
                self._replay_active_ghosts.discard(key)

    def _on_replay_play_requested(self) -> None:
        if not self._replay_has_data():
            return
        # Resume from the end is a no-op otherwise (tick would immediately
        # see position >= duration and re-pause) - restart from the
        # beginning instead, since "play" after reaching the end reads as
        # "play it again", not "do nothing".
        if self._replay_direction > 0 and self._replay_position_sec >= self._replay_duration_sec:
            self._replay_position_sec = 0.0
        elif self._replay_direction < 0 and self._replay_position_sec <= 0.0:
            self._replay_position_sec = self._replay_duration_sec
        self._replay_playing = True
        self._replay_last_tick_time = time.monotonic()
        self._replay_timer.start()
        # Reflects the Play/Pause button flipping immediately, rather than
        # waiting for the first tick (up to _REPLAY_TICK_INTERVAL_MS later)
        # to get around to it.
        self._show_replay_state(self._replay_position_sec, True)

    def _on_replay_pause_requested(self) -> None:
        self._replay_playing = False
        self._replay_timer.stop()
        if self._replay_has_data():
            self._show_replay_state(self._replay_position_sec, False)

    def _on_replay_stop_requested(self) -> None:
        """Stop, unlike Pause, means "get out of replay mode entirely" -
        previously this reset the playhead to 0 and redrew the replay
        route/SUT/emitters there (_display_replay_position(0.0)), which
        left them sitting on the map indefinitely afterward since nothing
        else ever cleared them. That's real stale data mixed in with
        whatever the live session draws next - fixed by actually clearing
        the replay overlay (map_panel.clear_replay(), already used
        elsewhere for a load that fails) instead of just moving it to the
        start."""
        self._replay_playing = False
        self._replay_timer.stop()
        self._deactivate_replay_ghosts()
        self._replay_position_sec = 0.0
        self._map_panel.clear_replay()
        self._leave_replay_mode()

    def _show_replay_state(self, position_sec: float, playing: bool) -> None:
        """Shows the replay position and play state on the animation
        toolbar. Does nothing in live mode: a loaded recording can still be
        redrawn after Exit Replay (for example by the Replay panel's "drive
        FlightGear" checkbox), and that mustn't overwrite the live clock
        and Play/Pause button."""
        if self._animation_toolbar.mode() != "replay":
            return
        self._timeline_panel.view.set_cursor(position_sec)
        self._animation_toolbar.set_replay_position(position_sec, self._replay_duration_sec)
        self._animation_toolbar.set_playing(playing)

    def _leave_replay_mode(self) -> None:
        """Back to live controls after Exit Replay/Stop: the toolbar shows
        the live speed, play state and clock again."""
        self._animation_toolbar.set_mode("live")
        self._animation_toolbar.set_playing(self._live_playing)
        self._animation_toolbar.set_speed_text(_format_speed(self._scenario_clock.rate))
        # The live rows are pushed again on the next tick.
        self._timeline_shown_revision = -1
        self._on_clock_display_tick()

    def _on_replay_seek_requested(self, fraction: float) -> None:
        if not self._replay_has_data():
            return
        self._apply_replay_position(fraction * self._replay_duration_sec)

    def _on_replay_skip_requested(self, delta_sec: float) -> None:
        """Step back/forward a fixed increment (the animation toolbar's
        -10s/+10s buttons) - a plain relative seek from the current position,
        clamped the same way any other seek is inside _apply_replay_position."""
        if not self._replay_has_data():
            return
        self._apply_replay_position(self._replay_position_sec + delta_sec)

    def _on_replay_speed_changed(self, multiplier: float) -> None:
        self._replay_speed = multiplier

    def _on_replay_drive_flightgear_toggled(self, enabled: bool) -> None:
        self._replay_drive_flightgear = enabled
        if not enabled:
            self._deactivate_replay_ghosts()
        elif self._replay_has_data():
            # Re-checking this while paused must push the current position
            # right away rather than just flipping the flag and waiting
            # for the next tick/seek: the checkbox itself (and its own
            # tooltip, promising this "shows the replayed flight... inside
            # FlightGear's own 3D view") looks on immediately, so nothing
            # reappearing in FlightGear until Play or a scrub happens to
            # fire would make its state dishonest. Re-pushing here keeps
            # the checkbox's state honest the instant it's toggled.
            self._apply_replay_position(self._replay_position_sec)

    def _on_replay_tick(self) -> None:
        if not self._replay_playing or not self._replay_has_data():
            return
        now = time.monotonic()
        # Clamped defensively (same reasoning as flightcore_emitters.nas's
        # own per-frame dt clamp): AutopilotController.stop() blocks the
        # GUI thread for up to 2s (QThread.wait(2000)), during which this
        # QTimer can't fire; disconnecting while playing at a high speed
        # multiplier would otherwise let one post-block tick jump the
        # replay position (and anything pushed to FlightGear from it)
        # forward by many simulated seconds in a single frame instead of
        # advancing smoothly. Capped at 1 real second regardless of cause -
        # a GUI-thread stall, the OS deprioritizing the process, a laptop
        # sleep/wake, anything.
        real_elapsed = min(now - self._replay_last_tick_time, 1.0)
        self._replay_last_tick_time = now
        new_position = self._replay_position_sec + real_elapsed * self._replay_speed * self._replay_direction
        if self._replay_direction > 0 and new_position >= self._replay_duration_sec:
            self._apply_replay_position(self._replay_duration_sec)
            self._on_replay_pause_requested()
            self.statusBar().showMessage("Replay finished", 4000)
            return
        if self._replay_direction < 0 and new_position <= 0.0:
            self._apply_replay_position(0.0)
            self._on_replay_pause_requested()
            self.statusBar().showMessage("Reached the start of the recording", 4000)
            return
        self._apply_replay_position(new_position)

    # -- scenario time: animation toolbar, clocks, stop time -------------------

    def _on_toolbar_play(self) -> None:
        if self._animation_toolbar.mode() == "replay":
            self._replay_direction = 1
            self._on_replay_play_requested()
        else:
            self._set_live_playing(True)

    def _on_toolbar_reverse(self) -> None:
        self._replay_direction = -1
        self._on_replay_play_requested()

    def _on_toolbar_pause(self) -> None:
        if self._animation_toolbar.mode() == "replay":
            self._on_replay_pause_requested()
        else:
            self._set_live_playing(False)

    def _on_toolbar_reset(self) -> None:
        if self._animation_toolbar.mode() == "replay":
            self._on_replay_pause_requested()
            self._apply_replay_position(0.0)
            self._show_replay_state(0.0, False)
        else:
            self.reset_to_start()

    def _on_toolbar_speed(self, direction: int) -> None:
        if self._animation_toolbar.mode() == "replay":
            index = min(range(len(REPLAY_SPEEDS)), key=lambda i: abs(REPLAY_SPEEDS[i] - self._replay_speed))
            index = max(0, min(len(REPLAY_SPEEDS) - 1, index + direction))
            self._on_replay_speed_changed(REPLAY_SPEEDS[index])
            self._animation_toolbar.set_speed_text(f"{REPLAY_SPEEDS[index]:g}x")
        else:
            self._change_sim_speed(direction)

    def _set_live_playing(self, playing: bool, send: bool = True) -> None:
        """Play or pause the live scenario: FlightGear (when send and
        connected), both clocks and the toolbar together. send=False is
        for adopting a state FlightGear reported (_on_fg_time_property)."""
        if send:
            if self._autopilot is not None:
                self._autopilot.set_paused(not playing)
            self._last_local_time_control = time.monotonic()
        self._live_playing = playing
        self._scenario_clock.set_paused(not playing)
        self._sim_elapsed_clock.set_paused(not playing)
        if self._animation_toolbar.mode() == "live":
            self._animation_toolbar.set_playing(playing)
        if playing and self._sut_pattern is not None and self._sut_pattern.get("awaiting_start"):
            # Start Pattern (or Play) after a pattern teleport.
            self._start_teleported_pattern()
        elif playing and self._scenario_start_armed:
            # The first play at the start (Start Scenario, Play, or
            # FlightGear reporting it was un-paused) starts the scenario.
            self._scenario_start_armed = False
            self._animation_toolbar.set_start_scenario_visible(False)
            # Planned emitters start flying their routes now.
            self._plan_start_sim = self._sim_elapsed_clock.now()
            self._begin_scenario_route()
            self._refresh_scenario_route_map()

    def _change_sim_speed(self, direction: int) -> None:
        """Faster/Slower: the next of 1x, 2x, 4x, 8x (stops at either end)."""
        speed = next_speed(self._sim_speed, direction)
        if speed == self._sim_speed:
            return
        if self._autopilot is not None:
            self._autopilot.set_sim_speed(speed)
        self._last_local_time_control = time.monotonic()
        self._apply_sim_rate(speed)

    def _apply_sim_rate(self, rate: float) -> None:
        """Adopts a simulation rate. Both clocks run at the real rate (so
        they match FlightGear even at 16x or 0.5x, set with its a/A keys),
        and the label shows it. _sim_speed, which Faster/Slower step from
        and connect sends, is snapped to the nearest of SPEED_STEPS (ties
        to the lower step) so it is always a value set_sim_speed accepts."""
        self._sim_speed = min(SPEED_STEPS, key=lambda step: (abs(step - rate), step))
        self._scenario_clock.set_rate(rate)
        self._sim_elapsed_clock.set_rate(rate)
        if self._animation_toolbar.mode() == "live":
            self._animation_toolbar.set_speed_text(_format_speed(rate))

    def reset_to_start(self) -> None:
        """Reset to Start (spec section 5): SUT back to the start position
        and the clock to the start time, paused (_apply_scenario_start);
        every airborne emitter flying a route or pattern back at its path's
        start; the stop time active again."""
        if self._scenario_info is None:
            return
        self.stop_pdw_stream()
        self._apply_scenario_start()
        # Spec section 5: Reset to Start clears the Timeline.
        self._timeline_model.clear()
        now = self._sim_elapsed_clock.now()
        for marker_id, state in self._airborne_emitter_state.items():
            if state.get("plan") is not None:
                # Back on its planned route (at its start, since
                # _apply_scenario_start cleared _plan_start_sim), whatever
                # live command it was given.
                state.update(live_override=False, segments=None)
                form = self._planned_route_form_for(marker_id)
                if form is not None:
                    form.set_live_override(False)
                continue
            if not state.get("segments"):
                continue
            if state.get("pattern_kind_label"):
                # A pattern re-runs from its start: close the run in
                # progress in the pattern log, then open the new one.
                for event in (("stopped",) if state.get("pattern_running") else ()) + ("started",):
                    self._logger.log_pattern_event(
                        time.time(), marker_id, self._marker_name(marker_id),
                        state["pattern_kind_label"], state.get("pattern_dims_text"), event,
                    )
                state["pattern_running"] = True
            state.update(
                path_start_time=now, route_index=0,
                speed_kt=state.get("route_speed_kt", state["speed_kt"]),
                lat=state["path_start_lat"], lon=state["path_start_lon"],
                heading_deg=state["path_start_heading_deg"],
            )
        self._last_local_time_control = time.monotonic()

    def _on_clock_display_tick(self) -> None:
        """4 Hz: shows the live scenario UTC on the toolbar and pauses at
        the stop time. Replay mode shows its own position instead."""
        if self._animation_toolbar.mode() != "live":
            return
        info = self._scenario_info
        if info is None:
            self._animation_toolbar.set_clock_text("No scenario")
            self._refresh_timeline(None)
            return
        now = self._scenario_clock.now_utc()
        self._animation_toolbar.set_clock_text(format_utc(now))
        self._refresh_timeline(now)
        if self._live_playing and self._stop_time_enabled and now >= info.stop_utc:
            self._set_live_playing(False)
            self._stop_time_bar.show_ended(info.stop_utc)

    def _on_stop_time_extend(self) -> None:
        self._scenario_info = replace(self._scenario_info, stop_utc=self._scenario_info.stop_utc + timedelta(hours=1))
        self._refresh_scenario_window()
        self._set_scenario_modified(True)
        # Offline there is no FlightGear to resume, and the clocks must
        # stay stopped (ruling 24).
        if self._autopilot is not None:
            self._set_live_playing(True)

    def _on_stop_time_keep_flying(self) -> None:
        self._stop_time_enabled = False
        if self._autopilot is not None:
            self._set_live_playing(True)

    def _on_fg_time_property(self, path: str, value: str) -> None:
        """Polled /sim/time/gmt, /sim/freeze/master and /sim/speed-up. Replies
        arriving within _TIME_CONTROL_SETTLE_SEC of a local Play, Pause,
        speed change or Reset may predate it and are ignored (ruling 23;
        a stale GMT would drag the clock back after Reset). Otherwise the
        clock adopts FlightGear's time (ScenarioClock ignores differences
        within 2 s) and a pause or speed change made inside FlightGear
        (its P or a/A keys) is shown on the toolbar."""
        if self._scenario_info is None:
            return
        if time.monotonic() - self._last_local_time_control < _TIME_CONTROL_SETTLE_SEC:
            return
        if path == FG_GMT_PATH:
            fg_utc = parse_fg_gmt(value)
            if fg_utc is None:
                return
            # FlightGear's clock may run at noon while the scenario clock
            # keeps the scenario's own time; take the offset off first.
            fg_as_scenario_utc = fg_utc - self._fg_clock_offset
            scenario_utc = self._scenario_clock.now_utc()
            if (time.monotonic() < self._fg_clock_guard_until and self._autopilot is not None
                    and abs((fg_as_scenario_utc - scenario_utc).total_seconds()) > _FG_CLOCK_GUARD_TOLERANCE_SEC):
                # FlightGear's startup clock reset (see _FG_CLOCK_GUARD_SEC):
                # send the scenario time (plus the noon offset) again
                # instead of adopting it.
                self._autopilot.set_utc_time(scenario_utc + self._fg_clock_offset)
                self._last_local_time_control = time.monotonic()
                return
            self._scenario_clock.sync_from_flightgear(fg_as_scenario_utc)
            return
        if path == FULL_FREEZE_PATH:
            paused = value.strip().lower() in ("1", "true")
            if paused == self._live_playing:
                self._set_live_playing(not paused, send=False)
        elif path == SPEED_UP_PATH:
            try:
                rate = float(value)
            except ValueError:
                return
            if rate > 0 and abs(rate - self._sim_speed) > 0.01:
                self._apply_sim_rate(rate)

    def _on_error(self, message: str) -> None:
        logger.error(message)
        self.statusBar().showMessage(message, 8000)

    # -- autopilot commands ---------------------------------------------------

    def _on_heading_apply(self, mode_value: str, target_path: str | None, target_value: float) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_axis_mode(HEADING_LOCK_PATH, mode_value, target_path, target_value)
        if mode_value and target_path == HEADING_BUG_PATH:
            # Also attempt the KAP 140-specific engage sequence - harmless
            # on aircraft without one, needed on aircraft that do (the
            # generic lock above may not be read by their autopilot at all).
            # Only for the two modes that actually use a heading value
            # (Heading Bug / True Heading) - Wings Level/NAV1 CDI have no
            # meaningful heading number to hand it.
            self._autopilot.engage_kap140_heading(target_value)

    def _on_altitude_apply(self, mode_value: str, target_path: str | None, target_value: float) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_axis_mode(ALTITUDE_LOCK_PATH, mode_value, target_path, target_value)
        if mode_value and target_path == TARGET_ALTITUDE_PATH:
            # Only for Altitude Hold specifically - that's the one KAP 140
            # ALT mode corresponds to; the other altitude-axis modes
            # (vertical speed, pitch, FPA, AGL, glideslope) don't map onto
            # a single KAP 140 mode the same way.
            self._autopilot.engage_kap140_altitude(target_value)

    # -- autopilot live state ---------------------------------------------------

    def _on_autopilot_connection_lost(self) -> None:
        """AutopilotController.connection_lost: FlightGear closed the telnet
        connection (it exited, or dropped FlightCore). Disconnects, so the
        1 Hz state poll stops sending into a dead connection (before this,
        every poll logged six errors per second until FlightCore closed).
        Ignored when it comes from a controller that has already been
        replaced (a reconnect in between)."""
        if self._autopilot is None or self.sender() is not self._autopilot:
            return
        self._disconnect()
        self.statusBar().showMessage(
            "FlightGear closed the connection - disconnected. Connect again once FlightGear is running.", 15000)

    def _send_fg_frame_cap(self) -> None:
        """Caps FlightGear's frame rate at FRAME_CAP_SHOWN_HZ while its tab
        is on screen and FRAME_CAP_HIDDEN_HZ otherwise, so it leaves the GPU
        to the 3D View (see the constants' comment in flightgear_launcher).
        Called when the FlightGear dock is shown or hidden and on every
        telnet connect; does nothing while not connected."""
        if self._autopilot is None:
            return
        shown = self._flightgear_dock.isVisible() and not self._flightgear_dock.visibleRegion().isEmpty()
        self._autopilot.set_property("/sim/frame-rate-throttle-hz", FRAME_CAP_SHOWN_HZ if shown else FRAME_CAP_HIDDEN_HZ)

    def _on_autopilot_connected(self) -> None:
        logger.info("FlightGear telnet connected")
        self._update_connection_controls(connected=True, telnet_up=True)
        self.statusBar().showMessage("Autopilot telnet connected", 5000)
        # FlightGear runs at the speed the toolbar shows.
        self._autopilot.set_sim_speed(self._sim_speed)
        self._send_fg_frame_cap()
        self._ap_poll_timer.start()
        # Unlimited fuel is the app's default from here on, resent on
        # every connect (not only when the checkbox is toggled): a
        # manual uncheck made while disconnected, or FlightGear's own
        # fuel state after a relaunch, is overridden back to on the
        # moment a connection comes up - the same "resync, don't merely
        # remember" rule the airborne-emitter/replay/route resync just
        # below already follows. The user can still uncheck it manually
        # in between connects - this only changes the default at connect
        # time, not the existing manual control.
        self._autopilot.set_unlimited_fuel(True)
        self._environment_panel.set_unlimited_fuel_checked(True)
        # Airborne emitters registered (or moved) while disconnected must
        # be pushed to FlightGear once a connection exists, since
        # _on_airborne_emitter_tick only pushes emitters with speed_kt > 0
        # - a stationary one placed offline would otherwise silently never
        # reach FlightGear even after connecting later. Push every
        # currently-registered emitter's real position here, once, right
        # as the connection comes up - covers both moving and parked
        # emitters.
        for state in self._airborne_emitter_state.values():
            # Also resends this emitter's real bank/pitch on reconnect, not
            # just position/heading - a real value stuck at the telnet
            # default of 0.0 here would contradict an emitter that's
            # genuinely mid-turn or mid-climb the instant the connection
            # comes back up.
            self._autopilot.set_airborne_emitter_position(
                state["slot"], state["lat"], state["lon"], state["altitude_ft"], state["heading_deg"],
                roll_deg=state.get("bank_deg", 0.0), pitch_deg=state.get("pitch_deg", 0.0),
            )
        # Same resync for placed objects (Static/Marine/Ship): push every
        # assigned marker's placement, then park every slot (of every
        # kind's pool) that no marker currently owns. Parking by what is
        # actually in use, not by a remembered "pending" set, also covers
        # a clear lost on a dead link and stale objects left in a
        # still-running FlightGear after a FlightCore restart.
        for marker in self._marker_store.load_all():
            if marker.id in self._placed_slot_by_marker_id:
                self._push_placed_object(marker)
        in_use = set(self._placed_slot_by_marker_id.values())
        for kind_key in PLACED_KIND_KEYS:
            for slot in range(PLACED_OBJECT_SLOTS_PER_KIND):
                if (kind_key, slot) not in in_use:
                    self._autopilot.clear_placed_object(kind_key, slot)
        # Same resync, for session replay's ghosts: none of them appear in
        # self._airborne_emitter_state, so the resync loop above never
        # touches any of them - left wanting to be shown (or wanting to be
        # cleared) while disconnected, they'd otherwise stay exactly as
        # FlightGear last had them, forever, with nothing left to correct
        # it. Resolve every ghost to the current desired state here: still
        # wanted -> resend the current position (_apply_replay_position
        # pushes every tracked ghost, not just one, so this covers all of
        # them in one call); not wanted (toggle turned off, or nothing to
        # send in the first place) -> _deactivate_replay_ghosts (a no-op
        # for anything already correctly cleared).
        if self._replay_has_data():
            if self._replay_drive_flightgear:
                self._apply_replay_position(self._replay_position_sec)
            else:
                self._deactivate_replay_ghosts()
        # Same resync, for the active Fly To target: a waypoint added
        # while disconnected (or while a since-broken autopilot connection
        # was silently unhealthy - the UDP telemetry receiver and the
        # autopilot's own telnet connection are independent, so one
        # working is not proof the other did) sets self._active_target and
        # draws the map's target line regardless of connection state, but
        # _set_active_target's engage call requires self._autopilot to
        # already be non-None - so it's silently skipped, and nothing else
        # retries the one-shot route-manager push (_on_sample's periodic
        # re-engage only re-sends the heading-bug value, not the initial
        # route-manager-input/set_route_active calls). Re-running that
        # whole sequence here means (re)connecting is what actually gets a
        # target that was set while disconnected moving for the first
        # time, instead of it sitting there permanently inert with only a
        # stale-looking line on the map to show for it.
        if self._active_target is not None:
            tgt_lat, tgt_lon, tgt_name, _tgt_marker_id = self._active_target
            self._on_add_marker_to_route(tgt_lat, tgt_lon, tgt_name)
            self._autopilot.set_route_active(True)
            self._route_manager_panel.set_route_active_ui(True)
            if self._last_aircraft_position is not None:
                bearing = initial_bearing_deg(*self._last_aircraft_position, tgt_lat, tgt_lon)
                self._engage_fly_to_heading(bearing)

        # The Nasal script (fgcore/protocol/flightcore_emitters.nas) is a
        # manual, per-machine, one-time install (see INSTALL.md Step 7);
        # nothing here fails loudly when it's missing since a plain telnet
        # `set` against ai/models/flightcore-emitter[N]/... "succeeds"
        # whether or not anything is actually listening on the FlightGear
        # side - an emitter just silently never appears in the 3D world
        # while still rendering fine on FlightCore's own map. Checking for
        # it here (once per connect) surfaces that gap immediately instead
        # of it only being discovered when an emitter doesn't show up.
        self._autopilot.get_property(_EMITTER_SCRIPT_CHECK_PATH)
        self._autopilot.get_property(_EMITTER_SCRIPT_SLOT_COUNT_PATH)
        self._placed_script_reports_slots = None
        self._placed_slots_unknown_warned = False
        self._autopilot.get_property(_EMITTER_SCRIPT_PLACED_SLOTS_PATH)
        for key in PLACED_KIND_KEYS:
            self._autopilot.get_property(_EMITTER_SCRIPT_PLACED_PATH_FMT.format(key=key))

        if self._pending_engine_start_check:
            self._pending_engine_start_check = False
            # Delayed, not checked immediately - a genuinely-starting
            # aircraft's own Nasal checklist logic can take a few real
            # seconds to spin the engine up even when everything works, so
            # an immediate check would misreport a normal start as failed.
            QTimer.singleShot(_ENGINE_START_CHECK_DELAY_MS, self._check_engine_auto_start)
        if self._scenario_start_pending:
            self._apply_scenario_start()

    def _check_engine_auto_start(self) -> None:
        if self._autopilot is not None:
            self._autopilot.get_property(_ENGINE_RUNNING_CHECK_PATH)

    def _poll_autopilot_state(self) -> None:
        if self._autopilot is None:
            return
        for path in AP_LIVE_POLL_PATHS:
            self._autopilot.get_property(path)
        for path in (FG_GMT_PATH, FULL_FREEZE_PATH, SPEED_UP_PATH):
            self._autopilot.get_property(path)
        # Refreshed here (1Hz, telnet-driven) rather than only inside
        # _on_sample, specifically so SUT's own "Data Age" keeps ticking up
        # and visibly shows a real stall if UDP telemetry stops arriving -
        # computing it only inside _on_sample would make it always read ~0
        # (you just received a sample, by definition, whenever that code
        # runs), which would defeat the entire point of a staleness
        # readout.
        self._refresh_sut_latency_display()

    def _refresh_sut_latency_display(self) -> None:
        data_age_ms = (
            (time.time() - self._last_sut_sample_received_at) * 1000.0
            if self._last_sut_sample_received_at is not None else None
        )
        self._telemetry_panel.update_latency(
            self._sut_packet_interval_ms, data_age_ms, self._last_ap_command_rtt_ms,
        )

    def _on_command_timed(self, label: str, elapsed_sec: float) -> None:
        """Real per-command telnet round-trip time (AutopilotController.
        command_timed - wraps the actual socket call, see that signal's
        own emit-site docstring), routed to show live per-command latency
        for emitters and the SUT separately. Routes an airborne-emitter
        position push to that specific emitter's own state (for the
        Emitters panel's Update RTT/Data Age columns); every other command
        (heading bug, speed/altitude hold, KAP140, the 1Hz state poll)
        updates one shared "last autopilot command RTT" number for the SUT
        side, since unlike emitters there's no single "the" SUT command to
        track individually."""
        elapsed_ms = elapsed_sec * 1000.0
        if label.startswith("airborne_emitter_set:"):
            slot = int(label.rsplit(":", 1)[1])
            marker_id = self._airborne_slot_to_marker_id.get(slot)
            state = self._airborne_emitter_state.get(marker_id) if marker_id is not None else None
            if state is not None:
                state["last_update_rtt_ms"] = elapsed_ms
                state["last_update_wall_time"] = time.time()
        else:
            self._last_ap_command_rtt_ms = elapsed_ms

    def _on_autopilot_property_result(self, label: str, value: object) -> None:
        if label.startswith("ls:"):
            if isinstance(value, list):
                self._property_tree_panel.apply_children(label[len("ls:") :], value)
            return
        if not label.startswith("get:") or not isinstance(value, str):
            return
        path = label[len("get:") :]
        if path == _EMITTER_SCRIPT_CHECK_PATH:
            self._on_emitter_script_check_result(value)
            return
        if path == _EMITTER_SCRIPT_SLOT_COUNT_PATH:
            self._on_emitter_script_slot_count_result(value)
            return
        if path == _EMITTER_SCRIPT_PLACED_SLOTS_PATH:
            self._on_emitter_script_placed_slots_result(value)
            return
        for key in PLACED_KIND_KEYS:
            if path == _EMITTER_SCRIPT_PLACED_PATH_FMT.format(key=key):
                self._on_emitter_script_placed_path_result(key, value)
                return
        if path == _ENGINE_RUNNING_CHECK_PATH:
            self._on_engine_start_check_result(value)
            return
        if path in (FG_GMT_PATH, FULL_FREEZE_PATH, SPEED_UP_PATH):
            self._on_fg_time_property(path, value)
            return
        self._autopilot_panel.apply_live_value(path, value)
        self._autopilot_panel.apply_custom_result(path, value)
        self._route_manager_panel.apply_result(path, value)

    def _on_emitter_script_check_result(self, value: str) -> None:
        """See _EMITTER_SCRIPT_CHECK_PATH's own comment and
        _on_autopilot_connected's call site - warns once per connect if
        the FlightGear-side Nasal script clearly isn't loaded, instead of
        an airborne emitter just silently never appearing in FlightGear's
        3D world. Deliberately only warns on failure - a working script is
        the expected, unremarkable case and doesn't need its own message,
        same as "Autopilot telnet connected" already covers the happy
        path. Checks "is this parseable as the bool-ish value
        flightcore_init_emitters() always sets" rather than matching a
        specific FlightGear error string, since that wording isn't stable
        across versions - any reply that ISN'T one of those means nothing
        is actually behind that property, which is all that matters here."""
        if value.strip().lower() not in ("0", "1", "0.0", "1.0", "false", "true"):
            self.statusBar().showMessage(
                "Airborne emitter script not detected on this FlightGear session - emitters will show "
                "on the map but won't appear in FlightGear itself. See Emitters panel -> "
                "Install Emitter Control Script (then restart FlightGear).",
                15000,
            )

    def _on_engine_start_check_result(self, value: str) -> None:
        """See _ENGINE_RUNNING_CHECK_PATH's own comment - fires once,
        _ENGINE_START_CHECK_DELAY_MS after a connect that followed a
        launch with "Auto Start Engine(s)" checked. Deliberately only
        warns on failure, same reasoning as _on_emitter_script_check_
        result: a genuinely-started engine is the unremarkable expected
        case. FlightGear's telnet reads back a bool property as "true"/
        "false" (not "0"/"1" like the emitter script's own custom
        property), so this checks that specific spelling rather than
        reusing _on_emitter_script_check_result's parsing."""
        if value.strip().lower() == "false":
            self.statusBar().showMessage(
                "Engine did not auto-start - this aircraft's own startup logic may not honor the "
                "auto-start preset (common for checklist-gated aircraft). Start it manually if needed.",
                15000,
            )

    def _on_emitter_script_slot_count_result(self, value: str) -> None:
        """See _EMITTER_SCRIPT_SLOT_COUNT_PATH's own comment - warns when
        an OLDER copy of the script (fewer slots than this repo's current
        AIRBORNE_EMITTER_SLOT_COUNT) is what's actually installed, a
        different failure mode than "not installed at all"
        (_on_emitter_script_check_result already covers that one; this
        property simply won't exist either in that case, and a value that
        doesn't parse as an int here is silently ignored rather than
        double-warning about the same root cause)."""
        try:
            installed_slot_count = int(float(value.strip()))
        except ValueError:
            return
        if installed_slot_count < AIRBORNE_EMITTER_SLOT_COUNT:
            self.statusBar().showMessage(
                f"Installed emitter script is out of date (supports {installed_slot_count} slots, "
                f"this version needs {AIRBORNE_EMITTER_SLOT_COUNT}) - emitters beyond slot "
                f"{installed_slot_count} won't appear in FlightGear. See Emitters panel -> "
                "Install Emitter Control Script again (then restart FlightGear).",
                15000,
            )

    def _on_emitter_script_placed_slots_result(self, value: str) -> None:
        """See _EMITTER_SCRIPT_PLACED_SLOTS_PATH's own comment - warns when
        the installed script doesn't report any placed-object slots (the
        reply doesn't parse as an int), i.e. it predates Static/Marine/
        Ship models. Records the outcome so the per-kind path replies,
        which the telnet link delivers after this one, only compare paths
        against a script that reports them at all."""
        try:
            int(float(value.strip()))
            self._placed_script_reports_slots = True
            return
        except ValueError:
            self._placed_script_reports_slots = False
        self.statusBar().showMessage(
            "Installed emitter script predates placed objects - Static/Marine/Ship models won't appear "
            "in FlightGear. See Emitters panel -> Install Emitter Control Script again (then restart "
            "FlightGear).",
            15000,
        )

    def _installed_placed_model_path(self, key: str) -> str:
        """The model path the install step would template for this pool
        key right now (its Platform Profile's model_path), normalised the
        way render_emitter_script writes it (backslashes become slashes)
        so it compares equal to what the script reports back."""
        kind = next(k for k, v in _PLACED_KIND_KEYS_BY_MARKER_KIND.items() if v == key)
        return self._platform_profile_store.get(kind).model_path.replace("\\", "/")

    def _on_emitter_script_placed_path_result(self, key: str, value: str) -> None:
        """Compares the model path the installed script reports for this
        pool key with the one the Platform Library would install now, and
        warns on a mismatch (the model changed since the last install). A
        reply for a script that predates placed objects (no such property)
        is skipped - _on_emitter_script_placed_slots_result already warns
        about that."""
        if self._placed_script_reports_slots is None:
            # The slot-count reply never arrived (the query failed or timed
            # out), so there's no way to know whether this script reports
            # model paths at all. Say so once instead of skipping silently.
            if not self._placed_slots_unknown_warned:
                self._placed_slots_unknown_warned = True
                self.statusBar().showMessage(
                    "Couldn't check the installed emitter script's Static/Marine/Ship models (FlightGear didn't "
                    "answer the slot query) - model mismatch warnings are off until the next connect.",
                    15000,
                )
            return
        if self._placed_script_reports_slots is False:
            return
        reported = value.strip().strip('"')
        expected = self._installed_placed_model_path(key)
        if reported != expected:
            self.statusBar().showMessage(
                f"The {key} model in the installed emitter script ('{reported or 'none'}') differs from the "
                f"Platform Library's ('{expected or 'none'}') - reinstall the script (Emitters panel -> "
                "Install Emitter Control Script) and restart FlightGear to see the change.",
                15000,
            )

    # -- route manager ------------------------------------------------------------

    def _on_route_departure_set(self, airport: str, runway: str) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_property(ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH, airport)
        if runway:
            self._autopilot.set_property(ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH, runway)

    def _on_route_destination_set(self, airport: str, runway: str) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_property(ROUTE_MANAGER_DESTINATION_AIRPORT_PATH, airport)
        if runway:
            self._autopilot.set_property(ROUTE_MANAGER_DESTINATION_RUNWAY_PATH, runway)
        coords = self._lookup_airport_coords(airport)
        if coords is not None:
            self._set_active_target(coords[0], coords[1], airport.strip().upper())
        else:
            self.statusBar().showMessage(
                f"Destination {airport} set on FlightGear's route manager, but it isn't in the bundled "
                "airport list - Navigation panel can't track progress toward it.",
                8000,
            )

    def _on_route_cruise_set(self, speed_kt: float, altitude_ft: float) -> None:
        if self._autopilot is None:
            return
        self._autopilot.set_property(ROUTE_MANAGER_CRUISE_SPEED_PATH, speed_kt)
        self._autopilot.set_property(ROUTE_MANAGER_CRUISE_ALTITUDE_PATH, altitude_ft)

    def _on_route_refresh(self) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        for path in (
            ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH,
            ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH,
            ROUTE_MANAGER_DESTINATION_AIRPORT_PATH,
            ROUTE_MANAGER_DESTINATION_RUNWAY_PATH,
            ROUTE_MANAGER_CRUISE_SPEED_PATH,
            ROUTE_MANAGER_CRUISE_ALTITUDE_PATH,
            ROUTE_MANAGER_TOTAL_DISTANCE_PATH,
            ROUTE_MANAGER_DISTANCE_REMAINING_PATH,
            ROUTE_MANAGER_ETE_PATH,
            ROUTE_MANAGER_FLIGHT_TIME_PATH,
            ROUTE_MANAGER_NEXT_WP_ID_PATH,
            ROUTE_MANAGER_NEXT_WP_DIST_PATH,
            ROUTE_MANAGER_NEXT_WP_ETA_PATH,
        ):
            self._autopilot.get_property(path)
        # Best-effort full waypoint table - see controller.py's note on
        # ROUTE_MANAGER_ROUTE_WP_PATH_FMT for why this isn't continuously
        # polled and isn't confirmed live yet.
        self._route_manager_panel.clear_waypoint_table()
        for i in range(ROUTE_MANAGER_MAX_WAYPOINTS_PROBED):
            for field in ("id", "dist"):
                self._autopilot.get_property(ROUTE_MANAGER_ROUTE_WP_PATH_FMT.format(index=i, field=field))

    def _on_add_marker_to_route(self, lat: float, lon: float, name: str) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        # Airports are named "ICAO Full Name" (see fgcore/mapping/airports.py)
        # - using the ICAO identifier is more meaningful to the route
        # manager than raw coordinates when it's available. Everything else
        # (custom points, emitters) just uses lon,lat (the order the route
        # manager's own input format expects - see ROUTE_MANAGER_INPUT_PATH's
        # comment in controller.py).
        icao = name.split(" ", 1)[0]
        waypoint = icao if icao.isalnum() and icao.isupper() and 3 <= len(icao) <= 4 else f"{lon:.6f},{lat:.6f}"
        self._autopilot.route_manager_input(waypoint)
        self.statusBar().showMessage(f"Added {waypoint} to route", 5000)

    def _on_ils_approach_requested(self, enabled: bool) -> None:
        if enabled and self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            self._route_manager_panel.set_ils_approach_active(False)
            return
        self._ils_approach_active = enabled
        if self._autopilot is not None:
            self._autopilot.fly_ils_approach(enabled)
        if enabled:
            self.statusBar().showMessage(
                f"ILS approach coupled - will hand back control below "
                f"{fmt(ILS_APPROACH_DECISION_HEIGHT_AGL_FT, 'altitude', 'ft')} AGL",
                6000,
            )

    # -- map markers --------------------------------------------------------

    def _refresh_markers(self) -> None:
        # Major airports (self._major_airports) are reference data, not
        # user-managed state - pushed to the map separately, once, via
        # set_reference_markers() (see __init__), NOT concatenated into
        # this list. Concatenating them here would break marker hit-testing
        # (a nearby airport could shadow a user's own marker, silently
        # hiding "Remove") and would tie a large static marker set to this
        # method's hot-path callers (e.g. the 250ms airborne-emitter tick),
        # forcing a full static-layer rebuild through all of them on every
        # call.
        markers = self._marker_store.load_all()
        self._map_panel.set_markers(markers)
        self._emitter_markers = [m for m in markers if m.kind.is_emitter]
        info = self._scenario_info
        self._object_browser_panel.set_scenario_name(info.name if info is not None else "No scenario")
        self._object_browser_panel.set_sut_label(
            f"SUT - {info.sut_aircraft}" if info is not None and info.sut_aircraft else "SUT"
        )
        self._object_browser_panel.refresh(markers, self._last_aircraft_position, self._attachments_by_owner)

    # -- object selection and Object Browser actions -----------------------------

    def _on_object_selected(self, object_id: int) -> None:
        """Selection made in the Object Browser: mirrored on the map (only
        markers are drawn there; the scenario/SUT rows clear the map's
        ring)."""
        self._selected_object_id = object_id
        self._map_panel.map_view.set_selected_marker(object_id if object_id >= 1 else None)
        self._update_edit_actions()

    def _on_object_selection_cleared(self) -> None:
        """The Object Browser has no selected object any more (group row
        selected, or the selected object vanished in a rebuild): drops the
        map's ring and disables the Edit actions."""
        self._selected_object_id = None
        self._map_panel.map_view.set_selected_marker(None)
        self._update_edit_actions()

    def _on_map_marker_selected(self, marker_id: int) -> None:
        """A marker clicked on the map: mirrored in the Object Browser."""
        self._selected_object_id = marker_id
        self._object_browser_panel.set_selected_marker(marker_id)
        self._update_edit_actions()

    def _update_edit_actions(self) -> None:
        """Rename/Delete need a marker (id >= 1); Properties also works
        for the scenario, SUT and SUT route rows."""
        has_object = self._selected_object_id is not None
        is_marker = has_object and self._selected_object_id >= 1
        # A greyed-out entry's tooltip says why: nothing is selected, or
        # the scenario/SUT row (which can't be renamed or deleted) is.
        reason = "select an object first" if not has_object else "the scenario and SUT can't be renamed or deleted"
        for action, enabled, text in ((self._rename_action, is_marker, "Rename"),
                                      (self._delete_action, is_marker, "Delete"),
                                      (self._properties_action, has_object, "Properties")):
            action.setEnabled(enabled)
            action.setToolTip(text if enabled else f"{text} - {reason}")

    def _marker_by_id(self, marker_id: int) -> MapMarker | None:
        return next((m for m in self._marker_store.load_all() if m.id == marker_id), None)

    def _on_object_properties_requested(self, object_id: int | None) -> None:
        """Properties... / double-click / Edit > Properties. Markers open
        their own window here; the scenario, SUT and SUT route rows are
        open the Scenario and SUT windows (the SUT route row at the SUT
        window's Route page)."""
        if object_id is None:
            return
        if object_id == SCENARIO_OBJECT_ID:
            self.open_scenario_properties()
            return
        if object_id == SUT_OBJECT_ID:
            self.open_sut_properties()
            return
        if object_id == SUT_ROUTE_OBJECT_ID:
            self.open_sut_properties(page=("Basic", "FlightGear Route"))
            return
        if object_id < 1:
            return
        marker = self._marker_by_id(object_id)
        if marker is not None:
            self._properties_windows.open(("marker", object_id), lambda: self._build_marker_properties_window(marker))

    def _build_marker_properties_window(self, marker: MapMarker):
        """Builds the Properties window for a marker: the emitter pages for
        an emitter, the single Basic page for a waypoint, destination or
        airport. An airborne emitter's 3D model is the app-wide emitter
        model setting; every other emitter kind uses its Platform Profile."""
        if not marker.kind.is_emitter:
            return build_map_point_properties_window(marker, self._apply_marker_fields, self)
        window = build_emitter_properties_window(
            marker, lambda: self._emitter_model_path(marker.kind), self._make_attachments_page(marker.id),
            self._apply_marker_fields,
            self._on_platform_library_requested,
            self._emitters_panel.open_control_dialog_for_marker, self,
            get_terrain=self._get_elevation_grid,
            get_mask=lambda: self._applied_az_el_mask(marker.id),
            get_status=lambda: self._mask_status(marker.id),
            live_override=bool(self._airborne_emitter_state.get(marker.id, {}).get("live_override")),
            coordinate_format=current_units().position,
        )
        if marker.kind is not MarkerKind.EMITTER_AIRBORNE:
            window.position_form.pick_position_requested.connect(lambda: self._on_pick_position(marker.id))
            window.position_form.coordinate_format_changed.connect(self._on_position_format_chosen)
        if window.planned_route_form is not None:
            window.planned_route_form.pick_on_map_requested.connect(lambda: self._on_pick_planned_route(marker.id, False))
            window.planned_route_form.pattern_pick_requested.connect(lambda: self._on_pick_planned_route(marker.id, True))
        return window

    def _on_view3d_layers_changed(self, layers: dict) -> None:
        """A 3D toolbar switch (or the 3D Global Attributes page, which
        drives the same toolbar) changed: the switches, minus Edit, become
        the open scenario's view3d_layers, marking it modified when they
        differ from what it has. No scenario: nothing to store (the 3D View
        still remembers them app-wide)."""
        info = self._scenario_info
        if info is None:
            return
        stored = {key: value for key, value in layers.items() if key != "edit"}
        if stored != info.view3d_layers:
            self._scenario_info = replace(info, view3d_layers=stored)
            self._set_scenario_modified(True)

    def _on_position_format_chosen(self, choice: str) -> None:
        """A Position page's format combo is the scenario's position setting
        (group D): the choice goes into the scenario's units (marking it
        modified), which applies it everywhere, and stays the app-wide
        default for scenarios that have no units yet and while no scenario
        is open."""
        self._settings_store.set_coordinate_format(choice)
        info = self._scenario_info
        if info is None:
            self._scenario_info = None  # re-applies the defaults with the new position format
            return
        self._scenario_info = replace(info, units={**current_units().to_dict(), "position": choice})
        self._set_scenario_modified(True)

    def _on_pick_planned_route(self, marker_id: int, pattern_centre: bool) -> None:
        """Route page > Pick on Map (pattern_centre False: the route builder,
        the finished click list fills the table) or Pick Centre on Map (one
        click sets the pattern centre). The result goes back through
        _on_multi_point_route_requested / _on_insert_map_click."""
        if not self._map_panel.isVisible():
            self.set_workspace_layout("map")
        self._planned_route_pick = (marker_id, pattern_centre)
        view = self._map_panel.map_view
        if pattern_centre:
            view.set_armed_insert_kind(MarkerKind.EMITTER_AIRBORNE)
            self.statusBar().showMessage("Click the pattern centre on the 2D Map (Esc cancels)", 15000)
        else:
            view.set_armed_route_builder(True)
            self.statusBar().showMessage(
                "Click the waypoints on the 2D Map, then right-click > Finish Route (Esc cancels)", 15000,
            )

    def _on_pick_position(self, marker_id: int) -> None:
        """Position page > Pick on Map: arms one map click (the insert-click
        arming the Route page's Pick Centre uses); _on_insert_map_click
        hands the point to the page's form."""
        if not self._map_panel.isVisible():
            self.set_workspace_layout("map")
        self._position_pick_marker_id = marker_id
        self._map_panel.map_view.set_armed_insert_kind(self._marker_by_id(marker_id).kind)
        self.statusBar().showMessage("Click the new position on the 2D Map (Esc cancels)", 15000)

    def _planned_route_form_for(self, marker_id: int):
        """The open Route page form of an airborne marker, or None."""
        window = self._properties_windows.window(("marker", marker_id))
        return getattr(window, "planned_route_form", None) if window is not None else None

    def _emitter_model_path(self, kind: MarkerKind) -> str:
        """The 3D model an emitter kind uses: the app-wide emitter model
        setting for an aircraft, the kind's Platform Profile otherwise."""
        if kind is MarkerKind.EMITTER_AIRBORNE:
            return self._settings_store.get_emitter_model_path()
        return self._platform_profile_store.get(kind).model_path

    def _applied_az_el_mask(self, marker_id: int) -> AzElMask | None:
        """The AzElMask page's mask: the one line of sight uses for the
        marker as stored now (so after an Apply it is rebuilt from the new
        position). None if the marker is gone or no terrain library can
        be loaded."""
        marker = self._marker_by_id(marker_id)
        elevation_grid = self._get_elevation_grid()
        if marker is None or elevation_grid is None:
            return None
        return self._get_az_el_mask(marker, elevation_grid)

    def _apply_marker_fields(self, marker_id: int, fields: dict) -> None:
        """Properties window Apply for one marker: stores the fields, drops
        the emitter's cached Az-El mask (its position or mast height may
        have changed, and _get_az_el_mask would otherwise keep the old one),
        moves its FlightGear placed object if it moved or turned, and
        refreshes the map, Object Browser and detection inputs. Only an
        emitter marks the scenario modified: waypoints, destinations and
        airports aren't saved in scenario files."""
        old = self._marker_by_id(marker_id)
        if old is None:
            return
        self._marker_store.update_fields(marker_id, **fields)
        if "planned_route" in fields:
            self._rebuild_plan(marker_id)
        updated = self._marker_by_id(marker_id)
        # The horizon only depends on where the antenna is and how high; a viewshed, name or
        # description edit keeps the built mask.
        if ((updated.lat, updated.lon, updated.mast_height_agl_m, updated.altitude_msl_m)
                != (old.lat, old.lon, old.mast_height_agl_m, old.altitude_msl_m)):
            self._drop_az_el_mask(marker_id)
        if (updated.lat, updated.lon, updated.facing_deg) != (old.lat, old.lon, old.facing_deg):
            self._push_placed_object(updated)
        self._refresh_markers()
        if old.kind.is_emitter:
            self._set_scenario_modified(True)

    def _on_object_rename_requested(self, object_id: int | None) -> None:
        """Rename...: asks for a new name and stores it. Renaming an
        emitter changes saved scenario content, so it marks the scenario
        modified; waypoints and destinations aren't saved, so renaming one
        doesn't."""
        if object_id is None or object_id < 1:
            return
        marker = self._marker_by_id(object_id)
        if marker is None:
            return
        # An open Properties window would write its old name back on its
        # next Apply, so Rename edits the name there instead of prompting.
        open_window = self._properties_windows.window(("marker", object_id))
        if open_window is not None:
            open_window.select_page(("Basic",))
            open_window.raise_()
            open_window.activateWindow()
            return
        name, ok = QInputDialog.getText(self, "Rename", "Name:", text=marker.name)
        name = name.strip()
        if not ok or not name or name == marker.name:
            return
        self._marker_store.update_fields(object_id, name=name)
        self._refresh_markers()
        if marker.kind.is_emitter:
            self._set_scenario_modified(True)

    def _on_object_delete_requested(self, object_id: int | None) -> None:
        """Delete: asks for confirmation, then removes the marker through
        _on_marker_remove_requested (which frees its FlightGear slot and
        marks the scenario modified for emitters)."""
        if object_id is None or object_id < 1:
            return
        marker = self._marker_by_id(object_id)
        if marker is None:
            return
        reply = QMessageBox.question(
            self, "Delete object", f'Delete "{marker.name}" from the scenario?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self._on_marker_remove_requested(object_id)

    def _on_object_zoom_to_requested(self, object_id: int) -> None:
        """Zoom To (and double-click in the Object Browser): finds the object.
        Centres the 2D Map on it (showing the Map tab if the FlightGear tab
        is up), flashes rings round it there, and when the 3D View is open
        turns its camera to look at it. The SUT goes where FlightGear last
        reported it (nothing to find before its first telemetry)."""
        if not self._map_panel.isVisible():
            self.set_workspace_layout("map")
        view = self._map_panel.map_view
        if object_id == SUT_OBJECT_ID:
            position, view3d_id = self._last_aircraft_position, "sut"
        else:
            marker = self._marker_by_id(object_id) if object_id >= 1 else None
            position = (marker.lat, marker.lon) if marker is not None else None
            view3d_id = str(object_id)
        if position is None:
            return
        view.center_on(*position)
        view.flash_at(*position)
        if self._view3d.is_open:
            self._view3d.look_at(view3d_id)

    def _on_point_added(self, lat: float, lon: float, name: str) -> int | None:
        """A waypoint placed via the map's right-click "Add Waypoint Here"
        (MapPanel.point_added_requested) - stored as a marker (so it
        renders and persists like any other point), appended to the Route
        Manager's route (same logic "Add to Route" used), and the route is
        activated automatically - "the flight should respond on its own and
        go to that waypoint" means not waiting on a separate manual
        Activate Route click. Also tracked as the active Navigation target
        so bearing/distance/ETA show live progress toward it. Adding a
        second (or third, ...) waypoint while one's already active queues
        it (self._waypoint_queue) instead of jumping the Navigation panel
        straight to it - _on_sample advances through the queue in order as
        each one is actually reached, so the displayed bearing/distance/
        ETA always matches what the aircraft is really flying toward.

        Session 70: also asks (via WaypointTargetDialog) the altitude/
        speed the SUT should fly to reach this waypoint - pre-filled with
        its own current altitude/speed, so accepting unchanged keeps the
        previous heading-only behavior. Cancelling the dialog adds no
        waypoint at all, same as dismissing the right-click menu itself
        would (matching MapPatternParamsDialog's own convention).

        Returns the new marker's id, or None if the dialog was cancelled."""
        dialog = WaypointTargetDialog(
            name, self._last_aircraft_altitude_ft, self._last_aircraft_airspeed_kt, self,
        )
        if dialog.exec() != QDialog.Accepted:
            return None
        altitude_ft = dialog.altitude_ft()
        speed_kt = dialog.speed_kt()

        marker = self._marker_store.add(MapMarker(kind=MarkerKind.WAYPOINT, name=name, lat=lat, lon=lon))
        self._refresh_markers()
        self._on_add_marker_to_route(lat, lon, name)
        if self._autopilot is not None:
            self._autopilot.set_route_active(True)
            self._route_manager_panel.set_route_active_ui(True)
        if self._active_target is None:
            self._set_active_target(lat, lon, name, marker.id, altitude_ft=altitude_ft, speed_kt=speed_kt)
        else:
            self._waypoint_queue.append((lat, lon, name, marker.id, altitude_ft, speed_kt))
        return marker.id

    def _get_elevation_grid(self) -> TerrainLibrary | LayeredTerrain | None:
        """Builds the terrain source every line-of-sight check reads: all
        DTED tiles under DEFAULT_DTED_FOLDER (terrain_data/dted), plus the
        bundled Delhi .npz grid as a fallback where no DTED tile covers a
        point. Built lazily on the first LOS check, at most once per
        session (self._elevation_grid_load_attempted), so a broken file
        isn't re-read on every tick. Building only reads each tile's
        80-byte header; heights are paged in on demand (see
        fgcore/los/dted.py). _reload_terrain() clears it after an import.
        Imports and edits are layered on top by the terrain controller; with
        none on, the plain library comes back unchanged."""
        if self._elevation_grid is None and not self._elevation_grid_load_attempted:
            self._elevation_grid_load_attempted = True
            grids = []
            try:
                grids.append(ElevationGrid(DEFAULT_ELEVATION_GRID_PATH))
            except (OSError, ValueError) as exc:
                logger.warning("Could not load the bundled elevation grid: %s", exc)
            self._elevation_grid = TerrainLibrary([DEFAULT_DTED_FOLDER], grids)
            for path, reason in self._elevation_grid.skipped:
                logger.warning("Skipped DTED file %s: %s", path, reason)
        if self._elevation_grid is None:
            return None
        return self._terrain.compose(self._elevation_grid)

    def _on_terrain_changed(self, bounds) -> None:
        """New terrain (an import or an edit) is in use: every horizon table was built on the old
        ground, so the builder forgets them (without waiting: nothing is closed) and new requests
        are held for 1 s, during which line of sight uses the exact straight-line check. Then what
        shows a ground height is refreshed (the Position and AzElMask pages of every open emitter
        Properties window, selected or not, and the 2D map) and the 3D View is told the new tiles."""
        self._mask_builder.forget_all(wait=False)
        self._az_el_masks.clear()
        self._reset_mask_progress()
        self._mask_hold_until = time.monotonic() + 1.0
        # Only an emitter's EmitterBinding has refresh_terrain; other windows' bindings are skipped.
        for window in self._properties_windows.windows():
            for binding in window.bindings():
                if hasattr(binding, "refresh_terrain"):
                    binding.refresh_terrain()
        self._map_panel.map_view.redraw_static()
        self._view3d.send_terrain()

    def view3d_terrain(self) -> dict:
        """The 3D View's terrain message: the enabled imports (top first) and the baked edit tiles."""
        return build_terrain(self._terrain.enabled_import_files(), self._terrain.tiles_in_use())

    def _reload_terrain(self) -> None:
        """Drops the terrain library and everything computed from it, so
        the next LOS check rebuilds from the files now on disk. The
        AzElMask cache is cleared too: each fixed emitter's horizon mask
        was traced against the old terrain. forget_all comes first: it
        waits for the running table build, which would otherwise map the
        terrain files again after close() and leave them locked, so an
        import could not replace them."""
        self._mask_builder.forget_all()
        if self._elevation_grid is not None:
            self._elevation_grid.close()
        self._elevation_grid = None
        self._elevation_grid_load_attempted = False
        self._az_el_masks.clear()
        self._reset_mask_progress()

    def _get_az_el_mask(self, marker: MapMarker, elevation_grid) -> AzElMask | None:
        """The marker's finished mask, or None while it is being built. The first call for a marker
        (and the first after its entry was dropped) asks the background builder for it, at the
        antenna height line of sight uses (terrain + mast); callers use the straight-line check until
        _on_mask_ready stores it."""
        mask = self._az_el_masks.get(marker.id)
        if mask is None:
            if time.monotonic() < self._mask_hold_until:
                return None  # terrain just changed: wait for it to settle (the exact check is used meanwhile)
            self._request_mask(marker, elevation_grid)
        return mask

    def _request_mask(self, marker: MapMarker, elevation_grid) -> None:
        """Asks the builder for marker's table (no-op while the same one is building)."""
        pos = self._emitter_lat_lon_height_m(marker, elevation_grid)
        if pos is None:
            return
        if marker.id not in self._mask_pending and not self._mask_builder.status(marker.id).startswith("failed"):
            self._mask_batch.add(marker.id)
            self._mask_pending.add(marker.id)
            self._mask_progress(None)
        self._mask_builder.request(marker.id, pos[0], pos[1], pos[2], elevation_grid)

    def _reset_mask_progress(self) -> None:
        """Forgets every pending mask (the builder dropped them all) and clears the panel's progress line."""
        self._mask_batch.clear()
        self._mask_pending.clear()
        if self._terrain_panel is not None:
            self._terrain_panel.set_mask_progress(0, 0)

    def _mask_progress(self, finished_id: int | None) -> None:
        """Updates the Terrain Editor's "Masks rebuilding (done of total)" line: marker finished_id (if any)
        leaves the pending set; when none are pending the batch ends and the line clears (0 of 0)."""
        self._mask_pending.discard(finished_id)
        total = len(self._mask_batch)
        if self._terrain_panel is not None:
            self._terrain_panel.set_mask_progress(total - len(self._mask_pending), total)
        if not self._mask_pending:
            self._reset_mask_progress()

    def _connect_terrain_overlay(self) -> None:
        """Wires the Terrain Editor panel, the 2D map's terrain overlay and the controller together: the
        panel's tool and brush radius reach the overlay, the overlay's gestures become edits, a selection,
        a move or a delete go to the controller, and the controller's lists redraw the outlines."""
        overlay = self._map_panel.map_view.terrain_overlay
        panel, controller = self._terrain_panel, self._terrain
        overlay.radius_source = lambda: panel.tool_values().get("radius_m", 0.0)
        panel.tool_changed.connect(lambda tool: overlay.set_tool(tool, panel.tool_values().get("radius_m", 0.0)))
        panel.tool_changed.connect(lambda _tool: self._send_terrain_ui())
        overlay.tool_reset_requested.connect(lambda: panel.set_tool("select"))
        overlay.gesture_finished.connect(self._on_terrain_gesture)
        overlay.edit_selected.connect(controller.select)
        overlay.edit_moved.connect(self._on_terrain_edit_moved)
        overlay.edit_delete_requested.connect(controller.delete_edit)
        controller.lists_changed.connect(self._refresh_terrain_outlines)
        panel.zoom_requested.connect(self._on_terrain_zoom_requested)
        self.terrain_editing_changed.connect(self._on_terrain_editing_changed)

    def _on_terrain_editing_changed(self, on: bool) -> None:
        """The panel opened or closed: the overlay starts or stops drawing (and gets the current outlines)."""
        self._terrain_editing = on
        overlay = self._map_panel.map_view.terrain_overlay
        overlay.set_active(on)
        if on:
            overlay.set_outlines(self._terrain_outlines())
        self._send_terrain_ui()

    def _on_terrain_zoom_requested(self, bounds) -> None:
        """The Terrain Editor's "Zoom to" on an edit or an import, bounds = (west, south, east, north): shows
        the 2D map (switching to the Map tab if the FlightGear tab is up) and fits it to the box. When
        the 3D View is open, its camera is also pointed at the box centre (an E1 "pose" camera message,
        looking down at 45 degrees from 1.5 times the box's larger side, at least 500 m away)."""
        west, south, east, north = bounds
        if not self._map_panel.isVisible():
            self.set_workspace_layout("map")
        self._map_panel.map_view.zoom_to_bounds(west, south, east, north)
        if self._view3d.is_open:
            lat, lon = (south + north) / 2, (west + east) / 2
            span_m = max(north - south, (east - west) * math.cos(math.radians(lat))) * terrain_edits.M_PER_DEG
            self._view3d.panel.camera_requested.emit({
                "mode": "pose", "lat": lat, "lon": lon, "alt_m": self._ground_height(lat, lon),
                "heading_deg": 0.0, "pitch_deg": -45.0, "range_m": max(500.0, 1.5 * span_m)})

    def _refresh_terrain_outlines(self) -> None:
        """The edit lists or the selection changed: redraw the outlines (only while the panel is open)."""
        overlay = self._map_panel.map_view.terrain_overlay
        if overlay.is_active():
            overlay.set_outlines(self._terrain_outlines())
        self._send_terrain_ui()

    def _send_terrain_ui(self) -> None:
        """Tells the 3D View the Terrain Editor's state now (it sends only when the message changed). Safe
        before the 3D View exists and while it is closed (nothing is sent)."""
        view3d = getattr(self, "_view3d", None)
        if view3d is not None:
            view3d.send_terrain_ui()

    def view3d_terrain_ui(self) -> dict:
        """The 3D View's terrain_ui message: whether the Terrain Editor is open, the panel's tool (as a
        gesture) with its brush radius, and the outlines of every enabled edit. Closed, it is the cheap
        inactive message with no outlines."""
        panel = self._terrain_panel
        if panel is None or not self._terrain_editing:
            return build_terrain_ui(False, "select", 0.0, [])
        return build_terrain_ui(True, panel.tool(), panel.tool_values().get("radius_m", 0.0),
                                self._terrain_outlines())

    def _require_terrain_editing(self) -> None:
        """Raises EditRejected unless the Terrain Editor is open (the viewer only sends while it is, but a
        message can arrive just after the panel closed)."""
        if self._terrain_panel is None or not self._terrain_editing:
            raise EditRejected("the Terrain Editor is closed")

    def view3d_terrain_gesture(self, message: dict) -> None:
        """A finished gesture in the 3D View: checked by validate_terrain_gesture, then made an edit by the
        same code as the 2D map (_on_terrain_gesture), which shows a refused edit's reason in the panel.
        EditRejected for a bad message, a closed panel, or a gesture that is not the panel's current tool's
        (the tool changed while the viewer was drawing)."""
        tool, points = validate_terrain_gesture(message)
        self._require_terrain_editing()
        if TOOL_GESTURES[self._terrain_panel.tool()] != tool:
            raise EditRejected("the tool changed")
        self._on_terrain_gesture(tool, points)

    def view3d_terrain_select(self, message: dict) -> None:
        """An outline clicked in the 3D View (or empty ground, id null): selects that edit like a click in
        the panel's tree. EditRejected for an id that is not a string or null, or not an edit."""
        self._require_terrain_editing()
        edit_id = message.get("id")
        if edit_id is not None and (not isinstance(edit_id, str) or self._terrain.find(edit_id) is None):
            raise EditRejected(f"no terrain edit {edit_id!r}")
        self._terrain.select(edit_id)

    def view3d_terrain_move(self, message: dict) -> None:
        """A handle dragged in the 3D View: moves that edit by the shift from "from" to "to", through the
        controller's validation. EditRejected for a bad message, an unknown edit or a move it refuses."""
        self._require_terrain_editing()
        edit_id, (d_lat, d_lon) = validate_terrain_move(message)
        if self._terrain.find(edit_id) is None:
            raise EditRejected(f"no terrain edit {edit_id!r}")
        try:
            self._terrain.move_edit(edit_id, d_lat, d_lon)
        except ValueError as error:
            raise EditRejected(str(error)) from error

    def view3d_terrain_key(self, message: dict) -> None:
        """Delete, Undo or Redo pressed in the 3D View: deletes the selected edit or steps the terrain
        history. EditRejected for another key, or Delete with nothing selected."""
        self._require_terrain_editing()
        key = message.get("key")
        if key == "Undo":
            self._terrain.undo()
        elif key == "Redo":
            self._terrain.redo()
        elif key == "Delete":
            if self._terrain.selected_id is None:
                raise EditRejected("no edit is selected")
            self._terrain.delete_edit(self._terrain.selected_id)
        else:
            raise EditRejected(f"unknown key {key!r}")

    def view3d_escape(self) -> None:
        """Esc pressed in the 3D View with nothing for the viewer to cancel: ends a terrain drawing tool (back
        to Select), like Esc on the 2D map."""
        if self._terrain_editing and self._terrain_panel.tool() != "select":
            self._terrain_panel.set_tool("select")

    def _terrain_outlines(self) -> list[dict]:
        """[{"id", "name", "selected", "handle", "lines"}] for every enabled edit, both lists; the 2D map
        draws them and the 3D View will too."""
        outlines = []
        for edit in self._terrain.everywhere + self._terrain.scenario:
            if edit["enabled"]:
                outlines.append({"id": edit["id"], "name": edit["name"],
                                 "selected": edit["id"] == self._terrain.selected_id,
                                 "handle": terrain_edits.edit_handle(edit), "lines": terrain_edits.edit_outline(edit)})
        return outlines

    def _on_terrain_edit_moved(self, edit_id: str, d_lat: float, d_lon: float) -> None:
        """A handle drag ended: moves the edit; a refused move (out of range) shows its reason."""
        try:
            self._terrain.move_edit(edit_id, d_lat, d_lon)
        except ValueError as error:
            self._terrain.status_changed.emit(str(error))

    def _ground_height(self, lat: float, lon: float) -> float:
        """The composed terrain's height at a point (0 where there is no terrain)."""
        grid = self._get_elevation_grid()
        return float(grid.height_m(lat, lon)) if grid is not None and grid.has_coverage(lat, lon) else 0.0

    def _next_edit_name(self, kind: str) -> str:
        """The kind's name with a number one higher than any existing edit of that kind ("Hill 3")."""
        base = terrain_edits.KIND_NAMES[kind]
        numbers = [int(m.group(1)) for e in self._terrain.everywhere + self._terrain.scenario if e["kind"] == kind
                   for m in [re.fullmatch(re.escape(base) + r" (\d+)", e["name"])] if m]
        return f"{base} {max(numbers, default=0) + 1}"

    def _on_terrain_gesture(self, gesture: str, points: list) -> None:
        """A finished map gesture (click, line, polygon or brush) becomes an edit of the panel's tool, with the
        panel's values, added through the controller (which validates). A refused edit (too large, say) is
        not added; its reason shows in the panel's status line. Shared by the 2D map and the 3D View.
        Starting heights come from the ground: a Point's new height is the composed ground at the click; a
        Flat pad's level and a "set" Area's level are the natural ground (base + imports, no edit, as the
        Flatten button measures it) at the click or inside the polygon, unless the user typed that level in
        the tool's Settings. A brush path longer than the edit format allows is thinned evenly to
        MAX_STROKE_POINTS (as the 3D View already does) instead of being refused."""
        panel = self._terrain_panel
        kind, values = panel.tool(), panel.tool_values()
        try:
            if gesture == "brush":
                points = thin_points(points, terrain_edits.MAX_STROKE_POINTS)
                level = self._ground_height(*points[0]) if values.get("operation") == "flatten" else None
                self._terrain.add_stroke({"path": points, "radius_m": values["radius_m"],
                                          "operation": values["operation"], "strength": values["strength"],
                                          "level_m": level}, self._next_edit_name("brush"))
                return
            if kind == "point":
                panel.point_height_at(*points[0])  # the new height starts at the ground height there
                values = panel.tool_values()
            elif kind == "pad" or (kind == "area" and values.get("operation") == "set"):
                grid = self._get_elevation_grid()
                base = getattr(grid, "base", grid)
                ground = (self._terrain.natural_height(*points[0], base) if kind == "pad"
                          else self._terrain.level_inside(points, base) if base is not None else 0.0)
                panel.ground_default(kind, "level_m", ground)  # kept when the user typed a level
                values = panel.tool_values()
            geometry = {"lat": points[0][0], "lon": points[0][1]} if gesture == "click" else {"points": points}
            self._terrain.add_edit({"id": terrain_edits.new_edit_id(), "name": self._next_edit_name(kind),
                                    "enabled": True, "kind": kind, **values, **geometry})
        except ValueError as error:
            self._terrain.status_changed.emit(str(error))

    def _on_terrain_dock_visibility(self, visible: bool) -> None:
        """The Terrain Editor dock opened or closed: tells the overlays; closing returns to the Select tool."""
        if not visible:
            self._terrain_panel.set_tool("select")
        self.terrain_editing_changed.emit(visible)

    def _on_mask_ready(self, marker_id: int, table) -> None:
        """A table arrived: wrap it and keep it, unless the marker has gone meanwhile."""
        self._mask_progress(marker_id)  # whatever happens below, this marker is no longer pending
        if self._marker_by_id(marker_id) is None:
            return
        grid = self._get_elevation_grid()
        has_terrain = bool(grid is not None and grid.has_coverage(table.lat, table.lon))
        self._az_el_masks[marker_id] = AzElMask.from_table(table, has_terrain)

    def _drop_az_el_mask(self, marker_id: int) -> None:
        """Forgets a marker's mask and any build for it (it moved, was edited or deleted); the next
        LOS tick requests a fresh table."""
        self._az_el_masks.pop(marker_id, None)
        self._mask_builder.forget(marker_id)
        self._mask_progress(marker_id)  # a deleted or moved marker no longer counts as pending

    def _mask_status(self, marker_id: int) -> str:
        """The builder's status line for the AzElMask page."""
        return self._mask_builder.status(marker_id)

    def _emitter_lat_lon_height_m(
        self, marker: MapMarker, elevation_grid: ElevationGrid
    ) -> tuple[float, float, float] | None:
        """(lat, lon, absolute height in meters) for an emitter marker -
        shared by both loops in _update_los_readings so "how do I find out
        where this emitter actually is, vertically" has exactly one
        answer. None only for an airborne emitter with no live state yet
        (registered but never ticked) - a ground/marine/ship marker always
        has a real lat/lon already, so it always resolves."""
        if marker.kind is MarkerKind.EMITTER_AIRBORNE:
            state = self._airborne_emitter_state.get(marker.id)
            if state is None:
                return None
            # state["altitude_ft"] is already this emitter's real rendered
            # altitude (see _on_airborne_emitter_tick's own
            # bridge.entity_updated push) - used directly, not added to
            # any ground elevation.
            return state["lat"], state["lon"], state["altitude_ft"] * 0.3048
        if marker.altitude_msl_m is not None:
            # A Facility at a fixed altitude: the antenna is there, not on the ground plus the mast.
            return marker.lat, marker.lon, marker.altitude_msl_m
        has_ground = elevation_grid.has_coverage(marker.lat, marker.lon)
        ground_height_m = elevation_grid.height_m(marker.lat, marker.lon) if has_ground else 0.0
        mast_height_m = (
            marker.mast_height_agl_m if marker.mast_height_agl_m is not None else _LOS_DEFAULT_MAST_HEIGHT_M
        )
        return marker.lat, marker.lon, ground_height_m + mast_height_m

    def _reload_attachments(self) -> None:
        """Re-reads every attachment from the store into
        self._attachments_by_owner (owner marker id -> list in order, None
        = the SUT), then refreshes the map and Object Browser through
        _refresh_markers. Called after anything adds, changes or removes an
        attachment or a platform; the 250 ms tick only reads the cache."""
        by_owner: dict[int | None, list[Attachment]] = {}
        for attachment in self._marker_store.load_attachments():
            by_owner.setdefault(attachment.owner_marker_id, []).append(attachment)
        self._attachments_by_owner = by_owner
        self._refresh_markers()
        self.attachments_changed.emit()

    def _platform_end_state(self, marker: MapMarker, lat: float, lon: float, height_m: float) -> EndState:
        """One platform as a detection end: an aircraft is airborne with
        its tracked heading (0 when it has no state yet, as the old RWR
        check assumed), with its pitch and bank for the body-mask gates; a
        facility, ship or marine craft has no heading but its marker's facing."""
        if marker.kind is MarkerKind.EMITTER_AIRBORNE:
            state = self._airborne_emitter_state.get(marker.id)
            return EndState(lat, lon, height_m, state["heading_deg"] if state else 0.0, True,
                            pitch_deg=state.get("pitch_deg", 0.0) if state else 0.0,
                            roll_deg=state.get("bank_deg", 0.0) if state else 0.0)
        return EndState(lat, lon, height_m, None, False, facing_deg=marker.facing_deg)

    def _rf_environment(self) -> RfEnvironment | None:
        """The open scenario's RF settings (rain, scenario RCS and clutter
        ground), None with no scenario or none ever set."""
        return RfEnvironment.from_dict(self._scenario_info.rf_environment if self._scenario_info else None)

    @staticmethod
    def _with_agl(state: EndState, elevation_grid) -> EndState:
        """state with its height above the local ground (for radar ground
        clutter): its height above sea level minus the terrain under it,
        sea level where no terrain is loaded (as every other height here)."""
        has_ground = elevation_grid.has_coverage(state.lat, state.lon)
        ground_m = elevation_grid.height_m(state.lat, state.lon) if has_ground else 0.0
        return replace(state, agl_m=state.height_m - ground_m)

    def _sut_end_state(self) -> EndState | None:
        """The SUT as a detection end, or None before its first telemetry.
        Its heading is the last telemetry heading, which can still be None;
        _update_los_readings handles that case where the SUT is a radar
        target."""
        if self._last_aircraft_position is None or self._last_aircraft_altitude_ft is None:
            return None
        lat, lon = self._last_aircraft_position
        return EndState(lat, lon, self._last_aircraft_altitude_ft * 0.3048, self._last_aircraft_heading_deg, True,
                        pitch_deg=self._last_aircraft_pitch_deg, roll_deg=self._last_aircraft_roll_deg)

    def _platform_map_state(self, marker: MapMarker, elevation_grid=None) -> EndState | None:
        """A platform's position for map drawing: an aircraft's live state
        (None before its first tick), else the marker position at mast
        height. Without elevation_grid (the 2D wedges, which only need
        azimuths) the height is the mast alone, an above-ground value. With
        one (the 3D beams, whose elevation angles are measured against the
        SUT's height above sea level) a ground platform's height is terrain
        plus mast, exactly as detection places it
        (_emitter_lat_lon_height_m)."""
        if marker.kind is MarkerKind.EMITTER_AIRBORNE:
            state = self._airborne_emitter_state.get(marker.id)
            if state is None:
                return None
            return self._platform_end_state(marker, state["lat"], state["lon"], state["altitude_ft"] * 0.3048)
        if elevation_grid is not None:
            return self._platform_end_state(marker, *self._emitter_lat_lon_height_m(marker, elevation_grid))
        height_m = marker.altitude_msl_m if marker.altitude_msl_m is not None else marker.mast_height_agl_m or 0.0
        return self._platform_end_state(marker, marker.lat, marker.lon, height_m)

    def _coverage_items(self, terrain_heights: bool = False) -> tuple[float, list[_CoverageItem]]:
        """FlightCore's simulation time now and every enabled radar and
        sensor attachment ready to draw, for the 2D wedges and the 3D
        beams. terrain_heights=False (the 2D wedges) keeps a ground
        platform at its bare mast height, so the wedge output is unchanged;
        True (the 3D beams) places it at terrain plus mast like detection
        does, so a beam's elevation is the real angle to the SUT over high
        ground (_platform_map_state). Owners without a position this tick (an aircraft before
        its first tick, the SUT before telemetry) are skipped. A radar's
        ref is where its antenna tracks; a targeted sensor's is its
        target's direction; both None when unknown. Radius: the owner's
        range ring (or _DEFAULT_WEDGE_RADIUS_KM), a sensor's own maximum
        range when it has one (plan ruling 19)."""
        sut = self._sut_end_state()
        grid = self._get_elevation_grid() if terrain_heights else None
        platforms = {}
        for marker in self._emitter_markers:
            state = self._platform_map_state(marker, grid) if marker.id is not None else None
            if state is not None:
                platforms[marker.id] = (marker, state)
        now_s = self._sim_elapsed_clock.now()
        owners = [(None, sut, None)] + [(mid, state, marker) for mid, (marker, state) in platforms.items()]
        platform_states = {mid: state for mid, (_marker, state) in platforms.items()}
        items = []
        for owner_id, observer, marker in owners:
            if observer is None:
                continue
            ring_km = marker.range_km if marker is not None and marker.range_km else _DEFAULT_WEDGE_RADIUS_KM
            for attachment in self._attachments_by_owner.get(owner_id, []):
                # Only enabled radars and sensors have a coverage volume; an
                # Antenna, Transmitter or Receiver draws nothing.
                if not attachment.enabled or attachment.type not in (AttachmentType.RADAR, AttachmentType.SENSOR):
                    continue
                ref = None
                antenna = None
                if attachment.type is AttachmentType.RADAR:
                    antenna = self._antenna_for(attachment)
                    ref = self._track_az_el(antenna, observer, sut, platform_states)
                elif attachment.sensor.pointing == POINT_TARGETED:
                    ref = self._ref_az_el(attachment, observer, sut, platform_states)
                radius = ring_km
                if attachment.type is AttachmentType.SENSOR and attachment.sensor.max_range_km is not None:
                    radius = attachment.sensor.max_range_km
                items.append(_CoverageItem(owner_id, observer, attachment, antenna, ref, radius))
        return now_s, items

    def _coverage_wedges(self) -> list[CoverageWedge]:
        """Every enabled attachment's 2D wedge (fov_wedge) from its owner's
        position, for MapView. A radar draws its sector (sector antenna) or
        its -3 dB beam where it points now, plus for a scanning radar its
        faint coverage over a full scan and a sweep line. Antenna,
        Transmitter and Receiver attachments draw nothing. All-round radars
        and 180° cones have none. A targeted sensor's wedge needs its
        target's position this tick; without it (no SUT telemetry yet) it
        draws nothing."""
        now_s, items = self._coverage_items()
        wedges = []
        for item in items:
            observer, attachment, antenna, radius = item.observer, item.attachment, item.antenna, item.radius_km
            is_radar = attachment.type is AttachmentType.RADAR
            wedge = fov_wedge(attachment, observer, now_s, item.ref, antenna)
            if wedge is not None:
                wedges.append(CoverageWedge(observer.lat, observer.lon, wedge[0], wedge[1], radius, is_radar))
            if is_radar and is_scanning(antenna):
                coverage = scan_coverage(antenna, observer)
                if coverage is not None:
                    wedges.append(CoverageWedge(observer.lat, observer.lon, coverage[0], coverage[1], radius,
                                                True, "faint"))
                direction = beam_direction(antenna, observer, now_s, item.ref)
                if direction is not None:
                    wedges.append(CoverageWedge(observer.lat, observer.lon, direction[0], 0.0, radius,
                                                True, "line"))
        return wedges

    # --- 3D View host (fgcore/view3d/controller.py calls these) -------------

    def _open_view3d(self) -> None:
        """View > 3D View: re-reads the settings the scene uses, then opens."""
        self._invalidate_view3d_settings()
        self._view3d.open()

    def _view3d_settings(self) -> tuple[str, str, str, str]:
        """FG_ROOT, the airborne emitter model, the SUT's aircraft id and the
        custom aircraft folder, read from the settings store once and kept:
        each read opens a database connection, which cost about 12 ms per
        scene when done every 500 ms. The copy is dropped (and re-read on the
        next scene) when View > 3D View is chosen and whenever the FlightGear
        panel or the emitter model setting changes one of these."""
        if self._view3d_settings_cache is None:
            store = self._settings_store
            self._view3d_settings_cache = (store.get_fg_root_path(), store.get_emitter_model_path(),
                                           store.get_aircraft_id(), store.get_custom_aircraft_dir())
        return self._view3d_settings_cache

    def _invalidate_view3d_settings(self, *_args) -> None:
        """Forgets the cached 3D View settings (any signal argument is ignored)."""
        self._view3d_settings_cache = None

    def _model_for_owner(self, owner_id: int | None, marker: MapMarker | None = None) -> dict | None:
        """The resolved 3D model dict ({"path", "offsets"}) the 3D View draws for an owner, or None when
        it has none: owner_id None is the SUT (its aircraft's model), an airborne emitter uses the
        app-wide emitter model setting, every other kind its Platform Profile. The Body Mask page's
        Generate button ray-casts the same model. marker: the owner's already-loaded marker, which the scene
        build passes so it does not re-read the whole marker table from the database once per emitter
        (that was ~0.3 ms each, 17 ms per scene at 64 emitters); None looks it up by id."""
        fg_root, airborne_model, aircraft_id, custom_dir = self._view3d_settings()
        if owner_id is None:
            return sut_model(aircraft_id, fg_root, custom_dir)
        if marker is None:
            marker = self._marker_by_id(owner_id)
        if marker is None:
            return None
        if marker.kind is MarkerKind.EMITTER_AIRBORNE:
            path = airborne_model
        else:
            path = self._platform_profile_store.get(marker.kind).model_path
        return resolve_model(path, fg_root) if path else None

    def view3d_scene(self, layers: dict) -> dict:
        """The 3D View's scene message: the SUT with its aircraft's model,
        every emitter with its model (an airborne emitter's is the
        app-wide emitter model setting, every other kind's its Platform
        Profile), the routes the 2D map previews, the map's active tile
        folders, the toolbar toggles and the trail length."""
        fg_root, airborne_model, aircraft_id, custom_dir = self._view3d_settings()
        self._prune_body_mask_bits()
        models = {}
        for marker in self._emitter_markers:
            if marker.id is None or marker.kind not in KIND_NAMES:
                continue
            models[marker.id] = self._model_for_owner(marker.id, marker)
        sut_points, emitter_points = self._map_panel.map_view.pattern_previews()
        routes = []
        if sut_points:
            routes.append(("sut", route_points(sut_points, sut_route_alt_m(self._last_aircraft_altitude_ft or 0.0))))
        for marker_id, points in emitter_points.items():
            state = self._airborne_emitter_state.get(marker_id)
            if state is not None and points:
                altitude_ft = state.get("target_altitude_ft", state["altitude_ft"])
                routes.append((str(marker_id), route_points(points, altitude_ft * 0.3048)))
        # Planned routes (group A) at their own altitudes, unless the
        # emitter is under live control (its live pattern is drawn above).
        for marker_id, state in self._airborne_emitter_state.items():
            plan = state.get("plan")
            if plan is not None and not state.get("live_override") and marker_id not in emitter_points:
                routes.append((str(marker_id), [(lat, lon, alt_ft * 0.3048) for lat, lon, alt_ft in plan.path_3d()]))
        # The SUT's scenario route, start point and waypoints at their
        # profile altitudes, while no live SUT pattern is drawn instead.
        info = self._scenario_info
        if not sut_points and self._scenario_route_usable(info):
            start = info.start_position
            corners = [(start.lat, start.lon)] + [(w.lat, w.lon) for w in info.route]
            routes.append(("sut", [(lat, lon, altitude_ft * 0.3048) for (lat, lon), (_d, altitude_ft, _s)
                                   in zip(corners, self._scenario_route_profile(info))]))
        basemap, labels = self._map_panel.map_view.active_tile_dirs()
        return build_scene(SceneInputs(
            markers=[self._marker_for_3d(marker) for marker in self._emitter_markers], models=models,
            sut_name=aircraft_id or "SUT",
            sut_model=sut_model(aircraft_id, fg_root, custom_dir),
            routes=routes, basemap=basemap, labels_dir=labels, layers=layers,
            trail_seconds=_VIEW3D_TRAIL_SECONDS, default_mast_height_m=_LOS_DEFAULT_MAST_HEIGHT_M,
            sut_graphics=info.sut_graphics if info is not None else None,
            fonts=info.fonts if info is not None else None,
            route_handles=self._route_handles(),
            units={"air": unit_of("altitude"), "ground": unit_of("height")},
            short_ids={m.id: identity.label for m in self._emitter_markers
                       if (identity := self._emitter_identity_registry.get(m.id)) is not None},
            # Encoded body masks per owner ("sut" for the SUT); only owners that have one.
            body_masks={("sut" if owner is None else owner):
                        [{"attachment_id": a.id, "bits": self._body_mask_bits(a.body_mask)}
                         for a in attachments if a.id is not None and a.body_mask is not None]
                        for owner, attachments in self._attachments_by_owner.items()
                        if any(a.id is not None and a.body_mask is not None for a in attachments)}))

    def _marker_for_3d(self, marker: MapMarker) -> MapMarker:
        """The marker as the 3D View should place it. The viewer stands a
        ground object on its terrain at the mast height, so a Facility at a
        fixed altitude is sent with the mast that reaches that altitude
        from this terrain (never below the ground). Other markers pass
        through unchanged."""
        if marker.altitude_msl_m is None:
            return marker
        grid = self._elevation_grid
        ground_m = grid.height_m(marker.lat, marker.lon) if grid is not None and grid.has_coverage(
            marker.lat, marker.lon) else 0.0
        return replace(marker, mast_height_agl_m=max(0.0, marker.altitude_msl_m - ground_m))

    def _body_mask_bits(self, mask) -> str:
        """The base64 bit string the scene message carries for a body mask. Encoding is ~0.27 ms per
        mask and the scene is rebuilt every 0.5 s, so the result is remembered per BodyMask object
        (kept alive alongside it so its id cannot be reused). _reload_attachments builds new
        objects, so an edited mask is re-encoded; view3d_scene calls _prune_body_mask_bits first."""
        entry = self._body_mask_bits_cache.get(id(mask))
        if entry is None or entry[0] is not mask:
            entry = self._body_mask_bits_cache[id(mask)] = (mask, body_mask_to_dict(mask)["bits"])
        return entry[1]

    def _prune_body_mask_bits(self) -> None:
        """Drops cached encodings of masks that are no longer attached to anything."""
        live = {id(a.body_mask) for attachments in self._attachments_by_owner.values()
                for a in attachments if a.body_mask is not None}
        for stale in [key for key in self._body_mask_bits_cache if key not in live]:
            del self._body_mask_bits_cache[stale]

    def view3d_masks(self) -> dict:
        """The 3D View's masks message: every ground or sea emitter whose horizon table is ready, with
        its .fcmask file and its viewshed settings; a missing table is requested (the next tick sends it
        once built). range_m, how far the viewshed and the fence are drawn, is the smaller of the table's
        reach and the emitter's range ring, or the table's reach when no ring is set."""
        grid = self._get_elevation_grid()
        entries = []
        for marker in self._emitter_markers:
            if marker.id is None or marker.kind is MarkerKind.EMITTER_AIRBORNE or marker.kind not in KIND_NAMES:
                continue
            mask = self._get_az_el_mask(marker, grid) if grid is not None else None
            path = self._mask_builder.file_for(marker.id)
            if mask is None or path is None:
                continue
            vs = marker.viewshed or {}
            reach = float(mask.table.ranges_m[-1])
            entries.append({"id": str(marker.id), "file": path.as_posix(), "viewshed": {
                "on": bool(vs.get("on", False)), "mode": vs.get("mode", "sut"),
                "height_m": float(vs.get("height_m", 1000.0)),
                "range_m": min(reach, marker.range_km * 1000.0) if marker.range_km else reach}})
        return build_masks(entries)

    def view3d_state(self) -> dict:
        """The 3D View's state message: the SUT's last telemetry pose,
        each airborne emitter's live pose, every radar and sensor beam
        (the same items as the 2D wedges) and the platform sensors'
        access lines to the SUT. With no telemetry (never connected, or
        disconnected) there is no SUT pose and no access line."""
        sample = self._last_sut_sample
        sut = None
        if sample is not None:
            sut = SutState(sample.latitude_deg, sample.longitude_deg, sample.altitude_ft * 0.3048,
                           sample.heading_deg, sample.pitch_deg, sample.roll_deg)
        airborne = {m.id: self._airborne_emitter_state[m.id] for m in self._emitter_markers
                    if m.kind is MarkerKind.EMITTER_AIRBORNE and m.id in self._airborne_emitter_state}
        now_s, items = self._coverage_items(terrain_heights=True)
        beams = []
        for item in items:
            owner = "sut" if item.owner_id is None else str(item.owner_id)
            beams.extend(beam_shapes(owner, item.attachment, item.observer, now_s, item.ref, item.antenna,
                                     item.radius_km * 1000.0))
        access = access_entries(self._attachment_readouts, self._attachments_by_owner) if sut is not None else []
        return build_state(StateInputs(time.monotonic(), sut, airborne, beams, access))

    def view3d_select(self, marker_id: int) -> None:
        """An object clicked in the 3D View: selected on the map and in the
        Object Browser, like a map click."""
        if self._marker_by_id(marker_id) is None:
            return
        self._map_panel.map_view.set_selected_marker(marker_id)
        self._on_map_marker_selected(marker_id)

    def view3d_edit(self, message: dict) -> None:
        """An object dragged in the 3D View, checked by validate_edit
        (EditRejected propagates to the controller, which shows why):
        an aircraft's drag or Shift+drag moves or raises its whole planned
        path (_move_aircraft_3d / _raise_aircraft_3d); a ground or sea
        object's move, turn or antenna height change (antenna_fields) is
        applied exactly like the Properties window's Apply."""
        markers = {m.id: m for m in self._emitter_markers if m.id is not None}
        marker_id, fields = validate_edit(message, markers)
        marker = markers[marker_id]
        if "offset_m" in fields:
            self._move_aircraft_3d(marker, *fields["offset_m"])
            return
        if "alt_delta_m" in fields and marker.kind is MarkerKind.EMITTER_AIRBORNE:
            self._raise_aircraft_3d(marker, fields["alt_delta_m"])
            return
        if "alt_delta_m" in fields:
            # The antenna went up or down: its mast height (or fixed
            # altitude) on the Position page changes by as much.
            mast = marker.mast_height_agl_m if marker.mast_height_agl_m is not None else _LOS_DEFAULT_MAST_HEIGHT_M
            fields = antenna_fields(mast, marker.altitude_msl_m, fields["alt_delta_m"],
                                    sea=marker.kind in (MarkerKind.EMITTER_MARINE, MarkerKind.EMITTER_SHIP))
        self._apply_marker_fields(marker_id, fields)
        # An open Properties window holds the old position in its form and
        # would write it back on its next Apply. Its form is updated in
        # place (position and facing only) rather than reloaded from the
        # store, so unapplied edits to other fields survive (like Rename's
        # guard, but without losing the user's work).
        window = self._properties_windows.window(("marker", marker_id))
        updated = self._marker_by_id(marker_id)
        if window is not None and updated is not None:
            for binding in window.bindings():
                if hasattr(binding, "update_position"):
                    binding.update_position(updated)

    def _flies_plan(self, marker: MapMarker) -> bool:
        """True when the aircraft follows its planned route (one is stored
        and no live command from the Flight Control window overrides it)."""
        state = self._airborne_emitter_state.get(marker.id)
        return (marker.planned_route is not None and state is not None
                and not state.get("live_override"))

    def _move_aircraft_3d(self, marker: MapMarker, north_m: float, east_m: float) -> None:
        """An aircraft dragged in the 3D View: its planned route (every
        waypoint, or a pattern's centre) moves by the drag, keeping its
        shape, and the aircraft carries on along the moved route at the
        current scenario time. Without a plan its live position moves, as
        the Flight Control window's Apply would move it."""
        if self._flies_plan(marker):
            self._store_planned_route(marker.id, offset_route(marker.planned_route, north_m, east_m))
            return
        state = self._airborne_emitter_state.get(marker.id)
        if state is None:
            return
        lat, lon = offset_point(state["lat"], state["lon"], north_m, east_m)
        self._on_airborne_emitter_edited(marker.id, lat, lon, state.get("target_altitude_ft", state["altitude_ft"]),
                                         state["heading_deg"], state["speed_kt"])

    def _raise_aircraft_3d(self, marker: MapMarker, delta_m: float) -> None:
        """An aircraft Shift+dragged in the 3D View: every altitude of its
        planned route shifts by delta_m (shift_route_altitude); without a
        plan its live target altitude does, inside the waypoint limits."""
        state = self._airborne_emitter_state.get(marker.id)
        if state is None:
            return
        delta_ft = delta_m / 0.3048
        if self._flies_plan(marker):
            self._store_planned_route(
                marker.id, shift_route_altitude(marker.planned_route, delta_ft, state["altitude_ft"]))
            return
        low, high = WAYPOINT_ALT_RANGE_FT
        target_ft = min(high, max(low, state.get("target_altitude_ft", state["altitude_ft"]) + delta_ft))
        self._on_airborne_emitter_edited(marker.id, state["lat"], state["lon"], target_ft,
                                         state["heading_deg"], state["speed_kt"])

    def _route_handles(self) -> list[tuple[str, list[tuple[float, float, float]]]]:
        """The route points the 3D View lets the user drag (Edit mode):
        each aircraft's planned waypoint route while it flies it (a
        pattern only moves with its aircraft), at the altitudes it passes
        them; and the SUT's scenario route - its start point first, then
        its waypoints - at their profile altitudes. validate_route_point
        numbers them the same way."""
        handles = []
        for marker in self._emitter_markers:
            route = marker.planned_route
            plan = self._airborne_emitter_state.get(marker.id, {}).get("plan")
            if (route is None or route.route_type != "waypoints" or plan is None
                    or not self._flies_plan(marker)):
                continue
            times = plan.arrival_times_sec
            handles.append((str(marker.id), [
                (w.lat, w.lon, plan.state_at(times[i]).altitude_ft * 0.3048 if i < len(times)
                 else (w.altitude_ft or 0.0) * 0.3048) for i, w in enumerate(route.waypoints)]))
        info = self._scenario_info
        if self._scenario_route_usable(info):
            start = info.start_position
            corners = [(start.lat, start.lon)] + [(w.lat, w.lon) for w in info.route]
            handles.append(("sut", [(lat, lon, altitude_ft * 0.3048) for (lat, lon), (_d, altitude_ft, _s)
                                    in zip(corners, self._scenario_route_profile(info))]))
        return handles

    def view3d_route_point(self, message: dict) -> None:
        """A route handle dragged in the 3D View, checked by
        validate_route_point (EditRejected propagates to the controller).
        A plain drag moves the point over the ground, as dragging it on the
        2D Map does; a Shift+drag sets its altitude. SUT index 0 is the
        scenario's start point."""
        counts = {owner: len(points) for owner, points in self._route_handles()}
        owner, index, fields = validate_route_point(message, counts)
        alt_ft = None
        if "alt_m" in fields:
            alt_ft = min(WAYPOINT_ALT_RANGE_FT[1], max(WAYPOINT_ALT_RANGE_FT[0], fields["alt_m"] / 0.3048))
        if owner != "sut":
            marker_id = int(owner)
            if alt_ft is None:
                self._on_planned_route_point_moved(marker_id, index, fields["lat"], fields["lon"])
                return
            route = self._marker_by_id(marker_id).planned_route
            waypoints = list(route.waypoints)
            waypoints[index] = replace(waypoints[index], altitude_ft=round(alt_ft))
            self._store_planned_route(marker_id, replace(route, waypoints=tuple(waypoints)))
            return
        info = self._scenario_info
        if index == 0:
            start = info.start_position
            start = replace(start, altitude_ft=round(alt_ft)) if alt_ft is not None else replace(
                start, lat=fields["lat"], lon=fields["lon"])
            self._store_scenario_route(replace(info, start_position=start))
        elif alt_ft is None:
            self._on_scenario_route_point_moved(index - 1, fields["lat"], fields["lon"])
        else:
            route = list(info.route)
            route[index - 1] = replace(route[index - 1], altitude_ft=round(alt_ft))
            self._store_scenario_route(replace(info, route=tuple(route)))

    def view3d_open_properties(self, message: dict) -> None:
        """An object double-clicked in the 3D View: opens its Properties
        window (the SUT's for "sut"), like a double-click in the Object
        Browser. An unknown id is ignored."""
        object_id = message.get("id")
        if object_id == "sut":
            self.open_sut_properties()
        elif isinstance(object_id, str) and object_id.isdigit() and self._marker_by_id(int(object_id)) is not None:
            self._on_object_properties_requested(int(object_id))

    def view3d_context(self, message: dict) -> None:
        """A right-click in the 3D View: shows the 2D Map's own right-click
        menu at the mouse (MapView.exec_context_menu), for the ground point
        clicked (none on the sky) and the object under it, with the 3D
        View's items first: Properties..., Look at and Hide in 3D on an
        object; Delete Waypoint on a route handle; Insert Waypoint Here on
        a route leg. Parts of the message that don't check out (an unknown
        object, a handle that no longer exists) are left out of the menu."""
        lat, lon = message.get("lat"), message.get("lon")
        try:
            lat, lon = lat_lon_pair([lat, lon], "position")
        except EditRejected:
            lat = lon = None  # the sky: only the 3D items
        marker, extra = None, []
        object_id = message.get("object_id")
        if object_id == "sut":
            extra.append(("Properties...", self.open_sut_properties))
        elif isinstance(object_id, str) and object_id.isdigit():
            marker = self._marker_by_id(int(object_id))
            if marker is not None and marker.kind in KIND_NAMES:
                marker_id = marker.id
                extra += [("Properties...", lambda: self._on_object_properties_requested(marker_id)),
                          ("Look at", lambda: self._view3d.look_at(str(marker_id))),
                          ("Hide in 3D", lambda: self._apply_marker_fields(
                              marker_id, {"graphics": with_changes(self._marker_by_id(marker_id).graphics,
                                                                   show_3d=False)}))]
        counts = {owner: len(points) for owner, points in self._route_handles()}

        def handle_at(part: dict | None, key: str) -> tuple[str, int] | None:
            """(owner, index) of a route handle or leg the message names, if it exists."""
            if not isinstance(part, dict):
                return None
            owner, index = part.get("owner"), part.get(key)
            if owner in counts and isinstance(index, int) and not isinstance(index, bool) \
                    and 0 <= index < counts[owner]:
                return owner, index
            return None

        point = handle_at(message.get("route"), "index")
        if point is not None and point != ("sut", 0):  # the start point can't be deleted
            extra.append(("Delete Waypoint", lambda: self._delete_route_point(*point)))
        leg = message.get("leg")
        leg_at = handle_at(leg, "after")
        if leg_at is not None:
            try:
                leg_lat, leg_lon = lat_lon_pair([leg.get("lat"), leg.get("lon")], "leg")
                extra.append(("Insert Waypoint Here", lambda: self._insert_route_point(*leg_at, leg_lat, leg_lon)))
            except EditRejected:
                pass
        x, y = message.get("screen_x"), message.get("screen_y")
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (x, y)):
            return
        if lat is None and not extra:
            return
        self._map_panel.map_view.exec_context_menu(QPoint(int(x), int(y)), lat, lon, marker, extra)

    def _delete_route_point(self, owner: str, index: int) -> None:
        """3D right-click > Delete Waypoint (route_point numbering). An
        aircraft's waypoint route keeps at least 2 waypoints and the SUT's
        scenario route at least 1 (clear it on its page); a refused delete
        says why on the 3D toolbar. A blank speed means "the previous
        waypoint's", so a deleted waypoint's speed passes to the next one
        when that has none (waypoint 1 of a planned route must have one).
        When the SUT route's last waypoint goes, the new last one keeps its
        flown altitude, since the last waypoint must have one (it is the
        end altitude)."""
        if owner != "sut":
            marker = self._marker_by_id(int(owner))
            route = marker.planned_route
            if len(route.waypoints) <= 2:
                self._view3d.panel.set_status("Not applied: a route needs at least 2 waypoints")
                return
            waypoints = list(route.waypoints)
            _pass_speed_on(waypoints, index)
            self._store_planned_route(marker.id, replace(route, waypoints=tuple(waypoints)))
            return
        info = self._scenario_info
        if len(info.route) <= 1:
            self._view3d.panel.set_status("Not applied: clear the route on the Scenario Route page instead")
            return
        profile = self._scenario_route_profile(info)
        route = list(info.route)
        _pass_speed_on(route, index - 1)
        if route[-1].altitude_ft is None:
            # profile[k] is handle k: handle len(route) is the new last waypoint.
            route[-1] = replace(route[-1], altitude_ft=round(profile[len(route)][1]))
        self._store_scenario_route(replace(info, route=tuple(route)))

    def _insert_route_point(self, owner: str, after: int, lat: float, lon: float) -> None:
        """3D right-click on a route leg > Insert Waypoint Here: a new
        waypoint at lat/lon after handle `after` (route_point numbering),
        at the average altitude of the leg's two ends when both have one
        (blank otherwise, so it is filled in between them), with no speed
        of its own."""
        lat, lon = round(lat, 6), round(lon, 6)
        if owner != "sut":
            marker = self._marker_by_id(int(owner))
            route = marker.planned_route
            # The leg after the last waypoint is a repeating route's closing leg back to waypoint 1.
            nxt = route.waypoints[(after + 1) % len(route.waypoints)]
            ends = [route.waypoints[after].altitude_ft, nxt.altitude_ft]
            altitude = round(sum(ends) / 2) if None not in ends else None
            waypoints = route.waypoints[:after + 1] + (PlannedWaypoint(lat, lon, altitude),) \
                + route.waypoints[after + 1:]
            self._store_planned_route(marker.id, replace(route, waypoints=waypoints))
            return
        info = self._scenario_info
        altitudes = [info.start_position.altitude_ft] + [w.altitude_ft for w in info.route]
        ends = altitudes[after:after + 2]
        altitude = round(sum(ends) / 2) if len(ends) == 2 and None not in ends else None
        route = list(info.route)
        route.insert(after, RouteWaypoint(lat, lon, altitude))
        self._store_scenario_route(replace(info, route=tuple(route)))

    def _store_scenario_route(self, info: ScenarioInfo) -> None:
        """Stores a scenario whose start point or route was edited outside
        its pages (the 3D View): marks it modified, redraws the route and
        refreshes open Start Position / Scenario Route pages unless they
        hold unapplied edits."""
        self._scenario_info = info
        self._set_scenario_modified(True)
        self._refresh_scenario_route_map()
        window = self._properties_windows.window("sut")
        if window is not None:
            window.start_position_binding.reload_if_clean()
            window.scenario_route_binding.reload_if_clean()

    def view3d_selected_id(self) -> str | None:
        """The selected emitter's id for Look at selected, or None when
        nothing (or a waypoint, the scenario or the SUT row) is selected."""
        object_id = self._selected_object_id
        if object_id is None or object_id < 1:
            return None
        marker = self._marker_by_id(object_id)
        return str(object_id) if marker is not None and marker.kind in KIND_NAMES else None

    def _evaluate_attachment(self, attachment: Attachment, evaluate, fallback):
        """Returns evaluate() (one radar_detects, rwr_hears or
        sensor_detects call for attachment). If it raises ValueError,
        OverflowError or ZeroDivisionError - values the detection maths
        can't take, such as a receiver bandwidth of 0 or a huge transmit
        power that reached the cache without validation - it returns
        fallback instead, so only this attachment's result is blank and
        every other attachment and platform is still computed this tick.
        The error is logged once per attachment id, not on every tick.
        Any other exception still propagates."""
        try:
            return evaluate()
        except (ValueError, OverflowError, ZeroDivisionError):
            if attachment.id not in self._logged_invalid_attachment_ids:
                self._logged_invalid_attachment_ids.add(attachment.id)
                logger.exception("Detection skipped for attachment %r (id %s): invalid values",
                                 attachment.name, attachment.id)
            return fallback

    def _ref_az_el(
        self, sensor: Attachment, observer: EndState, sut: EndState | None, platforms: dict[int, EndState],
    ) -> tuple[float, float] | None:
        """_ref_az_el_for a targeted sensor's target_ref."""
        return self._ref_az_el_for(sensor.sensor.target_ref, observer, sut, platforms)

    # ------------------------------------------------------------ PDW stream
    def _init_pdw_stream(self) -> None:
        """Fills the PDW Stream dock from the saved settings, loads RF
        Studio and connects the dock; a 2 Hz timer refreshes its figures."""
        panel = self._pdw_stream_panel
        saved = self._settings_store.get_rf_studio_folder()
        panel.load_settings(self._settings_store.get_pdw_stream_settings())
        if saved:
            panel.set_rf_studio_folder(saved)
            self._load_rf_studio()
        else:
            # Never import code from a guessed folder: the copy beside the
            # project is only suggested, and loads once the user confirms it.
            panel.set_rf_studio_folder(default_rf_studio_folder())
            panel.set_rf_studio(False, "Confirm RF Studio's folder: press Enter in the folder box, or Browse...")
        panel.rf_studio_folder_changed.connect(self._on_rf_studio_folder_changed)
        panel.start_requested.connect(self._on_pdw_start_requested)
        panel.stop_requested.connect(self.stop_pdw_stream)
        panel.test_requested.connect(self._on_pdw_test_requested)
        self._pdw_stats_timer = QTimer(self)
        self._pdw_stats_timer.setInterval(500)
        self._pdw_stats_timer.timeout.connect(self._refresh_pdw_stats)

    def _load_rf_studio(self) -> None:
        """Imports RF Studio from the dock's folder; without it streaming
        and the UXG binary format are disabled, with the reason."""
        result = load_rf_studio(self._pdw_stream_panel.rf_studio_folder())
        self._rf_studio = None if isinstance(result, str) else result
        self._pdw_stream_panel.set_rf_studio(self._rf_studio is not None, result if isinstance(result, str) else "")

    def _on_rf_studio_folder_changed(self, folder: str) -> None:
        self._settings_store.set_rf_studio_folder(folder)
        self._load_rf_studio()

    def _on_pdw_test_requested(self, settings: dict) -> None:
        """Test connection: shows the UXG's *IDN? and mode, or why not."""
        try:
            text = test_connection(self._rf_studio, settings["host"], settings["scpi_port"])
        except UxgError as exc:
            text = str(exc)
        self._pdw_stream_panel.show_status(text)

    def _all_radar_rates(self) -> list[RadarSource]:
        """Every enabled radar on a placed platform as a RadarSource with no
        power (only its PRI matters), for the PDW-rate check at Start."""
        sources = []
        for marker in self._emitter_markers:
            for radar in self._attachments_by_owner.get(marker.id, []):
                if radar.type is AttachmentType.RADAR and radar.enabled:
                    try:
                        sources.append(RadarSource(radar.id, f"{marker.name} / {radar.name}", 0.0,
                                                   radar_rf_value(radar.radar, "pri_us"), 0.0, lambda _t: None))
                    except (KeyError, TypeError):
                        continue
        return sources

    def _pdw_rate_limit(self) -> float:
        """The PDW/s ceiling for any run: RF Studio's LAN limit when it is
        loaded, else the same 750k built in (MAX_PDW_RATE)."""
        return self._rf_studio.pdw.LAN_PDW_RATE if self._rf_studio is not None else MAX_PDW_RATE

    def _on_pdw_start_requested(self, settings: dict) -> None:
        """Start: checks the scenario, the dump file and the PDW rate (at
        most the UXG's LAN limit), makes the stream and/or dump and starts
        them at the current scenario time, then locks the speed to 1x."""
        panel = self._pdw_stream_panel
        self._settings_store.set_pdw_stream_settings(settings)
        streaming = settings["mode"] == "stream" and self._rf_studio is not None
        if self._scenario_info is None:
            panel.show_status("Open a scenario first.")
            return
        if not streaming and not settings["record"]:
            panel.show_status("Tick 'Record a dump', or choose Stream to UXG.")
            return
        if settings["record"] and not settings["path"]:
            panel.show_status("Choose the dump file first.")
            return
        if streaming and not settings["host"]:
            panel.show_status("Enter the UXG's host first.")
            return
        limit = self._pdw_rate_limit()
        radars = self._all_radar_rates()
        if pdw_rate(radars) > limit:
            names = ", ".join(f"{label} ({rate:,.0f}/s)" for label, rate in busiest(radars))
            panel.show_status(f"Refused: {pdw_rate(radars):,.0f} PDW/s is over the UXG's {limit:,.0f}. "
                              f"Busiest: {names}.")
            return
        dump = None
        if settings["record"]:
            dump = PdwDump(settings["path"], settings["format"], 0, self._rf_studio)
            if dump.error:
                panel.show_status(dump.error)
                return
        stream = UxgStream(self._rf_studio, settings["host"], settings["scpi_port"], settings["stream_port"],
                           settings["lead_ms"] / 1000.0, settings["max_level_dbm"], settings["offset_db"],
                           settings["rf_on"]) if streaming else None
        session = PdwSession(settings["sensitivity_dbm"], settings["lead_ms"] / 1000.0, stream, dump)
        try:
            session.start(self._sim_elapsed_clock.now())
        except UxgError as exc:
            if dump is not None:
                dump.close()
            panel.show_status(str(exc))
            box = QMessageBox(QMessageBox.Warning, "PDW stream", str(exc), parent=self)
            box.setTextFormat(Qt.PlainText)   # the UXG's error text is shown as typed, never as HTML
            box.exec()
            return
        self._pdw_session = session
        self._pdw_failed_radar_ids.clear()
        self._last_los_check_time = 0.0       # the sources are built on the next tick
        # The UXG plays in real time: the scenario runs at 1x while streaming.
        if streaming and self._sim_speed != 1:
            if self._autopilot is not None:
                self._autopilot.set_sim_speed(1)
            self._apply_sim_rate(1.0)
        if streaming:
            self._animation_toolbar.set_speed_locked("the UXG plays in real time")
        panel.set_running(True)
        panel.show_status("Streaming to the UXG" + (" and recording" if dump else "") if streaming else "Recording")
        self._pdw_stats_timer.start()

    def stop_pdw_stream(self) -> None:
        """Stops the PDW run, if any: the stream (UXG out of streaming) and
        the dump (file closed), then unlocks the speed and shows the dump's
        note. Called by Stop, Reset to Start, closing the scenario and
        closing FlightCore."""
        session = self._pdw_session
        if session is None:
            return
        self._pdw_session = None
        self._pdw_sources = []
        note = session.stop()
        self._pdw_stats_timer.stop()
        self._animation_toolbar.set_speed_locked(None)
        self._pdw_stream_panel.set_running(False)
        self._pdw_stream_panel.show_stats(session.stats(), session.radar_table())
        self._pdw_stream_panel.show_status("Stopped. " + note if note else "Stopped.")

    def _refresh_pdw_stats(self) -> None:
        """The dock's live figures and per-radar table (2 Hz)."""
        if self._pdw_session is not None:
            self._pdw_stream_panel.show_stats(self._pdw_session.stats(), self._pdw_session.radar_table())

    def _build_pdw_sources(self, placed, platforms: dict, sut: EndState, line_of_sight, env,
                           now_s: float) -> list[RadarSource]:
        """One RadarSource per enabled radar on a placed platform that has
        line of sight to the SUT, with this tick's geometry (plan ruling 1).
        A radar whose pulse maths raises is skipped and logged once."""
        sources = []
        for marker, state in placed:
            radars = [a for a in self._attachments_by_owner.get(marker.id, [])
                      if a.type is AttachmentType.RADAR and a.enabled]
            if not radars or not line_of_sight(marker.id, None):
                continue
            for radar in radars:
                try:
                    antenna = self._antenna_for(radar)
                    source = radar_source(radar, antenna, f"{marker.name} / {radar.name}", state,
                                          sut, self._track_az_el(antenna, state, sut, platforms), env)
                    source.power_at(now_s)      # the maths is tried once here, not inside every window
                except Exception:
                    if radar.id not in self._pdw_failed_radar_ids:
                        self._pdw_failed_radar_ids.add(radar.id)
                        logger.exception("PDW stream: radar %r (id %s) skipped, its values can't be used",
                                         radar.name, radar.id)
                    continue
                sources.append(source)
        return sources

    def _antenna_for(self, radar: Attachment) -> AntennaSettings | None:
        """The radar's resolved antenna (resolve_antenna over its owner's
        attachments). A link that names no antenna on the owner gives None
        (plan ruling 9: detection then treats the radar as all-round, C1's
        behaviour); that is logged once per radar."""
        antenna = resolve_antenna(radar, self._attachments_by_owner.get(radar.owner_marker_id, []))
        if antenna is None and radar.id not in self._logged_dangling_link_ids:
            self._logged_dangling_link_ids.add(radar.id)
            logger.warning("Radar %r (id %s) links to antenna %r, which its owner doesn't have; treated as all-round",
                           radar.name, radar.id, radar.radar.antenna_link)
        return antenna

    def _track_az_el(
        self, antenna: AntennaSettings | None, observer: EndState, sut: EndState | None, platforms: dict[int, EndState],
    ) -> tuple[float, float] | None:
        """The direction from observer to a tracking antenna's target_ref
        object (_ref_az_el_for), or None for an antenna that doesn't track."""
        if antenna is None or antenna.scan != SCAN_TRACK:
            return None
        return self._ref_az_el_for(antenna.target_ref, observer, sut, platforms)

    def _ref_az_el_for(
        self, target_ref: str | None, observer: EndState, sut: EndState | None, platforms: dict[int, EndState],
    ) -> tuple[float, float] | None:
        """Azimuth/elevation from observer to the object named by target_ref
        ("sut" or "marker:<id>"), or None when that object isn't
        known this tick (no SUT telemetry, platform deleted) or is the
        observer itself (a sensor or antenna on the SUT aimed at "sut", or a
        platform one aimed at its own platform). There is no direction from an
        object to itself, so sensor_detects then reports "target not
        found" instead of silently looking due north and level."""
        target = sut if target_ref == TARGET_SUT else platforms.get(target_marker_id(target_ref))
        if target is None or target is observer:
            return None
        azimuth, elevation, _slant = target_az_el_range(observer, target)
        return azimuth, elevation

    def _rwr_blip_label(self, marker: MapMarker, radar: Attachment) -> str:
        """The RWR scope label for one platform radar: the platform's label
        ("S1") when it has one radar, "S1·R2" when it has several (R = the
        radar's place among that platform's radars)."""
        label = self._label_for_marker(marker.id)
        radars = [a for a in self._attachments_by_owner.get(marker.id, []) if a.type is AttachmentType.RADAR]
        if len(radars) <= 1:
            return label
        return f"{label}·R{radars.index(radar) + 1}"

    def _on_rwr_scope_range_changed(self, range_km: float) -> None:
        """RwrScopePanel's range dropdown - persisted so the chosen scope
        range survives a restart."""
        self._settings_store.set_rwr_scope_range_km(range_km)

    def _label_for_marker(self, marker_id: int) -> str:
        """The emitter's per-kind identity label ("A1"/"S1"/"M1"/"SH1",
        via the shared EmitterIdentityRegistry - every emitter kind has
        one, see that module). Falls back to the plain MapMarker.name,
        then a bare "#<id>", in the defensive case an identity or the
        marker itself can no longer be found (shouldn't happen:
        covered_marker_ids is always derived from self._emitter_markers
        in the same tick that calls this)."""
        identity = self._emitter_identity_registry.get(marker_id)
        if identity is not None:
            return identity.label
        marker = next((m for m in self._emitter_markers if m.id == marker_id), None)
        return marker.name if marker is not None else f"#{marker_id}"

    # -- Coverage Figures of Merit -------------------------------------------

    def _on_coverage_start_requested(self) -> None:
        self._coverage_tracker.start()
        # Always None on (re)start, whether this is the very first Start
        # ever or a resume after Stop - a stale timestamp here would
        # measure the paused wall-clock gap as elapsed time on the very
        # next tick, wrongly counting however long the pause lasted.
        self._coverage_last_tick_mono = None
        self._refresh_coverage_readout()
        self._refresh_chain_readout()

    def _on_coverage_stop_requested(self) -> None:
        self._coverage_tracker.stop()
        # Chains (multi-hop access) shares this same Start/Stop/Reset
        # session - Stop pauses it too, closing every open interval
        # rather than silently leaving one open across the pause (see
        # the design spec's own Semantics section for why).
        self._chain_tracker.pause(time.time())
        self._refresh_coverage_readout()
        self._refresh_chain_readout()

    def _on_coverage_reset_requested(self) -> None:
        self._coverage_tracker.reset()
        self._coverage_last_tick_mono = None
        self._chain_tracker.reset()
        self._refresh_coverage_readout()
        self._refresh_chain_readout()

    def _refresh_coverage_readout(self) -> None:
        tracker = self._coverage_tracker
        if tracker.total_elapsed_sec == 0.0 and not tracker.is_running:
            text = "Covered: -- (not started)"
        else:
            pct = round(tracker.coverage_fraction * 100.0)
            text = (
                f"Covered: {pct}% "
                f"({_format_mm_ss(tracker.covered_sec)} / {_format_mm_ss(tracker.total_elapsed_sec)})"
            )
        self._emitters_panel.set_coverage_readout(text, tracker.is_running)

    def _refresh_chain_readout(self) -> None:
        open_events = self._chain_tracker.open_events
        real_labels = sorted(e.label for e in open_events if e.marker_id is not None)
        if real_labels:
            text = f"Covered by: {', '.join(real_labels)}"
        elif any(e.marker_id is None for e in open_events):
            text = "GAP - no coverage"
        else:
            text = "-- (not started)"
        self._emitters_panel.set_chain_readout(text)
        self._emitters_panel.set_chain_log(self._chain_tracker.all_events, time.time())

    def _on_chain_log_export_requested(self, out_path: str) -> None:
        events = self._chain_tracker.all_events
        try:
            if out_path.lower().endswith(".csv"):
                _write_chain_log_csv(events, out_path, time.time())
            else:
                _write_chain_log_excel(events, out_path, time.time())
        except Exception as exc:  # noqa: BLE001 - surface any export failure to the user
            logger.exception("Chain log export failed (%s)", out_path)
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete", f"Exported {len(events)} chain log entries to:\n{out_path}")

    def _refresh_emitters_panel(self, lat: float, lon: float, heading_deg: float) -> None:
        """Pushes the latest readings and detection results into the
        Emitters dock's results tree: one row per emitter (its combined
        values), one child row per attached radar/sensor. Called from
        _on_sample, once per telemetry packet."""
        self._emitters_panel.refresh(
            compute_emitter_readings(lat, lon, heading_deg, self._emitter_markers),
            self._airborne_emitter_state,
            self._sut_detection_by_marker_id,
            self._sut_rwr_by_marker_id,
            self._emitter_rwr_by_marker_id,
            self._eoir_by_marker_id,
            self._signal_dbm_by_marker_id,
            sut_detects_by_marker_id=self._sut_detects_by_marker_id,
            sensor_seen_by_marker_id=self._sensor_seen_by_marker_id,
            attachments_by_owner=self._attachments_by_owner,
            attachment_readouts=self._attachment_readouts,
            link_tick=self._link_tick,
        )

    def _on_pdw_export_requested(self) -> None:
        """Export PDW dump... (PDW live-stream spec 2.6), from the Emitters
        panel's right-click menu or Analysis: asks for a Flight Log session
        and a format, then rebuilds that session's pulses from its logged
        positions for every enabled radar in the scenario
        (export_session_pdws), behind a cancellable progress bar. The PDW
        Stream dock's sensitivity applies. Read-only against the log."""
        uxg_reason = "" if self._rf_studio is not None else "Needs RF Studio: set its folder in the PDW Stream dock."
        dialog = ExportPdwDialog(self._log_sessions, uxg_reason, self)
        accepted = dialog.exec() == QDialog.Accepted
        session_id, path, fmt = dialog.selected_session_id(), dialog.selected_save_path(), dialog.selected_format()
        dialog.deleteLater()
        if not accepted or session_id is None or path is None:
            return
        radars = [(marker.id, radar, self._antenna_for(radar), f"{marker.name} / {radar.name}")
                  for marker in self._emitter_markers
                  for radar in self._attachments_by_owner.get(marker.id, [])
                  if radar.type is AttachmentType.RADAR and radar.enabled]
        rates = self._all_radar_rates()
        elevation_grid = self._get_elevation_grid()
        if not radars:
            message = "No enabled radar in the scenario to export."
        elif pdw_rate(rates) > self._pdw_rate_limit():
            message = (f"Not exported: the radars ask for {pdw_rate(rates):,.0f} PDW/s, over the limit of "
                       f"{self._pdw_rate_limit():,.0f}.")
        elif elevation_grid is None:
            message = "Not exported: the terrain isn't loaded yet, so line of sight can't be checked."
        else:
            message = ""
        if message:
            self.statusBar().showMessage(message, 8000)
            return

        def line_of_sight(tx: EndState, sut: EndState) -> bool:
            # The straight-line terrain check for every pair and second.
            return check_access_straight_line(tx.lat, tx.lon, tx.height_m, sut.lat, sut.lon, sut.height_m,
                                              elevation_grid).visible

        conn = database.connect(self._db_path)
        try:
            sut_rows = database.fetch_session_samples(conn, session_id)
            emitter_rows = database.fetch_session_emitter_samples(conn, session_id)
        finally:
            conn.close()
        dump = PdwDump(path, fmt, 0, self._rf_studio)
        if dump.error:
            self.statusBar().showMessage(dump.error, 8000)
            return
        progress = QProgressDialog("Building the PDW dump...", "Cancel", 0, 1, self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(500)

        def step(done_s: int, total_s: int) -> bool:
            # One call per session second: move the bar, keep the window
            # responsive, and stop when Cancel is pressed.
            progress.setMaximum(total_s)
            progress.setValue(done_s)
            QApplication.processEvents()
            return not progress.wasCanceled()

        try:
            export_session_pdws(sut_rows, emitter_rows, radars, line_of_sight, self._rf_environment(), dump,
                                self._settings_store.get_pdw_stream_settings()["sensitivity_dbm"],
                                track_for=self._track_az_el, progress=step)
            failed = False
        except Exception:
            logger.exception("PDW dump of session %s failed", session_id)
            failed = True
        cancelled = progress.wasCanceled()
        progress.close()
        note = dump.close()
        if failed:
            note = "PDW dump failed (a radar's values can't be used; see the log). " + note
        elif cancelled:
            note = "Cancelled: " + note
        self.statusBar().showMessage(note, 10000)

    def _update_los_readings(self) -> None:
        """Line-of-sight (fgcore.los.engine), throttled to
        _LOS_CHECK_INTERVAL_SEC (called from _on_airborne_emitter_tick,
        same as the Cross-Reference table's own throttle - see that call
        site's comment for the profiling reasoning this mirrors): SUT-vs-
        each-emitter, AND (mirroring compute_emitter_cross_readings' own
        "every unordered pair, not just vs. the aircraft" generalization)
        every emitter-vs-emitter pair. Ground/marine/ship emitters use a
        cached AzElMask (STK's own technique - see architecture.md) as the
        observer whenever one side of a pair is fixed; airborne-vs-
        airborne uses the straight-line terrain check since neither side
        is a fixed facility a mask would suit."""
        elevation_grid = self._get_elevation_grid()
        if elevation_grid is None:
            return

        sut = self._sut_end_state()
        rf_environment = self._rf_environment()
        if sut is not None:
            sut = self._with_agl(sut, elevation_grid)
            sut_lat, sut_lon, sut_height_m = sut.lat, sut.lon, sut.height_m
            # The SUT's detecting attachments (radars, sensors, antennas as
            # before); its transmitters and receivers detect nothing, so a
            # comm-only SUT leaves "SUT detects" at "--" as it was.
            sut_attachments = [a for a in self._attachments_by_owner.get(None, [])
                               if a.type not in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)]
            sut_radars = [a for a in sut_attachments if a.type is AttachmentType.RADAR]
            # "Scenario default" or an unknown preset: the scenario's RCS.
            scenario_rcs = rf_environment.rcs if rf_environment is not None else None
            sut_rcs = resolve_rcs(self._settings_store.get_sut_rcs_preset_id(), scenario_rcs)
            sut_ir = EOIR_SIGNATURE_PRESETS.get(self._settings_store.get_sut_eoir_signature_preset_id())
            profiles = {kind: self._platform_profile_store.get(kind) for kind in
                        (MarkerKind.EMITTER_STATIC, MarkerKind.EMITTER_AIRBORNE, MarkerKind.EMITTER_MARINE,
                         MarkerKind.EMITTER_SHIP)}
            now_s = self._sim_elapsed_clock.now()
            # Pass 1: every platform's end state, so sensors targeted at a
            # platform ("marker:<id>") can find it in pass 2.
            platforms: dict[int, EndState] = {}
            placed: list[tuple[MapMarker, EndState]] = []
            for marker in self._emitter_markers:
                if marker.id is None:
                    continue
                pos = self._emitter_lat_lon_height_m(marker, elevation_grid)
                if pos is None:
                    continue
                state = self._with_agl(self._platform_end_state(marker, *pos), elevation_grid)
                platforms[marker.id] = state
                placed.append((marker, state))
            # Every owner's end state (None = the SUT) and one line-of-sight
            # callback, memoised for this tick, shared by the comm links,
            # the ESM receivers and the jammers (C3 spec 2.2, 4.2).
            owners: dict[int | None, EndState] = {None: sut, **platforms}
            line_of_sight = self._owner_line_of_sight(owners, {m.id: m for m, _state in placed}, elevation_grid)
            if self._pdw_session is not None:
                self._pdw_sources = self._build_pdw_sources(placed, platforms, sut, line_of_sight, rf_environment, now_s)
                # A radar edited mid-run (a shorter PRI) can push the rate
                # over the limit checked at Start: stop rather than loop.
                if pdw_rate(self._pdw_sources) > self._pdw_rate_limit():
                    self.stop_pdw_stream()
                    self._pdw_stream_panel.show_status(
                        f"Stopped: the radars now ask for {pdw_rate(self._pdw_sources):,.0f} PDW/s, "
                        f"over the limit of {self._pdw_rate_limit():,.0f}.")
            # Communication links and ESM receivers (C3 spec 2.10, 4.6)
            # come first: an owner with an enabled ESM receiver takes its
            # RWR from it in the loop below (esm_heard: owner -> ids of the
            # emitters its ESM receivers hear). Any failure is logged once
            # and clears the links; those owners then use the RWR model.
            esm_heard: dict = {}
            try:
                esm_heard = self._update_comm_links(sut, platforms, owners, line_of_sight, now_s)
            except Exception:
                if not self._comm_links_failed:
                    logger.exception("Comm link evaluation failed; links are cleared until it works again")
                self._clear_comm_links()
                self._comm_links_failed = True
            # (jammer owner, victim owner) for every radar a jammer jams
            # (J/N > 0 dB), drawn on the map with the comm jam lines.
            radar_jam_pairs: set = set()
            readouts: dict[int, AttachmentReadout] = {}
            blips: dict[int, RadarBlip] = {}
            for marker, platform in placed:
                # Terrain line of sight between this platform and the SUT:
                # an aircraft uses the straight-line check, a ground/sea
                # platform its cached Az-El mask (whose reading is also the
                # ground receiver's RWR reading in direction 3).
                if platform.is_airborne:
                    reading = check_access_straight_line(
                        sut_lat, sut_lon, sut_height_m, platform.lat, platform.lon, platform.height_m, elevation_grid,
                    )
                    ground_reading = None
                else:
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    if mask is not None:
                        reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
                    else:  # table still building: the exact (slower) straight-line check, emitter -> SUT
                        reading = check_access_straight_line(
                            platform.lat, platform.lon, platform.height_m, sut_lat, sut_lon, sut_height_m,
                            elevation_grid,
                        )
                    ground_reading = reading
                attachments = self._attachments_by_owner.get(marker.id, [])
                bearing_sut_to_platform = initial_bearing_deg(sut_lat, sut_lon, platform.lat, platform.lon)
                # The SUT as this platform's radar target. Before its first
                # telemetry heading arrives, the SUT is taken to point
                # straight at this platform (heading = bearing SUT ->
                # platform), so the RCS is read nose-on (aspect 0), as the
                # old per-marker detection did; rcs_toward would otherwise
                # use the mean RCS for a target with no heading.
                sut_as_target = sut if sut.heading_deg is not None else replace(sut, heading_deg=bearing_sut_to_platform)
                # The jammers this platform's radars hear while looking at
                # the SUT (C3 spec 4.2): a jammer on the SUT is
                # self-protection, any other stand-off.
                platform_jammers = jammer_sources(owners, self._attachments_by_owner, line_of_sight, now_s,
                                                  marker.id, None, rf_environment) if any(
                    a.type is AttachmentType.RADAR for a in attachments) else []
                # Directions 1 and 2: each platform attachment detects the
                # SUT; the SUT's RWR hears each radiating platform radar.
                # Each call goes through _evaluate_attachment, so one
                # attachment with values the maths can't take blanks only
                # its own readout instead of stopping the whole tick.
                for attachment in attachments:
                    if attachment.type is AttachmentType.ANTENNA:
                        # An antenna detects nothing and has no readout.
                        continue
                    if attachment.type is AttachmentType.RADAR:
                        antenna = self._antenna_for(attachment)
                        track = self._track_az_el(antenna, platform, sut, platforms)
                        if sut_rcs is None:
                            result = AttachmentResult(False, None, None, REASON_NO_SIGNATURE)
                        else:
                            result = self._evaluate_attachment(
                                attachment,
                                lambda: radar_result(attachment, antenna, platform, sut_as_target, "sut", sut_rcs,
                                                     reading, now_s, track, self._sweep_tracker, platform_jammers,
                                                     effective_body_mask(attachment, attachments), rf_environment),
                                _INVALID_ATTACHMENT_RESULT,
                            )
                        radar_jam_pairs.update((source.owner, marker.id) for source in platform_jammers
                                               if source.attachment_id in result.jammed_by)
                        # An ESM receiver on the SUT replaces its RWR model
                        # (C3 spec 4.6): heard when any of them hears this
                        # radar. It already read this radar's sweep memory
                        # under the same key, so rwr_result isn't called too.
                        if None in esm_heard:
                            heard = attachment.id in esm_heard[None]
                        else:
                            heard = self._evaluate_attachment(
                                attachment,
                                lambda: rwr_result(sut, platform, attachment, antenna, elevation_grid, now_s, track,
                                                   self._sweep_tracker, "sut",
                                                   body_mask=effective_body_mask(attachment, attachments)),
                                False,
                            )
                        if heard:
                            # True SUT-to-platform bearing, computed
                            # independently of reading.azimuth_deg (see
                            # RadarBlip's own docstring for why that field
                            # can't be reused directly here).
                            blips[attachment.id] = RadarBlip(
                                azimuth_deg=bearing_sut_to_platform, range_km=reading.slant_range_km,
                                label=self._rwr_blip_label(marker, attachment), kind=marker.kind,
                            )
                    elif attachment.type is AttachmentType.SENSOR:
                        result = self._evaluate_attachment(
                            attachment,
                            lambda: sensor_detects(
                                attachment, platform, sut, sut_ir, elevation_grid, now_s,
                                self._ref_az_el(attachment, platform, sut, platforms),
                            ),
                            _INVALID_ATTACHMENT_RESULT,
                        )
                        heard = None
                    else:
                        continue
                    readouts[attachment.id] = AttachmentReadout(
                        result.pd, result.signal_dbm, heard, result.detected, result.reason,
                        result.gain_rel_db, result.main_lobe, result.painted_age_s,
                        result.js_db, result.burn_through_km, result.jammed_by, result.blocked_at,
                    )
                combined = combine_platform(attachments, readouts)
                for target_dict, value in (
                    (self._sut_detection_by_marker_id, combined.detection_pd),
                    (self._signal_dbm_by_marker_id, combined.signal_dbm),
                    (self._sut_rwr_by_marker_id, combined.sut_rwr),
                    (self._eoir_by_marker_id, combined.eoir_pd),
                    (self._sensor_seen_by_marker_id, combined.sensor_seen),
                ):
                    if value is None:
                        target_dict.pop(marker.id, None)
                    else:
                        target_dict[marker.id] = value
                # Direction 3: the platform's RWR hears any radiating SUT
                # radar. A ground/sea platform passes its Az-El mask
                # reading as ground_reading (line of sight AND sector AND
                # the SUT radar's intercept range); its sector is its first
                # radar's facing/sector (where the old platform-level
                # facing migrated to); no radar = all-round. An aircraft
                # uses the antenna-array model with its own heading. A
                # platform with an enabled ESM receiver hears a SUT radar
                # when any of its ESM receivers does (C3 spec 4.6).
                if sut_radars and marker.id in esm_heard:
                    self._emitter_rwr_by_marker_id[marker.id] = any(
                        radar.id in esm_heard[marker.id] for radar in sut_radars)
                elif sut_radars:
                    first_radar = next((a for a in attachments if a.type is AttachmentType.RADAR), None)
                    sector = antenna_sector(self._antenna_for(first_radar)) if first_radar is not None else None
                    heard_any = False
                    for radar in sut_radars:
                        sut_antenna = self._antenna_for(radar)
                        sut_track = self._track_az_el(sut_antenna, sut, sut, platforms)
                        # Every radar is evaluated (no short-circuit): a skipped
                        # radar would not touch its sweep memory and lose it.
                        heard = self._evaluate_attachment(
                            radar,
                            lambda: rwr_result(platform, sut, radar, sut_antenna, elevation_grid, now_s, sut_track,
                                               self._sweep_tracker, marker.id, ground_reading=ground_reading,
                                               receiver_sector=sector,
                                               body_mask=effective_body_mask(radar, sut_attachments)),
                            False,
                        )
                        heard_any = heard_any or heard
                    self._emitter_rwr_by_marker_id[marker.id] = heard_any
                else:
                    self._emitter_rwr_by_marker_id.pop(marker.id, None)
                # Direction 4: any SUT attachment detects this platform,
                # using the platform type's RCS / IR signature.
                if sut_attachments:
                    profile = profiles[marker.kind]
                    platform_rcs = resolve_rcs(profile.rcs_preset_id, scenario_rcs)
                    platform_ir = EOIR_SIGNATURE_PRESETS.get(profile.ir_signature_preset_id)
                    detects = False
                    # The jammers the SUT's radars hear while looking at
                    # this platform: one on this platform is self-protection.
                    sut_jammers = jammer_sources(owners, self._attachments_by_owner, line_of_sight, now_s,
                                                 None, marker.id, rf_environment) if sut_radars else []
                    for attachment in sut_attachments:
                        if attachment.type is AttachmentType.RADAR:
                            if platform_rcs is not None:
                                sut_antenna = self._antenna_for(attachment)
                                sut_track = self._track_az_el(sut_antenna, sut, sut, platforms)
                                # Evaluated even when an earlier attachment already
                                # detected, so its sweep memory is kept.
                                sut_result = self._evaluate_attachment(
                                    attachment,
                                    lambda: radar_result(attachment, sut_antenna, sut, platform, marker.id,
                                                         platform_rcs, reading, now_s, sut_track, self._sweep_tracker,
                                                         sut_jammers, effective_body_mask(attachment, sut_attachments),
                                                         rf_environment),
                                    _INVALID_ATTACHMENT_RESULT,
                                )
                                radar_jam_pairs.update((source.owner, None) for source in sut_jammers
                                                       if source.attachment_id in sut_result.jammed_by)
                                detects = detects or sut_result.detected
                        elif attachment.type is AttachmentType.SENSOR:
                            detects = detects or self._evaluate_attachment(
                                attachment,
                                lambda: sensor_detects(
                                    attachment, sut, platform, platform_ir, elevation_grid, now_s,
                                    self._ref_az_el(attachment, sut, sut, platforms),
                                ),
                                _INVALID_ATTACHMENT_RESULT,
                            ).detected
                    self._sut_detects_by_marker_id[marker.id] = detects
                else:
                    self._sut_detects_by_marker_id.pop(marker.id, None)
            # Drop entries for platforms that no longer exist.
            live_ids = set(platforms)
            for stale_dict in (self._sut_detection_by_marker_id, self._signal_dbm_by_marker_id,
                               self._sut_rwr_by_marker_id, self._emitter_rwr_by_marker_id, self._eoir_by_marker_id,
                               self._sensor_seen_by_marker_id, self._sut_detects_by_marker_id):
                for stale_id in set(stale_dict) - live_ids:
                    del stale_dict[stale_id]
            self._attachment_readouts = readouts
            self._map_panel.map_view.set_ridge_markers(
                sorted({r.blocked_at[:2] for r in readouts.values() if r.blocked_at}))
            self._rwr_blips_by_attachment_id = blips
            self._sweep_tracker.prune_untouched()
            self._push_comm_lines(owners, radar_jam_pairs)

            # Coverage Figures of Merit: "covered" if ANY emitter marker
            # currently reads as detected by ANY of the four mechanisms
            # just computed above (radar Pd, SUT RWR, EOIR Pd, or a
            # geometry-only sensor seeing the SUT), in this same pass. Deliberately still
            # inside the aircraft-position guard above (NOT after it) -
            # that's what makes a FlightGear disconnect pause
            # accumulation for free, since no tick reaches here at all
            # once self._last_aircraft_position goes back to None (see
            # _disconnect). That guard alone isn't enough, though: a
            # stall WITHOUT an explicit Disconnect (FlightGear crashed/
            # closed, UDP just stopped) leaves self._last_aircraft_position
            # frozen rather than None, so this tick would otherwise keep
            # running against a stale position forever. Reusing the same
            # freshness signal the existing "Data Age" readout already
            # computes (_refresh_sut_latency_display) - wall-clock
            # time.time(), since received_at is itself wall-clock, not
            # time.monotonic() like self._coverage_last_tick_mono is.
            telemetry_is_stale = (
                self._last_sut_sample_received_at is None
                or time.time() - self._last_sut_sample_received_at > _COVERAGE_STALE_DATA_AGE_SEC
            )
            if telemetry_is_stale:
                # Same reasoning as _on_coverage_start_requested/
                # _on_coverage_reset_requested/_disconnect's own resets:
                # the next FRESH tick must contribute 0.0 elapsed, not a
                # gap measured back through however long the stall lasted.
                self._coverage_last_tick_mono = None
                # Chains (multi-hop access): a stale tick pauses the SAME
                # way Stop/Disconnect do - see that spec's own Semantics
                # section for why pausing must close every open interval
                # rather than silently leaving it open across the gap.
                self._chain_tracker.pause(time.time())
                # The Timeline closes its open bars for the same reason.
                self._timeline_model.pause()
            else:
                covered_marker_ids = {
                    marker.id
                    for marker in self._emitter_markers
                    if marker.id is not None
                    and (
                        (self._sut_detection_by_marker_id.get(marker.id) or 0.0) >= 0.5
                        or self._sut_rwr_by_marker_id.get(marker.id, False)
                        or (self._eoir_by_marker_id.get(marker.id) or 0.0) >= 0.5
                        or self._sensor_seen_by_marker_id.get(marker.id, False)
                    )
                }
                now = time.monotonic()
                elapsed_sec = 0.0 if self._coverage_last_tick_mono is None else now - self._coverage_last_tick_mono
                self._coverage_tracker.record_tick(bool(covered_marker_ids), elapsed_sec)
                self._coverage_last_tick_mono = now
                # ChainTracker has no is_running concept of its own,
                # unlike CoverageTracker (whose record_tick already
                # no-ops internally while stopped) - without this check
                # it would start opening intervals the moment telemetry
                # flows, even before the user ever presses Start. See
                # the design spec's own Architecture section.
                if self._coverage_tracker.is_running:
                    self._chain_tracker.record_tick(covered_marker_ids, self._label_for_marker, time.time())
                self._record_timeline_sample()
            self._refresh_coverage_readout()
            self._refresh_chain_readout()
            self._update_pattern_markers()

    def _owner_line_of_sight(self, owners: dict, markers: dict, elevation_grid):
        """A line_of_sight(owner_a, owner_b) -> bool callback over this
        tick's owners (None = the SUT), memoised per tick on the ordered pair (each direction computed once, since a ground observer's mask makes it directional): when
        either end is a ground or sea platform, its cached Az-El mask
        reading toward the other end, as the radar path uses; between the
        SUT and an aircraft, or two aircraft, the straight-line terrain
        check. markers: platform marker id -> MapMarker."""
        memo: dict = {}

        def line_of_sight(owner_a, owner_b) -> bool:
            # Keyed on the ordered pair: a ground observer's Az-El mask
            # makes line of sight directional, so (a, b) and (b, a) are
            # cached separately and each caller gets its own answer.
            key = (owner_a, owner_b)
            if key not in memo:
                memo[key] = self._owners_visible(owners, markers, elevation_grid, owner_a, owner_b)
            return memo[key]

        return line_of_sight

    def _owners_visible(self, owners: dict, markers: dict, elevation_grid, owner_a, owner_b) -> bool:
        """Terrain line of sight between two owners (_owner_line_of_sight)."""
        for observer, other in ((owner_a, owner_b), (owner_b, owner_a)):
            marker = markers.get(observer)
            if marker is not None and marker.kind is not MarkerKind.EMITTER_AIRBORNE:
                end = owners[other]
                mask = self._get_az_el_mask(marker, elevation_grid)
                if mask is not None:
                    return check_access_from_mask(mask, end.lat, end.lon, end.height_m).visible
                break  # still building: the straight-line check below
        a, b = owners[owner_a], owners[owner_b]
        return check_access_straight_line(
            a.lat, a.lon, a.height_m, b.lat, b.lon, b.height_m, elevation_grid,
        ).visible

    def _update_comm_links(self, sut: EndState, platforms: dict, owners: dict, line_of_sight,
                           now_s: float) -> dict:
        """Every communication link this tick (fgcore.comms.links.
        evaluate_links) and every ESM receiver's hits (fgcore.comms.esm.
        evaluate_esm, kept in the tick's esm field) over the SUT (owner
        None) and every placed platform, kept in self._link_tick; the map
        lines follow after the radars (_push_comm_lines). A radar's EIRP
        toward an ESM receiver's owner is radar_eirp_toward_dbm with the
        radar's antenna, tracking direction and sweep memory (the RWR's
        key: "sut" for the SUT, else the marker id); a radar whose values
        the maths can't take is skipped (_evaluate_attachment). A receiver
        whose values the maths can't take is logged once (it reads Down:
        invalid values). Returns each owner with an enabled ESM receiver
        mapped to the ids of the emitters its ESM receivers hear; an owner
        whose every ESM receiver failed (maths raised) is left out, so it
        uses the RWR model (fgcore.comms.esm.evaluate_esm)."""
        rf_environment = self._rf_environment()
        tick = evaluate_links(owners, self._attachments_by_owner, line_of_sight, now_s, rf_environment)
        for receiver_id in tick.invalid_ids - self._logged_invalid_link_ids:
            self._logged_invalid_link_ids.add(receiver_id)
            receiver = self._attachment_by_id(receiver_id)
            logger.warning("Comm link skipped for receiver %s: invalid values",
                           self._comm_attachment_label(receiver) if receiver is not None else f"id {receiver_id}")

        def radar_eirp(radar: Attachment, radar_owner, esm_owner):
            antenna = self._antenna_for(radar)
            radar_state = owners[radar_owner]
            track = self._track_az_el(antenna, radar_state, sut, platforms)
            return self._evaluate_attachment(
                radar,
                lambda: radar_eirp_toward_dbm(owners[esm_owner], radar_state, radar, antenna, now_s, track,
                                              self._sweep_tracker, "sut" if esm_owner is None else esm_owner),
                None,
            )

        tick.esm = evaluate_esm(owners, self._attachments_by_owner, line_of_sight, now_s, tick, radar_eirp,
                                lambda a: f"{self._owner_label(a.owner_marker_id)} / {a.name}", rf_environment)
        self._log_dangling_comm_references()
        self._comm_links_failed = False
        self._link_tick = tick
        # tick.esm holds an entry (possibly empty) only for an ESM receiver
        # that evaluated: one whose maths raised is left out (evaluate_esm).
        # An owner gets a heard set only when at least one of its ESM
        # receivers evaluated, so an owner whose every ESM receiver failed
        # is absent and the radar loop falls back to its RWR model.
        heard: dict = {}
        for owner, attachments in self._attachments_by_owner.items():
            for attachment in attachments:
                if owner in owners and attachment.id in tick.esm:
                    heard.setdefault(owner, set()).update(hit.attachment_id for hit in tick.esm[attachment.id])
        return heard

    def _push_comm_lines(self, owners: dict, radar_jam_pairs: set) -> None:
        """Draws this tick's comm link lines (when the links evaluated)
        and one dotted purple jamming line per (jammer owner, victim
        owner) pair - the comm receivers' jam lines and radar_jam_pairs -
        then announces comm_links_updated when the links evaluated."""
        tick = self._link_tick
        lines = [] if tick is None else [
            CommLinkLine(owners[line.from_owner].lat, owners[line.from_owner].lon,
                         owners[line.to_owner].lat, owners[line.to_owner].lon, line.status, line.blocked)
            for line in tick.lines
        ]
        pairs = dict.fromkeys([*(((line.from_owner, line.to_owner) for line in tick.jam_lines) if tick else ()),
                               *sorted(radar_jam_pairs, key=repr)])
        lines.extend(CommLinkLine(owners[a].lat, owners[a].lon, owners[b].lat, owners[b].lon, JAM_LINE_STATUS, False)
                     for a, b in pairs)
        self._map_panel.map_view.set_comm_links(lines)
        if tick is not None:
            self.comm_links_updated.emit()

    def _comm_attachment_label(self, attachment: Attachment) -> str:
        """"<name> on <owner>" for a log line."""
        return f"{attachment.name!r} on {self._owner_label(attachment.owner_marker_id)}"

    def _log_dangling_comm_references(self) -> None:
        """Logs, once each (until the next _clear_comm_links), every comm
        reference that names something that no longer exists, with the
        attachment's name and owner: a comm receiver's link_from (no such
        owner or transmitter), a comm transmitter's relay_of (no such
        receiver on its owner) and any transmitter's or receiver's
        antenna_link, jammers and ESM receivers included (no such Antenna
        on its owner). The links themselves still evaluate and
        show it (spec 1.4): "no transmitter", "relay input missing" or an
        isotropic antenna."""
        for owner, attachments in self._attachments_by_owner.items():
            names = {(a.type, a.name) for a in attachments}
            for attachment in attachments:
                settings = attachment.transmitter or attachment.receiver
                if settings is None:
                    continue
                problems = []
                if settings.antenna_link is not None and (AttachmentType.ANTENNA, settings.antenna_link) not in names:
                    problems.append(("antenna_link", f"antenna {settings.antenna_link!r}"))
                if attachment.type is AttachmentType.TRANSMITTER and settings.role == ROLE_COMM:
                    if settings.relay_of is not None and (AttachmentType.RECEIVER, settings.relay_of) not in names:
                        problems.append(("relay_of", f"relay input {settings.relay_of!r}"))
                elif attachment.type is AttachmentType.RECEIVER and settings.role == ROLE_COMM \
                        and settings.link_from is not None:
                    try:
                        source = self._attachments_by_owner.get(owner_key(settings.link_from["owner"]), [])
                    except ValueError:
                        source = []
                    if not any(a.type is AttachmentType.TRANSMITTER and a.name == settings.link_from["name"]
                               for a in source):
                        problems.append(("link_from", f"transmitter {settings.link_from['name']!r} on "
                                                      f"{settings.link_from['owner']}"))
                for what, text in problems:
                    if (attachment.id, what) not in self._logged_comm_problems:
                        self._logged_comm_problems.add((attachment.id, what))
                        logger.warning("Comm %s %s has a dangling %s: no %s", attachment.type.value,
                                       self._comm_attachment_label(attachment), what, text)

    def _clear_comm_links(self) -> None:
        """Forgets the comm link results and map lines (on disconnect and
        Close/New, spec 2.10), so the results table, the map, Receiver
        Performance pages and Link Budget windows read "--" until the next
        tick."""
        self._link_tick = None
        self._logged_invalid_link_ids.clear()
        self._logged_comm_problems.clear()
        self._comm_links_failed = False
        self._map_panel.map_view.set_comm_links([])
        self.comm_links_updated.emit()

    def _update_pattern_markers(self) -> None:
        """Marks the current gain toward the SUT (this tick's readout, in
        dB relative to peak) on the pattern plots of every open Properties
        window of a platform radar (spec 3.1). No marker (None) for a
        sector antenna or before the first reading. The SUT's own radars
        have no single target, so their plots show no marker."""
        for owner, attachments in self._attachments_by_owner.items():
            if owner is None:
                continue
            for attachment in attachments:
                if attachment.type is not AttachmentType.RADAR:
                    continue
                window = self._properties_windows.window(("attachment", attachment.id))
                if window is None:
                    continue
                readout = self._attachment_readouts.get(attachment.id)
                gain = readout.gain_rel_db if readout is not None else None
                # A non-finite gain (-inf below the pattern floor) has no
                # place on the plot, so it shows no marker.
                if gain is not None and not math.isfinite(gain):
                    gain = None
                for plot in getattr(window, "pattern_plots", []):
                    plot.set_marker_db(gain)

    # -- Timeline ----------------------------------------------------------------

    def _record_timeline_sample(self) -> None:
        """One Timeline sample from this detection pass (ruling 26): red =
        this emitter detects the SUT (radar Pd or EOIR >= 0.5, Coverage
        FoM's thresholds, or a geometry-only sensor on it sees the SUT, as
        Coverage also counts), amber = the SUT's RWR detects this emitter.
        Stamped with the scenario clock, so bars don't grow while paused.
        In Replay mode nothing is recorded and open bars are closed."""
        if self._scenario_info is None:
            return
        if self._animation_toolbar.mode() != "live":
            self._timeline_model.pause()
            return
        samples = {}
        for marker in self._emitter_markers:
            if marker.id is None:
                continue
            detected = (
                (self._sut_detection_by_marker_id.get(marker.id) or 0.0) >= 0.5
                or (self._eoir_by_marker_id.get(marker.id) or 0.0) >= 0.5
                or self._sensor_seen_by_marker_id.get(marker.id, False)
            )
            samples[marker.id] = (marker.name, detected, bool(self._sut_rwr_by_marker_id.get(marker.id, False)))
        self._timeline_model.record(self._scenario_clock.now_utc(), samples)

    def _refresh_timeline(self, now: datetime | None) -> None:
        """Pushes the live Timeline to its view (4 Hz, from
        _on_clock_display_tick). The axis runs from the scenario start to
        the later of its stop time and now, so it grows after Extend or
        Keep flying. The cursor sits at now. Rows are rebuilt only when the
        model changed."""
        view = self._timeline_panel.view
        info = self._scenario_info
        if info is None or now is None:
            if self._timeline_shown_revision != -2:
                self._timeline_shown_revision = -2
                view.set_rows([])
                view.set_cursor(None)
                view.set_empty_text("Open or create a scenario to see the Timeline.")
            return
        start = info.start_utc
        view.set_axis((max(info.stop_utc, now) - start).total_seconds(), start)
        view.set_cursor((now - start).total_seconds())
        # Rows are offsets from the start, so a changed start (Scenario
        # Properties) needs a re-push even when the model didn't change.
        if self._timeline_model.revision == self._timeline_shown_revision and start == self._timeline_shown_start:
            return
        self._timeline_shown_revision = self._timeline_model.revision
        self._timeline_shown_start = start

        def seconds(intervals):
            return tuple(((a - start).total_seconds(), (b - start).total_seconds()) for a, b in intervals)

        rows = [ViewRow(row.name, seconds(row.detect), seconds(row.rwr)) for row in self._timeline_model.rows()]
        view.set_rows(rows)
        view.set_empty_text(
            "" if rows else "Detection bars appear here while the scenario plays with FlightGear connected."
        )

    def _show_replay_timeline(self) -> None:
        """Replay (ruling 11): the axis is the recording's span, one row
        per recorded emitter reading "not recorded" (the flight log keeps
        positions, not detection results)."""
        view = self._timeline_panel.view
        names = [trajectory["name"] for trajectory in self._replay_emitter_trajectories.values()]
        view.set_axis(self._replay_duration_sec, None)
        view.set_rows([ViewRow(name, note="not recorded") for name in names])
        view.set_empty_text("" if names else "This recording has no emitters.")
        view.set_cursor(0.0)
        # The live rows are pushed again after Exit Replay.
        self._timeline_shown_revision = -1

    def _on_timeline_time_clicked(self, sec: float) -> None:
        """Clicking the Timeline seeks in Replay. The live clock is
        FlightGear's, so there it only explains why nothing happened."""
        if self._animation_toolbar.mode() == "replay":
            if self._replay_duration_sec > 0:
                self._on_replay_seek_requested(sec / self._replay_duration_sec)
        else:
            self.statusBar().showMessage("Seeking on the Timeline works in Replay. Use Reset to Start to rewind.", 4000)

    def _marker_name(self, marker_id: int) -> str:
        """Small shared lookup for pattern-event logging (database.py's
        pattern_events.source_name), so a stopped/removed emitter's
        pattern-stop record still reads with its real name rather than a
        bare marker id. self._emitter_markers is already kept in sync by
        _refresh_markers on every marker add/remove."""
        for marker in self._emitter_markers:
            if marker.id == marker_id:
                return marker.name
        return f"Emitter {marker_id}"

    def _on_marker_remove_requested(self, marker_id: int) -> None:
        """Right-click a marker on the map, choose "Remove" - see
        MapView.contextMenuEvent's marker hit-test. Handles plain markers
        (waypoints/destinations - just a DB delete), static/marine/ship
        emitters (also free their FlightGear placed-object slot) and
        airborne emitters specifically (also frees its FlightGear slot
        and closes its live control dialog, if open, so nothing keeps
        pointing at a marker that no longer exists).

        Also clears the Fly To target line/state if the removed marker was
        the active target, or drops it from the queue if it was merely
        queued - without this, removing the active waypoint's marker would
        leave its dashed target line on the map permanently, since nothing
        else here ever touches _active_target. If another waypoint was
        already queued behind the removed one, advances to that instead of
        just clearing outright - same "reach one, move to the next"
        behavior arrival at a target already triggers in _on_sample, just
        triggered by removal instead.

        Also handles the chase-view lifecycle: removing the emitter
        currently being chased would otherwise clear its FlightGear slot's
        position (parking the model at 0,0 - see clear_airborne_emitter's
        own docstring) while leaving FlightGear's active view still
        pointed at that now-empty slot, with the camera having no way to
        know its target had just vanished. This explicitly switches back
        to the default view first, same as clicking "Stop Viewing" would,
        whenever the emitter being removed is the one currently chased."""
        # Waypoint and destination markers aren't saved in a scenario file,
        # so only removing an emitter counts as a change to the scenario.
        was_emitter = any(m.id == marker_id and m.kind.is_emitter for m in self._marker_store.load_all())
        state = self._airborne_emitter_state.pop(marker_id, None)
        if state is not None:
            # A running pattern's durable record should still get a
            # "stopped" row if the emitter flying it is removed outright,
            # not just when Stop Pattern is clicked - otherwise its
            # pattern_events history would show "started" and nothing
            # else, forever.
            #
            # Guarding on pattern_kind_label alone (never cleared once a
            # pattern is tagged) plus segments is not None (also never
            # cleared by a Stop) would log a second, spurious "stopped"
            # row when removing an emitter whose pattern had already been
            # stopped (or had already finished naturally). pattern_running
            # (see _register_airborne_emitter's own comment) is the actual
            # "is there an unmatched 'started' row for this emitter right
            # now" answer.
            if state.get("pattern_kind_label") and state.get("pattern_running"):
                self._logger.log_pattern_event(
                    time.time(), marker_id, self._marker_name(marker_id),
                    state["pattern_kind_label"], state.get("pattern_dims_text"), "stopped",
                )
                state["pattern_running"] = False
            self._emitters_panel.close_control_dialog(marker_id)
            if self._chased_emitter_marker_id == marker_id:
                self._on_airborne_emitter_view_stop_requested()
            # When the fast feed is active, it's already popped out of
            # self._airborne_emitter_state above, so the very next periodic
            # send (within one tick, <=250ms) will naturally show this slot
            # parked on its own - no telnet call needed (see this class's
            # own _emitter_feed_sender comment).
            if self._autopilot is not None and self._emitter_feed_sender is None:
                self._autopilot.clear_airborne_emitter(state["slot"])
            self._map_panel.map_view.clear_emitter_trail(marker_id)
            self._map_panel.clear_emitter_pattern_preview(marker_id)
            # Only remove the slot mapping if this emitter still owns it (a
            # later emitter could already have taken it over via the
            # slot-sharing wraparound - see this class's own
            # _airborne_slot_to_marker_id comment).
            if self._airborne_slot_to_marker_id.get(state["slot"]) == marker_id:
                del self._airborne_slot_to_marker_id[state["slot"]]
        self._release_placed_slot(marker_id)
        self._drop_az_el_mask(marker_id)
        for attachment in self._attachments_by_owner.get(marker_id, []):
            self._properties_windows.close(("attachment", attachment.id))
            self._close_link_budget(attachment.id)
        self._marker_store.remove(marker_id)
        # _log_emitter_snapshot's own change-detection memo (any emitter
        # kind, not just airborne) is keyed by marker_id, so it needs
        # pruning here too, same as every other per-marker_id bookkeeping
        # dict above (trail, pattern preview, identity registry, slot
        # mapping) - left unpruned it would grow unboundedly across a
        # session that adds and removes many emitters. .pop(..., None) is
        # a no-op for a non-emitter marker (a waypoint/destination), which
        # never populates these dicts.
        self._last_logged_emitter_state.pop(marker_id, None)
        self._last_logged_emitter_time.pop(marker_id, None)
        self._last_marker_persist_time.pop(marker_id, None)
        # release() is its own no-op for a marker with no identity (a
        # waypoint/destination, or one already released) - unconditional
        # here (not just inside the airborne-only `if state is not None`
        # branch above) since every emitter kind gets an identity now,
        # not just airborne.
        self._emitter_identity_registry.release(marker_id)
        # The store already deleted this marker's attachments with it, so
        # the attachment cache is re-read (which also refreshes the map).
        self._reload_attachments()

        self._waypoint_queue = [wp for wp in self._waypoint_queue if wp[3] != marker_id]
        if self._active_target is not None and self._active_target[3] == marker_id:
            if self._waypoint_queue:
                self._set_active_target(*self._waypoint_queue.pop(0))
            else:
                self._on_clear_target()

        self.statusBar().showMessage("Removed marker", 5000)
        if was_emitter:
            self._set_scenario_modified(True)
        if self._selected_object_id == marker_id:
            self._selected_object_id = None
            self._update_edit_actions()
        # The object is gone, so its Properties window (if open) closes.
        self._properties_windows.close(("marker", marker_id))

    def _on_emitter_added(
        self,
        lat: float,
        lon: float,
        kind: MarkerKind,
        name: str,
        range_km: float | None,
        mast_height_agl_m: float,
        radar_preset_id: str | None,
        eoir_sensor_preset_id: str | None,
        facing_deg: float | None = None,
        sector_width_deg: float | None = None,
        radar_rf_params: dict | None = None,
        altitude_ft: float = 3000.0,
    ) -> int | None:
        """A static/airborne/marine/ship emitter placed via the map's
        right-click "Add Emitter" submenu (MapPanel.emitter_added_requested,
        now via AddEmitterDialog rather than a bare name prompt - session
        70, closing a real gap where range_km/mast_height_agl_m were never
        settable through the UI at all, so the coverage-range ring could
        never actually render and no emitter had a real height for
        line-of-sight math to use). Stored as a marker so it renders on
        the map and feeds the Emitters panel's range/AOA table.
        EMITTER_AIRBORNE additionally gets a slot in the airborne-emitter
        live-control state (see _airborne_emitter_state) so it can be
        moved via the Emitters panel's double-click edit dialog - see
        AutopilotController.set_airborne_emitter_position's docstring for
        the FlightGear-side requirement (flightcore_emitters.nas installed
        in $FG_HOME/Nasal/) this depends on.

        facing_deg/sector_width_deg/radar_rf_params all default to None
        (defaulted, not required) so the scenario-load path - which calls
        this method directly, not through the Qt signal - keeps working
        unchanged if it's ever updated in a separate commit than this
        one; the real AddEmitterDialog-driven path (MapPanel.emitter_
        added_requested) always supplies all three explicitly via its own
        widened signal. Only facing_deg (the platform heading) is stored
        on the MapMarker. The radar preset, EOIR preset, sector width and
        radar_rf_params (a dict of the 8 real-RF field names, see
        AddEmitterDialog.radar_rf_params's own docstring) become the new
        platform's Radar 1 / Sensor 1 attachments through
        legacy_attachments below.

        altitude_ft is the starting altitude of an airborne emitter
        (Insert Object's Altitude). Returns the new marker's id."""
        marker = self._marker_store.add(
            MapMarker(
                kind=kind, name=name, lat=lat, lon=lon, range_km=range_km,
                mast_height_agl_m=mast_height_agl_m, facing_deg=facing_deg,
            )
        )
        # The dialog's radar/EOIR choice becomes this platform's Radar 1 /
        # Sensor 1 attachments (fgcore.attachments.model.legacy_attachments
        # - the same conversion the database migration uses, so a newly
        # placed emitter behaves exactly like a migrated one).
        for attachment in legacy_attachments(
            radar_preset_id, eoir_sensor_preset_id, facing_deg, sector_width_deg, radar_rf_params,
            airborne=kind is MarkerKind.EMITTER_AIRBORNE,
        ):
            attachment.owner_marker_id = marker.id
            self._marker_store.add_attachment(attachment)
        # Non-airborne kinds have no "_register_*" entry point of their
        # own, so this is the one place to assign their stable per-kind
        # label/color - before anything else (the map, the Emitters panel
        # table) ever paints/lists it. Airborne gets its identity assigned
        # inside _register_airborne_emitter instead (below), since that
        # method is also reached from other airborne-creation paths this
        # one doesn't cover (pattern-start, Fly-With-SUT).
        if marker.id is not None and kind is not MarkerKind.EMITTER_AIRBORNE:
            self._emitter_identity_registry.assign(marker.id, kind)
        self._reload_attachments()
        if kind is MarkerKind.EMITTER_AIRBORNE and marker.id is not None:
            self._register_airborne_emitter(marker.id, lat, lon, altitude_ft=altitude_ft, heading_deg=0.0, speed_kt=0.0)
        self.statusBar().showMessage(f"Added {kind.display_name.lower()} '{name}'", 5000)
        self._assign_placed_slot(marker)
        self._set_scenario_modified(True)
        return marker.id

    def _platform_defaults_for_kind(self, kind: MarkerKind) -> tuple[str | None, str | None]:
        """(radar_preset_id, eoir_preset_id) from this kind's Platform
        Profile - MapPanel's provider for pre-filling AddEmitterDialog."""
        profile = self._platform_profile_store.get(kind)
        return profile.radar_preset_id, profile.eoir_preset_id

    # -- attached radars and sensors (attached objects C1) ------------------------

    def _owner_for_object(self, object_id: int) -> int | None:
        """The attachments table's owner for an Object Browser / Insert
        window object id: None for the SUT (SUT_OBJECT_ID), the marker id
        for a platform (plan ruling 9)."""
        return None if object_id == SUT_OBJECT_ID else object_id

    def _attachment_by_id(self, attachment_id: int) -> Attachment | None:
        return next(
            (a for owned in self._attachments_by_owner.values() for a in owned if a.id == attachment_id), None,
        )

    def _owner_label(self, owner_marker_id: int | None) -> str:
        if owner_marker_id is None:
            return "SUT"
        marker = self._marker_by_id(owner_marker_id)
        return marker.name if marker is not None else f"object {owner_marker_id}"

    def _comm_transmitter_choices(self, receiver_owner: int | None) -> list[tuple[str, str, str, float]]:
        """A Receiver's Link from choices (spec 3.2): (label "Owner /
        Name", owner reference "sut" or "marker:<id>", transmitter name,
        its frequency in MHz, which the form shows the antenna at)
        for every comm Transmitter on every owner except the receiver's
        own (a link to the same owner would have zero range), the SUT
        first, then the platforms in map order."""
        owners = [None] + [marker.id for marker in self._emitter_markers if marker.id is not None]
        return [
            (f"{self._owner_label(owner)} / {a.name}", owner_ref(owner), a.name, a.transmitter.frequency_mhz)
            for owner in owners if owner != receiver_owner
            for a in self._attachments_by_owner.get(owner, [])
            if a.type is AttachmentType.TRANSMITTER and a.transmitter.role == ROLE_COMM
        ]

    def _owner_is_airborne(self, owner_marker_id: int | None) -> bool:
        """True for the SUT and for Aircraft: their radar facing and fixed
        sensor azimuth are relative to the nose."""
        if owner_marker_id is None:
            return True
        marker = self._marker_by_id(owner_marker_id)
        return marker is not None and marker.kind is MarkerKind.EMITTER_AIRBORNE

    def _name_taken(
        self, owner_marker_id: int | None, name: str, exclude_id: int | None,
        kind: AttachmentType = AttachmentType.ANTENNA,
    ) -> bool:
        """True when the owner already has an attachment of type kind
        called name, other than the attachment exclude_id (the one being
        renamed). Antenna, Transmitter and Receiver names are unique per
        owner and type (C2 spec 1.3, C3 plan ruling 6), because
        antenna_link, link_from and relay_of name them."""
        return any(
            a.type is kind and a.name == name and a.id != exclude_id
            for a in self._attachments_by_owner.get(owner_marker_id, [])
        )

    def _antenna_users(self, antenna_attachment: Attachment) -> list[Attachment]:
        """The radars, transmitters and receivers on the antenna's owner
        whose antenna_link names it, in list order."""
        return [
            a for a in self._attachments_by_owner.get(antenna_attachment.owner_marker_id, [])
            if (holder := antenna_settings_holder(a)) is not None and holder.antenna_link == antenna_attachment.name
        ]

    def _fit_attachment_to_owner(self, attachment: Attachment, owner_marker_id: int | None) -> Attachment:
        """Plan ruling 18: the attachment's name made unique on the owner,
        and a sensor's target made valid for the owner. A platform's
        sensor watches the SUT: any "marker:<id>" target becomes "sut". The
        SUT's sensor watches a platform: a target of "sut", or a
        "marker:<id>" whose platform is not on the map (a library file or
        a copy made in another scenario carries the old id), is re-aimed by
        _aim_sut_sensor_at_first_platform; a target that is a current
        platform is kept. Returns the adjusted attachment (same object),
        with owner_marker_id set and id cleared. An antenna's track target
        (an Antenna's own, or a radar's embedded antenna) follows the same
        rule through _aim_sut_antenna_at_first_platform."""
        names = [a.name for a in self._attachments_by_owner.get(owner_marker_id, [])]
        if attachment.name in names:
            attachment.name = next_attachment_name(attachment.type, names)
        attachment.owner_marker_id = owner_marker_id
        attachment.id = None
        platform_ids = [marker.id for marker in self._emitter_markers]
        sensor = attachment.sensor
        if sensor is not None:
            if owner_marker_id is not None and sensor.target_ref != TARGET_SUT:
                sensor.target_ref = TARGET_SUT
            elif owner_marker_id is None and target_marker_id(sensor.target_ref) not in platform_ids:
                self._aim_sut_sensor_at_first_platform(sensor, platform_ids)
        self._fit_antenna_targets(attachment, owner_marker_id)
        return attachment

    def _fit_antenna_targets(self, attachment: Attachment, owner_marker_id: int | None) -> None:
        """Makes the track target of every antenna the attachment carries
        valid for the owner: a platform's antenna targets "sut"; the SUT's
        keeps a current platform and otherwise is re-aimed by
        _aim_sut_antenna_at_first_platform. _attach_copy runs it a second
        time after _settle_antenna_link embeds a copied antenna (the default
        antenna has no old owner's target to fix), because that copy arrives
        with the old owner's target."""
        platform_ids = [marker.id for marker in self._emitter_markers]
        for antenna in self._antennas_in(attachment):
            if owner_marker_id is not None:
                antenna.target_ref = TARGET_SUT
            elif target_marker_id(antenna.target_ref) not in platform_ids:
                self._aim_sut_antenna_at_first_platform(antenna, platform_ids)

    @staticmethod
    def _aim_sut_sensor_at_first_platform(sensor, platform_ids: list[int]) -> None:
        """Ruling 18's re-aim for a sensor on the SUT whose target is the
        SUT itself or a platform that no longer exists: it is aimed at the
        first platform ("marker:<id>" of platform_ids[0]); with no
        platforms it switches to fixed pointing at azimuth 0, elevation 0
        (straight ahead of the SUT's nose)."""
        if platform_ids:
            sensor.target_ref = f"marker:{platform_ids[0]}"
        else:
            sensor.pointing, sensor.fixed_az_deg, sensor.fixed_el_deg = POINT_FIXED, 0.0, 0.0

    @staticmethod
    def _antennas_in(attachment: Attachment) -> list[AntennaSettings]:
        """The antenna settings an attachment carries: an Antenna's own
        settings, or the embedded antenna of a radar, transmitter or
        receiver. Empty for a linked one (its antenna lives in the Antenna
        attachment) and for sensors."""
        if attachment.type is AttachmentType.ANTENNA:
            return [attachment.antenna]
        holder = antenna_settings_holder(attachment)
        if holder is not None and holder.antenna is not None:
            return [holder.antenna]
        return []

    @staticmethod
    def _with_antenna(attachment: Attachment, antenna: AntennaSettings | None, antenna_link: str | None) -> Attachment:
        """A copy of a radar, transmitter or receiver whose settings hold
        antenna and antenna_link instead (exactly one of them set). The
        settings field is named after the type's value ("radar",
        "transmitter", "receiver")."""
        holder = antenna_settings_holder(attachment)
        return replace(attachment, **{attachment.type.value: replace(holder, antenna=antenna, antenna_link=antenna_link)})

    @staticmethod
    def _embeddable_antenna(attachment: Attachment, source: AntennaSettings | None) -> AntennaSettings:
        """The antenna a linked radar, transmitter or receiver embeds in
        place of its link: a copy of source (the antenna the link resolved
        to) or, with no source, the type's default - default_antenna() for
        a radar, comm_antenna() (isotropic) for a transmitter or receiver.
        A transmitter or receiver never embeds a legacy sector antenna,
        which has no gain of its own: comm_antenna() replaces it."""
        is_radar = attachment.type is AttachmentType.RADAR
        if source is not None and (is_radar or source.model != MODEL_SECTOR):
            return copy.deepcopy(source)
        return default_antenna() if is_radar else comm_antenna()

    @classmethod
    def _embedded_copy(cls, attachment: Attachment, owner_attachments, source: AntennaSettings | None) -> Attachment:
        """A copy of a linked radar, transmitter or receiver with its link
        replaced by an embedded antenna (_embeddable_antenna of source) and
        with the body mask it used while linked as its own mask:
        effective_body_mask over owner_attachments gives the linked
        Antenna's mask when that has one, else the attachment's own. The
        mask is deep-copied so the copy never shares the Antenna's grid."""
        mask = copy.deepcopy(effective_body_mask(attachment, owner_attachments))
        return replace(cls._with_antenna(attachment, cls._embeddable_antenna(attachment, source), None), body_mask=mask)

    @staticmethod
    def _aim_sut_antenna_at_first_platform(antenna: AntennaSettings, platform_ids: list[int]) -> None:
        """The antenna version of _aim_sut_sensor_at_first_platform, for an
        antenna on the SUT whose track target is the SUT itself or a
        platform that no longer exists: it targets the first platform
        ("marker:<id>"). With no platforms, a tracking antenna switches to
        fixed pointing at azimuth 0, elevation 0 (straight ahead of the
        nose); an antenna that isn't tracking keeps its own pointing."""
        if platform_ids:
            antenna.target_ref = f"marker:{platform_ids[0]}"
        elif antenna.scan == SCAN_TRACK:
            antenna.scan, antenna.az_deg, antenna.el_deg = SCAN_FIXED, 0.0, 0.0

    def _settle_antenna_link(
        self, attachment: Attachment, owner_marker_id: int | None, source_antenna: AntennaSettings | None = None,
        source_mask: BodyMask | None = None,
    ) -> str | None:
        """C2 spec 1.3 / plan ruling 15, C3 ruling 3: a radar, transmitter
        or receiver linked to an antenna name its new owner has no Antenna
        of gets an embedded antenna instead (_embeddable_antenna: a copy of
        source_antenna, the antenna a clipboard copy resolved to, when
        given, else the type's default). Changes attachment in place and
        returns the status-bar note describing the substitution, or None
        when nothing changed (no antenna link, or the owner has that
        antenna). With source_antenna given, the embedded attachment also
        takes source_mask (the body mask the copy used while linked,
        effective_body_mask at copy time) as its own mask."""
        holder = antenna_settings_holder(attachment)
        if holder is None or holder.antenna_link is None:
            return None
        if self._name_taken(owner_marker_id, holder.antenna_link, None):
            return None
        missing = holder.antenna_link
        holder.antenna = self._embeddable_antenna(attachment, source_antenna)
        holder.antenna_link = None
        if source_antenna is not None:
            attachment.body_mask = copy.deepcopy(source_mask)
        # The note names what was really embedded: a copy of the source
        # only when _embeddable_antenna kept it, else the default (a legacy
        # sector source is replaced by the isotropic comm antenna).
        copied = source_antenna is not None and holder.antenna == source_antenna
        what = f"a copy of antenna '{missing}'" if copied else "the default antenna"
        return f"{self._owner_label(owner_marker_id)} has no antenna '{missing}', so '{attachment.name}' got {what}."

    def _attach_copy(
        self, object_id: int, attachment: Attachment, source_antenna: AntennaSettings | None = None,
        source_mask: BodyMask | None = None,
    ) -> Attachment | None:
        """Stores attachment (a fresh copy, e.g. from the clipboard or a
        library file) on object_id's owner after _fit_attachment_to_owner
        and _settle_antenna_link (source_antenna: the antenna a copied
        linked radar resolved to, source_mask: the body mask it used), then refreshes everything. The status
        bar names the new attachment and any antenna substitution. None
        when the platform no longer exists."""
        owner = self._owner_for_object(object_id)
        if owner is not None and self._marker_by_id(owner) is None:
            return None
        fitted = self._fit_attachment_to_owner(attachment, owner)
        note = self._settle_antenna_link(fitted, owner, source_antenna, source_mask)
        if note is not None and source_antenna is not None:
            self._fit_antenna_targets(fitted, owner)
        stored = self._marker_store.add_attachment(fitted)
        self._reload_attachments()
        self._set_scenario_modified(True)
        message = f"Attached {stored.type.display_name.lower()} '{stored.name}' to {self._owner_label(owner)}"
        self.statusBar().showMessage(f"{message}. {note}" if note else message, 8000 if note else 5000)
        return stored

    def _copy_attachment(self, attachment_id: int) -> None:
        """Copy: keeps the attachment's dict (no id, no owner) in an
        in-app clipboard for Paste Attachment."""
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        self._attachment_clipboard = attachment_to_dict(attachment)
        # A linked radar, transmitter or receiver also carries a copy of the
        # antenna it resolves to now, so a paste onto an owner without that
        # antenna can embed it.
        self._attachment_clipboard_antenna = None
        self._attachment_clipboard_mask = None
        holder = antenna_settings_holder(attachment)
        if holder is not None and holder.antenna_link is not None:
            owner_attachments = self._attachments_by_owner.get(attachment.owner_marker_id, [])
            source = resolve_antenna(attachment, owner_attachments)
            if source is not None:
                self._attachment_clipboard_antenna = antenna_to_dict(source)
                self._attachment_clipboard_mask = copy.deepcopy(effective_body_mask(attachment, owner_attachments))
        self._object_browser_panel.set_paste_enabled(True)
        self.statusBar().showMessage(f"Copied {attachment.type.display_name.lower()} '{attachment.name}'.", 4000)

    def _paste_attachment(self, object_id: int) -> None:
        """Paste Attachment: a new copy of the clipboard's attachment on
        the object (renamed and re-aimed per ruling 18). A linked radar
        pasted onto an owner without that antenna gets the copied antenna
        embedded (spec 1.3)."""
        if self._attachment_clipboard is None:
            return
        source = self._attachment_clipboard_antenna
        self._attach_copy(
            object_id, attachment_from_dict(copy.deepcopy(self._attachment_clipboard)),
            antenna_from_dict(source) if source is not None else None, self._attachment_clipboard_mask,
        )

    def _library_copy(self, attachment: Attachment) -> Attachment:
        """What Save to Library writes (C2 plan ruling 16): the attachment
        itself, except that a linked radar, transmitter or receiver is
        written with its antenna embedded (_embeddable_antenna of the
        antenna it resolves to, or the type's default when the link
        dangles), so the file never depends on an antenna that isn't in
        it; the body mask it used while linked comes along
        (_embedded_copy). The stored attachment is not changed."""
        holder = antenna_settings_holder(attachment)
        if holder is None or holder.antenna_link is None:
            return attachment
        owner_attachments = self._attachments_by_owner.get(attachment.owner_marker_id, [])
        return self._embedded_copy(attachment, owner_attachments, resolve_antenna(attachment, owner_attachments))

    def _save_attachment_to_library(self, attachment_id: int) -> None:
        """Save to Library...: a save dialog opened in the attachment
        library folder (created first), pre-filled with the attachment's
        name. The dialog itself asks before overwriting an existing file."""
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        # Creating the library folder or writing the file can fail with
        # OSError (a read-only folder, a full disk, a path under a file);
        # either is reported in a message box, the same way Save Scenario
        # reports a write error, instead of escaping as a traceback.
        try:
            attachment_library.LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(
                self, "Save to Library failed",
                f"Could not create the library folder {attachment_library.LIBRARY_DIR}:\n{exc}",
            )
            return
        path, _filter = QFileDialog.getSaveFileName(
            self, "Save to Library", str(attachment_library.library_path_for(attachment.name)),
            f"FlightCore attachment (*{attachment_library.FILE_SUFFIX})",
        )
        if not path:
            return
        if not path.endswith(attachment_library.FILE_SUFFIX):
            path += attachment_library.FILE_SUFFIX
        try:
            attachment_library.save_to_library(self._library_copy(attachment), Path(path))
        except OSError as exc:
            QMessageBox.critical(self, "Save to Library failed", f"Could not write {path}:\n{exc}")
            return
        self.statusBar().showMessage(f"Saved '{attachment.name}' to {path}", 6000)

    def _add_menu_attachment(self, object_id: int, type_value: str) -> Attachment | None:
        """An Object Browser Insert entry or an Attachments page Add
        button: type_value is an AttachmentType value, or "jammer" (a
        Transmitter with role jammer, C3 spec 4.7). Opens its Properties."""
        if type_value == ROLE_JAMMER:
            return self._add_attachment(object_id, AttachmentType.TRANSMITTER, open_properties=True, role=ROLE_JAMMER)
        return self._add_attachment(object_id, AttachmentType(type_value), open_properties=True)

    def _add_attachment(self, object_id: int, kind: AttachmentType, open_properties: bool,
                        role: str | None = None) -> Attachment | None:
        """Insert Default / Define Properties / Add Radar / Add Sensor / Add Antenna: a
        default radar, sensor or antenna (default_attachment) on the object. A
        platform uses its type's Platform Library presets; the SUT uses the
        built-in defaults. role ROLE_JAMMER adds the default jammer
        (default_jammer) instead. Opens its Properties when open_properties."""
        owner = self._owner_for_object(object_id)
        if owner is None:
            radar_preset, eoir_preset = None, None
        else:
            marker = self._marker_by_id(owner)
            if marker is None:
                return None
            radar_preset, eoir_preset = self._platform_defaults_for_kind(marker.kind)
        names = [a.name for a in self._attachments_by_owner.get(owner, [])]
        default = (default_jammer(names) if role == ROLE_JAMMER
                   else default_attachment(kind, radar_preset, eoir_preset, names))
        stored = self._attach_copy(object_id, default)
        if stored is not None and open_properties:
            self._open_attachment_properties(stored.id)
        return stored

    def _apply_attachment(self, attachment: Attachment) -> bool:
        """A Properties window's Apply, an Object Browser toggle or a
        rename. An Antenna, Transmitter or Receiver whose new name is
        already used by another of the same type on the same owner is
        refused: a warning says so and nothing is stored (returns False).
        Renaming one also re-points everything that names it
        (_renamed_references); the attachment and those references are
        written in one database transaction (C2 spec 1.3, C3 spec 1.4).
        Returns True when stored."""
        old = self._attachment_by_id(attachment.id)
        renamed = old is None or old.name != attachment.name
        # Only a rename is checked, so a hand-edited file's duplicate
        # names (C2 ruling 17) can still be toggled or edited.
        if (attachment.type in _REFERENCED_TYPES and renamed
                and self._name_taken(attachment.owner_marker_id, attachment.name, attachment.id, attachment.type)):
            QMessageBox.warning(
                self, "Name in use",
                f'{self._owner_label(attachment.owner_marker_id)} already has a '
                f'{attachment.type.display_name.lower()} named "{attachment.name}". Choose another name.',
            )
            return False
        changed = [attachment]
        if old is not None and renamed:
            changed += self._renamed_references(old, attachment.name)
        self._marker_store.update_attachments(changed)
        self._reload_attachments()
        self._set_scenario_modified(True)
        return True

    def _renamed_references(self, old: Attachment, new_name: str) -> list[Attachment]:
        """Copies of every attachment that names old, re-pointed at
        new_name: for an Antenna, the radars, transmitters and receivers
        on its owner linked to it (antenna_link); for a Transmitter, every
        Receiver on any owner whose link_from names it; for a Receiver,
        every Transmitter on its owner relaying it (relay_of). Empty for
        any other type."""
        if old.type is AttachmentType.ANTENNA:
            return [self._with_antenna(user, None, new_name) for user in self._antenna_users(old)]
        if old.type is AttachmentType.TRANSMITTER:
            reference = {"owner": owner_ref(old.owner_marker_id), "name": old.name}
            return [
                replace(a, receiver=replace(a.receiver, link_from={"owner": reference["owner"], "name": new_name}))
                for attachments in self._attachments_by_owner.values() for a in attachments
                if a.type is AttachmentType.RECEIVER and a.receiver.link_from == reference
            ]
        if old.type is AttachmentType.RECEIVER:
            return [
                replace(a, transmitter=replace(a.transmitter, relay_of=new_name))
                for a in self._attachments_by_owner.get(old.owner_marker_id, [])
                if a.type is AttachmentType.TRANSMITTER and a.transmitter.relay_of == old.name
            ]
        return []

    def _toggle_attachment(self, attachment_id: int) -> None:
        """Radiating / Active on or off from the Object Browser."""
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        self._apply_attachment(replace(attachment, enabled=not attachment.enabled))

    def _rename_attachment(self, attachment_id: int) -> None:
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        name, ok = QInputDialog.getText(self, "Rename", "Name:", text=attachment.name)
        if ok and name.strip():
            self._apply_attachment(replace(attachment, name=name.strip()))

    def _remove_attachment(self, attachment_id: int) -> None:
        """Delete, after confirmation; closes its Properties window.
        Deleting an Antenna that radars, transmitters or receivers link to
        says how many, and those get an embedded copy of it first (spec
        1.3). Deleting a Transmitter or Receiver leaves references to it
        dangling (C3 spec 1.4)."""
        attachment = self._attachment_by_id(attachment_id)
        if attachment is None:
            return
        users = self._antenna_users(attachment) if attachment.type is AttachmentType.ANTENNA else []
        text = (f'Delete {attachment.type.display_name.lower()} "{attachment.name}" from '
                f"{self._owner_label(attachment.owner_marker_id)}?")
        if users:
            count = len(users)
            noun = "radar" if all(a.type is AttachmentType.RADAR for a in users) else "attachment"
            text += (f"\n\n{count} {noun}{'s' if count != 1 else ''} use{'s' if count == 1 else ''} this antenna. "
                     f"Their antennas will become embedded copies.")
        reply = QMessageBox.question(self, "Delete attachment", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        if users:
            # Each linked radar, transmitter or receiver gets its own copy of
            # the antenna (comm_antenna() instead of a legacy sector antenna
            # for a transmitter or receiver) and of the body mask it used
            # (the antenna's, else its own: _embedded_copy), written in one
            # transaction, before the antenna itself is deleted.
            owner_attachments = self._attachments_by_owner.get(attachment.owner_marker_id, [])
            self._marker_store.update_attachments([
                self._embedded_copy(user, owner_attachments, attachment.antenna) for user in users
            ])
        self._properties_windows.close(("attachment", attachment_id))
        self._close_link_budget(attachment_id)
        self._marker_store.remove_attachment(attachment_id)
        self._reload_attachments()
        self._set_scenario_modified(True)

    def _open_link_budget(self, receiver_id: int) -> None:
        """Link Budget... / double-clicking a Receiver row (spec 3.5): opens
        that receiver's Link Budget window, or raises it when it is open
        already. Anything but a comm Receiver id (an ESM receiver has no link) is ignored. The window follows
        every tick and every rename."""
        window = self._link_budget_windows.get(receiver_id)
        if window is None:
            attachment = self._attachment_by_id(receiver_id)
            if (attachment is None or attachment.type is not AttachmentType.RECEIVER
                    or attachment.receiver.role != ROLE_COMM):
                return
            window = LinkBudgetWindow(
                lambda: self._link_budget_title(receiver_id), lambda: self._link_budget_text(receiver_id), self,
            )
            self._link_budget_windows[receiver_id] = window
            window.destroyed.connect(lambda _obj=None, rid=receiver_id: self._link_budget_windows.pop(rid, None))
            self.comm_links_updated.connect(window.refresh)
            self.attachments_changed.connect(window.refresh)
        window.show()
        window.raise_()
        window.activateWindow()

    def _link_budget_title(self, receiver_id: int) -> str:
        """The Link Budget window's title, "Link Budget - <receiver> on
        <owner>", built from the receiver's and owner's current names so
        it follows renames."""
        attachment = self._attachment_by_id(receiver_id)
        if attachment is None:
            return "Link Budget"
        return f"Link Budget - {attachment.name} on {self._owner_label(attachment.owner_marker_id)}"

    def _link_budget_text(self, receiver_id: int) -> str:
        """The Link Budget window's text for one receiver: its latest
        LinkResult written out by link_budget_text, each hop's ends and
        each jammer named "Owner / Name" (by the attachment's own owner
        while it exists, else by the owner the hop recorded)."""
        attachment = self._attachment_by_id(receiver_id)
        if attachment is None:
            return "This receiver no longer exists."
        result = self._link_tick.results.get(receiver_id) if self._link_tick is not None else None

        def label_for(owner, attachment_id) -> str:
            end = self._attachment_by_id(attachment_id)
            if end is None:
                return f"{self._owner_label(owner)} / #{attachment_id}"
            return f"{self._owner_label(end.owner_marker_id)} / {end.name}"

        return link_budget_text(f"{attachment.name} on {self._owner_label(attachment.owner_marker_id)}", result,
                                label_for)

    def _close_link_budget(self, receiver_id: int | None = None) -> None:
        """Closes one receiver's Link Budget window (receiver_id), or
        every one of them (None)."""
        ids = list(self._link_budget_windows) if receiver_id is None else [receiver_id]
        for rid in ids:
            window = self._link_budget_windows.pop(rid, None)
            if window is not None:
                window.close()

    def _open_attachment_properties(self, attachment_id: int) -> None:
        attachment = self._attachment_by_id(attachment_id)
        if attachment is not None:
            self._properties_windows.open(
                ("attachment", attachment_id), lambda: self._build_attachment_properties_window(attachment),
            )

    def _open_antenna_by_name(self, owner_marker_id: int | None, name: str) -> None:
        """A radar window's Open antenna...: opens (or raises) the
        Properties of the owner's Antenna called name."""
        for attachment in self._attachments_by_owner.get(owner_marker_id, []):
            if attachment.type is AttachmentType.ANTENNA and attachment.name == name:
                self._open_attachment_properties(attachment.id)
                return

    def _performance_target(self, owner_marker_id: int | None) -> tuple[str, str, str]:
        """(label, RCS preset id, IR signature preset id) of what an
        attachment's Performance figures are computed against (plan ruling
        17): the SUT for a platform's attachment, the Aircraft platform
        type for the SUT's own."""
        if owner_marker_id is not None:
            return ("SUT", self._settings_store.get_sut_rcs_preset_id(),
                    self._settings_store.get_sut_eoir_signature_preset_id())
        profile = self._platform_profile_store.get(MarkerKind.EMITTER_AIRBORNE)
        return "Aircraft", profile.rcs_preset_id, profile.ir_signature_preset_id

    def _build_attachment_properties_window(self, attachment: Attachment):
        """Builds a radar, sensor, antenna, transmitter or receiver
        Properties window and keeps it
        in step with toggles and renames made elsewhere (attachments_changed
        -> AttachmentBinding.refresh_from_store)."""
        window = self._build_attachment_window_body(attachment)
        binding = window.attachment_binding
        binding.fetch = lambda: self._attachment_by_id(attachment.id)
        if attachment.type in _REFERENCED_TYPES:
            binding.name_taken = lambda name: self._name_taken(
                attachment.owner_marker_id, name, attachment.id, attachment.type)
        form = window.attachment_form
        if attachment.type in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER) or (
                attachment.type is AttachmentType.RADAR and form.antenna_form is not None):
            form.open_antenna_requested.connect(
                lambda name: self._open_antenna_by_name(attachment.owner_marker_id, name)
            )
        if attachment.type is AttachmentType.RECEIVER:
            # The Performance page shows the form's current values against
            # the receiver's latest link result, refreshed every tick.
            window.performance_panel.follow(
                form.settings,
                lambda: self._link_tick.results.get(attachment.id) if self._link_tick is not None else None,
            )
            self.comm_links_updated.connect(window.performance_panel.refresh)
        self.attachments_changed.connect(binding.refresh_from_store)
        return window

    def _build_attachment_window_body(self, attachment: Attachment):
        owner = attachment.owner_marker_id
        label, rcs_id, ir_id = self._performance_target(owner)
        # A stored SUT signature id can be stale (a renamed preset), so an
        # unknown id falls back to the default rather than blocking the window.
        rcs_preset = RCS_PRESETS.get(rcs_id) or RCS_PRESETS[DEFAULT_SUT_RCS_PRESET_ID]
        ir_preset = EOIR_SIGNATURE_PRESETS.get(ir_id) or EOIR_SIGNATURE_PRESETS[DEFAULT_SUT_EOIR_SIGNATURE_PRESET_ID]
        if owner is None:
            targets = [(m.name, f"marker:{m.id}") for m in self._emitter_markers]
        else:
            targets = [("SUT", TARGET_SUT)]
        # E3: what the Body Mask page needs - the owner's preset list and its 3D model.
        marker = self._marker_by_id(owner) if owner is not None else None
        mask_args = dict(owner_kind="sut" if marker is None else KIND_NAMES.get(marker.kind, "facility"),
                         get_model=lambda: self._model_for_owner(owner))
        if attachment.type in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER):
            on_owner = lambda: self._attachments_by_owner.get(owner, [])
            comm_args = dict(
                # Legacy sector antennas have no gain of their own, so a
                # transmitter or receiver can't link to one.
                antenna_choices=lambda: [a.name for a in on_owner()
                                         if a.type is AttachmentType.ANTENNA and a.antenna.model != MODEL_SECTOR],
                resolve_antenna_name=lambda name: next(
                    (a.antenna for a in on_owner() if a.type is AttachmentType.ANTENNA and a.name == name), None),
            )
            if attachment.type is AttachmentType.TRANSMITTER:
                return build_transmitter_properties_window(
                    attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets,
                    self._apply_attachment, self,
                    receiver_choices=lambda: [a.name for a in on_owner() if a.type is AttachmentType.RECEIVER
                                              and a.receiver.role == ROLE_COMM],
                    **comm_args, **mask_args,
                )
            return build_receiver_properties_window(
                attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets,
                self._apply_attachment, self,
                transmitter_choices=lambda: self._comm_transmitter_choices(owner), **comm_args, **mask_args,
            )
        if attachment.type is AttachmentType.ANTENNA:
            return build_antenna_properties_window(
                attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets,
                self._apply_attachment, self, **mask_args,
            )
        if attachment.type is AttachmentType.RADAR:
            rcs_m2 = rcs_at_aspect(rcs_preset, 0.0)  # head-on
            return build_radar_properties_window(
                attachment, self._owner_label(owner), self._owner_is_airborne(owner), label, rcs_m2,
                self._apply_attachment, self,
                antenna_targets=targets,
                antenna_choices=lambda: [a.name for a in self._attachments_by_owner.get(owner, [])
                                         if a.type is AttachmentType.ANTENNA],
                resolve_antenna_name=lambda name: next(
                    (a.antenna for a in self._attachments_by_owner.get(owner, [])
                     if a.type is AttachmentType.ANTENNA and a.name == name), None),
                **mask_args,
            )
        return build_sensor_properties_window(
            attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets, label,
            ir_preset, self._apply_attachment, self, **mask_args,
        )

    def _make_attachments_page(self, object_id: int) -> AttachmentsPage:
        """The Attachments page for a platform's or the SUT's Properties
        window, kept current through attachments_changed."""
        owner = self._owner_for_object(object_id)
        page = AttachmentsPage(lambda: list(self._attachments_by_owner.get(owner, [])))
        page.add_requested.connect(lambda type_value: self._add_menu_attachment(object_id, type_value))
        page.remove_requested.connect(self._remove_attachment)
        page.properties_requested.connect(self._open_attachment_properties)
        self.attachments_changed.connect(page.reload)
        return page

    # -- Insert Object (spec section 7) -------------------------------------------

    def _build_insert_menu(self) -> None:
        """Insert > Insert Object... (Ctrl+I, also on the scenario toolbar)
        and one entry per object type, which opens the dialog with that
        type already chosen."""
        self._insert_object_action = QAction(icon("insert"), "Insert Object...", self)
        self._insert_object_action.setShortcut(QKeySequence("Ctrl+I"))
        self._insert_object_action.triggered.connect(lambda: self.open_insert_object_dialog())
        menu = self._menus["insert"]
        menu.addAction(self._insert_object_action)
        menu.addSeparator()
        for kind, label, icon_name in OBJECT_TYPES:
            action = menu.addAction(icon(icon_name), f"{label}...")
            action.triggered.connect(lambda _checked=False, k=kind: self.open_insert_object_dialog(k))
        menu.addSeparator()
        for attachment_type, label, icon_name, role in ATTACHED_TYPES:
            action = menu.addAction(icon(icon_name), f"{label}...")
            action.triggered.connect(
                lambda _checked=False, t=attachment_type, r=role: self.open_insert_object_dialog(attachment_type=t,
                                                                                               role=r)
            )
        self._scenario_toolbar.addSeparator()
        self._scenario_toolbar.addAction(self._insert_object_action)

    def open_insert_object_dialog(
        self, kind: MarkerKind | None = None, attachment_type: AttachmentType | None = None,
        role: str | None = None,
    ) -> None:
        """Insert > Insert Object... (Ctrl+I, toolbar) and the per-type
        Insert entries. With no scenario open it only says so in the status
        bar. Otherwise it opens InsertObjectDialog with the airport list,
        the 2D map's centre as the Define Properties default, kind
        (None = Aircraft) or attachment_type (Radar/Sensor/Antenna/Transmitter/Receiver;
        with role ROLE_JAMMER, Jammer) chosen, and the
        SUT plus every platform as Attach to choices (the object selected in
        the Object Browser first). On Insert of an attachment it hands the
        type, method, owner and any loaded file to _insert_attachment;
        otherwise the chosen type, method, position, altitude and airport go
        to _insert_object."""
        if self._scenario_info is None:
            self.statusBar().showMessage("Create or open a scenario first.", 5000)
            return
        targets = [("SUT", SUT_OBJECT_ID)] + [
            (f"{KIND_LABELS[m.kind]} - {m.name}", m.id) for m in self._emitter_markers if m.id is not None
        ]
        selected = self._object_browser_panel.selected_marker_id()
        initial_owner = selected if selected in {object_id for _label, object_id in targets} else SUT_OBJECT_ID
        dialog = InsertObjectDialog(
            airport_choices(), self._map_panel.map_view.center_latlon(), kind, self,
            attach_targets=targets, initial_owner=initial_owner, initial_attachment_type=attachment_type,
            initial_attachment_role=role,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        if dialog.selected_attachment_type() is not None:
            self._insert_attachment(dialog.selected_attachment_type(), dialog.method(), dialog.attach_owner_id(),
                                    dialog.loaded_attachment(), dialog.selected_role())
            return
        lat, lon = dialog.position()
        self._insert_object(
            dialog.selected_kind(), dialog.method(), lat=lat, lon=lon,
            altitude_ft=dialog.altitude_ft(), airport=dialog.airport(),
        )

    def _insert_attachment(
        self, kind: AttachmentType, method: str, object_id: int, loaded: Attachment | None = None,
        role: str | None = None,
    ) -> Attachment | None:
        """Carries out an Insert window choice for an attached Radar, Sensor,
        Antenna, Transmitter or Receiver on object_id (SUT_OBJECT_ID or a platform): Insert Default
        attaches the default without opening Properties, Define Properties
        attaches it and opens Properties, From File... attaches a copy of
        loaded (the dialog already checked its type). role ROLE_JAMMER (the
        Jammer row) makes the default a jammer."""
        if method == METHOD_ATTACH_FILE:
            return self._attach_copy(object_id, loaded) if loaded is not None else None
        return self._add_attachment(object_id, kind, open_properties=method == METHOD_ATTACH_DEFINE, role=role)

    def _insert_object(
        self, kind: MarkerKind, method: str, lat: float | None = None, lon: float | None = None,
        altitude_ft: float = DEFAULT_AIRBORNE_ALTITUDE_FT, airport=None,
    ) -> int | None:
        """Carries out an Insert Object choice. Click on 2D Map only arms
        the map (shown first if the layout hides it); the click finishes
        in _on_insert_map_click. From Airport Database places the object at
        airport's position and needs an airport: without one it says so in
        the status bar and creates nothing. Insert Default places it at
        the 2D map's centre; Define Properties uses lat and lon as given.
        Returns the new marker id, or None when nothing was created yet."""
        if method not in methods_for_kind(kind):
            self.statusBar().showMessage(f"A {KIND_LABELS[kind].lower()} can't be inserted that way.", 5000)
            return None
        if method == METHOD_AIRPORT and airport is None:
            self.statusBar().showMessage(
                f"Choose an airport to insert the {KIND_LABELS[kind].lower()} at.", 5000
            )
            return None
        if method == METHOD_MAP_CLICK:
            if not self._map_panel.isVisible():
                self.set_workspace_layout("map")
            self._pending_insert_altitude_ft = altitude_ft
            map_view = self._map_panel.map_view
            map_view.set_armed_insert_kind(kind)
            map_view.setFocus()
            self.statusBar().showMessage(
                f"Click the 2D map to place the {KIND_LABELS[kind].lower()}. Esc cancels.", 10000
            )
            return None
        if method == METHOD_AIRPORT:
            lat, lon = airport.lat, airport.lon
        elif method == METHOD_DEFAULT:
            lat, lon = self._map_panel.map_view.center_latlon()
        return self._create_object(kind, lat, lon, altitude_ft, airport=airport,
                                   open_properties=method != METHOD_DEFAULT)

    def _on_insert_map_click(self, lat: float, lon: float, kind: MarkerKind) -> None:
        """MapView.insert_click_requested: the armed Click on 2D Map
        insert landed at (lat, lon). Creates the object there with the
        altitude _insert_object stored when it armed the map, then selects
        it and opens its Properties as _create_object does. A Route page's
        Pick Centre on Map uses the same one-click arming: then the click
        sets that page's pattern centre instead, and a Position page's Pick
        on Map moves that platform's unapplied latitude/longitude."""
        if self._position_pick_marker_id is not None:
            window = self._properties_windows.window(("marker", self._position_pick_marker_id))
            self._position_pick_marker_id = None
            if window is not None:
                window.position_form.pick_position(lat, lon)
            return
        if self._planned_route_pick is not None and self._planned_route_pick[1]:
            marker_id = self._planned_route_pick[0]
            self._planned_route_pick = None
            form = self._planned_route_form_for(marker_id)
            if form is not None:
                form.set_pattern_center(lat, lon)
            return
        self._create_object(kind, lat, lon, self._pending_insert_altitude_ft)

    def _create_object(
        self, kind: MarkerKind, lat: float, lon: float, altitude_ft: float, airport=None,
        open_properties: bool = True,
    ) -> int | None:
        """One new scenario object, then selected (ruling 29). Emitters get
        the Platform Library's radar and EOIR for their kind and Add
        Emitter's default range and mast height, through the same
        _on_emitter_added as the map's right-click Add Emitter; their
        Properties window opens unless open_properties is False (Insert
        Default). A waypoint goes through _on_point_added, which asks for
        the altitude and speed to fly to it (ruling 27). A destination is
        an airport set on FlightGear's route manager (ruling 28)."""
        existing_names = [marker.name for marker in self._marker_store.load_all()]
        if kind is MarkerKind.DESTINATION:
            marker = self._marker_store.add(
                MapMarker(kind=MarkerKind.DESTINATION, name=f"{airport.icao} {airport.name}", lat=lat, lon=lon)
            )
            self._refresh_markers()
            if self._autopilot is not None:
                self._on_route_destination_set(airport.icao, "")
            else:
                self.statusBar().showMessage(
                    f"Destination {airport.icao} marked on the map. Connect to FlightGear to set it on the route.",
                    8000,
                )
            # Destinations aren't saved in scenario files, so this doesn't mark the scenario modified.
            marker_id = marker.id
        elif kind is MarkerKind.WAYPOINT:
            marker_id = self._on_point_added(lat, lon, unique_object_name(KIND_LABELS[kind], existing_names))
        else:
            radar_preset_id, eoir_preset_id = self._platform_defaults_for_kind(kind)
            marker_id = self._on_emitter_added(
                lat, lon, kind, unique_object_name(KIND_LABELS[kind], existing_names),
                DEFAULT_EMITTER_RANGE_KM, DEFAULT_EMITTER_MAST_HEIGHT_M, radar_preset_id, eoir_preset_id,
                altitude_ft=altitude_ft,
            )
        if marker_id is None:
            return None
        self._select_new_object(marker_id)
        if open_properties and kind.is_emitter:
            self._on_object_properties_requested(marker_id)
        return marker_id

    def _select_new_object(self, marker_id: int | None) -> None:
        """Selects a just-created object on the map and in the Object Browser."""
        if marker_id is None:
            return
        self._map_panel.map_view.set_selected_marker(marker_id)
        self._on_map_marker_selected(marker_id)

    def _on_map_point_added(self, lat: float, lon: float, name: str) -> None:
        """The map's right-click Add Waypoint Here: added, then selected."""
        self._select_new_object(self._on_point_added(lat, lon, name))

    def _on_map_emitter_added(
        self, lat, lon, kind, name, range_km, mast_height_agl_m, radar_preset_id, eoir_sensor_preset_id,
        facing_deg=None, sector_width_deg=None, radar_rf_params=None,
    ) -> None:
        """The map's right-click Add Emitter (MapPanel.emitter_added_requested):
        added, then selected (ruling 29)."""
        self._select_new_object(self._on_emitter_added(
            lat, lon, kind, name, range_km, mast_height_agl_m, radar_preset_id, eoir_sensor_preset_id,
            facing_deg, sector_width_deg, radar_rf_params,
        ))

    def _assign_placed_slot(self, marker: MapMarker) -> None:
        """Gives a newly placed Static/Marine/Ship marker the lowest free
        slot in its kind's FlightGear pool and pushes its placement (a
        no-op for other kinds). Slots are assigned whether or not that
        kind currently has a model installed - writes to a pool that
        doesn't exist in FlightGear are harmless no-ops, and this way an
        install + restart later needs no reassignment. With every slot
        taken, the marker still works on the map and in every detection
        calculation; it just has no FlightGear model, which the status bar
        says."""
        kind_key = _PLACED_KIND_KEYS_BY_MARKER_KIND.get(marker.kind)
        if kind_key is None or marker.id is None:
            return
        used = {slot for key, slot in self._placed_slot_by_marker_id.values() if key == kind_key}
        free_slot = next((s for s in range(PLACED_OBJECT_SLOTS_PER_KIND) if s not in used), None)
        if free_slot is None:
            self.statusBar().showMessage(
                f"Note: more than {PLACED_OBJECT_SLOTS_PER_KIND} {marker.kind.plural_name.lower()} - "
                f"'{marker.name}' is on the map but won't appear in FlightGear's 3D view",
                8000,
            )
            return
        self._placed_slot_by_marker_id[marker.id] = (kind_key, free_slot)
        self._push_placed_object(marker)

    def _push_placed_object(self, marker: MapMarker) -> None:
        """Sends this marker's placement to its FlightGear slot, facing its
        own facing_deg (0 = north if unset). Skipped while disconnected -
        _on_autopilot_connected resends everything."""
        entry = self._placed_slot_by_marker_id.get(marker.id)
        if entry is None or self._autopilot is None:
            return
        kind_key, slot = entry
        self._autopilot.set_placed_object(kind_key, slot, marker.lat, marker.lon, marker.facing_deg or 0.0)

    def _release_placed_slot(self, marker_id: int) -> None:
        """Frees a removed marker's slot. If another marker of the same kind
        is waiting without a slot (it was placed while all
        PLACED_OBJECT_SLOTS_PER_KIND were taken), the oldest one takes the
        freed slot and is pushed to FlightGear at once; otherwise the slot
        is parked in FlightGear now if connected (while disconnected, the
        next connect parks every slot no marker owns, see
        _on_autopilot_connected)."""
        entry = self._placed_slot_by_marker_id.pop(marker_id, None)
        if entry is None:
            return
        kind_key, _slot = entry
        waiting = next(
            (
                m for m in self._emitter_markers
                if m.id is not None and m.id != marker_id
                and _PLACED_KIND_KEYS_BY_MARKER_KIND.get(m.kind) == kind_key
                and m.id not in self._placed_slot_by_marker_id
            ),
            None,
        )
        if waiting is not None:
            self._placed_slot_by_marker_id[waiting.id] = entry
            self._push_placed_object(waiting)
            return
        if self._autopilot is not None:
            self._autopilot.clear_placed_object(*entry)

    def _register_airborne_emitter(
        self, marker_id: int, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float
    ) -> None:
        # Assigns this emitter's permanent "A<n>" label/color the instant
        # it exists, before anything else (the map, the Emitters panel
        # table) ever paints/lists it - see EmitterIdentityRegistry.
        # assign's own docstring for why this is safe to call
        # unconditionally even though nothing about identity assignment
        # depends on the rest of this method. This is the one place every
        # airborne-creation path (_on_emitter_added, pattern-start,
        # Fly-With-SUT, and the move/edit re-registration path) funnels
        # through, so it's the single spot that needs to assign it.
        self._emitter_identity_registry.assign(marker_id, MarkerKind.EMITTER_AIRBORNE)
        slot = self._next_airborne_slot
        # The last _REPLAY_RESERVED_SLOT_COUNT slots are reserved for
        # session replay's own ghosts (both the main aircraft's and
        # replayed emitters') - real emitters round-robin through
        # everything else, so a replay running at the same time as real
        # emitters can never collide with one of them for a slot.
        self._next_airborne_slot = (self._next_airborne_slot + 1) % (AIRBORNE_EMITTER_SLOT_COUNT - _REPLAY_RESERVED_SLOT_COUNT)
        # _airborne_slot_to_marker_id only ever holds currently-registered
        # emitters (an entry is deleted the moment its owner is removed -
        # see _on_marker_remove_requested), so an entry already present
        # here means a still-live emitter genuinely owns this slot: with
        # more than AIRBORNE_EMITTER_SLOT_COUNT - _REPLAY_RESERVED_SLOT_COUNT
        # emitters registered at once, both now drive the same FlightGear
        # AI model (both telnet and the fast UDP feed key purely by slot),
        # so one visibly teleports between two unrelated aircrafts'
        # positions every tick with nothing else in the UI explaining why
        # - surfaced here rather than left as a silent, confusing mismatch
        # between the 2D map (keyed by marker, unaffected) and FlightGear's
        # own 3D view (keyed by slot).
        existing_marker_id = self._airborne_slot_to_marker_id.get(slot)
        if existing_marker_id is not None and existing_marker_id != marker_id:
            existing_identity = self._emitter_identity_registry.get(existing_marker_id)
            new_identity = self._emitter_identity_registry.get(marker_id)
            existing_label = existing_identity.label if existing_identity is not None else f"marker {existing_marker_id}"
            new_label = new_identity.label if new_identity is not None else f"marker {marker_id}"
            self.statusBar().showMessage(
                f"Warning: {new_label} shares a FlightGear slot with {existing_label} - "
                f"more than {AIRBORNE_EMITTER_SLOT_COUNT - _REPLAY_RESERVED_SLOT_COUNT} airborne "
                f"emitters are registered at once, so both will visibly conflict in FlightGear's "
                f"own 3D view (the 2D map is unaffected).",
                12000,
            )
        # See this class's own _airborne_slot_to_marker_id comment for why
        # command_timed needs this reverse lookup.
        self._airborne_slot_to_marker_id[slot] = marker_id
        self._airborne_emitter_state[marker_id] = {
            "slot": slot,
            "lat": lat,
            "lon": lon,
            "altitude_ft": altitude_ft,
            # The altitude _on_airborne_emitter_tick's
            # step_altitude_ft_toward() ramps altitude_ft TOWARD, at a
            # bounded realistic climb/descent rate, instead of altitude_ft
            # itself snapping straight to a new value the instant it's
            # requested. Starts equal to altitude_ft (no artificial climb
            # on registration) - set to a genuinely different value by
            # _on_airborne_emitter_edited when the user actually requests
            # a new altitude. See step_altitude_ft_toward's own docstring.
            "target_altitude_ft": altitude_ft,
            # Derived by _on_airborne_emitter_tick from the actual
            # climb/descent rate step_altitude_ft_toward used this tick
            # (0.0 for level flight).
            "vertical_speed_fps": 0.0,
            # An emitter's pitch is genuinely derived each tick from
            # vertical_speed_fps/speed_kt via compute_pitch_deg (see that
            # function's own docstring), the same way SUT's pitch comes
            # from FlightGear's real flight-dynamics model, rather than
            # being a fixed placeholder value.
            "pitch_deg": 0.0,
            "heading_deg": heading_deg,
            # Filled in by _on_command_timed once this emitter's position
            # has actually been pushed to FlightGear at least once; None
            # until then (shown as "--", not a fabricated 0ms/0s).
            "last_update_rtt_ms": None,
            "last_update_wall_time": None,
            "speed_kt": speed_kt,
            # Route/pattern mode - fgcore/mapping/emitters.py's Segment/
            # position_at_elapsed_time, an exact closed-form flight path
            # evaluated directly from elapsed time, not accumulated tick by
            # tick - see position_at_elapsed_time's own docstring for why
            # that matters for accuracy on a long-repeating pattern.
            # segments is None until a route/pattern starts
            # (_on_pattern_start_requested/_on_airborne_route_start);
            # manual control (_on_airborne_emitter_edited) always clears
            # it, since direct user input overrides automation immediately.
            # path_start_lat/lon/heading_deg is the fixed reference point
            # segments are flown relative to; path_start_time is the
            # _sim_elapsed_clock.now() reading elapsed time is measured from -
            # reset every time a route/pattern (re)starts.
            "segments": None,
            "path_start_lat": lat,
            "path_start_lon": lon,
            "path_start_heading_deg": heading_deg,
            "path_start_time": self._sim_elapsed_clock.now(),
            "route_index": 0,
            "route_repeat": True,
            # Coordinated-turn bank angle - always level until the first
            # tick of an actual route/pattern computes a real value; see
            # compute_bank_deg.
            "bank_deg": 0.0,
            # The single source of truth for "is a tagged pattern currently
            # the thing actually running for this emitter, with its
            # 'started' pattern_events row not yet matched by a 'stopped'
            # one." Inferring this from pattern_kind_label (never cleared
            # once set) plus segments/speed_kt (also never cleared by
            # _on_airborne_route_stop) would stay truthy forever after a
            # pattern was tagged, logging a second "stopped" row when
            # removing an already-stopped pattern's marker, while a
            # non-repeating pattern that finished naturally (reached_final
            # in _on_airborne_emitter_tick) would log no "stopped" row at
            # all. Set True in _on_pattern_start_requested, set False
            # (after logging exactly once) in _on_airborne_route_stop, the
            # reached_final natural-completion branch, and
            # _on_marker_remove_requested.
            "pattern_running": False,
        }
        # Starts the trail from the placement point rather than only after
        # the first tick moves it - a stationary emitter still gets a
        # (single-point, invisible until it moves) trail ready to extend
        # the moment it starts flying a route.
        self._map_panel.map_view.record_emitter_position(marker_id, lat, lon)
        # Left on telnet unconditionally even when the fast feed is active:
        # this is a brand-new emitter's very first position, a one-shot
        # event (not a recurring per-tick cost), and pushing it immediately
        # means it's visible right away instead of waiting for the fast
        # feed's own next periodic send (up to 250ms later) - negligible
        # one-time telnet traffic either way.
        if self._autopilot is not None:
            self._autopilot.set_airborne_emitter_position(slot, lat, lon, altitude_ft, heading_deg)
        self._rebuild_plan(marker_id)

    def _rebuild_plan(self, marker_id: int) -> None:
        """Builds the emitter's planned-route Timeline into state["plan"]
        from its marker's planned_route (None = no plan, or a route that
        can't be built yet, e.g. a pattern without its fields). Called when
        the emitter is registered, when a planned route is applied or
        dragged, and on scenario load; then redraws the planned routes on
        the map."""
        state = self._airborne_emitter_state.get(marker_id)
        marker = self._marker_by_id(marker_id)
        if state is None or marker is None:
            return
        plan = None
        # A route that fails validation (the Route page shows why) isn't built at all.
        if marker.planned_route is not None and planned_route_flyable(marker.planned_route):
            try:
                plan = build_timeline(marker.planned_route, default_altitude_ft=state["altitude_ft"])
            except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError, OverflowError):
                plan = None  # a second guard: not flyable as stored
        state["plan"] = plan
        self._refresh_planned_routes_map()

    def _refresh_planned_routes_map(self) -> None:
        """Draws every airborne emitter's planned route on the 2D Map (spec
        section 7): its flown path dashed, with numbered draggable waypoint
        dots for a waypoint route (a pattern shows its path only)."""
        routes = []
        for marker in self._marker_store.load_all():
            state = self._airborne_emitter_state.get(marker.id) if marker.id is not None else None
            plan = state.get("plan") if state is not None else None
            if plan is None or marker.planned_route is None:
                continue
            route = marker.planned_route
            dots = [(w.lat, w.lon, str(i)) for i, w in enumerate(route.waypoints, start=1)] \
                if route.route_type == "waypoints" else []
            routes.append((marker.id, marker.name, plan.path_points, dots))
        self._map_panel.map_view.set_planned_routes(routes)

    def _on_planned_route_point_moved(self, marker_id: int, index: int, lat: float, lon: float) -> None:
        """A planned waypoint dragged on the 2D Map: stores the moved route,
        rebuilds the plan (and the drawing), marks the scenario modified and
        refreshes an open Route page unless it has unapplied edits."""
        marker = self._marker_by_id(marker_id)
        route = marker.planned_route if marker is not None else None
        if route is None or not 0 <= index < len(route.waypoints):
            return
        waypoints = list(route.waypoints)
        waypoints[index] = replace(waypoints[index], lat=lat, lon=lon)
        self._store_planned_route(marker_id, replace(route, waypoints=tuple(waypoints)))

    def _store_planned_route(self, marker_id: int, route) -> None:
        """Stores an emitter's planned route edited outside its Route page
        (dragged on the 2D Map or in the 3D View): rebuilds the plan (and
        the drawing; a running emitter carries on along the new plan at the
        current scenario time), marks the scenario modified and refreshes
        an open Route page unless it has unapplied edits."""
        marker = self._marker_by_id(marker_id)
        if marker is None:
            return
        self._marker_store.update_fields(marker_id, planned_route=route)
        self._rebuild_plan(marker_id)
        self._set_scenario_modified(True)
        window = self._properties_windows.window(("marker", marker_id))
        binding = getattr(window, "planned_route_binding", None) if window is not None else None
        if binding is not None:
            binding.reload_if_clean(replace(marker, planned_route=route))

    def _on_pattern_start_requested(self, kind: str, params: dict) -> None:
        """A pattern (or custom route) started from the Patterns panel -
        PatternsPanel.pattern_start_requested. Creates a brand-new
        airborne emitter and immediately flies the route - one click
        instead of a place-emitter, open-dialog, click-Generate flow.
        Tags the emitter's state with the pattern's kind/dimensions
        (pattern_kind_label/center/dims_text) so _on_airborne_emitter_tick
        can show it in the Patterns panel's own live table, independent of
        any other pattern or manually driven emitter - a route built by
        hand in the Emitters panel's own control dialog (as opposed to this
        panel's Custom Waypoints card) has no single defining shape, so it's
        never tagged and never appears there.

        See _pattern_waypoints() for how a pattern kind/params turns into
        an actual waypoint list, and _on_pattern_fly_with_sut_requested for
        the equivalent "fly this with the main aircraft instead" entry
        point."""
        altitude_ft = params["altitude_ft"]
        speed_kt = params["speed_kt"]
        repeat = params["repeat"]
        # _pattern_waypoints is still used here only for center_lat/lon
        # (the Patterns panel's "Center" column) and kind_label/dims_text
        # (marker naming/display) - the actual flight geometry comes from
        # _pattern_flight_path's exact segments, not the flat waypoint
        # list.
        _waypoints, center_lat, center_lon, kind_label, dims_text = _pattern_waypoints(kind, params)
        start_lat, start_lon, start_heading_deg, segments = _pattern_flight_path(kind, params)

        # The marker/emitter's actual position starts at the path's own
        # start point (e.g. a circle's edge), not the abstract "center" -
        # placing it at center and dead-reckoning outward to the edge on
        # the first tick (the old behavior) meant a "circle" started by
        # flying straight through the middle, which is exactly the kind of
        # thing this rewrite exists to stop doing.
        marker = self._marker_store.add(
            MapMarker(kind=MarkerKind.EMITTER_AIRBORNE, name=f"{kind_label} Pattern", lat=start_lat, lon=start_lon)
        )
        self._refresh_markers()
        if marker.id is None:
            return
        self._register_airborne_emitter(marker.id, start_lat, start_lon, altitude_ft, start_heading_deg, speed_kt=0.0)
        state = self._airborne_emitter_state[marker.id]
        state.update(
            segments=segments, route_index=0, route_repeat=repeat, route_speed_kt=speed_kt, speed_kt=speed_kt,
            path_start_lat=start_lat, path_start_lon=start_lon, path_start_heading_deg=start_heading_deg,
            path_start_time=self._sim_elapsed_clock.now(),
            pattern_kind_label=kind_label, pattern_center_lat=center_lat, pattern_center_lon=center_lon,
            pattern_dims_text=dims_text,
            pattern_kind=kind,  # <-- new: the raw kind string, needed to
                                 # reconstruct this route on scenario load
                                 # (pattern_kind_label is a display string,
                                 # not necessarily the same text).
            # Raw params dict, kept as-is rather than picked apart into
            # separate state keys, so each individual dimension
            # (diameter_km/length_km/orientation_deg, etc.) can be shown
            # as its own explicit field rather than only dims_text's
            # single combined string. Whichever dimension keys actually
            # apply to `kind` (see DIMENSION_FIELD_SPECS) are always
            # available together, without _on_airborne_emitter_tick
            # needing to know per-kind which keys exist.
            pattern_params=dict(params),
            # See _register_airborne_emitter's own "pattern_running"
            # comment for the full story.
            pattern_running=True,
        )
        self._map_panel.set_emitter_pattern_preview(
            marker.id, sample_flight_path(start_lat, start_lon, start_heading_deg, segments)
        )
        feasibility_note = _pattern_feasibility_note(segments, speed_kt)
        status = f"Started {kind_label} pattern - {dims_text}"
        self.statusBar().showMessage(f"{status} ({feasibility_note})" if feasibility_note else status, 10000)
        # Durable start/stop record (see database.py's pattern_events
        # table docstring).
        self._logger.log_pattern_event(time.time(), marker.id, marker.name, kind_label, dims_text, "started")
        self._set_scenario_modified(True)

    def _on_move_sut_requested(self, lat: float, lon: float) -> None:
        """Map right-click "Move SUT Here..." (see
        MapView.move_sut_requested) - asks for altitude/heading/
        speed via SimulationStartDialog, then teleports the SUT straight
        there via the exact same AutopilotController.reposition_aircraft
        primitive _on_pattern_fly_with_sut_requested's own teleport
        checkbox already drives below, just standalone (no pattern
        attached) so a scenario can start from a clicked point without
        a takeoff, whether or not a pattern gets added afterward."""
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        dialog = SimulationStartDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._on_clear_target()
        self._autopilot.reposition_in_air(
            lat, lon, dialog.altitude_ft(), dialog.heading_deg(), dialog.speed_kt()
        )
        self.statusBar().showMessage(
            f"SUT moved to {fmt_position(lat, lon)} - aircraft teleported, no takeoff needed.", 8000
        )

    def _on_pattern_fly_with_sut_requested(self, kind: str, params: dict) -> None:
        """The main-aircraft equivalent of _on_pattern_start_requested
        above - pre-made patterns work for both SUT and airborne emitter.

        Flies the pattern by reusing airborne emitters' own exact
        closed-form path math (_pattern_flight_path -> Segment/
        position_at_elapsed_time), not a discrete polygon of waypoints
        flown one at a time via the plain Fly-To waypoint-queue/
        arrival-threshold mechanism (_on_point_added/_waypoint_queue).
        That queue mechanism is built for cross-country navigation, where
        a 1.5km arrival radius (_TARGET_ARRIVAL_THRESHOLD_KM) is
        reasonable slack; a default-sized pattern's polygon legs are often
        shorter than that radius, which would register "arrived" at
        several consecutive corners almost at once, with every leg flown
        as a hard turn-then-straight rather than a real curve. Instead,
        this is driven by a proper lookahead pursuit controller (see
        _update_sut_pattern_guidance) that continuously aims the heading
        bug at a point some seconds ahead on the true curve, the same
        principle a real pursuit-guidance autopilot uses to track a path
        instead of chasing corners.

        Deliberately separate from _active_target/_waypoint_queue (see
        self._sut_pattern's own comment) - clears whatever plain Fly-To
        target was active first, since a deliberate "fly this pattern now"
        command should replace whatever else the aircraft was doing, not
        queue up behind it.

        Note: unlike an airborne emitter's route, "repeat" here means
        "loop the pattern forever until Stop SUT Pattern is pressed" -
        genuinely supported (position_at_elapsed_time already handles
        repeat exactly, no drift), without needing to re-add the same map
        markers every lap the way a per-waypoint-marker approach would."""
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._on_clear_target()
        start_lat, start_lon, start_heading_deg, segments = _pattern_flight_path(kind, params)
        _waypoints, center_lat, center_lon, kind_label, dims_text = _pattern_waypoints(kind, params)
        teleporting = bool(params.get("teleport"))
        # self._last_aircraft_position at this instant is the PRE-
        # teleport position - the telnet write reposition_aircraft
        # queues below hasn't reached FlightGear yet, let alone been
        # reflected back in a telemetry sample (see docs/superpowers/
        # specs/2026-10-08-sut-pattern-teleport-design.md's own
        # Architecture section for why this can't just fall out of the
        # existing default). When teleporting, the aircraft is ABOUT to
        # be placed exactly at the pattern's own start point, so that's
        # the correct value to seed here up front - not whatever stale
        # position telemetry last reported.
        if teleporting:
            last_lat, last_lon = start_lat, start_lon
        else:
            last_lat, last_lon = self._last_aircraft_position or (start_lat, start_lon)
        self._sut_pattern = {
            "start_lat": start_lat, "start_lon": start_lon, "start_heading_deg": start_heading_deg,
            "segments": segments, "speed_kt": params["speed_kt"], "repeat": bool(params["repeat"]),
            "kind_label": kind_label, "center_lat": center_lat, "center_lon": center_lon, "dims_text": dims_text,
            # Progress is tracked by actual distance flown (see
            # _update_sut_pattern_guidance's own docstring for why), not
            # wall-clock time - starts at the aircraft's own current
            # position if known, else the path's own start point (only
            # reachable if a pattern is somehow requested before the very
            # first telemetry sample arrives) - or, when teleporting, the
            # pattern's own start point directly (see comment above).
            "distance_flown_km": 0.0,
            "last_lat": last_lat,
            "last_lon": last_lon,
            # Lap-wrap tracking - see _update_sut_pattern_guidance's own
            # docstring for why this exists alongside the
            # position-projected path_progress_km fix: a closed loop
            # (circle/figure-8) returns to its own start point, so position
            # alone can never tell "just started lap 1" from "just wrapped
            # into lap 2" - laps_completed is incremented whenever
            # last_path_progress_km jumps from near-the-end back to
            # near-the-start, letting a non-repeating pattern's "has it
            # truly flown a complete pass" question still be answered from
            # real position instead of falling back to raw, uncorrected
            # odometry.
            "laps_completed": 0,
            "last_path_progress_km": 0.0,
            "cross_track_km": 0.0,
            "pattern_params": dict(params),
            # Set below once it's known whether Speed Hold was actually
            # engaged - used by _update_sut_pattern_guidance's own live
            # status text so it doesn't just always claim "Speed Hold"
            # regardless of which branch was actually taken.
            "speed_hold_engaged": False,
            # See _update_sut_pattern_guidance's own docstring: tracks
            # whether the heading axis has already been actively
            # disengaged for the current grounded stretch, so that gets
            # done once (not spammed every tick) and re-armed the moment
            # the aircraft is airborne again.
            "heading_disengaged_for_ground": False,
            # See _update_sut_pattern_guidance's own docstring: the
            # tangent-intercept capture-phase target, solved once and
            # cached (recomputing it every tick proved unstable on a
            # small/tight loop) - None whenever not currently in a capture
            # phase.
            "capture_tangent_point": None,
            # See project_onto_path_tracked_km's own docstring: an explicit
            # "which segment of the path are we on" pointer, carried
            # forward tick to tick (not re-derived from scratch each time)
            # so a figure-8's two full-loop segments can't get permanently
            # stuck being measured against the first one.
            "current_segment_index": 0,
            # See project_onto_path_tracked_km's own docstring: how far
            # along only the current segment (not the whole path) the
            # aircraft was last measured at - detecting this specific value
            # wrapping backward is what tells the tracker "this segment
            # just finished, move to the next one".
            "current_segment_along_km": 0.0,
            # Only True when teleporting - see _update_sut_pattern_
            # guidance's own comment for why stale pre-teleport telemetry
            # samples must be completely ignored (not just given a
            # correctly-seeded last_lat/last_lon to diff against) until
            # the real teleport has actually landed.
            "teleport_pending": teleporting,
            "teleport_deadline": time.time() + _SUT_PATTERN_TELEPORT_TIMEOUT_SEC if teleporting else None,
        }
        # Heading Bug mode (_engage_fly_to_heading, every tick above) only
        # ever commands roll/heading - it never touches throttle, same as
        # a real autopilot's heading mode alone can't get a stopped
        # aircraft moving. The pattern's own speed_kt is already used for
        # the path-timing math, so it also needs to be actually commanded
        # to the real aircraft - engaging Speed Hold (Throttle) closes
        # that gap, using the same mechanism the Autopilot tab's own Speed
        # Hold control already drives (SPEED_MODES["Speed (Throttle)"],
        # AutopilotController.set_axis_mode).
        #
        # Engaging it unconditionally would mean an aircraft already
        # flying at a real cruise speed (a fast jet at 250kt, say) has its
        # throttle immediately yanked toward the pattern's own configured
        # speed_kt (Patterns panel default: 80kt) - a huge, sudden
        # deceleration that can stall/depart controlled flight. See
        # _SUT_PATTERN_STATIONARY_SPEED_KT's own comment - only engaged
        # when the aircraft is genuinely stationary/taxiing; otherwise its
        # existing throttle/speed is left alone entirely, since the
        # corner-cutting fix (project_onto_path_km) already tracks the
        # curve correctly at whatever real speed the aircraft actually
        # has. Engaged once here (not re-pushed every tick like the
        # heading bug) since the autopilot's own speed-hold PID runs
        # continuously on its own once armed.
        current_groundspeed_kt = self._last_aircraft_groundspeed_kt
        # self._last_aircraft_groundspeed_kt here is also the PRE-
        # teleport speed (same staleness source as last_lat/last_lon
        # above) - the existing gate below exists specifically to avoid
        # yanking the throttle on an aircraft already stably flying at
        # some OTHER real speed, which doesn't apply after a teleport:
        # the real velocity has just been set directly to
        # params["speed_kt"] via reposition_aircraft's own write, so
        # Speed Hold must engage unconditionally here, the same way it
        # already would for a genuinely stationary aircraft.
        engaging_speed_hold = (
            teleporting
            # A scenario route starts from the start position, where the SUT
            # was just placed at the start speed (same reason as teleport).
            or params.get("scenario_route") is not None
            or current_groundspeed_kt is None
            or current_groundspeed_kt < _SUT_PATTERN_STATIONARY_SPEED_KT
        )
        if teleporting:
            # Paused first, then placed at the start: position, altitude,
            # facing along the pattern (its first segment's heading) and
            # speed, with FlightGear's own in-air reposition (presets +
            # "reposition", the one the scenario start uses; writing the
            # velocities directly does not take in the air). It waits
            # there, paused, until Start Pattern (_start_teleported_pattern).
            self._set_live_playing(False)
            self._autopilot.reposition_in_air(
                start_lat, start_lon, params["altitude_ft"], start_heading_deg, params["speed_kt"],
            )
            # Without this, the map trail still has its pre-teleport
            # points sitting in the buffer - the very next telemetry
            # sample lands at the pattern's own (possibly far-away)
            # start point, and _paint_point_trail draws a straight line
            # connecting the two, exactly the same "trail jump" artifact
            # the disconnect/reconnect case already clears the trail for
            # above (see that comment) - a teleport is just as much of a
            # position discontinuity as a disconnect is, and the stale
            # pre-teleport samples that keep arriving while
            # "teleport_pending" is true (see _update_sut_pattern_
            # guidance, which already ignores them for pattern-tracking
            # purposes) would otherwise still get appended to this trail
            # unconditionally by _on_sample before that flag clears.
            self._map_panel.map_view.clear_trail()
        self._sut_pattern["speed_hold_engaged"] = engaging_speed_hold
        if teleporting:
            # Waits paused at the start for Start Pattern, which engages
            # the holds (see _start_teleported_pattern).
            self._sut_pattern["awaiting_start"] = True
            self._animation_toolbar.start_scenario_action().setText("Start Pattern")
            self._animation_toolbar.set_start_scenario_visible(True)
        else:
            self._engage_sut_pattern_holds()
        self._map_panel.set_sut_pattern_preview(sample_flight_path(start_lat, start_lon, start_heading_deg, segments))
        # Every SUT pattern gets a start marker, teleported or not (per
        # the approved scope) - a fixed point distinct from the
        # aircraft's own live position as it moves around the loop.
        self._map_panel.set_sut_pattern_start(start_lat, start_lon)
        speed_status = f"Speed Hold {fmt(params['speed_kt'], 'speed', 'kt')}" if engaging_speed_hold else "your own throttle (already flying)"
        self._patterns_panel.set_sut_pattern_status(
            f"Flying {kind_label} with SUT - {dims_text} - Alt {fmt(params['altitude_ft'], 'altitude', 'ft')} - "
            f"{speed_status} - {'looping' if params['repeat'] else 'one pass'}"
        )
        # Feasibility note evaluated against whichever speed will actually
        # govern the turn - the configured speed_kt if Speed Hold is being
        # armed, or the aircraft's own real current speed if it's already
        # flying and being left alone (see this method's own Speed Hold
        # comment above).
        feasibility_speed_kt = params["speed_kt"] if engaging_speed_hold else current_groundspeed_kt
        feasibility_note = _pattern_feasibility_note(segments, feasibility_speed_kt or 0.0)
        status = f"Flying {kind_label} pattern with the main aircraft - {dims_text}"
        self.statusBar().showMessage(f"{status} ({feasibility_note})" if feasibility_note else status, 10000)
        # Durable start/stop record (see database.py's pattern_events table
        # docstring); marker_id is None since the SUT itself has no marker.
        self._logger.log_pattern_event(time.time(), None, "SUT (Main Aircraft)", kind_label, dims_text, "started")

    def _engage_sut_pattern_holds(self) -> None:
        """Engages Speed Hold (when the pattern's speed_hold_engaged says
        so) and Altitude Hold for the active SUT pattern - at once for an
        ordinary pattern start, at Start Pattern for a teleported one."""
        pattern = self._sut_pattern
        if pattern["speed_hold_engaged"]:
            speed_mode_value, speed_target_path = SPEED_MODES["Speed (Throttle)"]
            self._autopilot.set_axis_mode(SPEED_LOCK_PATH, speed_mode_value, speed_target_path, pattern["speed_kt"])
            # See _engage_fly_to_heading's identical comment; keeps the
            # Autopilot tab's own controls in sync so its displayed mode
            # isn't left stale, for the Speed axis.
            self._autopilot_panel.set_mode_selection(SPEED_LOCK_PATH, "Speed (Throttle)", pattern["speed_kt"])
        # A pattern start must also engage Altitude Hold, not just Heading
        # Bug + Speed Hold - pattern["pattern_params"]["altitude_ft"] is carried around and
        # shown in the status text below, so it needs to actually be
        # commanded to the real autopilot too. Without an Altitude axis
        # mode engaged, nothing commands the elevator, so a ground-started
        # aircraft would just accelerate along the runway forever instead
        # of climbing.
        #
        # Engaging Altitude Hold to the pattern's own configured
        # altitude_ft uses the exact same mechanism the Autopilot tab's
        # own Altitude control already drives (ALTITUDE_MODES["Altitude
        # Hold"], AutopilotController.set_axis_mode + engage_kap140_
        # altitude). Engaged unconditionally (like Heading Bug, unlike the
        # speed-hold gate above): Altitude Hold converges smoothly via
        # pitch/elevator rather than snapping a throttle target, so there's
        # no equivalent violent-deceleration stall risk here - a real
        # aircraft already near the target altitude just holds, one far
        # below climbs, one far above descends, all through the same
        # gentle capture logic the Autopilot tab's manual "Altitude Hold"
        # mode already relies on.
        altitude_mode_value, altitude_target_path = ALTITUDE_MODES["Altitude Hold"]
        self._autopilot.set_axis_mode(ALTITUDE_LOCK_PATH, altitude_mode_value, altitude_target_path, pattern["pattern_params"]["altitude_ft"])
        self._autopilot.engage_kap140_altitude(pattern["pattern_params"]["altitude_ft"])
        self._autopilot_panel.set_mode_selection(ALTITUDE_LOCK_PATH, "Altitude Hold", pattern["pattern_params"]["altitude_ft"])

    def _start_teleported_pattern(self) -> None:
        """Start Pattern (the toolbar's Start button after a pattern
        teleport): engages the holds and lets the guidance steer from the
        start point. A scenario that was sitting at its start starts its
        planned emitters too, but not its own SUT route: the pattern is
        what the SUT flies."""
        self._sut_pattern["awaiting_start"] = False
        self._reset_start_button()
        if self._scenario_start_armed:
            self._scenario_start_armed = False
            self._plan_start_sim = self._sim_elapsed_clock.now()
            self._refresh_scenario_route_map()
        self._engage_sut_pattern_holds()

    def _reset_start_button(self) -> None:
        """The toolbar's Start button back to Start Scenario, shown only
        while a scenario sits at its start."""
        self._animation_toolbar.start_scenario_action().setText("Start Scenario")
        self._animation_toolbar.set_start_scenario_visible(self._scenario_start_armed)

    def _update_sut_pattern_guidance(self, sample: TelemetrySample) -> None:
        """Called from _on_sample every telemetry sample while
        self._sut_pattern is active - pursuit-guidance tracking of the
        pattern's exact curve, rather than a polygon/waypoint-queue
        approach (see _on_pattern_fly_with_sut_requested's docstring for
        why that approach doesn't work here).

        Progress along the pattern is tracked via actual distance flown
        (accumulated from real consecutive position fixes,
        self._sut_pattern's own distance_flown_km/last_lat/last_lon), not
        wall-clock time. Tracking by wall-clock elapsed time and converting
        to a path position via position_at_elapsed_time's own speed_kt-based
        timing model would silently assume the real aircraft flies at
        exactly the pattern's configured speed_kt (Patterns panel default:
        80kt) - a Jaguar flown at, say, 250kt covers the path over 3x
        faster than such a nominal model would expect, so a lookahead
        point placed ahead on that slow-crawling nominal timeline would
        barely move at all in real terms, and the aircraft would just
        orbit tightly near the front of a point that's barely advancing.
        For a figure-8 specifically this would show up as never getting
        far enough along the nominal timeline to reach the second loop.
        Real distance flown is converted to an equivalent elapsed_sec via
        distance_km / speed_kmh * 3600 purely so position_at_elapsed_time's
        existing speed_kt-based segment-duration math can be reused
        unchanged; this is not assumed to correlate with real wall-clock
        time, so however fast or slow the real aircraft actually flies
        relative to the pattern's configured speed_kt, the model always
        represents exactly how far the aircraft has really traveled.

        Lookahead is a fixed distance (_SUT_PATTERN_LOOKAHEAD_KM) ahead of
        that real progress, not a time - a real aircraft has to be steered
        into a curve, not snapped onto it, and aiming a bit further down
        the path than the aircraft has actually gotten is what makes that
        steering converge onto the path instead of chasing where it should
        already be (classic pursuit/lookahead guidance).

        Progress itself is computed via project_onto_path_km (fgcore/
        mapping/emitters.py) - the arc-length position of the point on the
        true curve nearest the aircraft's actual position - rather than
        raw cumulative distance_flown_km with no feedback about whether
        that distance was actually flown along the curve. Under a plain
        pursuit controller, the aircraft's real path is never exactly on
        the intended curve, and if progress were credited purely by
        odometer distance, a pursuit controller that starts cutting a
        corner would keep crediting full distance for that shorter,
        tighter path, letting it settle onto - and then indefinitely fly -
        a self-consistent but too-small circle instead of ever correcting
        back out to the true one ("pure pursuit cuts the corner").
        Computing progress from the nearest point on the true curve closes
        that feedback loop: cutting the corner then measurably advances
        progress slower (a lot of that motion is sideways, not
        along-track), which widens the lookahead point back toward the
        true curve instead of reinforcing the cut - the self-correcting
        behavior real pure-pursuit path tracking is supposed to have.
        distance_flown_km itself is left as the plain raw-odometer total
        (still useful as its own "how far has it really flown" figure) -
        only the value fed into the curve-position lookups below is
        derived from the curve projection instead.

        project_onto_path_km is periodic for a closed loop (circle/
        figure-8 return to their own start point), so position alone can't
        distinguish "just started" from "just wrapped into another lap" -
        a non-repeating pattern's "has it actually finished" check needs a
        way to tell those apart without relying on raw, uncorrected
        odometry. This detects the wrap itself: whenever this tick's
        path_progress_km drops by more than half the total path length
        from the last tick's (i.e. it jumped from near-the-end back to
        near-the-start), laps_completed increments - total_progress_km
        (laps_completed full laps plus the current lap's own corrected
        position) is what actually feeds the curve lookups below, so a
        repeating pattern behaves identically to using path_progress_km
        alone (position_at_elapsed_time re-mods it by the total path
        length anyway), while a non-repeating pattern's completion is
        still answered from real position, not raw odometry."""
        pattern = self._sut_pattern
        if pattern.get("teleport_pending"):
            close_enough = haversine_distance_km(
                sample.latitude_deg, sample.longitude_deg, pattern["start_lat"], pattern["start_lon"]
            ) <= _SUT_PATTERN_TELEPORT_ARRIVAL_KM
            timed_out = time.time() > pattern["teleport_deadline"]
            if not (close_enough or timed_out):
                # Stale, pre-teleport telemetry is still arriving (the
                # telnet write is async - see _on_pattern_fly_with_sut_
                # requested's own comment). Skip ALL state mutation below
                # entirely rather than letting this tick's distance/
                # progress/capture-tangent tracking get fed a position
                # the aircraft isn't actually at anymore - even a single
                # stale sample processed here would corrupt last_lat/
                # last_lon (overwriting the correctly-seeded start point)
                # and could cache a capture_tangent_point from the wrong
                # position entirely.
                self.statusBar().showMessage(f"Teleporting to {pattern['kind_label']} pattern start...", 2000)
                return
            pattern["teleport_pending"] = False
            if timed_out and not close_enough:
                # The teleport never landed (FlightGear ignored the
                # write, or this took far longer than a normal telnet
                # round trip) - fall back to the existing capture-phase
                # logic instead of pretending the aircraft is at the
                # start: re-seed last_lat/last_lon from wherever it
                # genuinely is right now, so the tracking math below
                # measures a real delta from here, not from the stale
                # start-point seed nothing has actually reached.
                pattern["last_lat"], pattern["last_lon"] = sample.latitude_deg, sample.longitude_deg
        if pattern.get("awaiting_start"):
            self._patterns_panel.set_sut_pattern_status(
                f"{pattern['kind_label']} with SUT - paused at the start, facing along the pattern - "
                "press Start Pattern to fly it"
            )
            return
        pattern["distance_flown_km"] += haversine_distance_km(
            pattern["last_lat"], pattern["last_lon"], sample.latitude_deg, sample.longitude_deg
        )
        pattern["last_lat"], pattern["last_lon"] = sample.latitude_deg, sample.longitude_deg
        speed_kmh = max(pattern["speed_kt"], 1.0) * 1.852  # 1 kt = 1.852 km/h
        # See project_onto_path_tracked_km's own docstring for the full
        # mechanism: a stateless "nearest segment overall" search
        # (project_onto_path_km) can get permanently stuck re-attributing
        # progress to a figure-8's first loop forever, since both loops
        # are full 360-degree arcs that touch at one shared point, and a
        # full loop has no "past the end" of its own to signal "you've
        # left me now". Tracking an explicit current-segment pointer
        # (pattern["current_segment_index"]) AND how far along that one
        # specific segment the aircraft is
        # (pattern["current_segment_along_km"]) across ticks - the same
        # way a real flight computer tracks "which leg of the route", not
        # re-derived from position alone every time - avoids that; a
        # harmless no-op for circle/racetrack, which never have this
        # ambiguity to begin with.
        (
            path_progress_km,
            cross_track_km,
            pattern["current_segment_index"],
            pattern["current_segment_along_km"],
        ) = project_onto_path_tracked_km(
            sample.latitude_deg, sample.longitude_deg,
            pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"], pattern["segments"],
            pattern["current_segment_index"], pattern["current_segment_along_km"],
        )
        pattern["cross_track_km"] = cross_track_km
        total_path_length_km = sum(segment_length_km(s) for s in pattern["segments"])
        if total_path_length_km > 0 and pattern["last_path_progress_km"] - path_progress_km > total_path_length_km / 2.0:
            pattern["laps_completed"] += 1
        pattern["last_path_progress_km"] = path_progress_km
        total_progress_km = pattern["laps_completed"] * total_path_length_km + path_progress_km
        effective_elapsed_sec = total_progress_km / speed_kmh * 3600.0
        _lat0, _lon0, _hdg0, _idx0, finished = position_at_elapsed_time(
            pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"],
            pattern["segments"], pattern["speed_kt"], effective_elapsed_sec, pattern["repeat"],
        )
        profile = pattern["pattern_params"].get("scenario_route")
        if profile is not None and not finished:
            # The path tracker can read a hair short of the end (floating
            # point) and briefly jumps back once the aircraft overflies the
            # end of an open path, so the scenario route also ends on the
            # furthest progress seen reaching the end, or on arriving near
            # the last waypoint after flying at least half the route.
            best_km = max(pattern.get("route_best_progress_km", 0.0), total_progress_km)
            pattern["route_best_progress_km"] = best_km
            end_lat, end_lon = pattern["pattern_params"]["waypoints"][-1]
            finished = best_km >= total_path_length_km - _SCENARIO_ROUTE_END_KM or (
                best_km >= total_path_length_km / 2.0
                and haversine_distance_km(sample.latitude_deg, sample.longitude_deg, end_lat, end_lon)
                <= _SCENARIO_ROUTE_ARRIVAL_KM
            )
        if finished and not pattern["repeat"]:
            if profile is not None:
                # Spec section 5: the end of the scenario route pauses
                # everything.
                self._on_clear_sut_pattern()
                self._set_live_playing(False)
                self.statusBar().showMessage("Scenario finished - Reset to Start runs it again", 10000)
                return
            self.statusBar().showMessage(f"{pattern['kind_label']} pattern complete", 6000)
            self._on_clear_sut_pattern()
            return
        if profile is not None:
            self._push_scenario_route_targets(pattern, profile, total_progress_km, total_path_length_km)
        # _SUT_PATTERN_LOOKAHEAD_KM's own fixed 0.5km is tuned around the
        # Patterns panel's 80kt default - at a real fast-jet speed
        # (250-450kt), that same fixed distance is only a couple of
        # seconds ahead, far too short a look-ahead horizon for stable
        # pursuit tracking (classic pure-pursuit tuning fact: lookahead
        # needs to scale with speed - a too-short lookahead at high speed
        # causes an aggressive, oscillatory, slow-to-settle symptom, since
        # the commanded bearing has to swing harder and more often to keep
        # chasing a near point that's moving fast relative to how tightly
        # the aircraft can actually turn). Lookahead is the larger of the
        # original fixed floor (keeps slow/GA aircraft behaving exactly as
        # before) and a fixed time headway at the aircraft's real current
        # speed - the standard fix for this class of symptom.
        real_speed_kmh = max(sample.groundspeed_kt, 1.0) * 1.852
        lookahead_km = max(_SUT_PATTERN_LOOKAHEAD_KM, real_speed_kmh * _SUT_PATTERN_LOOKAHEAD_SEC / 3600.0)
        # See _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG's own comment for the
        # oscillation this caps: capping the speed-scaled lookahead above
        # at whatever distance sweeps at most
        # _SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG of arc around the pattern's
        # own tightest turn - a no-op for a pattern whose radius already
        # dwarfs the speed-scaled lookahead (the normal case), but stops a
        # fast aircraft on a small/tight pattern from being aimed so far
        # around the curve that the required bearing sweeps unevenly and
        # fast enough to hunt instead of tracking smoothly.
        tightest_radius_km = _tightest_arc_radius_km(pattern["segments"])
        if tightest_radius_km is not None:
            # Never cap below the numerical-stability floor above (a near-
            # zero lookahead on a truly tiny pattern would just trade one
            # bad symptom for another - a noisy, ill-defined bearing).
            max_lookahead_km = max(
                tightest_radius_km * math.radians(_SUT_PATTERN_MAX_LOOKAHEAD_ARC_DEG), _SUT_PATTERN_LOOKAHEAD_KM
            )
            lookahead_km = min(lookahead_km, max_lookahead_km)
        # The lookahead point (shown on the map as the active target).
        lookahead_elapsed_sec = (total_progress_km + lookahead_km) / speed_kmh * 3600.0
        lookahead_lat, lookahead_lon, _hdg, _idx, _fin = position_at_elapsed_time(
            pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"],
            pattern["segments"], pattern["speed_kt"], lookahead_elapsed_sec, pattern["repeat"],
        )
        # The heading bug: the path's own direction where the aircraft is
        # (_hdg0, from the progress lookup above), turned toward the path by
        # how far off it the aircraft WILL be in _SUT_PATTERN_PREDICT_SEC
        # (its predicted position measured against the path point that far
        # ahead), atan(offset / lookahead). Aiming straight at the lookahead
        # point instead weaves on an aircraft whose heading hold answers
        # late (see _SUT_PATTERN_PREDICT_SEC), and settles inside every
        # curve: the aircraft's own heading hold stops turning once the aim
        # point is dead ahead, which on a curve is a chord, not the curve.
        # Here the bug equals the path's direction exactly when the
        # predicted offset is zero, so the aircraft settles ON the curve.
        predicted_km = real_speed_kmh * _SUT_PATTERN_PREDICT_SEC / 3600.0
        ahead_lat, ahead_lon, ahead_heading, _i, _f = position_at_elapsed_time(
            pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"],
            pattern["segments"], pattern["speed_kt"], (total_progress_km + predicted_km) / speed_kmh * 3600.0,
            pattern["repeat"],
        )
        predicted_lat, predicted_lon = _predicted_position(sample, _SUT_PATTERN_PREDICT_SEC)
        offset_km = _signed_offset_km(ahead_lat, ahead_lon, ahead_heading, predicted_lat, predicted_lon)
        bearing = (_hdg0 - math.degrees(math.atan2(offset_km, lookahead_km))) % 360.0
        # The nearest-point+lookahead aim point above, while itself smooth
        # and non-oscillating, can still demand an unnecessarily large
        # initial turn when starting far from the curve - its aim point is
        # always "wherever the aircraft currently projects onto the path",
        # which has no particular relationship to a good intercept
        # geometry. While genuinely far from the curve (cross-track bigger
        # than the tracking lookahead itself even covers - beyond that,
        # "nearest point + lookahead" is operating outside the regime it
        # was tuned for anyway), this aims at the true tangent point onto
        # whichever full-loop arc (a circle, or one loop of a figure-8) is
        # closest to entering instead - see tangent_intercept_point_km's
        # own docstring for why that's the textbook-smoothest possible
        # join.
        #
        # Two things a closed-loop simulation (a turn-rate-limited
        # aircraft model actually steering off the commanded heading bug)
        # caught that a purely geometric check would have missed:
        #
        # 1. Recomputing the tangent point fresh every tick, from the
        # aircraft's own constantly-moving position, is not the same
        # problem as ordinary pursuit and can be badly unstable for a
        # small/tight loop - a small change in position shifts a small
        # circle's own tangent point by a much bigger angle than the same
        # shift would on a large one (the same "small circle exaggerates
        # angular effects" principle the lookahead-arc cap above already
        # has to account for). Computing the tangent point once per
        # capture phase and flying a genuinely straight line at that fixed
        # point (pattern["capture_tangent_point"]) avoids that - exactly
        # the textbook Dubins "straight-then-curve" join, not a
        # continuously-re-aimed pursuit target.
        #
        # 2. Even with a fixed target point, deciding "close enough to
        # switch back to normal tracking" via the ordinary path-wide
        # cross_track_km (how far from any part of the curve) rather than
        # distance to the specific point being flown to is wrong while
        # still approaching it from an angle: the aircraft's own turning
        # arc en route can pass close enough to some other part of the
        # circle to trip that threshold well before actually reaching the
        # intended tangent point, handing back to a normal-tracking bearing
        # that can be wildly different from the one just being flown - a
        # small/tight, high-speed circle can hunt at high angular rates
        # from exactly this premature handback, not from the tangent math
        # itself. Measuring proximity to the cached point specifically
        # instead avoids that.
        #
        # Re-arms for a later touch-and-go/overshoot the same way the
        # on-ground heading-disengage flag does. Falls back to the plain
        # lookahead aim point whenever no full-loop arc applies (a
        # racetrack's turns are partial, not full loops; a custom route has
        # no arcs) or the aircraft is already inside it.
        joining_pattern = False
        if pattern["capture_tangent_point"] is not None:
            distance_to_tangent_km = haversine_distance_km(
                sample.latitude_deg, sample.longitude_deg, *pattern["capture_tangent_point"]
            )
            if distance_to_tangent_km > lookahead_km:
                bearing = initial_bearing_deg(sample.latitude_deg, sample.longitude_deg, *pattern["capture_tangent_point"])
                joining_pattern = True
            else:
                pattern["capture_tangent_point"] = None
        elif cross_track_km > lookahead_km:
            tangent_point = nearest_full_loop_tangent_km(
                sample.latitude_deg, sample.longitude_deg,
                pattern["start_lat"], pattern["start_lon"], pattern["start_heading_deg"], pattern["segments"],
            )
            if tangent_point is not None:
                pattern["capture_tangent_point"] = tangent_point
                bearing = initial_bearing_deg(sample.latitude_deg, sample.longitude_deg, *tangent_point)
                joining_pattern = True
        # Heading Bug ("dg-heading-hold") steers by banking the aircraft,
        # which is meaningless while the wheels are on the ground (real
        # weight-on-wheels structurally prevents any real bank) - pushing
        # it anyway can drive an aircraft's ground-handling model (rudder/
        # nosewheel authority, a control channel this app's autopilot
        # abstraction never touches at all) into a runaway, continuously-
        # saturated ground spin instead, since the heading error a
        # bank-based mode expects to resolve by rolling never actually
        # resolves while grounded.
        #
        # Merely not pushing a new heading-bug value while grounded isn't
        # enough: if Heading Bug had already been engaged (e.g. the
        # pattern was started while briefly airborne, or a bounce/
        # touch-and-go re-grounds mid-pattern), the mode would stay
        # active, still continuously commanding aileron toward whatever
        # bearing was last pushed before touchdown - the same
        # ground-handling fight as before, just against a stale target
        # instead of a continuously-advancing one. Not commanding a new
        # value isn't the same as not commanding at all.
        #
        # This actually disengages the heading axis (mode "") the moment
        # the aircraft is found on the ground, not just freezing it - done
        # once per grounded stretch (pattern["heading_disengaged_
        # for_ground"]) rather than every tick, resetting the moment
        # telemetry reports airborne again so a later touch-and-go
        # re-disengages too. Speed Hold/Altitude Hold (engaged at pattern
        # start) are enough on their own to accelerate and climb the
        # aircraft off the runway on whatever heading it already has, same
        # as a real takeoff roll, with the ailerons left completely
        # neutral until there's something for them to actually do -
        # pursuit steering re-engages fresh once telemetry confirms the
        # aircraft is genuinely airborne.
        #
        # "Genuinely airborne" needs more than a bare on_ground==False for
        # one sample - see _SUT_PATTERN_SAFE_AGL_FT's own comment for the
        # hazard this guards against (a marginal bounce at very low AGL,
        # Heading Bug re-engaging into a hard bank the instant weight-on-
        # wheels blips false, before ever gaining real altitude). Held to
        # the same "not safely airborne yet" state (and the same status
        # message) until altitude_agl_ft clears a real margin too, not
        # just until the gear sensor's own single noisy sample says so.
        if sample.on_ground or sample.altitude_agl_ft < _SUT_PATTERN_SAFE_AGL_FT:
            if not pattern["heading_disengaged_for_ground"]:
                self._autopilot.set_axis_mode(HEADING_LOCK_PATH, "", None, None)
                self._autopilot_panel.set_mode_selection(HEADING_LOCK_PATH, "Off", 0.0)
                pattern["heading_disengaged_for_ground"] = True
            self._patterns_panel.set_sut_pattern_status(
                f"Flying {pattern['kind_label']} with SUT - accelerating for takeoff before steering into the pattern..."
            )
            return
        pattern["heading_disengaged_for_ground"] = False
        # Same ~1/sec throttle and same full-reengage-sequence rationale as
        # the plain Fly-To case (_engage_fly_to_heading's own docstring) -
        # the heading bug itself tracks continuously between pushes via the
        # aircraft's own autopilot/physics, this just keeps nudging the
        # commanded value forward as the lead point advances along the curve.
        if time.monotonic() - self._last_heading_bug_push_time >= 1.0:
            self._engage_fly_to_heading(bearing)
        self._map_panel.map_view.set_active_target(lookahead_lat, lookahead_lon, f"{pattern['kind_label']} (SUT)")
        # Live cross-track readout - the direct, human-visible confirmation
        # that the corner-cutting fix above is actually holding: how far
        # the aircraft is from the true curve right now, not just "a
        # pattern is running" with no way to see whether it's tracking
        # well or badly.
        speed_status = f"Speed Hold {fmt(pattern['speed_kt'], 'speed', 'kt')}" if pattern["speed_hold_engaged"] else "your own throttle"
        # The status line says so explicitly during the tangent-intercept
        # capture phase above, instead of using the same "tracking N m off
        # the true curve" wording a smoothly-converging capture and a
        # genuinely bad tracking problem would otherwise share.
        progress_status = (
            f"joining - intercepting the curve ({fmt(cross_track_km * 1000.0, 'short', 'm', places=0)} out)"
            if joining_pattern
            else f"tracking {fmt(cross_track_km * 1000.0, 'short', 'm', places=0)} off the true curve"
        )
        # Surfaces laps_completed (accurate pattern timing) in the UI so a
        # repeating pattern's cycle count/duration is visible rather than
        # only tracked internally.
        cycle_status = pattern_cycle_status(
            pattern["laps_completed"], path_progress_km, total_path_length_km, pattern["speed_kt"], pattern["repeat"],
        )
        cycle_status_text = (
            f"Cycle {cycle_status.cycle_number}" + (" (repeating)" if cycle_status.repeating else " (single pass)")
            + f" - Elapsed {format_cycle_duration(cycle_status.elapsed_in_cycle_sec)}"
            + f" - Last {format_cycle_duration(cycle_status.last_cycle_duration_sec)}"
            + f" - Completed {cycle_status.completed_cycles}"
        )
        self._patterns_panel.set_sut_pattern_status(
            f"Flying {pattern['kind_label']} with SUT - {pattern['dims_text']} - {speed_status} - "
            f"{progress_status} - {cycle_status_text}"
        )

    def _on_clear_sut_pattern(self) -> None:
        """The dedicated "Stop SUT Pattern" button - also called on
        natural pattern completion and from _set_active_target/
        _on_clear_target for mutual exclusivity (see self._sut_pattern's
        own comment)."""
        if self._sut_pattern is None:
            return
        # Durable start/stop record, logged before the state dict is
        # dropped below (it's the only place kind_label/dims_text for this
        # run still exist).
        self._logger.log_pattern_event(
            time.time(), None, "SUT (Main Aircraft)",
            self._sut_pattern["kind_label"], self._sut_pattern["dims_text"], "stopped",
        )
        waiting = self._sut_pattern.get("awaiting_start")
        self._sut_pattern = None
        if waiting:
            self._reset_start_button()
        self._map_panel.map_view.clear_active_target()
        self._navigation_panel.clear()
        self._map_panel.clear_sut_pattern_preview()
        self._map_panel.clear_sut_pattern_start()
        self._patterns_panel.clear_sut_pattern_status()

    def _on_pattern_context_requested(self, lat: float, lon: float, kind: str, fly_with_sut: bool) -> None:
        """The map's right-click "Fly Pattern Here" (MapView.
        contextMenuEvent) - "right-click and go", for whoever just wants a
        pattern here without a trip to the Patterns panel. Routes to the
        exact same two handlers the Patterns panel's own two buttons per
        card use, so there's no behavior difference between "the tab" and
        "the map shortcut" beyond how the center/dimensions were chosen.

        Pops a small MapPatternParamsDialog (pre-filled from
        _DEFAULT_PATTERN_PARAMS) so size/altitude/speed/repeat can be set
        right here, for either "who flies it" choice, instead of only
        being changeable via the Patterns panel's fuller form - Cancel
        starts nothing, same as dismissing the right-click menu itself
        would.

        There's no real way to know a given aircraft's "optimal" pattern
        speed in the abstract (no performance database this app can
        reach), but if you're flying this SUT pattern with the main
        aircraft and it's already genuinely airborne, the speed it is
        already flying at is a far better default than a fixed generic
        number. Pre-fills the dialog's Speed field with the aircraft's own
        current groundspeed instead of the static default whenever that
        applies (fly_with_sut, and genuinely airborne - see
        _SUT_PATTERN_STATIONARY_SPEED_KT's own threshold); still fully
        editable, and untouched for a brand-new airborne emitter (which
        has no "current speed" of its own to borrow) or a
        stationary/not-yet-connected aircraft."""
        default_params = _DEFAULT_PATTERN_PARAMS[kind]
        if (
            fly_with_sut
            and self._last_aircraft_groundspeed_kt is not None
            and self._last_aircraft_groundspeed_kt >= _SUT_PATTERN_STATIONARY_SPEED_KT
        ):
            default_params = dict(default_params)
            default_params["speed_kt"] = round(self._last_aircraft_groundspeed_kt)
        dialog = MapPatternParamsDialog(kind, default_params, self, fly_with_sut=fly_with_sut)
        if dialog.exec() != QDialog.Accepted:
            return
        params = dialog.dimensions()
        center_lat, center_lon = _center_for_click_as_start(kind, lat, lon, params)
        params["center_lat"] = center_lat
        params["center_lon"] = center_lon
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested(kind, params)
        else:
            self._on_pattern_start_requested(kind, params)

    def _on_standoff_orbit_target_requested(self, marker_id: int, fly_with_sut: bool) -> None:
        """Standoff Orbit's target-click (MapView.standoff_orbit_target_
        requested) - resolves the clicked marker's own live position as
        the orbit center, then pops the exact same MapPatternParamsDialog
        every other pattern kind's map-shortcut uses (see
        _on_pattern_context_requested), just with the center already
        fixed to this emitter instead of asking for a fresh click."""
        target = next((m for m in self._emitter_markers if m.id == marker_id), None)
        if target is None:
            self.statusBar().showMessage("That emitter is gone - pick another to orbit.", 5000)
            return
        default_params = dict(_DEFAULT_PATTERN_PARAMS["standoff_orbit"])
        dialog = MapPatternParamsDialog("standoff_orbit", default_params, self, fly_with_sut=fly_with_sut)
        if dialog.exec() != QDialog.Accepted:
            return
        params = dialog.dimensions()
        # The orbit is saved and reloaded by these two fields alone (scenario
        # save/load, _pattern_flight_path, _pattern_waypoints all read
        # center_lat/center_lon). The target's marker id is deliberately
        # NOT saved: marker ids are regenerated every launch (the map is
        # wiped at startup), so a saved id could never be resolved back to
        # the same emitter on a later load.
        params["center_lat"] = target.lat
        params["center_lon"] = target.lon
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested("standoff_orbit", params)
        else:
            self._on_pattern_start_requested("standoff_orbit", params)

    def _on_straight_line_run_requested(
        self, lat_a: float, lon_a: float, lat_b: float, lon_b: float, fly_with_sut: bool
    ) -> None:
        """Straight-Line Run's two-click capture (MapView.straight_line_
        run_requested) - no dialog, no new pattern_kind: builds the exact
        2-waypoint "custom" route _CustomWaypointsCard already produces by
        hand, just from two map clicks instead of typed lat/lon rows (see
        the design spec's "Straight-Line Run interaction" section)."""
        params = {
            "waypoints": [(lat_a, lon_a), (lat_b, lon_b)],
            "altitude_ft": DEFAULT_PATTERN_ALTITUDE_FT,
            "speed_kt": DEFAULT_PATTERN_SPEED_KT,
            "repeat": False,
        }
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested("custom", params)
        else:
            self._on_pattern_start_requested("custom", params)

    def _on_multi_point_route_requested(self, points: list[tuple[float, float]], fly_with_sut: bool) -> None:
        """Multi-Point Route's click-to-build capture (MapView.multi_
        point_route_requested) - the same "custom" route _on_straight_
        line_run_requested already builds from exactly 2 clicks,
        generalized to any number >= 2 (enforced by MapView.
        contextMenuEvent's own route-builder branch, which only offers
        "Finish Route" at 2+ points, so this method is never reached
        with fewer)."""
        if self._planned_route_pick is not None and not self._planned_route_pick[1]:
            # Pick on Map from an aircraft's Route page: fill its table.
            marker_id = self._planned_route_pick[0]
            self._planned_route_pick = None
            form = self._planned_route_form_for(marker_id)
            if form is not None:
                form.set_picked_points(points)
                form.window().raise_()
                form.window().activateWindow()
            return
        if self._scenario_route_pick_pending:
            # Pick on Map from the Scenario Route page: fill its table.
            self._scenario_route_pick_pending = False
            window = self._properties_windows.window("sut")
            if window is not None:
                window.scenario_route_form.set_picked_points(points)
                window.raise_()
                window.activateWindow()
            return
        params = {
            "waypoints": points,
            "altitude_ft": DEFAULT_PATTERN_ALTITUDE_FT,
            "speed_kt": DEFAULT_PATTERN_SPEED_KT,
            "repeat": False,
        }
        if fly_with_sut:
            self._on_pattern_fly_with_sut_requested("custom", params)
        else:
            self._on_pattern_start_requested("custom", params)

    def _on_airborne_emitter_edited(
        self, marker_id: int, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float
    ) -> None:
        self._marker_store.update_position(marker_id, lat, lon)
        if marker_id in self._airborne_emitter_state:
            state = self._airborne_emitter_state[marker_id]
            # A live command: the emitter leaves its planned route until
            # Reset to Start (spec section 5).
            state["live_override"] = True
            # Same trail-jump artifact as a SUT pattern teleport (see
            # _on_pattern_fly_with_sut_requested's own comment on
            # clear_trail()) and the same root cause: lat/lon below gets
            # set directly to a possibly-far-away new position (manual
            # reposition is instant, by design - see the comment a few
            # lines down), but this emitter's trail buffer still has its
            # pre-edit points in it. The very next tick's
            # record_emitter_position() would otherwise append the new
            # position right next to the old one, and _paint_emitter_
            # trails would draw a straight line connecting them. Only
            # relevant here (not in the `else` branch below, which
            # registers a brand-new emitter that has no trail yet to jump
            # from).
            self._map_panel.map_view.clear_emitter_trail(marker_id)
            # Altitude is not snapped instantly to the requested value
            # here; only the target changes, so _on_airborne_emitter_
            # tick's own climb-rate-limited ramp (step_altitude_ft_toward)
            # carries it there realistically over the next several ticks,
            # the same way a real aircraft climbs/descends to a
            # newly-commanded altitude rather than teleporting to it.
            # lat/lon/heading stay instant repositioning - a separate
            # design decision (direct manual input overrides automation
            # immediately), unrelated to realistic climb/descent motion.
            #
            # That ramp only ever runs inside _on_airborne_emitter_tick's
            # per-tick loop, which skips a speed_kt<=0 emitter entirely
            # (`continue`, before ever reaching the altitude/bank/pitch
            # code) - so an edit that leaves this emitter stopped must
            # apply the new altitude instantly rather than setting
            # target_altitude_ft and waiting for a tick that will never
            # come to act on it. Applied instantly here, same "manual
            # reposition, not a maneuver" treatment lat/lon/heading already
            # get - correct anyway, since a genuinely stopped/parked
            # emitter has no airspeed to climb with in the first place.
            # Also explicitly levels bank/pitch/vertical speed for the
            # same reason _on_airborne_route_stop does: no further ticks
            # are coming to ease them down on their own.
            if speed_kt > 0:
                state.update(
                    lat=lat, lon=lon, target_altitude_ft=altitude_ft, heading_deg=heading_deg,
                    speed_kt=speed_kt, segments=None,
                )
            else:
                state.update(
                    lat=lat, lon=lon, altitude_ft=altitude_ft, target_altitude_ft=altitude_ft,
                    heading_deg=heading_deg, speed_kt=speed_kt, segments=None,
                    bank_deg=0.0, pitch_deg=0.0, vertical_speed_fps=0.0,
                )
            slot = state["slot"]
            # The current (pre-ramp) altitude, not the new target - this
            # emitter genuinely hasn't climbed/descended yet, so the
            # one-shot push below should say where it actually is right
            # now; the regular tick loop's own next push (within
            # _AIRBORNE_EMITTER_TICK_INTERVAL_MS) carries the real,
            # ramped value from there. Same reasoning for bank/pitch -
            # segments=None above will ramp them back to level over the
            # next few ticks, but at this exact moment the emitter may
            # genuinely still be banked/climbing from before the edit, so
            # this one-shot push should say so truthfully rather than
            # silently reporting a level flight that hasn't actually
            # happened yet. (For the speed_kt<=0 branch above, these
            # already are the final values - nothing left to ramp.)
            push_altitude_ft = state["altitude_ft"]
            push_bank_deg = state.get("bank_deg", 0.0)
            push_pitch_deg = state.get("pitch_deg", 0.0)
        else:
            self._register_airborne_emitter(marker_id, lat, lon, altitude_ft, heading_deg, speed_kt)
            slot = self._airborne_emitter_state[marker_id]["slot"]
            push_altitude_ft = altitude_ft
            push_bank_deg = 0.0
            push_pitch_deg = 0.0
        self._refresh_markers()
        if self._autopilot is not None:
            self._autopilot.set_airborne_emitter_position(
                slot, lat, lon, push_altitude_ft, heading_deg, roll_deg=push_bank_deg, pitch_deg=push_pitch_deg
            )
        self.statusBar().showMessage(f"Airborne emitter updated - slot {slot}", 5000)
        self._set_scenario_modified(True)

    def _on_airborne_route_set(self, marker_id: int, waypoints: list, repeat: bool, speed_kt: float) -> None:
        """Route table Apply, from the control dialog's "Start Route"
        button (which always emits this immediately followed by
        airborne_route_start - see AirborneEmitterControlDialog._on_start_route).
        Stored as plain waypoints, not yet turned into Segments - the
        path's actual start point (needed to build the very first leg) is
        wherever the emitter happens to be at the moment the route is
        actually started (_on_airborne_route_start), which is only "now"
        by coincidence, not by guarantee."""
        if marker_id not in self._airborne_emitter_state:
            return
        state = self._airborne_emitter_state[marker_id]
        state.update(pending_route_waypoints=waypoints, route_repeat=repeat, route_speed_kt=speed_kt, segments=None)
        self.statusBar().showMessage(f"Route set - {len(waypoints)} waypoint(s), click Start Route to fly it", 5000)
        self._set_scenario_modified(True)

    def _on_airborne_route_start(self, marker_id: int) -> None:
        """Builds the actual flight path (see fgcore/mapping/emitters.py's
        Segment/waypoints_to_segments) from wherever the emitter currently
        sits through every waypoint in _on_airborne_route_set's table, in
        order, evaluated as a closed-form path rather than accumulated
        tick by tick."""
        state = self._airborne_emitter_state.get(marker_id)
        if state is None or not state.get("pending_route_waypoints"):
            return
        waypoints = state["pending_route_waypoints"]
        state["live_override"] = True  # leaves its planned route until Reset to Start
        start_lat, start_lon = state["lat"], state["lon"]
        start_heading_deg = initial_bearing_deg(start_lat, start_lon, waypoints[0][0], waypoints[0][1])
        segments = waypoints_to_segments([(start_lat, start_lon)] + list(waypoints), speed_kt=state.get("route_speed_kt", 0.0))
        state.update(
            segments=segments,
            route_index=0,
            path_start_lat=start_lat,
            path_start_lon=start_lon,
            path_start_heading_deg=start_heading_deg,
            path_start_time=self._sim_elapsed_clock.now(),
            speed_kt=state.get("route_speed_kt", 80.0),
        )
        self._set_scenario_modified(True)

    def _on_airborne_route_stop(self, marker_id: int) -> None:
        state = self._airborne_emitter_state.get(marker_id)
        if state is not None:
            state["live_override"] = True  # leaves its planned route until Reset to Start
            state["speed_kt"] = 0.0
            # The tick loop's own `if state["speed_kt"] <= 0: continue`
            # guard means a stopped emitter never gets another tick to
            # run - so bank_deg/pitch_deg/vertical_speed_fps must be
            # snapped directly to level here rather than left to ease down
            # over ticks that will never come, otherwise they'd stay
            # frozen at whatever partial value they held the instant Stop
            # was clicked (e.g. mid-turn bank, a climb in progress),
            # contradicting compute_pitch_deg's own "0 for a stopped
            # emitter" contract and showing a fictitious bank/climb for an
            # emitter the map, the Emitters panel, the fast UDP feed, and
            # the logged data all agree has stopped.
            state["bank_deg"] = 0.0
            state["pitch_deg"] = 0.0
            state["vertical_speed_fps"] = 0.0
            # Also cancels any pending climb/descent target - otherwise a
            # manual altitude edit still converging when Stop is clicked
            # would leave target_altitude_ft != altitude_ft, and this
            # emitter will never tick again to finish (or even continue)
            # that climb once speed_kt is 0.
            state["target_altitude_ft"] = state["altitude_ft"]
            # Durable start/stop record, only for an actual tagged pattern
            # (pattern_kind_label - see _on_pattern_start_requested), not a
            # plain hand-built custom route with no defining shape (those
            # are never tagged/shown in the Patterns panel's live table
            # either, for the same reason - see that state key's own
            # comment in _on_pattern_start_requested).
            #
            # Also gated on pattern_running (not just pattern_kind_label,
            # which is never cleared once a pattern is tagged) so this
            # can't log a second "stopped" row if Stop is invoked twice
            # (e.g. once here, then again via _on_marker_remove_requested
            # removing the same, already-stopped emitter) - see
            # _register_airborne_emitter's own "pattern_running" comment
            # for the full story.
            if state.get("pattern_kind_label") and state.get("pattern_running"):
                self._logger.log_pattern_event(
                    time.time(), marker_id, self._marker_name(marker_id),
                    state["pattern_kind_label"], state.get("pattern_dims_text"), "stopped",
                )
                state["pattern_running"] = False
        self._map_panel.clear_emitter_pattern_preview(marker_id)
        self._set_scenario_modified(True)

    def _on_airborne_emitter_view_requested(self, marker_id: int) -> None:
        """"View This Emitter (3rd Person)" - experimental, see
        AutopilotController.view_airborne_emitter's own docstring for the
        full mechanism and why it's opt-in."""
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        state = self._airborne_emitter_state.get(marker_id)
        if state is None:
            return
        self._autopilot.view_airborne_emitter(state["slot"])
        # Remembered so _on_marker_remove_requested can reset the view
        # automatically if this specific emitter gets removed while still
        # being chased (see that method's own docstring).
        self._chased_emitter_marker_id = marker_id
        self.statusBar().showMessage(
            "Switched FlightGear's view - requires \"Enable emitter chase view\" to actually take effect "
            "(Scenario Properties > FlightGear); otherwise this is a no-op.",
            8000,
        )

    def _on_airborne_emitter_view_stop_requested(self) -> None:
        self._chased_emitter_marker_id = None
        if self._autopilot is not None:
            self._autopilot.stop_viewing_airborne_emitter()

    def _on_clear_all_emitter_patterns(self) -> None:
        """"Clear All Emitter Patterns" button - stops every
        currently-pattern-following airborne emitter at once via the same
        "stop, don't delete" mechanism _on_airborne_route_stop already
        uses for one at a time (sets speed to 0; the emitter marker itself
        stays on the map, same as stopping one manually)."""
        stopped = 0
        for marker_id, state in self._airborne_emitter_state.items():
            if state.get("segments") and state["speed_kt"] > 0:
                self._on_airborne_route_stop(marker_id)
                stopped += 1
        if stopped:
            self.statusBar().showMessage(f"Stopped {stopped} emitter pattern(s)", 5000)
        else:
            self.statusBar().showMessage("No emitter patterns are currently active", 5000)

    def _planned_state(self, state: dict, sim_now: float):
        """The PlanState an emitter's planned route gives at sim_now, or
        None when it has no plan or is under live control. t counts from
        _plan_start_sim (0 while the scenario waits at its start); with no
        scenario start armed (Quick Fly) the plans start on this tick."""
        plan = state.get("plan")
        if plan is None or state.get("live_override"):
            return None
        if self._plan_start_sim is None and not self._scenario_start_armed:
            self._plan_start_sim = sim_now
        t = 0.0 if self._plan_start_sim is None else sim_now - self._plan_start_sim
        return plan.state_at(t)

    def _on_airborne_emitter_tick(self) -> None:
        """A route/pattern-following emitter (state["segments"] set)
        evaluates its exact position directly from elapsed time via
        position_at_elapsed_time, rather than accumulating position tick
        by tick - so however often this timer fires, the result is exact,
        and however long a repeating pattern loops for, it can't drift. A
        manually-driven emitter (constant heading/speed, no route -
        state["segments"] is None) still uses the simpler tick-based
        advance_airborne_position, since there's no waypoint/turn to lose
        accuracy around there.

        This is also what makes _AIRBORNE_EMITTER_TICK_INTERVAL_MS safe to
        run faster than 1Hz for local map smoothness (see its own
        constant comment) - a higher call rate here just means more, still
        exact, samples of the same fixed path, not faster accumulation of
        error."""
        moved = False
        active_routes = []
        active_patterns = []
        # Collected across the whole loop and persisted in ONE shared
        # commit after it, instead of one commit per emitter - see
        # database.update_markers_batch's own docstring for why.
        pending_marker_updates: list[tuple[int, float, float]] = []
        marker_names = {m.id: m.name for m in self._emitter_markers}
        now = time.monotonic()
        # Simulated seconds (_sim_elapsed_clock): stands still while the
        # scenario is paused and runs 2-8x faster with /sim/speed-up, so
        # airborne emitters keep pace with FlightGear. Used only for path
        # timing and manual dead-reckoning below; the throttles further
        # down stay on real time (now).
        sim_now = self._sim_elapsed_clock.now()
        # The elapsed simulated time since the previous tick (see
        # _last_airborne_tick_sim_sec's own comment at the timer setup
        # for why this replaced a flat assumption of the nominal
        # interval) - clamped to a generous ceiling so a genuine long
        # stall (the GUI thread blocked for a second or more, not just
        # ordinary per-tick jitter) can't dead-reckon a manually-driven
        # emitter in one huge jump; a route/pattern-following emitter
        # (the `if segments:` branch below) is already immune to this
        # entirely, since it evaluates its exact position directly from
        # elapsed_sec since the path started, not accumulated tick by
        # tick.
        if self._last_airborne_tick_sim_sec is None:
            manual_tick_elapsed_sec = _AIRBORNE_EMITTER_TICK_INTERVAL_MS / 1000.0
        else:
            # Clamped as before, but scaled by the speed: at 8x one real
            # second is eight simulated seconds.
            manual_tick_elapsed_sec = min(
                sim_now - self._last_airborne_tick_sim_sec, max(1.0, self._sim_elapsed_clock.rate)
            )
        self._last_airborne_tick_sim_sec = sim_now
        for marker_id, state in self._airborne_emitter_state.items():
            planned = self._planned_state(state, sim_now)
            # A planned emitter is placed every tick, also while it waits
            # at its start or holds at a "Stop there" end (speed 0).
            if planned is None and state["speed_kt"] <= 0:
                continue
            segments = None if planned is not None else state.get("segments")
            if planned is not None:
                new_lat, new_lon = planned.lat, planned.lon
                state["heading_deg"] = planned.heading_deg
                state["speed_kt"] = planned.speed_kt
                target_bank_deg = planned.target_bank_deg
            elif segments:
                elapsed_sec = sim_now - state["path_start_time"]
                speed_kt_for_cycle = state["speed_kt"]
                new_lat, new_lon, new_heading, new_index, reached_final = position_at_elapsed_time(
                    state["path_start_lat"], state["path_start_lon"], state["path_start_heading_deg"],
                    segments, state["speed_kt"], elapsed_sec, repeat=state["route_repeat"],
                )
                state["route_index"] = new_index
                state["heading_deg"] = new_heading
                # Pattern cycle/timing info (see pattern_cycle_status's own
                # docstring for the full rationale) - derived purely from
                # elapsed_sec/segments/speed_kt_for_cycle (captured above,
                # before reached_final can zero state["speed_kt"] below),
                # no new persisted "when did this cycle start" clock of its
                # own. An airborne emitter's path is flown as an exact
                # elapsed-time evaluation (position_at_elapsed_time), so
                # laps_completed here is an exact floor-division, not an
                # accumulated/estimated count.
                total_length_km = sum(segment_length_km(s) for s in segments)
                cycle_duration_sec = sum(segment_duration_sec(s, speed_kt_for_cycle) for s in segments)
                if state["route_repeat"] and 0 < cycle_duration_sec < float("inf"):
                    laps_completed = int(elapsed_sec // cycle_duration_sec)
                    elapsed_in_cycle_sec = elapsed_sec % cycle_duration_sec
                else:
                    laps_completed = 1 if reached_final else 0
                    elapsed_in_cycle_sec = cycle_duration_sec if reached_final else elapsed_sec
                path_progress_km = (
                    total_length_km * (elapsed_in_cycle_sec / cycle_duration_sec)
                    if 0 < cycle_duration_sec < float("inf") else 0.0
                )
                state["cycle_status"] = pattern_cycle_status(
                    laps_completed, path_progress_km, total_length_km, speed_kt_for_cycle, state["route_repeat"],
                )
                if reached_final:
                    state["speed_kt"] = 0.0
                    # Same reasoning as _on_airborne_route_stop's own
                    # identical fix: once speed_kt hits 0 here, the tick
                    # loop's own speed<=0 guard means this emitter never
                    # runs again to finish easing bank/pitch/vertical-speed
                    # down to level, so they're snapped directly to it
                    # instead of left frozen partway through whatever ramp
                    # was in progress.
                    state["bank_deg"] = 0.0
                    state["pitch_deg"] = 0.0
                    state["vertical_speed_fps"] = 0.0
                    state["target_altitude_ft"] = state["altitude_ft"]
                    # A non-repeating tagged pattern reaching the end of
                    # its path on its own (never Stopped or removed by the
                    # user) still needs a "stopped" pattern_events row -
                    # otherwise only _on_airborne_route_stop and
                    # _on_marker_remove_requested would ever log one, and
                    # a pattern that finishes naturally would show
                    # "started" and nothing else, forever. Guarded on
                    # pattern_running (see _register_airborne_emitter's own
                    # comment) so this can't double-log if some other path
                    # already logged the stop first.
                    if state.get("pattern_kind_label") and state.get("pattern_running"):
                        self._logger.log_pattern_event(
                            time.time(), marker_id, marker_names.get(marker_id, self._marker_name(marker_id)),
                            state["pattern_kind_label"], state.get("pattern_dims_text"), "stopped",
                        )
                        state["pattern_running"] = False
                # Coordinated-turn target bank angle for whichever segment
                # it's currently on (0 on a straight leg), so the emitter
                # banks like a real aircraft turning - see compute_bank_
                # deg's own docstring. This is the target the roll-rate
                # ramp below eases toward, not the value used directly -
                # see step_bank_deg_toward's own docstring for why an
                # instant snap to target would look wrong.
                target_bank_deg = compute_bank_deg(segments[new_index], state["speed_kt"])
                # Anticipate an UPCOMING arc while still on a straight leg,
                # the same way a real pilot rolls in slightly before the
                # turn point rather than only starting once already inside
                # it. Without this, a short/sharp arc (e.g. a tight
                # custom-route corner with a small turn angle) can end
                # before step_bank_deg_toward's bounded roll rate ever
                # reaches the bank that arc's own turn radius actually
                # needs - confirmed by direct simulation: a 0.35km-radius,
                # 20-degree corner at 150kt lasts ~1.6s, but reaching its
                # 60-degree target bank at the roll rate below takes ~6s,
                # so bank only reached 15.5 degrees by the corner's end
                # (displayed Turn Radius ~2.2km instead of the true
                # 0.35km) - the model's actual FLOWN POSITION stayed
                # exactly correct throughout (position_at_elapsed_time
                # above samples the real geometric arc regardless), only
                # the displayed/logged/visually-rendered bank understated
                # it. Only applies entering an arc from a straight leg -
                # not arc-to-arc transitions (e.g. an S-turn with no
                # straight segment between, a narrower, rarer case left
                # as a known gap) - and never applies rolling OUT of an
                # arc, which still happens only once the arc actually
                # ends (rolling level early would cut the turn short).
                if abs(target_bank_deg) < 1e-9:
                    next_index = new_index + 1
                    if state["route_repeat"] and next_index >= len(segments):
                        next_index = 0
                    if next_index < len(segments):
                        next_target_bank_deg = compute_bank_deg(segments[next_index], state["speed_kt"])
                        remaining_sec = time_remaining_in_current_segment_sec(
                            segments, state["speed_kt"], elapsed_sec, state["route_repeat"]
                        )
                        lead_time_sec = roll_lead_time_sec(state.get("bank_deg", 0.0), next_target_bank_deg)
                        if remaining_sec <= lead_time_sec:
                            target_bank_deg = next_target_bank_deg
            else:
                new_lat, new_lon = advance_airborne_position(
                    state["lat"], state["lon"], state["heading_deg"], state["speed_kt"], manual_tick_elapsed_sec,
                )
                # A manually-driven emitter flies a constant heading, not a
                # turn - level is its target bank (ramped toward below,
                # same as any other target: if this emitter was mid-turn a
                # moment ago and just switched to manual control, it rolls
                # back out to level instead of snapping flat instantly).
                target_bank_deg = 0.0
            # SUT's own roll comes from FlightGear's real flight-dynamics
            # model, so a turn rolls in/out smoothly over a couple
            # seconds; an emitter's bank is ramped at a realistic bounded
            # roll rate the same way, rather than jumping straight to
            # compute_bank_deg's exact value the instant a turn segment
            # starts (and back to 0 the instant it ends) - see
            # step_bank_deg_toward's own docstring. This is purely a
            # display/logged/networked value (same as compute_bank_deg's
            # own docstring already establishes) - it never feeds back
            # into the exact lat/lon path math above, so ramping it here
            # can't introduce any position drift.
            bank_deg = step_bank_deg_toward(state.get("bank_deg", 0.0), target_bank_deg, manual_tick_elapsed_sec)
            state["lat"], state["lon"] = new_lat, new_lon
            state["bank_deg"] = bank_deg
            # Same realism goal, for altitude/pitch: altitude ramps at a
            # bounded, realistic climb/descent rate toward
            # target_altitude_ft (set equal to altitude_ft unless
            # _on_airborne_emitter_edited actually requested a different
            # one), rather than jumping straight to whatever value was
            # requested (a manual edit, or a new pattern's own configured
            # altitude), with a genuinely derived vertical_speed_fps/
            # pitch_deg rather than fabricated zeros. Also purely
            # display/logged - the horizontal path math above never reads
            # altitude at all.
            if planned is not None:
                # The plan already climbs along each leg; no extra ramp.
                new_altitude_ft, vertical_speed_fps = planned.altitude_ft, planned.vertical_speed_fps
                state["target_altitude_ft"] = new_altitude_ft
            else:
                new_altitude_ft, vertical_speed_fps = step_altitude_ft_toward(
                    state["altitude_ft"], state.get("target_altitude_ft", state["altitude_ft"]), manual_tick_elapsed_sec
                )
            state["altitude_ft"] = new_altitude_ft
            state["vertical_speed_fps"] = vertical_speed_fps
            state["pitch_deg"] = compute_pitch_deg(vertical_speed_fps, state["speed_kt"])
            # Persistence (map_markers, for restart recovery only) is
            # throttled and batched - see _last_marker_persist_time's own
            # comment for why writing this every tick, per emitter, was a
            # real source of occasional GUI-thread stalls (visible as
            # spikes in the Emitters panel's own Data Age column, which
            # times how long ago THIS tick's live position update actually
            # reached the emitter - a stall here delays that same tick for
            # every emitter, not just this one).
            if now - self._last_marker_persist_time.get(marker_id, 0.0) >= _MARKER_POSITION_PERSIST_INTERVAL_SEC:
                pending_marker_updates.append((marker_id, new_lat, new_lon))
                self._last_marker_persist_time[marker_id] = now
            self._map_panel.map_view.record_emitter_position(marker_id, new_lat, new_lon)
            # When the fast UDP feed is enabled, it (sent once below,
            # after this loop, covering every registered emitter in one
            # packet) is the only channel emitter positions travel over -
            # no telnet traffic for emitters at all in that mode, so the
            # two paths never fight over the same property. See
            # fgcore/network/udp_emitter_feed.py's own module docstring
            # for why this gets meaningfully lower latency than telnet
            # ever could (no round trip, not just a faster one).
            if self._autopilot is not None and self._emitter_feed_sender is None:
                self._autopilot.set_airborne_emitter_position(
                    state["slot"], new_lat, new_lon, state["altitude_ft"], state["heading_deg"],
                    roll_deg=bank_deg, pitch_deg=state["pitch_deg"],
                )
            moved = True
            distance_to_next_km = None
            if segments:
                distance_to_next_km = _segment_remaining_distance_km(
                    new_lat, new_lon, state["path_start_lat"], state["path_start_lon"], state["path_start_heading_deg"],
                    segments, state["speed_kt"], state["route_index"],
                )
                active_routes.append({
                    "marker_id": marker_id,
                    "name": marker_names.get(marker_id, f"Emitter {marker_id}"),
                    "route_index": state["route_index"],
                    "route_len": len(segments),
                    "speed_kt": state["speed_kt"],
                    "repeat": state["route_repeat"],
                    "distance_to_next_km": distance_to_next_km,
                    "bank_deg": bank_deg,
                })
                # Only routes started from the Patterns panel carry this
                # metadata (see _on_pattern_start_requested) - a route
                # built by hand in the Emitters panel's control dialog has no
                # single defining "kind", so it stays out of this list
                # rather than showing up with blank dimensions.
                if state.get("pattern_kind_label"):
                    pattern_params = state.get("pattern_params") or {}
                    active_patterns.append({
                        "marker_id": marker_id,
                        "name": marker_names.get(marker_id, f"Emitter {marker_id}"),
                        "kind_label": state["pattern_kind_label"],
                        "center_lat": state["pattern_center_lat"],
                        "center_lon": state["pattern_center_lon"],
                        "altitude_ft": state["altitude_ft"],
                        "dimensions_text": state["pattern_dims_text"],
                        # Height/width/diameter shown as their own separate
                        # fields rather than only dims_text's combined
                        # string - a circle/figure-8 only ever has
                        # diameter_km, racetrack additionally has
                        # length_km/orientation_deg; .get() leaves the ones
                        # that don't apply to this kind as None (shown
                        # blank), matching DIMENSION_FIELD_SPECS's own
                        # per-kind field lists rather than guessing a
                        # shared shape.
                        "diameter_km": pattern_params.get("diameter_km") or pattern_params.get("loop_diameter_km"),
                        "length_km": pattern_params.get("length_km"),
                        "orientation_deg": pattern_params.get("orientation_deg"),
                        "speed_kt": state["speed_kt"],
                        "route_index": state["route_index"],
                        "route_len": len(segments),
                        "distance_to_next_km": distance_to_next_km,
                        "bank_deg": bank_deg,
                        "cycle_status": state.get("cycle_status"),
                    })
            last_update_wall_time = state.get("last_update_wall_time")
            self._emitters_panel.push_live_update(
                marker_id, new_lat, new_lon, state["altitude_ft"], state["heading_deg"], state["speed_kt"],
                state["route_index"] if segments else None, len(segments) if segments else 0, distance_to_next_km,
                bank_deg,
                last_update_rtt_ms=state.get("last_update_rtt_ms"),
                data_age_sec=(time.time() - last_update_wall_time) if last_update_wall_time is not None else None,
            )
        if pending_marker_updates:
            self._marker_store.update_positions_batch(pending_marker_updates)
        self._emitters_panel.refresh_active_routes(active_routes)
        self._patterns_panel.refresh_active_patterns(active_patterns)
        # Emitter-to-emitter (not involving the main aircraft) range/
        # bearing/AOA - see compute_emitter_cross_readings' docstring.
        # Recomputed regardless of `moved` since a static emitter's
        # cross-reading to a moving one still changes even though the
        # static one itself never triggers `moved = True`.
        #
        # Throttled to _CROSS_REFERENCE_REFRESH_INTERVAL_SEC rather than
        # every tick - real cost measured by profiling: this is an O(N^2)
        # computation (every emitter paired with every other one) PLUS a
        # full table rebuild, and with a full slot's worth of active
        # emitters it dominated well over half of the entire tick's own
        # cost (over a millisecond of pure Python math and Qt table-cell
        # writes, on top of everything else the tick already does) -
        # while a human reading a table of numbers gets no benefit from
        # updating it faster than once a second, and no other part of the
        # app reads this table's data (it's a display-only cross-check,
        # not fed into any live logic).
        if now - self._last_cross_reference_refresh_time >= _CROSS_REFERENCE_REFRESH_INTERVAL_SEC:
            emitter_headings = {marker_id: state["heading_deg"] for marker_id, state in self._airborne_emitter_state.items()}
            for marker in self._emitter_markers:
                # Only Static/Marine/Ship ever have a real facing_deg -
                # Airborne's real tracked heading already came from
                # _airborne_emitter_state above. Guard against a stray
                # facing_deg on an Airborne marker too (not currently
                # rejected by the scenario validator for hand-edited/
                # foreign scenario files) overwriting that real heading.
                if (
                    marker.id is not None
                    and marker.facing_deg is not None
                    and marker.kind is not MarkerKind.EMITTER_AIRBORNE
                ):
                    emitter_headings[marker.id] = marker.facing_deg
            self._emitters_panel.refresh_cross_readings(
                compute_emitter_cross_readings(self._emitter_markers, emitter_headings)
            )
            self._last_cross_reference_refresh_time = now
        # SUT-vs-each-emitter line-of-sight (fgcore.los.engine) - same
        # throttle reasoning as the Cross-Reference table just above (real
        # terrain sampling per emitter, no benefit from doing it faster
        # than once a second).
        if now - self._last_los_check_time >= _LOS_CHECK_INTERVAL_SEC:
            self._update_los_readings()
            self._last_los_check_time = now
        # The PDW stream's next pulse window (20 a second; the sources come
        # from the 1 Hz line-of-sight check above).
        if self._pdw_session is not None:
            self._pdw_session.tick(self._pdw_sources, self._sim_elapsed_clock.now())
        # Coverage wedges (a radar's beam, its faint scan coverage and its
        # sweep line) go to the 2D Map on every tick (20 a second), not with
        # the 1 Hz line-of-sight check above: at 1 Hz a radar that scans in
        # 6 s jumped 60 degrees at a time. They are pure geometry with no
        # terrain sampling (plan ruling 19), so this rate is cheap.
        self._map_panel.map_view.set_coverage_wedges(self._coverage_wedges())
        # _refresh_markers() reloads every marker from MarkerStore and
        # invalidates MapView's cached static layer (background/graticule/
        # markers, all baked into one QPixmap - see map_view.py's own
        # comment on why: redrawing that whole layer at telemetry rate
        # "was the map's main source of lag"). Calling it on every one of
        # up to 20 ticks/sec bought nothing: a moving emitter's own DB row
        # is itself only written at most once a second
        # (_MARKER_POSITION_PERSIST_INTERVAL_SEC, via pending_marker_
        # updates above), so 19 out of 20 reloads were rebuilding the
        # entire static layer from now-identical data. Throttled to the
        # same interval the underlying data can actually change at -
        # this does not make marker positions any less fresh than they
        # already were, it just stops repeating the same expensive
        # rebuild for no new information.
        if moved and now - self._last_marker_map_refresh_time >= _MARKER_POSITION_PERSIST_INTERVAL_SEC:
            self._refresh_markers()
            self._last_marker_map_refresh_time = now
        if self._emitter_feed_sender is not None:
            # Sends every registered emitter's current position, not just
            # the ones that actually moved this tick (state["speed_kt"] <=
            # 0 skips the movement loop above entirely for a stationary
            # one) - a stationary airborne emitter still needs its
            # position pushed at least once, and resending the same value
            # every tick over a fire-and-forget UDP channel costs nothing
            # extra worth avoiding (no round trip to skip, unlike the
            # telnet path this replaces).
            #
            # last_update_rtt_ms/last_update_wall_time are otherwise only
            # written by _on_command_timed, which only fires for telnet
            # commands - since the whole point of the fast feed is to stop
            # sending those for emitters, enabling it would otherwise
            # freeze both columns at whatever they last showed before the
            # switch (Data Age then climbing forever after), looking
            # exactly like "still slow" even once positions are actually
            # arriving over UDP in single-digit milliseconds. Timing this
            # send() call itself (a real sendto() syscall, not a fabricated
            # number) and stamping every emitter it covered keeps the
            # Emitters panel reflecting whichever channel is actually live.
            send_started_at = time.perf_counter()
            self._emitter_feed_sender.send({
                state["slot"]: (
                    state["lat"], state["lon"], state["altitude_ft"], state["heading_deg"],
                    state.get("bank_deg", 0.0), state.get("pitch_deg", 0.0),
                )
                for state in self._airborne_emitter_state.values()
            })
            send_elapsed_ms = (time.perf_counter() - send_started_at) * 1000.0
            now = time.time()
            for state in self._airborne_emitter_state.values():
                state["last_update_rtt_ms"] = send_elapsed_ms
                state["last_update_wall_time"] = now
        self._log_emitter_snapshot()

    def _log_emitter_snapshot(self) -> None:
        """Records every currently-placed emitter's position/heading/speed
        that's actually changed since its last logged snapshot, so replay
        can show every emitter that was present during a session, not just
        the main aircraft. Called unconditionally every airborne-emitter
        tick, same as _on_sample already logs ordinary telemetry
        unconditionally every sample; FlightLogger silently drops it below
        if no session is actually being logged right now, so this never
        needs to check that itself. Static/Marine/Ship emitters (never in
        self._airborne_emitter_state, no heading/speed concept) still get
        logged - "everything" means every emitter kind, not just airborne
        ones, even though only airborne ones actually move tick to tick.

        Skips a marker once its (lat, lon, altitude_ft, heading_deg,
        speed_kt) tuple matches the last one actually logged for it, since
        logging every emitter unconditionally at up to 4Hz would mean a
        long session with several idle/static emitters writes a full
        unchanging row per emitter per tick, unbounded by anything
        actually happening on the map - unless more than
        _EMITTER_SNAPSHOT_KEEPALIVE_SEC has passed since that last log, in
        which case it's re-logged anyway even though nothing changed.
        Without that periodic keepalive, an emitter that goes idle then
        later resumes moving would only ever get exactly 2 logged points
        bracketing the whole idle span - the tick it stopped and the tick
        it started again - and interpolate_recorded_trajectory linearly
        interpolates between them, drawing a slow spurious drift across
        the idle time instead of holding position exactly. The periodic
        keepalive bounds that drift window to at most
        _EMITTER_SNAPSHOT_KEEPALIVE_SEC instead of the whole idle
        duration - and costs nothing extra for an emitter that's genuinely
        static for the entire session, since two identical points anywhere
        still interpolate to that same constant value. A moving emitter's
        position/heading/speed keeps differing every real tick regardless,
        so none of this ever throttles anything that's actually in
        motion."""
        if not self._emitter_markers:
            return
        now = time.time()
        entries = []
        for marker in self._emitter_markers:
            if marker.id is None:
                continue
            state = self._airborne_emitter_state.get(marker.id)
            altitude_ft = state["altitude_ft"] if state else 0.0
            heading_deg = state["heading_deg"] if state else 0.0
            speed_kt = state["speed_kt"] if state else 0.0
            bank_deg = state.get("bank_deg", 0.0) if state else 0.0
            # Genuinely derived (see compute_pitch_deg's own docstring),
            # included in the unchanged-check tuple for the same reason
            # bank_deg already is: a climbing/descending emitter's pitch
            # changes even on ticks where lat/lon/heading/speed happen not
            # to (e.g. mid-climb at a constant heading).
            pitch_deg = state.get("pitch_deg", 0.0) if state else 0.0
            # pitch_deg's own source value (step_altitude_ft_toward's real
            # climb/descent rate) is logged here too, for parity with the
            # SUT's own vertical_speed_fps (telemetry_samples records it
            # end to end).
            vertical_speed_fps = state.get("vertical_speed_fps", 0.0) if state else 0.0
            current = (
                marker.lat, marker.lon, altitude_ft, heading_deg, speed_kt, bank_deg, pitch_deg, vertical_speed_fps,
            )
            unchanged = self._last_logged_emitter_state.get(marker.id) == current
            fresh = now - self._last_logged_emitter_time.get(marker.id, 0.0) < _EMITTER_SNAPSHOT_KEEPALIVE_SEC
            if unchanged and fresh:
                continue
            self._last_logged_emitter_state[marker.id] = current
            self._last_logged_emitter_time[marker.id] = now
            entries.append({
                "marker_id": marker.id,
                "kind": marker.kind.value,
                "name": marker.name,
                "lat": marker.lat,
                "lon": marker.lon,
                "altitude_ft": altitude_ft,
                "heading_deg": heading_deg,
                "speed_kt": speed_kt,
                "bank_deg": bank_deg,
                "pitch_deg": pitch_deg,
                "vertical_speed_fps": vertical_speed_fps,
            })
        if entries:
            self._logger.log_emitter_snapshot(now, entries)

    def _send_fg_clock(self, target_utc: datetime, at_noon: bool = False) -> None:
        """Sets FlightGear's clock for the scenario time target_utc. With
        at_noon (scenario start, Quick Fly) FlightGear is set to local noon
        at the SUT's longitude on target_utc's date instead, so it always
        starts in daylight, and the difference is kept in
        self._fg_clock_offset so the scenario clock keeps the scenario's
        own time. Without at_noon (Environment > Time of Day) FlightGear
        gets target_utc itself and the offset goes back to zero.
        Marks a local time change, so a GMT poll reply older than it doesn't
        pull the scenario clock back, and starts the _FG_CLOCK_GUARD_SEC
        window in which a FlightGear startup clock reset is corrected. The
        caller checks self._autopilot isn't None."""
        fg_utc = time_of_day_target_utc("noon", self._noon_longitude_deg(), target_utc) if at_noon else target_utc
        self._fg_clock_offset = fg_utc - target_utc
        self._autopilot.set_utc_time(fg_utc)
        now = time.monotonic()
        self._last_local_time_control = now
        self._fg_clock_guard_until = now + _FG_CLOCK_GUARD_SEC

    def _noon_longitude_deg(self) -> float:
        """The longitude whose local noon _send_fg_clock(at_noon=True) uses:
        the open scenario's start position (where the scenario start puts
        the SUT; a runway start holds the airport's reference point), else
        the SUT's last reported position, else the map centre."""
        position = self._scenario_info.start_position if self._scenario_info is not None else None
        if position is not None and position.lon is not None:
            return position.lon
        if self._last_aircraft_position is not None:
            return self._last_aircraft_position[1]
        return self._map_panel.map_view.center_latlon()[1]

    def _on_time_of_day_requested(self, time_of_day: str) -> None:
        """Environment > Time of Day preset. Moves FlightGear's clock and the
        scenario clock to that local time of day at the SUT's longitude on
        the scenario clock's current date, so only the hour changes, not the
        scenario's date. With no scenario open the real date is used.
        Marks a local time change, so the GMT poll doesn't pull the clock
        back before FlightGear has applied it."""
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        longitude_deg = (
            self._last_aircraft_position[1]
            if self._last_aircraft_position is not None
            else DEFAULT_TIME_OF_DAY_LONGITUDE_DEG
        )
        on = self._scenario_clock.now_utc() if self._scenario_info is not None else datetime.now(timezone.utc)
        target = time_of_day_target_utc(time_of_day, longitude_deg, on)
        self._scenario_clock.set_utc(target)
        self._send_fg_clock(target)
        self.statusBar().showMessage(f"Time of day set to {time_of_day}", 5000)

    # Every Fuel & Weather "Apply" action below used to be a bare lambda
    # (`self._autopilot and self._autopilot.set_X(...)`) with no feedback
    # at all - a disconnected click silently did nothing, with no way to
    # tell short of going and checking inside FlightGear itself, unlike
    # the matching "Connect to FlightGear first." pattern Route Manager/
    # Navigation/Emitters already use everywhere else in this file. Named
    # handlers (not lambdas) so each gets that same check plus a real
    # confirmation message once it actually ran.
    def _on_unlimited_fuel_toggled(self, enabled: bool) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.set_unlimited_fuel(enabled)
        self.statusBar().showMessage(f"Unlimited fuel {'enabled' if enabled else 'disabled'}", 5000)

    def _on_refuel_requested(self) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.refuel_all_tanks()
        self.statusBar().showMessage("Refueled all tanks", 5000)

    def _on_manual_weather_toggled(self, enabled: bool) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.set_manual_weather(enabled)
        self.statusBar().showMessage(f"Manual weather {'enabled' if enabled else 'disabled'}", 5000)

    def _on_wind_apply_requested(self, speed_kt: float, from_hdg: float) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.set_wind(speed_kt, from_hdg)
        self.statusBar().showMessage(f"Wind applied: {fmt(speed_kt, 'speed', 'kt')} from {from_hdg:.0f} deg", 5000)

    def _on_visibility_apply_requested(self, visibility_m: float) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.set_visibility(visibility_m)
        self.statusBar().showMessage(f"Visibility applied: {fmt(visibility_m, 'short', 'm', places=0)}", 5000)

    def _on_atmosphere_apply_requested(self, temp_c: float, pressure_inhg: float) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.set_atmosphere(temp_c, pressure_inhg)
        self.statusBar().showMessage(f"Atmosphere applied: {temp_c:.0f}°C, {pressure_inhg:.2f} inHg", 5000)

    def _on_turbulence_apply_requested(self, magnitude: float) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.set_turbulence(magnitude)
        self.statusBar().showMessage(f"Turbulence applied: {magnitude:.2f}", 5000)

    def _on_clouds_apply_requested(self, layers: list) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.set_cloud_layers(layers)
        self.statusBar().showMessage(f"Cloud layer(s) applied ({len(layers)})", 5000)

    def _on_clear_clouds_requested(self) -> None:
        if self._autopilot is None:
            self.statusBar().showMessage("Connect to FlightGear first.", 6000)
            return
        self._autopilot.clear_all_clouds()
        self.statusBar().showMessage("Clouds cleared", 5000)

    # -- FlightGear setup (airborne emitter control script) -------------------

    def _on_fg_home_path_changed(self, path: str) -> None:
        self._settings_store.set_fg_home_path(path)

    def _on_emitter_model_path_changed(self, path: str) -> None:
        self._settings_store.set_emitter_model_path(path)
        self._invalidate_view3d_settings()

    def _on_emitter_chase_view_enabled_changed(self, enabled: bool) -> None:
        self._settings_store.set_emitter_chase_view_enabled(enabled)

    def _on_emitter_feed_enabled_changed(self, enabled: bool) -> None:
        self._settings_store.set_emitter_feed_enabled(enabled)

    def _on_install_emitter_script_requested(self) -> None:
        fg_home = self._settings_store.get_fg_home_path()
        if not fg_home:
            QMessageBox.warning(
                self, "Install Emitter Control Script", "Set FlightGear's home directory first (in Tools > FlightGear Settings...)."
            )
            return
        source = Path(__file__).resolve().parent.parent / "protocol" / "flightcore_emitters.nas"
        dest_dir = Path(fg_home) / "Nasal"
        dest = dest_dir / "flightcore_emitters.nas"
        # The script's model-path constants aren't live-settable telnet
        # properties (a loaded FlightGear model's file is fixed - see the
        # script's own comments), so they're templated in here at install
        # time: Airborne's from the "Emitter model" setting, and each
        # placed kind's (Static/Marine/Ship) from its Platform Profile ("" =
        # that kind stays map-only). render_emitter_script refuses (raises)
        # if the script's shape ever stops matching, rather than installing
        # the wrong models.
        placed_model_paths = {
            kind_key: self._platform_profile_store.get(kind).model_path
            for kind, kind_key in _PLACED_KIND_KEYS_BY_MARKER_KIND.items()
        }
        # An absolute .ac that no longer exists (moved project folder,
        # deleted file) would be templated in silently and just never show
        # in FlightGear, so say so; the install still proceeds.
        for kind, kind_key in _PLACED_KIND_KEYS_BY_MARKER_KIND.items():
            model_path = placed_model_paths[kind_key]
            if model_path.lower().endswith(".ac") and Path(model_path).is_absolute() and not Path(model_path).exists():
                QMessageBox.warning(
                    self, "Install Emitter Control Script",
                    f"The {kind.display_name} model file doesn't exist:\n{model_path}\n\n"
                    "It is installed anyway, but FlightGear won't be able to show it.",
                )
        try:
            content = render_emitter_script(
                source.read_text(encoding="utf-8"), self._settings_store.get_emitter_model_path(), placed_model_paths,
            )
        except ValueError as exc:
            QMessageBox.critical(
                self, "Install Emitter Control Script",
                f"Could not customize flightcore_emitters.nas - installing was aborted rather than risk "
                f"installing the wrong models:\n{exc}",
            )
            return
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Install Emitter Control Script", f"Could not install to {dest}:\n{exc}")
            return

        # Also installs the fast/experimental UDP position-feed protocol
        # (see fgcore/protocol/flightcore_emitter_feed.xml's own header
        # comment) into FG_ROOT/Protocol/, same one-time-setup step as the
        # Nasal script above. Best-effort: FG_ROOT might not be set yet
        # (it's not required for the Nasal script above, which only needs
        # FG_HOME), and the feed itself is off by default anyway (see
        # "Enable fast emitter position feed") - so a missing FG_ROOT here
        # just skips this half rather than failing the whole install the
        # Nasal script part of which just succeeded.
        feed_note = ""
        fg_root = self._flightgear_launcher_panel.fg_root_path()
        if fg_root:
            feed_source = Path(__file__).resolve().parent.parent / "protocol" / "flightcore_emitter_feed.xml"
            feed_dest_dir = Path(fg_root) / "Protocol"
            feed_dest = feed_dest_dir / "flightcore_emitter_feed.xml"
            try:
                feed_dest_dir.mkdir(parents=True, exist_ok=True)
                feed_dest.write_text(feed_source.read_text(encoding="utf-8"), encoding="utf-8")
                feed_note = f"\n\nAlso installed the fast emitter feed protocol to:\n{feed_dest}"
            except OSError as exc:
                feed_note = f"\n\nCould NOT install the fast emitter feed protocol to {feed_dest}:\n{exc}"
        else:
            feed_note = (
                "\n\nFG_ROOT isn't set (Scenario Properties -> FlightGear) - skipped installing "
                "the fast emitter feed protocol. Only needed if you enable \"Enable fast emitter "
                "position feed\" below."
            )

        QMessageBox.information(
            self,
            "Install Emitter Control Script",
            f"Installed to:\n{dest}\n(airborne model: {self._settings_store.get_emitter_model_path()})\n"
            + "".join(
                f"({kind.display_name.lower()} model: {placed_model_paths[key] or 'none - map only'})\n"
                for kind, key in _PLACED_KIND_KEYS_BY_MARKER_KIND.items()
            )
            + f"\nRestart FlightGear if it's already running - it loads this on startup.{feed_note}",
        )

    def _on_download_scenery_requested(self) -> None:
        """Tools > Terrain > Download Region Scenery...: opens the download
        window for the TerraSync folder set in FlightGear Settings, the
        same folder the launcher passes to FlightGear. Non-modal, so the
        app stays usable while a region downloads; asking again raises the
        open window instead of starting a second one."""
        terrasync_dir = self._flightgear_launcher_panel.terrasync_dir_path()
        if not terrasync_dir:
            QMessageBox.warning(
                self, "Download Region Scenery",
                "Set the TerraSync scenery folder first (Tools > FlightGear Settings...). "
                "Scenery is downloaded there, and FlightGear reads it from there.",
            )
            return
        dialog = getattr(self, "_scenery_download_dialog", None)
        if dialog is None or not dialog.isVisible():
            dialog = SceneryDownloadDialog(terrasync_dir, self._flightgear_launcher_panel.fg_root_path(), self)
            self._scenery_download_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _on_import_dted_requested(self, paths=None) -> None:
        """Imports DTED files: copies the given .dt0/.dt1/.dt2 files (or, called with no list, the ones the
        user picks) into terrain_data/dted/imported (see import_dted_files), then rebuilds the terrain
        library so line-of-sight uses them at once. The library is closed before copying, because Windows
        won't replace a file that's still memory-mapped. Import Terrain hands its DTED picks to this."""
        if not isinstance(paths, (list, tuple)):  # a menu click passes a bool, a direct call nothing
            paths, _filter = QFileDialog.getOpenFileNames(
                self, "Import DTED", "", "DTED files (*.dt0 *.dt1 *.dt2 *.DT0 *.DT1 *.DT2)"
            )
        if not paths:
            return
        self._reload_terrain()
        written, skipped = import_dted_files(paths, DEFAULT_DTED_FOLDER)
        lines = [f"Imported {len(written)} DTED file(s) into {DEFAULT_DTED_FOLDER / 'imported'}."]
        if skipped:
            lines.append(f"Skipped {len(skipped)}:")
            lines += [f"  {path.name}: {reason}" for path, reason in skipped]
        lines.append("Line-of-sight, detection, RWR and coverage now use the imported terrain.")
        (QMessageBox.warning if skipped else QMessageBox.information)(self, "Import DTED", "\n".join(lines))

    def _run_with_progress(self, label: str, work):
        """Runs work(progress, cancelled) on a helper thread under a cancellable progress dialog and a wait
        cursor, keeping the window alive meanwhile. Returns work's result; re-raises what it raised
        (ImportCancelled when the user pressed Cancel)."""
        outcome: dict = {}
        state = {"fraction": 0.0, "text": label, "cancel": False}

        def target():
            """Thread body: stores the result or the exception."""
            try:
                outcome["value"] = work(lambda f, t: state.update(fraction=f, text=t),
                                        lambda: state["cancel"])
            except BaseException as exc:
                outcome["error"] = exc

        dialog = QProgressDialog(label, "Cancel", 0, 1000, self)
        dialog.setWindowTitle("Import Terrain")
        dialog.setWindowModality(Qt.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.canceled.connect(lambda: state.update(cancel=True))  # a plain flag the helper thread can read
        thread = threading.Thread(target=target, daemon=True)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            thread.start()
            while thread.is_alive():
                dialog.setValue(int(state["fraction"] * 1000))
                dialog.setLabelText(state["text"])
                QApplication.processEvents()
                thread.join(0.05)
        finally:
            QApplication.restoreOverrideCursor()
            dialog.close()
        if "error" in outcome:
            raise outcome["error"]
        return outcome["value"]

    def _on_import_terrain_requested(self) -> None:
        """Tools > Terrain > Import Terrain...: the user picks files; DTED files go to the DTED import,
        the rest are inspected by the converter and shown in the import dialog; one import per dialog (a
        text file is its own import). On accept the import is added to the terrain controller."""
        paths, _filter = QFileDialog.getOpenFileNames(
            self, "Import Terrain", "",
            "Terrain files (*.tif *.tiff *.img *.asc *.hgt *.dem *.flt *.bil *.bt *.grd *.csv *.txt *.xyz *.tsv "
            "*.dt0 *.dt1 *.dt2);;All files (*)")
        if not paths:
            return
        dted = [p for p in paths if Path(p).suffix.lower() in (".dt0", ".dt1", ".dt2")]
        text_files = [p for p in paths if Path(p).suffix.lower() in (".csv", ".txt", ".xyz", ".tsv")]
        rasters = [p for p in paths if p not in dted and p not in text_files]
        if dted:
            self._on_import_dted_requested(dted)
        folder = self._terrain.folder
        try:
            if rasters:
                work = folder / "imports" / ".inspect"
                try:
                    entries = self._run_with_progress(
                        "Reading the files...", lambda progress, cancelled: terrain_import.inspect_files(
                            rasters, work, progress, cancelled))
                finally:  # nothing is left behind after a failure or a cancel either
                    shutil.rmtree(work, ignore_errors=True)
                self._show_import_dialog(entries)
            for path in text_files:
                try:
                    table = terrain_text.sniff_text(path)
                except (OSError, ValueError) as exc:
                    QMessageBox.warning(self, "Import Terrain", f"{Path(path).name}: {exc}")
                    continue
                self._show_import_dialog([{"file": path, "format": "Text points", "refused": None,
                                           "text": table, "unit": "m"}])
        except terrain_import.ConverterMissing:
            QMessageBox.warning(
                self, "Import Terrain",
                "Importing terrain needs the 3D viewer program (viewer3d/bin/fc3d.exe), which is missing. "
                "Editing terrain on the 2D map still works.")
        except terrain_import.ImportCancelled:
            self.statusBar().showMessage("Import cancelled", 5000)
        except (RuntimeError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Import Terrain", f"The files could not be read: {exc}")

    def _show_import_dialog(self, entries: list[dict]) -> None:
        """Shows the Import Terrain dialog for the inspected entries (with the height-reference check against
        the DTED library) and adds the finished import to the terrain controller."""
        self._get_elevation_grid()  # makes sure the DTED library exists
        base = self._elevation_grid
        dialog = TerrainImportDialog(entries, lambda u: terrain_import.reference_for(entries, u, base), self,
                                     user_folder=self._terrain.folder)
        if dialog.exec() == QDialog.Accepted and dialog.result_entry() is not None:
            try:
                self._terrain.add_import(dialog.result_entry())
            except ValueError as exc:
                QMessageBox.warning(self, "Import Terrain", f"The import could not be added: {exc}")
                return
            self.statusBar().showMessage(f"Imported terrain '{dialog.result_entry()['name']}'", 8000)

    def _on_terrain_status_requested(self) -> None:
        """Tools > Terrain > Terrain Status...: which DTED tiles the
        line-of-sight engine is using, by level, with each tile listed in
        the details pane."""
        self._reload_terrain()
        library = self._get_elevation_grid()
        tiles = library.tiles if library is not None else []
        if not tiles:
            text = (
                f"No DTED tiles found in {DEFAULT_DTED_FOLDER}.\n\n"
                "Line-of-sight treats the ground as sea level everywhere except the bundled Delhi patch. "
                "Use Tools > Terrain > Import Terrain... to add tiles."
            )
        else:
            by_level: dict[str, int] = {}
            for tile in tiles:
                by_level[level_name(tile)] = by_level.get(level_name(tile), 0) + 1
            text = (
                f"{len(tiles)} DTED tile(s) in use from {DEFAULT_DTED_FOLDER}:\n"
                + "\n".join(f"  {level}: {count}" for level, count in sorted(by_level.items()))
                + f"\n\nCovers lat {min(t.origin_lat for t in tiles):.0f} to {max(t.max_lat for t in tiles):.0f}, "
                f"lon {min(t.origin_lon for t in tiles):.0f} to {max(t.max_lon for t in tiles):.0f} "
                "(whole-degree tiles, gaps possible).\nOutside DTED, the bundled Delhi patch is used, "
                "otherwise sea level."
            )
        terrain = self._terrain
        if terrain.imports or terrain.everywhere or terrain.scenario:
            lines = ["", "Imported terrain (top wins):"]
            for entry in terrain.imports:
                state = "missing files" if terrain.import_missing(entry["id"]) else (
                    "on" if entry.get("enabled", True) else "off")
                lines.append(f"  {entry['name']}: {state}")
            if not terrain.imports:
                lines.append("  none")
            lines.append(f"Elevation edits: {len(terrain.everywhere)} saved everywhere, "
                         f"{len(terrain.scenario)} in this scenario")
            text += "\n".join(lines)
        box = QMessageBox(QMessageBox.Information, "Terrain Status", text, QMessageBox.Ok, self)
        if tiles or (library is not None and library.skipped):
            box.setDetailedText("\n".join(
                [f"{t.path}  ({level_name(t)})" for t in tiles]
                + [f"SKIPPED {path}: {reason}" for path, reason in (library.skipped if library else [])]
            ))
        box.exec()

    def _on_platform_library_requested(self) -> None:
        """Tools > Platform Library, the emitter 3D Model page's button and
        the emitter setup controls' Platform Library button: the Scenario
        Properties window at its 3D Graphics > Models page (the Platform
        Library)."""
        self.open_scenario_properties(page=("3D Graphics", "Models"))

    def _apply_platform_profiles(self, profiles: list) -> None:
        """Platform Library page Apply: saves every profile. Profiles are
        app settings, not scenario content, so this doesn't mark the
        scenario modified. Preset defaults apply to the next emitter
        placed; model changes need the emitter script re-installed and
        FlightGear restarted, which the status bar says."""
        for profile in profiles:
            self._platform_profile_store.save(profile)
        # Open emitter windows show their kind's model on 3D Graphics > Model; re-read it there.
        for window in self._properties_windows.windows():
            if hasattr(window, "refresh_model_text"):
                window.refresh_model_text()
        self.statusBar().showMessage(
            "Platform Library saved - for 3D model changes, use Install Emitter Control Script "
            "(Scenario Properties > FlightGear) and restart FlightGear",
            10000,
        )

    def open_scenario_properties(self, page: tuple[str, ...] | None = None) -> None:
        """Opens (or raises) the Scenario Properties window, optionally at
        one page. Does nothing while no scenario is open."""
        if self._scenario_info is None:
            return
        self._properties_windows.open("scenario", lambda: build_scenario_properties_window(
            lambda: self._scenario_info, self._apply_scenario_info,
            self._platform_profile_store.list_profiles(), self._apply_platform_profiles,
            self._environment_panel, [self._flightgear_launcher_panel, self._emitters_panel.setup_widget()],
            self._hosted_widget_holder, self,
            terrain=(self._get_elevation_grid, self._reload_terrain, self._on_import_terrain_requested,
                     self._on_download_scenery_requested),
            map_toggles=self._map_panel.display_toggles() + [
                ("Sensor coverage (radar sectors and sensor fields of view)", self._show_coverage_action),
                ("Comm links", self._show_comm_links_action),
            ],
            view3d_toggles=(self._view3d.panel.toggle_actions(), self._view3d.panel.rings_combo()),
        ), page)

    def open_sut_properties(self, page: tuple[str, ...] | None = None) -> None:
        """Opens (or raises) the SUT Properties window, optionally at one
        page. Does nothing while no scenario is open."""
        if self._scenario_info is None:
            return
        self._properties_windows.open("sut", lambda: build_sut_properties_window(
            lambda: self._scenario_info, self._apply_scenario_info,
            self._flightgear_launcher_panel.available_aircraft(), airport_choices(),
            self._sut_signature_form, self._route_manager_panel, self._hosted_widget_holder,
            self._make_attachments_page(SUT_OBJECT_ID), self,
        ), page)
        window = self._properties_windows.window("sut")
        if window is not None and not getattr(window, "route_pick_wired", False):
            window.scenario_route_form.pick_on_map_requested.connect(self._on_pick_scenario_route)
            window.route_pick_wired = True

    def _apply_scenario_info(self, info: ScenarioInfo) -> None:
        """Scenario or SUT Properties Basic Apply. The new start time and
        start position are used at the next start or Reset to Start."""
        self._scenario_info = info
        self._note_sut_aircraft(info.sut_aircraft)
        self._set_scenario_modified(True)
        self._refresh_scenario_route_map()

    # -- FlightGear launch/stop -------------------------------------------------

    def _refresh_available_aircraft(self) -> None:
        """Re-scans FG_ROOT/the custom aircraft folder for *-set.xml files
        and repopulates the launcher panel's picker - called on startup and
        whenever either path changes (see the wiring above). Preserves
        whatever's currently selected in the combo (falls back to the
        persisted setting only the very first time, before the combo has
        ever been populated) rather than resetting to blank on every scan."""
        fg_root = self._flightgear_launcher_panel.fg_root_path()
        custom_dir = self._flightgear_launcher_panel.custom_aircraft_dir()
        aircraft_ids = discover_aircraft(fg_root, custom_dir)
        selected = self._flightgear_launcher_panel.aircraft() or self._settings_store.get_aircraft_id()
        self._flightgear_launcher_panel.set_available_aircraft(aircraft_ids, selected)
        self._sut_signature_form.set_sut_rcs_preset(self._settings_store.get_sut_rcs_preset_id())
        self._sut_signature_form.set_sut_eoir_signature(self._settings_store.get_sut_eoir_signature_preset_id())

    def _on_flightgear_launch_requested(self) -> None:
        fgfs_path = self._flightgear_launcher_panel.fgfs_path()
        fg_root = self._flightgear_launcher_panel.fg_root_path()
        terrasync_dir = self._flightgear_launcher_panel.terrasync_dir_path()
        location = self._launch_location()
        airport = location["airport"]
        aircraft = self._flightgear_launcher_panel.aircraft()
        aircraft_dir = self._flightgear_launcher_panel.custom_aircraft_dir()
        if not fgfs_path or not fg_root:
            QMessageBox.warning(
                self, "Launch FlightGear", "Set fgfs.exe and the FG_ROOT data folder first (in Tools > FlightGear Settings...)."
            )
            return
        # Same checks scripts\Launch-FlightGear-India.ps1 does (Test-Path)
        # before launching - fails fast with a specific message instead of
        # a generic QProcess "FailedToStart" once launch() is already
        # under way.
        if not Path(fgfs_path).is_file():
            QMessageBox.warning(self, "Launch FlightGear", f"fgfs.exe not found at:\n{fgfs_path}")
            return
        if not Path(fg_root).is_dir():
            QMessageBox.warning(self, "Launch FlightGear", f"FG_ROOT data folder not found at:\n{fg_root}")
            return
        # FlightGear silently starts at KSFO for an airport code it doesn't
        # know (its 2024.1 database has no VOBL, for one), so ask first. An
        # in-air start point names no airport.
        if airport and airport_known(fg_root, airport) is False:
            answer = QMessageBox.question(
                self, "Launch FlightGear",
                f"FlightGear's airport database has no airport '{airport}', so FlightGear would start at "
                "KSFO (San Francisco) instead.\n\nFor Bengaluru use VOBG (HAL). Launch anyway?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        if terrasync_dir:
            try:
                Path(terrasync_dir).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                QMessageBox.critical(self, "Launch FlightGear", f"Could not create TerraSync folder {terrasync_dir}:\n{exc}")
                return
        chase_view_config_path = ""
        if self._settings_store.get_emitter_chase_view_enabled():
            chase_view_config_path = str(Path(__file__).resolve().parent.parent / "protocol" / "flightcore_emitter_view.xml")
        auto_start_engine = self._flightgear_launcher_panel.auto_start_engine_enabled()
        # Consumed (and cleared) by _on_autopilot_connected once the next
        # connection comes up - see _ENGINE_RUNNING_CHECK_PATH's own comment.
        self._pending_engine_start_check = auto_start_engine
        self._launched_aircraft_id = aircraft
        self._flightgear_launcher.launch(
            fgfs_path, fg_root, airport, terrasync_dir, DEFAULT_SETTINGS, aircraft, aircraft_dir,
            **{key: value for key, value in location.items() if key != "airport"},
            emitter_chase_view_config_path=chase_view_config_path,
            auto_start_engine=auto_start_engine,
            emitter_feed_enabled=self._settings_store.get_emitter_feed_enabled(),
            offline_scenery=self._flightgear_launcher_panel.offline_scenery_enabled(),
        )

    def _on_flightgear_render_window_found(self, hwnd: int) -> None:
        """FlightGearLauncher.render_window_found - embeds FlightGear's
        render window into the FlightGear tab. If this window is still hidden
        (WelcomeWindow builds it hidden at startup and only shows it
        when a scenario is opened or Quick Fly is chosen), the embed is deferred instead:
        the HWND is stored in _pending_render_window_hwnd and showEvent
        embeds it once this window is shown. Until then FlightGear stays in
        its own top-level window, visible during setup."""
        if not self.isVisible():
            self._pending_render_window_hwnd = hwnd
            return
        self._embed_flightgear_render_window(hwnd)

    def _embed_flightgear_render_window(self, hwnd: int) -> None:
        # Embedding never switches tabs. While the Map tab is up the
        # FlightGear tab stays hidden and the embedded window is not
        # activated; the tab switch activates it and the container's
        # resizeEvent sizes it.
        self._flightgear_view_container.set_render_window(hwnd)

    def _embed_pending_render_window(self) -> None:
        """Runs the embed _on_flightgear_render_window_found deferred, if
        one is still pending. Queued by showEvent with a zero-delay timer,
        so it runs after the show has finished. Re-reads the pending HWND
        at that point (rather than capturing it earlier), so a FlightGear
        stop in between (which clears it in _on_flightgear_status_changed)
        cancels the embed."""
        hwnd = self._pending_render_window_hwnd
        if hwnd is None or not self.isVisible():
            return  # nothing pending, or hidden again - the next showEvent retries
        self._pending_render_window_hwnd = None
        self._embed_flightgear_render_window(hwnd)

    def showEvent(self, event) -> None:
        """On the first show, applies the saved dock layout (see
        _build_workspace). On every show, re-shows the floating docks that
        hideEvent hid with the window."""
        if not self._workspace_state_restored:
            self._workspace_state_restored = True
            self._restore_workspace_state()
        super().showEvent(event)
        for dock in self._docks_hidden_with_window:
            dock.show()
        self._docks_hidden_with_window = []
        if self._pending_render_window_hwnd is not None:
            QTimer.singleShot(0, self._embed_pending_render_window)

    def hideEvent(self, event) -> None:
        """A floating dock is a separate top-level window, so hiding this
        window (Close Scenario back to Welcome) would leave it on screen.
        Hides every visible floating dock and remembers it for showEvent."""
        if not event.spontaneous():
            self._docks_hidden_with_window = [
                dock for dock in (*self._docks.values(), self._map_dock) if dock.isFloating() and dock.isVisible()
            ]
            for dock in self._docks_hidden_with_window:
                dock.hide()
        super().hideEvent(event)

    def _on_flightgear_status_changed(self, status: str) -> None:
        if status not in ("Running", "Starting"):
            self._flightgear_view_container.clear()
            # A render window found before this window was shown (see
            # _on_flightgear_render_window_found) belongs to a FlightGear
            # process that has now stopped - nothing left to embed.
            self._pending_render_window_hwnd = None
        # The placeholder's Launch button, Tools > Stop FlightGear and the
        # status-bar label all follow the same status_changed signal that
        # FlightGearLauncherPanel's own label shows.
        running_or_starting = status in ("Running", "Starting")
        self._flightgear_view_container.set_launch_enabled(not running_or_starting)
        self._stop_flightgear_action.setEnabled(running_or_starting)
        self._flightgear_dock.setWindowTitle("FlightGear (running)" if running_or_starting else "FlightGear")
        self._stop_flightgear_action.setToolTip(
            "Stop FlightGear" if running_or_starting else "Stop FlightGear - FlightGear isn't running"
        )
        self._fg_status_label.setText(f"FlightGear: {status}")

    def _set_active_target(
        self,
        lat: float,
        lon: float,
        name: str,
        marker_id: int | None = None,
        altitude_ft: float | None = None,
        speed_kt: float | None = None,
    ) -> None:
        """Sets the target the Navigation panel tracks progress toward -
        and actually the target the aircraft flies toward: engages Heading
        Bug mode here with an initial bearing (same set_axis_mode/
        engage_kap140_heading call AutopilotPanel's own "Apply" button
        makes - see _on_heading_apply), then _on_sample keeps nudging the
        heading bug toward the live bearing every ~1s as the aircraft
        (and, for a queued route, the target itself) moves - the same
        dead-reckoning "pursue a moving bearing" pattern already used for
        airborne emitters chasing their own route waypoints, applied here
        to the real aircraft's own autopilot instead.

        marker_id is the target's own map marker, if it has one (a Route
        Manager airport destination doesn't) - lets
        _on_marker_remove_requested recognize when the marker being
        removed is the one currently active and clear it, instead of
        leaving a stale target line/state pointing at a marker that no
        longer exists.

        altitude_ft/speed_kt (session 70, from WaypointTargetDialog): an
        explicit per-waypoint target, applied via Altitude Hold/Speed Hold
        REGARDLESS of whether the aircraft is already flying - unlike the
        stationary-only fallback below, the whole point of asking for
        these is commanding a real climb/descent/speed change en route to
        this specific waypoint. None (the default, every other caller -
        Route Manager airport destinations, the reconnect resync) keeps
        the original behavior untouched.

        Heading Bug alone commands roll only - it never touches throttle
        or elevator, so a stationary aircraft correctly never goes
        anywhere no matter how correct the heading math is. When no
        explicit altitude_ft/speed_kt was given, Speed Hold/Altitude Hold
        are only engaged, at the same generic defaults the Patterns panel
        itself defaults to, when the aircraft is genuinely stationary/
        taxiing - mirroring the same stationary-speed gate used for SUT
        patterns. An aircraft already flying somewhere then keeps its own
        real speed/altitude entirely untouched; only its heading changes.

        Also gated the same way _on_sample's own recurring heading push
        is: this method's own one-time initial engage needs the same
        safety gate, since without it this call site could immediately
        bank a grounded/too-low aircraft the instant a waypoint is set,
        the same hazard the recurring push guards against elsewhere.
        Actively disengages (not just skips) when unsafe, for the same
        reason the recurring push does: a stale prior engagement left
        armed would keep fighting for a bank on its own even without a new
        push."""
        # Mutual exclusivity with a SUT pattern - see self._sut_pattern's
        # own comment for why these two guidance mechanisms must never
        # both be trying to steer the heading bug at once.
        self._on_clear_sut_pattern()
        self._active_target = (lat, lon, name, marker_id)
        self._target_arrived_notified = False
        self._map_panel.map_view.set_active_target(lat, lon, name)
        self._navigation_panel.set_target(name)
        if self._autopilot is not None and self._last_aircraft_position is not None:
            bearing = initial_bearing_deg(*self._last_aircraft_position, lat, lon)
            safe_to_steer = (
                self._last_aircraft_on_ground is False
                and self._last_aircraft_agl_ft is not None
                and self._last_aircraft_agl_ft >= _SUT_PATTERN_SAFE_AGL_FT
            )
            if safe_to_steer:
                self._engage_fly_to_heading(bearing)
                self._flyto_heading_disengaged_for_ground = False
            else:
                self._autopilot.set_axis_mode(HEADING_LOCK_PATH, "", None, None)
                self._autopilot_panel.set_mode_selection(HEADING_LOCK_PATH, "Off", 0.0)
                self._flyto_heading_disengaged_for_ground = True
            if altitude_ft is not None or speed_kt is not None:
                if speed_kt is not None:
                    speed_mode_value, speed_target_path = SPEED_MODES["Speed (Throttle)"]
                    self._autopilot.set_axis_mode(SPEED_LOCK_PATH, speed_mode_value, speed_target_path, speed_kt)
                    self._autopilot_panel.set_mode_selection(SPEED_LOCK_PATH, "Speed (Throttle)", speed_kt)
                if altitude_ft is not None:
                    altitude_mode_value, altitude_target_path = ALTITUDE_MODES["Altitude Hold"]
                    self._autopilot.set_axis_mode(ALTITUDE_LOCK_PATH, altitude_mode_value, altitude_target_path, altitude_ft)
                    self._autopilot.engage_kap140_altitude(altitude_ft)
                    self._autopilot_panel.set_mode_selection(ALTITUDE_LOCK_PATH, "Altitude Hold", altitude_ft)
                self.statusBar().showMessage(
                    f"{name}: flying at {fmt(speed_kt, 'speed', 'kt')} / {fmt(altitude_ft, 'altitude', 'ft')}"
                    if speed_kt is not None and altitude_ft is not None
                    else f"{name}: target altitude/speed set",
                    8000,
                )
            else:
                current_groundspeed_kt = self._last_aircraft_groundspeed_kt
                if current_groundspeed_kt is None or current_groundspeed_kt < _SUT_PATTERN_STATIONARY_SPEED_KT:
                    speed_mode_value, speed_target_path = SPEED_MODES["Speed (Throttle)"]
                    self._autopilot.set_axis_mode(SPEED_LOCK_PATH, speed_mode_value, speed_target_path, DEFAULT_PATTERN_SPEED_KT)
                    self._autopilot_panel.set_mode_selection(SPEED_LOCK_PATH, "Speed (Throttle)", DEFAULT_PATTERN_SPEED_KT)
                    altitude_mode_value, altitude_target_path = ALTITUDE_MODES["Altitude Hold"]
                    self._autopilot.set_axis_mode(ALTITUDE_LOCK_PATH, altitude_mode_value, altitude_target_path, DEFAULT_PATTERN_ALTITUDE_FT)
                    self._autopilot.engage_kap140_altitude(DEFAULT_PATTERN_ALTITUDE_FT)
                    self._autopilot_panel.set_mode_selection(ALTITUDE_LOCK_PATH, "Altitude Hold", DEFAULT_PATTERN_ALTITUDE_FT)
                    self.statusBar().showMessage(
                        f"{name}: also engaging Speed Hold ({fmt(DEFAULT_PATTERN_SPEED_KT, 'speed', 'kt')}) and "
                        f"Altitude Hold ({fmt(DEFAULT_PATTERN_ALTITUDE_FT, 'altitude', 'ft')}) to get the stationary "
                        "aircraft moving",
                        8000,
                    )

    def _engage_fly_to_heading(self, bearing_deg: float) -> None:
        """Heading Bug mode is what actually makes a generic-autopilot
        aircraft turn - see HEADING_MODES in controller.py. Also attempts
        the KAP 140-specific engage sequence unconditionally (harmless on
        aircraft without one - see _on_heading_apply's identical comment),
        since the c172p's KAP 140 overlay may not read the generic lock at
        all.

        This is the single choke point every Heading Bug engagement
        already goes through (plain Fly-To, the waypoint queue, and every
        SUT pattern - see _update_sut_pattern_guidance), so syncing the
        Autopilot tab's own Heading row here covers all of them in one
        place: the dropdown shows "Heading Bug" and the target value
        whenever any of those engage it, instead of silently commanding
        FlightGear while the tab's own controls keep showing whatever a
        human last left them at (often "Off"), which would otherwise
        leave the Autopilot tab looking out of sync with what's actually
        flying the aircraft."""
        mode_value = HEADING_MODES["Heading Bug"][0]
        self._autopilot.set_axis_mode(HEADING_LOCK_PATH, mode_value, HEADING_BUG_PATH, bearing_deg)
        self._autopilot.engage_kap140_heading(bearing_deg)
        self._last_heading_bug_push_time = time.monotonic()
        self._autopilot_panel.set_mode_selection(HEADING_LOCK_PATH, "Heading Bug", bearing_deg)

    def _on_clear_target(self) -> None:
        self._active_target = None
        self._waypoint_queue = []
        self._map_panel.map_view.clear_active_target()
        self._navigation_panel.clear()
        # Mutual exclusivity with a SUT pattern - the general "Clear
        # Target" button must also stop a pattern the SUT is flying, not
        # just leave it silently fighting whatever the user actually meant
        # by clicking Clear - see self._sut_pattern's own comment.
        self._on_clear_sut_pattern()

    def _lookup_airport_coords(self, icao: str) -> tuple[float, float] | None:
        icao = icao.strip().upper()
        if not icao:
            return None
        for marker in self._marker_store.load_all():
            if marker.kind is MarkerKind.AIRPORT and marker.name.split(" ", 1)[0].upper() == icao:
                return marker.lat, marker.lon
        for marker in self._major_airports:
            if marker.name.split(" ", 1)[0].upper() == icao:
                return marker.lat, marker.lon
        return None

    # -- map background --------------------------------------------------------

    def _load_persisted_background(self) -> None:
        background = self._background_store.load()
        if background is not None:
            if self._map_panel.load_background(background):
                return
            # The persisted image is gone/unreadable (e.g. moved or
            # deleted since it was loaded) - clear the stale record and
            # fall through to the tile-cache/India-image auto-detect below
            # instead of leaving the map blank for this run.
            self._background_store.clear()
        self._apply_default_map_background()

    def _apply_default_map_background(self) -> None:
        """Picks whatever real map source is actually available, in
        priority order, with no user-chosen custom image in the way -
        shared by _load_persisted_background() (startup) and
        _on_background_changed(None) (the map's own "Clear Map" button).

        Clearing the map must do more than just reset a custom
        single-image background: since a real tile cache is normally
        what's actually rendering, "Clear Map" also needs to restore
        whichever tile cache(s) it had overridden, or the map would be
        left blank instead of them reappearing. Re-running this same
        auto-detect after any clear puts the map back in its natural
        default state (whichever of the three basemap layers - satellite/
        standard/terrain - have actually been fetched, each wired
        independently so MapPanel's layer buttons work regardless of
        which ones were, else the bundled India image if NONE of the
        three have, else genuinely blank if nothing has ever been
        fetched)."""
        # Prefer the real-world tile caches (scripts/fetch_map_tiles.py)
        # over the old bundled India image wherever they've been fetched,
        # since that's real high-resolution imagery covering wherever it
        # was fetched for, not just India. Each layer is independent -
        # a machine that only ever ran --layer terrain still gets a
        # working Terrain button even with no satellite/standard tiles.
        any_tile_layer = False
        if _dir_has_content(DEFAULT_TILE_CACHE_DIR):
            self._map_panel.set_layer_tile_cache_dir("satellite", str(DEFAULT_TILE_CACHE_DIR))
            any_tile_layer = True
            # Overlay is optional - only set when it actually has content,
            # so an unfetched label cache just means unlabeled imagery
            # rather than a dir full of misses being checked every tile.
            if _dir_has_content(DEFAULT_LABEL_TILE_CACHE_DIR):
                self._map_panel.set_label_tile_cache_dir(str(DEFAULT_LABEL_TILE_CACHE_DIR))
        else:
            self._map_panel.set_layer_tile_cache_dir("satellite", None)
            self._map_panel.set_label_tile_cache_dir(None)

        if _dir_has_content(DEFAULT_STANDARD_TILE_CACHE_DIR):
            self._map_panel.set_layer_tile_cache_dir("standard", str(DEFAULT_STANDARD_TILE_CACHE_DIR))
            any_tile_layer = True
        else:
            self._map_panel.set_layer_tile_cache_dir("standard", None)

        if _dir_has_content(DEFAULT_TERRAIN_TILE_CACHE_DIR):
            self._map_panel.set_layer_tile_cache_dir("terrain", str(DEFAULT_TERRAIN_TILE_CACHE_DIR))
            any_tile_layer = True
        else:
            self._map_panel.set_layer_tile_cache_dir("terrain", None)

        if any_tile_layer:
            return

        # Falls back to the older bundled India satellite image if
        # scripts/fetch_india_map.py has been run instead and NONE of the
        # three tile layers above have ever been fetched. Both scripts
        # need internet; the app itself never does - it only reads
        # whichever local file(s) those scripts produced, if any.
        if DEFAULT_INDIA_MAP_PATH.exists():
            self._map_panel.load_background(MapBackground(image_path=str(DEFAULT_INDIA_MAP_PATH), **INDIA_BOUNDS))

    def _on_background_changed(self, background: MapBackground | None) -> None:
        if background is None:
            self._background_store.clear()
            self._apply_default_map_background()
        else:
            self._background_store.save(background)
        self._set_scenario_modified(True)

    def _build_scenario_data(self) -> dict:
        """Collects the live map into a scenario file dict: every emitter
        (with its route intent), the SUT's last known state, the map
        background and, when a scenario is open, its meta block (name,
        folder, start/stop times, start position, SUT aircraft)."""
        emitters = []
        for marker in self._marker_store.load_all():
            # Waypoint/destination/airport markers are map-only navigation
            # state, not emitters - never meant to round-trip through a
            # scenario file (scenario.py's _VALID_KINDS only accepts the
            # four emitter kinds, so saving one here would just make the
            # file unloadable).
            if not marker.kind.is_emitter:
                continue
            route = None
            lat, lon = marker.lat, marker.lon
            if marker.kind is MarkerKind.EMITTER_AIRBORNE and marker.id is not None:
                state = self._airborne_emitter_state.get(marker.id)
                if state is not None:
                    route = route_intent_from_state(state)
                    if route is not None and route["mode"] == "waypoints":
                        # marker.lat/lon is wherever this emitter happens to
                        # be RIGHT NOW (persisted periodically mid-flight),
                        # not the fixed point its route's legs are actually
                        # flown relative to - using it here would reshape
                        # the route a little more each time it's saved and
                        # reloaded. path_start_lat/lon is that real anchor
                        # (see _on_airborne_route_start's own docstring).
                        lat = state.get("path_start_lat", marker.lat)
                        lon = state.get("path_start_lon", marker.lon)
            emitters.append({
                "kind": marker.kind.value, "name": marker.name, "lat": lat, "lon": lon,
                "range_km": marker.range_km, "mast_height_agl_m": marker.mast_height_agl_m,
                # facing_deg is the platform's own heading (plan ruling 16);
                # its radars and sensors are the "attachments" list. save_id
                # lets the loader re-point sensor targets at the new ids.
                "facing_deg": marker.facing_deg,
                "attachments": [attachment_to_dict(a) for a in self._attachments_by_owner.get(marker.id, [])],
                "save_id": marker.id,
                "route": route,
            })
            # The description is written only when there is one, so files
            # without notes look exactly as before.
            if marker.description:
                emitters[-1]["description"] = marker.description
            if marker.viewshed is not None:
                emitters[-1]["viewshed"] = marker.viewshed
            # Schema 6: written only when set, like the description.
            if marker.planned_route is not None and marker.kind is MarkerKind.EMITTER_AIRBORNE:
                emitters[-1]["planned_route"] = planned_route_to_dict(marker.planned_route)
            if marker.altitude_msl_m is not None:
                emitters[-1]["altitude_msl_m"] = marker.altitude_msl_m
            # Schema 7: written only when the object has graphics settings.
            if marker.graphics is not None:
                emitters[-1]["graphics"] = graphics_to_dict(marker.graphics)

        sut = None
        if self._last_aircraft_position is not None:
            lat, lon = self._last_aircraft_position
            sut = {
                "lat": lat, "lon": lon,
                "altitude_ft": self._last_aircraft_altitude_ft or 0.0,
                "heading_deg": self._last_aircraft_heading_deg or 0.0,
                "speed_kt": self._last_aircraft_groundspeed_kt or 0.0,
                "teleport": True,
            }

        background_row = self._background_store.load()
        background = None
        if background_row is not None:
            background = {
                "image_path": background_row.image_path, "min_lat": background_row.min_lat,
                "max_lat": background_row.max_lat, "min_lon": background_row.min_lon, "max_lon": background_row.max_lon,
            }

        info = self._scenario_info
        name = info.name if info is not None else "Untitled"
        meta = scenario_meta_dict(info) if info is not None else None
        sut_attachments = [attachment_to_dict(a) for a in self._attachments_by_owner.get(None, [])]
        return build_scenario_dict(name, emitters, sut, background, meta=meta, sut_attachments=sut_attachments,
                                   terrain_edits=self._terrain.scenario_edits())

    def _read_valid_scenario(self, path: str) -> dict | None:
        """Reads and validates a scenario file before anything on the live
        map is touched. Shows the failure and returns None if the file
        can't be read, fails validation or has a pattern route whose
        geometry is rejected; otherwise returns the scenario dict."""
        try:
            data = load_scenario_file(path)
        except (OSError, json.JSONDecodeError) as exc:
            QMessageBox.critical(self, "Load Scenario failed", f"Could not read {path}:\n{exc}")
            return None

        errors = validate_scenario_dict(data)
        # Belt-and-suspenders on top of validate_scenario_dict's own
        # per-field checks: dry-run the REAL geometry functions
        # (_pattern_waypoints/_pattern_flight_path) for every pattern-mode
        # route, still entirely before any live-map mutation. This can
        # never drift out of sync with whatever keys those functions
        # actually need, unlike hand-duplicating a per-pattern-kind key
        # list here - an unknown pattern_kind (caught above too, but kept
        # here as well in case a future pattern kind is added to one side
        # and not the other) or a kind-specific key missing from params
        # (e.g. "spiral", or a circle missing diameter_km) would otherwise
        # KeyError deep inside the mutation loop below, after some markers
        # have already been wiped - exactly the half-wiped-blank-map
        # failure this whole validation layer exists to prevent.
        if isinstance(data, dict):
            for index, emitter in enumerate(data.get("emitters") or []):
                if not isinstance(emitter, dict):
                    continue
                route = emitter.get("route")
                if isinstance(route, dict) and route.get("mode") == "pattern":
                    try:
                        _pattern_waypoints(route.get("pattern_kind"), route.get("params") or {})
                        _pattern_flight_path(route.get("pattern_kind"), route.get("params") or {})
                    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as exc:
                        errors.append(f"emitters[{index}].route: pattern geometry rejected it ({exc!r})")
        if errors:
            QMessageBox.critical(self, "Load Scenario failed", "This scenario file is invalid:\n\n" + "\n".join(errors))
            return None
        return data

    def _clear_scenario_objects(self) -> None:
        """Tears down every scenario object on the live map: each marker
        through the real live-removal path, any running SUT pattern or
        Fly-To target, then the stored markers. The map background is a
        map setting, not scenario content, so it is left alone.

        Called before a scenario is created, opened, or closed. Also closes
        every open Properties window (discarding unapplied edits, like
        Cancel), since the objects they edit are about to disappear.

        It also leaves replay mode (a loaded recording belongs to the old
        scenario), stops and zeroes the Coverage FoM and Chains totals, and
        disarms any armed map click, so none of them carries over into the
        next scenario."""
        # Replay Stop stops the replay timer, parks the replay ghosts, clears
        # the replay overlay from the map and puts the toolbar back in live
        # mode, so the next scenario starts with its own live clock.
        if self._animation_toolbar.mode() == "replay":
            self._on_replay_stop_requested()
        self._coverage_tracker.stop()
        self._on_coverage_reset_requested()
        self._map_panel.map_view.disarm_all()
        self._properties_windows.close_all()
        self._scenario_start_armed = False
        self._animation_toolbar.set_start_scenario_visible(False)
        self._map_panel.map_view.set_scenario_route(None, [], False)
        self._terrain.set_scenario_edits([])  # the old scenario's terrain edits go with it
        self._close_link_budget()
        # A proper live teardown of every existing marker first - NOT just the bare
        # DB wipe startup's own self._marker_store.remove_all() does.
        # remove_all() only deletes rows; it never touches
        # _airborne_emitter_state/_airborne_slot_to_marker_id, the
        # emitter identity registry, FlightGear slots, map trails,
        # pattern previews, 3D entities, LOS access lines, or open
        # control dialogs, and never logs a "stopped" pattern-event
        # row for a tagged pattern - loading a second scenario into a
        # non-fresh window would otherwise leave every previous
        # airborne emitter behind as an invisible "ghost" still flying
        # and still driving a FlightGear slot. _on_marker_remove_
        # requested is the real live teardown path for one marker (see
        # its own docstring for the full list above) - driving it here
        # for every marker is the same "remove everything, one at a
        # time" a user clicking Remove on each marker by hand would
        # produce.
        for marker in self._marker_store.load_all():
            self._on_marker_remove_requested(marker.id)
        # Also stops a running SUT pattern/Fly-To target - not tied to
        # any single emitter marker, so untouched by the loop above.
        self._on_clear_target()
        self._marker_store.remove_all()  # harmless backstop in case anything above was missed
        self._reload_attachments()
        # The copied attachment belongs to the old scenario's session.
        self._attachment_clipboard = None
        self._attachment_clipboard_antenna = None
        self._attachment_clipboard_mask = None
        self._object_browser_panel.set_paste_enabled(False)
        # Nothing of the old scenario stays selected.
        self._on_object_selection_cleared()
        self._object_browser_panel.set_selected_marker(None)
        # The old scenario's detection bars don't carry over.
        self._timeline_model.clear()
        # Nor does sweep memory (ids may be reused) or the once-only
        # dangling-link log record.
        self._sweep_tracker.clear()
        self._logged_dangling_link_ids.clear()
        # And no comm link results or lines of the old scenario.
        self._clear_comm_links()

    def _populate_scenario(self, data: dict) -> bool:
        """Creates a validated scenario's emitters (routes and patterns
        included) and its map background on the live map. The SUT is not
        placed here: _apply_scenario_start places it for every scenario,
        old files included. Returns False after showing a message if
        anything still failed part-way. The scenario's terrain edits (version
        5; none in older files) go to the terrain controller first."""
        # Only version 5 files carry edits; a stray key in an older file is ignored.
        self._terrain.set_scenario_edits(data.get("terrain_edits", []) if data.get("schema_version", 0) >= 5 else [])
        try:
            # Saved platform id -> the id the reloaded platform got, so
            # sensor targets can be re-pointed once every platform exists.
            new_ids_by_save_id: dict[int, int] = {}
            for emitter in data["emitters"]:
                kind = MarkerKind(emitter["kind"])
                route = emitter.get("route")
                attachment_dicts = emitter_attachment_dicts(emitter)
                description = emitter.get("description") or ""

                # A "pattern" route is reconstructed by _on_pattern_start_requested
                # alone, the SAME entry point a live "Fly Pattern Here" uses -
                # it creates its OWN marker (name "<Kind> Pattern", position at
                # the pattern's own start point, computed from route["params"]),
                # not one placed at this emitter's saved lat/lon. Calling
                # _on_emitter_added here too would create a stray SECOND marker
                # for the same scenario entry. The fields the user can edit
                # on that marker afterwards (its Properties window's
                # Definition and Range pages: name, range ring, mast height;
                # Description; the viewshed) are saved with the entry, so
                # they are written onto the new marker here; attachments
                # are stored the same way as for any other emitter.
                if route is not None and route["mode"] == "pattern":
                    self._on_pattern_start_requested(route["pattern_kind"], route["params"])
                    marker_id = self._marker_store.load_all()[-1].id
                    self._store_loaded_attachments(marker_id, attachment_dicts, emitter, new_ids_by_save_id)
                    self._marker_store.update_fields(
                        marker_id, name=emitter["name"], range_km=emitter.get("range_km"),
                        mast_height_agl_m=emitter.get("mast_height_agl_m"),
                    )
                    if description:
                        self._marker_store.update_fields(marker_id, description=description)
                    if emitter.get("viewshed") is not None:
                        self._marker_store.update_fields(marker_id, viewshed=emitter["viewshed"])
                    self._store_loaded_position_and_plan(marker_id, emitter)
                    # Shows the restored name and range ring on the map and in the Object Browser.
                    self._refresh_markers()
                    continue

                # No presets are passed: the entry's attachments are stored
                # below instead. facing_deg only sets the platform heading.
                marker_id = self._on_emitter_added(
                    emitter["lat"], emitter["lon"], kind, emitter["name"],
                    emitter.get("range_km"), emitter.get("mast_height_agl_m"),
                    None, None, emitter.get("facing_deg"), None, None,
                )
                self._store_loaded_attachments(marker_id, attachment_dicts, emitter, new_ids_by_save_id)
                if description and marker_id is not None:
                    self._marker_store.update_fields(marker_id, description=description)
                if emitter.get("viewshed") is not None and marker_id is not None:
                    self._marker_store.update_fields(marker_id, viewshed=emitter["viewshed"])
                if marker_id is not None:
                    self._store_loaded_position_and_plan(marker_id, emitter)

                if route is None or kind is not MarkerKind.EMITTER_AIRBORNE:
                    continue
                if marker_id is None:
                    continue
                if route["mode"] == "waypoints":
                    # _on_emitter_added just registered this marker at
                    # _on_emitter_added's own hardcoded 3000ft default
                    # (_register_airborne_emitter's call site) - overwrite
                    # it directly with the real saved altitude BEFORE the
                    # route starts. Direct assignment, not _on_airborne_
                    # emitter_edited's gradual climb/descent ramp: there's
                    # no real "previous altitude" to realistically climb
                    # from on a freshly-reconstructed emitter, so a fake
                    # ramp from the arbitrary 3000ft default that was never
                    # actually real would be less correct than just
                    # setting it instantly.
                    if marker_id in self._airborne_emitter_state:
                        self._airborne_emitter_state[marker_id]["altitude_ft"] = route["altitude_ft"]
                        self._airborne_emitter_state[marker_id]["target_altitude_ft"] = route["altitude_ft"]
                    points = [tuple(p) for p in route["points"]]
                    self._on_airborne_route_set(marker_id, points, route["repeat"], route["speed_kt"])
                    self._on_airborne_route_start(marker_id)

            # Version 1 files have no "sut_attachments", so the SUT's own
            # attachments are left alone (plan ruling 11).
            if "sut_attachments" in data:
                self._marker_store.replace_attachments(None, [attachment_from_dict(d) for d in data["sut_attachments"]])
            self._remap_sensor_targets(new_ids_by_save_id)
            self._repair_dangling_links()
            self._reload_attachments()

            background = data.get("background")
            if background is not None:
                bounds = {k: background[k] for k in ("min_lat", "max_lat", "min_lon", "max_lon")}
                try:
                    self._map_panel.map_view.set_background_image(background["image_path"], bounds)
                    self._background_store.save(MapBackground(image_path=background["image_path"], **bounds))
                except ValueError as exc:
                    QMessageBox.warning(self, "Scenario loaded with a warning", f"Could not load the scenario's background image:\n{exc}")
        except Exception as exc:
            # Last-resort defense-in-depth backstop, not a replacement for
            # the dry-run validation above - if anything still slips
            # through once mutation has already started, say so plainly
            # rather than leaving a silent half-loaded map with no
            # explanation.
            QMessageBox.critical(self, "Load Scenario failed", f"Scenario only partially loaded: {exc}")
            return False

        return True

    def _store_loaded_attachments(
        self, marker_id: int | None, attachment_dicts: list[dict], emitter: dict, new_ids_by_save_id: dict[int, int],
    ) -> None:
        """Saves one loaded scenario entry's attachments on its new marker and
        records which new id replaces the entry's saved "save_id"."""
        if marker_id is None:
            return
        self._marker_store.replace_attachments(marker_id, [attachment_from_dict(d) for d in attachment_dicts])
        if isinstance(emitter.get("save_id"), int):
            new_ids_by_save_id[emitter["save_id"]] = marker_id

    def _remap_sensor_targets(self, new_ids_by_save_id: dict[int, int]) -> None:
        """After a scenario load, points every sensor's "marker:<id>" target
        at the reloaded platform's new id (scenario files remember each
        platform's id at save time as "save_id"; ruling 15). A reference
        to an id the file didn't contain (every reference after a version
        1 load, which has no save_id) depends on the owner: a platform's
        sensor becomes "sut"; a sensor on the SUT is re-aimed by
        _aim_sut_sensor_at_first_platform (the first platform, or fixed
        straight ahead with none), because "sut" would aim the SUT at
        itself. A SUT sensor that isn't targeted is only re-aimed when
        there is a platform, so its own fixed or spinning pointing is
        never reset. Antenna track targets (an Antenna's own, or a radar's
        embedded antenna) are remapped the same way, with
        _aim_sut_antenna_at_first_platform for the SUT's. A receiver's
        link_from owner is remapped the same way; an id the file didn't
        contain becomes "marker:0". Writes only the
        attachments that changed."""
        platform_ids = [marker.id for marker in self._marker_store.load_all() if marker.kind.is_emitter]
        for attachment in self._marker_store.load_attachments():
            before = attachment_to_dict(attachment)
            if attachment.type is AttachmentType.SENSOR:
                sensor = attachment.sensor
                old_id = target_marker_id(sensor.target_ref)
                if old_id is not None:
                    new_id = new_ids_by_save_id.get(old_id)
                    if new_id is not None:
                        sensor.target_ref = f"marker:{new_id}"
                    elif attachment.owner_marker_id is not None:
                        sensor.target_ref = TARGET_SUT
                    elif sensor.pointing == POINT_TARGETED or platform_ids:
                        self._aim_sut_sensor_at_first_platform(sensor, platform_ids)
            for antenna in self._antennas_in(attachment):
                old_id = target_marker_id(antenna.target_ref)
                if old_id is None:
                    continue
                new_id = new_ids_by_save_id.get(old_id)
                if new_id is not None:
                    antenna.target_ref = f"marker:{new_id}"
                elif attachment.owner_marker_id is not None:
                    antenna.target_ref = TARGET_SUT
                else:
                    self._aim_sut_antenna_at_first_platform(antenna, platform_ids)
            # A receiver's link_from owner (spec 1.4, plan ruling 2):
            # "marker:<saved id>" becomes the reloaded platform's id; an id
            # the file didn't contain becomes "marker:0", which never
            # resolves (database ids start at 1), so the receiver shows "no
            # transmitter" instead of silently picking another one. "sut"
            # is left alone. A new dict is assigned, so `before` keeps the
            # old one to compare with.
            link = attachment.receiver.link_from if attachment.type is AttachmentType.RECEIVER else None
            old_id = target_marker_id(link["owner"]) if link is not None else None
            if old_id is not None:
                attachment.receiver.link_from = {**link, "owner": f"marker:{new_ids_by_save_id.get(old_id, 0)}"}
            if attachment_to_dict(attachment) != before:
                self._marker_store.update_attachment(attachment)

    def _repair_dangling_links(self) -> None:
        """After a scenario load (plan ruling 15): every radar, transmitter or receiver whose
        antenna_link names no Antenna on its owner gets its type's default antenna
        embedded. The changed attachments are written in one transaction, and
        the status bar names them. A file saved by FlightCore never has a
        dangling link; a hand-edited one can."""
        stored = self._marker_store.load_attachments()
        antennas = {(a.owner_marker_id, a.name) for a in stored if a.type is AttachmentType.ANTENNA}
        repaired = []
        for attachment in stored:
            holder = antenna_settings_holder(attachment)
            if holder is not None and holder.antenna_link is not None and (
                attachment.owner_marker_id, holder.antenna_link
            ) not in antennas:
                holder.antenna, holder.antenna_link = self._embeddable_antenna(attachment, None), None
                repaired.append(attachment)
        if repaired:
            self._marker_store.update_attachments(repaired)
            names = ", ".join(f"'{a.name}'" for a in repaired)
            self.statusBar().showMessage(
                f"Linked antenna missing for {names}: the default antenna was embedded instead.", 10000,
            )

    # -- scenario lifecycle (Welcome window and File menu) ---------------------

    def _build_file_menu(self) -> None:
        """File menu (spec section 3). Its New/Open/Save actions are also
        placed on the scenario toolbar (Task 9)."""
        menu = self.menuBar().addMenu("&File")
        self._menus["file"] = menu
        self._new_scenario_action = menu.addAction(icon("new"), "&New Scenario...")
        self._new_scenario_action.setShortcut(QKeySequence.New)
        self._new_scenario_action.triggered.connect(self._on_new_scenario_action)
        self._open_scenario_action = menu.addAction(icon("open"), "&Open Scenario...")
        self._open_scenario_action.setShortcut(QKeySequence.Open)
        self._open_scenario_action.triggered.connect(self._on_open_scenario_action)
        self._recent_menu = menu.addMenu("Open &Recent")
        self._recent_menu.aboutToShow.connect(self._rebuild_recent_menu)
        menu.addSeparator()
        self._save_scenario_action = menu.addAction(icon("save"), "&Save")
        self._save_scenario_action.setShortcut(QKeySequence.Save)
        self._save_scenario_action.triggered.connect(self.save_scenario)
        self._save_scenario_as_action = menu.addAction("Save &As...")
        # QKeySequence.SaveAs has no binding on Windows, so the key is explicit.
        self._save_scenario_as_action.setShortcut(QKeySequence("Ctrl+Shift+S"))
        self._save_scenario_as_action.triggered.connect(self.save_scenario_as)
        self._close_scenario_action = menu.addAction("&Close Scenario")
        self._close_scenario_action.triggered.connect(self.close_scenario)
        menu.addSeparator()
        self._exit_action = menu.addAction(icon("exit"), "E&xit")
        self._exit_action.setShortcut(QKeySequence.Quit)
        self._exit_action.triggered.connect(self.close)

    def _rebuild_recent_menu(self) -> None:
        """Fills File > Open Recent from the stored list each time it opens.
        A file that no longer exists is shown disabled with "(missing)"."""
        self._recent_menu.clear()
        recent = self._settings_store.get_recent_scenarios()
        if not recent:
            self._recent_menu.addAction("(no recent scenarios)").setEnabled(False)
            return
        for path in recent:
            exists = os.path.exists(path)
            action = self._recent_menu.addAction(Path(path).stem + ("" if exists else "  (missing)"))
            action.setToolTip(path)
            action.setEnabled(exists)
            action.triggered.connect(lambda _checked=False, p=path: self._open_recent_path(p))

    def _open_recent_path(self, path: str) -> None:
        """File > Open Recent entry: offers to save unsaved changes, then
        opens the chosen scenario file."""
        if self._maybe_save_changes():
            self.open_scenario_file(path)

    def build_new_scenario_dialog(self) -> NewScenarioDialog:
        """The New Scenario wizard filled with this app's choices: the
        launcher's aircraft list and current aircraft, our airport list,
        the saved default airport and the scenarios/ folder. Shared by the
        Welcome window and File > New so both open the same dialog."""
        panel = self._flightgear_launcher_panel
        return NewScenarioDialog(
            panel.available_aircraft(), panel.aircraft(), airport_choices(),
            self._settings_store.get_default_airport(), str(SCENARIOS_DIR), self,
        )

    def _on_new_scenario_action(self) -> None:
        """File > New Scenario: offers to save unsaved changes, shows the
        New Scenario wizard and starts the scenario it describes."""
        if not self._maybe_save_changes():
            return
        dialog = self.build_new_scenario_dialog()
        if dialog.exec() == QDialog.Accepted:
            self.start_new_scenario(dialog.scenario_info())

    def _on_open_scenario_action(self) -> None:
        """File > Open Scenario: offers to save unsaved changes, asks for a
        scenario file in the scenarios folder and opens it."""
        if not self._maybe_save_changes():
            return
        path, _filter = QFileDialog.getOpenFileName(
            self, "Open Scenario", str(SCENARIOS_DIR), "FlightCore scenarios (*.json)"
        )
        if path:
            self.open_scenario_file(path)

    def start_new_scenario(self, info: ScenarioInfo) -> bool:
        """New Scenario wizard OK. Writes the new scenario file first, so it
        is on disk and in the recent list before the first Save and a
        failed write leaves the current scenario untouched (returns False
        with a message). Only then clears the current scenario and adopts
        info. Finally the SUT is put at the start position at the scenario
        start time, paused (_apply_scenario_start)."""
        path = info.file_path()
        try:
            os.makedirs(info.folder, exist_ok=True)
            save_scenario_file(path, build_scenario_dict(info.name, [], None, None, meta=scenario_meta_dict(info)))
        except OSError as exc:
            QMessageBox.critical(self, "Create Scenario failed", f"Could not write {path}:\n{exc}")
            return False
        self._clear_scenario_objects()
        self._scenario_info = info
        self._scenario_path = path
        self._settings_store.add_recent_scenario(self._scenario_path)
        self._note_sut_aircraft(info.sut_aircraft)
        self._set_scenario_modified(False)
        self._apply_scenario_start()
        return True

    def open_scenario_file(self, path: str) -> bool:
        """Opens a scenario file (new or old format). The current scenario
        is cleared only after the file has been read and validated, so a bad
        file leaves the workspace as it was."""
        data = self._read_valid_scenario(path)
        if data is None:
            return False
        self._clear_scenario_objects()
        self._scenario_info = scenario_info_from_dict(data, path)
        self._scenario_path = path
        if not self._populate_scenario(data):
            # A partly built map must never be saved over the good file, so
            # the scenario is dropped completely; _populate_scenario has
            # already shown the error. A workspace left showing with no
            # scenario would have dead menus and a map that still adds
            # emitters, so a visible workspace goes back to Welcome. Opened
            # from Welcome, the workspace is still hidden and Welcome stays.
            if self.isVisible():
                self._return_to_welcome()
            else:
                self._clear_scenario_objects()
                self._scenario_info = None
                self._scenario_path = None
                self._scenario_start_pending = False
                self._set_scenario_modified(False)
            return False
        self._settings_store.add_recent_scenario(path)
        self._note_sut_aircraft(self._scenario_info.sut_aircraft)
        self._set_scenario_modified(False)
        self._apply_scenario_start()
        self.statusBar().showMessage(f"Scenario opened from {path}", 5000)
        return True

    def start_quick_fly(self, start: StartPosition | None = None) -> None:
        """Quick Fly (Live Mode): an unnamed, unsaved scenario with only the
        SUT, and FlightGear unfrozen at once, like Live Mode before. start
        (the Quick Fly box's in-air start point) is where the SUT starts: a
        FlightGear launched after this starts there (_launch_location), and
        an already-connected one is moved there now. None keeps the SUT
        where it is."""
        self._clear_scenario_objects()
        now = datetime.now(timezone.utc).replace(microsecond=0)
        self._scenario_info = ScenarioInfo(
            name="Untitled", folder=str(SCENARIOS_DIR), start_utc=now, stop_utc=now + timedelta(hours=2),
            start_position=start if start is not None else StartPosition(),
        )
        if start is not None:
            self._map_panel.map_view.center_on(start.lat, start.lon)
            if self._autopilot is not None:
                self._autopilot.reposition_in_air(start.lat, start.lon, start.altitude_ft, start.heading_deg,
                                                  start.speed_kt)
        self._scenario_path = None
        self._scenario_start_pending = False
        self._set_scenario_modified(False)
        self._scenario_clock.set_utc(now)
        # FlightGear's clock may still carry the time warp of a scenario
        # flown before, which the 1 Hz GMT poll would then pull the toolbar
        # clock back to; setting it clears that warp. FlightGear shows local
        # noon (at_noon) while the toolbar clock shows the real time.
        if self._autopilot is not None:
            self._send_fg_clock(now, at_noon=True)
        # Quick Fly has no stop time.
        self._stop_time_enabled = False
        self._set_live_playing(True)

    def _note_sut_aircraft(self, aircraft_id: str) -> None:
        """Selects the scenario's SUT aircraft in the launcher (so the next
        launch flies it) and says so if the running FlightGear was launched
        with a different one."""
        if not aircraft_id:
            return
        self._flightgear_launcher_panel.set_selected_aircraft(aircraft_id)
        if (
            self._flightgear_launcher.is_running
            and self._launched_aircraft_id is not None
            and self._launched_aircraft_id != aircraft_id
        ):
            self.statusBar().showMessage(
                f"This scenario's SUT is {aircraft_id}, but FlightGear is flying {self._launched_aircraft_id} - "
                "stop and relaunch FlightGear to switch.",
                15000,
            )

    def _apply_scenario_start(self) -> None:
        """Puts the SUT at the scenario's start position and FlightGear's
        clock at local noon on the scenario's start date (the scenario
        clock itself gets the start time; see _send_fg_clock), paused
        (spec section 2). Runway
        starts use FlightGear's own runway placement
        (reposition_to_airport); airborne starts use the existing teleport
        (reposition_aircraft). A runway start with no airport (a saved
        Quick Fly scenario, or an old file) sends no reposition at all,
        so the SUT stays where it is. Without a FlightGear connection nothing is
        sent yet: _scenario_start_pending makes _on_autopilot_connected
        call this again once connected."""
        info = self._scenario_info
        if info is None:
            return
        position = info.start_position
        if position.lat is not None and position.lon is not None:
            self._map_panel.map_view.center_on(position.lat, position.lon)
        # A route run in progress (or a pattern) stops; the scenario sits
        # at its start until Start Scenario.
        self._on_clear_sut_pattern()
        self._scenario_start_armed = True
        # Planned emitters wait at their first waypoint until the start.
        self._plan_start_sim = None
        self._animation_toolbar.set_start_scenario_visible(True)
        self._refresh_scenario_route_map()
        self._scenario_clock.set_utc(info.start_utc)
        # An unsaved Quick Fly has no stop time.
        self._stop_time_enabled = self._scenario_path is not None
        self._stop_time_bar.hide()
        self._set_live_playing(False, send=False)
        if self._autopilot is None:
            self._scenario_start_pending = True
            return
        self._scenario_start_pending = False
        self._set_live_playing(False)
        if position.mode == "runway" and position.airport_icao:
            self._autopilot.reposition_to_airport(position.airport_icao, position.runway)
        elif position.lat is not None and position.lon is not None:
            self._autopilot.reposition_in_air(
                position.lat, position.lon, position.altitude_ft, self._start_heading_deg(info), position.speed_kt,
            )
        # FlightGear always starts at local noon; the scenario clock keeps
        # the scenario's start time (see _send_fg_clock).
        self._send_fg_clock(info.start_utc, at_noon=True)

    def _store_loaded_position_and_plan(self, marker_id: int, emitter: dict) -> None:
        """Scenario load (schema 6): stores an entry's planned route and
        fixed altitude on its new marker and builds the emitter's plan
        timeline. Older entries have neither, which stores nothing."""
        fields = {}
        if emitter.get("planned_route") is not None:
            fields["planned_route"] = planned_route_from_dict(emitter["planned_route"])
        if emitter.get("altitude_msl_m") is not None:
            fields["altitude_msl_m"] = emitter["altitude_msl_m"]
        if emitter.get("graphics") is not None:  # schema 7
            fields["graphics"] = graphics_from_dict(emitter["graphics"])
        if fields:
            self._marker_store.update_fields(marker_id, **fields)
            self._refresh_markers()
            self._rebuild_plan(marker_id)

    def _start_heading_deg(self, info: ScenarioInfo) -> float:
        """The heading an in-air start faces: towards waypoint 1 when the
        scenario has a route to fly, else the start position's own heading."""
        position = info.start_position
        if self._scenario_route_usable(info):
            first = info.route[0]
            return initial_bearing_deg(position.lat, position.lon, first.lat, first.lon)
        return position.heading_deg

    def _launch_location(self) -> dict:
        """Where the next FlightGear launch starts, as launch() keyword
        arguments. An open scenario with an in-air start: its start point
        (start_point), altitude, speed and heading, so FlightGear never loads
        at an airport first. A runway start: its airport and runway, on the
        ground (altitude and speed 0). No scenario (or neither filled in):
        the launcher panel's airport, else the default airport, with the
        launcher's default altitude, speed and heading."""
        info = self._scenario_info
        position = info.start_position if info is not None else None
        if position is not None and position.mode == "airborne" and position.lat is not None and position.lon is not None:
            return {"airport": "", "start_point": (position.lat, position.lon), "altitude_ft": position.altitude_ft,
                    "vc_kt": position.speed_kt, "heading_deg": self._start_heading_deg(info)}
        if position is not None and position.mode == "runway" and position.airport_icao:
            return {"airport": position.airport_icao, "runway": position.runway, "altitude_ft": 0.0, "vc_kt": 0.0}
        return {"airport": self._flightgear_launcher_panel.airport() or self._settings_store.get_default_airport()}

    @staticmethod
    def _scenario_route_usable(info: ScenarioInfo | None) -> bool:
        """True when info has a route that can be flown: an airborne start
        with a point, and a route that passes validation."""
        if info is None or not info.route:
            return False
        position = info.start_position
        return (
            position.mode == "airborne" and position.lat is not None and position.lon is not None
            and validate_route(info.route, position.mode) is None
        )

    def _scenario_route_profile(self, info: ScenarioInfo) -> list[tuple[float, float, float]]:
        position = info.start_position
        return route_profile(position.lat, position.lon, position.altitude_ft, position.speed_kt, info.route)

    def _refresh_scenario_route_map(self) -> None:
        """Draws the scenario route on the 2D Map (start point plus numbered
        waypoints with their altitudes; a blank altitude shows its filled
        value in brackets). Waypoints can be dragged while the scenario sits
        at its start. Hidden without a usable route. Also hands the map the
        SUT's 2D Graphics, which live in the same scenario settings."""
        info = self._scenario_info
        view = self._map_panel.map_view
        view.set_sut_graphics(info.sut_graphics if info is not None else None)
        if not self._scenario_route_usable(info):
            view.set_scenario_route(None, [], False)
            return
        profile = self._scenario_route_profile(info)
        waypoints = []
        for number, (waypoint, (_distance, altitude, _speed)) in enumerate(zip(info.route, profile[1:]), start=1):
            text = (fmt(waypoint.altitude_ft, "altitude", "ft") if waypoint.altitude_ft is not None
                    else f"({fmt(altitude, 'altitude', 'ft')})")
            waypoints.append((waypoint.lat, waypoint.lon, f"{number} - {text}"))
        position = info.start_position
        view.set_scenario_route((position.lat, position.lon), waypoints, self._scenario_start_armed)

    def _begin_scenario_route(self) -> None:
        """Starts flying the scenario route (spec section 4): the start point
        plus the route waypoints as a "custom" SUT pattern, at the start
        altitude and speed, with the route profile attached so
        _update_sut_pattern_guidance steers altitude and speed along it and
        pauses everything at the end. Does nothing without a usable route or
        a FlightGear connection (Start Scenario then only un-pauses)."""
        info = self._scenario_info
        if self._autopilot is None or not self._scenario_route_usable(info):
            return
        position = info.start_position
        params = {
            "waypoints": [(position.lat, position.lon)] + [(w.lat, w.lon) for w in info.route],
            "altitude_ft": position.altitude_ft,
            "speed_kt": position.speed_kt,
            "repeat": False,
            "teleport": False,
            "scenario_route": self._scenario_route_profile(info),
        }
        self._on_pattern_fly_with_sut_requested("custom", params)
        if self._sut_pattern is not None:
            # The last altitude and speed targets sent, and when; see
            # _push_scenario_route_targets.
            self._sut_pattern["route_targets_sent"] = {
                "altitude": (position.altitude_ft, 0.0), "speed": (position.speed_kt, 0.0),
            }

    def _push_scenario_route_targets(
        self, pattern: dict, profile: list[tuple[float, float, float]], progress_km: float, path_length_km: float,
    ) -> None:
        """Sends the altitude and speed the route profile asks for at the
        SUT's progress along the flown path. The flown path rounds each
        corner, so it is slightly shorter than the profile's straight legs;
        progress is scaled by their ratio so the end of the path is the end
        of the profile. A new altitude target goes out when it moved at
        least 20 ft and a new speed target when it moved at least 1 kt, each
        at most once a second, so a steady climb doesn't flood telnet."""
        straight_length_km = profile[-1][0]
        scale = straight_length_km / path_length_km if path_length_km > 0 else 1.0
        altitude_ft, speed_kt = profile_targets(profile, progress_km * scale)
        sent = pattern.setdefault("route_targets_sent", {"altitude": (None, 0.0), "speed": (None, 0.0)})
        now = time.monotonic()
        last_altitude, altitude_time = sent["altitude"]
        if (last_altitude is None or abs(altitude_ft - last_altitude) >= 20.0) and now - altitude_time >= 1.0:
            self._autopilot.set_property(TARGET_ALTITUDE_PATH, altitude_ft)
            self._autopilot.set_property(KAP140_TARGET_ALTITUDE_PATH, altitude_ft)
            sent["altitude"] = (altitude_ft, now)
        last_speed, speed_time = sent["speed"]
        if (last_speed is None or abs(speed_kt - last_speed) >= 1.0) and now - speed_time >= 1.0:
            self._autopilot.set_property(TARGET_SPEED_PATH, speed_kt)
            sent["speed"] = (speed_kt, now)

    def _on_scenario_route_point_moved(self, index: int, lat: float, lon: float) -> None:
        """A route waypoint dragged on the 2D Map: stores its new place,
        marks the scenario modified, redraws the route and refreshes an open
        Scenario Route page (unless it has unapplied edits)."""
        info = self._scenario_info
        if info is None or not 0 <= index < len(info.route):
            return
        route = list(info.route)
        route[index] = replace(route[index], lat=lat, lon=lon)
        self._scenario_info = replace(info, route=tuple(route))
        self._set_scenario_modified(True)
        self._refresh_scenario_route_map()
        window = self._properties_windows.window("sut")
        if window is not None:
            window.scenario_route_binding.reload_if_clean()

    def _on_pick_scenario_route(self) -> None:
        """Scenario Route page > Pick on Map: arms the map's route builder;
        the finished click list fills the page (_on_multi_point_route_requested)."""
        if not self._map_panel.isVisible():
            self.set_workspace_layout("map")
        self._scenario_route_pick_pending = True
        self._map_panel.map_view.set_armed_route_builder(True)
        self.statusBar().showMessage(
            "Click the route points on the 2D Map, then right-click > Finish Route (Esc cancels)", 15000,
        )

    def _end_scenario_route_pick(self) -> None:
        """A finished or cancelled map pick: no page waits for it any more."""
        self._scenario_route_pick_pending = False
        self._planned_route_pick = None
        self._position_pick_marker_id = None

    def _write_scenario(self, path: str) -> bool:
        """Writes the live map to path as a scenario file. On success it
        adds the file to the recent list and clears the modified flag; on
        failure it shows the error and returns False."""
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            save_scenario_file(path, self._build_scenario_data())
        except OSError as exc:
            QMessageBox.critical(self, "Save Scenario failed", f"Could not write {path}:\n{exc}")
            return False
        self._settings_store.add_recent_scenario(path)
        self._set_scenario_modified(False)
        self.statusBar().showMessage(f"Scenario saved to {path}", 5000)
        return True

    def save_scenario(self) -> bool:
        """File > Save. An unsaved scenario (Quick Fly) goes to Save As."""
        if self._scenario_info is None:
            return False
        if self._scenario_path is None:
            return self.save_scenario_as()
        return self._write_scenario(self._scenario_path)

    def save_scenario_as(self) -> bool:
        """File > Save As. The chosen file's name becomes the scenario name
        and its folder the scenario folder. The file dialog asks before
        overwriting."""
        if self._scenario_info is None:
            return False
        start_dir = self._scenario_path or self._scenario_info.file_path()
        path, _filter = QFileDialog.getSaveFileName(
            self, "Save Scenario As", start_dir, "FlightCore scenarios (*.json)"
        )
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        self._scenario_info = replace(self._scenario_info, name=Path(path).stem, folder=os.path.dirname(path))
        self._scenario_path = path
        self._refresh_scenario_window()
        return self._write_scenario(path)

    def _refresh_scenario_window(self) -> None:
        """The scenario info changed outside an open Scenario Properties
        window (Extend 1 h, Save As): the window rebuilds its title, and
        each page the user hasn't edited refills from the scenario (revert()
        on a clean binding re-reads it). A page with unapplied edits keeps
        them; its Apply writes only the fields edited there, so the outside
        change survives either way."""
        window = self._properties_windows.window("scenario")
        if window is None:
            return
        for binding in window.bindings():
            if not binding.is_dirty():
                binding.revert()
        window.refresh_title()

    def close_scenario(self) -> bool:
        """File > Close Scenario: offers to save, clears the scenario,
        pauses FlightGear and goes back to the Welcome window."""
        if not self._maybe_save_changes():
            return False
        self._return_to_welcome()
        return True

    def _return_to_welcome(self) -> None:
        """Drops the current scenario without asking and shows the Welcome
        window: clears every scenario object, forgets the scenario and its
        file, pauses FlightGear and both clocks, hides the stop-time bar
        and hides this window. Used by Close Scenario and by a failed
        File > Open from the workspace."""
        self.stop_pdw_stream()
        self._clear_scenario_objects()
        self._scenario_info = None
        self._map_panel.map_view.set_sut_graphics(None)
        self._scenario_path = None
        self._scenario_start_pending = False
        self._set_scenario_modified(False)
        self._set_live_playing(False)
        self._stop_time_bar.hide()
        self.hide()
        if self._welcome_window is not None:
            self._welcome_window.show_welcome()

    def _set_scenario_modified(self, modified: bool) -> None:
        """Records unsaved changes and shows them in the title bar
        ("Name* - FlightCore")."""
        self.setWindowModified(modified)
        name = self._scenario_info.name if self._scenario_info is not None else "No scenario"
        self.setWindowTitle(f"{name}[*] - FlightCore")
        self._scenario_status_label.setText(name)
        # A renamed scenario (Save As) shows in the Object Browser root at
        # once; only the root row's text changes, not the whole tree. The
        # SUT row follows the scenario's SUT aircraft the same way, so a
        # new scenario or a SUT Properties Apply shows it at once.
        self._object_browser_panel.set_scenario_name(name)
        info = self._scenario_info
        self._object_browser_panel.set_sut_label(
            f"SUT - {info.sut_aircraft}" if info is not None and info.sut_aircraft else "SUT"
        )

    def _maybe_save_changes(self) -> bool:
        """Before anything that would drop unsaved changes: asks Save /
        Discard / Cancel. Returns True when it's fine to go on."""
        if self._scenario_info is None or not self.isWindowModified():
            return True
        reply = QMessageBox.question(
            self, "Unsaved changes", f'Save changes to "{self._scenario_info.name}"?',
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save,
        )
        if reply == QMessageBox.Save:
            return self.save_scenario()
        return reply == QMessageBox.Discard

    # -- screenshot --------------------------------------------------------------

    def _on_screenshot_clicked(self) -> None:
        default_name = f"flightgear_screenshot_{datetime.now():%Y%m%d_%H%M%S}.png"
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Screenshot", default_name, "PNG images (*.png)")
        if not out_path:
            return
        if not out_path.lower().endswith(".png"):
            out_path += ".png"

        # grab() rasterizes this window's own Qt content (whichever screen
        # is active, status bar included) - it can't capture the native OS
        # title bar/borders, since those aren't part of the Qt widget tree.
        if self.grab().save(out_path, "PNG"):
            self.statusBar().showMessage(f"Screenshot saved to {out_path}", 5000)
        else:
            QMessageBox.critical(self, "Screenshot failed", f"Could not save screenshot to:\n{out_path}")

    # -- shutdown --------------------------------------------------------------

    def closeEvent(self, event) -> None:
        if not self._maybe_save_changes():
            event.ignore()
            return
        logger.info("FlightCore closing")
        # A running PDW stream is stopped first (capped at 3 s), so the UXG
        # leaves streaming and its RF goes off.
        self.stop_pdw_stream()
        self._properties_windows.close_all()
        # The WelcomeWindow that built this window may still be waiting for
        # FlightGear's telnet server to come up (see its
        # _start_readiness_wait). Its poll timer would call
        # auto_connect() on this window the moment FlightGear answers,
        # which would build a fresh AutopilotController QThread after this
        # teardown. A QThread destroyed while still running aborts the
        # process at exit, so the wait is cancelled first, before
        # _disconnect() below stops this window's own (and the app's only)
        # AutopilotController. The welcome window is also hidden (hide, not
        # close, so its closeEvent doesn't call back in here) in case it
        # was showing. Otherwise Qt would keep the app running on that one
        # visible window after this one has already torn everything down.
        # None for a bare MainWindow() with no welcome window (e.g. a test
        # script).
        if self._welcome_window is not None:
            self._welcome_window.cancel_flightgear_readiness_wait()
            self._welcome_window.hide()
        # Quits fc3d.exe (killed by PID after 3 s) and saves the 3D View's
        # frame state, so no viewer outlives FlightCore.
        self._view3d.shutdown()
        self._mask_builder.shutdown()
        self._terrain.shutdown()
        self._save_workspace_state()
        self._disconnect()
        self._logger.stop()
        # MarkerStore keeps one persistent connection open for its whole
        # lifetime instead of one per call (see its own module docstring)
        # - closed explicitly here for hygiene, though process exit would
        # reclaim it either way.
        self._marker_store.close()
        self._platform_profile_store.close()
        # See FlightGearLauncher.force_stop's own docstring for why it's
        # specifically that method (not the in-app Stop button's graceful
        # stop()) that belongs here: without it, closing this window would
        # leave FlightGear itself still running.
        self._flightgear_launcher.force_stop()
        super().closeEvent(event)
