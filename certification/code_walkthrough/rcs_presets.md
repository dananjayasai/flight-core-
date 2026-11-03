# Code Walkthrough: `fgcore/los/rcs_presets.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 68
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module provides built-in, aspect-dependent radar-cross-section (RCS) presets for the SUT/aircraft side of a detection-probability check (consumed by `fgcore.los.detection`, reviewed in `detection.md`, which takes an `rcs_m2` value as one of its direct inputs). Its own header docstring references the project's own design-spec decision record for "RCS source — built-in presets + a future custom override," explicitly noting the override data model already exists end-to-end while a UI to edit individual numbers is deliberately deferred ("YAGNI until a real need appears") — an explicitly stated, reasoned scoping decision, not an unfinished feature left unexplained.

## 2. Walkthrough

### 2.1 `RcsPreset` dataclass and the aspect-curve convention

- **What it does:** Holds `name` and `aspect_curve: list[tuple[float, float]]` — a table of `(aspect_deg, rcs_m2)` points. The module docstring explains the curve covers only 0° (nose-on) to 180° (tail-on): "real aircraft RCS patterns are approximately symmetric left/right, so only this half needs representing."
- **Why it's built this way:** Halving the table by relying on left/right symmetry is a standard, physically reasonable simplification for a generic aircraft RCS model, and `rcs_at_aspect` (§2.3) is the function responsible for actually folding a full 0–360° bearing-based aspect into this half-range before using the table, consistent with the stated convention.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns with the data structure; the left/right symmetry assumption is reasonable for a generic, non-aircraft-specific preset model (a genuinely asymmetric real aircraft shape would violate it, but this is explicitly a generic/illustrative preset set, not a specific-airframe model).

### 2.2 `RCS_PRESETS` dict

- **What it does:** Three presets, each a 7-point aspect curve from 0° to 180° in 30° steps: "Small fighter" (3.0 → 4.0 → 8.0 → 15.0 → 7.0 → 5.0 → 4.0 m²), "Large aircraft" (40.0 → 55.0 → 90.0 → 150.0 → 85.0 → 60.0 → 45.0 m²), "Low-observable" (0.05 → 0.08 → 0.3 → 1.0 → 0.25 → 0.1 → 0.07 m²).
- **Why it's built this way:** The module docstring explains the shared shape all three curves follow — a "broadside bump," RCS peaking around 90° well above both nose-on and tail-on values — as "a real, well-known aspect-dependence pattern - an aircraft presents far more reflecting surface area side-on than nose- or tail-on - not an invented shape."
- **Requirement trace:** Not explicitly tagged.
- **Observations:** All three curves were independently checked and do in fact peak at the 90° (broadside) point and are lower at both 0° (nose) and 180° (tail), consistent with the documented physical pattern — "Small fighter" peaks at 15.0 m² (vs. 3.0/4.0 m² nose/tail), "Large aircraft" at 150.0 m² (vs. 40.0/45.0 m²), "Low-observable" at 1.0 m² (vs. 0.05/0.07 m²). The relative scale between the three presets is also physically plausible: "Large aircraft" is roughly an order of magnitude larger than "Small fighter" at every aspect, and "Low-observable" is roughly one to two orders of magnitude *smaller* than "Small fighter" at every aspect — consistent with the real, large dynamic range of RCS values across genuinely different aircraft classes (a legitimate stealth design can plausibly achieve RCS reductions of this order relative to a conventional fighter). No internal inconsistency was found across any of the three curves.

### 2.3 `rcs_at_aspect()`

- **What it does:** Linear interpolation between the two nearest table points for a given `aspect_deg`. Clamps to the first/last table value for an input at or beyond the table's own `[0,180]` range. Otherwise scans the table for the bracketing pair and linearly interpolates. A final `return curve[-1][1]` after the loop is explicitly commented "unreachable given the bounds checks above, kept as a safe fallback."
- **Why it's built this way:** The docstring explicitly states the caller is responsible for folding a full 0–360° bearing-based aspect into the `[0,180]` range before calling this function, "since the curve is left/right symmetric by construction" — this function itself does not perform that folding, which is a documented, deliberate division of responsibility rather than an oversight.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The bounds-check-then-scan structure is correct: the two early-return clamps (`aspect_deg <= curve[0][0]` and `aspect_deg >= curve[-1][0]`) together guarantee the loop below only ever runs for an input strictly between the table's first and last aspect values, and the table itself is contiguous (every `30°` step present from 0 to 180 for all three presets, independently checked), so the loop's `a0 <= aspect_deg <= a1` condition is guaranteed to match some pair before falling through — making the final fallback return genuinely unreachable in practice, exactly as its own comment states, rather than a mask over a real gap. The explicit "caller must fold 0–360° into 0–180° first" contract is a real, documented burden shifted onto the caller — this walkthrough did not trace every call site in `fgcore/los/detection.py` or elsewhere to confirm every caller actually performs this fold correctly (that would require reviewing those call sites specifically for this), but notes it here as a contract a certification reviewer should specifically check is honored at each call site, since a caller passing a raw 0–360° aspect directly into this function without folding would get a silently wrong (clamped-to-tail-value) result for any aspect beyond 180° rather than an error.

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

## 4. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **Unsourced preset values, with a stated physical basis for their shape:** as with the other two preset files, the specific numbers are illustrative rather than individually cited to real aircraft RCS measurements, but — more than the other two preset files — this module's docstring does explain the *qualitative* shape (broadside bump) as a genuine, named physical phenomenon, which this walkthrough independently confirmed all three curves actually exhibit.
- **Caller contract not verified end-to-end in this pass:** `rcs_at_aspect` explicitly requires its caller to fold any full 0–360° bearing into the `[0,180]` range before calling it; this walkthrough confirms the function itself behaves correctly under that contract but did not independently re-verify every call site elsewhere in the codebase actually performs the fold — worth a targeted check if not already covered elsewhere.
- No arithmetic or interpolation defects were found in `rcs_at_aspect`; the bounds-clamping and interpolation logic were independently checked against the table data for all three presets and found correct.
