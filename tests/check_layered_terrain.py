"""Checks the E2 terrain layers (spec 4.1, 4.2, 11): the .flt/.hdr round trip and HeightRaster's nearest and
bilinear reads; TerrainLibrary.grid_heights against height_m at DTED posts; LayeredTerrain's layer order
(edits over imports over the base, the top import winning), voids falling through, scalar and vectorised
reads agreeing, post_spacing_m naming the supplying layer, fingerprint_items carrying the import order; and,
with no layer on, MainWindow._get_elevation_grid returning the plain TerrainLibrary. Prints
LAYERED_TERRAIN_OK."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

from fgcore.los.dted import TerrainLibrary
from fgcore.los.height_raster import HeightRaster, write_height_raster
from fgcore.los.layered_terrain import STEP_M, LayeredTerrain, tile_axes, tile_key


def main_checkout_dted() -> Path:
    """terrain_data/dted of the main checkout (a worktree has none: the folder is git-ignored)."""
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


def check_raster(tmp: Path) -> None:
    """write/read round trip, bounds, nearest reads with a void, bilinear reads, the void rule."""
    h = np.arange(12, dtype=float).reshape(3, 4)
    h[1, 1] = np.nan
    write_height_raster(tmp / "a.flt", h, 77.0, 13.0, 0.01)
    assert (tmp / "a.hdr").is_file() and (tmp / "a.prj").is_file()
    r = HeightRaster(tmp / "a.flt")
    assert (r.rows, r.cols) == (3, 4) and abs(r.east - 77.03) < 1e-12 and abs(r.south - 12.98) < 1e-12
    assert r.heights_m(np.array([13.0]), np.array([77.0]))[0] == 0.0
    assert np.isnan(r.heights_m(np.array([12.99]), np.array([77.01]))[0]), "a void reads NaN"
    assert np.isnan(r.heights_m(np.array([13.1]), np.array([77.0]))[0]), "outside reads NaN"
    # Half a step past the outer post is still covered, so abutting files leave no gap.
    assert r.heights_m(np.array([13.0049]), np.array([76.9951]))[0] == 0.0
    g = r.grid_heights(np.array([13.0, 12.995]), np.array([77.005, 77.025]))
    assert abs(g[0, 0] - 0.5) < 1e-9 and abs(g[0, 1] - 2.5) < 1e-9, g
    # (12.995, 77.005) sits between posts 0,1 (rows 0..1, cols 0..1) and post (1, 1) is void: nearest is used.
    assert g[1, 0] == 4.0, g
    bad = tmp / "b.flt"
    bad.write_bytes(b"\0" * 10)
    (tmp / "b.hdr").write_text((tmp / "a.hdr").read_text())
    try:
        HeightRaster(bad)
        raise AssertionError("a file of the wrong size opened")
    except ValueError:
        pass


def check_library_grid(base: TerrainLibrary) -> None:
    """grid_heights equals height_m exactly at DTED posts (1 arc-second here) and stays between them."""
    lats = 13.0 + np.arange(0, 60) / 3600.0
    lons = 77.5 + np.arange(0, 60) / 3600.0
    g = base.grid_heights(lats, lons)
    exact = np.array([[base.height_m(a, o) for o in lons] for a in lats])
    assert np.allclose(g, exact, atol=1e-6), np.abs(g - exact).max()
    mid = base.grid_heights(lats[:-1] + 0.5 / 3600, lons[:-1] + 0.5 / 3600)
    lo = np.minimum.reduce([exact[:-1, :-1], exact[1:, :-1], exact[:-1, 1:], exact[1:, 1:]])
    hi = np.maximum.reduce([exact[:-1, :-1], exact[1:, :-1], exact[:-1, 1:], exact[1:, 1:]])
    assert np.all(mid >= lo - 1e-9) and np.all(mid <= hi + 1e-9)
    # Outside every DTED tile and grid: 0 m, as height_m.
    assert np.all(base.grid_heights(np.array([40.0]), np.array([10.0])) == 0.0)


def check_layers(base: TerrainLibrary, tmp: Path) -> None:
    """Layer order, voids falling through, scalar = vectorised, post spacing, fingerprint order."""
    # Two imports over 13.00..13.01 N, 77.50..77.51 E: the top one is 1000 m with a void square, the
    # lower one 2000 m everywhere.
    top = np.full((11, 11), 1000.0)
    top[4:7, 4:7] = np.nan
    write_height_raster(tmp / "top.flt", top, 77.50, 13.01, 0.001)
    write_height_raster(tmp / "low.flt", np.full((11, 11), 2000.0), 77.50, 13.01, 0.001)
    imports = [[HeightRaster(tmp / "top.flt")], [HeightRaster(tmp / "low.flt")]]
    # One edit tile with a single written post of 5000 m at 13.002, 77.502.
    key = tile_key(13.002, 77.502)
    lats, lons = tile_axes(key)
    tile = np.full((540, 540), np.nan)
    r, c = int(np.argmin(abs(lats - 13.002))), int(np.argmin(abs(lons - 77.502)))
    tile[r, c] = 5000.0
    write_height_raster(tmp / "edit.flt", tile, lons[0], lats[0], 1 / 10800)
    layered = LayeredTerrain(base, imports, {key: HeightRaster(tmp / "edit.flt")})
    q_lat = np.array([lats[r], 13.005, 13.008, 13.2])
    q_lon = np.array([lons[c], 77.505, 77.508, 77.2])
    got = layered.heights_m(q_lat, q_lon)
    assert got[0] == 5000.0, "the edit wins"
    assert got[1] == 2000.0, "the top import's void falls through to the import below"
    assert got[2] == 1000.0, "the top import wins over the lower one"
    assert got[3] == base.height_m(13.2, 77.2), "outside every layer: the base"
    for i in range(4):
        assert layered.height_m(float(q_lat[i]), float(q_lon[i])) == got[i], i
    assert layered.has_coverage(13.005, 77.505) and layered.has_coverage(13.2, 77.2) == base.has_coverage(13.2, 77.2)
    assert layered.post_spacing_m(float(lats[r]), float(lons[c])) == STEP_M
    assert abs(layered.post_spacing_m(13.008, 77.508) - 0.001 * 111_320) < 1e-6
    assert layered.post_spacing_m(13.2, 77.2) == base.post_spacing_m(13.2, 77.2)
    items = layered.fingerprint_items()
    assert items[: len(base.fingerprint_items())] == base.fingerprint_items()
    assert [i[0].split(":")[1] for i in items if i[0].startswith("import:")] == ["0", "1"]
    assert items[-1][0] == "edit:edit.flt"
    swapped = LayeredTerrain(base, imports[::-1], {})
    assert swapped.heights_m(np.array([13.008]), np.array([77.508]))[0] == 2000.0
    assert swapped.fingerprint_items() != LayeredTerrain(base, imports, {}).fingerprint_items()
    # No layer at all: heights equal the base everywhere, bit for bit.
    plain = LayeredTerrain(base, [], {})
    rng = np.random.default_rng(1)
    pl, po = rng.uniform(11.5, 14.5, 5000), rng.uniform(75.5, 78.5, 5000)
    assert np.array_equal(plain.heights_m(pl, po), base.heights_m(pl, po))
    # edit_spans: a path along 13.002 N across the tile crosses it once.
    spans = layered.edit_spans(lats[r], 77.0, lats[r], 78.0)
    assert len(spans) == 1 and 0.0 < spans[0][0] < spans[0][1] < 1.0, spans
    assert layered.edit_spans(14.0, 77.0, 14.0, 78.0) == []
    bl, bo, bh = layered.edit_block_maxima(key, 10)
    assert list(bh) == [5000.0] and bl[0] == lats[r] and bo[0] == lons[c]


def check_main_window_plain() -> None:
    """With no imports and no edits, MainWindow hands out the plain TerrainLibrary (E2 spec 4.2)."""
    from PySide6.QtWidgets import QApplication

    import fgcore.gui.main_window as mw
    QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        main = mw.MainWindow(db_path=str(Path(tmp) / "plain.sqlite3"))
        try:
            grid = main._get_elevation_grid()
            assert type(grid) is TerrainLibrary, type(grid)
        finally:
            main._view3d.shutdown()
            main._mask_builder.shutdown()


if __name__ == "__main__":
    dted = main_checkout_dted()
    assert dted.is_dir(), f"expected the real DTED folder at {dted}"
    base = TerrainLibrary([dted])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        check_raster(tmp)
        check_library_grid(base)
        check_layers(base, tmp)
    if "--no-gui" not in sys.argv:
        check_main_window_plain()
    print("LAYERED_TERRAIN_OK")
