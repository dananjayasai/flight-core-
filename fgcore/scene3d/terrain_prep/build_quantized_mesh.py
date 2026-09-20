"""Builds a self-hosted Cesium quantized-mesh terrain tile set from a
cached SRTM GeoTIFF (see fetch_srtm.py), using Cesium's standard
GeographicTilingScheme (EPSG:4326, TMS y-ordering - y=0 is the
southernmost row, 2 root tiles at zoom 0) so CesiumTerrainProvider's own
defaults apply with no extra configuration needed on the JS side.

Regular-grid meshes, not Delatin-simplified TINs: pydelatin (the usual
mesh-simplification step in most quantized-mesh pipelines) has no
Windows wheel at any Python version and needs a C++ compiler to build
from source - avoided entirely rather than adding that requirement.
Larger tile files and less adaptive compression than a fully simplified
pipeline would produce, but correct, and Cesium's own quadtree level-of-
detail (more, smaller tiles at higher zoom) still gives reasonable
results.

Same offline-tooling note as fetch_srtm.py: run this with the dedicated
Python 3.12 environment (see fgcore/scene3d/terrain_prep/README.md), not
FlightCore's own Python. The generated .terrain/layer.json files are
committed/shipped with the app afterward - an end user never needs this
script or its dependencies.

FIRST VALIDATION PASS ONLY: generates tiles at a single zoom level
covering the given bounding box, not a full multi-level pyramid (that
needs coarser parent levels too, for smooth zoom-out - a real follow-up
once this core mechanism is confirmed working end to end).
"""

import argparse
import json
import math
import os

import numpy as np
import quantized_mesh_encoder
import rasterio

GRID_SIZE = 32  # vertices per tile edge is GRID_SIZE + 1 (33x33) - a moderate, not-yet-tuned density


def tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """(min_lon, min_lat, max_lon, max_lat) for tile (z, x, y) under
    Cesium's GeographicTilingScheme: EPSG:4326, TMS (y=0 is the
    southernmost row), 2 root tiles wide at z=0 - matches
    CesiumTerrainProvider's own default assumption, so layer.json needs
    no explicit tilingScheme override."""
    num_cols = 2 ** (z + 1)
    num_rows = 2 ** z
    lon_step = 360.0 / num_cols
    lat_step = 180.0 / num_rows
    min_lon = -180.0 + x * lon_step
    min_lat = -90.0 + y * lat_step
    return min_lon, min_lat, min_lon + lon_step, min_lat + lat_step


def tiles_covering_bounds(min_lon: float, min_lat: float, max_lon: float, max_lat: float, z: int) -> list[tuple[int, int]]:
    num_cols = 2 ** (z + 1)
    num_rows = 2 ** z
    lon_step = 360.0 / num_cols
    lat_step = 180.0 / num_rows
    x0 = int(math.floor((min_lon + 180.0) / lon_step))
    x1 = int(math.floor((max_lon + 180.0) / lon_step - 1e-9))
    y0 = int(math.floor((min_lat + 90.0) / lat_step))
    y1 = int(math.floor((max_lat + 90.0) / lat_step - 1e-9))
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def build_tile_mesh(src: "rasterio.DatasetReader", band: np.ndarray, min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> tuple[np.ndarray, np.ndarray]:
    """Samples a (GRID_SIZE+1)x(GRID_SIZE+1) regular grid of heights from
    band over the given bounds via src's own georeferencing (correct
    regardless of how the source GeoTIFF's native resolution compares to
    this tile's own vertex density), returning (positions Nx3 of
    [lon_deg, lat_deg, height_m], triangle indices Mx3)."""
    n = GRID_SIZE + 1
    lons = np.linspace(min_lon, max_lon, n)
    lats = np.linspace(max_lat, min_lat, n)  # north (index 0) to south, plain image row order
    lon_grid, lat_grid = np.meshgrid(lons, lats)  # lon_grid[i, j] == lons[j]; lat_grid[i, j] == lats[i]

    rows, cols = rasterio.transform.rowcol(src.transform, lon_grid.ravel(), lat_grid.ravel())
    rows = np.clip(np.asarray(rows), 0, src.height - 1)
    cols = np.clip(np.asarray(cols), 0, src.width - 1)
    heights = band[rows, cols].astype(np.float64).reshape(n, n)

    positions = np.column_stack([lon_grid.ravel(), lat_grid.ravel(), heights.ravel()])

    # Vertex index for grid cell (i, j) is i*n+j (matches the row-major
    # .ravel() order above). Winding chosen so the surface normal points
    # away from the Earth's center (outward/up) when lon increases
    # rightward and lat increases upward - verified against the standard
    # CCW-from-above convention, not assumed.
    ii, jj = np.meshgrid(np.arange(n - 1), np.arange(n - 1), indexing="ij")
    top_left = (ii * n + jj).ravel()
    top_right = top_left + 1
    bottom_left = ((ii + 1) * n + jj).ravel()
    bottom_right = bottom_left + 1
    tri1 = np.column_stack([top_left, bottom_left, top_right])
    tri2 = np.column_stack([top_right, bottom_left, bottom_right])
    triangles = np.vstack([tri1, tri2]).astype(np.uint32)
    return positions, triangles


def build_tileset(geotiff_path: str, out_dir: str, min_zoom: int, max_zoom: int) -> None:
    # Cesium's client-side terrain loading walks the quadtree from the
    # root down, consulting layer.json's per-level `available` ranges at
    # each step to decide whether to descend further - a leaf level with
    # no ancestor levels present is never reached at all (confirmed by
    # testing: sampling against a layer.json with only one, high, zoom
    # level silently returned ellipsoid height 0 instead of ever fetching
    # the real tile). Every level from min_zoom up through max_zoom must
    # therefore actually exist, even though the coarser ones cover far
    # more area than the source GeoTIFF crop (build_tile_mesh's own
    # edge-clamping just repeats the nearest real height into that extra
    # area - fine for a small validation region, not real coverage).
    available_by_level = []
    with rasterio.open(geotiff_path) as src:
        band = src.read(1)
        src_bounds = src.bounds
        total_tiles = 0
        for zoom in range(min_zoom, max_zoom + 1):
            tiles = tiles_covering_bounds(src_bounds.left, src_bounds.bottom, src_bounds.right, src_bounds.top, zoom)
            for x, y in tiles:
                min_lon, min_lat, max_lon, max_lat = tile_bounds(zoom, x, y)
                positions, triangles = build_tile_mesh(src, band, min_lon, min_lat, max_lon, max_lat)

                tile_dir = os.path.join(out_dir, str(zoom), str(x))
                os.makedirs(tile_dir, exist_ok=True)
                tile_path = os.path.join(tile_dir, f"{y}.terrain")
                # Written UNCOMPRESSED - gzip compression of .terrain
                # tiles is optional per the quantized-mesh spec (Cesium
                # auto-detects the gzip magic bytes and falls back to
                # reading the tile as plain/uncompressed if absent), and
                # two different gzip-header issues in a row (an embedded
                # filename field, still unresolved even after removing
                # it) pointed at real, hard-to-pin-down incompatibility
                # between Python's gzip output and whatever decompressor
                # CesiumJS bundles in this specific embedding
                # environment. Removing gzip removes that whole class of
                # bug outright - at only a few KB per tile, the bandwidth
                # cost of skipping compression is negligible for this
                # validation-scale dataset (real-world size becomes worth
                # revisiting once full-India generation is in scope).
                with open(tile_path, "wb") as f:
                    quantized_mesh_encoder.encode(f, positions, triangles, bounds=(min_lon, min_lat, max_lon, max_lat))

            xs = [x for x, _ in tiles]
            ys = [y for _, y in tiles]
            # CesiumTerrainProvider's own layer.json parser flips the Y
            # axis when building its internal TileAvailability index:
            # yStart = numYTiles - endY - 1, yEnd = numYTiles - startY - 1
            # (confirmed against Cesium's own source, not assumed) - so a
            # layer.json written with our own TMS y-values directly (y=0
            # south, matching the actual {y}.terrain file/URL scheme)
            # gets internally re-stored at the WRONG row, and
            # isTileAvailable() then reports every real tile as
            # unavailable even though the file itself fetches fine.
            # Pre-flipping here cancels that out so the final stored
            # availability matches our real TMS tile rows.
            num_rows_at_level = 2 ** zoom
            available_by_level.append(
                [
                    {
                        "startX": min(xs),
                        "startY": num_rows_at_level - max(ys) - 1,
                        "endX": max(xs),
                        "endY": num_rows_at_level - min(ys) - 1,
                    }
                ]
            )
            total_tiles += len(tiles)

        layer = {
            "tilejson": "2.1.0",
            "format": "quantized-mesh-1.0",
            "version": "1.0.0",
            "scheme": "tms",
            "tiles": ["{z}/{x}/{y}.terrain"],
            "projection": "EPSG:4326",
            "minzoom": min_zoom,
            "maxzoom": max_zoom,
            "available": available_by_level,
        }
        with open(os.path.join(out_dir, "layer.json"), "w", encoding="utf-8") as f:
            json.dump(layer, f, indent=2)

        print(f"Wrote {total_tiles} tile(s) across zoom {min_zoom}-{max_zoom} to {out_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geotiff", required=True, help="Input GeoTIFF from fetch_srtm.py")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--min-zoom", type=int, default=0)
    parser.add_argument("--zoom", type=int, required=True, help="Maximum (leaf) zoom level to generate")
    args = parser.parse_args()
    build_tileset(args.geotiff, args.out_dir, args.min_zoom, args.zoom)


if __name__ == "__main__":
    main()
