"""Platform Profiles - each emitter kind's bundled defaults: which 3D model
FlightGear shows for it, and which radar/EOIR sensor preset a newly placed
emitter of that kind starts with. The STK-style idea of a platform that
carries its own signature, applied per kind.

Stored in the model_assignments table (one row per kind, keyed by
MarkerKind.value); a kind with no row uses default_profile(). Holds one
persistent sqlite3 connection for its lifetime, the same pattern
fgcore/mapping/marker_store.py's MarkerStore uses.

The SUT is deliberately not here: its 3D model is the launched FlightGear
aircraft itself, and its signature presets live in AppSettingsStore (see
fgcore/los/sut_platform_presets.py for its own bundling).
"""

from dataclasses import dataclass

from fgcore.flightlog import database
from fgcore.los.eoir_presets import EOIR_SIGNATURE_PRESETS
from fgcore.los.rcs_presets import RCS_PRESETS, SCENARIO_RCS_ID
from fgcore.mapping.models import MarkerKind
from fgcore.platform_models.generate_static_emitter import ASSET_PATH as STATIC_EMITTER_MODEL_PATH

EMITTER_KINDS = (
    MarkerKind.EMITTER_STATIC,
    MarkerKind.EMITTER_AIRBORNE,
    MarkerKind.EMITTER_MARINE,
    MarkerKind.EMITTER_SHIP,
)
# The kinds FlightGear shows as fixed "placed objects" (see
# flightcore_emitters.nas's flightcore_init_placed_pool). Airborne has its
# own moving-slot mechanism and its model path comes from the existing
# "Emitter model" setting instead (AppSettingsStore.get_emitter_model_path).
PLACED_KINDS = (MarkerKind.EMITTER_STATIC, MarkerKind.EMITTER_MARINE, MarkerKind.EMITTER_SHIP)

# Static ships with FlightCore's own generated ground radar; every other
# kind defaults to no model (Marine/Ship stay map-only, today's behavior,
# until a model is chosen in the Platform Library dialog).
_DEFAULT_MODEL_PATHS = {MarkerKind.EMITTER_STATIC: str(STATIC_EMITTER_MODEL_PATH)}

# Each platform type's target signature for "SUT radar/sensor detects this
# platform" (attached objects C1): (RCS preset, IR signature preset).
# Aircraft default to a small fighter. Facility, Ship and Marine craft use
# the largest RCS preset and the large-aircraft IR signature until ground
# and sea signature presets exist (a known simplification, spec 1.3).
DEFAULT_SIGNATURES = {
    MarkerKind.EMITTER_AIRBORNE: ("Small fighter", "Small aircraft"),
    MarkerKind.EMITTER_STATIC: ("Bomber/Transport", "Large aircraft"),
    MarkerKind.EMITTER_SHIP: ("Bomber/Transport", "Large aircraft"),
    MarkerKind.EMITTER_MARINE: ("Bomber/Transport", "Large aircraft"),
}


@dataclass
class PlatformProfile:
    kind: MarkerKind
    # Absolute path to an .ac file, or a path relative to FG_ROOT (e.g.
    # "Models/Maritime/...xml"). "" = no FlightGear model for this kind.
    # Unused for Airborne (see PLACED_KINDS' comment).
    model_path: str = ""
    radar_preset_id: str | None = None
    eoir_preset_id: str | None = None
    # This platform type's target signatures (DEFAULT_SIGNATURES): the RCS
    # and IR signature preset the SUT's radar/sensor sees it as.
    rcs_preset_id: str = ""
    ir_signature_preset_id: str = ""


def default_profile(kind: MarkerKind) -> PlatformProfile:
    rcs, ir = DEFAULT_SIGNATURES[kind]
    return PlatformProfile(
        kind=kind, model_path=_DEFAULT_MODEL_PATHS.get(kind, ""), rcs_preset_id=rcs, ir_signature_preset_id=ir,
    )


class PlatformProfileStore:
    def __init__(self, db_path):
        self._conn = database.connect(db_path)

    def get(self, kind: MarkerKind) -> PlatformProfile:
        """The saved profile for this kind, or its default if none saved.
        A row still marked is_default takes the CURRENT default model path
        rather than the stored one (the bundled Static model's path is
        absolute, so a project folder that moved since saving would
        otherwise leave a dead path); the presets always come from the row."""
        for row in database.list_model_assignments(self._conn):
            if row["kind"] == kind.value:
                # NULL or an id no longer in the preset tables falls back
                # to this kind's default signature.
                default_rcs, default_ir = DEFAULT_SIGNATURES[kind]
                rcs = row["rcs_preset_id"] if row["rcs_preset_id"] in (*RCS_PRESETS, SCENARIO_RCS_ID) else default_rcs
                ir = row["ir_signature_preset_id"] if row["ir_signature_preset_id"] in EOIR_SIGNATURE_PRESETS else default_ir
                return PlatformProfile(
                    kind=kind,
                    model_path=default_profile(kind).model_path if row["is_default"] else row["model_path"],
                    radar_preset_id=row["radar_preset_id"],
                    eoir_preset_id=row["eoir_preset_id"],
                    rcs_preset_id=rcs,
                    ir_signature_preset_id=ir,
                )
        return default_profile(kind)

    def list_profiles(self) -> list[PlatformProfile]:
        """One profile per emitter kind, in EMITTER_KINDS order."""
        return [self.get(kind) for kind in EMITTER_KINDS]

    def save(self, profile: PlatformProfile) -> None:
        """Writes this kind's row (scale is always 1.0 - FlightGear model
        placement has no scale property; is_default records whether the
        model path is still the bundled default)."""
        database.upsert_model_assignment(
            self._conn, profile.kind.value, profile.model_path, 1.0,
            profile.model_path == default_profile(profile.kind).model_path,
            radar_preset_id=profile.radar_preset_id, eoir_preset_id=profile.eoir_preset_id,
            rcs_preset_id=profile.rcs_preset_id, ir_signature_preset_id=profile.ir_signature_preset_id,
        )

    def close(self) -> None:
        self._conn.close()
