"""ObjectBrowserPanel - the Object Browser dock (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 4): a tree with the
scenario at the root ("Scenario - <name>"), then the SUT (always shown,
with a "Route" row below it that opens SUT Properties > Route), then the
groups Aircraft (airborne emitters), Facilities (static emitters), Ships,
Marine craft and Map points (waypoints, destinations, airports). Each
platform's and the SUT's attachments (radars, sensors, antennas, transmitters
and receivers) are child rows, in list order, showing the attachment's name
with its type's icon (a radar, transmitter or receiver linked to an antenna
also names it, "Radar 1 → Main dish");
a switched-off one reads "<name> (off)" in the disabled text colour.
Groups with nothing in them are hidden.

Row ids: a marker row carries the marker id (always >= 1); an attachment
row carries its OWNER's object id (marker id, or SUT_OBJECT_ID) plus its
own attachment id; the scenario, SUT and SUT route rows carry
SCENARIO_OBJECT_ID, SUT_OBJECT_ID and SUT_ROUTE_OBJECT_ID. Group rows
aren't objects.

Selecting a row emits object_selected (an attachment row selects its
owner); MainWindow mirrors that onto the map, and map clicks come back
through set_selected_marker, which selects without re-emitting. Double-
click or Properties... opens the object's Properties window; double-click
on an attachment row opens that radar's or sensor's Properties. Marker
rows also have Rename..., Delete and Zoom To, plus Follow in 3D for
airborne emitters; the SUT row has Zoom To. The SUT row and every emitter
marker row also offer Insert Radar, Insert Sensor, Insert Antenna, Insert Transmitter, Insert Receiver and Paste Attachment
(enabled once something was copied). An attachment row's menu has
Properties..., Rename..., Delete, Radiating (radar), Active (sensor), Transmitting (transmitter), Listening (receiver) or Enabled (antenna),
Copy and Save to Library...

refresh() is called on every airborne-emitter tick (250 ms), so it
rebuilds the tree only when its structure changed (an object added,
removed or renamed, a sensor changed); otherwise it only rewrites the
Position column, keeping the selection, an open context menu and
collapsed groups untouched. A rebuild restores the selection and the
collapsed groups.

Display only: every object lives in MainWindow's MarkerStore, and this
panel keeps no copy beyond what's needed to draw the tree."""

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QMenu, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from fgcore.attachments.model import Attachment, AttachmentType, antenna_settings_holder
from fgcore.units import fmt_position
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

# Item data roles: the object id the row belongs to (an attachment row
# carries its owner's id), what kind of row it is, and an attachment row's
# own attachment id.
_ROLE_OBJECT_ID = Qt.ItemDataRole.UserRole
_ROLE_ROW_KIND = Qt.ItemDataRole.UserRole + 1
_ROLE_ATTACHMENT_ID = Qt.ItemDataRole.UserRole + 2
_ROW_SPECIAL, _ROW_OBJECT, _ROW_ATTACHMENT, _ROW_GROUP = "special", "object", "attachment", "group"


def _position_text(lat: float, lon: float) -> str:
    return fmt_position(lat, lon)  # the scenario's position format


def _sut_position_text(aircraft_position: tuple[float, float] | None) -> str:
    return _position_text(*aircraft_position) if aircraft_position is not None else "not connected"



def attachment_row_text(attachment: Attachment) -> str:
    """An attachment's row text: its name, then " → <antenna>" for a
    radar, transmitter or receiver linked to an Antenna attachment (C2
    spec 3.4), then " (off)" when it is switched off."""
    text = attachment.name
    holder = antenna_settings_holder(attachment)
    if holder is not None and holder.antenna_link is not None:
        text += f" → {holder.antenna_link}"
    return text if attachment.enabled else f"{text} (off)"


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
    # Attachment row actions (the int is an attachment id) ...
    attachment_properties_requested = Signal(int)
    attachment_rename_requested = Signal(int)
    attachment_delete_requested = Signal(int)
    attachment_toggle_requested = Signal(int)
    attachment_copy_requested = Signal(int)
    attachment_save_requested = Signal(int)
    # ... and the platform/SUT menu's: (owner object id, AttachmentType
    # value) for Insert Radar/Sensor, and the owner object id for Paste.
    attachment_insert_requested = Signal(int, str)
    attachment_paste_requested = Signal(int)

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
        # The attachments to show (owner marker id -> list, None = the SUT,
        # as MainWindow caches them), the attachment rows by attachment id
        # and the attachments those rows were built from.
        self._attachments_by_owner: dict = {}
        self._attachment_items: dict[int, QTreeWidgetItem] = {}
        self._attachment_info: dict[int, Attachment] = {}
        # Whether Paste Attachment is offered (MainWindow's clipboard is set).
        self._paste_enabled = False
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
        def attachments_of(owner):
            # The linked antenna of a radar, transmitter or receiver is part
            # of its row text, so it is part of the structure too.
            return tuple((a.id, a.type, a.name, a.enabled,
                          getattr(antenna_settings_holder(a), "antenna_link", None))
                         for a in self._attachments_by_owner.get(owner, []))

        return (
            self._scenario_name,
            self._sut_label,
            attachments_of(None),
            tuple((m.id, m.kind, self._object_label(m), attachments_of(m.id)) for m in markers),
        )

    def refresh(
        self, markers: list[MapMarker], aircraft_position: tuple[float, float] | None,
        attachments_by_owner: dict | None = None,
    ) -> None:
        self._attachments_by_owner = attachments_by_owner or {}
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

    def _add_attachment_rows(self, parent: QTreeWidgetItem, owner_object_id: int, owner_marker_id: int | None) -> None:
        """One child row per attachment of the owner (marker id, None =
        SUT), with the icon of its type (radar, sensor, antenna,
        transmitter or receiver). Text per
        attachment_row_text; a switched-off one is in the palette's
        disabled text colour."""
        for attachment in self._attachments_by_owner.get(owner_marker_id, []):
            row = QTreeWidgetItem([attachment_row_text(attachment), ""])
            row.setIcon(0, icon(attachment.type.value))
            row.setData(0, _ROLE_OBJECT_ID, owner_object_id)
            row.setData(0, _ROLE_ROW_KIND, _ROW_ATTACHMENT)
            row.setData(0, _ROLE_ATTACHMENT_ID, attachment.id)
            if not attachment.enabled:
                row.setForeground(0, self.palette().brush(QPalette.Disabled, QPalette.Text))
            parent.addChild(row)
            self._attachment_items[attachment.id] = row
            self._attachment_info[attachment.id] = attachment

    def attachment_item(self, attachment_id: int) -> QTreeWidgetItem | None:
        """The tree row of an attachment, or None when it isn't shown."""
        return self._attachment_items.get(attachment_id)

    def set_paste_enabled(self, enabled: bool) -> None:
        """Whether Paste Attachment is offered (MainWindow's clipboard holds one)."""
        self._paste_enabled = enabled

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
            self._attachment_items = {}
            self._attachment_info = {}
            root = self._special_row(None, f"Scenario - {self._scenario_name}", SCENARIO_OBJECT_ID, "scenario")
            self._sut_item = self._special_row(
                root, self._sut_label, SUT_OBJECT_ID, "sut", _sut_position_text(aircraft_position)
            )
            self._special_row(self._sut_item, "Route", SUT_ROUTE_OBJECT_ID, "waypoint")
            self._add_attachment_rows(self._sut_item, SUT_OBJECT_ID, None)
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
                    self._add_attachment_rows(item, marker.id, marker.id)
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
        """The selected row's object id: a marker id (an attachment row gives
        its owner's id), SCENARIO_OBJECT_ID, SUT_OBJECT_ID or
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
        kind = item.data(0, _ROLE_ROW_KIND)
        if kind == _ROW_ATTACHMENT:
            self.attachment_properties_requested.emit(item.data(0, _ROLE_ATTACHMENT_ID))
        elif kind != _ROW_GROUP:
            # An object (the SUT or a marker): find it (centre the 2D Map,
            # point the 3D View, flash it). The scenario and SUT Route rows
            # have no one place to go, so they open their Properties as
            # before; any object's Properties... is on its right-click menu.
            object_id = item.data(0, _ROLE_OBJECT_ID)
            if object_id == SUT_OBJECT_ID or object_id >= 1:
                self.zoom_to_requested.emit(object_id)
            else:
                self.properties_requested.emit(object_id)

    def _context_menu_for(self, item: QTreeWidgetItem | None) -> QMenu | None:
        """The right-click menu for a row:
        - scenario or SUT route row: Properties...
        - SUT row: Properties..., Zoom To
        - marker row: Properties..., Rename..., Delete, Zoom To, plus
          Follow in 3D for an airborne emitter
        - SUT row and emitter marker rows also: Insert Radar, Insert
          Sensor, Insert Antenna, Insert Transmitter, Insert Receiver, Paste Attachment (disabled until something was copied)
        - attachment row: Properties..., Rename..., Delete, Radiating,
          Active or Enabled (antenna), Copy, Save to Library...
        - group row: no menu (None)."""
        if item is None or item.data(0, _ROLE_ROW_KIND) == _ROW_GROUP:
            return None
        if item.data(0, _ROLE_ROW_KIND) == _ROW_ATTACHMENT:
            return self._attachment_menu(item.data(0, _ROLE_ATTACHMENT_ID))
        object_id = item.data(0, _ROLE_OBJECT_ID)
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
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
        if object_id == SUT_OBJECT_ID or self._object_kinds.get(object_id, MarkerKind.WAYPOINT).is_emitter:
            menu.addSeparator()
            menu.addAction(icon("radar"), "Insert Radar").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "radar"))
            menu.addAction(icon("sensor"), "Insert Sensor").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "sensor"))
            menu.addAction(icon("antenna"), "Insert Antenna").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "antenna"))
            menu.addAction(icon("transmitter"), "Insert Transmitter").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "transmitter"))
            menu.addAction(icon("receiver"), "Insert Receiver").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "receiver"))
            # "jammer": a Transmitter with role jammer (C3 spec 4.7).
            menu.addAction(icon("transmitter"), "Insert Jammer").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "jammer"))
            paste = menu.addAction("Paste Attachment")
            paste.setEnabled(self._paste_enabled)
            if not self._paste_enabled:
                paste.setToolTip("Copy an attachment first (right-click it > Copy)")
            paste.triggered.connect(lambda: self.attachment_paste_requested.emit(object_id))
        return menu

    def _attachment_menu(self, attachment_id: int) -> QMenu:
        """Properties..., Rename..., Delete, the Radiating (radar) / Active
        (sensor) / Transmitting (transmitter) / Listening (receiver) /
        Enabled (antenna) check entry, Copy, Save to Library..."""
        attachment = self._attachment_info[attachment_id]
        menu = QMenu(self)
        menu.addAction(icon("properties"), "Properties...").triggered.connect(
            lambda: self.attachment_properties_requested.emit(attachment_id))
        menu.addAction(icon("rename"), "Rename...").triggered.connect(
            lambda: self.attachment_rename_requested.emit(attachment_id))
        menu.addAction(icon("delete"), "Delete").triggered.connect(
            lambda: self.attachment_delete_requested.emit(attachment_id))
        menu.addSeparator()
        toggle_text = {AttachmentType.RADAR: "Radiating", AttachmentType.SENSOR: "Active",
                       AttachmentType.TRANSMITTER: "Transmitting",
                       AttachmentType.RECEIVER: "Listening"}.get(attachment.type, "Enabled")
        toggle = menu.addAction(toggle_text)
        toggle.setCheckable(True)
        toggle.setChecked(attachment.enabled)
        toggle.triggered.connect(lambda _checked=False: self.attachment_toggle_requested.emit(attachment_id))
        menu.addSeparator()
        menu.addAction("Copy").triggered.connect(lambda: self.attachment_copy_requested.emit(attachment_id))
        menu.addAction("Save to Library...").triggered.connect(
            lambda: self.attachment_save_requested.emit(attachment_id))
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
