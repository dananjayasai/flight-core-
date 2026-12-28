"""New Scenario wizard (docs/superpowers/specs/2026-12-06-stk-style-
workspace-design.md, section 2). One dialog: ScenarioBasicForm (name,
description, location, period) above StartPositionForm (SUT aircraft and
start position). accept() re-validates and shows each problem under its
field instead of closing, so the dialog only closes on valid input."""

import os
from datetime import datetime

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGroupBox, QLabel, QVBoxLayout

from fgcore.gui.widgets.scenario_forms import (
    DEFAULT_AIRBORNE_ALTITUDE_FT, DEFAULT_AIRBORNE_SPEED_KT, AirportChoice, ScenarioBasicForm, StartPositionForm,
)
from fgcore.mapping.scenario_info import (
    ScenarioInfo, StartPosition, default_start_utc, default_stop_utc, validate_scenario_info,
)


def _unused_default_name(folder: str) -> str:
    """The first of Scenario1, Scenario2, ... with no <name>.json in folder,
    so a second New Scenario in the same folder doesn't start out invalid."""
    number = 1
    while os.path.exists(os.path.join(folder, f"Scenario{number}.json")):
        number += 1
    return f"Scenario{number}"


class NewScenarioDialog(QDialog):
    def __init__(
        self, aircraft_ids: list[str], default_aircraft: str, airports: list[AirportChoice],
        default_airport_icao: str, default_folder: str, parent=None, now: datetime | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("New Scenario")
        self.setMinimumWidth(520)
        start = default_start_utc(now)
        airport = next((a for a in airports if a.icao == default_airport_icao), None)
        self._base_info = ScenarioInfo(
            name=_unused_default_name(default_folder), folder=default_folder, start_utc=start, stop_utc=default_stop_utc(start),
            sut_aircraft=default_aircraft,
            # New scenarios start in the air over the default airport, at the
            # form's in-air defaults; "On a runway" stays a choice.
            start_position=StartPosition(
                mode="airborne", airport_icao=default_airport_icao,
                lat=airport.lat if airport is not None else None, lon=airport.lon if airport is not None else None,
                altitude_ft=DEFAULT_AIRBORNE_ALTITUDE_FT, speed_kt=DEFAULT_AIRBORNE_SPEED_KT,
            ),
        )
        self.basic_form = ScenarioBasicForm(show_folder=True)
        self.start_form = StartPositionForm(aircraft_ids, airports)
        self.basic_form.set_values(self._base_info)
        self.start_form.set_values(self._base_info)
        self.basic_form.name_edit.selectAll()

        title = QLabel("Create a scenario")
        title.setObjectName("pageTitle")
        scenario_group = QGroupBox("Scenario")
        QVBoxLayout(scenario_group).addWidget(self.basic_form)
        start_group = QGroupBox("SUT and start position")
        QVBoxLayout(start_group).addWidget(self.start_form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Create")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.addWidget(title)
        layout.addWidget(scenario_group)
        layout.addWidget(start_group)
        layout.addWidget(buttons)

    def scenario_info(self) -> ScenarioInfo:
        """The scenario described by both forms' current contents."""
        return self.start_form.apply_to(self.basic_form.apply_to(self._base_info))

    def accept(self) -> None:
        """Validates (validate_scenario_info plus "that file already exists",
        which needs the file system and so isn't in the pure validator)
        and closes only when everything is valid."""
        info = self.scenario_info()
        errors = validate_scenario_info(info)
        if "name" not in errors and "folder" not in errors and os.path.exists(info.file_path()):
            errors["name"] = "A scenario with this name already exists in that folder."
        self.basic_form.show_errors(errors)
        self.start_form.show_errors(errors)
        if errors:
            return
        super().accept()
