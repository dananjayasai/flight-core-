"""ScenarioOptionsTree - the setup window's left-hand panel: a
categorized, collapsible tree of everything placeable on the map
(Emitters, Waypoints, Patterns), replacing EmitterPalettePanel's flat row
of buttons (session 98) now that there are enough kinds across three
categories that a single horizontal row no longer fits comfortably.

Keeps EmitterPalettePanel's exact two interactions, generalized from
buttons to tree items:
- Drag a leaf onto the map and drop it where you want it.
- Click a leaf to "arm" it (it stays highlighted), then click the map to
  place one and auto-disarm - MapView.armed_kind_consumed (shared across
  all four armed states; see MapView's own docstrings) tells this tree
  when that happened, via MapPanel wiring it to clear_armed().

Each Pattern leaf is really two leaves ("<Name> (New Emitter)"/
"<Name> (Fly SUT)") since a pattern always needs that choice, same split
the map's own right-click "Fly Pattern Here" submenu already uses - see
docs/superpowers/specs/2026-11-02-scenario-setup-window-design.md.
"""

from PySide6.QtCore import QMimeData, QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QDrag, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QTreeWidget, QTreeWidgetItem, QWidget

from fgcore.gui.widgets.map_view import EMITTER_DRAG_MIME_TYPE, EMITTER_MENU_KINDS, MapView, _MARKER_COLORS
from fgcore.gui.widgets.patterns_panel import PATTERN_KIND_TITLES
from fgcore.mapping.models import MarkerKind

# Small icon size for leaves, in px - the tree has no font-driven row
# height scaling of its own, so this (plus the stylesheet's own padding
# below) is what actually sets a comfortable row height.
_ICON_SIZE = 18


def _kind_icon(kind: MarkerKind) -> QIcon:
    """Builds a leaf icon by reusing MapView's own glyph-drawing code
    (_draw_marker_glyph) and per-kind color (_MARKER_COLORS) - the same
    shape/color a marker of this kind gets drawn as on the map - rather
    than inventing a second, unrelated icon set. Static/Airborne/Marine/
    Ship and Waypoint each have a real glyph there; any kind without one
    (e.g. a future addition) just gets a blank icon rather than erroring."""
    pixmap = QPixmap(_ICON_SIZE, _ICON_SIZE)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(10, 10, 10, 180), 1))
    painter.setBrush(QBrush(_MARKER_COLORS.get(kind, QColor(180, 180, 180))))
    center = _ICON_SIZE / 2.0
    MapView._draw_marker_glyph(painter, kind, QPointF(center, center))
    painter.end()
    return QIcon(pixmap)

# Placed through MapView._request_marker_kind_placement, which sends
# WAYPOINT down the right-click "Add Waypoint Here" path (name prompt,
# altitude/speed dialog, Route Manager append + activate, Navigation
# target), not the emitter path.
#
# There is no "Destination" leaf. MarkerKind.DESTINATION exists, but
# nothing in the app creates a destination from a map point: the only
# destination flow is the Route Manager's airport-ICAO Destination field.
# An earlier version of this tree offered a Destination leaf. It went
# through the emitter dialog and made an emitter-styled marker that did
# nothing a destination should, so it was removed rather than shipped
# broken.
_WAYPOINT_MENU_KINDS = (
    ("Waypoint", MarkerKind.WAYPOINT),
)

# (label, pattern kind) - every kind PATTERN_KIND_TITLES knows about (so
# a label change there can't drift out of sync with the tree), in a fixed
# display order, plus "straight_line_run" which isn't a real pattern_kind
# at all (see _on_leaf_clicked) so it isn't in PATTERN_KIND_TITLES.
_PATTERN_TREE_ORDER = ("circle", "racetrack", "figure8", "straight_line_run", "standoff_orbit", "s_turn")
_PATTERN_TREE_LABELS = {**PATTERN_KIND_TITLES, "straight_line_run": "Straight-Line Run"}
_PATTERN_TREE_KINDS = tuple((_PATTERN_TREE_LABELS[kind], kind) for kind in _PATTERN_TREE_ORDER)

# Role used on every leaf item to recover what it places - either a
# MarkerKind (emitter/waypoint leaves) or (pattern_kind: str, fly_with_sut: bool)
# (pattern leaves). Qt.UserRole + 1 (not +0) to leave +0 free for any
# future use the same way map_view.py's own _PATH_ROLE/_FETCHED_ROLE
# convention (property_tree_panel.py) reserves adjacent-but-distinct roles.
_PAYLOAD_ROLE = Qt.UserRole + 1


class ScenarioOptionsTree(QTreeWidget):
    armed_kind_changed = Signal(object)  # MarkerKind | None
    armed_pattern_changed = Signal(object, bool)  # str | None, fly_with_sut
    armed_standoff_orbit_changed = Signal(object)  # bool | None (fly_with_sut)
    armed_straight_line_run_changed = Signal(object)  # bool | None (fly_with_sut)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setIndentation(14)
        # Neater tree (user ask): comfortable per-row padding plus a
        # faint separator under each category root, rather than the
        # default cramped single-pixel rows.
        self.setStyleSheet(
            "QTreeWidget::item { padding: 3px 2px; }"
            "QTreeWidget::item:has-children { border-bottom: 1px solid #3a3a3a; margin-top: 4px; }"
        )
        self._armed_item: QTreeWidgetItem | None = None
        _bold = QFont()
        _bold.setBold(True)

        emitters_root = QTreeWidgetItem(self, ["Emitters"])
        emitters_root.setFont(0, _bold)
        for label, kind in EMITTER_MENU_KINDS:
            item = QTreeWidgetItem(emitters_root, [label])
            item.setData(0, _PAYLOAD_ROLE, kind)
            item.setIcon(0, _kind_icon(kind))

        waypoints_root = QTreeWidgetItem(self, ["Waypoints"])
        waypoints_root.setFont(0, _bold)
        for label, kind in _WAYPOINT_MENU_KINDS:
            item = QTreeWidgetItem(waypoints_root, [label])
            item.setData(0, _PAYLOAD_ROLE, kind)
            item.setIcon(0, _kind_icon(kind))

        patterns_root = QTreeWidgetItem(self, ["Patterns"])
        patterns_root.setFont(0, _bold)
        for label, kind in _PATTERN_TREE_KINDS:
            for suffix, fly_with_sut in ((" (New Emitter)", False), (" (Fly SUT)", True)):
                item = QTreeWidgetItem(patterns_root, [label + suffix])
                item.setData(0, _PAYLOAD_ROLE, (kind, fly_with_sut))

        self.expandAll()
        self.itemClicked.connect(self._on_leaf_clicked)

    def _on_leaf_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        payload = item.data(0, _PAYLOAD_ROLE)
        if payload is None:
            return  # a category root, not a leaf
        if item is self._armed_item:
            self._disarm_current()
            if isinstance(payload, MarkerKind):
                self.armed_kind_changed.emit(None)
            else:
                kind, _fly_with_sut = payload
                if kind == "straight_line_run":
                    self.armed_straight_line_run_changed.emit(None)
                elif kind == "standoff_orbit":
                    self.armed_standoff_orbit_changed.emit(None)
                else:
                    self.armed_pattern_changed.emit(None, False)
            return
        self._disarm_current()
        self._armed_item = item
        item.setSelected(True)
        if isinstance(payload, MarkerKind):
            self.armed_kind_changed.emit(payload)
        else:
            kind, fly_with_sut = payload
            if kind == "straight_line_run":
                self.armed_straight_line_run_changed.emit(fly_with_sut)
            elif kind == "standoff_orbit":
                self.armed_standoff_orbit_changed.emit(fly_with_sut)
            else:
                self.armed_pattern_changed.emit(kind, fly_with_sut)

    def _disarm_current(self) -> None:
        if self._armed_item is not None:
            self._armed_item.setSelected(False)
        self._armed_item = None

    def clear_armed(self) -> None:
        """Deselects whichever leaf is armed, without re-emitting any
        armed_*_changed signal - called after MapView has already
        consumed a one-shot placement (or Escape), same role
        EmitterPalettePanel.clear_armed already played."""
        self._disarm_current()

    def startDrag(self, supportedActions) -> None:
        item = self.currentItem()
        if item is None:
            return
        payload = item.data(0, _PAYLOAD_ROLE)
        if not isinstance(payload, MarkerKind):
            return  # only emitter/waypoint leaves support drag - patterns need a param form, not a drop
        mime = QMimeData()
        mime.setData(EMITTER_DRAG_MIME_TYPE, payload.name.encode("ascii"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)
