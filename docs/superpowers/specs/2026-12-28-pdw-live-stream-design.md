# Live PDW streaming to the UXG and PDW dumps

Date: 2026-12-28. Status: approved in chat, sections 1 to 4.

## 1. Goal

While a FlightCore scenario runs, stream the pulses every radar sends
toward the SUT live to a Keysight N5193A UXG, as pulse descriptor words
(PDWs). Write the same pulses to a PDW dump file. Also rebuild the
existing "Export PDW" from a Flight Log session on the same pulse maths.

User decisions (2026-12-28):

- FlightCore talks to the UXG directly: SCPI on port 5025, PDWs on TCP
  port 5033. It reuses Jaitra RF Studio's own code, imported from the RF
  Studio folder chosen in Settings and never copied.
- Pulses come from all radars, merged by time of arrival.
- Amplitude follows each radar's scan and antenna pattern toward the SUT.
- The dump formats are the UXG binary file, CSV and Excel.

## 2. Parts

| File | Job | Qt |
|---|---|---|
| `fgcore/pdw/pulses.py` | Pulse generator: pulses per radar in a time window, merged | no |
| `fgcore/pdw/uxg.py` | Load RF Studio's modules; UXG setup, trigger, live sender thread, drift check, stop | no |
| `fgcore/pdw/dump.py` | Write pulses as UXG binary, CSV or Excel, appending as they come | no |
| `fgcore/gui/widgets/pdw_stream_dock.py` | The PDW Stream dock | yes |
| `fgcore/gui/main_window.py` | Builds the sources each emitter tick, owns the dock, locks speed while streaming | yes |
| `fgcore/pdw_export.py` | Export PDW from a Flight Log session, rebuilt on the generator | no |

### 2.1 Pulse generator

`Pulse(toa_ps: int, frequency_mhz, width_us, power_dbm, source_key, label)`.

`RadarSource` describes one radar for one window:

- key: the attachment id;
- label: "Owner / Radar";
- frequency, PRI and pulse width: from `radar_rf_value`, so RF values or
  the preset;
- `power_at(t_s) -> dBm | None`: the received power at the SUT at that
  instant.

`PulseGenerator(sensitivity_dbm)` keeps each radar's next pulse time as
an integer picosecond counter. `window(sources, t0_ps, t1_ps)` returns
every pulse in [t0, t1) from every source, sorted by toa_ps. A pulse is
left out when `power_at` returns None or is below the sensitivity.

A radar that is new in a window starts at t0. A radar that leaves (off,
deleted, out of sight) forgets its counter. Time stamps come from
integer counters, so long runs never drift.

`received_power_dbm(radar, antenna, tx: EndState, sut: EndState, t_s, track)`
is the per-pulse power. It is pure and reuses the existing physics only:

    P = transmit power + gain toward the SUT at t_s
        - free_space_path_loss_db(range, f)
        - rain_loss_db(env, ...)
        + gains_losses_total(radar's extra gains and losses)

- Pattern antenna: the gain is `gain_dbi` with the beam at
  `antenna_boresight(antenna, tx, t_s, track)`. Here the beam position is
  read at each pulse's own time, not the held sweep paint the RWR uses.
- Sector antenna: the gain is `_sector_gain_dbi`, as in
  `radar_eirp_toward_dbm`.
- The SUT is an isotropic receiver (0 dBi) with matched polarization. The
  receiver's own antenna lives in the SUT under test.

Line of sight comes from MainWindow's per-tick `line_of_sight` result for
(radar owner, SUT), the same one ESM receivers use. A radar out of sight
gives no pulses for the window.

Ruling: geometry (both positions) is held at the generating tick's values
for the whole window, while the beam position is evaluated per pulse.
- Why: a window is at most lead + 100 ms long (0.4 s by default), which is
  50 m at 250 kt. That is negligible for amplitude, while the scan is what
  makes the bursts.
- Cost if wrong: amplitude is off by under 0.01 dB at 50 km.

`pdw_rate(sources)` returns the sum of 1/PRI. `busiest(sources, n)`
returns the radars with the most PDWs per second, for the refusal message.

### 2.2 UXG link

`load_rf_studio(folder) -> RfStudio | str` puts the folder on sys.path
and imports `uxgapp.pdw`, `uxgapp.scpi`, `uxgapp.transport` and
`uxgapp.streaming`. It checks that every name FlightCore uses exists.
It returns an error string naming the first missing name, or "no RF
Studio at <folder>".

`UxgStream(rf, host, scpi_port, stream_port, lead_s, max_level_dbm, offset_db, rf_on)`:

- **`start()`** opens SCPI (`SocketTransport`, 5 s) and sends RF
  Studio's LAN setup, every command checked with `run_checked`:
  `:STR:STAT OFF`, `*OPC?`, `ensure_streaming_mode`, `:STR:SOUR LAN`,
  `:STR:EXT:HEAD:CLE`, `:STR:TRIG:PLAY:SOUR BUS`, `:POW <max_level_dbm>`,
  `:OUTP:MOD ON`, `:OUTP ON` (only when rf_on), `:STR:STAT ON`, `*OPC?`,
  then `reset_stream_counts`. Any error code stops setup: FlightCore
  sends `:STR:STAT OFF` and raises `UxgError` with the UXG's error list.
  It then connects to the stream port; "connection refused" while
  streaming is on means the port is in use ("perhaps RF Studio"). Finally
  it sends `*TRG` and records `perf_counter()` (10 s timeout).
- **`send(pulses)`** queues pulses for the sender thread. Each PDW gets:
  - `start = lead + (toa - T0)` in seconds, from integer picoseconds;
  - `freq` in Hz and `width` in seconds;
  - `power_db = min(0, power_dbm + offset_db - max_level_dbm)`, counted
    as clipped when that would be above 0;
  - op 1 on the very first PDW of the stream, 0 otherwise.

  The sender encodes chunks with RF Studio's `encode_many` and writes
  them. A pulse whose play time is already past on the PC clock (with the
  drift correction) is dropped and counted as late; it is never sent.
- **Drift check:** every 10 s it queries `:STR:INF:TIME:CPL?` and
  `SYST:ERR?` on the SCPI link. It adjusts the PC-to-UXG offset and
  reports new UXG errors. A failed query is reported once and streaming
  continues.
- **`stats()`** reports sent, rate, margin (ms), late, clipped, errors,
  and state (idle / streaming / lost / stopped).
- **`stop()`** stops the sender, closes the stream socket and sends
  `:STR:STAT OFF`, plus `:OUTP OFF` when FlightCore turned the output on.
  The whole stop is capped at 3 s.
- **Connection lost:** a socket error in the sender sets state "lost" and
  reports it once. The scenario and the dump carry on.

T0 is the scenario-elapsed time (`SimElapsedClock`) at the moment of
`*TRG`. Pulses use the same elapsed clock, so a pause gives no pulses and
no time jump: the clock stops and the UXG plays silence.

### 2.3 Dump writer

`PdwDump(path, fmt, rf | None)`, where fmt is "uxg", "csv" or "xlsx".
`append(pulses)` and `close() -> note`.

- **CSV:** the columns `TOA (us), Frequency (MHz), PW (us), Amp (dBm),
  Emitter`, written as pulses arrive.
- **Excel:** the same columns through openpyxl's write-only mode. It
  stops at 1,048,575 data rows; the next row holds the note "stopped at
  Excel's row limit, N pulses not written".
- **UXG binary:** RF Studio's `build_file` on close, from the PDWs
  collected during the run, with power relative to the strongest pulse
  (ref = max dBm) as RF Studio's importer does. Before writing, it checks
  `file_issues`.
- TOA in every format is `toa - T0`, so a dump loaded on the UXG replays
  the run.
- A disk error stops the dump with a message; streaming continues.

### 2.4 PDW Stream dock

The dock is in the View menu and docks like the other panels.

- **Target:** host, SCPI port (5025), stream port (5033). "Test
  connection" reads `*IDN?` and `:INST:SEL?` and shows the answers.
- **Signal:**
  - lead time (ms, default 300, range 50 to 5000);
  - UXG max level (dBm, default 0), the `:POW` level of a 0 dB PDW;
  - level offset (dB, default 0), added to the received power;
  - RF output on (default off);
  - SUT receiver sensitivity (dBm, default -70).
- **Record:** a "Record a dump" tick box, the format, and a path with
  Browse.
- **Run:** "Stream to UXG" or "Record only", then Start and Stop. Start
  needs an open scenario.
- **Live:** sent, rate, margin, late, clipped, last drift correction, UXG
  errors, and a per-radar table (radar, pulses in the last second, last
  amplitude). The table refreshes at 2 Hz.
- **Disabled states:**
  - Without a valid RF Studio folder, "Stream to UXG" and the UXG binary
    format are disabled. The tooltip gives `load_rf_studio`'s message.
  - While streaming, the animation speed buttons are locked to 1× with
    the tooltip "the UXG plays in real time".

All settings are kept in settings_store under "pdw_stream", and the RF
Studio folder under "rf_studio_folder" (Settings dialog field with
Browse).

### 2.5 MainWindow

- **Each emitter tick (20 Hz), while the dock is running:**
  - build a RadarSource for every enabled radar on a placed platform
    whose owner had line of sight to the SUT at the last LOS tick, with
    `power_at` bound to `received_power_dbm` and that tick's states,
    antennas and tracking;
  - generate the window from the last end up to `elapsed + lead + 100 ms`;
  - pass the pulses to the stream and the dump.
- **At Start:** if `pdw_rate` is above 750,000 PDW/s (RF Studio's
  `LAN_PDW_RATE`), refuse, naming the three busiest radars.
- **Stopping:**
  - Reset to Start, closing the scenario, and closing FlightCore all call
    the dock's stop.
  - Closing FlightCore waits up to 3 s.
  - If the stream is lost, the dump keeps recording.

### 2.6 Export PDW from a Flight Log session

The emitter's Export PDW dialog becomes "Export PDW dump". The session
comes from the Flight Log as today, and the format is UXG binary, CSV or
Excel. All radars are included.
- Logged samples (about 1 Hz) give each second's positions.
- Line of sight is the terrain check per pair per sample.
- The current scenario's attachments supply the radar and antenna values.
- The generator runs one-second windows over the session's elapsed time.

`build_power_timeline`, `resample_to_pulses` and `write_pdw_csv` are
replaced. `tests/check_pdw_uxg_roundtrip.py` moves to the new path.

## 3. Errors

Each is reported once, in the dock's status line and the log. None stops
the scenario.

| Case | Behaviour |
|---|---|
| RF Studio folder missing or wrong | Streaming and UXG binary disabled with the reason; CSV/Excel work |
| UXG not reachable (5 s) | Message; nothing started |
| UXG error during setup | `:STR:STAT OFF`; dialog with the UXG's error list |
| `*TRG` not acknowledged (10 s) | Setup undone; message |
| Stream port refused while streaming is on | "The UXG's stream port is in use (perhaps by RF Studio)" |
| Connection lost mid-run | State "lost" (red); scenario and dump continue; Start begins a new stream |
| UXG errors while running | Shown in the dock from the 10 s `SYST:ERR?` |
| Over 750k PDW/s at Start | Refused, naming the busiest radars |
| Disk error on the dump | Dump stops with a message; stream continues |
| Excel row limit | Stops with the note row |
| Closing FlightCore while streaming | Stop first, capped at 3 s |

## 4. Testing

All checks run offline. Those needing RF Studio skip with a printed
reason when its folder is missing.

- **`tests/check_pdw_pulses.py`:**
  - PRI spacing exact across window boundaries;
  - merge order;
  - amplitude equals the existing link budget plus pattern gain at a
    known geometry;
  - a rotating radar gives bursts at its scan period;
  - an out-of-sight radar gives none, and the sensitivity cut works;
  - pause gives no pulses and no jump;
  - `pdw_rate` and `busiest`.
- **`tests/check_pdw_uxg_stream.py`** (against RF Studio's `FakeInstrument`):
  - setup, `*TRG` and stream; the PDWs decode with `decode_many` and their
    starts equal `lead + (toa - T0)` to 1 ps; no +714;
  - a forced stall gives late counts and nothing late is sent;
  - a dropped connection sets state "lost";
  - the busy port gives its message;
  - drift query handled, or the check says the fake doesn't answer it.
- **`tests/check_pdw_dump.py`:**
  - UXG binary passes `file_issues` and `parse_file`;
  - CSV imports through `import_file` with the Emitter column kept;
  - the Excel limit note is present;
  - the dump equals what was streamed.
- **`tests/check_pdw_dock.py`** (offscreen):
  - settings saved and restored;
  - disabled states without RF Studio;
  - speed locked while streaming and unlocked after Stop;
  - Stop runs on close.
- **Live checklist, real N5193A:** stream a two-radar scenario; the UXG
  error queue stays empty; pulses show on a receiver or analyser.

## 5. Known limits

- Each radar's PRI is constant: no stagger, jitter or PRF switching. Its
  frequency is fixed: no agility or chirp.
- The SUT receiver is isotropic with matched polarization.
- Geometry is held for each window (2.1). Line of sight is refreshed at
  the LOS tick rate, not per pulse.
- Clutter and multipath are not in the PDWs.
