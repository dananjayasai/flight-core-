from dataclasses import dataclass
from enum import Enum


class MarkerKind(Enum):
    WAYPOINT = "waypoint"
    DESTINATION = "destination"
    AIRPORT = "airport"
    # The four emitter types the user can add via the map's right-click
    # menu - see fgcore/gui/widgets/emitters_panel.py and
    # certification/requirements/BASELINE_REQUIREMENTS.md (REQ-EM-*) for
    # the range/AOA computation these feed. EMITTER_AIRBORNE additionally
    # gets a live FlightGear presence (see fgcore/autopilot/controller.py's
    # airborne-emitter methods) - the others are map-only.
    EMITTER_STATIC = "emitter_static"
    EMITTER_AIRBORNE = "emitter_airborne"
    EMITTER_MARINE = "emitter_marine"
    EMITTER_SHIP = "emitter_ship"

    @property
    def display_name(self) -> str:
        return {
            MarkerKind.WAYPOINT: "Waypoint",
            MarkerKind.DESTINATION: "Destination",
            MarkerKind.AIRPORT: "Airport",
            MarkerKind.EMITTER_STATIC: "Static Emitter",
            MarkerKind.EMITTER_AIRBORNE: "Airborne Emitter",
            MarkerKind.EMITTER_MARINE: "Marine Emitter",
            MarkerKind.EMITTER_SHIP: "Ship Emitter",
        }[self]

    @property
    def is_emitter(self) -> bool:
        return self in (
            MarkerKind.EMITTER_STATIC,
            MarkerKind.EMITTER_AIRBORNE,
            MarkerKind.EMITTER_MARINE,
            MarkerKind.EMITTER_SHIP,
        )


@dataclass
class MapMarker:
    kind: MarkerKind
    name: str
    lat: float
    lon: float
    range_km: float | None = None  # detection/range ring radius, emitters only
    # Antenna/mast height above ground, emitters only - needed for real
    # line-of-sight math (an Az-El horizon mask implicitly assumes 0m AGL
    # without this). None (waypoints/destinations/airports, or an emitter
    # placed before this field existed) means "unknown" - LOS falls back
    # to the flat-earth simple mode for that emitter rather than guessing.
    mast_height_agl_m: float | None = None
    id: int | None = None
