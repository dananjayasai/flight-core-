# Code Walkthrough: `fgcore/los/radar_presets.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 40
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module is a small, static library of built-in radar-type presets for the emitter side of a detection-probability check (consumed by `fgcore.los.detection.radar_equation_constant`, reviewed in `detection.md` §2.3, and by `fgcore.los.rwr.check_rwr_detection`, reviewed in `rwr.md` §2.2). Its own header docstring explains the deliberate design convention: presets are specified "the way real spec sheets are — 'detects a 1 m^2 target at X km' — rather than raw transmit power/antenna gain/frequency, which would need obscure RF numbers with no real grounding." This is pure data (a dataclass and a dict literal), not algorithmic logic, but it is the one place this project's built-in radar characteristics are actually asserted as numbers, so this walkthrough reviews the data itself for internal consistency and plausibility, not merely the (trivial) code structure holding it.

## 2. Walkthrough

### 2.1 `RadarPreset` dataclass

- **What it does:** Holds `name`, `reference_range_km`, `reference_rcs_m2`, `pfa` (the false-alarm probability the reference range/RCS pair is specified at), and `intercept_range_km` (the one-way RWR passive-detection range, cross-referenced to the separate RWR link-physics design spec).
- **Why it's built this way:** Bundling both the monostatic-detection reference point *and* the one-way RWR intercept range into a single preset reflects that, physically, both numbers describe the same real radar system from two different detection perspectives (how far it can detect a reflecting target, versus how far its own transmission can be passively heard) — keeping them in one preset avoids a radar system's two characteristics drifting into separately-maintained, potentially-inconsistent data structures.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns with the structure itself.

### 2.2 `RADAR_PRESETS` dict

- **What it does:** Three built-in presets — "Long-range search radar" (400km reference range, 1.0 m² reference RCS, `pfa=1e-6`, 650km intercept range), "Fire-control radar" (150km / 1.0 m² / `1e-6` / 280km), "Short-range acquisition radar" (50km / 1.0 m² / `1e-6` / 100km).
- **Why it's built this way:** All three presets use the same reference RCS (1.0 m², a conventional "small fighter"-class reference target) and the same `pfa` (1e-6, a conventional radar false-alarm-rate convention), varying only the reference detection range and the RWR intercept range — a sensible, minimal way to differentiate three radar classes (search/fire-control/acquisition) along the one axis (range capability) that most meaningfully distinguishes them for this application's purposes.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The relative ordering of all three radars' numbers is internally consistent and physically plausible: `reference_range_km` decreases from long-range search (400km) through fire-control (150km) to short-range acquisition (50km), exactly matching each radar class's real-world role, and `intercept_range_km` is consistently larger than `reference_range_km` for all three (650 > 400, 280 > 150, 100 > 50) — physically correct, since a one-way passive intercept (signal only needs to travel one leg and cross a receiver's sensitivity threshold) is always detectable at a longer range than a two-way monostatic reflection detection (signal must travel out *and* back, suffering the much steeper 1/R⁴ falloff) for the same transmitter, all else equal. This consistency was independently checked across all three presets and holds in every case — a meaningful cross-check, since an inverted or implausible relationship here would silently produce physically backwards detection-range behavior in both `detection.py` and `rwr.py` with no error of any kind.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed on the dataclass; the `RADAR_PRESETS` dict itself is explicitly typed as `dict[str, RadarPreset]`.
- **§3–§7:** Not meaningfully applicable — this file contains no executable logic beyond a dataclass declaration and a dict literal.
- **§8 (Named constants, cited source):** The preset *values themselves* are the "constants" here, and while each is named (by radar class) and the module's own docstring explains the spec-sheet convention they follow, the individual numeric choices (400km/150km/50km reference ranges, 1e-6 pfa, 650/280/100km intercept ranges) carry no individual citation to a real-world radar system or published spec — they read as representative, illustrative values for the three stated radar classes rather than values traceable to a specific cited source. This is a lighter-weight version of the same honest-disclosure standard `eoir_presets.py`/`rcs_presets.py` (reviewed separately) also fall short of in the same way.
- **§9 (External property paths):** Not applicable.

## 4. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **Unsourced preset values:** the specific numeric values for all three built-in radar presets are plausible and internally consistent (see §2.2) but are not individually cited to any real-world radar system or published specification — they should be understood as illustrative defaults for scenario-building, not as verified real-system characteristics, a distinction worth making explicit for a certification reviewer who might otherwise assume these numbers carry some external validation.
- **Positive finding:** the relative ordering of reference range and intercept range across all three presets is physically consistent with real radar-detection-vs-RWR-intercept relationships (intercept range always exceeds reference detection range, and both decrease together from search through fire-control to acquisition radar) — a meaningful, independently-checked cross-consistency that would have been easy to get backwards with no error surfaced anywhere.
- No other findings.
