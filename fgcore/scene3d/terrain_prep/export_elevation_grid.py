"""Exports a plain numpy elevation grid (.npz) from a cached SRTM GeoTIFF
(see fetch_srtm.py), for the LOS engine (fgcore/los/) to read at runtime
via plain numpy - rasterio itself has no Windows wheel for FlightCore's
own Python version, so it can only ever be used here, in the dedicated
offline terrain-prep environment (see this directory's README.md), never
inside the main app's process.

Same offline-tooling note as fetch_srtm.py/build_quantized_mesh.py: run
this with the dedicated Python 3.12 environment, not FlightCore's own
Python. The generated .npz is committed/shipped with the app afterward -
an end user never needs this script or rasterio at all.

Stores the raw height band plus the GeoTIFF's own affine transform
coefficients (a, b, c, d, e, f, where lon = a*col + b*row + c and
lat = d*col + e*row + f) - fgcore/los/elevation_grid.py inverts this
2x2 linear system itself with plain numpy to go from (lat, lon) back to
(row, col), so no rasterio/GDAL dependency is needed to actually USE the
exported grid, only to build it."""

import argparse

import numpy as np
import rasterio


def export_elevation_grid(geotiff_path: str, out_path: str) -> None:
    with rasterio.open(geotiff_path) as src:
        # float32 (not float64): halves the file size for a quantity
        # (elevation in meters) where sub-millimeter precision is already
        # far beyond what SRTM's own real accuracy supports.
        heights = src.read(1).astype(np.float32)
        transform = src.transform

    np.savez_compressed(
        out_path,
        heights=heights,
        transform=np.array(
            [transform.a, transform.b, transform.c, transform.d, transform.e, transform.f],
            dtype=np.float64,
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geotiff", required=True, help="Input GeoTIFF from fetch_srtm.py")
    parser.add_argument("--out", required=True, help="Output .npz path")
    args = parser.parse_args()
    export_elevation_grid(args.geotiff, args.out)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
