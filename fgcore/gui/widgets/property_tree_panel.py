"""Lazy-loading browser for FlightGear's live property tree (telnet `ls`),
for finding/verifying real property paths without guessing from XML source
files by hand - the same kind of digging this project's own NOTES.md
repeatedly needed (KAP 140 paths, the emitter slot properties, getPath()'s
[0]-optional quirk). Double-clicking a leaf loads its path into the
Autopilot panel's Custom Property fields so browsing flows straight into
action (Get/Set), rather than being read-only.

Lazy: every container node starts with a single placeholder child so it
shows an expand arrow without its real children being fetched yet.
Expanding it for the first time emits children_requested(path); MainWindow
calls AutopilotController.list_property_children(path), and the result
comes back through apply_children(). Not a live-updating view - re-
expanding after a collapse does NOT refetch (children stay as they were)
- use "Refresh Selected" for that. FlightGear's exact `ls` reply format
isn't confirmed live yet (see telnet_client.py's _LS_LEAF_RE/_LS_CONTAINER_RE
comment) - this panel just renders whatever list_children() returns.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.network.telnet_client import PropertyNode

# True on a leaf (no children to ever fetch) or on a container whose
# children have already been fetched at least once - i.e. "expanding this
# item should NOT trigger a new children_requested".
_PATH_ROLE = Qt.UserRole
_FETCHED_ROLE = Qt.UserRole + 1


def _child_path(parent_path: str, name: str) -> str:
    return f"/{name}" if parent_path == "/" else f"{parent_path}/{name}"


class PropertyTreePanel(QWidget):
    children_requested = Signal(str)
    leaf_double_clicked = Signal(str, str)  # path, value

    def __init__(self, parent=None):
        super().__init__(parent)

        self._tree = QTreeWidget()
        self._tree.setHeaderLabels(["Property", "Value"])
        self._tree.itemExpanded.connect(self._on_item_expanded)
        self._tree.itemDoubleClicked.connect(self._on_item_double_clicked)

        refresh_btn = QPushButton("Refresh Selected")
        refresh_btn.clicked.connect(self._on_refresh_selected)
        hint = QLabel("Double-click a leaf to load its path into Autopilot's Custom Property fields.")
        hint.setWordWrap(True)

        top_row = QHBoxLayout()
        top_row.addWidget(refresh_btn)
        top_row.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(top_row)
        layout.addWidget(self._tree)

        self._root_item: QTreeWidgetItem | None = None
        self.reset_root()

    def reset_root(self) -> None:
        """(Re)builds just the root "/" node, collapsed with one
        placeholder child so it's expandable. Called on construction and on
        every disconnect - a new connection may be an entirely different
        FlightGear session, so a stale tree from the last one shouldn't
        linger."""
        self._tree.clear()
        root = QTreeWidgetItem(["/"])
        root.setData(0, _PATH_ROLE, "/")
        root.setData(0, _FETCHED_ROLE, False)
        self._add_placeholder(root)
        self._tree.addTopLevelItem(root)
        self._root_item = root

    def apply_children(self, path: str, nodes: list[PropertyNode]) -> None:
        item = self._find_item(path)
        if item is None:
            return
        item.takeChildren()
        for node in nodes:
            child = QTreeWidgetItem([node.name, node.value if node.value is not None else ""])
            child.setData(0, _PATH_ROLE, _child_path(path, node.name))
            child.setData(0, _FETCHED_ROLE, node.is_leaf)
            if not node.is_leaf:
                self._add_placeholder(child)
            item.addChild(child)
        item.setData(0, _FETCHED_ROLE, True)

    # -- internal --------------------------------------------------------------

    @staticmethod
    def _add_placeholder(item: QTreeWidgetItem) -> None:
        item.addChild(QTreeWidgetItem(["Loading..."]))

    def _find_item(self, path: str) -> QTreeWidgetItem | None:
        if self._root_item is None:
            return None
        stack = [self._root_item]
        while stack:
            candidate = stack.pop()
            if candidate.data(0, _PATH_ROLE) == path:
                return candidate
            for i in range(candidate.childCount()):
                stack.append(candidate.child(i))
        return None

    def _on_item_expanded(self, item: QTreeWidgetItem) -> None:
        if item.data(0, _FETCHED_ROLE):
            return
        path = item.data(0, _PATH_ROLE)
        if path is not None:
            self.children_requested.emit(path)

    def _on_refresh_selected(self) -> None:
        items = self._tree.selectedItems()
        item = items[0] if items else self._root_item
        if item is None:
            return
        path = item.data(0, _PATH_ROLE)
        if path is None:
            return
        item.setData(0, _FETCHED_ROLE, False)
        self.children_requested.emit(path)

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        path = item.data(0, _PATH_ROLE)
        # Containers (loaded or not) always have at least one child
        # (real children, or the placeholder) - only real leaves have none.
        if path is None or item.childCount() > 0:
            return
        self.leaf_double_clicked.emit(path, item.text(1))
