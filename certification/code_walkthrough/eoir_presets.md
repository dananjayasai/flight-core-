# Code Walkthrough: `fgcore/los/eoir_presets.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 57
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module provides built-in presets for EOIR detection on both sides of the check consumed by `fgcore.los.eoir.check_eoir_detection` (reviewed in `eoir.md`): the sensor side (`EoirSensorPreset`) and the target-signature side (`EoirSignaturePreset`). Its own header docstring is explicit that this mirrors how `fgcore.los.rcs_presets`/`radar_presets` already split "what detects" from "what's detected" for the radar case, and that it is specified the same manufacturer-spec-sheet way ("detects a target THIS big with THIS much radiant intensity at THIS range") rather than via raw sensor parameters (angular resolution, noise-equivalent irradiance) that `fgcore.los.eoir` itself inverts, once per preset, into the actual `ifov_rad`/`nei_threshold` values the detection formula needs — "exactly mirroring" `radar_presets.py`'s own `reference_range_km`/`reference_rcs_m2` inversion pattern, per the docstring.

## 2. Walkthrough

### 2.1 `EoirSensorPreset` dataclass and `EOIR_SENSOR_PRESETS` dict

- **What it does:** Holds `name`, `reference_range_km`, `reference_characteristic_size_m`, `reference_radiant_intensity_w_per_sr`. Two built-in presets: "IR search and track" (50km reference range, 10m reference size, 500 W/sr reference radiant intensity) and "Optical tracking station" (100km, 10m, 500 W/sr — differing from IRST *only* in reference range).
- **Why it's built this way:** Following the same manufacturer-spec-sheet convention established for radar presets, letting `fgcore.los.eoir`'s `_derive_ifov_rad`/`_derive_nei_threshold` (reviewed in `eoir.md` §2.5) invert these into the physical sensor parameters the detection math actually needs.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The two sensor presets share identical `reference_characteristic_size_m`/`reference_radiant_intensity_w_per_sr` values and differ *only* in `reference_range_km` (50 vs. 100km) — this means, per `_derive_ifov_rad`'s formula (`size / (2 * range * n50)`), the "Optical tracking station" preset derives exactly half the angular resolution (`ifov_rad`) of "IR search and track," and per `_derive_nei_threshold`'s formula (`intensity / range²`), exactly one-quarter the noise-equivalent-irradiance threshold — i.e., the optical station is modeled as both more angularly precise *and* more sensitive than the IRST sensor, purely as a consequence of its longer stated reference range at the same reference target. Whether a real optical tracking station genuinely outperforms a real IRST sensor on both axes simultaneously is a modeling assumption this preset set makes implicitly (by choosing to vary only `reference_range_km`) rather than one stated explicitly anywhere in the file — this is a reasonable, simple way to differentiate two preset sensors with minimal data, but it is worth the certification owner understanding that the *only* independent knob distinguishing these two presets' detection behavior is the single reference-range number, not independently-specified resolution and sensitivity figures.

### 2.2 `EoirSignaturePreset` dataclass and `EOIR_SIGNATURE_PRESETS` dict

- **What it does:** Holds `name`, `characteristic_size_m`, `radiant_intensity_w_per_sr`. Three built-in presets: "Small aircraft" (8m, 200 W/sr), "Large aircraft" (20m, 600 W/sr), "Low-signature" (8m, 60 W/sr — same size as "Small aircraft" but one-third its radiant intensity).
- **Why it's built this way:** Mirrors `rcs_presets.py`'s own split of "what detects" from "what's detected" (per the module's header docstring), giving the target side of an EOIR check its own independently-presetable size/signature, separate from whatever sensor preset is checking it.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** "Low-signature" sharing the exact same `characteristic_size_m` as "Small aircraft" while differing only in `radiant_intensity_w_per_sr` is a deliberate and physically sensible modeling choice: it represents a signature-reduction concept (same physical airframe size, reduced IR/thermal emission — e.g. through exhaust shielding or similar signature-management techniques) distinct from simply being a smaller aircraft, which is exactly the right axis to vary for that concept to be modeled meaningfully (reducing *both* size and intensity together would conflate "smaller aircraft" with "same-size, quieter aircraft," two genuinely different real-world categories). This is a correct, well-reasoned preset design choice, even though it is not explicitly explained in the file's own comments.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed on both dataclasses and both preset dicts' type annotations.
- **§3–§7:** Not meaningfully applicable — pure data, no executable logic beyond dataclass/dict declarations.
- **§8 (Named constants, cited source):** Each preset is named by category, but — same gap noted for `radar_presets.md` — the individual numeric values (reference ranges, characteristic sizes, radiant intensities) carry no citation to a real sensor's or target's published specification; they read as illustrative, reasoned defaults rather than externally-sourced figures.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- Sensors and targets are separate presets (`EoirSensorPreset`, `EoirSignaturePreset`), so any sensor can be paired with any signature, as the radar and RCS presets already do.
- A sensor is one spec-sheet point (reference range, size and radiant intensity), which is how real datasheets are quoted. `eoir.py` turns it into IFOV and a noise threshold, so the file holds no raw sensor parameters that are hard to source.
- The "Low-signature" preset keeps the size of "Small aircraft" (8 m) and cuts the radiant intensity (60 against 200 W/sr), which models a quieter airframe separately from a smaller one.
- The file is plain data with full type hints, no logic and no state, so there is little in it that can break.

**Cons and limits**

- None of the numbers (reference ranges, sizes, radiant intensities) cites a real sensor or target specification. They are illustrative defaults and should not be read as measured figures.
- The two sensor presets differ only in reference range (50 km against 100 km), so "Optical tracking station" ends up with half the IFOV (twice as fine) and a quarter of the noise threshold (four times as sensitive) of "IR search and track". Both axes improve together, which is a modelling assumption nothing in the file states.
- There are only two sensor and three signature presets, so a different sensor or target means editing the file.
- There are no `PSAC.md` entries or requirement IDs for this module.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **Unsourced preset values:** as with `radar_presets.py`, none of the specific numeric values here are individually cited to a real sensor or target specification — illustrative defaults, not independently verified figures.
- **Implicit modeling choice worth surfacing:** the two sensor presets differ only in reference range, which couples their relative resolution and sensitivity in a way the file's data encodes but never states explicitly — not a defect, but worth the certification owner's awareness when interpreting comparative results between the two sensor presets.
- **Positive finding:** the "Low-signature" vs. "Small aircraft" signature-preset distinction (same size, reduced intensity) correctly models a real, physically distinct signature-management concept rather than conflating it with simply being a smaller target.
- No other findings.
