"""ElevationGrid - loads a plain numpy elevation grid (.npz) exported
offline by fgcore/los/terrain_prep/export_elevation_grid.py, and
answers "what's the ground height here" / "is this point inside real
data at all" without rasterio (which has no Windows wheel for
FlightCore's own Python version, so it can never be a runtime dependency
of the main app - only of the separate offline terrain-prep environment).

The affine transform stored in the .npz maps (col, row) -> (lon, lat):
    lon = a*col + b*row + c
    lat = d*col + e*row + f
Going the other way (the direction this module actually needs) means
inverting that 2x2 linear system - ordinary numpy, no GDAL/rasterio
required to use an already-exported grid, only to build one.
"""

import math
from pathlib import Path

import numpy as np

# The small Delhi validation patch (see architecture.md). Since session
# 111 most terrain comes from DTED tiles instead (fgcore/los/dted.py,
# terrain_data/dted/); MainWindow hands this grid to TerrainLibrary as
# the fallback for points no DTED tile covers.
DEFAULT_ELEVATION_GRID_PATH = Path(__file__).resolve().parent / "data" / "delhi_elevation.npz"


class ElevationGrid:
    def __init__(self, npz_path: str | Path):
        self.path = Path(npz_path)
        data = np.load(npz_path)
        self._heights: np.ndarray = data["heights"]
        a, b, c, d, e, f = (float(v) for v in data["transform"])
        self._a, self._b, self._c, self._d, self._e, self._f = a, b, c, d, e, f
        self._det = a * e - b * d
        if self._det == 0:
            raise ValueError(f"{npz_path}: degenerate affine transform (determinant is 0)")

        rows, cols = self._heights.shape
        # Real-data bounding box in lon/lat, computed from all four corner
        # pixels (not assumed to be axis-aligned min/max of just two
        # corners) so it's correct even for a transform with a rotation/
        # shear term, not just the common north-up case.
        lons = []
        lats = []
        for row, col in ((0, 0), (0, cols), (rows, 0), (rows, cols)):
            lons.append(a * col + b * row + c)
            lats.append(d * col + e * row + f)
        self.min_lon, self.max_lon = min(lons), max(lons)
        self.min_lat, self.max_lat = min(lats), max(lats)

    def has_coverage(self, lat: float, lon: float) -> bool:
        """True if (lat, lon) falls inside this grid's real source data -
        callers must check this before trusting height_m's result for
        anything beyond a rough edge-clamped guess (see height_m)."""
        return self.min_lon <= lon <= self.max_lon and self.min_lat <= lat <= self.max_lat

    def _row_col(self, lat: float, lon: float) -> tuple[int, int]:
        col = (self._e * (lon - self._c) - self._b * (lat - self._f)) / self._det
        row = (self._a * (lat - self._f) - self._d * (lon - self._c)) / self._det
        row_i = int(np.clip(round(row), 0, self._heights.shape[0] - 1))
        col_i = int(np.clip(round(col), 0, self._heights.shape[1] - 1))
        return row_i, col_i

    def height_m(self, lat: float, lon: float) -> float:
        """Nearest-neighbor ground height in meters. Silently clamps to
        the grid's own edge for a point outside has_coverage() (the same
        edge-clamp behavior build_quantized_mesh.py's own terrain-tile
        mesh already uses for the same reason) rather than raising -
        callers that need to distinguish "real data" from "clamped guess"
        must call has_coverage() themselves first."""
        row_i, col_i = self._row_col(lat, lon)
        return float(self._heights[row_i, col_i])

    def covers_many(self, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Vectorised has_coverage."""
        return (lons >= self.min_lon) & (lons <= self.max_lon) & (lats >= self.min_lat) & (lats <= self.max_lat)

    def heights_m(self, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Vectorised height_m: the same affine inverse, nearest pixel (rint) and edge clamp."""
        lats = np.asarray(lats, dtype=np.float64)
        lons = np.asarray(lons, dtype=np.float64)
        col = (self._e * (lons - self._c) - self._b * (lats - self._f)) / self._det
        row = (self._a * (lats - self._f) - self._d * (lons - self._c)) / self._det
        row_i = np.clip(np.rint(row), 0, self._heights.shape[0] - 1).astype(np.intp)
        col_i = np.clip(np.rint(col), 0, self._heights.shape[1] - 1).astype(np.intp)
        return self._heights[row_i, col_i].astype(np.float64)

    def post_spacing_m(self, lat: float, lon: float) -> float:
        """The grid's pixel size in metres: the larger of the two axis steps in degrees x 111,320 m."""
        return max(math.hypot(self._a, self._d), math.hypot(self._b, self._e)) * 111_320.0

    def grid_heights(self, lats_1d, lons_1d) -> np.ndarray:
        """Heights on the grid lats_1d x lons_1d by heights_m (nearest pixel): the bundled grid is a small
        validation patch, so bilinear blending is not worth its code here."""
        lon_g, lat_g = np.meshgrid(np.asarray(lons_1d, dtype=np.float64), np.asarray(lats_1d, dtype=np.float64))
        return self.heights_m(lat_g, lon_g)
