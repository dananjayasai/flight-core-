"""Checks E2's line of sight over edited ground (spec 4.4, 11): a berm 0.6, 5, 50 and 150 km from an antenna
blocks a target whose line passes just under its crest and clears one just over it, in both the horizon
table (terrain_mask.build_horizon_table + required_elevation_deg) and the straight-line check
(engine.check_access_straight_line), on three bearings across the berm, and the two agree. The margin
grows with distance (1, 1, 3, 10 m), because the two methods place points by different (both approximate)
geometry. A blocked straight-line reading names a point on the berm. A pit cut through a ridge opens the
view the ridge closed. Without edit tiles the table equals today's. Prints TERRAIN_EDIT_LOS_OK."""

import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import numpy as np

from fgcore.los import engine, terrain_edits as te, terrain_mask as tm
from fgcore.los.earth_model import curvature_drop_m, elevation_angle_deg
from fgcore.los.layered_terrain import LayeredTerrain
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


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        check_berms(Path(name))
        check_pit_through_ridge(Path(name))
    check_no_edits_unchanged()
    print("TERRAIN_EDIT_LOS_OK")
