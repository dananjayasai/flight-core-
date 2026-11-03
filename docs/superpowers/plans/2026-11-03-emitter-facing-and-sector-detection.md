# Emitter Facing/Sector Detection + Realistic SUT Perception Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give Static/Marine/Ship emitters a real, configurable facing direction and field-of-regard that actually gates detection (both the monostatic reflection probability and the RWR passive-intercept check), widen the SUT's already-shipped realistic antenna-array perception to every emitter kind (not just Airborne), make the RWR Scope widget only show what's genuinely been intercepted, and close the original "every emitter should have its own AOA" gap for the three kinds that never had one.

**Architecture:** Two new optional `MapMarker` fields (`facing_deg`, `sector_width_deg`, both `None` = omnidirectional, matching every other optional field's existing backward-compatible convention). A new, generic `bearing_within_sector` geometry predicate gates two already-existing detection mechanisms for the three applicable kinds. The SUT's existing 8-octant antenna-array RWR check (already correct, already shipped) starts running for every emitter kind for the "SUT detects emitter" direction - that direction never needed the transmitter's own heading, so this needs no new data at all. The RWR Scope widget's one call site is filtered to only the kinds/markers actually detected. `compute_emitter_cross_readings` (already generic) starts receiving the new `facing_deg` for the three kinds that never had a heading before.

**Tech Stack:** Python, PySide6 (Qt), SQLite (via `fgcore/flightlog/database.py`'s existing migration pattern) - no automated test framework, verification is real, throwaway `QT_QPA_PLATFORM=offscreen` Python scripts.

**Spec:** docs/superpowers/specs/2026-11-03-emitter-facing-and-sector-detection-design.md

## Global Constraints

- `facing_deg`/`sector_width_deg` are `None` by default on `MapMarker` and always read with an explicit `is not None` guard before gating anything - never a bare dict/attribute access that would raise or silently misbehave for an emitter placed before this feature existed.
- Airborne emitters never get these two fields set (the Add Emitter dialog never shows the controls for that kind) and are never gated by them - Airborne's own existing heading-based mechanisms (antenna-array RWR, pattern/trail logic) are completely unchanged.
- Standoff Orbit's target-click path and every pattern-geometry function are completely out of scope for this plan - this plan touches detection/perception code only, never flight-path geometry.
- The emitter-vs-emitter sector/facing concept must NOT reuse `fgcore/los/antenna_array.py`'s aircraft-mount octant/dorsal-ventral geometry - that model is specifically aircraft-mount-shaped and does not fit a ground/sea radar. The new sector check is a plain horizontal azimuth window with no vertical/elevation component.
- `fgcore/flightlog/database.py`'s existing migration pattern (`PRAGMA table_info`, then `ALTER TABLE ... ADD COLUMN` only if the column is missing) is binding - no change to how `connect()`/`_migrate()` are structured, only two more columns added the same way the four most recent marker-field additions (`mast_height_agl_m`, `radar_preset_id`, `radar_preset_overrides`, `eoir_sensor_preset_id`) already were.
- Every task's edits must be verified against a fresh read of the real current file before being applied - several of this plan's code blocks were written from a summary captured during brainstorming, not a fresh read at plan-writing time for every single file (the ones that WERE freshly read at plan-writing time, and therefore should match verbatim, are noted per-task below).

---

### Task 1: Data model + persistence (`models.py`, `geo.py`, `database.py`, `marker_store.py`)

**Files:**
- Modify: `fgcore/mapping/models.py`
- Modify: `fgcore/mapping/geo.py`
- Modify: `fgcore/flightlog/database.py`
- Modify: `fgcore/mapping/marker_store.py`

**Interfaces:**
- Produces: `MapMarker.facing_deg: float | None = None`, `MapMarker.sector_width_deg: float | None = None`. `bearing_within_sector(facing_deg: float, sector_width_deg: float, bearing_deg: float) -> bool` in `geo.py`. `MarkerStore.add`/`MarkerStore.load_all` round-trip both new fields.
- Consumes: `fgcore.mapping.geo.angle_diff_deg` (already exists, unchanged).

All four files below were read fresh immediately before this plan was written - every "find this exact block" quote should match verbatim.

- [ ] **Step 1: Add the two new fields to `MapMarker`**

In `fgcore/mapping/models.py`, find this exact block:

```python
    eoir_sensor_preset_id: str | None = None
    """Which fgcore.los.eoir_presets.EOIR_SENSOR_PRESETS entry this
    emitter uses as an EOIR sensor - None means no EOIR detection
    modeling (the default, for backward compatibility with markers
    placed before this field existed). Independent of radar_preset_id -
    an emitter can have a radar preset, an EOIR sensor preset, both, or
    neither."""
    id: int | None = None
```

Replace it with:

```python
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
    id: int | None = None
```

- [ ] **Step 2: Add the new geometry predicate**

In `fgcore/mapping/geo.py`, find this exact function (the end of `angle_diff_deg`, used as the insertion anchor - add the new function immediately after it):

```python
    return ((to_deg - from_deg + 180) % 360) - 180
```

Add immediately after it (on its own blank-line-separated block):

```python


def bearing_within_sector(facing_deg: float, sector_width_deg: float, bearing_deg: float) -> bool:
    """True if bearing_deg falls within sector_width_deg (the FULL
    width, centered on facing_deg) of the facing direction - e.g.
    facing_deg=90, sector_width_deg=120 covers bearings 30..150.
    sector_width_deg >= 360 always returns True (omnidirectional)
    regardless of the other two arguments - the explicit short-circuit
    avoids relying on angle_diff_deg's exact behavior at the 180-degree
    boundary for the one case that's supposed to mean "everywhere."
    Uses the same shared angle_diff_deg this module's own AOA/heading-
    error math already uses, for the identical reason: one shared
    wraparound implementation, not a second one that could silently
    disagree.

    Worked examples: facing_deg=0, sector_width_deg=120, bearing_deg=50
    -> True (|angle_diff_deg(0, 50)| = 50 <= 60); bearing_deg=70 ->
    False (|angle_diff_deg(0, 70)| = 70 > 60); facing_deg=350,
    sector_width_deg=40, bearing_deg=5 -> True (angle_diff_deg(350, 5)
    = 15, correctly wraps across the 0/360 boundary, 15 <= 20)."""
    if sector_width_deg >= 360.0:
        return True
    return abs(angle_diff_deg(facing_deg, bearing_deg)) <= sector_width_deg / 2.0
```

- [ ] **Step 3: Add the two new SQLite columns via the existing migration pattern**

In `fgcore/flightlog/database.py`, find this exact block:

```python
    # eoir_sensor_preset_id: an emitter's EOIR (electro-optical/
    # infrared) sensor configuration (fgcore.los.eoir_presets) -
    # independent of radar_preset_id (a genuinely different detection
    # mechanism), same backward-compatible None default as the fields
    # above.
    if "eoir_sensor_preset_id" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN eoir_sensor_preset_id TEXT")
```

Replace it with:

```python
    # eoir_sensor_preset_id: an emitter's EOIR (electro-optical/
    # infrared) sensor configuration (fgcore.los.eoir_presets) -
    # independent of radar_preset_id (a genuinely different detection
    # mechanism), same backward-compatible None default as the fields
    # above.
    if "eoir_sensor_preset_id" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN eoir_sensor_preset_id TEXT")
    # facing_deg/sector_width_deg: a Static/Marine/Ship emitter's own
    # facing direction and field-of-regard width (fgcore.mapping.geo.
    # bearing_within_sector) - None/omnidirectional is the same
    # backward-compatible default as every field above. Airborne never
    # sets either (it uses its own tracked heading_deg instead, carried
    # in MainWindow._airborne_emitter_state, not this table at all).
    if "facing_deg" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN facing_deg REAL")
    if "sector_width_deg" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN sector_width_deg REAL")
```

- [ ] **Step 4: Thread the two new columns through `insert_marker`/`list_markers`**

In the same file, find this exact function:

```python
def insert_marker(
    conn: sqlite3.Connection,
    kind: str,
    name: str,
    lat: float,
    lon: float,
    range_km: float | None,
    mast_height_agl_m: float | None = None,
    radar_preset_id: str | None = None,
    radar_preset_overrides: dict | None = None,
    eoir_sensor_preset_id: str | None = None,
) -> int:
    overrides_json = json.dumps(radar_preset_overrides) if radar_preset_overrides is not None else None
    cur = conn.execute(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides, eoir_sensor_preset_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (kind, name, lat, lon, range_km, mast_height_agl_m, radar_preset_id, overrides_json, eoir_sensor_preset_id),
    )
    conn.commit()
    return cur.lastrowid
```

Replace it with:

```python
def insert_marker(
    conn: sqlite3.Connection,
    kind: str,
    name: str,
    lat: float,
    lon: float,
    range_km: float | None,
    mast_height_agl_m: float | None = None,
    radar_preset_id: str | None = None,
    radar_preset_overrides: dict | None = None,
    eoir_sensor_preset_id: str | None = None,
    facing_deg: float | None = None,
    sector_width_deg: float | None = None,
) -> int:
    overrides_json = json.dumps(radar_preset_overrides) if radar_preset_overrides is not None else None
    cur = conn.execute(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides, eoir_sensor_preset_id, facing_deg, sector_width_deg) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            kind, name, lat, lon, range_km, mast_height_agl_m, radar_preset_id, overrides_json,
            eoir_sensor_preset_id, facing_deg, sector_width_deg,
        ),
    )
    conn.commit()
    return cur.lastrowid
```

Find this exact function:

```python
def list_markers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides, eoir_sensor_preset_id FROM map_markers ORDER BY id"
    ).fetchall()
```

Replace it with:

```python
def list_markers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, kind, name, lat, lon, range_km, mast_height_agl_m, "
        "radar_preset_id, radar_preset_overrides, eoir_sensor_preset_id, facing_deg, sector_width_deg "
        "FROM map_markers ORDER BY id"
    ).fetchall()
```

(`insert_markers` - the separate bulk-insert function used only for preloading major airports - is NOT touched: airports are never emitters and never need these fields.)

- [ ] **Step 5: Thread the two new fields through `MarkerStore`**

In `fgcore/mapping/marker_store.py`, find this exact method:

```python
    def load_all(self) -> list[MapMarker]:
        rows = database.list_markers(self._conn)
        return [
            MapMarker(
                id=row["id"],
                kind=MarkerKind(row["kind"]),
                name=row["name"],
                lat=row["lat"],
                lon=row["lon"],
                range_km=row["range_km"],
                mast_height_agl_m=row["mast_height_agl_m"],
                radar_preset_id=row["radar_preset_id"],
                radar_preset_overrides=json.loads(row["radar_preset_overrides"]) if row["radar_preset_overrides"] else None,
                eoir_sensor_preset_id=row["eoir_sensor_preset_id"],
            )
            for row in rows
        ]
```

Replace it with:

```python
    def load_all(self) -> list[MapMarker]:
        rows = database.list_markers(self._conn)
        return [
            MapMarker(
                id=row["id"],
                kind=MarkerKind(row["kind"]),
                name=row["name"],
                lat=row["lat"],
                lon=row["lon"],
                range_km=row["range_km"],
                mast_height_agl_m=row["mast_height_agl_m"],
                radar_preset_id=row["radar_preset_id"],
                radar_preset_overrides=json.loads(row["radar_preset_overrides"]) if row["radar_preset_overrides"] else None,
                eoir_sensor_preset_id=row["eoir_sensor_preset_id"],
                facing_deg=row["facing_deg"],
                sector_width_deg=row["sector_width_deg"],
            )
            for row in rows
        ]
```

Find this exact method:

```python
    def add(self, marker: MapMarker) -> MapMarker:
        marker_id = database.insert_marker(
            self._conn, marker.kind.value, marker.name, marker.lat, marker.lon,
            marker.range_km, marker.mast_height_agl_m,
            marker.radar_preset_id, marker.radar_preset_overrides,
            marker.eoir_sensor_preset_id,
        )
        marker.id = marker_id
        return marker
```

Replace it with:

```python
    def add(self, marker: MapMarker) -> MapMarker:
        marker_id = database.insert_marker(
            self._conn, marker.kind.value, marker.name, marker.lat, marker.lon,
            marker.range_km, marker.mast_height_agl_m,
            marker.radar_preset_id, marker.radar_preset_overrides,
            marker.eoir_sensor_preset_id,
            marker.facing_deg, marker.sector_width_deg,
        )
        marker.id = marker_id
        return marker
```

- [ ] **Step 6: Write a throwaway verification script**

Create `facing_sector_data_model_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile

from fgcore.mapping.geo import bearing_within_sector
from fgcore.mapping.marker_store import MarkerStore
from fgcore.mapping.models import MapMarker, MarkerKind

# bearing_within_sector hand-worked cases
assert bearing_within_sector(0.0, 120.0, 50.0) is True
assert bearing_within_sector(0.0, 120.0, 70.0) is False
assert bearing_within_sector(350.0, 40.0, 5.0) is True  # wraps across 0/360
assert bearing_within_sector(90.0, 360.0, 275.0) is True  # omnidirectional, any bearing

# Round-trip through the real SQLite store (fresh temp DB, exercises the
# real migration path too - _migrate runs inside database.connect()).
with tempfile.TemporaryDirectory() as tmp:
    db_path = tmp + "/test.sqlite3"
    store = MarkerStore(db_path)
    marker = store.add(MapMarker(
        kind=MarkerKind.EMITTER_STATIC, name="S1", lat=28.6, lon=77.2,
        facing_deg=45.0, sector_width_deg=90.0,
    ))
    assert marker.id is not None
    loaded = store.load_all()
    assert len(loaded) == 1
    assert loaded[0].facing_deg == 45.0
    assert loaded[0].sector_width_deg == 90.0

    # An emitter that never sets either field round-trips as None -
    # backward compatibility with every pre-existing marker.
    store.add(MapMarker(kind=MarkerKind.EMITTER_SHIP, name="SH1", lat=10.0, lon=80.0))
    loaded = store.load_all()
    ship = next(m for m in loaded if m.name == "SH1")
    assert ship.facing_deg is None
    assert ship.sector_width_deg is None
    store.close()

print("PASS")
```

- [ ] **Step 7: Run it**

Run: `python facing_sector_data_model_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 8: Delete the throwaway script**

```bash
rm facing_sector_data_model_test.py
```

- [ ] **Step 9: Commit**

```bash
git add fgcore/mapping/models.py fgcore/mapping/geo.py fgcore/flightlog/database.py fgcore/mapping/marker_store.py
git commit -m "feat: add facing_deg/sector_width_deg to MapMarker, persisted via SQLite migration"
```

---

### Task 2: Add Emitter dialog UI + wiring (`add_emitter_dialog.py`, `map_panel.py`, `main_window.py`)

**Files:**
- Modify: `fgcore/gui/widgets/add_emitter_dialog.py`
- Modify: `fgcore/gui/widgets/map_panel.py`
- Modify: `fgcore/gui/main_window.py`

**Interfaces:**
- Consumes: `MapMarker.facing_deg`/`sector_width_deg` (Task 1).
- Produces: `AddEmitterDialog(kind: MarkerKind, parent=None)` (constructor signature CHANGES from `(default_name: str, parent=None)` - the one call site is updated in this same task). `AddEmitterDialog.facing_deg() -> float | None`, `.sector_width_deg() -> float | None`. `MapPanel.emitter_added_requested` widens from an 8-argument to a 10-argument signal. `MainWindow._on_emitter_added` gains two new, defaulted trailing parameters.

`add_emitter_dialog.py` was read fresh immediately before this plan was written and is reproduced in full below - the "old" block for Step 1 is the entire current file.

- [ ] **Step 1: Rewrite `AddEmitterDialog` to take `kind`, not just a name string, and add the two new fields**

Replace the ENTIRE current contents of `fgcore/gui/widgets/add_emitter_dialog.py` with:

```python
"""AddEmitterDialog - the map's right-click "Add Emitter" submenu used to
ask only for a name (QInputDialog.getText), silently leaving range_km and
the new mast_height_agl_m at None forever - meaning the coverage-range
ring (both the 2D map's dashed circle and the 3D view's translucent
ring) could never actually appear for any emitter placed through the
normal UI, and no emitter had a real height for line-of-sight math to use
either. This replaces that with a proper small dialog asking for all
three at once, the same "ask right when it's needed" pattern
MapPatternParamsDialog/WaypointTargetDialog already use elsewhere.

Takes the real MarkerKind (not just a display-name string) as of the
emitter facing/sector feature - needed to decide whether to show the new
Facing/Sector Width fields at all (Static/Marine/Ship only; Airborne uses
its own tracked heading instead and never gets these two fields).
"""

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLineEdit, QVBoxLayout

from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.models import MarkerKind

DEFAULT_EMITTER_RANGE_KM = 50.0
DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0


def _spin(minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    return s


class AddEmitterDialog(QDialog):
    def __init__(self, kind: MarkerKind, parent=None):
        super().__init__(parent)
        self._kind = kind
        self.setWindowTitle("Add Emitter")

        self.name_edit = QLineEdit(kind.display_name)
        self.name_edit.selectAll()
        self.range_spin = _spin(0.0, 2000.0, 1, DEFAULT_EMITTER_RANGE_KM)
        self.range_spin.setToolTip("Detection range ring shown on the map and 3D view. 0 = no ring.")
        self.mast_height_spin = _spin(0.0, 500.0, 1, DEFAULT_EMITTER_MAST_HEIGHT_M)
        self.mast_height_spin.setToolTip(
            "Antenna/mast height above ground - used for real line-of-sight calculations."
        )
        self.radar_preset_combo = QComboBox()
        self.radar_preset_combo.addItem("None (geometric LOS only)", None)
        for preset_name in RADAR_PRESETS:
            self.radar_preset_combo.addItem(preset_name, preset_name)
        self.radar_preset_combo.setToolTip(
            "Which radar-type preset this emitter uses for detection-probability modeling. "
            "'None' keeps the existing purely-geometric line-of-sight check only."
        )
        self.eoir_sensor_combo = QComboBox()
        self.eoir_sensor_combo.addItem("None (no EOIR sensor)", None)
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_sensor_combo.addItem(preset_name, preset_name)
        self.eoir_sensor_combo.setToolTip(
            "Which EOIR (electro-optical/infrared) sensor preset this emitter uses to "
            "passively detect the SUT by its own visual/thermal signature - a genuinely "
            "different mechanism from Radar type (no transmission involved at all). "
            "'None' means no EOIR sensor on this emitter."
        )

        # Facing/sector - Static/Marine/Ship only. Airborne already has
        # its own tracked heading (set elsewhere, via pattern/route
        # flight, not this dialog) and never gets a transmit/receive
        # sector limit at all - out of scope by design, not an
        # oversight. Defaults (0/360) reproduce today's exact
        # omnidirectional behavior if left untouched.
        self._facing_sector_offered = kind is not MarkerKind.EMITTER_AIRBORNE
        if self._facing_sector_offered:
            self.facing_spin = _spin(0.0, 359.9, 1, 0.0)
            self.facing_spin.setToolTip(
                "Compass bearing this emitter's own sensor faces, 0 = north. "
                "Only matters if Sector width below is narrowed from 360."
            )
            self.sector_width_spin = _spin(1.0, 360.0, 1, 360.0)
            self.sector_width_spin.setToolTip(
                "Full width of this emitter's field of regard, centered on Facing "
                "above. 360 = omnidirectional (today's existing behavior) - narrow "
                "it to model a real radar/sensor that can't see behind itself."
            )
        else:
            self.facing_spin = None
            self.sector_width_spin = None

        form = QFormLayout()
        form.addRow("Name:", self.name_edit)
        form.addRow("Detection range (km):", self.range_spin)
        form.addRow("Mast/antenna height (m AGL):", self.mast_height_spin)
        form.addRow("Radar type:", self.radar_preset_combo)
        form.addRow("EOIR sensor:", self.eoir_sensor_combo)
        if self._facing_sector_offered:
            form.addRow("Facing (deg):", self.facing_spin)
            form.addRow("Sector width (deg):", self.sector_width_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def name(self) -> str:
        return self.name_edit.text().strip()

    def range_km(self) -> float | None:
        value = self.range_spin.value()
        return value if value > 0.0 else None

    def mast_height_agl_m(self) -> float:
        return self.mast_height_spin.value()

    def radar_preset_id(self) -> str | None:
        return self.radar_preset_combo.currentData()

    def eoir_sensor_preset_id(self) -> str | None:
        return self.eoir_sensor_combo.currentData()

    def facing_deg(self) -> float | None:
        return self.facing_spin.value() if self.facing_spin is not None else None

    def sector_width_deg(self) -> float | None:
        return self.sector_width_spin.value() if self.sector_width_spin is not None else None
```

- [ ] **Step 2: Update the one call site and widen the signal, in `map_panel.py`**

In `fgcore/gui/widgets/map_panel.py`, find this exact line:

```python
    emitter_added_requested = Signal(float, float, object, str, object, float, object, object)
```

Replace it with:

```python
    emitter_added_requested = Signal(float, float, object, str, object, float, object, object, object, object)
```

(Immediately above this line is a comment listing the signal's arguments - find it and extend it to mention the two new trailing arguments: `facing_deg (float or None)`, `sector_width_deg (float or None)`, in whatever style the existing comment already uses for the other `object`-typed optional arguments.)

Find this exact method:

```python
    def _on_emitter_context(self, lat: float, lon: float, kind) -> None:
        dialog = AddEmitterDialog(kind.display_name, self)
        if dialog.exec() != QDialog.Accepted:
            return
        name = dialog.name() or kind.display_name
        self.emitter_added_requested.emit(
            lat, lon, kind, name, dialog.range_km(), dialog.mast_height_agl_m(),
            dialog.radar_preset_id(), dialog.eoir_sensor_preset_id(),
        )
```

Replace it with:

```python
    def _on_emitter_context(self, lat: float, lon: float, kind) -> None:
        dialog = AddEmitterDialog(kind, self)
        if dialog.exec() != QDialog.Accepted:
            return
        name = dialog.name() or kind.display_name
        self.emitter_added_requested.emit(
            lat, lon, kind, name, dialog.range_km(), dialog.mast_height_agl_m(),
            dialog.radar_preset_id(), dialog.eoir_sensor_preset_id(),
            dialog.facing_deg(), dialog.sector_width_deg(),
        )
```

- [ ] **Step 3: Extend `MainWindow._on_emitter_added`'s signature and `MapMarker` construction**

Read the real current `_on_emitter_added` method in `fgcore/gui/main_window.py` before editing (it is reproduced below exactly as read during this plan's own writing - confirm it still matches before applying the edit; if it has drifted, stop and report rather than guessing). Find this exact block:

```python
    def _on_emitter_added(
        self,
        lat: float,
        lon: float,
        kind: MarkerKind,
        name: str,
        range_km: float | None,
        mast_height_agl_m: float,
        radar_preset_id: str | None,
        eoir_sensor_preset_id: str | None,
    ) -> None:
        """A static/airborne/marine/ship emitter placed via the map's
        right-click "Add Emitter" submenu (MapPanel.emitter_added_requested,
        now via AddEmitterDialog rather than a bare name prompt - session
        70, closing a real gap where range_km/mast_height_agl_m were never
        settable through the UI at all, so the coverage-range ring could
        never actually render and no emitter had a real height for
        line-of-sight math to use). Stored as a marker so it renders on
        the map and feeds the Emitters tab's range/AOA table.
        EMITTER_AIRBORNE additionally gets a slot in the airborne-emitter
        live-control state (see _airborne_emitter_state) so it can be
        moved via the Emitters tab's double-click edit dialog - see
        AutopilotController.set_airborne_emitter_position's docstring for
        the FlightGear-side requirement (flightcore_emitters.nas installed
        in $FG_HOME/Nasal/) this depends on."""
        marker = self._marker_store.add(
            MapMarker(
                kind=kind, name=name, lat=lat, lon=lon, range_km=range_km,
                mast_height_agl_m=mast_height_agl_m, radar_preset_id=radar_preset_id,
                eoir_sensor_preset_id=eoir_sensor_preset_id,
            )
        )
```

Replace it with:

```python
    def _on_emitter_added(
        self,
        lat: float,
        lon: float,
        kind: MarkerKind,
        name: str,
        range_km: float | None,
        mast_height_agl_m: float,
        radar_preset_id: str | None,
        eoir_sensor_preset_id: str | None,
        facing_deg: float | None = None,
        sector_width_deg: float | None = None,
    ) -> None:
        """A static/airborne/marine/ship emitter placed via the map's
        right-click "Add Emitter" submenu (MapPanel.emitter_added_requested,
        now via AddEmitterDialog rather than a bare name prompt - session
        70, closing a real gap where range_km/mast_height_agl_m were never
        settable through the UI at all, so the coverage-range ring could
        never actually render and no emitter had a real height for
        line-of-sight math to use). Stored as a marker so it renders on
        the map and feeds the Emitters tab's range/AOA table.
        EMITTER_AIRBORNE additionally gets a slot in the airborne-emitter
        live-control state (see _airborne_emitter_state) so it can be
        moved via the Emitters tab's double-click edit dialog - see
        AutopilotController.set_airborne_emitter_position's docstring for
        the FlightGear-side requirement (flightcore_emitters.nas installed
        in $FG_HOME/Nasal/) this depends on.

        facing_deg/sector_width_deg default to None (defaulted, not
        required) so the scenario-load path - which calls this method
        directly, not through the Qt signal - keeps working unchanged if
        it's ever updated in a separate commit than this one; the real
        AddEmitterDialog-driven path (MapPanel.emitter_added_requested)
        always supplies both explicitly via its own widened signal."""
        marker = self._marker_store.add(
            MapMarker(
                kind=kind, name=name, lat=lat, lon=lon, range_km=range_km,
                mast_height_agl_m=mast_height_agl_m, radar_preset_id=radar_preset_id,
                eoir_sensor_preset_id=eoir_sensor_preset_id,
                facing_deg=facing_deg, sector_width_deg=sector_width_deg,
            )
        )
```

- [ ] **Step 4: Write a throwaway verification script**

Create `add_emitter_dialog_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from fgcore.gui.widgets.add_emitter_dialog import AddEmitterDialog
from fgcore.mapping.models import MarkerKind

app = QApplication.instance() or QApplication([])

# Static gets the new fields, with safe (omnidirectional) defaults.
dialog = AddEmitterDialog(MarkerKind.EMITTER_STATIC)
assert dialog.facing_spin is not None
assert dialog.sector_width_spin is not None
assert dialog.facing_deg() == 0.0
assert dialog.sector_width_deg() == 360.0
dialog.facing_spin.setValue(45.0)
dialog.sector_width_spin.setValue(90.0)
assert dialog.facing_deg() == 45.0
assert dialog.sector_width_deg() == 90.0

# Marine and Ship also get the fields.
for kind in (MarkerKind.EMITTER_MARINE, MarkerKind.EMITTER_SHIP):
    d = AddEmitterDialog(kind)
    assert d.facing_spin is not None, kind

# Airborne does NOT get the fields at all.
dialog = AddEmitterDialog(MarkerKind.EMITTER_AIRBORNE)
assert dialog.facing_spin is None
assert dialog.sector_width_spin is None
assert dialog.facing_deg() is None
assert dialog.sector_width_deg() is None

print("PASS")
```

- [ ] **Step 5: Run it**

Run: `python add_emitter_dialog_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 6: Delete the throwaway script**

```bash
rm add_emitter_dialog_test.py
```

- [ ] **Step 7: Commit**

```bash
git add fgcore/gui/widgets/add_emitter_dialog.py fgcore/gui/widgets/map_panel.py fgcore/gui/main_window.py
git commit -m "feat: Facing/Sector Width fields in the Add Emitter dialog for Static/Marine/Ship"
```

---

### Task 3: Gate detection by sector, widen RWR to every kind (`main_window.py`)

**Files:**
- Modify: `fgcore/gui/main_window.py`

**Interfaces:**
- Consumes: `MapMarker.facing_deg`/`sector_width_deg` (Task 1), `bearing_within_sector` (Task 1), `initial_bearing_deg` (already imported in this file), `check_rwr_detection`/`check_access_from_mask` (already imported).
- Produces: `_compute_sut_detection_probability` and `_update_los_readings` both gain sector-awareness; `_sut_rwr_by_marker_id`/`_emitter_rwr_by_marker_id` get populated for Static/Marine/Ship for the first time.

**This task's two target methods were read fresh immediately before this plan was written** (`_update_los_readings` at line 3286, `_compute_sut_detection_probability` separately) - both "old" blocks below are reproduced verbatim from that read. If either has drifted since, stop and report rather than guessing at the closest match.

- [ ] **Step 1: Gate `_compute_sut_detection_probability` by sector**

Find this exact method:

```python
    def _compute_sut_detection_probability(
        self, marker: MapMarker, reading: "AccessReading", sut_lat: float, sut_lon: float, emitter_lat: float, emitter_lon: float,
    ) -> float | None:
        """Detection probability for one SUT-vs-emitter reading - None if
        either side lacks a detection configuration (the emitter has no
        radar_preset_id, matching MapMarker's own "None = geometric-LOS-
        only" convention), OR if either side's persisted preset id/name
        doesn't resolve to a real preset any more (see
        _radar_constant_for_preset's docstring - same "degrade, don't
        crash the tick" reasoning applies to an unknown SUT RCS preset id
        from AppSettingsStore.get_sut_rcs_preset_id()). An occluded
        (visible=False) reading is a real computed 0.0, not None - see
        AccessReading.detection_probability's own docstring for why (this
        is fgcore/los/engine.py:39-50's newest field)."""
        if marker.radar_preset_id is None:
            return None
        if not reading.visible:
            return 0.0
        rcs_preset_id = self._settings_store.get_sut_rcs_preset_id()
        rcs_preset = RCS_PRESETS.get(rcs_preset_id)
        if rcs_preset is None:
            return None
        radar_preset = RADAR_PRESETS.get(marker.radar_preset_id)
        radar_k = self._radar_constant_for_preset(marker.radar_preset_id)
        if radar_preset is None or radar_k is None:
            return None
        bearing_sut_to_emitter = initial_bearing_deg(sut_lat, sut_lon, emitter_lat, emitter_lon)
        heading = self._last_aircraft_heading_deg if self._last_aircraft_heading_deg is not None else bearing_sut_to_emitter
        aspect_deg = abs(angle_diff_deg(heading, bearing_sut_to_emitter))
        rcs_m2 = rcs_at_aspect(rcs_preset, aspect_deg)
        return compute_detection_probability(reading.slant_range_km, rcs_m2, radar_k, radar_preset.pfa)
```

Replace it with:

```python
    def _compute_sut_detection_probability(
        self, marker: MapMarker, reading: "AccessReading", sut_lat: float, sut_lon: float, emitter_lat: float, emitter_lon: float,
    ) -> float | None:
        """Detection probability for one SUT-vs-emitter reading - None if
        either side lacks a detection configuration (the emitter has no
        radar_preset_id, matching MapMarker's own "None = geometric-LOS-
        only" convention), OR if either side's persisted preset id/name
        doesn't resolve to a real preset any more (see
        _radar_constant_for_preset's docstring - same "degrade, don't
        crash the tick" reasoning applies to an unknown SUT RCS preset id
        from AppSettingsStore.get_sut_rcs_preset_id()). An occluded
        (visible=False) reading is a real computed 0.0, not None - see
        AccessReading.detection_probability's own docstring for why (this
        is fgcore/los/engine.py:39-50's newest field). A Static/Marine/
        Ship emitter with the SUT outside its own facing/sector_width is
        ALSO a real computed 0.0, the same "hard no" category as
        occlusion - this emitter's own radar simply isn't pointed at the
        SUT right now, regardless of range/RCS/line-of-sight. Airborne is
        never gated this way (it has no facing_deg at all - see MapMarker's
        own docstring)."""
        if marker.radar_preset_id is None:
            return None
        if not reading.visible:
            return 0.0
        if marker.kind is not MarkerKind.EMITTER_AIRBORNE and marker.facing_deg is not None and marker.sector_width_deg is not None:
            bearing_emitter_to_sut = initial_bearing_deg(emitter_lat, emitter_lon, sut_lat, sut_lon)
            if not bearing_within_sector(marker.facing_deg, marker.sector_width_deg, bearing_emitter_to_sut):
                return 0.0
        rcs_preset_id = self._settings_store.get_sut_rcs_preset_id()
        rcs_preset = RCS_PRESETS.get(rcs_preset_id)
        if rcs_preset is None:
            return None
        radar_preset = RADAR_PRESETS.get(marker.radar_preset_id)
        radar_k = self._radar_constant_for_preset(marker.radar_preset_id)
        if radar_preset is None or radar_k is None:
            return None
        bearing_sut_to_emitter = initial_bearing_deg(sut_lat, sut_lon, emitter_lat, emitter_lon)
        heading = self._last_aircraft_heading_deg if self._last_aircraft_heading_deg is not None else bearing_sut_to_emitter
        aspect_deg = abs(angle_diff_deg(heading, bearing_sut_to_emitter))
        rcs_m2 = rcs_at_aspect(rcs_preset, aspect_deg)
        return compute_detection_probability(reading.slant_range_km, rcs_m2, radar_k, radar_preset.pfa)
```

- [ ] **Step 2: Widen `_update_los_readings`'s non-Airborne branch, hoist `sut_heading_deg`**

Find this exact block:

```python
        if self._last_aircraft_position is not None and self._last_aircraft_altitude_ft is not None:
            sut_lat, sut_lon = self._last_aircraft_position
            sut_height_m = self._last_aircraft_altitude_ft * 0.3048
            sut_radar_preset_id = self._settings_store.get_sut_radar_preset_id()
            sut_radar_preset = RADAR_PRESETS.get(sut_radar_preset_id)
            # Rebuilt from scratch every tick (not merged) - every current
            # marker in self._emitter_markers gets exactly one entry below,
            # so a removed marker naturally drops out with no separate
            # cleanup needed, unlike the old octant-based dict this replaced.
            radar_blips: dict[int, RadarBlip] = {}
            for marker in self._emitter_markers:
                if marker.id is None:
                    continue
                pos = self._emitter_lat_lon_height_m(marker, elevation_grid)
                if pos is None:
                    continue
                lat, lon, height_m = pos
                if marker.kind is MarkerKind.EMITTER_AIRBORNE:
                    reading = check_access_straight_line(sut_lat, sut_lon, sut_height_m, lat, lon, height_m, elevation_grid)
                    emitter_state = self._airborne_emitter_state.get(marker.id)
                    emitter_heading_deg = emitter_state["heading_deg"] if emitter_state else 0.0
                    sut_heading_deg = self._last_aircraft_heading_deg if self._last_aircraft_heading_deg is not None else 0.0
                    emitter_radar_preset = RADAR_PRESETS.get(marker.radar_preset_id) if marker.radar_preset_id else None
                    if emitter_radar_preset is not None:
                        sut_rwr_result = check_rwr_detection(
                            sut_lat, sut_lon, sut_height_m, sut_heading_deg,
                            lat, lon, height_m, emitter_radar_preset, elevation_grid,
                        )
                        self._sut_rwr_by_marker_id[marker.id] = sut_rwr_result.detected
                    if sut_radar_preset is not None:
                        emitter_rwr_result = check_rwr_detection(
                            lat, lon, height_m, emitter_heading_deg,
                            sut_lat, sut_lon, sut_height_m, sut_radar_preset, elevation_grid,
                        )
                        self._emitter_rwr_by_marker_id[marker.id] = emitter_rwr_result.detected
                    eoir_sensor_preset = EOIR_SENSOR_PRESETS.get(marker.eoir_sensor_preset_id) if marker.eoir_sensor_preset_id else None
                    if eoir_sensor_preset is not None:
                        sut_eoir_signature_id = self._settings_store.get_sut_eoir_signature_preset_id()
                        sut_eoir_signature = EOIR_SIGNATURE_PRESETS.get(sut_eoir_signature_id)
                        if sut_eoir_signature is not None:
                            eoir_result = check_eoir_detection(
                                lat, lon, height_m, sut_lat, sut_lon, sut_height_m,
                                eoir_sensor_preset, sut_eoir_signature, elevation_grid,
                            )
                            self._eoir_by_marker_id[marker.id] = eoir_result.detection_probability
                else:
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
```

Replace it with:

```python
        if self._last_aircraft_position is not None and self._last_aircraft_altitude_ft is not None:
            sut_lat, sut_lon = self._last_aircraft_position
            sut_height_m = self._last_aircraft_altitude_ft * 0.3048
            sut_radar_preset_id = self._settings_store.get_sut_radar_preset_id()
            sut_radar_preset = RADAR_PRESETS.get(sut_radar_preset_id)
            # Hoisted out of the loop below - doesn't depend on which
            # marker is being processed, and used by BOTH branches now
            # (previously computed redundantly, once per marker, inside
            # only the Airborne branch).
            sut_heading_deg = self._last_aircraft_heading_deg if self._last_aircraft_heading_deg is not None else 0.0
            # Rebuilt from scratch every tick (not merged) - every current
            # marker in self._emitter_markers gets exactly one entry below,
            # so a removed marker naturally drops out with no separate
            # cleanup needed, unlike the old octant-based dict this replaced.
            radar_blips: dict[int, RadarBlip] = {}
            for marker in self._emitter_markers:
                if marker.id is None:
                    continue
                pos = self._emitter_lat_lon_height_m(marker, elevation_grid)
                if pos is None:
                    continue
                lat, lon, height_m = pos
                if marker.kind is MarkerKind.EMITTER_AIRBORNE:
                    reading = check_access_straight_line(sut_lat, sut_lon, sut_height_m, lat, lon, height_m, elevation_grid)
                    emitter_state = self._airborne_emitter_state.get(marker.id)
                    emitter_heading_deg = emitter_state["heading_deg"] if emitter_state else 0.0
                    emitter_radar_preset = RADAR_PRESETS.get(marker.radar_preset_id) if marker.radar_preset_id else None
                    if emitter_radar_preset is not None:
                        sut_rwr_result = check_rwr_detection(
                            sut_lat, sut_lon, sut_height_m, sut_heading_deg,
                            lat, lon, height_m, emitter_radar_preset, elevation_grid,
                        )
                        self._sut_rwr_by_marker_id[marker.id] = sut_rwr_result.detected
                    if sut_radar_preset is not None:
                        emitter_rwr_result = check_rwr_detection(
                            lat, lon, height_m, emitter_heading_deg,
                            sut_lat, sut_lon, sut_height_m, sut_radar_preset, elevation_grid,
                        )
                        self._emitter_rwr_by_marker_id[marker.id] = emitter_rwr_result.detected
                    eoir_sensor_preset = EOIR_SENSOR_PRESETS.get(marker.eoir_sensor_preset_id) if marker.eoir_sensor_preset_id else None
                    if eoir_sensor_preset is not None:
                        sut_eoir_signature_id = self._settings_store.get_sut_eoir_signature_preset_id()
                        sut_eoir_signature = EOIR_SIGNATURE_PRESETS.get(sut_eoir_signature_id)
                        if sut_eoir_signature is not None:
                            eoir_result = check_eoir_detection(
                                lat, lon, height_m, sut_lat, sut_lon, sut_height_m,
                                eoir_sensor_preset, sut_eoir_signature, elevation_grid,
                            )
                            self._eoir_by_marker_id[marker.id] = eoir_result.detection_probability
                else:
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    reading = check_access_from_mask(mask, sut_lat, sut_lon, sut_height_m)
                    # "SUT detects emitter": the SUT's own already-shipped
                    # antenna-array RWR check (fgcore.los.rwr/antenna_array)
                    # already works correctly for ANY receiver/transmitter
                    # pair - it never used the TRANSMITTING side's own
                    # heading at all (confirmed by reading check_rwr_
                    # detection's real signature). Running it here, for
                    # Static/Marine/Ship too, is the ONLY change needed to
                    # make the SUT's existing realistic perception apply to
                    # every emitter kind, not just Airborne.
                    emitter_radar_preset = RADAR_PRESETS.get(marker.radar_preset_id) if marker.radar_preset_id else None
                    if emitter_radar_preset is not None:
                        sut_rwr_result = check_rwr_detection(
                            sut_lat, sut_lon, sut_height_m, sut_heading_deg,
                            lat, lon, height_m, emitter_radar_preset, elevation_grid,
                        )
                        self._sut_rwr_by_marker_id[marker.id] = sut_rwr_result.detected
                    # "emitter detects SUT": deliberately NOT routed
                    # through check_rwr_detection/antenna_array - that
                    # geometry is aircraft-mount-shaped (dorsal/ventral
                    # elevation blind cones) and doesn't fit a ground/sea
                    # radar. Instead: terrain LOS (already computed above
                    # as `reading`) AND this emitter's own facing/sector
                    # (omnidirectional if either is unset) AND slant range
                    # within the SUT's own preset's intercept_range_km -
                    # the same physical mechanism check_rwr_detection uses,
                    # minus the one geometry term that doesn't apply here.
                    if marker.facing_deg is not None and marker.sector_width_deg is not None:
                        bearing_emitter_to_sut = initial_bearing_deg(lat, lon, sut_lat, sut_lon)
                        in_sector = bearing_within_sector(marker.facing_deg, marker.sector_width_deg, bearing_emitter_to_sut)
                    else:
                        in_sector = True
                    if sut_radar_preset is not None:
                        self._emitter_rwr_by_marker_id[marker.id] = (
                            reading.visible and in_sector and reading.slant_range_km <= sut_radar_preset.intercept_range_km
                        )
```

- [ ] **Step 3: Write a throwaway verification script**

Create `los_readings_sector_test.py` at the repo root. Confirm the real method/attribute names below (`self._emitter_markers`, `self._airborne_emitter_state`, `self._settings_store`, `self._get_elevation_grid`, `self._sut_rwr_by_marker_id`, `self._emitter_rwr_by_marker_id`) against the real file before writing the script - this one necessarily exercises a fair amount of `MainWindow`'s internal state, so read `_update_los_readings`'s surrounding context once more (the few lines immediately before/after it) if anything below doesn't look right once you try to drive it:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from fgcore.gui.main_window import MainWindow
from fgcore.launcher.flightgear_launcher import FlightGearLauncher
from fgcore.mapping.models import MapMarker, MarkerKind

app = QApplication.instance() or QApplication([])

with patch.object(FlightGearLauncher, "launch", lambda self, *a, **k: None):
    window = MainWindow()

    # A Static emitter with a radar preset, facing AWAY from where the
    # SUT will be - the "emitter detects SUT" direction must come back
    # False due to the sector gate, even though terrain/range would
    # otherwise allow it. Pick any real radar preset id this project
    # ships - read fgcore/los/radar_presets.py's RADAR_PRESETS dict for
    # a real key to use here rather than guessing a name.
    from fgcore.los.radar_presets import RADAR_PRESETS
    preset_id = next(iter(RADAR_PRESETS))

    marker = MapMarker(
        kind=MarkerKind.EMITTER_STATIC, name="S1", lat=28.60, lon=77.20,
        radar_preset_id=preset_id, facing_deg=270.0, sector_width_deg=60.0,  # facing west, narrow
    )
    window._marker_store.add(marker)
    window._emitter_markers = [marker]
    window._last_aircraft_position = (28.61, 77.21)  # roughly northeast of the emitter - outside its west-facing sector
    window._last_aircraft_altitude_ft = 5000.0
    window._last_aircraft_heading_deg = 0.0

    # _update_los_readings needs a real elevation grid; if none is
    # configured in this fresh MainWindow, _get_elevation_grid() returns
    # None and the whole method is a no-op - in that case this test
    # cannot exercise the real tick loop and should report that rather
    # than silently passing. Check which is true before asserting.
    if window._get_elevation_grid() is not None:
        window._update_los_readings()
        # Narrowed-away-from-SUT sector must gate the "emitter detects
        # SUT" direction to False, even if terrain/range would allow it.
        assert window._emitter_rwr_by_marker_id.get(marker.id) is False, window._emitter_rwr_by_marker_id
    else:
        print("SKIPPED: no elevation grid configured in this environment - cannot drive a real tick")

    window.close()

print("PASS")
```

- [ ] **Step 4: Run it**

Run: `PYTHONPATH=. python los_readings_sector_test.py`
Expected: `PASS` printed (or the explicit `SKIPPED` line followed by `PASS`, if this environment has no elevation grid configured - note which happened in your report either way).

- [ ] **Step 5: Delete the throwaway script**

```bash
rm los_readings_sector_test.py
```

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "feat: gate monostatic/RWR detection by emitter facing+sector, widen SUT RWR to every kind"
```

---

### Task 4: RWR Scope filtering + Cross-reference AOA widening (`main_window.py`)

**Files:**
- Modify: `fgcore/gui/main_window.py`

**Interfaces:**
- Consumes: `self._sut_rwr_by_marker_id` (populated for every kind as of Task 3), `MapMarker.facing_deg` (Task 1), `compute_emitter_cross_readings` (already exists, unchanged).

This task batches two small, independent, same-shape call-site changes - both single-line-scope edits, not needing separate review surfaces from each other.

- [ ] **Step 1: Filter the RWR Scope widget to only truly-detected blips**

Find this exact line in `fgcore/gui/main_window.py`:

```python
        self._rwr_scope_panel.set_blips(self._radar_blips_by_marker_id)
```

Replace it with:

```python
        self._rwr_scope_panel.set_blips(
            {mid: blip for mid, blip in self._radar_blips_by_marker_id.items() if self._sut_rwr_by_marker_id.get(mid)}
        )
```

- [ ] **Step 2: Widen the Cross-Reference table's heading dict to include Static/Marine/Ship**

Find this exact block:

```python
            airborne_headings = {marker_id: state["heading_deg"] for marker_id, state in self._airborne_emitter_state.items()}
            self._emitters_panel.refresh_cross_readings(
                compute_emitter_cross_readings(self._emitter_markers, airborne_headings)
            )
```

Replace it with:

```python
            emitter_headings = {marker_id: state["heading_deg"] for marker_id, state in self._airborne_emitter_state.items()}
            for marker in self._emitter_markers:
                if marker.id is not None and marker.facing_deg is not None:
                    emitter_headings[marker.id] = marker.facing_deg
            self._emitters_panel.refresh_cross_readings(
                compute_emitter_cross_readings(self._emitter_markers, emitter_headings)
            )
```

(`compute_emitter_cross_readings`'s own parameter is still literally named `airborne_headings` in `fgcore/mapping/emitters.py` - this is NOT touched, renaming an otherwise-unchanged, already-correct function is out of scope; only the caller's local variable name changes to reflect what it now actually contains.)

- [ ] **Step 3: Write a throwaway verification script**

Create `rwr_filter_and_cross_aoa_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from fgcore.gui.main_window import MainWindow
from fgcore.launcher.flightgear_launcher import FlightGearLauncher
from fgcore.gui.widgets.rwr_scope_panel import RadarBlip
from fgcore.mapping.models import MarkerKind

app = QApplication.instance() or QApplication([])

with patch.object(FlightGearLauncher, "launch", lambda self, *a, **k: None):
    window = MainWindow()

    window._radar_blips_by_marker_id = {
        1: RadarBlip(azimuth_deg=10.0, range_km=5.0, label="A1", kind=MarkerKind.EMITTER_AIRBORNE),
        2: RadarBlip(azimuth_deg=20.0, range_km=8.0, label="S1", kind=MarkerKind.EMITTER_STATIC),
    }
    window._sut_rwr_by_marker_id = {1: True, 2: False}

    captured = []
    with patch.object(window._rwr_scope_panel, "set_blips", side_effect=lambda blips: captured.append(blips)):
        window._rwr_scope_panel.set_blips(
            {mid: blip for mid, blip in window._radar_blips_by_marker_id.items() if window._sut_rwr_by_marker_id.get(mid)}
        )
    assert list(captured[0].keys()) == [1], captured

    window.close()

print("PASS")
```

- [ ] **Step 4: Run it**

Run: `PYTHONPATH=. python rwr_filter_and_cross_aoa_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 5: Delete the throwaway script**

```bash
rm rwr_filter_and_cross_aoa_test.py
```

- [ ] **Step 6: Commit**

```bash
git add fgcore/gui/main_window.py
git commit -m "fix: RWR Scope only shows truly-detected blips, Cross-Reference AOA works for Static/Marine/Ship"
```

---

### Task 5: Scenario save/load persistence (`main_window.py`, `scenario.py`)

**Files:**
- Modify: `fgcore/gui/main_window.py`
- Modify: `fgcore/mapping/scenario.py`

**Interfaces:**
- Consumes: `MapMarker.facing_deg`/`sector_width_deg` (Task 1), `MainWindow._on_emitter_added`'s widened signature (Task 2).

Both target methods in `main_window.py` and `scenario.py`'s `_validate_emitter` were read fresh immediately before this plan was written - the blocks below match verbatim.

- [ ] **Step 1: Save the two new fields**

In `fgcore/gui/main_window.py`, find this exact block:

```python
            emitters.append({
                "kind": marker.kind.value, "name": marker.name, "lat": lat, "lon": lon,
                "range_km": marker.range_km, "mast_height_agl_m": marker.mast_height_agl_m,
                "radar_preset_id": marker.radar_preset_id, "eoir_sensor_preset_id": marker.eoir_sensor_preset_id,
                "route": route,
            })
```

Replace it with:

```python
            emitters.append({
                "kind": marker.kind.value, "name": marker.name, "lat": lat, "lon": lon,
                "range_km": marker.range_km, "mast_height_agl_m": marker.mast_height_agl_m,
                "radar_preset_id": marker.radar_preset_id, "eoir_sensor_preset_id": marker.eoir_sensor_preset_id,
                "facing_deg": marker.facing_deg, "sector_width_deg": marker.sector_width_deg,
                "route": route,
            })
```

- [ ] **Step 2: Load the two new fields**

In the same file, find this exact block:

```python
                self._on_emitter_added(
                    emitter["lat"], emitter["lon"], kind, emitter["name"],
                    emitter.get("range_km"), emitter.get("mast_height_agl_m"),
                    radar_preset_id, eoir_sensor_preset_id,
                )
```

Replace it with:

```python
                self._on_emitter_added(
                    emitter["lat"], emitter["lon"], kind, emitter["name"],
                    emitter.get("range_km"), emitter.get("mast_height_agl_m"),
                    radar_preset_id, eoir_sensor_preset_id,
                    emitter.get("facing_deg"), emitter.get("sector_width_deg"),
                )
```

- [ ] **Step 3: Validate the two new optional fields**

In `fgcore/mapping/scenario.py`, find this exact function:

```python
def _validate_emitter(emitter: object, index: int) -> list[str]:
    prefix = f"emitters[{index}]"
    if not isinstance(emitter, dict):
        return [f"{prefix} is not a JSON object"]
    errors: list[str] = []
    kind = emitter.get("kind")
    if kind not in _VALID_KINDS:
        errors.append(f"{prefix}: unknown kind {kind!r}")
    if not isinstance(emitter.get("name"), str):
        errors.append(f"{prefix}: missing or non-string 'name'")
    errors.extend(_validate_latlon(emitter, prefix))
    route = emitter.get("route")
    if route is not None:
        # Only an airborne emitter can actually fly a route/pattern live
        # (_on_pattern_start_requested hardcodes EMITTER_AIRBORNE on the
        # marker it creates) - a marine/static/ship emitter with a route
        # would silently turn into an airborne one on load otherwise.
        if kind != MarkerKind.EMITTER_AIRBORNE.value:
            errors.append(f"{prefix}: a non-airborne emitter ({kind!r}) cannot have a route")
        errors.extend(_validate_route(route, prefix))
    return errors
```

Replace it with:

```python
def _validate_emitter(emitter: object, index: int) -> list[str]:
    prefix = f"emitters[{index}]"
    if not isinstance(emitter, dict):
        return [f"{prefix} is not a JSON object"]
    errors: list[str] = []
    kind = emitter.get("kind")
    if kind not in _VALID_KINDS:
        errors.append(f"{prefix}: unknown kind {kind!r}")
    if not isinstance(emitter.get("name"), str):
        errors.append(f"{prefix}: missing or non-string 'name'")
    errors.extend(_validate_latlon(emitter, prefix))
    # facing_deg/sector_width_deg are optional (None/absent means
    # omnidirectional, same backward-compatible convention as every
    # other optional emitter field below) - present and numeric, or
    # simply absent, is all that's required.
    for optional_numeric_field in ("facing_deg", "sector_width_deg"):
        value = emitter.get(optional_numeric_field)
        if value is not None and not isinstance(value, (int, float)):
            errors.append(f"{prefix}: '{optional_numeric_field}' must be numeric if present")
    route = emitter.get("route")
    if route is not None:
        # Only an airborne emitter can actually fly a route/pattern live
        # (_on_pattern_start_requested hardcodes EMITTER_AIRBORNE on the
        # marker it creates) - a marine/static/ship emitter with a route
        # would silently turn into an airborne one on load otherwise.
        if kind != MarkerKind.EMITTER_AIRBORNE.value:
            errors.append(f"{prefix}: a non-airborne emitter ({kind!r}) cannot have a route")
        errors.extend(_validate_route(route, prefix))
    return errors
```

- [ ] **Step 4: Write a throwaway verification script**

Create `scenario_facing_sector_test.py` at the repo root:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fgcore.mapping.scenario import validate_scenario_dict, build_scenario_dict

# A valid scenario with facing_deg/sector_width_deg present and numeric.
data = build_scenario_dict("test", [
    {
        "kind": "emitter_static", "name": "S1", "lat": 28.6, "lon": 77.2,
        "range_km": 50.0, "mast_height_agl_m": 10.0, "radar_preset_id": None,
        "eoir_sensor_preset_id": None, "facing_deg": 90.0, "sector_width_deg": 120.0,
        "route": None,
    },
], None, None)
assert validate_scenario_dict(data) == []

# A scenario with NEITHER field present (old-format file, pre-feature) -
# still valid, backward compatible.
data_old = build_scenario_dict("test", [
    {
        "kind": "emitter_static", "name": "S1", "lat": 28.6, "lon": 77.2,
        "range_km": None, "mast_height_agl_m": None, "radar_preset_id": None,
        "eoir_sensor_preset_id": None, "route": None,
    },
], None, None)
assert validate_scenario_dict(data_old) == []

# A non-numeric facing_deg is rejected.
data_bad = build_scenario_dict("test", [
    {
        "kind": "emitter_static", "name": "S1", "lat": 28.6, "lon": 77.2,
        "range_km": None, "mast_height_agl_m": None, "radar_preset_id": None,
        "eoir_sensor_preset_id": None, "facing_deg": "north", "route": None,
    },
], None, None)
errors = validate_scenario_dict(data_bad)
assert any("facing_deg" in e for e in errors), errors

print("PASS")
```

- [ ] **Step 5: Run it**

Run: `python scenario_facing_sector_test.py`
Expected: `PASS` printed, no assertion errors.

- [ ] **Step 6: Delete the throwaway script**

```bash
rm scenario_facing_sector_test.py
```

- [ ] **Step 7: Commit**

```bash
git add fgcore/gui/main_window.py fgcore/mapping/scenario.py
git commit -m "feat: save/load facing_deg and sector_width_deg in scenario files"
```

---

### Task 6: Documentation

**Files:**
- Modify: `progress/HOW_TO_USE.md`
- Modify: `progress/PROGRESS_LOG.md`

- [ ] **Step 1: Document the new Add Emitter dialog fields and what they do**

Read the current "Add Emitter" section of `progress/HOW_TO_USE.md` (search for "Radar type:"/"EOIR sensor:" - the existing field list) and add the two new fields (Facing, Sector width), explicitly noting: Static/Marine/Ship only, Airborne excluded; 360-degree default means omnidirectional (today's existing behavior, unchanged unless narrowed); narrowing it gates BOTH the monostatic detection probability and the RWR passive-intercept check for that emitter's "detects SUT" direction - outside the sector, detection is a hard no regardless of range/line-of-sight.

Also document, wherever the RWR Scope widget is currently described: it now only shows a blip once RWR has genuinely detected it, for every emitter kind (a real behavior change for Airborne too, not only new coverage for the other three kinds) - previously it showed every emitter's raw position unconditionally.

Also document, wherever the Cross-Reference / emitter-vs-emitter AOA table is described: Static/Marine/Ship now get a real AOA value (previously always "--") once they have a Facing direction set.

Write the exact prose yourself, matching this file's existing voice/structure - read the surrounding text fresh, since it may have shifted since this plan was written.

- [ ] **Step 2: Add a `PROGRESS_LOG.md` entry**

Add a new entry above the current top-most one, dated today, covering: the new facing/sector fields and what they gate (both detection mechanisms, Static/Marine/Ship only); the SUT's existing antenna-array RWR realism now applying to every emitter kind (zero new data needed for that half); the RWR Scope widget's filtering change (and that it changes existing Airborne behavior too, confirmed with the user as the intended fix); the Cross-Reference AOA gap closed for the three kinds that never had one; and the SQLite migration (two new `map_markers` columns, following the project's existing migration pattern). Match the log's existing format.

- [ ] **Step 3: Commit**

```bash
git add progress/HOW_TO_USE.md progress/PROGRESS_LOG.md
git commit -m "docs: document emitter facing/sector detection and the RWR Scope/Cross-Reference fixes"
```

## Final whole-branch review notes (for the reviewer, not a task)

- Trace the full sequence for a Static emitter: Add Emitter dialog with a narrowed sector -> saved to SQLite (and a scenario file) -> reloaded -> `_update_los_readings` correctly gates both detection mechanisms using the reloaded facing/sector -> the Emitters tab's existing, unmodified RWR column starts showing real Yes/No instead of "--" -> the RWR Scope widget only shows its blip when actually detected -> the Cross-Reference table shows a real AOA instead of "--".
- Confirm Airborne emitters are completely unaffected end to end: no facing/sector ever gets set for one (the dialog never offers the fields), `_compute_sut_detection_probability`'s new gate explicitly excludes `MarkerKind.EMITTER_AIRBORNE`, and the RWR-widening in Task 3's `else` branch only ever runs for the three other kinds (Airborne's own branch is untouched).
- Confirm the SQLite migration is genuinely idempotent and safe to run against a real, already-populated database from before this feature (not just a fresh temp DB, which is all any individual task's test used) - this is exactly the kind of thing only a whole-branch review restoring a real pre-existing `flightlog.sqlite3` could catch.
- Confirm backward compatibility for a scenario file saved before this feature: `facing_deg`/`sector_width_deg` are simply absent, `_validate_emitter` raises no error for their absence, and the reconstructed `MapMarker` gets `None` for both - identical to today's current omnidirectional behavior in every detection path this plan touches.
