"""Regression check for "Teleport aircraft to start" on every SUT pattern
(circle, racetrack, figure-8, standoff orbit, S-turn, custom route):

1  the teleport pauses FlightGear, then places the SUT with the in-air
   reposition (presets + "reposition") at the pattern's start, facing along
   the pattern (its first segment's heading), at the set altitude and speed;
2  nothing steers and no hold is engaged while it waits; the toolbar shows
   Start Pattern;
3  Start Pattern (Play) un-pauses, engages Speed and Altitude Hold, puts the
   button back to Start Scenario (hidden), and the guidance then steers;
4  stopping a pattern that waits at its start puts the button back too;
5  without teleport the holds engage at once and nothing pauses;
6  every Patterns panel card and the custom route card send the option.

    python tests/check_pattern_teleport.py

Qt offscreen, temporary database, a fake FlightGear connection that records
what it is sent. Prints PATTERN_TELEPORT_OK."""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.gui.widgets.patterns_panel import PatternsPanel  # noqa: E402
from fgcore.models.telemetry import TelemetrySample  # noqa: E402


class FakeAutopilot:
    """Records (method, args) for every call."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: self.calls.append((name, args))

    def names(self):
        return [name for name, _args in self.calls]

    def axis_paths(self):
        return [args[0] for name, args in self.calls if name == "set_axis_mode"]


def sample(lat, lon, heading):
    return TelemetrySample(sim_time_sec=0, latitude_deg=lat, longitude_deg=lon, altitude_ft=5000,
                           altitude_agl_ft=4000, airspeed_kt=200, groundspeed_kt=200, vertical_speed_fps=0,
                           heading_deg=heading, pitch_deg=0, roll_deg=0, throttle=0.8, rpm=0, fuel_lbs=1000,
                           on_ground=False)


tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "teleport.sqlite3"))
toolbar = main._animation_toolbar
base = {"center_lat": 13.0, "center_lon": 77.5, "altitude_ft": 5000.0, "speed_kt": 200.0, "repeat": True,
        "clockwise": True, "teleport": True}
kinds = {
    "circle": {"diameter_km": 6.0},
    "racetrack": {"orientation_deg": 30.0, "length_km": 8.0, "diameter_km": 4.0},
    "figure8": {"orientation_deg": 0.0, "loop_diameter_km": 5.0},
    "standoff_orbit": {"radius_km": 8.0},
    "s_turn": {"base_heading_deg": 90.0, "sweep_deg": 60.0, "radius_km": 3.0, "repeat_count": 2, "repeat": False},
    "custom": {"waypoints": [(13.0, 77.5), (13.1, 77.6), (13.0, 77.7)]},
}
for kind, extra in kinds.items():
    params = {**base, **extra}
    fake = FakeAutopilot()
    main._autopilot = fake
    start_lat, start_lon, start_heading, _segments = mw._pattern_flight_path(kind, params)
    main._on_pattern_fly_with_sut_requested(kind, params)

    # 1: paused first, then the in-air reposition at the start, facing along the pattern.
    names = fake.names()
    assert "reposition_in_air" in names and "reposition_aircraft" not in names, (kind, names)
    assert ("set_paused", (True,)) in fake.calls, (kind, fake.calls)
    assert names.index("set_paused") < names.index("reposition_in_air"), (kind, names)
    args = next(a for n, a in fake.calls if n == "reposition_in_air")
    assert args == (start_lat, start_lon, 5000.0, start_heading, 200.0), (kind, args, start_heading)

    # 2: waiting - no holds, no steering, Start Pattern shown.
    assert mw.SPEED_LOCK_PATH not in fake.axis_paths() and mw.ALTITUDE_LOCK_PATH not in fake.axis_paths(), kind
    assert toolbar.start_scenario_action().text() == "Start Pattern" and toolbar._start_scenario_visible, kind
    main._last_heading_bug_push_time = -1e9
    main._update_sut_pattern_guidance(sample(start_lat, start_lon, start_heading))
    assert mw.HEADING_LOCK_PATH not in fake.axis_paths(), (kind, fake.calls)

    # 3: Start Pattern.
    main._set_live_playing(True)
    assert ("set_paused", (False,)) in fake.calls, kind
    assert mw.SPEED_LOCK_PATH in fake.axis_paths() and mw.ALTITUDE_LOCK_PATH in fake.axis_paths(), kind
    assert toolbar.start_scenario_action().text() == "Start Scenario" and not toolbar._start_scenario_visible, kind
    main._last_heading_bug_push_time = -1e9
    main._update_sut_pattern_guidance(sample(start_lat, start_lon, start_heading))
    assert mw.HEADING_LOCK_PATH in fake.axis_paths(), (kind, fake.calls)
    main._on_clear_sut_pattern()
    print(f"ok {kind}: paused at the start facing {start_heading:.1f} deg, flies after Start Pattern")

# 4: stopping while it waits puts the button back.
main._autopilot = FakeAutopilot()
main._on_pattern_fly_with_sut_requested("circle", {**base, **kinds["circle"]})
main._on_clear_sut_pattern()
assert toolbar.start_scenario_action().text() == "Start Scenario" and not toolbar._start_scenario_visible

# 5: no teleport - holds at once, no pause.
fake = FakeAutopilot()
main._autopilot = fake
main._on_pattern_fly_with_sut_requested("circle", {**base, **kinds["circle"], "teleport": False})
assert mw.ALTITUDE_LOCK_PATH in fake.axis_paths() and "set_paused" not in fake.names(), fake.calls
assert not toolbar._start_scenario_visible
main._on_clear_sut_pattern()

# 6: the Patterns panel's cards send the option.
panel = PatternsPanel()
sent = []
panel.pattern_fly_with_sut_requested.connect(lambda kind, params: sent.append((kind, params)))
for card in panel._cards:
    card.teleport_checkbox.setChecked(True)
    card.fly_with_sut_requested.emit(*card._collect_params())
panel._custom_card.teleport_checkbox.setChecked(True)
panel._custom_card._add_lat_spin.setValue(13.0)
panel._custom_card._on_add_waypoint()
panel._custom_card._on_fly_with_sut_clicked()
assert sent and all(params.get("teleport") is True for _kind, params in sent), sent
print(f"ok {len(sent)} Patterns panel cards send teleport")

main._autopilot = None
print("PATTERN_TELEPORT_OK")
