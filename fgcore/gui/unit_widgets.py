"""Widgets that show and take numbers in the scenario's units (group D
spec section 3.2). The numbers they hand back are always in the stored unit
(km, ft, m, kt), so a form's settings() and set_settings() keep their
shapes and a units switch never changes a stored number.

- UNITS_NOTIFIER.changed(Units) fires when the open scenario's units change;
  apply_units() sets them (fgcore.units.set_current) and fires it.
- UnitSpin: a number box for one quantity. It keeps the exact stored value,
  shows it converted with the unit as its suffix, and only replaces the
  stored value when the user edits the box.
- unit_label(text, quantity): a label "text (unit)" that follows the units.
- UnitColumn: converts one numeric table column (route tables).
- UnitsBox: the four combos of Scenario Properties > Basic > Units.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QTableWidgetItem, QWidget

from fgcore import units as u


class _Notifier(QObject):
    changed = Signal(object)


UNITS_NOTIFIER = _Notifier()


def apply_units(units: u.Units) -> None:
    """Makes units the open scenario's units and tells every widget."""
    u.set_current(units)
    UNITS_NOTIFIER.changed.emit(units)


class UnitSpin(QDoubleSpinBox):
    """A number box for quantity (fgcore.units) whose value is stored in
    stored_in. minimum and maximum are in stored_in too. decimals None
    uses the shown unit's usual decimals. Read and write it with
    value_stored() / set_value_stored(); stored_changed(float) fires with
    the stored value when the user changes it."""

    stored_changed = Signal(float)

    def __init__(self, quantity: str, stored_in: str, minimum: float, maximum: float,
                 decimals: int | None = None, parent=None) -> None:
        super().__init__(parent)
        self._quantity, self._stored_in = quantity, stored_in
        self._minimum, self._maximum, self._decimals = minimum, maximum, decimals
        self._stored = min(max(0.0, minimum), maximum)
        self._render()
        self.valueChanged.connect(self._on_value_changed)
        UNITS_NOTIFIER.changed.connect(self._render)

    def value_stored(self) -> float:
        return self._stored

    def set_value_stored(self, value: float) -> None:
        self._stored = min(max(float(value), self._minimum), self._maximum)
        self._render()

    def _render(self, _units=None) -> None:
        """Shows the stored value in the current unit: suffix, decimals,
        range and value, with valueChanged blocked so showing it doesn't
        count as an edit."""
        unit = u.unit_of(self._quantity)
        blocked = self.blockSignals(True)
        self.setSuffix(f" {unit}")
        self.setDecimals(u.decimals(unit) if self._decimals is None else self._decimals)
        self.setRange(u.to_display(self._minimum, self._quantity, self._stored_in),
                      u.to_display(self._maximum, self._quantity, self._stored_in))
        self.setValue(u.to_display(self._stored, self._quantity, self._stored_in))
        self.blockSignals(blocked)

    def _on_value_changed(self, shown: float) -> None:
        """A user edit: the typed number, converted back, becomes the stored value."""
        stored = u.from_display(shown, self._quantity, self._stored_in)
        self._stored = min(max(stored, self._minimum), self._maximum)
        self.stored_changed.emit(self._stored)


class _UnitLabel(QLabel):
    """A label "text (unit):". Its re-write is a method, so Qt drops the
    connection when the label is deleted (a plain function would be called
    on a deleted label)."""

    def __init__(self, text: str, quantity: str) -> None:
        super().__init__()
        self._text, self._quantity = text, quantity
        self._render()
        UNITS_NOTIFIER.changed.connect(self._render)

    def _render(self, _units=None) -> None:
        self.setText(f"{self._text} ({u.unit_of(self._quantity)}):")


def unit_label(text: str, quantity: str) -> QLabel:
    """A label reading "text (unit):" for quantity, re-written whenever the
    units change. text has no unit and no colon."""
    return _UnitLabel(text, quantity)


class UnitColumn:
    """One numeric table column for quantity, stored in stored_in
    (route tables). header() is "title (unit)" (plus per, e.g. "/s").
    text() writes a stored number as the shown number (no unit; "" for
    None); parse() reads a typed number back as a stored one.

    Cells made by item() remember the exact stored number, the text shown
    and the units it was shown in, so value() gives the stored number back
    unrounded while the text is untouched, reads a typed edit in the units
    the user saw, and rerender() re-shows a cell in new units without ever
    rounding the stored number."""

    def __init__(self, title: str, quantity: str, stored_in: str, places: int | None = None,
                 per: str = "") -> None:
        self.title, self.quantity, self.stored_in, self.places, self.per = title, quantity, stored_in, places, per

    def header(self) -> str:
        return f"{self.title} ({u.unit_of(self.quantity)}{self.per})"

    def text(self, stored: float | None) -> str:
        if stored is None:
            return ""
        unit = u.unit_of(self.quantity)
        places = u.decimals(unit) if self.places is None else self.places
        return f"{u.to_display(stored, self.quantity, self.stored_in):.{places}f}"

    def parse(self, text: str, units: u.Units | None = None) -> float:
        return u.from_display(float(text), self.quantity, self.stored_in, units)

    def item(self, stored: float | None) -> QTableWidgetItem:
        """A new cell showing stored in the current units."""
        item = QTableWidgetItem()
        self._show(item, stored)
        return item

    def value(self, item: QTableWidgetItem | None) -> float | None:
        """The cell's stored number: None when blank, NaN when the typed
        text isn't a number (validation reports NaN)."""
        if item is None:
            return None
        text = item.text().strip()
        memo = item.data(_CELL_ROLE)
        if memo is not None and text == memo[1]:
            return memo[0]
        if not text:
            return None
        try:
            return self.parse(text, memo[2] if memo is not None else None)
        except ValueError:
            return math.nan

    def rerender(self, item: QTableWidgetItem | None) -> None:
        """Re-shows the cell's stored number in the current units (callers
        block their itemChanged handling around it)."""
        if item is not None:
            value = self.value(item)
            if value is None or math.isfinite(value):
                self._show(item, value)

    def _show(self, item: QTableWidgetItem, stored: float | None) -> None:
        text = self.text(stored)
        item.setText(text)
        item.setData(_CELL_ROLE, (stored, text, u.current()))


# The item data role UnitColumn cells keep (stored, shown text, units) in.
_CELL_ROLE = Qt.UserRole + 41


# The Units page's combo labels, by choice value.
_LABELS = {
    "distance": {"km": "Kilometres (km)", "nmi": "Nautical miles (nmi)", "mi": "Statute miles (mi)"},
    "altitude": {"mixed": "Feet in the air, metres on the ground", "metres": "All metres", "feet": "All feet"},
    "speed": {"kt": "Knots (kt)", "km/h": "Kilometres per hour (km/h)", "m/s": "Metres per second (m/s)",
              "mph": "Miles per hour (mph)"},
    "position": {"decimal": "Decimal degrees", "dms": "Degrees, minutes, seconds", "mgrs": "MGRS grid reference"},
}
_ROW_TITLES = {"distance": "Distance:", "altitude": "Altitude:", "speed": "Speed:", "position": "Position:"}


class UnitsBox(QWidget):
    """Scenario Properties > Basic > Units: one combo per choice. value()
    is None while the box shows a never-set scenario's defaults untouched
    (so saving doesn't add a units block nobody chose), else the choices
    dict. changed fires on any combo change."""

    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._was_none = True
        self._combos: dict[str, QComboBox] = {}
        form = QFormLayout(self)
        for key, labels in _LABELS.items():
            combo = QComboBox()
            for value, label in labels.items():
                combo.addItem(label, value)
            combo.currentIndexChanged.connect(self._on_combo_changed)
            self._combos[key] = combo
            form.addRow(_ROW_TITLES[key], combo)
        self._combos["altitude"].setToolTip(
            "Flight altitudes (SUT, routes, aircraft) and ground heights (masts, terrain). The first choice "
            "keeps FlightCore's usual feet for flight altitudes and metres for ground heights.")

    def set_value(self, value: dict | None) -> None:
        units = u.Units.from_dict(value)
        for key, combo in self._combos.items():
            blocked = combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(getattr(units, key)))
            combo.blockSignals(blocked)
        self._was_none = value is None

    def value(self) -> dict | None:
        chosen = {key: combo.currentData() for key, combo in self._combos.items()}
        if self._was_none and chosen == u.DEFAULT_UNITS.to_dict():
            return None
        return chosen

    def _on_combo_changed(self, _index: int) -> None:
        self._was_none = False
        self.changed.emit()
