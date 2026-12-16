"""The 3D beam volumes (plan ruling 1): the same attachment maths the 2D
map's wedges use (fov_wedge, beam_direction, scan_coverage,
sensor_boresight, beamwidths_deg), extended with elevation, as the
viewer's state.beams entries.

Per enabled attachment:
- radar with a sector antenna narrower than all-round: a "sector" of
  that width, from the horizon to the zenith (centre elevation 45, half
  45), as the 2D wedge but in 3D;
- radar with a pattern antenna: a "cone" of its -3 dB beamwidths where
  the beam points now (nothing when the beam is all-round or its target
  is unknown), plus for a rotating or sector-scanning beam a faint
  "sector" over its whole scan at the beam's elevation;
- sensor: a "cone" of its half angle (rectangular: a "sector" of its
  horizontal by vertical half angles) along its boresight; nothing for a
  180 degree cone or an unknown boresight.
Cones wider than 89.9 degrees are drawn at 89.9 (a wider "cone" isn't a
cone)."""

from fgcore.antennas.patterns import beamwidths_deg
from fgcore.attachments.model import FOV_CONIC, Attachment, AttachmentType, AntennaSettings
from fgcore.los.attachment_detection import (
    EndState, antenna_frequency_mhz, beam_direction, boresight_elevation, fov_wedge, is_pattern_antenna,
    is_scanning, scan_coverage, sensor_boresight,
)

RADAR_COLOUR = [0.95, 0.3, 0.25]
SENSOR_COLOUR = [0.3, 0.85, 0.55]
_MAX_CONE_HALF_DEG = 89.9
# A sector antenna covers the sky above its sector: horizon (0) to zenith (90).
_SECTOR_EL_CENTRE_DEG = 45.0
_SECTOR_EL_HALF_DEG = 45.0


def _shape(owner_id: str, attachment_id: int, shape: str, faint: bool, az: float, half_az: float, el: float,
           half_el: float, range_m: float, colour: list[float]) -> dict:
    """One state.beams entry, angles rounded to 0.001 degree."""
    return {"owner_id": owner_id, "attachment_id": attachment_id, "shape": shape, "faint": faint,
            "az_deg": round(az % 360.0, 3), "half_az_deg": round(half_az, 3), "el_deg": round(el, 3),
            "half_el_deg": round(half_el, 3), "range_m": float(range_m), "colour": colour}


def _radar_shapes(owner_id: str, attachment: Attachment, observer: EndState, now_s: float,
                  ref_az_el: tuple[float, float] | None, antenna: AntennaSettings | None, radius_m: float) -> list[dict]:
    """A radar's volumes (see the module docstring). antenna is the
    resolved antenna (None: the radar's own embedded antenna)."""
    settings = attachment.radar
    resolved = antenna if antenna is not None else settings.antenna
    if not is_pattern_antenna(resolved):
        wedge = fov_wedge(attachment, observer, now_s, ref_az_el, antenna)
        if wedge is None:
            return []
        return [_shape(owner_id, attachment.id, "sector", False, wedge[0], wedge[1], _SECTOR_EL_CENTRE_DEG,
                       _SECTOR_EL_HALF_DEG, radius_m, RADAR_COLOUR)]
    try:
        direction = beam_direction(resolved, observer, now_s, ref_az_el)
        az_bw, el_bw = beamwidths_deg(resolved, antenna_frequency_mhz(settings, resolved))
    except (ValueError, OverflowError, ZeroDivisionError):
        return []  # values the pattern maths can't take: the 2D map draws nothing either
    shapes = []
    if direction is not None and az_bw < 360.0:
        shapes.append(_shape(owner_id, attachment.id, "cone", False, direction[0],
                             min(az_bw / 2.0, _MAX_CONE_HALF_DEG), direction[1],
                             min(el_bw / 2.0, _MAX_CONE_HALF_DEG), radius_m, RADAR_COLOUR))
    if is_scanning(resolved):
        coverage = scan_coverage(resolved, observer)
        if coverage is not None:
            shapes.append(_shape(owner_id, attachment.id, "sector", True, coverage[0], coverage[1],
                                 boresight_elevation(resolved), min(el_bw / 2.0, 90.0), radius_m, RADAR_COLOUR))
    return shapes


def _sensor_shapes(owner_id: str, attachment: Attachment, observer: EndState, now_s: float,
                   ref_az_el: tuple[float, float] | None, radius_m: float) -> list[dict]:
    """A sensor's field of view (see the module docstring)."""
    settings = attachment.sensor
    boresight = sensor_boresight(attachment, observer, now_s, ref_az_el)
    if boresight is None:
        return []
    az, el = boresight
    if settings.fov_shape == FOV_CONIC:
        if settings.cone_half_angle_deg >= 180.0:
            return []
        half = min(settings.cone_half_angle_deg, _MAX_CONE_HALF_DEG)
        return [_shape(owner_id, attachment.id, "cone", False, az, half, el, half, radius_m, SENSOR_COLOUR)]
    return [_shape(owner_id, attachment.id, "sector", False, az, settings.horizontal_half_angle_deg, el,
                   settings.vertical_half_angle_deg, radius_m, SENSOR_COLOUR)]


def beam_shapes(owner_id: str, attachment: Attachment, observer: EndState, now_s: float,
                ref_az_el: tuple[float, float] | None, antenna: AntennaSettings | None,
                radius_m: float) -> list[dict]:
    """Every state.beams entry for one attachment on its owner (owner_id
    "sut" or the marker id) at observer, at FlightCore's simulation time
    now_s. ref_az_el is its track or targeted target's direction (None when
    unknown); radius_m is how far the volume reaches. Disabled attachments
    and types other than radar and sensor give []."""
    if not attachment.enabled or attachment.id is None:
        return []
    if attachment.type is AttachmentType.RADAR:
        return _radar_shapes(owner_id, attachment, observer, now_s, ref_az_el, antenna, radius_m)
    if attachment.type is AttachmentType.SENSOR:
        return _sensor_shapes(owner_id, attachment, observer, now_s, ref_az_el, radius_m)
    return []
