# FlightCore — System Requirements

What this machine needs to run FlightCore reliably today, plus what the
3D map and real-aircraft-emitter work (see `PRD.md`/`architecture.md`)
will add. Kept up to date alongside those docs.

## Required today (current app)

- **OS**: Windows 10/11. The FlightGear window-embedding code
  (`fgcore/launcher/window_embed.py`) and process launch
  (`fgcore/launcher/flightgear_launcher.py`) use Windows-specific APIs —
  the app does not currently run on Linux/macOS.
- **Python**: 3.10+ (matches the PySide6 6.7+ requirement in
  `requirements.txt`).
- **Python packages**: `PySide6>=6.7`, `openpyxl>=3.1` (see
  `requirements.txt`) — install with `pip install -r requirements.txt`.
- **FlightGear**: a working local install, any reasonably recent version
  (2020.3+) with telnet and the Generic Protocol I/O enabled — FlightCore
  connects to an already-running or FlightCore-launched `fgfs.exe`
  instance over telnet (property tree) and UDP (telemetry + the emitter
  feed); it doesn't bundle FlightGear itself.
- **Disk**: FlightGear's own install (several GB) + the SQLite flight-log
  database (`flightgear_logs.sqlite3`), which grows with session length
  and emitter count — no hard limit today, but long multi-hour sessions
  with many emitters should be watched.
- **Network**: telnet + UDP ports between FlightCore and FlightGear are
  loopback (127.0.0.1) by default — no external network access required
  for core functionality.

## Additional requirements once the 3D map ships (Stage 1)

- **GPU / graphics driver**: a GPU with real WebGL2 support and an
  up-to-date driver. CesiumJS is a WebGL-heavy 3D globe renderer running
  inside `QWebEngineView` (Chromium) — integrated graphics from the last
  ~5 years should work but will render at lower quality/framerate than a
  discrete GPU; anything without functioning WebGL2 will not run the 3D
  view at all (the rest of the app is unaffected).
- **Internet, first launch only (per session)**: the 3D Map tab currently
  loads CesiumJS itself from a CDN, not a local copy — see "Vendoring
  Cesium locally" below. Everything else in the app, including the
  terrain tiles themselves once generated, works fully offline.
- **PySide6 add-on**: `PySide6-Addons>=6.7` (bundles `QtWebEngineWidgets`/
  `QtWebEngineCore`) — added to `requirements.txt`. Confirmed already
  present alongside `PySide6` in this environment; installs the same way
  if not.
- **Disk, additional**: self-hosted terrain tiles
  (`fgcore/scene3d/web/terrain/`) — committed to the repo like
  `fgcore/data/tile_cache/` already is. Currently only a small validation
  patch (~50KB, a handful of tiles around Delhi) while the pipeline is
  proven out; full India coverage will need considerably more (order of
  low single-digit GB, to be measured for real once generated rather than
  estimated here).
- **RAM**: no specific new floor identified yet; Chromium-based
  `QWebEngineView` typically adds on the order of a few hundred MB
  resident while the 3D tab is open. Not yet measured against this app
  specifically.

### Generating/expanding terrain tiles (maintainer-only, NOT needed to run FlightCore)

Building new terrain tiles - not running the app itself - needs a
second, dedicated Python 3.12 environment, because the terrain-tiling
libraries (`rasterio`, `quantized-mesh-encoder`) don't yet publish
prebuilt Windows wheels for Python 3.14 (this project's own version),
and building them from source needs a C++ compiler this project
otherwise avoids requiring. See
`fgcore/scene3d/terrain_prep/README.md` for full setup, including how to
prepare this on a machine with internet access and transfer it to one
without (`prepare_offline_bundle.py`) - verified end-to-end: a bundle
built on a connected machine installs correctly with
`pip install --no-index` on a simulated offline one.

**This is never needed just to run FlightCore** - the generated tile
files are ordinary static files, committed to the repo like everything
else `fgcore/data/` already holds.

### Vendoring Cesium locally (tracked, not done)

CesiumJS itself (the 3D engine, not the terrain data) still loads from
a CDN rather than being bundled with the app - Cesium's own recommended
self-hosting method is copying its entire built `Build/Cesium` output
folder (many files - Workers, Assets, ThirdParty libraries all referenced
by relative path at runtime), which is real, non-trivial effort deferred
for now in favor of shipping working functionality sooner. Tracked as a
real follow-up so the 3D Map tab can work fully offline too.

## Additional requirements once real-aircraft emitters ship (pending design decision)

This depends on which of the two approaches in `architecture.md`'s open
fork is chosen — the resource cost is dramatically different between
them:

- **If FlightGear's own built-in AI-aircraft subsystem is used**
  (single FlightGear process, current architecture unchanged): no new
  per-emitter process cost, but AI aircraft add rendering/AI-system load
  inside the existing single `fgfs.exe` process — scales to the same
  20-30+ emitter counts already in use today, at some added CPU/GPU cost
  inside that one process (to be measured).
- **If each emitter becomes its own real FlightGear process with a full
  JSBSim/YASim flight-dynamics model, networked via FlightGear's
  multiplayer protocol**: every emitter is a full FlightGear instance.
  Realistic sustained count on typical hardware is likely a handful (low
  single digits to perhaps ~10 with a strong CPU/GPU), NOT 20-30+ — this
  is a hard resource ceiling, not a tuning problem, because each instance
  carries its own full simulation + rendering cost. Would need a
  meaningfully more powerful machine (multi-core CPU, 32GB+ RAM,
  discrete GPU) than running FlightCore + one FlightGear instance does
  today, and the exact ceiling would need to be measured on the actual
  target hardware before committing to this path at scale.

This section will be filled in with real measured numbers (not
estimates) once the corresponding implementation exists and has been
benchmarked — consistent with this project's rule of never shipping a
performance claim that hasn't been measured against real code.
