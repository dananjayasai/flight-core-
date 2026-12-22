"""E2 regression probe (plan task 11): prints ONE JSON line of the line-of-sight and detection readings of
every ground emitter of every scenario file plus one synthetic scenario, so two source trees can be compared.

    python tests/e2_regression_probe.py <repo root> [scenarios folder] [dted folder]
    python tests/e2_regression_probe.py <repo root> --tick [dted folder]

With --tick it instead prints "TICK_MS <median>": the median time of `_update_los_readings` over 50 ticks of
64 ground emitters (8 x 8 over 100 km, a tracking radar each, masks ready), so the plan's "detection tick
with no layers" target can be compared between two trees run alternately.

It puts <repo root> first on sys.path, builds a MainWindow per case on a temporary database (never the real
one) and the given DTED folder (default: the main checkout's), loads the case, fixes the SUT sample, waits for
every ground emitter's horizon mask (30 s at most), runs `_update_los_readings` 5 times and records, per
emitter: the mask reading toward the SUT (visible, detection_probability, blocking_point, blocking_height_m)
and each attachment readout (pd, detected, signal, blocked_at). Floats are written with repr so a one-bit
difference shows. It touches only names that exist both before and after E2, so it runs on either tree."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main_checkout() -> Path:
    """The main checkout's folder (a worktree has no scenarios/ or terrain_data/: both are git-ignored)."""
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, text=True).strip()
    return (ROOT / common).resolve().parent


TICK = len(sys.argv) > 2 and sys.argv[2] == "--tick"
SCENARIOS = Path(sys.argv[2]) if len(sys.argv) > 2 and not TICK else main_checkout() / "scenarios"
DTED = Path(sys.argv[3]) if len(sys.argv) > 3 else main_checkout() / "terrain_data" / "dted"

from PySide6.QtWidgets import QApplication  # noqa: E402

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.attachments.model import SCAN_TRACK, AntennaSettings, Attachment, AttachmentType, RadarSettings  # noqa: E402
from fgcore.los.engine import check_access_from_mask  # noqa: E402
from fgcore.mapping.models import MarkerKind  # noqa: E402
from fgcore.models.telemetry import TelemetrySample  # noqa: E402

mw.DEFAULT_DTED_FOLDER = DTED  # the library is built from this name at first use


def fix_sut(main, lat: float, lon: float) -> None:
    """Pins the SUT at lat/lon, 5000 ft, heading 90 (the way check_e3_timing.py sets its sample)."""
    sample = TelemetrySample(0.0, lat, lon, 5000.0, 0.0, 100.0, 100.0, 0.0, 90.0, 0.0, 0.0, 0.5, 2000.0, 50.0, False)
    main._last_sut_sample = sample
    main._last_aircraft_position = (lat, lon)
    main._last_aircraft_altitude_ft = sample.altitude_ft
    main._last_aircraft_heading_deg = sample.heading_deg


def add_synthetic(main, count: int = 20, lat0: float = 12.0, lon0: float = 76.0, step: float = 0.4,
                  per_row: int = 5) -> None:
    """`count` ground emitters on a grid (per_row per row, `step` degrees apart, from lat0/lon0) over the DTED
    patch, each with a tracking radar (as check_e3_timing); the defaults are the 20-emitter regression scene."""
    for i in range(count):
        main._on_emitter_added(lat0 + (i // per_row) * step, lon0 + (i % per_row) * step, MarkerKind.EMITTER_STATIC,
                               f"E{i}", 50.0, 10.0, None, None, None, None, None)
    for marker in main._marker_store.load_all():
        if marker.kind.is_emitter:
            main._marker_store.add_attachment(Attachment(
                AttachmentType.RADAR, "Tracker", radar=RadarSettings(
                    preset_id="Long-range search radar", antenna=AntennaSettings(scan=SCAN_TRACK, el_deg=0.0)),
                owner_marker_id=marker.id))
    main._reload_attachments()


def readings_of(main, app, timeout_s: float = 30.0) -> dict:
    """Waits (timeout_s) for the ground emitters' masks, ticks 5 times and returns the readings keyed by emitter name."""
    ground = [m for m in main._emitter_markers if m.id is not None and m.kind is not MarkerKind.EMITTER_AIRBORNE]
    t0 = time.perf_counter()
    main._update_los_readings()
    while ground and (getattr(main, "_mask_pending", None) or any(m.id not in main._az_el_masks for m in ground)):
        if time.perf_counter() - t0 > timeout_s:
            raise RuntimeError(f"masks not ready after {timeout_s:.0f} s: {len(main._az_el_masks)} of {len(ground)}")
        app.processEvents()
        main._update_los_readings()
        time.sleep(0.05)
    for _ in range(5):
        main._update_los_readings()
    sut = main._sut_end_state()
    out = {}
    for marker in sorted(ground, key=lambda m: (m.name, m.id)):
        mask = main._az_el_masks.get(marker.id)
        entry = {"mask": None, "attachments": []}
        if mask is not None and sut is not None:
            r = check_access_from_mask(mask, sut.lat, sut.lon, sut.height_m)
            entry["mask"] = [r.visible, repr(r.detection_probability), repr(r.blocking_point),
                             repr(r.blocking_height_m), repr(r.elevation_deg), repr(r.slant_range_km)]
        for a in sorted(main._attachments_by_owner.get(marker.id, []), key=lambda a: a.id):
            ro = main._attachment_readouts.get(a.id)
            if ro is not None:
                entry["attachments"].append([a.name, repr(ro.pd), ro.detected, repr(ro.signal_dbm), repr(ro.blocked_at)])
        entry["sut_pd"] = repr(main._sut_detection_by_marker_id.get(marker.id))
        entry["sut_detects"] = main._sut_detects_by_marker_id.get(marker.id)
        out[f"{marker.name}#{len(out)}"] = entry
    return out


def run_case(app, name: str, scenario: Path | None) -> dict:
    """Builds a fresh MainWindow (temporary database), loads the scenario (or builds the synthetic one),
    fixes the SUT and returns the case's readings."""
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    main = mw.MainWindow(db_path=str(Path(tmp.name) / "probe.sqlite3"))
    try:
        if scenario is not None:
            assert main.open_scenario_file(str(scenario)), f"{scenario} did not open"
        else:
            add_synthetic(main)
        ground = [m for m in main._emitter_markers if m.kind is not MarkerKind.EMITTER_AIRBORNE]
        # The SUT goes 30 km north of the first ground emitter (inside the DTED patch for the synthetic case).
        lat, lon = (ground[0].lat + 0.27, ground[0].lon) if ground else (13.3, 77.3)
        fix_sut(main, lat, lon)
        return readings_of(main, app)
    finally:
        main._view3d.shutdown()
        main.close()
        tmp.cleanup()


def tick_probe() -> None:
    """--tick mode: 64 emitters over 100 km, masks ready, median ms of 50 `_update_los_readings` calls."""
    import statistics

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    main = mw.MainWindow(db_path=str(Path(tmp.name) / "tick.sqlite3"))
    try:
        add_synthetic(main, 64, 12.4, 76.3, 0.128, 8)
        fix_sut(main, 13.3, 77.3)
        readings_of(main, app, 300.0)  # waits for every mask (64 take about 50 s the first time)
        times = []
        for _ in range(50):
            t0 = time.perf_counter()
            main._update_los_readings()
            times.append((time.perf_counter() - t0) * 1000.0)
        print(f"TICK_MS {statistics.median(times)!r}")
    finally:
        main._view3d.shutdown()
        main.close()
        tmp.cleanup()


def main_probe() -> None:
    """Runs every case and prints the JSON line."""
    app = QApplication.instance() or QApplication([])
    result = {}
    for path in sorted(SCENARIOS.glob("*.json")):
        result[path.name] = run_case(app, path.name, path)
    result["synthetic"] = run_case(app, "synthetic", None)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    tick_probe() if TICK else main_probe()
