"""Properties windows for attached radars and sensors, and the
Attachments page that platform and SUT Properties windows show
(docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md, section
3.4).

- Radar: Basic (name, Radiating, type, Use real RF values), Mode,
  Antenna, Transmitter, Receiver - one RadarForm committed by one
  AttachmentBinding - plus a read-only Performance page that follows the
  form as it is edited.
- Sensor: Basic, Field of View, Pointing, Constraints, Detection - one
  SensorForm. The Detection page shows the EOIR range at Pd 50% against
  the target signature; the Constraints page warns (without blocking
  Apply) when the maximum range is shorter than that.
- AttachmentsPage: the owner's attachments in a list with Add Radar, Add
  Sensor, Remove and Properties... buttons. Its buttons act at once
  through MainWindow (there is nothing to Apply), and it re-reads the
  list whenever MainWindow says attachments changed.

on_apply(attachment) is MainWindow._apply_attachment: it stores the
edited copy and refreshes detection, map and browser."""

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from fgcore.attachments.model import Attachment, AttachmentType, DETECT_EOIR
from fgcore.gui.icons import icon
from fgcore.gui.widgets.attachment_forms import RadarForm, RadarPerformancePanel, SensorForm
from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage
from fgcore.los.attachment_detection import eoir_range_at_pd
from fgcore.los.eoir_presets import EoirSignaturePreset

ApplyAttachment = Callable[[Attachment], None]
_LIVE_NOTE = "Changes on this page take effect at once."


class AttachmentBinding(EditBinding):
    """Commits a RadarForm or SensorForm to one attachment. Keeps the last
    applied copy so Cancel can put it back."""

    def __init__(self, form, attachment: Attachment, on_apply: ApplyAttachment, parent=None):
        super().__init__(parent)
        self._form = form
        self._attachment = attachment
        self._on_apply = on_apply
        # Set by MainWindow: returns this attachment's current stored copy
        # (or None once removed), so refresh_from_store can pick up a
        # toggle or rename made elsewhere while this window is open.
        self.fetch: Callable[[], Attachment | None] | None = None
        # True once the user has typed a name or clicked Radiating in
        # this window; those widgets then keep the user's value.
        self._identity_edited = False
        self._load()
        form.changed.connect(lambda: self.set_dirty(True))
        form.name_edit.textEdited.connect(self._note_identity_edit)
        form.enabled_checkbox.clicked.connect(self._note_identity_edit)

    def _note_identity_edit(self, *_args) -> None:
        self._identity_edited = True

    def refresh_from_store(self) -> None:
        """Called when attachments changed anywhere: adopts the stored
        copy's name and enabled flag (a toggle or rename made from the
        Object Browser) so a later Apply does not write the stale values
        back. The name and Radiating widgets follow too, unless the user
        has edited them in this window."""
        latest = self.fetch() if self.fetch is not None else None
        if latest is None:
            return
        self._attachment = replace(self._attachment, name=latest.name, enabled=latest.enabled)
        if not self._identity_edited:
            self._form.set_identity(latest.name, latest.enabled)

    @property
    def attachment(self) -> Attachment:
        """The attachment as last applied (its name feeds the window title)."""
        return self._attachment

    def _load(self) -> None:
        self._form.set_identity(self._attachment.name, self._attachment.enabled)
        if self._attachment.type is AttachmentType.RADAR:
            self._form.set_settings(self._attachment.radar)
        elif self._attachment.type is AttachmentType.SENSOR:
            self._form.set_settings(self._attachment.sensor)

    def validation_errors(self) -> dict[str, str]:
        return self._form.validation_errors()

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        is_radar = self._attachment.type is AttachmentType.RADAR
        edited = replace(
            self._attachment, name=self._form.name(), enabled=self._form.is_enabled(),
            radar=self._form.settings() if is_radar else None,
            sensor=None if is_radar else self._form.settings(),
        )
        self._on_apply(edited)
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


def build_radar_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, target_label: str, target_rcs_m2: float,
    on_apply: ApplyAttachment, parent=None,
) -> PropertiesWindow:
    form = RadarForm(airborne=airborne)
    binding = AttachmentBinding(form, attachment, on_apply)
    performance = RadarPerformancePanel()

    def update_performance() -> None:
        settings = form.settings()
        if settings is not None and not form.validation_errors():
            performance.update_from(settings, target_rcs_m2, target_label)

    form.changed.connect(update_performance)
    update_performance()
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("radar")), binding),
        PropertyPage(("Mode",), form.group("mode"), binding),
        PropertyPage(("Antenna",), form.group("antenna"), binding),
        PropertyPage(("Transmitter",), form.group("transmitter"), binding),
        PropertyPage(("Receiver",), form.group("receiver"), binding),
        PropertyPage(("Performance",), performance,
                     note="Read-only. Computed from this page's current values, before Apply."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    window.performance_panel = performance
    return window


def build_sensor_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    target_label: str, target_ir: EoirSignaturePreset, on_apply: ApplyAttachment, parent=None,
) -> PropertiesWindow:
    form = SensorForm(airborne=airborne, targets=targets)
    binding = AttachmentBinding(form, attachment, on_apply)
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
            f"{eoir_range:.1f} km against {target_label}" if eoir_range is not None
            else f"below 50% at every range against {target_label}"
        )
        limited = settings.max_range_km is not None and eoir_range is not None and settings.max_range_km < eoir_range
        form.set_warning(
            f"Maximum range ({settings.max_range_km:g} km) is shorter than the EOIR range at Pd 50% "
            f"({eoir_range:.1f} km), so the range limit decides detection." if limited else ""
        )

    form.changed.connect(update_eoir)
    update_eoir()
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), form.group("identity"), binding),
        PropertyPage(("Field of View",), form.group("fov"), binding),
        PropertyPage(("Pointing",), form.group("pointing"), binding),
        PropertyPage(("Constraints",), form.group("constraints"), binding),
        PropertyPage(("Detection",), form.group("detection"), binding),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    return window


class AttachmentsPage(QWidget):
    """The owner's attachments, one list row each ("Radar - Radar 1",
    "(off)" appended when switched off), with Add Radar, Add Sensor,
    Remove and Properties... Double-click = Properties. load() returns the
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
        self._remove_button = QPushButton("Remove")
        self._remove_button.clicked.connect(lambda: self._emit_for_current(self.remove_requested))
        self._properties_button = QPushButton("Properties...")
        self._properties_button.clicked.connect(lambda: self._emit_for_current(self.properties_requested))
        buttons = QHBoxLayout()
        for button in (add_radar, add_sensor, self._remove_button, self._properties_button):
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
            text = f"{attachment.type.display_name} - {attachment.name}"
            item = QListWidgetItem(icon(attachment.type.value), text if attachment.enabled else f"{text} (off)")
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
