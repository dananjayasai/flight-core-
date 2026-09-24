"""Scene3DBridge - the ONLY Python<->JS contact surface for the 3D view
(see architecture.md's "Python<->JS bridge" section). A thin relay, not
a second copy of application state: MainWindow pushes already-computed
positions through it exactly the same way it already pushes them to the
2D map's MapView, and scene.js does nothing but keep a per-entity
Cesium.Entity map in sync with whatever it's told.
"""

from PySide6.QtCore import QObject, Signal, Slot


class Scene3DBridge(QObject):
    # Python -> JS. (entity_id, lat, lon, altitude_ft, heading_deg, bank_deg, pitch_deg)
    entity_updated = Signal(str, float, float, float, float, float, float)
    entity_removed = Signal(str)
    # (entity_id, marker_kind_name, range_km) - an emitter's coverage-range
    # ring, pushed separately from entity_updated's per-tick position/
    # attitude since kind/range change far less often (only on add/edit,
    # via MainWindow._refresh_markers) than position does. range_km <= 0
    # means "no ring" (kind has no configured range).
    emitter_style_updated = Signal(str, str, float)
    # (marker_kind_name, model_path) - Stage 1c, not used yet.
    model_assignment_changed = Signal(str, str)

    # JS -> Python. Stage 1d (line-of-sight) - stubbed for now so the
    # bridge's JS-facing shape is already stable before that work starts.
    @Slot(str, str, result=str)
    def request_los_check(self, entity_id_a: str, entity_id_b: str) -> str:
        return ""
