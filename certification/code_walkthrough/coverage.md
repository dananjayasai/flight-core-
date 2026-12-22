# Code Walkthrough: `fgcore/los/coverage.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 64
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module is a small, live, in-memory accumulator for the "Coverage Figures of Merit" statistic: what fraction of a manually start/stop-controlled wall-clock window the SUT was "covered" (as determined entirely by the caller) versus not. Its own header docstring is explicit about its deliberately narrow scope: it is "pure Python, no Qt," and it "has no knowledge of emitters, markers, or detection mechanisms" — `MainWindow` (out of scope) computes the single `covered` boolean each tick and hands it to this module already resolved. This is a clean separation: the detection logic that decides *whether* the SUT is covered lives elsewhere (`detection.py`, `rwr.py`, `eoir.py`, each reviewed separately); this module only accumulates the resulting time statistics.

## 2. Walkthrough

### 2.1 `CoverageTracker.__init__` / `is_running` / `total_elapsed_sec` / `covered_sec` properties

- **What it does:** Initializes `_running=False`, `_total_elapsed_sec=0.0`, `_covered_sec=0.0`. The three properties are plain read-only accessors.
- **Why it's built this way:** Simple, minimal state — exactly what the stated single responsibility (accumulate covered vs. total time) requires, nothing more.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns.

### 2.2 `coverage_fraction` property

- **What it does:** Returns `0.0` when `_total_elapsed_sec == 0.0`, else `_covered_sec / _total_elapsed_sec`.
- **Why it's built this way:** The docstring explicitly justifies the `0.0`-not-divide-by-zero choice on a stated philosophical basis, not just a crash-avoidance one: "there's no meaningful fraction of zero elapsed time, and 'not covered' is a more honest default than 'fully covered' for a stat nobody has started" — i.e., the choice of which sentinel to return (0.0 rather than, say, 1.0 or `None`) was made deliberately for what it implies to a viewer, not merely to avoid an exception.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This is a good example of a seemingly trivial guard clause actually encoding a real design judgment (which of several "safe" fallback values is the *honest* one for a never-started stat) rather than an arbitrary choice — worth noting as a positive practice, small as it is.

### 2.3 `start()` / `stop()` / `reset()`

- **What it does:** `start`/`stop` toggle `_running`. `reset` zeroes both accumulators (but not `_running`).
- **Why it's built this way:** The class's own docstring states Start/Stop is "pause/resume — stopping and starting again continues adding to the same total; `reset()` is the only way to zero it," a deliberate, named distinction between pausing and resetting.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `reset()` correctly leaves `_running` untouched — resetting the accumulated totals does not implicitly stop an in-progress tracking session, consistent with the documented pause/resume-vs-reset distinction. No concerns.

### 2.4 `record_tick()`

- **What it does:** A no-op while `_running` is `False`. Otherwise adds `elapsed_sec` to `_total_elapsed_sec`, and additionally to `_covered_sec` if `covered` is `True`.
- **Why it's built this way:** The docstring explains the no-op-while-stopped behavior is deliberate specifically so callers never need to guard this call themselves — and that this is "what makes a FlightGear disconnect (no new ticks arrive at all) and the manual Stop button behave identically from this class's point of view": a disconnect simply means no ticks arrive, which has the same accumulation effect as the tracker being explicitly stopped, without needing separate handling for the two cases.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Correct, minimal logic. No concerns.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** The class itself is necessarily stateful (it is an accumulator by design), but this is the same, explicitly-anticipated carve-out `CODING_STANDARD.md` §4 grants `AutopilotController` — the standard's concern is about hidden *module-level* mutable state affecting unrelated logic, not a small, self-contained, single-purpose accumulator class whose entire state is its own explicit instance fields.
- **§5 (No non-deterministic ordering / no clock reads):** Followed — the class never reads a clock itself; `elapsed_sec` is always supplied by the caller.
- **§6 (Exceptions for I/O failure only):** Followed — no exception anywhere in the file.
- **§7 (Bounded complexity):** Followed — every method is a few lines.
- **§8 (Named constants, cited source):** Not applicable — no magic numbers in this file.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- `CoverageTracker` is a small accumulator with three fields and a few short methods, so it is easy to read, and it is pure Python with no Qt and no clock reads.
- `record_tick` is a no-op while stopped, so callers never guard it. A FlightGear disconnect (no ticks arrive) and the Stop button therefore behave identically.
- Start and Stop are pause and resume, and only `reset()` clears the totals. `reset()` leaves `_running` alone, so resetting does not end a tracking session.
- `coverage_fraction` returns `0.0` for zero elapsed time, a deliberate choice of "not covered" over "fully covered" for a stat that has not started, and it avoids a divide by zero.
- `elapsed_sec` is supplied by the caller, so tests need no clock, and the whole file is a few lines with nothing hidden.

**Cons and limits**

- The class does not detect anything. It trusts the caller's `covered` flag and `elapsed_sec`, so a wrong flag or a wrong elapsed value (for example a stall in telemetry) is counted as given.
- Start, stop and reset are shared by convention with `ChainTracker`, which has no `is_running` of its own. Nothing in code or an assertion keeps the two in step.
- It stores only two running totals, so there is no per-interval history, and a fraction cannot be recomputed for a sub-window.
- A negative `elapsed_sec` is not rejected and would be added as it is.
- There are no `PSAC.md` entries or requirement IDs for the module.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- No correctness defects were found. This is a small, well-scoped, correctly-reasoned accumulator with no detection logic of its own — the Start/Stop/Reset semantics and the disconnect-equals-stop behavior were both checked against the class's own documented intent and found correctly implemented.
- No other findings.
