# Chains (Multi-Hop Access) — Design Spec

## Goal

FlightCore's Emitters tab already answers, per emitter, "is this specific
emitter detecting the SUT right now" (radar Detection %, SUT RWR, EOIR %)
and, as of the previous sub-project, a single aggregate "was the SUT
detected by *anything*, what fraction of the time" (Coverage Figures of
Merit). Neither answers a third, related question: *which specific
emitter(s) have the SUT right now, and did custody ever hand off cleanly
from one to another, or was there a real gap with nobody watching?*

This is the third and final of three follow-on sub-projects approved
together (EOIR shipped, Coverage Figures of Merit shipped, this one).
In STK terms, a "Chain" computes access through a *sequence* of objects.
This spec deliberately builds the narrower, SUT-handoff-tracking version
of that idea rather than a general relay/graph-reachability feature
between arbitrary emitters (see Non-goals) — see the brainstorming
transcript for this sub-project for why.

## Non-goals (explicitly out of scope for this spec)

- **No arbitrary relay/graph-reachability feature.** This does not answer
  "can emitter A relay to emitter D through B and C" for arbitrary
  endpoints — it only tracks custody of the SUT specifically. A general
  graph-reachability feature over the existing emitter-vs-emitter
  Cross-Reference data was considered and explicitly not chosen.
- **No new detection physics.** "Covered" reuses exactly the same
  three-mechanism union Coverage Figures of Merit already computes each
  tick (radar Detection % >= 0.5, SUT RWR = Yes, or EOIR % >= 0.5) — no
  fourth model, no new threshold.
- **No database persistence.** Like `CoverageTracker`, the chain/handoff
  history is in-memory only, for the current session. This keeps
  `Reset`'s meaning identical across both trackers (see Architecture) —
  diverging into a database-backed history here would mean Reset zeroes
  one tracker's state but leaves rows behind for the other, which this
  spec deliberately avoids.
- **No separate Start/Stop/Reset control.** Reuses Coverage Figures of
  Merit's existing buttons — see Architecture.

## Architecture

A new pure module, `fgcore/los/chains.py` (no Qt import, matching every
other `fgcore/los/*.py` module), holds a `ChainTracker` class tracking
**coverage intervals** rather than a single running total:

- `record_tick(covered_marker_ids: set[int], label_for: Callable[[int],
  str], now: float) -> None` — called once per LOS check (same cadence
  as `CoverageTracker.record_tick`) with the set of marker ids currently
  covering the SUT (by any of the three mechanisms, resolved by
  `MainWindow` before calling this — `ChainTracker` has no knowledge of
  radar/RWR/EOIR, same purity boundary as `CoverageTracker`), a callable
  to resolve a marker id to its display label, and the current
  wall-clock time. Compares the new covering set against what was open
  on the previous call: closes intervals for ids no longer covering,
  opens new intervals for ids newly covering, and manages a synthetic
  `"GAP"` interval (see Data model) that is open exactly when no real
  emitter is covering.
- `pause(now: float) -> None` — force-closes every currently-open
  interval (including an open `GAP`) at the given time, without opening
  anything new. Called by `MainWindow` in every situation where ticking
  itself pauses: the user pressing **Stop**, a FlightGear **Disconnect**,
  and a stale-telemetry tick (see Semantics) — unifying all three under
  one mechanism rather than treating them as different cases.
- `reset() -> None` — discards everything, open and closed, with no
  attempt to close anything first (there is nothing meaningful to record
  about an interval the user is explicitly asking to forget).
- Read-only properties: `open_events` (currently-open intervals, for the
  live indicator), `closed_events` (finished intervals, for the log
  table/export), `all_events` (closed + open together, time-ordered, for
  display — an open interval's `ended_at` is `None`).

`MainWindow` owns one `ChainTracker` instance alongside its existing
`CoverageTracker`, constructed once in `__init__`. Both are ticked from
the exact same spot inside `_update_los_readings` — the `else` branch of
the existing stale-telemetry check Coverage Figures of Merit's own final
review added. `ChainTracker` has no `is_running` concept of its own —
unlike `CoverageTracker`, whose `record_tick` is already a no-op
internally while stopped (so `MainWindow` calls it unconditionally every
fresh tick without needing to check anything first). Since `ChainTracker`
has no equivalent internal gate, `MainWindow` must check
`self._coverage_tracker.is_running` itself before calling `ChainTracker.
record_tick` in that same fresh-telemetry branch — without this explicit
check, `ChainTracker` would start opening intervals from the moment
telemetry starts flowing, even before the user ever presses **Start**,
which would defeat the whole point of sharing that session control. No
equivalent check is needed before `ChainTracker.pause()` calls (Stop,
Disconnect, a stale tick) — `pause()` on an already-empty tracker is a
safe no-op by construction (nothing is open to close).

## Semantics

- **"Covering" reuses Coverage Figures of Merit's exact per-emitter
  check**, evaluated per marker instead of OR'd across all of them:
  marker `id` is in `covered_marker_ids` iff `(detection_by_marker_id.get(id)
  or 0.0) >= 0.5` OR `rwr_by_marker_id.get(id, False)` OR
  `(eoir_by_marker_id.get(id) or 0.0) >= 0.5`.
- **Labeling**: an airborne emitter uses its existing `EmitterIdentity.label`
  ("E1", "E2", ...) from the shared `EmitterIdentityRegistry`. A static/
  marine/ship emitter has no such identity (the registry is explicitly
  airborne-only) but *can* still cover the SUT via radar alone, so it
  falls back to its plain `MapMarker.name`. `label_for(marker_id)` is a
  `MainWindow`-level closure resolving this, handed to `record_tick` each
  call — `ChainTracker` itself just stores whatever string it's given.
- **The GAP interval**: represented with `marker_id=None`, `label="GAP"`.
  Opens on a tick where `covered_marker_ids` is empty and no `GAP` is
  already open; closes the moment any real marker id appears in a
  later tick. A tick with zero emitters configured at all is a `GAP`
  tick, same as a tick where every configured emitter's checks all come
  back negative — there's no meaningful distinction between "nobody is
  covering because none exist" and "nobody is covering despite emitters
  existing" for this feature's purpose.
- **Stop, Disconnect, Reset, and a stale-telemetry gap all pause
  ticking — but only Stop, Disconnect, and a stale gap close open
  intervals; Reset discards them instead.** Concretely:
  `_on_coverage_stop_requested` (shared with Coverage Figures of Merit)
  now also calls `chain_tracker.pause(now)`; the stale-telemetry branch
  inside `_update_los_readings` now also calls `chain_tracker.pause(now)`
  instead of simply skipping; `_on_coverage_reset_requested` calls
  `chain_tracker.reset()`. **`_disconnect` needs its own explicit
  `chain_tracker.pause(now)` call too** — not just reachable through the
  stale-telemetry branch — because `_update_los_readings`'s own outer
  guard (`if self._last_aircraft_position is not None...`) means that
  branch never runs at all once `_last_aircraft_position` is `None`;
  without this, an interval open at the moment of a Disconnect would sit
  open in memory forever rather than being closed, the same bug Coverage
  Figures of Merit's own final review found and fixed for
  `_coverage_last_tick_mono` specifically. `_on_coverage_start_requested`
  does **not** need to call anything on `ChainTracker` — there is
  nothing open to resume (the prior `pause()` already closed
  everything), so the very next `record_tick` after Start naturally
  opens fresh intervals for whatever is covering at that moment.
- **Why pause closes intervals (a deliberate trade-off, not an
  oversight)**: if a Stop/stale-gap did NOT close open intervals,
  whatever interval was open when ticking resumes would have its
  eventual duration include the paused wall-clock time — silently
  counting a pause (or a telemetry stall) as real coverage time, which
  nothing actually observed. Closing on pause keeps every reported
  interval's duration honest, at the cost of showing what was
  conceptually one continuous coverage span as two separate intervals
  if it genuinely continued across a Stop/resume or a telemetry blip.
  Flagged explicitly below, not silently accepted.

## Data model

```python
from dataclasses import dataclass

@dataclass
class ChainEvent:
    marker_id: int | None   # None for the synthetic GAP interval
    label: str              # "E1", "E2", ..., a MapMarker.name, or "GAP"
    started_at: float       # time.time(), wall-clock (matches
                             # _last_sut_sample_received_at's own
                             # convention, not time.monotonic())
    ended_at: float | None  # None while the interval is still open
```

No new persisted data model — matches the "No database persistence"
non-goal above. Nothing is added to `MapMarker`, no new
`AppSettingsStore` key, no new database table.

## Integration points (UI)

- **`fgcore/gui/widgets/emitters_panel.py`**: alongside the existing
  Coverage Figures of Merit row —
  - A new `QLabel` live indicator, a new `set_chain_readout(text: str)`
    method on the panel (plain setter, `MainWindow` decides when to call
    it — same shape as `set_coverage_readout`) — e.g. `"Covered by: E1,
    E3"`, `"GAP - no coverage"`, or `"-- (not started)"`.
  - A new small `QTableWidget` log panel below the main Emitters table,
    one row per entry in `all_events` (most recent first), columns:
    **Emitter**, **Started**, **Ended** (blank while open), **Duration**.
    For a still-open interval, **Duration** is computed live as
    `now - started_at` at render time (not frozen at the moment the row
    was first drawn) — the table already repaints every tick alongside
    the readout, so an open row's duration keeps advancing the same way
    the Coverage Figures of Merit readout's own elapsed time does. A new
    `set_chain_log(events: list[ChainEvent], now: float)` method rebuilds
    this table's rows — same "MainWindow pushes, panel just renders"
    shape as every other table on this panel.
  - An **Export Chain Log...** `QPushButton`. Matches this project's
    existing export convention exactly (`LoggingPanel._on_export`, in
    `fgcore/gui/widgets/logging_panel.py`): the *panel* opens the
    `QFileDialog.getSaveFileName` itself (one combined filter, `"Excel
    files (*.xlsx);;CSV files (*.csv)"`, letting the save dialog's own
    filter dropdown pick the format rather than two separate buttons —
    there's no third "text" format here, unlike `LoggingPanel`'s three),
    and only emits a new `chain_log_export_requested(out_path: str)`
    signal with the already-resolved path if the user didn't cancel.
    `MainWindow` — which already holds `ChainTracker`'s data, never the
    panel — does the actual writing.
- **`fgcore/gui/main_window.py`**:
  - `__init__`: construct `self._chain_tracker = ChainTracker()`
    alongside `self._coverage_tracker`.
  - `_update_los_readings`: in the existing stale-telemetry `if`/`else`,
    call `self._chain_tracker.pause(now)` in the stale branch; in the
    fresh branch, call `self._chain_tracker.record_tick(covered_marker_ids,
    self._label_for_marker, now)` **only if `self._coverage_tracker.
    is_running`** (see Architecture above for why this check is
    necessary here but not before `CoverageTracker`'s own call), right
    alongside the existing `CoverageTracker` calls. A new small
    `_label_for_marker(self,
    marker_id: int) -> str` helper resolves the identity-or-name fallback
    described in Semantics.
  - `_on_coverage_stop_requested`/`_on_coverage_reset_requested`: extended
    to also call `self._chain_tracker.pause(time.time())` /
    `self._chain_tracker.reset()` respectively, then refresh the new
    readout/log the same way they already refresh the coverage readout.
  - `_disconnect`: extended to also call
    `self._chain_tracker.pause(time.time())`, right alongside its
    existing `self._coverage_last_tick_mono = None` reset — see
    Semantics above for why this can't wait for a future tick.
  - A new `_on_chain_log_export_requested(self, out_path: str) -> None`
    handler (connected to the panel's `chain_log_export_requested`
    signal, which already carries the resolved, user-chosen path — see
    the panel bullet above): writes `self._chain_tracker.all_events`
    directly via `openpyxl` if `out_path` ends in `.xlsx`, or the stdlib
    `csv` module otherwise — a small new function, **not** routed
    through `fgcore/flightlog/exporters.py`'s session_id/database-backed
    machinery (see the "No database persistence" non-goal).

## Known limitations (flagged now, not discovered live and patched later)

- **A pause fragments an otherwise-continuous interval into two**, as
  explained in Semantics above — a deliberate accuracy-over-tidiness
  trade-off, not a bug.
- **No cross-session history.** Like Coverage Figures of Merit, a Reset
  or an app restart loses everything. This matches the "No database
  persistence" non-goal; a future pass could add real persistence if
  this ever needs to survive a restart.
- **Not yet visually confirmed live** — same standing caveat as every
  other sub-project this session: the interval-tracking logic will be
  verified exact via throwaway scripts and real tick-method tests, but
  nobody will have watched the live indicator and log table update
  correctly against an actual running (and actually handed-off-between-
  emitters) FlightGear session until you try it.

## Testing approach

No automated test suite in this project — throwaway Python scripts with
`assert` + a printed pass marker, deleted after verification, matching
every other sub-project this session:

- `ChainTracker` in isolation: a single emitter's covering interval
  opens and closes correctly across ticks; two emitters covering
  simultaneously both get independent open intervals; a `GAP` opens
  when the covering set goes empty and closes when it doesn't; `pause()`
  closes everything open (including an open `GAP`) without opening
  anything new; `reset()` discards both open and closed history with no
  attempt to close anything first; a `record_tick` immediately after a
  `pause()` opens a fresh interval rather than reopening/extending the
  one `pause()` just closed.
- A wiring smoke test, following the established pattern from Coverage
  Figures of Merit's own Task 3: construct a real `MainWindow`, drive
  real ticks through `_update_los_readings()` with a real emitter marker
  in range, confirm `ChainTracker` state changes correctly through the
  actual tick method (not a reimplementation of its logic), confirm
  `_on_coverage_stop_requested`/`_on_coverage_reset_requested` reach
  `ChainTracker` correctly, and confirm the stale-telemetry branch calls
  `pause()` rather than silently doing nothing to `ChainTracker` (the
  one behavior that's new relative to how Coverage Figures of Merit's
  own stale branch already worked).
