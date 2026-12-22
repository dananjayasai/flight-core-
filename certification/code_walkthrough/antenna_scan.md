# Code Walkthrough: `fgcore/antennas/scan.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 146
**Requirements traced (if any):** None currently tagged — this file (and the new `fgcore/antennas/` directory, like the whole `fgcore/los/` directory) post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

A rotating or sector-scanning radar only sees a target when its beam passes over it. This module answers the three questions that need: where the beam points at a given scenario time (`beam_azimuth`), did it pass a given bearing between two 1 Hz ticks (`swept`), and what was the result of the last pass and how old is it (`SweepTracker`). Design is in `docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md` §2.3. The module is plain Python with no Qt and takes time as a parameter (the scenario's `SimElapsedClock` seconds), so pausing the scenario stops the beam and 2x doubles it, and a verify script can drive it with made-up times.

All azimuths are in the antenna's own frame (a compass bearing on a ground or sea platform, nose-relative on an aircraft); the caller subtracts the aircraft's heading from a target's compass bearing before calling (`attachment_detection.radar_result` does).

## 2. Walkthrough

### 2.1 `sector_scan_offset()`

- **What it does:** A sector scan's offset from its centre at time t: a triangle wave from −w to +w and back once per `scan_period_s`, w = `scan_width_deg / 2`. With phase p = (t mod T)/T it is `−w + 4wp` for p ≤ 0.5 and `3w − 4wp` after.
- **Why it's built this way:** A constant angular rate out and back is how a mechanically scanned sector radar moves; the triangle wave is the simplest exact form and has a closed-form position at any t (no integration, so no drift).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Re-derived: at p = 0 the offset is −w, at p = 0.5 it is `−w + 2w = +w`, at p = 1 it is `3w − 4w = −w`; both branches agree at p = 0.5. The beam starts each period at the −w edge, so at scenario time 0 a sector scan points at its left edge, not its centre. The angular rate is a constant `4w/T` deg/s (the width 2w is covered twice per period), with an instant reversal at each end.

### 2.2 `beam_azimuth()`

- **What it does:** Rotating: `az_deg + 360·t/T`, minus for counter-clockwise, mod 360. Sector scan: `az_deg + sector_scan_offset`, mod 360. Fixed and track: `az_deg` (a track beam's direction comes from its target, which the caller supplies).
- **Why it's built this way:** Position as a pure function of time, like the spinning sensor in C1, so pause and speed-up are exact.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Finding: a rotating beam has no phase setting other than `az_deg`, so every rotating radar with the same start azimuth and period is in step; with the 10 s default they all point north at scenario time 0. A negative `t` (not possible with the clock) would still give a valid azimuth because Python's modulo is non-negative.

### 2.3 `_wrap180()`

- **What it does:** Wraps an angle into [−180, 180).
- **Why it's built this way:** The sector test compares signed offsets from the sector's centre.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** None.

### 2.4 `swept()`

- **What it does:** True when the beam passed `target_az_deg` between `t_prev_s` and `t_now_s`, the swept arc widened by `half_bw_deg` (half the azimuth −3 dB beamwidth) on each side. No time passed or time ran backwards: False. **Rotating:** a gap of a full period or more always paints. Otherwise the start azimuth and the arc `360·Δt/T` are found, the target's angular distance from the start is measured in the rotation direction (`(target − start) mod 360` clockwise, `(start − target) mod 360` counter-clockwise), and the target is swept when `distance ≤ arc + half_bw` or `distance ≥ 360 − half_bw` (the target is just *behind* the start by less than the half-beamwidth, so the beam's leading edge already covers it). **Sector scan:** the target's offset from the centre must lie within `scan_width/2 + half_bw` (else False even for a long gap); a gap of a full period or more then paints; otherwise the swept offsets are the minimum to maximum of the triangle wave over the interval, taken from its two ends plus every turning point inside the interval, widened by `half_bw`. **Fixed and track never sweep:** False.
- **Why it's built this way:** The tick is 1 Hz, so a 3° beam rotating every 10 s (36°/s) moves 36° between ticks: sampling the beam position at tick times would skip over any target narrower than the step. Testing the whole arc swept since the last tick catches every pass. The wrap handling is for a target near the start azimuth, where the modulo wraps from 359 to 0.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Checked by hand: start 350°, clockwise, arc 36°, target 5°: distance 15° ≤ 36° → swept (the arc crosses north). Target 345° with half-beamwidth 1.5°: distance 355° ≥ 358.5°? No (355 < 358.5) → not swept; with half-beamwidth 6° the leading edge covers it and distance ≥ 354° → swept. For a sector scan, the turning points of the triangle wave are the integer multiples of the half period: with `turn = floor(t_prev/half_period) + 1`, each `turn·half_period` inside (t_prev, t_now] adds −w when `turn` is even (a whole period, the lower end) and +w when odd; a gap shorter than a period can contain at most two. Finding: a gap exactly one period long or more returns True without looking at the target's position inside the sector, which is correct because the beam covers the whole sector in any full period. Finding: when `t_now − t_prev` is shorter than one period the test uses the target's azimuth only, so a radar whose beam is at a different *elevation* from the target still paints (elevation is handled by the gain, not the sweep).

### 2.5 `_Track` (dataclass)

- **What it does:** One key's memory: `last_t_s` (the previous tick's time), `paint_t_s` (when the last paint happened, None for none yet) and `held` (the result held from that paint).
- **Why it's built this way:** Three values are all `SweepTracker` needs per radar-and-target pair.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `held` is typed `object` because the tracker holds an `AttachmentResult` for detection and a float (dB) for RWR.

### 2.6 `SweepTracker.update()`

- **What it does:** Called once per tick per key. Adds the key to the touched set. A key with no track, **or a tick earlier than the key's previous tick (a scenario reset or backwards jump)**, starts a new track with `last_t_s = now − scan_period`, so the first check counts as a full period gap and a target inside the scan is painted at once. If `swept` is true, `evaluate()` is called and its result held with `paint_t_s = now`. Then `last_t_s = now`. It returns `(held, age)` when a paint exists no older than `hold_s`, else `(None, None)`.
- **Why it's built this way:** The held result gives the operator a Detection % that changes once per sweep, as a real scanning radar's does. **Frozen time** (the same `now` again, as when the scenario is paused) fails `swept`'s "no time passed" test, sweeps nothing and keeps holding (`now − paint_t` is unchanged, so it neither expires nor refreshes).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `evaluate` is a closure, so the detection is computed only when a paint happens. Finding: the hold time is chosen by the caller — `2·T + 2 s` for detection (a result survives one missed sweep and a tick of jitter before "not painted" shows) and `T + 1 s` for RWR. The first tick for any key counts as a full period, so a freshly switched-on radar paints immediately rather than showing "not painted" for up to one period.

### 2.7 `SweepTracker.prune_untouched()`

- **What it does:** Deletes every key that `update()` was not called with since the previous `prune_untouched()`, then starts a new round (an empty touched set).
- **Why it's built this way:** MainWindow calls it once at the end of each tick so the memory of deleted, switched-off or out-of-scenario radars and targets does not grow. A radar that comes back is then painted at once, like a first tick.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Finding, and the subject of review fix `f9f2f398`: the prune is only correct if **every** radar that should keep its memory is passed to `update()` in every tick. The SUT's radars were originally evaluated only for platforms in some state, so their keys were dropped each tick and they re-painted every second; the fix evaluates every SUT radar each tick. Any new consumer that skips a key in one tick loses its held result.

### 2.8 `SweepTracker.clear()`

- **What it does:** Empties both the tracks and the touched set.
- **Why it's built this way:** A new or reloaded scenario starts with no sweep history.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** None.

## 3. Standards Conformance

`CODING_STANDARD.md` is explicitly scoped to `fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`, `fgcore/models/telemetry.py`, "and the requirements-bearing parts of anything new added to that in-scope set". That scope has never been extended to `fgcore/los/` or `fgcore/antennas/` (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules anyway:

- **§1 (Traceability tag):** Not followed — no `Satisfies:` tag and no REQ-* ID.
- **§2 (Type hints mandatory):** Followed for every signature except `SweepTracker.update`'s `key` and `evaluate` parameters, which are deliberately untyped (any hashable key; any zero-argument callable).
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed; the only state is inside a `SweepTracker` instance (MainWindow owns one).
- **§5 (No non-deterministic ordering / no clock reads):** Followed — no clock reads; time is a parameter, which is what makes the verify script deterministic. The touched set is a set but is only used for membership.
- **§6 (Exceptions for I/O failure only):** Followed — none raised; `scan_period_s` is validated at 0.5 to 600 s by `antenna_field_errors`, so the divisions cannot be by zero.
- **§7 (Bounded complexity):** Followed; the turning-point loop runs at most a few times because a gap of a period or more returns before it.
- **§8 (Named constants, cited source):** Followed in effect; the only literals are 360 and 180.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- Beam position is a pure function of scenario time (`beam_azimuth`, `sector_scan_offset` in `scan.py`), with no integration, so there is no drift, and pausing or speeding up the clock stays exact.
- `swept()` tests the whole arc covered since the last tick, widened by half the beamwidth, instead of sampling the beam at tick times. At a 1 Hz tick a 3 degree beam turning every 10 s moves 36 degrees per tick, so sampling would miss targets, and this test does not, including across the 359/0 wrap.
- A gap of a full period or more always paints, and a sector scan finds its turning points from the half-period grid, so a long or irregular tick gap cannot skip a pass.
- Frozen time (a paused scenario) sweeps nothing and keeps the held result, and a backwards jump or first tick starts a fresh track, so reset and pause behave sensibly.
- `SweepTracker` holds the last result between sweeps, so Detection % changes once per sweep as on a real scanning radar, and `evaluate` is a closure that is only run on a paint, which saves work.
- Time is a parameter and nothing reads a clock, so the verify script is deterministic.

**Cons and limits**

- A rotating beam has no phase setting other than `az_deg`, so all rotating radars with the same start azimuth and period are in step; at the 10 s default they all point north at scenario time 0.
- A sector scan starts each period at its left edge, not its centre, and reverses instantly at each end, with no acceleration at the turn.
- The sweep test uses azimuth only. A beam at the wrong elevation still paints the bearing, and only the gain at that elevation lowers the result.
- `prune_untouched()` only works if every radar that should keep its memory is passed to `update()` every tick. Review fix `f9f2f398` was needed for exactly this, and a future caller that skips a key in one tick will lose its held result.
- The hold time is chosen by the caller (`2*T + 2 s` for detection, `T + 1 s` for RWR). The tracker does not enforce a sensible value.
- `SweepTracker.update`'s `key` and `evaluate` parameters are untyped, and `held` is typed `object`, so a wrong result type is not caught until it is used.
- There are no `PSAC.md` entries or requirement IDs for `fgcore/antennas/`.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** This module has no `PSAC.md` §1.1 entry and no requirement IDs.
- **Swept-arc test, not position sampling:** at 1 Hz a 3° beam moves 36° per tick; the arc test with half-beamwidth widening catches every pass, including across the 359°/0° wrap.
- **Sector-scan turning points** come from the half-period grid (even index −w, odd +w), so a tick interval spanning an end of the sector uses the full extreme; the scan starts each period at the −w edge.
- **Frozen time, backwards jumps, first tick:** frozen time sweeps nothing and keeps holding; a backwards jump or a first tick counts as a full period (painted at once if the target is inside the scan).
- **`prune_untouched` depends on every radar being evaluated every tick** (the cause of fix `f9f2f398`); a future consumer must keep that invariant.
- **No phase setting:** same-period rotating radars with the same `az_deg` are in step.
- **Elevation is not part of the sweep test:** a beam at the wrong elevation still "paints" the bearing, and the (low) gain at that elevation determines the result.
