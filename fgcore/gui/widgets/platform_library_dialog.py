"""PlatformLibraryDialog - edits every emitter kind's Platform Profile
(fgcore/platform_models/platform_profiles.py) in one grid: for
Static/Marine/Ship, the 3D model FlightGear shows (an .ac file, or a
FlightGear-relative model path) with Browse/Reset; for every kind, the
radar and EOIR sensor preset a newly placed emitter of that kind starts
with. Airborne's model is the existing "Emitter model" field in the
Emitters tab's FlightGear setup section, so its row shows a pointer there
instead of a model editor.

The dialog only edits copies: MainWindow reads profiles() after the user
clicks OK and saves them. accept() refuses to close while
validation_errors() is non-empty (a chosen .ac that's missing or not a
valid AC3D file), so a broken model never reaches the install step.
"""

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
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


class PlatformLibraryDialog(QDialog):
    def __init__(self, profiles: list[PlatformProfile], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Platform Library")
        self._kinds = [profile.kind for profile in profiles]
        self._rows: dict[MarkerKind, dict] = {}

        grid = QGridLayout()
        for column, heading in enumerate(("Kind", "3D model in FlightGear", "Default radar", "Default EOIR sensor")):
            grid.addWidget(QLabel(f"<b>{heading}</b>"), 0, column)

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
                model_cell = QWidget()
                model_layout = QHBoxLayout(model_cell)
                model_layout.setContentsMargins(0, 0, 0, 0)
                model_layout.addWidget(model_edit, stretch=1)
                model_layout.addWidget(browse_button)
                model_layout.addWidget(reset_button)
                grid.addWidget(model_cell, row_index, 1)
                row["model_edit"] = model_edit
            else:
                grid.addWidget(QLabel("Set by 'Emitter model' in the FlightGear setup section"), row_index, 1)
            row["model_path"] = profile.model_path
            row["radar_combo"] = _preset_combo("None (geometric LOS only)", RADAR_PRESETS, profile.radar_preset_id)
            row["eoir_combo"] = _preset_combo("None (no EOIR sensor)", EOIR_SENSOR_PRESETS, profile.eoir_preset_id)
            grid.addWidget(row["radar_combo"], row_index, 2)
            grid.addWidget(row["eoir_combo"], row_index, 3)
            self._rows[kind] = row

        note = QLabel(
            "Model changes reach FlightGear only after 'Install Emitter Control Script' and a FlightGear "
            "restart. Preset defaults apply to the next emitter you place."
        )
        note.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addWidget(note)
        layout.addWidget(buttons)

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

    def accept(self) -> None:
        errors = self.validation_errors()
        if errors:
            QMessageBox.warning(self, "Platform Library", "Fix these before saving:\n\n" + "\n".join(errors))
            return
        super().accept()
