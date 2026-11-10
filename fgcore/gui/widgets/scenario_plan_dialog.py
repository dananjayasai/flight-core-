"""ScenarioPlanDialog - shown once, right after picking Simulation Mode in
ScenarioSetupWindow, before the map/tree builder is revealed. Asks "how
many of each emitter type will this scenario use" as a quick planning aid
(see docs/superpowers/specs/2026-11-03-scenario-plan-and-live-parity-
design.md). This is not validation: ScenarioSetupWindow never blocks Start
Scenario on the counts entered here, it only shows them as a checklist
while the user places emitters through the existing drag/click mechanism.
Uses the four real emitter MarkerKind values (fgcore/mapping/models.py) -
there is no sub-typing (e.g. "SAM" vs "AEW") in the data model, so this
dialog doesn't invent one.
"""

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from fgcore.mapping.models import MarkerKind

# The four emitter kinds a scenario can plan for, in the same order
# MarkerKind.display_name lists them in models.py - kept as an explicit
# tuple (not a comprehension over MarkerKind) so the combo box's order
# never silently changes if non-emitter kinds are ever added to the enum.
EMITTER_KINDS = (
    MarkerKind.EMITTER_STATIC,
    MarkerKind.EMITTER_AIRBORNE,
    MarkerKind.EMITTER_MARINE,
    MarkerKind.EMITTER_SHIP,
)


class ScenarioPlanDialog(QDialog):
    def __init__(self, parent=None, initial_plan: dict[MarkerKind, int] | None = None):
        """initial_plan pre-fills one row per kind already in the plan
        (used by ScenarioSetupWindow's "Edit Plan" button to reopen this
        dialog showing the currently-confirmed numbers, instead of always
        starting blank - see that button's own docstring). None/empty
        falls back to the original single default row."""
        super().__init__(parent)
        self.setWindowTitle("Scenario Plan")

        self._rows: list[tuple[QComboBox, QSpinBox]] = []
        self._rows_layout = QVBoxLayout()

        add_row_button = QPushButton("Add Row")
        add_row_button.clicked.connect(self._add_row)
        self._remove_row_button = QPushButton("Remove Row")
        self._remove_row_button.clicked.connect(self._remove_row)

        row_buttons = QHBoxLayout()
        row_buttons.addWidget(add_row_button)
        row_buttons.addWidget(self._remove_row_button)
        row_buttons.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("How many of each emitter type will this scenario use?"))
        layout.addLayout(self._rows_layout)
        layout.addLayout(row_buttons)
        layout.addWidget(buttons)

        # One row per kind already in initial_plan, or one blank default
        # row if there's nothing to pre-fill - the dialog never opens
        # with zero rows either way.
        if initial_plan:
            for kind, count in initial_plan.items():
                self._add_row(kind, count)
        else:
            self._add_row()

    def _add_row(self, initial_kind: MarkerKind | None = None, initial_count: int = 1) -> None:
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 0, 0, 0)
        kind_combo = QComboBox()
        for kind in EMITTER_KINDS:
            kind_combo.addItem(kind.display_name, kind)
        if initial_kind is not None:
            index = kind_combo.findData(initial_kind)
            if index >= 0:
                kind_combo.setCurrentIndex(index)
        count_spin = QSpinBox()
        count_spin.setRange(0, 20)
        count_spin.setValue(initial_count)
        row_layout.addWidget(kind_combo)
        row_layout.addWidget(count_spin)
        self._rows_layout.addWidget(row_widget)
        self._rows.append((kind_combo, count_spin))
        self._update_remove_row_enabled()

    def _remove_row(self) -> None:
        if len(self._rows) <= 1:
            return
        kind_combo, _count_spin = self._rows.pop()
        row_widget = kind_combo.parentWidget()
        self._rows_layout.removeWidget(row_widget)
        row_widget.deleteLater()
        self._update_remove_row_enabled()

    def _update_remove_row_enabled(self) -> None:
        self._remove_row_button.setEnabled(len(self._rows) > 1)

    def plan(self) -> dict[MarkerKind, int]:
        """Sums counts per kind across all rows (two rows with the same
        kind add together) and omits any kind left at a count of 0."""
        totals: dict[MarkerKind, int] = {}
        for kind_combo, count_spin in self._rows:
            kind = kind_combo.currentData()
            count = count_spin.value()
            if count <= 0:
                continue
            totals[kind] = totals.get(kind, 0) + count
        return totals
