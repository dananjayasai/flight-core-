"""Aircraft antenna array geometry - see
docs/superpowers/specs/2026-09-29-antenna-array-geometry-design.md.

Gives any aircraft-type entity (the SUT, or an airborne emitter) an
8-antenna RWR-style array: pure geometry answering "which octant covers
this bearing, and does that octant's dorsal/ventral elevation limit
block this elevation." No detection physics, no GUI - deliberately no
Qt/PySide6 import, same isolation as fgcore/los/detection.py, so this
is testable without a QApplication.

Ring layout (8 octants, each 45 deg wide, centered on the aircraft's own
heading): octant 0 = nose (0 deg), then every 45 deg around the full
circle - 1=045, 2=090, 3=135, 4=180 (tail), 5=225, 6=270, 7=315.
Dorsal (top-mounted, blind below) and ventral (belly-mounted, blind
above) alternate starting at the nose: even octant index = dorsal, odd =
ventral. This specific alternating pattern was confirmed with the user
during brainstorming (see the design spec's own "Antenna geometry"
section) - it produces a deliberately asymmetric blind-zone pattern,
not a symmetric one.
"""

from dataclasses import dataclass

from fgcore.los.engine import elevation_angle_deg
from fgcore.mapping.geo import angle_diff_deg, haversine_distance_km, initial_bearing_deg

NUM_OCTANTS = 8
OCTANT_WIDTH_DEG = 360.0 / NUM_OCTANTS  # 45.0
# First-pass default, not a measured/textbook value - see the design
# spec's "Known limitations" section. A dorsal antenna sees down to
# (and including) this many degrees below local horizontal; a ventral
# antenna sees up to (and including) this many degrees above it.
ELEVATION_BLIND_CUTOFF_DEG = 60.0


@dataclass(frozen=True)
class AntennaCoverageResult:
    """The result of asking one aircraft's antenna array whether it has
    geometric line of sight to some bearing/elevation. This is pure
    geometry - it says nothing about whether a signal would actually be
    strong enough to detect there (a separate, later sub-project's job).

    octant_index: 0-7, 0 = nose - see this module's own top docstring
    for the ring order.
    is_dorsal: True = top-mounted (blind below), False = ventral (blind
    above).
    has_line_of_sight: False when the target's elevation falls in this
    octant's blind cone.
    """

    octant_index: int
    is_dorsal: bool
    has_line_of_sight: bool


def octant_is_dorsal(octant_index: int) -> bool:
    """Even-indexed octants (0, 2, 4, 6 - nose/090/180/270) are dorsal;
    odd-indexed (1, 3, 5, 7 - 045/135/225/315) are ventral. See this
    module's own top docstring for why this specific alternating
    pattern (confirmed with the user during brainstorming, not an
    arbitrary implementation choice)."""
    return octant_index % 2 == 0


def resolve_octant(aircraft_heading_deg: float, target_bearing_deg: float) -> int:
    """Which of the 8 octants target_bearing_deg falls into, relative to
    the aircraft's own heading. 0 = nose-centered octant.

    angle_diff_deg returns a signed value in (-180, 180]; folding that
    into [0, 360) before dividing by OCTANT_WIDTH_DEG and rounding to
    the nearest octant center correctly bins a relative bearing of, say,
    22.4 deg into octant 0 and 22.6 deg into octant 1, since each octant
    spans +/-22.5 deg around its center.
    """
    relative_bearing_deg = angle_diff_deg(aircraft_heading_deg, target_bearing_deg) % 360.0
    return round(relative_bearing_deg / OCTANT_WIDTH_DEG) % NUM_OCTANTS


def _has_line_of_sight(is_dorsal: bool, elevation_deg: float) -> bool:
    """Whether this octant's dorsal/ventral elevation limit currently
    blocks elevation_deg. Both boundaries are inclusive (>=/<=, not a
    strict >/<), matching fgcore/los/engine.py's own existing convention
    for its equivalent boundary (visible = actual_elevation >=
    required_elevation)."""
    if is_dorsal:
        return elevation_deg >= -ELEVATION_BLIND_CUTOFF_DEG
    return elevation_deg <= ELEVATION_BLIND_CUTOFF_DEG


def antenna_coverage(
    aircraft_lat: float,
    aircraft_lon: float,
    aircraft_height_m: float,
    aircraft_heading_deg: float,
    target_lat: float,
    target_lon: float,
    target_height_m: float,
) -> AntennaCoverageResult:
    """Resolves which octant covers the bearing to (target_lat,
    target_lon) from the aircraft's position and heading, and whether
    that octant's dorsal/ventral elevation limit currently blocks the
    target's actual elevation angle.

    Bearing and elevation are computed fresh here from lat/lon/height,
    never from an existing AccessReading - see the design spec's
    "Bearing/elevation convention" section for why: AccessReading's own
    azimuth_deg points in different directions depending on which of
    fgcore.los.engine's two check functions produced it, an
    inconsistency the radar detection engine's aspect-angle calculation
    already had to work around once (see
    docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md).
    """
    target_bearing_deg = initial_bearing_deg(aircraft_lat, aircraft_lon, target_lat, target_lon)
    range_km = haversine_distance_km(aircraft_lat, aircraft_lon, target_lat, target_lon)
    range_m = range_km * 1000.0
    # elevation_angle_deg has its own range_m<=0 shortcut that returns a
    # flat 90.0 ("trivially visible") - that's the right call for its
    # other caller, a fixed-distance-zero LOS check, but wrong here: a
    # target directly overhead vs. directly underneath the aircraft both
    # have range_m == 0 (same lat/lon), yet must resolve to opposite
    # elevations (+90 vs -90) for the dorsal/ventral blind-cone check to
    # mean anything. Bypass that shortcut ourselves for this one caller
    # and derive elevation directly from the height difference's sign.
    if range_m <= 0:
        if target_height_m > aircraft_height_m:
            elevation_deg = 90.0
        elif target_height_m < aircraft_height_m:
            elevation_deg = -90.0
        else:
            elevation_deg = 0.0
    else:
        elevation_deg = elevation_angle_deg(aircraft_height_m, target_height_m, range_m)

    octant_index = resolve_octant(aircraft_heading_deg, target_bearing_deg)
    is_dorsal = octant_is_dorsal(octant_index)
    return AntennaCoverageResult(
        octant_index=octant_index,
        is_dorsal=is_dorsal,
        has_line_of_sight=_has_line_of_sight(is_dorsal, elevation_deg),
    )
