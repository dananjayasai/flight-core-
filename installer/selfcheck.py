"""Checks that a FlightCore installation is complete and working
(sub-project E0, spec section 7).

Run it with FlightCore's own Python from the FlightCore folder:

    python\\python.exe installer\\selfcheck.py

The Start Menu's "Check FlightCore installation" does exactly that. It
prints one OK or FAIL line per check, then SELFCHECK_OK or
SELFCHECK_FAILED, and exits 0 only when every check passes. It writes
only temporary files: one created and deleted at once to test that the
folder is writable, and the 3D viewer's self-test picture and log in a
temporary folder that is deleted afterwards. Reading the settings
creates the database if FlightCore has never run, exactly as FlightCore
would.
"""

import importlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# The FlightCore folder: this file lives in <FlightCore>\installer\.
APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

# Every third-party library the FlightCore setup promises: FlightCore's
# own (requirements-runtime.txt) and the extras (requirements-extras.txt),
# by the name each is imported under.
LIBRARIES = ("PySide6", "numpy", "openpyxl", "cv2", "vlc")

# The three map tile caches the 2D map reads, under fgcore/data.
TILE_FOLDERS = ("tile_cache", "tile_cache_standard", "tile_cache_terrain")

# How long the viewer's own self-test may take (it loads DTED, renders its
# scenes and, since E2, the terrain-edit checks: 162 s on this PC, 91 s before
# E2). 1.5 times that, rounded up, so a slower machine still passes; 180 s
# would leave only 11% headroom.
VIEWER_SELFTEST_TIMEOUT_S = 250


def check_imports(names) -> list:
    """Imports each library. OK with its version if it imports; FAIL with
    the error otherwise. Any exception counts as a failure, because a
    library whose DLL is missing raises OSError rather than ImportError."""
    results = []
    for name in names:
        label = f"Python library {name}"
        try:
            module = importlib.import_module(name)
        except Exception as exc:
            results.append((label, False, f"{type(exc).__name__}: {exc}"))
            continue
        results.append((label, True, f"version {getattr(module, '__version__', 'unknown')}"))
    return results


def check_libvlc() -> list:
    """Starts libVLC through python-vlc. The setup installs libVLC into
    runtime\\vlc and points PYTHON_VLC_LIB_PATH and PYTHON_VLC_MODULE_PATH
    at it; vlc.Instance() returns None when it cannot load the DLL or its
    plugins."""
    label = "libVLC runtime"
    try:
        import vlc

        instance = vlc.Instance("--quiet")
    except Exception as exc:
        return [(label, False, f"{type(exc).__name__}: {exc}")]
    if instance is None:
        return [(label, False, "vlc.Instance() returned None: libvlc.dll or its plugins folder was not found")]
    version = vlc.libvlc_get_version().decode(errors="replace")
    instance.release()
    return [(label, True, f"version {version}")]


def check_tile_folders(data_dir) -> list:
    """Each map tile cache folder must exist and hold at least one entry
    (its zoom-level folders)."""
    results = []
    for name in TILE_FOLDERS:
        folder = Path(data_dir) / name
        ok = folder.is_dir() and any(folder.iterdir())
        results.append((f"Map tiles {name}", ok, str(folder) if ok else f"{folder} is missing or empty"))
    return results


def check_dted(folder) -> list:
    """Opens the DTED folder with the same reader line of sight uses and
    reports how many tiles it can read; zero readable tiles is a failure."""
    label = "DTED terrain"
    try:
        from fgcore.los.dted import TerrainLibrary

        library = TerrainLibrary([folder])
    except Exception as exc:
        return [(label, False, f"{type(exc).__name__}: {exc}")]
    count, skipped = len(library.tiles), len(library.skipped)
    library.close()
    if count == 0:
        return [(label, False, f"no readable DTED tile under {folder}")]
    detail = f"{count} tiles in {folder}" + (f", {skipped} unreadable" if skipped else "")
    return [(label, True, detail)]


def check_viewer3d(app_dir) -> list:
    """Runs the 3D viewer's own self-test (fc3d.exe --selftest) in the
    FlightCore folder. It renders the terrain, imagery and a test scene
    off screen and exits 0 only if every part works. The PNG and the log
    go to a temporary folder that is deleted afterwards. Passes on exit 0
    and reports the viewer's SELFTEST_OK line; otherwise reports the
    exit code and the viewer's last output line."""
    label = "3D viewer"
    exe = Path(app_dir) / "viewer3d" / "bin" / "fc3d.exe"
    if not exe.is_file():
        return [(label, False, f"{exe} is missing")]
    with tempfile.TemporaryDirectory(prefix="fc3d-selfcheck-", ignore_cleanup_errors=True) as tmp:
        cmd = [str(exe), "--selftest", str(Path(tmp) / "selftest.png"), "--data-root", str(app_dir),
               "--log", str(Path(tmp) / "selftest.log")]
        try:
            done = subprocess.run(cmd, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=VIEWER_SELFTEST_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return [(label, False, f"{type(exc).__name__}: {exc}")]
    lines = [line for line in (done.stdout or "").splitlines() if line.strip()]
    last = lines[-1] if lines else "(no output)"
    if done.returncode != 0:
        return [(label, False, f"exit {done.returncode}: {last}")]
    return [(label, True, last)]


def check_terrain_import(app_dir) -> list:
    """Proves the viewer's terrain converter (fc3d.exe --terrain-job) works in this installation: writes a
    0.05 degree height file (180 x 180 posts, a sloping plane) in a temporary folder, then runs three jobs
    through the same job runner the Import Terrain dialog uses (fgcore.los.terrain_import.run_job): an
    "inspect" job (the file must not be refused), a "convert" job (its output must read back within 0.5 m)
    and a "grid" job of 200 scattered points (its centre must read back within 0.5 m of the plane). The grid
    job triangulates with qhull, so it also proves qhull is bundled. Passes only when all three report ok."""
    label = "Terrain import"
    exe = Path(app_dir) / "viewer3d" / "bin" / "fc3d.exe"
    if not exe.is_file():
        return [(label, False, f"{exe} is missing")]
    old_exe = os.environ.get("FC3D_EXE")
    os.environ["FC3D_EXE"] = str(exe)  # run_job starts this program, not whichever the Python code finds first
    try:
        import numpy as np

        from fgcore.los import terrain_import as ti
        from fgcore.los.height_raster import HeightRaster, write_height_raster

        west, north, step, n = 77.5, 13.25, 1.0 / 3600.0, 180

        def plane(lat, lon):
            """The test surface: 100 m at the corner, rising 1000 m per degree east and 500 m per degree north."""
            return 100.0 + 1000.0 * (lon - west) + 500.0 * (lat - 13.2)

        lats = north - np.arange(n) * step
        lons = west + np.arange(n) * step
        with tempfile.TemporaryDirectory(prefix="fc3d-terrain-selfcheck-", ignore_cleanup_errors=True) as tmp_name:
            tmp = Path(tmp_name)
            src = tmp / "src.flt"
            write_height_raster(src, plane(lats[:, None], lons[None, :]), west, north, step)
            entry = ti.inspect_files([src], tmp / "w1")[0]
            if entry.get("refused"):
                return [(label, False, f"inspect job refused the test file: {entry['refused']}")]
            out = tmp / "out.flt"
            result = ti.run_job({"action": "convert", "files": [{"src": str(src), "dst": str(out)}],
                                 "unit": "m", "offset_m": 0.0}, tmp / "w2")
            if not result.get("ok"):
                return [(label, False, f"convert job failed: {result.get('error', 'no details')}")]
            sample_lats, sample_lons = lats[10:170:20], lons[10:170:20]
            raster = HeightRaster(out)
            try:
                got = raster.heights_m(sample_lats, sample_lons)
            finally:
                raster.close()
            err = float(np.nanmax(np.abs(got - plane(sample_lats, sample_lons))))
            if not np.isfinite(got).all() or err > 0.5:
                return [(label, False, f"converted file differs by {err:.2f} m (limit 0.5)")]
            rng = np.random.default_rng(7)
            xs, ys = west + rng.random(200) * 0.05, 13.2 + rng.random(200) * 0.05
            np.column_stack([xs, ys, plane(ys, xs)]).astype("<f8").tofile(tmp / "points.bin")
            grid = tmp / "grid.flt"
            result = ti.run_job({"action": "grid", "points": str(tmp / "points.bin"), "count": 200, "west": west,
                                 "north": north, "step": 0.001, "cols": 51, "rows": 51, "dst": str(grid)}, tmp / "w3")
            if not result.get("ok"):
                return [(label, False, f"grid job failed (qhull missing?): {result.get('error', 'no details')}")]
            raster = HeightRaster(grid)
            try:
                centre = raster.heights_m([13.225], [77.525])[0]
            finally:
                raster.close()
            if not np.isfinite(centre) or abs(centre - plane(13.225, 77.525)) > 0.5:
                return [(label, False, f"gridded centre {centre} m, expected {plane(13.225, 77.525):.2f} m")]
    except Exception as exc:
        return [(label, False, f"{type(exc).__name__}: {exc}")]
    finally:
        if old_exe is None:
            os.environ.pop("FC3D_EXE", None)
        else:
            os.environ["FC3D_EXE"] = old_exe
    return [(label, True, f"inspect, convert (max error {err:.3f} m) and 200-point grid jobs ok")]


def check_flightgear(store) -> list:
    """FlightGear's program, data folder (FG_ROOT) and scenery folder as
    FlightCore's launcher will use them: the saved setting, or the bundled
    FlightGear when nothing is saved (AppSettingsStore's fallback)."""
    hint = "install the FlightGear component, or set the path in FlightCore's FlightGear launcher"
    checks = (
        ("FlightGear program", store.get_fgfs_exe_path(), Path.is_file),
        ("FlightGear data (FG_ROOT)", store.get_fg_root_path(), Path.is_dir),
        ("FlightGear scenery (TerraSync)", store.get_terrasync_dir_path(), Path.is_dir),
    )
    results = []
    for label, value, exists in checks:
        if not value:
            results.append((label, False, f"not set and not bundled: {hint}"))
        elif not exists(Path(value)):
            results.append((label, False, f"{value} does not exist: {hint}"))
        else:
            results.append((label, True, value))
    return results


def check_writable(folder) -> list:
    """Creates and deletes one temporary file in folder; FlightCore keeps
    its database there, so the folder must be writable."""
    label = "Install folder writable"
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix="selfcheck-"):
            pass
    except OSError as exc:
        return [(label, False, f"{folder}: {exc}")]
    return [(label, True, str(folder))]


def run_all(app_dir=APP_DIR) -> list:
    """Runs every check against a FlightCore folder and returns the results
    in the order they are printed."""
    app_dir = Path(app_dir)
    results = check_imports(LIBRARIES) + check_libvlc()
    results += check_tile_folders(app_dir / "fgcore" / "data")
    results += check_dted(app_dir / "terrain_data" / "dted")
    results += check_viewer3d(app_dir)
    results += check_terrain_import(app_dir)
    try:
        from fgcore.settings_store import AppSettingsStore

        results += check_flightgear(AppSettingsStore(app_dir / "flightgear_logs.sqlite3"))
    except Exception as exc:
        results.append(("FlightGear settings", False, f"{type(exc).__name__}: {exc}"))
    results += check_writable(app_dir)
    return results


def main() -> int:
    """Prints every result as an aligned OK/FAIL line, then the verdict,
    and returns the process exit code (0 only if everything passed)."""
    results = run_all()
    width = max(len(label) for label, _, _ in results)
    for label, ok, detail in results:
        print(f"{'OK  ' if ok else 'FAIL'}  {label:<{width}}  {detail}")
    failed = sum(1 for _, ok, _ in results if not ok)
    print("SELFCHECK_OK" if failed == 0 else f"SELFCHECK_FAILED ({failed} of {len(results)} checks)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
