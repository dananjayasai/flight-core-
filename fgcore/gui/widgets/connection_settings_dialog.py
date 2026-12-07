"""Tools > Connection Settings (spec section 3): the FlightGear host, UDP
telemetry port and telnet port that used to sit in the connection bar
above the old tabs. Not persisted, same as the old bar: every launch
starts from fgcore.config.DEFAULT_SETTINGS. While connected the fields are
read-only, because changing them only takes effect on the next Connect."""

from dataclasses import dataclass

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout

from fgcore.gui.widgets.field_errors import make_error_label, set_field_error


@dataclass(frozen=True)
class ConnectionSettings:
    host: str
    udp_port: int
    telnet_port: int


class ConnectionSettingsDialog(QDialog):
    def __init__(self, settings: ConnectionSettings, connected: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Connection Settings")
        self._host_edit = QLineEdit(settings.host)
        self._udp_spin = QSpinBox()
        self._udp_spin.setRange(1, 65535)
        self._udp_spin.setValue(settings.udp_port)
        self._telnet_spin = QSpinBox()
        self._telnet_spin.setRange(1, 65535)
        self._telnet_spin.setValue(settings.telnet_port)
        self._host_error = make_error_label()

        form = QFormLayout()
        form.setSpacing(8)
        form.addRow("FlightGear host:", self._host_edit)
        form.addRow("", self._host_error)
        form.addRow("Telemetry UDP port:", self._udp_spin)
        form.addRow("Telnet port:", self._telnet_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addLayout(form)
        if connected:
            note = QLabel("Disconnect first to change these.")
            note.setObjectName("liveNote")
            layout.addWidget(note)
            for widget in (self._host_edit, self._udp_spin, self._telnet_spin):
                widget.setEnabled(False)
                widget.setToolTip("Disconnect first to change these.")
        layout.addWidget(buttons)

    def settings(self) -> ConnectionSettings:
        """The values currently in the form."""
        return ConnectionSettings(self._host_edit.text().strip(), self._udp_spin.value(), self._telnet_spin.value())

    def accept(self) -> None:
        """Closes with OK only for a non-empty host; otherwise shows the
        inline error under the host field and keeps the dialog open."""
        if not self._host_edit.text().strip():
            set_field_error(self._host_edit, self._host_error, "Enter the FlightGear host (127.0.0.1 for this PC).")
            return
        set_field_error(self._host_edit, self._host_error, None)
        super().accept()
