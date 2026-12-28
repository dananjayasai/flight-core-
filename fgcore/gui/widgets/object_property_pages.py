"""Properties windows for scenario objects (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 4):

- Emitters (Aircraft, Facility, Ship, Marine craft), in STK's groups
  (sub-project D, docs/superpowers/specs/2026-12-14-stk-property-pages-
  d-design.md section 2):
  Basic > Position (Facility/Ship/Marine: name, position, heading, mast
  height, and the ground and antenna height lines) or Basic > Definition
  (Aircraft: the same fields, position read-only); Basic > AzElMask
  (Facility/Ship/Marine: the terrain horizon chart); Basic > Route
  (Aircraft: opens the live flight-control dialog; routes and patterns
  act immediately, so there is nothing to Apply); Basic > Description;
  Attachments (the platform's radars and sensors, each edited in its own
  Properties window - see attachment_property_pages); 2D Graphics >
  Range (the range ring); 3D Graphics > Model (the model its kind uses,
  read-only, with a button to the Platform Library where it is changed).
  Position/Definition, Description and Range show groups of one
  EmitterForm, committed together by one EmitterBinding.
- Map points (waypoint, destination, airport): one Basic page with the
  name editable and the position read-only (ruling 19 of the workspace
  plan: a waypoint is also in FlightGear's route, so it isn't moved from
  here).

on_apply(marker_id, fields) is MainWindow._apply_marker_fields; fields are
MarkerStore.update_fields keyword arguments."""

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from fgcore.gui.widgets.emitter_form import EmitterForm
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.graphics_form import GraphicsBinding, GraphicsForm
from fgcore.gui.widgets.planned_route_form import PlannedRouteBinding, PlannedRouteForm
from fgcore.gui.widgets.properties_window import EditBinding, PropertiesWindow, PropertyPage
from fgcore.gui.unit_widgets import UnitSpin
from fgcore.units import fmt
from fgcore.gui.widgets.terrain_widgets import AzElMaskPage, ground_height_lines
from fgcore.los.engine import AzElMask
from fgcore.mapping.models import MapMarker, MarkerKind

ApplyFields = Callable[[int, dict], None]


class ViewshedForm(QGroupBox):
    """The "3D viewshed" box of the AzElMask page: a checkbox, a height mode (SUT altitude, fixed height
    above sea level, fixed height above ground) and a height in metres (unused for SUT altitude).
    settings() is the marker's viewshed dict; load() shows a marker's dict (None = off)."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__("3D viewshed", parent)
        self.show_check = QCheckBox("Show viewshed in 3D")
        self.mode_combo = QComboBox()
        for mode, text in (("sut", "SUT altitude"), ("msl", "Fixed height above sea level"),
                           ("agl", "Fixed height above ground")):
            self.mode_combo.addItem(text, mode)
        # The viewshed height, a ground-height figure in the scenario's units (stored in m).
        self.height_spin = UnitSpin("height", "m", 0.0, 30000.0, decimals=0)
        form = QFormLayout(self)
        form.addRow(self.show_check)
        form.addRow("Height:", self.mode_combo)
        form.addRow("Height value:", self.height_spin)
        self.mode_combo.currentIndexChanged.connect(self._update_enabled)
        for signal in (self.show_check.toggled, self.mode_combo.currentIndexChanged, self.height_spin.valueChanged):
            signal.connect(lambda *_: self.changed.emit())
        self.load(None)

    def _update_enabled(self, *_args) -> None:
        self.height_spin.setEnabled(self.mode_combo.currentData() != "sut")

    def load(self, viewshed: dict | None) -> None:
        """Shows a stored viewshed dict without emitting changed (None = off, SUT altitude, 1000 m)."""
        v = viewshed or {"on": False, "mode": "sut", "height_m": 1000.0}
        widgets = (self.show_check, self.mode_combo, self.height_spin)
        for w in widgets:
            w.blockSignals(True)
        self.show_check.setChecked(bool(v["on"]))
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(v["mode"])))
        self.height_spin.set_value_stored(float(v["height_m"]))
        for w in widgets:
            w.blockSignals(False)
        self._update_enabled()

    def settings(self) -> dict:
        """The form as a marker viewshed dict."""
        return {"on": self.show_check.isChecked(), "mode": self.mode_combo.currentData(),
                "height_m": self.height_spin.value_stored()}


class EmitterBinding(EditBinding):
    """Commits an EmitterForm to one marker. Keeps the last applied values
    so Cancel can put them back. viewshed (optional ViewshedForm) is committed with it.

    _baseline is the form's own reading (spin rounding included) of the
    marker as last loaded, applied or moved. Apply writes only the fields
    whose form value differs from it, or whose spin the user edited
    (EmitterForm.touched), so an untouched field keeps its stored value
    exactly: a map-click latitude with more decimals than the spin shows,
    a 3D turn's 123.4567 heading, or an unset (None) heading or mast
    height that the form shows as 0 degrees / the default mast."""

    def __init__(self, form: EmitterForm, marker: MapMarker, on_apply: ApplyFields, parent=None, viewshed=None):
        super().__init__(parent)
        self._form = form
        self._marker = marker
        self._on_apply = on_apply
        self._viewshed = viewshed
        self._terrain_refreshers: list[Callable[[], None]] = []
        form.set_from_marker(marker)
        self._baseline = form.marker_fields()
        form.changed.connect(lambda: self.set_dirty(True))
        if viewshed is not None:
            viewshed.load(marker.viewshed)
            viewshed.changed.connect(lambda: self.set_dirty(True))

    @property
    def marker(self) -> MapMarker:
        """The marker as last applied (its name feeds the window title)."""
        return self._marker

    def add_terrain_refresher(self, refresh: Callable[[], None]) -> None:
        """Registers a page's redraw to run when the terrain changes (see refresh_terrain)."""
        self._terrain_refreshers.append(refresh)

    def refresh_terrain(self) -> None:
        """The terrain changed (an import or an edit): runs every registered refresher so the ground
        height lines and the AzElMask chart show the new ground. Touches no field and not the dirty flag."""
        for refresh in self._terrain_refreshers:
            refresh()

    def update_position(self, marker: MapMarker) -> None:
        """The marker was moved, turned or raised elsewhere (the 3D View):
        shows its new latitude/longitude/facing/mast/fixed altitude in the
        form and in the last-applied copy, keeping every other field, any
        unapplied edits to them and the
        dirty flag as they are. Without this the next Apply would write the
        form's old position back over the 3D edit."""
        self._form.set_position(marker.lat, marker.lon, marker.facing_deg,
                                marker.mast_height_agl_m, marker.altitude_msl_m)
        self._marker = replace(self._marker, lat=marker.lat, lon=marker.lon, facing_deg=marker.facing_deg,
                               mast_height_agl_m=marker.mast_height_agl_m, altitude_msl_m=marker.altitude_msl_m)
        # The form's new reading of the moved fields becomes their baseline,
        # so an Apply leaves the 3D edit's exact values alone.
        shown = self._form.marker_fields()
        self._baseline.update({k: shown[k] for k in ("lat", "lon", "facing_deg", "mast_height_agl_m",
                                                     "altitude_msl_m") if k in shown})

    def validation_errors(self) -> dict[str, str]:
        return self._form.validation_errors()

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        shown = self._form.marker_fields()
        touched = self._form.touched()
        # Only the keys changed since the baseline, plus any spin the user
        # touched (a retyped 0 heading on an unset marker equals the baseline).
        fields = {k: v for k, v in shown.items() if v != self._baseline.get(k) or k in touched}
        if self._viewshed is not None:
            # Off and never set stays None; once set, off is stored as {"on": False, ...}.
            settings = self._viewshed.settings()
            fields["viewshed"] = settings if settings["on"] or self._marker.viewshed is not None else None
        self._on_apply(self._marker.id, fields)
        self._marker = replace(self._marker, **fields)
        self._baseline = shown
        self._form.clear_touched()
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_from_marker(self._marker)
        self._baseline = self._form.marker_fields()
        if self._viewshed is not None:
            self._viewshed.load(self._marker.viewshed)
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
    body.label = label  # so a page whose text can go stale can set it again
    return body


def _position_body(form: EmitterForm, get_terrain: Callable[[], object]) -> QWidget:
    """The Position page body: the form's basic group, then the ground
    height and antenna height lines (ground_height_lines), refreshed
    whenever a field changes so they follow the unapplied latitude,
    longitude and mast height."""
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    ground_label = QLabel()
    antenna_label = QLabel()
    layout.addWidget(form.group("basic"))
    layout.addWidget(ground_label)
    layout.addWidget(antenna_label)
    layout.addStretch(1)

    def update() -> None:
        ground, antenna = ground_height_lines(get_terrain(), form.lat(), form.lon(), form.mast_height_agl_m())
        # A Facility at a fixed altitude: the antenna is there, whatever the ground and mast.
        fixed_m = form.marker_fields().get("altitude_msl_m")
        if fixed_m is not None:
            antenna = f"Antenna height: {fmt(fixed_m, 'height', 'm', places=1)} above sea level (fixed altitude)"
        ground_label.setText(ground)
        antenna_label.setText(antenna)

    form.changed.connect(update)
    form.units_changed.connect(update)
    update()
    body.ground_label = ground_label
    body.refresh = update  # re-reads the terrain (EmitterBinding.refresh_terrain calls it)
    body.antenna_label = antenna_label
    return body


def build_emitter_properties_window(
    marker: MapMarker, model_path: str | Callable[[], str], attachments_page: QWidget, on_apply: ApplyFields,
    on_open_platform_library: Callable[[], None], on_open_flight_control: Callable[[int], None], parent=None,
    get_terrain: Callable[[], object] = lambda: None, get_mask: Callable[[], AzElMask | None] = lambda: None,
    get_status: Callable[[], str] = lambda: "",
    live_override: bool = False, coordinate_format: str = "decimal",
) -> PropertiesWindow:
    """get_terrain returns the line-of-sight terrain library (or None)
    for the Position page's height lines; get_mask returns the platform's
    applied AzElMask for the AzElMask page. Both are only used for a
    Facility, Ship or Marine craft (an aircraft has no fixed site).
    model_path is the 3D Graphics > Model page's path, or a function
    returning it; with a function, window.refresh_model_text() re-reads it
    into the page (MainWindow calls it after a Platform Library Apply).
    live_override shows the Route page's "under live control" note (an
    aircraft given a Flight Control command since the last Reset).
    coordinate_format is the Position page's starting format (the app-wide
    choice); window.position_form is the EmitterForm, for MainWindow to
    connect its Pick on Map and format signals."""
    form = EmitterForm(marker.kind, show_position=True, coordinate_format=coordinate_format)
    airborne = marker.kind is MarkerKind.EMITTER_AIRBORNE
    viewshed = None if airborne else ViewshedForm()
    binding = EmitterBinding(form, marker, on_apply, viewshed=viewshed)
    route_form = route_binding = None
    if airborne:
        pages = [PropertyPage(("Basic", "Definition"), form.group("basic"), binding)]
        # The planned route (routes and positions spec, section 6): flown
        # from Start Scenario; Flight Control still gives live commands.
        route_form = PlannedRouteForm()
        route_binding = PlannedRouteBinding(route_form, marker, on_apply)
        route_form.set_live_override(live_override)
        route_form.open_flight_control_requested.connect(lambda: on_open_flight_control(marker.id))
        pages.append(PropertyPage(
            ("Basic", "Route"), route_form, route_binding,
            note="The planned route is flown from Start Scenario and restarts with Reset to Start.",
        ))
    else:
        mask_page = AzElMaskPage(get_mask, get_status, viewshed)
        # binding.changed fires with dirty False right after Apply (the
        # on_apply callback has already dropped the cached mask), so redraw
        # the chart when the page is on screen. The page and binding both
        # belong to the window, so the connection cannot outlive the page.
        binding.changed.connect(lambda: mask_page.isVisible() and not binding.is_dirty() and mask_page.refresh())
        position_body = _position_body(form, get_terrain)
        binding.add_terrain_refresher(position_body.refresh)
        binding.add_terrain_refresher(lambda: mask_page.isVisible() and mask_page.refresh())
        pages = [
            PropertyPage(("Basic", "Position"), position_body, binding),
            PropertyPage(("Basic", "AzElMask"), mask_page),
        ]
    pages += [
        PropertyPage(("Basic", "Description"), form.group("description"), binding),
        PropertyPage(("Attachments",), attachments_page, note="Radars and sensors on this platform. "
                     "Add and Remove take effect at once; each one has its own Properties window."),
    ]
    # Per-object graphics (group B spec, section 5): Attributes and Contours
    # in 2D, Attributes in 3D, all through one binding. stored[0] is the
    # last applied settings, which Cancel goes back to.
    graphics_form = GraphicsForm(with_symbol=True, with_contours=True)
    stored = [marker.graphics]

    def apply_graphics(graphics) -> None:
        stored[0] = graphics
        on_apply(marker.id, {"graphics": graphics})

    graphics_binding = GraphicsBinding(graphics_form, lambda: stored[0], apply_graphics)
    # STK's order: Attributes first in each group.
    pages += [
        PropertyPage(("2D Graphics", "Attributes"), graphics_form.attributes_2d, graphics_binding),
        PropertyPage(("2D Graphics", "Range"), form.group("range"), binding),
        PropertyPage(("2D Graphics", "Contours"), graphics_form.contours, graphics_binding),
        PropertyPage(("3D Graphics", "Attributes"), graphics_form.attributes_3d, graphics_binding),
    ]
    get_model_path = model_path if callable(model_path) else lambda: model_path

    def model_text() -> str:
        path = get_model_path() or "(none - this kind is shown on the map only)"
        return (f"FlightGear model for every {marker.kind.display_name}:\n{path}\n\n"
                "Models are assigned per kind in the Platform Library.")

    model_body = _button_page_body(model_text(), "Open Platform Library...", on_open_platform_library)
    pages.append(PropertyPage(("3D Graphics", "Model"), model_body))
    window = PropertiesWindow(
        f"{marker.name} - {marker.kind.display_name} Properties", pages, parent,
        title_for=lambda: f"{binding.marker.name} - {marker.kind.display_name} Properties",
    )
    binding.setParent(window)
    form.setParent(window)
    graphics_form.setParent(window)
    graphics_binding.setParent(window)
    window.graphics_form = graphics_form
    if route_binding is not None:
        route_binding.setParent(window)
    # The Route page's form and binding (None for a ground platform), for
    # MainWindow's map picks and map drags.
    window.position_form = form
    window.planned_route_form = route_form
    window.planned_route_binding = route_binding
    window.refresh_model_text = lambda: model_body.label.setText(model_text())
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
