"""One-way RWR (Radar Warning Receiver) link physics - sub-project B2 of
the three-part RWR decomposition (B1: fgcore.los.antenna_array's pure
octant/blind-cone geometry, shipped; B3: a circular RWR-scope UI widget,
not yet built). See docs/superpowers/specs/2026-09-30-rwr-link-physics-design.md
for the full design.

This is a genuinely different physical mechanism from
fgcore.los.detection's monostatic (reflection-based) detection
probability: a passive receiver just needs a transmitted signal to arrive
above its sensitivity threshold, so power falls off as 1/R^2 (not the
monostatic case's 1/R^4), which - under this project's existing
simplification of a fixed transmit strength and fixed receiver
sensitivity - collapses to a flat maximum range with no continuous
detection-probability curve. Detection here is binary: threshold-crossed
or not.

No Qt import - pure Python, same pattern as fgcore.los.detection and
fgcore.los.antenna_array, trivially testable without a QApplication.
"""

from dataclasses import dataclass

from fgcore.los.antenna_array import antenna_coverage
from fgcore.los.elevation_grid import ElevationGrid
from fgcore.los.engine import check_access_straight_line
from fgcore.los.radar_presets import RadarPreset
from fgcore.mapping.geo import haversine_distance_km


@dataclass(frozen=True)
class RwrResult:
    """Binary one-way passive-detection result for one direction (one
    receiver, one transmitter). Distinct from, and independent of, the
    monostatic Detection % result - a pair can have any combination of
    the two (e.g. RWR-detected but not yet reflection-detected, or vice
    versa)."""

    detected: bool
    octant_index: int       # which of the receiver's 8 antennas this bearing falls in (fgcore.los.antenna_array)
    slant_range_km: float


def check_rwr_detection(
    receiver_lat: float,
    receiver_lon: float,
    receiver_height_m: float,
    receiver_heading_deg: float,
    transmitter_lat: float,
    transmitter_lon: float,
    transmitter_height_m: float,
    transmitter_preset: RadarPreset,
    elevation_grid: ElevationGrid,
) -> RwrResult:
    """One direction of RWR detection: does an antenna array mounted on
    the receiver pick up the transmitter's signal, given transmitter_preset
    (the TRANSMITTING side's own radar preset - its intercept_range_km is
    how far ITS transmission can be heard, regardless of which side is
    physically the SUT). Call once with (SUT, emitter, emitter's own
    preset) for "SUT detects emitter", and once with (emitter, SUT,
    the sut_radar_preset_id setting's preset) for "emitter detects SUT" -
    this function makes no assumption about which side is the SUT.

    detected = terrain LOS visible (radio-horizon-correct as of the
    check_access_straight_line fix) AND the receiver's antenna array has
    line of sight to the transmitter's bearing/elevation (B1) AND the
    transmitter is within its own preset's intercept_range_km."""
    terrain_reading = check_access_straight_line(
        receiver_lat, receiver_lon, receiver_height_m,
        transmitter_lat, transmitter_lon, transmitter_height_m,
        elevation_grid,
    )
    coverage = antenna_coverage(
        receiver_lat, receiver_lon, receiver_height_m, receiver_heading_deg,
        transmitter_lat, transmitter_lon, transmitter_height_m,
    )
    slant_range_km = haversine_distance_km(receiver_lat, receiver_lon, transmitter_lat, transmitter_lon)
    detected = (
        terrain_reading.visible
        and coverage.has_line_of_sight
        and slant_range_km <= transmitter_preset.intercept_range_km
    )
    return RwrResult(detected=detected, octant_index=coverage.octant_index, slant_range_km=slant_range_km)
