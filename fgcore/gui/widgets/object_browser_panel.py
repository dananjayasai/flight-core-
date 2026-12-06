"""ObjectBrowserPanel - a live tree of everything currently placed on the
map (the SUT, then every marker grouped by kind: Waypoints/Destinations/
Airports/Airborne/Static/Marine/Ship Emitters), so "what's actually out
there right now" is answerable at a glance without counting dots on the
map. Available in BOTH Live Mode and Simulation Mode (unlike "Start
Scenario Here" - see MainWindow._build_mode_toggle_row), since knowing
what's currently placed/running is useful regardless of mode.

First slice of sub-project 3 (map drag-and-drop + tree Object Browser)
of the Live/Simulation Mode roadmap - read-only for now. Drag-and-drop
placement (dragging an emitter kind from a palette onto the map) and
click-to-place are a later slice; this one only has to show what exists
and let you reach an airborne emitter's control dialog, the same
double-click behavior EmittersPanel/PatternsPanel already offer.

Deliberately a thin, display-only consumer of fgcore.mapping.models/
fgcore.mapping.emitter_identity - no new state of its own beyond what's
already tracked elsewhere, so it can never drift out of sync with the
map/Emitters tab it mirrors.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from fgcore.mapping.emitter_identity import EmitterIdentityRegistry
from fgcore.mapping.models import MapMarker, MarkerKind

# Display order - emitter kinds first (airborne, the most dynamic, before
# the three map-only kinds in the same order the Add Emitter submenu
# already uses), then plain map points.
_GROUP_ORDER = (
    MarkerKind.EMITTER_AIRBORNE, MarkerKind.EMITTER_STATIC,
    MarkerKind.EMITTER_MARINE, MarkerKind.EMITTER_SHIP,
    MarkerKind.WAYPOINT, MarkerKind.DESTINATION, MarkerKind.AIRPORT,
)
_GROUP_LABELS = {kind: f"{kind.display_name}s" for kind in _GROUP_ORDER}


class ObjectBrowserPanel(QWidget):
    marker_double_clicked = Signal(int)  # marker_id

    def __init__(self, parent=None):
        super().__init__(parent)
        self._identity_registry: EmitterIdentityRegistry | None = None

        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["Item", "Position"])
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self._tree)

    def set_identity_registry(self, registry: EmitterIdentityRegistry) -> None:
        self._identity_registry = registry

    def refresh(self, markers: list[MapMarker], aircraft_position: tuple[float, float] | None) -> None:
        """Rebuilds the whole tree from scratch - called from the same
        places MainWindow._refresh_markers already is (add/remove/
        scenario load), so this never needs its own separate add/remove
        bookkeeping to stay in sync. Cheap: a handful to a few dozen
        items in the realistic case, not a hot per-tick path."""
        self._tree.clear()

        if aircraft_position is not None:
            lat, lon = aircraft_position
            sut_item = QTreeWidgetItem(["SUT", f"{lat:.5f}, {lon:.5f}"])
            self._tree.addTopLevelItem(sut_item)

        markers_by_kind: dict[MarkerKind, list[MapMarker]] = {kind: [] for kind in _GROUP_ORDER}
        for marker in markers:
            if marker.kind in markers_by_kind:
                markers_by_kind[marker.kind].append(marker)

        for kind in _GROUP_ORDER:
            group_markers = markers_by_kind[kind]
            if not group_markers:
                continue
            group_item = QTreeWidgetItem([f"{_GROUP_LABELS[kind]} ({len(group_markers)})", ""])
            self._tree.addTopLevelItem(group_item)
            for marker in group_markers:
                identity = (
                    self._identity_registry.get(marker.id)
                    if self._identity_registry is not None and marker.id is not None
                    else None
                )
                label = f"{identity.label} - {marker.name}" if identity is not None else marker.name
                child = QTreeWidgetItem([label, f"{marker.lat:.5f}, {marker.lon:.5f}"])
                child.setData(0, Qt.ItemDataRole.UserRole, marker.id)
                group_item.addChild(child)
            group_item.setExpanded(True)

    def selected_marker_id(self) -> int | None:
        """marker id of the selected tree row, or None (no selection, or a
        group row)."""
        item = self._tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        marker_id = item.data(0, Qt.ItemDataRole.UserRole)
        if marker_id is not None:
            self.marker_double_clicked.emit(marker_id)
