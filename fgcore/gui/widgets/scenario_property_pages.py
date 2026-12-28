"""Scenario and SUT Properties windows (docs/superpowers/specs/2026-12-06-
stk-style-workspace-design.md, section 4).

Both trees follow STK's groups (sub-project D, docs/superpowers/specs/
2026-12-14-stk-property-pages-d-design.md section 2).

Scenario: Basic > Time and Basic > Description (the two groups of one
ScenarioBasicForm without the folder row, one binding), Basic > Terrain
(TerrainSourcesPage: the DTED tiles line of sight uses), 2D Graphics >
Global Attributes (GlobalAttributesPage: the map display switches,
live), 3D Graphics > Models (PlatformLibraryForm), Environment (the Fuel &
Weather panel, live), FlightGear (the FlightGear launcher panel and the
emitter setup controls, live). SUT: Basic > Start Position
(StartPositionForm: aircraft and start position), Basic > Scenario Route
(ScenarioRouteForm: the route flown after Start Scenario), Basic >
FlightGear Route (the Route Manager, live), Signature (SutSignatureForm,
live), Attachments.

Live pages host panels MainWindow owns (HostedWidgetPage) whose changes
already take effect immediately; they have nothing to Apply. The two Basic
bindings build their result from the scenario as it is at Apply time
(get_info()) and change only the fields the user changed in that window
(_merge_changes), so the Scenario and SUT windows never undo each
other's changes (ruling 22 of the workspace plan), nor a change made
elsewhere while the window was open (Extend 1 h, a Save As rename), and
an untouched value is never rounded to the form's precision. A changed start position or start time is used the next time the
scenario starts or is reset to its start; it doesn't move the aircraft
now."""

from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QFontComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from fgcore.fonts import DEFAULT_FONTS, FONT_SIZES, OUTLINE_STYLES, SIZE_RANGES, font_value, outline_value
from fgcore.gui.widgets.platform_library_form import PlatformLibraryForm
from fgcore.gui.widgets.graphics_form import GraphicsBinding, GraphicsForm
from fgcore.gui.widgets.properties_window import EditBinding, HostedWidgetPage, PropertiesWindow, PropertyPage
from fgcore.gui.unit_widgets import UnitsBox
from fgcore.gui.widgets.rf_widgets import ClutterBox, RcsDefaultBox, RfEnvironmentBox
from fgcore.gui.widgets.scenario_route_form import ScenarioRouteForm
from fgcore.gui.widgets.scenario_forms import AirportChoice, ScenarioBasicForm, StartPositionForm
from fgcore.los.dted import DEFAULT_DTED_FOLDER, level_name
from fgcore.mapping.scenario_info import ScenarioInfo, validate_scenario_info
from fgcore.platform_models.platform_profiles import PlatformProfile

GetInfo = Callable[[], ScenarioInfo]
ApplyInfo = Callable[[ScenarioInfo], None]

_BASIC_ERROR_KEYS = ("name", "stop_utc")
# The page each Basic error is shown on (EditBinding.error_page).
_BASIC_ERROR_PAGES = {"name": ("Basic", "Description"), "stop_utc": ("Basic", "Time")}
_ROUTE_ERROR_KEYS = ("route",)
_START_ERROR_KEYS = ("airport", "start_point", "altitude_ft", "speed_kt", "heading_deg")
_LIVE_NOTE = "Changes on this page take effect immediately."


def _merge_changes(current, baseline, edited):
    """current with every field where edited differs from baseline taken
    from edited; the other fields keep current's value. A nested dataclass
    (the StartPosition) is merged field by field the same way, so changing
    the altitude doesn't round the stored latitude. A field current has as
    None (an airborne start with no point yet) takes the form's value even
    when unchanged: the form filled it in (from the airport) and would
    otherwise apply nothing there. Works on frozen and plain dataclasses."""
    changes = {}
    for item in fields(edited):
        new, old, now = (getattr(obj, item.name) for obj in (edited, baseline, current))
        if new == old and now is not None:
            continue
        if is_dataclass(new) and now is not None:
            new = _merge_changes(now, old, new)
        changes[item.name] = new
    return replace(current, **changes) if changes else current


class _InfoFormBinding(EditBinding):
    """Applies one of the two scenario forms (both have set_values,
    apply_to, show_errors and changed) to the current ScenarioInfo."""

    def __init__(self, form, error_keys: tuple[str, ...], get_info: GetInfo, on_apply: ApplyInfo, parent=None,
                 error_pages: dict[str, tuple[str, ...]] | None = None):
        super().__init__(parent)
        self._form = form
        self._error_keys = error_keys
        # error key -> the page that field is on, when the form spans pages.
        self._error_pages = error_pages or {}
        self._get_info = get_info
        self._on_apply = on_apply
        # True once Apply has shown errors: from then on every edit
        # re-validates, so a fixed field loses its red border at once.
        self._errors_shown = False
        self._load()
        form.changed.connect(lambda: self.set_dirty(True))
        form.changed.connect(self._refresh_shown_errors)

    def _load(self) -> None:
        """Fills the form from the scenario as it is now and keeps the
        form's own reading of it (apply_to straight after set_values) as
        the baseline. The baseline already carries the form's rounding
        (5-decimal latitude, whole feet, ...), so comparing the form to it
        later tells exactly which fields the user changed in this window."""
        info = self._get_info()
        self._form.set_values(info)
        self._baseline = self._form.apply_to(info)

    def _result(self) -> ScenarioInfo:
        """What Apply stores: the scenario as it is now (get_info()) with
        only the fields the user changed in this window replaced. A field
        changed elsewhere since the form was filled (Extend 1 h moves the
        stop time, Save As renames) or stored with more precision than the
        form shows keeps its current value."""
        return _merge_changes(self._get_info(), self._baseline, self._form.apply_to(self._baseline))

    def _refresh_shown_errors(self) -> None:
        """After a failed Apply, re-validates on every edit so a corrected
        field clears its error immediately. Untouched fields stay quiet
        until the first Apply."""
        if self._errors_shown:
            self._form.show_errors(self.validation_errors())

    def validation_errors(self) -> dict[str, str]:
        errors = validate_scenario_info(self._result())
        return {key: message for key, message in errors.items() if key in self._error_keys}

    def error_page(self, errors: dict[str, str]) -> tuple[str, ...] | None:
        """The page of the first error (in error_keys order) whose field
        is on a known page, else None (the binding's first page)."""
        for key in self._error_keys:
            if key in errors and key in self._error_pages:
                return self._error_pages[key]
        return None

    def show_errors(self, errors: dict[str, str]) -> None:
        if errors:
            self._errors_shown = True
        self._form.show_errors(errors)

    def reload_if_clean(self) -> None:
        """Refills the form from the scenario as it is now, unless the user
        has unapplied edits in it (those are kept). Used when the scenario
        changed outside the window, e.g. a route waypoint dragged on the map."""
        if not self.is_dirty():
            self._load()

    def apply(self) -> None:
        self._on_apply(self._result())
        # Refill from the stored result so the form shows outside changes
        # too and the next Apply compares against what is stored now.
        self._load()
        self._errors_shown = False
        self.set_dirty(False)

    def revert(self) -> None:
        self._load()
        self._errors_shown = False
        self._form.show_errors({})
        self.set_dirty(False)


class _PlatformLibraryBinding(EditBinding):
    def __init__(self, form: PlatformLibraryForm, profiles: list[PlatformProfile],
                 on_apply: Callable[[list[PlatformProfile]], None], parent=None):
        super().__init__(parent)
        self._form = form
        self._saved = profiles
        self._on_apply = on_apply
        self._errors_shown = False
        form.changed.connect(lambda: self.set_dirty(True))
        form.changed.connect(self._refresh_shown_errors)

    def _refresh_shown_errors(self) -> None:
        """After a failed Apply, re-validates on every edit so a corrected
        model path clears the message at once."""
        if self._errors_shown:
            self._form.show_errors(self._form.validation_errors())

    def validation_errors(self) -> dict[str, str]:
        errors = self._form.validation_errors()
        return {"models": "\n".join(errors)} if errors else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        if errors:
            self._errors_shown = True
        self._form.show_errors(errors["models"].split("\n") if errors.get("models") else [])

    def apply(self) -> None:
        self._saved = self._form.profiles()
        self._on_apply(self._saved)
        self._errors_shown = False
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_profiles(self._saved)
        self._errors_shown = False
        self._form.show_errors([])
        self.set_dirty(False)


class TerrainSourcesPage(QWidget):
    """Scenario > Basic > Terrain (spec 4.1): one table row per DTED tile
    the line-of-sight terrain library uses (File, Level, SW/NE corner,
    post spacing in arc-seconds), the files it skipped with their reason,
    a summary line, and Import Terrain... / Download Region Scenery... /
    Reload buttons. get_library() returns the library (None if it can't
    be loaded); reload() makes MainWindow re-scan the folder; on_import
    and on_download are MainWindow's Tools > Terrain handlers. The table
    refills after Reload and Import."""

    COLUMNS = ("File", "Level", "SW Latitude", "SW Longitude", "NE Latitude", "NE Longitude", "Spacing")

    def __init__(self, get_library: Callable[[], object], reload: Callable[[], None],
                 on_import: Callable[[], None], on_download: Callable[[], None], parent=None):
        super().__init__(parent)
        self._get_library = get_library
        self._reload = reload
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(220)
        self.skipped = QLabel()
        self.skipped.setWordWrap(True)
        import_button = QPushButton("Import Terrain...")
        import_button.clicked.connect(lambda: (on_import(), self.refill()))
        download_button = QPushButton("Download Region Scenery...")
        download_button.clicked.connect(on_download)
        reload_button = QPushButton("Reload")
        reload_button.setToolTip("Re-scan the terrain folder for DTED files")
        reload_button.clicked.connect(lambda: (self._reload(), self.refill()))
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        for button in (import_button, download_button, reload_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.summary)
        layout.addWidget(self.table, stretch=1)
        layout.addWidget(self.skipped)
        layout.addLayout(buttons)
        self.refill()

    def refill(self) -> None:
        library = self._get_library()
        tiles = library.tiles if library is not None else []
        skipped = library.skipped if library is not None else []
        self.table.setRowCount(len(tiles))
        for row, tile in enumerate(tiles):
            cells = (
                tile.path.name, level_name(tile), f"{tile.origin_lat:.4f}", f"{tile.origin_lon:.4f}",
                f"{tile.max_lat:.4f}", f"{tile.max_lon:.4f}", f'{tile.spacing_deg * 3600:g}"',
            )
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setToolTip(str(tile.path))
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()
        if tiles:
            self.summary.setText(
                f"Line of sight, detection, RWR and coverage use {len(tiles)} DTED tile(s) from {DEFAULT_DTED_FOLDER}. "
                "Outside them, the bundled Delhi patch is used, otherwise sea level."
            )
        else:
            self.summary.setText(
                f"No DTED tiles found in {DEFAULT_DTED_FOLDER}: line of sight treats the ground as sea level "
                "everywhere except the bundled Delhi patch. Use Import Terrain... to add tiles."
            )
        self.skipped.setText(
            "Skipped:\n" + "\n".join(f"{Path(path).name}: {reason}" for path, reason in skipped) if skipped else ""
        )
        self.skipped.setVisible(bool(skipped))


class FontsBox(QWidget):
    """Scenario > 2D Graphics > Fonts or 3D Graphics > Fonts (group D2,
    fgcore/fonts.py): a row each for the Small, Medium and Large fonts -
    font family, size (points in 2D, pixels in 3D), Bold and Italic - and
    in 3D the label text outline's style and colour. The families come
    from the fonts installed in Windows."""

    changed = Signal()

    def __init__(self, view: str, parent=None):
        super().__init__(parent)
        self._view = view
        self._rows: dict[str, tuple[QFontComboBox, QSpinBox, QCheckBox, QCheckBox]] = {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        for column, heading in enumerate(("", "Font", "Size", "", "")):
            grid.addWidget(QLabel(heading), 0, column)
        low, high = SIZE_RANGES[view]
        for row, size in enumerate(FONT_SIZES, start=1):
            family = QFontComboBox()
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.setSuffix(" pt" if view == "2d" else " px")
            bold, italic = QCheckBox("Bold"), QCheckBox("Italic")
            label = size.capitalize() + (" (default object font)" if size == "medium" else "")
            for column, widget in enumerate((QLabel(label + ":"), family, spin, bold, italic)):
                grid.addWidget(widget, row, column)
            family.currentFontChanged.connect(self._on_edit)
            spin.valueChanged.connect(self._on_edit)
            bold.toggled.connect(self._on_edit)
            italic.toggled.connect(self._on_edit)
            self._rows[size] = (family, spin, bold, italic)
        self.outline_combo = self.outline_colour_button = None
        self._outline_colour = DEFAULT_FONTS["3d"]["outline"]["colour"]
        if view == "3d":
            self.outline_combo = QComboBox()
            for style in OUTLINE_STYLES:
                self.outline_combo.addItem(style.capitalize(), style)
            self.outline_combo.setToolTip("A halo round each 3D label so it stays readable over terrain.")
            self.outline_colour_button = QPushButton()
            self.outline_colour_button.setToolTip("The outline's colour.")
            self.outline_colour_button.clicked.connect(self._choose_outline_colour)
            self.outline_combo.currentIndexChanged.connect(self._on_edit)
            grid.addWidget(QLabel("Text outline:"), len(FONT_SIZES) + 1, 0)
            grid.addWidget(self.outline_combo, len(FONT_SIZES) + 1, 1)
            grid.addWidget(self.outline_colour_button, len(FONT_SIZES) + 1, 2)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(len(FONT_SIZES) + 2, 1)
        self._loading = False
        self.set_value(None)

    def _on_edit(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _show_outline_colour(self) -> None:
        self.outline_colour_button.setText(self._outline_colour)
        self.outline_colour_button.setStyleSheet(f"background: {self._outline_colour};"
                                                 f" color: {'#000' if QColor(self._outline_colour).lightness() > 127 else '#fff'};")

    def _choose_outline_colour(self) -> None:
        colour = QColorDialog.getColor(QColor(self._outline_colour), self, "Outline colour")
        if colour.isValid():
            self._outline_colour = colour.name()
            self._show_outline_colour()
            self._on_edit()

    def value(self) -> dict:
        """{"small"/"medium"/"large": {"family", "size", "bold", "italic"}}
        plus, in 3D, "outline": {"style", "colour"}."""
        value = {size: {"family": family.currentFont().family(), "size": spin.value(),
                        "bold": bold.isChecked(), "italic": italic.isChecked()}
                 for size, (family, spin, bold, italic) in self._rows.items()}
        if self._view == "3d":
            value["outline"] = {"style": self.outline_combo.currentData(), "colour": self._outline_colour}
        return value

    def set_value(self, fonts: dict | None) -> None:
        """Shows one view's fonts (None = the defaults) without emitting changed."""
        whole = {self._view: fonts} if fonts else None
        self._loading = True
        try:
            for size, (family, spin, bold, italic) in self._rows.items():
                spec = font_value(whole, self._view, size)
                family.setCurrentFont(QFont(spec["family"]))
                spin.setValue(spec["size"])
                bold.setChecked(spec["bold"])
                italic.setChecked(spec["italic"])
            if self._view == "3d":
                outline = outline_value(whole)
                self.outline_combo.setCurrentIndex(max(self.outline_combo.findData(outline["style"]), 0))
                self._outline_colour = outline["colour"]
                self._show_outline_colour()
        finally:
            self._loading = False


class GlobalAttributesPage(QWidget):
    """Scenario > 2D Graphics > Global Attributes (spec 4.2) and 3D
    Graphics > Global Attributes (group D2): one checkbox per display
    switch, mirrored both ways with the control that already owns it (a
    map panel QCheckBox, a View menu QAction or a 3D toolbar QAction; all
    have isChecked, setChecked and toggled). toggles is [(label,
    control), ...]; rings, for the 3D page, is the 3D toolbar's Rings
    combo, mirrored by a copy of it. The page's connections from each
    control end with the page, because the receiving widget is deleted
    with it."""

    def __init__(self, toggles: list[tuple[str, object]], parent=None, heading: str = "Show on the 2D map:",
                 rings: QComboBox | None = None):
        super().__init__(parent)
        self.boxes: dict[str, QCheckBox] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(QLabel(heading))
        self.rings_combo = None
        if rings is not None:
            self.rings_combo = QComboBox()
            for index in range(rings.count()):
                self.rings_combo.addItem(rings.itemText(index), rings.itemData(index))
            self.rings_combo.setCurrentIndex(rings.currentIndex())
            self.rings_combo.currentIndexChanged.connect(rings.setCurrentIndex)
            rings.currentIndexChanged.connect(self.rings_combo.setCurrentIndex)
            layout.addWidget(self.rings_combo)
        for label, control in toggles:
            box = QCheckBox(label)
            box.setChecked(control.isChecked())
            box.toggled.connect(control.setChecked)
            control.toggled.connect(box.setChecked)
            self.boxes[label] = box
            layout.addWidget(box)
        layout.addStretch(1)


class _MetaBlockBinding(EditBinding):
    """Commits one page into a dict field of the scenario's settings
    (attr: "rf_environment" or "fonts"); Cancel shows the stored one
    again. key None: the box edits the block's top-level keys (the RF
    Environment page's rain keys); otherwise the box edits block[key] (RF
    "rcs" and "clutter", Fonts "2d" and "3d"). Either way the other pages'
    keys are kept, so pages sharing a block never wipe each other."""

    def __init__(self, box, get_info: GetInfo, on_apply_info: ApplyInfo, attr: str, key: str | None = None,
                 parent=None):
        super().__init__(parent)
        self._box, self._get_info, self._on_apply_info = box, get_info, on_apply_info
        self._attr, self._key = attr, key
        self.revert()
        box.changed.connect(lambda: self.set_dirty(True))

    def _stored(self) -> dict:
        return dict(getattr(self._get_info(), self._attr) or {})

    def apply(self) -> None:
        value = self._box.value()
        block = {**self._stored(), **(value if self._key is None else {self._key: value})}
        self._on_apply_info(replace(self._get_info(), **{self._attr: block}))
        self.set_dirty(False)

    def revert(self) -> None:
        stored = self._stored()
        self._box.set_value(stored if self._key is None else stored.get(self._key))
        self.set_dirty(False)


class _UnitsBinding(EditBinding):
    """Commits the Units page into the scenario's units (MainWindow then
    applies them everywhere); Cancel shows the stored ones again."""

    def __init__(self, box: UnitsBox, get_info: GetInfo, on_apply_info: ApplyInfo, parent=None):
        super().__init__(parent)
        self._box, self._get_info, self._on_apply_info = box, get_info, on_apply_info
        box.set_value(get_info().units)
        box.changed.connect(lambda: self.set_dirty(True))

    def apply(self) -> None:
        self._on_apply_info(replace(self._get_info(), units=self._box.value()))
        self.set_dirty(False)

    def revert(self) -> None:
        self._box.set_value(self._get_info().units)
        self.set_dirty(False)


def build_scenario_properties_window(
    get_info: GetInfo, on_apply_info: ApplyInfo, profiles: list[PlatformProfile],
    on_apply_profiles: Callable[[list[PlatformProfile]], None], environment_widget: QWidget,
    flightgear_widgets: list[QWidget], holder: QWidget, parent=None,
    terrain: tuple[Callable[[], object], Callable[[], None], Callable[[], None], Callable[[], None]] | None = None,
    map_toggles: list[tuple[str, object]] = (),
    view3d_toggles: tuple[list[tuple[str, object]], QComboBox] | None = None,
) -> PropertiesWindow:
    """terrain is (get_library, reload, on_import, on_download) for the
    Terrain page (TerrainSourcesPage); None shows an empty table.
    map_toggles is the 2D Global Attributes page's [(label, control), ...];
    view3d_toggles is the 3D page's (toggles, Rings combo), from the 3D
    View's toolbar (None: no 3D page)."""
    basic_form = ScenarioBasicForm(show_folder=False)
    basic = _InfoFormBinding(basic_form, _BASIC_ERROR_KEYS, get_info, on_apply_info,
                             error_pages=_BASIC_ERROR_PAGES)
    library_form = PlatformLibraryForm(profiles)
    library = _PlatformLibraryBinding(library_form, profiles, on_apply_profiles)
    rf_box = RfEnvironmentBox()
    rf_binding = _MetaBlockBinding(rf_box, get_info, on_apply_info, "rf_environment")
    rcs_box = RcsDefaultBox()
    rcs_binding = _MetaBlockBinding(rcs_box, get_info, on_apply_info, "rf_environment", "rcs")
    clutter_box = ClutterBox(scenario=True)
    clutter_binding = _MetaBlockBinding(clutter_box, get_info, on_apply_info, "rf_environment", "clutter")
    fonts_2d, fonts_3d = FontsBox("2d"), FontsBox("3d")
    fonts_2d_binding = _MetaBlockBinding(fonts_2d, get_info, on_apply_info, "fonts", "2d")
    fonts_3d_binding = _MetaBlockBinding(fonts_3d, get_info, on_apply_info, "fonts", "3d")
    units_box = UnitsBox()
    units_binding = _UnitsBinding(units_box, get_info, on_apply_info)
    if terrain is None:
        terrain = (lambda: None, lambda: None, lambda: None, lambda: None)

    def title() -> str:
        return f"{get_info().name} - Scenario Properties"

    window = PropertiesWindow(title(), [
        PropertyPage(("Basic", "Time"), basic_form.group("time"), basic,
                     note="A changed start time is used when the scenario starts or is reset to its start."),
        PropertyPage(("Basic", "Units"), units_box, units_binding,
                     note="How distances, altitudes, speeds and positions are shown and typed everywhere. "
                          "Stored values don't change, so switching back loses nothing."),
        PropertyPage(("Basic", "Terrain"), TerrainSourcesPage(*terrain),
                     note="The terrain line of sight, detection, RWR and coverage use."),
        PropertyPage(("Basic", "Description"), basic_form.group("description"), basic),
        PropertyPage(("2D Graphics", "Global Attributes"), GlobalAttributesPage(list(map_toggles)), note=_LIVE_NOTE),
        PropertyPage(("2D Graphics", "Fonts"), fonts_2d, fonts_2d_binding,
                     note="Small: grid and contour labels. Medium: object labels, routes and the legend. "
                          "Large: map messages. An object's Label font picks its own size."),
        *([PropertyPage(("3D Graphics", "Global Attributes"),
                        GlobalAttributesPage(list(view3d_toggles[0]), heading="Show in the 3D View:",
                                             rings=view3d_toggles[1]),
                        note="Saved with the scenario; the 3D View's toolbar shows the same switches.")]
          if view3d_toggles is not None else []),
        PropertyPage(("3D Graphics", "Fonts"), fonts_3d, fonts_3d_binding,
                     note="Labels in the 3D View: objects use Medium (or their own Label font), contour "
                          "labels one size smaller, access labels Small. Sizes are in screen pixels."),
        PropertyPage(("3D Graphics", "Models"), library_form, library),
        HostedWidgetPage(("Environment",), [environment_widget], holder, note=_LIVE_NOTE),
        PropertyPage(("RF", "Environment"), rf_box, rf_binding,
                     note="Rain for every radar, link, jammer and ESM path (signals above 1 GHz), over the "
                          "part of each path below the rain top."),
        PropertyPage(("RF", "Radar Cross Section"), rcs_box, rcs_binding,
                     note="The RCS of the SUT and every platform type whose RCS is 'Scenario default'. "
                          "A radar's Performance page keeps its own typed target RCS."),
        PropertyPage(("RF", "Radar Clutter"), clutter_box, clutter_binding,
                     note="The ground every radar whose clutter ground is 'Scenario default' sees. "
                          "Each radar keeps its own clutter on/off and cancellation."),
        HostedWidgetPage(("FlightGear",), flightgear_widgets, holder, note=_LIVE_NOTE),
    ], parent, title_for=title)
    basic.setParent(window)
    basic_form.setParent(window)
    basic_form.hide()
    library.setParent(window)
    for binding in (rf_binding, rcs_binding, clutter_binding, fonts_2d_binding, fonts_3d_binding):
        binding.setParent(window)
    window.rf_environment_box = rf_box
    window.rcs_default_box = rcs_box
    window.clutter_default_box = clutter_box
    window.fonts_boxes = {"2d": fonts_2d, "3d": fonts_3d}
    return window


def build_sut_properties_window(
    get_info: GetInfo, on_apply_info: ApplyInfo, aircraft_ids: list[str], airports: list[AirportChoice],
    signature_widget: QWidget, route_widget: QWidget, holder: QWidget, attachments_page: QWidget,
    parent=None,
) -> PropertiesWindow:
    start_form = StartPositionForm(aircraft_ids, airports)
    start = _InfoFormBinding(start_form, _START_ERROR_KEYS, get_info, on_apply_info)
    route_form = ScenarioRouteForm()
    route = _InfoFormBinding(route_form, _ROUTE_ERROR_KEYS, get_info, on_apply_info)
    # The SUT's graphics (group B spec, section 5) live in the scenario's
    # sut_graphics; no symbol (its aircraft icon stays) and no contours.
    graphics_form = GraphicsForm(with_symbol=False, with_contours=False)
    graphics = GraphicsBinding(
        graphics_form, lambda: get_info().sut_graphics,
        lambda value: on_apply_info(replace(get_info(), sut_graphics=value)),
    )
    window = PropertiesWindow("SUT Properties", [
        PropertyPage(
            ("Basic", "Start Position"), start_form, start,
            note="The start position is used when the scenario starts or is reset to its start.",
        ),
        PropertyPage(
            ("Basic", "Scenario Route"), route_form, route,
            note="The route the SUT flies after Start Scenario. With a route, the SUT starts heading "
                 "toward waypoint 1 (the Start Position heading is used only without a route).",
        ),
        HostedWidgetPage(("Basic", "FlightGear Route"), [route_widget], holder, note=_LIVE_NOTE),
        HostedWidgetPage(("Signature",), [signature_widget], holder, note=_LIVE_NOTE),
        PropertyPage(("Attachments",), attachments_page, note="Radars and sensors on the SUT. "
                     "Add and Remove take effect at once; each one has its own Properties window."),
        PropertyPage(("2D Graphics", "Attributes"), graphics_form.attributes_2d, graphics,
                     note="The SUT's short id is \"SUT\"."),
        PropertyPage(("3D Graphics", "Attributes"), graphics_form.attributes_3d, graphics),
    ], parent)
    start.setParent(window)
    route.setParent(window)
    graphics_form.setParent(window)
    graphics.setParent(window)
    window.graphics_form = graphics_form
    # MainWindow reaches these through the window: Pick on Map sends the
    # clicked points to the form, and a waypoint dragged on the map
    # refreshes the page (reload_if_clean).
    window.scenario_route_form = route_form
    window.scenario_route_binding = route
    # A start point dragged in the 3D View refreshes the Start Position page the same way.
    window.start_position_binding = start
    return window
