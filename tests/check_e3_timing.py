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

# E1's measured numbers, ms per call. ABSOLUTE times on this PC, so the check is machine-specific. Measured
# 2026-12-21 on commit 2593975a: this script with --baseline (64 emitters with a tracking radar each, no body
# masks, real DTED), 4 runs alternating with 4 of E3's so both met the same machine load, best of each part:
# LOS 34.69 / 36.69 / 34.51 / 33.91, state 0.92 / 1.03 / 0.95 / 0.90, scene 0.13 / 0.13 / 0.12 / 0.12.
E1_LOS_MS = 33.91
E1_STATE_MS = 0.90
E1_SCENE_MS = 0.12
# Per-part limits. LOS: 1.10x E1 (the spec's target). state: 1.10x E1 plus 0.2 ms, because its E1 value is under
# 1 ms and run-to-run noise there is a few 0.1 ms. scene (every 0.5 s, E1 0.12 ms): absolute 2 ms, about 2.7x the
# measured 0.73 ms and 0.4% of its interval; the pre-fix 17 ms would fail it. masks (new message): absolute 1 ms,
# 5x the measured 0.20 ms; the pre-fix 14 ms would fail it.
STATE_NOISE_MS = 0.2
SCENE_BUDGET_MS = 2.0
MASKS_BUDGET_MS = 1.0
N_EMITTERS = 64
BUILD_TIMEOUT_S = 120.0
MAX_MEASUREMENTS = 3
HAS_E3 = hasattr(mw.MainWindow, "view3d_masks")


def over_limits(ms: dict) -> list[str]:
    """What misses its limit, as messages ([] = all met). Each part has its own limit, so a large regression
    in one cannot hide inside the sum."""
    total, e1_total = sum(ms.values()), E1_LOS_MS + E1_STATE_MS + E1_SCENE_MS
    limits = [("LOS tick", ms["los"], 1.10 * E1_LOS_MS), ("view3d_state", ms["state"], 1.10 * E1_STATE_MS + STATE_NOISE_MS),
              ("view3d_scene", ms["scene"], SCENE_BUDGET_MS), ("view3d_masks", ms["masks"], MASKS_BUDGET_MS),
              ("tick total", total, 1.10 * e1_total)]
    return [f"{name} {value:.2f} ms > {limit:.2f} ms" for name, value, limit in limits if value > limit]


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
    # A load spike only ever adds time: a run over a limit is measured again, keeping the best of each part.
    for _ in range(MAX_MEASUREMENTS - 1):
        if "--baseline" in sys.argv or not HAS_E3 or not over_limits(masked):
            break
        print("over a limit, measuring again: " + "; ".join(over_limits(masked)))
        again = measure(main)
        masked = {part: min(ms, again[part]) for part, ms in masked.items()}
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
    # The E1 numbers are absolute times measured on this PC, so every limit below is machine-specific.
    print("NOTE: the E1 baselines are absolute times measured on the author's PC; this check is machine-specific.")
    total = masked["los"] + masked["state"] + masked["scene"] + masked["masks"]
    e1_total = E1_LOS_MS + E1_STATE_MS + E1_SCENE_MS
    print(f"tick total (LOS + state + scene + masks): E3 {total:.2f} ms vs E1 {e1_total:.2f} ms = {total / e1_total:.3f}x "
          f"(LOS {masked['los'] / E1_LOS_MS:.3f}x, state {masked['state'] / E1_STATE_MS:.3f}x, "
          f"scene {masked['scene']:.2f} ms vs budget {SCENE_BUDGET_MS}, masks {masked['masks']:.2f} ms vs budget {MASKS_BUDGET_MS})")
    main._view3d.shutdown()
    assert not over_limits(masked), "; ".join(over_limits(masked))
    print("E3_TIMING_OK")


if __name__ == "__main__":
    main_check()
