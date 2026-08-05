# Libraries & Dependencies

What's actually installed (`requirements.txt`) and what each one is used
for, plus the standard-library pieces doing real work. Update this when a
new dependency gets added.

## Third-party (in requirements.txt)

| Library | Version | Used for |
|---|---|---|
| **PySide6** | >=6.7 | The entire GUI - windows, widgets, the QThread-based worker model for telnet/UDP/logging so network I/O never blocks the UI, custom-painted map (`QPainter`), right-click context menus (`QMenu`), the Route Manager's search-as-you-type airport picker (`QCompleter`), styling (`style.qss`). |
| **openpyxl** | >=3.1 | Writing the `.xlsx` Excel export format in `fgcore/flightlog/exporters.py`. Only used there - CSV/text exports use the standard library's own `csv` module instead. |

**Removed session 12**: `psutil` (>=5.9) - was only used by the Performance
tab (`fgcore/perf/process_metrics.py`), and both were deleted when the tab
was removed. No longer a dependency of the running app.

## Standard library (no install needed, but doing real work)

| Module | Used for |
|---|---|
| `socket` | The actual telnet (TCP) and telemetry (UDP) connections to FlightGear - `fgcore/network/telnet_client.py`, `fgcore/network/udp_telemetry.py`. FlightGear's "telnet" interface is a plain TCP socket under the hood; we never touch an OS telnet client. |
| `sqlite3` | Flight log storage, map markers, and the saved map background - `fgcore/flightlog/database.py`. Single file (`flightgear_logs.sqlite3`), no server. |
| `queue` | Hands commands from the GUI thread to the dedicated telnet/logging worker threads (`fgcore/autopilot/controller.py`, `fgcore/flightlog/logger.py`). |
| `threading` | Only in `scripts/simulate_fg.py` (the dev-only fake FlightGear stand-in) - the real app uses Qt's `QThread` instead, everywhere else. |
| `csv` | CSV export format, and reading the bundled `fgcore/data/major_airports.csv` airport list. |
| `gzip` | Reading FlightGear's `apt.dat.gz` airport database in `scripts/build_airport_list.py` (an offline one-time tool, not run by the app itself). |
| `xml.parsers.expat` (via `ast`/manual validation, not runtime) | Used once, ad hoc, to verify `telemetry_protocol.xml` was valid XML after the double-hyphen bug fix - not a runtime dependency of the app. |
| `logging` | Everything routed through the Console tab - `fgcore/gui/widgets/console_panel.py` installs a handler that captures Python logging, stdout/stderr, and uncaught exceptions. |
| `math` | Turn radius (`fgcore/models/telemetry.py`), great-circle bearing and distance for the Navigation panel/Route Manager and emitter range/AOA (`fgcore/mapping/geo.py`, `fgcore/mapping/emitters.py`), the map's equirectangular projection (`fgcore/gui/widgets/map_view.py`). |
| `time` | Real per-command round-trip timing (`time.perf_counter()` in `fgcore/autopilot/controller.py`'s `command_timed` signal - emitted for every telnet command, no current consumer since the Performance tab that used to display it was removed session 12, kept since it's free/harmless telemetry a future feature could use), plus the KAP 140 activation debounce wait (`time.sleep`). |
| `statistics` | Only in `scripts/benchmark_telnet.py` (the standalone latency benchmark tool), not the running app. |
| `itertools` (`islice`) | Trail decimation in `fgcore/gui/widgets/map_view.py` - pulls an evenly-spaced subset out of up to 36,000 retained trail points every `paintEvent` without first copying all of them. |
| `urllib.request` | Only in `scripts/fetch_india_map.py` (an offline one-time tool, same category as `build_airport_list.py` - **not called by the running app**, meant to be run manually once by the user on a machine with internet). Downloads a static satellite image for India's bounding box from Esri's free World Imagery service, no API key. Already run once - `fgcore/data/india_map.jpg` exists and auto-loads on startup. |

## Used to generate assets, not part of the running app

| Library | Used for |
|---|---|
| **Pillow** (`PIL`) | One-off logo generation (`scratchpad/make_flightcore_logo.py`, not checked into the repo) - drew `fgcore/gui/icons/flightcore_logo.png`/`.ico`. Already present in the venv as a dependency of other installed packages; nothing in `fgcore/` imports it. |
| **numpy** | Same script, for the radial gradient math. Same story - already present transitively, not imported by the running app. |

## Explicitly not used

- No web framework, no HTTP client, no ORM - `sqlite3` is used directly.
- No process-monitoring library (`psutil` was removed session 12 along
  with the Performance tab that was its only consumer) and no
  GPU-monitoring library (e.g. `pynvml` - vendor-specific, not
  cross-platform).
- No `telnetlib` - removed from Python 3.13 anyway, and FlightGear's telnet
  interface only needed a small hand-rolled slice of the real protocol
  (IAC option negotiation stripping) - see `telnet_client.py`'s docstring.
- **No online map tiles at runtime** - the app requires zero network
  access to run. The one place that *does* need internet
  (`scripts/fetch_india_map.py`) is a standalone offline tool the user
  runs manually; its output is a local file the app just reads.
