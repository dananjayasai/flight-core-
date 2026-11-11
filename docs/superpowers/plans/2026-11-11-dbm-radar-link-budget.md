# dBm Radar Link-Budget Modeling Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a second, opt-in, physically-grounded computation path to the detection engine: real per-emitter RF parameters (transmit power, antenna gain, frequency, pulse width, PRI, receiver bandwidth, noise figure, system losses) feed the standard monostatic radar range equation, producing a real received-power number in dBm that converts to SNR and drives the existing, unchanged `detection_probability_from_snr`.

**Architecture:** Every new field is `None` by default on `MapMarker` and only ever gets a real value via the Add Emitter dialog pre-filling from an expanded `RadarPreset`. The existing `radar_k`-based path (`compute_detection_probability`) is untouched; a new sibling function (`compute_detection_probability_from_rf`) is added alongside it, and the one caller in `main_window.py` branches between them based on whether the marker's new fields are set. This project has no automated test framework - verification happens via throwaway scripts (written, run, deleted), same convention as every prior plan this session.

**Tech Stack:** Python 3, PySide6, SQLite (`sqlite3` stdlib).

**Spec:** `docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md`

## Global Constraints

- Every new field defaults to `None`; `None` means "use today's existing behavior exactly" - no existing scenario's detection numbers may change.
- The new real-RF path is **all-or-nothing**: a marker/preset either has all 8 new fields set, or none - a partially-filled set is invalid (see Task 6's validation).
- `fgcore/los/detection.py`'s existing functions (`detection_probability_from_snr`, `required_snr_for_pd`, `radar_equation_constant`, `compute_detection_probability`) are **additions-only** - do not modify their bodies.
- Reuse the exact migration/validation/dialog patterns already shipped for `facing_deg`/`sector_width_deg` (same project, same files, same conventions) rather than inventing new ones.
- This project's own `certification/code_walkthrough/detection.md` documents the existing math - do not contradict it; this plan's new functions are new, separately-documented additions.

---

### Task 1: Data model, persistence, and core math

**Files:**
- Modify: `fgcore/mapping/models.py` (MapMarker dataclass, currently ends at line 86-87 with `facing_deg`/`sector_width_deg`/`id`)
- Modify: `fgcore/los/detection.py` (currently 88 lines, ends with `compute_detection_probability`)
- Modify: `fgcore/flightlog/database.py` (`_migrate` at line ~161-217, `insert_marker` at line ~360-385, `list_markers` at line ~440-446)
- Modify: `fgcore/mapping/marker_store.py` (`load_all` at line ~35-53, `add` at line ~55-64)

**Interfaces:**
- Produces: `MapMarker.transmit_power_dbm/antenna_gain_dbi/frequency_mhz/pulse_width_us/pri_us/receiver_bandwidth_mhz/noise_figure_db/system_losses_db` (all `float | None = None`), `fgcore.los.detection.wavelength_m(frequency_mhz: float) -> float`, `received_power_dbm(transmit_power_dbm, antenna_gain_dbi, frequency_mhz, range_km, rcs_m2, system_losses_db) -> float`, `receiver_noise_floor_dbm(receiver_bandwidth_mhz, noise_figure_db) -> float`, `snr_linear_from_dbm(received_power_dbm_val, noise_floor_dbm) -> float`, `compute_detection_probability_from_rf(range_km, rcs_m2, pfa, transmit_power_dbm, antenna_gain_dbi, frequency_mhz, receiver_bandwidth_mhz, noise_figure_db, system_losses_db) -> tuple[float, float]`, `MarkerStore.add`/`load_all` threading all 8 new fields.
- Consumes: nothing new from other tasks (foundational task).

- [ ] **Step 1: Add the 8 new fields to `MapMarker`**

In `fgcore/mapping/models.py`, insert immediately before the final `id: int | None = None` line:

```python
    transmit_power_dbm: float | None = None
    """Peak transmit power in dBm - part of the real-RF link-budget path
    (fgcore.los.detection.compute_detection_probability_from_rf). None
    means "use the legacy radar_k/reference-spec path instead" (today's
    existing behavior, unchanged) - see docs/superpowers/specs/2026-11-11-
    dbm-radar-link-budget-design.md. All emitter kinds, including
    Airborne (unlike facing_deg/sector_width_deg, which exclude
    Airborne) - a real radar has real RF parameters regardless of
    platform."""
    antenna_gain_dbi: float | None = None
    """Antenna gain in dBi, assumed equal for transmit and receive
    (monostatic - every emitter in this codebase is monostatic today) -
    same None convention as transmit_power_dbm above."""
    frequency_mhz: float | None = None
    """Carrier frequency in MHz - same None convention as
    transmit_power_dbm above."""
    pulse_width_us: float | None = None
    """Pulse width in microseconds - same None convention."""
    pri_us: float | None = None
    """Pulse repetition interval in microseconds - same None
    convention."""
    receiver_bandwidth_mhz: float | None = None
    """Receiver (matched-filter) bandwidth in MHz, used to derive the
    thermal noise floor - same None convention."""
    noise_figure_db: float | None = None
    """Receiver noise figure in dB, used to derive the thermal noise
    floor - same None convention."""
    system_losses_db: float | None = None
    """Lumped non-free-space losses (feeder, atmospheric, etc.) in dB -
    same None convention."""
```

- [ ] **Step 2: Add the new math functions to `detection.py`**

Append to the end of `fgcore/los/detection.py` (after the existing `compute_detection_probability`):

```python


# --------------------------------------------------------------------------
# Real-RF link-budget path (opt-in - see docs/superpowers/specs/2026-11-11-
# dbm-radar-link-budget-design.md). Every function above this point is
# unchanged and still used by any emitter whose new MapMarker RF fields are
# None. These functions are the real-physics sibling, used only when all 8
# fields are set.

_C_M_PER_S = 2.99792458e8  # speed of light


def wavelength_m(frequency_mhz: float) -> float:
    """Carrier wavelength from frequency in MHz."""
    return _C_M_PER_S / (frequency_mhz * 1e6)


def received_power_dbm(
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    range_km: float, rcs_m2: float, system_losses_db: float,
) -> float:
    """Standard monostatic radar range equation, in dB form:
    Pr[dBm] = Pt + 2G + 20*log10(lambda) + 10*log10(sigma)
              - 30*log10(4*pi) - 40*log10(R[m]) - L
    Monostatic (one antenna, Gt=Gr=G) matches every emitter in this
    codebase today - no bistatic geometry exists elsewhere to generalize
    from. range_km is floored the same way compute_detection_probability
    already floors it (1m), for the same reason (a same-tick zero-range
    read must not raise ValueError from log10(0))."""
    range_m = max(range_km * 1000.0, 1.0)
    lam = wavelength_m(frequency_mhz)
    return (
        transmit_power_dbm + 2 * antenna_gain_dbi + 20 * math.log10(lam)
        + 10 * math.log10(rcs_m2) - 30 * math.log10(4 * math.pi)
        - 40 * math.log10(range_m) - system_losses_db
    )


def receiver_noise_floor_dbm(receiver_bandwidth_mhz: float, noise_figure_db: float) -> float:
    """Thermal noise floor: Pn = -174 dBm/Hz (at 290K) + 10*log10(B_Hz) + NF."""
    return -174.0 + 10 * math.log10(receiver_bandwidth_mhz * 1e6) + noise_figure_db


def snr_linear_from_dbm(received_power_dbm_val: float, noise_floor_dbm: float) -> float:
    """SNR in dB is the subtraction; converted here to the LINEAR ratio
    detection_probability_from_snr requires (same convention as every
    other caller of that function - see its own docstring)."""
    return 10.0 ** ((received_power_dbm_val - noise_floor_dbm) / 10.0)


def compute_detection_probability_from_rf(
    range_km: float, rcs_m2: float, pfa: float,
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    receiver_bandwidth_mhz: float, noise_figure_db: float, system_losses_db: float,
) -> tuple[float, float]:
    """The real-RF sibling of compute_detection_probability. Returns
    (detection_probability, received_power_dbm) - the second value is
    what the Emitters tab's "Signal (dBm)" column shows (Task 5); the
    first goes through detection_probability_from_snr UNCHANGED, the
    exact same function the existing radar_k-based path already uses."""
    pr = received_power_dbm(transmit_power_dbm, antenna_gain_dbi, frequency_mhz, range_km, rcs_m2, system_losses_db)
    pn = receiver_noise_floor_dbm(receiver_bandwidth_mhz, noise_figure_db)
    snr = snr_linear_from_dbm(pr, pn)
    return detection_probability_from_snr(snr, pfa), pr
```

- [ ] **Step 3: Verify the new math with a throwaway script**

Write `verify_rf_math.py` (repo root, delete after running):

```python
from fgcore.los.detection import (
    compute_detection_probability_from_rf, required_snr_for_pd, detection_probability_from_snr,
)

# Reproduces the spec's "Fire-control radar" sanity check (spec section
# 5.3): Pt=80dBm, G=38dBi, f=9.5GHz, sigma=1m^2, B=1MHz, NF=4dB, L=0dB
# should give ~50% Pd at range~57km, pfa=1e-6.
pd, pr_dbm = compute_detection_probability_from_rf(
    range_km=57.0, rcs_m2=1.0, pfa=1e-6,
    transmit_power_dbm=80.0, antenna_gain_dbi=38.0, frequency_mhz=9500.0,
    receiver_bandwidth_mhz=1.0, noise_figure_db=4.0, system_losses_db=0.0,
)
print(f"Pd={pd:.4f} (expect close to 0.5), Pr={pr_dbm:.2f} dBm")
assert 0.3 < pd < 0.7, f"Pd {pd} is nowhere near 0.5 at the spec's own reference range - math is wrong"

# Sanity: doubling range should sharply reduce Pd (R^4 falloff).
pd_far, _ = compute_detection_probability_from_rf(
    range_km=114.0, rcs_m2=1.0, pfa=1e-6,
    transmit_power_dbm=80.0, antenna_gain_dbi=38.0, frequency_mhz=9500.0,
    receiver_bandwidth_mhz=1.0, noise_figure_db=4.0, system_losses_db=0.0,
)
print(f"Pd at 2x range={pd_far:.6f} (expect much smaller than {pd:.4f})")
assert pd_far < pd / 10, "Doubling range should collapse Pd via the R^4 term - it didn't"

print("PASS")
```

Run: `python verify_rf_math.py`
Expected: prints `Pd=0.4xxx ...` and `PASS`, no assertion errors. Delete the script after it passes.

- [ ] **Step 4: Migrate the database schema**

In `fgcore/flightlog/database.py`'s `_migrate` function, immediately after the existing `if "sector_width_deg" not in marker_columns:` block (the last block in that function), add:

```python
    # transmit_power_dbm/antenna_gain_dbi/frequency_mhz/pulse_width_us/
    # pri_us/receiver_bandwidth_mhz/noise_figure_db/system_losses_db: an
    # emitter's own real RF parameters for the link-budget detection path
    # (fgcore.los.detection.compute_detection_probability_from_rf) - None
    # is the same backward-compatible default as every field above (falls
    # back to the existing radar_k/reference-spec path). See
    # docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md.
    for rf_column in (
        "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us",
        "pri_us", "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
    ):
        if rf_column not in marker_columns:
            conn.execute(f"ALTER TABLE map_markers ADD COLUMN {rf_column} REAL")
```

- [ ] **Step 5: Widen `insert_marker` and `list_markers`**

In `fgcore/flightlog/database.py`, change `insert_marker`'s signature and body to:

```python
def insert_marker(
    conn: sqlite3.Connection,
    kind: str,
    name: str,
    lat: float,
    lon: float,
    range_km: float | None,
    mast_height_agl_m: float | None = None,
    radar_preset_id: str | None = None,
    radar_preset_overrides: dict | None = None,
    eoir_sensor_preset_id: str | None = None,
    facing_deg: float | None = None,
    sector_width_deg: float | None = None,
    transmit_power_dbm: float | None = None,
    antenna_gain_dbi: float | None = None,
    frequency_mhz: float | None = None,
    pulse_width_us: float | None = None,
    pri_us: float | None = None,
    receiver_bandwidth_mhz: float | None = None,
    noise_figure_db: float | None = None,
    system_losses_db: float | None = None,
) -> int:
    overrides_json = json.dumps(radar_preset_overrides) if radar_preset_overrides is not None else None
    cur = conn.execute(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides, eoir_sensor_preset_id, facing_deg, sector_width_deg, "
        "transmit_power_dbm, antenna_gain_dbi, frequency_mhz, pulse_width_us, pri_us, "
        "receiver_bandwidth_mhz, noise_figure_db, system_losses_db) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            kind, name, lat, lon, range_km, mast_height_agl_m, radar_preset_id, overrides_json,
            eoir_sensor_preset_id, facing_deg, sector_width_deg,
            transmit_power_dbm, antenna_gain_dbi, frequency_mhz, pulse_width_us, pri_us,
            receiver_bandwidth_mhz, noise_figure_db, system_losses_db,
        ),
    )
    conn.commit()
    return cur.lastrowid
```

And change `list_markers`'s query to:

```python
def list_markers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides, eoir_sensor_preset_id, facing_deg, sector_width_deg, "
        "transmit_power_dbm, antenna_gain_dbi, frequency_mhz, pulse_width_us, pri_us, "
        "receiver_bandwidth_mhz, noise_figure_db, system_losses_db "
        "FROM map_markers ORDER BY id"
    ).fetchall()
```

- [ ] **Step 6: Thread the new fields through `MarkerStore`**

In `fgcore/mapping/marker_store.py`, change `load_all`'s `MapMarker(...)` construction to also pass:

```python
                transmit_power_dbm=row["transmit_power_dbm"],
                antenna_gain_dbi=row["antenna_gain_dbi"],
                frequency_mhz=row["frequency_mhz"],
                pulse_width_us=row["pulse_width_us"],
                pri_us=row["pri_us"],
                receiver_bandwidth_mhz=row["receiver_bandwidth_mhz"],
                noise_figure_db=row["noise_figure_db"],
                system_losses_db=row["system_losses_db"],
```

(added right after the existing `sector_width_deg=row["sector_width_deg"],` line, before the closing `)`).

And change `add`'s `database.insert_marker(...)` call to also pass:

```python
            marker.transmit_power_dbm, marker.antenna_gain_dbi, marker.frequency_mhz,
            marker.pulse_width_us, marker.pri_us, marker.receiver_bandwidth_mhz,
            marker.noise_figure_db, marker.system_losses_db,
```

(added right after the existing `marker.facing_deg, marker.sector_width_deg,` line, before the closing `)`).

- [ ] **Step 7: Verify the full round-trip with a throwaway script**

Write `verify_rf_roundtrip.py` (repo root, delete after running):

```python
import tempfile
from fgcore.mapping.marker_store import MarkerStore
from fgcore.mapping.models import MapMarker, MarkerKind

db_path = tempfile.mktemp(suffix=".sqlite3")
store = MarkerStore(db_path)

marker = MapMarker(
    kind=MarkerKind.EMITTER_STATIC, name="Test Radar", lat=12.9, lon=77.6,
    transmit_power_dbm=80.0, antenna_gain_dbi=38.0, frequency_mhz=9500.0,
    pulse_width_us=1.0, pri_us=500.0, receiver_bandwidth_mhz=1.0,
    noise_figure_db=4.0, system_losses_db=0.0,
)
saved = store.add(marker)
assert saved.id is not None

loaded = [m for m in store.load_all() if m.id == saved.id][0]
assert loaded.transmit_power_dbm == 80.0, loaded.transmit_power_dbm
assert loaded.antenna_gain_dbi == 38.0, loaded.antenna_gain_dbi
assert loaded.frequency_mhz == 9500.0, loaded.frequency_mhz
assert loaded.pulse_width_us == 1.0, loaded.pulse_width_us
assert loaded.pri_us == 500.0, loaded.pri_us
assert loaded.receiver_bandwidth_mhz == 1.0, loaded.receiver_bandwidth_mhz
assert loaded.noise_figure_db == 4.0, loaded.noise_figure_db
assert loaded.system_losses_db == 0.0, loaded.system_losses_db

# Backward compatibility: a marker with no RF fields still round-trips
# as None for all 8, same as every field above it.
plain = store.add(MapMarker(kind=MarkerKind.EMITTER_STATIC, name="Plain", lat=13.0, lon=77.7))
loaded_plain = [m for m in store.load_all() if m.id == plain.id][0]
assert loaded_plain.transmit_power_dbm is None
assert loaded_plain.system_losses_db is None

store.close()
print("PASS")
```

Run: `python verify_rf_roundtrip.py`
Expected: `PASS`, no assertion errors. Delete the script after it passes.

- [ ] **Step 8: Commit**

```bash
git add fgcore/mapping/models.py fgcore/los/detection.py fgcore/flightlog/database.py fgcore/mapping/marker_store.py
git commit -m "feat: add real-RF link-budget data model and math (opt-in, backward compatible)"
```

---

### Task 2: Expand `RadarPreset` and `RcsPreset`

**Files:**
- Modify: `fgcore/los/radar_presets.py` (currently 40 lines, 3 presets)
- Modify: `fgcore/los/rcs_presets.py` (currently 68 lines, 3 presets)

**Interfaces:**
- Consumes: nothing from Task 1 (independent data addition).
- Produces: `RadarPreset.transmit_power_dbm/antenna_gain_dbi/frequency_mhz/pulse_width_us/pri_us/receiver_bandwidth_mhz/noise_figure_db/system_losses_db` (new fields, real values for all 3 existing presets - read by Task 3's dialog to pre-fill). `RCS_PRESETS` gains 4 new entries; all 7 entries (3 existing + 4 new) have 13-point (15°-step) `aspect_curve`s instead of 7-point (30°-step).

- [ ] **Step 1: Add the 8 new fields to `RadarPreset` with real defaults**

Replace the whole contents of `fgcore/los/radar_presets.py` with:

```python
"""Built-in radar-type presets for the emitter side of a detection-
probability check. Specified the way real spec sheets are - "detects a
1 m^2 target at X km" - rather than raw transmit power/antenna gain/
frequency, which would need obscure RF numbers with no real grounding.
See docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md's
"Radar presets" decision for the full rationale.

reference_range_km/reference_rcs_m2 are the manufacturer-style spec
("detects THIS RCS at THIS range"), assumed to describe 50% detection
probability at the given pfa (a standard convention for how such specs
are usually quoted) - fgcore.los.detection.radar_equation_constant
inverts this into the underlying physical constant.

The 8 real-RF fields below (transmit_power_dbm through system_losses_db)
are a SEPARATE, opt-in specification - see docs/superpowers/specs/
2026-11-11-dbm-radar-link-budget-design.md. They are only ever read by
the Add Emitter dialog to pre-fill a newly-placed emitter's own editable
fields (fgcore.los.detection.compute_detection_probability_from_rf never
reads a RadarPreset directly). Their values are realistic for the named
radar class, NOT reverse-engineered to reproduce reference_range_km/
reference_rcs_m2 exactly - that spec's section 5.3 shows the real single-
pulse range these numbers give (shorter than the abstract spec, since
real spec-sheet ranges usually assume multi-pulse integration, out of
scope for this engine) and why that's an accepted, documented difference,
not a bug.
"""

from dataclasses import dataclass


@dataclass
class RadarPreset:
    name: str
    reference_range_km: float
    reference_rcs_m2: float
    pfa: float  # false-alarm probability this reference range/RCS pair is specified at
    intercept_range_km: float  # one-way RWR passive-detection range - see 2026-09-30-rwr-link-physics-design.md
    transmit_power_dbm: float
    antenna_gain_dbi: float
    frequency_mhz: float
    pulse_width_us: float
    pri_us: float
    receiver_bandwidth_mhz: float
    noise_figure_db: float
    system_losses_db: float


RADAR_PRESETS: dict[str, RadarPreset] = {
    "Long-range search radar": RadarPreset(
        name="Long-range search radar", reference_range_km=400.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=650.0,
        transmit_power_dbm=90.0, antenna_gain_dbi=35.0, frequency_mhz=1300.0,
        pulse_width_us=2.0, pri_us=1500.0, receiver_bandwidth_mhz=0.5,
        noise_figure_db=4.0, system_losses_db=0.0,
    ),
    "Fire-control radar": RadarPreset(
        name="Fire-control radar", reference_range_km=150.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=280.0,
        transmit_power_dbm=80.0, antenna_gain_dbi=38.0, frequency_mhz=9500.0,
        pulse_width_us=1.0, pri_us=500.0, receiver_bandwidth_mhz=1.0,
        noise_figure_db=4.0, system_losses_db=0.0,
    ),
    "Short-range acquisition radar": RadarPreset(
        name="Short-range acquisition radar", reference_range_km=50.0, reference_rcs_m2=1.0, pfa=1e-6,
        intercept_range_km=100.0,
        transmit_power_dbm=73.0, antenna_gain_dbi=32.0, frequency_mhz=9000.0,
        pulse_width_us=0.5, pri_us=250.0, receiver_bandwidth_mhz=2.0,
        noise_figure_db=4.0, system_losses_db=0.0,
    ),
}
```

- [ ] **Step 2: Verify the preset math matches the spec's own table**

Write `verify_preset_ranges.py` (repo root, delete after running):

```python
import math
from fgcore.los.detection import compute_detection_probability_from_rf
from fgcore.los.radar_presets import RADAR_PRESETS

# Binary-search the range at which each preset's own real-RF defaults
# give ~50% Pd at 1 m^2 RCS - should land close to the spec's own table
# (section 5.3): ~231km/57km/16.5km for the 3 presets respectively.
expected_km = {
    "Long-range search radar": 231.0,
    "Fire-control radar": 57.0,
    "Short-range acquisition radar": 16.5,
}
for name, preset in RADAR_PRESETS.items():
    lo, hi = 0.1, 2000.0
    for _ in range(60):
        mid = (lo + hi) / 2
        pd, _ = compute_detection_probability_from_rf(
            mid, 1.0, preset.pfa, preset.transmit_power_dbm, preset.antenna_gain_dbi,
            preset.frequency_mhz, preset.receiver_bandwidth_mhz, preset.noise_figure_db,
            preset.system_losses_db,
        )
        if pd > 0.5:
            lo = mid
        else:
            hi = mid
    found_km = (lo + hi) / 2
    print(f"{name}: 50% Pd at {found_km:.1f} km (spec says ~{expected_km[name]} km)")
    assert abs(found_km - expected_km[name]) / expected_km[name] < 0.05, (
        f"{name}: {found_km:.1f} km is not within 5% of the spec's {expected_km[name]} km"
    )
print("PASS")
```

Run: `python verify_preset_ranges.py`
Expected: three lines each showing a found range within 5% of the spec's table, then `PASS`. Delete the script after it passes.

- [ ] **Step 3: Add 4 new RCS presets and refine all 7 to 13-point curves**

Replace the whole contents of `fgcore/los/rcs_presets.py` with:

```python
"""Built-in aspect-dependent radar-cross-section (RCS) presets for the
SUT/aircraft side of a detection-probability check. See
docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md's
"RCS source" decision - built-in presets + a future custom override
(the data model already carries an overrides field end to end; a UI to
edit individual numbers is deferred, YAGNI until a real need appears).

Each preset is a (aspect_deg, rcs_m2) table covering 0 (nose-on) to 180
(tail-on) degrees in 15-degree steps (13 points - widened from the
original 7-point, 30-degree-step tables as of docs/superpowers/specs/
2026-11-11-dbm-radar-link-budget-design.md's RCS expansion; the original
3 presets' anchor values at 0/30/60/90/120/150/180 are unchanged, only
linearly interpolated at the 6 new intermediate points - a resolution
increase, not a value change) - real aircraft RCS patterns are
approximately symmetric left/right, so only this half needs
representing; rcs_at_aspect handles interpolation for any actual aspect
angle. The broadside bump (RCS peaking somewhere around 90 degrees, well
above both nose-on and tail-on) is a real, well-known aspect-dependence
pattern - an aircraft presents far more reflecting surface area side-on
than nose- or tail-on - not an invented shape.

Illustrative order-of-magnitude presets, not citations to a specific real
airframe. Helicopter's rotor-flash (a large, real, fluctuating RCS spike
from the rotating blades, much bigger than this static curve models) is a
known, deliberately out-of-scope simplification - flagged here the same
way this project's EOIR N50 constant disagreement is flagged in
certification/code_walkthrough/eoir.md, not silently glossed over.
"""

from dataclasses import dataclass


@dataclass
class RcsPreset:
    name: str
    aspect_curve: list[tuple[float, float]]  # (aspect_deg, rcs_m2), sorted, spanning 0-180


RCS_PRESETS: dict[str, RcsPreset] = {
    "Small fighter": RcsPreset(
        name="Small fighter",
        aspect_curve=[
            (0.0, 3.0), (15.0, 3.5), (30.0, 4.0), (45.0, 6.0), (60.0, 8.0), (75.0, 11.5), (90.0, 15.0),
            (105.0, 11.0), (120.0, 7.0), (135.0, 6.0), (150.0, 5.0), (165.0, 4.5), (180.0, 4.0),
        ],
    ),
    "Large aircraft": RcsPreset(
        name="Large aircraft",
        aspect_curve=[
            (0.0, 40.0), (15.0, 47.5), (30.0, 55.0), (45.0, 72.5), (60.0, 90.0), (75.0, 120.0), (90.0, 150.0),
            (105.0, 117.5), (120.0, 85.0), (135.0, 72.5), (150.0, 60.0), (165.0, 52.5), (180.0, 45.0),
        ],
    ),
    "Low-observable": RcsPreset(
        name="Low-observable",
        aspect_curve=[
            (0.0, 0.05), (15.0, 0.065), (30.0, 0.08), (45.0, 0.19), (60.0, 0.3), (75.0, 0.65), (90.0, 1.0),
            (105.0, 0.625), (120.0, 0.25), (135.0, 0.175), (150.0, 0.1), (165.0, 0.085), (180.0, 0.07),
        ],
    ),
    "Bomber/Transport": RcsPreset(
        name="Bomber/Transport",
        aspect_curve=[
            (0.0, 90.0), (15.0, 100.0), (30.0, 120.0), (45.0, 150.0), (60.0, 180.0), (75.0, 230.0), (90.0, 280.0),
            (105.0, 230.0), (120.0, 170.0), (135.0, 150.0), (150.0, 130.0), (165.0, 115.0), (180.0, 100.0),
        ],
    ),
    "Helicopter": RcsPreset(
        name="Helicopter",
        aspect_curve=[
            (0.0, 3.0), (15.0, 3.5), (30.0, 4.0), (45.0, 5.0), (60.0, 6.0), (75.0, 9.0), (90.0, 12.0),
            (105.0, 9.0), (120.0, 6.0), (135.0, 5.0), (150.0, 4.0), (165.0, 3.5), (180.0, 3.0),
        ],
    ),
    "UAV/Drone (small)": RcsPreset(
        name="UAV/Drone (small)",
        aspect_curve=[
            (0.0, 0.3), (15.0, 0.33), (30.0, 0.4), (45.0, 0.55), (60.0, 0.8), (75.0, 1.1), (90.0, 1.5),
            (105.0, 1.1), (120.0, 0.7), (135.0, 0.55), (150.0, 0.5), (165.0, 0.4), (180.0, 0.35),
        ],
    ),
    "Cruise missile (low-RCS)": RcsPreset(
        name="Cruise missile (low-RCS)",
        aspect_curve=[
            (0.0, 0.05), (15.0, 0.06), (30.0, 0.07), (45.0, 0.1), (60.0, 0.15), (75.0, 0.25), (90.0, 0.4),
            (105.0, 0.12), (120.0, 0.1), (135.0, 0.09), (150.0, 0.08), (165.0, 0.07), (180.0, 0.06),
        ],
    ),
}


def rcs_at_aspect(preset: RcsPreset, aspect_deg: float) -> float:
    """Linear interpolation between the two nearest table points for the
    given aspect angle (expected in [0, 180] - the caller is responsible
    for folding a full 0-360 bearing-based aspect into this range, since
    the curve is left/right symmetric by construction)."""
    curve = preset.aspect_curve
    if aspect_deg <= curve[0][0]:
        return curve[0][1]
    if aspect_deg >= curve[-1][0]:
        return curve[-1][1]
    for i in range(len(curve) - 1):
        a0, r0 = curve[i]
        a1, r1 = curve[i + 1]
        if a0 <= aspect_deg <= a1:
            t = (aspect_deg - a0) / (a1 - a0)
            return r0 + t * (r1 - r0)
    return curve[-1][1]  # unreachable given the bounds checks above, kept as a safe fallback
```

- [ ] **Step 4: Verify the RCS refinement is a pure resolution increase**

Write `verify_rcs_refinement.py` (repo root, delete after running):

```python
from fgcore.los.rcs_presets import RCS_PRESETS, rcs_at_aspect

# The original 3 presets' anchor values at 0/30/60/90/120/150/180 must be
# UNCHANGED by the 15-degree refinement - this is a resolution increase,
# not a value change (spec section 6's own claim).
original_anchors = {
    "Small fighter": {0.0: 3.0, 30.0: 4.0, 60.0: 8.0, 90.0: 15.0, 120.0: 7.0, 150.0: 5.0, 180.0: 4.0},
    "Large aircraft": {0.0: 40.0, 30.0: 55.0, 60.0: 90.0, 90.0: 150.0, 120.0: 85.0, 150.0: 60.0, 180.0: 45.0},
    "Low-observable": {0.0: 0.05, 30.0: 0.08, 60.0: 0.3, 90.0: 1.0, 120.0: 0.25, 150.0: 0.1, 180.0: 0.07},
}
for name, anchors in original_anchors.items():
    preset = RCS_PRESETS[name]
    for aspect, expected_rcs in anchors.items():
        got = rcs_at_aspect(preset, aspect)
        assert got == expected_rcs, f"{name} at {aspect} deg: got {got}, expected unchanged {expected_rcs}"

assert len(RCS_PRESETS) == 7, f"expected 7 presets (3 original + 4 new), got {len(RCS_PRESETS)}"
for new_name in ("Bomber/Transport", "Helicopter", "UAV/Drone (small)", "Cruise missile (low-RCS)"):
    assert new_name in RCS_PRESETS, f"missing new preset {new_name}"
    assert len(RCS_PRESETS[new_name].aspect_curve) == 13, f"{new_name} should have 13 points"

print("PASS")
```

Run: `python verify_rcs_refinement.py`
Expected: `PASS`, no assertion errors. Delete the script after it passes.

- [ ] **Step 5: Commit**

```bash
git add fgcore/los/radar_presets.py fgcore/los/rcs_presets.py
git commit -m "feat: real-RF defaults for the 3 radar presets, 4 new RCS presets, finer aspect curves"
```

---

### Task 3: Add Emitter dialog - 8 new radar-parameter fields

**Files:**
- Modify: `fgcore/gui/widgets/add_emitter_dialog.py` (currently 130 lines, full file read above)

**Interfaces:**
- Consumes: `fgcore.los.radar_presets.RadarPreset`'s 8 new fields (Task 2) to pre-fill defaults.
- Produces: `AddEmitterDialog.transmit_power_dbm() -> float | None`, `.antenna_gain_dbi() -> float | None`, `.frequency_mhz() -> float | None`, `.pulse_width_us() -> float | None`, `.pri_us() -> float | None`, `.receiver_bandwidth_mhz() -> float | None`, `.noise_figure_db() -> float | None`, `.system_losses_db() -> float | None`, and `AddEmitterDialog.radar_rf_params() -> dict | None` (bundles all 8 into one dict, or `None` if the "Enable real-RF parameters" checkbox is unchecked - see Step 1) - Task 4 reads this one bundled method, not the 8 individual ones.

- [ ] **Step 1: Add the 8 fields plus an enable checkbox, offered for every emitter kind**

Replace the whole contents of `fgcore/gui/widgets/add_emitter_dialog.py` with:

```python
"""AddEmitterDialog - the map's right-click "Add Emitter" submenu used to
ask only for a name (QInputDialog.getText), silently leaving range_km and
the new mast_height_agl_m at None forever - meaning the coverage-range
ring (both the 2D map's dashed circle and the 3D view's translucent
ring) could never actually appear for any emitter placed through the
normal UI, and no emitter had a real height for line-of-sight math to use
either. This replaces that with a proper small dialog asking for all
three at once, the same "ask right when it's needed" pattern
MapPatternParamsDialog/WaypointTargetDialog already use elsewhere.

Takes the real MarkerKind (not just a display-name string) as of the
emitter facing/sector feature - needed to decide whether to show the
Facing/Sector Width fields at all (Static/Marine/Ship only; Airborne uses
its own tracked heading instead and never gets these two fields).

As of docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md,
also offers 8 real radar-parameter fields (transmit power, antenna gain,
frequency, pulse width, PRI, receiver bandwidth, noise figure, system
losses) behind an "Enable real-RF parameters" checkbox, for EVERY emitter
kind including Airborne (unlike Facing/Sector Width above). Unchecked
(the default) means radar_rf_params() returns None, so a newly-placed
emitter keeps using the existing radar_k/reference-spec detection path
exactly as before this feature existed - opt-in, not a forced change for
every new emitter.
"""

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLineEdit, QVBoxLayout,
)

from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.models import MarkerKind

DEFAULT_EMITTER_RANGE_KM = 50.0
DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0

# Fallback RF defaults used when "Enable real-RF parameters" is checked
# while Radar type is still "None" (no preset to pre-fill from) - the
# Fire-control radar preset's own values, a reasonable generic default
# rather than leaving the fields at 0 (which would make every log10 in
# fgcore.los.detection blow up).
_FALLBACK_RF_PRESET_NAME = "Fire-control radar"


def _spin(minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    return s


class AddEmitterDialog(QDialog):
    def __init__(self, kind: MarkerKind, parent=None):
        super().__init__(parent)
        self._kind = kind
        self.setWindowTitle("Add Emitter")

        self.name_edit = QLineEdit(kind.display_name)
        self.name_edit.selectAll()
        self.range_spin = _spin(0.0, 2000.0, 1, DEFAULT_EMITTER_RANGE_KM)
        self.range_spin.setToolTip("Detection range ring shown on the map and 3D view. 0 = no ring.")
        self.mast_height_spin = _spin(0.0, 500.0, 1, DEFAULT_EMITTER_MAST_HEIGHT_M)
        self.mast_height_spin.setToolTip(
            "Antenna/mast height above ground - used for real line-of-sight calculations."
        )
        self.radar_preset_combo = QComboBox()
        self.radar_preset_combo.addItem("None (geometric LOS only)", None)
        for preset_name in RADAR_PRESETS:
            self.radar_preset_combo.addItem(preset_name, preset_name)
        self.radar_preset_combo.setToolTip(
            "Which radar-type preset this emitter uses for detection-probability modeling. "
            "'None' keeps the existing purely-geometric line-of-sight check only."
        )
        self.radar_preset_combo.currentIndexChanged.connect(self._on_radar_preset_changed)
        self.eoir_sensor_combo = QComboBox()
        self.eoir_sensor_combo.addItem("None (no EOIR sensor)", None)
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_sensor_combo.addItem(preset_name, preset_name)
        self.eoir_sensor_combo.setToolTip(
            "Which EOIR (electro-optical/infrared) sensor preset this emitter uses to "
            "passively detect the SUT by its own visual/thermal signature - a genuinely "
            "different mechanism from Radar type (no transmission involved at all). "
            "'None' means no EOIR sensor on this emitter."
        )

        # Facing/sector - Static/Marine/Ship only. Airborne already has
        # its own tracked heading (set elsewhere, via pattern/route
        # flight, not this dialog) and never gets a transmit/receive
        # sector limit at all - out of scope by design, not an
        # oversight. Defaults (0/360) reproduce today's exact
        # omnidirectional behavior if left untouched.
        self._facing_sector_offered = kind is not MarkerKind.EMITTER_AIRBORNE
        if self._facing_sector_offered:
            self.facing_spin = _spin(0.0, 359.9, 1, 0.0)
            self.facing_spin.setToolTip(
                "Compass bearing this emitter's own sensor faces, 0 = north. "
                "Only matters if Sector width below is narrowed from 360."
            )
            self.sector_width_spin = _spin(1.0, 360.0, 1, 360.0)
            self.sector_width_spin.setToolTip(
                "Full width of this emitter's field of regard, centered on Facing "
                "above. 360 = omnidirectional (today's existing behavior) - narrow "
                "it to model a real radar/sensor that can't see behind itself."
            )
        else:
            self.facing_spin = None
            self.sector_width_spin = None

        # Real-RF parameters - every emitter kind, including Airborne
        # (unlike Facing/Sector above). Unchecked by default: a brand-new
        # emitter keeps using the existing radar_k path unless this is
        # deliberately turned on, same "opt-in, nothing changes unless
        # you touch it" rule as every other field in this dialog.
        self.enable_rf_checkbox = QCheckBox("Enable real-RF parameters (drives detection from real dBm instead of the preset's abstract range)")
        self.enable_rf_checkbox.toggled.connect(self._on_rf_enabled_toggled)

        self.transmit_power_spin = _spin(-50.0, 120.0, 1, 0.0)
        self.transmit_power_spin.setToolTip("Peak transmit power, dBm.")
        self.antenna_gain_spin = _spin(-10.0, 60.0, 1, 0.0)
        self.antenna_gain_spin.setToolTip("Antenna gain, dBi (assumed equal transmit/receive).")
        self.frequency_spin = _spin(1.0, 100000.0, 1, 0.0)
        self.frequency_spin.setToolTip("Carrier frequency, MHz.")
        self.pulse_width_spin = _spin(0.001, 1000.0, 3, 0.0)
        self.pulse_width_spin.setToolTip("Pulse width, microseconds.")
        self.pri_spin = _spin(0.01, 1000000.0, 2, 0.0)
        self.pri_spin.setToolTip("Pulse repetition interval, microseconds.")
        self.receiver_bandwidth_spin = _spin(0.001, 1000.0, 3, 0.0)
        self.receiver_bandwidth_spin.setToolTip("Receiver (matched-filter) bandwidth, MHz.")
        self.noise_figure_spin = _spin(0.0, 30.0, 1, 0.0)
        self.noise_figure_spin.setToolTip("Receiver noise figure, dB.")
        self.system_losses_spin = _spin(0.0, 30.0, 1, 0.0)
        self.system_losses_spin.setToolTip("Lumped non-free-space losses (feeder, atmospheric, etc.), dB.")

        self._rf_spins = (
            self.transmit_power_spin, self.antenna_gain_spin, self.frequency_spin, self.pulse_width_spin,
            self.pri_spin, self.receiver_bandwidth_spin, self.noise_figure_spin, self.system_losses_spin,
        )
        for spin in self._rf_spins:
            spin.setEnabled(False)

        form = QFormLayout()
        form.addRow("Name:", self.name_edit)
        form.addRow("Detection range (km):", self.range_spin)
        form.addRow("Mast/antenna height (m AGL):", self.mast_height_spin)
        form.addRow("Radar type:", self.radar_preset_combo)
        form.addRow("EOIR sensor:", self.eoir_sensor_combo)
        if self._facing_sector_offered:
            form.addRow("Facing (deg):", self.facing_spin)
            form.addRow("Sector width (deg):", self.sector_width_spin)
        form.addRow(self.enable_rf_checkbox)
        form.addRow("Transmit power (dBm):", self.transmit_power_spin)
        form.addRow("Antenna gain (dBi):", self.antenna_gain_spin)
        form.addRow("Frequency (MHz):", self.frequency_spin)
        form.addRow("Pulse width (us):", self.pulse_width_spin)
        form.addRow("PRI (us):", self.pri_spin)
        form.addRow("Receiver bandwidth (MHz):", self.receiver_bandwidth_spin)
        form.addRow("Noise figure (dB):", self.noise_figure_spin)
        form.addRow("System losses (dB):", self.system_losses_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        self._apply_rf_preset_defaults(self._fallback_or_selected_preset())

    def _fallback_or_selected_preset(self):
        selected_name = self.radar_preset_combo.currentData()
        name = selected_name if selected_name is not None else _FALLBACK_RF_PRESET_NAME
        return RADAR_PRESETS[name]

    def _apply_rf_preset_defaults(self, preset) -> None:
        self.transmit_power_spin.setValue(preset.transmit_power_dbm)
        self.antenna_gain_spin.setValue(preset.antenna_gain_dbi)
        self.frequency_spin.setValue(preset.frequency_mhz)
        self.pulse_width_spin.setValue(preset.pulse_width_us)
        self.pri_spin.setValue(preset.pri_us)
        self.receiver_bandwidth_spin.setValue(preset.receiver_bandwidth_mhz)
        self.noise_figure_spin.setValue(preset.noise_figure_db)
        self.system_losses_spin.setValue(preset.system_losses_db)

    def _on_radar_preset_changed(self, _index: int) -> None:
        # Re-fills the RF spins from whichever preset is now selected (or
        # the fallback, if "None"), so picking a Radar type and THEN
        # checking "Enable real-RF parameters" gets that preset's own
        # numbers, not stale values from a previous selection.
        self._apply_rf_preset_defaults(self._fallback_or_selected_preset())

    def _on_rf_enabled_toggled(self, checked: bool) -> None:
        for spin in self._rf_spins:
            spin.setEnabled(checked)

    def name(self) -> str:
        return self.name_edit.text().strip()

    def range_km(self) -> float | None:
        value = self.range_spin.value()
        return value if value > 0.0 else None

    def mast_height_agl_m(self) -> float:
        return self.mast_height_spin.value()

    def radar_preset_id(self) -> str | None:
        return self.radar_preset_combo.currentData()

    def eoir_sensor_preset_id(self) -> str | None:
        return self.eoir_sensor_combo.currentData()

    def facing_deg(self) -> float | None:
        return self.facing_spin.value() if self.facing_spin is not None else None

    def sector_width_deg(self) -> float | None:
        return self.sector_width_spin.value() if self.sector_width_spin is not None else None

    def radar_rf_params(self) -> dict | None:
        """Bundles all 8 real-RF fields into one dict, or None if
        "Enable real-RF parameters" is unchecked - the all-or-nothing
        convention docs/superpowers/specs/2026-11-11-dbm-radar-link-
        budget-design.md section 5.2 requires. Task 4 reads this one
        method, not the 8 individual spin values."""
        if not self.enable_rf_checkbox.isChecked():
            return None
        return {
            "transmit_power_dbm": self.transmit_power_spin.value(),
            "antenna_gain_dbi": self.antenna_gain_spin.value(),
            "frequency_mhz": self.frequency_spin.value(),
            "pulse_width_us": self.pulse_width_spin.value(),
            "pri_us": self.pri_spin.value(),
            "receiver_bandwidth_mhz": self.receiver_bandwidth_spin.value(),
            "noise_figure_db": self.noise_figure_spin.value(),
            "system_losses_db": self.system_losses_spin.value(),
        }
```

- [ ] **Step 2: Verify offscreen**

Write `verify_dialog.py` (repo root, delete after running):

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
from PySide6.QtWidgets import QApplication
from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog
from fgcore.mapping.models import MarkerKind

app = QApplication(sys.argv)

# Unchecked by default -> None, regardless of kind (including Airborne,
# which gets no Facing/Sector fields but DOES get RF fields).
for kind in (MarkerKind.EMITTER_STATIC, MarkerKind.EMITTER_AIRBORNE):
    dialog = AddEmitterDialog(kind)
    assert dialog.radar_rf_params() is None, f"{kind}: should be None when unchecked"

# Checked -> a full dict, pre-filled from the fallback preset since no
# Radar type was explicitly chosen yet.
dialog = AddEmitterDialog(MarkerKind.EMITTER_STATIC)
dialog.enable_rf_checkbox.setChecked(True)
params = dialog.radar_rf_params()
assert params is not None
assert set(params.keys()) == {
    "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us",
    "pri_us", "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
}
assert params["frequency_mhz"] == 9500.0  # Fire-control radar fallback

# Picking "Long-range search radar" re-fills from THAT preset.
index = dialog.radar_preset_combo.findData("Long-range search radar")
dialog.radar_preset_combo.setCurrentIndex(index)
assert dialog.radar_rf_params()["frequency_mhz"] == 1300.0

print("PASS")
```

Run: `python verify_dialog.py`
Expected: `PASS`, no assertion errors. Delete the script after it passes.

- [ ] **Step 3: Commit**

```bash
git add fgcore/gui/widgets/add_emitter_dialog.py
git commit -m "feat: Add Emitter dialog offers 8 real-RF radar parameters for every emitter kind"
```

---

### Task 4: Wire the real-RF path into placement and detection

**Files:**
- Modify: `fgcore/gui/widgets/map_panel.py` (`emitter_added_requested` signal at line 87, `_on_emitter_context` at line ~360-369)
- Modify: `fgcore/gui/main_window.py` (`_on_emitter_added` at line ~3581-3636, `_compute_sut_detection_probability` at line ~3171-3211)

**Interfaces:**
- Consumes: `AddEmitterDialog.radar_rf_params() -> dict | None` (Task 3), `MapMarker`'s 8 new fields (Task 1), `compute_detection_probability_from_rf` (Task 1).
- Produces: `MainWindow._signal_dbm_by_marker_id: dict[int, float | None]` (read by Task 5's Emitters tab column).

- [ ] **Step 1: Widen `emitter_added_requested` by one `object` slot (a dict, not 8 more positional floats)**

In `fgcore/gui/widgets/map_panel.py`, change:

```python
    emitter_added_requested = Signal(float, float, object, str, object, float, object, object, object, object)
```

to:

```python
    # 11th arg: radar_rf_params (dict | None) - AddEmitterDialog.
    # radar_rf_params()'s bundled 8 real-RF fields, or None. Bundled as
    # one dict rather than 8 more positional floats - this signal had
    # already grown from 8 to 10 args for facing_deg/sector_width_deg;
    # growing it to 18 for 8 more individually-optional fields would make
    # every call site an unreadable wall of positional floats.
    emitter_added_requested = Signal(float, float, object, str, object, float, object, object, object, object, object)
```

And change `_on_emitter_context` to:

```python
    def _on_emitter_context(self, lat: float, lon: float, kind) -> None:
        dialog = AddEmitterDialog(kind, self)
        if dialog.exec() != QDialog.Accepted:
            return
        name = dialog.name() or kind.display_name
        self.emitter_added_requested.emit(
            lat, lon, kind, name, dialog.range_km(), dialog.mast_height_agl_m(),
            dialog.radar_preset_id(), dialog.eoir_sensor_preset_id(),
            dialog.facing_deg(), dialog.sector_width_deg(),
            dialog.radar_rf_params(),
        )
```

- [ ] **Step 2: Widen `_on_emitter_added` to accept and apply `radar_rf_params`**

In `fgcore/gui/main_window.py`, change `_on_emitter_added`'s signature to add one trailing parameter:

```python
    def _on_emitter_added(
        self,
        lat: float,
        lon: float,
        kind: MarkerKind,
        name: str,
        range_km: float | None,
        mast_height_agl_m: float,
        radar_preset_id: str | None,
        eoir_sensor_preset_id: str | None,
        facing_deg: float | None = None,
        sector_width_deg: float | None = None,
        radar_rf_params: dict | None = None,
    ) -> None:
```

And change the docstring's last paragraph (the one explaining why `facing_deg`/`sector_width_deg` default) to also cover the new param:

```python
        facing_deg/sector_width_deg/radar_rf_params all default to None
        (defaulted, not required) so the scenario-load path - which calls
        this method directly, not through the Qt signal - keeps working
        unchanged if it's ever updated in a separate commit than this
        one; the real AddEmitterDialog-driven path (MapPanel.emitter_
        added_requested) always supplies all three explicitly via its own
        widened signal. radar_rf_params, when not None, is a dict with
        all 8 of MapMarker's real-RF field names as keys (see
        AddEmitterDialog.radar_rf_params's own docstring) - unpacked
        directly into the MapMarker constructor below."""
```

And change the `MapMarker(...)` construction to:

```python
        marker = self._marker_store.add(
            MapMarker(
                kind=kind, name=name, lat=lat, lon=lon, range_km=range_km,
                mast_height_agl_m=mast_height_agl_m, radar_preset_id=radar_preset_id,
                eoir_sensor_preset_id=eoir_sensor_preset_id,
                facing_deg=facing_deg, sector_width_deg=sector_width_deg,
                **(radar_rf_params or {}),
            )
        )
```

- [ ] **Step 3: Branch `_compute_sut_detection_probability` between the two paths, tracking the dBm readout**

First, add the new tracking dict next to the existing sibling dicts. In `fgcore/gui/main_window.py`, find the three lines:

```python
        self._sut_detection_by_marker_id: dict[int, float | None] = {}
        self._sut_rwr_by_marker_id: dict[int, bool] = {}
        self._emitter_rwr_by_marker_id: dict[int, bool] = {}
```

and add a fourth line immediately after:

```python
        self._signal_dbm_by_marker_id: dict[int, float | None] = {}
```

Then find the matching `.clear()` trio:

```python
        self._sut_detection_by_marker_id.clear()
        self._sut_rwr_by_marker_id.clear()
        self._emitter_rwr_by_marker_id.clear()
```

and add:

```python
        self._signal_dbm_by_marker_id.clear()
```

Then update the import line (currently `from fgcore.los.detection import compute_detection_probability, radar_equation_constant`) to:

```python
from fgcore.los.detection import compute_detection_probability, compute_detection_probability_from_rf, radar_equation_constant
```

Then change `_compute_sut_detection_probability`'s final two lines (currently):

```python
        rcs_m2 = rcs_at_aspect(rcs_preset, aspect_deg)
        return compute_detection_probability(reading.slant_range_km, rcs_m2, radar_k, radar_preset.pfa)
```

to:

```python
        rcs_m2 = rcs_at_aspect(rcs_preset, aspect_deg)
        # Real-RF path (opt-in, all-8-fields-or-none - see
        # docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-
        # design.md section 5.2): when this marker has its own real RF
        # parameters set, use them instead of the abstract radar_k. Only
        # transmit_power_dbm is checked here because the Add Emitter
        # dialog/scenario validator both write all 8 fields together or
        # none - a marker with one set necessarily has all 8.
        if marker.transmit_power_dbm is not None:
            pd, signal_dbm = compute_detection_probability_from_rf(
                reading.slant_range_km, rcs_m2, radar_preset.pfa,
                marker.transmit_power_dbm, marker.antenna_gain_dbi, marker.frequency_mhz,
                marker.receiver_bandwidth_mhz, marker.noise_figure_db, marker.system_losses_db,
            )
            if marker.id is not None:
                self._signal_dbm_by_marker_id[marker.id] = signal_dbm
            return pd
        if marker.id is not None:
            self._signal_dbm_by_marker_id.pop(marker.id, None)
        return compute_detection_probability(reading.slant_range_km, rcs_m2, radar_k, radar_preset.pfa)
```

- [ ] **Step 4: Pass the new dict into the Emitters panel refresh call**

In `fgcore/gui/main_window.py`'s `_on_sample`, find:

```python
            self._emitters_panel.refresh(
                compute_emitter_readings(
                    sample.latitude_deg, sample.longitude_deg, sample.heading_deg, self._emitter_markers
                ),
                self._airborne_emitter_state,
                self._sut_detection_by_marker_id,
                self._sut_rwr_by_marker_id,
                self._emitter_rwr_by_marker_id,
                self._eoir_by_marker_id,
            )
```

and add `self._signal_dbm_by_marker_id,` as a new trailing argument (Task 5 widens `refresh`'s signature to accept it):

```python
            self._emitters_panel.refresh(
                compute_emitter_readings(
                    sample.latitude_deg, sample.longitude_deg, sample.heading_deg, self._emitter_markers
                ),
                self._airborne_emitter_state,
                self._sut_detection_by_marker_id,
                self._sut_rwr_by_marker_id,
                self._emitter_rwr_by_marker_id,
                self._eoir_by_marker_id,
                self._signal_dbm_by_marker_id,
            )
```

- [ ] **Step 5: Verify with a throwaway script**

Write `verify_rf_branch.py` (repo root, delete after running) - this constructs `MainWindow` offscreen (same safe pattern this project's own sessions have used before: a temp DB, a real but never-`.launch()`ed `FlightGearLauncher`, no real FlightGear process):

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
from PySide6.QtWidgets import QApplication
from fgcore.launcher.flightgear_launcher import FlightGearLauncher
from fgcore.settings_store import AppSettingsStore
from fgcore.gui.main_window import MainWindow
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.los.engine import AccessReading

app = QApplication(sys.argv)
tmpdb = tempfile.mktemp(suffix=".sqlite3")
mw = MainWindow(flightgear_launcher=FlightGearLauncher(), settings_store=AppSettingsStore(tmpdb))

rf_marker = MapMarker(
    id=1, kind=MarkerKind.EMITTER_STATIC, name="RF Test", lat=12.9, lon=77.6,
    radar_preset_id="Fire-control radar",
    transmit_power_dbm=80.0, antenna_gain_dbi=38.0, frequency_mhz=9500.0,
    pulse_width_us=1.0, pri_us=500.0, receiver_bandwidth_mhz=1.0,
    noise_figure_db=4.0, system_losses_db=0.0,
)
legacy_marker = MapMarker(
    id=2, kind=MarkerKind.EMITTER_STATIC, name="Legacy Test", lat=12.9, lon=77.65,
    radar_preset_id="Fire-control radar",
)
reading = AccessReading(visible=True, slant_range_km=57.0, azimuth_deg=0.0, elevation_deg=0.0)

pd_rf = mw._compute_sut_detection_probability(rf_marker, reading, 13.0, 77.6, rf_marker.lat, rf_marker.lon)
assert 0.3 < pd_rf < 0.7, f"RF-path Pd {pd_rf} not near 0.5 at the fire-control preset's own real-RF range"
assert mw._signal_dbm_by_marker_id.get(1) is not None, "signal_dbm should be tracked for the RF-path marker"

pd_legacy = mw._compute_sut_detection_probability(legacy_marker, reading, 13.0, 77.6, legacy_marker.lat, legacy_marker.lon)
assert pd_legacy is not None
assert 1 not in mw._signal_dbm_by_marker_id or mw._signal_dbm_by_marker_id.get(2) is None
# Legacy marker must NOT be tracked in signal_dbm (it never set it).
assert mw._signal_dbm_by_marker_id.get(2) is None

print(f"pd_rf={pd_rf:.3f}, pd_legacy={pd_legacy:.3f}, signal_dbm={mw._signal_dbm_by_marker_id[1]:.1f}")
print("PASS")
```

Run: `python verify_rf_branch.py`
Expected: prints the three values and `PASS`. Delete the script after it passes.

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/widgets/map_panel.py fgcore/gui/main_window.py
git commit -m "feat: wire the real-RF detection path into emitter placement and the detection tick"
```

---

### Task 5: Emitters tab "Signal (dBm)" column

**Files:**
- Modify: `fgcore/gui/widgets/emitters_panel.py` (`_TABLE_COLUMNS` at line 61-107, `_TABLE_COLUMN_TOOLTIPS` at line 119-140, `refresh` at line 890-941, row-population code around line 1013-1027)

**Interfaces:**
- Consumes: `MainWindow._signal_dbm_by_marker_id: dict[int, float | None]` (Task 4).

- [ ] **Step 1: Insert the new column name right after "Detection %"**

In `_TABLE_COLUMNS`, change:

```python
    "Detection %",
    # One-way RWR passive-detection result ...
```

to:

```python
    "Detection %",
    # Real received power in dBm (fgcore.los.detection.
    # compute_detection_probability_from_rf) - only populated for an
    # emitter using the opt-in real-RF path (MapMarker.transmit_power_dbm
    # is not None); "--" for every emitter still on the legacy radar_k
    # path, same convention as every other not-applicable column here.
    # See docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-
    # design.md.
    "Signal (dBm)",
    # One-way RWR passive-detection result ...
```

- [ ] **Step 2: Add a tooltip**

In `_TABLE_COLUMN_TOOLTIPS`, add a new entry right after the existing `"Detection %"` entry:

```python
    "Signal (dBm)": "Real received power at the SUT, computed from this emitter's own real transmit power/antenna "
    "gain/frequency via the standard radar range equation - only shown when this emitter's \"Enable real-RF "
    "parameters\" was checked in the Add Emitter dialog. \"--\" means this emitter is still using the older, "
    "abstract Detection % calculation instead.",
```

- [ ] **Step 3: Widen `refresh`'s signature and docstring**

Change:

```python
    def refresh(
        self, readings: list[EmitterReading], airborne_state: dict[int, dict] | None = None,
        detection_by_marker_id: dict[int, float | None] | None = None,
        sut_rwr_by_marker_id: dict[int, bool] | None = None,
        emitter_rwr_by_marker_id: dict[int, bool] | None = None,
        eoir_by_marker_id: dict[int, float | None] | None = None,
    ) -> None:
```

to:

```python
    def refresh(
        self, readings: list[EmitterReading], airborne_state: dict[int, dict] | None = None,
        detection_by_marker_id: dict[int, float | None] | None = None,
        sut_rwr_by_marker_id: dict[int, bool] | None = None,
        emitter_rwr_by_marker_id: dict[int, bool] | None = None,
        eoir_by_marker_id: dict[int, float | None] | None = None,
        signal_dbm_by_marker_id: dict[int, float | None] | None = None,
    ) -> None:
```

Add one paragraph to the docstring, right after the existing `eoir_by_marker_id maps marker id -> ...` paragraph:

```python
        signal_dbm_by_marker_id maps marker id -> the real received power
        in dBm (fgcore.los.detection.compute_detection_probability_from_rf),
        only present for an emitter on the opt-in real-RF path - a marker
        missing from the dict (every emitter still on the legacy radar_k
        path, or with no detection configuration at all) renders "--",
        same missing-key convention as detection_by_marker_id.
```

And in the body, right after `eoir_by_marker_id = eoir_by_marker_id or {}`, add:

```python
        signal_dbm_by_marker_id = signal_dbm_by_marker_id or {}
```

- [ ] **Step 4: Populate the new cell, fixing up the one shifted relative index**

`_TABLE_COLUMNS` just grew by one entry inserted BEFORE "SUT RWR"/"Emitter RWR"/"EOIR %", so `len(_TABLE_COLUMNS)` grew by 1 too - those three columns' own `len(_TABLE_COLUMNS) - 3/-2/-1` references are unaffected (same relative position from the end), but "Detection %" moves from 4th-from-end to 5th-from-end. Change:

```python
            detection_prob = detection_by_marker_id.get(marker.id) if marker.id is not None else None
            set_cell(
                self._table, row, len(_TABLE_COLUMNS) - 4,
                f"{detection_prob * 100:.0f}%" if detection_prob is not None else "--",
            )

            set_cell(self._table, row, len(_TABLE_COLUMNS) - 3, rwr_cell_text(sut_rwr_by_marker_id))
            set_cell(self._table, row, len(_TABLE_COLUMNS) - 2, rwr_cell_text(emitter_rwr_by_marker_id))
```

to:

```python
            detection_prob = detection_by_marker_id.get(marker.id) if marker.id is not None else None
            set_cell(
                self._table, row, len(_TABLE_COLUMNS) - 5,
                f"{detection_prob * 100:.0f}%" if detection_prob is not None else "--",
            )

            signal_dbm = signal_dbm_by_marker_id.get(marker.id) if marker.id is not None else None
            set_cell(
                self._table, row, len(_TABLE_COLUMNS) - 4,
                f"{signal_dbm:.1f}" if signal_dbm is not None else "--",
            )

            set_cell(self._table, row, len(_TABLE_COLUMNS) - 3, rwr_cell_text(sut_rwr_by_marker_id))
            set_cell(self._table, row, len(_TABLE_COLUMNS) - 2, rwr_cell_text(emitter_rwr_by_marker_id))
```

(The `eoir_prob` block right after, which already uses `len(_TABLE_COLUMNS) - 1`, needs no change.)

- [ ] **Step 5: Verify offscreen**

Write `verify_signal_column.py` (repo root, delete after running):

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
from PySide6.QtWidgets import QApplication
from fgcore.gui.widgets.emitters_panel import EmittersPanel, _TABLE_COLUMNS
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.mapping.emitters import EmitterReading

app = QApplication(sys.argv)
assert "Signal (dBm)" in _TABLE_COLUMNS
assert _TABLE_COLUMNS.index("Signal (dBm)") == _TABLE_COLUMNS.index("Detection %") + 1

panel = EmittersPanel()
marker_rf = MapMarker(id=1, kind=MarkerKind.EMITTER_STATIC, name="RF", lat=12.9, lon=77.6)
marker_legacy = MapMarker(id=2, kind=MarkerKind.EMITTER_STATIC, name="Legacy", lat=12.9, lon=77.7)
readings = [
    EmitterReading(marker=marker_rf, range_km=10.0, aoa_deg=0.0),
    EmitterReading(marker=marker_legacy, range_km=10.0, aoa_deg=0.0),
]
panel.refresh(readings, signal_dbm_by_marker_id={1: -97.2})

signal_col = _TABLE_COLUMNS.index("Signal (dBm)")
assert panel._table.item(0, signal_col).text() == "-97.2"
assert panel._table.item(1, signal_col).text() == "--"
print("PASS")
```

Run: `python verify_signal_column.py`
Expected: `PASS`, no assertion errors. (If `EmitterReading`'s real constructor signature differs from this guess, adjust the script to match it - the point is reading the two cells back, not this exact constructor call.) Delete the script after it passes.

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/widgets/emitters_panel.py
git commit -m "feat: Signal (dBm) column in the Emitters tab"
```

---

### Task 6: Scenario save/load persistence and validation

**Files:**
- Modify: `fgcore/gui/main_window.py` (scenario save dict construction at line ~5870-5873, scenario load `_on_emitter_added` call at line ~6005-6010)
- Modify: `fgcore/mapping/scenario.py` (`_validate_emitter` at line ~120-137)

**Interfaces:**
- Consumes: `MapMarker`'s 8 new fields (Task 1), `_on_emitter_added`'s new `radar_rf_params` param (Task 4).

- [ ] **Step 1: Save the 8 fields to the scenario dict**

In `fgcore/gui/main_window.py`, find the emitter-save dict construction (currently ending with `"facing_deg": marker.facing_deg, "sector_width_deg": marker.sector_width_deg,`) and add a trailing line:

```python
                "transmit_power_dbm": marker.transmit_power_dbm, "antenna_gain_dbi": marker.antenna_gain_dbi,
                "frequency_mhz": marker.frequency_mhz, "pulse_width_us": marker.pulse_width_us,
                "pri_us": marker.pri_us, "receiver_bandwidth_mhz": marker.receiver_bandwidth_mhz,
                "noise_figure_db": marker.noise_figure_db, "system_losses_db": marker.system_losses_db,
```

- [ ] **Step 2: Load the 8 fields and build the `radar_rf_params` dict for `_on_emitter_added`**

Find the scenario-load `_on_emitter_added(...)` call (currently ending with `emitter.get("facing_deg"), emitter.get("sector_width_deg"),`) and change it to also build and pass a `radar_rf_params` dict:

```python
                rf_fields = {
                    "transmit_power_dbm": emitter.get("transmit_power_dbm"),
                    "antenna_gain_dbi": emitter.get("antenna_gain_dbi"),
                    "frequency_mhz": emitter.get("frequency_mhz"),
                    "pulse_width_us": emitter.get("pulse_width_us"),
                    "pri_us": emitter.get("pri_us"),
                    "receiver_bandwidth_mhz": emitter.get("receiver_bandwidth_mhz"),
                    "noise_figure_db": emitter.get("noise_figure_db"),
                    "system_losses_db": emitter.get("system_losses_db"),
                }
                radar_rf_params = rf_fields if rf_fields["transmit_power_dbm"] is not None else None

                self._on_emitter_added(
                    emitter["lat"], emitter["lon"], kind, emitter["name"],
                    emitter.get("range_km"), emitter.get("mast_height_agl_m"),
                    radar_preset_id, eoir_sensor_preset_id,
                    emitter.get("facing_deg"), emitter.get("sector_width_deg"),
                    radar_rf_params,
                )
```

(Insert the `rf_fields`/`radar_rf_params` lines immediately before the existing `self._on_emitter_added(` call, and add `radar_rf_params` as the new trailing argument to that call - do not otherwise change the existing arguments.)

- [ ] **Step 3: Validate all-8-or-none and basic sanity ranges in `scenario.py`**

In `fgcore/mapping/scenario.py`'s `_validate_emitter`, add this block right after the existing `facing_deg`/`sector_width_deg` validation loop (after its closing, before the `route = emitter.get("route")` line):

```python
    # transmit_power_dbm and friends: all-8-or-none (see docs/superpowers/
    # specs/2026-11-11-dbm-radar-link-budget-design.md section 5.2 - a
    # partially-filled set can't produce a real dBm number). Absent
    # entirely is valid (today's existing behavior, pre-dating this
    # feature); present, every one of the 8 must be numeric and present.
    rf_field_names = (
        "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us",
        "pri_us", "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
    )
    rf_values = {name: emitter.get(name) for name in rf_field_names}
    rf_present_count = sum(1 for v in rf_values.values() if v is not None)
    if 0 < rf_present_count < len(rf_field_names):
        errors.append(f"{prefix}: real-RF fields must all be present or all absent, not a partial set")
    elif rf_present_count == len(rf_field_names):
        for name, value in rf_values.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                errors.append(f"{prefix}: '{name}' must be numeric")
        if isinstance(rf_values["frequency_mhz"], (int, float)) and not isinstance(rf_values["frequency_mhz"], bool) and rf_values["frequency_mhz"] <= 0:
            errors.append(f"{prefix}: 'frequency_mhz' must be > 0")
        if isinstance(rf_values["pulse_width_us"], (int, float)) and not isinstance(rf_values["pulse_width_us"], bool) and rf_values["pulse_width_us"] <= 0:
            errors.append(f"{prefix}: 'pulse_width_us' must be > 0")
        if (
            isinstance(rf_values["pri_us"], (int, float)) and not isinstance(rf_values["pri_us"], bool)
            and isinstance(rf_values["pulse_width_us"], (int, float)) and not isinstance(rf_values["pulse_width_us"], bool)
            and rf_values["pri_us"] <= rf_values["pulse_width_us"]
        ):
            errors.append(f"{prefix}: 'pri_us' must be greater than 'pulse_width_us' (a pulse can't be longer than its own repetition interval)")
```

- [ ] **Step 4: Verify with a throwaway script**

Write `verify_scenario_rf.py` (repo root, delete after running):

```python
from fgcore.mapping.scenario import validate_scenario_dict

base_emitter = {"kind": "emitter_static", "name": "T", "lat": 12.9, "lon": 77.6}

def wrap(emitter):
    return {"version": 1, "emitters": [emitter], "waypoints": [], "patterns": []}

# All-8 present and valid -> no errors.
good = dict(base_emitter, transmit_power_dbm=80.0, antenna_gain_dbi=38.0, frequency_mhz=9500.0,
            pulse_width_us=1.0, pri_us=500.0, receiver_bandwidth_mhz=1.0, noise_figure_db=4.0, system_losses_db=0.0)
errors = validate_scenario_dict(wrap(good))
assert errors == [], errors

# Absent entirely -> no errors (backward compatible).
errors = validate_scenario_dict(wrap(dict(base_emitter)))
assert errors == [], errors

# Partial set -> an error.
partial = dict(base_emitter, transmit_power_dbm=80.0)
errors = validate_scenario_dict(wrap(partial))
assert any("all present or all absent" in e for e in errors), errors

# pri_us <= pulse_width_us -> an error.
bad_pri = dict(good, pri_us=0.5, pulse_width_us=1.0)
errors = validate_scenario_dict(wrap(bad_pri))
assert any("pri_us" in e and "pulse_width_us" in e for e in errors), errors

print("PASS")
```

Run: `python verify_scenario_rf.py`
Expected: `PASS`, no assertion errors. (If `validate_scenario_dict`'s real name/signature differs - check `fgcore/mapping/scenario.py`'s actual public functions first - adjust the script to match; the point is exercising `_validate_emitter` through whichever public entry point this module already offers, the same one the facing/sector plan's own Task 5 used.) Delete the script after it passes.

- [ ] **Step 5: Commit**

```bash
git add fgcore/gui/main_window.py fgcore/mapping/scenario.py
git commit -m "feat: save/load real-RF radar parameters in scenario files, with all-8-or-none validation"
```

---

### Task 7: Documentation

**Files:**
- Modify: `progress/HOW_TO_USE.md`
- Modify: `progress/PROGRESS_LOG.md`

**Interfaces:**
- Consumes: nothing (docs-only task, run last).

- [ ] **Step 1: Document the new behavior in `HOW_TO_USE.md`**

Read the file's existing Add Emitter dialog section (search for "Facing (deg)") and Emitters tab column section (search for "Detection %" / "EOIR %" - the same area Task 5 of the facing/sector plan documented). Add, in the same style as the existing facing/sector entries:
- A note on the Add Emitter dialog's new "Enable real-RF parameters" checkbox and its 8 fields, for every emitter kind including Airborne, unchecked by default (opt-in).
- A note on the new "Signal (dBm)" column: what it shows, when it's "--".
- A note that RCS presets now include 4 more entries (Bomber/Transport, Helicopter, UAV/Drone, Cruise missile) with finer 15-degree aspect resolution on all 7.

- [ ] **Step 2: Add a `PROGRESS_LOG.md` entry**

Read the file's most recent entry first to get today's real session number (do not guess - the last entry in this plan's own conversation history was session 105; confirm by reading the file). Add a new entry above it, dated today, summarizing: the new opt-in real-RF link-budget path, that it drives the existing unchanged Pd formula, the honest accounting of why real-RF ranges differ from the old abstract presets (shorter, single-pulse vs. assumed multi-pulse spec-sheet ranges), the 4 new RCS presets, and the new Signal (dBm) column. Follow this project's own established entry style (verbatim user quotes where applicable, specific file/function names, no vague summaries).

- [ ] **Step 3: Commit**

```bash
git add progress/HOW_TO_USE.md progress/PROGRESS_LOG.md
git commit -m "docs: document the dBm radar link-budget feature"
```
