"""ElevationGrid - loads a plain numpy elevation grid (.npz) exported
offline by fgcore/scene3d/terrain_prep/export_elevation_grid.py, and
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

from pathlib import Path

import numpy as np

# The only elevation data that exists today - the small Delhi validation
# patch (see architecture.md). MainWindow loads this once; a future full-
# India build would add more grids here (or one bigger one) rather than
# changing how any of this module works.
DEFAULT_ELEVATION_GRID_PATH = Path(__file__).resolve().parent / "data" / "delhi_elevation.npz"


class ElevationGrid:
    def __init__(self, npz_path: str | Path):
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
