"""Terrain import logic (E2 spec 5.2 to 5.4), with no Qt: runs the `fc3d --terrain-job` converter, checks the
height reference and turns picked files (or text points) into one import folder for TerrainEditController.

How an import goes:
  1. inspect_files(...) asks the converter what each file is (format, area, spacing, unit, height range,
     a few sample heights, or why it is refused). The converter is a separate process, so a damaged file can
     never crash FlightCore; a converter that dies leaves no result file, which is reported as a failure.
  2. The dialog shows that, and reference_check(...) compares the sample heights with the terrain already
     loaded: a median far from zero suggests the file's heights are measured from the ellipsoid, not from
     mean sea level. The suggestion is only ever offered to the user, never applied on its own.
  3. finish_import(...) converts every file (or grids the text points) into <terrain_user>/imports/.tmp-<id>/
     as Float32 EHdr files 0.flt, 1.flt ... in WGS84 metres above sea level, with the unit and offset
     applied, then renames that folder to imports/<id>. A failure or a cancel removes the temporary folder, so
     imports/ never holds half an import. Source files are only read.

Text points: a file that is already a full regular grid is written as a raster as it is; scattered points are
interpolated by the converter's `grid` action at 0.7 x the median nearest-neighbour spacing of a 2,000-point
sample (never finer than 1/10800 degree), and every post whose 3 x 3 neighbourhood of 3-post cells holds no
point is made void. Projected points (easting/northing) are gridded in their own coordinates and then given
to the converter's `convert` action with the coordinate system, which moves them to lat/lon."""

import json
import math
import os
import queue
import re
import shutil
import subprocess
import threading
from pathlib import Path

import numpy as np

from fgcore.los.height_raster import VOID, HeightRaster, write_height_raster
from fgcore.los.terrain_edits import new_edit_id
from fgcore.los.terrain_text import regular_grid

FLOOR_STEP_DEG = 1.0 / 10800.0  # no import is kept finer than this (the edit grid's post spacing)
SUGGEST_ABOVE_M = 30.0  # |median height difference| beyond this suggests an offset (spec 5.3)
MAX_POSTS = 300_000_000  # largest grid a text import may produce (about 1.2 GB of float32)
_MIN_PROJECTED_STEP = FLOOR_STEP_DEG * 111_320.0  # the same floor in metres, for easting/northing points


class ConverterMissing(RuntimeError):
    """The fc3d converter program is not installed."""


class ImportCancelled(RuntimeError):
    """The user cancelled the import; nothing is left behind."""


def converter_path() -> Path | None:
    """The converter program: the FC3D_EXE environment variable, else the 3D viewer's VIEWER_EXE, whichever
    exists as a file; None when neither does."""
    from fgcore.view3d import controller  # read at call time so a patched VIEWER_EXE is honoured

    for candidate in (os.environ.get("FC3D_EXE"), controller.VIEWER_EXE):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def run_job(job: dict, work: Path, progress=None, cancelled=lambda: False) -> dict:
    """Runs one converter job. Writes work/job.json (with a "result" path added), starts `fc3d --terrain-job`
    without a window, passes each `PROGRESS <0..1> <text>` line of its output to progress(fraction, text), and
    polls cancelled() about ten times a second: when it turns True the process is killed (by its own PID) and
    ImportCancelled is raised. Returns the parsed result. A missing or unreadable result file, or an exit
    code other than 0, raises RuntimeError with the converter's own error text when it left one.
    ConverterMissing when the program is not there."""
    exe = converter_path()
    if exe is None:
        raise ConverterMissing("the terrain converter (fc3d.exe) was not found")
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    result_path = work / "result.json"
    result_path.unlink(missing_ok=True)
    job = dict(job, result=str(result_path))
    job_path = work / "job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen([str(exe), "--terrain-job", str(job_path)], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True, errors="replace",
                            creationflags=flags)
    lines: queue.Queue = queue.Queue()

    def pump():
        """Moves the converter's output lines to the queue (None marks the end of output)."""
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    finished = False
    try:
        while not finished:
            if cancelled():
                raise ImportCancelled("import cancelled")
            try:
                line = lines.get(timeout=0.1)
            except queue.Empty:
                continue
            if line is None:
                finished = True
            elif line.startswith("PROGRESS ") and progress is not None:
                parts = line.split(None, 2)
                try:
                    progress(float(parts[1]), parts[2].strip() if len(parts) > 2 else "")
                except (ValueError, IndexError):
                    pass
            if cancelled():  # also checked right after a line, so a flag set by progress() acts at once
                raise ImportCancelled("import cancelled")
    except BaseException:
        proc.kill()
        raise
    finally:
        reader.join(timeout=2)
        try:
            code = proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            code = proc.wait()
        proc.stdout.close()
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError(f"the terrain converter stopped without a result (exit code {code})") from None
    if code != 0:
        raise RuntimeError(f"the terrain converter failed (exit code {code}): {result.get('error', 'no details')}")
    return result


def inspect_files(paths, work, progress=None, cancelled=lambda: False) -> list[dict]:
    """One inspect entry per file, in order: file, format, cols, rows, west/south/east/north, step_x, step_y
    (degrees), srs, geographic, unit ("m", "ft" or ""), vertical ("msl", "ellipsoid" or ""), min, max,
    samples ([lat, lon, height] triples) and refused (None or the reason). The result's top-level ok is false
    when any file is refused, but every file is still listed, so only each entry's own `refused` is read."""
    files = [str(Path(p).resolve()) for p in paths]
    result = run_job({"action": "inspect", "files": files, "samples": 2000}, work, progress, cancelled)
    if "files" not in result or len(result["files"]) != len(files):
        raise RuntimeError(f"the terrain converter gave no file list: {result.get('error', 'no details')}")
    return result["files"]


def normalize_srs(text: str | None) -> str | None:
    """The coordinate system the converter takes: "43N" / "43 s" (a UTM zone) becomes EPSG:32643 / EPSG:32743;
    anything else (EPSG:xxxx, WKT, a PROJ string) passes through; blank gives None. ValueError for a UTM
    zone outside 1 to 60."""
    text = (text or "").strip()
    if not text:
        return None
    match = re.fullmatch(r"(\d{1,2})\s*([NnSs])", text)
    if match:
        zone = int(match.group(1))
        if not 1 <= zone <= 60:
            raise ValueError(f"UTM zone {zone} does not exist (1 to 60)")
        return f"EPSG:{(32600 if match.group(2) in 'Nn' else 32700) + zone}"
    return text


def reference_check(samples, terrain) -> tuple[float | None, float | None]:
    """Compares sample heights with the terrain already loaded (only where it has data). samples: [lat, lon, height in metres] rows.
    Returns (median of sample height - terrain height over the samples the terrain covers, suggested offset =
    minus that median rounded to 0.1 m) when the median's size is over 30 m (spec 5.3), else (median, None);
    (None, None) when the terrain covers none of them. A suggestion is never applied on its own."""
    pts = np.asarray(samples, dtype=np.float64).reshape(-1, 3)
    if pts.size == 0 or terrain is None:
        return None, None
    base = np.asarray(terrain.heights_m(pts[:, 0], pts[:, 1]), dtype=np.float64)
    # The library answers sea level (0) where it has no data, so coverage is asked point by point.
    covered = np.array([terrain.has_coverage(float(la), float(lo)) for la, lo in pts[:, :2]], dtype=bool)
    diff = np.where(covered, pts[:, 2] - base, np.nan)
    diff = diff[np.isfinite(diff)]
    if diff.size == 0:
        return None, None
    median = float(np.median(diff))
    return median, (round(-median, 1) if abs(median) > SUGGEST_ABOVE_M else None)


def reference_for(entries, unit: str, terrain) -> tuple[float | None, float | None]:
    """reference_check over every usable entry's sample heights (converted from `unit` to metres)."""
    scale = 0.3048 if unit == "ft" else 1.0
    rows = [[s[0], s[1], s[2] * scale] for e in entries if not e.get("refused") for s in e.get("samples", [])]
    return reference_check(rows, terrain)


def _output_posts(entry: dict) -> int:
    """How many posts the converter writes for one inspected file: its bounds at the source spacing, never
    finer than 1/10800 degree (the size of the area when the file was refused before bounds were known)."""
    if all(k in entry for k in ("west", "east", "south", "north", "step_x", "step_y")):
        cols = (entry["east"] - entry["west"]) / max(entry["step_x"], FLOOR_STEP_DEG)
        rows = (entry["north"] - entry["south"]) / max(entry["step_y"], FLOOR_STEP_DEG)
        return max(1, math.ceil(cols)) * max(1, math.ceil(rows))
    return int(entry.get("cols", 1)) * int(entry.get("rows", 1))


def needed_bytes(entries) -> int:
    """Disk space the import needs: cols x rows x 4 bytes per file at the output spacing, plus 10%."""
    return int(sum(_output_posts(e) * 4 for e in entries) * 1.1)


def _check_space(folder: Path, need: int) -> None:
    """OSError naming both numbers when the disk holding `folder` has less than `need` bytes free. The nearest
    existing folder is asked, so nothing has to be created first."""
    probe = Path(folder)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    if free < need:
        raise OSError(f"Not enough free disk space for this import: it needs about {need / 1e6:.0f} MB "
                      f"and only {free / 1e6:.0f} MB is free.")


def _scale_in_place(flt: Path, rows: int, cols: int, scale: float, offset: float) -> None:
    """Rewrites every non-void post of a Float32 file as h x scale + offset, 256 rows at a time."""
    if scale == 1.0 and offset == 0.0:
        return
    data = np.memmap(flt, dtype="<f4", mode="r+", shape=(rows, cols))
    for r in range(0, rows, 256):
        block = data[r:r + 256]
        block[...] = np.where(block == VOID, block, block * scale + offset)
    data.flush()
    del data


def _void_far_from_points(flt: Path, rows: int, cols: int, xs, ys, west: float, north: float, step: float) -> None:
    """Voids every post whose 3 x 3 neighbourhood of 3-post cells holds no point (spec 5.1: voids where no
    points are nearby). Counts the points per cell with bincount, widens the occupied cells by one in every
    direction, and clears the posts of the cells left empty, three rows at a time."""
    ncx, ncy = (cols + 2) // 3, (rows + 2) // 3
    ci = np.clip(np.rint((xs - west) / step).astype(np.int64), 0, cols - 1) // 3
    ri = np.clip(np.rint((north - ys) / step).astype(np.int64), 0, rows - 1) // 3
    occupied = (np.bincount(ri * ncx + ci, minlength=ncx * ncy) > 0).reshape(ncy, ncx)
    padded = np.pad(occupied, 1)
    near = np.zeros_like(occupied)
    for dy in range(3):
        for dx in range(3):
            near |= padded[dy:dy + ncy, dx:dx + ncx]
    data = np.memmap(flt, dtype="<f4", mode="r+", shape=(rows, cols))
    for r in range(ncy):
        keep = np.repeat(near[r], 3)[:cols]
        if not keep.all():
            data[3 * r:3 * r + 3, ~keep] = VOID
    data.flush()
    del data


def _scatter_step(xs, ys, floor: float) -> float:
    """Grid spacing for scattered points: 0.7 x the median nearest-neighbour distance of a 2,000-point random
    sample, but never finer than `floor`."""
    n = xs.size
    pick = np.random.default_rng(0).choice(n, size=min(n, 2000), replace=False)
    px, py = xs[pick], ys[pick]
    if px.size < 2:
        return floor
    d = np.hypot(px[:, None] - px[None, :], py[:, None] - py[None, :])
    np.fill_diagonal(d, np.inf)
    return max(floor, 0.7 * float(np.median(d.min(axis=1))))


def _scaled(progress, lo: float, hi: float):
    """A progress callback mapping the converter's 0..1 onto lo..hi of the whole import."""
    if progress is None:
        return None
    return lambda f, text: progress(lo + (hi - lo) * f, text)


def _grid_text_points(text_points, projected: bool, work: Path, progress, cancelled):
    """Writes the text points as work/grid.flt (unscaled heights, the points' own coordinates) and returns
    (rows, cols). A full regular grid is written directly; scattered points go through the `grid` job and
    are then voided away from points."""
    xs, ys, hs = (np.asarray(a, dtype=np.float64) for a in text_points)
    regular = regular_grid(xs, ys, hs)
    flt = work / "grid.flt"
    if regular is not None:
        grid, west, north, step = regular
        write_height_raster(flt, grid, west, north, step)
        return grid.shape
    floor = _MIN_PROJECTED_STEP if projected else FLOOR_STEP_DEG
    step = _scatter_step(xs, ys, floor)
    west, east, south, north = xs.min(), xs.max(), ys.min(), ys.max()
    cols, rows = int(math.ceil((east - west) / step)) + 1, int(math.ceil((north - south) / step)) + 1
    if cols * rows > MAX_POSTS:
        raise ValueError(f"the points cover too large an area ({cols} x {rows} posts at {step:g} spacing)")
    work.mkdir(parents=True, exist_ok=True)
    np.column_stack([xs, ys, hs]).astype("<f8").tofile(work / "points.bin")
    result = run_job({"action": "grid", "points": str(work / "points.bin"), "count": int(xs.size),
                      "west": float(west), "north": float(north), "step": float(step), "cols": cols,
                      "rows": rows, "dst": str(flt)}, work, _scaled(progress, 0.0, 0.7), cancelled)
    if not result.get("ok"):
        raise RuntimeError(f"gridding the points failed: {result.get('error', 'no details')}")
    _void_far_from_points(flt, rows, cols, xs, ys, float(west), float(north), float(step))
    return rows, cols


def _text_grid_size(text_points, projected: bool) -> int:
    """How many posts gridding the text points will make (for the disk check); 0 for a regular grid is not
    special: its size is read off the points."""
    xs, ys, hs = (np.asarray(a, dtype=np.float64) for a in text_points)
    regular = regular_grid(xs, ys, hs)
    if regular is not None:
        return regular[0].size
    step = _scatter_step(xs, ys, _MIN_PROJECTED_STEP if projected else FLOOR_STEP_DEG)
    return (int(math.ceil((xs.max() - xs.min()) / step)) + 1) * (int(math.ceil((ys.max() - ys.min()) / step)) + 1)


def finish_import(user_folder: Path, name: str, entries: list[dict], unit: str, offset_m: float,
                  srs: str | None, text_points=None, progress=None, cancelled=lambda: False) -> dict:
    """Builds the import and returns its entry for TerrainEditController.add_import.
    entries: inspect entries of the files to import (a file refused only for "no coordinate system" is fine
    when srs is given; any other refusal is a ValueError). text_points: (xs, ys, heights) instead of files;
    with srs they are projected (easting/northing). unit: "m" or "ft"; offset_m: metres added after the unit.
    Checks free disk space first (OSError naming both numbers), converts into imports/.tmp-<id>/, validates
    each output file, then renames the folder to imports/<id>. Any failure or cancel removes the temporary
    folder and re-raises; ImportCancelled for a cancel."""
    user_folder = Path(user_folder)
    imports = user_folder / "imports"
    scale = 0.3048 if unit == "ft" else 1.0
    srs = normalize_srs(srs)
    if text_points is None:
        for entry in entries:
            if entry.get("refused") and not (entry["refused"] == "no coordinate system"
                                             and (entry.get("looks_geographic") or srs)):
                raise ValueError(f"{Path(entry['file']).name}: {entry['refused']}")
        need = needed_bytes(entries)
    else:
        need = int(_text_grid_size(text_points, srs is not None) * 4 * 1.1 * (2 if srs else 1))
    _check_space(user_folder, need)
    sources = [str(e["file"]) for e in entries]  # the originals, kept in the entry for the Terrain Status list
    import_id = new_edit_id()
    tmp = imports / f".tmp-{import_id}"
    work = tmp / "_work"
    try:
        work.mkdir(parents=True)
        files = []
        if text_points is not None:
            rows, cols = _grid_text_points(text_points, srs is not None, work, progress, cancelled)
            if cancelled():
                raise ImportCancelled("import cancelled")
            if srs:
                result = run_job({"action": "convert", "files": [{"src": str(work / "grid.flt"),
                                                                   "dst": str(tmp / "0.flt")}],
                                  "unit": unit, "offset_m": offset_m, "srs": srs}, work,
                                 _scaled(progress, 0.7, 1.0), cancelled)
                _require_ok(result)
            else:
                _scale_in_place(work / "grid.flt", rows, cols, scale, offset_m)
                for suffix in (".flt", ".hdr", ".prj"):
                    os.replace(work / f"grid{suffix}", tmp / f"0{suffix}")
            files = ["0.flt"]
        else:
            # The converter applies a job's srs to EVERY file in it, so files are converted in groups by the
            # coordinate system each needs: none for a file with its own, EPSG:4326 for a file with none whose
            # numbers fit lat/lon (spec 5.3), the typed one for a file with none that does not fit.
            groups: dict = {}
            for i, e in enumerate(entries):
                if e.get("refused") == "no coordinate system":
                    group_srs = "EPSG:4326" if e.get("looks_geographic") else srs
                else:
                    group_srs = None
                groups.setdefault(group_srs, []).append(i)
            done = 0
            for group_srs, indexes in groups.items():
                jobs = [{"src": str(Path(entries[i]["file"]).resolve()), "dst": str(tmp / f"{i}.flt")}
                        for i in indexes]
                job = {"action": "convert", "files": jobs, "unit": unit, "offset_m": offset_m}
                if group_srs:
                    job["srs"] = group_srs
                span = len(indexes) / len(entries)
                _require_ok(run_job(job, work, _scaled(progress, done, done + span), cancelled))
                done += span
            files = [f"{i}.flt" for i in range(len(entries))]
        for f in files:  # every output must open as a height raster before it is kept
            HeightRaster(tmp / f).close()
        shutil.rmtree(work, ignore_errors=True)
        os.replace(tmp, imports / import_id)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return {"id": import_id, "name": name[:100] or "Imported terrain", "enabled": True, "files": files,
            "sources": sources, "unit": unit, "offset_m": float(offset_m)}


def _require_ok(result: dict) -> None:
    """RuntimeError carrying the converter's error text when a job result says it failed."""
    if not result.get("ok"):
        refused = result.get("refused") or []
        detail = "; ".join(f"{Path(r['file']).name}: {r['reason']}" for r in refused) or result.get("error", "")
        raise RuntimeError(f"the terrain converter could not convert the file: {detail or 'no details'}")
