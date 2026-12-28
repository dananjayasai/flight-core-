# Live PDW stream and PDW dumps: implementation plan

> For agentic workers: implement task by task. Each task ends with its runnable check printing `<NAME>_OK` and a commit. Steps use checkbox (`- [ ]`) syntax.

**Goal:** While a scenario runs, stream every radar's pulses toward the SUT to a Keysight N5193A UXG as PDWs, write the same pulses to a dump file, and rebuild Export PDW on the same pulse maths.

**Architecture:**
- A Qt-free pulse generator (`fgcore/pdw/pulses.py`) turns per-radar link budgets into time-stamped pulses.
- A Qt-free UXG link (`fgcore/pdw/uxg.py`) sends them through Jaitra RF Studio's own modules, imported from its folder.
- A dump writer (`fgcore/pdw/dump.py`) records them.
- A small session object (`fgcore/pdw/session.py`) ties the three together, so MainWindow only builds the radar sources and calls `tick()`.
- The PDW Stream dock is the UI.

**Tech stack:** Python 3.14, PySide6, openpyxl (write-only), RF Studio (`uxgapp.pdw`, `uxgapp.scpi`, `uxgapp.transport`, `uxgapp.streaming`; tests also use `uxgapp.fakeinst`, `uxgapp.profiles`, `uxgapp.pdw_import`).

**Spec:** `docs/superpowers/specs/2026-12-28-pdw-live-stream-design.md`

## Global constraints

- Offline only: no downloads. RF Studio is imported from the folder in Settings (`rf_studio_folder`) and never copied into FlightCore.
- UXG ports: SCPI 5025, stream 5033. LAN limit 750,000 PDW/s (`uxgapp.pdw.LAN_PDW_RATE`).
- Dock defaults:
  - lead 300 ms (50 to 5000);
  - UXG max level 0 dBm;
  - level offset 0 dB;
  - RF output off;
  - SUT sensitivity -70 dBm.
- Settings keys: `pdw_stream` (JSON) and `rf_studio_folder`.
- Time stamps are integer picoseconds. PDW `start = lead + (toa - T0)`; dump TOA = `toa - T0`.
- Comments explain what the code does and how (project rule).
- Checks run offline. Checks that need RF Studio print `..._SKIPPED (<reason>)` when its folder is missing.
- MainWindow tests use a temporary `db_path`.

## Rulings (made while planning)

1. **The geometry snapshot is taken at the 1 Hz LOS tick, not every 20 Hz emitter tick.** The radar sources (owner state, SUT state, antenna, tracking direction, line of sight) are built in `_update_los_readings`, where all of these already exist. The 20 Hz emitter tick only generates the pulse windows from them. The beam position is still evaluated per pulse.
   - Why: building platform end states at 20 Hz would repeat the LOS tick's work (elevation lookups, masks) 20 times a second.
   - Cost if wrong: positions are up to 1 s old instead of up to 0.4 s. At 250 kt that's 130 m, under 0.1 dB at 10 km and less further out.
2. **A new `fgcore/pdw/session.py` (`PdwSession`) holds the generator, stream, dump and T0.** The spec's parts table has no such file.
   - Why: it keeps MainWindow's part to building sources and calling `tick()`, and makes the whole chain testable without Qt.
   - Cost if wrong: one extra small file.
3. **`received_power_dbm` reuses `attachment_detection._gain_toward`**, the same gain the radar and ESM paths use (sector or pattern, beam at a boresight), instead of re-deriving it.
   - Why: one gain path for every feature.
   - Cost if wrong: none; it is a private import inside the same package tree.
4. **Pulses are generated in plain Python, one `power_at` call per pulse.**
   - Why: it is simple and exact.
   - Ceiling: about 50k pulses/s of CPU. The 750k/s refusal stays as the spec says, and a ponytail comment marks the ceiling (upgrade path: numpy per window).

5. **The RF Studio folder field lives in the PDW Stream dock, not a Settings dialog.** FlightCore has no general Settings dialog, only Connection Settings. The dock is where the folder is used, and it is still saved as `rf_studio_folder`. The dock's widget is `PdwStreamPanel` (`pdw_stream_panel.py`), like every other dock panel that `_add_dock` wraps.
   - Cost if wrong: moving one row to a future Settings dialog.
6. **Nothing is ever written into RF Studio's folder.** FlightCore imports it with `.pyc` writing switched off, and appends it to `sys.path` (not first). This was the user's instruction (2026-12-29: don't change the other project), plus a security review finding.
7. **One PDW-rate ceiling, failing closed.** Streaming, recording and the session export all refuse more than 750k PDW/s (`MAX_PDW_RATE`, or RF Studio's `LAN_PDW_RATE`), and a run stops if a radar edited mid-run goes over it. A PRI that is NaN, zero or negative counts as an infinite rate and the generator skips it. Source: security review. If wrong: a legitimately busy recording would be refused; raise the recording ceiling separately.
8. **RF Studio loads only from a folder the user confirmed.** The copy beside the project is only suggested in the box. It loads on Enter or Browse..., not when focus leaves the box. Source: security review. If wrong: one extra Enter press on a new PC.
9. **Export PDW dump is owned by MainWindow.** The Emitters panel's right-click entry and Analysis > Export PDW dump... both open one dialog (session + format). Every enabled radar is included, not only real-RF ones, the same set as the live stream. Line of sight is the straight-line terrain check for every pair, including ground sites (live uses their Az-El mask). An emitter sample more than 2 s from the second being built is not used (`MAX_SAMPLE_GAP_S`). If wrong: a ground site's export could differ slightly from the live run at the edge of its mask.

---

### Task 1: Pulse generator

**Files:** create `fgcore/pdw/__init__.py` (empty), `fgcore/pdw/pulses.py`, `tests/check_pdw_pulses.py`.

**Produces:**
- `PS_PER_S = 10**12`.
- `Pulse(toa_ps: int, frequency_mhz: float, width_us: float, power_dbm: float, source_key, label: str)`, a frozen dataclass.
- `RadarSource(key, label, frequency_mhz, pri_us, width_us, power_at: Callable[[float], float | None])`.
- `PulseGenerator(sensitivity_dbm)`, with `.window(sources, t0_ps, t1_ps) -> list[Pulse]` and `.reset()`.
- `received_power_dbm(radar: Attachment, antenna, tx: EndState, sut: EndState, t_s, track, env) -> float`.
- `pdw_rate(sources) -> float` (PDW/s) and `busiest(sources, n=3) -> list[(label, rate)]`.
- `radar_source(radar, antenna, label, tx, sut, track, env) -> RadarSource`. It binds `power_at` to `received_power_dbm`, with frequency, PRI and width from `radar_rf_value`.

- [ ] Write `check_pdw_pulses.py`. It covers:
  - PRI spacing exact across window boundaries;
  - merge order of two radars;
  - amplitude equals Pt + G - FSPL + extra gains at a known geometry with a sector antenna, and with a pattern antenna equals `beam_gain(...).gain_dbi` at that pulse's boresight;
  - a rotating antenna gives bursts at its scan period;
  - a `power_at` returning None gives no pulses, and a value below sensitivity is cut;
  - a repeated window end (pause) gives no pulses and the next window continues the spacing;
  - a source that leaves and comes back restarts at t0;
  - `pdw_rate` and `busiest`.
- [ ] Implement `pulses.py`. Each source's next time is an integer counter (`round(pri_us * 1e6)` ps steps). A new source, or one whose counter is behind t0, starts at t0. Sources not in the call are forgotten.
- [ ] Run it until `PDW_PULSES_OK`, then commit.

### Task 2: Dump writer

**Files:** create `fgcore/pdw/dump.py` and `tests/check_pdw_dump.py`.

**Produces:**
- `FORMATS = ("uxg", "csv", "xlsx")`.
- `PdwDump(path, fmt, t0_ps, rf=None)`, with `.append(pulses)`, `.close() -> str` (a note: count, and any row-limit message) and `.error: str | None`.
- `EXCEL_MAX_ROWS = 1_048_575`.
- `pdws_for_file(rf, pulses, t0_ps)`, the RF Studio PDW list with power relative to the strongest pulse. The first PDW has op 1.

Details:
- CSV and Excel columns: `TOA (us), Frequency (MHz), PW (us), Amp (dBm), Emitter`.
- An OSError during append or close sets `.error`, and later appends are ignored. The stream carries on.

- [ ] Write the check. It covers:
  - CSV re-read through RF Studio's `pdw_import.import_file`, with the TOAs, and the Emitter column read back with `csv`;
  - an Excel limit note row (use a monkeypatched small `EXCEL_MAX_ROWS`);
  - UXG binary passes `file_issues` (no issues) and `parse_file` gives back the same count and starts;
  - a disk error (a directory as the path) sets `.error`.
  - The RF Studio parts skip cleanly without its folder.
- [ ] Implement it, run until `PDW_DUMP_OK`, then commit.

### Task 3: UXG link

**Files:** create `fgcore/pdw/uxg.py` and `tests/check_pdw_uxg_stream.py`.

**Produces:**
- `RfStudio(pdw, scpi, transport, streaming)`.
- `load_rf_studio(folder) -> RfStudio | str`.
- `default_rf_studio_folder() -> str`: the "UXG app - Copy" folder beside the project folder if it exists, else "".
- `UxgError`.
- `UxgStream(rf, host, scpi_port=5025, stream_port=5033, lead_s=0.3, max_level_dbm=0.0, offset_db=0.0, rf_on=False)`, with:
  - `.start(t0_ps)`: setup per spec 2.2, then `*TRG`;
  - `.send(pulses)`;
  - `.stats() -> dict` (sent, rate, margin_ms, late, clipped, drift_ms, errors, state);
  - `.stop()`: capped at 3 s.
- `test_connection(rf, host, port) -> str`: the `*IDN?` and `:INST:SEL?` answers.

Details:
- Late check: pulse play time on the PC = `t_trig_perf + start_s - drift_s`. A pulse whose play time is past is counted late and never sent.
- Drift: every 10 s, on its own thread, query `:STR:INF:TIME:CPL?` and `SYST:ERR?`. A failed query is reported once (stored in `stats()["errors"]`), and streaming continues.

- [ ] Write the check against `FakeInstrument(Registry().fresh("keysight_n5193a"), port=0, stream_port=0)`. It covers:
  - setup, `*TRG` and stream; `decode_many(fake.stream_rx)` starts equal `lead + (toa - T0)` to 1 ps; `fake.stream_expired == 0`; op 1 only on the first PDW;
  - a stalled send (pulses timed in the past) counts late and the fake receives none of them;
  - closing the fake's stream client (`drop_clients`) sets state "lost";
  - with streaming refused (connecting while the fake isn't streaming), the "in use (perhaps by RF Studio)" message;
  - the drift query result, or a printed note that the fake doesn't answer it;
  - `load_rf_studio` on a bad folder gives the "no RF Studio at" message.
- [ ] Implement it, run until `PDW_UXG_STREAM_OK`, then commit.

### Task 4: PdwSession

**Files:** create `fgcore/pdw/session.py`; extend `tests/check_pdw_dump.py` with a "dump equals stream" case (stream to the fake and dump to CSV, both from one session).

**Produces:**
- `PdwSession(sensitivity_dbm, lead_s, stream: UxgStream | None, dump: PdwDump | None)`.
- `.start(elapsed_s)`: sets T0, starts the stream with it.
- `.tick(sources, elapsed_s)`: generates `[last_end, elapsed + lead + 0.1 s)` and passes it to the stream and the dump.
- `.stop() -> str`: stops the stream, closes the dump, returns the dump note.
- `.stats()`: the stream's stats plus the dump error and per-radar counts over the last second.

- [ ] Implement it, add the case, run until `PDW_DUMP_OK`, then commit.

### Task 5: Settings and the PDW Stream dock

**Files:**
- modify `fgcore/settings_store.py`: `get/set_pdw_stream_settings` (dict, defaults merged), `get/set_rf_studio_folder` (default `default_rf_studio_folder()`);
- add the RF Studio folder field with Browse to the Settings dialog;
- create `fgcore/gui/widgets/pdw_stream_dock.py` and `tests/check_pdw_dock.py`.

**Produces:** `PdwStreamDock(QDockWidget)`, with:
- signals `start_requested(dict)` (the settings plus "mode": "stream" or "record"), `stop_requested()`, `test_requested(dict)`;
- `set_rf_studio(ok: bool, reason: str)`;
- `set_running(bool)`;
- `show_stats(dict)`;
- `show_status(str)`;
- `settings() -> dict` and `load_settings(dict)`.

- [ ] Write the offscreen check. It covers:
  - settings round-trip through a temporary settings store;
  - "Stream to UXG" and the UXG format disabled with the tooltip reason when RF Studio isn't loaded;
  - Start emits the settings;
  - running disables the fields.
- [ ] Implement it, run until `PDW_DOCK_OK`, then commit.

### Task 6: MainWindow wiring

**Files:** modify `fgcore/gui/main_window.py`; extend `tests/check_pdw_dock.py` with MainWindow cases.

- The dock goes in the View menu.
- At Start:
  - load RF Studio;
  - refuse over 750k PDW/s, naming `busiest`;
  - build the `UxgStream` and `PdwDump`;
  - `PdwSession.start(elapsed)`;
  - lock the speed to 1× (faster/slower disabled, tooltip "the UXG plays in real time").
- `_update_los_readings`: while a session runs, rebuild `self._pdw_sources`. One `radar_source` per enabled radar on a placed platform whose owner has line of sight to the SUT, labelled "Owner / Radar". A radar whose maths raises is skipped and logged once.
- The emitter tick: `session.tick(self._pdw_sources, elapsed)`.
- The dock's stats refresh at 2 Hz.
- Stop: Reset to Start, closing the scenario and `closeEvent` (capped at 3 s) all stop the session and unlock the speed.

- [ ] Extend the check: a MainWindow on a temporary db with a FakeAutopilot, a Static platform with a real-RF radar, Record-only to a temp CSV. Ticking gives pulses in the CSV. The speed is locked while running and unlocked after Stop. Reset to Start stops it.
- [ ] Implement it, run until `PDW_DOCK_OK`, then commit.

### Task 7: Export PDW dump from a Flight Log session

**Files:**
- modify `fgcore/pdw_export.py`: replace its three functions with `export_session_pdws(sut_rows, emitter_rows, radars, line_of_sight, env, dump, sensitivity_dbm) -> int`, which runs one-second windows over the session;
- update the emitter Export PDW dialog (title "Export PDW dump", format choice) and `_on_pdw_export_requested`;
- move `tests/check_pdw_uxg_roundtrip.py` to the new path.

Details:
- Positions come from the logged rows (nearest sample per second).
- Line of sight is `check_access_straight_line` per pair per sample.
- Radars and antennas come from the scenario's attachments.

- [ ] Update the roundtrip check: the export of a synthetic two-row session writes a CSV, RF Studio imports it, and `build_file`/`parse_file` round-trip.
- [ ] Run until `PDW_UXG_ROUNDTRIP_OK`, then commit.

### Task 8: Docs

- [ ] HOW_TO_USE.md: the PDW Stream dock, the RF Studio folder setting, and Export PDW dump.
- [ ] PROGRESS_LOG.md: a session entry.
- [ ] The live checklist from spec section 4, added to HOW_TO_USE.md under "Not yet checked on hardware".
- [ ] Commit.
