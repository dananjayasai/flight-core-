from dataclasses import dataclass
from enum import Enum


class MarkerKind(Enum):
    WAYPOINT = "waypoint"
    DESTINATION = "destination"
    SHIP = "ship"
    BOAT = "boat"
    EMITTER = "emitter"
    AIRPORT = "airport"

    @property
    def display_name(self) -> str:
        return {
            MarkerKind.WAYPOINT: "Waypoint",
            MarkerKind.DESTINATION: "Destination",
            MarkerKind.SHIP: "Ship",
            MarkerKind.BOAT: "Boat",
            MarkerKind.EMITTER: "Emitter",
            MarkerKind.AIRPORT: "Airport",
        }[self]


@dataclass
class MapMarker:
    kind: MarkerKind
    name: str
    lat: float
    lon: float
    range_km: float | None = None  # detection/range ring radius, emitters only
    id: int | None = None
