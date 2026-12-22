# Code Walkthrough: `fgcore/los/detection.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 87
**Requirements traced (if any):** None currently tagged — this file (and the whole `fgcore/los/` directory) post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module implements the radar detection-probability engine: a physically-grounded layer sitting on top of `fgcore.los.engine`'s pure-geometric line-of-sight check. Its own header docstring is explicit about its evidentiary basis and about a real correction made along the way: the core result, `Pd = Pfa ** (1 / (1 + SNR))`, is presented as an *exact* derivation for a Swerling Case 1/2 target under a single-pulse square-law detector — not an approximation — and the docstring walks through the derivation itself (the combined signal+noise power is exponentially distributed with mean `1+SNR`, so `Pd = P(power > threshold) = exp(-threshold/(1+SNR))`, and since `Pfa = exp(-threshold)` by the same noise-only distribution, substituting gives exactly `Pfa**(1/(1+SNR))`). It also discloses that the project's design process went through two rounds of correction after the original draft assumed things — about both the codebase (whether the Emitters tab had any existing LOS awareness; it had none) and the physics (whether Shnidman's equation's coefficients could be independently verified; they could not) — that turned out to be wrong, and that multi-pulse integration is explicitly out of scope. In FlightCore's broader detection stack, this module is the monostatic (reflection-based, 1/R⁴) counterpart to `fgcore.los.rwr`'s one-way (1/R²) passive link-budget check and `fgcore.los.eoir`'s resolution/radiometric check — three genuinely different physical mechanisms modeled separately rather than conflated.

## 2. Walkthrough

### 2.1 `detection_probability_from_snr()`

- **What it does:** Directly implements `Pd = Pfa ** (1 / (1 + snr_linear))`.
- **Why it's built this way:** A one-line, direct transcription of the module's own derived closed-form result; the docstring reiterates that `snr_linear` is a linear power ratio, not dB, and explains that this is deliberate because nothing downstream of this module ever displays raw SNR to the user, so no dB conversion is needed anywhere internally.
- **Requirement trace:** Not explicitly tagged (no REQ-* ID exists for this module at all — see §5).
- **Observations:** The formula is correct against the module's own cited derivation (independently re-derived during this walkthrough and found consistent: starting from `Pd = exp(-threshold/(1+SNR))` and `Pfa = exp(-threshold)`, `Pd = (e^{-threshold})^{1/(1+SNR)} = Pfa^{1/(1+SNR)}` follows directly). No concerns.

### 2.2 `required_snr_for_pd()`

- **What it does:** The algebraic inverse of §2.1: `SNR = ln(Pfa)/ln(Pd) - 1`.
- **Why it's built this way:** Derived, per the docstring, by taking the log of both sides of `Pd = Pfa**(1/(1+SNR))`: `ln(Pd) = ln(Pfa)/(1+SNR) => SNR = ln(Pfa)/ln(Pd) - 1` — a closed-form expression requiring no bisection or numerical root-finding, which the docstring explicitly calls out as a virtue (simpler, exact, and cheap compared to an iterative solve).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The algebra was independently re-checked and is correct. One edge case worth noting: for `pd = 1.0` exactly, `ln(pd) = 0`, which would make this a division by zero — the function has no guard against this. `compute_detection_probability` (§2.4) never calls this with `pd=1.0` (it always calls `detection_probability_from_snr`, not this inverse, for its actual per-check computation), and `radar_equation_constant` (§2.3) always calls it with the fixed `pd=0.5`, so this edge case is not reachable through any current call site in the codebase — but the function itself, taken in isolation, has no defensive guard against a future caller passing `pd=1.0` or `pd<=0`, both of which would raise `ValueError`/produce a math-domain error from `math.log`.

### 2.3 `radar_equation_constant()`

- **What it does:** Inverts a manufacturer-spec-style "detects `reference_rcs_m2` at `reference_range_km`" description (assumed, per the docstring, to describe exactly 50% detection probability at the given `pfa` — stated as "a standard convention for how such specs are quoted") into the radar's own physical constant `K`, via the free-space radar equation `SNR = K * RCS / range_m**4`. At the reference point this must equal `required_snr_for_pd(0.5, pfa)`, so `K = required_snr_for_pd(0.5, pfa) * reference_range_m**4 / reference_rcs_m2`.
- **Why it's built this way:** The docstring explicitly explains why the module is designed to be driven by a reference range/RCS pair rather than raw RF parameters (transmit power, antenna gain, wavelength, losses): asking for those directly "would need obscure RF numbers with no real grounding" for a user populating a preset, whereas a reference detection range/RCS pair is exactly how real radar spec sheets are actually quoted.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The derivation is algebraically correct (independently re-checked: substituting `K` back into the radar equation at the reference point exactly reproduces `required_snr_for_pd(0.5, pfa)` by construction). This function folds in the same "assumed 50% Pd at the reference point" convention that `fgcore/los/radar_presets.py`'s own header docstring explicitly states and relies on — the assumption is consistent across both files.

### 2.4 `compute_detection_probability()`

- **What it does:** The actual per-check detection probability: applies the free-space radar equation using the radar's own derived `K` (from §2.3) and the target's RCS, then converts the resulting SNR to Pd via §2.1. Clamps `range_m` to a 1-meter floor via `max(range_km * 1000.0, 1.0)` before the `range_m**4` division.
- **Why it's built this way:** The docstring is candid that `range_km == 0` is "not expected to occur given real slant ranges" (physically meaningless — co-located radar and target) but is clamped anyway "as cheap insurance," specifically because this function runs inside the same 1Hz LOS tick as the pre-existing 3D-view LOS lines — an uncaught `ZeroDivisionError` here would kill that entire tick, not just this one reading, a disproportionate blast radius for a defensive check that costs almost nothing to add.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The 1m floor is a reasonable, cheap guard exactly as described, and the reasoning for adding it despite the input being "not expected to occur" is sound risk management (low cost, protects a shared tick against a disproportionate failure mode) rather than defensive-programming theater. No defect found in the radar-equation application itself.

## 3. Standards Conformance

`CODING_STANDARD.md` is explicitly scoped to `fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`, `fgcore/models/telemetry.py`, "and the requirements-bearing parts of anything new added to that in-scope set" — language that, read narrowly, does not automatically extend to `fgcore/los/`, which `PSAC.md` §1.1's table has never been updated to list (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules anyway, on the basis that this module is exactly the kind of algorithmic control/detection logic the standard's own stated purpose ("keep the in-scope logic easy to translate faithfully to C/Ada later and easy to verify now") would apply to if the table were updated:

- **§1 (Traceability tag):** Not followed — no function in this file carries a `Satisfies:` tag, and no requirement exists for it to cite, since no REQ-* ID has been written for this module at all.
- **§2 (Type hints mandatory):** Fully followed — every function signature is completely typed.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — every function is pure.
- **§5 (No non-deterministic ordering / no clock reads):** Followed — no ordering dependence, no clock reads.
- **§6 (Exceptions for I/O failure only):** Followed in spirit — no exception is used for an in-band computational result; the one real edge case (§2.2's `pd=1.0`/`ln(pd)=0`) is not reachable via any current call site rather than being actively guarded, which is a minor latent gap rather than a standards violation as currently used.
- **§7 (Bounded complexity):** Followed — every function is a few lines.
- **§8 (Named constants, cited source):** Not directly applicable — this module has no bare numeric magic constants; its one "constant" input is the `pfa`/`rcs_m2`/reference-range triple, which are caller-supplied preset data (reviewed separately in `radar_presets.md`), not hardcoded here.
- **§9 (External property paths):** Not applicable — no FlightGear property interface in this module.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- `Pd = Pfa ** (1 / (1 + SNR))` is an exact result for a Swerling 1/2 target and a single-pulse square-law detector, with the derivation written in the docstring and re-derived for this record, so it is not a fitted curve.
- `required_snr_for_pd` is the closed-form inverse, `ln(Pfa)/ln(Pd) - 1`, so no bisection or iteration is needed and it is exact and cheap.
- `radar_equation_constant` builds the radar constant `K` from a quoted "detects this RCS at this range" pair, the way real spec sheets are written, so a preset needs no transmit power, gain or wavelength.
- `compute_detection_probability` clamps range to a 1 m floor (`max(range_km * 1000.0, 1.0)`), so a zero range cannot raise `ZeroDivisionError` and take down the whole 1 Hz LOS tick.
- Every function is a short pure function with full type hints and no clock or global state, so it is easy to test and to port.

**Cons and limits**

- The model is single-pulse and Swerling 1/2 only. It has no integration of many pulses, no other fluctuation models and no clutter or propagation losses.
- The "reference range and RCS give 50% Pd" convention is an assumption about how presets are quoted. If a preset was quoted another way, the derived `K` is off by that amount.
- `required_snr_for_pd` has no guard for `pd == 1.0` (division by zero) or `pd <= 0` (a `math.log` error). No current caller can trigger it: `radar_equation_constant` and the jamming burn-through pass a fixed 0.5, and the Performance page reaches it through `range_at_pd` with fixed 0.1, 0.5 and 0.9. A new caller could.
- Free-space radar equation only: no atmosphere, rain or multipath, so real ranges are shorter than the model says.
- There are no `PSAC.md` entries or requirement IDs for this module.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** This entire module is real, non-trivial, exactly-derived detection-probability algorithmic content with no `PSAC.md` §1.1 entry and no `BASELINE_REQUIREMENTS.md` requirement IDs at all.
- **Minor latent edge case:** `required_snr_for_pd` has no guard against `pd <= 0` or `pd == 1.0` (both produce a `math.log` domain error or division by zero respectively); not reachable through any current call site in the codebase, but worth a defensive bound if this function is ever called with a caller-supplied `pd` rather than the fixed `0.5` it is always called with today.
- The core derivation (`Pd = Pfa**(1/(1+SNR))`) and its algebraic inverse were both independently re-derived during this walkthrough and found correct and consistent with the module's own cited textbook sources.
- No other findings.
