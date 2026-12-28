"""Closed-loop check of SUT pattern tracking (the "zig-zag around the
circle" report): the REAL MainWindow._update_sut_pattern_guidance flies a
model of a FlightGear aircraft whose heading hold answers late - the Jaguar's
own two-stage heading hold (fgdata Aircraft/Jaguar/Systems/autopilot.xml):
stage 1 target roll = velocity-form PI on the heading-bug error (Kp 1, Ti
10 s, clamp +-30 deg); stage 2 roll follows the target roll with time
constant tau; heading rate = g tan(roll) / V. Telemetry at 10 Hz.

A perfect-tracker test cannot see this bug (see PROGRESS_LOG session 38):
only an aircraft that responds late weaves. Checked after the first 120 s:
  1  16 km circle, 180 kt, slow roll (tau 4 s, the live weave's match):
     cross-track RMS under 100 m and bank within a 20 deg band (it swung
     -26..+29 deg before the fix);
  2  4 km circle, 180 kt, quick roll (tau 1.5 s): cross-track RMS under 60 m
     (aiming at the lookahead point settled 165 m inside the curve);
  3  6 km racetrack, 180 kt, tau 4 s: cross-track RMS under 120 m.

    python tests/check_pattern_tracking.py

Qt offscreen, temporary database, a fake FlightGear connection that records
the heading bug. Prints PATTERN_TRACKING_OK."""
import math
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.mapping.emitters import destination_point_deg  # noqa: E402
from fgcore.models.telemetry import TelemetrySample  # noqa: E402

# The guidance reads time.monotonic()/time.time(); the simulation drives them.
clock = [1000.0]
mw.time = types.SimpleNamespace(monotonic=lambda: clock[0], time=lambda: clock[0], perf_counter=lambda: clock[0])


class FakeAutopilot:
    """Keeps the last heading bug sent; every other method is ignored."""
    bug = None

    def set_axis_mode(self, path, mode, target_path, value):
        if path == mw.HEADING_LOCK_PATH and value is not None:
            FakeAutopilot.bug = float(value)

    def __getattr__(self, name):
        return lambda *a, **k: None


tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
main = mw.MainWindow(db_path=str(Path(tmp.name) / "sim.sqlite3"))
main._autopilot = FakeAutopilot()


def fly(kind: str, size_km: float, speed_kt: float, tau: float, seconds: float = 400.0):
    """Flies the pattern for `seconds`; returns (cross-track RMS m, min roll, max roll) after 120 s."""
    FakeAutopilot.bug = None
    params = {"center_lat": 27.6, "center_lon": 72.0, "speed_kt": speed_kt, "altitude_ft": 4000.0, "repeat": True,
              "clockwise": True, "diameter_km": size_km, "length_km": size_km * 1.5, "orientation_deg": 0.0}
    start_lat, start_lon, start_hdg, _segments = mw._pattern_flight_path(kind, params)
    main._last_aircraft_position = (start_lat, start_lon)
    main._last_aircraft_groundspeed_kt = speed_kt
    main._on_pattern_fly_with_sut_requested(kind, params)
    lat, lon, hdg, roll, u, e_prev = start_lat, start_lon, start_hdg, 0.0, 0.0, 0.0
    v = speed_kt * 0.514444
    dt, t, next_sample, log = 0.02, 0.0, 0.0, []
    while t < seconds:
        if t >= next_sample - 1e-9:
            next_sample += 0.1
            main._update_sut_pattern_guidance(TelemetrySample(
                sim_time_sec=t, latitude_deg=lat, longitude_deg=lon, altitude_ft=4000, altitude_agl_ft=3000,
                airspeed_kt=speed_kt, groundspeed_kt=speed_kt, vertical_speed_fps=0, heading_deg=hdg, pitch_deg=0,
                roll_deg=roll, throttle=0.8, rpm=0, fuel_lbs=1000, on_ground=False))
            if t >= 120.0:
                log.append((main._sut_pattern["cross_track_km"] * 1000.0, roll))
        bug = FakeAutopilot.bug if FakeAutopilot.bug is not None else hdg
        e = (bug - hdg + 180.0) % 360.0 - 180.0
        # FlightGear's pid-controller, velocity form: u += Kp*((e - e_prev) + dt/Ti * e), clamped.
        u = max(-30.0, min(30.0, u + (e - e_prev) + dt / 10.0 * e))
        e_prev = e
        roll += (u - roll) * dt / tau
        hdg = (hdg + math.degrees(9.81 * math.tan(math.radians(roll)) / v) * dt) % 360.0
        lat, lon = destination_point_deg(lat, lon, hdg, v * dt / 1000.0)
        t += dt
        clock[0] += dt
    main._on_clear_sut_pattern()
    rms = math.sqrt(sum(x * x for x, _r in log) / len(log))
    return rms, min(r for _x, r in log), max(r for _x, r in log)


rms, lo, hi = fly("circle", 16.0, 180.0, 4.0)
print(f"1 16 km circle, slow roll: cross-track RMS {rms:.0f} m, bank {lo:.0f}..{hi:.0f} deg")
assert rms < 100.0 and hi - lo < 20.0, (rms, lo, hi)
rms, lo, hi = fly("circle", 4.0, 180.0, 1.5)
print(f"2 4 km circle, quick roll: cross-track RMS {rms:.0f} m")
assert rms < 60.0, rms
rms, lo, hi = fly("racetrack", 6.0, 180.0, 4.0)
print(f"3 6 km racetrack, slow roll: cross-track RMS {rms:.0f} m")
assert rms < 120.0, rms

main._autopilot = None
print("PATTERN_TRACKING_OK")
