import logging
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from fgcore.autopilot.controller import (
    AIRBORNE_EMITTER_SLOT_COUNT,
    ALTITUDE_LOCK_PATH,
    HEADING_BUG_PATH,
    HEADING_LOCK_PATH,
    ILS_APPROACH_DECISION_HEIGHT_AGL_FT,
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
    TARGET_ALTITUDE_PATH,
    AutopilotController,
)
from fgcore.config import DEFAULT_SETTINGS
from fgcore.flightlog import database, exporters
from fgcore.flightlog.logger import FlightLogger
from fgcore.gui.widgets.autopilot_panel import LIVE_POLL_PATHS as AP_LIVE_POLL_PATHS
from fgcore.gui.widgets.autopilot_panel import AutopilotPanel
from fgcore.gui.widgets.collapsible_section import CollapsibleSection
from fgcore.gui.widgets.console_panel import ConsolePanel
from fgcore.gui.widgets.emitters_panel import EmittersPanel
from fgcore.gui.widgets.flightgear_launcher_panel import FlightGearLauncherPanel
from fgcore.gui.widgets.flightgear_view_container import FlightGearViewContainer
from fgcore.gui.widgets.logging_panel import LoggingPanel
from fgcore.gui.widgets.map_panel import MapPanel
from fgcore.gui.widgets.map_view import INDIA_BOUNDS
from fgcore.gui.widgets.navigation_panel import NavigationPanel
from fgcore.gui.widgets.patterns_panel import PatternsPanel
from fgcore.gui.widgets.property_tree_panel import PropertyTreePanel
from fgcore.gui.widgets.route_manager_panel import RouteManagerPanel
from fgcore.gui.widgets.telemetry_panel import TelemetryPanel
from fgcore.launcher.flightgear_launcher import FlightGearLauncher, discover_aircraft
from fgcore.mapping.airports import load_major_airports
from fgcore.mapping.background import MapBackground, MapBackgroundStore
from fgcore.mapping.emitters import (
    advance_airborne_position,
    advance_along_route,
    compute_emitter_readings,
    generate_circle_waypoints,
    generate_figure8_waypoints,
    generate_racetrack_waypoints,
)
from fgcore.mapping.geo import haversine_distance_km, initial_bearing_deg
from fgcore.mapping.marker_store import MarkerStore
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.models.telemetry import TelemetrySample
from fgcore.network.udp_telemetry import UdpTelemetryReceiver
from fgcore.settings_store import AppSettingsStore

DB_PATH = Path(__file__).resolve().parent.parent.parent / "flightgear_logs.sqlite3"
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
_AUTOPILOT_POLL_INTERVAL_MS = 1000
_AIRBORNE_EMITTER_TICK_INTERVAL_MS = 1000
# "Arrived" notification threshold for the Navigation panel's target
# tracking - close enough that GPS/telemetry jitter wouldn't plausibly
# still call it "en route".
_TARGET_ARRIVAL_THRESHOLD_KM = 1.5

logger = logging.getLogger(__name__)


class _ConnectionBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.host_edit = QLineEdit(DEFAULT_SETTINGS.fg_host)
        # QLineEdit's default horizontal size policy is Expanding, so in a
        # wide window it would greedily claim all leftover space in this
        # row and push the port fields/Connect button past the window's
        # right edge instead of leaving them visible - a host/IP is never
        # meaningfully longer than this anyway.
        self.host_edit.setMaximumWidth(220)
        self.udp_port_spin = QSpinBox()
        self.udp_port_spin.setRange(1, 65535)
        self.udp_port_spin.setValue(DEFAULT_SETTINGS.telemetry_udp_port)
        self.telnet_port_spin = QSpinBox()
        self.telnet_port_spin.setRange(1, 65535)
        self.telnet_port_spin.setValue(DEFAULT_SETTINGS.telnet_port)
        self.connect_button = QPushButton("Connect")
        self.connect_button.setObjectName("primaryButton")

        # Without this, a plain QWidget's default vertical size policy
        # (Preferred) lets it claim a share of any leftover vertical space
        # in the window - since none of this row's widgets actually want to
        # grow taller, that surplus just stretched the row's QLabels into
        # a ~250px-tall gap instead of going to the screen content below.
        # Fixed pins this bar to its natural single-row height no matter
        # how tall the window gets.
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        layout = QHBoxLayout(self)
        layout.addWidget(QLabel("Host:"))
        layout.addWidget(self.host_edit)
        layout.addWidget(QLabel("Telemetry UDP port:"))
        layout.addWidget(self.udp_port_spin)
        layout.addWidget(QLabel("Telnet port:"))
        layout.addWidget(self.telnet_port_spin)
        layout.addWidget(self.connect_button)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FlightCore")
        self.resize(1000, 860)

        self._telemetry_receiver: UdpTelemetryReceiver | None = None
        self._autopilot: AutopilotController | None = None
        # The current "where is it actually headed" target - set by a
        # Route Manager destination or a custom point added to the route,
        # cleared via the Navigation panel's Clear Target button. See
        # _set_active_target/_on_sample.
        self._active_target: tuple[float, float, str] | None = None
        self._target_arrived_notified = False
        # Waypoints added via the map's right-click "Add Waypoint Here"
        # while a target is already active queue up here (lat, lon, name)
        # instead of immediately overwriting _active_target - real gap
        # found and fixed session 13: adding waypoint 2 used to jump the
        # Navigation panel's bearing/distance/ETA straight to waypoint 2
        # even though the aircraft (and FlightGear's own route manager,
        # which every added waypoint is also appended to regardless of
        # this queue) was still genuinely flying toward waypoint 1 first.
        # _on_sample advances through this queue automatically on arrival
        # at the current target, same "reach one, advance to the next"
        # pattern as the airborne emitter route-following built earlier
        # this session (advance_along_route) - just driven by real
        # telemetry instead of dead reckoning.
        self._waypoint_queue: list[tuple[float, float, str]] = []

        # Installed before anything else constructs, so even early startup
        # errors (e.g. a failed DB open below) land in the Console section.
        self._console_panel = ConsolePanel()
        self._console_panel.install_as_global_sink()

        self._logger = FlightLogger(str(DB_PATH))
        self._logger.session_started.connect(self._on_session_started)
        self._logger.session_ended.connect(self._on_session_ended)
        self._logger.error.connect(self._on_error)
        self._logger.start()

        self._connection_bar = _ConnectionBar()
        self._connection_bar.connect_button.clicked.connect(self._on_connect_clicked)

        self._telemetry_panel = TelemetryPanel()
        self._autopilot_panel = AutopilotPanel()
        self._navigation_panel = NavigationPanel()
        self._logging_panel = LoggingPanel()
        self._map_panel = MapPanel()
        self._route_manager_panel = RouteManagerPanel()
        self._emitters_panel = EmittersPanel()
        self._patterns_panel = PatternsPanel()
        self._flightgear_launcher_panel = FlightGearLauncherPanel()
        self._flightgear_launcher = FlightGearLauncher(self)
        self._flightgear_view_container = FlightGearViewContainer()
        self._property_tree_panel = PropertyTreePanel()
        # Cached from the marker store each time markers change
        # (_refresh_markers) rather than re-querying the DB every telemetry
        # sample (10 Hz) just to filter out the emitter-kind markers.
        self._emitter_markers: list[MapMarker] = []
        self._settings_store = AppSettingsStore(DB_PATH)
        # marker_id -> {"slot": int, "lat": float, "lon": float,
        # "altitude_ft": float, "heading_deg": float, "speed_kt": float} -
        # live state for airborne emitters (not persisted in MapMarker,
        # which only stores lat/lon - see EmittersPanel's edit-dialog
        # comment on this known limitation). Slots wrap around past
        # AIRBORNE_EMITTER_SLOT_COUNT (8) - more than 8 concurrently live
        # airborne emitters will share slots, a known cap.
        self._airborne_emitter_state: dict[int, dict] = {}
        self._next_airborne_slot = 0
        # Last-known main-aircraft lat/lon, or None before any telemetry has
        # arrived - lets PatternsPanel's "Use Aircraft Position" button read
        # a live value without subscribing to the telemetry stream itself.
        self._last_aircraft_position: tuple[float, float] | None = None

        # Set once Fly To (or a future "ILS approach" trigger) engages a
        # coupled approach - _on_sample watches telemetry for altitude AGL
        # dropping below ILS_APPROACH_DECISION_HEIGHT_AGL_FT and disengages
        # automatically. See AutopilotController.fly_ils_approach's
        # docstring for why this exists (no aircraft-generic flare logic).
        self._ils_approach_active = False

        self._marker_store = MarkerStore(DB_PATH)
        self._background_store = MapBackgroundStore(DB_PATH)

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
        # advances (so the map glyph moves) even offline; the live
        # telnet push to FlightGear only happens while connected.
        self._airborne_emitter_timer = QTimer(self)
        self._airborne_emitter_timer.setInterval(_AIRBORNE_EMITTER_TICK_INTERVAL_MS)
        self._airborne_emitter_timer.timeout.connect(self._on_airborne_emitter_tick)
        self._airborne_emitter_timer.start()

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

        self._map_panel.point_added_requested.connect(self._on_point_added)
        self._map_panel.emitter_added_requested.connect(self._on_emitter_added)
        self._map_panel.marker_remove_requested.connect(self._on_marker_remove_requested)
        self._map_panel.background_changed.connect(self._on_background_changed)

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
        self._emitters_panel.install_script_requested.connect(self._on_install_emitter_script_requested)
        self._emitters_panel.airborne_emitter_edited.connect(self._on_airborne_emitter_edited)
        self._emitters_panel.airborne_route_set.connect(self._on_airborne_route_set)
        self._emitters_panel.airborne_route_start.connect(self._on_airborne_route_start)
        self._emitters_panel.airborne_route_stop.connect(self._on_airborne_route_stop)
        self._emitters_panel.set_fg_home_path(self._settings_store.get_fg_home_path())

        self._patterns_panel.pattern_start_requested.connect(self._on_pattern_start_requested)
        self._patterns_panel.open_control_dialog_requested.connect(self._emitters_panel.open_control_dialog_for_marker)
        self._patterns_panel.set_aircraft_position_provider(lambda: self._last_aircraft_position)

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
        self._flightgear_launcher_panel.custom_aircraft_dir_changed.connect(self._settings_store.set_custom_aircraft_dir)
        self._flightgear_launcher_panel.custom_aircraft_dir_changed.connect(lambda _path: self._refresh_available_aircraft())
        self._flightgear_launcher_panel.refresh_aircraft_requested.connect(self._refresh_available_aircraft)
        self._flightgear_launcher_panel.launch_requested.connect(self._on_flightgear_launch_requested)
        self._flightgear_launcher_panel.stop_requested.connect(self._flightgear_launcher.stop)
        self._flightgear_launcher_panel.set_fgfs_path(self._settings_store.get_fgfs_exe_path())
        self._flightgear_launcher_panel.set_fg_root_path(self._settings_store.get_fg_root_path())
        self._flightgear_launcher_panel.set_terrasync_dir_path(self._settings_store.get_terrasync_dir_path())
        self._flightgear_launcher_panel.set_airport(self._settings_store.get_default_airport())
        self._flightgear_launcher_panel.set_custom_aircraft_dir(self._settings_store.get_custom_aircraft_dir())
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

        self.setCentralWidget(self._build_central_widget())

        screenshot_button = QPushButton("Screenshot")
        screenshot_button.setToolTip("Save a screenshot of the whole window")
        screenshot_button.clicked.connect(self._on_screenshot_clicked)
        self.statusBar().addPermanentWidget(screenshot_button)

        self.statusBar().showMessage("Not connected")
        self._refresh_sessions()
        self._refresh_markers()
        self._load_persisted_background()

    # -- top-level layout ---------------------------------------------------

    def _build_central_widget(self) -> QWidget:
        # Two tabs: "Flight" (the 2D map and FlightGear controls/status
        # together, since flying is one activity) and "Panels" (everything
        # else - Telemetry/Autopilot/Navigation/Route Manager/Data Logging/
        # Console - as its own collapsible-section tab, so it doesn't
        # compete with the map+FlightGear for width). Replaces both the old
        # 5-tab layout and this session's earlier Map/FlightGear-as-
        # separate-screens split - see progress/PROGRESS_LOG.md session 12.
        # The connection bar stays pinned above both tabs since connect/
        # disconnect status is relevant regardless of which tab is active.
        tabs = QTabWidget()
        tabs.addTab(self._build_flight_tab(), "Flight")
        tabs.addTab(self._build_panels_tab(), "Panels")
        self._tabs = tabs

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self._connection_bar, stretch=0)
        layout.addWidget(tabs, stretch=1)
        return central

    def _build_flight_tab(self) -> QWidget:
        # Launch/Stop/status controls pinned above both sub-views, same as
        # the connection bar staying pinned above both top-level tabs -
        # they matter regardless of which one is showing.
        self._flightgear_launcher_panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        # Map and the embedded FlightGear view can't both be visible at
        # once - Qt's createWindowContainer docs are explicit that nothing
        # can be drawn on top of an embedded foreign window, so this is a
        # toggle between two full-size views rather than a split, per the
        # user's own choice when this was raised. Same exclusive-checkable-
        # button-pair pattern this file's own history already used for its
        # session-12-increment-1 two-screen layout.
        self._map_view_button = QPushButton("Map")
        self._map_view_button.setObjectName("screenSwitchButton")
        self._map_view_button.setCheckable(True)
        self._map_view_button.setChecked(True)
        self._flightgear_view_button = QPushButton("FlightGear View")
        self._flightgear_view_button.setObjectName("screenSwitchButton")
        self._flightgear_view_button.setCheckable(True)
        view_button_group = QButtonGroup(self)
        view_button_group.setExclusive(True)
        view_button_group.addButton(self._map_view_button)
        view_button_group.addButton(self._flightgear_view_button)
        view_button_group.buttonToggled.connect(self._on_view_toggle_changed)

        toggle_row = QHBoxLayout()
        toggle_row.addWidget(self._map_view_button)
        toggle_row.addWidget(self._flightgear_view_button)
        toggle_row.addStretch(1)

        self._flight_view_stack = QStackedWidget()
        self._flight_view_stack.addWidget(self._map_panel)
        self._flight_view_stack.addWidget(self._flightgear_view_container)

        flight_tab = QWidget()
        layout = QVBoxLayout(flight_tab)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._flightgear_launcher_panel, stretch=0)
        layout.addLayout(toggle_row)
        layout.addWidget(self._flight_view_stack, stretch=1)
        return flight_tab

    def _build_panels_tab(self) -> QWidget:
        panels_widget = QWidget()
        panels_layout = QVBoxLayout(panels_widget)
        panels_layout.setContentsMargins(4, 4, 4, 4)
        panels_layout.addWidget(CollapsibleSection("Telemetry", self._telemetry_panel, start_expanded=True))
        panels_layout.addWidget(CollapsibleSection("Autopilot", self._autopilot_panel, start_expanded=True))
        panels_layout.addWidget(CollapsibleSection("Navigation", self._navigation_panel, start_expanded=True))
        panels_layout.addWidget(CollapsibleSection("Route Manager", self._route_manager_panel))
        panels_layout.addWidget(CollapsibleSection("Emitters", self._emitters_panel))
        panels_layout.addWidget(CollapsibleSection("Patterns", self._patterns_panel))
        panels_layout.addWidget(CollapsibleSection("Property Tree", self._property_tree_panel))
        panels_layout.addWidget(CollapsibleSection("Data Logging", self._logging_panel))
        panels_layout.addWidget(CollapsibleSection("Console", self._console_panel))
        panels_layout.addStretch(1)

        panels_scroll = QScrollArea()
        panels_scroll.setWidgetResizable(True)
        panels_scroll.setWidget(panels_widget)
        panels_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        return panels_scroll

    # -- connection lifecycle -------------------------------------------------

    def _on_connect_clicked(self) -> None:
        if self._telemetry_receiver is not None:
            self._disconnect()
        else:
            self._connect()

    def _connect(self) -> None:
        host = self._connection_bar.host_edit.text().strip()
        udp_port = self._connection_bar.udp_port_spin.value()
        telnet_port = self._connection_bar.telnet_port_spin.value()

        self._telemetry_receiver = UdpTelemetryReceiver(host, udp_port)
        self._telemetry_receiver.sample_received.connect(self._on_sample)
        self._telemetry_receiver.error.connect(self._on_error)
        self._telemetry_receiver.status.connect(lambda msg: self.statusBar().showMessage(msg, 5000))
        self._telemetry_receiver.start()

        self._autopilot = AutopilotController(host, telnet_port, DEFAULT_SETTINGS.telnet_timeout_sec)
        self._autopilot.error.connect(self._on_error)
        self._autopilot.connected.connect(self._on_autopilot_connected)
        self._autopilot.property_result.connect(self._on_autopilot_property_result)
        self._autopilot.start()

        self._connection_bar.connect_button.setText("Disconnect")
        self._connection_bar.host_edit.setEnabled(False)
        self._connection_bar.udp_port_spin.setEnabled(False)
        self._connection_bar.telnet_port_spin.setEnabled(False)

    def _disconnect(self) -> None:
        self._ap_poll_timer.stop()
        if self._telemetry_receiver is not None:
            self._telemetry_receiver.stop()
            self._telemetry_receiver = None
        if self._autopilot is not None:
            self._autopilot.stop()
            self._autopilot = None

        self._telemetry_panel.clear()
        self._autopilot_panel.clear_live_state()
        self._emitters_panel.clear()
        self._last_aircraft_position = None
        self._property_tree_panel.reset_root()
        # A trail spanning a disconnect would otherwise draw a straight
        # line jump between the old and new session's positions the next
        # time telemetry starts flowing - a fresh trail per connection is
        # less confusing than trying to bridge that gap.
        self._map_panel.map_view.clear_trail()
        self._ils_approach_active = False
        self._route_manager_panel.set_ils_approach_active(False)
        self._connection_bar.connect_button.setText("Connect")
        self._connection_bar.host_edit.setEnabled(True)
        self._connection_bar.udp_port_spin.setEnabled(True)
        self._connection_bar.telnet_port_spin.setEnabled(True)
        self.statusBar().showMessage("Not connected")

    # -- telemetry / logging --------------------------------------------------

    def _on_sample(self, sample: TelemetrySample) -> None:
        self._last_aircraft_position = (sample.latitude_deg, sample.longitude_deg)
        self._telemetry_panel.update_sample(sample)
        self._logger.log_sample(sample)
        self._map_panel.map_view.set_aircraft_position(
            sample.latitude_deg, sample.longitude_deg, sample.heading_deg
        )
        if self._emitter_markers:
            self._emitters_panel.refresh(
                compute_emitter_readings(
                    sample.latitude_deg, sample.longitude_deg, sample.heading_deg, self._emitter_markers
                ),
                self._airborne_emitter_state,
            )
        if self._active_target is not None:
            tgt_lat, tgt_lon, tgt_name = self._active_target
            bearing = initial_bearing_deg(sample.latitude_deg, sample.longitude_deg, tgt_lat, tgt_lon)
            distance_km = haversine_distance_km(sample.latitude_deg, sample.longitude_deg, tgt_lat, tgt_lon)
            heading_error = ((bearing - sample.heading_deg + 180) % 360) - 180
            # 1 kt = 1.852 km/h - below ~1 kt groundspeed there's no
            # meaningful ETA, so show "--" instead of a huge/divide-by-
            # near-zero number.
            eta_min = (distance_km / (sample.groundspeed_kt * 1.852)) * 60.0 if sample.groundspeed_kt > 1.0 else None
            self._navigation_panel.update_live(bearing, distance_km, eta_min, heading_error)
            if distance_km <= _TARGET_ARRIVAL_THRESHOLD_KM and not self._target_arrived_notified:
                self._target_arrived_notified = True
                self.statusBar().showMessage(f"Reached {tgt_name} - within {distance_km * 1000:.0f} m", 8000)
                if self._waypoint_queue:
                    # More waypoints were added while this one was still
                    # being flown to - advance tracking to the next one in
                    # the order they were added, same as FlightGear's own
                    # route manager (every waypoint was already appended
                    # to its route regardless of this queue) is doing.
                    self._set_active_target(*self._waypoint_queue.pop(0))
        if self._ils_approach_active and sample.altitude_agl_ft <= ILS_APPROACH_DECISION_HEIGHT_AGL_FT:
            # Safety floor - see AutopilotController.fly_ils_approach's
            # docstring: the generic autopilot has no flare/touchdown logic
            # for most aircraft, so this hands control back before it would
            # otherwise fly the glideslope into the runway.
            self._on_ils_approach_requested(False)
            self._route_manager_panel.set_ils_approach_active(False)
            self.statusBar().showMessage(
                f"ILS approach disengaged at {sample.altitude_agl_ft:.0f} ft AGL - you have control", 8000
            )

    def _on_session_started(self, session_id: int, name: str) -> None:
        self._logging_panel.on_logging_started(session_id, name)

    def _on_session_ended(self, _session_id: int) -> None:
        self._logging_panel.on_logging_stopped()
        self._refresh_sessions()

    def _refresh_sessions(self) -> None:
        if not DB_PATH.exists():
            self._logging_panel.set_sessions([])
            return
        conn = database.connect(DB_PATH)
        try:
            sessions = database.list_sessions(conn)
        finally:
            conn.close()
        self._logging_panel.set_sessions(
            [(row["id"], f"#{row['id']}  {row['name']}") for row in sessions]
        )

    def _on_export_requested(self, session_id: int, fmt: str, out_path: str) -> None:
        try:
            if fmt == "csv":
                count = exporters.export_csv(DB_PATH, session_id, out_path)
            elif fmt == "excel":
                count = exporters.export_excel(DB_PATH, session_id, out_path)
            else:
                count = exporters.export_text(DB_PATH, session_id, out_path)
        except Exception as exc:  # noqa: BLE001 - surface any export failure to the user
            logger.exception("Export failed (session %s, format %s)", session_id, fmt)
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete", f"Exported {count} samples to:\n{out_path}")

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

    def _on_autopilot_connected(self) -> None:
        self.statusBar().showMessage("Autopilot telnet connected", 5000)
        self._ap_poll_timer.start()
        # Real gap found and fixed session 13: airborne emitters registered
        # (or moved) while disconnected were never pushed to FlightGear -
        # _on_airborne_emitter_tick only pushes emitters with speed_kt > 0,
        # so a stationary one placed offline would silently never reach
        # FlightGear even after connecting later. Push every currently-
        # registered emitter's real position here, once, right as the
        # connection comes up - covers both moving and parked emitters.
        for state in self._airborne_emitter_state.values():
            self._autopilot.set_airborne_emitter_position(
                state["slot"], state["lat"], state["lon"], state["altitude_ft"], state["heading_deg"]
            )

    def _poll_autopilot_state(self) -> None:
        if self._autopilot is None:
            return
        for path in AP_LIVE_POLL_PATHS:
            self._autopilot.get_property(path)

    def _on_autopilot_property_result(self, label: str, value: object) -> None:
        if label.startswith("ls:"):
            if isinstance(value, list):
                self._property_tree_panel.apply_children(label[len("ls:") :], value)
            return
        if not label.startswith("get:") or not isinstance(value, str):
            return
        path = label[len("get:") :]
        self._autopilot_panel.apply_live_value(path, value)
        self._autopilot_panel.apply_custom_result(path, value)
        self._route_manager_panel.apply_result(path, value)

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
                f"{ILS_APPROACH_DECISION_HEIGHT_AGL_FT:.0f} ft AGL",
                6000,
            )

    # -- map markers --------------------------------------------------------

    def _refresh_markers(self) -> None:
        markers = self._marker_store.load_all()
        self._map_panel.set_markers(markers)
        self._emitter_markers = [m for m in markers if m.kind.is_emitter]

    def _on_point_added(self, lat: float, lon: float, name: str) -> None:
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
        ETA always matches what the aircraft is really flying toward."""
        self._marker_store.add(MapMarker(kind=MarkerKind.WAYPOINT, name=name, lat=lat, lon=lon))
        self._refresh_markers()
        self._on_add_marker_to_route(lat, lon, name)
        if self._autopilot is not None:
            self._autopilot.set_route_active(True)
            self._route_manager_panel.set_route_active_ui(True)
        if self._active_target is None:
            self._set_active_target(lat, lon, name)
        else:
            self._waypoint_queue.append((lat, lon, name))

    def _on_marker_remove_requested(self, marker_id: int) -> None:
        """Right-click a marker on the map, choose "Remove" - see
        MapView.contextMenuEvent's marker hit-test. Handles plain markers
        (waypoints/destinations/static/marine/ship emitters - just a DB
        delete) and airborne emitters specifically (also frees its
        FlightGear slot and closes its live control dialog, if open, so
        nothing keeps pointing at a marker that no longer exists)."""
        state = self._airborne_emitter_state.pop(marker_id, None)
        if state is not None:
            self._emitters_panel.close_control_dialog(marker_id)
            if self._autopilot is not None:
                self._autopilot.clear_airborne_emitter(state["slot"])
        self._marker_store.remove(marker_id)
        self._refresh_markers()
        self.statusBar().showMessage("Removed marker", 5000)

    def _on_emitter_added(self, lat: float, lon: float, kind: MarkerKind, name: str) -> None:
        """A static/airborne/marine/ship emitter placed via the map's
        right-click "Add Emitter" submenu (MapPanel.emitter_added_requested).
        Stored as a marker so it renders on the map and feeds the Emitters
        tab's range/AOA table. EMITTER_AIRBORNE additionally gets a slot in
        the airborne-emitter live-control state (see
        _airborne_emitter_state) so it can be moved via the Emitters tab's
        double-click edit dialog - see AutopilotController.set_airborne_emitter_position's
        docstring for the FlightGear-side requirement (flightcore_emitters.nas
        installed in $FG_HOME/Nasal/) this depends on."""
        marker = self._marker_store.add(MapMarker(kind=kind, name=name, lat=lat, lon=lon))
        self._refresh_markers()
        if kind is MarkerKind.EMITTER_AIRBORNE and marker.id is not None:
            self._register_airborne_emitter(marker.id, lat, lon, altitude_ft=3000.0, heading_deg=0.0, speed_kt=0.0)
        self.statusBar().showMessage(f"Added {kind.display_name.lower()} '{name}'", 5000)

    def _register_airborne_emitter(
        self, marker_id: int, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float
    ) -> None:
        slot = self._next_airborne_slot
        self._next_airborne_slot = (self._next_airborne_slot + 1) % AIRBORNE_EMITTER_SLOT_COUNT
        self._airborne_emitter_state[marker_id] = {
            "slot": slot,
            "lat": lat,
            "lon": lon,
            "altitude_ft": altitude_ft,
            "heading_deg": heading_deg,
            "speed_kt": speed_kt,
            # Route mode (fgcore/mapping/emitters.py::advance_along_route) -
            # route is None until EmittersPanel.airborne_route_set fires;
            # manual control (_on_airborne_emitter_edited) always clears it,
            # since direct user input overrides automation immediately.
            "route": None,
            "route_index": 0,
            "route_repeat": True,
        }
        if self._autopilot is not None:
            self._autopilot.set_airborne_emitter_position(slot, lat, lon, altitude_ft, heading_deg)

    def _on_pattern_start_requested(self, kind: str, params: dict) -> None:
        """A pattern started from the Patterns tab (session 15) -
        PatternsPanel.pattern_start_requested. Creates a brand-new airborne
        emitter at params["center_lat"]/["center_lon"] and immediately
        flies the matching fgcore.mapping.emitters.generate_*_waypoints()
        route - one click instead of the previous place-emitter, open-
        dialog, click-Generate flow. Tags the emitter's state with the
        pattern's kind/dimensions (pattern_kind_label/center/dims_text) so
        _on_airborne_emitter_tick can show it in the Patterns tab's own
        live table, independent of any other pattern or manually driven
        emitter - a route built by hand in the Emitters tab's dialog has no
        single defining shape, so it's never tagged and never appears
        there."""
        center_lat = params["center_lat"]
        center_lon = params["center_lon"]
        altitude_ft = params["altitude_ft"]
        speed_kt = params["speed_kt"]
        repeat = params["repeat"]

        if kind == "circle":
            kind_label = "Circle"
            diameter_km = params["diameter_km"]
            waypoints = generate_circle_waypoints(center_lat, center_lon, diameter_km / 2.0)
            dims_text = f"Diameter {diameter_km:.2f} km"
        elif kind == "racetrack":
            kind_label = "Racetrack"
            length_km = params["length_km"]
            diameter_km = params["diameter_km"]
            waypoints = generate_racetrack_waypoints(
                center_lat, center_lon, params["orientation_deg"], length_km, diameter_km
            )
            dims_text = f"Length {length_km:.2f} km x Diameter {diameter_km:.2f} km"
        else:
            kind_label = "Figure-8"
            loop_diameter_km = params["loop_diameter_km"]
            waypoints = generate_figure8_waypoints(
                center_lat, center_lon, params["orientation_deg"], loop_diameter_km / 2.0
            )
            dims_text = f"Loop diameter {loop_diameter_km:.2f} km"

        marker = self._marker_store.add(
            MapMarker(kind=MarkerKind.EMITTER_AIRBORNE, name=f"{kind_label} Pattern", lat=center_lat, lon=center_lon)
        )
        self._refresh_markers()
        if marker.id is None:
            return
        self._register_airborne_emitter(marker.id, center_lat, center_lon, altitude_ft, heading_deg=0.0, speed_kt=0.0)
        state = self._airborne_emitter_state[marker.id]
        state.update(
            route=waypoints, route_index=0, route_repeat=repeat, route_speed_kt=speed_kt, speed_kt=speed_kt,
            pattern_kind_label=kind_label, pattern_center_lat=center_lat, pattern_center_lon=center_lon,
            pattern_dims_text=dims_text,
        )
        self.statusBar().showMessage(f"Started {kind_label} pattern - {len(waypoints)} waypoint(s)", 5000)

    def _on_airborne_emitter_edited(
        self, marker_id: int, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float
    ) -> None:
        self._marker_store.update_position(marker_id, lat, lon)
        if marker_id in self._airborne_emitter_state:
            state = self._airborne_emitter_state[marker_id]
            state.update(lat=lat, lon=lon, altitude_ft=altitude_ft, heading_deg=heading_deg, speed_kt=speed_kt, route=None)
            slot = state["slot"]
        else:
            self._register_airborne_emitter(marker_id, lat, lon, altitude_ft, heading_deg, speed_kt)
            slot = self._airborne_emitter_state[marker_id]["slot"]
        self._refresh_markers()
        if self._autopilot is not None:
            self._autopilot.set_airborne_emitter_position(slot, lat, lon, altitude_ft, heading_deg)
        self.statusBar().showMessage(f"Airborne emitter updated - slot {slot}", 5000)

    def _on_airborne_route_set(self, marker_id: int, waypoints: list, repeat: bool, speed_kt: float) -> None:
        if marker_id not in self._airborne_emitter_state:
            return
        state = self._airborne_emitter_state[marker_id]
        state.update(route=waypoints, route_index=0, route_repeat=repeat, route_speed_kt=speed_kt)
        self.statusBar().showMessage(f"Route set - {len(waypoints)} waypoint(s), click Start Route to fly it", 5000)

    def _on_airborne_route_start(self, marker_id: int) -> None:
        state = self._airborne_emitter_state.get(marker_id)
        if state is None or not state.get("route"):
            return
        state["speed_kt"] = state.get("route_speed_kt", 80.0)

    def _on_airborne_route_stop(self, marker_id: int) -> None:
        state = self._airborne_emitter_state.get(marker_id)
        if state is not None:
            state["speed_kt"] = 0.0

    def _on_airborne_emitter_tick(self) -> None:
        moved = False
        active_routes = []
        active_patterns = []
        marker_names = {m.id: m.name for m in self._emitter_markers}
        for marker_id, state in self._airborne_emitter_state.items():
            if state["speed_kt"] <= 0:
                continue
            elapsed_sec = _AIRBORNE_EMITTER_TICK_INTERVAL_MS / 1000.0
            if state.get("route"):
                new_lat, new_lon, new_heading, new_index, reached_final = advance_along_route(
                    state["lat"], state["lon"], state["route"], state["route_index"],
                    state["speed_kt"], elapsed_sec, repeat=state["route_repeat"],
                )
                state["route_index"] = new_index
                state["heading_deg"] = new_heading
                if reached_final:
                    state["speed_kt"] = 0.0
            else:
                new_lat, new_lon = advance_airborne_position(
                    state["lat"], state["lon"], state["heading_deg"], state["speed_kt"], elapsed_sec,
                )
            state["lat"], state["lon"] = new_lat, new_lon
            self._marker_store.update_position(marker_id, new_lat, new_lon)
            if self._autopilot is not None:
                self._autopilot.set_airborne_emitter_position(
                    state["slot"], new_lat, new_lon, state["altitude_ft"], state["heading_deg"]
                )
            moved = True
            route = state.get("route")
            distance_to_next_km = None
            if route:
                target_lat, target_lon = route[state["route_index"]]
                distance_to_next_km = haversine_distance_km(new_lat, new_lon, target_lat, target_lon)
                active_routes.append({
                    "marker_id": marker_id,
                    "name": marker_names.get(marker_id, f"Emitter {marker_id}"),
                    "route_index": state["route_index"],
                    "route_len": len(route),
                    "speed_kt": state["speed_kt"],
                    "repeat": state["route_repeat"],
                    "distance_to_next_km": distance_to_next_km,
                })
                # Only routes started from the Patterns tab carry this
                # metadata (see _on_pattern_start_requested) - a route
                # built by hand in the Emitters tab's control dialog has no
                # single defining "kind", so it stays out of this list
                # rather than showing up with blank dimensions.
                if state.get("pattern_kind_label"):
                    active_patterns.append({
                        "marker_id": marker_id,
                        "name": marker_names.get(marker_id, f"Emitter {marker_id}"),
                        "kind_label": state["pattern_kind_label"],
                        "center_lat": state["pattern_center_lat"],
                        "center_lon": state["pattern_center_lon"],
                        "altitude_ft": state["altitude_ft"],
                        "dimensions_text": state["pattern_dims_text"],
                        "speed_kt": state["speed_kt"],
                        "route_index": state["route_index"],
                        "route_len": len(route),
                        "distance_to_next_km": distance_to_next_km,
                    })
            self._emitters_panel.push_live_update(
                marker_id, new_lat, new_lon, state["altitude_ft"], state["heading_deg"], state["speed_kt"],
                state["route_index"] if route else None, len(route) if route else 0, distance_to_next_km,
            )
        self._emitters_panel.refresh_active_routes(active_routes)
        self._patterns_panel.refresh_active_patterns(active_patterns)
        if moved:
            self._refresh_markers()

    # -- FlightGear setup (airborne emitter control script) -------------------

    def _on_fg_home_path_changed(self, path: str) -> None:
        self._settings_store.set_fg_home_path(path)

    def _on_install_emitter_script_requested(self) -> None:
        fg_home = self._settings_store.get_fg_home_path()
        if not fg_home:
            QMessageBox.warning(
                self, "Install Emitter Control Script", "Set FlightGear's home directory first (see Browse above)."
            )
            return
        source = Path(__file__).resolve().parent.parent / "protocol" / "flightcore_emitters.nas"
        dest_dir = Path(fg_home) / "Nasal"
        dest = dest_dir / "flightcore_emitters.nas"
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "Install Emitter Control Script", f"Could not install to {dest}:\n{exc}")
            return
        QMessageBox.information(
            self,
            "Install Emitter Control Script",
            f"Installed to:\n{dest}\n\nRestart FlightGear if it's already running - it loads this on startup.",
        )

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

    def _on_flightgear_launch_requested(self) -> None:
        fgfs_path = self._flightgear_launcher_panel.fgfs_path()
        fg_root = self._flightgear_launcher_panel.fg_root_path()
        terrasync_dir = self._flightgear_launcher_panel.terrasync_dir_path()
        airport = self._flightgear_launcher_panel.airport() or self._settings_store.get_default_airport()
        aircraft = self._flightgear_launcher_panel.aircraft()
        aircraft_dir = self._flightgear_launcher_panel.custom_aircraft_dir()
        if not fgfs_path or not fg_root:
            QMessageBox.warning(
                self, "Launch FlightGear", "Set fgfs.exe and the FG_ROOT data folder first (see Browse above)."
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
        if terrasync_dir:
            try:
                Path(terrasync_dir).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                QMessageBox.critical(self, "Launch FlightGear", f"Could not create TerraSync folder {terrasync_dir}:\n{exc}")
                return
        self._flightgear_launcher.launch(
            fgfs_path, fg_root, airport, terrasync_dir, DEFAULT_SETTINGS, aircraft, aircraft_dir
        )

    def _on_flightgear_render_window_found(self, hwnd: int) -> None:
        self._flightgear_view_container.set_render_window(hwnd)
        # "we should be able to see it working live" reads as wanting this
        # to just appear once ready, not require a manual extra click -
        # setChecked(True) here also drives the stack switch via
        # _on_view_toggle_changed (connected to the button group, not this
        # button specifically).
        self._flightgear_view_button.setChecked(True)

    def _on_flightgear_status_changed(self, status: str) -> None:
        if status not in ("Running", "Starting"):
            self._flightgear_view_container.clear()

    def _on_view_toggle_changed(self, button, checked: bool) -> None:
        if not checked:
            return
        if button is self._map_view_button:
            self._flight_view_stack.setCurrentWidget(self._map_panel)
        elif button is self._flightgear_view_button:
            self._flight_view_stack.setCurrentWidget(self._flightgear_view_container)
            self._flightgear_view_container.activate()

    def _set_active_target(self, lat: float, lon: float, name: str) -> None:
        self._active_target = (lat, lon, name)
        self._target_arrived_notified = False
        self._map_panel.map_view.set_active_target(lat, lon, name)
        self._navigation_panel.set_target(name)

    def _on_clear_target(self) -> None:
        self._active_target = None
        self._waypoint_queue = []
        self._map_panel.map_view.clear_active_target()
        self._navigation_panel.clear()

    def _lookup_airport_coords(self, icao: str) -> tuple[float, float] | None:
        icao = icao.strip().upper()
        if not icao:
            return None
        for marker in self._marker_store.load_all():
            if marker.kind is MarkerKind.AIRPORT and marker.name.split(" ", 1)[0].upper() == icao:
                return marker.lat, marker.lon
        for marker in load_major_airports():
            if marker.name.split(" ", 1)[0].upper() == icao:
                return marker.lat, marker.lon
        return None

    # -- map background --------------------------------------------------------

    def _load_persisted_background(self) -> None:
        background = self._background_store.load()
        if background is not None:
            if not self._map_panel.load_background(background):
                self._background_store.clear()
            return

        # No user-chosen custom image - prefer the real-world tile cache
        # (scripts/fetch_map_tiles.py, session 13) if it's been fetched,
        # since that's real high-resolution imagery covering wherever it
        # was fetched for, not just India. Checking just the top-level zoom
        # subdirectories exist is enough to know there's *something* cached,
        # without an expensive recursive scan of every tile file at startup.
        if DEFAULT_TILE_CACHE_DIR.is_dir() and next(DEFAULT_TILE_CACHE_DIR.iterdir(), None) is not None:
            self._map_panel.set_tile_cache_dir(str(DEFAULT_TILE_CACHE_DIR))
            return

        # Falls back to the older bundled India satellite image if
        # scripts/fetch_india_map.py has been run instead. Both scripts
        # need internet; the app itself never does - it only reads
        # whichever local file(s) those scripts produced, if any.
        if DEFAULT_INDIA_MAP_PATH.exists():
            self._map_panel.load_background(MapBackground(image_path=str(DEFAULT_INDIA_MAP_PATH), **INDIA_BOUNDS))

    def _on_background_changed(self, background: MapBackground | None) -> None:
        if background is None:
            self._background_store.clear()
        else:
            self._background_store.save(background)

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
        self._disconnect()
        self._logger.stop()
        super().closeEvent(event)
