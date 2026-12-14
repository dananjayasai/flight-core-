"""AddEmitterDialog - asked when an emitter is placed (map right-click
"Add Emitter", and Insert Object's Click on 2D Map). Shows every
EmitterForm group at once, in two columns: Basic, Radar and EOIR on the
left; the radar's Mode, Antenna, Transmitter and Receiver on the right
(the same groups the emitter Properties window shows as pages). The
position is the clicked map point, so Basic has no latitude/longitude.

The accessors are unchanged from before EmitterForm existed, so
MapPanel._on_emitter_context reads the result exactly as it did. Radar
type and EOIR sensor are pre-selected from the kind's Platform Profile
(default_radar_preset_id/default_eoir_preset_id, see docs/superpowers/
specs/2026-11-17-platform-profiles-and-static-emitter-model-design.md).
OK with an empty name shows the error under the field instead of
closing."""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QVBoxLayout

from fgcore.gui.widgets.emitter_form import DEFAULT_EMITTER_MAST_HEIGHT_M, DEFAULT_EMITTER_RANGE_KM, EmitterForm
from fgcore.mapping.models import MarkerKind

__all__ = ["AddEmitterDialog", "DEFAULT_EMITTER_RANGE_KM", "DEFAULT_EMITTER_MAST_HEIGHT_M"]

_LEFT_GROUPS = (("basic", "Basic"), ("range", "Range Ring"), ("radar", "Radar"), ("eoir", "EOIR"))
_RIGHT_GROUPS = (
    ("mode", "Radar - Mode"), ("antenna", "Radar - Antenna"),
    ("transmitter", "Radar - Transmitter"), ("receiver", "Radar - Receiver"),
)


class AddEmitterDialog(QDialog):
    def __init__(
        self, kind: MarkerKind, parent=None,
        default_radar_preset_id: str | None = None, default_eoir_preset_id: str | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"Add {kind.display_name}")
        self.form = EmitterForm(
            kind, default_radar_preset_id=default_radar_preset_id,
            default_eoir_preset_id=default_eoir_preset_id, show_position=False, parent=self,
        )

        columns = QHBoxLayout()
        columns.setSpacing(16)
        for groups in (_LEFT_GROUPS, _RIGHT_GROUPS):
            column = QVBoxLayout()
            column.setSpacing(8)
            for key, title in groups:
                box = QGroupBox(title)
                box_layout = QVBoxLayout(box)
                box_layout.addWidget(self.form.group(key))
                column.addWidget(box)
            column.addStretch(1)
            columns.addLayout(column)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addLayout(columns)
        layout.addWidget(buttons)
        self.form.name_edit.setFocus()

    def accept(self) -> None:
        errors = self.form.validation_errors()
        self.form.show_errors(errors)
        if not errors:
            super().accept()

    def name(self) -> str:
        return self.form.name()

    def range_km(self) -> float | None:
        return self.form.range_km()

    def mast_height_agl_m(self) -> float:
        return self.form.mast_height_agl_m()

    def radar_preset_id(self) -> str | None:
        return self.form.radar_preset_id()

    def eoir_sensor_preset_id(self) -> str | None:
        return self.form.eoir_sensor_preset_id()

    def facing_deg(self) -> float | None:
        return self.form.facing_deg()

    def sector_width_deg(self) -> float | None:
        return self.form.sector_width_deg()

    def radar_rf_params(self) -> dict | None:
        return self.form.radar_rf_params()
