# Coverage Figures of Merit — Design Spec

## Goal

FlightCore has three independent per-emitter detection mechanisms now:
radar (`fgcore/los/detection.py`), RWR (`fgcore/los/rwr.py`), and EOIR
(`fgcore/los/eoir.py`), all shown per-emitter in the Emitters tab's
table. None of them answer a different, simpler question a real pilot
or planner actually cares about: *over this flight, how much of the
time was I detectable by anything at all?*

This is the second of three follow-on sub-projects approved together
(EOIR shipped; this one; Chains/multi-hop access still to come). In STK
terms, a "Figure of Merit" is normally an area/grid-based coverage
metric. This spec deliberately builds the narrower, flight-centric
version instead: a single live, time-based exposure statistic for the
SUT's own flight, reusing the three detection engines that already
exist rather than adding a fourth physical model or a new map rendering
surface.

## Non-goals (explicitly out of scope for this spec)

- **No area/grid coverage heatmap.** The classic STK "sample a grid of
  ground points, color by access metric" Figure of Merit is a
  materially bigger feature (new map rendering, a grid-sampling loop,
  a choice of per-point metric) and was explicitly not chosen — see
  the brainstorming transcript for this sub-project.
- **No offline/precomputed route analysis.** This does not walk a
  planned route's geometry ahead of time the way the existing
  turn-analysis Excel export does for pursuit guidance. It only
  accumulates while telemetry is actually flowing live, same as every
  other per-tick detection column already in the Emitters tab.
- **No persistence.** The running total is in-memory, per-session
  state — not saved to settings, not written to the flight log
  database, not restored across a restart. Starting is always manual
  (see Semantics below), so nothing needs to resume automatically.
- **No per-emitter or per-mechanism breakdown in this pass.** The
  stat answers "covered by anything, from anywhere" only. A future
  pass could add a breakdown; this spec doesn't block that, but
  doesn't build it either (YAGNI — nothing today asks for it).

## Architecture

A new pure module, `fgcore/los/coverage.py` (no Qt import, matching
`eoir.py`/`rwr.py`/`detection.py`'s own convention of keeping physics/
logic independent of the GUI layer), holds a single `CoverageTracker`
class:

- `start() -> None` — begin/resume accumulating. Idempotent (calling
  it while already running is a no-op, not an error — mirrors this
  project's own "degrade gracefully, don't crash the tick" convention
  used throughout the detection engines).
- `stop() -> None` — pause accumulating. Also idempotent.
- `reset() -> None` — zero both running totals. Works whether running
  or stopped (a reset while running keeps running, just from zero).
- `record_tick(covered: bool, elapsed_sec: float) -> None` — called
  once per LOS check with whether the SUT was covered by anything
  during that interval and how much wall-clock time that interval
  spanned. A no-op while stopped, so `MainWindow` never needs to guard
  this call itself.
- `is_running: bool`, `total_elapsed_sec: float`, `covered_sec: float`,
  `coverage_fraction: float` (read-only properties; `coverage_fraction`
  is `0.0` when `total_elapsed_sec == 0` rather than raising a
  divide-by-zero, matching this project's existing "a defined fallback,
  not a crash" convention for brand-new/never-ticked state).

`MainWindow` owns one `CoverageTracker` instance
(`self._coverage_tracker`), created once in `__init__` alongside the
other per-session dicts (`self._sut_detection_by_marker_id`, etc.).

## Semantics (accumulation, timing, pause/resume)

- **Elapsed time is measured from the real wall-clock gap between
  ticks**, via `time.monotonic()`, not assumed to be a fixed step —
  `_update_los_readings` is throttled to `_LOS_CHECK_INTERVAL_SEC`
  (currently `1.0`s) but a skipped or late tick must not silently
  under/over-count. `MainWindow` tracks the monotonic timestamp of the
  last tick it fed to the tracker (`self._coverage_last_tick_mono: float
  | None`, reset to `None` on `reset()`/`start()` from a stopped state
  so the very first tick after (re)starting contributes zero elapsed
  time instead of a bogus gap measured against a stale timestamp).
- **"Covered" for one tick** = true if, for any emitter marker: radar
  `detection_probability >= 0.5`, OR `SUT RWR` is `True`, OR
  `EOIR detection_probability >= 0.5`. `0.5` reuses EOIR's own existing
  internal convention (`fgcore/los/eoir.py`'s `detected = probability >=
  0.5`) rather than introducing a second threshold value — the first
  real modeling choice in this spec, flagged here rather than buried in
  code.
- **An explicit Disconnect pauses automatically, for free — but a silent
  stall does not, and needs its own guard.** `_update_los_readings`
  does **not** return immediately when there's no live aircraft
  position/altitude (a correction to this spec's original wording,
  made during the final whole-branch review) — it skips the SUT-vs-
  emitter block that `record_tick` lives inside, but the method keeps
  running past it (the emitter-vs-emitter loop still executes). Since
  `self._last_aircraft_position` is only ever reset to `None` inside
  `_disconnect()` (a user-initiated action), an explicit Disconnect
  does make the SUT-vs-emitter block — and therefore the coverage
  tick — stop firing entirely, with no extra code. **But** a stall
  where FlightGear crashes, is closed, or UDP telemetry simply stops
  arriving *without* the user clicking Disconnect leaves
  `self._last_aircraft_position` frozen at its last real value
  forever — the guard above stays satisfied, and coverage would keep
  accumulating time against that stale, frozen position indefinitely.
  This was caught by the final whole-branch review and fixed with an
  explicit freshness check (`_COVERAGE_STALE_DATA_AGE_SEC = 3.0s`,
  reusing the existing `_last_sut_sample_received_at` wall-clock
  timestamp the app's own "Data Age" readout already computes): the
  coverage tick now resets `self._coverage_last_tick_mono` to `None`
  and skips `record_tick` whenever that timestamp is missing or more
  than 3 seconds old, exactly mirroring the Start/Reset/Disconnect
  reset pattern elsewhere in this spec. See `fgcore/gui/main_window.py`'s
  `_update_los_readings` for the actual shipped guard.
- **Start/Stop is pause/resume, not a stopwatch reset.** Stop freezes
  the displayed numbers (and `record_tick` becomes a no-op). Start
  resumes adding to the same total. A separate explicit Reset is the
  only way to zero it — matches the user's own stated preference
  during brainstorming for this sub-project.
- **Multiple emitters, multiple mechanisms**: the OR-combination means
  a 100%-covered emitter and a 0%-covered emitter together still count
  as "covered" for that tick — this is intentional (the stat answers
  "detected by *anything*", not "detected by everything").

## Data model

No new persisted data model. `CoverageTracker` is pure in-memory state
owned by `MainWindow`; nothing is added to `MapMarker`, no new
`AppSettingsStore` key, no new database column or table. This matches
the spec's own "No persistence" non-goal above — there's no preset or
cross-session identity to give it.

## Integration points (UI)

- **`fgcore/gui/widgets/emitters_panel.py`**: a small new row directly
  above the existing Emitters table, containing:
  - A **Start/Stop** `QPushButton` (text toggles between "Start" and
    "Stop" based on current state) emitting new
    `coverage_start_requested`/`coverage_stop_requested` Qt signals —
    mirrors this project's existing panel→`MainWindow` signal
    convention (e.g. `map_panel.py`'s `emitter_added_requested`).
  - A **Reset** `QPushButton`, emitting `coverage_reset_requested`.
  - A `QLabel` readout, a new `set_coverage_readout(text: str, is_running:
    bool) -> None` method on the panel (mirrors `RwrScopePanel.
    set_active_octants`'s own "panel exposes a plain setter, MainWindow
    decides when to call it" shape) — e.g. `"Covered: 38% (4m 32s /
    11m 58s)"`, or `"Covered: -- (not started)"` before the first
    Start. `is_running` was added during implementation (not in this
    spec's original text): the panel never tracks `CoverageTracker`'s
    real running state itself, only which signal its own toggle button
    emits next, so it needs this to flip the button's own "Start"/
    "Stop" label — `MainWindow` remains the only source of truth,
    pushed down through this same call.
- **`fgcore/gui/main_window.py`**:
  - `__init__`: construct `self._coverage_tracker = CoverageTracker()`
    and `self._coverage_last_tick_mono: float | None = None`; connect
    the three new panel signals to three new small handler methods
    that call the tracker's matching method and immediately refresh
    the readout (so Stop/Reset feel instant, not waiting for the next
    1Hz tick):
    - `_on_coverage_start_requested`: calls `self._coverage_tracker.start()`,
      then **always** sets `self._coverage_last_tick_mono = None` —
      regardless of whether this is the very first Start or a resume
      after Stop — so the next tick's `elapsed_sec` is computed as `0.0`
      instead of measuring a bogus gap back to whenever the last tick
      ran (which, after any pause, would wrongly count the paused
      wall-clock time as covered/uncovered elapsed time).
    - `_on_coverage_stop_requested`: calls `self._coverage_tracker.stop()`.
      Does not touch `self._coverage_last_tick_mono` — the next Start's
      handler resets it anyway, and no ticks reach `record_tick` while
      stopped either way.
    - `_on_coverage_reset_requested`: calls `self._coverage_tracker.reset()`
      and also sets `self._coverage_last_tick_mono = None`, for the same
      reason (a reset while running should not have its very next tick
      measure elapsed time back to before the reset).
  - `_update_los_readings`: after the existing per-marker loop
    finishes, compute the combined `covered` boolean from the three
    dicts already populated earlier in that same method
    (`self._sut_detection_by_marker_id`, `self._sut_rwr_by_marker_id`,
    `self._eoir_by_marker_id`). Read `now = time.monotonic()`; set
    `elapsed_sec = 0.0` if `self._coverage_last_tick_mono is None`,
    else `now - self._coverage_last_tick_mono`; call
    `self._coverage_tracker.record_tick(covered, elapsed_sec)`; set
    `self._coverage_last_tick_mono = now` unconditionally (so the
    *next* tick always has a real previous timestamp to diff against,
    even though this call's own `elapsed_sec` used the `None` fallback
    — this is what makes the first tick after any Start/Reset
    contribute exactly `0.0` rather than skipping a tick entirely).
    Then call a new `_refresh_coverage_readout()` helper that formats
    the tracker's current numbers and pushes them via
    `self._emitters_panel.set_coverage_readout(...)`.

## Known limitations (flagged now, not discovered live and patched later)

- **The 0.5 threshold is a modeling choice, not a measured constant** —
  same category of simplification as every preset in this project's
  detection engines; reusing EOIR's own existing convention rather than
  inventing a new number, but still worth a second look if it ever
  looks wrong in practice.
- **A tick with zero visible/configured emitters** reads as
  `covered=False` for that tick (there's nothing to be covered by) -
  contributes to `total_elapsed_sec` but not `covered_sec`, which is
  the correct behavior, not an edge case needing special-casing.
- **Not yet visually confirmed live** — same standing caveat as every
  other sub-project this session: the accumulator logic will be
  verified exact via throwaway scripts, but nobody will have watched
  Start/Stop/Reset behave correctly against a real running FlightGear
  session until you try it.

## Testing approach

No automated test suite in this project (established convention) —
throwaway Python scripts with `assert` + a printed pass marker,
deleted after verification, same as every other sub-project this
session:

- `CoverageTracker` in isolation: starts at zero; `record_tick` while
  stopped is a no-op; start → record_tick(covered=True, 2.0) →
  record_tick(covered=False, 3.0) → `total_elapsed_sec==5.0`,
  `covered_sec==2.0`, `coverage_fraction==0.4`; stop freezes (a
  `record_tick` call after `stop()` changes nothing); start again
  resumes adding to the same total (not a reset); `reset()` zeroes
  both totals whether running or stopped; `coverage_fraction` is
  `0.0` (not an exception) when `total_elapsed_sec == 0`.
- A wiring smoke test: import `fgcore.gui.main_window`, confirm
  `MainWindow` constructs a `CoverageTracker` and the panel exposes
  the three new signals and the setter method, the same shape as
  EOIR's own Task 5 wiring check.
