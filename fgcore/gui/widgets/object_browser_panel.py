"""ObjectBrowserPanel - the Object Browser dock (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 4): a tree with the
scenario at the root ("Scenario - <name>"), then the SUT (always shown,
with a "Route" row below it that opens SUT Properties > Route), then the
groups Aircraft (airborne emitters), Facilities (static emitters), Ships,
Marine craft and Map points (waypoints, destinations, airports). Each
emitter's sensors are child rows ("Radar - <preset>", "EOIR sensor -
<preset>"). Groups with nothing in them are hidden.

Row ids: a marker row (and its sensor rows) carries the marker id (always
>= 1); the scenario, SUT and SUT route rows carry SCENARIO_OBJECT_ID,
SUT_OBJECT_ID and SUT_ROUTE_OBJECT_ID. Group rows aren't objects.

Selecting a row emits object_selected (a sensor row selects its
platform); MainWindow mirrors that onto the map, and map clicks come back
through set_selected_marker, which selects without re-emitting. Double-
click or Properties... opens the object's Properties window. Marker rows
also have Rename..., Delete and Zoom To, plus Follow in 3D for airborne
emitters; the SUT row has Zoom To.

refresh() is called on every airborne-emitter tick (250 ms), so it
rebuilds the tree only when its structure changed (an object added,
removed or renamed, a sensor changed); otherwise it only rewrites the
Position column, keeping the selection, an open context menu and
collapsed groups untouched. A rebuild restores the selection and the
collapsed groups.

Display only: every object lives in MainWindow's MarkerStore, and this
panel keeps no copy beyond what's needed to draw the tree."""

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QMenu, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from fgcore.gui.icons import icon
from fgcore.mapping.emitter_identity import EmitterIdentityRegistry
from fgcore.mapping.models import MapMarker, MarkerKind

# Ids of the rows that aren't markers, used in this panel's signals (real
# marker ids start at 1, so these never collide).
SUT_OBJECT_ID = -1
SCENARIO_OBJECT_ID = -2
SUT_ROUTE_OBJECT_ID = -3

# (group key, label, marker kinds, icon name) in display order. Map
# points use one icon per kind (_POINT_ICONS) since the group mixes kinds.
_GROUPS = (
    ("aircraft", "Aircraft", (MarkerKind.EMITTER_AIRBORNE,), "aircraft"),
    ("facilities", "Facilities", (MarkerKind.EMITTER_STATIC,), "facility"),
    ("ships", "Ships", (MarkerKind.EMITTER_SHIP,), "ship"),
    ("marine", "Marine craft", (MarkerKind.EMITTER_MARINE,), "marine"),
    ("map_points", "Map points", (MarkerKind.WAYPOINT, MarkerKind.DESTINATION, MarkerKind.AIRPORT), None),
)
_POINT_ICONS = {MarkerKind.WAYPOINT: "waypoint", MarkerKind.DESTINATION: "destination", MarkerKind.AIRPORT: "airport"}

# Item data roles: the object id the row belongs to (a sensor row carries
# its platform's id) and what kind of row it is.
_ROLE_OBJECT_ID = Qt.ItemDataRole.UserRole
_ROLE_ROW_KIND = Qt.ItemDataRole.UserRole + 1
_ROW_SPECIAL, _ROW_OBJECT, _ROW_SENSOR, _ROW_GROUP = "special", "object", "sensor", "group"


def _position_text(lat: float, lon: float) -> str:
    return f"{lat:.5f}, {lon:.5f}"


def _sut_position_text(aircraft_position: tuple[float, float] | None) -> str:
    return _position_text(*aircraft_position) if aircraft_position is not None else "not connected"


class ObjectBrowserPanel(QWidget):
    object_selected = Signal(int)
    properties_requested = Signal(int)
    rename_requested = Signal(int)
    delete_requested = Signal(int)
    zoom_to_requested = Signal(int)
    follow_requested = Signal(int)
    # The current row stopped being an object: a group row was selected, or
    # a rebuild dropped the selected object. MainWindow clears its selection.
    selection_cleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._identity_registry: EmitterIdentityRegistry | None = None
        self._scenario_name = "Untitled"
        self._sut_label = "SUT"
        self._structure: tuple | None = None
        self._sut_item: QTreeWidgetItem | None = None
        # Rows by id: markers by marker id, and the scenario/SUT/SUT route
        # rows by their negative ids.
        self._object_items: dict[int, QTreeWidgetItem] = {}
        self._object_kinds: dict[int, MarkerKind] = {}
        # True while this panel changes the current item itself (rebuild,
        # set_selected_marker), so currentItemChanged doesn't echo it back
        # as a user selection.
        self._selecting_programmatically = False

        self._tree = QTreeWidget()
        self._tree.setObjectName("objectBrowserTree")
        self._tree.setHeaderLabels(["Object", "Position"])
        self._tree.setUniformRowHeights(True)
        self._tree.setSelectionMode(QTreeWidget.SingleSelection)
        self._tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self._tree.currentItemChanged.connect(self._on_current_item_changed)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._tree.customContextMenuRequested.connect(self._on_context_menu_requested)
        self._tree.header().setStretchLastSection(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._tree)

    def set_identity_registry(self, registry: EmitterIdentityRegistry) -> None:
        self._identity_registry = registry

    def set_scenario_name(self, name: str) -> None:
        """The root row reads "Scenario - <name>". Rewrites the existing
        root row's text at once (no rebuild) and keeps the remembered
        structure in step, so the next refresh doesn't see a change."""
        self._scenario_name = name
        root = self._object_items.get(SCENARIO_OBJECT_ID)
        if root is not None:
            root.setText(0, f"Scenario - {name}")
            self._structure = (name,) + self._structure[1:]

    def set_sut_label(self, text: str) -> None:
        """The SUT row's text, e.g. "SUT - c172p". Like set_scenario_name,
        rewrites the existing SUT row's text at once (no rebuild) and keeps
        the remembered structure in step, so the next refresh doesn't see a
        change."""
        self._sut_label = text
        if self._sut_item is not None:
            self._sut_item.setText(0, text)
            self._structure = self._structure[:1] + (text,) + self._structure[2:]

    # -- refresh -----------------------------------------------------------------

    def _object_label(self, marker: MapMarker) -> str:
        identity = (
            self._identity_registry.get(marker.id)
            if self._identity_registry is not None and marker.id is not None
            else None
        )
        return f"{identity.label} - {marker.name}" if identity is not None else marker.name

    def _structure_of(self, markers: list[MapMarker]) -> tuple:
        """Everything that decides which rows exist and what they say,
        except positions. Equal structure means refresh only has to update
        the Position column."""
        return (
            self._scenario_name,
            self._sut_label,
            tuple(
                (m.id, m.kind, self._object_label(m), m.radar_preset_id, m.eoir_sensor_preset_id)
                for m in markers
            ),
        )

    def refresh(self, markers: list[MapMarker], aircraft_position: tuple[float, float] | None) -> None:
        known = [m for m in markers if m.id is not None and any(m.kind in kinds for _k, _l, kinds, _i in _GROUPS)]
        structure = self._structure_of(known)
        if structure == self._structure:
            self._sut_item.setText(1, _sut_position_text(aircraft_position))
            for marker in known:
                self._object_items[marker.id].setText(1, _position_text(marker.lat, marker.lon))
            return
        self._structure = structure
        self._rebuild(known, aircraft_position)

    def _special_row(self, parent, text: str, object_id: int, icon_name: str, position: str = "") -> QTreeWidgetItem:
        """Adds the scenario, SUT or SUT route row (parent None = top level)."""
        item = QTreeWidgetItem([text, position])
        item.setIcon(0, icon(icon_name))
        item.setData(0, _ROLE_OBJECT_ID, object_id)
        item.setData(0, _ROLE_ROW_KIND, _ROW_SPECIAL)
        if parent is None:
            self._tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        self._object_items[object_id] = item
        return item

    def _rebuild(self, markers: list[MapMarker], aircraft_position) -> None:
        selected_id = self.selected_marker_id()
        old_root = self._object_items.get(SCENARIO_OBJECT_ID)
        collapsed = set()
        if old_root is not None:
            for i in range(old_root.childCount()):
                child = old_root.child(i)
                if child.data(0, _ROLE_ROW_KIND) == _ROW_GROUP and not child.isExpanded():
                    collapsed.add(child.data(0, _ROLE_OBJECT_ID))
        selection_lost = False
        self._selecting_programmatically = True
        try:
            self._tree.clear()
            self._object_items = {}
            self._object_kinds = {}
            root = self._special_row(None, f"Scenario - {self._scenario_name}", SCENARIO_OBJECT_ID, "scenario")
            self._sut_item = self._special_row(
                root, self._sut_label, SUT_OBJECT_ID, "sut", _sut_position_text(aircraft_position)
            )
            self._special_row(self._sut_item, "Route", SUT_ROUTE_OBJECT_ID, "waypoint")
            self._sut_item.setExpanded(True)
            for key, label, kinds, icon_name in _GROUPS:
                group_markers = [m for m in markers if m.kind in kinds]
                if not group_markers:
                    continue
                group = QTreeWidgetItem([f"{label} ({len(group_markers)})", ""])
                group.setData(0, _ROLE_OBJECT_ID, key)
                group.setData(0, _ROLE_ROW_KIND, _ROW_GROUP)
                root.addChild(group)
                for marker in group_markers:
                    item = QTreeWidgetItem([self._object_label(marker), _position_text(marker.lat, marker.lon)])
                    item.setIcon(0, icon(icon_name or _POINT_ICONS[marker.kind]))
                    item.setData(0, _ROLE_OBJECT_ID, marker.id)
                    item.setData(0, _ROLE_ROW_KIND, _ROW_OBJECT)
                    for sensor_text, sensor_icon in (
                        (f"Radar - {marker.radar_preset_id}" if marker.radar_preset_id else None, "radar"),
                        (f"EOIR sensor - {marker.eoir_sensor_preset_id}" if marker.eoir_sensor_preset_id else None,
                         "sensor"),
                    ):
                        if sensor_text is None:
                            continue
                        sensor = QTreeWidgetItem([sensor_text, ""])
                        sensor.setIcon(0, icon(sensor_icon))
                        sensor.setData(0, _ROLE_OBJECT_ID, marker.id)
                        sensor.setData(0, _ROLE_ROW_KIND, _ROW_SENSOR)
                        item.addChild(sensor)
                    group.addChild(item)
                    item.setExpanded(True)
                    self._object_items[marker.id] = item
                    self._object_kinds[marker.id] = marker.kind
                group.setExpanded(key not in collapsed)
            root.setExpanded(True)
            self._select_without_signal(selected_id)
            selection_lost = selected_id is not None and selected_id not in self._object_items
        finally:
            self._selecting_programmatically = False
        if selection_lost:
            self.selection_cleared.emit()

    # -- selection ---------------------------------------------------------------

    def selected_marker_id(self) -> int | None:
        """The selected row's object id: a marker id (a sensor row gives
        its platform's id), SCENARIO_OBJECT_ID, SUT_OBJECT_ID or
        SUT_ROUTE_OBJECT_ID; None when nothing or a group row is
        selected."""
        item = self._tree.currentItem()
        if item is None or item.data(0, _ROLE_ROW_KIND) == _ROW_GROUP:
            return None
        return item.data(0, _ROLE_OBJECT_ID)

    def set_selected_marker(self, marker_id: int | None) -> None:
        """Selects an object's row (or clears the selection for None, or an
        id not in the tree) without emitting object_selected - used when
        the selection came from the map."""
        self._selecting_programmatically = True
        try:
            self._select_without_signal(marker_id)
        finally:
            self._selecting_programmatically = False

    def _select_without_signal(self, marker_id: int | None) -> None:
        item = self._object_items.get(marker_id) if marker_id is not None else None
        self._tree.setCurrentItem(item)
        if item is None:
            self._tree.clearSelection()
        else:
            self._tree.scrollToItem(item)

    def _on_current_item_changed(self, current, _previous) -> None:
        if self._selecting_programmatically:
            return
        object_id = self.selected_marker_id()
        if object_id is not None:
            self.object_selected.emit(object_id)
        else:
            self.selection_cleared.emit()

    # -- actions -----------------------------------------------------------------

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if item.data(0, _ROLE_ROW_KIND) != _ROW_GROUP:
            self.properties_requested.emit(item.data(0, _ROLE_OBJECT_ID))

    def _context_menu_for(self, item: QTreeWidgetItem | None) -> QMenu | None:
        """The right-click menu for a row:
        - scenario or SUT route row: Properties...
        - SUT row: Properties..., Zoom To
        - marker row or one of its sensor rows: Properties..., Rename...,
          Delete, Zoom To, plus Follow in 3D for an airborne emitter
        - group row: no menu (None)."""
        if item is None or item.data(0, _ROLE_ROW_KIND) == _ROW_GROUP:
            return None
        object_id = item.data(0, _ROLE_OBJECT_ID)
        menu = QMenu(self)
        menu.addAction(icon("properties"), "Properties...").triggered.connect(
            lambda: self.properties_requested.emit(object_id)
        )
        if object_id in (SCENARIO_OBJECT_ID, SUT_ROUTE_OBJECT_ID):
            return menu
        if object_id != SUT_OBJECT_ID:
            menu.addAction(icon("rename"), "Rename...").triggered.connect(lambda: self.rename_requested.emit(object_id))
            menu.addAction(icon("delete"), "Delete").triggered.connect(lambda: self.delete_requested.emit(object_id))
        menu.addSeparator()
        menu.addAction(icon("zoom_to"), "Zoom To").triggered.connect(lambda: self.zoom_to_requested.emit(object_id))
        if self._object_kinds.get(object_id) == MarkerKind.EMITTER_AIRBORNE:
            menu.addAction(icon("follow"), "Follow in 3D").triggered.connect(
                lambda: self.follow_requested.emit(object_id)
            )
        return menu

    def _on_context_menu_requested(self, pos: QPoint) -> None:
        item = self._tree.itemAt(pos)
        if item is not None:
            self._tree.setCurrentItem(item)
        menu = self._context_menu_for(item)
        if menu is not None:
            menu.exec(self._tree.viewport().mapToGlobal(pos))
            # The menu is a child of this panel, so without this every
            # right-click would leave one more hidden QMenu behind.
            menu.deleteLater()
