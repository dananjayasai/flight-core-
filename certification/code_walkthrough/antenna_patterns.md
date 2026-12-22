# Code Walkthrough: `fgcore/antennas/patterns.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 417
**Requirements traced (if any):** None currently tagged — this file (and the new `fgcore/antennas/` directory, like the whole `fgcore/los/` directory) post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module computes the gain, in dBi, that an antenna has toward any direction, for the eleven antenna models of antenna-patterns sub-project C2 (design in `docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md` §2.1): isotropic, Gaussian, parabolic dish, rectangular aperture, cosine-tapered aperture, cosecant-squared fan beam, phased array, half-wave dipole, axial-mode helix, file (a measured table) and the legacy sector (which has no pattern and raises). It also gives the peak gain, the −3 dB beamwidths, the first sidelobe level, a grating-lobe warning and two pattern cuts for the plot. Every formula is a published textbook result (Balanis, Skolnik, Stutzman and Thiele, Kraus; the Bessel function J₁ is Abramowitz and Stegun 9.4.4 and 9.4.6). The module is plain Python with no Qt and no SciPy, so a verify script can exercise it directly.

Its callers are `attachment_detection.beam_gain` (the live detection and RWR gain), `attachment_detection._rf_with_antenna` (peak gain for the Performance figures) and the Antenna form's summary and plot. It does not know where a beam points or when: callers pass the boresight and the target's direction, and `fgcore/antennas/scan.py` supplies the beam position.

## 2. Walkthrough

### 2.1 Constants

- **What it does:** `GAUSSIAN_DB_PER_UNIT = 10·log₁₀(e)·4·ln 2 = 12.04` dB per (offset/beamwidth)²; `BEAMWIDTH_GAIN_CONSTANT = 26000`; the three beamwidth constants `PARABOLIC 58.9`, `RECTANGULAR 50.8`, `COSINE 68.1` (degrees × size/λ); `COSINE_TAPER_EFFICIENCY = 8/π²`; the dipole's 1.64 linear peak, 78° elevation beamwidth and 2.15 dBd→dBi; the first-sidelobe table (−17.6 parabolic, −13.3 rectangular, −23.0 cosine, −13.3 phased array); `MAIN_LOBE_DB = −3`.
- **Why it's built this way:** Named constants with the source in the comments, so a number in a formula can be traced to a textbook.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Re-derived during this walkthrough. The Gaussian constant puts the power at exactly −3.01 dB at half the beamwidth. The half-power point of the Airy pattern `[2J₁(u)/u]²` is at u = 1.6163, which gives a full −3 dB width of 2·(1.6163/π) rad × λ/D = 58.96·λ/D degrees (58.9 in the code, Balanis's rounding). The sinc² half-power point x = 1.3916 gives 50.76·λ/L (50.8). The cosine-tapered pattern's half-power point x = 1.8676 gives 68.12·λ/L (68.1). The first sidelobes of Airy and sinc² computed numerically are −17.57 dB and −13.26 dB, matching the −17.6 and −13.3 in the table; the cosine taper's −23.0 dB is the Skolnik/Balanis figure and was not re-derived here.

### 2.2 `wavelength_m()`

- **What it does:** `c / (f·10⁶)` with c = 299 792 458 m/s.
- **Why it's built this way:** One conversion for every physical-size model.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No guard for a zero frequency; the field ranges (`RF_FIELD_RANGES`) keep it positive before it gets here.

### 2.3 `j1()`

- **What it does:** Bessel J₁ in two pieces. For |x| ≤ 3, Abramowitz and Stegun 9.4.4: `J₁(x) = x·(0.5 − 0.56249985y + 0.21093573y² − 0.03954289y³ + 0.00443319y⁴ − 0.00031761y⁵ + 0.00001109y⁶)` with y = (x/3)². For x > 3, 9.4.6: `J₁ = f₁·cos θ₁ / √x`, with `f₁` and `θ₁` polynomials in 3/x. J₁ is odd, so a negative argument returns `−J₁(−x)`.
- **Why it's built this way:** SciPy is not a dependency of this project (the same reason `elevation_grid` avoids `rasterio`); the A&S polynomials are accurate to about 1.3e-8 for |x| ≤ 3 and to about 4e-8 above it, far inside what a pattern plot needs.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Checked against tabulated values during this walkthrough: J₁(1) = 0.4400505857, J₁(3) = 0.3390589585, the first zero 3.8317059702, J₁(5) = −0.3275791376 and J₁(10) = 0.0434727462 all agree to better than 3e-8, comfortably inside the verify script's 1e-7 check. The branch point at x = 3 is continuous to the same tolerance.

### 2.4 `_unit_vector()`, `off_boresight_deg()`, `_offsets()`

- **What it does:** `_unit_vector` builds the East-North-Up vector of a compass azimuth and elevation. `off_boresight_deg` is `acos(b·t)` of two such vectors, with the dot product clamped to [−1, 1]. `_offsets` gives the azimuth offset wrapped to [−180, 180) and the elevation offset.
- **Why it's built this way:** The dot product is exact on a sphere with no wrap-around or pole singularity; the "each axis" models (Gaussian, rectangular, cosine, phased array, file) need the two separate offsets.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Finding: the Gaussian, rectangular and cosine models read azimuth and elevation offsets separately, so toward the zenith an azimuth offset subtends little real angle and the beam is wider on the sphere than its nominal beamwidth. The same az-el-box approximation is documented for sensor fields of view in `attachment_detection.md` §2.10.

### 2.5 `_db()`, `_sinc_squared()`, `_cosine_taper_squared()`, `_airy()`

- **What it does:** `_db` is `10·log₁₀` with −∞ for a non-positive argument (the floor then applies). `_sinc_squared` is `(sin x / x)²`, 1 at 0. `_cosine_taper_squared` is `[cos x / (1 − (2x/π)²)]²`, with the removable 0/0 at x = ±π/2 replaced by its limit `(π/4)²`. `_airy` is `[2J₁(u)/u]²`, 1 at 0.
- **Why it's built this way:** These are the normalised power patterns of a uniform rectangular aperture, a cosine-tapered aperture and a uniform circular aperture (Balanis ch. 12 and 15); each is 1 at the peak so `peak + _db(shape)` is the gain.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The cosine-taper limit at x = π/2 is handled explicitly (|denominator| < 1e-9), which a literal transcription of the formula would have turned into a division by zero at that one angle. The 1e-12 guards at zero argument avoid 0/0 on the boresight.

### 2.6 `_array_factor()`

- **What it does:** The power array factor of N equal elements at spacing d wavelengths steered to an angle: `[sin(Nψ/2) / (N·sin(ψ/2))]²` with `ψ = 2πd(sin θ − sin θ_steer)`. 1 wherever `sin(ψ/2) = 0` (the main beam and any grating lobe).
- **Why it's built this way:** The separable uniform-array result (Balanis ch. 6); the two axes are evaluated independently and added in dB.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Because the factor is 1 at every grating lobe, an array with spacing above `1/(1+|sin θ_s|)` has full-gain lobes where the formula says so; `grating_lobe_warning` (§2.14) is what tells the user.

### 2.7 `_size_over_wavelength()`

- **What it does:** Returns (azimuth-axis size, elevation-axis size) in wavelengths for the parabolic, rectangular and cosine models. Physical mode divides the diameter (parabolic, both axes) or width and height by the wavelength and **raises `ValueError` when there is no frequency**. Beamwidth mode inverts the model's beamwidth law: size/λ = constant / beamwidth, where the parabolic model uses the azimuth beamwidth for both axes (a round beam).
- **Why it's built this way:** One place decides how a size is obtained, so `peak_gain_dbi`, `gain_dbi` and `beamwidths_deg` always agree. Plan ruling 11: a physical size needs a frequency, and the caller supplies the radar's RF frequency or the antenna's own.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Finding (also an open item for the final review): a linked standalone physical-size antenna with no frequency on a radar without real RF values reaches this `ValueError`. The tick and the wedge code catch it (no crash), and the radar shows no result, but nothing tells the user why except the "invalid values" status.

### 2.8 `_helix_hpbw_deg()`

- **What it does:** Kraus's axial-mode helix half-power beamwidth, `52 / (C·√(N·S))` degrees, with circumference C and spacing S in wavelengths and N turns.
- **Why it's built this way:** The standard empirical design formula for 0.75 ≤ C ≤ 1.33 (the validated range in `ANTENNA_FIELD_RANGES`).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** For a very short helix (N·S small) the result can exceed 180°; see §2.12 for the clamp that keeps `gain_dbi` from raising.

### 2.9 `peak_gain_dbi()`

- **What it does:** The gain at the beam peak. Isotropic 0; dipole `10·log₁₀ 1.64 = 2.15`; Gaussian and csc²: the entered peak gain, else `10·log₁₀(26000 / (az·el))`; parabolic: entered, else `η(πD/λ)²`; rectangular `η·4π·(W/λ)(H/λ)`; cosine the same times `8/π²`; phased array `4π·N_az·N_el·d²·η`; helix `15·N·C²·S` (Kraus); file: the table's peak. The sector model raises `ValueError` (the radar's own RF gain is used).
- **Why it's built this way:** Each is the standard directivity law of its aperture. The 26000 form is the usual practical approximation from the two beamwidths (Stutzman and Thiele).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The helix and phased-array values are directivity-type estimates with no efficiency on the helix. The cosine taper's 8/π² (0.81) is the textbook aperture efficiency of a cosine illumination (−0.91 dB).

### 2.10 `_file_gain_dbi()`, `_interp_cut()`, `_wrap_bracket()`, `_clamp_bracket()`

- **What it does:** Evaluates an imported table (the dict shape of `pattern_files`). MSI: `peak − (A_h(Δaz) + A_v(−Δel))`, each cut linearly interpolated over whole degrees with wrap at 360; a vertical angle counts downward from the horizon, so an elevation offset e is vertical angle (−e) mod 360. CSV: bilinear over the azimuth × elevation grid, azimuths wrapping around the circle (`_wrap_bracket`), an elevation outside the grid clamping to the nearest row (`_clamp_bracket`); an azimuth-only CSV has no elevation dependence.
- **Why it's built this way:** MSI files hold two principal-plane cuts, and the standard way to rebuild the 3-D pattern is to add the two attenuations (MSI's own convention); CSV grids are interpolated directly.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Finding: the sum of two cuts is an approximation off the principal planes and over-attenuates there; it is the convention of the file format, not a defect. Finding: a CSV grid outside its elevation range holds the nearest row's value rather than falling to the floor, so a pattern measured only from −10° to +10° keeps that gain at +60° (the floor in §2.11 does not catch it). A one-column azimuth axis returns bracket (0, 0, 0.0).

### 2.11 `gain_dbi()`

- **What it does:** The gain toward a target direction, at least `peak − floor_db`. Order: sector raises; isotropic returns the peak; dipole and csc² read the target's *absolute* elevation (their callers pass boresight elevation 0 and `csc2_el_min_deg`); file returns `max(floor, table)`; csc²: beyond ±90° azimuth the floor, azimuth Gaussian, elevation Gaussian below `el_min`, `20·log₁₀(sin el_min / sin el)` between the limits and the floor above `el_max`; phased array: floor beyond 90°, else the two array factors plus `cos(θ)^exponent` (the element pattern) in dB with the electronic steering; then **for every other model a target more than 90° off boresight returns the floor** before the Gaussian (`−12.04·[(Δaz/bw_az)² + (Δel/bw_el)²]` dB), helix (`cos^q θ` with q from the half-power point), parabolic (Airy of `π·size·sin θ`) or the rectangular and cosine axis products.
- **Why it's built this way:** Plan ruling 4: without the forward-only rule the `sin` in the aperture formulas is symmetric and would mirror the main lobe behind the antenna, so every aperture model returns the floor beyond 90°. Plan ruling 5: a cosecant-squared beam and a vertical dipole are defined by absolute elevation, not an offset from a boresight.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Findings. (a) **csc² and the dipole read absolute elevation:** `el_deg` is ignored for them, so setting it does nothing, and an airborne csc² or dipole radar's pattern does not tilt with the aircraft (the nose-relative azimuth is the only thing that rotates). (b) **The floor behind the aperture:** it is a hard step to `peak − floor_db` at exactly 90°, not a gradual back-lobe. (c) **A file pattern's floor is applied on top of the table:** a measured table deeper than `floor_db` is raised to the floor, so a 60 dB-down null in the file shows as 40 dB down with the default. (d) The Gaussian model never produces sidelobes; sidelobe-aware models are parabolic, rectangular, cosine and phased array. (e) A phased array's face is evaluated against `θ` off the face normal, and the steering is passed in already clamped (`attachment_detection._steering`).

### 2.12 Helix branch of `gain_dbi()` (review fix)

- **What it does:** `half = min(HPBW/2, 89°)`; `q = ln 0.5 / ln cos(half)`; gain `= peak + 10·log₁₀(cos^q θ)`.
- **Why it's built this way:** A very short helix has a formula beamwidth above 180°, so `half` could reach 90° or more, `cos(half)` goes to zero or below, and the logarithm raised. Capping at 89° gives the widest representable beam (a `cos^q` with q ≈ 0.17, about −0.5 dB at 60° off boresight) instead of an exception (controller ruling, commit `6cce416d`).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The reported beamwidth (`beamwidths_deg`) for such a helix is still the formula value above 180°; only the gain evaluation is clamped.

### 2.13 `beamwidths_deg()` and `_measured_width()`

- **What it does:** The (azimuth, elevation) −3 dB widths: isotropic (360, 360); dipole (360, 78); sector (its width or 360, 360); Gaussian and csc² the entered values; parabolic, rectangular and cosine `constant·λ/size`; phased array `50.8/(N·d)` per axis (the uniform-array broadside value); helix Kraus's HPBW both ways; file measured by stepping 0.05° out from boresight on each side until the gain drops 3 dB below the peak (up to 180°). Both axes are measured once per pattern and remembered in `_WIDTH_CACHE` (at most 32 entries, keyed on `id(pattern)`; the entry keeps the pattern and is reused only if it is the same object, so a recycled id can't return stale widths). `_wrap_bracket` and `_clamp_bracket` find the bracketing grid pair with `bisect.bisect_left`, returning the same pair the earlier front-to-back scan did.
- **Why it's built this way:** The summary line and the wedge on the map need a single number per axis; a file pattern has no formula so it is measured.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `_measured_width` makes up to 7200 `gain_dbi` calls per axis (0.05° steps to 180° on each of two sides), which was too slow for a per-tick call (about 0.2 s on a 360x91 table); the memo makes every call after the first about 0.001 ms. A table whose gain never falls 3 dB returns 360.

### 2.14 `first_sidelobe_db()`, `grating_lobe_warning()`

- **What it does:** The first-sidelobe table lookup (None for models without a fixed one). `grating_lobe_warning` returns a sentence when a phased array's element spacing exceeds `1 / (1 + |sin θ_max|)` (θ_max the steering limit), else None.
- **Why it's built this way:** The grating-lobe condition `d/λ ≤ 1/(1+|sin θ_s|)` is Balanis's rule for avoiding a second main beam when scanning to θ_s.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** At the default 60° limit the threshold is 0.536 λ; half-wavelength spacing passes.

### 2.15 `pattern_cuts()`

- **What it does:** Two cuts through the beam peak for the plot as (angle, dB below peak) lists, never below −`floor_db`: "az" from −180° to 180° at the boresight elevation, "el" from −90° to 90° at azimuth 0. csc² boresight is `csc2_el_min_deg`; for csc² and the dipole the elevation angle is absolute.
- **Why it's built this way:** The form's polar plot shows exactly what `gain_dbi` returns, because it calls it.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Raises `ValueError` for a sector antenna and for a physical size with no frequency, as `gain_dbi` does; the form catches both.

## 3. Standards Conformance

`CODING_STANDARD.md` is explicitly scoped to `fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`, `fgcore/models/telemetry.py`, "and the requirements-bearing parts of anything new added to that in-scope set". That scope has never been extended to `fgcore/los/` or `fgcore/antennas/` (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules anyway:

- **§1 (Traceability tag):** Not followed — no `Satisfies:` tag and no REQ-* ID.
- **§2 (Type hints mandatory):** Followed for every function signature.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — module constants only.
- **§5 (No non-deterministic ordering / no clock reads):** Followed.
- **§6 (Exceptions for I/O failure only):** Partly — `gain_dbi`, `peak_gain_dbi` and `_size_over_wavelength` raise `ValueError` for a sector antenna or a physical size with no frequency (caller-contract errors, caught by every caller).
- **§7 (Bounded complexity):** Followed in effect; `gain_dbi` is the longest, a flat sequence of model branches.
- **§8 (Named constants, cited source):** Followed for the physical constants (each with its source in a comment). The helix's 89° clamp, the 1e-12 and 1e-9 guards and the 0.05° measurement step are inline literals.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- The patterns are built from textbook laws (Airy, sinc squared, cosine taper, uniform array factor, Kraus helix) with the textbooks named in the module docstring and beside several constants, so a number can be traced back. The constants were re-derived for this record (58.9 / 50.8 / 68.1 lambda/size, first sidelobes -17.6 / -13.3 dB).
- `j1()` is a short Abramowitz and Stegun polynomial in `patterns.py`, which agreed with tabulated values to better than 3e-8 when checked for this record, so the project does not need SciPy and stays offline-safe.
- `gain_dbi` returns the floor (`peak - floor_db`) beyond 90 degrees off boresight for every aperture model. This stops the symmetric `sin` in the aperture formulas from mirroring the main lobe behind the antenna.
- `pattern_cuts` calls `gain_dbi` itself, so the form's polar plot always shows exactly what the detection code uses.
- File patterns are measured for beamwidth once and remembered in `_WIDTH_CACHE` (at most 32 entries). A call that needed up to 7200 `gain_dbi` evaluations per axis (about 0.2 s on a 360x91 table) is then about 0.001 ms, which makes a per-tick call possible.
- The helix branch caps the half-beamwidth at 89 degrees, so a very short helix gives a very wide beam instead of a math error.
- Boundary cases are handled in code, such as the cosine taper's 0/0 point at pi/2 and the array factor at its lobes.

**Cons and limits**

- csc-squared and dipole patterns read the target's absolute elevation, so `el_deg` is ignored and an airborne csc-squared or dipole radar's pattern does not tilt with the aircraft.
- The floor behind the aperture is a hard step at exactly 90 degrees, so there is no back lobe. A file pattern's floor is also applied on top of the table, so a measured null deeper than `floor_db` is raised to the floor.
- A CSV grid holds its nearest row outside its elevation range, so a pattern measured only from -10 to +10 degrees keeps that gain at +60 degrees. The floor does not catch it.
- MSI patterns are rebuilt by adding the two principal-plane cuts, which over-attenuates off those planes. This is the format's own convention, but it is still an approximation.
- The Gaussian, rectangular and cosine models use separate azimuth and elevation offsets, so near the zenith the beam is wider on the sphere than its nominal width. The Gaussian model never produces sidelobes.
- A physical-size antenna with no frequency raises `ValueError` (`_size_over_wavelength`). Callers catch it and the radar shows no result, but only the "invalid values" status tells the user why. A sector antenna raises as well, by design.
- A helix beamwidth above 180 degrees is still reported unclamped by `beamwidths_deg`; only the gain is clamped. The helix and phased-array peak gains are directivity-type estimates, and the helix has no efficiency term.
- There are no `PSAC.md` entries or requirement IDs for `fgcore/antennas/`, and some literals (the 89 degree clamp, the 1e-12 and 1e-9 guards, the 0.05 degree step) are inline rather than named constants.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** This module is new antenna and detection-input maths with no `PSAC.md` §1.1 entry and no requirement IDs.
- **Numerically checked constants:** 58.9 / 50.8 / 68.1 λ/size (58.96 / 50.76 / 68.12 from the half-power roots 1.6163, 1.3916, 1.8676); first sidelobes −17.6 / −13.3 / −23.0 dB (−17.57 and −13.26 re-derived; the cosine value is the textbook figure); J₁ against tabulated values to under 3e-8 (the verify script requires 1e-7).
- **csc² and the dipole read absolute elevation,** so `el_deg` is ignored for them and their pattern does not tilt with an aircraft.
- **Floor behind the aperture (plan ruling 4):** every aperture model is at `peak − floor_db` beyond 90° off boresight, a hard step, so there is no back lobe.
- **A file pattern's floor is applied on top of the table,** and a CSV grid holds its nearest row outside its elevation range.
- **Physical size with no frequency raises `ValueError`** (caught by callers; open item for final review).
- **Helix clamp:** half-beamwidth capped at 89° to keep very short helices from raising; the reported beamwidth is unclamped.
- **az-el offsets for the Gaussian, rectangular and cosine models** are not true angles near the zenith (as for sensor fields of view).
