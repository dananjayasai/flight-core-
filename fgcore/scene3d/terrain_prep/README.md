# Terrain tile generation - setup

**If you're just running FlightCore itself: you don't need anything on
this page.** The 3D map's terrain (`fgcore/scene3d/web/terrain/`) is a
set of already-built, static files committed to the repo, the same way
`fgcore/data/tile_cache/` already is for the 2D map. Nothing here runs
when FlightCore starts - this page is only for regenerating or expanding
that terrain data (e.g. covering more of India, or refreshing it).

## Why this needs a separate Python

`fetch_srtm.py` and `build_quantized_mesh.py` need `rasterio` and
`quantized-mesh-encoder`. Neither publishes a prebuilt Windows wheel for
Python 3.14 (FlightCore's own Python version) yet, and building them
from source needs a C++ compiler this project doesn't otherwise require.
Rather than add that compiler as a requirement for running FlightCore
itself, these two scripts run under their own small, separate Python
3.12 environment instead - Python 3.12 has full prebuilt-wheel coverage
for both packages, so no compiler is needed there either.

(`pydelatin`, the usual next step in most terrain pipelines for mesh
simplification, has **no Windows wheel at any Python version** - this
pipeline avoids it entirely and builds plain regular-grid meshes instead;
see `build_quantized_mesh.py`'s own docstring.)

## One-time setup (machine WITH internet access)

1. Install Python 3.12 (one way: `winget install --id Python.Python.3.12`,
   or download the installer from python.org).
2. From the project root:
   ```
   py -3.12 -m venv .venv-terrain312
   .venv-terrain312\Scripts\python.exe -m pip install rasterio quantized-mesh-encoder numpy
   ```

## Regenerating/expanding tiles

```
.venv-terrain312\Scripts\python.exe fgcore\scene3d\terrain_prep\fetch_srtm.py ^
    --min-lon <W> --min-lat <S> --max-lon <E> --max-lat <N> --out <path.tif>

.venv-terrain312\Scripts\python.exe fgcore\scene3d\terrain_prep\build_quantized_mesh.py ^
    --geotiff <path.tif> --out-dir fgcore\scene3d\web\terrain --min-zoom 0 --zoom <N>
```

`--geotiff` accepts anything rasterio/GDAL can open, not just
`fetch_srtm.py`'s own output - a DTED `.dt1`/`.dt2` file works directly,
no conversion needed (GDAL's DTED driver is built in). Pass more than
one path to mosaic adjacent tiles into one coverage area first (e.g.
several DTED cells covering a larger area than any single 1x1-degree
file):

```
.venv-terrain312\Scripts\python.exe fgcore\scene3d\terrain_prep\build_quantized_mesh.py ^
    --geotiff tile1.dt2 tile2.dt2 --out-dir fgcore\scene3d\web\terrain --min-zoom 0 --zoom <N>
```

`--zoom` is the finest (leaf) level generated; `--min-zoom` (default 0)
must stay 0 unless you know every level down to it will still be
generated elsewhere - CesiumTerrainProvider walks its tile pyramid from
the root down and won't serve a level whose ancestors don't exist (a
real, confirmed gotcha - see `PROGRESS_LOG.md`'s session 67 entries for
the debugging story). Higher `--zoom` values generate exponentially more
tiles and take proportionally longer - start small.

## Doing this on a machine WITHOUT internet access

If the target machine (or the machine you're setting this up on) can't
reach the internet, prepare everything on a machine that CAN first, then
copy it over:

```
# On a machine WITH internet:
.venv-terrain312\Scripts\python.exe fgcore\scene3d\terrain_prep\prepare_offline_bundle.py --out offline_bundle
```

This downloads the Python 3.12 installer and every wheel `pip` would
otherwise fetch from the internet into `offline_bundle/`. Copy that
whole folder to the offline machine, then there:

```
offline_bundle\python-3.12.10-amd64.exe /quiet InstallAllUsers=0 PrependPath=0
py -3.12 -m venv .venv-terrain312
.venv-terrain312\Scripts\python.exe -m pip install --no-index --find-links=offline_bundle rasterio quantized-mesh-encoder numpy
```

No internet is needed for any of the above once `offline_bundle/` has
been copied over. `fetch_srtm.py` itself, however, always needs internet
(it downloads real elevation data from a public mirror) - only the
*toolchain setup* is offline-capable, not the terrain data itself. If
elevation data needs to reach a fully offline machine too, fetch/build
the tiles on a connected machine and copy the resulting
`fgcore/scene3d/web/terrain/` folder over instead - that folder is
exactly what FlightCore itself reads, with no toolchain involved at all.
