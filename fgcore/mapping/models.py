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
        """The object type's name shown everywhere in the GUI (Properties
        titles, status messages, the Emitters table, Platform Library rows,
        default object names). The same words Insert Object and the Object
        Browser use (insert_object_dialog.OBJECT_TYPES), so one object type
        never shows under two names. GUI text only: nothing stores or
        compares it, the enum value is what scenario files save."""
        return {
            MarkerKind.WAYPOINT: "Waypoint",
            MarkerKind.DESTINATION: "Destination",
            MarkerKind.AIRPORT: "Airport",
            MarkerKind.EMITTER_STATIC: "Facility",
            MarkerKind.EMITTER_AIRBORNE: "Aircraft",
            MarkerKind.EMITTER_MARINE: "Marine craft",
            MarkerKind.EMITTER_SHIP: "Ship",
        }[self]

    @property
    def plural_name(self) -> str:
        """display_name for more than one object, spelled out per kind
        because English plurals don't follow one rule ("Facilities",
        "Aircraft", "Marine craft")."""
        return {
            MarkerKind.WAYPOINT: "Waypoints",
            MarkerKind.DESTINATION: "Destinations",
            MarkerKind.AIRPORT: "Airports",
            MarkerKind.EMITTER_STATIC: "Facilities",
            MarkerKind.EMITTER_AIRBORNE: "Aircraft",
            MarkerKind.EMITTER_MARINE: "Marine craft",
            MarkerKind.EMITTER_SHIP: "Ships",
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
    facing_deg: float | None = None
    """The platform's own compass heading in degrees, 0=north: it orients
    the platform's 3D model and drives the Cross-Reference angle of
    arrival. None means no heading was set. Where a radar or sensor
    points is no longer stored here; each attachment carries its own
    pointing (ruling 16 of the attached-objects plan)."""
    viewshed: dict | None = None
    """E3: the 3D viewshed settings, {"on", "mode" ("sut", "msl", "agl"), "height_m"}; None = off."""
    description: str = ""
    """Free-text notes shown on the Properties window's Basic >
    Description page (sub-project D). Saved in scenario files for
    emitters; empty means none."""
    planned_route: "PlannedRoute | None" = None
    """An airborne emitter's planned route (fgcore/mapping/planned_route.py):
    flown from Start Scenario, back at its start after Reset to Start.
    None = no plan (the emitter only moves on live commands). Ignored for
    other kinds. A string annotation: importing planned_route here would
    be circular (planned_route -> emitters -> models)."""
    altitude_msl_m: float | None = None
    """A Facility's antenna altitude above sea level in metres, set on the
    Position page's "Fixed altitude above sea level". None = on the
    terrain plus mast_height_agl_m (the default)."""
    graphics: "ObjectGraphics | None" = None
    """The object's 2D/3D Graphics settings (fgcore/mapping/object_graphics.py):
    colour, show, label, symbol, line width, range contours. None = today's
    look. Display only."""
    id: int | None = None
