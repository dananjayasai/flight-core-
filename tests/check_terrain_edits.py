"""Checks the E2 edit model and bake (spec 4.3, 11): every kind against hand-worked heights; ground outside
every edit unchanged to the last bit; no seam across a tile edge; a 15 m berm at full height in every
direction; edit order and on/off; dict round trip and each validation error; groups, file reuse and the
manifest; and the bake time of a 5 km area (spec 10: <= 150 ms, printed). Prints TERRAIN_EDITS_OK.
Needs the main checkout's DTED (see main_checkout_dted)."""

import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import numpy as np

from fgcore.los import terrain_edits as te
from fgcore.los.dted import TerrainLibrary
from fgcore.los.layered_terrain import LayeredTerrain, tile_axes, tile_key
from fgcore.mapping.geo import destination_point_deg

BAKE_TARGET_MS = 150.0


def main_checkout_dted() -> Path:
    """terrain_data/dted of the main checkout (a worktree has none: the folder is git-ignored)."""
    common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=REPO, text=True).strip()
    return (REPO / common).resolve().parent / "terrain_data" / "dted"


def edit(kind, **fields):
    """A valid edit of kind with the given fields (id and name made up)."""
    return {"id": f"{kind}-{len(fields)}-{abs(hash(json.dumps(fields, sort_keys=True))) % 10**6}", "name": kind,
            "enabled": True, "kind": kind, **fields}


def bake(edits, below, tmp, tag):
    """LayeredTerrain over below with edits baked into tmp/tag."""
    tiles = te.bake_edits(edits, below.below_edits_grid, tag, tmp / tag)
    return LayeredTerrain(below.base, below.imports, te.open_tiles(tiles))


def post(lat, lon):
    """(lat, lon) of the edit-grid post nearest lat/lon."""
    return round(lat * 10800) / 10800, round(lon * 10800) / 10800


def check_validation():
    """Every kind validates; each kind of mistake gives the expected message."""
    hill = edit("hill", lat=13.02, lon=77.52, height_m=50.0, top_width_m=30.0, slope_deg=25.0)
    assert te.validate_edit(hill) == []
    assert te.validate_edit({**hill, "slope_deg": 0}) == ["edit: 'slope_deg' must be > 0 and <= 89"]
    assert te.validate_edit({**hill, "slope_deg": True}) == ["edit: 'slope_deg' must be > 0 and <= 89"]
    assert te.validate_edit({**hill, "top_width_m": 14.9}) == ["edit: 'top_width_m' must be >= 15 and <= 20000"]
    assert te.validate_edit({**hill, "kind": "volcano"}) == ["edit: unknown kind 'volcano'"]
    assert te.validate_edit({**hill, "lat": 85.0}, "terrain_edits[2]") == [
        "terrain_edits[2]: lat/lon must be [lat, lon] with |lat| <= 80 and |lon| <= 179.5"]
    assert te.validate_edit({**hill, "enabled": 1}) == ["edit: 'enabled' must be true or false"]
    assert te.validate_edit({**hill, "id": ""})[0].startswith("edit: 'id' must be")
    berm = edit("berm", points=[[13.03, 77.50]], height_m=5.0, top_width_m=15.0, slope_deg=35.0)
    assert te.validate_edit(berm) == ["edit: 'points' must be a list of 2 to 500 [lat, lon] points"]
    long_berm = {**berm, "points": [[13.0, 77.0], [13.5, 77.0]]}
    assert "km across" in te.validate_edit(long_berm)[0]
    area = edit("area", points=[[13.2, 77.2], [13.2, 77.25], [13.25, 77.25]], operation="set", level_m=900.0,
                blend_m=50.0)
    assert te.validate_edit(area) == [], te.validate_edit(area)  # set needs level_m, not amount_m
    assert te.validate_edit({**area, "operation": "raise"}) == ["edit: 'amount_m' must be > 0 and <= 3000"]
    brush = edit("brush", strokes=[{"path": [[13.3, 77.3]], "radius_m": 100.0, "operation": "smooth",
                                    "strength": 2.0}])
    assert te.validate_edit(brush) == ["edit.strokes[0]: 'strength' must be > 0 and <= 1"]
    flatten = {**brush, "strokes": [{**brush["strokes"][0], "operation": "flatten", "strength": 0.5}]}
    assert te.validate_edit(flatten) == ["edit.strokes[0]: 'level_m' must be >= -500 and <= 9000"]
    # Dict round trip through JSON changes nothing.
    for e in (hill, area, brush):
        assert json.loads(json.dumps(e)) == e
    # move_edit shifts every point; the original is untouched.
    moved = te.move_edit(area, 0.01, -0.02)
    assert np.allclose(moved["points"][0], [13.21, 77.18], atol=1e-12) and area["points"][0] == [13.2, 77.2]
    assert abs(te.base_width_m(hill) - (30.0 + 2 * 50.0 / math.tan(math.radians(25.0)))) < 1e-9


def check_shapes(below, tmp):
    """Hand-worked heights for every kind; outside unchanged bit for bit."""
    lat0, lon0 = post(13.02, 77.52)
    ground = float(below.below_edits_grid(np.array([lat0]), np.array([lon0]))[0, 0])
    hill = edit("hill", lat=lat0, lon=lon0, height_m=50.0, top_width_m=30.0, slope_deg=45.0)
    t = bake([hill], below, tmp, "hill")
    assert abs(t.height_m(lat0, lon0) - (ground + 50.0)) < 1e-3
    # 15 m (top) + 20 m out along the slope at 45 deg: 30 m above the ground there.
    la, lo = post(*destination_point_deg(lat0, lon0, 90.0, 0.035))
    g = float(below.below_edits_grid(np.array([la]), np.array([lo]))[0, 0])
    r = math.hypot((lo - lon0) * te.M_PER_DEG * math.cos(math.radians(lat0)), (la - lat0) * te.M_PER_DEG)
    assert abs(t.height_m(la, lo) - (g + 50.0 - (r - 15.0))) < 1e-3
    pit = edit("pit", lat=lat0, lon=lon0, depth_m=10.0, bottom_width_m=30.0, slope_deg=35.0)
    assert abs(bake([pit], below, tmp, "pit").height_m(lat0, lon0) - (ground - 10.0)) < 1e-3
    pad = edit("pad", lat=lat0, lon=lon0, length_m=200.0, width_m=60.0, heading_deg=30.0, level_m=ground + 25.0,
               slope_deg=35.0)
    t = bake([pad], below, tmp, "pad")
    assert abs(t.height_m(lat0, lon0) - (ground + 25.0)) < 1e-3
    corner = post(*destination_point_deg(lat0, lon0, 30.0, 0.09))  # 90 m along the heading: still on the pad
    assert abs(t.height_m(*corner) - (ground + 25.0)) < 1e-3
    pt = edit("point", lat=lat0, lon=lon0, height_m=1500.0, radius_m=30.0)
    t = bake([pt], below, tmp, "point")
    assert abs(t.height_m(lat0, lon0) - 1500.0) < 1e-3
    far = post(*destination_point_deg(lat0, lon0, 0.0, 0.05))
    assert t.height_m(*far) == below.height_m(*far), "beyond the radius the ground is the base"
    sq = [[lat0 - 0.002, lon0 - 0.002], [lat0 - 0.002, lon0 + 0.002], [lat0 + 0.002, lon0 + 0.002],
          [lat0 + 0.002, lon0 - 0.002]]
    raise_ = edit("area", points=sq, operation="raise", amount_m=20.0, blend_m=0.0)
    t = bake([raise_], below, tmp, "raise")
    assert abs(t.height_m(lat0, lon0) - (ground + 20.0)) < 1e-3
    set_ = edit("area", points=sq, operation="set", level_m=777.0, blend_m=100.0)
    t = bake([set_], below, tmp, "set")
    assert abs(t.height_m(lat0, lon0) - 777.0) < 1e-3
    # 50 m outside the east edge: halfway through the 100 m blend.
    la, lo = post(lat0, lon0 + 0.002 + 50.0 / (te.M_PER_DEG * math.cos(math.radians(lat0))))
    g = float(below.below_edits_grid(np.array([la]), np.array([lo]))[0, 0])
    d = (lo - (lon0 + 0.002)) * te.M_PER_DEG * math.cos(math.radians(lat0))
    # 1 cm: the edit's flat plane is centred on its first point, 0.002 deg south of lat0.
    assert abs(t.height_m(la, lo) - (g + (1 - d / 100.0) * (777.0 - g))) < 0.01
    brush = edit("brush", strokes=[{"path": [[lat0, lon0], [lat0, lon0 + 0.001]], "radius_m": 100.0,
                                    "operation": "raise", "strength": 5.0}])
    t = bake([brush], below, tmp, "brush")
    q = post(lat0, lon0 + 0.0005)  # on the stroke's path: the full 5 m
    assert abs(t.height_m(*q) - (float(below.below_edits_grid(np.array([q[0]]), np.array([q[1]]))[0, 0]) + 5.0)) < 1e-3
    # Order matters: set to 777 then raise 20 gives 797; raise then set gives 777.
    assert abs(bake([set_, raise_], below, tmp, "o1").height_m(lat0, lon0) - 797.0) < 1e-3
    assert abs(bake([raise_, set_], below, tmp, "o2").height_m(lat0, lon0) - 777.0) < 1e-3
    # A disabled edit changes nothing.
    off = bake([{**hill, "enabled": False}], below, tmp, "off")
    assert off.edit_tiles == {}
    # Outside every edit, every height equals the layers below bit for bit.
    t = bake([hill, pad, set_, brush], below, tmp, "all")
    rng = np.random.default_rng(7)
    la_r, lo_r = rng.uniform(12.9, 13.1, 50000), rng.uniform(77.4, 77.6, 50000)
    untouched = np.isnan(t.edit_heights_m(la_r, lo_r))
    assert untouched.sum() > 40000
    assert np.array_equal(t.heights_m(la_r, lo_r)[untouched], below.heights_m(la_r, lo_r)[untouched])


def check_berms_and_seams(below, tmp):
    """A 15 m berm keeps its full height along its whole line in every direction, and a smoothed stroke
    across a tile corner leaves no step at the tile edges."""
    lat0, lon0 = 13.05, 77.55
    for bearing in range(0, 180, 15):
        a = destination_point_deg(lat0, lon0, bearing, 1.0)
        b = destination_point_deg(lat0, lon0, bearing + 180, 1.0)
        berm = edit("berm", points=[list(a), list(b)], height_m=5.0, top_width_m=15.0, slope_deg=35.0)
        t = bake([berm], below, tmp, f"berm{bearing}")
        for k in np.linspace(0.05, 0.95, 60):
            la, lo = post(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
            # The post nearest the line lies within 7.3 m of it, inside the 7.5 m half top width.
            ground = float(below.below_edits_grid(np.array([la]), np.array([lo]))[0, 0])
            rise = t.height_m(la, lo) - ground
            assert abs(rise - 5.0) < 1e-3, (bearing, k, rise)
    # Smooth a stroke centred on a tile corner (posts 13.05 N, 77.55 E sit on tile boundaries).
    key = tile_key(13.05, 77.55)
    lats, lons = tile_axes(key)
    corner_lat, corner_lon = lats[0] + 0.5 / 10800, lons[0] - 0.5 / 10800  # between four tiles
    rough = edit("brush", strokes=[
        {"path": [[corner_lat, corner_lon]], "radius_m": 300.0, "operation": "raise", "strength": 40.0},
        {"path": [[corner_lat - 0.001, corner_lon - 0.001], [corner_lat + 0.001, corner_lon + 0.001]],
         "radius_m": 400.0, "operation": "smooth", "strength": 1.0}])
    t = bake([rough], below, tmp, "seam")
    assert len(t.edit_tiles) == 4, sorted(t.edit_tiles)
    # Neighbouring posts across the tile edge differ no more than neighbours inside a tile do.
    row_lats = np.full(40, lats[0])
    edge_lons = lons[0] + (np.arange(-20, 20)) / 10800
    profile = t.heights_m(row_lats, edge_lons)
    steps = np.abs(np.diff(profile))
    assert steps[19] <= 2.0 * max(steps[:19].max(), steps[20:].max()) + 1e-6, steps


def check_groups_and_files(below, tmp):
    """Separate edits form separate groups; changing one rebakes only its group; an undo finds its files;
    a missing tile file is baked again."""
    h1 = edit("hill", lat=13.02, lon=77.52, height_m=50.0, top_width_m=30.0, slope_deg=25.0)
    h2 = edit("hill", lat=13.40, lon=77.40, height_m=50.0, top_width_m=30.0, slope_deg=25.0)
    h3 = edit("hill", lat=13.0205, lon=77.5205, height_m=20.0, top_width_m=30.0, slope_deg=25.0)
    assert [[e["id"] for e in g] for g in te.group_edits([h1, h2, h3])] == [[h1["id"], h3["id"]], [h2["id"]]]
    folder = tmp / "files"
    first = te.bake_edits([h1, h2], below.below_edits_grid, "fp", folder)
    names = sorted(p.name for p in folder.glob("*.json"))
    assert len(names) == 2
    h2b = {**h2, "height_m": 60.0}
    second = te.bake_edits([h1, h2b], below.below_edits_grid, "fp", folder)
    assert {k: v for k, v in second.items() if k in first and v == first[k]}, "h1's tiles are reused"
    mtimes = {p.name: p.stat().st_mtime_ns for p in folder.glob("*.flt")}
    t0 = time.perf_counter()
    again = te.bake_edits([h1, h2], below.below_edits_grid, "fp", folder)  # "undo": all files exist
    assert again == first and (time.perf_counter() - t0) < 0.1
    assert mtimes == {p.name: p.stat().st_mtime_ns for p in folder.glob("*.flt")}, "nothing rewritten"
    victim = next(iter(first.values()))
    victim.unlink()
    assert te.bake_edits([h1, h2], below.below_edits_grid, "fp", folder) == first and victim.is_file()
    # A different terrain below gives different names.
    other = te.bake_edits([h1], below.below_edits_grid, "fp-other", folder)
    assert not set(other.values()) & set(first.values())
    keep = {te.group_hash(g, "fp") for g in te.group_edits([h1, h2])}
    te.prune_baked(folder, keep)
    assert all(p.name.split("_")[0].split(".")[0] in keep for p in folder.glob("*"))


def check_bake_time(below, tmp):
    """A 5 km x 5 km raised area bakes within BAKE_TARGET_MS (best of 3, fresh names each time)."""
    lat0, lon0 = 13.0, 77.5
    best = math.inf
    for i in range(3):
        area = edit("area", points=[[lat0, lon0], [lat0, lon0 + 0.046], [lat0 + 0.045, lon0 + 0.046],
                                    [lat0 + 0.045, lon0]], operation="raise", amount_m=20.0 + i, blend_m=50.0)
        t0 = time.perf_counter()
        te.bake_edits([area], below.below_edits_grid, "time", tmp / "time")
        best = min(best, (time.perf_counter() - t0) * 1000.0)
    print(f"bake of a 5 km area: {best:.0f} ms (target {BAKE_TARGET_MS:.0f} ms)")
    assert best <= BAKE_TARGET_MS, f"bake {best:.0f} ms > {BAKE_TARGET_MS:.0f} ms"


if __name__ == "__main__":
    dted = main_checkout_dted()
    assert dted.is_dir(), f"expected the real DTED folder at {dted}"
    below = LayeredTerrain(TerrainLibrary([dted]), [], {})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        check_validation()
        check_shapes(below, tmp)
        check_berms_and_seams(below, tmp)
        check_groups_and_files(below, tmp)
        check_bake_time(below, tmp)
    print("TERRAIN_EDITS_OK")
