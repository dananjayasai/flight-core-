"""ModelAssignmentDialog - lets the user, per Scene3DActorKind, see the
current 3D model, adjust its scale, import a custom .glb (binary glTF
only - a plain JSON .gltf can't pass model_manager._validate_glb) to
replace it, or reset back to the bundled default. Opened from Scene3DPanel's
"Models..." button. Same "ask right when it's needed" QDialog pattern as
AddEmitterDialog/WaypointTargetDialog.
"""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from fgcore.models3d.model_assignment import Scene3DActorKind
from fgcore.models3d.model_manager import InvalidModelError, ModelManager

_KIND_LABELS = {
    Scene3DActorKind.SUT: "SUT (Main Aircraft)",
    Scene3DActorKind.EMITTER_STATIC: "Static Emitter",
    Scene3DActorKind.EMITTER_AIRBORNE: "Airborne Emitter",
    Scene3DActorKind.EMITTER_MARINE: "Marine Emitter",
    Scene3DActorKind.EMITTER_SHIP: "Ship Emitter",
}


class ModelAssignmentDialog(QDialog):
    # (kind_name, model_path, scale) - emitted every time an import, scale
    # change, or reset actually changes what's live, so MainWindow can
    # relay it straight to Scene3DBridge.model_assignment_changed.
    model_previewed = Signal(str, str, float)

    def __init__(self, model_manager: ModelManager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("3D Models")
        self._model_manager = model_manager
        self._rows: dict[Scene3DActorKind, dict] = {}

        grid = QGridLayout()
        grid.addWidget(QLabel("<b>Kind</b>"), 0, 0)
        grid.addWidget(QLabel("<b>Model</b>"), 0, 1)
        grid.addWidget(QLabel("<b>Scale</b>"), 0, 2)

        for row_index, assignment in enumerate(model_manager.list_assignments(), start=1):
            kind = assignment.kind
            kind_label = QLabel(_KIND_LABELS[kind])
            model_label = QLabel(Path(assignment.model_path).name)
            scale_spin = QDoubleSpinBox()
            scale_spin.setRange(0.001, 1000.0)
            scale_spin.setDecimals(3)
            scale_spin.setValue(assignment.scale)
            import_button = QPushButton("Import Custom...")
            reset_button = QPushButton("Reset to Default")
            reset_button.setEnabled(not assignment.is_default)

            grid.addWidget(kind_label, row_index, 0)
            grid.addWidget(model_label, row_index, 1)
            grid.addWidget(scale_spin, row_index, 2)
            grid.addWidget(import_button, row_index, 3)
            grid.addWidget(reset_button, row_index, 4)

            self._rows[kind] = {
                "model_label": model_label,
                "scale_spin": scale_spin,
                "reset_button": reset_button,
            }

            import_button.clicked.connect(lambda _checked=False, k=kind: self._on_import_clicked(k))
            reset_button.clicked.connect(lambda _checked=False, k=kind: self._on_reset_clicked(k))
            scale_spin.editingFinished.connect(lambda k=kind: self._on_scale_changed(k))

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addWidget(buttons)

    def _on_import_clicked(self, kind: Scene3DActorKind) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Custom Model", "", "glTF Binary Models (*.glb)")
        if not path:
            return
        scale = self._rows[kind]["scale_spin"].value()
        try:
            assignment = self._model_manager.import_custom_model(kind, Path(path), scale)
        except InvalidModelError as exc:
            QMessageBox.warning(self, "Invalid Model", f"Couldn't import this file:\n{exc}")
            return
        self._apply_row_state(kind, assignment.model_path, assignment.scale, assignment.is_default)
        self.model_previewed.emit(kind.name, assignment.model_path, assignment.scale)

    def _on_reset_clicked(self, kind: Scene3DActorKind) -> None:
        assignment = self._model_manager.reset_to_default(kind)
        self._apply_row_state(kind, assignment.model_path, assignment.scale, assignment.is_default)
        self.model_previewed.emit(kind.name, assignment.model_path, assignment.scale)

    def _on_scale_changed(self, kind: Scene3DActorKind) -> None:
        scale = self._rows[kind]["scale_spin"].value()
        assignment = self._model_manager.set_scale(kind, scale)
        self.model_previewed.emit(kind.name, assignment.model_path, assignment.scale)

    def _apply_row_state(self, kind: Scene3DActorKind, model_path: str, scale: float, is_default: bool) -> None:
        row = self._rows[kind]
        row["model_label"].setText(Path(model_path).name)
        row["scale_spin"].setValue(scale)
        row["reset_button"].setEnabled(not is_default)

    def on_model_load_failed(self, kind_name: str, message: str) -> None:
        try:
            kind = Scene3DActorKind[kind_name]
        except KeyError:
            return
        QMessageBox.warning(
            self,
            "Model Failed to Load",
            f"The model for {_KIND_LABELS[kind]} failed to load in the 3D view:\n{message}\n\n"
            "Click 'Reset to Default' to revert.",
        )
