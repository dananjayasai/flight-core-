"""Scenario and SUT Properties windows (docs/superpowers/specs/2026-12-06-
stk-style-workspace-design.md, section 4).

Scenario: Basic (ScenarioBasicForm without the folder row), Environment
(the Fuel & Weather panel, live), Platform Library (PlatformLibraryForm),
FlightGear (the FlightGear launcher panel and the emitter setup controls,
live). SUT: Basic (StartPositionForm: aircraft and start position),
Signature (SutSignatureForm, live), Route (the Route Manager, live).

Live pages host panels MainWindow owns (HostedWidgetPage) whose changes
already take effect immediately; they have nothing to Apply. The two Basic
bindings build their result from the scenario as it is at Apply time
(get_info()) and change only their own fields, so the Scenario and SUT
windows never undo each other's changes (ruling 22 of the workspace
plan). A changed start position or start time is used the next time the
scenario starts or is reset to its start; it doesn't move the aircraft
now."""

from typing import Callable

from PySide6.QtWidgets import QWidget

from fgcore.gui.widgets.platform_library_form import PlatformLibraryForm
from fgcore.gui.widgets.properties_window import EditBinding, HostedWidgetPage, PropertiesWindow, PropertyPage
from fgcore.gui.widgets.scenario_forms import AirportChoice, ScenarioBasicForm, StartPositionForm
from fgcore.mapping.scenario_info import ScenarioInfo, validate_scenario_info
from fgcore.platform_models.platform_profiles import PlatformProfile

GetInfo = Callable[[], ScenarioInfo]
ApplyInfo = Callable[[ScenarioInfo], None]

_BASIC_ERROR_KEYS = ("name", "stop_utc")
_START_ERROR_KEYS = ("airport", "start_point", "altitude_ft", "speed_kt", "heading_deg")
_LIVE_NOTE = "Changes on this page take effect immediately."


class _InfoFormBinding(EditBinding):
    """Applies one of the two scenario forms (both have set_values,
    apply_to, show_errors and changed) to the current ScenarioInfo."""

    def __init__(self, form, error_keys: tuple[str, ...], get_info: GetInfo, on_apply: ApplyInfo, parent=None):
        super().__init__(parent)
        self._form = form
        self._error_keys = error_keys
        self._get_info = get_info
        self._on_apply = on_apply
        # True once Apply has shown errors: from then on every edit
        # re-validates, so a fixed field loses its red border at once.
        self._errors_shown = False
        form.set_values(get_info())
        form.changed.connect(lambda: self.set_dirty(True))
        form.changed.connect(self._refresh_shown_errors)

    def _refresh_shown_errors(self) -> None:
        """After a failed Apply, re-validates on every edit so a corrected
        field clears its error immediately. Untouched fields stay quiet
        until the first Apply."""
        if self._errors_shown:
            self._form.show_errors(self.validation_errors())

    def validation_errors(self) -> dict[str, str]:
        errors = validate_scenario_info(self._form.apply_to(self._get_info()))
        return {key: message for key, message in errors.items() if key in self._error_keys}

    def show_errors(self, errors: dict[str, str]) -> None:
        if errors:
            self._errors_shown = True
        self._form.show_errors(errors)

    def apply(self) -> None:
        self._on_apply(self._form.apply_to(self._get_info()))
        self._errors_shown = False
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_values(self._get_info())
        self._errors_shown = False
        self._form.show_errors({})
        self.set_dirty(False)


class _PlatformLibraryBinding(EditBinding):
    def __init__(self, form: PlatformLibraryForm, profiles: list[PlatformProfile],
                 on_apply: Callable[[list[PlatformProfile]], None], parent=None):
        super().__init__(parent)
        self._form = form
        self._saved = profiles
        self._on_apply = on_apply
        self._errors_shown = False
        form.changed.connect(lambda: self.set_dirty(True))
        form.changed.connect(self._refresh_shown_errors)

    def _refresh_shown_errors(self) -> None:
        """After a failed Apply, re-validates on every edit so a corrected
        model path clears the message at once."""
        if self._errors_shown:
            self._form.show_errors(self._form.validation_errors())

    def validation_errors(self) -> dict[str, str]:
        errors = self._form.validation_errors()
        return {"models": "\n".join(errors)} if errors else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        if errors:
            self._errors_shown = True
        self._form.show_errors(errors["models"].split("\n") if errors.get("models") else [])

    def apply(self) -> None:
        self._saved = self._form.profiles()
        self._on_apply(self._saved)
        self._errors_shown = False
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_profiles(self._saved)
        self._errors_shown = False
        self._form.show_errors([])
        self.set_dirty(False)


def build_scenario_properties_window(
    get_info: GetInfo, on_apply_info: ApplyInfo, profiles: list[PlatformProfile],
    on_apply_profiles: Callable[[list[PlatformProfile]], None], environment_widget: QWidget,
    flightgear_widgets: list[QWidget], holder: QWidget, parent=None,
) -> PropertiesWindow:
    basic_form = ScenarioBasicForm(show_folder=False)
    basic = _InfoFormBinding(basic_form, _BASIC_ERROR_KEYS, get_info, on_apply_info)
    library_form = PlatformLibraryForm(profiles)
    library = _PlatformLibraryBinding(library_form, profiles, on_apply_profiles)

    def title() -> str:
        return f"{get_info().name} - Scenario Properties"

    window = PropertiesWindow(title(), [
        PropertyPage(("Basic",), basic_form, basic),
        HostedWidgetPage(("Environment",), [environment_widget], holder, note=_LIVE_NOTE),
        PropertyPage(("Platform Library",), library_form, library),
        HostedWidgetPage(("FlightGear",), flightgear_widgets, holder, note=_LIVE_NOTE),
    ], parent, title_for=title)
    basic.setParent(window)
    library.setParent(window)
    return window


def build_sut_properties_window(
    get_info: GetInfo, on_apply_info: ApplyInfo, aircraft_ids: list[str], airports: list[AirportChoice],
    signature_widget: QWidget, route_widget: QWidget, holder: QWidget, attachments_page: QWidget,
    parent=None,
) -> PropertiesWindow:
    start_form = StartPositionForm(aircraft_ids, airports)
    start = _InfoFormBinding(start_form, _START_ERROR_KEYS, get_info, on_apply_info)
    window = PropertiesWindow("SUT Properties", [
        PropertyPage(
            ("Basic",), start_form, start,
            note="The start position is used when the scenario starts or is reset to its start.",
        ),
        HostedWidgetPage(("Signature",), [signature_widget], holder, note=_LIVE_NOTE),
        PropertyPage(("Attachments",), attachments_page, note="Radars and sensors on the SUT. "
                     "Add and Remove take effect at once; each one has its own Properties window."),
        HostedWidgetPage(("Route",), [route_widget], holder, note=_LIVE_NOTE),
    ], parent)
    start.setParent(window)
    return window
