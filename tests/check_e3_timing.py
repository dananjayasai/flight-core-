"""E3 whole-system timing (spec section 8): a real MainWindow (temporary database, offscreen) with 64 ground
emitters, each carrying a radar with the "top" body mask, over real DTED. Times, per call, min of 5 runs of
10 calls:
  - the LOS tick (_update_los_readings, what runs once a second),
  - view3d_state (every 100 ms) and view3d_masks (when changed),
  - view3d_scene (every 0.5 s: re-encodes every body mask, measured here because a reviewer flagged it).
It runs once with horizon tables ready and once with the builder stubbed to never finish (every emitter on
the straight-line check, the pre-table path), prints both, and asserts the masked LOS tick plus state plus
scene stays within 10% of E1's (commit 2593975a, same script, no body masks) for 64 emitters.
Needs real DTED: terrain_data/dted (a junction to the main checkout's is fine). Prints E3_TIMING_OK.
Run with `python tests/check_e3_timing.py`; `--baseline` just prints the numbers (used on the E1 tree)."""

import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import fgcore.gui.main_window as mw
from fgcore.attachments.model import SCAN_TRACK, AntennaSettings, Attachment, AttachmentType, RadarSettings
from fgcore.models.telemetry import TelemetrySample
from fgcore.view3d.scene_feed import DEFAULT_LAYERS
from fgcore.mapping.models import MarkerKind

# E1's measured numbers (commit 2593975a, this script with --baseline, 64 emitters with a tracking radar
# each, no body masks, real DTED, same machine, best of two runs: LOS 33.02 / 34.04, state 0.91, scene 0.12): ms per call.
E1_LOS_MS = 33.02
E1_STATE_MS = 0.91
E1_SCENE_MS = 0.12
N_EMITTERS = 64
BUILD_TIMEOUT_S = 120.0
HAS_E3 = hasattr(mw.MainWindow, "view3d_masks")


def best_ms(fn, runs=5, calls=10):
    """Min over `runs` of the mean per-call time of `calls` calls, in ms (min of means rejects load spikes)."""
    best = float("inf")
    for _ in range(runs):
        t0 = time.perf_counter()
        for _ in range(calls):
            fn()
        best = min(best, (time.perf_counter() - t0) / calls * 1000.0)
    return best


def measure(main) -> dict:
    """Per-call ms of the LOS tick, view3d_state, view3d_masks (E3 only) and view3d_scene."""
    layers = dict(DEFAULT_LAYERS)
    out = {"los": best_ms(main._update_los_readings), "state": best_ms(main.view3d_state),
           "scene": best_ms(lambda: main.view3d_scene(layers))}
    if HAS_E3:
        out["masks"] = best_ms(main.view3d_masks)
    return out


def main_check():
    app = QApplication.instance() or QApplication([])
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    main = mw.MainWindow(db_path=str(Path(tmp.name) / "timing.sqlite3"))
    sample = TelemetrySample(0.0, 13.3, 77.3, 5000.0, 0.0, 100.0, 100.0, 0.0, 90.0, 0.0, 0.0, 0.5, 2000.0, 50.0, False)
    main._last_sut_sample = sample
    main._last_aircraft_position = (sample.latitude_deg, sample.longitude_deg)
    main._last_aircraft_altitude_ft = sample.altitude_ft
    main._last_aircraft_heading_deg = sample.heading_deg
    # 64 ground emitters on an 8 x 8 grid over the DTED patch, each with a tracking radar (+ "top" body mask on E3).
    if HAS_E3:
        from fgcore.los import body_mask as bm
    for i in range(N_EMITTERS):
        main._on_emitter_added(12.0 + (i // 8) * 0.4, 76.0 + (i % 8) * 0.4, MarkerKind.EMITTER_STATIC, f"E{i}",
                               50.0, 10.0, None, None, None, None, None)
    for marker in main._marker_store.load_all():
        if marker.kind.is_emitter:
            extra = {"body_mask": bm.preset_mask("top")} if HAS_E3 else {}
            main._marker_store.add_attachment(Attachment(
                AttachmentType.RADAR, "Tracker", radar=RadarSettings(
                    preset_id="Long-range search radar", antenna=AntennaSettings(scan=SCAN_TRACK, el_deg=0.0)),
                owner_marker_id=marker.id, **extra))
    main._reload_attachments()
    assert len(main._emitter_markers) == N_EMITTERS
    if HAS_E3:
        assert sum(1 for a in sum(main._attachments_by_owner.values(), []) if a.body_mask is not None) == N_EMITTERS
    t0 = time.perf_counter()
    main._update_los_readings()  # E1 builds every mask synchronously here; E3 requests them in the background
    if HAS_E3:
        while len(main._az_el_masks) < N_EMITTERS:
            assert time.perf_counter() - t0 < BUILD_TIMEOUT_S, f"only {len(main._az_el_masks)} tables ready in {BUILD_TIMEOUT_S} s"
            app.processEvents()
            main._update_los_readings()
            time.sleep(0.05)
    print(f"all {len(main._az_el_masks)} tables ready after {time.perf_counter() - t0:.1f} s")
    masked = measure(main)
    print("with tables" + (" and body masks" if HAS_E3 else " (E1)") + ": "
          + ", ".join(f"{k} {v:.2f} ms" for k, v in masked.items()))
    if "--profile" in sys.argv:  # where the scene and masks messages spend their time
        import cProfile
        import pstats
        for name, fn in (("view3d_scene", lambda: main.view3d_scene(dict(DEFAULT_LAYERS))), ("view3d_masks", main.view3d_masks)):
            prof = cProfile.Profile()
            prof.runcall(lambda: [fn() for _ in range(10)])
            print(f"--- {name} x10")
            pstats.Stats(prof).sort_stats("cumulative").print_stats(8)
    if "--baseline" in sys.argv or not HAS_E3:
        print("BASELINE_DONE")
        return
    # Tables disabled: the builder never finishes, so every emitter takes the straight-line check.
    main._mask_builder.request = lambda *a, **k: None
    main._az_el_masks.clear()
    straight = measure(main)
    print("tables disabled (straight-line check): " + ", ".join(f"{k} {v:.2f} ms" for k, v in straight.items()))
    total = masked["los"] + masked["state"] + masked["scene"]
    e1_total = E1_LOS_MS + E1_STATE_MS + E1_SCENE_MS
    print(f"tick total (LOS + state + scene): E3 {total:.2f} ms vs E1 {e1_total:.2f} ms = {total / e1_total:.3f}x "
          f"(LOS {masked['los'] / E1_LOS_MS:.3f}x, state {masked['state'] / E1_STATE_MS:.3f}x, "
          f"scene {masked['scene'] / E1_SCENE_MS:.3f}x)")
    main._view3d.shutdown()
    assert total <= 1.1 * e1_total, f"E3 tick {total:.2f} ms exceeds 1.1 x E1's {e1_total:.2f} ms"
    print("E3_TIMING_OK")


if __name__ == "__main__":
    main_check()
