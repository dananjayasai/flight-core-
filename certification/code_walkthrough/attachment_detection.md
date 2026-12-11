# Code Walkthrough: `fgcore/los/attachment_detection.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 455
**Requirements traced (if any):** None currently tagged — this file (and the whole `fgcore/los/` directory) post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module is the single place where the detection result of an attached Radar or Sensor is computed (attached-objects sub-project C1; design in `docs/superpowers/specs/2026-12-10-attached-objects-c1-design.md` §2). It adds no new physics. For one attachment and one observer/target pair it decides which of the existing, unchanged functions applies — `fgcore.los.detection` (monostatic radar Pd, abstract reference-range model or dBm link budget), `fgcore.los.rwr.check_rwr_detection` (one-way RWR intercept), `fgcore.los.eoir.check_eoir_detection` (EOIR Pd) or `fgcore.los.engine.check_access_straight_line` (terrain line of sight) — and applies the attachment's own gates in front of it: on/off, a radar's facing and sector, a sensor's field of view and min/max range. Every result carries a reason string that the Emitters results tree shows as a tooltip.

It also holds the pure helpers the GUI needs around those results: the performance figures for the Radar Properties page (`range_at_pd`, `pd_at_range`, `eoir_range_at_pd`), the platform-row combining rule (`combine_platform`) and the 2D-map wedge geometry (`fov_wedge`). The module is plain Python with no Qt, so it can be exercised from a verify script without a window. In FlightCore's wider detection stack it sits above `detection.py`, `rwr.py`, `eoir.py` and `engine.py` and replaces the per-platform inline logic that `MainWindow` used to carry for a single flat radar and EOIR setting.

## 2. Walkthrough

### 2.1 `EndState`, `AttachmentResult`, `AttachmentReadout`, `PlatformCombined` (dataclasses)

- **What it does:** `EndState` is one side of a check (lat, lon, height, heading or `None`, airborne flag). `AttachmentResult` is the yes/no answer plus `pd`, `signal_dbm` and a `reason`. `AttachmentReadout` is one attachment's row of numbers for the results table (its Pd/signal of the SUT, `heard_by_sut` for a radar). `PlatformCombined` is the platform row's combined values.
- **Why it's built this way:** Plain dataclasses keep the module free of Qt and of `MapMarker`, so the same functions serve a ground platform, an aircraft and the SUT. `heading_deg is None` is the single signal that a ground or sea platform has no heading (ruling 6). `AttachmentResult.pd` distinguishes three cases deliberately: a computed 0.0 (a gate blocked a radar or EOIR sensor — the same "hard no" the old engine reported for an occluded reading), `None` (no probability model: geometry-only sensor, or the attachment is off/unknown), and a real value.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No defect. The 0.0-versus-`None` distinction is load-bearing for the table ("--" versus "0%") and is documented in the class docstring.

### 2.2 Reason constants (`REASON_*`)

- **What it does:** Eleven short strings (`detected`, `off`, `out of sector`, `outside field of view`, `below horizon / terrain`, `beyond max range`, `inside min range`, `too far for Pd`, `unknown preset`, `target not found`, `no target signature`).
- **Why it's built this way:** One module-level constant per reason so the GUI tooltip text and the verify scripts compare against the same names rather than retyped literals.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** None.

### 2.3 `_nose_relative()`

- **What it does:** Returns an angle as a compass bearing: `(heading + value) % 360` for an airborne observer with a known heading, `value % 360` otherwise.
- **Why it's built this way:** A radar's facing and a fixed sensor's azimuth are stored relative to the nose on an aircraft but as compass bearings on a ground or sea platform; one helper applies that rule everywhere (radar gate, fixed boresight, wedge).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** An aircraft whose heading is unknown (`None`) silently falls back to treating the value as a compass bearing, which is the old behaviour but is worth knowing: before the first telemetry sample an aircraft-owned radar sector is not nose-relative.

### 2.4 `target_az_el_range()`

- **What it does:** Azimuth (`initial_bearing_deg`), elevation (`atan2(height difference, ground distance)`) and slant range (`hypot(ground, rise)`) from observer to target, in degrees and km. The elevation is 0 when both ground distance and rise are zero.
- **Why it's built this way:** Used only by the field-of-view and range gates. A flat local tangent plane is simple, cheap and exact enough at the ranges involved; terrain blocking is checked separately by the engine functions (ruling 7).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Finding: the gates are flat-earth. Over a long path the earth's curvature makes the true elevation angle lower than `atan2(Δh, ground)` by roughly `d / (2R)` radians (about 0.45 degrees at 100 km), so a sensor with a narrow vertical field of view could pass or reject a target at long range slightly differently from a curved-earth model. The curvature is handled where it matters for detection itself, inside `check_access_straight_line` and `check_eoir_detection`.

### 2.5 `mean_rcs_m2()` and `rcs_toward()`

- **What it does:** `mean_rcs_m2` is the trapezoid-rule area under a preset's `(aspect, rcs)` curve divided by the aspect span: `Σ (a₂ − a₁)(r₁ + r₂) / 2 / (a_last − a_first)`. `rcs_toward` interpolates the preset at the aspect `|heading − bearing(target → observer)|` (0 is nose-on) via `rcs_at_aspect`, and falls back to `mean_rcs_m2` when the target has no heading.
- **Why it's built this way:** A ground or sea platform used as a target has no heading, so there is no aspect to read; the mean over 0–180° (the curve is symmetric, so it covers the whole circle) is the neutral choice (ruling 6). Checked against the built-in presets during this walkthrough: Small fighter 7.08 m², Large aircraft 80.4 m², Low-observable 0.298 m², Bomber/Transport 162.5 m², Helicopter 5.83 m², UAV/Drone 0.688 m², Cruise missile 0.129 m². Each is between the preset's minimum and maximum sample, as a mean must be.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The trapezoid rule is exact for a piecewise-linear curve, which is how `rcs_at_aspect` interpolates, so there is no integration error. `span > 0` is guarded; a one-point curve returns that point's value. Finding: a ground or sea platform as a target is given the "Bomber/Transport" stand-in signature (spec §1.3) when the Platform Library has no signature for its type; this is a placeholder, not a measured value, and Pd against such a target should not be quoted as a real figure.

### 2.6 `_radar_k()`

- **What it does:** Derives the abstract model's radar-equation constant for a preset once (`radar_equation_constant(reference_range_km, reference_rcs_m2, pfa)`) and caches it with `lru_cache`.
- **Why it's built this way:** Presets are fixed at import time, so the constant never changes; caching avoids recomputing it on every 250 ms tick for every radar.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The only module-level mutable state is this cache. It is process-lifetime and keyed on an immutable string, so it is deterministic. An unknown preset id would raise `KeyError`; every caller checks `RADAR_PRESETS.get` first.

### 2.7 `radar_detects()`

- **What it does:** Gates in order — radar off (no result), unknown preset (no result), terrain-blocked reading (Pd 0.0), target outside the radar's facing/sector (Pd 0.0). Then the target's RCS toward the observer feeds either `compute_detection_probability_from_rf` (when real RF values are set; also returns `signal_dbm`) or `compute_detection_probability` with the cached `K`. `detected` is `pd >= 0.5`.
- **Why it's built this way:** Gate order puts the cheapest and most decisive tests first and keeps the "off" and "unknown" cases distinguishable from a computed no. The 0.5 threshold is the same convention the radar presets use for their reference range.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Plan ruling 8: `signal_dbm` is `None` whenever the result is `None`, occluded or out of sector. The older code left the previous tick's value in place in those cases, which was a stale-value bug; this module removes it. A radar with no facing/sector (either `None`) is all-round.

### 2.8 `rwr_hears()`

- **What it does:** True when the receiver's RWR hears a radiating radar. Off or unknown radars are silent. An airborne receiver (or any call without a ground reading) uses `check_rwr_detection`, the antenna-array model, with heading 0 when unknown. A ground or sea receiver uses the terrain reading that `MainWindow` already has: visible AND the transmitter inside the receiver's sector (None means all-round) AND within the preset's `intercept_range_km`.
- **Why it's built this way:** Keeps the pre-C1 behaviour exactly for each receiver type while moving the decision here. Passing the already-computed `ground_reading` avoids a second terrain trace per radar.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** A platform with no radar has no sector and therefore hears the SUT's radar from every direction (review ruling for Task 4: the spec says "if the platform has no radar there is no sector gate"). On master such a platform was gated by its own marker sector, so Emitter RWR can read True where it read False before; this is intended.

### 2.9 `sensor_boresight()`

- **What it does:** Returns `(compass azimuth, elevation)` for the sensor: targeted → the caller-supplied `ref_az_el` (or `None` when the target object is missing); fixed → the fixed azimuth (nose-relative on an aircraft) and elevation; spinning → `(spin_rate_deg_s × now_s) % 360` at the spin elevation.
- **Why it's built this way:** `now_s` comes from the scenario's `SimElapsedClock`, so pausing the scenario stops the spin and 2x speed doubles it (ruling 13).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Finding: the spin angle is a pure function of scenario time and starts at azimuth 0 at scenario time 0 — there is no phase setting. Two spinning sensors with the same rate always point the same way; also the angle is not a function of wall-clock time, so a live check of the wedge must be done against the scenario clock, not a stopwatch.

### 2.10 `_unit_vector()` and `in_fov()`

- **What it does:** `_unit_vector` builds the East-North-Up unit vector `(sin az·cos el, cos az·cos el, sin el)`. `in_fov` is the field-of-view test. Conic: the angle `acos(b · t)` between the boresight and target vectors must be at most the half angle (the dot product is clamped to [−1, 1] before `acos`; a half angle of 180° or more always passes; a `1e-9` tolerance is added). Rectangular: the azimuth offset wrapped to −180..180, `(Δaz + 180) mod 360 − 180`, must be at most the horizontal half angle, and the elevation offset at most the vertical half angle.
- **Why it's built this way:** A cone is a set of directions within a fixed angle of the axis, so the dot-product form is the exact test and has no wrap-around cases or pole singularity. The rectangle is defined as an azimuth-elevation box, which is how sensor fields of view are normally quoted.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Re-derived: for unit vectors, `b · t = cos θ`, so `θ = acos(b · t)`; clamping guards against floating-point values slightly above 1 or below −1. Finding: the rectangular box is an az-el box, not a true angular rectangle; near the zenith an azimuth offset subtends very little real angle, so the box is too generous there (documented in the docstring as a known approximation). The `+1e-9` tolerance makes a target exactly on the cone edge count as inside.

### 2.11 `sensor_detects()`

- **What it does:** Gates in order — sensor off, below min range, beyond max range, boresight unknown, outside the field of view. A gated-out EOIR sensor reports Pd 0.0 (a computed no); a geometry-only one reports `None`. Geometry-only: detected when `check_access_straight_line` says the line is clear of terrain. EOIR: unknown preset or missing target signature give a no-result; otherwise `check_eoir_detection` (which does its own terrain check), detected when its Pd is at least 0.5.
- **Why it's built this way:** The cheap range and field-of-view gates run before any terrain trace. Using the existing EOIR and access functions unchanged keeps the numbers identical to master for a sensor that matches the old behaviour (a 180° cone targeted at the SUT).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The range and field-of-view gates are flat-earth (see §2.4); the terrain test is not. Min range uses a strict `<`, max range a strict `>`, so a target exactly on a limit is inside.

### 2.12 `range_at_pd()`

- **What it does:** Closed-form range at which a radar reaches detection probability `pd` against a target of `rcs_m2`. Required SNR comes from `required_snr_for_pd`: `SNR = ln(Pfa)/ln(Pd) − 1`. Abstract model: `SNR = K·σ/R⁴`, so `R = (K·σ/SNR)^(1/4)`. Real RF: the radar equation in dB is `Pr = A − 40·log10(R)` with `A = Pt + 2G + 20·log10(λ) + 10·log10(σ) − 30·log10(4π) − L`, and the detection condition is `Pr = Pn + 10·log10(SNR)` (`Pn` the receiver noise floor), so `R = 10^((A − Pn − 10·log10(SNR)) / 40)`.
- **Why it's built this way:** Both models are monotonic in range, so the inverse is exact and needs no bisection (contrast `eoir_range_at_pd`, §2.15, whose forward model has no closed inverse).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Re-derivation and round-trip check (run during this walkthrough): for each of the three radar presets, abstract model and a real-RF set (80 dBm, 30 dBi, 9 GHz, 1 MHz, NF 3 dB, losses 2 dB), at σ = 10 m², `pd_at_range(radar, σ, range_at_pd(radar, σ, pd))` returned the requested `pd` for pd = 0.5 and 0.9 (to floating-point noise: 0.4999999999999999 for one case). Example ranges, abstract: Long-range search 711.3 km (Pd 50%) and 439.3 km (Pd 90%); Fire-control 266.7 / 164.7 km; Short-range acquisition 88.9 / 54.9 km; real RF at those values: 39.1 / 24.2 km. The RF range is the same for all three presets because the link budget does not use the preset's reference range, only its `pfa` (equal across presets). `rcs_m2 <= 0` would make `log10` fail here; the caller `pd_at_range` guards that case but `range_at_pd` itself does not (no current caller passes a non-positive RCS).

### 2.13 `pd_at_range()`

- **What it does:** Pd of a radar against a target at a given range from the same two models `radar_detects` uses, with no terrain or sector gates. An unknown preset, or `rcs_m2 <= 0`, returns 0.0 instead of raising.
- **Why it's built this way:** It is the curve the Performance page plots, and also the forward half of the round-trip check in §2.12.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The 0.0-instead-of-raise rule is deliberate: a graph must never take down the window for a bad preset id.

### 2.14 `_FlatEarth`

- **What it does:** A sea-level smooth earth with the two methods `check_access_straight_line` calls on an elevation grid: `has_coverage` (always True) and `height_m` (always 0).
- **Why it's built this way:** Lets `eoir_range_at_pd` reuse `check_eoir_detection` unchanged for a terrain-free performance figure.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This is duck-typed to the real grid's interface; if the grid interface gains a method, this class would need it too.

### 2.15 `eoir_range_at_pd()`

- **What it does:** Bisection on `check_eoir_detection` (Pd only falls with range): both ends at 1000 m height over `_FlatEarth` along the equator, range converted to a longitude difference with 111.32 km per degree. Search window 0.01 km to 1000 km, 60 halvings. Returns `None` for an unknown preset or when even 0.01 km is below `pd`, and the 1000 km cap when `pd` is still met there.
- **Why it's built this way:** The EOIR forward model (Johnson resolution gate and Bouguer radiometric gate) has no closed-form inverse, so bisection is the simplest correct method. The 1000 m heights put the radio horizon (about 226 km between the two ends) beyond any EOIR preset's range.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** 60 halvings of a 1000 km interval reach well below a metre. The 1000 km "cap" return means "at least 1000 km", not an exact figure. Flat-earth/equator geometry makes the result independent of where the sensor is, as intended for a performance figure.

### 2.16 `combine_platform()`

- **What it does:** Builds a platform's row from its attachments' readouts (plan ruling 5): best radar Pd and that radar's signal; best EOIR-sensor Pd; whether any geometry-only sensor sees the SUT; whether the SUT hears any radar. Each value is `None` when the platform has no attachment of that sort.
- **Why it's built this way:** A platform with no radar still shows "--" exactly as before. Using the same readouts the child rows display guarantees the parent row can never disagree with its children.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `max` over Pd values means one strong radar dominates a platform row even if others are blocked; this is the intended "best" rule, not an average.

### 2.17 `fov_wedge()`

- **What it does:** The 2D-map wedge as `(centre compass azimuth, half width)`, or `None` when there is nothing narrower than all-round to draw: a radar without facing/sector or with a 360° sector; a sensor with a 180° cone or an unknown boresight. A rectangular sensor draws its horizontal half angle.
- **Why it's built this way:** Drawing a full circle adds nothing, so all-round attachments are skipped. Using `sensor_boresight` means a spinning sensor's wedge turns with scenario time exactly as its detection gate does.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The wedge is a projection of the horizontal field of view only; the vertical extent of a cone or box is not shown.

## 3. Standards Conformance

`CODING_STANDARD.md` is explicitly scoped to `fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`, `fgcore/models/telemetry.py`, "and the requirements-bearing parts of anything new added to that in-scope set". As with the rest of `fgcore/los/`, that scope has never been extended to this directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules anyway:

- **§1 (Traceability tag):** Not followed — no function carries a `Satisfies:` tag and no REQ-* ID exists for this module.
- **§2 (Type hints mandatory):** Followed for every function signature. `rwr_hears` and `sensor_detects` leave `elevation_grid` untyped (it is duck-typed; there is no grid base class to name).
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed in effect — the one module-level state is the `lru_cache` on `_radar_k`, keyed on an immutable preset id.
- **§5 (No non-deterministic ordering / no clock reads):** Followed — no clock reads. The scenario time is passed in as `now_s`, which keeps the spin deterministic and testable.
- **§6 (Exceptions for I/O failure only):** Followed — results are returned in-band with a reason; unknown presets return a no-result instead of raising (except `range_at_pd`, whose callers check first).
- **§7 (Bounded complexity):** Followed — the longest functions (`sensor_detects`, `radar_detects`) are a flat sequence of early returns.
- **§8 (Named constants, cited source):** Mostly followed. The bisection bounds, heights and degrees-to-km factor are named module constants; the `0.5` detection threshold and the `1e-9` cone tolerance are inline literals.
- **§9 (External property paths):** Not applicable.

## 4. Summary Findings

- **Scope-table gap (see `INDEX.md`):** This module is new detection-decision logic with no `PSAC.md` §1.1 entry and no requirement IDs.
- **Flat-earth sensor gates (ruling 7):** Field of view, min range and max range use a flat tangent plane. Terrain and horizon blocking still come from the engine functions. A narrow vertical field of view at long range can differ slightly from a curved-earth model.
- **Stand-in target signature:** A ground or sea target with no Platform Library signature is treated as "Bomber/Transport" (spec §1.3); a heading-less target uses the mean RCS (ruling 6). Neither is a measured value.
- **Spin tied to scenario time:** `sensor_boresight` spins from `now_s` with no phase setting, so pause and speed-up are exact but all same-rate spinners are in step.
- **Unknown aircraft heading:** `_nose_relative` falls back to a compass bearing; an aircraft-owned sector or fixed azimuth is not nose-relative before the first telemetry sample.
- **Latent edge case:** `range_at_pd` does not guard `rcs_m2 <= 0` (`pd_at_range` does); no current caller passes one.
- The closed-form `range_at_pd` inversion round-trips through `pd_at_range` for every preset in both models, and `mean_rcs_m2` matches the trapezoid rule on every built-in preset.
