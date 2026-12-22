"""Checks E2's line of sight over edited ground (spec 4.4, 11): a berm 0.6, 5, 50 and 150 km from an antenna
blocks a target whose line passes just under its crest and clears one just over it, in both the horizon
table (terrain_mask.build_horizon_table + required_elevation_deg) and the straight-line check
(engine.check_access_straight_line), on three bearings across the berm, and the two agree. The margin
grows with distance (1, 1, 3, 10 m), because the two methods place points by different (both approximate)
geometry. A blocked straight-line reading names a point on the berm. A pit cut through a ridge opens the
view the ridge closed. Without edit tiles the table equals today's. The fast layered straight-line check (one
heights_m read per path, written-box short cuts) gives exactly what a point-by-point reference of the code before
it gives, on a scene with an import, a void in it and edits across tile edges; edit_heights_m equals a per-point
read; edit_block_maxima equals the whole-tile reduction; a table with the near grid skipped equals one with it
forced. Prints TERRAIN_EDIT_LOS_OK."""

import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import math

import numpy as np

from fgcore.los import engine, terrain_edits as te, terrain_mask as tm
from fgcore.los.earth_model import curvature_drop_m, elevation_angle_deg
from fgcore.los.height_raster import HeightRaster, write_height_raster
from fgcore.los.layered_terrain import LayeredTerrain, tile_axes, tile_key
from fgcore.mapping.geo import destination_point_deg, haversine_distance_km, initial_bearing_deg

LAT0, LON0, MAST = 13.0, 77.0, 2.0  # the antenna: 2 m above flat sea-level ground


class Flat:
    """Sea-level ground with 30 m posts everywhere (TerrainLibrary's interface)."""
    tiles, skipped = [], []

    def has_coverage(self, lat, lon):
        return True

    def height_m(self, lat, lon):
        return 0.0

    def heights_m(self, lats, lons):
        return np.zeros(np.shape(lats))

    def grid_heights(self, lats, lons):
        return np.zeros((len(lats), len(lons)))

    def post_spacing_m(self, lat, lon):
        return 30.0

    def fingerprint_items(self):
        return []

    def close(self):
        pass


def layered(edits, tmp, tag):
    """Flat ground with edits baked."""
    base = LayeredTerrain(Flat(), [], {})
    return LayeredTerrain(Flat(), [], te.open_tiles(te.bake_edits(edits, base.below_edits_grid, tag, tmp / tag)))


def target_over(crest_m, dist_km, bearing, margin_m):
    """(lat, lon, height) of a target 1.6 x dist + 3 km out on bearing whose straight line from the antenna
    passes margin_m above crest_m at dist_km (the curvature-corrected "flattened" line)."""
    crest = destination_point_deg(LAT0, LON0, bearing, dist_km)
    tlat, tlon = destination_point_deg(LAT0, LON0, bearing, dist_km * 1.6 + 3)
    r = haversine_distance_km(LAT0, LON0, tlat, tlon) * 1000
    d = haversine_distance_km(LAT0, LON0, *crest) * 1000
    height = (crest_m + margin_m - curvature_drop_m(d) - MAST) / (d / r) + MAST + curvature_drop_m(r)
    return tlat, tlon, height


def mask_visible(table, tlat, tlon, theight):
    """What a ground emitter's table says about a target (check_access_from_mask's rule)."""
    r = haversine_distance_km(LAT0, LON0, tlat, tlon) * 1000
    need = tm.required_elevation_deg(table, initial_bearing_deg(LAT0, LON0, tlat, tlon), r)
    return elevation_angle_deg(MAST, theight, r) >= need


def check_berms(tmp):
    """Each distance and bearing: under the crest blocked, over it clear, table and line agreeing."""
    for dist_km, height, margin in ((0.6, 5.0, 1.0), (5, 5.0, 1.0), (50, 150.0, 3.0), (150, 1500.0, 10.0)):
        centre = destination_point_deg(LAT0, LON0, 45.0, dist_km)
        a = destination_point_deg(*centre, 135.0, 2.0)
        b = destination_point_deg(*centre, 315.0, 2.0)
        berm = {"id": "b", "name": "", "enabled": True, "kind": "berm", "points": [list(a), list(b)],
                "height_m": height, "top_width_m": 15.0, "slope_deg": 35.0}
        assert te.validate_edit(berm) == [], te.validate_edit(berm)
        terrain = layered([berm], tmp, f"berm{dist_km}")
        t0 = time.perf_counter()
        table = tm.build_horizon_table(LAT0, LON0, MAST, terrain)
        built = time.perf_counter() - t0
        for bearing in (44.3, 45.0, 45.6):
            for sign in (-1.0, 1.0):
                tlat, tlon, th = target_over(height, dist_km, bearing, sign * margin)
                by_mask = mask_visible(table, tlat, tlon, th)
                reading = engine.check_access_straight_line(LAT0, LON0, MAST, tlat, tlon, th, terrain)
                want = sign > 0
                assert by_mask == want and reading.visible == want, (dist_km, bearing, sign, by_mask, reading)
                if not reading.visible:
                    blat, blon = reading.blocking_point
                    off = haversine_distance_km(*centre, blat, blon) * 1000
                    # the first post above the line can sit on the slope, so anywhere from the line up to the crest
                    assert off < 2100.0 and height - margin - 1.0 < reading.blocking_height_m <= height + 0.01, (off, reading)
        print(f"berm at {dist_km} km: table built in {built:.2f} s")


def check_pit_through_ridge(tmp):
    """A 200 m ridge 3 km out hides a low target; a 50 m-wide pit cut through it reopens the view."""
    centre = destination_point_deg(LAT0, LON0, 90.0, 3.0)
    ridge = {"id": "r", "name": "", "enabled": True, "kind": "ridge",
             "points": [list(destination_point_deg(*centre, 0.0, 1.0)), list(destination_point_deg(*centre, 180.0, 1.0))],
             "height_m": 200.0, "top_width_m": 30.0, "slope_deg": 45.0}
    tlat, tlon = destination_point_deg(LAT0, LON0, 90.0, 8.0)
    gap = {"id": "g", "name": "", "enabled": True, "kind": "area",
           "points": [list(destination_point_deg(*centre, a, 0.35)) for a in (45, 135, 225, 315)],
           "operation": "set", "level_m": 0.0, "blend_m": 0.0}
    for edits, want in (([ridge], False), ([ridge, gap], True)):
        terrain = layered(edits, tmp, f"gap{len(edits)}")
        table = tm.build_horizon_table(LAT0, LON0, MAST, terrain)
        assert mask_visible(table, tlat, tlon, 20.0) == want, (len(edits), want)
        assert engine.check_access_straight_line(LAT0, LON0, MAST, tlat, tlon, 20.0, terrain).visible == want


def check_no_edits_unchanged():
    """Without edit tiles, a LayeredTerrain table equals the plain base's bit for bit."""
    plain = tm.build_horizon_table(LAT0, LON0, MAST, Flat())
    same = tm.build_horizon_table(LAT0, LON0, MAST, LayeredTerrain(Flat(), [], {}))
    assert np.array_equal(plain.angles_deg, same.angles_deg) and np.array_equal(plain.ridge, same.ridge)


def reference_edit_height(terrain, lat, lon):
    """One point's edited height read on its own: the tile holding its nearest post, NaN when none (what
    LayeredTerrain._top_height reads from the edit tiles)."""
    raster = terrain.edit_tiles.get(tile_key(lat, lon))
    return math.nan if raster is None else float(raster.heights_m(np.array([lat]), np.array([lon]))[0])


def reference_straight_line(lat1, lon1, height1_m, lat2, lon2, height2_m, terrain):
    """(visible, blocking point, blocking height) by the straight-line check as it was before the fast path
    (commit abad7cd8), every height read one point at a time: 7 m samples over each edit span (first one above the
    line wins), then the 0.5 km samples through has_coverage/height_m up to that edited sample."""
    range_km = haversine_distance_km(lat1, lon1, lat2, lon2)
    range_m = range_km * 1000.0
    if range_m <= 0:
        return True, None, None
    flat2 = height2_m - curvature_drop_m(range_m)
    edit_hit = None
    for t0, t1 in terrain.edit_spans(lat1, lon1, lat2, lon2):
        ts = np.linspace(t0, t1, max(2, int(math.ceil((t1 - t0) * range_m / engine.EDIT_STEP_M)) + 1))
        for t in ts.tolist():
            la, lo = lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t
            h = reference_edit_height(terrain, la, lo)
            d = range_m * t
            if 0 < t < 1 and h - d**2 / (2.0 * engine.EFFECTIVE_EARTH_RADIUS_M) > height1_m + (flat2 - height1_m) * t:
                edit_hit = (t, la, lo, h)
                break
        if edit_hit:
            break
    steps = max(2, int(range_km / engine.RANGE_STEP_KM))
    for i in range(1, steps):
        t = i / steps
        if edit_hit is not None and t > edit_hit[0]:
            break
        la, lo = lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t
        h = terrain.height_m(la, lo) if terrain.has_coverage(la, lo) else 0.0
        if h - curvature_drop_m(range_m * t) > height1_m + (flat2 - height1_m) * t:
            return False, (la, lo), h
    if edit_hit is not None:
        return False, (edit_hit[1], edit_hit[2]), edit_hit[3]
    return True, None, None


def check_fast_equals_reference(tmp):
    """A layered scene: sea-level base, one import (a 30-130 m rolling surface with a void hole) and hills,
    berms and a pit, some across tile edges. 600 random paths through it, heights set so the line passes near the
    ground, half of them across an edit: the fast check and the per-point reference give the same visible and blocking point, and blocking
    heights within 1e-9 m; some paths are blocked by imported ground, some by edited ground, some clear. Then
    edit_heights_m on 20 000 points around the edits equals a point-by-point read."""
    rng = np.random.default_rng(7)
    step = 1.0 / 3600.0
    lats = 13.2 - np.arange(1080) * step
    lons = 76.9 + np.arange(1080) * step
    surface = 80.0 + 50.0 * np.sin(lats[:, None] * 300.0) * np.cos(lons[None, :] * 300.0)
    surface[400:500, 400:500] = np.nan  # a void: the base shows through
    write_height_raster(tmp / "imp.flt", surface, 76.9, 13.2, step)
    imports = [[HeightRaster(tmp / "imp.flt")]]
    edits = []
    for k, (la, lo) in enumerate([(13.05, 77.0), (13.0, 77.05), (12.97, 77.13), (13.11, 77.08), (12.93, 76.98)]):
        edits.append({"id": f"h{k}", "name": "", "enabled": True, "kind": "hill", "lat": la, "lon": lo,
                      "height_m": 60.0 + 20 * k, "top_width_m": 30.0, "slope_deg": 30.0})
    edits.append({"id": "b0", "name": "", "enabled": True, "kind": "berm", "points": [[12.99, 76.95], [13.03, 76.99]],
                  "height_m": 40.0, "top_width_m": 15.0, "slope_deg": 35.0})
    edits.append({"id": "p0", "name": "", "enabled": True, "kind": "pit", "lat": 13.1, "lon": 77.0,
                  "depth_m": 50.0, "bottom_width_m": 200.0, "slope_deg": 30.0})
    for edit in edits:
        assert te.validate_edit(edit) == [], te.validate_edit(edit)
    below = LayeredTerrain(Flat(), imports, {})
    terrain = LayeredTerrain(Flat(), imports, te.open_tiles(te.bake_edits(edits, below.below_edits_grid, "fast", tmp / "fast")))
    assert len(terrain.edit_tiles) > len(edits), "some edits should straddle tile edges"
    centres = np.array([[e["lat"], e["lon"]] for e in edits if "lat" in e] + [[13.01, 76.97]])
    outcomes = {"edit": 0, "base": 0, "clear": 0}
    for k in range(600):
        if k % 2:  # anywhere in the scene, low over the ground
            lat1, lat2 = rng.uniform(12.85, 13.25, 2)
            lon1, lon2 = rng.uniform(76.85, 77.25, 2)
            h1 = terrain.height_m(lat1, lon1) + rng.uniform(1.0, 30.0)
            h2 = terrain.height_m(lat2, lon2) + rng.uniform(0.0, 160.0)
        else:  # across an edit, 0.5-3 km each side, the line passing near its top
            c = centres[rng.integers(len(centres))]
            a = rng.uniform(0, 2 * math.pi)
            r1, r2 = rng.uniform(0.005, 0.03, 2)
            lat1, lon1 = c[0] + r1 * math.cos(a), c[1] + r1 * math.sin(a)
            lat2, lon2 = c[0] - r2 * math.cos(a), c[1] - r2 * math.sin(a)
            top = terrain.height_m(*c)
            h1, h2 = top + rng.uniform(-40.0, 25.0, 2)
        want = reference_straight_line(lat1, lon1, h1, lat2, lon2, h2, terrain)
        got = engine.check_access_straight_line(lat1, lon1, h1, lat2, lon2, h2, terrain)
        assert got.visible == want[0] and got.blocking_point == want[1], (lat1, lon1, h1, lat2, lon2, h2, got, want)
        if want[2] is not None:
            assert abs(got.blocking_height_m - want[2]) <= 1e-9, (got, want)
            on_edit = not math.isnan(reference_edit_height(terrain, *want[1]))
            outcomes["edit" if on_edit else "base"] += 1
        else:
            outcomes["clear"] += 1
    assert min(outcomes.values()) >= 20, outcomes
    pick = rng.integers(0, len(centres), 20000)
    la = centres[pick, 0] + rng.normal(0, 0.003, 20000)
    lo = centres[pick, 1] + rng.normal(0, 0.003, 20000)
    fast = terrain.edit_heights_m(la, lo)
    slow = np.array([reference_edit_height(terrain, a, b) for a, b in zip(la.tolist(), lo.tolist())])
    assert np.array_equal(fast, slow, equal_nan=True) and np.isfinite(fast).sum() > 1000
    print(f"fast straight-line check equals the per-point reference on 600 paths {outcomes}")
    check_block_maxima(terrain)
    check_near_grid_skip(terrain)


def reference_block_maxima(terrain, key, block):
    """edit_block_maxima as it was before the fast path: the whole tile reduced to blocks, every block with a
    written post kept, in row-major block order."""
    raster = terrain.edit_tiles[key]
    heights = raster._clean(np.asarray(raster._open()))
    n = 540 // block
    work = np.where(np.isnan(heights), -np.inf, heights).reshape(n, block, n, block).transpose(0, 2, 1, 3)
    work = work.reshape(n, n, block * block)
    best = work.argmax(axis=2)
    top = np.take_along_axis(work, best[..., None], axis=2)[..., 0]
    rows = np.arange(n)[:, None] * block + best // block
    cols = np.arange(n)[None, :] * block + best % block
    keep = np.isfinite(top)
    lats_axis, lons_axis = tile_axes(key)
    return lats_axis[rows[keep]], lons_axis[cols[keep]], top[keep]


def check_block_maxima(terrain):
    """edit_block_maxima (which reduces only the blocks around written posts) equals the whole-tile reduction
    for every edit tile and every block size."""
    for key in terrain.edit_tiles:
        for block in tm._BLOCK_SIZES:
            got, want = terrain.edit_block_maxima(key, block), reference_block_maxima(terrain, key, block)
            assert all(np.array_equal(g, w) for g, w in zip(got, want)), (key, block)


def check_near_grid_skip(terrain):
    """An antenna 3.7 km from a hill, inside the hill's edit tile but farther than 2.5 km from any written post:
    its table, built with the 7 m near grid skipped (no written post within reach), equals the table built with
    the near grid forced on."""
    lat, lon = 13.145, 77.055  # the tile of the hill at (13.11, 77.08)
    assert tile_key(lat, lon) in terrain.edit_tiles
    real = tm._written_within
    assert not real(lat, lon, terrain, tm.NEAR_RANGE_M + 100.0)
    skipped = tm.build_horizon_table(lat, lon, 90.0, terrain)
    tm._written_within = lambda *args: True
    try:
        forced = tm.build_horizon_table(lat, lon, 90.0, terrain)
    finally:
        tm._written_within = real
    assert np.array_equal(skipped.angles_deg, forced.angles_deg) and np.array_equal(skipped.ridge, forced.ridge)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        check_berms(Path(name))
        check_pit_through_ridge(Path(name))
        check_fast_equals_reference(Path(name))
    check_no_edits_unchanged()
    print("TERRAIN_EDIT_LOS_OK")
