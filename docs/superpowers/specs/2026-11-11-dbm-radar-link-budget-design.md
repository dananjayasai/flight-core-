# dBm Radar Link-Budget Modeling — Design Spec

**Status:** Draft, pending user review.

**Where this fits:** sub-project **2 of 4** in a larger initiative (user-approved order): (1) custom DTED/3D terrain for Karnataka [spiked separately, not in this spec], **(2) this spec**, (3) PDW export for Jaitra RF Studio / Keysight N5193A UXG hardware-in-the-loop streaming, (4) custom 3D aircraft/emitter models. Only (2) is designed here.

**User's own words (verbatim, across several messages):** "main thing the radar emitting for both static and airborne have its own radar with its own settings check on that" / "i think we shld do like radar emitting how much Dbm everything chekc on this" / "This needs more RCS presets/detail too" (both more aircraft-type presets and finer aspect curves) / "and more radar setting would actually help".

## 1. Why this exists

FlightCore's existing detection engine (`fgcore/los/detection.py`) is physically correct but deliberately abstract: each `RadarPreset` is specified the way a spec sheet reads ("detects a 1 m² target at X km"), which `radar_equation_constant` inverts into one opaque constant `K`. This was the right call when the engine shipped (see that module's own docstring) - it avoided asking for raw RF parameters nobody had grounded numbers for. It also means:
- every emitter of a given preset is RF-identical (no per-instance radar),
- there is no real transmitted/received power number anywhere a user can see, and
- there's no way to eventually drive a real PDW stream (sub-project 3) from this, since a PDW needs a real amplitude field, not an abstract probability.

This spec adds a **second, opt-in computation path**: real per-emitter RF parameters (transmit power, antenna gain, frequency, pulse width, PRI, receiver bandwidth, noise figure, system losses) feeding the **standard monostatic radar range equation** to produce a genuine received-power number in dBm, which is then converted to SNR and handed to the **existing, unchanged** `detection_probability_from_snr`. Nothing about that core formula changes - this spec only changes how SNR is produced for emitters that opt in.

## 2. Scope boundary with sub-project 1 (terrain) and 3 (PDW/UXG)

Out of scope here: any terrain/3D work, any PDW encoding, any Jaitra RF Studio integration. This spec is purely: real RF parameters in, a real dBm number and an SNR out, feeding the existing Pd math. Sub-project 3's later spec will consume the new `pulse_width_us`/`pri_us`/`frequency_mhz`/`transmit_power_dbm` fields this spec adds - they're deliberately named and scoped so they translate directly into `uxgapp.pdw.PDW.freq`/`width`/a future amplitude field without renaming anything later, but no PDW code is written in this sub-project.

## 3. Backward compatibility - the central design constraint

`fgcore/los/detection.py` has existing certification documentation (`certification/code_walkthrough/detection.md`) and a verified, from-first-principles derivation. **No existing scenario's detection behavior may change.** The mechanism:

- Every new field below is `None` by default on both `MapMarker` (per-instance) and is **not** retrofitted onto the 3 existing `RadarPreset` entries' fallback behavviour - the `radar_k`/reference-spec path stays byte-for-byte what it is today, used whenever an emitter's new RF fields are `None` (exactly the `facing_deg`/`sector_width_deg` "`None` = old behavior" pattern already shipped twice this project).
- The 3 built-in presets *do* gain real, sensible default RF values (so picking one from the dropdown fills in a working starting point - see §5), but those defaults are **only ever read when a new emitter is placed** (the Add Emitter dialog pre-fills from them into the per-marker fields, same as `facing_deg`'s `0.0`/`360.0` dialog defaults). A scenario saved before this feature shipped has `None` in every new field and keeps using the old `radar_k` path exactly as before - this is not a hypothetical, it's the same guarantee the facing/sector plan's final review independently verified for its own fields.
- The real-RF path's resulting detection range for a newly-placed emitter will **not** exactly match the old preset's abstract reference range (see §5.3's honest accounting of why) - this is an accepted, visible consequence of asking for genuinely grounded physics instead of an abstract spec-sheet number, not a bug.

## 4. New data model

### 4.1 `MapMarker` new fields (`fgcore/mapping/models.py`)

All emitter kinds (Static, Marine, Ship, **and Airborne** - unlike `facing_deg`/`sector_width_deg`, which excluded Airborne, radar RF parameters apply to every kind per the user's explicit "both static and airborne" ask). All `float | None = None`:

| Field | Meaning | PDW-reuse note (sub-project 3) |
|---|---|---|
| `transmit_power_dbm` | Peak transmit power, dBm | feeds a future amplitude field |
| `antenna_gain_dbi` | Antenna gain, dBi (assumed equal Tx/Rx, monostatic) | - |
| `frequency_mhz` | Carrier frequency, MHz | direct match to `PDW.freq` (Hz, needs ×1e6) |
| `pulse_width_us` | Pulse width, µs | direct match to `PDW.width` (s, needs ×1e-6) |
| `pri_us` | Pulse repetition interval, µs | drives future `PDW.start` spacing |
| `receiver_bandwidth_mhz` | Receiver (matched-filter) bandwidth, MHz | feeds noise-floor calc |
| `noise_figure_db` | Receiver noise figure, dB | feeds noise-floor calc |
| `system_losses_db` | Lumped non-free-space losses (feeder, atmospheric, etc.), dB | feeds link budget |

Eight fields, all optional, all independently editable per instance once a value's been set (matching the user's explicit "each placed emitter gets its own editable Pt/frequency/antenna gain" + the follow-up "more radar setting would actually help").

### 4.2 `RadarPreset` new fields (`fgcore/los/radar_presets.py`)

Same eight fields added to the dataclass, given real default values for the 3 existing presets (derivation and final numbers in §5). These are **defaults for the Add Emitter dialog to pre-fill**, not a new code path on `RadarPreset` itself - `detection.py` never reads them directly; only the dialog does, writing them into the new `MapMarker` fields at placement time.

### 4.3 `RcsPreset` expansion (`fgcore/los/rcs_presets.py`)

Both requested directions:
- **4 new aircraft-type presets** alongside the existing 3 (Small fighter / Large aircraft / Low-observable): **Bomber/Transport**, **Helicopter**, **UAV/Drone (small)**, **Cruise missile**. Concrete curves in §6.
- **Finer aspect resolution on all 7 presets**: 13 points (0° to 180° in 15° steps) instead of 7 (30° steps), refining (not changing) the existing anchor values for the original 3.

## 5. The new math (`fgcore/los/detection.py`)

### 5.1 New functions (additions only - nothing existing is modified)

```python
_C_M_PER_S = 2.99792458e8  # speed of light

def wavelength_m(frequency_mhz: float) -> float:
    return _C_M_PER_S / (frequency_mhz * 1e6)

def received_power_dbm(
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    range_km: float, rcs_m2: float, system_losses_db: float,
) -> float:
    """Standard monostatic radar range equation, in dB form:
    Pr[dBm] = Pt + 2G + 20*log10(lambda) + 10*log10(sigma)
              - 30*log10(4*pi) - 40*log10(R[m]) - L
    Monostatic assumption (one antenna, Gt=Gr=G) matches this project's
    existing emitters (no separate bistatic receiver modeled anywhere
    else in this codebase). range_km floored the same way
    compute_detection_probability already floors it (1m), for the same
    reason (a same-tick zero-range read must not raise)."""
    range_m = max(range_km * 1000.0, 1.0)
    lam = wavelength_m(frequency_mhz)
    return (
        transmit_power_dbm + 2 * antenna_gain_dbi + 20 * math.log10(lam)
        + 10 * math.log10(rcs_m2) - 30 * math.log10(4 * math.pi)
        - 40 * math.log10(range_m) - system_losses_db
    )

def receiver_noise_floor_dbm(receiver_bandwidth_mhz: float, noise_figure_db: float) -> float:
    """Pn = -174 dBm/Hz (thermal noise floor at 290K) + 10*log10(B_Hz) + NF."""
    return -174.0 + 10 * math.log10(receiver_bandwidth_mhz * 1e6) + noise_figure_db

def snr_linear_from_dbm(received_power_dbm_val: float, noise_floor_dbm: float) -> float:
    """SNR in dB is just the subtraction; converted to the LINEAR ratio
    detection_probability_from_snr already requires."""
    return 10.0 ** ((received_power_dbm_val - noise_floor_dbm) / 10.0)

def compute_detection_probability_from_rf(
    range_km: float, rcs_m2: float, pfa: float,
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    receiver_bandwidth_mhz: float, noise_figure_db: float, system_losses_db: float,
) -> tuple[float, float]:
    """The real-RF sibling of compute_detection_probability. Returns
    (detection_probability, received_power_dbm) - the second value is
    what the new Emitters-tab 'Signal (dBm)' column shows; the first
    goes through detection_probability_from_snr UNCHANGED, same as the
    existing K-based path."""
    pr = received_power_dbm(transmit_power_dbm, antenna_gain_dbi, frequency_mhz, range_km, rcs_m2, system_losses_db)
    pn = receiver_noise_floor_dbm(receiver_bandwidth_mhz, noise_figure_db)
    snr = snr_linear_from_dbm(pr, pn)
    return detection_probability_from_snr(snr, pfa), pr
```

### 5.2 Caller-side branch (`main_window.py`'s `_compute_sut_detection_probability`)

```python
if marker.transmit_power_dbm is not None:  # ... and the other 7 fields, all-or-nothing
    pd, signal_dbm = compute_detection_probability_from_rf(range_km, rcs_m2, pfa, marker.transmit_power_dbm, ...)
    self._signal_dbm_by_marker_id[marker.id] = signal_dbm
else:
    pd = compute_detection_probability(range_km, rcs_m2, radar_k, pfa)  # unchanged existing path
    self._signal_dbm_by_marker_id.pop(marker.id, None)
```

"All-or-nothing" because a partially-filled set of RF fields (e.g. transmit power set but frequency still `None`) can't produce a real number - the Add Emitter dialog only ever writes all 8 together (from a preset) or none, so this is reachable only via a hand-edited scenario file; `scenario.py`'s validator (same pattern as the facing/sector plan's Task 5) will require all-8-or-none.

### 5.3 Honest accounting: why the real-RF defaults don't reproduce the old abstract ranges exactly

Derived below for each of the 3 presets, using σ=1 m² (matching `reference_rcs_m2`), 50% Pd at the preset's own `pfa` (matching the existing reference-point convention), `system_losses_db=0` for this baseline check:

Required linear SNR for 50% Pd at pfa=1e-6: `required_snr_for_pd(0.5, 1e-6)` = 18.93 (12.77 dB) - this module's own existing function, unchanged.

| Preset | Pt | G | f | τ (pulse width) → B≈1/τ | NF | Resulting Pn | Resulting range @ 1m² | Existing abstract spec |
|---|---|---|---|---|---|---|---|---|
| Long-range search | 1 MW (90 dBm) | 35 dBi | 1.3 GHz | 2.0 µs → 0.5 MHz | 4 dB | −113.0 dBm | **≈231 km** | 400 km |
| Fire-control | 100 kW (80 dBm) | 38 dBi | 9.5 GHz | 1.0 µs → 1 MHz | 4 dB | −110.0 dBm | **≈57 km** | 150 km |
| Short-range acquisition | 20 kW (73 dBm) | 32 dBi | 9.0 GHz | 0.5 µs → 2 MHz | 4 dB | −107.0 dBm | **≈16.5 km** | 50 km |

The realistic single-pulse range is consistently shorter than the existing abstract spec (by roughly 1.7-3x) for all three presets, in the same relative order (search > fire-control > acquisition preserved). **Why**: `detection.py`'s own docstring already states "Multi-pulse integration is explicitly out of scope - this formula is specifically the single-pulse (single-look) case." Real radar spec sheets' quoted detection ranges almost always assume many-pulse coherent/non-coherent integration (which gains back exactly this kind of factor) - the existing abstract presets were never claiming to be single-pulse-achievable numbers in the first place, they were just "what a spec sheet says." The new real-RF defaults are honest about being single-pulse, so they come out shorter. This is flagged here explicitly (the same way this project's CEMILAC walkthrough already flagged the EOIR N50 constant disagreement) rather than silently fudging Pt/G upward to paper over it.

PRI chosen per preset to keep the unambiguous range comfortably past the realistic detection range above (round-trip time at range R is `2R/c`): search 1500 µs (unambiguous ≈225 km), fire-control 500 µs (≈75 km), acquisition 250 µs (≈37.5 km).

## 6. New RCS presets (concrete curves, 15° steps, `aspect_curve` sorted 0-180)

Orders of magnitude only - these are illustrative presets, same as the existing 3 (not citations to a specific real airframe):

- **Bomber/Transport**: 0°:90, 15°:100, 30°:120, 45°:150, 60°:180, 75°:230, 90°:280, 105°:230, 120°:170, 135°:150, 150°:130, 165°:115, 180°:100 (m²)
- **Helicopter**: 0°:3, 15°:3.5, 30°:4, 45°:5, 60°:6, 75°:9, 90°:12, 105°:9, 120°:6, 135°:5, 150°:4, 165°:3.5, 180°:3 (m²) - rotor-flash transients are a known, real, much larger effect that this simple static curve does not model; flagged as a deferred limitation, same treatment as the EOIR N50 disagreement.
- **UAV/Drone (small)**: 0°:0.3, 15°:0.33, 30°:0.4, 45°:0.55, 60°:0.8, 75°:1.1, 90°:1.5, 105°:1.1, 120°:0.7, 135°:0.55, 150°:0.5, 165°:0.4, 180°:0.35 (m²)
- **Cruise missile (low-RCS)**: 0°:0.05, 15°:0.06, 30°:0.07, 45°:0.1, 60°:0.15, 75°:0.25, 90°:0.4, 105°:0.12, 120°:0.1, 135°:0.09, 150°:0.08, 165°:0.07, 180°:0.06 (m²)

Existing 3 presets keep their 7 anchor values unchanged, refined to 13 points by linear interpolation at the 6 new 15°-step points (a pure resolution increase, not a value change - `rcs_at_aspect`'s own interpolation already proves this is a no-op for anything exactly at an old anchor point).

## 7. UI changes

- **Add Emitter dialog**: 8 new numeric fields (grouped under a new "Radar parameters" section), shown for every emitter kind (unlike facing/sector's Static/Marine/Ship-only scope), pre-filled from the chosen Radar preset's new defaults, editable before placing.
- **Emitters tab**: new **Signal (dBm)** column next to Detection % - shows the real number when the RF path is active, "--" when an emitter is still on the legacy `radar_k` path (`None` fields) or out of LOS, consistent with every other "--"-means-not-applicable column already in this tab.
- RCS preset dropdown (wherever it's already offered - SUT RCS preset in the Flight tab, and anywhere per-emitter RCS is picked) gains the 4 new entries automatically (it's a dict keyed by name - no special-casing needed, same as how the facing/sector plan's emitter-kind dropdowns already "just work" from existing dict iteration).

## 8. Persistence

Same migration pattern as `facing_deg`/`sector_width_deg`: `_migrate` in `fgcore/flightlog/database.py` gains 8 more nullable `ALTER TABLE ... ADD COLUMN` statements; `scenario.py`'s `_validate_emitter` gains all-8-or-none validation (§5.2) plus range sanity checks (e.g. `frequency_mhz > 0`, `pulse_width_us > 0`, `pri_us > pulse_width_us` - a pulse can't be longer than its own repetition interval).

## 9. Out of scope for this sub-project

- Any PDW encoding or Jaitra RF Studio wire format (sub-project 3).
- Multi-pulse integration gain (would change `detection_probability_from_snr`'s own formula - out of scope, flagged honestly in §5.3 instead of worked around).
- Rotor-flash / fluctuating-RCS time dynamics for the new Helicopter preset (flagged in §6).
- Bistatic radar (separate Tx/Rx antennas) - every emitter in this codebase is monostatic today; no plan changes that.
- Terrain/3D (sub-project 1) and custom 3D models (sub-project 4).
