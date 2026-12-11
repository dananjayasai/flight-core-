# Antenna Patterns C2: Antenna object and pattern formulas — Design Spec

**Status:** Design approved by the user on 2026-12-11, in three sections ("looks right" ×3, then "write the spec").

**Roadmap:** STK parity sub-project C, part 2 of 3: C1 (attachments, merged `27208ce8`) → **C2 (this spec)** → C3 (Transmitter and Receiver link budgets, BER, jammers). This is the roadmap's Phase 4 "Antenna pattern library" (`2026-12-06-stk-parity-roadmap.md`), minus the 3D FlightGear cone. Option map: `2026-12-06-stk-emitter-transmitter-options.md`, section 3.

## What the user decided

1. **Pattern set:** the radar-focused set of about 10 analytical models plus imported measured patterns, not STK's full 40+.
2. **Scanning:** evaluated **per sweep**. A scanning beam that swept past the target since the last 1 Hz tick gives a fresh main-beam result, held until the next sweep.
3. **Antenna object:** **both**. A radar embeds its own antenna by default, or links to a separate Antenna attachment on the same platform.
4. **RWR:** yes, the transmitting antenna's pattern scales the RWR intercept range.
5. **Display:** 2D map wedges and sweep lines, plus polar pattern plots in Properties. No 3D cone in FlightGear.
6. **Import formats:** MSI Planet (`.msi`, `.pln`) and a simple CSV.
7. **Architecture A:** a new plain-Python package, `fgcore/antennas/`.

## Hard constraints

- Fully offline. Our own formulas, from published textbook sources (Balanis, *Antenna Theory*; Skolnik, *Introduction to Radar Systems*; Stutzman and Thiele, *Antenna Theory and Design*; Kraus, *Antennas*; Abramowitz and Stegun for J₁). No AGI code, help text or data.
- No new dependencies. SciPy is installed on the development PC but is not a project dependency, so J₁ is our own polynomial.
- Nothing may overlap the embedded FlightGear view. Properties windows are separate top-level windows, as in C1.
- Verify scripts that build a `MainWindow` use a temporary `db_path` and patch `QMessageBox`. They never launch the user's FlightGear and never touch the real `flightgear_logs.sqlite3`.
- **Existing numbers must not change.** After migration, every Detection %, Signal dBm, SUT RWR, emitter RWR and EOIR value is identical to C1's, because every existing radar gets the legacy `sector` antenna (section 1.4).
- Comments explain what the code does and how.

## 1. Data model

### 1.1 Antenna as an attachment

`AttachmentType` gains `ANTENNA = "antenna"` (display name "Antenna"). `Attachment` gains `antenna: AntennaSettings | None`, which is set exactly when the type is ANTENNA. Antennas appear in the Insert window, the Object Browser, the attachment library, the clipboard and the `attachments` table, exactly as Radars and Sensors do. An Antenna does not detect anything by itself. Its `enabled` flag has no effect on detection; a radar's own `enabled` flag is emission control, as in C1.

### 1.2 `AntennaSettings`

In `fgcore/attachments/model.py`:

```python
MODEL_ISOTROPIC = "isotropic"
MODEL_SECTOR = "sector"            # legacy: today's flat beam with a hard edge
MODEL_GAUSSIAN = "gaussian"
MODEL_PARABOLIC = "parabolic"      # uniform circular aperture
MODEL_RECTANGULAR = "rectangular"  # uniform rectangular aperture (sinc)
MODEL_COSINE = "cosine"            # cosine-tapered rectangular aperture
MODEL_CSC2 = "csc2"                # cosecant-squared fan beam
MODEL_PHASED_ARRAY = "phased_array"
MODEL_DIPOLE = "dipole"            # vertical half-wave dipole
MODEL_HELIX = "helix"              # axial-mode helix
MODEL_FILE = "file"                # imported table

SCAN_FIXED = "fixed"
SCAN_ROTATING = "rotating"
SCAN_SECTOR = "sector_scan"
SCAN_TRACK = "track"

@dataclass
class AntennaSettings:
    model: str = MODEL_GAUSSIAN
    # Beam shape inputs. Which fields a model reads is listed in section 2.1;
    # the validator ignores fields the chosen model does not read.
    size_mode: str = "beamwidth"           # "beamwidth" or "physical" (Gaussian/parabolic/rectangular/cosine)
    peak_gain_dbi: float | None = None     # None = derived (section 2.1)
    beamwidth_az_deg: float = 3.0
    beamwidth_el_deg: float = 3.0
    diameter_m: float = 1.0                # parabolic, physical
    width_m: float = 1.0                   # rectangular/cosine, physical (azimuth axis)
    height_m: float = 1.0                  # rectangular/cosine, physical (elevation axis)
    efficiency: float = 0.6
    csc2_el_min_deg: float = 2.0           # el0: the main beam's elevation, where csc2 begins
    csc2_el_max_deg: float = 40.0
    array_n_az: int = 16
    array_n_el: int = 16
    array_spacing_wl: float = 0.5          # element spacing in wavelengths
    element_exponent: float = 1.5          # cos^n element pattern
    steer_limit_deg: float = 60.0
    helix_turns: int = 10
    helix_circumference_wl: float = 1.0
    helix_spacing_wl: float = 0.25
    floor_db: float = 40.0                 # sidelobe/back-lobe floor, dB below peak
    pattern: dict | None = None            # MODEL_FILE only, section 3.3
    # Legacy sector (MODEL_SECTOR only): today's facing/sector meaning, None = all-round.
    sector_facing_deg: float | None = None
    sector_width_deg: float | None = None
    # Pointing (every model except sector and dipole, which are not steered).
    scan: str = SCAN_FIXED
    az_deg: float = 0.0                    # fixed azimuth / rotating start / sector-scan centre
    el_deg: float = 0.0                    # boresight elevation for every scan mode except track
    scan_period_s: float = 10.0            # rotating: one revolution; sector scan: one full back-and-forth
    scan_clockwise: bool = True
    scan_width_deg: float = 90.0           # sector scan, full width
    target_ref: str = "sut"                # track: "sut" or "marker:<id>", C1's sensor rules
    frequency_mhz: float | None = None     # standalone Antenna attachment only (plot/summary); a radar uses its own RF frequency
```

**Azimuths** are compass bearings on ground and sea platforms and nose-relative on aircraft (C1's `_nose_relative`). Aircraft pitch and roll are ignored, because FlightCore has heading only.

**Frequency** for physical sizes and phased arrays comes from the radar's RF values (`frequency_mhz`). A standalone Antenna attachment has its own `frequency_mhz` field, used by its plot and summary. A linked radar always evaluates with its own frequency. When a physical-size model has no frequency (an abstract radar without RF), the form forces `size_mode = "beamwidth"` and says why. A phased array or helix needs a frequency only to convert its wavelength-based inputs into a summary; its pattern is defined in wavelengths, so it works without one.

### 1.3 Radar to antenna

`RadarSettings` changes:

```python
@dataclass
class RadarSettings:
    preset_id: str
    rf: dict | None = None
    antenna: AntennaSettings | None = None   # embedded antenna; None only while antenna_link is set
    antenna_link: str | None = None          # name of an ANTENNA attachment on the same owner
```

`facing_deg` and `sector_width_deg` move into the antenna (`sector_facing_deg`, `sector_width_deg`). Exactly one of `antenna` and `antenna_link` is set.

- **Antenna names are unique per owner** (per platform, and on the SUT). Insert and rename enforce this, suggesting "Antenna 2" and so on.
- **Rename** of an Antenna updates every radar on the same owner whose `antenna_link` names it, in the same database transaction.
- **Delete** of a linked Antenna asks first: "N radars use this antenna. Their antennas will become embedded copies." On confirmation, each linked radar gets an embedded copy, then the antenna is deleted.
- **Paste or library load** of a linked radar onto an owner with no antenna of that name embeds a copy of the source antenna when the source is available (clipboard), else the default antenna, and logs the substitution in the status bar.
- **Peak gain:** for every model except `sector`, the antenna supplies the gain toward the target. The radar's `rf["antenna_gain_dbi"]` stays in the dict (all-or-none RF stays intact), but the Transmitter page shows it read-only, set to the antenna's derived peak. Detection uses the antenna, not that field.

### 1.4 Migration (numbers unchanged)

Every radar without an antenna converts to an embedded `MODEL_SECTOR` antenna with `sector_facing_deg = facing_deg` and `sector_width_deg = sector_width_deg`. This applies to:

- **Database:** a one-time migration, in one transaction (BEGIN, commit, rollback on error; C1's pattern), rewriting each radar row's `settings_json`.
- **Scenario files:** `SCHEMA_VERSION` becomes 3. Version 1 and 2 files load through the existing converters, then the radar conversion above. Version 3 writes `antenna` / `antenna_link` and no flat facing/sector keys.
- **Library files:** `.fcatt.json` radars without an antenna convert on load.
- **`legacy_attachments`** (C1's flat-field converter) emits the sector antenna directly.

A `sector` antenna has full gain inside the sector and the "out of sector" gate outside it, ignores elevation, uses `rf["antenna_gain_dbi"]` as today, and leaves RWR exactly as today (section 2.4). So every number after migration equals C1's.

### 1.5 Validation

`antenna_field_errors(settings) -> dict[str, str]` is the single rule set, used by the scenario loader, the library loader and the form (C1's pattern). Every float must be finite. Ranges, inclusive:

| Field | Range |
|---|---|
| `peak_gain_dbi` | -10 to 60 |
| `beamwidth_az_deg`, `beamwidth_el_deg` | 0.1 to 180 |
| `diameter_m`, `width_m`, `height_m` | 0.01 to 100 |
| `efficiency` | 0.05 to 1.0 |
| `csc2_el_min_deg` | 0.5 to 30, and below `csc2_el_max_deg` |
| `csc2_el_max_deg` | 5 to 89 |
| `array_n_az`, `array_n_el` | 1 to 256 |
| `array_spacing_wl` | 0.1 to 2.0 |
| `element_exponent` | 0 to 4 |
| `steer_limit_deg` | 0 to 80 |
| `helix_turns` | 1 to 50 |
| `helix_circumference_wl` | 0.75 to 1.33 (the axial-mode range) |
| `helix_spacing_wl` | 0.1 to 0.5 |
| `floor_db` | 10 to 80 |
| `scan_period_s` | 0.5 to 600 |
| `scan_width_deg` | 1 to 359 |
| `el_deg` | -90 to 90 |
| `frequency_mhz` (standalone antenna) | `RF_FIELD_RANGES["frequency_mhz"]` |

`sector_*` keep C1's facing/sector rules. `pattern` is validated by the importer's rules (section 3.3) when loaded from any file.

## 2. Maths

New package `fgcore/antennas/`, plain Python with no Qt:

- `patterns.py`: `gain_dbi(settings, az_off_deg, el_off_deg, frequency_mhz) -> float`, `peak_gain_dbi(settings, frequency_mhz) -> float`, `beamwidths_deg(settings, frequency_mhz) -> tuple[float, float]`, `first_sidelobe_db(settings) -> float | None`, `grating_lobe_warning(settings) -> str | None`, `j1(x)`.
- `scan.py`: `beam_azimuth(settings, observer, t_s) -> float`, `swept(settings, observer, t_prev_s, t_now_s, half_bw_deg, target_az_deg) -> bool`.
- `pattern_files.py`: `read_msi(path) -> dict`, `read_csv(path) -> dict`, `PatternFileError`.

### 2.1 Gain toward a target

The offsets are the target's azimuth and elevation (C1's `target_az_el_range`) minus the beam's boresight: Δaz wrapped to ±180°, and Δel. **Round-beam models** use the off-boresight angle θ from the dot product of the two unit vectors (C1's `_unit_vector`). **Each-axis models** apply their 1-D formula separately in azimuth and elevation and add the two in dB. Every model returns at least peak − `floor_db`. In the table, D is the diameter, L the aperture length along an axis, λ the wavelength and η the efficiency.

| Model | Relative pattern (power) | Peak gain | -3 dB beamwidth / first sidelobe |
|---|---|---|---|
| Isotropic | 1 | 0 dBi | none |
| Gaussian (elliptical) | −12.04·[(Δaz/θaz)² + (Δel/θel)²] dB | `peak_gain_dbi`, or 10·log₁₀(26 000/(θaz·θel)) when None | θaz, θel entered; or from a physical size via the parabolic/rectangular formulas / none, the floor applies |
| Parabolic (uniform circular aperture), round | [2·J₁(u)/u]², u = (πD/λ)·sin θ, value 1 at u = 0 | η·(πD/λ)² | 58.9·λ/D ° / −17.6 dB |
| Rectangular (uniform), each axis | sinc²(X), X = (πL/λ)·sin θ | η·4π·W·H/λ² | 50.8·λ/L ° / −13.3 dB |
| Cosine-tapered, each axis | [cos X / (1 − (2X/π)²)]², X as above; at X = ±π/2 use the limit (π/4)² | 0.81·η·4π·W·H/λ² | 68.1·λ/L ° / −23.0 dB |
| Cosecant² | azimuth: Gaussian with θaz. Elevation: below el₀, Gaussian roll-off with θel about el₀; from el₀ to el_max, 20·log₁₀(sin el₀ / sin el) dB; above el_max, the floor | `peak_gain_dbi`, or the Gaussian rule | θaz entered / none |
| Phased array, each axis | [sin(Nψ/2) / (N·sin(ψ/2))]², ψ = 2π·d·(sin θ − sin θ_s), times the element pattern cosⁿθ | 10·log₁₀(4π·N_az·N_el·d²·η), plus 10·log₁₀(cosⁿθ_s) scan loss | from N and d / about −13.3 dB (uniform) |
| Half-wave dipole (vertical) | 1.64·[cos(π/2·cos ψ)/sin ψ]², ψ = 90° − el (absolute elevation; not steered) | 2.15 dBi | 78° in elevation, omnidirectional in azimuth |
| Helix (axial mode), round | cos^q θ, q = ln 0.5 / ln cos(HPBW/2), HPBW = 52/(C·√(N·S)) ° | 10·log₁₀(15·N·C²·S) | HPBW / none |
| File, MSI | G₀ − [A_h(Δaz) + A_v(Δel)], linear interpolation in each cut | file `GAIN` (dBd + 2.15) | from the cuts |
| File, CSV | bilinear interpolation over the az × el grid; an azimuth-only file has no elevation dependence | the grid maximum | from the grid |
| Sector (legacy) | full gain inside the sector, the "out of sector" gate outside it, elevation ignored | `rf["antenna_gain_dbi"]` (abstract radars: the calibrated peak) | none |

**J₁** is our own implementation of Abramowitz and Stegun 9.4.4 (|x| ≤ 3) and 9.4.6 (|x| > 3), checked to 1e-7 against tabulated values.

**Phased array steering.** The array face points where the antenna's pointing says (fixed, rotating, sector scan, or track, which turns the face). The beam steers electronically within `steer_limit_deg` of the face normal in each axis. With `scan = SCAN_TRACK`, the beam steers to the target. Otherwise it stays broadside, and steering is clamped at the limit. **Grating lobes** appear naturally from the formula. `grating_lobe_warning` warns when d > 1/(1 + |sin θ_s,max|).

### 2.2 Radar detection

`radar_detects` changes only in how it gets gain:

- **Sector antenna:** exactly C1's code path (sector gate, `rf["antenna_gain_dbi"]`).
- **Any other model:**
  - **Real-RF radar:** the received power uses 2·G(θ) in place of 2·`antenna_gain_dbi`, because the same antenna transmits and receives. `compute_detection_probability_from_rf` receives G(θ) as its gain argument.
  - **Abstract radar:** the target RCS is multiplied by 10^(2·(G(θ) − G₀)/10) before the unchanged `compute_detection_probability`. Abstract presets are calibrated at beam peak.
  - **No sector gate.** Sidelobe detection at close range is possible, as on a real radar.

`AttachmentResult` gains `gain_rel_db: float | None` (gain toward the target minus peak) and `main_lobe: bool | None` (within −3 dB). Both are None for sensors and sector antennas. `AttachmentReadout` gains the same two fields plus `painted_age_s: float | None` for scanning antennas.

### 2.3 Per-sweep scanning

**Beam azimuth** at scenario time t (seconds, the same clock spinning sensors use):

- Rotating: az₀ ± 360·t/T, + for clockwise.
- Sector scan, centre c, half-width w = width/2, phase p = (t mod T)/T: offset = −w + 4w·p for p ≤ 0.5, and 3w − 4w·p for p > 0.5. Azimuth = c + offset.

**Painted test** (`swept`), run once per tick per scanning radar per target:

- Rotating: if t_now − t_prev ≥ T, painted. Otherwise, the swept arc runs from beam_azimuth(t_prev) to beam_azimuth(t_now) in the rotation direction, widened by half the azimuth beamwidth on each side. Painted if the target bearing is inside it, handling the wrap at 0/360°.
- Sector scan: the swept offset range is [min, max] of the offset over the interval, including any turning points (p = 0, 0.5) inside it, widened by the half-beamwidth. Painted if the target's offset from c is inside it. A gap of T or more always paints, if the target is within the scan width plus half the beamwidth.

**State:** MainWindow keeps, per (radar attachment id, target), the last tick time and the held result (`AttachmentResult` plus paint time).

- **On paint:** evaluate detection with the beam azimuth set to the target bearing, at the antenna's `el_deg`. This is the sweep's closest approach. Store the result.
- **Between paints:** report the held result, with `painted_age_s` = now − paint time.
- **Expiry:** after 2T + 2 s with no paint, report Pd 0.0 with the new reason `REASON_NOT_PAINTED = "not painted"`, for example a target outside a sector scan.
- **Frozen time** (t_now = t_prev): no sweep; hold.
- **Backwards jump** (t_now < t_prev, a scenario reset): clear that radar's state; the next tick is treated as a gap of a full period.
- **First tick** after a scenario starts or a radar is added: treated as a gap of a full period.

**Fixed and Track** pointing are evaluated on every tick, as today.

**Clock-less consumers** (Coverage FoM, Chains, the Performance page's Pd-versus-range curve, the map's range rings) use the scan envelope: the beam's azimuth is on the point, at the antenna's `el_deg`. For Track antennas, the beam is on the point.

### 2.4 RWR

- **Intercept range scaling:** a radar with a non-sector antenna is heard within R₀·10^((G_tx(toward receiver) − G₀)/20). R₀ is the preset's `intercept_range_km`, and G_tx is evaluated with the beam's current position. The airborne 8-octant path (`check_rwr_detection`) receives a `dataclasses.replace` copy of the preset with the scaled `intercept_range_km`. The ground and sea path compares against the scaled value.
- **Scanning radars:** a main-beam paint of the receiver (section 2.3's `swept` test, with the receiver as target) makes it heard at the full R₀. The contact is held for T + 1 s. Between paints, the sidelobe range at the beam's current position still applies.
- **Scope:** this applies to the SUT RWR hearing platform radars, and to platform RWRs hearing the SUT's radars.
- **Sector antennas:** RWR exactly as in C1.
- **Receiving side** (the SUT's 8-octant array, platform sectors): unchanged until C3.

## 3. UI, files, library

### 3.1 `AntennaForm`

New `AntennaForm(QObject)` in `fgcore/gui/widgets/attachment_forms.py`, built like `RadarForm` (groups, `settings()`, `validation_errors()`, `changed`). Groups:

- **model:** a dropdown of the 11 models and that model's own fields only, plus `floor_db`, plus "Import pattern…" for File.
- **derived:** a read-only summary line, e.g. "Peak 34.2 dBi · beamwidth 2.1° az × 2.1° el · first sidelobe −17.6 dB", and the grating-lobe warning.
- **pointing:** scan mode and its fields. Track target uses C1's sensor target list and re-aim rules (`_remap_sensor_targets`, `_aim_sut_sensor_at_first_platform`, extended to antennas).
- **sector:** the legacy facing/width fields, shown only for `sector`.

New `PatternPlot(QWidget)` (QPainter, like `PdRangeGraph`) draws two polar cuts through boresight, azimuth and elevation, in dB relative to peak from 0 to −`floor_db`, with the −3 dB beamwidth marked. In a radar window it also marks the current gain toward the SUT.

### 3.2 Properties windows

- **Antenna attachment:** pages Basic (name, enabled, frequency), Model, Pointing, Pattern (the plot and the derived line).
- **Radar:** the existing Antenna page gets a source choice: **Embedded** (the full `AntennaForm` plus its plot) or **Linked to <antenna name>** (the linked antenna's summary and plot, read-only, plus "Open antenna…"). The Transmitter page shows "Antenna gain" read-only for non-sector antennas. The Performance page uses the peak gain.
- Apply in an open window refreshes from the store first (C1's `refresh_from_store`), so an external rename of a linked antenna is not overwritten.

### 3.3 Pattern import

"Import pattern…" (File model) reads:

- **MSI Planet** (`.msi`, `.pln`): header lines `KEY value` (at least `GAIN`, in dBd unless followed by `dBi`; `NAME` and `FREQUENCY` optional, shown in the summary), then `HORIZONTAL 360` and `VERTICAL 360` blocks of exactly 360 lines `angle attenuation_db` (angles 0 to 359, attenuation ≥ 0 below peak). Vertical angles count from the horizon, increasing downward (90 = straight down), so elevation = −angle for 0 to 90 and 360 − angle for 270 to 359.
- **CSV:** a header line, then rows `az_deg,el_deg,gain_dbi` forming a complete regular grid, or `az_deg,gain_dbi` (azimuth-only). Azimuth −180 to 360, elevation −90 to 90.

Both readers reject, with the line number in the message: non-numeric values, NaN or infinity, angles out of range, a missing or short 360-line block, duplicate angles, an incomplete or irregular grid, more than 100 000 points, and a file over 1 MiB. Readers raise only `PatternFileError`. The stored `pattern` dict holds `{"format": "msi"|"csv", "name": str, "peak_dbi": float, ...cuts or grid...}` inside the antenna, so the source file isn't needed later.

### 3.4 Insert, Object Browser, library, clipboard

- **Insert window:** Antenna joins Radar and Sensor with Insert Default, Define Properties and From File (the library).
- **Insert Default antenna:** parabolic, physical, D = 1.0 m, η = 0.6, fixed at azimuth 0 / elevation 0, frequency 9500 MHz.
- **Insert Default radar:** an embedded Gaussian antenna, 3° × 3°, rotating, T = 10 s, clockwise, elevation 0. Migrated radars keep `sector`.
- **Object Browser:** antennas under their platform with their own icon. A linked radar's row shows "→ <antenna name>".
- **Library:** antennas save and load as `.fcatt.json` through C1's library code, including its 1 MiB cap and `LibraryFileError`.
- **Clipboard:** copy and paste antennas. Pasting a linked radar follows section 1.3.

### 3.5 Map

- **Beam wedge:** each non-sector radar draws its −3 dB azimuth beamwidth as a wedge at its current boresight, with length equal to its peak-gain range against the default target RCS (the same range the range rings use).
- **Scanning radars:** they also draw their scan coverage faintly (a full circle for rotating, the sector for sector scan) and the beam as a bright sweep line, updated at 1 Hz.
- **Track radars:** the wedge points at the target.
- **Sector antennas** draw exactly C1's wedge.
- **Toggle:** View → Show Sensor Coverage covers all of these. `isfinite` guards, as in C1.

### 3.6 Results table

A radar's child row gains "Gain to target" (e.g. "−2.4 dB, main lobe" or "−31.0 dB, sidelobe"; blank for sector antennas) and, for scanning antennas, "painted N s ago". Combined platform rows are unchanged.

## 4. Out of scope

- 3D beam cones in FlightGear.
- Polarization.
- Multibeam beam tables and beam selection.
- Receiving-antenna patterns for RWRs (the SUT's 8-octant model stays).
- Transmitters and Receivers using antennas: **C3**.
- Aircraft pitch and roll in pointing.
- Antenna position offsets: the platform's mast height stays the antenna height.
- STK's other pattern models (ITU-R reference patterns, GPS, optical, horns, bicone).

## 5. Testing

Verify scripts go in the scratchpad (copy to the repo root, run, delete; each prints `ALL_CHECKS_PASSED`). The smoke test is in the repo.

**Formulas (`patterns.py`):**
- Each model's peak at boresight equals `peak_gain_dbi`.
- Gain at half the stated beamwidth is −3.0 dB ±0.05 for Gaussian, parabolic, rectangular and cosine.
- First sidelobes: parabolic −17.6, rectangular −13.3, cosine −23.0 dB (±0.1).
- The cosine X = π/2 limit is finite and continuous.
- The floor holds far off axis.
- J₁ matches tabulated values (x = 0.5, 1, 2, 3, 3.8317, 5, 10) to 1e-7.
- Dipole 2.15 dBi at the horizon, floor at the zenith.
- Phased-array scan loss at θ_s = 45° equals 10·log₁₀(cos^1.5 45°); a grating lobe appears at d = 1.0 λ when steered, and the warning fires.
- Helix peak and HPBW from the Kraus formulas.
- csc² gain follows 20·log₁₀(sin el₀ / sin el) between the limits.

**Scanning (`scan.py`):**
- A rotating sweep across the 0/360° wrap paints, and does not paint when the target is outside the arc.
- Counter-clockwise rotation.
- A sector scan with a turning point inside the tick.
- A gap ≥ T paints.
- Frozen time holds.
- A backwards jump clears.
- Expiry at 2T + 2 s gives "not painted".

**RWR:**
- Main lobe heard at R₀.
- A −30 dB sidelobe heard within R₀/31.6 and not beyond.
- A sweep paint is heard at R₀ and held T + 1 s, then drops.
- A sector antenna is unchanged.

**Data model and linking:**
- Validator rejects each bad field, including NaN.
- `to_dict`/`from_dict` round trip.
- Antenna names are unique per owner.
- Rename updates links.
- Delete embeds copies.
- Paste of a linked radar onto another platform.
- Scenario v3 round trip; v1 and v2 files load into sector antennas.
- Database migration is transactional (a forced failure rolls back).

**Pattern import:**
- A good MSI file with a dBd gain gives a peak +2.15 dBi.
- Vertical angle conversion (90 = down).
- A good CSV grid and an azimuth-only CSV.
- Each rejection case gives `PatternFileError` with a line number.

**Regression (the key check):** C1's baseline-capture script reruns after migration. Every Detection %, Signal dBm, SUT RWR, emitter RWR and EOIR value is identical to the C1 baseline.

**GUI (offscreen, temporary database):**
- Insert an antenna; link a radar to it; the radar's Antenna page shows the linked summary.
- The pattern plot renders.
- The map draws a beam wedge and a sweep line for a rotating radar.
- The results table shows "Gain to target" and "painted N s ago".

## 6. Live check

A live checklist for FlightGear (written with the plan): a rotating platform radar paints the SUT every T seconds (Detection % refreshes per sweep, SUT RWR steady); a narrow fixed beam stops detecting when the SUT flies out of it; a sector-scan radar reports "not painted" outside its sector.
