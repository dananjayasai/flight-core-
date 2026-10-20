"""Builds a self-hosted Cesium quantized-mesh terrain tile set from a
cached SRTM GeoTIFF (see fetch_srtm.py) or any other raster rasterio/GDAL
can open - including a DTED .dt1/.dt2 file, GDAL's DTED driver needs no
extra setup - using Cesium's standard GeographicTilingScheme (EPSG:4326,
TMS y-ordering - y=0 is the southernmost row, 2 root tiles at zoom 0) so
CesiumTerrainProvider's own defaults apply with no extra configuration
needed on the JS side.

--geotiff accepts more than one path (see _open_source): adjacent tiles
(e.g. several DTED cells covering a larger area than any one 1x1-degree
file) are mosaicked into one raster via rasterio.merge before building
tiles, so the rest of this module always deals with a single coherent
source regardless of how many files were actually passed in.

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
import contextlib
import json
import math
import os

import numpy as np
import quantized_mesh_encoder
import rasterio
import rasterio.io
import rasterio.merge

GRID_SIZE = 32  # vertices per tile edge is GRID_SIZE + 1 (33x33) - a moderate, not-yet-tuned density

# Every zoom level up through this one gets a FLAT (build_flat_tile_mesh)
# tile generated for every (x, y) address that isn't already covered by
# real GeoTIFF data - not just the handful of tiles overlapping the
# source bounds. Without this, only a single branch of the quadtree (the
# one path leading down to the real data) has tiles at all: half the
# globe by longitude has no level-0 root tile whatsoever, so Cesium can't
# draw globe surface geometry there at all (confirmed live: renders as
# plain black/space, not even a flat ellipsoid). 2 (zoom 0-2) is a small,
# cheap set of real tiles (2 + 8 + 32 = 42 total, most of them flat
# placeholders) - enough for Cesium to always have a global root to
# descend from; the real, high-detail India-region tiles at deeper zooms
# are untouched and stay exactly as sparse as before.
GLOBAL_BASE_MAX_ZOOM = 2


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


def _mesh_from_heights(heights: np.ndarray, min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> tuple[np.ndarray, np.ndarray]:
    """Shared by build_tile_mesh/build_flat_tile_mesh - turns an already-
    sampled (n x n) height grid into (positions Nx3 of [lon_deg, lat_deg,
    height_m], triangle indices Mx3). n is read from heights.shape, not
    GRID_SIZE directly, so both callers can share this unchanged."""
    n = heights.shape[0]
    lons = np.linspace(min_lon, max_lon, n)
    lats = np.linspace(max_lat, min_lat, n)  # north (index 0) to south, plain image row order
    lon_grid, lat_grid = np.meshgrid(lons, lats)  # lon_grid[i, j] == lons[j]; lat_grid[i, j] == lats[i]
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
    return _mesh_from_heights(heights, min_lon, min_lat, max_lon, max_lat)


def build_flat_tile_mesh(min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> tuple[np.ndarray, np.ndarray]:
    """Same regular-grid mesh as build_tile_mesh, but at a constant height
    of 0 everywhere - used for the full-globe coarse base levels (see
    build_tileset's GLOBAL_BASE_MAX_ZOOM) so Cesium's terrain quadtree has
    a reachable root/ancestor tile EVERYWHERE, not only along the single
    branch leading down to the real GeoTIFF-covered region. build_tile_mesh
    itself can't be reused for this: sampling it against a source raster
    far outside that raster's own extent clamps to the nearest edge pixel
    (rasterio.transform.rowcol + np.clip in build_tile_mesh), silently
    repeating whatever real elevation sits at that raster's edge across
    the entire rest of the globe instead of reading as flat ground."""
    n = GRID_SIZE + 1
    heights = np.zeros((n, n), dtype=np.float64)
    return _mesh_from_heights(heights, min_lon, min_lat, max_lon, max_lat)


@contextlib.contextmanager
def _open_source(paths: list[str], merge_res_deg: float | None = None):
    """Yields a single rasterio dataset covering every path's own extent.

    One path (the common case: fetch_srtm.py's own output, or a single
    DTED cell): opens it directly, unchanged from this script's original
    single-file behavior. Multiple paths (e.g. several adjacent DTED
    cells that together cover a larger area than any one 1x1-degree tile,
    or two geographically distant real-terrain regions like Delhi and a
    much bigger south-India block) are mosaicked into one in-memory
    raster via rasterio.merge.merge - format-agnostic (works for GeoTIFF,
    DTED, or a mix), since merge() only needs each dataset's own
    georeferencing, not a shared driver.

    merge_res_deg matters once the inputs are geographically far apart:
    rasterio.merge.merge's own default resolution (when not given one
    explicitly) is simply the FIRST input's own pixel size, applied
    across the ENTIRE union bounding box - fine for two nearby small
    crops (Delhi+Karnataka's own combined box is modest), but a small
    high-resolution Delhi crop merged with a much larger region by that
    same rule would try to build a canvas at Delhi's own fine resolution
    across the whole gap between them, which for a large enough gap
    needs far more memory than this machine comfortably has. Passing an
    explicit, coarser merge_res_deg (matching whatever the larger input
    was already decimated to - see fetch_srtm.py's own MAX_DIMENSION_PX)
    keeps the merged canvas's pixel count bounded by its geographic
    extent instead of by its finest input's resolution."""
    if len(paths) == 1:
        with rasterio.open(paths[0]) as src:
            yield src
        return

    with contextlib.ExitStack() as stack:
        datasets = [stack.enter_context(rasterio.open(p)) for p in paths]
        merge_kwargs = {} if merge_res_deg is None else {"res": (merge_res_deg, merge_res_deg)}
        mosaic, transform = rasterio.merge.merge(datasets, **merge_kwargs)
        # A fresh, minimal profile - NOT datasets[0].profile.copy(). The
        # source's own profile can carry format-specific hints (e.g.
        # DTED's own internal blockxsize/blockysize) that are meaningless,
        # and sometimes outright invalid, for a GTiff write at this
        # mosaic's own size (confirmed directly: merging two real DTED
        # cells raised "TIFF dataset blocks must be multiples of 16" from
        # a carried-over DTED block size that doesn't divide this mosaic's
        # dimensions). Only the handful of keys a GTiff write actually
        # needs are set here, explicitly.
        profile = {
            "driver": "GTiff",
            "dtype": mosaic.dtype,
            "nodata": datasets[0].nodata,
            "crs": datasets[0].crs,
            "height": mosaic.shape[1],
            "width": mosaic.shape[2],
            "transform": transform,
            "count": mosaic.shape[0],
        }
        with rasterio.io.MemoryFile() as memfile:
            with memfile.open(**profile) as dst:
                dst.write(mosaic)
            with memfile.open() as mosaic_src:
                yield mosaic_src


def _write_tile(out_dir: str, zoom: int, x: int, y: int, positions: np.ndarray, triangles: np.ndarray, bounds: tuple[float, float, float, float]) -> None:
    tile_dir = os.path.join(out_dir, str(zoom), str(x))
    os.makedirs(tile_dir, exist_ok=True)
    tile_path = os.path.join(tile_dir, f"{y}.terrain")
    # Written UNCOMPRESSED - gzip compression of .terrain tiles is
    # optional per the quantized-mesh spec (Cesium auto-detects the gzip
    # magic bytes and falls back to reading the tile as plain/
    # uncompressed if absent), and two different gzip-header issues in a
    # row (an embedded filename field, still unresolved even after
    # removing it) pointed at real, hard-to-pin-down incompatibility
    # between Python's gzip output and whatever decompressor CesiumJS
    # bundles in this specific embedding environment. Removing gzip
    # removes that whole class of bug outright - at only a few KB per
    # tile, the bandwidth cost of skipping compression is negligible for
    # this validation-scale dataset (real-world size becomes worth
    # revisiting once full-India generation is in scope).
    with open(tile_path, "wb") as f:
        quantized_mesh_encoder.encode(f, positions, triangles, bounds=bounds)


def build_tileset(geotiff_paths: list[str], out_dir: str, min_zoom: int, max_zoom: int, merge_res_deg: float | None = None) -> None:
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
    with _open_source(geotiff_paths, merge_res_deg) as src:
        # masked=True + filled(0): a single-file source's own crop is all
        # real data by construction (fetch_srtm.py only ever windows a
        # VRT to the exact requested box), so this was always a no-op
        # there. A multi-file MOSAIC is different - its bounding
        # rectangle is the union of every input's extent, which can (and
        # for two geographically separate regions, does) contain real
        # NODATA holes INSIDE that rectangle, not just at its outer edge
        # (where build_tile_mesh's own clamping already handles it).
        # Sampling a hole without this would read the source's raw
        # NODATA sentinel (e.g. SRTM's -32768) straight through as if it
        # were a real height in meters - confirmed by direct testing
        # against a real Delhi+Karnataka mosaic before this fix existed.
        band = src.read(1, masked=True).filled(0)
        src_bounds = src.bounds
        total_tiles = 0
        for zoom in range(min_zoom, max_zoom + 1):
            tiles = tiles_covering_bounds(src_bounds.left, src_bounds.bottom, src_bounds.right, src_bounds.top, zoom)
            real_tile_set = set(tiles)
            for x, y in tiles:
                bounds = tile_bounds(zoom, x, y)
                positions, triangles = build_tile_mesh(src, band, *bounds)
                _write_tile(out_dir, zoom, x, y, positions, triangles, bounds)

            # Fills in every OTHER (x, y) at this level with a flat
            # placeholder, up through GLOBAL_BASE_MAX_ZOOM only - see that
            # constant's own comment for why this is needed at all (a
            # missing root tile for an entire hemisphere renders as
            # plain black, not flat ground) and why it stays capped to a
            # handful of coarse levels (deeper levels would mean
            # generating most of the globe at real resolution, defeating
            # the point of a small regional validation patch).
            if zoom <= GLOBAL_BASE_MAX_ZOOM:
                num_cols = 2 ** (zoom + 1)
                num_rows = 2 ** zoom
                for x in range(num_cols):
                    for y in range(num_rows):
                        if (x, y) in real_tile_set:
                            continue
                        bounds = tile_bounds(zoom, x, y)
                        positions, triangles = build_flat_tile_mesh(*bounds)
                        _write_tile(out_dir, zoom, x, y, positions, triangles, bounds)
                        tiles.append((x, y))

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
    parser.add_argument(
        "--geotiff",
        required=True,
        nargs="+",
        help="Input GeoTIFF (from fetch_srtm.py) or your own raster(s) - anything rasterio/GDAL can "
        "open, e.g. a DTED .dt1/.dt2 file. Pass more than one path to mosaic adjacent tiles "
        "(e.g. several DTED cells) into one coverage area before building tiles.",
    )
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--min-zoom", type=int, default=0)
    parser.add_argument("--zoom", type=int, required=True, help="Maximum (leaf) zoom level to generate")
    parser.add_argument(
        "--merge-res-deg", type=float, default=None,
        help="Only matters with multiple --geotiff paths that are geographically far apart (e.g. Delhi "
        "plus a much bigger, separately-fetched region) - see _open_source's own docstring. Without "
        "this, merging a small high-resolution crop with a much larger one builds the WHOLE combined "
        "canvas at the small crop's own fine resolution, which can need far more memory than expected.",
    )
    args = parser.parse_args()
    build_tileset(args.geotiff, args.out_dir, args.min_zoom, args.zoom, args.merge_res_deg)


if __name__ == "__main__":
    main()
