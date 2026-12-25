"""Properties windows for attached radars and sensors, and the
Attachments page that platform and SUT Properties windows show
(docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md, section
3.4).

- Radar: Basic (name, Radiating, type, Use real RF values), Mode,
  Antenna, Transmitter, Receiver - one RadarForm committed by one
  AttachmentBinding - plus a read-only Performance page that follows the
  form as it is edited.
- Antenna: Basic, Model, Pointing, Pattern - one AntennaForm. A radar's own
  Antenna page offers Embedded or Linked (spec 3.2).
- Sensor: Basic, Field of View, Pointing, Constraints, Detection - one
  SensorForm. The Detection page shows the EOIR range at Pd 50% against
  the target signature; the Constraints page warns (without blocking
  Apply) when the maximum range is shorter than that.
- Transmitter: Basic, Signal, Antenna, Relay - one TransmitterForm.
- Receiver: Basic, Link, Antenna and a read-only Performance page that
  follows the form as it is edited - one ReceiverForm.
- AttachmentsPage: the owner's attachments in a list with Add Radar, Add
  Sensor, Remove and Properties... buttons. Its buttons act at once
  through MainWindow (there is nothing to Apply), and it re-reads the
  list whenever MainWindow says attachments changed.

on_apply(attachment) is MainWindow._apply_attachment: it stores the
edited copy and refreshes detection, map and browser."""

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from fgcore.attachments.model import ROLE_ESM, ROLE_JAMMER, Attachment, AttachmentType, DETECT_EOIR
from fgcore.gui.icons import icon
from fgcore.units import fmt
from fgcore.gui.widgets.body_mask_page import BodyMaskPage
from fgcore.gui.widgets.attachment_forms import (
    AntennaForm, PatternPlot, RadarForm, RadarPerformancePanel, SensorForm,
)
from fgcore.gui.widgets.comm_forms import ReceiverForm, ReceiverPerformancePanel, TransmitterForm
from fgcore.gui.widgets.object_browser_panel import attachment_row_text
from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage
from fgcore.los.attachment_detection import eoir_range_at_pd
from fgcore.los.eoir_presets import EoirSignaturePreset

ApplyAttachment = Callable[[Attachment], bool | None]
_LIVE_NOTE = "Changes on this page take effect at once."


class AttachmentBinding(EditBinding):
    """Commits a RadarForm or SensorForm to one attachment. Keeps the last
    applied copy so Cancel can put it back."""

    def __init__(self, form, attachment: Attachment, on_apply: ApplyAttachment, parent=None, body_page=None):
        super().__init__(parent)
        self._form = form
        # E3: the window's Body Mask page (or None). It edits a working copy that
        # apply() stores and revert() restores.
        self._body_page = body_page
        self._attachment = attachment
        self._on_apply = on_apply
        # Set by MainWindow: returns this attachment's current stored copy
        # (or None once removed), so refresh_from_store can pick up a
        # toggle or rename made elsewhere while this window is open.
        self.fetch: Callable[[], Attachment | None] | None = None
        # Set by MainWindow for an Antenna: True when another antenna on the
        # owner already has this name (spec 1.3).
        self.name_taken: Callable[[str], bool] | None = None
        # True once the user has typed a name or clicked Radiating in
        # this window; those widgets then keep the user's value.
        self._identity_edited = False
        self._load()
        form.changed.connect(lambda: self.set_dirty(True))
        if body_page is not None:
            body_page.changed.connect(lambda: self.set_dirty(True))
        form.name_edit.textEdited.connect(self._note_identity_edit)
        form.enabled_checkbox.clicked.connect(self._note_identity_edit)

    def _note_identity_edit(self, *_args) -> None:
        self._identity_edited = True

    def refresh_from_store(self) -> None:
        """Called when attachments changed anywhere: adopts the stored
        copy's name and enabled flag (a toggle or rename made from the
        Object Browser) so a later Apply does not write the stale values
        back. The name and Radiating widgets follow too, unless the user
        has edited them in this window. For a radar it also adopts the
        owner's antenna names and its stored antenna source
        (RadarForm.refresh_links), so an antenna renamed or deleted
        elsewhere isn't written back under its old name. For a transmitter
        or receiver it also adopts the stored antenna source and relay_of /
        link_from (CommForm.refresh_links)."""
        latest = self.fetch() if self.fetch is not None else None
        if latest is None:
            return
        if latest.type is AttachmentType.RADAR and getattr(self._form, "antenna_form", None) is not None:
            self._form.refresh_links(self._attachment.radar.antenna_link, latest.radar)
            self._attachment = replace(self._attachment, radar=replace(
                self._attachment.radar, antenna=latest.radar.antenna, antenna_link=latest.radar.antenna_link))
        if latest.type in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER):
            # Adopt what other windows and renames change: the antenna source
            # (an Antenna renamed or deleted) and the relay input (a receiver
            # renamed) or the link (a transmitter renamed). The form shows the
            # stored value wherever it still showed the applied one.
            field_name = latest.type.value
            applied, stored = getattr(self._attachment, field_name), getattr(latest, field_name)
            self._form.refresh_links(applied, stored)
            reference = "relay_of" if latest.type is AttachmentType.TRANSMITTER else "link_from"
            self._attachment = replace(self._attachment, **{field_name: replace(
                applied, antenna=stored.antenna, antenna_link=stored.antenna_link,
                **{reference: getattr(stored, reference)})})
        self._attachment = replace(self._attachment, name=latest.name, enabled=latest.enabled)
        if not self._identity_edited:
            self._form.set_identity(latest.name, latest.enabled)

    @property
    def attachment(self) -> Attachment:
        """The attachment as last applied (its name feeds the window title)."""
        return self._attachment

    def _load(self) -> None:
        self._form.set_identity(self._attachment.name, self._attachment.enabled)
        self._form.set_settings(self._settings_of(self._attachment))
        if self._body_page is not None:
            self._body_page.set_mask(self._attachment.body_mask)

    @staticmethod
    def _settings_of(attachment: Attachment):
        """The attachment's own settings object: radar, sensor, antenna,
        transmitter or receiver (the field named after its type)."""
        return getattr(attachment, attachment.type.value)

    def validation_errors(self) -> dict[str, str]:
        errors = self._form.validation_errors()
        # Only a rename is checked, like MainWindow._apply_attachment: a
        # hand-edited duplicate name must stay editable (plan ruling 17).
        if (self.name_taken is not None and self._form.name() and self._form.name() != self._attachment.name
                and self.name_taken(self._form.name())):
            errors["name"] = (f"Another {self._attachment.type.display_name.lower()} on this platform "
                              f"already has this name.")
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        kind = self._attachment.type
        settings = self._form.settings()
        edited = replace(
            self._attachment, name=self._form.name(), enabled=self._form.is_enabled(),
            **{kind_.value: (settings if kind_ is kind else None) for kind_ in AttachmentType},
            **({"body_mask": self._body_page.mask()} if self._body_page is not None else {}),
        )
        if self._on_apply(edited) is False:
            return
        self._attachment = edited
        self._identity_edited = False
        self.set_dirty(False)

    def revert(self) -> None:
        self._load()
        self._form.show_errors({})
        self._identity_edited = False
        self.set_dirty(False)


def _title(binding: AttachmentBinding, owner_label: str) -> str:
    attachment = binding.attachment
    return f"{attachment.name} on {owner_label} - {attachment.type.display_name} Properties"


def _stack(*widgets: QWidget) -> QWidget:
    """Several group widgets one above the other on one page."""
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(12)
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch(1)
    return body


def titled(title: str, widget: QWidget) -> QGroupBox:
    """widget inside a group box with a title, for a page with several parts."""
    box = QGroupBox(title)
    layout = QVBoxLayout(box)
    layout.addWidget(widget)
    return box


def build_radar_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, target_label: str, target_rcs_m2: float,
    on_apply: ApplyAttachment, parent=None, *, antenna_targets=None, antenna_choices=None,
    resolve_antenna_name=None, owner_kind: str = "facility", get_model=lambda: None,
) -> PropertiesWindow:
    form = RadarForm(airborne=airborne, antenna_targets=antenna_targets, antenna_choices=antenna_choices,
                     resolve_antenna_name=resolve_antenna_name)
    body_page = BodyMaskPage(owner_kind, get_model)
    binding = AttachmentBinding(form, attachment, on_apply, body_page=body_page)
    performance = RadarPerformancePanel()

    def update_performance() -> None:
        # Valid form: the figures from its current values (None type: the
        # rows blank). Invalid form: every row reads "--" (show_invalid)
        # so nothing from an earlier valid state stays up.
        settings = form.settings()
        if form.validation_errors():
            performance.show_invalid(settings)
        else:
            performance.update_from(settings, target_rcs_m2, target_label, form.resolved_antenna())

    form.changed.connect(update_performance)
    # refresh_links runs while loading (no changed, so no dirty mark): re-run
    # the figures when a linked antenna's contents changed elsewhere.
    form.links_refreshed.connect(update_performance)
    update_performance()
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("radar")), binding),
        PropertyPage(("Mode",), _stack(form.group("mode"), titled("Pulses and detection", form.group("waveform"))),
                     binding),
        PropertyPage(("Antenna",), form.group("antenna"), binding),
        PropertyPage(("Transmitter",), _stack(
            form.group("transmitter"), titled("Polarization (transmit and receive)", form.group("polarization")),
            titled("Additional gains and losses", form.group("gains"))), binding),
        PropertyPage(("Receiver",), form.group("receiver"), binding),
        PropertyPage(("Clutter",), form.group("clutter"), binding,
                     note="Ground echoes in the target's range cell. Needs real RF values and is worked out "
                          "from the radar's height above the ground and the target's range."),
        PropertyPage(("Performance",), performance,
                     note="Read-only. Computed from this page's current values, before Apply. Rain and "
                          "ground clutter depend on where the target is, so these ranges leave them out."),
        PropertyPage(("Body Mask",), body_page, binding,
                     note="Optional. Blocked directions count as no line of sight for this attachment."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    window.body_page = body_page
    window.performance_panel = performance
    window.performance_target_rcs_m2 = target_rcs_m2
    window.pattern_plots = [form.embedded_plot, form.linked_plot] if form.antenna_form is not None else []
    return window


def build_antenna_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    on_apply: ApplyAttachment, parent=None, *, owner_kind: str = "facility", get_model=lambda: None,
) -> PropertiesWindow:
    """An Antenna attachment's Properties (spec 3.2): Basic (name,
    Enabled, frequency), Model (the model and its fields, the legacy
    sector fields for the sector model), Pointing, and Pattern (the polar
    plot and the derived line), one AntennaForm committed by one
    AttachmentBinding. The plot follows the form as it is edited."""
    form = AntennaForm(airborne=airborne, targets=targets, show_identity=True)
    body_page = BodyMaskPage(owner_kind, get_model)
    binding = AttachmentBinding(form, attachment, on_apply, body_page=body_page)
    plot = PatternPlot()

    def update_plot() -> None:
        plot.set_antenna(form.settings(), form.effective_frequency())

    form.changed.connect(update_plot)
    update_plot()
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("frequency")), binding),
        PropertyPage(("Model",), _stack(form.group("model"), form.group("sector")), binding),
        PropertyPage(("Pointing",), form.group("pointing"), binding),
        PropertyPage(("Pattern",), _stack(plot, form.group("derived")), binding,
                     note="The plot follows this window's current values, before Apply."),
        PropertyPage(("Body Mask",), body_page, binding,
                     note="Optional. Blocked directions count as no line of sight for this attachment."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    window.body_page = body_page
    window.pattern_plot = plot
    return window


def _hide_pages_for_role(window: PropertiesWindow, form, role: str, paths) -> None:
    """Hides the pages at paths while the form's Role combo shows role,
    now and whenever the combo changes (loading included)."""
    def update() -> None:
        for path in paths:
            window.set_page_hidden(path, form.role() == role)

    form.role_combo.currentIndexChanged.connect(update)
    update()


def build_transmitter_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    on_apply: ApplyAttachment, parent=None, *, antenna_choices, resolve_antenna_name, receiver_choices,
    owner_kind: str = "facility", get_model=lambda: None,
) -> PropertiesWindow:
    """A Transmitter's Properties (C3 spec 3.2): Basic (name,
    Transmitting, model, frequency, EIRP or power and line loss), Signal
    (data rate, modulation, coding gain), Antenna (embedded or linked;
    used by the Complex model) and Relay - one TransmitterForm committed
    by one AttachmentBinding. A jammer's Signal and Relay pages are
    hidden, following the Role combo as it is loaded or edited."""
    form = TransmitterForm(airborne, targets, antenna_choices, resolve_antenna_name, receiver_choices)
    body_page = BodyMaskPage(owner_kind, get_model)
    binding = AttachmentBinding(form, attachment, on_apply, body_page=body_page)
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("basic")), binding),
        PropertyPage(("Signal",), form.group("signal"), binding),
        PropertyPage(("Antenna",), form.group("antenna"), binding),
        PropertyPage(("Relay",), form.group("relay"), binding),
        PropertyPage(("Body Mask",), body_page, binding,
                     note="Optional. Blocked directions count as no line of sight for this attachment."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    _hide_pages_for_role(window, form, ROLE_JAMMER, (("Signal",), ("Relay",)))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    window.body_page = body_page
    return window


def build_receiver_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    on_apply: ApplyAttachment, parent=None, *, antenna_choices, resolve_antenna_name, transmitter_choices,
    owner_kind: str = "facility", get_model=lambda: None,
) -> PropertiesWindow:
    """A Receiver's Properties (C3 spec 3.2): Basic (name, Listening,
    model, G/T or the noise settings), Link (Link from, Auto centre,
    bandwidth, target BER, Marginal below), Antenna and a read-only
    Performance page. The Performance page follows the form as it is
    edited; MainWindow also points it at the receiver's latest link
    result (performance_panel.follow) and refreshes it every tick. An ESM
    receiver's Link and Performance pages are hidden, following the Role
    combo as it is loaded or edited."""
    form = ReceiverForm(airborne, targets, antenna_choices, resolve_antenna_name, transmitter_choices)
    body_page = BodyMaskPage(owner_kind, get_model)
    binding = AttachmentBinding(form, attachment, on_apply, body_page=body_page)
    performance = ReceiverPerformancePanel()
    form.changed.connect(performance.refresh)
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("basic")), binding),
        PropertyPage(("Link",), form.group("link"), binding),
        PropertyPage(("Antenna",), form.group("antenna"), binding),
        PropertyPage(("Performance",), performance,
                     note="Read-only. Follows the latest tick; before the first tick, this window's current values."),
        PropertyPage(("Body Mask",), body_page, binding,
                     note="Optional. Blocked directions count as no line of sight for this attachment."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    _hide_pages_for_role(window, form, ROLE_ESM, (("Link",), ("Performance",)))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    window.body_page = body_page
    window.performance_panel = performance
    return window


def build_sensor_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    target_label: str, target_ir: EoirSignaturePreset, on_apply: ApplyAttachment, parent=None, *,
    owner_kind: str = "facility", get_model=lambda: None,
) -> PropertiesWindow:
    form = SensorForm(airborne=airborne, targets=targets)
    body_page = BodyMaskPage(owner_kind, get_model)
    binding = AttachmentBinding(form, attachment, on_apply, body_page=body_page)
    # EOIR range at Pd 50% per preset, so a range-limit edit doesn't
    # repeat the bisection (about 60 check_eoir_detection calls).
    range_cache: dict[str, float | None] = {}

    def update_eoir() -> None:
        settings = form.settings()
        if settings.detection != DETECT_EOIR or settings.eoir_preset_id is None:
            form.set_eoir_range_text("")
            form.set_warning("")
            return
        if settings.eoir_preset_id not in range_cache:
            range_cache[settings.eoir_preset_id] = eoir_range_at_pd(settings.eoir_preset_id, target_ir, 0.5)
        eoir_range = range_cache[settings.eoir_preset_id]
        form.set_eoir_range_text(
            f"{fmt(eoir_range, 'distance', 'km', places=1)} against {target_label}" if eoir_range is not None
            else f"below 50% at every range against {target_label}"
        )
        limited = settings.max_range_km is not None and eoir_range is not None and settings.max_range_km < eoir_range
        form.set_warning(
            f"Maximum range ({fmt(settings.max_range_km, 'distance', 'km')}) is shorter than the EOIR range at "
            f"Pd 50% ({fmt(eoir_range, 'distance', 'km', places=1)}), so the range limit decides detection."
            if limited else ""
        )

    form.changed.connect(update_eoir)
    form.units_changed.connect(update_eoir)
    update_eoir()
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), form.group("identity"), binding),
        PropertyPage(("Field of View",), form.group("fov"), binding),
        PropertyPage(("Pointing",), form.group("pointing"), binding),
        PropertyPage(("Constraints",), form.group("constraints"), binding),
        PropertyPage(("Detection",), form.group("detection"), binding),
        PropertyPage(("Body Mask",), body_page, binding,
                     note="Optional. Blocked directions count as no line of sight for this attachment."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    window.body_page = body_page
    return window


class AttachmentsPage(QWidget):
    """The owner's attachments, one list row each ("Radar - Radar 1",
    "(off)" appended when switched off; a linked radar's row names its
    antenna, "Radar - Radar 1 → Main dish"), with Add Radar, Add Sensor,
    Add Antenna, Add Transmitter, Add Receiver, Add Jammer (add_requested
    emits "jammer": a Transmitter with role jammer), Remove and
    Properties... Double-click = Properties. load() returns the
    owner's current attachments; reload() re-reads them (MainWindow
    connects its attachments_changed signal here)."""

    add_requested = Signal(str)
    remove_requested = Signal(int)
    properties_requested = Signal(int)

    def __init__(self, load: Callable[[], list[Attachment]], parent=None):
        super().__init__(parent)
        self._load = load
        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(
            lambda item: self.properties_requested.emit(item.data(Qt.UserRole))
        )
        self._list.currentItemChanged.connect(self._update_buttons)
        add_radar = QPushButton(icon("radar"), "Add Radar")
        add_radar.clicked.connect(lambda: self.add_requested.emit(AttachmentType.RADAR.value))
        add_sensor = QPushButton(icon("sensor"), "Add Sensor")
        add_sensor.clicked.connect(lambda: self.add_requested.emit(AttachmentType.SENSOR.value))
        add_antenna = QPushButton(icon("antenna"), "Add Antenna")
        add_antenna.clicked.connect(lambda: self.add_requested.emit(AttachmentType.ANTENNA.value))
        add_transmitter = QPushButton(icon("transmitter"), "Add Transmitter")
        add_transmitter.clicked.connect(lambda: self.add_requested.emit(AttachmentType.TRANSMITTER.value))
        add_receiver = QPushButton(icon("receiver"), "Add Receiver")
        add_receiver.clicked.connect(lambda: self.add_requested.emit(AttachmentType.RECEIVER.value))
        add_jammer = QPushButton(icon("transmitter"), "Add Jammer")
        add_jammer.clicked.connect(lambda: self.add_requested.emit(ROLE_JAMMER))
        self._remove_button = QPushButton("Remove")
        self._remove_button.clicked.connect(lambda: self._emit_for_current(self.remove_requested))
        self._properties_button = QPushButton("Properties...")
        self._properties_button.clicked.connect(lambda: self._emit_for_current(self.properties_requested))
        buttons = QHBoxLayout()
        for button in (add_radar, add_sensor, add_antenna, add_transmitter, add_receiver, add_jammer,
                       self._remove_button, self._properties_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._list, stretch=1)
        layout.addLayout(buttons)
        self.reload()

    def reload(self) -> None:
        """Rebuilds the list from load(), keeping the selected attachment
        selected when it still exists."""
        current = self._list.currentItem()
        selected_id = current.data(Qt.UserRole) if current is not None else None
        self._list.clear()
        for attachment in self._load():
            text = f"{attachment.type.display_name} - {attachment_row_text(attachment)}"
            item = QListWidgetItem(icon(attachment.type.value), text)
            item.setData(Qt.UserRole, attachment.id)
            self._list.addItem(item)
            if attachment.id == selected_id:
                self._list.setCurrentItem(item)
        self._update_buttons()

    def _emit_for_current(self, signal) -> None:
        item = self._list.currentItem()
        if item is not None:
            signal.emit(item.data(Qt.UserRole))

    def _update_buttons(self, *_args) -> None:
        has_selection = self._list.currentItem() is not None
        for button in (self._remove_button, self._properties_button):
            button.setEnabled(has_selection)
            button.setToolTip("" if has_selection else "Select an attachment in the list first")
