"""Builds a PDW-compatible CSV (importable into Jaitra RF Studio's PDW
Studio - see docs/superpowers/specs/2026-11-12-pdw-export-design.md) from
a recorded Flight Log session: one chosen emitter's real transmit
parameters (from its MapMarker, see docs/superpowers/plans/2026-11-11-
dbm-radar-link-budget.md) plus that session's already-logged SUT/emitter
positions over time, resampled from the ~1Hz logging rate up to the
emitter's own real PRI.
"""
import csv
import math

from fgcore.los.detection import received_power_dbm_one_way
from fgcore.mapping.geo import haversine_distance_km


def _slant_range_km(lat1: float, lon1: float, alt1_m: float, lat2: float, lon2: float, alt2_m: float) -> float:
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
    available match), in time order. Empty if either input is empty.
    sut_rows are sqlite3.Row from fgcore.flightlog.database.
    fetch_session_samples (columns: wall_time, latitude_deg,
    longitude_deg, altitude_ft, ...). emitter_rows are sqlite3.Row from
    fetch_session_emitter_samples, already filtered by the caller to one
    marker_id (columns: wall_time, lat, lon, altitude_ft, ...)."""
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
    the timeline's own first point (0 at the first pulse). A timeline
    with fewer than 2 points (nothing to interpolate between) returns an
    empty list rather than guessing."""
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
