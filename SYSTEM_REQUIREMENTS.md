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
- **PySide6 add-on**: `PySide6-Addons` (bundles `QtWebEngineWidgets`) —
  not required by the current app, will be added to `requirements.txt`
  when Stage 1a lands.
- **Disk, additional**: self-hosted terrain tiles (India-scoped DTED/SRTM
  converted to Cesium quantized-mesh) — estimated low single-digit GB for
  a regional (India) extent at Level 1/2 resolution; exact figure will be
  recorded here once the terrain-prep pipeline is built and run.
- **RAM**: no specific new floor identified yet; Chromium-based
  `QWebEngineView` typically adds on the order of a few hundred MB
  resident while the 3D tab is open. Will be measured and recorded here
  once Stage 1a is running.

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
