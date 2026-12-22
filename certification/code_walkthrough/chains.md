# Code Walkthrough: `fgcore/los/chains.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 106
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module is a live, in-memory interval tracker for the "Chains (multi-hop access)" statistic: which specific emitter(s) have custody of the SUT at any given moment, represented as a set of open/closed time intervals — one per emitter that has ever covered the SUT, plus a synthetic "GAP" interval open exactly when nothing is covering it. Like `coverage.py` (reviewed separately), its own header docstring is explicit that it is "pure Python, no Qt" and "has no knowledge of emitters, markers, or detection mechanisms" — `MainWindow` resolves the set of currently-covering marker IDs and a label for each, and this module only manages the resulting interval bookkeeping.

## 2. Walkthrough

### 2.1 `ChainEvent` dataclass and `_GAP_LABEL`

- **What it does:** Holds `marker_id` (`None` for the synthetic GAP interval), `label` (the emitter's display identity, or `"GAP"`), `started_at`/`ended_at` (wall-clock `time.time()` values — the docstring explicitly notes this matches `MainWindow._last_sut_sample_received_at`'s own convention, **not** `time.monotonic()`), with `ended_at` staying `None` while the interval is still open.
- **Why it's built this way:** Explicitly cross-referencing the exact wall-clock convention another, out-of-scope module already uses is a good practice — it means any future caller passing a `now` value sourced consistently with that convention will produce correctly comparable timestamps, and a caller who mixed in `time.monotonic()` instead would be deviating from an explicitly documented contract, not merely guessing at an implicit one.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns — the convention is clearly stated and, on inspection, this module never reads a clock itself (all `now` values are caller-supplied), so the burden of honoring the wall-clock-not-monotonic convention falls correctly on the caller, consistent with `CODING_STANDARD.md` §5's general principle (even though this file is not within that standard's current stated scope).

### 2.2 `ChainTracker.__init__` / `open_events` / `closed_events` / `all_events` properties

- **What it does:** `_open` is a `dict[marker_id_or_None, ChainEvent]` of currently-open intervals; `_closed` is a list of finished ones. `all_events` returns the closed history followed by whatever's still open, sorted by `started_at` — "the shape both the log table and the export need," per its own comment.
- **Why it's built this way:** Using a dict keyed by marker ID (with `None` as the GAP sentinel key) for `_open` rather than a list allows O(1) lookup/update of a specific marker's open interval in `record_tick` (§2.4), which needs to check membership and open/close individual entries every tick.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns — a reasonable, efficient data-structure choice for the access pattern this class actually needs.

### 2.3 `ChainTracker` class docstring

- **What it does:** States explicitly that this class "has no `is_running` concept of its own" and shares its start/stop/reset window with the separate `CoverageTracker` class (per the design spec's "Architecture" section, cross-referenced by name).
- **Why it's built this way:** Rather than duplicating start/stop state independently in two classes that are meant to be driven by the same external window, this class leaves that concept entirely to its caller, relying only on `record_tick`/`pause`/`reset` being called (or not called) at the right times by that shared external controller.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This is a reasonable design choice given the stated architecture, but it does mean this class's own correctness (specifically, whether GAP/marker intervals open and close at the right real-world moments) depends entirely on its caller invoking `record_tick`/`pause` consistently with `CoverageTracker`'s own start/stop calls — a cross-class invariant enforced only by convention/documentation, not by any shared code or assertion in either class. Not a defect in this file considered alone, but worth noting as a coupling risk between the two trackers (see §5).

### 2.4 `record_tick()`

- **What it does:** Given the current set of covering marker IDs, a `label_for` callback, and the current time: computes `currently_open_marker_ids` (every non-`None` key in `_open`), then `newly_covering` (markers newly in the covering set) and `no_longer_covering` (markers that were open but are no longer covering). Closes every no-longer-covering marker's interval, then opens a fresh interval (calling `label_for` only for genuinely new openings, never for already-open ones) for every newly-covering marker. Finally manages the GAP interval: if any marker is covering, closes an open GAP (if one is open); if no marker is covering and no GAP is already open, opens one.
- **Why it's built this way:** Calling `label_for` only for markers that are "newly opening an interval, never for ids already open" (per the docstring) is a deliberate efficiency/correctness choice — it means `label_for` need not be idempotent or cheap to call repeatedly every tick for markers that are already tracked, and avoids any risk of a marker's displayed label silently changing mid-interval if `label_for`'s own resolution logic were ever to produce a different answer on a later call for the same marker ID.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The set-difference-based open/close logic was independently traced through several scenarios (a marker newly covering with nothing else active; two markers covering simultaneously with one dropping out while the other remains; a transition from one covering marker directly to a different one with no gap in between; a transition into or out of a pure GAP state) and in each case produces the correct open/close behavior. One subtlety confirmed correct: when one marker stops covering at the exact same tick a different marker starts (a direct hand-off with no GAP), `no_longer_covering` and `newly_covering` are computed from the *same* `covered_marker_ids` snapshot, so the old marker closes and the new one opens in the same call, with no spurious GAP interval opened and immediately closed in between — the GAP-interval logic correctly only acts on `covered_marker_ids` being empty, not on the transient per-marker churn.

### 2.5 `pause()`

- **What it does:** Force-closes every currently-open interval (including an open GAP) at the given time, without opening anything new.
- **Why it's built this way:** The docstring explains this is called whenever ticking itself pauses — "Stop, Disconnect, or a stale-telemetry tick" — and that pausing *closes* intervals rather than silently leaving them open across the gap, specifically so a long real-world pause (e.g., the user stops the scenario, does something else, and resumes much later) doesn't get misrepresented as one continuous, uninterrupted interval of coverage (or of GAP) spanning the entire pause.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This is an important, deliberately-reasoned design decision, not an incidental behavior — the alternative (leaving intervals open across a pause) would silently corrupt the resulting interval log's meaning for any session involving a pause, and the docstring is explicit about why all three pause triggers (Stop, Disconnect, stale telemetry) need the same treatment. No concerns.

### 2.6 `reset()` / `_close()`

- **What it does:** `reset()` clears both `_open` and `_closed` with no attempt to close anything first — the docstring states plainly "there's nothing meaningful to record about an interval the user is explicitly asking to forget." `_close()` pops an entry from `_open`, sets its `ended_at`, and appends it to `_closed`.
- **Why it's built this way:** `reset`'s "don't bother closing first" behavior is a deliberate, reasoned choice (not an oversight) — since the whole point of `reset` is to discard everything, including open intervals, finalizing their `ended_at` before discarding them would add work with no benefit, since the result is discarded either way.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns — both functions are small, correct, and consistent with their own stated intent.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed, including the `dict[int | None, ChainEvent]` and `Callable[[int], str]` type annotations.
- **§3 (No dynamic dispatch/eval/exec):** Followed — `label_for` is an ordinary, explicitly-typed callback parameter, not dynamic attribute-based dispatch.
- **§4 (No global mutable state):** The class is necessarily stateful (an interval tracker, by definition), the same reasoned carve-out discussed in `coverage.md` §3 — no *module-level* mutable state exists, and the class's own decision logic (`record_tick`'s set-difference computation) depends only on its own parameters and its own existing `_open` state, not on any external or hidden context.
- **§5 (No non-deterministic ordering / no clock reads):** Followed — the class never reads a clock itself; all `now` values are caller-supplied, and the explicit wall-clock-not-monotonic convention is documented (§2.1).
- **§6 (Exceptions for I/O failure only):** Followed — no exception anywhere in the file is used for an in-band computational result. (`_close`'s `self._open.pop(marker_id)` without a default would raise `KeyError` if called with a marker ID not currently open — but every call site in this file, `pause`'s loop over `list(self._open.keys())` and `record_tick`'s loop over `no_longer_covering` (itself derived from `_open`'s own keys), only ever calls `_close` with a key already confirmed present, so this is not a reachable failure mode given the file's own current call sites.)
- **§7 (Bounded complexity):** Followed — every method is compact and single-purpose.
- **§8 (Named constants, cited source):** Followed — `_GAP_LABEL` is named, with its purpose self-evident from use.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- `chains.py` is pure Python with no Qt and no emitter knowledge, and it never reads a clock (every `now` is passed in), so the interval logic can be tested on its own.
- `record_tick` works from set differences on one `covered_marker_ids` snapshot, so a direct hand-off from one emitter to another closes the old interval and opens the new one in the same call, with no false GAP in between. The record traced several hand-off and GAP cases by hand and found them correct.
- `label_for` is called only when an interval opens, so the displayed label cannot change mid-interval and the callback need not be cheap or repeatable.
- `_open` is a dict keyed by marker id (with `None` for the synthetic GAP), so each tick looks up and updates an interval in constant time.
- `pause()` closes every open interval, including GAP, so a long pause (Stop, Disconnect or a stale-telemetry tick) is not logged as one unbroken stretch of coverage.
- `all_events` returns closed plus open intervals sorted by start time, which is the shape the log table and the export both need.

**Cons and limits**

- The class has no `is_running` of its own. It is correct only if the caller drives it in lockstep with `CoverageTracker`'s start and stop, and nothing in code or an assertion enforces that, only convention.
- Timestamps are wall-clock `time.time()` values to match `MainWindow`'s convention, not `time.monotonic()`. A system clock change during a run would distort interval start and end times.
- `_closed` is a plain list with no cap, and `all_events` copies and re-sorts it on every call. Over a very long run with many coverage changes the list keeps growing and each read gets slower. This has not been measured as a problem.
- `_close` pops without a default, so it would raise `KeyError` for a marker that is not open. The current call sites only pass open keys, but a new caller could trip it.
- `reset()` discards open intervals without closing them, by design, so there is no way to recover an interval after a reset.
- There are no `PSAC.md` entries or requirement IDs for this module.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **Cross-class coupling risk (disclosed, not enforced):** this class deliberately has no `is_running` of its own and relies on being driven in lockstep with the separate `CoverageTracker`'s start/stop window, per the design spec's own stated architecture — correct as designed, but the invariant is maintained entirely by caller discipline, with no shared code or runtime check tying the two trackers' states together.
- **Positive finding:** the `pause()` method's rationale (closing, not leaving open, every interval across a real-world pause) is a well-reasoned design decision with a clearly stated justification, correctly applied to all three of its documented trigger cases.
- No correctness defects were found in the open/close/GAP-management logic; several realistic transition scenarios (simultaneous coverage, direct hand-off between markers, GAP entry/exit) were independently traced through `record_tick` during this walkthrough and all produced the correct result.
