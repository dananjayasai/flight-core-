"""Check: scenario display units (group D1, spec section 3).

1. Conversions both ways for every unit pair; unit_of; fmt; fmt_position.
2. units_errors and Units.from_dict / to_dict.
3. UnitSpin keeps its exact stored value across unit switches; unit_label
   and UnitColumn follow the units.
4. The Units page box; scenario schema 9 round trip; a schema-8 file with
   no units opens with the defaults.

Prints UNITS_OK when everything passes. Runs offscreen.
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from fgcore import units as u  # noqa: E402
from fgcore.gui.unit_widgets import UnitColumn, UnitsBox, UnitSpin, apply_units, unit_label  # noqa: E402
from fgcore.mapping import scenario  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, scenario_info_from_dict, scenario_meta_dict  # noqa: E402

# 1. Conversions: (unit a, unit b, a value, the same in b).
pairs = [("km", "nmi", 1.852, 1.0), ("km", "mi", 1.609344, 1.0), ("m", "ft", 0.3048, 1.0),
         ("kt", "km/h", 1.0, 1.852), ("kt", "m/s", 1.0, 0.514444), ("kt", "mph", 1.0, 1.150779),
         ("ft/min", "m/s", 1.0, 0.00508), ("km", "m", 1.0, 1000.0), ("nmi", "ft", 1.0, 1852.0 / 0.3048)]
for a, b, va, vb in pairs:
    assert abs(u.convert(va, a, b) - vb) < 1e-6, (a, b, u.convert(va, a, b))
    assert abs(u.convert(vb, b, a) - va) < 1e-6, (b, a)
    assert abs(u.convert(u.convert(123.456, a, b), b, a) - 123.456) < 1e-9, (a, b)
# Climb's m/s is not the speed m/s.
assert abs(u.convert(1000.0, "ft/min", "m/s", "climb") - 5.08) < 1e-9
assert abs(u.convert(10.0, "m/s", "kt") - 10.0 / 0.514444) < 1e-6

nm = u.Units(distance="nmi", altitude="metres", speed="km/h")
assert (u.unit_of("distance", nm), u.unit_of("altitude", nm), u.unit_of("height", nm)) == ("nmi", "m", "m")
assert (u.unit_of("climb", nm), u.unit_of("short", nm), u.unit_of("speed", nm)) == ("m/s", "ft", "km/h")
# The defaults are today's screen: km, ft in the air, m on the ground, kt.
assert (u.unit_of("distance"), u.unit_of("altitude"), u.unit_of("height")) == ("km", "ft", "m")
assert (u.unit_of("climb"), u.unit_of("short"), u.unit_of("speed")) == ("ft/min", "m", "kt")
feet = u.Units(altitude="feet")
assert u.unit_of("height", feet) == "ft" and u.unit_of("altitude", feet) == "ft"
assert u.fmt(1.852, "distance", "km", nm) == "1.00 nmi"
assert u.fmt(1000.0, "altitude", "ft", nm) == "305 m"
assert u.fmt(100.0, "speed", "kt") == "100 kt"
assert u.fmt(12.3, "distance", "km", places=0) == "12 km"
assert u.fmt(None, "speed", "kt") == "--"
assert u.fmt(120.0, "short", "m", nm) == "394 ft"
assert u.fmt_position(12.97123, 77.59456) == "12.97123, 77.59456"
dms = u.fmt_position(12.5, 77.25, u.Units(position="dms"))
assert "N" in dms and "E" in dms and "12" in dms, dms
mgrs = u.fmt_position(12.97123, 77.59456, u.Units(position="mgrs"))
assert mgrs.startswith("43P"), mgrs
assert u.fmt_position(85.0, 10.0, u.Units(position="mgrs")) == "85.00000, 10.00000"   # outside MGRS

# 2. Validation and the dict round trip.
assert u.units_errors(None) == {} and u.units_errors({"distance": "nmi"}) == {}
assert "distance" in u.units_errors({"distance": "furlong"})
assert "units" in u.units_errors("km")
assert u.Units.from_dict({"distance": "mi", "bogus": 1}) == u.Units(distance="mi")
assert u.Units.from_dict(None) == u.DEFAULT_UNITS
assert u.Units.from_dict({"speed": "warp"}) == u.DEFAULT_UNITS
assert u.Units.from_dict(nm.to_dict()) == nm

# 3. UnitSpin keeps the exact stored value.
spin = UnitSpin("distance", "km", 0.1, 2000.0)
spin.set_value_stored(12.3456789)
edits = []
spin.stored_changed.connect(edits.append)
apply_units(nm)
assert spin.suffix() == " nmi" and abs(spin.value() - 12.3456789 / 1.852) < 0.01
assert abs(spin.maximum() - 2000.0 / 1.852) < 0.01
apply_units(u.DEFAULT_UNITS)
assert spin.value_stored() == 12.3456789 and spin.suffix() == " km" and edits == []
apply_units(nm)
spin.setValue(10.0)  # the user types 10 nmi
assert abs(spin.value_stored() - 18.52) < 1e-9 and len(edits) == 1
spin.set_value_stored(99999.0)  # clamped to the stored-unit maximum
assert spin.value_stored() == 2000.0
apply_units(u.DEFAULT_UNITS)
label = unit_label("Mast height", "height")
assert label.text() == "Mast height (m):"
apply_units(feet)
assert label.text() == "Mast height (ft):"
column = UnitColumn("Altitude", "altitude", "ft")
apply_units(nm)
assert column.header() == "Altitude (m)" and column.text(1000.0) == "305" and column.text(None) == ""
assert abs(column.parse("1000") - 1000.0 / 0.3048) < 1e-6
apply_units(u.DEFAULT_UNITS)
assert column.text(1000.0) == "1000"

# fmt_position in each format (task 4).
assert u.fmt_position(12.5, 77.25) == "12.50000, 77.25000"
assert u.fmt_position(12.5, 77.25, u.Units(position="dms")) == "12°30'00.0\"N, 77°15'00.0\"E"
assert u.fmt_position(12.5, 77.25, u.Units(position="mgrs")).startswith("43P")
assert u.fmt_position(85.0, 0.0, u.Units(position="mgrs")) == "85.00000, 0.00000"  # outside MGRS: decimal

# 4. The Units page box.
box = UnitsBox()
changes = []
box.changed.connect(lambda: changes.append(1))
box.set_value(None)
assert box.value() is None and changes == []
chosen = {"distance": "nmi", "altitude": "metres", "speed": "km/h", "position": "dms"}
box.set_value(chosen)
assert box.value() == chosen
box.set_value(None)
box._combos["speed"].setCurrentIndex(box._combos["speed"].findData("mph"))
assert box.value()["speed"] == "mph" and changes == [1]

# Schema 9 round trip, through the real validator.
assert scenario.SCHEMA_VERSION == 9 and 8 in scenario.SUPPORTED_SCHEMA_VERSIONS
info = ScenarioInfo(name="Units test", units={"distance": "nmi", "altitude": "feet"})
data = scenario.build_scenario_dict("Units test", [], None, None, meta=scenario_meta_dict(info))
assert scenario.validate_scenario_dict(data) == [], scenario.validate_scenario_dict(data)
assert scenario_info_from_dict(data, "units_test.json").units == {"distance": "nmi", "altitude": "feet"}
bad = scenario.build_scenario_dict("Units test", [], None, None,
                                   meta=scenario_meta_dict(ScenarioInfo(name="x", units={"speed": "warp"})))
assert any("units" in e for e in scenario.validate_scenario_dict(bad)), scenario.validate_scenario_dict(bad)
# A schema-8 file without units opens with the defaults.
old = scenario.build_scenario_dict("Old", [], None, None, meta=scenario_meta_dict(ScenarioInfo(name="Old")))
old["schema_version"] = 8
assert "units" not in old["meta"] and scenario.validate_scenario_dict(old) == []
assert scenario_info_from_dict(old, "old.json").units is None
assert u.Units.from_dict(scenario_info_from_dict(old, "old.json").units) == u.DEFAULT_UNITS

# 5. Forms (task 2): set, switch units, read back - identical stored values;
# the fields show the new units.
from fgcore.attachments.model import SensorSettings  # noqa: E402
from fgcore.gui.widgets.attachment_forms import RadarForm, SensorForm  # noqa: E402
from fgcore.gui.widgets.emitter_form import EmitterForm  # noqa: E402
from fgcore.gui.widgets.graphics_form import GraphicsForm  # noqa: E402
from fgcore.gui.widgets.rf_widgets import RfEnvironmentBox  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.mapping.object_graphics import ObjectGraphics  # noqa: E402

other = u.Units(distance="nmi", altitude="feet", speed="m/s")
sensor_form = SensorForm(False, [("SUT", "sut")])
sensor = SensorSettings(min_range_km=1.234567, max_range_km=48.765432)
sensor_form.set_settings(sensor)
before = sensor_form.settings()
apply_units(other)
assert sensor_form.min_range_spin.suffix() == " nmi"
assert sensor_form.settings() == before, (sensor_form.settings(), before)
apply_units(u.DEFAULT_UNITS)

site = MapMarker(MarkerKind.EMITTER_STATIC, "SAM", 13.0, 77.5, range_km=40.123, mast_height_agl_m=15.25,
                 altitude_msl_m=912.4, id=9)
emitter_form = EmitterForm(MarkerKind.EMITTER_STATIC, show_position=True)
emitter_form.set_from_marker(site)
fields = emitter_form.marker_fields()
apply_units(other)
assert emitter_form.mast_height_spin.suffix() == " ft" and emitter_form.range_spin.suffix() == " nmi"
assert emitter_form.marker_fields() == fields, (emitter_form.marker_fields(), fields)
assert emitter_form.touched() == set(), "showing other units isn't an edit"
emitter_form.mast_height_spin.setValue(100.0)  # the user types 100 ft
assert abs(emitter_form.mast_height_agl_m() - 30.48) < 1e-9
apply_units(u.DEFAULT_UNITS)

radar_form = RadarForm(False)
radar_form.rate_combo.setCurrentIndex(radar_form.rate_combo.findData("range"))
radar_settings = radar_form.settings()
apply_units(other)
assert "nmi" in radar_form._mode_form.labelForField(radar_form.rate_spin).text()
assert radar_form.settings() == radar_settings
assert "nmi" in radar_form.prf_label.text()
apply_units(u.DEFAULT_UNITS)

rain = RfEnvironmentBox()
rain.set_value({"rain": True, "rain_rate_mm_h": 10.0, "rain_top_km": 4.321})
stored_rain = rain.value()
apply_units(u.Units(altitude="metres"))
assert rain.top_spin.suffix() == " m" and rain.value() == stored_rain
apply_units(u.DEFAULT_UNITS)

graphics_form = GraphicsForm()
graphics_form.set_graphics(ObjectGraphics(contours_km=(9.26, 25.0)))
stored_graphics = graphics_form.graphics()
apply_units(other)
assert graphics_form.contour_list.item(0).text() == "5.00 nmi", graphics_form.contour_list.item(0).text()
assert graphics_form.graphics() == stored_graphics
apply_units(u.DEFAULT_UNITS)

# 6. Route tables (task 3): converted headers and cells, exact stored values
# across switches, a typed cell read in the units shown.
from fgcore.gui.widgets.planned_route_form import COL_ALT, COL_SPEED, PlannedRouteForm  # noqa: E402
from fgcore.gui.widgets.scenario_route_form import ScenarioRouteForm  # noqa: E402
from fgcore.mapping.planned_route import PlannedRoute, PlannedWaypoint  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition  # noqa: E402
from fgcore.mapping.scenario_route import RouteWaypoint  # noqa: E402

planned = PlannedRoute("waypoints", (PlannedWaypoint(13.0, 77.5, 10000.0, 300.0),
                                     PlannedWaypoint(13.1, 77.6, 12345.6, 333.3, 4.321, 1.5)))
route_form = PlannedRouteForm()
route_form.set_route(planned)
apply_units(u.Units(altitude="metres", speed="km/h"))
assert route_form.table.horizontalHeaderItem(COL_ALT).text() == "Altitude (m)"
assert route_form.table.item(0, COL_ALT).text() == "3048"
assert route_form.route() == planned, route_form.route()
route_form.table.item(0, COL_ALT).setText("1000")   # typed in metres
apply_units(u.DEFAULT_UNITS)
edited = route_form.route()
assert abs(edited.waypoints[0].altitude_ft - 1000 / 0.3048) < 1e-6
assert edited.waypoints[1] == planned.waypoints[1] and edited.waypoints[0].speed_kt == 300.0
assert route_form.table.item(1, COL_SPEED).text() == "333"

sut_form = ScenarioRouteForm()
sut_route = (RouteWaypoint(13.0, 77.5, 8000.4, 250.6), RouteWaypoint(13.2, 77.7, None, None))
sut_form.set_values(ScenarioInfo(name="R", start_position=StartPosition(lat=12.9, lon=77.4, altitude_ft=5000.0,
                                                                         speed_kt=250.0), route=sut_route))
apply_units(u.Units(altitude="metres", speed="m/s"))
assert sut_form.table.horizontalHeaderItem(3).text() == "Speed (m/s)" and sut_form.route() == sut_route
sut_form.table.selectRow(0)
sut_form._move_selected(1)
assert sut_form.route() == (sut_route[1], sut_route[0])
assert sut_form.table.horizontalHeaderItem(4).text() == "Climb (m/s)"
apply_units(u.DEFAULT_UNITS)

# Panels and dialogs: shown in the chosen units, handed back in kt/ft/km.
from fgcore.autopilot.controller import ROUTE_MANAGER_CRUISE_SPEED_PATH  # noqa: E402
from fgcore.gui.widgets.patterns_panel import MapPatternParamsDialog  # noqa: E402
from fgcore.gui.widgets.route_manager_panel import RouteManagerPanel  # noqa: E402
from fgcore.gui.widgets.simulation_start_dialog import SimulationStartDialog  # noqa: E402

metric = u.Units(distance="km", altitude="metres", speed="km/h")
apply_units(metric)
pattern_dialog = MapPatternParamsDialog("circle", {"diameter_km": 9.26, "altitude_ft": 10000.0, "speed_kt": 250.0})
apply_units(u.Units(distance="nmi"))
dims = pattern_dialog.dimensions()
assert dims["diameter_km"] == 9.26 and dims["altitude_ft"] == 10000.0 and dims["speed_kt"] == 250.0, dims
apply_units(metric)
start_dialog = SimulationStartDialog()
start_dialog.altitude_spin.setValue(1000.0)  # typed metres
assert abs(start_dialog.altitude_ft() - 1000 / 0.3048) < 1e-6 and start_dialog.speed_kt() == 150.0
manager = RouteManagerPanel()
sent = []
manager.cruise_set_requested.connect(lambda speed, alt: sent.append((speed, alt)))
manager.apply_result(ROUTE_MANAGER_CRUISE_SPEED_PATH, "250")
assert manager._cruise_speed.text() == "463", manager._cruise_speed.text()
manager.apply_result("/autopilot/route-manager/route/wp[0]/dist", "10")
assert manager._waypoint_table.item(0, 2).text() == "18.5"
manager._cruise_altitude.setText("3048")
manager._on_cruise_set()
assert abs(sent[-1][0] - 250.0) < 0.2 and abs(sent[-1][1] - 10000.0) < 1e-6, sent
apply_units(u.DEFAULT_UNITS)
assert manager._cruise_speed.text() == "250" and manager._waypoint_table.item(0, 2).text() == "18.5"

# MainWindow applies a scenario's units whenever its settings change, and
# back to the defaults when the scenario closes (temporary database).
import tempfile  # noqa: E402

from fgcore.gui import main_window as mw  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    main = mw.MainWindow(db_path=str(Path(folder) / "units.sqlite3"))
    seen = []
    from fgcore.gui.unit_widgets import UNITS_NOTIFIER  # noqa: E402
    UNITS_NOTIFIER.changed.connect(seen.append)
    main._scenario_info = ScenarioInfo(name="Nautical", units={"distance": "nmi"})
    assert u.current() == u.Units(distance="nmi") and seen == [u.Units(distance="nmi")]
    main._scenario_info = ScenarioInfo(name="Nautical", units={"distance": "nmi"}, description="same units")
    assert len(seen) == 1, "unchanged units don't re-tell every widget"
    main._scenario_info = None
    assert u.current() == u.DEFAULT_UNITS and len(seen) == 2
    # 7. Readouts (task 4): the map's hover readout and the telemetry panel
    # use the scenario's units; a Position page's format choice becomes the
    # scenario's position setting and the default for scenarios without units.
    import dataclasses  # noqa: E402
    from fgcore.models.telemetry import TelemetrySample  # noqa: E402
    main._scenario_info = ScenarioInfo(name="Metric", units={"distance": "nmi", "altitude": "metres",
                                                             "position": "dms"})
    main._map_panel._on_hover(12.5, 77.25)
    assert main._map_panel._hover_label.text() == u.fmt_position(12.5, 77.25) and "°" in main._map_panel._hover_label.text()
    sample = TelemetrySample(**{f.name: 0.0 for f in dataclasses.fields(TelemetrySample) if f.init})
    main._telemetry_panel.update_sample(dataclasses.replace(sample, altitude_ft=1000.0, airspeed_kt=100.0))
    assert main._telemetry_panel._labels["altitude_ft"].text() == "305 m"
    main._on_position_format_chosen("mgrs")
    assert main._scenario_info.units == {"distance": "nmi", "altitude": "metres", "speed": "kt", "position": "mgrs"}
    assert u.current().position == "mgrs" and main.isWindowModified()
    main._scenario_info = ScenarioInfo(name="No units yet")
    assert u.current() == u.Units(position="mgrs"), u.current()
    main._scenario_info = None
    UNITS_NOTIFIER.changed.disconnect(seen.append)
    main.close()
    main.deleteLater()

print("UNITS_OK")
