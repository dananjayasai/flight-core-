"""Scene3DBridge - the ONLY Python<->JS contact surface for the 3D view
(see architecture.md's "Python<->JS bridge" section). A thin relay, not
a second copy of application state: MainWindow pushes already-computed
positions through it exactly the same way it already pushes them to the
2D map's MapView, and scene.js does nothing but keep a per-entity
Cesium.Entity map in sync with whatever it's told.
"""

import json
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
    # Stage 1c: (kind_name, model_path, scale). kind_name matches
    # Scene3DActorKind's member NAME (e.g. "SUT", "EMITTER_STATIC") - the
    # same convention emitter_style_updated already uses for MarkerKind
    # (marker.kind.name, not .value - see main_window.py's
    # _refresh_markers), so scene.js's existing per-kind lookups extend
    # naturally rather than needing a second naming convention.
    model_assignment_changed = Signal(str, str, float)

    # JS -> Python: a model failed to load client-side in Cesium (e.g. bad
    # geometry Cesium itself rejects, even though it passed Python's own
    # format validation in model_manager.py) - surfaces the failure back
    # to whichever ModelAssignmentDialog triggered the import, instead of
    # it silently vanishing into the browser's own JS console.
    model_load_failed = Signal(str, str)  # (kind_name, error_message)

    # Set by MainWindow to self._model_manager.list_assignments (a
    # zero-arg callable) - mirrors the existing "inject a read-only state
    # provider, avoid a hard import dependency" pattern already used
    # elsewhere in this codebase (e.g. patterns_panel.py's own provider).
    model_assignments_provider = None
    # Stage 1d (line-of-sight): (entity_id_a, entity_id_b, visible,
    # elevation_deg, azimuth_deg, slant_range_km) - mirrors
    # fgcore.los.engine.AccessReading, pushed from MainWindow's own
    # throttled LOS check (see _LOS_CHECK_INTERVAL_SEC) rather than
    # computed here or in JS - this bridge stays a thin relay, same as
    # entity_updated/emitter_style_updated above.
    access_updated = Signal(str, str, bool, float, float, float)
    # entity_id_a - the SUT/emitter pair is no longer being tracked (one
    # side removed) - scene.js should remove any drawn access line for it.
    access_cleared = Signal(str, str)

    # JS -> Python. Stage 1d (line-of-sight) - stubbed for now so the
    # bridge's JS-facing shape is already stable before that work starts.
    @Slot(str, str, result=str)
    def request_los_check(self, entity_id_a: str, entity_id_b: str) -> str:
        return ""

    @Slot(str, str)
    def report_model_load_error(self, kind_name: str, message: str) -> None:
        self.model_load_failed.emit(kind_name, message)

    @Slot(result=str)
    def get_all_model_assignments(self) -> str:
        """JSON-encoded [{"kind": "SUT", "model_path": "...", "scale": 1.0}, ...].
        Called once by scene.js right after its own QWebChannel connects,
        so the 3D view's initial models don't depend on winning a race
        against MainWindow's own startup state (which could be pushed
        before or after JS's channel callback actually runs - QWebChannel
        connection is asynchronous on both sides)."""
        if self.model_assignments_provider is None:
            return "[]"
        assignments = self.model_assignments_provider()
        return json.dumps(
            [{"kind": a.kind.name, "model_path": a.model_path, "scale": a.scale} for a in assignments]
        )
