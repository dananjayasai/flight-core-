"""The 2D Graphics / 3D Graphics pages of an emitter's or the SUT's
Properties window (docs/superpowers/specs/2026-12-24-object-graphics-design.md,
section 5).

GraphicsForm builds up to three page bodies from one ObjectGraphics:
- attributes_2d: Show, Colour (Choose... / Automatic), Symbol and Size
  (emitters only), Label, Line width;
- contours (emitters only): extra range rings (a distance list with
  Add/Remove), their style, distance labels and N/E/S/W ticks;
- attributes_3d: Show in 3D, Label in 3D, Route line in 3D.

Every widget has a "default" state that reads back as None, so an object the
user never styles keeps no settings at all and looks as it always has. Check
boxes whose default is on read back None when ticked and False when not.

GraphicsBinding commits the form through two callables (get the stored
settings, apply new ones), so one binding serves an emitter (its marker's
graphics) and the SUT (the scenario's sut_graphics)."""

from typing import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from fgcore.gui.widgets.attachment_forms import form_widget, select_data
from fgcore.gui.unit_widgets import UNITS_NOTIFIER, UnitSpin
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.properties_window import EditBinding
from fgcore.units import fmt
from fgcore.mapping.object_graphics import (
    CONTOUR_KM_RANGE,
    MAX_CONTOURS,
    MAX_LABEL_CHARS,
    SYMBOLS,
    ObjectGraphics,
    validate_graphics,
)

# Combo entries: (text, stored value); None is "the default look".
_LABEL_CHOICES = (("Default (short id and name)", None), ("Name", "name"), ("Short id", "short_id"),
                  ("Short id and name", "both"), ("Custom text", "custom"), ("Off", "off"))
_SIZE_CHOICES = (("Medium (default)", None), ("Small", "small"), ("Large", "large"))
_STYLE_CHOICES = (("Dashed (default)", None), ("Solid", "solid"), ("Dashed", "dashed"))
# The label's scenario font (Scenario Properties > 2D/3D Graphics > Fonts).
_LABEL_FONT_CHOICES = (("Medium (default)", None), ("Small", "small"), ("Large", "large"))
_SHOW_3D_CHOICES = (("Same as the 2D Map", None), ("Shown", True), ("Hidden", False))


def _combo(choices) -> QComboBox:
    combo = QComboBox()
    for text, value in choices:
        combo.addItem(text, value)
    return combo


def _on_or_none(check: QCheckBox) -> bool | None:
    """A default-on check box: ticked reads None (the default), unticked False."""
    return None if check.isChecked() else False


class GraphicsForm(QObject):
    """with_symbol / with_contours: build the Symbol and Size rows and the
    Contours page (emitters; the SUT has neither). changed fires on every
    user edit, not while set_graphics loads."""

    changed = Signal()

    def __init__(self, with_symbol: bool = True, with_contours: bool = True, parent=None):
        super().__init__(parent)
        self._loading = False
        self._colour: str | None = None

        # -- 2D Graphics > Attributes
        self.show_check = QCheckBox("Show on the 2D Map and in the 3D View")
        self.show_check.setToolTip("Unticked hides the object's symbol, label, rings, trail and route. "
                                   "It still detects and stays in the Emitters table.")
        self.colour_swatch = QLabel()
        self.colour_swatch.setFixedSize(36, 18)
        self.colour_button = QPushButton("Choose...")
        self.automatic_button = QPushButton("Automatic")
        self.automatic_button.setToolTip("Go back to the automatic colour.")
        self.symbol_combo = self.size_combo = None
        if with_symbol:
            self.symbol_combo = _combo((("Default for the kind", None),) + tuple((s.capitalize(), s) for s in SYMBOLS))
            self.size_combo = _combo(_SIZE_CHOICES)
        self.label_combo = _combo(_LABEL_CHOICES)
        self.label_text = QLineEdit()
        self.label_text.setMaxLength(MAX_LABEL_CHARS)
        self.label_text.setPlaceholderText("Label text")
        self._label_error = make_error_label()
        self.label_font_combo = _combo(_LABEL_FONT_CHOICES)
        self.label_font_combo.setToolTip("Which of the scenario's fonts (Scenario Properties > 2D/3D Graphics > "
                                         "Fonts) the label uses, on the map and in the 3D View. Contour labels "
                                         "use one size smaller.")
        self.line_width_spin = QSpinBox()
        self.line_width_spin.setRange(0, 5)
        self.line_width_spin.setSpecialValueText("Default")
        self.line_width_spin.setSuffix(" px")
        self.line_width_spin.setToolTip("Width of the trail and route lines.")

        # -- 2D Graphics > Contours
        self.contour_list = self.contour_spin = self.add_contour_button = self.remove_contour_button = None
        self.contour_style_combo = self.contour_labels_check = self.contour_ticks_check = None
        if with_contours:
            self.contour_list = QListWidget()
            self.contour_list.setMaximumHeight(140)
            # The distance to add, in the scenario's distance unit (stored in km).
            self.contour_spin = UnitSpin("distance", "km", *CONTOUR_KM_RANGE)
            self.contour_spin.set_value_stored(10.0)
            UNITS_NOTIFIER.changed.connect(self._on_units_changed)
            self.add_contour_button = QPushButton("Add")
            self.remove_contour_button = QPushButton("Remove")
            self.contour_style_combo = _combo(_STYLE_CHOICES)
            self.contour_labels_check = QCheckBox("Distance labels")
            self.contour_ticks_check = QCheckBox("N/E/S/W ticks")

        # -- 3D Graphics > Attributes
        self.show_3d_combo = _combo(_SHOW_3D_CHOICES)
        self.label_3d_check = QCheckBox("Label in the 3D View")
        self.route_3d_check = QCheckBox("Route line in the 3D View")

        self.attributes_2d = self._build_attributes_2d()
        self.contours = self._build_contours() if with_contours else None
        self.attributes_3d = self._build_attributes_3d()
        self._connect()
        self.set_graphics(None)

    # -- building -----------------------------------------------------------------

    def _build_attributes_2d(self) -> QWidget:
        widget, form = form_widget()
        form.addRow("", self.show_check)
        colour_row = QHBoxLayout()
        for item in (self.colour_swatch, self.colour_button, self.automatic_button):
            colour_row.addWidget(item)
        colour_row.addStretch(1)
        form.addRow("Colour:", colour_row)
        if self.symbol_combo is not None:
            form.addRow("Symbol:", self.symbol_combo)
            form.addRow("Size:", self.size_combo)
        form.addRow("Label:", self.label_combo)
        form.addRow("", self.label_text)
        form.addRow("", self._label_error)
        form.addRow("Label font:", self.label_font_combo)
        form.addRow("Line width:", self.line_width_spin)
        return widget

    def _build_contours(self) -> QWidget:
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(f"Extra range rings round the object (up to {MAX_CONTOURS}). "
                                "The Detection range ring on the Range page is drawn as well."))
        layout.addWidget(self.contour_list)
        row = QHBoxLayout()
        for item in (self.contour_spin, self.add_contour_button, self.remove_contour_button):
            row.addWidget(item)
        row.addStretch(1)
        layout.addLayout(row)
        widget, form = form_widget()
        form.addRow("Style:", self.contour_style_combo)
        form.addRow("", self.contour_labels_check)
        form.addRow("", self.contour_ticks_check)
        layout.addWidget(widget)
        layout.addStretch(1)
        return body

    def _build_attributes_3d(self) -> QWidget:
        widget, form = form_widget()
        form.addRow("Show in 3D:", self.show_3d_combo)
        form.addRow("", self.label_3d_check)
        form.addRow("", self.route_3d_check)
        form.addRow("", QLabel("Colour, label text and contours come from the 2D Graphics pages."))
        return widget

    def _connect(self) -> None:
        for check in (self.show_check, self.label_3d_check, self.route_3d_check,
                      self.contour_labels_check, self.contour_ticks_check):
            if check is not None:
                check.toggled.connect(self._edited)
        for combo in (self.symbol_combo, self.size_combo, self.label_combo, self.contour_style_combo,
                      self.show_3d_combo, self.label_font_combo):
            if combo is not None:
                combo.currentIndexChanged.connect(self._edited)
        self.label_combo.currentIndexChanged.connect(self._update_label_text_enabled)
        self.label_text.textEdited.connect(self._edited)
        self.line_width_spin.valueChanged.connect(self._edited)
        self.colour_button.clicked.connect(self._choose_colour)
        self.automatic_button.clicked.connect(lambda: self.set_colour(None))
        if self.contour_list is not None:
            self.add_contour_button.clicked.connect(self._add_contour)
            self.remove_contour_button.clicked.connect(self._remove_contour)

    # -- edits ----------------------------------------------------------------------

    def _edited(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _update_label_text_enabled(self, *_args) -> None:
        self.label_text.setEnabled(self.label_combo.currentData() == "custom")

    def _choose_colour(self) -> None:
        """Opens the colour picker on the current colour (white when
        automatic); a cancelled dialog changes nothing."""
        chosen = QColorDialog.getColor(QColor(self._colour or "#ffffff"), self.colour_button.window(),
                                       "Object colour")
        if chosen.isValid():
            self.set_colour(chosen.name())

    def set_colour(self, colour: str | None) -> None:
        """Shows colour ("#rrggbb", or None for automatic) on the swatch and
        reports an edit (unless loading)."""
        self._colour = colour
        self.colour_swatch.setStyleSheet(
            f"background: {colour}; border: 1px solid #555;" if colour else "border: 1px dashed #888;")
        self.colour_swatch.setToolTip(colour or "Automatic")
        self.automatic_button.setEnabled(colour is not None)
        self._edited()

    def _contours(self) -> tuple[float, ...]:
        """The listed distances in km (each item keeps its km in UserRole;
        its text is the distance in the scenario's unit)."""
        return tuple(float(self.contour_list.item(i).data(Qt.UserRole)) for i in range(self.contour_list.count()))

    def _set_contours(self, contours) -> None:
        self.contour_list.clear()
        for km in sorted(contours):
            item = QListWidgetItem(fmt(km, "distance", "km"))
            item.setData(Qt.UserRole, float(km))
            self.contour_list.addItem(item)
        self.add_contour_button.setEnabled(self.contour_list.count() < MAX_CONTOURS)

    def _on_units_changed(self, _units=None) -> None:
        """Re-writes the listed distances in the new unit (same km)."""
        row = self.contour_list.currentRow()
        self._set_contours(self._contours())
        self.contour_list.setCurrentRow(row)

    def _add_contour(self) -> None:
        """Adds the spin's distance, to the metre (a distance already listed is ignored)."""
        km = round(self.contour_spin.value_stored(), 3)
        if km not in self._contours() and self.contour_list.count() < MAX_CONTOURS:
            self._set_contours(self._contours() + (km,))
            self._edited()

    def _remove_contour(self) -> None:
        row = self.contour_list.currentRow()
        if row >= 0:
            kept = self._contours()
            self._set_contours(kept[:row] + kept[row + 1:])
            self._edited()

    # -- values ---------------------------------------------------------------------

    def set_graphics(self, graphics: ObjectGraphics | None) -> None:
        """Fills every widget from graphics (None = all defaults) without
        reporting a user edit."""
        g = graphics or ObjectGraphics()
        self._loading = True
        try:
            self.show_check.setChecked(g.show is not False)
            self.set_colour(g.colour)
            if self.symbol_combo is not None:
                select_data(self.symbol_combo, g.symbol)
                select_data(self.size_combo, g.symbol_size)
            select_data(self.label_combo, g.label_mode)
            self.label_text.setText(g.label_text or "")
            self._update_label_text_enabled()
            select_data(self.label_font_combo, g.label_font)
            self.line_width_spin.setValue(g.line_width or 0)
            if self.contour_list is not None:
                self._set_contours(g.contours_km or ())
                select_data(self.contour_style_combo, g.contour_style)
                self.contour_labels_check.setChecked(g.contour_labels is not False)
                self.contour_ticks_check.setChecked(g.contour_ticks is not False)
            select_data(self.show_3d_combo, g.show_3d)
            self.label_3d_check.setChecked(g.label_3d is not False)
            self.route_3d_check.setChecked(g.route_3d is not False)
        finally:
            self._loading = False

    def graphics(self) -> ObjectGraphics | None:
        """The settings shown, or None when every widget is at its default
        (so an untouched object stores nothing)."""
        label_mode = self.label_combo.currentData()
        result = ObjectGraphics(
            colour=self._colour,
            show=_on_or_none(self.show_check),
            label_mode=label_mode,
            label_text=self.label_text.text().strip() or None if label_mode == "custom" else None,
            symbol=self.symbol_combo.currentData() if self.symbol_combo is not None else None,
            symbol_size=self.size_combo.currentData() if self.size_combo is not None else None,
            line_width=self.line_width_spin.value() or None,
            contours_km=(self._contours() or None) if self.contour_list is not None else None,
            contour_style=self.contour_style_combo.currentData() if self.contour_list is not None else None,
            contour_labels=_on_or_none(self.contour_labels_check) if self.contour_list is not None else None,
            contour_ticks=_on_or_none(self.contour_ticks_check) if self.contour_list is not None else None,
            show_3d=self.show_3d_combo.currentData(),
            label_font=self.label_font_combo.currentData(),
            label_3d=_on_or_none(self.label_3d_check),
            route_3d=_on_or_none(self.route_3d_check),
        )
        return None if result == ObjectGraphics() else result

    def validation_errors(self) -> dict[str, str]:
        graphics = self.graphics()
        return validate_graphics(graphics) if graphics is not None else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.label_text, self._label_error, errors.get("label_text"))


class GraphicsBinding(EditBinding):
    """Commits a GraphicsForm: get() returns the stored settings (None =
    default look), apply(graphics) stores new ones. Cancel puts the stored
    settings back in the form."""

    def __init__(self, form: GraphicsForm, get: Callable[[], ObjectGraphics | None],
                 apply: Callable[[ObjectGraphics | None], None], parent=None):
        super().__init__(parent)
        self._form = form
        self._get = get
        self._apply = apply
        form.set_graphics(get())
        form.changed.connect(lambda: self.set_dirty(True))

    def validation_errors(self) -> dict[str, str]:
        return self._form.validation_errors()

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        self._apply(self._form.graphics())
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_graphics(self._get())
        self.set_dirty(False)
