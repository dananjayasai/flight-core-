"""Builds DTED Level 2 tiles (1 arc-second, ~30 m) for a lat/lon box
from the Copernicus GLO-30 elevation model on its public AWS mirror (no
account or API key needed).

How a tile is assembled:
  - A Copernicus GLO-30 tile (below 50 deg latitude) is 3600 x 3600
    posts. Its first column sits exactly on the tile's west edge and its
    first row exactly on the north edge (pixel-is-point), so it covers
    lon .. lon + 3599/3600 and lat + 1 .. lat + 1/3600. The east edge
    column and south edge row are left out, because they belong to the
    neighbouring tiles.
  - A DTED Level 2 tile is 3601 x 3601 posts and includes both edges.
  - So each DTED tile is the Copernicus tile copied post-for-post, plus
    column 0 of the east neighbour, row 0 of the south neighbour, and
    post (0, 0) of the south-east neighbour. No resampling or
    interpolation happens. Where a neighbour doesn't exist (open sea),
    the edge repeats the tile's own last column or row.
  - Copernicus heights are float32 metres. They're rounded to whole
    metres, which is what DTED stores.

The tile is written to a temporary GeoTIFF, then GDAL's DTED driver
copies it (rasterio.shutil.copy). The DTED driver only supports
CreateCopy, not direct writing. Output files follow the usual DTED
folder layout: <out>/e077/n12.dt2.

Runs under the separate Python 3.12 environment (.venv-terrain312, see
README.md), because it needs rasterio. FlightCore itself reads the
resulting .dt2 files with plain numpy (fgcore/los/dted.py) and never
imports this script.

Copernicus DEM attribution (required by its licence): produced using
Copernicus WorldDEM-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and
Space GmbH 2014-2018, provided under COPERNICUS by the European Union and
ESA; all rights reserved.
"""

import argparse
import math
import os
import tempfile

import numpy as np
import rasterio
import rasterio.shutil
from rasterio.transform import from_origin
from rasterio.windows import Window

COPERNICUS_URL = (
    "/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/"
    "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM/"
    "Copernicus_DSM_COG_10_{ns}{lat:02d}_00_{ew}{lon:03d}_00_DEM.tif"
)
POSTS = 3600  # Copernicus GLO-30 posts per tile side below 50 deg latitude
DTED_POSTS = POSTS + 1


def tile_url(lat: int, lon: int) -> str:
    """Returns the /vsicurl/ path of the Copernicus tile whose south-west
    corner is (lat, lon). Negative values give S/W names."""
    return COPERNICUS_URL.format(
        ns="N" if lat >= 0 else "S", lat=abs(lat), ew="E" if lon >= 0 else "W", lon=abs(lon)
    )


def dted_path(out_dir: str, lat: int, lon: int) -> str:
    """Returns <out_dir>/e077/n12.dt2 style paths (lower-case, the DTED
    convention), creating the longitude folder."""
    folder = os.path.join(out_dir, f"{'e' if lon >= 0 else 'w'}{abs(lon):03d}")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"{'n' if lat >= 0 else 's'}{abs(lat):02d}.dt2")


def _read(lat: int, lon: int, window: Window | None = None) -> np.ndarray | None:
    """Reads a whole Copernicus tile, or one window of it. Returns None
    when the tile doesn't exist (Copernicus has no tiles over open sea)."""
    try:
        with rasterio.open(tile_url(lat, lon)) as src:
            if src.width != POSTS or src.height != POSTS:
                raise ValueError(f"tile {lat},{lon} is {src.width}x{src.height}, expected {POSTS}x{POSTS}")
            return src.read(1, window=window)
    except rasterio.errors.RasterioIOError:
        return None


def assemble_tile(lat: int, lon: int) -> np.ndarray | None:
    """Returns the 3601 x 3601 int16 DTED post grid for the tile at
    (lat, lon), north row first, or None when Copernicus has no tile
    there."""
    core = _read(lat, lon)
    if core is None:
        return None
    grid = np.empty((DTED_POSTS, DTED_POSTS), dtype=np.float32)
    grid[:POSTS, :POSTS] = core
    east = _read(lat, lon + 1, Window(0, 0, 1, POSTS))
    grid[:POSTS, POSTS] = east[:, 0] if east is not None else core[:, -1]
    south = _read(lat - 1, lon, Window(0, 0, POSTS, 1))
    grid[POSTS, :POSTS] = south[0, :] if south is not None else core[-1, :]
    south_east = _read(lat - 1, lon + 1, Window(0, 0, 1, 1))
    grid[POSTS, POSTS] = south_east[0, 0] if south_east is not None else grid[POSTS - 1, POSTS]
    return np.rint(grid).astype(np.int16)


def write_dted(grid: np.ndarray, lat: int, lon: int, path: str) -> None:
    """Writes a 3601 x 3601 post grid as a DTED Level 2 file. The
    geotransform puts post (0, 0) exactly on the tile's north-west
    corner (half-post outward pixel edge), as GDAL's DTED driver
    requires."""
    step = 1.0 / POSTS
    transform = from_origin(lon - step / 2, lat + 1 + step / 2, step, step)
    with tempfile.TemporaryDirectory() as tmp:
        tif = os.path.join(tmp, "tile.tif")
        with rasterio.open(
            tif, "w", driver="GTiff", width=DTED_POSTS, height=DTED_POSTS, count=1,
            dtype="int16", crs="EPSG:4326", transform=transform,
        ) as dst:
            dst.write(grid, 1)
        rasterio.shutil.copy(tif, path, driver="DTED")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--min-lon", type=float, required=True)
    parser.add_argument("--min-lat", type=float, required=True)
    parser.add_argument("--max-lon", type=float, required=True)
    parser.add_argument("--max-lat", type=float, required=True)
    parser.add_argument("--out", required=True, help="DTED root folder, e.g. terrain_data/dted")
    args = parser.parse_args()

    tiles = [
        (lat, lon)
        for lat in range(math.floor(args.min_lat), math.ceil(args.max_lat))
        for lon in range(math.floor(args.min_lon), math.ceil(args.max_lon))
    ]
    for i, (lat, lon) in enumerate(tiles, 1):
        path = dted_path(args.out, lat, lon)
        if os.path.exists(path):
            print(f"[{i}/{len(tiles)}] {path} exists, skipped", flush=True)
            continue
        grid = assemble_tile(lat, lon)
        if grid is None:
            print(f"[{i}/{len(tiles)}] no Copernicus tile at {lat},{lon} (sea), skipped", flush=True)
            continue
        write_dted(grid, lat, lon, path + ".part")
        os.replace(path + ".part", path)
        print(f"[{i}/{len(tiles)}] wrote {path}", flush=True)


if __name__ == "__main__":
    # GDAL_PAM_ENABLED=NO stops GDAL leaving a <file>.aux.xml side-file
    # next to every tile it writes.
    with rasterio.Env(GDAL_PAM_ENABLED="NO"):
        main()
