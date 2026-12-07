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
    radar_preset_id: str | None = None
    """Which fgcore.los.radar_presets.RADAR_PRESETS entry this emitter
    uses as a detector - None means no detection modeling (geometric LOS
    only), the default for backward compatibility with markers placed
    before this field existed."""
    radar_preset_overrides: dict | None = None
    """Optional per-field overrides on top of the named preset - stored
    but not yet editable from any dialog (see this plan's Task 9 - a
    custom-parameter editing UI is deferred, YAGNI until a real need
    shows up)."""
    eoir_sensor_preset_id: str | None = None
    """Which fgcore.los.eoir_presets.EOIR_SENSOR_PRESETS entry this
    emitter uses as an EOIR sensor - None means no EOIR detection
    modeling (the default, for backward compatibility with markers
    placed before this field existed). Independent of radar_preset_id -
    an emitter can have a radar preset, an EOIR sensor preset, both, or
    neither."""
    facing_deg: float | None = None
    """Compass bearing this emitter's own sensor faces, 0=north -
    Static/Marine/Ship only (Airborne uses its own tracked heading_deg
    instead, see MainWindow._airborne_emitter_state; this field is
    always None for an Airborne marker). None means omnidirectional -
    the default, for backward compatibility with every emitter placed
    before this field existed, and for any emitter whose sector was
    never narrowed."""
    sector_width_deg: float | None = None
    """Full angular width of this emitter's field of regard, centered
    on facing_deg - e.g. 120 covers 60 degrees either side. None (or a
    missing facing_deg) means omnidirectional, matching today's
    existing behavior exactly. Static/Marine/Ship only, same convention
    as facing_deg above."""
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
    id: int | None = None
