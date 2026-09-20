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
fgcore/scene3d/terrain_prep/README.md for setup) - it is never imported
by the running FlightCore app itself, only by this offline tile-
generation tooling. The tiles this script's output eventually feeds into
(via build_quantized_mesh.py) ARE committed/shipped with the app, the
same way fgcore/data/tile_cache/ already is for the 2D map - an end user
running FlightCore never needs rasterio or this Python version at all.
"""

import argparse
import os

import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

SRTM_GL1_VRT_URL = "/vsicurl/https://opentopography.s3.sdsc.edu/raster/SRTM_GL1/SRTM_GL1_srtm.vrt"


def fetch_srtm_geotiff(min_lon: float, min_lat: float, max_lon: float, max_lat: float, out_path: str) -> None:
    """Writes a GeoTIFF crop of the given WGS84 bounding box to out_path."""
    with rasterio.open(SRTM_GL1_VRT_URL) as src:
        # The VRT is already EPSG:4326, same as the box we're given -
        # transform_bounds is a no-op here but keeps this correct if the
        # source ever changes projection.
        window_bounds = transform_bounds("EPSG:4326", src.crs, min_lon, min_lat, max_lon, max_lat)
        window = from_bounds(*window_bounds, transform=src.transform)
        data = src.read(1, window=window)
        transform = src.window_transform(window)

        profile = src.profile.copy()
        profile.update(
            driver="GTiff",  # src.profile's own driver is "VRT" - not writable directly
            height=data.shape[0],
            width=data.shape[1],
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
