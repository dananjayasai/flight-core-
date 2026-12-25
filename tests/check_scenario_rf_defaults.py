"""Scenario RF defaults (group D2, spec section 6): the scenario RCS fills
the gap for an object with "Scenario default" or an unknown RCS preset,
and a radar whose clutter ground is "scenario" uses the scenario's ground.
Run: python tests/check_scenario_rf_defaults.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fgcore.attachments.rf_detail import DEFAULT_CLUTTER, clutter_errors, clutter_gamma_db
from fgcore.los.rcs_presets import RCS_PRESETS, SCENARIO_RCS_ID, rcs_at_aspect, resolve_rcs
from fgcore.los.rf_environment import RfEnvironment, rf_environment_errors

# 1. RCS resolution.
name = next(iter(RCS_PRESETS))
assert resolve_rcs(name, None) is RCS_PRESETS[name], "a known preset is used as it is"
assert rcs_at_aspect(resolve_rcs(SCENARIO_RCS_ID, None), 37.0) == 1.0, "default scenario RCS is 1 m2"
assert rcs_at_aspect(resolve_rcs("Renamed preset", {"preset": None, "m2": 5.0}), 90.0) == 5.0
assert resolve_rcs(SCENARIO_RCS_ID, {"preset": name, "m2": 1.0}) is RCS_PRESETS[name]
assert resolve_rcs(None, {"preset": None, "m2": 2.0}).aspect_curve[0][1] == 2.0

# 2. Clutter on the scenario's ground.
assert DEFAULT_CLUTTER["ground"] == "scenario", "new radars start on the scenario ground"
assert clutter_gamma_db({"ground": "scenario"}, {"ground": "desert", "gamma_db": None}) == -20.0
assert clutter_gamma_db({"ground": "scenario"}, {"ground": "desert", "gamma_db": -3.0}) == -3.0
assert clutter_gamma_db({"ground": "scenario"}, None) == clutter_gamma_db({"ground": "farmland"})
assert clutter_gamma_db({"ground": "woods"}, {"ground": "desert"}) == -12.0, "own ground wins"
assert clutter_errors({"ground": "scenario"}) == {}

# 3. The environment carries the defaults, with or without rain.
env = RfEnvironment.from_dict({"rain": False, "clutter": {"ground": "sea_rough", "gamma_db": None}})
assert env.rain_rate_mm_h == 0.0 and env.clutter["ground"] == "sea_rough"
assert RfEnvironment.from_dict(None) is None
assert RfEnvironment.from_dict({"rain": True, "rain_rate_mm_h": 10.0}).rain_rate_mm_h == 10.0
assert rf_environment_errors({"rcs": {"preset": None, "m2": 1.0}, "clutter": {"ground": "hills"}}) == {}
assert rf_environment_errors({"rcs": {"preset": None, "m2": 0.0}}), "m2 below range"
assert rf_environment_errors({"rcs": {"preset": "No such preset", "m2": 1.0}}), "unknown preset"
assert rf_environment_errors({"clutter": {"ground": "scenario"}}), "the scenario can't point at itself"
assert rf_environment_errors({"rcs": "big"}), "rcs must be a table"

# 4. The pages: each RF page keeps the other pages' keys.
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from dataclasses import replace  # noqa: E402

from fgcore.gui.widgets.rf_widgets import ClutterBox, RcsDefaultBox  # noqa: E402
from fgcore.gui.widgets.scenario_property_pages import build_scenario_properties_window  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo  # noqa: E402

state = {"info": ScenarioInfo(name="T", rf_environment={"rain": True, "rain_rate_mm_h": 7.0, "rain_top_km": 5.0})}
holder = QWidget()
window = build_scenario_properties_window(
    lambda: state["info"], lambda info: state.update(info=info), [], lambda _profiles: None, QWidget(), [], holder)
rcs_box, clutter_box = window.rcs_default_box, window.clutter_default_box
rcs_box.set_value({"preset": name, "m2": 1.0})
rcs_box.changed.emit()
clutter_box.set_value({"ground": "hills", "gamma_db": None})
clutter_box.changed.emit()
assert window.apply()
env = state["info"].rf_environment
assert env["rain_rate_mm_h"] == 7.0 and env["rcs"]["preset"] == name and env["clutter"]["ground"] == "hills", env
assert "cancellation_db" not in env["clutter"], "the scenario page has no cancellation"
assert rf_environment_errors(env) == {}, rf_environment_errors(env)

# The radar Clutter box lists "Scenario default" first; the scenario one doesn't.
radar_box, scenario_box = ClutterBox(), ClutterBox(scenario=True)
assert radar_box.ground_combo.itemData(0) == "scenario"
assert scenario_box.ground_combo.findData("scenario") < 0
box = RcsDefaultBox()
box.set_value({"preset": None, "m2": 12.5})
assert box.value() == {"preset": None, "m2": 12.5}, box.value()

# 5. The SUT and Platform Profile lists offer "Scenario default" first.
from fgcore.gui.widgets.sut_signature_form import SutSignatureForm  # noqa: E402

sut_form = SutSignatureForm()
assert sut_form.rcs_combo.itemText(0) == SCENARIO_RCS_ID

print("check_scenario_rf_defaults: OK")
