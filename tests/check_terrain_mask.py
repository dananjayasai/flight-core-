"""Checks fgcore/los/terrain_mask.py (E3 spec section 3): the horizon table against the analytic
smooth-earth horizon, a synthetic ridge, the near-target rule, ridge points, cut ranges, the vectorised
terrain reads, old-vs-new agreement on smooth terrain and the timing targets. Prints TERRAIN_MASK_OK."""

import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.los import terrain_mask as tm
from fgcore.los.earth_model import EFFECTIVE_EARTH_RADIUS_M, elevation_angle_deg
from fgcore.los.engine import AzElMask, check_access_from_mask
from fgcore.mapping.geo import destination_point_deg


class FlatTerrain:
    """Sea level everywhere, but reports coverage, with a 90 m post spacing."""

    def has_coverage(self, lat, lon):
        return True

    def height_m(self, lat, lon):
        return 0.0

    def heights_m(self, lats, lons):
        return np.zeros(np.shape(lats))

    def post_spacing_m(self, lat, lon):
        return 90.0


class RidgeTerrain(FlatTerrain):
    """A 500 m high ridge band between 20 and 21 km north of (12, 77), across every longitude
    (latitude test only, so it blocks bearings near north and nothing near south)."""
    LAT0 = 12.0

    def _h(self, lats):
        d_km = (np.asarray(lats) - self.LAT0) * 111.195
        return np.where((d_km >= 20.0) & (d_km <= 21.0), 500.0, 0.0)

    def height_m(self, lat, lon):
        return float(self._h(lat))

    def heights_m(self, lats, lons):
        return self._h(lats)


def check_sample_ranges():
    ranges = tm.sample_ranges_m(90.0, 100_000.0)
    assert ranges[0] == 90.0 and ranges[-1] == 100_000.0
    steps = np.diff(ranges)
    assert np.all(steps > 0)
    # Near the emitter the step is the post spacing; at 50 km it is 50 km x 0.5 deg in radians.
    assert abs(steps[0] - 90.0) < 1e-9
    i = np.searchsorted(ranges, 50_000.0)
    assert abs(steps[i] - ranges[i] * math.radians(0.5)) < 1.0
    assert abs(tm.mask_range_m(0.0) - math.sqrt(2 * EFFECTIVE_EARTH_RADIUS_M * 20000.0)) < 1e-6


def check_destination_points_match_scalar():
    lats, lons = tm.destination_points(12.0, 77.0, np.array([0.0, 37.5, 200.0]), np.array([1000.0, 250_000.0]))
    for i, b in enumerate((0.0, 37.5, 200.0)):
        for k, r in enumerate((1000.0, 250_000.0)):
            lat, lon = destination_point_deg(12.0, 77.0, b, r / 1000.0)
            assert abs(lats[i, k] - lat) < 1e-9 and abs(lons[i, k] - lon) < 1e-9


def check_flat_table_matches_analytic_horizon():
    table = tm.build_horizon_table(12.0, 77.0, 30.0, FlatTerrain())
    assert table.angles_deg.shape == (720, table.n_range) and table.ridge.shape == (720, table.n_range)
    assert np.all(np.diff(table.angles_deg, axis=1) >= 0)  # running maximum never falls
    # On a smooth earth the highest angle to sea level is at the antenna's horizon distance.
    horizon_m = math.sqrt(2 * EFFECTIVE_EARTH_RADIUS_M * 30.0)
    expected = elevation_angle_deg(30.0, 0.0, horizon_m)
    for az in (0.0, 91.5, 359.5):
        assert abs(table.angles_deg[int(az / 0.5), -1] - expected) < 0.01


def check_parked_mast_case_visible():
    # 100 m mast on flat ground, 50 m target 600 m away: the line clears the ground (RWR link physics note).
    mask = AzElMask(12.0, 77.0, 100.0, FlatTerrain())
    lat, lon = destination_point_deg(12.0, 77.0, 45.0, 0.6)
    assert check_access_from_mask(mask, lat, lon, 50.0).visible


def check_ridge_blocks_and_reports_ridge():
    table = tm.build_horizon_table(RidgeTerrain.LAT0, 77.0, 30.0, RidgeTerrain())
    mask = AzElMask.from_table(table, has_terrain=True)
    # 100 m target 40 km north: behind the ridge, blocked; the ridge point is 20-21 km north at 500 m.
    lat, lon = destination_point_deg(12.0, 77.0, 0.0, 40.0)
    reading = check_access_from_mask(mask, lat, lon, 100.0)
    assert not reading.visible
    rlat, rlon = reading.blocking_point
    ridge_km = (rlat - 12.0) * 111.195
    assert 19.9 <= ridge_km <= 21.1, ridge_km
    assert abs(reading.blocking_height_m - 500.0) < 5.0, reading.blocking_height_m
    # Near target in front of the ridge (10 km north, 10 m up): visible.
    lat, lon = destination_point_deg(12.0, 77.0, 0.0, 10.0)
    assert check_access_from_mask(mask, lat, lon, 10.0).visible
    # Same 40 km target due south (no ridge): visible.
    lat, lon = destination_point_deg(12.0, 77.0, 180.0, 40.0)
    assert check_access_from_mask(mask, lat, lon, 100.0).visible
    # A ray north at +2.0 deg clears the ridge (about 750 m up at 20 km); at +0.3 deg it hits it at about 20 km.
    assert tm.cut_range_m(table, 0.0, 2.0) == float("inf")
    cut = tm.cut_range_m(table, 0.0, 0.3)
    assert 19_900.0 <= cut <= 21_100.0, cut
    # height_along inverts elevation_angle_deg.
    assert abs(elevation_angle_deg(30.0, tm.height_along(30.0, 20_000.0, 1.2), 20_000.0) - 1.2) < 1e-9


def check_vectorised_heights_match_scalar():
    from fgcore.los.dted import TerrainLibrary
    lib = TerrainLibrary(["terrain_data/dted"])
    if not lib.tiles:
        print("  (no DTED under terrain_data/dted: vectorised read check skipped)")
        return
    tile = lib.tiles[0]
    rng = np.random.default_rng(1)
    lats = tile.origin_lat - 0.5 + rng.random(2000) * 2.0
    lons = tile.origin_lon - 0.5 + rng.random(2000) * 2.0
    many = lib.heights_m(lats, lons)
    for i in range(0, 2000, 37):
        assert many[i] == lib.height_m(lats[i], lons[i]), (lats[i], lons[i])
    assert lib.post_spacing_m(tile.origin_lat + 0.5, tile.origin_lon + 0.5) > 0
    lib.close()


def check_old_and_new_agree_on_smooth_earth():
    import tests.legacy_azel_mask as legacy
    old = legacy.AzElMask(12.0, 77.0, 30.0, FlatTerrain())
    new = AzElMask(12.0, 77.0, 30.0, FlatTerrain())
    for az in (0.0, 44.0, 180.0, 300.0):
        for r_km in (5.0, 12.0, 30.0, 49.0):  # the old 0.5 km steps differ more than 0.05 deg closer in
            assert abs(old.required_elevation_deg(az, r_km) - new.required_elevation_deg(az, r_km)) < 0.05


def check_timing():
    from fgcore.los.dted import TerrainLibrary
    lib = TerrainLibrary(["terrain_data/dted"])
    site = (lib.tiles[0].origin_lat + 0.5, lib.tiles[0].origin_lon + 0.5) if lib.tiles else (12.0, 77.0)
    tm.build_horizon_table(site[0], site[1], 30.0, lib)  # warm the file cache
    best = min(_timed(lambda: tm.build_horizon_table(site[0], site[1], 30.0, lib)) for _ in range(2))
    print(f"  build 720 x {tm.sample_ranges_m(90.0, tm.mask_range_m(30.0)).size} table: {best * 1000:.0f} ms")
    assert best <= 1.5, best
    table = tm.build_horizon_table(site[0], site[1], 30.0, lib)
    calls = 20000
    t = _timed(lambda: [tm.required_elevation_deg(table, (i * 0.37) % 360.0, 1000.0 + i * 13.0)
                        for i in range(calls)])
    print(f"  required_elevation_deg: {t / calls * 1e6:.1f} us")
    assert t / calls <= 20e-6
    lib.close()


def _timed(fn) -> float:
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


if __name__ == "__main__":
    check_sample_ranges()
    check_destination_points_match_scalar()
    check_flat_table_matches_analytic_horizon()
    check_parked_mast_case_visible()
    check_ridge_blocks_and_reports_ridge()
    check_vectorised_heights_match_scalar()
    check_old_and_new_agree_on_smooth_earth()
    check_timing()
    print("TERRAIN_MASK_OK")
