"""Writes the E2 viewer fixture (Task 4): tests/data/e2_fixture/ (one baked edit tile, edits.flt/.hdr/.prj,
and one small import, import.flt/.hdr/.prj) and tests/data/e2_fixture.json (sample posts with the heights
Python reads, for the C++ tile reader tests and the viewer self-test). Reads the main checkout's real DTED.
It bakes a hill, a berm, a pit and a pad into the single tile tile_key(13.32, 77.62), builds a 0.02 degree
import (DTED + 30 m, with a 10 x 10-post void square), then picks the samples with numpy's default_rng(7) so
a rerun writes the same file. Prints E2_FIXTURE_OK and the file sizes."""

import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import numpy as np

from fgcore.los import terrain_edits as te
from fgcore.los.dted import TerrainLibrary
from fgcore.los.height_raster import HeightRaster, write_height_raster
from fgcore.los.layered_terrain import LayeredTerrain, tile_axes, tile_key
from fgcore.mapping.geo import destination_point_deg

OUT = REPO / "tests" / "data" / "e2_fixture"


def main_checkout_dted() -> Path:
    """terrain_data/dted of the main checkout (a worktree has none: the folder is git-ignored)."""
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


def edit(edit_id, kind, **fields):
    """One valid, enabled edit of the given kind."""
    return {"id": edit_id, "name": edit_id, "enabled": True, "kind": kind, **fields}


def main() -> None:
    """Bakes the edits, writes the import, the fixture files and the JSON."""
    dted = main_checkout_dted()
    assert dted.is_dir(), f"expected the real DTED folder at {dted}"
    base = TerrainLibrary([dted])
    below = LayeredTerrain(base, [], {})
    key = tile_key(13.32, 77.62)
    assert key == (266, 1552), key
    pad_level = base.height_m(13.335, 77.64) + 15.0
    edits = [
        edit("hill", "hill", lat=13.335, lon=77.61, height_m=60.0, top_width_m=30.0, slope_deg=25.0),
        edit("berm", "berm", points=[[13.312, 77.632], [13.318, 77.642]], height_m=8.0, top_width_m=15.0,
             slope_deg=35.0),
        edit("pit", "pit", lat=13.31, lon=77.61, depth_m=25.0, bottom_width_m=40.0, slope_deg=35.0),
        edit("pad", "pad", lat=13.335, lon=77.64, length_m=300.0, width_m=150.0, heading_deg=30.0,
             level_m=pad_level, slope_deg=35.0),
    ]
    for e in edits:
        assert te.validate_edit(e) == [], te.validate_edit(e)
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tiles = te.bake_edits(edits, below.below_edits_grid, "e2-fixture", Path(name))
        assert list(tiles) == [key], list(tiles)
        for suffix in (".flt", ".hdr", ".prj"):
            shutil.copyfile(tiles[key].with_suffix(suffix), OUT / f"edits{suffix}")
    # The import: 72 x 72 posts at 1 arc-second from (13.36 N, 77.60 E), DTED + 30 m, a 10 x 10 void square.
    step = 1.0 / 3600.0
    lats = 13.36 - np.arange(72) * step
    lons = 77.60 + np.arange(72) * step
    imp = np.array([[base.height_m(a, o) + 30.0 for o in lons] for a in lats])
    imp[31:41, 31:41] = np.nan
    write_height_raster(OUT / "import.flt", imp, 77.60, 13.36, step)

    edits_raster = HeightRaster(OUT / "edits.flt")
    layered = LayeredTerrain(base, [[HeightRaster(OUT / "import.flt")]], {key: edits_raster})
    tlats, tlons = tile_axes(key)
    rng = np.random.default_rng(7)
    data = np.asarray(edits_raster._open())
    covered = np.argwhere(data != -32768.0)
    voids = np.argwhere(data == -32768.0)
    pick = covered[rng.choice(len(covered), 200, replace=False)]
    samples = [[float(tlats[r]), float(tlons[c]), float(data[r, c])] for r, c in pick]
    ground = [[s[0], s[1], float(layered.height_m(s[0], s[1]))] for s in samples]
    outside_pick = voids[rng.choice(len(voids), 20, replace=False)]
    outside = [[float(tlats[r]), float(tlons[c])] for r, c in outside_pick]
    solid = np.argwhere(np.isfinite(imp))
    import_samples = [[float(lats[r]), float(lons[c]), float(imp[r, c])]
                      for r, c in solid[rng.choice(len(solid), 50, replace=False)]]
    # Edge line: 121 points, 5 m apart, west to east across the hill's foot (300 m either side of its centre).
    hill = (13.335, 77.61)
    start = destination_point_deg(hill[0], hill[1], 270.0, 0.3)
    edge_line = []
    for i in range(121):
        lat, lon = destination_point_deg(start[0], start[1], 90.0, 0.005 * i)
        edge_line.append([lat, lon, float(layered.height_m(lat, lon))])
    fixture = {
        "tile": {"file": "e2_fixture/edits.flt", "ti": key[0], "tj": key[1]},
        "import": {"id": "fixture", "files": ["e2_fixture/import.flt"]},
        "samples": samples, "outside": outside, "ground": ground, "import_samples": import_samples,
        "pictures": {"hill": [13.335, 77.61], "berm": [13.315, 77.637], "pit": [13.31, 77.61],
                     "pad": [13.335, 77.64]},
        "edge_line": edge_line,
    }
    (REPO / "tests" / "data" / "e2_fixture.json").write_text(json.dumps(fixture), encoding="utf-8")
    sizes = {p.name: p.stat().st_size for p in sorted(OUT.glob("*.flt"))}
    assert sizes["edits.flt"] == 1_166_400, sizes
    print("E2_FIXTURE_OK", sizes, "samples", len(samples), "import_samples", len(import_samples))


if __name__ == "__main__":
    main()
