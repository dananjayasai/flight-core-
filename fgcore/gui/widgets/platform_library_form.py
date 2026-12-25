"""PlatformLibraryForm - the Platform Library page of Scenario Properties.
It edits every emitter kind's Platform Profile
(fgcore/platform_models/platform_profiles.py) in one grid: for
Static/Marine/Ship, the 3D model FlightGear shows (an .ac file, or a
FlightGear-relative model path) with Browse/Reset; for every kind, the
radar and EOIR sensor preset that Insert Default attaches to a new
platform of that kind, plus the RCS and IR signature the SUT's own radars
and sensors see that kind as (its target signature). Airborne's model is the "Emitter model" field on the FlightGear
page, so its row shows a pointer there instead of a model editor.

The form only edits copies and emits `changed` on every edit.
MainWindow._apply_platform_profiles saves profiles() on Apply, which
validation_errors() blocks while a chosen .ac is missing or not a valid
AC3D file, so a broken model never reaches the install step. set_profiles
puts the saved profiles back (Cancel). show_errors shows each message
under its model field, which gets a red border (set_field_error), plus a
one-line summary above the grid.
"""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS, EOIR_SIGNATURE_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RCS_PRESETS, SCENARIO_RCS_ID
from fgcore.mapping.models import MarkerKind
from fgcore.platform_models.ac3d import AcFormatError, validate_ac_file
from fgcore.platform_models.platform_profiles import PLACED_KINDS, PlatformProfile, default_profile


def _preset_combo(none_label: str, preset_names, selected: str | None) -> QComboBox:
    """A combo with a leading None item plus one item per preset name
    (userData = the preset id), pre-selecting `selected` if present."""
    combo = QComboBox()
    combo.addItem(none_label, None)
    for name in preset_names:
        combo.addItem(name, name)
    index = combo.findData(selected) if selected is not None else 0
    combo.setCurrentIndex(index if index >= 0 else 0)
    return combo


def _signature_combo(preset_names, selected: str) -> QComboBox:
    """A combo of preset names (userData = the id) with selected chosen,
    or the first preset when selected isn't one of them."""
    combo = QComboBox()
    for name in preset_names:
        combo.addItem(name, name)
    index = combo.findData(selected)
    combo.setCurrentIndex(index if index >= 0 else 0)
    return combo


class PlatformLibraryForm(QWidget):
    changed = Signal()

    def __init__(self, profiles: list[PlatformProfile], parent=None):
        super().__init__(parent)
        self._kinds = [profile.kind for profile in profiles]
        self._rows: dict[MarkerKind, dict] = {}

        grid = QGridLayout()
        headings = ("Kind", "3D model in FlightGear", "Default radar", "Default EOIR sensor", "Target RCS",
                    "Target IR signature")
        heading_tips = {
            2: "Insert Default attaches this radar to a new platform of this type.",
            3: "Insert Default attaches this EOIR sensor to a new platform of this type.",
        }
        for column, heading in enumerate(headings):
            heading_label = QLabel(f"<b>{heading}</b>")
            if column in heading_tips:
                heading_label.setToolTip(heading_tips[column])
            grid.addWidget(heading_label, 0, column)

        for row_index, profile in enumerate(profiles, start=1):
            kind = profile.kind
            row: dict = {}
            grid.addWidget(QLabel(kind.display_name), row_index, 0)
            if kind in PLACED_KINDS:
                model_edit = QLineEdit(profile.model_path)
                model_edit.setPlaceholderText("(none - map only)")
                model_edit.setMinimumWidth(320)
                browse_button = QPushButton("Browse...")
                browse_button.clicked.connect(lambda _checked=False, k=kind: self._on_browse(k))
                reset_button = QPushButton("Reset")
                reset_button.setToolTip("Back to this kind's default model.")
                reset_button.clicked.connect(lambda _checked=False, k=kind: self._on_reset(k))
                model_row = QWidget()
                model_layout = QHBoxLayout(model_row)
                model_layout.setContentsMargins(0, 0, 0, 0)
                model_layout.addWidget(model_edit, stretch=1)
                model_layout.addWidget(browse_button)
                model_layout.addWidget(reset_button)
                # The model row with its error message directly under it.
                model_error = make_error_label()
                model_cell = QWidget()
                cell_layout = QVBoxLayout(model_cell)
                cell_layout.setContentsMargins(0, 0, 0, 0)
                cell_layout.setSpacing(2)
                cell_layout.addWidget(model_row)
                cell_layout.addWidget(model_error)
                grid.addWidget(model_cell, row_index, 1)
                model_edit.textChanged.connect(self.changed)
                row["model_edit"] = model_edit
                row["model_error"] = model_error
            else:
                grid.addWidget(QLabel("Set by 'Emitter model' on the FlightGear page"), row_index, 1)
            row["model_path"] = profile.model_path
            row["radar_combo"] = _preset_combo("None (geometric LOS only)", RADAR_PRESETS, profile.radar_preset_id)
            row["eoir_combo"] = _preset_combo("None (no EOIR sensor)", EOIR_SENSOR_PRESETS, profile.eoir_preset_id)
            grid.addWidget(row["radar_combo"], row_index, 2)
            grid.addWidget(row["eoir_combo"], row_index, 3)
            row["rcs_combo"] = _signature_combo([SCENARIO_RCS_ID, *RCS_PRESETS], profile.rcs_preset_id)
            row["ir_combo"] = _signature_combo(EOIR_SIGNATURE_PRESETS, profile.ir_signature_preset_id)
            row["rcs_combo"].setToolTip("How strongly this type reflects radar when the SUT's own radars look at it.")
            row["ir_combo"].setToolTip("This type's IR/visual signature when the SUT's own EOIR sensors look at it.")
            grid.addWidget(row["rcs_combo"], row_index, 4)
            grid.addWidget(row["ir_combo"], row_index, 5)
            row["rcs_combo"].currentIndexChanged.connect(self.changed)
            row["ir_combo"].currentIndexChanged.connect(self.changed)
            row["radar_combo"].currentIndexChanged.connect(self.changed)
            row["eoir_combo"].currentIndexChanged.connect(self.changed)
            self._rows[kind] = row

        note = QLabel(
            "Model changes reach FlightGear only after 'Install Emitter Control Script' (Scenario Properties "
            "> FlightGear) and a FlightGear restart. The default radar and EOIR sensor are what Insert Default attaches to a new platform of that type. "
            "The target RCS and IR signature are what the SUT's own radars and sensors see."
        )
        note.setWordWrap(True)
        self._error_label = QLabel()
        self._error_label.setObjectName("fieldError")
        self._error_label.setWordWrap(True)
        self._error_label.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._error_label)
        layout.addLayout(grid)
        layout.addWidget(note)
        layout.addStretch(1)

    def _on_browse(self, kind: MarkerKind) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, f"Choose 3D model - {kind.display_name}", "",
            "AC3D models (*.ac);;FlightGear model XML (*.xml);;All files (*)",
        )
        if path:
            self._rows[kind]["model_edit"].setText(path)

    def _on_reset(self, kind: MarkerKind) -> None:
        self._rows[kind]["model_edit"].setText(default_profile(kind).model_path)

    def profiles(self) -> list[PlatformProfile]:
        """The edited profiles, one per kind, in the order passed in."""
        result = []
        for kind in self._kinds:
            row = self._rows[kind]
            model_path = row["model_edit"].text().strip() if "model_edit" in row else row["model_path"]
            result.append(PlatformProfile(
                kind=kind,
                model_path=model_path,
                radar_preset_id=row["radar_combo"].currentData(),
                eoir_preset_id=row["eoir_combo"].currentData(),
                rcs_preset_id=row["rcs_combo"].currentData(),
                ir_signature_preset_id=row["ir_combo"].currentData(),
            ))
        return result

    def validation_errors(self) -> list[str]:
        """One message per placed kind whose model path ends in .ac but is
        missing or not a structurally valid AC3D file. Only absolute .ac
        paths are checked; relative paths (e.g. "Models/...xml" or a
        relative .ac) are FlightGear-relative, aren't checkable from here
        and are left for FlightGear to resolve."""
        errors = []
        for kind in self._kinds:
            row = self._rows[kind]
            if "model_edit" not in row:
                continue
            path = row["model_edit"].text().strip()
            if not path.lower().endswith(".ac") or not Path(path).is_absolute():
                continue
            if not Path(path).is_file():
                errors.append(f"{kind.display_name}: model file not found: {path}")
                continue
            try:
                validate_ac_file(path)
            except AcFormatError as exc:
                errors.append(f"{kind.display_name}: not a valid AC3D model: {exc}")
        return errors

    def set_profiles(self, profiles: list[PlatformProfile]) -> None:
        """Shows these profiles again (Cancel). Same kinds, same order as
        the constructor's list."""
        for profile in profiles:
            row = self._rows[profile.kind]
            if "model_edit" in row:
                row["model_edit"].setText(profile.model_path)
            row["model_path"] = profile.model_path
            for combo, preset_id in ((row["radar_combo"], profile.radar_preset_id),
                                     (row["eoir_combo"], profile.eoir_preset_id)):
                index = combo.findData(preset_id) if preset_id is not None else 0
                combo.setCurrentIndex(index if index >= 0 else 0)
            for combo, preset_id in ((row["rcs_combo"], profile.rcs_preset_id),
                                     (row["ir_combo"], profile.ir_signature_preset_id)):
                combo.setCurrentIndex(max(combo.findData(preset_id), 0))

    def show_errors(self, errors: list[str]) -> None:
        """Shows each validation_errors message under the model field it
        names (every message starts with that kind's display name) and
        marks the field red; fields with no message are cleared. A short
        summary above the grid says something needs fixing. An empty list
        clears everything."""
        for kind in self._kinds:
            row = self._rows[kind]
            if "model_edit" not in row:
                continue
            prefix = f"{kind.display_name}: "
            message = next((error[len(prefix):] for error in errors if error.startswith(prefix)), None)
            set_field_error(row["model_edit"], row["model_error"], message)
        self._error_label.setText("Fix the model paths marked below before applying." if errors else "")
        self._error_label.setVisible(bool(errors))
