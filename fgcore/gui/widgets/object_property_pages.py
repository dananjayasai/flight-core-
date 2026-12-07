"""Properties windows for scenario objects (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 4):

- Emitters (Aircraft, Facility, Ship, Marine craft), in STK's radar page
  structure: Basic, Radar (Mode, Antenna, Transmitter, Receiver), EOIR,
  Route/Pattern (airborne only), 3D Model. All but the last two are
  groups of one EmitterForm, committed together by one EmitterBinding.
  Route/Pattern opens the aircraft's live flight-control dialog (routes
  and patterns act immediately, so there is nothing to Apply). 3D Model
  shows the model its kind uses, read-only, with a button to the Platform
  Library where it is changed.
- Map points (waypoint, destination, airport): one Basic page with the
  name editable and the position read-only (ruling 19 of the workspace
  plan: a waypoint is also in FlightGear's route, so it isn't moved from
  here).

on_apply(marker_id, fields) is MainWindow._apply_marker_fields; fields are
MarkerStore.update_fields keyword arguments."""

from dataclasses import replace
from typing import Callable

from PySide6.QtWidgets import QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from fgcore.gui.widgets.emitter_form import EmitterForm
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage
from fgcore.mapping.models import MapMarker, MarkerKind

ApplyFields = Callable[[int, dict], None]


class EmitterBinding(EditBinding):
    """Commits an EmitterForm to one marker. Keeps the last applied values
    so Cancel can put them back."""

    def __init__(self, form: EmitterForm, marker: MapMarker, on_apply: ApplyFields, parent=None):
        super().__init__(parent)
        self._form = form
        self._marker = marker
        self._on_apply = on_apply
        form.set_from_marker(marker)
        form.changed.connect(lambda: self.set_dirty(True))

    @property
    def marker(self) -> MapMarker:
        """The marker as last applied (its name feeds the window title)."""
        return self._marker

    def validation_errors(self) -> dict[str, str]:
        return self._form.validation_errors()

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        fields = self._form.marker_fields()
        self._on_apply(self._marker.id, fields)
        self._marker = replace(self._marker, **fields)
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_from_marker(self._marker)
        self._form.show_errors({})
        self.set_dirty(False)


def _button_page_body(text: str, button_text: str, on_click: Callable[[], None]) -> QWidget:
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    label = QLabel(text)
    label.setWordWrap(True)
    button = QPushButton(button_text)
    button.clicked.connect(on_click)
    layout.addWidget(label)
    layout.addWidget(button)
    layout.addStretch(1)
    return body


def build_emitter_properties_window(
    marker: MapMarker, model_path: str, on_apply: ApplyFields,
    on_open_platform_library: Callable[[], None], on_open_flight_control: Callable[[int], None], parent=None,
) -> PropertiesWindow:
    form = EmitterForm(marker.kind, show_position=True)
    binding = EmitterBinding(form, marker, on_apply)
    pages = [
        PropertyPage(("Basic",), form.group("basic"), binding),
        PropertyPage(("Radar",), form.group("radar"), binding),
        PropertyPage(("Radar", "Mode"), form.group("mode"), binding),
        PropertyPage(("Radar", "Antenna"), form.group("antenna"), binding),
        PropertyPage(("Radar", "Transmitter"), form.group("transmitter"), binding),
        PropertyPage(("Radar", "Receiver"), form.group("receiver"), binding),
        PropertyPage(("EOIR",), form.group("eoir"), binding),
    ]
    if marker.kind is MarkerKind.EMITTER_AIRBORNE:
        pages.append(PropertyPage(
            ("Route/Pattern",),
            _button_page_body(
                "This aircraft's route, pattern, speed and altitude are set in its flight-control window.",
                "Open Flight Control...", lambda: on_open_flight_control(marker.id),
            ),
            note="Route and pattern commands take effect immediately.",
        ))
    model_text = model_path or "(none - this kind is shown on the map only)"
    pages.append(PropertyPage(
        ("3D Model",),
        _button_page_body(
            f"FlightGear model for every {marker.kind.display_name}:\n{model_text}\n\n"
            "Models are assigned per kind in the Platform Library.",
            "Open Platform Library...", on_open_platform_library,
        ),
    ))
    window = PropertiesWindow(
        f"{marker.name} - {marker.kind.display_name} Properties", pages, parent,
        title_for=lambda: f"{binding.marker.name} - {marker.kind.display_name} Properties",
    )
    binding.setParent(window)
    form.setParent(window)
    return window


class _MapPointBinding(EditBinding):
    def __init__(self, name_edit: QLineEdit, error_label: QLabel, marker: MapMarker, on_apply: ApplyFields,
                 parent=None):
        super().__init__(parent)
        self._name_edit = name_edit
        self._error_label = error_label
        self._marker = marker
        self._on_apply = on_apply
        name_edit.textChanged.connect(lambda _text: self.set_dirty(True))

    @property
    def marker(self) -> MapMarker:
        """The marker as last applied (its name feeds the window title)."""
        return self._marker

    def validation_errors(self) -> dict[str, str]:
        return {"name": "Enter a name."} if not self._name_edit.text().strip() else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self._name_edit, self._error_label, errors.get("name"))

    def apply(self) -> None:
        name = self._name_edit.text().strip()
        self._on_apply(self._marker.id, {"name": name})
        self._marker = replace(self._marker, name=name)
        self.set_dirty(False)

    def revert(self) -> None:
        self._name_edit.setText(self._marker.name)
        self.show_errors({})
        self.set_dirty(False)


def build_map_point_properties_window(marker: MapMarker, on_apply: ApplyFields, parent=None) -> PropertiesWindow:
    body = QWidget()
    form = QFormLayout(body)
    form.setContentsMargins(0, 0, 0, 0)
    form.setSpacing(8)
    name_edit = QLineEdit(marker.name)
    error_label = make_error_label()
    form.addRow("Name:", name_edit)
    form.addRow("", error_label)
    form.addRow("Latitude:", QLabel(f"{marker.lat:.6f}"))
    form.addRow("Longitude:", QLabel(f"{marker.lon:.6f}"))
    binding = _MapPointBinding(name_edit, error_label, marker, on_apply)
    window = PropertiesWindow(
        f"{marker.name} - {marker.kind.display_name} Properties",
        [PropertyPage(("Basic",), body, binding)], parent,
        title_for=lambda: f"{binding.marker.name} - {marker.kind.display_name} Properties",
    )
    binding.setParent(window)
    return window
