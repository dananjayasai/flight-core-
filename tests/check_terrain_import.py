"""Checks E2 terrain import (spec 5): the text reader, the converter-backed import of every GDAL format on the
allow-list, unit and offset, the missing coordinate system, the five refusals, the height-reference check,
cancel and leftovers, the free-space check, the 3601 x 3601 timing (target 10 s) and the import dialog.
Prints TERRAIN_IMPORT_OK. Needs the main checkout's DTED (see main_checkout_dted) and, for the converter
parts, fc3d.exe (FC3D_EXE, else viewer3d/bin/fc3d.exe); without it only the text, reference and dialog parts
run and the converter parts are skipped."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import numpy as np

from fgcore.los import terrain_import as ti
from fgcore.los import terrain_text as tt
from fgcore.los.dted import TerrainLibrary
from fgcore.los.height_raster import HeightRaster, write_height_raster
from fgcore.los.layered_terrain import LayeredTerrain
from fgcore.los.terrain_store import validate_import

exe = Path(os.environ.get("FC3D_EXE") or REPO / "viewer3d" / "bin" / "fc3d.exe")
HAVE_CONVERTER = exe.is_file()
if HAVE_CONVERTER:
    os.environ["FC3D_EXE"] = str(exe)
STEP = 1.0 / 3600.0
TIMING_TARGET_S = 10.0


def main_checkout_dted() -> Path:
    """terrain_data/dted of the main checkout (a worktree has none: the folder is git-ignored)."""
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


def raises(exc, fn, *args, text=None, **kwargs):
    """Calls fn and asserts it raises exc (whose message contains text, when given); returns the exception."""
    try:
        fn(*args, **kwargs)
    except exc as error:
        assert text is None or text in str(error), f"{text!r} not in {error}"
        return error
    raise AssertionError(f"{fn.__name__} did not raise {exc.__name__}")


# --- text ----------------------------------------------------------------------------------------------------

def check_text(tmp: Path) -> None:
    """sniff_text, read_points and regular_grid on the files the brief lists."""
    lat = 13.20 + 0.01 * np.arange(20)
    lon = 77.50 + 0.01 * np.arange(20)
    heights = np.arange(400, dtype=float).reshape(20, 20) + 100
    lines = ["latitude,longitude,elevation"]
    for r in range(20):
        for c in range(20):
            lines.append(f"{float(lat[19 - r])!r},{float(lon[c])!r},{float(heights[r, c])!r}")
    csv = tmp / "regular.csv"
    csv.write_text("\n".join(lines), encoding="utf-8")
    table = tt.sniff_text(csv)
    assert table.header == ["latitude", "longitude", "elevation"] and table.delimiter == ","
    assert table.guess == {"lat": 0, "lon": 1, "height": 2} and not table.projected and len(table.rows) == 20
    xs, ys, hs = tt.read_points(csv, table, table.guess)
    assert xs.size == 400
    grid = tt.regular_grid(xs, ys, hs)
    assert grid is not None
    got, west, north, step = grid
    assert np.array_equal(got, heights[::-1][::-1]) or np.allclose(got, heights), "grid rows north to south"
    assert abs(west - 77.5) < 1e-9 and abs(north - lat[-1]) < 1e-9 and abs(step - 0.01) < 1e-9

    rng = np.random.default_rng(3)
    scattered = tmp / "scattered.xyz"
    scattered.write_text("\n".join(f"{77.5 + rng.random():.6f} {13.2 + rng.random():.6f} {rng.random() * 100:.2f}"
                                   for _ in range(500)), encoding="utf-8")
    table = tt.sniff_text(scattered)
    assert table.header is None and table.guess == {} and table.delimiter is None
    xs, ys, hs = tt.read_points(scattered, table, {"lon": 0, "lat": 1, "height": 2})
    assert xs.size == 500 and tt.regular_grid(xs, ys, hs) is None

    xy = tmp / "xyz.csv"
    xy.write_text("x,y,z\n500000,100,5\n500010,100,6\n", encoding="utf-8")
    table = tt.sniff_text(xy)
    assert table.projected and table.guess == {"lat": 1, "lon": 0, "height": 2}, table
    tsv = tmp / "t.tsv"
    tsv.write_text("Lat\tLon\tAlt\n1\t2\t3\n", encoding="utf-8")
    assert tt.sniff_text(tsv).delimiter == "\t" and tt.sniff_text(tsv).guess == {"lat": 0, "lon": 1, "height": 2}

    bad = tmp / "bad.xyz"
    bad.write_text("\n".join("1 2 3" if i != 6 else "1 2 abc" for i in range(10)), encoding="utf-8")
    table = tt.sniff_text(bad)
    raises(ValueError, tt.read_points, bad, table, {"lon": 0, "lat": 1, "height": 2}, text="row 7")
    short = tmp / "short.xyz"
    short.write_text("1 2 3\n4 5\n", encoding="utf-8")
    raises(ValueError, tt.read_points, short, tt.sniff_text(short), {"lon": 0, "lat": 1, "height": 2}, text="row 2")

    many = tmp / "many.xyz"
    many.write_text("\n".join("1 2 3" for _ in range(1001)), encoding="utf-8")
    with mock.patch.object(tt, "MAX_POINTS", 1000):
        raises(ValueError, tt.read_points, many, tt.sniff_text(many), {"lon": 0, "lat": 1, "height": 2},
               text="5,000,000")
        many.write_text("\n".join("1 2 3" for _ in range(1000)), encoding="utf-8")
        assert tt.read_points(many, tt.sniff_text(many), {"lon": 0, "lat": 1, "height": 2})[0].size == 1000
    print("text ok")


# --- height reference ----------------------------------------------------------------------------------------

def check_reference(base) -> None:
    """reference_check: 88 m above the base suggests -88; 3 m above suggests nothing; no cover gives Nones."""
    lats = np.array([13.31, 13.42, 13.53, 13.64, 13.75])
    lons = np.array([77.31, 77.42, 77.53, 77.64, 77.75])
    ground = base.heights_m(lats, lons)
    assert np.isfinite(ground).all()
    median, suggested = ti.reference_check(np.column_stack([lats, lons, ground + 88]), base)
    assert abs(median - 88) < 0.01 and suggested == -88.0, (median, suggested)
    median, suggested = ti.reference_check(np.column_stack([lats, lons, ground + 3]), base)
    assert abs(median - 3) < 0.01 and suggested is None
    assert ti.reference_check([[60.0, 10.0, 5.0]], base) == (None, None)
    assert ti.reference_check([], base) == (None, None)
    assert ti.normalize_srs("43N") == "EPSG:32643" and ti.normalize_srs(" 7s ") == "EPSG:32707"
    assert ti.normalize_srs("EPSG:4326") == "EPSG:4326" and ti.normalize_srs("  ") is None
    raises(ValueError, ti.normalize_srs, "61N")
    print("reference ok")


# --- converter fixtures --------------------------------------------------------------------------------------

def make_source(base, tmp: Path):
    """0.05 degrees at 1 arc-second near 13.2, 77.5: the DTED height + 2 m, with a void square. Returns
    (path of the EHdr .flt, heights array, west, north)."""
    n = 180
    west, north = 77.5, 13.25
    lats = north - np.arange(n) * STEP
    lons = west + np.arange(n) * STEP
    heights = base.grid_heights(lats, lons) + 2.0
    heights[60:90, 60:90] = np.nan
    path = tmp / "src.flt"
    write_height_raster(path, heights, west, north, STEP)
    return path, heights, west, north


def translate(src: Path, dst: Path, fmt: str, work: Path) -> Path:
    """Makes dst from the EHdr src in GDAL format fmt with the converter's test-only translate action."""
    result = ti.run_job({"action": "translate", "src": str(src), "dst": str(dst), "format": fmt}, work)
    assert result["ok"], result
    return dst


def three_band_file(path: Path) -> None:
    """A georeferenced 3-band EHdr file (no clear height band)."""
    rows, cols = 10, 10
    path.with_suffix(".hdr").write_text(
        f"BYTEORDER I\nLAYOUT BIL\nNROWS {rows}\nNCOLS {cols}\nNBANDS 3\nNBITS 32\nPIXELTYPE FLOAT\n"
        f"BANDROWBYTES {cols * 4}\nTOTALROWBYTES {cols * 12}\nULXMAP 77.5\nULYMAP 13.25\nXDIM 0.001\nYDIM 0.001\n")
    path.with_suffix(".prj").write_text(
        'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
        'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')
    np.full((rows, 3, cols), 100.0, dtype="<f4").tofile(path)


def entry_for(path, work: Path) -> dict:
    """The inspect entry of one file."""
    return ti.inspect_files([path], work)[0]


def import_one(path, tmp: Path, name="t", unit="m", offset=0.0, srs=None):
    """Inspects and imports one file into a fresh user folder; returns (entry, user folder, rasters)."""
    user = Path(tempfile.mkdtemp(dir=tmp))
    inspected = entry_for(path, user / "w")
    entry = ti.finish_import(user, name, [inspected], unit, offset, srs)
    assert validate_import(entry, "import") == [], entry
    rasters = [HeightRaster(user / "imports" / entry["id"] / f) for f in entry["files"]]
    return entry, user, rasters


def sample_posts(heights, west, north, count=50, seed=1):
    """(lats, lons, source heights) of `count` random non-void posts away from the edge."""
    rng = np.random.default_rng(seed)
    out = []
    while len(out) < count:
        r, c = int(rng.integers(5, heights.shape[0] - 5)), int(rng.integers(5, heights.shape[1] - 5))
        if np.isfinite(heights[r, c]):
            out.append((north - r * STEP, west + c * STEP, heights[r, c]))
    a = np.array(out)
    return a[:, 0], a[:, 1], a[:, 2]


# --- converter parts -----------------------------------------------------------------------------------------

def check_formats(base, tmp: Path) -> None:
    """Every format imports to within 0.5 m at 50 posts, keeps the void, and lets the base show through it."""
    src, heights, west, north = make_source(base, tmp)
    work = tmp / "tw"
    made = {
        "GTiff": translate(src, tmp / "a.tif", "GTiff", work),
        "HFA": translate(src, tmp / "a.img", "HFA", work),
        "AAIGrid": translate(src, tmp / "a.asc", "AAIGrid", work),
    }
    lats, lons, expected = sample_posts(heights, west, north)
    void_lat, void_lon = north - 75 * STEP, west + 75 * STEP
    for fmt, path in made.items():
        inspected = entry_for(path, tmp / "iw")
        assert inspected["refused"] is None and inspected["format"] == fmt, inspected
        entry, user, rasters = import_one(path, tmp, name=fmt)
        got = rasters[0].heights_m(lats, lons)
        err = float(np.nanmax(np.abs(got - expected)))
        assert np.isfinite(got).all() and err <= 0.5, (fmt, err)
        assert np.isnan(rasters[0].heights_m([void_lat], [void_lon])[0]), f"{fmt}: void stays NaN"
        layered = LayeredTerrain(base, [rasters], {})
        shown = layered.heights_m(np.array([void_lat]), np.array([void_lon]))[0]
        assert abs(shown - base.height_m(void_lat, void_lon)) < 1e-6, f"{fmt}: base shows through the void"
        assert abs(layered.heights_m(np.array([lats[0]]), np.array([lons[0]]))[0] - expected[0]) <= 0.5
        print(f"format {fmt}: max error {err:.3f} m")


def hgt_file(base, tmp: Path) -> Path:
    """N13E077.hgt: the DTED tile resampled to 3601 x 3601 posts, translated to SRTMHGT."""
    lats = 14.0 - np.arange(3601) / 3600.0
    lons = 77.0 + np.arange(3601) / 3600.0
    grid = base.grid_heights(lats, lons)
    flt = tmp / "tile.flt"
    write_height_raster(flt, grid, 77.0, 14.0, 1 / 3600.0)
    folder = tmp / "hgt"
    folder.mkdir()
    return translate(flt, folder / "N13E077.hgt", "SRTMHGT", tmp / "hw"), grid


def check_hgt_and_timing(base, tmp: Path) -> Path:
    """The 3601 x 3601 .hgt imports within 0.5 m (it is Int16, so heights are rounded) in at most 10 s."""
    hgt, grid = hgt_file(base, tmp)
    user = Path(tempfile.mkdtemp(dir=tmp))
    started = time.perf_counter()
    inspected = ti.inspect_files([hgt], user / "w")[0]
    assert inspected["refused"] is None and inspected["format"] == "SRTMHGT", inspected
    entry = ti.finish_import(user, "hgt", [inspected], "m", 0.0, None)
    seconds = time.perf_counter() - started
    print(f"import of a 3601 x 3601 file: {seconds:.1f} s (target {TIMING_TARGET_S:.0f} s)")
    assert seconds <= TIMING_TARGET_S, seconds
    raster = HeightRaster(user / "imports" / entry["id"] / entry["files"][0])
    rng = np.random.default_rng(5)
    rr, cc = rng.integers(20, 3580, 50), rng.integers(20, 3580, 50)
    got = raster.heights_m(14.0 - rr / 3600.0, 77.0 + cc / 3600.0)
    want = grid[rr, cc]
    ok = np.isfinite(want)
    assert np.nanmax(np.abs(got[ok] - want[ok])) <= 0.5001, np.nanmax(np.abs(got[ok] - want[ok]))
    raster.close()
    return hgt


def check_units_and_srs(base, tmp: Path) -> None:
    """Feet and an offset; a file with no coordinate system is refused until an SRS is given."""
    src, heights, west, north = make_source(base, tmp)
    tif = translate(src, tmp / "u.tif", "GTiff", tmp / "uw")
    entry, _, rasters = import_one(tif, tmp, unit="ft", offset=-10.0)
    lats, lons, expected = sample_posts(heights, west, north)
    err = float(np.nanmax(np.abs(rasters[0].heights_m(lats, lons) - (expected * 0.3048 - 10.0))))
    assert err <= 0.05, err
    assert entry["unit"] == "ft" and entry["offset_m"] == -10.0
    print(f"feet and offset: max error {err:.4f} m")

    asc = translate(src, tmp / "nosrs.asc", "AAIGrid", tmp / "nw")
    asc.with_suffix(".prj").unlink()  # AAIGrid keeps its coordinate system in the .prj: now it has none
    inspected = entry_for(asc, tmp / "nw2")
    assert inspected["refused"] == "no coordinate system" and inspected["looks_geographic"] is True, inspected
    assert abs(inspected["west"] - (west - STEP / 2)) < 1e-6 and abs(inspected["step_x"] - STEP) < 1e-9
    user = Path(tempfile.mkdtemp(dir=tmp))
    done = ti.finish_import(user, "n", [inspected], "m", 0.0, None)  # lat/lon numbers: WGS84 is assumed
    got = HeightRaster(user / "imports" / done["id"] / "0.flt").heights_m(lats, lons)
    assert np.nanmax(np.abs(got - expected)) <= 0.5
    # UTM numbers without a coordinate system do not fit lat/lon: a typed one is needed.
    utm = make_utm(tmp)
    utm_asc = translate(utm, tmp / "utm_nosrs.asc", "AAIGrid", tmp / "nw3")
    utm_asc.with_suffix(".prj").unlink()
    far = entry_for(utm_asc, tmp / "nw4")
    assert far["refused"] == "no coordinate system" and far["looks_geographic"] is False, far
    raises(ValueError, ti.finish_import, user, "n", [far], "m", 0.0, None, text="no coordinate system")
    done = ti.finish_import(user, "n", [far], "m", 0.0, "43N")
    assert abs(HeightRaster(user / "imports" / done["id"] / "0.flt").heights_m([0.0], [UTM_LON])[0] - 103.0) < 1.0
    print("missing coordinate system ok")


UTM_WKT = ('PROJCS["WGS_1984_UTM_Zone_43N",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",'
           '6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
           'PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],'
           'PARAMETER["Central_Meridian",75.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],'
           'UNIT["Meter",1.0]]')
UTM_LON = 75.0 + 300.0 / (0.9996 * 111319.49)  # 300 m east of UTM 43's central meridian, on the equator


def make_utm(tmp: Path) -> Path:
    """A 100 x 100 raster at 10 m in UTM 43N (E 499500-500500, N -500 to 500), height 100 + 0.01 x (E - 500000),
    with its own coordinate system in the .prj."""
    east = 499500.0 + 10.0 * np.arange(100)
    heights = np.tile(100.0 + 0.01 * (east - 500000.0), (100, 1))
    path = tmp / "utm.flt"
    write_height_raster(path, heights, 499500.0, 500.0, 10.0)
    path.with_suffix(".prj").write_text(UTM_WKT, encoding="ascii")
    return path


def check_mixed_batch(base, tmp: Path) -> None:
    """One import of a lat/lon file with no coordinate system and a UTM file that has one: each is converted
    with its own coordinate system, so both land where the source says (the job-level srs must not leak)."""
    src, heights, west, north = make_source(base, tmp)
    asc = translate(src, tmp / "mix.asc", "AAIGrid", tmp / "mw")
    asc.with_suffix(".prj").unlink()
    utm = make_utm(tmp)
    user = Path(tempfile.mkdtemp(dir=tmp))
    entries = ti.inspect_files([asc, utm], user / "w")
    assert entries[0]["refused"] == "no coordinate system" and entries[1]["refused"] is None, entries
    for typed in (None, "EPSG:4326"):  # the typed one must not reach the UTM file either
        done = ti.finish_import(user, "mix", entries, "m", 0.0, typed)
        folder = user / "imports" / done["id"]
        lats, lons, expected = sample_posts(heights, west, north)
        assert np.nanmax(np.abs(HeightRaster(folder / "0.flt").heights_m(lats, lons) - expected)) <= 0.5
        got = HeightRaster(folder / "1.flt").heights_m([0.0, 0.0], [UTM_LON, UTM_LON + 0.001])
        assert abs(got[0] - 103.0) < 1.0 and abs(got[1] - 103.0 - 0.001 * 111319 * 0.9996 * 0.01) < 1.0, got
    print("mixed batch ok")


def check_refusals(base, tmp: Path) -> dict:
    """Each of Task 5's five refusal reasons arrives through inspect_files; returns the files by reason."""
    src, heights, west, north = make_source(base, tmp)
    files = {}
    garbage = tmp / "garbage.tif"
    garbage.write_bytes(b"this is not a raster at all" * 20)
    files["not readable"] = garbage
    void_flt = tmp / "allvoid.flt"
    write_height_raster(void_flt, np.full((20, 20), np.nan), 77.5, 13.25, STEP)
    files["no heights"] = translate(void_flt, tmp / "allvoid.tif", "GTiff", tmp / "rw")
    files["more than one band without a clear height band"] = tmp / "bands.flt"
    three_band_file(files["more than one band without a clear height band"])
    asc = translate(src, tmp / "nosrs2.asc", "AAIGrid", tmp / "rw")
    asc.with_suffix(".prj").unlink()
    files["no coordinate system"] = asc
    high_flt = tmp / "high.flt"
    write_height_raster(high_flt, np.full((20, 20), 20000.0), 77.5, 13.25, STEP)
    files["heights outside -12000 to 9000 m"] = translate(high_flt, tmp / "high.tif", "GTiff", tmp / "rw")
    entries = ti.inspect_files(list(files.values()), tmp / "rw2")
    assert len(entries) == 5
    for (reason, _), entry in zip(files.items(), entries):
        assert entry["refused"] == reason, (reason, entry["refused"])
    print("five refusals ok")
    return files


def check_cancel_and_leftovers(base, tmp: Path, hgt: Path, files: dict) -> None:
    """Cancel, a failing file and a full disk all leave imports/ without a .tmp-* or a new folder."""
    user = Path(tempfile.mkdtemp(dir=tmp))
    inspected = ti.inspect_files([hgt], user / "w")[0]
    flag = [False]
    raises(ti.ImportCancelled, ti.finish_import, user, "c", [inspected], "m", 0.0, None,
           progress=lambda f, t: flag.__setitem__(0, True), cancelled=lambda: flag[0])
    assert list((user / "imports").iterdir()) == [], list((user / "imports").iterdir())
    bad = {"file": str(files["not readable"]), "refused": None}
    raises(RuntimeError, ti.finish_import, user, "b", [bad], "m", 0.0, None)
    assert list((user / "imports").iterdir()) == []
    refused = {"file": str(files["no heights"]), "refused": "no heights"}
    raises(ValueError, ti.finish_import, user, "r", [refused], "m", 0.0, None, text="no heights")

    fresh = Path(tempfile.mkdtemp(dir=tmp))
    assert ti.needed_bytes([inspected]) >= 3601 * 3601 * 4
    with mock.patch.object(ti.shutil, "disk_usage", return_value=SimpleNamespace(total=10, used=9, free=1)):
        error = raises(OSError, ti.finish_import, fresh, "d", [inspected], "m", 0.0, None, text="free")
    assert "MB" in str(error) and not (fresh / "imports").exists(), "nothing written before the space check"
    print("cancel and leftovers ok")


def check_text_import(tmp: Path) -> None:
    """Text points become imports: a regular grid directly, scattered points through the grid job (voids far
    from points), and projected points through convert."""
    lat = 13.20 + 0.001 * np.arange(20)
    lon = 77.50 + 0.001 * np.arange(20)
    LON, LAT = np.meshgrid(lon, lat)
    heights = 100 + 1000 * (LAT - 13.2)
    user = Path(tempfile.mkdtemp(dir=tmp))
    entry = ti.finish_import(user, "grid", [{"file": "g.csv", "refused": None}], "ft", 5.0, None,
                             text_points=(LON.ravel(), LAT.ravel(), heights.ravel()))
    raster = HeightRaster(user / "imports" / entry["id"] / "0.flt")
    got = raster.heights_m([13.2 + 0.005], [77.5 + 0.005])[0]
    assert abs(got - (105.0 * 0.3048 + 5.0)) < 0.01, got
    assert entry["sources"] == ["g.csv"] and validate_import(entry, "import") == []
    print("regular text grid ok")
    if not HAVE_CONVERTER:
        return
    rng = np.random.default_rng(9)
    xs = np.concatenate([77.5 + 0.01 * rng.random(500), [77.56, 77.56, 77.57]])
    ys = np.concatenate([13.2 + 0.01 * rng.random(500), [13.2, 13.21, 13.2]])
    hs = 100 + 1000 * (ys - 13.2)
    entry = ti.finish_import(user, "scatter", [], "m", 0.0, None, text_points=(xs, ys, hs))
    raster = HeightRaster(user / "imports" / entry["id"] / "0.flt")
    got = raster.heights_m([13.205], [77.505])[0]
    assert abs(got - 105.0) < 0.5, got
    assert np.isnan(raster.heights_m([13.205], [77.535])[0]), "the gap between the cluster and the far points is void"
    assert raster.lat_step >= 1 / 10800 - 1e-12
    far = raster.heights_m([13.195], [77.52])[0]
    assert np.isnan(far), "outside the points' hull stays void"
    print("scattered text grid ok")
    # Projected: UTM 43N has its central meridian at 75 E, so (E 500000, N 0) is exactly lon 75, lat 0.
    px = 499000 + 2000 * rng.random(400)
    py = -1000 + 2000 * rng.random(400)
    ph = 100 + 0.01 * (px - 500000)
    entry = ti.finish_import(user, "utm", [], "m", 0.0, "43N", text_points=(px, py, ph))
    raster = HeightRaster(user / "imports" / entry["id"] / "0.flt")
    lon_at = 75.0 + 300.0 / (0.9996 * 111319.49)  # 300 m east of the central meridian
    got = raster.heights_m([0.0], [lon_at])[0]
    assert abs(got - 103.0) < 1.0, got
    print("projected text ok")


# --- dialog --------------------------------------------------------------------------------------------------

def check_dialog(tmp: Path, tif: Path | None) -> None:
    """The dialog's rows, reference warning, coordinate-system field, column pickers and (with a converter)
    a real import through the worker thread."""
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication, QDialog

    from fgcore.gui.terrain_import_dialog import TerrainImportDialog

    app = QApplication.instance() or QApplication([])
    ok = {"file": "C:/x/a.tif", "format": "GTiff", "cols": 10, "rows": 10, "west": 77.5, "east": 77.55,
          "south": 13.2, "north": 13.25, "step_x": 0.001, "step_y": 0.001, "unit": "m", "vertical": "",
          "min": 10.0, "max": 20.0, "refused": None, "samples": []}
    bad = {"file": "C:/x/b.tif", "refused": "not readable", "format": ""}
    dialog = TerrainImportDialog([ok, bad], (88.0, -88.0), None)
    assert dialog.table.rowCount() == 2 and dialog.name_edit.text() == "a"
    assert "13.20–13.25° N, 77.50–77.55° E" in dialog.table.item(0, 2).text()
    assert dialog.table.item(1, 2).text() == "not readable"
    assert not dialog.reference_row.isHidden() and dialog.use_offset_button.text() == "Use -88.0 m offset"
    assert dialog.offset_spin.value() == 0.0, "never filled on its own"
    dialog.use_offset_button.click()
    assert dialog.offset_spin.value() == -88.0
    assert dialog.srs_edit.isHidden() and dialog.picker_box.isHidden() and dialog.ellipsoid_label.isHidden()
    assert dialog.import_button.isEnabled()
    plus = TerrainImportDialog([ok], 88.0, None)
    assert plus.use_offset_button.text() == "Use +88.0 m offset"
    quiet = [TerrainImportDialog([ok], None, None), TerrainImportDialog([ok], (3.0, None), None)]
    assert all(d.reference_row.isHidden() for d in quiet), "no warning without a suggestion"

    # The reference follows the unit combo: 100 above flat ground is 100 m, or 30.48 m if the numbers are feet.
    flat = SimpleNamespace(heights_m=lambda la, lo: np.zeros(len(la)), has_coverage=lambda la, lo: True)
    probe = dict(ok, samples=[[13.2, 77.5, 100.0], [13.21, 77.51, 100.0]])
    live = TerrainImportDialog([probe], lambda u: ti.reference_for([probe], u, flat), None)
    assert live.use_offset_button.text() == "Use -100.0 m offset", live.use_offset_button.text()
    live.unit_combo.setCurrentIndex(1)
    assert live.use_offset_button.text() == "Use -30.5 m offset", live.use_offset_button.text()
    live.unit_combo.setCurrentIndex(0)
    live.use_offset_button.click()
    assert live.offset_spin.value() == -100.0
    ellipsoid = TerrainImportDialog([dict(ok, vertical="ellipsoid")], None, None)
    assert not ellipsoid.ellipsoid_label.isHidden()
    feet = TerrainImportDialog([dict(ok, unit="ft")], None, None)
    assert feet.unit_combo.currentData() == "ft"

    nosrs = {"file": "C:/x/c.asc", "refused": "no coordinate system", "format": "AAIGrid", "cols": 5, "rows": 5}
    fits = TerrainImportDialog([dict(nosrs, looks_geographic=True)], None, None)
    assert fits.srs_edit.isHidden() and fits.import_button.isEnabled(), "lat/lon numbers: no field, WGS84 assumed"
    needs = TerrainImportDialog([dict(nosrs, looks_geographic=False)], None, None)
    assert not needs.srs_edit.isHidden() and not needs.import_button.isEnabled()
    needs.srs_edit.setText("43N")
    assert needs.import_button.isEnabled()

    # Text: a headed lat/lon file needs no picker; a header-less file shows the pickers; easting/northing
    # values need the coordinate system.
    headed = tmp / "headed.csv"
    headed.write_text("lat,lon,h\n13.2,77.5,10\n13.3,77.6,20\n", encoding="utf-8")
    entry = {"file": str(headed), "format": "Text points", "refused": None, "text": tt.sniff_text(headed)}
    d = TerrainImportDialog([entry], None, None)
    assert d.picker_box.isHidden() and d.srs_edit.isHidden()
    plain = tmp / "plain.xyz"
    plain.write_text("500000 100 5\n500010 200 6\n", encoding="utf-8")
    entry = {"file": str(plain), "format": "Text points", "refused": None, "text": tt.sniff_text(plain)}
    d = TerrainImportDialog([entry], None, None)
    assert not d.picker_box.isHidden() and d.preview.rowCount() == 2 and d.column_combos["lat"].count() == 3
    assert not d.srs_edit.isHidden(), "values beyond lat/lon range need a coordinate system"

    # E2 final fix: a lat/lon text import gets the height-reference check (spec 5.3) from up to 2,000 of its
    # points: 100 m above flat ground suggests -100 m. Easting/northing text gets no samples (no warning).
    gps = tmp / "gps.csv"
    gps.write_text("lat,lon,h\n" + "".join(f"13.{i:03d},77.5,100\n" for i in range(2500)), encoding="utf-8")
    entry = {"file": str(gps), "format": "Text points", "refused": None, "text": tt.sniff_text(gps), "unit": "m"}
    d = TerrainImportDialog([entry], lambda u: ti.reference_for([entry], u, flat), None)
    assert not d.reference_row.isHidden() and d.use_offset_button.text() == "Use -100.0 m offset", \
        d.use_offset_button.text()
    assert len(entry["samples"]) == tt.REFERENCE_SAMPLES == 2000
    entry = {"file": str(plain), "format": "Text points", "refused": None, "text": tt.sniff_text(plain), "unit": "m"}
    d = TerrainImportDialog([entry], lambda u: ti.reference_for([entry], u, flat), None)
    assert d.reference_row.isHidden() and entry["samples"] == []
    print("dialog widgets ok")

    if tif is None:
        return
    user = Path(tempfile.mkdtemp(dir=tmp))
    inspected = ti.inspect_files([tif], user / "w")[0]
    d = TerrainImportDialog([inspected], None, None, user_folder=user)
    loop = QEventLoop()
    d.finished.connect(loop.quit)
    QTimer.singleShot(0, d.import_button.click)
    QTimer.singleShot(60000, loop.quit)
    loop.exec()
    assert d.result() == QDialog.Accepted and d.result_entry() is not None, d.status.text()
    assert (user / "imports" / d.result_entry()["id"] / "0.flt").is_file()
    assert list(p.name for p in (user / "imports").iterdir()) == [d.result_entry()["id"]]
    print("dialog import through the worker ok")


def main() -> None:
    """Runs every part."""
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        base = TerrainLibrary([main_checkout_dted()])
        assert base.tiles, "main checkout DTED not found"
        check_text(tmp)
        check_reference(base)
        tif = None
        if HAVE_CONVERTER:
            check_formats(base, tmp)
            src, *_ = make_source(base, tmp)
            tif = translate(src, tmp / "dlg.tif", "GTiff", tmp / "dw")
            check_units_and_srs(base, tmp)
            check_mixed_batch(base, tmp)
            files = check_refusals(base, tmp)
            hgt = check_hgt_and_timing(base, tmp)
            check_cancel_and_leftovers(base, tmp, hgt, files)
        else:
            print("converter not found: converter parts skipped")
        check_text_import(tmp)
        check_dialog(tmp, tif)
        with mock.patch.object(ti, "converter_path", return_value=None):
            raises(ti.ConverterMissing, ti.inspect_files, [tmp / "x.tif"], tmp / "none")
    print("TERRAIN_IMPORT_OK")


if __name__ == "__main__":
    main()
