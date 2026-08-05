from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.gui.widgets.map_view import MapView
from fgcore.mapping.background import MapBackground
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
    remove_marker_requested = Signal(int)  # marker id
    clear_markers_requested = Signal()
    fly_to_requested = Signal(float, float, str)  # lat, lon, marker name
    add_to_route_requested = Signal(float, float, str)  # lat, lon, marker name
    # A custom point was placed via the "Add Point" click-on-map tool and
    # named by the user - MainWindow both stores it as a marker and appends
    # it to the Route Manager route so "the flight should take that path"
    # (see MainWindow._on_point_added).
    point_added_requested = Signal(float, float, str)  # lat, lon, name
    background_changed = Signal(object)  # MapBackground, or None when cleared

    def __init__(self, parent=None):
        super().__init__(parent)

        self._current_markers: list[MapMarker] = []
        # Remembers where map_view lives in map_column so fullscreen mode
        # can put it back in the same place on exit - see
        # _enter_fullscreen/_exit_fullscreen.
        self._fullscreen_host: QWidget | None = None

        self.map_view = MapView()
        self.map_view.hover_position_changed.connect(self._on_hover)
        self.map_view.point_clicked.connect(self._on_point_clicked)
        self.map_view.escape_pressed.connect(self._exit_fullscreen)

        self._hover_label = QLabel("lat --, lon --")
        self._hover_label.setObjectName("hoverReadout")

        self._load_map_btn = QPushButton("Load Map...")
        self._load_map_btn.clicked.connect(self._on_load_map_clicked)
        self._clear_map_btn = QPushButton("Clear Map")
        self._clear_map_btn.clicked.connect(self._on_clear_map_clicked)
        self._reset_view_btn = QPushButton("Reset View")
        self._reset_view_btn.clicked.connect(self.map_view.reset_view)
        self._center_aircraft_btn = QPushButton("Center on Aircraft")
        self._center_aircraft_btn.clicked.connect(self.map_view.center_on_aircraft)

        self._zoom_in_btn = QPushButton("+")
        self._zoom_in_btn.setToolTip("Zoom in")
        self._zoom_in_btn.setFixedWidth(32)
        self._zoom_in_btn.clicked.connect(lambda: self.map_view.zoom_by(_ZOOM_BUTTON_FACTOR))
        self._zoom_out_btn = QPushButton("-")
        self._zoom_out_btn.setToolTip("Zoom out")
        self._zoom_out_btn.setFixedWidth(32)
        self._zoom_out_btn.clicked.connect(lambda: self.map_view.zoom_by(1 / _ZOOM_BUTTON_FACTOR))

        self._lock_map_btn = QPushButton("Lock Map")
        self._lock_map_btn.setCheckable(True)
        self._lock_map_btn.setToolTip("Disable wheel-zoom and drag-pan, so the view can't be nudged by accident.")
        self._lock_map_btn.toggled.connect(self._on_lock_toggled)

        self._add_point_btn = QPushButton("Add Point")
        self._add_point_btn.setCheckable(True)
        self._add_point_btn.setToolTip(
            "Click this, then click anywhere on the map to add a named point there "
            "and append it to the Route Manager's route."
        )
        self._add_point_btn.toggled.connect(self._on_add_point_toggled)

        self._fullscreen_btn = QPushButton("Fullscreen")
        self._fullscreen_btn.setCheckable(True)
        self._fullscreen_btn.setToolTip("Expand just the map to fill the screen. Esc or click again to exit.")
        self._fullscreen_btn.toggled.connect(self._on_fullscreen_toggled)

        map_toolbar = QHBoxLayout()
        map_toolbar.addWidget(self._hover_label)
        map_toolbar.addStretch(1)
        map_toolbar.addWidget(self._zoom_out_btn)
        map_toolbar.addWidget(self._zoom_in_btn)
        map_toolbar.addWidget(self._lock_map_btn)
        map_toolbar.addWidget(self._add_point_btn)
        map_toolbar.addWidget(self._fullscreen_btn)
        map_toolbar.addWidget(self._load_map_btn)
        map_toolbar.addWidget(self._clear_map_btn)
        map_toolbar.addWidget(self._reset_view_btn)
        map_toolbar.addWidget(self._center_aircraft_btn)

        self._show_aircraft_check = QCheckBox("Aircraft && Trail")
        self._show_aircraft_check.setChecked(True)
        self._show_aircraft_check.toggled.connect(self.map_view.set_show_aircraft_trail)
        self._show_markers_check = QCheckBox("Points on Map")
        self._show_markers_check.setChecked(True)
        self._show_markers_check.toggled.connect(self.map_view.set_show_markers)

        map_display_toggles = QHBoxLayout()
        map_display_toggles.addWidget(QLabel("Show:"))
        map_display_toggles.addWidget(self._show_aircraft_check)
        map_display_toggles.addWidget(self._show_markers_check)
        map_display_toggles.addStretch(1)

        self._map_toolbar_layout = map_toolbar
        self._map_display_toggles_layout = map_display_toggles

        self._map_column_widget = QWidget()
        map_column = QVBoxLayout(self._map_column_widget)
        map_column.setContentsMargins(0, 0, 0, 0)
        map_column.addLayout(map_toolbar)
        map_column.addLayout(map_display_toggles)
        map_column.addWidget(self.map_view, stretch=1)

        # -- marker list --------------------------------------------------------

        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(["Type", "Name", "Lat", "Lon"])
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        # Name is the one column whose content varies wildly in length (an
        # airport's full name vs. a short waypoint label) - it gets the
        # stretch. Lat/Lon are always ~8 digits, Type is a handful of words;
        # fixing those keeps Name from being squeezed to nothing while also
        # keeping Lat/Lon from being pushed off the edge of the table.
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        self._table.setColumnWidth(2, 80)
        self._table.setColumnWidth(3, 80)

        self._fly_to_button = QPushButton("Fly To")
        self._fly_to_button.setToolTip(
            "Set the heading bug toward the selected point (does not engage "
            "the autopilot - apply Heading Hold yourself once it's pointed right)."
        )
        self._fly_to_button.clicked.connect(self._on_fly_to_clicked)
        self._add_to_route_button = QPushButton("Add to Route")
        self._add_to_route_button.setToolTip(
            "Append the selected point to the Route Manager as a waypoint "
            "(by ICAO if it's a loaded airport, otherwise by coordinates)."
        )
        self._add_to_route_button.clicked.connect(self._on_add_to_route_clicked)
        self._remove_button = QPushButton("Remove Selected")
        self._remove_button.clicked.connect(self._on_remove_clicked)
        self._clear_all_button = QPushButton("Clear All")
        self._clear_all_button.clicked.connect(self._on_clear_all_clicked)

        list_buttons_row = QHBoxLayout()
        list_buttons_row.addWidget(self._fly_to_button)
        list_buttons_row.addWidget(self._add_to_route_button)
        list_buttons_row.addWidget(self._remove_button)
        list_buttons_row.addWidget(self._clear_all_button)

        list_hint = QLabel(
            'Custom points ("Add Point" above) and emitters live here. '
            "Airports are searched and added from the Route Manager section instead."
        )
        list_hint.setWordWrap(True)
        list_hint.setObjectName("hoverReadout")

        list_group = QGroupBox("Points on Map")
        list_layout = QVBoxLayout(list_group)
        list_layout.addWidget(list_hint)
        list_layout.addWidget(self._table)
        list_layout.addLayout(list_buttons_row)

        self._list_group = list_group

        self._root_layout = QHBoxLayout(self)
        self._root_layout.addWidget(self._map_column_widget, stretch=3)
        self._root_layout.addWidget(list_group, stretch=1)

    # -- zoom / lock / add-point / fullscreen -----------------------------------

    def _on_lock_toggled(self, checked: bool) -> None:
        self.map_view.set_locked(checked)
        self._lock_map_btn.setText("Map Locked" if checked else "Lock Map")

    def _on_add_point_toggled(self, checked: bool) -> None:
        self.map_view.arm_add_point(checked)
        self._add_point_btn.setText("Click the map..." if checked else "Add Point")

    def _on_point_clicked(self, lat: float, lon: float) -> None:
        # The click already disarmed MapView's add-point mode - reflect that
        # in the button without re-triggering _on_add_point_toggled's own
        # arm_add_point(True) call.
        self._add_point_btn.blockSignals(True)
        self._add_point_btn.setChecked(False)
        self._add_point_btn.blockSignals(False)
        self._add_point_btn.setText("Add Point")

        name, ok = QInputDialog.getText(self, "Add Point", "Name this point:", text="Custom Point")
        if not ok:
            return
        name = name.strip() or "Custom Point"
        self.point_added_requested.emit(lat, lon, name)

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
        self._root_layout.insertWidget(0, self._map_column_widget, 3)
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
            self, "Load Map Image", "", "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if not path:
            return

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

    # -- map interaction --------------------------------------------------------

    def _on_hover(self, lat: float, lon: float) -> None:
        self._hover_label.setText(f"lat {lat:.4f}, lon {lon:.4f}")

    # -- remove / clear ------------------------------------------------------------

    def _on_remove_clicked(self) -> None:
        row = self._table.currentRow()
        if row < 0:
            return
        marker_id = self._table.item(row, 0).data(Qt.UserRole)
        if marker_id is not None:
            self.remove_marker_requested.emit(int(marker_id))

    def _on_fly_to_clicked(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._current_markers):
            QMessageBox.information(self, "Fly To", "Select a point in the list first.")
            return
        marker = self._current_markers[row]
        self.fly_to_requested.emit(marker.lat, marker.lon, marker.name)

    def _on_add_to_route_clicked(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._current_markers):
            QMessageBox.information(self, "Add to Route", "Select a point in the list first.")
            return
        marker = self._current_markers[row]
        self.add_to_route_requested.emit(marker.lat, marker.lon, marker.name)

    def _on_clear_all_clicked(self) -> None:
        if self._table.rowCount() == 0:
            return
        answer = QMessageBox.question(
            self,
            "Clear All Points",
            f"Remove all {self._table.rowCount()} points from the map? This cannot be undone.",
        )
        if answer == QMessageBox.Yes:
            self.clear_markers_requested.emit()

    # -- state sync (called by MainWindow after any add/remove) ------------------

    def set_markers(self, markers: list[MapMarker]) -> None:
        self._current_markers = markers
        self.map_view.set_markers(markers)

        self._table.setSortingEnabled(False)
        self._table.setRowCount(len(markers))
        for row, marker in enumerate(markers):
            type_item = QTableWidgetItem(marker.kind.display_name)
            type_item.setData(Qt.UserRole, marker.id)
            self._table.setItem(row, 0, type_item)
            self._table.setItem(row, 1, QTableWidgetItem(marker.name))
            self._table.setItem(row, 2, QTableWidgetItem(f"{marker.lat:.5f}"))
            self._table.setItem(row, 3, QTableWidgetItem(f"{marker.lon:.5f}"))
