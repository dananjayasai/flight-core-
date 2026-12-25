"""Forms for the Transmitter and Receiver attachments (C3a, spec
section 3.2), built like RadarForm: groups of widgets that the
Properties windows place on their pages, plus settings() /
set_settings() / validation_errors() / show_errors() and a changed
signal for user edits.

- CommAntennaEditor: a comm attachment's Antenna page. Embedded (an
  AntennaForm without the legacy sector model, and its plot) or Linked
  to one of the owner's Antenna attachments (its summary and plot,
  read-only, plus Open antenna...). The antenna is always evaluated at
  the transmitter's or receiver's own frequency.
- TransmitterForm: Basic, Signal, Antenna and Relay groups. Its role is
  communication or jammer (C3b): a jammer has a technique and a jamming
  bandwidth, and no Signal or Relay page.
- ReceiverForm: Basic, Link and Antenna groups. Its role is
  communication or ESM (C3b): an ESM receiver has a sensitivity, a
  frequency range and (Simple) a gain, and no Link or Performance page.
- ReceiverPerformancePanel: the read-only Performance page, filled
  from the receiver's settings and its latest LinkResult.

Field errors use field_errors.py (red border and a message under the
field). Styling comes only from theme.qss."""

import math
from dataclasses import replace
from typing import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from fgcore.units import fmt
from fgcore.attachments.model import (
    BANDWIDTH_AUTO, BANDWIDTH_MANUAL, COMM_COMPLEX, COMM_SIMPLE, MODEL_SECTOR, NOISE_NF, NOISE_TSYS,
    RECEIVER_FIELD_RANGES, RELAY_BENT_PIPE, RELAY_REGENERATIVE, ROLE_COMM, ROLE_ESM, ROLE_JAMMER,
    TECHNIQUE_BANDWIDTH_MHZ, TECHNIQUE_BARRAGE, TECHNIQUE_SPOT, TRANSMITTER_FIELD_RANGES, AntennaSettings,
    ReceiverSettings, TransmitterSettings, comm_antenna, receiver_field_errors, transmitter_field_errors,
)
from fgcore.comms.link_budget import range_at_zero_margin_km, system_temperature_k
from fgcore.comms.modulation import MODULATIONS
from fgcore.comms.report import format_ber, status_text
from fgcore.gui.widgets.attachment_forms import (
    AntennaForm, PatternPlot, antenna_summary_text, form_widget, make_spin, select_data,
)
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.rf_widgets import GainsLossesTable, PolarizationBox

_MODELS = ((COMM_SIMPLE, "Simple"), (COMM_COMPLEX, "Complex"))
_TRANSMITTER_ROLES = ((ROLE_COMM, "Communication"), (ROLE_JAMMER, "Jammer"))
_RECEIVER_ROLES = ((ROLE_COMM, "Communication"), (ROLE_ESM, "ESM (passive intercept)"))
_TECHNIQUES = ((TECHNIQUE_BARRAGE, "Barrage (wide band)"), (TECHNIQUE_SPOT, "Spot (narrow band)"))
_RELAY_MODES = ((RELAY_BENT_PIPE, "Bent pipe (amplify and re-send)"),
                (RELAY_REGENERATIVE, "Regenerative (demodulate and re-send)"))
_NOISE_MODES = ((NOISE_NF, "Noise figure"), (NOISE_TSYS, "System temperature"))
_BANDWIDTH_MODES = ((BANDWIDTH_AUTO, "Automatic (the signal's own bandwidth)"), (BANDWIDTH_MANUAL, "Manual"))
# The Target BER choices, 1e-2 down to 1e-12.
TARGET_BERS = tuple(10.0 ** -exponent for exponent in range(2, 13))
AUTO_LINK_LABEL = "Auto: strongest in band"
_COMPLEX_ONLY_NOTE = "Used by the Complex model only; the Simple model ignores the antenna."


def _spin(ranges: dict, name: str, decimals: int, value: float, tooltip: str):
    """make_spin with the minimum and maximum from ranges[name], the same
    limits the model's validator enforces on files."""
    minimum, maximum = ranges[name]
    return make_spin(minimum, maximum, decimals, value, tooltip)


def _combo(choices, tooltip: str) -> QComboBox:
    """A combo box of (data, label) choices."""
    combo = QComboBox()
    for value, label in choices:
        combo.addItem(label, value)
    combo.setToolTip(tooltip)
    return combo


def link_choice_data(owner_ref: str, name: str) -> str:
    """The Link from combo's item data for a transmitter: its owner
    reference and name joined by a newline (a name can't hold one, a
    QLineEdit never types it)."""
    return f"{owner_ref}\n{name}"


class CommAntennaEditor(QObject):
    """The Antenna page of a Transmitter or Receiver. airborne/targets as
    for AntennaForm. antenna_choices() gives the owner's Antenna names;
    resolve_antenna_name(name) their current settings (None when gone).
    widget is the page body."""

    changed = Signal()
    open_antenna_requested = Signal(str)

    def __init__(self, airborne: bool, targets: list[tuple[str, str]],
                 antenna_choices: Callable[[], list[str]],
                 resolve_antenna_name: Callable[[str], AntennaSettings | None], parent=None):
        super().__init__(parent)
        self._antenna_choices = antenna_choices
        self._resolve_antenna_name = resolve_antenna_name
        self._loading = False
        self.antenna_form = AntennaForm(airborne, targets, show_identity=False, parent=self)
        # A comm antenna can't be the legacy sector model (it has no gain
        # of its own), so the model list leaves it out.
        self.antenna_form.model_combo.removeItem(self.antenna_form.model_combo.findData(MODEL_SECTOR))
        self.source_combo = QComboBox()
        self.source_combo.setToolTip("This attachment's own antenna, or one of the platform's Antenna attachments.")
        self._link_error = make_error_label()
        self.linked_label = QLabel()
        self.linked_label.setWordWrap(True)
        self.embedded_plot = PatternPlot()
        self.linked_plot = PatternPlot()
        self.open_antenna_button = QPushButton("Open antenna...")
        self.open_antenna_button.clicked.connect(
            lambda: self.open_antenna_requested.emit(self.source_combo.currentData() or "")
        )
        self.complex_note = QLabel(_COMPLEX_ONLY_NOTE)
        self.complex_note.setObjectName("mutedLabel")
        self.complex_note.setWordWrap(True)
        self.widget = self._build()
        self.fill_sources(None)
        self.source_combo.currentIndexChanged.connect(self._on_edit)
        self.antenna_form.changed.connect(self._on_edit)

    def _build(self) -> QWidget:
        """The page: the Complex-only note, the source choice, then the
        embedded model/derived/pointing groups and plot, or the linked
        antenna's summary, plot and Open antenna... button."""
        source_row, source_form = form_widget()
        source_form.addRow("Antenna:", self.source_combo)
        source_form.addRow("", self._link_error)
        self._embedded_box = QWidget()
        embedded_layout = QVBoxLayout(self._embedded_box)
        embedded_layout.setContentsMargins(0, 0, 0, 0)
        for name in ("model", "derived", "pointing"):
            embedded_layout.addWidget(self.antenna_form.group(name))
        embedded_layout.addWidget(self.embedded_plot)
        self._linked_box = QWidget()
        linked_layout = QVBoxLayout(self._linked_box)
        linked_layout.setContentsMargins(0, 0, 0, 0)
        linked_layout.addWidget(self.linked_label)
        linked_layout.addWidget(self.linked_plot)
        linked_layout.addWidget(self.open_antenna_button, alignment=Qt.AlignLeft)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.complex_note)
        layout.addWidget(source_row)
        layout.addWidget(self._embedded_box)
        layout.addWidget(self._linked_box)
        layout.addStretch(1)
        return body

    def fill_sources(self, selected: str | None) -> None:
        """Embedded first, then "Linked to <name>" for each of the owner's
        antennas; selects selected (None = Embedded), or Embedded when that
        antenna is gone. Then refreshes the page."""
        self.source_combo.blockSignals(True)
        try:
            self.source_combo.clear()
            self.source_combo.addItem("Embedded (its own antenna)", None)
            for name in self._antenna_choices():
                self.source_combo.addItem(f"Linked to {name}", name)
            select_data(self.source_combo, selected)
        finally:
            self.source_combo.blockSignals(False)
        self.refresh()

    def set_frequency(self, frequency_mhz: float) -> None:
        """The transmitter's or receiver's frequency: the antenna's size,
        plot and summary are worked out at it."""
        self.antenna_form.set_radar_frequency(frequency_mhz)
        self.refresh()

    def set_complex(self, is_complex: bool) -> None:
        """Shows the "Complex model only" note while the model is Simple."""
        self.complex_note.setVisible(not is_complex)

    def refresh(self) -> None:
        """Shows the embedded or the linked part and redraws the plots."""
        link = self.source_combo.currentData()
        self._embedded_box.setVisible(link is None)
        self._linked_box.setVisible(link is not None)
        frequency = self.antenna_form.effective_frequency()
        if link is not None:
            linked = self._resolve_antenna_name(link)
            self.linked_label.setText(
                antenna_summary_text(linked, frequency) if linked is not None
                else f"The antenna '{link}' no longer exists."
            )
            self.linked_plot.set_antenna(linked, frequency)
        self.embedded_plot.set_antenna(self.antenna_form.settings(), frequency)

    def _on_edit(self, *_args) -> None:
        self.refresh()
        if not self._loading:
            self.changed.emit()

    def set_source(self, antenna: AntennaSettings | None, antenna_link: str | None) -> None:
        """Shows a stored antenna (embedded) or antenna_link (linked). A
        linked attachment's embedded form shows comm_antenna(), ready for
        a switch to Embedded."""
        self._loading = True
        try:
            self.antenna_form.set_settings(antenna if antenna is not None else comm_antenna())
            self.fill_sources(antenna_link)
        finally:
            self._loading = False

    def source(self) -> tuple[AntennaSettings | None, str | None]:
        """(antenna, antenna_link) as the settings store them: exactly one
        is set. An embedded antenna's own frequency_mhz is stored as None
        (as in comm_antenna()): it is always evaluated at the transmitter's
        or receiver's frequency, so the field would only mislead."""
        link = self.source_combo.currentData()
        if link is None:
            return replace(self.antenna_form.settings(), frequency_mhz=None), None
        return None, link

    def refresh_links(self, applied_link: str | None, latest_antenna: AntennaSettings | None,
                      latest_link: str | None) -> None:
        """As RadarForm.refresh_links: re-reads the owner's antenna names.
        While the page still shows applied_link it adopts the stored
        source (a rename elsewhere re-points it; a delete elsewhere, which
        embedded a copy, switches to Embedded showing that copy); a source
        picked here is kept while its antenna exists, else Embedded."""
        current = self.source_combo.currentData()
        follow = current == applied_link
        self._loading = True
        try:
            if follow and applied_link is not None and latest_link is None and latest_antenna is not None:
                self.antenna_form.set_settings(latest_antenna)
            self.fill_sources(latest_link if follow else current)
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """The embedded antenna's errors as "antenna.<field>", or
        "antenna_link" when the linked antenna no longer exists."""
        link = self.source_combo.currentData()
        if link is None:
            return {f"antenna.{key}": msg for key, msg in self.antenna_form.validation_errors().items()}
        if self._resolve_antenna_name(link) is None:
            return {"antenna_link": "That antenna no longer exists."}
        return {}

    def show_errors(self, errors: dict[str, str]) -> None:
        self.antenna_form.show_errors(
            {key[len("antenna."):]: msg for key, msg in errors.items() if key.startswith("antenna.")}
        )
        set_field_error(self.source_combo, self._link_error, errors.get("antenna_link"))


class _CommForm(QObject):
    """What TransmitterForm and ReceiverForm share: the identity group
    (name and an on/off checkbox), the model combo, the antenna editor,
    a changed signal that loading never fires, and the error labels."""

    changed = Signal()

    def __init__(self, enabled_text: str, enabled_tip: str, airborne: bool, targets, antenna_choices,
                 resolve_antenna_name, parent=None):
        super().__init__(parent)
        self._loading = False
        self._errors: dict[str, QLabel] = {}
        self.name_edit = QLineEdit()
        self.enabled_checkbox = QCheckBox(enabled_text)
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.setToolTip(enabled_tip)
        self.model_combo = _combo(_MODELS, "Simple: one figure for the whole end. Complex: power, losses, "
                                           "noise and the antenna's real gain toward the other end.")
        self.antenna_editor = CommAntennaEditor(airborne, targets, antenna_choices, resolve_antenna_name, self)
        self.antenna_editor.changed.connect(self._emit_changed)
        self.open_antenna_requested = self.antenna_editor.open_antenna_requested
        self._groups: dict[str, QWidget] = {}

    def _error(self, key: str) -> QLabel:
        """The error label under field key (made on first use)."""
        if key not in self._errors:
            self._errors[key] = make_error_label()
        return self._errors[key]

    def _identity_group(self) -> QWidget:
        widget, form = form_widget()
        form.addRow("Name:", self.name_edit)
        form.addRow("", self._error("name"))
        form.addRow("", self.enabled_checkbox)
        return widget

    def _connect(self, *signals) -> None:
        """Every widget signal that is a user edit: updates the visible
        rows and emits changed (unless loading)."""
        for signal in signals:
            signal.connect(self._on_edit)

    def _on_edit(self, *_args) -> None:
        self._update_rows()
        self._emit_changed()

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _update_rows(self) -> None:
        raise NotImplementedError

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    def set_identity(self, name: str, enabled: bool) -> None:
        self._loading = True
        try:
            self.name_edit.setText(name)
            self.enabled_checkbox.setChecked(enabled)
        finally:
            self._loading = False

    def name(self) -> str:
        return self.name_edit.text().strip()

    def role(self) -> str:
        """The role the form shows (role_combo, made by the subclass)."""
        return self.role_combo.currentData()

    def is_enabled(self) -> bool:
        return self.enabled_checkbox.isChecked()

    def refresh_links(self, applied, latest) -> None:
        """AttachmentBinding.refresh_from_store's hook, called when
        attachments changed anywhere. applied: the settings this window
        last loaded or applied; latest: the stored settings now. Re-reads
        the owner's antennas (CommAntennaEditor.refresh_links) and the
        relay-input or Link-from choices (_refresh_references), adopting
        the stored value wherever this window still shows the applied
        one, so a rename or delete made elsewhere is never written back
        under the old name."""
        self.antenna_editor.refresh_links(applied.antenna_link, latest.antenna, latest.antenna_link)
        self._loading = True
        try:
            self._refresh_references(applied, latest)
            self._update_rows()
        finally:
            self._loading = False

    def _refresh_references(self, applied, latest) -> None:
        raise NotImplementedError

    def _show_field_errors(self, errors: dict[str, str], widgets: dict) -> None:
        set_field_error(self.name_edit, self._error("name"), errors.get("name"))
        for key, widget in widgets.items():
            set_field_error(widget, self._error(key), errors.get(key))
        self.antenna_editor.show_errors(errors)


class TransmitterForm(_CommForm):
    """Every setting of one Transmitter. Groups: "identity", "basic"
    (model, frequency, EIRP for Simple or power and line loss for
    Complex), "signal" (data rate, modulation, coding gain; greyed for a
    bent-pipe relay, which passes its source's signal through), "antenna"
    (CommAntennaEditor.widget) and "relay" (off, or relay of one of the
    owner's receivers - receiver_choices() gives their names - and the
    relay mode). Basic also holds the role (communication or jammer) and,
    for a jammer, the technique and the jamming bandwidth; picking a
    technique sets the bandwidth to that technique's default, and
    switching to jammer turns Relay of off (a jammer can't relay)."""

    def __init__(self, airborne: bool, targets, antenna_choices, resolve_antenna_name,
                 receiver_choices: Callable[[], list[str]], parent=None):
        super().__init__("Transmitting", "Off: this transmitter sends nothing.", airborne, targets,
                         antenna_choices, resolve_antenna_name, parent)
        self._receiver_choices = receiver_choices
        r = TRANSMITTER_FIELD_RANGES
        self.role_combo = _combo(_TRANSMITTER_ROLES, "Communication: sends a data link to receivers. Jammer: "
                                                     "radiates noise over a band, drowning radars and receivers "
                                                     "in it.")
        self.technique_combo = _combo(_TECHNIQUES, "Barrage spreads the power over a wide band, spot puts it into "
                                                   "a narrow one. Picking one sets its default bandwidth (barrage "
                                                   "4000 MHz, spot 10 MHz).")
        self.jammer_bandwidth_spin = _spin(r, "jammer_bandwidth_mhz", 3, TECHNIQUE_BANDWIDTH_MHZ[TECHNIQUE_BARRAGE],
                                           "Width of the jamming band, centred on the frequency.")
        self.frequency_spin = _spin(r, "frequency_mhz", 3, 1000.0, "Carrier frequency (a jammer's band centre).")
        self.eirp_spin = _spin(r, "eirp_dbm", 2, 50.0, "Effective isotropic radiated power, the same in every direction.")
        self.power_spin = _spin(r, "power_dbm", 2, 40.0, "Power at the transmitter's output.")
        self.line_loss_spin = _spin(r, "line_loss_db", 2, 1.0, "Loss in the line between the transmitter and its antenna.")
        self.data_rate_spin = _spin(r, "data_rate_kbps", 3, 1000.0, "Information bit rate.")
        self.modulation_combo = _combo(((m, m) for m in MODULATIONS), "How the bits are put on the carrier.")
        self.coding_gain_spin = _spin(r, "coding_gain_db", 2, 0.0, "Forward error correction gain: lowers the "
                                      "Eb/N0 the receiver needs by this much.")
        self.relay_combo = QComboBox()
        self.relay_combo.setToolTip("Off: an ordinary transmitter. Otherwise it re-sends what this receiver hears.")
        self.relay_mode_combo = _combo(_RELAY_MODES, "Bent pipe adds the uplink's noise to the downlink's; "
                                                     "regenerative demodulates, so only bit errors carry on.")
        # The Signal group's own tooltips, put back when a bent-pipe relay
        # (which greys them with "Passed through from the source.") is undone.
        self._signal_tips = {w: w.toolTip() for w in (self.data_rate_spin, self.modulation_combo,
                                                      self.coding_gain_spin)}
        # Group C: how the antenna's wave is polarized (a mismatch with the
        # receiver costs signal) and a named list of extra dB (cable,
        # radome...) added to the EIRP.
        self.polarization_box = PolarizationBox(show_floor=False)
        self.gains_table = GainsLossesTable("Added to the EIRP (positive = gain, negative = loss).")
        self._fill_relay_combo(None)
        self._groups = {"identity": self._identity_group()}
        widget, form = form_widget()
        self._basic_form = form
        form.addRow("Role:", self.role_combo)
        form.addRow("", self._error("role"))
        form.addRow("Model:", self.model_combo)
        form.addRow("Frequency (MHz):", self.frequency_spin)
        form.addRow("", self._error("frequency_mhz"))
        form.addRow("EIRP (dBm):", self.eirp_spin)
        form.addRow("Power (dBm):", self.power_spin)
        form.addRow("Line loss (dB):", self.line_loss_spin)
        form.addRow("Technique:", self.technique_combo)
        form.addRow("Bandwidth (MHz):", self.jammer_bandwidth_spin)
        form.addRow("", self._error("jammer_bandwidth_mhz"))
        self._groups["basic"] = widget
        widget, form = form_widget()
        form.addRow("Data rate (kbit/s):", self.data_rate_spin)
        form.addRow("", self._error("data_rate_kbps"))
        form.addRow("Modulation:", self.modulation_combo)
        form.addRow("Coding gain (dB):", self.coding_gain_spin)
        form.addRow("Polarization:", self.polarization_box)
        form.addRow("Extra gains/losses:", self.gains_table)
        self._groups["signal"] = widget
        self._groups["antenna"] = self.antenna_editor.widget
        widget, form = form_widget()
        form.addRow("Relay of:", self.relay_combo)
        form.addRow("", self._error("relay_of"))
        form.addRow("Relay mode:", self.relay_mode_combo)
        self._groups["relay"] = widget
        # Connected before _connect, so the defaults are in place when
        # changed is emitted.
        self.role_combo.currentIndexChanged.connect(self._on_role_changed)
        self.technique_combo.currentIndexChanged.connect(self._on_technique_changed)
        self._connect(
            self.role_combo.currentIndexChanged, self.technique_combo.currentIndexChanged,
            self.jammer_bandwidth_spin.valueChanged,
            self.name_edit.textChanged, self.enabled_checkbox.toggled, self.model_combo.currentIndexChanged,
            self.frequency_spin.valueChanged, self.eirp_spin.valueChanged, self.power_spin.valueChanged,
            self.line_loss_spin.valueChanged, self.data_rate_spin.valueChanged,
            self.modulation_combo.currentIndexChanged, self.coding_gain_spin.valueChanged,
            self.relay_combo.currentIndexChanged, self.relay_mode_combo.currentIndexChanged,
            self.polarization_box.changed, self.gains_table.changed,
        )
        self.set_settings(TransmitterSettings())

    def _on_role_changed(self, *_args) -> None:
        """A user switch to jammer turns Relay of off."""
        if not self._loading and self.role() == ROLE_JAMMER:
            select_data(self.relay_combo, None)

    def _on_technique_changed(self, *_args) -> None:
        """A user's technique pick sets that technique's default bandwidth."""
        if not self._loading:
            self.jammer_bandwidth_spin.setValue(TECHNIQUE_BANDWIDTH_MHZ[self.technique_combo.currentData()])

    def _fill_relay_combo(self, selected: str | None) -> None:
        """"Off" first, then each of the owner's receivers. A stored name
        that is no longer a receiver here is still listed, marked
        "(missing)", so the setting isn't lost silently."""
        self.relay_combo.blockSignals(True)
        try:
            self.relay_combo.clear()
            self.relay_combo.addItem("Off (an ordinary transmitter)", None)
            names = list(self._receiver_choices())
            for name in names:
                self.relay_combo.addItem(name, name)
            if selected is not None and selected not in names:
                self.relay_combo.addItem(f"{selected} (missing)", selected)
            select_data(self.relay_combo, selected)
        finally:
            self.relay_combo.blockSignals(False)

    def _refresh_references(self, applied: TransmitterSettings, latest: TransmitterSettings) -> None:
        """Re-reads the owner's receivers into Relay of, keeping the choice
        made here, or adopting the stored relay_of (a receiver renamed
        elsewhere) while the combo still shows the applied one."""
        current = self.relay_combo.currentData()
        self._fill_relay_combo(latest.relay_of if current == applied.relay_of else current)

    def _update_rows(self) -> None:
        """Simple shows EIRP; Complex shows power and line loss; a jammer
        also shows its technique and bandwidth. A bent-pipe relay greys
        the Signal group. Pushes the frequency to the antenna."""
        is_complex = self.model_combo.currentData() == COMM_COMPLEX
        jammer = self.role() == ROLE_JAMMER
        self._basic_form.setRowVisible(self.eirp_spin, not is_complex)
        self._basic_form.setRowVisible(self.power_spin, is_complex)
        self._basic_form.setRowVisible(self.line_loss_spin, is_complex)
        self._basic_form.setRowVisible(self.technique_combo, jammer)
        self._basic_form.setRowVisible(self.jammer_bandwidth_spin, jammer)
        bent_pipe = self.relay_combo.currentData() is not None and self.relay_mode_combo.currentData() == RELAY_BENT_PIPE
        for widget, tooltip in self._signal_tips.items():
            widget.setEnabled(not bent_pipe)
            widget.setToolTip("Passed through from the source." if bent_pipe else tooltip)
        self.relay_mode_combo.setEnabled(self.relay_combo.currentData() is not None)
        self.antenna_editor.set_complex(is_complex)
        self.antenna_editor.set_frequency(self.frequency_spin.value())

    def settings(self) -> TransmitterSettings:
        antenna, link = self.antenna_editor.source()
        return TransmitterSettings(
            model=self.model_combo.currentData(), frequency_mhz=self.frequency_spin.value(),
            eirp_dbm=self.eirp_spin.value(), power_dbm=self.power_spin.value(),
            line_loss_db=self.line_loss_spin.value(), data_rate_kbps=self.data_rate_spin.value(),
            modulation=self.modulation_combo.currentData(), coding_gain_db=self.coding_gain_spin.value(),
            relay_of=self.relay_combo.currentData(), relay_mode=self.relay_mode_combo.currentData(),
            antenna=antenna, antenna_link=link, role=self.role(),
            jammer_technique=self.technique_combo.currentData(),
            jammer_bandwidth_mhz=self.jammer_bandwidth_spin.value(),
            polarization=self.polarization_box.value(), gains_losses=self.gains_table.value(),
        )

    def set_settings(self, settings: TransmitterSettings) -> None:
        self._loading = True
        try:
            select_data(self.role_combo, settings.role)
            select_data(self.technique_combo, settings.jammer_technique)
            self.jammer_bandwidth_spin.setValue(settings.jammer_bandwidth_mhz)
            select_data(self.model_combo, settings.model)
            self.frequency_spin.setValue(settings.frequency_mhz)
            self.eirp_spin.setValue(settings.eirp_dbm)
            self.power_spin.setValue(settings.power_dbm)
            self.line_loss_spin.setValue(settings.line_loss_db)
            self.data_rate_spin.setValue(settings.data_rate_kbps)
            select_data(self.modulation_combo, settings.modulation)
            self.coding_gain_spin.setValue(settings.coding_gain_db)
            self._fill_relay_combo(settings.relay_of)
            select_data(self.relay_mode_combo, settings.relay_mode)
            self.polarization_box.set_value(settings.polarization)
            self.gains_table.set_value(settings.gains_losses)
            self.antenna_editor.set_source(settings.antenna, settings.antenna_link)
            self._update_rows()
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """An empty name, transmitter_field_errors on the form's values
        (checked against a neutral antenna, so the antenna's own fields
        can't land on the transmitter's), and the antenna editor's
        errors."""
        errors = {} if self.name() else {"name": "Enter a name."}
        settings = self.settings()
        errors.update(transmitter_field_errors(replace(settings, antenna=comm_antenna(), antenna_link=None)))
        errors.update(self.antenna_editor.validation_errors())
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        self._show_field_errors(errors, {"frequency_mhz": self.frequency_spin, "data_rate_kbps": self.data_rate_spin,
                                         "relay_of": self.relay_combo, "role": self.role_combo,
                                         "jammer_bandwidth_mhz": self.jammer_bandwidth_spin})
        self.gains_table.show_error(errors.get("gains_losses"))


class ReceiverForm(_CommForm):
    """Every setting of one Receiver. Groups: "identity", "basic" (model;
    G/T for Simple; for Complex the noise mode with noise figure, antenna
    temperature and line loss, or the system temperature), "link" (Link
    from, Auto centre frequency, bandwidth, target BER, Marginal below)
    and "antenna". transmitter_choices() gives (label "Owner / Name",
    owner reference, transmitter name[, frequency MHz]) for every comm
    transmitter on every owner; the optional frequency is what the
    antenna is shown at for a named link. Basic also holds the role (communication or ESM); an ESM
    receiver shows its sensitivity, frequency range and, Simple, its
    gain in place of G/T (Complex: its antenna and line loss)."""

    def __init__(self, airborne: bool, targets, antenna_choices, resolve_antenna_name,
                 transmitter_choices: Callable[[], list[tuple[str, str, str]]], parent=None):
        super().__init__("Listening", "Off: this receiver hears nothing.", airborne, targets,
                         antenna_choices, resolve_antenna_name, parent)
        self._transmitter_choices = transmitter_choices
        # Link from combo data -> that transmitter's frequency in MHz (None
        # when transmitter_choices gave none), filled by _fill_link_combo.
        self._link_frequencies: dict[str, float | None] = {}
        r = RECEIVER_FIELD_RANGES
        self.role_combo = _combo(_RECEIVER_ROLES, "Communication: receives a data link. ESM: listens for every "
                                                  "radar, jammer and transmitter in a frequency range; an owner "
                                                  "with one takes its RWR from it.")
        self.sensitivity_spin = _spin(r, "sensitivity_dbm", 1, -65.0, "The weakest signal it hears, at its "
                                                                     "antenna's output.")
        self.esm_min_spin = _spin(r, "esm_min_mhz", 1, 500.0, "Lowest frequency it listens on.")
        self.esm_max_spin = _spin(r, "esm_max_mhz", 1, 18000.0, "Highest frequency it listens on.")
        self.gain_spin = _spin(r, "gain_dbi", 1, 0.0, "Antenna gain, the same in every direction (Simple model).")
        self.gt_spin = _spin(r, "gt_dbk", 2, -28.0, "Figure of merit: antenna gain over system noise temperature.")
        self.noise_mode_combo = _combo(_NOISE_MODES, "Work the system temperature out from a noise figure, "
                                                     "or type it in.")
        self.noise_figure_spin = _spin(r, "noise_figure_db", 2, 3.0, "Receiver noise figure.")
        self.antenna_temp_spin = _spin(r, "antenna_temp_k", 1, 290.0, "Noise temperature the antenna sees.")
        self.tsys_spin = _spin(r, "tsys_k", 1, 580.0, "System noise temperature.")
        self.line_loss_spin = _spin(r, "line_loss_db", 2, 0.0, "Loss in the line between the antenna and the receiver.")
        self.link_combo = QComboBox()
        self.link_combo.setToolTip("Which transmitter this receiver listens to.")
        self.frequency_spin = _spin(r, "frequency_mhz", 3, 1000.0, "Centre of the band Auto searches. A named "
                                    "link follows its transmitter's frequency.")
        self.bandwidth_mode_combo = _combo(_BANDWIDTH_MODES, "Receiver noise bandwidth.")
        self.bandwidth_spin = _spin(r, "bandwidth_mhz", 4, 1.0, "Receiver noise bandwidth.")
        self.target_ber_combo = QComboBox()
        for value in TARGET_BERS:
            self.target_ber_combo.addItem(f"{value:.0e}", value)
        self.target_ber_combo.setToolTip("The bit error rate the link must reach: it sets the required Eb/N0.")
        self.marginal_spin = _spin(r, "marginal_below_db", 1, 3.0, "A margin below this reads Marginal.")
        # Group C: the receiving antenna's polarization (with its cross-pol
        # floor: the most a mismatch can cost) and extra dB added to the
        # received power.
        self.polarization_box = PolarizationBox(show_floor=True)
        self.gains_table = GainsLossesTable("Added to the received power (positive = gain, negative = loss).")
        self._fill_link_combo(None)
        self._groups = {"identity": self._identity_group()}
        widget, form = form_widget()
        self._basic_form = form
        form.addRow("Role:", self.role_combo)
        form.addRow("", self._error("role"))
        form.addRow("Model:", self.model_combo)
        form.addRow("G/T (dB/K):", self.gt_spin)
        form.addRow("Noise:", self.noise_mode_combo)
        form.addRow("Noise figure (dB):", self.noise_figure_spin)
        form.addRow("Antenna temperature (K):", self.antenna_temp_spin)
        form.addRow("System temperature (K):", self.tsys_spin)
        form.addRow("Line loss (dB):", self.line_loss_spin)
        form.addRow("Sensitivity (dBm):", self.sensitivity_spin)
        form.addRow("Lowest frequency (MHz):", self.esm_min_spin)
        form.addRow("Highest frequency (MHz):", self.esm_max_spin)
        form.addRow("", self._error("esm_max_mhz"))
        form.addRow("Gain (dBi):", self.gain_spin)
        self._groups["basic"] = widget
        widget, form = form_widget()
        self._link_form = form
        form.addRow("Link from:", self.link_combo)
        form.addRow("", self._error("link_from"))
        form.addRow("Auto centre (MHz):", self.frequency_spin)
        form.addRow("Bandwidth:", self.bandwidth_mode_combo)
        form.addRow("Bandwidth (MHz):", self.bandwidth_spin)
        form.addRow("Target BER:", self.target_ber_combo)
        form.addRow("Marginal below (dB):", self.marginal_spin)
        form.addRow("Polarization:", self.polarization_box)
        form.addRow("Extra gains/losses:", self.gains_table)
        self._groups["link"] = widget
        self._groups["antenna"] = self.antenna_editor.widget
        self._connect(
            self.role_combo.currentIndexChanged, self.sensitivity_spin.valueChanged, self.esm_min_spin.valueChanged,
            self.esm_max_spin.valueChanged, self.gain_spin.valueChanged,
            self.name_edit.textChanged, self.enabled_checkbox.toggled, self.model_combo.currentIndexChanged,
            self.gt_spin.valueChanged, self.noise_mode_combo.currentIndexChanged,
            self.noise_figure_spin.valueChanged, self.antenna_temp_spin.valueChanged, self.tsys_spin.valueChanged,
            self.line_loss_spin.valueChanged, self.link_combo.currentIndexChanged, self.frequency_spin.valueChanged,
            self.bandwidth_mode_combo.currentIndexChanged, self.bandwidth_spin.valueChanged,
            self.target_ber_combo.currentIndexChanged, self.marginal_spin.valueChanged,
            self.polarization_box.changed, self.gains_table.changed,
        )
        self.set_settings(ReceiverSettings())

    def _fill_link_combo(self, link_from: dict | None) -> None:
        """Auto first, then every comm transmitter ("Owner / Name"). A
        stored link that names no current transmitter is still listed,
        marked "(missing)", so it isn't changed silently."""
        selected = link_choice_data(link_from["owner"], link_from["name"]) if link_from else None
        self.link_combo.blockSignals(True)
        try:
            self.link_combo.clear()
            self.link_combo.addItem(AUTO_LINK_LABEL, None)
            self._link_frequencies = {}
            for label, owner_ref, name, *frequency in self._transmitter_choices():
                data = link_choice_data(owner_ref, name)
                self.link_combo.addItem(label, data)
                self._link_frequencies[data] = frequency[0] if frequency else None
            if selected is not None and self.link_combo.findData(selected) < 0:
                self.link_combo.addItem(f"{link_from['name']} (missing)", selected)
            select_data(self.link_combo, selected)
        finally:
            self.link_combo.blockSignals(False)

    def _refresh_references(self, applied: ReceiverSettings, latest: ReceiverSettings) -> None:
        """Re-reads transmitter_choices() into Link from, keeping the
        choice made here, or adopting the stored link_from (a transmitter
        renamed elsewhere) while the combo still shows the applied one."""
        current = self._link_from()
        self._fill_link_combo(latest.link_from if current == applied.link_from else current)

    def _link_from(self) -> dict | None:
        data = self.link_combo.currentData()
        if data is None:
            return None
        owner, name = data.split("\n", 1)
        return {"owner": owner, "name": name}

    def _update_rows(self) -> None:
        """Simple shows G/T; Complex the noise rows for its noise mode and
        the line loss. An ESM receiver shows its sensitivity and frequency
        range instead of G/T and the noise rows, plus its gain when Simple
        (Complex keeps the line loss). The Auto centre shows only for
        Auto, the bandwidth only for Manual. Pushes the frequency to the
        antenna: _antenna_frequency."""
        is_complex = self.model_combo.currentData() == COMM_COMPLEX
        nf = self.noise_mode_combo.currentData() == NOISE_NF
        esm = self.role() == ROLE_ESM
        self._basic_form.setRowVisible(self.gt_spin, not is_complex and not esm)
        self._basic_form.setRowVisible(self.noise_mode_combo, is_complex and not esm)
        self._basic_form.setRowVisible(self.noise_figure_spin, is_complex and nf and not esm)
        self._basic_form.setRowVisible(self.antenna_temp_spin, is_complex and nf and not esm)
        self._basic_form.setRowVisible(self.tsys_spin, is_complex and not nf and not esm)
        self._basic_form.setRowVisible(self.line_loss_spin, is_complex)
        for widget in (self.sensitivity_spin, self.esm_min_spin, self.esm_max_spin):
            self._basic_form.setRowVisible(widget, esm)
        self._basic_form.setRowVisible(self.gain_spin, esm and not is_complex)
        self._link_form.setRowVisible(self.frequency_spin, self.link_combo.currentData() is None)
        self._link_form.setRowVisible(self.bandwidth_spin, self.bandwidth_mode_combo.currentData() == BANDWIDTH_MANUAL)
        self.antenna_editor.set_complex(is_complex)
        self.antenna_editor.set_frequency(self._antenna_frequency())

    def _antenna_frequency(self) -> float:
        """The frequency the antenna summary and plot are worked out at,
        matching the maths: an ESM receiver's band centre (esm_min +
        esm_max) / 2 (fgcore.comms.esm evaluates it at each emitter's own
        frequency, so the centre is a representative one); a named link's
        transmitter frequency (fgcore.comms.links evaluates the hop at it)
        when transmitter_choices gave one; else the Auto centre."""
        if self.role() == ROLE_ESM:
            return (self.esm_min_spin.value() + self.esm_max_spin.value()) / 2.0
        frequency = self._link_frequencies.get(self.link_combo.currentData())
        return frequency if frequency is not None else self.frequency_spin.value()

    def settings(self) -> ReceiverSettings:
        antenna, link = self.antenna_editor.source()
        return ReceiverSettings(
            model=self.model_combo.currentData(), gt_dbk=self.gt_spin.value(),
            noise_mode=self.noise_mode_combo.currentData(), noise_figure_db=self.noise_figure_spin.value(),
            antenna_temp_k=self.antenna_temp_spin.value(), tsys_k=self.tsys_spin.value(),
            line_loss_db=self.line_loss_spin.value(), link_from=self._link_from(),
            frequency_mhz=self.frequency_spin.value(), bandwidth_mode=self.bandwidth_mode_combo.currentData(),
            bandwidth_mhz=self.bandwidth_spin.value(), target_ber=self.target_ber_combo.currentData(),
            marginal_below_db=self.marginal_spin.value(), antenna=antenna, antenna_link=link, role=self.role(),
            sensitivity_dbm=self.sensitivity_spin.value(), esm_min_mhz=self.esm_min_spin.value(),
            esm_max_mhz=self.esm_max_spin.value(), gain_dbi=self.gain_spin.value(),
            polarization=self.polarization_box.value(), gains_losses=self.gains_table.value(),
        )

    def set_settings(self, settings: ReceiverSettings) -> None:
        self._loading = True
        try:
            select_data(self.role_combo, settings.role)
            self.sensitivity_spin.setValue(settings.sensitivity_dbm)
            self.esm_min_spin.setValue(settings.esm_min_mhz)
            self.esm_max_spin.setValue(settings.esm_max_mhz)
            self.gain_spin.setValue(settings.gain_dbi)
            select_data(self.model_combo, settings.model)
            self.gt_spin.setValue(settings.gt_dbk)
            select_data(self.noise_mode_combo, settings.noise_mode)
            self.noise_figure_spin.setValue(settings.noise_figure_db)
            self.antenna_temp_spin.setValue(settings.antenna_temp_k)
            self.tsys_spin.setValue(settings.tsys_k)
            self.line_loss_spin.setValue(settings.line_loss_db)
            self._fill_link_combo(settings.link_from)
            self.frequency_spin.setValue(settings.frequency_mhz)
            select_data(self.bandwidth_mode_combo, settings.bandwidth_mode)
            self.bandwidth_spin.setValue(settings.bandwidth_mhz)
            # A stored target BER that is not one of the listed decades (a
            # file may hold any value in range) is added as one extra
            # "(custom)" item, so Apply writes back exactly what was loaded.
            # Any custom item left from an earlier load is removed first.
            while self.target_ber_combo.count() > len(TARGET_BERS):
                self.target_ber_combo.removeItem(self.target_ber_combo.count() - 1)
            if not any(math.isclose(value, settings.target_ber, rel_tol=1e-9) for value in TARGET_BERS):
                self.target_ber_combo.addItem(f"{settings.target_ber:.1e} (custom)", settings.target_ber)
                self.target_ber_combo.setCurrentIndex(self.target_ber_combo.count() - 1)
            else:
                nearest = min(range(len(TARGET_BERS)), key=lambda i: abs(TARGET_BERS[i] - settings.target_ber))
                self.target_ber_combo.setCurrentIndex(nearest)
            self.marginal_spin.setValue(settings.marginal_below_db)
            self.polarization_box.set_value(settings.polarization)
            self.gains_table.set_value(settings.gains_losses)
            self.antenna_editor.set_source(settings.antenna, settings.antenna_link)
            self._update_rows()
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """As TransmitterForm.validation_errors, with receiver_field_errors."""
        errors = {} if self.name() else {"name": "Enter a name."}
        settings = self.settings()
        errors.update(receiver_field_errors(replace(settings, antenna=comm_antenna(), antenna_link=None)))
        errors.update(self.antenna_editor.validation_errors())
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        self._show_field_errors(errors, {"link_from": self.link_combo, "role": self.role_combo,
                                         "esm_max_mhz": self.esm_max_spin})
        self.gains_table.show_error(errors.get("gains_losses"))


class ReceiverPerformancePanel(QWidget):
    """The Receiver's read-only Performance page: G/T and T_sys (the
    latest link's when there is one, else what the settings give), the
    required Eb/N0 for the linked signal's modulation at the target BER,
    and the free-space range at 0 dB margin (R0 = R x 10^(margin/20) at
    the current geometry; "--" for a relayed chain, where it does not
    hold). "--" where there is no current link."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._settings_fn: Callable[[], ReceiverSettings] | None = None
        self._result_fn: Callable[[], object] | None = None
        form = QFormLayout(self)
        self._labels: dict[str, QLabel] = {}
        for key, label in (("gt", "G/T:"), ("tsys", "System temperature:"), ("status", "Link:"),
                           ("required", "Required Eb/N0:"), ("margin", "Margin:"), ("ber", "BER:"),
                           ("range", "Range at 0 dB margin:")):
            value = QLabel("--")
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self._labels[key] = value
            form.addRow(label, value)

    def follow(self, settings: Callable[[], ReceiverSettings], result: Callable[[], object]) -> None:
        """settings() gives the receiver settings to show (the window's
        current form values), result() its latest LinkResult or None.
        refresh() then updates from both; the Receiver window connects it
        to its form's changed signal, MainWindow to comm_links_updated (a
        method of this widget, so Qt drops the connection when the window
        closes)."""
        self._settings_fn, self._result_fn = settings, result
        self.refresh()

    def refresh(self) -> None:
        """update_from with the followed settings and result; nothing
        before follow()."""
        if self._settings_fn is not None:
            self.update_from(self._settings_fn(), self._result_fn())

    def text(self, key: str) -> str:
        """A row's current text (for tests)."""
        return self._labels[key].text()

    def update_from(self, settings: ReceiverSettings, result) -> None:
        """settings: the receiver's settings; result: its latest
        LinkResult, or None (no SUT telemetry yet)."""
        hop = result.hops[-1] if result is not None and result.hops else None
        if hop is not None:
            gt, tsys = hop.gt_dbk, hop.tsys_k
        elif settings.model == COMM_SIMPLE:
            gt, tsys = settings.gt_dbk, None
        else:
            gt = None
            tsys = (system_temperature_k(settings.antenna_temp_k, settings.line_loss_db, settings.noise_figure_db)
                    if settings.noise_mode == NOISE_NF else settings.tsys_k)
        self._labels["gt"].setText(f"{gt:.2f} dB/K" if gt is not None else "--")
        self._labels["tsys"].setText(f"{tsys:.1f} K" if tsys is not None else "--")
        self._labels["status"].setText(status_text(result))
        have = result is not None and result.margin_db is not None
        self._labels["required"].setText(
            f"{result.required_ebno_db:.2f} dB ({result.modulation})" if have else "--")
        self._labels["margin"].setText(f"{result.margin_db:.2f} dB" if have else "--")
        self._labels["ber"].setText(format_ber(result.ber) if have else "--")
        # R x 10^(margin/20) holds for one free-space hop only, so a relayed
        # chain (several hops) shows "--".
        single_hop = have and hop is not None and len(result.hops) == 1
        self._labels["range"].setText(
            fmt(range_at_zero_margin_km(hop.range_km, result.margin_db), "distance", "km", places=1)
            if single_hop else "--")
