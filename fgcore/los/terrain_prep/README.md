# LOS elevation grid generation - setup

**If you're just running FlightCore itself: you don't need anything on
this page.** The real-terrain elevation data the line-of-sight engine
reads (`fgcore/los/data/*.npz`) is a small set of already-built,
static files committed to the repo, the same way `fgcore/data/
tile_cache/` already is for the 2D map. Nothing here runs when
FlightCore starts - this page is only for regenerating that data or
extending it to cover a new region.

(This folder used to also build Cesium quantized-mesh terrain tiles
for FlightCore's own 3D battlespace view - that view was removed since
it depended on live internet access for its imagery/library, which
conflicted with this project's offline-first goal. `fetch_srtm.py` and
`export_elevation_grid.py` below are unrelated to that - they only ever
fed the LOS engine's elevation data, a real detection-math input, not a
3D visualization.)

## Why this needs a separate Python

`fetch_srtm.py`/`export_elevation_grid.py` need `rasterio`, which does
not publish a prebuilt Windows wheel for Python 3.14 (FlightCore's own
Python version) yet, and needs a C++ compiler to build from source.
Rather than add that compiler as a requirement for running FlightCore
itself, these two scripts run under their own small, separate Python
3.12 environment instead - Python 3.12 has full prebuilt-wheel coverage
for rasterio, so no compiler is needed there either.

## One-time setup (machine WITH internet access)

1. Install Python 3.12 (one way: `winget install --id Python.Python.3.12`,
   or download the installer from python.org).
2. From the project root:
   ```
   py -3.12 -m venv .venv-terrain312
   .venv-terrain312\Scripts\python.exe -m pip install rasterio numpy
   ```

## Regenerating/expanding the LOS elevation grid

```
.venv-terrain312\Scripts\python.exe fgcore\los\terrain_prep\fetch_srtm.py ^
    --min-lon <W> --min-lat <S> --max-lon <E> --max-lat <N> --out <path.tif>

.venv-terrain312\Scripts\python.exe fgcore\los\terrain_prep\export_elevation_grid.py ^
    <path.tif> fgcore\los\data\<region>_elevation.npz
```

`fetch_srtm.py --out` accepts any bounding box; `export_elevation_grid.py`
accepts anything rasterio/GDAL can open as its first argument, not just
`fetch_srtm.py`'s own output - a DTED `.dt1`/`.dt2` file works directly
(GDAL's DTED driver is built in), no conversion needed.

Once a new `.npz` exists under `fgcore/los/data/`, point
`fgcore/los/elevation_grid.py`'s own loader at it (see that module's
docstring) so the LOS engine actually reads it.

## Building DTED Level 2 tiles for a region (session 111)

FlightCore now reads DTED files directly (`fgcore/los/dted.py`) from
`terrain_data/dted/` in the project root, so the usual route for a new
region is DTED, not a new `.npz`:

```
.venv-terrain312\Scripts\python.exe fgcore\los\terrain_prep\build_dted_from_copernicus.py ^
    --min-lon 74 --min-lat 11 --max-lon 79 --max-lat 19 --out terrain_data\dted
```

That's the exact command used for Karnataka: about 31 s and 26 MB per
tile. It reads the Copernicus GLO-30 model from its public AWS mirror (no
account) and writes one `.dt2` per 1-degree tile, built post for post
from the Copernicus tile plus its east and south neighbours' edge posts
(see the script's docstring). Tiles already written are skipped, so a
stopped run resumes. Open sea has no Copernicus tile and is skipped.
`terrain_data/` is git-ignored; copy it with the project folder.

DTED from any other source can go straight in with FlightCore's **Tools >
Terrain > Import DTED...**. No conversion needed.

## Doing this on a machine WITHOUT internet access

If the target machine (or the machine you're setting this up on) can't
reach the internet, prepare everything on a machine that CAN first, then
copy it over:

```
# On a machine WITH internet:
.venv-terrain312\Scripts\python.exe fgcore\los\terrain_prep\prepare_offline_bundle.py --out offline_bundle
```

This downloads the Python 3.12 installer and every wheel `pip` would
otherwise fetch from the internet into `offline_bundle/`. Copy that
whole folder to the offline machine, then there:

```
offline_bundle\python-3.12.10-amd64.exe /quiet InstallAllUsers=0 PrependPath=0
py -3.12 -m venv .venv-terrain312
.venv-terrain312\Scripts\python.exe -m pip install --no-index --find-links=offline_bundle rasterio numpy
```

No internet is needed for any of the above once `offline_bundle/` has
been copied over. `fetch_srtm.py` itself, however, always needs internet
(it downloads real elevation data from a public mirror) - only the
*toolchain setup* is offline-capable, not the terrain data itself. If
elevation data needs to reach a fully offline machine too, fetch/build
the grid on a connected machine and copy the resulting `.npz` file over
instead - that's exactly what FlightCore itself reads, with no toolchain
involved at all.
