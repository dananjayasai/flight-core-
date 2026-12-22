# Code Walkthrough: `fgcore/los/rwr.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 81
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module implements one-way RWR (Radar Warning Receiver) link physics — per its own header docstring, "sub-project B2 of the three-part RWR decomposition" (B1: `fgcore.los.antenna_array`'s pure octant/blind-cone geometry; B3: a circular RWR-scope UI widget, noted here as not yet built). It explicitly frames itself as modeling a genuinely different physical mechanism from `fgcore.los.detection`'s monostatic (reflection-based) detection probability: a passive receiver only needs a transmitted signal to arrive above its own sensitivity threshold, so power falls off as 1/R² (not the monostatic case's 1/R⁴), which — under this project's existing simplification of a fixed transmit strength and fixed receiver sensitivity — collapses to a flat maximum range with no continuous probability curve at all; detection here is binary, threshold-crossed or not. The module also notes it has no Qt import, deliberately, for the same testability-without-a-`QApplication` reason as `fgcore.los.detection` and `fgcore.los.antenna_array`.

## 2. Walkthrough

### 2.1 `RwrResult` dataclass

- **What it does:** A frozen dataclass holding `detected` (bool), `octant_index` (which of the receiver's 8 antennas the bearing falls in, per `fgcore.los.antenna_array`), and `slant_range_km`.
- **Why it's built this way:** Explicitly documented as distinct from, and independent of, the monostatic Detection % result — the docstring states a pair can have any combination of the two (RWR-detected but not reflection-detected, or vice versa), which is physically correct: RWR detection depends only on the *transmitting* side's own signal strength reaching the receiver, while monostatic detection depends on a reflection making the round trip back to whichever side is doing the illuminating.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns — a clean, minimal result type correctly scoped to one direction of one physical mechanism.

### 2.2 `check_rwr_detection()`

- **What it does:** Computes one direction of RWR detection between a `receiver` and a `transmitter`. Calls `fgcore.los.engine.check_access_straight_line` for terrain line-of-sight, `fgcore.los.antenna_array.antenna_coverage` for the receiver's own antenna-array geometric coverage of the transmitter's bearing/elevation, and gates the result on all three conditions together: terrain-visible AND antenna-array has line of sight AND the transmitter's slant range is within its own preset's `intercept_range_km`.
- **Why it's built this way:** The docstring is explicit that this function makes **no assumption about which side is the SUT** — it is called once with `(SUT, emitter, emitter's_own_preset)` for "SUT detects emitter" and once with `(emitter, SUT, the_sut_radar_preset_id_setting's_preset)` for "emitter detects SUT," using `transmitter_preset.intercept_range_km` (the *transmitting* side's own preset) in both calls, since how far a transmission can be heard is a property of the transmitter, not the receiver. This symmetry is a deliberate design choice avoiding two near-duplicate functions for the two directions.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The three-way `and` gate was checked against the module's own stated physics and is complete and correctly ordered conceptually (terrain LOS, then antenna geometric coverage, then link-budget range) — each gate models a genuinely independent physical constraint (terrain occlusion, airframe-mounted-antenna blind cone, raw transmission range), and all three must hold simultaneously for detection to be physically meaningful, which is exactly what the `and` chain enforces. `slant_range_km` is taken from `terrain_reading.slant_range_km` (the engine's own 3D slant-range computation, reviewed in `engine.md` §2.3) rather than recomputed independently here, avoiding a second, potentially-diverging distance calculation. No defect found; this is a well-composed integration of two already-reviewed, correct lower-level modules (`engine.py`, `antenna_array.py`) with no new geometric math introduced in this file itself.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — the one function in this file is a pure composition of its own parameters and the two lower-level modules it calls.
- **§5 (No non-deterministic ordering / no clock reads):** Followed.
- **§6 (Exceptions for I/O failure only):** Followed — no exception used for an in-band result.
- **§7 (Bounded complexity):** Followed — the file is tiny and `check_rwr_detection` is well under any reasonable length guideline.
- **§8 (Named constants, cited source):** Not directly applicable — this file has no bare numeric constants of its own; `intercept_range_km` is caller-supplied preset data (reviewed in `radar_presets.md`).
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this module's design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `check_rwr_detection` makes no assumption about which side is the SUT, so one function serves both "SUT detects emitter" and "emitter detects SUT" instead of two near-duplicates.
- The result needs three conditions at once (terrain line of sight, the receiver's antenna array having line of sight, and range within the transmitter's own `intercept_range_km`), each a separate physical limit.
- It adds no geometry of its own: slant range comes from `check_access_straight_line` and the coverage from `antenna_coverage`, so there is no second distance calculation to drift apart, and it reads layered terrain through the same call.
- `RwrResult` is a frozen dataclass carrying `detected`, `octant_index` and `slant_range_km`, so a caller (such as the RWR scope) knows which antenna heard the signal.
- There is no Qt import, so it can be tested without a `QApplication`, and the file is only 82 lines.
- Using the transmitter's own preset puts how far a transmission can be heard where it belongs, on the transmitter.

**Cons and limits**

- Detection is binary and a flat maximum range: there is no signal-strength or probability curve, a simplification stated in the module docstring.
- `check_rwr_detection` passes only the receiver's heading to `antenna_coverage`; there is no pitch or roll, so the antenna-array coverage ignores aircraft attitude.
- The module's header docstring still says the RWR scope (B3) is "not yet built", though it has since shipped, so the text is out of date.
- The intercept range is one fixed number per radar preset (`radar_presets.md`), so it is not tied to a receiver's sensitivity, transmit power or frequency in this function. Only an owner fitted with a C3 ESM receiver (`fgcore/comms/esm.py`) gets a sensitivity-based answer instead.
- RWR detection is independent of monostatic Detection %, so a pair can be RWR-detected but not reflection-detected; a user may find that surprising.
- The file has no `Satisfies:` tag or requirement ID (the `INDEX.md` scope-gap note for `fgcore/los/`).

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- No correctness defects were found. This is a small, cleanly-composed module whose own logic is minimal by design — it integrates two already-reviewed lower-level modules (`engine.py`, `antenna_array.py`) rather than introducing new geometric or physical computation of its own, and the gating logic was checked and found complete and correctly reasoned against the module's own stated one-way, 1/R², binary-threshold physics model.
- No other findings.
