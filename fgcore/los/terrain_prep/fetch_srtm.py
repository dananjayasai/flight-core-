"""Crops a lat/lon bounding box out of OpenTopography's public SRTM_GL1
mirror (global, ~30m/1 arc-sec resolution - the same data USGS/NASA
distribute natively in DTED Level 2 format, per architecture.md) into a
local GeoTIFF cache, without needing any account/API key: the public
S3-hosted VRT mosaic is openly readable over HTTP via GDAL's /vsicurl/
virtual filesystem, and rasterio only ever pulls the byte ranges actually
covered by the requested box - not the whole global dataset.

OFFLINE-TOOLING NOTE: this needs `rasterio`, which does not yet publish
Windows wheels for Python 3.14 (this project's own Python version) and
needs a C++ compiler to build from source on Windows. Run this with the
dedicated Python 3.12 environment instead (see
fgcore/los/terrain_prep/README.md for setup) - it is never imported
by the running FlightCore app itself, only by this offline tile-
generation tooling. The GeoTIFF this script produces feeds into
export_elevation_grid.py, whose own .npz output IS committed/shipped
with the app (fgcore/los/data/), the same way fgcore/data/tile_cache/
already is for the 2D map - an end user running FlightCore never needs
rasterio or this Python version at all.
"""

import argparse
import os

import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_bounds as transform_from_bounds
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds as window_from_bounds

SRTM_GL1_VRT_URL = "/vsicurl/https://opentopography.s3.sdsc.edu/raster/SRTM_GL1/SRTM_GL1_srtm.vrt"

# Caps the longer side of the fetched crop to this many pixels,
# downsampling (Resampling.average - cheap, and appropriate for
# elevation data, unlike nearest/bilinear which can alias sharp
# features) via GDAL's own windowed resampled read, rather than ever
# materializing a full-resolution read in memory first. SRTM_GL1's
# native 30m/pixel is massively finer than anything
# build_quantized_mesh.py's own 33-vertex-per-tile mesh density actually
# uses (at zoom 9, its own ~0.35deg tiles only need roughly ~1.2km
# vertex spacing) - decimating a LARGE requested box (a whole state or
# several) down to this cap still leaves source resolution several
# times finer than the mesh needs, while keeping peak memory bounded
# regardless of how big a box is requested (a sub-continent-sized box
# at native 30m would otherwise need several GB RAM just for one read -
# a real risk on a machine with 15GB total, most of it already in use,
# confirmed before this was added). A small box (e.g. the original
# Delhi validation patch) never approaches this cap - scale works out to
# 1.0, the exact same full-resolution read as before this change.
MAX_DIMENSION_PX = 8000


def fetch_srtm_geotiff(
    min_lon: float, min_lat: float, max_lon: float, max_lat: float, out_path: str,
    source_url: str = SRTM_GL1_VRT_URL,
) -> None:
    """Writes a GeoTIFF crop of the given WGS84 bounding box to out_path -
    downsampled (see MAX_DIMENSION_PX) only if the box is large enough
    that a full-resolution read would need more memory than this machine
    comfortably has. source_url defaults to the real SRTM_GL1_VRT_URL;
    overridable so tests can point this at a small local synthetic
    raster instead of a real network fetch."""
    with rasterio.open(source_url) as src:
        # The VRT is already EPSG:4326, same as the box we're given -
        # transform_bounds is a no-op here but keeps this correct if the
        # source ever changes projection.
        window_bounds = transform_bounds("EPSG:4326", src.crs, min_lon, min_lat, max_lon, max_lat)
        window = window_from_bounds(*window_bounds, transform=src.transform)
        native_height = max(1, round(window.height))
        native_width = max(1, round(window.width))
        scale = min(1.0, MAX_DIMENSION_PX / max(native_height, native_width))
        out_height = max(1, round(native_height * scale))
        out_width = max(1, round(native_width * scale))

        data = src.read(1, window=window, out_shape=(out_height, out_width), resampling=Resampling.average)
        # Built directly from the requested bounds and the OUTPUT shape,
        # not scaled from src.window_transform(window) - correct
        # regardless of how much decimation (if any) happened above,
        # with no separate scale-factor algebra to get wrong.
        transform = transform_from_bounds(*window_bounds, out_width, out_height)

        profile = src.profile.copy()
        profile.update(
            driver="GTiff",  # src.profile's own driver is "VRT" - not writable directly
            height=out_height,
            width=out_width,
            transform=transform,
            compress="deflate",
        )
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(data, 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-lon", type=float, required=True)
    parser.add_argument("--min-lat", type=float, required=True)
    parser.add_argument("--max-lon", type=float, required=True)
    parser.add_argument("--max-lat", type=float, required=True)
    parser.add_argument("--out", required=True, help="Output GeoTIFF path")
    args = parser.parse_args()

    fetch_srtm_geotiff(args.min_lon, args.min_lat, args.max_lon, args.max_lat, args.out)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
