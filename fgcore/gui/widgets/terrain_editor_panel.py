"""TerrainEditorPanel: the Terrain Editor dock's contents (E2 spec 7.1).

Top to bottom: a tool row (Select, Shape with a menu, Area, Brush, Point, then Undo and Redo); a list of
the terrain imports and the elevation edits in three groups (Imports, Everywhere, This scenario) with a
check box per row; the Settings of the selected row, or the starting values of the active drawing tool; the
"Save new edits to" choice; and a status line with a Retry button that shows only while a terrain update
(bake) has failed.

The panel never changes the lists itself: every change goes through TerrainEditController, and the list
and the settings are rebuilt from its lists_changed signal. The tool and its starting values are what the
2D overlay and the 3D tools (later tasks) read, through tool(), tool_changed and tool_values().

Qt only; no network."""

import json

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QMenu, QMessageBox, QPushButton, QRadioButton,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from fgcore.gui.unit_widgets import UNITS_NOTIFIER
from fgcore.los import terrain_edits as te
from fgcore.units import fmt, from_display, to_display, unit_of

# Terrain edit fields that are heights (ground heights in the scenario's units); every other metre field
# (widths, lengths, radius, blend) is a short distance.
_HEIGHT_KEYS = frozenset({"height_m", "depth_m", "level_m", "amount_m"})
from fgcore.los.height_raster import HeightRaster

# Every tool the panel can have active; "select" is the plain pointer (no drawing).
TOOLS = ("select", "hill", "ridge", "berm", "pit", "pad", "area", "brush", "point")
_SHAPES = ("hill", "ridge", "berm", "pit", "pad")
_GROUPS = (("import", "Imports"), ("everywhere", "Everywhere"), ("scenario", "This scenario"))
_PLACE_NAMES = {"everywhere": "Everywhere", "scenario": "This scenario"}
_ROLE_KIND = Qt.UserRole + 1  # "import" or "edit" on a row; the group's key on a group item
_RED = "color: #e05050; border: 1px solid #e05050;"
_BRUSH_FRACTION = 0.5  # the starting strength of a smooth or flatten brush (a fraction, not metres)


def _grey(item: QTreeWidgetItem) -> None:
    """Paints a row's text grey (a missing import)."""
    item.setForeground(0, QBrush(QColor("#888888")))


class TerrainEditorPanel(QWidget):
    """See the module docstring. tool_changed(tool) fires when the active tool changes (one of TOOLS);
    zoom_requested((west, south, east, north)) asks the map to show an area."""

    tool_changed = Signal(str)
    zoom_requested = Signal(object)

    def __init__(self, controller, terrain_source, parent=None):
        """controller: the TerrainEditController; terrain_source(): the composed terrain (or None)."""
        super().__init__(parent)
        self._c = controller
        self._terrain_source = terrain_source
        # A units switch rebuilds the Settings form in the new units.
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self._tool = "select"
        self._shape = "hill"  # the last shape picked in the Shape menu
        self._values: dict[str, dict] = {t: self._default_values(t) for t in TOOLS if t != "select"}
        self._selected_import: str | None = None
        self._busy = False  # True while the list is rebuilt: its signals are not user actions
        self._form_key = None  # what the Settings form was built for; an equal key keeps the form
        self._spins: dict[str, QDoubleSpinBox] = {}  # the Settings form's number fields by key
        self._ground_here: float | None = None  # the Point tool's last click height
        # A bake or save failure from before this panel existed.
        self._status_text = " ".join(t for t in (controller.bake_error(), controller.save_problem()) if t)
        self._own_commit = False  # True while a Settings field applies its own change (the form is kept)
        self._width_label: QLabel | None = None
        self._mask_text = ""
        self._import_info: dict[str, tuple] = {}  # import id -> (files, bounds, spacing m) read from headers
        self._typed: set[tuple[str, str]] = set()  # (tool, field key) the user typed a starting value for

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)
        layout.addLayout(self._build_tool_row())

        self._tree = QTreeWidget()
        self._tree.setHeaderHidden(True)
        self._tree.setMinimumHeight(140)
        self._tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self._tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self._tree.setToolTip("Imported terrain and elevation edits. Tick a row to turn it on; right-click for "
                              "more. Imports: a higher row wins over the ones below. Edits: applied top to "
                              "bottom, each on the result of the ones above.")
        self._tree.itemSelectionChanged.connect(self._on_selection)
        self._tree.itemChanged.connect(self._on_item_changed)
        self._tree.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self._tree, stretch=1)
        self._tiles_label = QLabel()
        self._tiles_label.setStyleSheet("color: #888888;")
        self._tiles_label.setToolTip("How many DTED terrain tiles are loaded from disk as the base ground.")
        layout.addWidget(self._tiles_label)

        self._settings_host = QWidget()
        self._settings_layout = QVBoxLayout(self._settings_host)
        self._settings_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._settings_host)

        save_row = QHBoxLayout()
        save_row.setSpacing(6)
        save_row.addWidget(QLabel("Save new edits to"))
        self._save_radios = {}
        for key, text, tip in (("everywhere", "Everywhere", "New edits apply to every scenario (kept with the terrain)."),
                               ("scenario", "This scenario", "New edits belong to this scenario's file only.")):
            radio = QRadioButton(text)
            radio.setToolTip(tip)
            radio.setChecked(controller.save_to == key)
            radio.toggled.connect(lambda on, k=key: self._on_save_to(k, on))
            self._save_radios[key] = radio
            save_row.addWidget(radio)
        save_row.addStretch(1)
        layout.addLayout(save_row)

        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        self._status_label = QLabel()
        self._status_label.setWordWrap(True)
        self._status_label.setToolTip("What the terrain is doing now: updating after a change, or rebuilding "
                                      "the emitters' horizon masks.")
        status_row.addWidget(self._status_label, stretch=1)
        self._retry_button = QPushButton("Retry")
        self._retry_button.setToolTip("Try the failed terrain update again (the previous terrain stays in use "
                                      "until it works).")
        self._retry_button.clicked.connect(controller.retry)
        self._retry_button.setVisible(bool(controller.bake_error()))  # a failure from before this panel existed
        status_row.addWidget(self._retry_button, alignment=Qt.AlignTop)
        layout.addLayout(status_row)

        # Ctrl+Z / Ctrl+Y act on the terrain edits while focus is anywhere in this panel.
        for key, slot in ((QKeySequence.Undo, controller.undo), (QKeySequence.Redo, controller.redo)):
            QShortcut(QKeySequence(key), self, activated=slot, context=Qt.WidgetWithChildrenShortcut)

        controller.lists_changed.connect(self._on_lists_changed)
        controller.status_changed.connect(self._on_status)
        self._rebuild(refresh_tiles=False)
        self._show_status()

    # --- construction helpers -----------------------------------------------------------------------

    @staticmethod
    def _default_values(tool: str) -> dict:
        """A tool's starting values: each field's default (area also gets an operation, brush an operation
        and a level for flatten)."""
        if tool == "area":
            return {"operation": "raise", **{f.key: f.default for f in te.FIELDS["area"]}}
        if tool == "brush":
            return {"operation": "raise", "level_m": 0.0, **{f.key: f.default for f in te.FIELDS["brush"]}}
        if tool == "point":
            return {f.key: f.default for f in te.FIELDS["point"]}
        return {f.key: f.default for f in te.FIELDS.get(tool, ())}

    def _build_tool_row(self) -> QHBoxLayout:
        """The tool buttons (one exclusive group) and the Undo / Redo buttons."""
        row = QHBoxLayout()
        row.setSpacing(6)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._tool_buttons: dict[str, QToolButton] = {}

        def make(key: str, text: str, tip: str) -> QToolButton:
            """A checkable tool button added to the group and the row."""
            button = QToolButton()
            button.setText(text)
            button.setCheckable(True)
            button.setToolTip(tip)
            button.setToolButtonStyle(Qt.ToolButtonTextOnly)
            self._group.addButton(button)
            self._tool_buttons[key] = button
            row.addWidget(button)
            return button

        make("select", "Select", "Select and move edits. Nothing is drawn.").setChecked(True)
        self._tool_buttons["select"].clicked.connect(lambda: self.set_tool("select"))
        shape = make("shape", "Hill", "Draw a shape: click to place it. Use the arrow to pick Hill, Ridge, Berm, "
                                      "Pit or Flat pad.")
        menu = QMenu(shape)
        for kind in _SHAPES:
            menu.addAction(te.KIND_NAMES[kind]).triggered.connect(lambda _=False, k=kind: self.set_tool(k))
        shape.setMenu(menu)
        shape.setPopupMode(QToolButton.MenuButtonPopup)
        shape.clicked.connect(lambda: self.set_tool(self._shape))
        make("area", "Area", "Draw a polygon and raise, lower or flatten the ground inside it.").clicked.connect(
            lambda: self.set_tool("area"))
        make("brush", "Brush", "Paint the ground up, down, smoother or flat.").clicked.connect(
            lambda: self.set_tool("brush"))
        make("point", "Point", "Click to set the height at one spot.").clicked.connect(lambda: self.set_tool("point"))
        row.addStretch(1)
        self._undo_button = QToolButton()
        self._undo_button.setText("Undo")
        self._undo_button.setToolTip("Undo the last terrain change (Ctrl+Z)")
        self._undo_button.clicked.connect(self._c.undo)
        self._redo_button = QToolButton()
        self._redo_button.setText("Redo")
        self._redo_button.setToolTip("Redo the undone terrain change (Ctrl+Y)")
        self._redo_button.clicked.connect(self._c.redo)
        row.addWidget(self._undo_button)
        row.addWidget(self._redo_button)
        return row

    # --- public API ---------------------------------------------------------------------------------

    def tool(self) -> str:
        """The active tool (one of TOOLS)."""
        return self._tool

    def set_tool(self, tool: str) -> None:
        """Makes tool active: updates the buttons, drops the selection when a drawing tool is picked (so the
        Settings show its starting values), and emits tool_changed when the tool changed."""
        if tool not in TOOLS:
            raise ValueError(f"unknown tool {tool!r}")
        changed = tool != self._tool
        self._tool = tool
        if tool in _SHAPES:
            self._shape = tool
            self._tool_buttons["shape"].setText(te.KIND_NAMES[tool])
        key = "shape" if tool in _SHAPES else tool
        self._tool_buttons[key].setChecked(True)
        if changed:
            if tool != "select":
                self._selected_import = None
                if self._c.selected_id is not None:
                    self._c.select(None)  # lists_changed rebuilds the Settings
            self._show_settings()
            self.tool_changed.emit(tool)

    def tool_values(self) -> dict:
        """The active tool's starting values: the fields of a new edit of that kind (empty for Select)."""
        return dict(self._values.get(self._tool, {}))

    def point_height_at(self, lat: float, lon: float) -> None:
        """Point tool: remembers the ground height at a click as the new height and shows it."""
        terrain = self._terrain_source()
        if terrain is None or not terrain.has_coverage(lat, lon):
            return
        self._values["point"]["height_m"] = round(float(terrain.height_m(lat, lon)), 1)
        self._ground_here = self._values["point"]["height_m"]
        self._show_settings(force=True)

    def ground_default(self, tool: str, key: str, height_m: float) -> None:
        """Makes height_m (rounded to 0.1 m) the tool's starting value for key, unless the user typed a value
        for that field in the tool's Settings (then theirs is kept). MainWindow calls it at a click with the
        natural ground height there, so a Flat pad (or a "set" area) starts level with the ground instead
        of at 0 m above sea level."""
        if (tool, key) in self._typed or tool not in self._values:
            return
        self._values[tool][key] = round(float(height_m), 1)
        self._show_settings()

    def set_mask_progress(self, done: int, total: int) -> None:
        """Shows "Masks rebuilding (done of total)" in the status line; nothing at 0 of 0."""
        self._mask_text = f"Masks rebuilding ({done} of {total})" if total else ""
        self._show_status()

    # --- status and save place ----------------------------------------------------------------------

    def _on_status(self, text: str) -> None:
        """The controller's status line (it keeps a terrain.json save failure and a bake failure in it), and
        the Retry button, shown only while the controller reports a bake failure."""
        self._status_text = text
        self._retry_button.setVisible(bool(self._c.bake_error()))
        self._show_status()

    def _show_status(self) -> None:
        """The status label: the controller's line, then the mask progress, each only when non-empty."""
        self._status_label.setText("\n".join(t for t in (self._status_text, self._mask_text) if t))

    def _on_save_to(self, key: str, on: bool) -> None:
        """A "Save new edits to" radio button was switched on."""
        if on:
            self._c.save_to = key

    # --- the list -----------------------------------------------------------------------------------

    def _on_lists_changed(self) -> None:
        """The controller's lists, selection or undo state changed: refresh everything shown."""
        self._rebuild(refresh_tiles=self.isVisible())

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        """Refreshes the DTED tile count when the panel is shown (reading it can load the DTED library)."""
        super().showEvent(event)
        self._refresh_tiles()

    def _refresh_tiles(self) -> None:
        """The grey "DTED tiles in use: N" line, N being the base DTED library's loaded tiles."""
        terrain = self._terrain_source()
        base = getattr(terrain, "base", terrain)
        tiles = getattr(base, "tiles", None)
        self._tiles_label.setText(f"DTED tiles in use: {len(tiles) if tiles is not None else 0}")

    def _rebuild(self, refresh_tiles: bool = True) -> None:
        """Rebuilds the three groups from the controller, keeping the selection and the scroll position,
        then the Undo/Redo state, the Settings and the tile count."""
        c = self._c
        bar = self._tree.verticalScrollBar()
        scroll = bar.value()
        self._busy = True
        try:
            self._tree.clear()
            want = c.selected_id or self._selected_import
            rows = {"import": c.imports, "everywhere": c.everywhere, "scenario": c.scenario}
            for key, title in _GROUPS:
                group = QTreeWidgetItem(self._tree, [title])
                group.setData(0, _ROLE_KIND, key)
                group.setFlags(Qt.ItemIsEnabled)
                for entry in rows[key]:
                    is_import = key == "import"
                    name = entry["name"]
                    missing = is_import and c.import_missing(entry["id"])
                    item = QTreeWidgetItem(group, [name + ("  (files missing)" if missing else "")])
                    item.setData(0, Qt.UserRole, entry["id"])
                    item.setData(0, _ROLE_KIND, "import" if is_import else "edit")
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                    item.setCheckState(0, Qt.Checked if entry.get("enabled", True) else Qt.Unchecked)
                    item.setToolTip(0, "Files are missing, so this import is skipped." if missing
                                    else "Tick to turn this on or off.")
                    if missing:
                        _grey(item)
                    if entry["id"] == want:
                        self._tree.setCurrentItem(item)
                group.setExpanded(True)
        finally:
            self._busy = False
        bar.setValue(scroll)
        self._undo_button.setEnabled(c.can_undo())
        self._redo_button.setEnabled(c.can_redo())
        if refresh_tiles:
            self._refresh_tiles()
        self._show_settings()

    def _row(self, item):
        """(kind, id) of a row ("import"/"edit"), or None for a group item or no item."""
        if item is None or item.parent() is None:
            return None
        return item.data(0, _ROLE_KIND), item.data(0, Qt.UserRole)

    def _on_selection(self) -> None:
        """The user picked a row: an edit becomes the controller's selection; an import is the panel's."""
        if self._busy:
            return
        row = self._row(self._tree.currentItem()) if self._tree.selectedItems() else None
        # Deferred (row read now, by value): the controller's select() rebuilds the tree, and clear() must not
        # run while the view is still inside its own click handling. Queued clicks apply in order: last wins.
        QTimer.singleShot(0, self, lambda: self._apply_selection(row))

    def _apply_selection(self, row) -> None:
        """Applies a row picked by the user: an edit becomes the controller's selection, an import the panel's."""
        if row is not None and row[0] == "edit":
            if self._c.find(row[1]) is None:
                return  # deleted between the click and now
            self._selected_import = None
            self._c.select(row[1])
            return
        self._selected_import = row[1] if row is not None else None
        if self._c.selected_id is not None:
            self._c.select(None)
        else:
            self._show_settings()

    def _on_item_changed(self, item, _column) -> None:
        """A check box was ticked or unticked: turns the edit or import on or off."""
        row = self._row(item)
        if self._busy or row is None:
            return
        on = item.checkState(0) == Qt.Checked
        apply = self._c.set_import_enabled if row[0] == "import" else self._c.set_enabled
        # Deferred: the controller's change rebuilds the tree (clear() deletes every item). Doing that now
        # would free this item while Qt is still inside its setCheckState/itemChanged call (a native crash).
        QTimer.singleShot(0, self, lambda: self._apply_enabled(apply, row[1], on))

    @staticmethod
    def _apply_enabled(apply, ident: str, on: bool) -> None:
        """Runs the deferred on/off change; an edit or import deleted since the tick is quietly skipped."""
        try:
            apply(ident, on)
        except KeyError:
            pass

    # --- context menu -------------------------------------------------------------------------------

    def context_menu_for(self, item) -> QMenu | None:
        """The right-click menu of a row (None for a group): Rename, Move up, Move down, Zoom to, Delete (an
        import: Remove) and, for an edit, Move to the other place. Each action goes through the controller."""
        row = self._row(item)
        if row is None:
            return None
        kind, ident = row
        c = self._c
        menu = QMenu(self)
        if kind == "import":
            menu.addAction("Rename").triggered.connect(lambda: self._rename(kind, ident))
            menu.addAction("Move up").triggered.connect(lambda: c.move_import(ident, -1))
            menu.addAction("Move down").triggered.connect(lambda: c.move_import(ident, 1))
            menu.addAction("Zoom to").triggered.connect(lambda: self._zoom(kind, ident))
            menu.addAction("Remove").triggered.connect(lambda: self._remove_import(ident))
            return menu
        place = c.find(ident)[0]
        other = "scenario" if place == "everywhere" else "everywhere"
        menu.addAction("Rename").triggered.connect(lambda: self._rename(kind, ident))
        menu.addAction("Move up").triggered.connect(lambda: c.reorder(ident, -1))
        menu.addAction("Move down").triggered.connect(lambda: c.reorder(ident, 1))
        menu.addAction("Zoom to").triggered.connect(lambda: self._zoom(kind, ident))
        menu.addAction("Delete").triggered.connect(lambda: c.delete_edit(ident))
        menu.addAction(f"Move to {_PLACE_NAMES[other]}").triggered.connect(lambda: c.move_to(ident, other))
        return menu

    def _on_context_menu(self, pos) -> None:
        """Shows the row's context menu where the user right-clicked."""
        menu = self.context_menu_for(self._tree.itemAt(pos))
        if menu is not None:
            menu.exec(self._tree.viewport().mapToGlobal(pos))
            menu.deleteLater()  # one menu per right-click: do not let them pile up under the panel

    def _rename(self, kind: str, ident: str) -> None:
        """Asks for a new name and applies it."""
        entry = self._entry(kind, ident)
        if entry is None:
            return
        name, ok = QInputDialog.getText(self, "Rename", "Name:", text=entry["name"])
        name = name.strip()
        if ok and name:
            (self._c.rename_import if kind == "import" else self._c.rename)(ident, name[:100])

    def _remove_import(self, ident: str) -> None:
        """Asks before removing an import (its copied files are deleted, spec 5.4), then removes it."""
        entry = self._entry("import", ident)
        if entry is None:
            return
        answer = QMessageBox.question(
            self, "Remove import", f"Remove '{entry['name']}'? Its imported copy is deleted from FlightCore "
            "(your original files are not touched).")
        if answer == QMessageBox.Yes:
            self._c.remove_import(ident)

    def _entry(self, kind: str, ident: str):
        """The import entry or edit dict for a row, or None when it is gone."""
        if kind == "import":
            return next((i for i in self._c.imports if i["id"] == ident), None)
        found = self._c.find(ident)
        return found[1] if found else None

    def _zoom(self, kind: str, ident: str) -> None:
        """Asks the map to show the row's area."""
        bounds = None
        if kind == "edit":
            entry = self._entry(kind, ident)
            bounds = te.edit_bounds(entry) if entry else None
        else:
            info = self._read_import(ident)
            bounds = info[1] if info else None
        if bounds is not None:
            self.zoom_requested.emit(bounds)

    # --- Settings -----------------------------------------------------------------------------------

    def _read_import(self, ident: str):
        """(files, (west, south, east, north), spacing m) of an import, read from its file headers (cached);
        None when a file is missing or unreadable."""
        entry = self._entry("import", ident)
        if entry is None:
            return None
        files = tuple(entry["files"])
        cached = self._import_info.get(ident)
        if cached is not None and cached[0] == files:
            return cached
        try:
            rasters = [HeightRaster(self._c.folder / "imports" / ident / name) for name in files]
        except (OSError, ValueError, KeyError):
            return None
        bounds = (min(r.west for r in rasters), min(r.south for r in rasters),
                  max(r.east for r in rasters), max(r.north for r in rasters))
        info = (files, bounds, min(r.post_spacing_m() for r in rasters))
        self._import_info[ident] = info
        return info

    def _on_units_changed(self, _units=None) -> None:
        self._show_settings(force=True)

    def _show_settings(self, force: bool = False) -> None:
        """Rebuilds the Settings form for what is selected (an edit, an import, or the active tool's starting
        values), unless it already shows exactly that."""
        c = self._c
        found = c.find(c.selected_id) if c.selected_id else None
        if found is not None:
            key = ("edit", json.dumps(found[1], sort_keys=True))
        elif self._selected_import is not None and self._entry("import", self._selected_import) is not None:
            key = ("import", json.dumps(self._entry("import", self._selected_import), sort_keys=True),
                   c.import_missing(self._selected_import))
        else:
            self._selected_import = None
            key = ("tool", self._tool, json.dumps(self._values.get(self._tool, {}), sort_keys=True))
        if key == self._form_key and not force:
            return
        previous, self._form_key = self._form_key, key
        if (self._own_commit and previous and previous[0] == key[0] == "edit" and found is not None
                and json.loads(previous[1])["id"] == found[1]["id"]):
            self._refresh_in_place(found[1])  # the user's own field change: keep the widgets (and focus)
            return
        old = self._settings_host.findChild(QWidget, "settingsForm")
        if old is not None:
            old.setParent(None)
            old.deleteLater()
        self._spins = {}
        self._width_label = None
        form_widget = QWidget(self._settings_host)
        form_widget.setObjectName("settingsForm")
        form = QFormLayout(form_widget)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        if key[0] == "edit":
            self._fill_edit(form, found[1])
        elif key[0] == "import":
            self._fill_import(form, self._entry("import", self._selected_import))
        else:
            self._fill_tool(form)
        self._settings_layout.addWidget(form_widget)

    def _refresh_in_place(self, edit: dict) -> None:
        """Shows the stored values of an edit in the existing Settings fields (no rebuild, so focus and
        the other fields' widgets stay), refreshing the base width line too."""
        for key, spin in self._spins.items():
            if key in edit:
                with QSignalBlocker(spin):
                    spin.setValue(edit[key])
            spin.setStyleSheet("")  # a field left red by an earlier refusal is fine again
            spin.setToolTip(spin.property("okTip"))
        if self._width_label is not None:
            self._width_label.setText(f"Base width: {fmt(te.base_width_m(edit), 'short', 'm')}")

    def _spin(self, form: QFormLayout, field: te.Field, value: float, commit) -> QDoubleSpinBox:
        """One number field: a spin box with the field's label, unit and decimals. Its range is wide on
        purpose so a typed out-of-range value reaches commit(value) -> error text or "" and is shown red
        with the message as its tooltip (the allowed range is in the tooltip). Applies on editingFinished."""
        # A metre field is shown in the scenario's units: heights and levels
        # as ground heights, widths, lengths, radii and blends as short
        # distances (m or ft). commit() still gets metres.
        quantity = None
        if field.unit == "m":
            quantity = "height" if field.key in _HEIGHT_KEYS else "short"
        unit = unit_of(quantity) if quantity else field.unit

        def shown(metres: float) -> float:
            return to_display(metres, quantity, "m") if quantity else metres

        spin = QDoubleSpinBox()
        spin.setRange(-1e9, 1e9)
        spin.setDecimals(field.decimals)
        spin.setSuffix(f" {unit}" if unit else "")
        spin.setValue(shown(value))
        low = f"above {shown(field.lo):g}" if field.lo_open else f"from {shown(field.lo):g}"
        spin.setToolTip(f"{field.label}: {low} up to {shown(field.hi):g} {unit}".strip())
        spin.setProperty("okTip", spin.toolTip())

        def done() -> None:
            """Commits the typed value (back in metres); red + message when refused."""
            message = commit(from_display(spin.value(), quantity, "m") if quantity else spin.value())
            spin.setStyleSheet(_RED if message else "")
            spin.setToolTip(message or spin.property("okTip"))

        spin.editingFinished.connect(done)
        form.addRow(field.label, spin)
        self._spins[field.key] = spin
        return spin

    def _fill_edit(self, form: QFormLayout, edit: dict) -> None:
        """Settings of a selected edit: its numbers (changes validate, then replace the edit), an operation
        box for an area, a Flatten button for an area, the base width for shapes, the stroke count of a brush."""
        c, kind = self._c, edit["kind"]

        def apply(**changes) -> str:
            """Validates the edit with these changes; applies it, or returns the first message."""
            current = c.find(edit["id"])
            if current is None:
                return ""
            edit_now = current[1]  # the form is kept between changes, so read the stored edit afresh
            new = {**edit_now, **changes}
            if all(self._same(new[k], edit_now.get(k), kind, k) for k in changes):
                return ""  # nothing changed at the field's precision: no undo step, no bake
            errors = te.validate_edit(new, "edit")
            if errors:
                return errors[0].split(": ", 1)[-1]
            self._own_commit = "operation" not in changes  # an operation change swaps the fields: rebuild
            try:
                c.replace_edit(edit["id"], new)
            finally:
                self._own_commit = False
            return ""

        if kind == "brush":
            form.addRow("Strokes", QLabel(str(len(edit["strokes"]))))
            return
        if kind == "area":
            combo = self._combo(te.AREA_OPERATIONS, edit["operation"])
            combo.currentTextChanged.connect(lambda op: apply(operation=op, **{
                f.key: self._stored(edit).get(f.key, f.default) for f in te.FIELDS["area"]}))
            form.addRow("Operation", combo)
            fields = [f for f in te.FIELDS["area"] if f.key == "blend_m"
                      or (f.key == "level_m") == (edit["operation"] == "set")]
        else:
            fields = te.FIELDS[kind]
        for field in fields:
            self._spin(form, field, edit.get(field.key, field.default),
                       lambda v, k=field.key: apply(**{k: v}))
        if kind == "area":
            button = QPushButton("Flatten")
            button.setToolTip("Set the level to the average ground height inside the area and flatten to it.")
            button.clicked.connect(lambda: self._flatten(self._stored(edit)))
            form.addRow("", button)
        if kind in _SHAPES and kind != "pad":
            self._width_label = QLabel(f"Base width: {fmt(te.base_width_m(edit), 'short', 'm')}")
            form.addRow("", self._width_label)

    def _stored(self, edit: dict) -> dict:
        """The controller's current version of an edit (the form is kept between changes, so closures must
        not use the dict the form was built from); the given dict if the edit is gone."""
        found = self._c.find(edit["id"])
        return found[1] if found else edit

    @staticmethod
    def _same(new, old, kind: str, key: str) -> bool:
        """True when a field's new value equals the stored one at the decimals the field shows."""
        if isinstance(new, str) or old is None:
            return new == old
        field = next((f for f in te.FIELDS.get(kind, ()) if f.key == key), None)
        digits = field.decimals if field else 6
        return round(float(new), digits) == round(float(old), digits)

    def _flatten(self, edit: dict) -> None:
        """Area Flatten: operation "set" at the mean ground height inside the polygon."""
        terrain = self._terrain_source()
        base = getattr(terrain, "base", terrain)
        level = self._c.level_inside(edit["points"], base)
        new = {**edit, "operation": "set", "level_m": round(level, 1)}
        if not te.validate_edit(new, "edit"):
            self._c.replace_edit(edit["id"], new)

    def _combo(self, options, current: str) -> QComboBox:
        """A drop-down of option names with `current` picked."""
        combo = QComboBox()
        combo.addItems(list(options))
        combo.setCurrentText(current)
        combo.setToolTip("What this does to the ground.")
        return combo

    def _fill_import(self, form: QFormLayout, entry: dict) -> None:
        """Read-only facts about an import: files, area, post spacing, unit and offset."""
        def line(text: str) -> QLabel:
            label = QLabel(text)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            return label

        form.addRow("Files", line(", ".join(entry["files"])))
        info = self._read_import(entry["id"])
        if info is None:
            form.addRow("", line("The files are missing or unreadable."))
        else:
            w, s, e, n = info[1]
            form.addRow("Area", line(f"{s:.4f}° to {n:.4f}° N, {w:.4f}° to {e:.4f}° E"))
            form.addRow("Spacing", line(f"{info[2]:.0f} m"))
        form.addRow("Unit", line("metres" if entry["unit"] == "m" else "feet"))
        form.addRow("Offset", line(fmt(entry["offset_m"], "height", "m", places=1)))

    def _fill_tool(self, form: QFormLayout) -> None:
        """Starting values of the active drawing tool (kept per tool for the session), or a hint for Select."""
        tool, values = self._tool, self._values.get(self._tool)
        if values is None:
            hint = QLabel("Select a row to see its numbers, or pick a tool to draw.")
            hint.setWordWrap(True)
            hint.setStyleSheet("color: #888888;")
            form.addRow(hint)
            return

        def commit(key: str, field: te.Field):
            """A commit function storing a range-checked value into this tool's starting values."""
            def run(value: float) -> str:
                """Stores value, or returns why not."""
                low_ok = value > field.lo if field.lo_open else value >= field.lo
                if not (low_ok and value <= field.hi):
                    return f"'{field.label}' must be {'above' if field.lo_open else 'from'} {field.lo:g} up to {field.hi:g}"
                if value != values.get(key):
                    self._typed.add((tool, key))  # a typed starting value wins over the ground default
                values[key] = value
                self._update_tool_width()
                return ""
            return run

        if tool in ("area", "brush"):
            options = te.AREA_OPERATIONS if tool == "area" else te.BRUSH_OPERATIONS
            combo = self._combo(options, values["operation"])
            combo.currentTextChanged.connect(lambda op: self._set_operation(op))
            form.addRow("Operation", combo)
        for field in te.FIELDS[tool]:
            if tool == "area" and (field.key == "level_m") != (values["operation"] == "set") and field.key != "blend_m":
                continue
            if tool == "brush" and field.key == "strength" and values["operation"] in ("smooth", "flatten"):
                field = te.Field("strength", "Strength", 0.0, 1.0, _BRUSH_FRACTION, "", lo_open=True, decimals=2)
            self._spin(form, field, values[field.key], commit(field.key, field))
        if tool == "brush" and values["operation"] == "flatten":
            self._spin(form, te.FIELDS["area"][0], values["level_m"], commit("level_m", te.FIELDS["area"][0]))
        if tool == "point" and self._ground_here is not None:
            hint = QLabel(f"Ground at the last click: {self._ground_here:.1f} m")
            hint.setStyleSheet("color: #888888;")
            form.addRow("", hint)
        if tool in _SHAPES and tool != "pad":
            self._width_label = QLabel()
            form.addRow("", self._width_label)
            self._update_tool_width()

    def _update_tool_width(self) -> None:
        """Refreshes the "Base width" line under a shape tool's starting values."""
        tool = self._tool
        if tool in _SHAPES and tool != "pad" and self._values.get(tool) and self._form_key and self._form_key[0] == "tool":
            label = getattr(self, "_width_label", None)
            if label is not None:
                edit = {"kind": tool, "lat": 0.0, "lon": 0.0, "points": [[0.0, 0.0], [0.0, 0.0]], **self._values[tool]}
                label.setText(f"Base width: {fmt(te.base_width_m(edit), 'short', 'm')}")

    def _set_operation(self, operation: str) -> None:
        """An area or brush tool's operation changed: store it, reset the brush strength to suit it
        (metres for raise/lower, a fraction for smooth/flatten) and rebuild the form."""
        values = self._values[self._tool]
        values["operation"] = operation
        if self._tool == "brush":
            values["strength"] = _BRUSH_FRACTION if operation in ("smooth", "flatten") else 5.0
        self._show_settings()
