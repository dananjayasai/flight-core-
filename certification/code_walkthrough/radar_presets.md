# Code Walkthrough: `fgcore/los/radar_presets.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 70 (`wc -l`, at master d24a01a2)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module is a small, static library of built-in radar-type presets for the emitter side of a detection-probability check (consumed by `fgcore.los.detection.radar_equation_constant`, reviewed in `detection.md` §2.3, and by `fgcore.los.rwr.check_rwr_detection`, reviewed in `rwr.md` §2.2). Its own header docstring explains the deliberate design convention: presets are specified "the way real spec sheets are — 'detects a 1 m^2 target at X km' — rather than raw transmit power/antenna gain/frequency, which would need obscure RF numbers with no real grounding." Since commit `f54f1bd0` each preset also carries eight real-RF fields (transmit power, antenna gain, frequency, pulse width, PRI, receiver bandwidth, noise figure and system losses). The docstring calls these "a SEPARATE, opt-in specification" (spec `docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md`). They have two readers. The Add Emitter dialog uses them to pre-fill a new emitter's own editable RF fields (`attachment_forms.py`, `_apply_rf_preset_defaults`, line 425). `attachment_detection.radar_rf_value` (line 261) falls back to the preset's value whenever a radar has no RF values of its own. That fallback feeds the sector antenna gain, jamming, `radar_eirp_toward_dbm` and the ESM receiver's frequency check (`fgcore/comms/esm.py` line 65). The RF detection formula, `compute_detection_probability_from_rf`, never reads a preset. This is pure data (a dataclass and a dict literal), not algorithmic logic, but it is the one place this project's built-in radar characteristics are actually asserted as numbers, so this walkthrough reviews the data itself for internal consistency and plausibility, not merely the (trivial) code structure holding it.

## 2. Walkthrough

### 2.1 `RadarPreset` dataclass

- **What it does:** Holds `name`, `reference_range_km`, `reference_rcs_m2`, `pfa` (the false-alarm probability the reference range/RCS pair is specified at), `intercept_range_km` (the one-way RWR passive-detection range, cross-referenced to the separate RWR link-physics design spec), and eight real-RF fields: `transmit_power_dbm`, `antenna_gain_dbi`, `frequency_mhz`, `pulse_width_us`, `pri_us`, `receiver_bandwidth_mhz`, `noise_figure_db` and `system_losses_db`.
- **Why it's built this way:** Bundling both the monostatic-detection reference point *and* the one-way RWR intercept range into a single preset reflects that, physically, both numbers describe the same real radar system from two different detection perspectives (how far it can detect a reflecting target, versus how far its own transmission can be passively heard) — keeping them in one preset avoids a radar system's two characteristics drifting into separately-maintained, potentially-inconsistent data structures.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns with the structure itself.

### 2.2 `RADAR_PRESETS` dict

- **What it does:** Three built-in presets — "Long-range search radar" (400km reference range, 1.0 m² reference RCS, `pfa=1e-6`, 650km intercept range), "Fire-control radar" (150km / 1.0 m² / `1e-6` / 280km), "Short-range acquisition radar" (50km / 1.0 m² / `1e-6` / 100km). Their RF values, in the order transmit power / antenna gain / frequency / pulse width / PRI / receiver bandwidth / noise figure / system losses, are:
  - Long-range search: 90 dBm / 35 dBi / 1300 MHz / 2.0 µs / 1500 µs / 0.5 MHz / 4 dB / 0 dB.
  - Fire-control: 80 dBm / 38 dBi / 9500 MHz / 1.0 µs / 500 µs / 1.0 MHz / 4 dB / 0 dB.
  - Short-range acquisition: 73 dBm / 32 dBi / 9000 MHz / 0.5 µs / 250 µs / 2.0 MHz / 4 dB / 0 dB.
- **Why it's built this way:** All three presets use the same reference RCS (1.0 m², a conventional "small fighter"-class reference target) and the same `pfa` (1e-6, a conventional radar false-alarm-rate convention), varying only the reference detection range and the RWR intercept range — a sensible, minimal way to differentiate three radar classes (search/fire-control/acquisition) along the one axis (range capability) that most meaningfully distinguishes them for this application's purposes.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The relative ordering of all three radars' numbers is internally consistent and physically plausible: `reference_range_km` decreases from long-range search (400km) through fire-control (150km) to short-range acquisition (50km), exactly matching each radar class's real-world role, and `intercept_range_km` is consistently larger than `reference_range_km` for all three (650 > 400, 280 > 150, 100 > 50) — physically correct, since a one-way passive intercept (signal only needs to travel one leg and cross a receiver's sensitivity threshold) is always detectable at a longer range than a two-way monostatic reflection detection (signal must travel out *and* back, suffering the much steeper 1/R⁴ falloff) for the same transmitter, all else equal. This consistency was independently checked across all three presets and holds in every case — a meaningful cross-check, since an inverted or implausible relationship here would silently produce physically backwards detection-range behavior in both `detection.py` and `rwr.py` with no error of any kind. The RF values are, by the docstring's own statement, "NOT reverse-engineered to reproduce reference_range_km/reference_rcs_m2". As single-pulse figures they give about 231, 57 and 16.5 km at Pd 50% against 1 m², not 400, 150 and 50 km (spec §5.3). The spec records this as an accepted difference, because real spec-sheet ranges usually assume multi-pulse integration, which this engine leaves out. Each PRI gives an unambiguous range (c·PRI/2) of about 225, 75 and 37.5 km.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed on the dataclass; the `RADAR_PRESETS` dict itself is explicitly typed as `dict[str, RadarPreset]`.
- **§3–§7:** Not meaningfully applicable — this file contains no executable logic beyond a dataclass declaration and a dict literal.
- **§8 (Named constants, cited source):** The preset *values themselves* are the "constants" here, and while each is named (by radar class) and the module's own docstring explains the spec-sheet convention they follow, the individual numeric choices (400km/150km/50km reference ranges, 1e-6 pfa, 650/280/100km intercept ranges) and the eight RF values of each preset carry no individual citation to a real-world radar system or published spec — they read as representative, illustrative values for the three stated radar classes rather than values traceable to a specific cited source. This is a lighter-weight version of the same honest-disclosure standard `eoir_presets.py`/`rcs_presets.py` (reviewed separately) also fall short of in the same way.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this preset data, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- Presets are written the way spec sheets are ("detects a 1 m^2 target at X km"), so a user needs no transmit power, antenna gain or frequency to pick a radar.
- Each `RadarPreset` keeps the monostatic reference point, the one-way `intercept_range_km` and the eight real-RF defaults (transmit power through system losses) together, so the numbers of one radar cannot drift into separately-maintained data.
- All three presets share the same reference RCS (1.0 m^2) and `pfa` (1e-6), so their reference points differ along one clear axis, range, for the three radar classes (search, fire-control, acquisition).
- The ordering was checked across all three: reference range falls from 400 to 150 to 50 km, and `intercept_range_km` always exceeds the reference range (650 > 400, 280 > 150, 100 > 50), which is the physically correct one-way versus two-way relationship.
- The real-RF fields pre-fill a newly placed emitter's own editable fields, so a user starts from plausible numbers for the radar class and can change them per emitter. A radar with no RF values of its own still gets usable figures for ESM, jamming and sector gain, because `attachment_detection.radar_rf_value` falls back to the preset's.
- The file is pure data (a dataclass and a typed `dict[str, RadarPreset]`), so it has no logic to fail and no Qt dependency.

**Cons and limits**

- The module docstring says the RF fields are "only ever read by the Add Emitter dialog". That is out of date: `radar_rf_value` also reads them as a fallback for ESM, jamming and sector gain.
- The values are illustrative: the reference and intercept ranges are not cited to any real radar or published spec, and the RF defaults are described only as realistic for the class, so none of them are verified real-system characteristics.
- The RF defaults are deliberately not tuned to reproduce the reference range: as single-pulse figures they give much shorter ranges at Pd 50% against 1 m^2 (about 231, 57 and 16.5 km against the 400, 150 and 50 km reference ranges, per section 5.3 of `docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md`), a documented, accepted difference that can still surprise a user who switches models.
- Only three presets exist, and a preset carries no scan type; scanning comes from the linked antenna.
- The relationship between `intercept_range_km` and `reference_range_km` is checked by hand in this review; no code enforces it, so a later edit to one number could break it unnoticed.
- The reference range is one number at one `pfa` and RCS, so a different target size or false-alarm setting is handled by the detection formula, not by the preset.
- The file has no `Satisfies:` tag or requirement ID (the `INDEX.md` scope-gap note for `fgcore/los/`).

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **Unsourced preset values:** the specific numeric values for all three built-in radar presets are plausible and internally consistent (see §2.2) but are not individually cited to any real-world radar system or published specification — they should be understood as illustrative defaults for scenario-building, not as verified real-system characteristics, a distinction worth making explicit for a certification reviewer who might otherwise assume these numbers carry some external validation.
- **Two specifications in one preset:** since `f54f1bd0` each preset holds both the abstract reference point and eight real-RF values, and the two do not agree (single-pulse RF ranges of about 231, 57 and 16.5 km against reference ranges of 400, 150 and 50 km, spec §5.3). This is documented and accepted, but a reviewer should know that the range an emitter shows depends on which model it uses, and that `radar_rf_value` uses the preset's RF values for ESM, jamming and sector gain whenever a radar has none of its own.
- **Positive finding:** the relative ordering of reference range and intercept range across all three presets is physically consistent with real radar-detection-vs-RWR-intercept relationships (intercept range always exceeds reference detection range, and both decrease together from search through fire-control to acquisition radar) — a meaningful, independently-checked cross-consistency that would have been easy to get backwards with no error surfaced anywhere.
- No other findings.
