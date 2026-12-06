from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog
from fgcore.gui.widgets.map_view import MapView
from fgcore.gui.widgets.scenario_options_tree import ScenarioOptionsTree
from fgcore.mapping.background import MapBackground
from fgcore.mapping.geotiff_bounds import read_geographic_bounds
from fgcore.mapping.models import MapMarker

# Wheel-zoom uses 1.15 per notch (map_view.py); the +/- buttons use a
# slightly larger step since a button click is a single deliberate action
# rather than a continuous scroll.
_ZOOM_BUTTON_FACTOR = 1.3


class _MapBoundsDialog(QDialog):
    """Asks for the geographic coordinates of a loaded image's edges."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Map Bounds")

        self.max_lat_spin = QDoubleSpinBox()
        self.max_lat_spin.setRange(-90.0, 90.0)
        self.max_lat_spin.setDecimals(6)
        self.min_lat_spin = QDoubleSpinBox()
        self.min_lat_spin.setRange(-90.0, 90.0)
        self.min_lat_spin.setDecimals(6)
        self.min_lon_spin = QDoubleSpinBox()
        self.min_lon_spin.setRange(-180.0, 180.0)
        self.min_lon_spin.setDecimals(6)
        self.max_lon_spin = QDoubleSpinBox()
        self.max_lon_spin.setRange(-180.0, 180.0)
        self.max_lon_spin.setDecimals(6)

        form = QFormLayout()
        form.addRow("Top edge latitude:", self.max_lat_spin)
        form.addRow("Bottom edge latitude:", self.min_lat_spin)
        form.addRow("Left edge longitude:", self.min_lon_spin)
        form.addRow("Right edge longitude:", self.max_lon_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Enter the geographic coordinates of the image's edges:"))
        layout.addLayout(form)
        layout.addWidget(buttons)

    def bounds(self) -> dict:
        return {
            "min_lat": self.min_lat_spin.value(),
            "max_lat": self.max_lat_spin.value(),
            "min_lon": self.min_lon_spin.value(),
            "max_lon": self.max_lon_spin.value(),
        }


class MapPanel(QWidget):
    # A waypoint was placed via the map's right-click "Add Waypoint Here"
    # and named by the user - MainWindow both stores it as a marker and
    # appends it to the Route Manager route so "the flight should take
    # that path" (see MainWindow._on_point_added).
    point_added_requested = Signal(float, float, str)  # lat, lon, name
    # An emitter was placed via the map's right-click "Add Emitter" submenu
    # - see MainWindow._on_emitter_added. Args: lat, lon, kind, name,
    # range_km (float or None), mast_height_agl_m, radar_preset_id (str or
    # None), eoir_sensor_preset_id (str or None), facing_deg (float or
    # None), sector_width_deg (float or None).
    # 11th arg: radar_rf_params (dict | None) - AddEmitterDialog.
    # radar_rf_params()'s bundled 8 real-RF fields, or None. Bundled as
    # one dict rather than 8 more positional floats - this signal had
    # already grown from 8 to 10 args for facing_deg/sector_width_deg;
    # growing it to 18 for 8 more individually-optional fields would make
    # every call site an unreadable wall of positional floats.
    emitter_added_requested = Signal(float, float, object, str, object, float, object, object, object, object, object)

    # Set by MainWindow via set_platform_defaults_provider: called with the
    # MarkerKind being placed, returns that kind's Platform Profile
    # (radar_preset_id, eoir_preset_id) to pre-fill AddEmitterDialog with.
    # None (not wired) = no pre-fill, the dialog's own "None" defaults.
    _platform_defaults_provider = None
    background_changed = Signal(object)  # MapBackground, or None when cleared
    # Right-click directly on a marker and choose "Remove" - see
    # MapView.marker_remove_requested's docstring/contextMenuEvent.
    marker_remove_requested = Signal(int)  # marker id
    # "Fly Pattern Here" - passed straight through from MapView, no naming
    # dialog needed (MainWindow generates a name from the pattern kind)
    # unlike point_added_requested/emitter_added_requested above. See
    # MainWindow._on_pattern_context_requested.
    pattern_context_requested = Signal(float, float, str, bool)  # lat, lon, kind, fly_with_sut
    # Standoff Orbit's target-click / Straight-Line Run's two-click capture -
    # passed straight through from MapView, same shape as pattern_context_
    # requested above. See MainWindow._on_standoff_orbit_target_requested/
    # _on_straight_line_run_requested.
    standoff_orbit_target_requested = Signal(int, bool)  # marker_id, fly_with_sut
    straight_line_run_requested = Signal(float, float, float, float, bool)  # lat_a, lon_a, lat_b, lon_b, fly_with_sut
    multi_point_route_requested = Signal(list, bool)  # [(lat, lon), ...], fly_with_sut
    # "Add Route Waypoint To" - passed straight through from MapView, same
    # shape as pattern_context_requested above. See MainWindow's wiring to
    # EmittersPanel.add_route_waypoint.
    emitter_waypoint_context_requested = Signal(int, float, float)  # marker_id, lat, lon
    # Map-based quick access to the Patterns tab's own Stop SUT Pattern /
    # per-emitter stop actions. See MapView's identically-named signals for
    # the full story.
    sut_pattern_stop_requested = Signal()
    emitter_pattern_stop_requested = Signal(int)  # marker id
    # "Save Scenario..."/"Load Scenario..." toolbar buttons - see
    # MainWindow._on_scenario_save_requested.
    scenario_save_requested = Signal(str)  # scenario name, as typed
    scenario_load_requested = Signal(str)  # absolute path to the chosen .json file
    # "Start Scenario Here" (Simulation Mode only) - passed straight
    # through from MapView, see that signal's own docstring.
    simulation_start_requested = Signal(float, float)  # lat, lon

    def __init__(self, parent=None):
        super().__init__(parent)

        # Remembers where map_view lives in map_column so fullscreen mode
        # can put it back in the same place on exit - see
        # _enter_fullscreen/_exit_fullscreen.
        self._fullscreen_host: QWidget | None = None
        # Overridden by MainWindow via set_scenarios_dir() with the real
        # repo-root-anchored SCENARIOS_DIR right after construction - this
        # plain relative default only matters if that call is ever skipped.
        self._scenarios_dir = "scenarios"

        self.map_view = MapView()
        self.map_view.setToolTip(
            "Right-click to add a waypoint or emitter here, or Fly Pattern Here.\n"
            "Or drag an emitter button below onto the map, or click one then "
            "click the map.\n"
            "An emitter added this way is stationary - for one that flies a pattern, "
            "use the Fly Pattern Here submenu or the Patterns tab.\n"
            'Any existing airborne emitter can fly a multi-point route too: right-click '
            'anywhere and choose "Add Route Waypoint To" -> that emitter, repeated for '
            "each point. Its control dialog isn't required first - opens on its own.\n"
            'The main aircraft (SUT) can do the same with repeated "Add Waypoint Here" - '
            "each one queues behind the last, building a multi-waypoint route too."
        )
        self.map_view.hover_position_changed.connect(self._on_hover)
        self.map_view.waypoint_context_requested.connect(self._on_waypoint_context)
        self.map_view.emitter_context_requested.connect(self._on_emitter_context)
        self.map_view.marker_remove_requested.connect(self.marker_remove_requested)
        self.map_view.pattern_context_requested.connect(self.pattern_context_requested)
        self.map_view.standoff_orbit_target_requested.connect(self.standoff_orbit_target_requested)
        self.map_view.straight_line_run_requested.connect(self.straight_line_run_requested)
        self.map_view.multi_point_route_requested.connect(self.multi_point_route_requested)
        self.map_view.emitter_waypoint_context_requested.connect(self.emitter_waypoint_context_requested)
        self.map_view.sut_pattern_stop_requested.connect(self.sut_pattern_stop_requested)
        self.map_view.emitter_pattern_stop_requested.connect(self.emitter_pattern_stop_requested)
        self.map_view.simulation_start_requested.connect(self.simulation_start_requested)
        self.map_view.escape_pressed.connect(self._exit_fullscreen)

        # Drag-onto-map / click-to-place alternative to the right-click
        # "Add Emitter"/"Fly Pattern Here" submenus - see
        # scenario_options_tree.py's own module docstring. All paths end
        # up at the same _on_emitter_context (or MapView's own pattern/
        # standoff-orbit/straight-line-run signals) below, so there's no
        # separate placement logic to keep in sync.
        self._scenario_options_tree = ScenarioOptionsTree()
        self._scenario_options_tree.armed_kind_changed.connect(self.map_view.set_armed_emitter_kind)
        self._scenario_options_tree.armed_pattern_changed.connect(self.map_view.set_armed_pattern)
        self._scenario_options_tree.armed_standoff_orbit_changed.connect(self.map_view.set_armed_standoff_orbit)
        self._scenario_options_tree.armed_straight_line_run_changed.connect(self.map_view.set_armed_straight_line_run)
        self.map_view.armed_kind_consumed.connect(self._scenario_options_tree.clear_armed)

        self._hover_label = QLabel("lat --, lon --")
        self._hover_label.setObjectName("hoverReadout")

        # Basemap layer switcher - three mutually exclusive checkable
        # buttons (QButtonGroup, not a QComboBox, per the user's own
        # choice) over the three independent tile caches map_view.py now
        # keeps (see MapView.set_map_layer). "Satellite" matches today's
        # only-ever-existed default, so it starts checked; the other two
        # just show map_view.py's own "no cached tiles" hint until their
        # layer is actually fetched via fetch_map_tiles.py.
        self._layer_satellite_btn = QPushButton("Satellite")
        self._layer_satellite_btn.setCheckable(True)
        self._layer_satellite_btn.setChecked(True)
        self._layer_standard_btn = QPushButton("Standard")
        self._layer_standard_btn.setCheckable(True)
        self._layer_terrain_btn = QPushButton("Terrain")
        self._layer_terrain_btn.setCheckable(True)
        self._layer_button_group = QButtonGroup(self)
        self._layer_button_group.setExclusive(True)
        self._layer_button_group.addButton(self._layer_satellite_btn)
        self._layer_button_group.addButton(self._layer_standard_btn)
        self._layer_button_group.addButton(self._layer_terrain_btn)
        self._layer_satellite_btn.clicked.connect(lambda: self.map_view.set_map_layer("satellite"))
        self._layer_standard_btn.clicked.connect(lambda: self.map_view.set_map_layer("standard"))
        self._layer_terrain_btn.clicked.connect(lambda: self.map_view.set_map_layer("terrain"))

        # "Load Map" and "Load Scenario" sit side by side with similar
        # enough names ("Map" vs "Scenario") that it's easy to click the
        # wrong one expecting the other's behavior - tooltips spell out
        # the actual difference: a background IMAGE only, vs. the FULL
        # saved state (every emitter, SUT position, patterns/routes).
        self._load_map_btn = QPushButton("Load Map...")
        self._load_map_btn.setToolTip("Loads a background image only (a satellite photo or chart) - does not touch emitters, the SUT, or routes.")
        self._load_map_btn.clicked.connect(self._on_load_map_clicked)
        self._clear_map_btn = QPushButton("Clear Map")
        self._clear_map_btn.setToolTip("Clears a loaded background image, restoring the default tile cache/basemap - does not touch emitters, the SUT, or routes.")
        self._clear_map_btn.clicked.connect(self._on_clear_map_clicked)
        self._save_scenario_btn = QPushButton("Save Scenario...")
        self._save_scenario_btn.setToolTip("Saves the FULL current state to a file: every emitter, the SUT's position, patterns/routes, and the loaded background image.")
        self._save_scenario_btn.clicked.connect(self._on_save_scenario_clicked)
        self._load_scenario_btn = QPushButton("Load Scenario...")
        self._load_scenario_btn.setToolTip("Loads a FULL saved state from a file: every emitter, the SUT's position, patterns/routes, and its background image - replaces what's on the map now.")
        self._load_scenario_btn.clicked.connect(self._on_load_scenario_clicked)
        self._reset_view_btn = QPushButton("Reset View")
        self._reset_view_btn.clicked.connect(self.map_view.reset_view)
        self._center_aircraft_btn = QPushButton("Center on Aircraft")
        self._center_aircraft_btn.clicked.connect(self.map_view.center_on_aircraft)

        # A plain QPushButton at a fixed 32px width doesn't work for a
        # single-character label here: the app-wide QPushButton QSS rule
        # (theme.qss) pads every button 16px on each side (32px total),
        # leaving zero pixels for the glyph to render in. A generic
        # "Reset View"-style button never hits this because its longer text
        # is always wider than the fixed padding, but a single "+"/"-"
        # character is short enough to be swallowed by it entirely. The
        # "mapZoomButton" object name (theme.qss) gives these much tighter
        # padding and a fixed square size instead, so the glyph has room to
        # draw.
        self._zoom_in_btn = QPushButton("+")
        self._zoom_in_btn.setObjectName("mapZoomButton")
        self._zoom_in_btn.setToolTip("Zoom in")
        self._zoom_in_btn.setFixedSize(30, 30)
        self._zoom_in_btn.clicked.connect(lambda: self.map_view.zoom_by(_ZOOM_BUTTON_FACTOR))
        self._zoom_out_btn = QPushButton("-")
        self._zoom_out_btn.setObjectName("mapZoomButton")
        self._zoom_out_btn.setToolTip("Zoom out")
        self._zoom_out_btn.setFixedSize(30, 30)
        self._zoom_out_btn.clicked.connect(lambda: self.map_view.zoom_by(1 / _ZOOM_BUTTON_FACTOR))

        self._lock_map_btn = QPushButton("Lock Map")
        self._lock_map_btn.setCheckable(True)
        self._lock_map_btn.setToolTip("Disable wheel-zoom and drag-pan, so the view can't be nudged by accident.")
        self._lock_map_btn.toggled.connect(self._on_lock_toggled)

        self._fullscreen_btn = QPushButton("Fullscreen")
        self._fullscreen_btn.setCheckable(True)
        self._fullscreen_btn.setToolTip("Expand just the map to fill the screen. Esc or click again to exit.")
        self._fullscreen_btn.toggled.connect(self._on_fullscreen_toggled)

        map_toolbar = QHBoxLayout()
        map_toolbar.addWidget(self._hover_label)
        map_toolbar.addStretch(1)
        map_toolbar.addWidget(self._layer_satellite_btn)
        map_toolbar.addWidget(self._layer_standard_btn)
        map_toolbar.addWidget(self._layer_terrain_btn)
        map_toolbar.addWidget(self._zoom_out_btn)
        map_toolbar.addWidget(self._zoom_in_btn)
        map_toolbar.addWidget(self._lock_map_btn)
        map_toolbar.addWidget(self._fullscreen_btn)
        map_toolbar.addWidget(self._load_map_btn)
        map_toolbar.addWidget(self._clear_map_btn)
        map_toolbar.addWidget(self._save_scenario_btn)
        map_toolbar.addWidget(self._load_scenario_btn)
        map_toolbar.addWidget(self._reset_view_btn)
        map_toolbar.addWidget(self._center_aircraft_btn)

        self._show_aircraft_check = QCheckBox("Aircraft && Trail")
        self._show_aircraft_check.setChecked(True)
        self._show_aircraft_check.toggled.connect(self.map_view.set_show_aircraft_trail)
        # Separate from the aircraft's own trail toggle above since you
        # might want to see where every emitter has been without the
        # aircraft's own (often much longer/busier) trail cluttering the
        # same view.
        self._show_emitter_trails_check = QCheckBox("Emitter Trails")
        self._show_emitter_trails_check.setChecked(True)
        self._show_emitter_trails_check.toggled.connect(self.map_view.set_show_emitter_trails)
        self._show_markers_check = QCheckBox("Points on Map")
        self._show_markers_check.setChecked(True)
        self._show_markers_check.toggled.connect(self.map_view.set_show_markers)
        # "Replay" hides the loaded session's route/position/replayed-
        # emitters layer as one group (unchecking it does NOT pause/stop
        # playback, only what's drawn) rather than exposing each of those
        # three separately, since they only ever make sense together as
        # "the recording."
        self._show_patterns_check = QCheckBox("Planned Patterns")
        self._show_patterns_check.setChecked(True)
        self._show_patterns_check.toggled.connect(self.map_view.set_show_pattern_previews)
        self._show_replay_check = QCheckBox("Replay")
        self._show_replay_check.setChecked(True)
        self._show_replay_check.setToolTip(
            "Hides the loaded replay session's route/position/emitters from the map - "
            "does not pause or stop the replay itself, only what's drawn."
        )
        self._show_replay_check.toggled.connect(self.map_view.set_show_replay)

        map_display_toggles = QHBoxLayout()
        map_display_toggles.addWidget(QLabel("Show:"))
        map_display_toggles.addWidget(self._show_aircraft_check)
        map_display_toggles.addWidget(self._show_emitter_trails_check)
        map_display_toggles.addWidget(self._show_markers_check)
        map_display_toggles.addWidget(self._show_patterns_check)
        map_display_toggles.addWidget(self._show_replay_check)
        map_display_toggles.addStretch(1)

        self._map_toolbar_layout = map_toolbar
        self._map_display_toggles_layout = map_display_toggles

        # Every core map action (Add Waypoint, Add Emitter, Fly Pattern
        # Here, Add Route Waypoint To, Remove) lives ONLY behind a
        # right-click context menu (see map_view.py's own
        # contextMenuEvent) - there is no toolbar button or menu-bar
        # entry for any of it, and nothing on screen told a first-time
        # user that right-clicking the map does anything at all. Same
        # fix the Emitters tab's own hint label (just above its live
        # table) already uses for its own "right-click to add" gap.
        self._context_menu_hint = QLabel(
            "Right-click anywhere on the map to add a waypoint, emitter, "
            "or fly a pattern here - every placement action starts there. "
            "Or use the emitter buttons below: drag one onto the map, or "
            "click one then click the map."
        )
        self._context_menu_hint.setWordWrap(True)
        self._context_menu_hint.setObjectName("hoverReadout")

        self._map_column_widget = QWidget()
        map_column = QVBoxLayout(self._map_column_widget)
        map_column.setContentsMargins(0, 0, 0, 0)
        map_column.addLayout(map_toolbar)
        map_column.addWidget(self._scenario_options_tree)
        map_column.addLayout(map_display_toggles)
        map_column.addWidget(self._context_menu_hint)
        map_column.addWidget(self.map_view, stretch=1)

        # No side list/table of markers: "Add Point" appends straight into
        # the route, and airports are found via Route Manager's picker
        # instead of a bulk map-marker load, so a separate marker list
        # would be redundant. Markers still render on the map itself
        # (glyphs, via map_view.set_markers below); management
        # (remove/clear) can be added later if it turns out to be needed
        # without the table.
        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.addWidget(self._map_column_widget)

    # -- zoom / lock / right-click add / fullscreen -----------------------------

    def _on_lock_toggled(self, checked: bool) -> None:
        self.map_view.set_locked(checked)
        self._lock_map_btn.setText("Map Locked" if checked else "Lock Map")

    def _on_waypoint_context(self, lat: float, lon: float) -> None:
        name, ok = QInputDialog.getText(self, "Add Waypoint", "Name this waypoint:", text="Waypoint")
        if not ok:
            return
        name = name.strip() or "Waypoint"
        self.point_added_requested.emit(lat, lon, name)

    def _on_emitter_context(self, lat: float, lon: float, kind) -> None:
        radar_default, eoir_default = None, None
        if self._platform_defaults_provider is not None:
            radar_default, eoir_default = self._platform_defaults_provider(kind)
        dialog = AddEmitterDialog(
            kind, self, default_radar_preset_id=radar_default, default_eoir_preset_id=eoir_default,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        name = dialog.name() or kind.display_name
        self.emitter_added_requested.emit(
            lat, lon, kind, name, dialog.range_km(), dialog.mast_height_agl_m(),
            dialog.radar_preset_id(), dialog.eoir_sensor_preset_id(),
            dialog.facing_deg(), dialog.sector_width_deg(),
            dialog.radar_rf_params(),
        )

    def _on_fullscreen_toggled(self, checked: bool) -> None:
        if checked:
            self._enter_fullscreen()
        else:
            self._exit_fullscreen()

    def _enter_fullscreen(self) -> None:
        if self._fullscreen_host is not None:
            return
        self._root_layout.removeWidget(self._map_column_widget)
        host = QWidget()
        host.setWindowFlag(Qt.Window)
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.addWidget(self._map_column_widget)
        self._fullscreen_host = host
        self._fullscreen_btn.blockSignals(True)
        self._fullscreen_btn.setChecked(True)
        self._fullscreen_btn.blockSignals(False)
        self._fullscreen_btn.setText("Exit Fullscreen")
        host.showFullScreen()
        self.map_view.setFocus()

    def _exit_fullscreen(self) -> None:
        if self._fullscreen_host is None:
            return
        self._fullscreen_host.layout().removeWidget(self._map_column_widget)
        self._root_layout.insertWidget(0, self._map_column_widget)
        self._fullscreen_host.close()
        self._fullscreen_host.deleteLater()
        self._fullscreen_host = None
        self._fullscreen_btn.blockSignals(True)
        self._fullscreen_btn.setChecked(False)
        self._fullscreen_btn.blockSignals(False)
        self._fullscreen_btn.setText("Fullscreen")

    # -- map background --------------------------------------------------------

    def load_background(self, background: MapBackground) -> bool:
        """Applies a previously-saved background. Returns False (and leaves
        the map unchanged) if the image can no longer be loaded."""
        try:
            self.map_view.set_background_image(
                background.image_path,
                {
                    "min_lat": background.min_lat,
                    "max_lat": background.max_lat,
                    "min_lon": background.min_lon,
                    "max_lon": background.max_lon,
                },
            )
        except ValueError:
            return False
        return True

    def _on_load_map_clicked(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Map Image", "", "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)"
        )
        if not path:
            return

        # A .tif/.tiff may carry its own real-world georeferencing (common
        # for a map exported/cropped from GIS software) - auto-detect and
        # skip the manual dialog when it does. BMP/PNG/JPG never carry this
        # kind of metadata, and a .tif with no georeferencing (or a
        # projected CRS this module doesn't attempt to reproject) falls
        # through to the same manual dialog those formats always use.
        bounds = None
        if path.lower().endswith((".tif", ".tiff")):
            bounds = read_geographic_bounds(path)
            if bounds is not None:
                QMessageBox.information(
                    self,
                    "Map bounds detected",
                    "Detected geographic bounds from this GeoTIFF's own georeferencing:\n\n"
                    f"Top: {bounds['max_lat']:.6f}\n"
                    f"Bottom: {bounds['min_lat']:.6f}\n"
                    f"Left: {bounds['min_lon']:.6f}\n"
                    f"Right: {bounds['max_lon']:.6f}",
                )

        if bounds is None:
            dialog = _MapBoundsDialog(self)
            if dialog.exec() != QDialog.Accepted:
                return
            bounds = dialog.bounds()
            if bounds["min_lat"] >= bounds["max_lat"] or bounds["min_lon"] >= bounds["max_lon"]:
                QMessageBox.critical(self, "Load Map failed", "Bottom/left edges must be less than top/right edges.")
                return

        try:
            self.map_view.set_background_image(path, bounds)
        except ValueError as exc:
            QMessageBox.critical(self, "Load Map failed", str(exc))
            return

        self.background_changed.emit(MapBackground(image_path=path, **bounds))

    def _on_clear_map_clicked(self) -> None:
        self.map_view.clear_background_image()
        self.background_changed.emit(None)

    def _on_save_scenario_clicked(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Scenario", "Scenario name:")
        if not ok or not name.strip():
            return
        self.scenario_save_requested.emit(name.strip())

    def _on_load_scenario_clicked(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load Scenario", self._scenarios_dir, "Scenario files (*.json)")
        if not path:
            return
        self.scenario_load_requested.emit(path)

    def set_scenarios_dir(self, path: str) -> None:
        """MainWindow calls this once at startup with SCENARIOS_DIR
        (anchored to the repo root) so the Load Scenario dialog opens
        there regardless of the process's current working directory -
        same pattern as set_tile_cache_dir below. Defaults to the plain
        "scenarios" relative path above until this is called, so the
        dialog still opens somewhere sane if a caller ever forgets to."""
        self._scenarios_dir = path

    # -- map interaction --------------------------------------------------------

    def _on_hover(self, lat: float, lon: float) -> None:
        # 6 decimals (~11cm) matches the precision used everywhere else
        # coordinates are shown/edited (the Emitters table, route waypoint
        # editing).
        self._hover_label.setText(f"lat {lat:.6f}, lon {lon:.6f}")

    # -- state sync (called by MainWindow after any add/remove) ------------------

    def set_markers(self, markers: list[MapMarker]) -> None:
        self.map_view.set_markers(markers)

    def set_reference_markers(self, markers: list[MapMarker]) -> None:
        self.map_view.set_reference_markers(markers)

    def set_sut_pattern_preview(self, points: list[tuple[float, float]]) -> None:
        self.map_view.set_sut_pattern_preview(points)

    def clear_sut_pattern_preview(self) -> None:
        self.map_view.clear_sut_pattern_preview()

    def set_sut_pattern_start(self, lat: float, lon: float) -> None:
        self.map_view.set_sut_pattern_start(lat, lon)

    def clear_sut_pattern_start(self) -> None:
        self.map_view.clear_sut_pattern_start()

    def set_emitter_pattern_preview(self, marker_id: int, points: list[tuple[float, float]]) -> None:
        self.map_view.set_emitter_pattern_preview(marker_id, points)

    def clear_emitter_pattern_preview(self, marker_id: int) -> None:
        self.map_view.clear_emitter_pattern_preview(marker_id)

    def clear_all_emitter_pattern_previews(self) -> None:
        self.map_view.clear_all_emitter_pattern_previews()

    def set_tile_cache_dir(self, path: str | None) -> None:
        self.map_view.set_tile_cache_dir(path)

    def set_simulation_mode_active(self, active: bool) -> None:
        self.map_view.set_simulation_mode_active(active)

    def set_layer_tile_cache_dir(self, layer: str, path: str | None) -> None:
        self.map_view.set_layer_tile_cache_dir(layer, path)

    def set_label_tile_cache_dir(self, path: str | None) -> None:
        self.map_view.set_label_tile_cache_dir(path)

    def set_route_waypoint_targets_provider(self, provider) -> None:
        self.map_view.set_route_waypoint_targets_provider(provider)

    def set_platform_defaults_provider(self, provider) -> None:
        """provider(kind: MarkerKind) -> (radar_preset_id | None,
        eoir_preset_id | None), queried fresh every time Add Emitter opens
        so a Platform Library change applies to the very next placement."""
        self._platform_defaults_provider = provider

    def set_replay_route(self, points: list[tuple[float, float]]) -> None:
        self.map_view.set_replay_route(points)

    def set_replay_position(self, lat: float, lon: float, heading_deg: float) -> None:
        self.map_view.set_replay_position(lat, lon, heading_deg)

    def set_replay_emitters(self, entries: dict) -> None:
        self.map_view.set_replay_emitters(entries)

    def clear_replay(self) -> None:
        self.map_view.clear_replay()
