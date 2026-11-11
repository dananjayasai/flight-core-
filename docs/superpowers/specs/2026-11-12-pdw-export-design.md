# PDW Export for Jaitra RF Studio / Keysight N5193A UXG — Design Spec

**Status:** Draft, pending user review.

**Where this fits:** sub-project **3 of 4** in the larger initiative (user-approved order): (1) custom DTED/3D terrain for Karnataka [not started], (2) dBm radar link-budget modeling [SHIPPED, `docs/superpowers/plans/2026-11-11-dbm-radar-link-budget.md`], **(3) this spec**, (4) custom 3D aircraft/emitter models.

**User's own words (verbatim):** "we need to integrate all the radar data into the uxg through pwd format" / "check if we can do that we can make another tab for this" (superseded by this scoping work - no new tab needed, see §2) / "I need the full recorded-flight version now" (export must replay a whole recorded session's changing range/power, not a fixed snapshot) / a new button/right-click action on the Emitters tab row is the trigger.

## 1. What "UXG" actually is (resolved this session, not guessed)

`D:\Project jaitra\UXG app` is "Jaitra RF Studio" - the user's own real hardware-control software for the **Keysight N5193A agile RF signal generator** and X-Series signal analyzers. Its **PDW Studio** tab already:
- Imports pulse lists from **plain CSV with free-text headers** (`uxgapp/pdw_import.py`), auto-detecting columns by name/unit via an alias table (e.g. `"frequency"`, `"pw"`/`"pulse width"`, `"pri"`, `"amp"`/`"power dbm"`).
- Explicitly supports a **PRI-only column with no absolute TOA** - confirmed by reading the code: `"PRI only: TOA is the running sum, first pulse at 0"` (`uxgapp/pdw_import.py:438-442`).
- Explicitly supports an **absolute dBm power column**, auto-converting it to the relative dB the UXG hardware needs (against the column's own max value as reference) - confirmed in the same file's own docstring.
- Already builds the real 28-byte binary PDW/STRM file format and streams it to real hardware over LAN port 5033.

**This means FlightCore does not need to implement any binary PDW encoding, LAN streaming, or SCPI control.** Jaitra RF Studio already does all of that, well, and is the user's own separately-maintained project. FlightCore's entire job in this sub-project is: **produce a CSV file Jaitra RF Studio's existing importer can read**, built from a real recorded flight session.

## 2. Scope: no new tab, no live export - a recorded-session CSV export

The user's earlier "make another tab for this" idea is superseded: there is no new UI surface big enough to need a tab. The whole feature is one new dialog, triggered from a new **"Export PDW list..."** action on an Emitters-tab row (right-click, alongside existing per-row behavior), plus two new functions in `fgcore/los/detection.py` and one new module.

**In scope:** export a PDW-compatible CSV for one emitter from one previously recorded Flight Log session, built from that session's real logged SUT (`telemetry_samples`) and emitter (`emitter_samples`) positions over time, with power correctly varying as range varies throughout the session - not a fixed snapshot.

**Out of scope (deferred, flagged honestly, not silently assumed away):**
- Live/streaming export while a session is actively running (recorded-session-only for this sub-project).
- Terrain line-of-sight gating of the replay-derived power (the recorded session has no re-playable elevation-grid lookups attached to each historical tick) - free-space path loss by range is the dominant physical effect and is what this sub-project computes; terrain blocking during replay is a known, documented limitation, the same honesty standard as sub-project 2's single-pulse-vs-multi-pulse-integration note.
- A configurable SUT receive-antenna gain (no such setting exists anywhere in this app today) - defaults to 0 dBi (omnidirectional), documented as a simplification.
- Any change to the live detection tick, `fgcore/los/rwr.py`, or anything from sub-project 2 - this sub-project only *reads* already-persisted data (recorded telemetry/emitter samples, and the emitter's own real-RF `MapMarker` fields from sub-project 2) and writes a file. No schema migration is needed - every table this reads already exists with every column needed.

## 3. The physics: one-way link budget (different from sub-project 2's monostatic equation)

A PDW represents a pulse the SUT's own receiver would **intercept directly** from the emitter's transmission - the same physical direction as the existing "SUT RWR" one-way RF check (`fgcore/los/rwr.py`), **not** the monostatic reflection equation sub-project 2 added (which includes an RCS term and R⁴ falloff, because that one models a round-trip bounce off the SUT). A one-way link has no RCS term at all and falls off as R² (free-space path loss), not R⁴.

New function, `fgcore/los/detection.py` (additions only, nothing existing modified):

```python
def free_space_path_loss_db(range_km: float, frequency_mhz: float) -> float:
    """Standard free-space path loss, range in km and frequency in MHz:
    FSPL[dB] = 20*log10(range_km) + 20*log10(frequency_mhz) + 32.44
    (the well-known constant for these specific units). range_km is
    floored the same way received_power_dbm already floors range (a
    same-tick/same-row zero-range read must not raise ValueError from
    log10(0))."""
    range_km = max(range_km, 0.001)  # 1m floor, in km
    return 20 * math.log10(range_km) + 20 * math.log10(frequency_mhz) + 32.44


def received_power_dbm_one_way(
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float,
    range_km: float, system_losses_db: float, receiver_gain_dbi: float = 0.0,
) -> float:
    """One-way link budget (emitter transmits, SUT's receiver intercepts
    directly) - the physical mechanism a PDW represents, distinct from
    received_power_dbm's monostatic round-trip reflection equation above.
    Pr[dBm] = Pt + Gt + Gr - FSPL - L. receiver_gain_dbi defaults to 0.0
    (omnidirectional) - no SUT receive-antenna gain setting exists
    anywhere in this app today; see this spec's own scope section for why
    that's an accepted simplification, not an oversight."""
    return (
        transmit_power_dbm + antenna_gain_dbi + receiver_gain_dbi
        - free_space_path_loss_db(range_km, frequency_mhz) - system_losses_db
    )
```

## 4. The resampling algorithm: coarse 1Hz-ish recorded samples → a real kHz-rate pulse train

`emitter_samples`/`telemetry_samples` are logged roughly once a second (the existing per-emitter logging is "throttled to once a second," per `fgcore/gui/main_window.py`'s own comment at its logging call site). A real radar's PRI is far faster (e.g. 500µs = 2000 pulses/second). **One CSV row per logged sample would not be a real pulse train** - it would be a 1Hz envelope of power-over-time, not something a UXG hardware test can use.

**New module `fgcore/pdw_export.py`** (a focused file, not folded into `main_window.py`, matching this project's existing one-dialog-one-file / one-concern-one-module convention):

```python
"""Builds a PDW-compatible CSV (importable into Jaitra RF Studio's PDW
Studio - see docs/superpowers/specs/2026-11-12-pdw-export-design.md) from
a recorded Flight Log session: one chosen emitter's real transmit
parameters (from its MapMarker, sub-project 2) plus that session's
already-logged SUT/emitter positions over time, resampled from the
~1Hz logging rate up to the emitter's own real PRI.
"""
import csv
import math

from fgcore.los.detection import received_power_dbm_one_way


def _slant_range_km(lat1: float, lon1: float, alt1_m: float, lat2: float, lon2: float, alt2_m: float) -> float:
    from fgcore.mapping.geo import haversine_distance_km
    horizontal_km = haversine_distance_km(lat1, lon1, lat2, lon2)
    vertical_km = abs(alt1_m - alt2_m) / 1000.0
    return math.hypot(horizontal_km, vertical_km)


def build_power_timeline(
    sut_rows: list, emitter_rows: list,
    transmit_power_dbm: float, antenna_gain_dbi: float, frequency_mhz: float, system_losses_db: float,
) -> list[tuple[float, float]]:
    """Returns [(wall_time, received_power_dbm), ...] - one point per
    emitter_rows entry (each matched to the SUT row with the CLOSEST
    wall_time - a nearest-neighbor match, not interpolated; the SUT's own
    position between logged ticks isn't recorded, so this is the best
    available match), in time order. Empty if either input is empty."""
    if not sut_rows or not emitter_rows:
        return []
    timeline = []
    for erow in emitter_rows:
        srow = min(sut_rows, key=lambda s: abs(s["wall_time"] - erow["wall_time"]))
        range_km = _slant_range_km(
            erow["lat"], erow["lon"], (erow["altitude_ft"] or 0.0) * 0.3048,
            srow["latitude_deg"], srow["longitude_deg"], (srow["altitude_ft"] or 0.0) * 0.3048,
        )
        power_dbm = received_power_dbm_one_way(
            transmit_power_dbm, antenna_gain_dbi, frequency_mhz, range_km, system_losses_db,
        )
        timeline.append((erow["wall_time"], power_dbm))
    return timeline


def resample_to_pulses(timeline: list[tuple[float, float]], pri_us: float) -> list[tuple[float, float]]:
    """Expands a coarse (wall_time, power_dbm) timeline into individual
    pulses spaced pri_us microseconds apart, linearly interpolating power
    between the two surrounding timeline points for each pulse's exact
    moment. Returns [(toa_us, power_dbm), ...] with toa_us relative to
    the timeline's own first point (0 at the first pulse). Empty
    timeline (fewer than 2 points - nothing to interpolate between)
    returns an empty list rather than guessing."""
    if len(timeline) < 2:
        return []
    t0 = timeline[0][0]
    t_end = timeline[-1][0]
    pri_s = pri_us / 1e6
    pulses = []
    t = t0
    idx = 0
    while t <= t_end:
        while idx < len(timeline) - 2 and timeline[idx + 1][0] < t:
            idx += 1
        (ta, pa), (tb, pb) = timeline[idx], timeline[idx + 1]
        frac = 0.0 if tb == ta else (t - ta) / (tb - ta)
        frac = max(0.0, min(1.0, frac))
        power = pa + frac * (pb - pa)
        pulses.append(((t - t0) * 1e6, power))
        t += pri_s
    return pulses


def write_pdw_csv(path: str, pulses: list[tuple[float, float]], frequency_mhz: float, pulse_width_us: float) -> None:
    """Writes the CSV Jaitra RF Studio's pdw_import.py reads: TOA (us),
    Frequency (MHz), PW (us), Amp (dBm) - header text matches that
    module's own README-quoted examples exactly, so its alias matching
    needs no manual column-mapping confirmation on import."""
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["TOA (us)", "Frequency (MHz)", "PW (us)", "Amp (dBm)"])
        for toa_us, power_dbm in pulses:
            writer.writerow([f"{toa_us:.3f}", frequency_mhz, pulse_width_us, f"{power_dbm:.2f}"])
```

**Note on row count**: a real PRI (sub-millisecond) over a multi-minute session produces tens of thousands to low-millions of CSV rows. This is physically correct (Jaitra RF Studio's own README states it sustains up to 750k PDW/s over LAN), not a bug - documented in HOW_TO_USE.md so it isn't mistaken for one.

## 5. UI: the export dialog

New file `fgcore/gui/widgets/export_pdw_dialog.py`, modeled directly on `ReplayPanel`'s existing session-picker pattern (`fgcore/gui/widgets/replay_panel.py`) - same `QComboBox` + `Refresh` button shape, not a new pattern:

- **Session** combo (populated the same way `ReplayPanel.set_sessions` already is - `fgcore.flightlog.database.list_sessions`), **Refresh** button.
- A read-only label showing the chosen emitter's name/kind (passed in at construction - the dialog opens already scoped to the emitter the user right-clicked, it doesn't also need an emitter picker).
- **Export** button, disabled until a session is picked; on click, emits `export_requested(session_id: int)`.

Triggered from the Emitters tab: a new context-menu action **"Export PDW list..."** on a row, enabled only when that marker's `transmit_power_dbm` is not `None` (same all-8-set real-RF-path gate as sub-project 2 - a legacy-path emitter has no real Pt/frequency/etc. to export). Disabled (with a tooltip explaining why) otherwise, rather than hidden - consistent with this project's existing "show why it's unavailable" convention elsewhere (e.g. Start Scenario's own disabled-state tooltips).

`MainWindow`'s handler for `export_requested`:
1. Fetches `fetch_session_samples(conn, session_id)` (SUT) and `fetch_session_emitter_samples(conn, session_id)` filtered to this marker's id (the existing function returns every marker in the session; filter client-side - no new DB query needed).
2. Calls `build_power_timeline`, then `resample_to_pulses` with the marker's own `pri_us`, then prompts for a save path (`QFileDialog.getSaveFileName`, default extension `.csv`) and calls `write_pdw_csv`.
3. Reports row count and the chosen path in the status bar (e.g. "Exported 48,213 PDWs to scenario_export.csv") - large counts are expected, not hidden.
4. If the session has zero logged samples for this marker (never appeared while that session was recorded), or fewer than 2 (not enough to interpolate between), shows a clear message instead of writing an empty/misleading file.

## 6. Out of scope for this sub-project

- Live/streaming export (future addition, needs its own design - this sub-project is recorded-session-only, per the user's explicit "full recorded-flight version" ask being about *replaying a recording*, not live streaming).
- Terrain LOS gating of the exported power (§2).
- A configurable SUT receive-antenna gain setting (§2) - `receiver_gain_dbi` defaults to 0.0 in code, not exposed in any dialog yet.
- Multi-emitter export in one file (one emitter per export, matching the one-row-right-click trigger - exporting several emitters' interleaved pulses into one file is a real, separate feature, not needed for a first working integration).
- Any change to Jaitra RF Studio itself - that project is untouched; this sub-project only produces a file in a format it already reads.
