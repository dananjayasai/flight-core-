# Code Walkthrough: `fgcore/los/eoir.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 155
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module implements EOIR (Electro-Optical/Infrared) detection: a target's own physical visibility/thermal signature, gated by two independent, AND-combined physical checks — resolvable size at range (Johnson criteria) and atmospheric attenuation versus sensor noise floor (Bouguer's law). Its own header docstring is explicit that this is a genuinely different physics from both `fgcore.los.detection`'s monostatic radar Pd (RCS/reflection, 1/R⁴) and `fgcore.los.rwr`'s one-way link budget (transmitted power, 1/R², binary): EOIR involves no transmission at all, only the target's own signature versus range, atmosphere, and sensor resolution. It is also explicit about what it deliberately is *not*: a reproduction of the real NVESD "TTP metric" that production IRST/FLIR performance software (NVTherm, ACQUIRE) uses internally, whose coefficients are proprietary/empirical and not independently verifiable from public sources — "the same problem that ruled out Shnidman's equation for the monostatic radar sub-project," per the docstring. Instead it combines two separately-real, separately-verified formulas (Johnson criteria; Bouguer's/Koschmieder's laws) via a defensible AND-gate.

## 2. Walkthrough

### 2.1 Module constants (`DEFAULT_VISIBILITY_M`, `DETECTION_N50`)

- **What it does:** `DEFAULT_VISIBILITY_M = 23000.0` is a fixed Koschmieder-law reference visibility for a "standard clear day" — explicitly stated as a fixed v1 constant, not weather-linked. `DETECTION_N50 = 1.0` is the Johnson-criteria cycles-for-50%-detection constant, described as "the more commonly-cited modern convention," with an explicit, honest disclosure that "some sources cite 0.75 instead (a real, documented point of literature disagreement, not resolved here)."
- **Why it's built this way:** Both constants represent deliberate, disclosed simplifications/choices rather than unstated assumptions — the module does not claim `DETECTION_N50 = 1.0` is the only correct value, it states plainly that the literature disagrees and this project has picked one side without resolving the disagreement.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This is a model of honest uncertainty disclosure: rather than presenting `N50 = 1.0` as settled fact, the comment names the actual competing convention (`0.75`) and states explicitly that the choice is unresolved — a certifier reviewing EOIR detection-probability outputs should know this constant is a live point of disagreement in the underlying field, not a verified physical constant.

### 2.2 `EoirResult` dataclass

- **What it does:** Holds `detected` (bool), `detection_probability` (the resolution gate's continuous Pd(n)), `cycles_resolved`, and `slant_range_km`. The docstring states `detection_probability` is "forced to 0.0 whenever the radiometric gate fails, regardless of n (a real computed result, same '0.0 is real, not missing' convention `fgcore.los.detection` already uses for an occluded monostatic reading)."
- **Why it's built this way:** Explicitly reuses the same "0.0 is a genuine computed result, not a missing value" convention already established in `fgcore.los.detection`, for cross-module consistency.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns — consistent, well-documented convention reuse.

### 2.3 `johnson_pd()`

- **What it does:** The Johnson-criteria detection-probability sigmoid. For `n <= 0`, returns `0.0`. Otherwise computes `ratio = n/n50` and `exponent = 2.7 + 0.7*ratio`, then — for `ratio <= 1.0` — returns `x_e / (1 + x_e)` where `x_e = ratio**exponent`; for `ratio > 1.0`, returns the algebraically equivalent `1 / (1 + x_neg_e)` where `x_neg_e = ratio**(-exponent)`.
- **Why it's built this way:** The docstring explains the piecewise computation is deliberate, not stylistic: for `ratio > 1`, `ratio**exponent` can overflow a float well before mathematically necessary, whereas computing `ratio**(-exponent)` for that same branch keeps every intermediate value in `(0, 1]`, "mathematically identical but overflow-free all the way to `ratio=inf`" — which the docstring notes is specifically needed for the point-blank-range case in `check_eoir_detection` (§2.6), where `n` can legitimately be computed as `float("inf")`.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This is correct, careful numerical-stability engineering. Independently verified: as `ratio -> inf`, `x_neg_e = ratio**(-exponent) -> 0`, so `1/(1+x_neg_e) -> 1.0` — exactly the physically correct limiting behavior (perfect resolution at point-blank range yields Pd=1.0) without ever evaluating `ratio**exponent` for a potentially-enormous `ratio`. The two branches were also checked for continuity at `ratio = 1.0`, where the docstring states `Pd(n50) == 0.5` exactly "by construction... since `x**E == 1` at `x=1`, for any E, so both branches below agree there" — confirmed correct: at `ratio=1`, `x_e = 1`, giving `1/(1+1) = 0.5` on the first branch, and `x_neg_e = 1`, giving `1/(1+1) = 0.5` on the second branch; both agree exactly, and the `<=`/`>` boundary at exactly `ratio=1.0` routes to the first branch, which is well-defined there regardless.

### 2.4 `atmospheric_transmission()`

- **What it does:** Implements Bouguer's law `τ = e^(−βR)`, deriving the extinction coefficient `β` from an assumed visibility via Koschmieder's law `β = 3.912 / visibility_m`.
- **Why it's built this way:** Both relations are cited in the docstring as "real, standard, independently verified atmospheric-optics relations" — unlike the NVESD TTP metric the module's header explicitly disclaims, these two formulas are independently, publicly verifiable (Koschmieder's law's `3.912` constant corresponds to the standard "visibility = range at 2% residual contrast" convention, `ln(0.02) ≈ -3.912`).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The `3.912` constant was independently checked: `-ln(0.02) = 3.912023...`, consistent with the standard contrast-threshold definition of meteorological visual range. No concerns.

### 2.5 `_derive_ifov_rad()` / `_derive_nei_threshold()`

- **What it does:** Both functions invert a sensor preset's own single reference spec-sheet point ("detects a target this big, at this range, at the 50%-detection n50 cycle count") into the underlying physical parameters the detection formula actually needs: `_derive_ifov_rad` computes the sensor's instantaneous field of view in radians as `reference_characteristic_size_m / (2 * reference_range_m * DETECTION_N50)`; `_derive_nei_threshold` computes the noise-equivalent-irradiance threshold as `reference_radiant_intensity_w_per_sr / reference_range_m**2`, assuming clear air (`τ=1`) at derivation time — atmosphere is applied only when evaluating an actual live detection (§2.6), never baked into the preset itself.
- **Why it's built this way:** Both docstrings explicitly state this "mirrors `radar_presets.py`'s own K-constant derivation from `reference_range_km`/`reference_rcs_m2`" — the same manufacturer-spec-sheet-style inversion pattern used consistently across this project's detection modules (radar, and now EOIR), rather than requiring presets to specify raw, hard-to-source sensor parameters directly.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The clear-air assumption at derivation time, explicitly separated from the atmosphere applied at evaluation time, is the correct ordering — baking a specific visibility into the preset itself would make the preset's own stated "detects X at Y km" spec implicitly weather-dependent in a way the spec sheet convention doesn't intend. No concerns.

### 2.6 `check_eoir_detection()`

- **What it does:** One direction of EOIR detection. First checks terrain line-of-sight via `fgcore.los.engine.check_access_straight_line`; if occluded, returns immediately with `detected=False, detection_probability=0.0, cycles_resolved=0.0`. Otherwise derives the sensor's `ifov_rad`/`nei_threshold` from its preset (§2.5), computes the ground-sample distance `gsd_m = slant_range_m * ifov_rad` and the number of resolution cycles `n = target_size_m / (2 * gsd_m)` (or `+inf` if `gsd_m <= 0`, i.e. `slant_range_m == 0`, point-blank). Computes the atmospherically-attenuated signal `signal = radiant_intensity * τ / slant_range_m² ` (or `+inf` if `slant_range_m == 0`), checks it against `nei_threshold` for the radiometric gate, and sets `detection_probability = johnson_pd(n)` only if that gate passes, else `0.0`. `detected = detection_probability >= 0.5`.
- **Why it's built this way:** The docstring states the overall gating logic plainly: "detected = terrain LOS visible... AND the radiometric gate passes... detection_probability is then the resolution gate's own Johnson Pd(n), or 0.0 if either of the above fails" — exactly the AND-gate combination of two independently-real physical constraints (resolution and radiometric sensitivity) the module's header describes as the deliberate, defensible substitute for the proprietary NVESD model.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The point-blank (`slant_range_m == 0`) handling correctly produces `n = +inf` and `signal = +inf` — both representing "perfectly resolved, arbitrarily strong signal" at zero range, which correctly passes the radiometric gate (`+inf >= nei_threshold`, true for any finite threshold) and correctly saturates `johnson_pd(+inf) = 1.0` per §2.3's analysis. This is internally consistent, intentional design (per §2.3's own docstring, which explicitly cites this exact case as the reason for the overflow-safe piecewise computation), not an unhandled edge case. One subtlety worth flagging: `detected = detection_probability >= 0.5` ties the *binary* detected flag to the Johnson-criteria curve's own 50% point by definition — this is a reasonable, literature-consistent convention (Johnson's N50 is defined as exactly the 50%-detection point), but it means `detected` and `detection_probability` are not independently tunable; a caller wanting a different binary threshold (e.g., 90% confidence) would need to threshold `detection_probability` itself rather than rely on the `detected` field, which is not documented anywhere in this module as a caveat for callers.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — every function is pure.
- **§5 (No non-deterministic ordering / no clock reads):** Followed.
- **§6 (Exceptions for I/O failure only):** Followed — no exception used for an in-band result; `0.0`/`+inf` sentinels are used consistently for degenerate/boundary cases instead.
- **§7 (Bounded complexity):** Followed — every function is short and single-purpose.
- **§8 (Named constants, cited source):** Followed, with an unusually high standard of honesty — `DEFAULT_VISIBILITY_M` and `DETECTION_N50` are both named and sourced, and `DETECTION_N50`'s comment goes further than the minimum by disclosing the real literature disagreement rather than presenting the chosen value as settled.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- The two gates are physically separate and AND-combined: resolvable size at range (Johnson criteria) and atmospheric attenuation against the sensor noise floor (Bouguer's law). The module says plainly it is not the proprietary NVESD TTP metric, and uses only formulas that can be checked in public.
- `johnson_pd` switches to `1 / (1 + ratio**(-exponent))` for `ratio > 1`, so nothing overflows all the way to `ratio = inf`. Point-blank range (`n = +inf`) then gives exactly Pd = 1.0, and both branches give exactly 0.5 at `ratio = 1`.
- Sensor presets are one spec-sheet point ("detects this size at this range"), inverted into IFOV and a noise-equivalent-irradiance threshold (`_derive_ifov_rad`, `_derive_nei_threshold`). The same method as the radar presets, with clear air assumed at derivation and the atmosphere applied only at evaluation.
- Terrain line of sight is checked first and returns early, so an occluded target costs no EOIR maths.
- The module needs no clock or global state, uses `0.0` and `+inf` sentinels instead of exceptions, and the `3.912` Koschmieder constant was re-checked (`-ln 0.02`).
- The constants state their basis, including that the literature disagrees on `DETECTION_N50`.

**Cons and limits**

- `DETECTION_N50 = 1.0` is one side of a real disagreement in the literature (some sources use 0.75). It is unresolved, and it directly scales every EOIR detection probability.
- `DEFAULT_VISIBILITY_M = 23000.0` is fixed (a standard clear day) and not linked to the weather, so a hazy or rainy scenario is not reflected.
- `detected` is fixed to `detection_probability >= 0.5`, so a caller wanting another confidence level must bypass it and threshold the probability itself, and this is not documented.
- Only the target's own radiant intensity against a noise threshold is modelled, with no background clutter, sun glint or sensor motion, so it is optimistic for a busy scene.
- The sensor is described by one reference point, so it has a single resolution and a single sensitivity and cannot represent a zoomable or multi-mode sensor.
- There are no `PSAC.md` entries or requirement IDs for this module.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **Documented, unresolved literature disagreement:** `DETECTION_N50 = 1.0` vs. the alternative `0.75` convention is explicitly flagged as unresolved in the source — worth carrying into any future formal requirement for this module, since it directly affects every EOIR detection-probability number this module produces.
- **Minor undocumented coupling:** `detected`'s binary threshold is implicitly fixed at the Johnson curve's own 50% point via `detection_probability >= 0.5`, with no documented caveat that a caller wanting a different confidence threshold must bypass `detected` and threshold `detection_probability` directly.
- **Positive finding:** the overflow-safe piecewise computation in `johnson_pd` (§2.3) is correct, necessary (not merely defensive), and was independently verified to produce the physically correct limiting behavior at both `ratio=1` (Pd=0.5 exactly) and `ratio→∞` (Pd→1.0).
- No arithmetic or physical-formula defects were found; the Johnson-criteria sigmoid, Bouguer's/Koschmieder's law constants, and the preset-inversion formulas were all independently re-derived or checked during this walkthrough and found correct.
