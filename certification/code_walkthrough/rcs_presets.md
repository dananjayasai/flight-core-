# Code Walkthrough: `fgcore/los/rcs_presets.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 108 (`wc -l`, at master d24a01a2)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module provides built-in, aspect-dependent radar-cross-section (RCS) presets for the SUT/aircraft side of a detection-probability check (the detection functions in `fgcore.los.detection`, reviewed in `detection.md`, take an `rcs_m2` value as a direct input; the code that turns a preset into that value is `attachment_detection.rcs_toward` and `mean_rcs_m2`, and `MainWindow`). Since commit `f54f1bd0` (the RCS expansion in `docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md`) there are seven presets, each a 13-point table. Its own header docstring references the project's own design-spec decision record for "RCS source — built-in presets + a future custom override," explicitly noting the override data model already exists end-to-end while a UI to edit individual numbers is deliberately deferred ("YAGNI until a real need appears") — an explicitly stated, reasoned scoping decision, not an unfinished feature left unexplained.

## 2. Walkthrough

### 2.1 `RcsPreset` dataclass and the aspect-curve convention

- **What it does:** Holds `name` and `aspect_curve: list[tuple[float, float]]` — a table of `(aspect_deg, rcs_m2)` points. The module docstring explains the curve covers only 0° (nose-on) to 180° (tail-on): "real aircraft RCS patterns are approximately symmetric left/right, so only this half needs representing."
- **Why it's built this way:** Halving the table by relying on left/right symmetry is a standard, physically reasonable simplification for a generic aircraft RCS model, and `rcs_at_aspect` (§2.3) is the function responsible for actually folding a full 0–360° bearing-based aspect into this half-range before using the table, consistent with the stated convention.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns with the data structure; the left/right symmetry assumption is reasonable for a generic, non-aircraft-specific preset model (a genuinely asymmetric real aircraft shape would violate it, but this is explicitly a generic/illustrative preset set, not a specific-airframe model).

### 2.2 `RCS_PRESETS` dict

- **What it does:** Seven presets, each a 13-point aspect curve from 0° to 180° in 15° steps. The values at 0°, 90° and 180° are:
  - "Small fighter": 3.0 / 15.0 / 4.0 m².
  - "Large aircraft": 40.0 / 150.0 / 45.0 m².
  - "Low-observable": 0.05 / 1.0 / 0.07 m².
  - "Bomber/Transport": 90.0 / 280.0 / 100.0 m².
  - "Helicopter": 3.0 / 12.0 / 3.0 m².
  - "UAV/Drone (small)": 0.3 / 1.5 / 0.35 m².
  - "Cruise missile (low-RCS)": 0.05 / 0.4 / 0.06 m².

  The first three are the original presets, widened from 7 points (30° steps). The docstring says their values at 0/30/60/90/120/150/180° "are unchanged", and the 6 new points are only linear interpolations, "a resolution increase, not a value change". For example, Small fighter is 3.0 → 3.5 → 4.0 over 0°, 15° and 30°. The docstring also calls all seven "Illustrative order-of-magnitude presets, not citations to a specific real airframe". It names the Helicopter's rotor flash (a large, fluctuating spike from the blades) as a deliberate out-of-scope simplification.
- **Why it's built this way:** The module docstring explains the shared shape all seven curves follow — a "broadside bump," RCS peaking around 90° well above both nose-on and tail-on values — as "a real, well-known aspect-dependence pattern - an aircraft presents far more reflecting surface area side-on than nose- or tail-on - not an invented shape."
- **Requirement trace:** Not explicitly tagged.
- **Observations:** All seven curves were checked against the code and do peak at the 90° (broadside) point, lower at both 0° (nose) and 180° (tail), as the values above show. This matches the documented physical pattern. Cruise missile is the least smooth of the seven: it falls from 0.4 m² at 90° to 0.12 m² at 105°. The relative scale between the original three presets is also physically plausible: "Large aircraft" is roughly an order of magnitude larger than "Small fighter" at every aspect, and "Low-observable" is roughly one to two orders of magnitude *smaller* than "Small fighter" at every aspect — consistent with the real, large dynamic range of RCS values across genuinely different aircraft classes (a legitimate stealth design can plausibly achieve RCS reductions of this order relative to a conventional fighter). No internal inconsistency was found across any of the seven curves.

### 2.3 `rcs_at_aspect()`

- **What it does:** Linear interpolation between the two nearest table points for a given `aspect_deg`. Clamps to the first/last table value for an input at or beyond the table's own `[0,180]` range. Otherwise scans the table for the bracketing pair and linearly interpolates. A final `return curve[-1][1]` after the loop is explicitly commented "unreachable given the bounds checks above, kept as a safe fallback."
- **Why it's built this way:** The docstring explicitly states the caller is responsible for folding a full 0–360° bearing-based aspect into the `[0,180]` range before calling this function, "since the curve is left/right symmetric by construction" — this function itself does not perform that folding, which is a documented, deliberate division of responsibility rather than an oversight.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The bounds-check-then-scan structure is correct: the two early-return clamps (`aspect_deg <= curve[0][0]` and `aspect_deg >= curve[-1][0]`) together guarantee the loop below only ever runs for an input strictly between the table's first and last aspect values, and the table itself is contiguous (every 15° step present from 0 to 180 for all seven presets, checked against the code), so the loop's `a0 <= aspect_deg <= a1` condition is guaranteed to match some pair before falling through — making the final fallback return genuinely unreachable in practice, exactly as its own comment states, rather than a mask over a real gap. The explicit "caller must fold 0–360° into 0–180° first" contract is a real, documented burden shifted onto the caller — at master d24a01a2 there are two callers, and both pass a folded value. `attachment_detection.rcs_toward` passes `abs(angle_diff_deg(heading, bearing to observer))`, and `MainWindow` passes 0.0. The contract still matters for any new caller, since a caller passing a raw 0–360° aspect directly into this function without folding would get a silently wrong (clamped-to-tail-value) result for any aspect beyond 180° rather than an error.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed, including `list[tuple[float, float]]` for the aspect curve and `dict[str, RcsPreset]` for the preset table.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — `rcs_at_aspect` is a pure function of its own parameters; the preset data is declared, immutable module-level data, not mutated anywhere.
- **§5 (No non-deterministic ordering / no clock reads):** Followed — the aspect curve is an explicit, ordered `list` of tuples, not a dict relying on iteration order, consistent with §5's explicit preference.
- **§6 (Exceptions for I/O failure only):** Followed — no exception is used for an in-band result anywhere in the function.
- **§7 (Bounded complexity):** Followed — `rcs_at_aspect` is short and single-purpose.
- **§8 (Named constants, cited source):** The preset *values* again carry no individual external citation (same gap noted for `radar_presets.md`/`eoir_presets.md`), though the module docstring does give a real, named physical justification for the curves' *shape* (the broadside-bump pattern) even without citing a specific real aircraft's measured RCS data.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this preset data and interpolation, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The aspect curve covers only 0 to 180 degrees and relies on left/right symmetry, which halves each table; every preset is a short, readable list of 13 points, one every 15 degrees.
- All seven presets (Small fighter, Large aircraft, Low-observable, Bomber/Transport, Helicopter, UAV/Drone (small), Cruise missile (low-RCS)) show the well-known broadside bump, peaking at 90 degrees and lower at nose and tail, and the module docstring names that physical basis for the shape.
- When the tables were widened from 7 points (30 degree steps) to 13 (commit `f54f1bd0`), the original three presets kept their values at 0, 30, 60, 90, 120, 150 and 180 degrees, so earlier results at those aspects did not change.
- The relative scale is plausible: Large aircraft is roughly an order of magnitude above Small fighter at every aspect, and Low-observable is one to two orders of magnitude below it.
- `rcs_at_aspect` clamps at both ends and interpolates linearly between the bracketing pair, so any aspect gives a value and never an exception; the final fallback return is unreachable because the bounds checks come first and the table is sorted.
- The curve is an ordered list of tuples, not a dict, so results do not depend on iteration order, and the function is pure and short.
- The custom-override data model already exists end to end; only the editing UI is deferred, a stated decision in the module docstring.

**Cons and limits**

- The numbers are illustrative order-of-magnitude values (the docstring says so): they are not cited to measured RCS data for any real aircraft.
- Left/right symmetry cannot represent a genuinely asymmetric airframe, and the table is a single RCS value per aspect, with no elevation, frequency or polarisation dependence.
- The table step is 15 degrees and values between points are linear, so the sharp lobes of a real RCS pattern are smoothed out. For the original three presets the six added points are only linear interpolations of the old 30 degree values, so they add resolution but no new shape.
- The Helicopter preset leaves out rotor flash, the large fluctuating spike from the blades, as a stated out-of-scope simplification.
- `rcs_at_aspect` does not fold a 0 to 360 degree bearing into 0 to 180. Both current callers pass a folded value (`attachment_detection.rcs_toward` uses `abs(angle_diff_deg(...))`, `MainWindow` passes 0.0), but a new caller that forgets gets a wrong tail-side value with no error.
- There is no UI yet to edit an individual number, so a user cannot change a preset's RCS without editing the override data.
- The file has no `Satisfies:` tag or requirement ID (the `INDEX.md` scope-gap note for `fgcore/los/`).

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **Unsourced preset values, with a stated physical basis for their shape:** as with the other two preset files, the specific numbers are illustrative rather than individually cited to real aircraft RCS measurements, but — more than the other two preset files — this module's docstring does explain the *qualitative* shape (broadside bump) as a genuine, named physical phenomenon, which this walkthrough confirmed all seven curves exhibit. Helicopter rotor flash is a stated, deliberate omission.
- **Caller contract checked at the current call sites:** `rcs_at_aspect` requires its caller to fold any full 0–360° bearing into the `[0,180]` range. Both callers at master d24a01a2 do so (`attachment_detection.rcs_toward` with `abs(angle_diff_deg(...))`, `MainWindow` with 0.0). Nothing enforces this for a future caller.
- No arithmetic or interpolation defects were found in `rcs_at_aspect`; the bounds-clamping and interpolation logic were independently checked against the table data and found correct; the 13-point tables of all seven presets keep the contiguous, sorted shape that logic relies on.
