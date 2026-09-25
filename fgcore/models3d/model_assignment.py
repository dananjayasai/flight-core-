"""Data types for Stage 1c's per-kind 3D model assignment. See
docs/superpowers/specs/2026-09-25-stage-1c-custom-3d-models-design.md.
"""

from dataclasses import dataclass
from enum import Enum


class Scene3DActorKind(Enum):
    """The kinds of things the 3D view actually renders. Deliberately
    narrower than fgcore.mapping.models.MarkerKind: that enum also has
    WAYPOINT/DESTINATION/AIRPORT (2D-map-only, never shown in 3D) and no
    entry for the SUT at all (it isn't a MapMarker - MainWindow tracks it
    separately via its own telemetry state). The four EMITTER_* values
    share their string .value with MarkerKind's equivalent members
    on purpose, so converting between them is a plain value lookup.
    """

    SUT = "sut"
    EMITTER_STATIC = "emitter_static"
    EMITTER_AIRBORNE = "emitter_airborne"
    EMITTER_MARINE = "emitter_marine"
    EMITTER_SHIP = "emitter_ship"


@dataclass
class ModelAssignment:
    kind: Scene3DActorKind
    model_path: str
    scale: float = 1.0
    is_default: bool = True
