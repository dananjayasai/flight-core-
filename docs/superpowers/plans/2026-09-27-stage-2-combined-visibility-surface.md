# Stage 2: Live Combined Visibility Surface Implementation Plan

**Goal:** Build a toggleable, ground-draped color overlay in FlightCore's 3D view showing combined visibility coverage from every placed emitter at once, updated continuously and live as emitters move.

**Architecture:** Entirely client-side (`fgcore/scene3d/web/viewshed.js`, new). A lat/lon grid is built around currently-placed emitters; its terrain heights are batch-fetched once via `Cesium.sampleTerrainMostDetailed` and cached in a plain array; a per-frame loop re-checks a slice of grid cells against every emitter using a pure-JS port of `fgcore/los/engine.py`'s straight-line LOS algorithm running against the cached heights (zero Cesium calls in this hot path); the result is drawn as a colored ground overlay. No Python changes.

**Tech Stack:** JavaScript, CesiumJS 1.120 (`Cesium.sampleTerrainMostDetailed`, `Cesium.Entity`/`RectangleGraphics`/`ImageMaterialProperty`, HTML5 Canvas).

**Spec:** `docs/superpowers/specs/2026-09-26-stage-2-gpu-viewshed-design.md` (as revised 2026-09-27, twice, after empirical Cesium API testing — read the spec's revision notes for why `Cesium.ShadowMap` and `globe.getHeight()` were both tried and rejected before landing on this mechanism).

**Plan verification note:** every function in this plan was assembled into a real file and run end-to-end against the real terrain provider in this project's offscreen test harness before this plan was finalized — all logic below is confirmed working, not just written. Two real bugs were caught and fixed during that verification, and the fixes are already incorporated into the tasks below:
1. **File-loading sequencing.** An earlier draft of this plan added `viewshed.js`'s `<script>` tag to `index.html` only in the final task, meaning every earlier task's own verification script would have loaded a page that never included the file being tested — `ReferenceError`s for the wrong reason. Fixed by adding the script tag (and the button markup it needs) in **Task 1**, so every later task's test loads a real page that already includes whatever's been built so far.
2. **Test harness injection method.** An early verification attempt injected the file's source via `eval()` inside a separate `runJavaScript` call rather than a real `<script src="...">` tag. This silently breaks top-level `const`/`let` bindings (they don't persist to a later, separate `runJavaScript` call the way a real page-load script's bindings do) while functions still appear to work — a genuine, non-obvious pitfall confirmed directly, not assumed. Every test script below loads the real `index.html` normally instead.

## Global Constraints

- This project has **no committed automated test suite** (documented, deliberate state). Verification is real, throwaway scripts (assert + a final print of a clear pass marker), run directly — not a `tests/` directory, not a test framework.
- Every task's verification script loads the real `fgcore/scene3d/web/index.html` directly (`QWebEngineView` + `QT_QPA_PLATFORM=offscreen`, the same pattern used throughout this project's Stage 1c work) — never inject source via `eval()` in a separate `runJavaScript` call (see the verification note above for why).
- **Test emitter heights must be realistically above real terrain.** The Delhi validation patch's real elevation is ~200-260m (confirmed directly during this plan's own verification). A test emitter placed at, say, 20m absolute height is effectively buried underground relative to real terrain and will show zero visibility to everything — this is correct LOS behavior, not a bug, but it makes for a useless/misleading test. Use heights of ~260m+ for ground-level test emitters near the Delhi patch, and any clearly-above-terrain altitude (e.g. 2000m+) for airborne test emitters.
- `viewshed.js` must not duplicate position tracking: it reads `scene.js`'s existing module-level `entities` Map and `viewer` directly (both effectively global within `index.html`'s single-page script execution context — confirmed by reading the current `scene.js`, 712 lines as of this plan, unchanged by this work except for the one `<script>` tag addition in Task 1).
- Terrain-only occlusion. 3D models (Stage 1c) do **not** participate as occluders. Do not attempt to add model occlusion; it is explicitly out of scope per the spec.
- The straight-line LOS algorithm must match `fgcore/los/engine.py`'s `check_access_straight_line` exactly in its math and its simplifications (including linear lat/lon interpolation between endpoints rather than true great-circle interpolation — `engine.py`'s own already-accepted approach, not something to improve here).
- No emitter-count cap, no throttling beyond the frame-slicing already specified in the spec's Mechanism section.
- Off by default; toggling off must stop the per-frame update loop entirely (not just hide the visual output), so there is zero ongoing cost when unused.
- **Python callback type note for verification scripts:** `QWebEngineView.page().runJavaScript(script, callback)`'s callback receives native Python types for simple JS return values — confirmed directly: a JS `true`/`false` becomes Python `True`/`False` (not the strings `"true"`/`"false"`), a JS number becomes Python `float` (even for integers), and JS `null`/`undefined` becomes an empty Python string `''`. Compare against these native types (`is True`, `== 1`, etc.), or wrap the JS expression in `JSON.stringify(...)` first and compare/parse the resulting string — never compare a raw non-stringified JS boolean/number result to a string literal.

---

### Task 1: Core LOS math + file wiring

**Files:**
- Create: `fgcore/scene3d/web/viewshed.js` (this task adds the pure-math section; later tasks append to the same file)
- Modify: `fgcore/scene3d/web/index.html` (adds the `<script>` tag, the Coverage button markup, and its CSS — done now, not in a later task, specifically so every subsequent task's verification script can load a real page that already includes whatever's been built so far)

**Interfaces:**
- Produces: `curvatureDropM(rangeM)`, `haversineDistanceKm(lat1, lon1, lat2, lon2)`, `isVisibleStraightLine(lat1, lon1, height1M, lat2, lon2, height2M, getHeightFn)` where `getHeightFn(lat, lon)` is an injected callback returning a height in meters or `null`/`undefined` for "no data at this point" — later tasks provide a real implementation backed by the cached height array; this task's tests provide a fake one. Also produces a `#viewshedToggleButton` element in the page (inert until Task 5 wires its click handler — clicking it does nothing yet, which is fine for this task).

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_viewshed_los_math.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import time

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

app = QApplication.instance() or QApplication(sys.argv)

index_path = r"D:\Project jaitra\FlightGear Saves\Flight Core V2\fgcore\scene3d\web\index.html"

view = QWebEngineView()
view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
view.load(QUrl.fromLocalFile(index_path))

deadline = time.monotonic() + 20.0
while time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.1)


def run_js(script, timeout=10.0):
    box = {"value": "PENDING", "done": False}

    def cb(value):
        box["value"] = value
        box["done"] = True

    view.page().runJavaScript(script, cb)
    deadline_local = time.monotonic() + timeout
    while not box["done"] and time.monotonic() < deadline_local:
        app.processEvents()
        time.sleep(0.05)
    return box["value"]


# Case 1: haversineDistanceKm sanity check - fgcore/mapping/geo.py's own
# docstring gives this exact worked example: (0,0) to (0,1) ~= 111.2 km.
d = float(run_js("haversineDistanceKm(0, 0, 0, 1)"))
assert abs(d - 111.2) < 0.5, f"expected ~111.2, got {d}"
print("Case 1: haversineDistanceKm sanity check: OK")

# Case 2: flat terrain (constant height, no obstruction) - always visible.
flat_visible = run_js("isVisibleStraightLine(28.6, 77.1, 100.0, 28.65, 77.15, 100.0, function(lat,lon){return 0.0;})")
assert flat_visible is True
print("Case 2: flat terrain is visible: OK")

# Case 3: a real obstruction - a tall ridge exactly at the midpoint
# longitude between two low-altitude endpoints.
ridge_fn = "function(lat,lon){ return Math.abs(lon - 77.125) < 0.005 ? 5000.0 : 50.0; }"
occluded = run_js(f"isVisibleStraightLine(28.6, 77.1, 100.0, 28.6, 77.15, 100.0, {ridge_fn})")
assert occluded is False
print("Case 3: a tall ridge blocks the line: OK")

# Case 4: same ridge, but both endpoints ABOVE the ridge height - clear.
clear_above = run_js(f"isVisibleStraightLine(28.6, 77.1, 6000.0, 28.6, 77.15, 6000.0, {ridge_fn})")
assert clear_above is True
print("Case 4: both endpoints above the ridge - visible: OK")

# Case 5: no-data fallback - matches engine.py's own "no real terrain to
# check against - visible by the same flat-earth fallback" behavior.
no_data_visible = run_js("isVisibleStraightLine(28.6, 77.1, 100.0, 28.65, 77.15, 100.0, function(lat,lon){return null;})")
assert no_data_visible is True
print("Case 5: no terrain data at all - visible fallback: OK")

# Case 6: the Coverage toggle button exists in the page (inert until Task 5).
button_exists = run_js("!!document.getElementById('viewshedToggleButton')")
assert button_exists is True
print("Case 6: the Coverage toggle button element exists in the page: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_viewshed_los_math.py`
Expected: `ReferenceError: haversineDistanceKm is not defined` (create an empty `fgcore/scene3d/web/viewshed.js` first if the script errors on a missing file rather than a JS `ReferenceError`, then re-run to see the `ReferenceError`)

- [ ] **Step 3: Write the implementation**

`fgcore/scene3d/web/viewshed.js` (this task's portion — later tasks append below this):

```javascript
// FlightCore 3D - Stage 2: live combined visibility surface. See
// docs/superpowers/specs/2026-09-26-stage-2-gpu-viewshed-design.md for
// the full design, including two rounds of empirical Cesium API testing
// that shaped this mechanism (Cesium.ShadowMap and viewer.scene.globe.
// getHeight() were both tried and rejected before landing here).
//
// This file reads scene.js's module-level `entities` Map and `viewer`
// directly (loaded as a later <script> tag in index.html, same page
// execution context - no import/export needed, matching how the rest of
// this app's Stage 1c/1d code already reads those same globals).

// -- Pure LOS math (mirrors fgcore/los/engine.py and fgcore/mapping/geo.py exactly) --

// 4/3 effective-Earth-radius refraction model - same physical
// justification and same constant as fgcore/los/engine.py's own
// _EFFECTIVE_EARTH_RADIUS_M (see that file's comments).
const VIEWSHED_EARTH_RADIUS_M = 6371000.0;
const VIEWSHED_EFFECTIVE_EARTH_RADIUS_M = VIEWSHED_EARTH_RADIUS_M * 4.0 / 3.0;
// Same terrain-sampling density as engine.py's RANGE_STEP_KM.
const VIEWSHED_RANGE_STEP_KM = 0.5;

function curvatureDropM(rangeM) {
  return (rangeM * rangeM) / (2 * VIEWSHED_EFFECTIVE_EARTH_RADIUS_M);
}

// Mirrors fgcore/mapping/geo.py's haversine_distance_km exactly (same
// formula, same _EARTH_RADIUS_KM = 6371.0 constant, ported line-for-line).
function haversineDistanceKm(lat1, lon1, lat2, lon2) {
  const EARTH_RADIUS_KM = 6371.0;
  const phi1 = Cesium.Math.toRadians(lat1);
  const phi2 = Cesium.Math.toRadians(lat2);
  const dPhi = Cesium.Math.toRadians(lat2 - lat1);
  const dLambda = Cesium.Math.toRadians(lon2 - lon1);
  const a = Math.sin(dPhi / 2) ** 2 + Math.cos(phi1) * Math.cos(phi2) * Math.sin(dLambda / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.sqrt(a));
}

// Straight-line-vs-terrain-profile check - mirrors
// fgcore/los/engine.py's check_access_straight_line exactly, including
// its own simplification of linearly interpolating lat/lon between
// endpoints rather than true great-circle interpolation (that file's own
// already-accepted approach, not something to improve here). Returns a
// plain boolean (not an AccessReading-equivalent object) since a
// thousands-of-cells-per-second grid computation shouldn't allocate an
// object per check - callers needing more detail can be added later if a
// real need shows up (YAGNI).
//
// getHeightFn(lat, lon) -> height in meters, or null/undefined for "no
// data at this point" (mirrors ElevationGrid.has_coverage's role in the
// Python version) - injected so this function stays pure/unit-testable
// and has zero Cesium-terrain-API dependency of its own; Task 2 wires a
// real implementation backed by the cached height grid.
function isVisibleStraightLine(lat1, lon1, height1M, lat2, lon2, height2M, getHeightFn) {
  const rangeKm = haversineDistanceKm(lat1, lon1, lat2, lon2);
  const rangeM = rangeKm * 1000.0;
  const h1 = getHeightFn(lat1, lon1);
  if (rangeM <= 0 || h1 === null || h1 === undefined) {
    // No real terrain to check against at all - can't find a real
    // obstruction, so this is "visible" by the same flat-earth fallback
    // engine.py's own check_access_straight_line uses, not a fabricated result.
    return true;
  }
  const flattenedHeight2 = height2M - curvatureDropM(rangeM);
  const steps = Math.max(2, Math.round(rangeKm / VIEWSHED_RANGE_STEP_KM));
  for (let i = 1; i < steps; i++) {
    const t = i / steps;
    const sampleLat = lat1 + (lat2 - lat1) * t;
    const sampleLon = lon1 + (lon2 - lon1) * t;
    const terrainHeightM = getHeightFn(sampleLat, sampleLon);
    if (terrainHeightM === null || terrainHeightM === undefined) {
      continue; // off real data for this one sample - skip rather than fabricate a blockage
    }
    const dM = rangeM * t;
    const flattenedTerrainM = terrainHeightM - curvatureDropM(dM);
    const lineHeightM = height1M + (flattenedHeight2 - height1M) * t;
    if (flattenedTerrainM > lineHeightM) {
      return false;
    }
  }
  return true;
}
```

In `fgcore/scene3d/web/index.html`, add a new style block (alongside the existing `#zoomControls`/`#axisControls` blocks) — insert before the closing `</style>` tag:

```css
    /* Stage 2: combined visibility-coverage overlay toggle - same visual
       treatment as the zoom/axis buttons, positioned on the left side so
       it doesn't crowd the existing right-side controls. */
    #viewshedControls {
      position: absolute;
      left: 14px;
      top: 14px;
      z-index: 10;
    }
    #viewshedControls button {
      padding: 6px 12px;
      font-size: 13px;
      font-weight: bold;
      border: 1px solid rgba(255, 255, 255, 0.35);
      border-radius: 4px;
      background: rgba(30, 34, 42, 0.85);
      color: #eee;
      cursor: pointer;
    }
    #viewshedControls button:hover {
      background: rgba(55, 60, 70, 0.9);
    }
    #viewshedControls button.active {
      background: rgba(40, 120, 50, 0.9);
      border-color: rgba(140, 255, 140, 0.7);
    }
```

Add the button markup after the existing `<div id="axisControls">...</div>` block:

```html
  <div id="viewshedControls">
    <button id="viewshedToggleButton" title="Toggle combined emitter visibility coverage overlay">Coverage</button>
  </div>
```

Add `viewshed.js` as a new `<script>` tag, after `scene.js`'s own script tag (so `entities`/`viewer` already exist when `viewshed.js` runs) — change:

```html
  <script src="qrc:///qtwebchannel/qwebchannel.js"></script>
  <script src="scene.js"></script>
</body>
```

to:

```html
  <script src="qrc:///qtwebchannel/qwebchannel.js"></script>
  <script src="scene.js"></script>
  <script src="viewshed.js"></script>
</body>
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_viewshed_los_math.py`
Expected: prints Cases 1-6 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/scene3d/web/viewshed.js fgcore/scene3d/web/index.html
git commit -m "feat: core LOS math port + page wiring for Stage 2 visibility surface"
```

---

### Task 2: Grid construction + terrain height batch-fetch

**Files:**
- Modify: `fgcore/scene3d/web/viewshed.js` (append)

**Interfaces:**
- Produces: `buildViewshedGrid(entitiesMap)` returning `{ minLat, maxLat, minLon, maxLon, cols, rows, cellHeights }` (`cellHeights` a plain array of length `cols * rows`, indexed `row * cols + col`, each a height in meters or `null`); `refreshViewshedGridHeights(grid)` — async, populates `cellHeights` in place via `Cesium.sampleTerrainMostDetailed`, returns a Promise; `gridCellLatLon(grid, col, row)` — the lat/lon center of a given cell; `getGridCellHeight(grid, lat, lon)` — the `getHeightFn`-shaped accessor Task 1's `isVisibleStraightLine` expects, backed by this cache.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_viewshed_grid.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import time
import json

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

app = QApplication.instance() or QApplication(sys.argv)

index_path = r"D:\Project jaitra\FlightGear Saves\Flight Core V2\fgcore\scene3d\web\index.html"

view = QWebEngineView()
view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
view.load(QUrl.fromLocalFile(index_path))

deadline = time.monotonic() + 20.0
while time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.1)


def run_js(script, timeout=15.0):
    box = {"value": "PENDING", "done": False}

    def cb(value):
        box["value"] = value
        box["done"] = True

    view.page().runJavaScript(script, cb)
    deadline_local = time.monotonic() + timeout
    while not box["done"] and time.monotonic() < deadline_local:
        app.processEvents()
        time.sleep(0.05)
    return box["value"]


# Case 1: buildViewshedGrid produces a sane bounding box + dimensions for
# two fake entities near the real Delhi validation patch. Heights here
# (260, 260) are realistically ABOVE the real ~200-260m Delhi terrain -
# see this plan's Global Constraints for why that matters.
result1 = run_js("""
var fakeEntities = new Map();
fakeEntities.set("emitter_1", { kind: "EMITTER_STATIC", lastPosition: Cesium.Cartesian3.fromDegrees(77.1, 28.6, 260) });
fakeEntities.set("emitter_2", { kind: "EMITTER_SHIP", lastPosition: Cesium.Cartesian3.fromDegrees(77.12, 28.62, 260) });
fakeEntities.set("sut", { lastPosition: Cesium.Cartesian3.fromDegrees(77.11, 28.61, 500) });
var grid = buildViewshedGrid(fakeEntities);
JSON.stringify({
  minLat: grid.minLat, maxLat: grid.maxLat, minLon: grid.minLon, maxLon: grid.maxLon,
  cols: grid.cols, rows: grid.rows, cellHeightsLength: grid.cellHeights.length,
});
""")
parsed1 = json.loads(result1)
print("Case 1 result:", result1)
assert parsed1["cols"] > 0 and parsed1["rows"] > 0
assert parsed1["cellHeightsLength"] == parsed1["cols"] * parsed1["rows"]
assert parsed1["minLat"] < 28.6 and parsed1["maxLat"] > 28.62, "grid should cover both emitters with padding"
print("Case 1: buildViewshedGrid covers both emitters with sane dimensions: OK")

# Case 2: refreshViewshedGridHeights actually populates real heights (not
# null, not the same value everywhere) from the real Delhi terrain.
run_js("""
window.__testGrid = buildViewshedGrid((function() {
  var m = new Map();
  m.set("emitter_1", { kind: "EMITTER_STATIC", lastPosition: Cesium.Cartesian3.fromDegrees(77.1, 28.6, 260) });
  m.set("emitter_2", { kind: "EMITTER_SHIP", lastPosition: Cesium.Cartesian3.fromDegrees(77.11, 28.61, 260) });
  return m;
})());
window.__refreshDone = false;
refreshViewshedGridHeights(window.__testGrid).then(function() { window.__refreshDone = true; });
""")

refreshed = False
for _ in range(60):
    val = run_js("JSON.stringify(window.__refreshDone)")
    if val == "true":
        refreshed = True
        break
    time.sleep(0.5)
assert refreshed, "refreshViewshedGridHeights did not complete in time"

result2 = run_js("""
var g = window.__testGrid;
var definedCount = 0;
var minH = Infinity, maxH = -Infinity;
for (var i = 0; i < g.cellHeights.length; i++) {
  var h = g.cellHeights[i];
  if (h !== null && h !== undefined) {
    definedCount++;
    if (h < minH) minH = h;
    if (h > maxH) maxH = h;
  }
}
JSON.stringify({ definedCount: definedCount, total: g.cellHeights.length, minH: minH, maxH: maxH });
""")
parsed2 = json.loads(result2)
print("Case 2 result:", result2)
assert parsed2["definedCount"] > 0, "expected at least some real heights from the Delhi validation patch"
assert 100 < parsed2["minH"] < 400, f"expected Delhi-area heights (~200-260m), got minH={parsed2['minH']}"
print(f"Case 2: refreshViewshedGridHeights populates real Delhi-area heights ({parsed2['definedCount']}/{parsed2['total']} cells, {parsed2['minH']:.0f}-{parsed2['maxH']:.0f}m): OK")

# Case 3: getGridCellHeight resolves a point inside the grid and returns
# null for one far outside it.
result3 = run_js("""
var g = window.__testGrid;
JSON.stringify({
  inside: getGridCellHeight(g, 28.605, 77.105),
  outside: getGridCellHeight(g, 5.0, 60.0),
});
""")
parsed3 = json.loads(result3)
print("Case 3 result:", result3)
assert parsed3["inside"] is not None
assert parsed3["outside"] is None
print("Case 3: getGridCellHeight resolves points inside the grid, returns null outside it: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_viewshed_grid.py`
Expected: `ReferenceError: buildViewshedGrid is not defined`

- [ ] **Step 3: Write the implementation**

Append to `fgcore/scene3d/web/viewshed.js`:

```javascript
// -- Grid construction + terrain height batch-fetch --

// Padding added around the bounding box of all placed emitters, in
// degrees - generous enough that a straight-line check between two
// emitters near the edge of the box still finds real terrain data for
// its intermediate samples, without covering the whole camera view
// regardless of zoom (see spec's Mechanism section for why).
const VIEWSHED_GRID_PADDING_DEG = 0.05;
// Starting default resolution - see spec's Open Questions: this is an
// ordinary tuning constant, not a load-bearing feasibility question,
// since the per-frame hot path (Task 3) is pure array/arithmetic work
// against the cache this task builds, not a live Cesium API call.
const VIEWSHED_GRID_COLS = 70;
const VIEWSHED_GRID_ROWS = 70;

// Builds a grid descriptor covering every non-SUT entity's current
// position, with cellHeights left unpopulated (null) - call
// refreshViewshedGridHeights separately to actually fetch real terrain
// data, since that's an async operation and this function stays
// synchronous/cheap to call whenever the entity set changes.
function buildViewshedGrid(entitiesMap) {
  let minLat = Infinity, maxLat = -Infinity, minLon = Infinity, maxLon = -Infinity;
  let any = false;
  for (const [entityId, entry] of entitiesMap) {
    if (entityId === "sut" || !entry.lastPosition) {
      continue;
    }
    const carto = Cesium.Cartographic.fromCartesian(entry.lastPosition);
    const lat = Cesium.Math.toDegrees(carto.latitude);
    const lon = Cesium.Math.toDegrees(carto.longitude);
    minLat = Math.min(minLat, lat);
    maxLat = Math.max(maxLat, lat);
    minLon = Math.min(minLon, lon);
    maxLon = Math.max(maxLon, lon);
    any = true;
  }
  if (!any) {
    // No emitters placed at all - an empty, degenerate grid. Callers
    // (Task 3's update loop) must handle cols*rows === 0 gracefully.
    return { minLat: 0, maxLat: 0, minLon: 0, maxLon: 0, cols: 0, rows: 0, cellHeights: [] };
  }
  minLat -= VIEWSHED_GRID_PADDING_DEG;
  maxLat += VIEWSHED_GRID_PADDING_DEG;
  minLon -= VIEWSHED_GRID_PADDING_DEG;
  maxLon += VIEWSHED_GRID_PADDING_DEG;
  const cols = VIEWSHED_GRID_COLS;
  const rows = VIEWSHED_GRID_ROWS;
  const cellHeights = new Array(cols * rows).fill(null);
  return { minLat, maxLat, minLon, maxLon, cols, rows, cellHeights };
}

function gridCellLatLon(grid, col, row) {
  const lat = grid.minLat + (grid.maxLat - grid.minLat) * ((row + 0.5) / grid.rows);
  const lon = grid.minLon + (grid.maxLon - grid.minLon) * ((col + 0.5) / grid.cols);
  return { lat, lon };
}

// Batch-fetches real terrain heights for every cell in the grid via
// Cesium.sampleTerrainMostDetailed - confirmed empirically (see this
// plan's spec, and this plan's own verification) to work correctly and
// independently of the render loop, unlike viewer.scene.globe.getHeight().
// Returns a promise that resolves once grid.cellHeights is fully
// populated in place.
function refreshViewshedGridHeights(grid) {
  if (grid.cols === 0 || grid.rows === 0) {
    return Promise.resolve();
  }
  const positions = [];
  for (let row = 0; row < grid.rows; row++) {
    for (let col = 0; col < grid.cols; col++) {
      const { lat, lon } = gridCellLatLon(grid, col, row);
      positions.push(Cesium.Cartographic.fromDegrees(lon, lat));
    }
  }
  return Cesium.sampleTerrainMostDetailed(viewer.terrainProvider, positions).then(function (updated) {
    for (let i = 0; i < updated.length; i++) {
      // height is undefined for a position outside the terrain
      // provider's own coverage (e.g. outside the Delhi validation
      // patch) - stored as-is, since isVisibleStraightLine's getHeightFn
      // contract already treats undefined/null as "no data."
      grid.cellHeights[i] = updated[i].height === undefined ? null : updated[i].height;
    }
  });
}

// The getHeightFn Task 1's isVisibleStraightLine expects, backed by this
// grid's cache - nearest-cell lookup (no interpolation needed at this
// resolution; a future refinement could bilinearly interpolate between
// the 4 nearest cells if the grid ever gets coarse enough for that to
// visibly matter). Returns null for a point outside the grid's own
// bounding box entirely.
function getGridCellHeight(grid, lat, lon) {
  if (grid.cols === 0 || grid.rows === 0) {
    return null;
  }
  if (lat < grid.minLat || lat > grid.maxLat || lon < grid.minLon || lon > grid.maxLon) {
    return null;
  }
  const row = Math.min(grid.rows - 1, Math.floor(((lat - grid.minLat) / (grid.maxLat - grid.minLat)) * grid.rows));
  const col = Math.min(grid.cols - 1, Math.floor(((lon - grid.minLon) / (grid.maxLon - grid.minLon)) * grid.cols));
  return grid.cellHeights[row * grid.cols + col];
}
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_viewshed_grid.py`
Expected: prints Cases 1-3 then `ALL_CHECKS_PASSED`. Note the printed min/max Delhi-area heights (~200-260m expected) as a real sanity confirmation.

- [ ] **Step 5: Commit**

```bash
git add fgcore/scene3d/web/viewshed.js
git commit -m "feat: viewshed grid construction + terrain height batch-fetch (Stage 2)"
```

---

### Task 3: Per-frame cell-slice coverage update

**Files:**
- Modify: `fgcore/scene3d/web/viewshed.js` (append)

**Interfaces:**
- Consumes: `isVisibleStraightLine` (Task 1), `buildViewshedGrid`/`refreshViewshedGridHeights`/`getGridCellHeight`/`gridCellLatLon` (Task 2), `entities`/`viewer` (from `scene.js`, already loaded).
- Produces: `viewshedState` (module-level object holding the current grid + per-cell coverage counts + enabled flag), `enableViewshed()`, `disableViewshed()`, `updateViewshedFrame()` (registered as a `viewer.scene.preRender` listener by `enableViewshed` — a separate listener from `scene.js`'s own Stage 1c one, since this feature toggles independently), `viewshedGridNeedsRebuild(grid)`, `rebuildViewshedGrid()`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_viewshed_coverage.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import time
import json

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

app = QApplication.instance() or QApplication(sys.argv)

index_path = r"D:\Project jaitra\FlightGear Saves\Flight Core V2\fgcore\scene3d\web\index.html"

view = QWebEngineView()
view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
view.load(QUrl.fromLocalFile(index_path))

deadline = time.monotonic() + 20.0
while time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.1)


def run_js(script, timeout=15.0):
    box = {"value": "PENDING", "done": False}

    def cb(value):
        box["value"] = value
        box["done"] = True

    view.page().runJavaScript(script, cb)
    deadline_local = time.monotonic() + timeout
    while not box["done"] and time.monotonic() < deadline_local:
        app.processEvents()
        time.sleep(0.05)
    return box["value"]


# Place two real entities via the same entities Map scene.js itself uses,
# near the real Delhi validation patch, at a height REALISTICALLY ABOVE
# real terrain (~200-260m there - see Global Constraints), then enable
# the viewshed and drive several manual frame updates (bypassing the real
# preRender event, which never fires in this offscreen harness - calling
# updateViewshedFrame() directly is this project's established pattern,
# e.g. Stage 1c's Task 8 testing).
run_js("""
entities.set("emitter_1", { kind: "EMITTER_STATIC", lastPosition: Cesium.Cartesian3.fromDegrees(77.1, 28.6, 260) });
entities.set("emitter_2", { kind: "EMITTER_SHIP", lastPosition: Cesium.Cartesian3.fromDegrees(77.11, 28.61, 260) });
enableViewshed();
""")

heights_ready = False
for _ in range(60):
    val = run_js("JSON.stringify(viewshedState.grid.cellHeights.some(function(h) { return h !== null; }))")
    if val == "true":
        heights_ready = True
        break
    time.sleep(0.5)
assert heights_ready, "grid heights never populated"
print("Case 1: enableViewshed builds a grid and fetches real heights: OK")

total_cells = int(run_js("viewshedState.grid.cols * viewshedState.grid.rows"))
cells_per_frame = int(run_js("VIEWSHED_CELLS_PER_FRAME_SLICE"))
frames_needed = (total_cells // max(1, cells_per_frame)) + 2
for _ in range(frames_needed):
    run_js("updateViewshedFrame();")

result = run_js("""
var counts = viewshedState.coverageCounts;
var anyCovered = false, anyUncovered = false;
for (var i = 0; i < counts.length; i++) {
  if (counts[i] > 0) anyCovered = true;
  if (counts[i] === 0) anyUncovered = true;
}
JSON.stringify({ anyCovered: anyCovered, anyUncovered: anyUncovered, length: counts.length });
""")
parsed = json.loads(result)
print("Case 2 result:", result)
assert parsed["length"] == total_cells
assert parsed["anyCovered"], "expected at least some cells visible to at least one emitter (both are close together, above real terrain)"
print("Case 2: after cycling through the full grid, coverageCounts has real per-cell data: OK")

# Case 3: adding an emitter FAR outside the current grid's bounding box
# must trigger a rebuild that grows the grid to cover it - a real bug
# this plan's own verification caught and fixed (see the plan's own note
# at the top): without this check, a newly-added far-away emitter's area
# would never get coverage at all.
old_bounds = json.loads(run_js("JSON.stringify({maxLat: viewshedState.grid.maxLat})"))
run_js("""
entities.set("emitter_far", { kind: "EMITTER_AIRBORNE", lastPosition: Cesium.Cartesian3.fromDegrees(77.1, 29.2, 3000) });
""")
run_js("updateViewshedFrame();")  # should detect the out-of-bounds emitter and rebuild
new_bounds = json.loads(run_js("JSON.stringify({maxLat: viewshedState.grid.maxLat})"))
assert new_bounds["maxLat"] > old_bounds["maxLat"], (
    f"grid should have grown to cover the new far-away emitter (29.2 lat), "
    f"old maxLat={old_bounds['maxLat']}, new maxLat={new_bounds['maxLat']}"
)
print("Case 3: adding an emitter outside the current grid triggers a rebuild that grows to cover it: OK")
run_js("entities.delete('emitter_far');")

# Case 4: disableViewshed should stop future updates - coverageCounts
# should stop changing after disabling.
run_js("disableViewshed();")
snapshot_before = run_js("JSON.stringify(Array.from(viewshedState.coverageCounts))")
run_js("updateViewshedFrame();")  # should be a no-op now
snapshot_after = run_js("JSON.stringify(Array.from(viewshedState.coverageCounts))")
assert snapshot_before == snapshot_after, "updateViewshedFrame should do nothing while disabled"
print("Case 4: disableViewshed stops further per-frame updates: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_viewshed_coverage.py`
Expected: `ReferenceError: enableViewshed is not defined`

- [ ] **Step 3: Write the implementation**

Append to `fgcore/scene3d/web/viewshed.js`:

```javascript
// -- Per-frame cell-slice coverage update --

// How many grid cells get re-checked (against every current emitter) per
// rendered frame - the knob that spreads the full grid's recomputation
// across several frames instead of paying the whole cost at once. An
// ordinary tuning constant (see spec's Open Questions) - raise it for a
// faster full-grid refresh at higher per-frame cost, lower it for the
// opposite. 200 cells/frame * ~5 emitters * ~20 raymarch steps each is a
// few tens of thousands of simple array-lookup+arithmetic operations per
// frame - comfortably fast for pure JS, per this spec's own performance
// note (the hot path has zero Cesium API calls).
const VIEWSHED_CELLS_PER_FRAME_SLICE = 200;

const viewshedState = {
  enabled: false,
  grid: null,
  coverageCounts: [],  // parallel to grid.cellHeights, one count per cell
  nextCellIndex: 0,
  preRenderListener: null,
  overlayEntity: null,  // set by Task 4; declared here so disableViewshed can reference it safely from this task onward
};

function rebuildViewshedGrid() {
  viewshedState.grid = buildViewshedGrid(entities);
  viewshedState.coverageCounts = new Array(viewshedState.grid.cols * viewshedState.grid.rows).fill(0);
  viewshedState.nextCellIndex = 0;
  refreshViewshedGridHeights(viewshedState.grid).catch(function (error) {
    console.error("viewshed: failed to fetch grid terrain heights: " + String(error));
  });
}

// True if any current emitter now falls outside the grid's own bounding
// box - meaning the grid was built before this emitter existed (or moved
// here), and needs rebuilding so this area gets real coverage. Checked
// every frame in updateViewshedFrame below; cheap, since it only loops
// over the (small) entity count, not the (much larger) grid cell count.
function viewshedGridNeedsRebuild(grid) {
  if (!grid) {
    return true;
  }
  for (const [entityId, entry] of entities) {
    if (entityId === "sut" || !entry.lastPosition) {
      continue;
    }
    const carto = Cesium.Cartographic.fromCartesian(entry.lastPosition);
    const lat = Cesium.Math.toDegrees(carto.latitude);
    const lon = Cesium.Math.toDegrees(carto.longitude);
    if (lat < grid.minLat || lat > grid.maxLat || lon < grid.minLon || lon > grid.maxLon) {
      return true;
    }
  }
  return false;
}

function enableViewshed() {
  if (viewshedState.enabled) {
    return;
  }
  viewshedState.enabled = true;
  rebuildViewshedGrid();
  viewshedState.preRenderListener = viewer.scene.preRender.addEventListener(updateViewshedFrame);
}

function disableViewshed() {
  if (!viewshedState.enabled) {
    return;
  }
  viewshedState.enabled = false;
  if (viewshedState.preRenderListener) {
    viewshedState.preRenderListener(); // Cesium's addEventListener returns a remove function
    viewshedState.preRenderListener = null;
  }
  if (viewshedState.overlayEntity) {
    viewer.entities.remove(viewshedState.overlayEntity);
    viewshedState.overlayEntity = null;
  }
}

// Collects every current emitter's (lat, lon, heightM) - excludes "sut"
// (this feature is about what EMITTERS can see, not the SUT).
function collectViewshedEmitters() {
  const result = [];
  for (const [entityId, entry] of entities) {
    if (entityId === "sut" || !entry.lastPosition) {
      continue;
    }
    const carto = Cesium.Cartographic.fromCartesian(entry.lastPosition);
    result.push({
      lat: Cesium.Math.toDegrees(carto.latitude),
      lon: Cesium.Math.toDegrees(carto.longitude),
      heightM: carto.height,
    });
  }
  return result;
}

function updateViewshedFrame() {
  if (!viewshedState.enabled) {
    return;
  }
  if (viewshedGridNeedsRebuild(viewshedState.grid)) {
    // An emitter was added or moved outside the current grid's coverage
    // area since it was last built - rebuild (which re-triggers the
    // async height fetch too) so this area gets real coverage. This
    // resets coverageCounts to all-zero (the overlay briefly reads as
    // fully transparent) until the cell-slice loop below and subsequent
    // frames repopulate it and the new heights arrive - an accepted,
    // brief visual reset, not a bug, matching this feature's own
    // "recomputes over several frames, not instantly" design.
    rebuildViewshedGrid();
  }
  const grid = viewshedState.grid;
  const totalCells = grid.cols * grid.rows;
  if (totalCells === 0) {
    return;
  }
  const emitters = collectViewshedEmitters();
  const cellsThisFrame = Math.min(VIEWSHED_CELLS_PER_FRAME_SLICE, totalCells);
  for (let n = 0; n < cellsThisFrame; n++) {
    const cellIndex = (viewshedState.nextCellIndex + n) % totalCells;
    const row = Math.floor(cellIndex / grid.cols);
    const col = cellIndex % grid.cols;
    const { lat, lon } = gridCellLatLon(grid, col, row);
    const terrainHeightM = grid.cellHeights[cellIndex];
    if (terrainHeightM === null || terrainHeightM === undefined) {
      viewshedState.coverageCounts[cellIndex] = 0;
      continue;
    }
    let count = 0;
    for (const emitter of emitters) {
      const visible = isVisibleStraightLine(
        emitter.lat, emitter.lon, emitter.heightM,
        lat, lon, terrainHeightM,
        function (queryLat, queryLon) { return getGridCellHeight(grid, queryLat, queryLon); }
      );
      if (visible) {
        count++;
      }
    }
    viewshedState.coverageCounts[cellIndex] = count;
  }
  viewshedState.nextCellIndex = (viewshedState.nextCellIndex + cellsThisFrame) % totalCells;
}
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_viewshed_coverage.py`
Expected: prints Cases 1-4 then `ALL_CHECKS_PASSED`

- [ ] **Step 5: Commit**

```bash
git add fgcore/scene3d/web/viewshed.js
git commit -m "feat: per-frame cell-slice coverage update loop + grid rebuild-on-move (Stage 2)"
```

---

### Task 4: Ground overlay rendering

**Files:**
- Modify: `fgcore/scene3d/web/viewshed.js` (append + one small edit to `updateViewshedFrame`)

**Interfaces:**
- Consumes: `viewshedState` (Task 3).
- Produces: `redrawViewshedOverlay()` — called from `updateViewshedFrame` periodically (not every single frame — see Step 3) to redraw the ground overlay from the current `coverageCounts`; sets `viewshedState.overlayEntity`.

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_viewshed_overlay.py`. Since actual pixel rendering can't be verified offscreen (this project's own established, repeatedly-confirmed limitation), this test verifies the overlay *entity* is created/updated/removed correctly, not what it looks like:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import time
import json

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

app = QApplication.instance() or QApplication(sys.argv)

index_path = r"D:\Project jaitra\FlightGear Saves\Flight Core V2\fgcore\scene3d\web\index.html"

view = QWebEngineView()
view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
view.load(QUrl.fromLocalFile(index_path))

deadline = time.monotonic() + 20.0
while time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.1)


def run_js(script, timeout=15.0):
    box = {"value": "PENDING", "done": False}

    def cb(value):
        box["value"] = value
        box["done"] = True

    view.page().runJavaScript(script, cb)
    deadline_local = time.monotonic() + timeout
    while not box["done"] and time.monotonic() < deadline_local:
        app.processEvents()
        time.sleep(0.05)
    return box["value"]


run_js("""
entities.set("emitter_1", { kind: "EMITTER_STATIC", lastPosition: Cesium.Cartesian3.fromDegrees(77.1, 28.6, 260) });
enableViewshed();
""")

heights_ready = False
for _ in range(60):
    val = run_js("JSON.stringify(viewshedState.grid.cellHeights.some(function(h) { return h !== null; }))")
    if val == "true":
        heights_ready = True
        break
    time.sleep(0.5)
assert heights_ready

run_js("updateViewshedFrame(); redrawViewshedOverlay();")

result = run_js("""
JSON.stringify({
  overlayExists: !!viewshedState.overlayEntity,
  hasRectangle: !!(viewshedState.overlayEntity && viewshedState.overlayEntity.rectangle),
});
""")
parsed = json.loads(result)
print("Case 1 result:", result)
assert parsed["overlayExists"]
assert parsed["hasRectangle"]
print("Case 1: redrawViewshedOverlay creates a rectangle entity for the coverage overlay: OK")

# Calling it again should reuse the same entity, not create a second one.
# NOTE: runJavaScript's callback converts JS numbers to Python float and
# JS booleans to Python bool - compare against native Python types below,
# not string literals like "1"/"true" (see this plan's Global Constraints).
run_js("redrawViewshedOverlay();")
entity_count = run_js("viewer.entities.values.filter(function(e) { return e === viewshedState.overlayEntity; }).length")
assert entity_count == 1, f"expected exactly one overlay entity, found count={entity_count}"
print("Case 2: redrawing reuses the same overlay entity rather than duplicating it: OK")

# disableViewshed should remove the overlay from the scene.
run_js("disableViewshed();")
removed = run_js("!viewshedState.overlayEntity")
assert removed is True
print("Case 3: disableViewshed removes the overlay entity: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_viewshed_overlay.py`
Expected: `ReferenceError: redrawViewshedOverlay is not defined`

- [ ] **Step 3: Write the implementation**

Append to `fgcore/scene3d/web/viewshed.js`:

```javascript
// -- Ground overlay rendering --

// Redraws the coverage overlay roughly this often (in cell-slice updates,
// not frames) rather than after every single cell-slice update -
// redrawing the canvas/material every frame regardless of whether enough
// changed would be wasted work for no visible benefit at typical frame
// rates.
const VIEWSHED_REDRAW_EVERY_N_SLICES = 3;

let viewshedRedrawCounter = 0;

// 0 coverage = fully transparent (an explicit implementation choice per
// the spec's Open Questions - lets terrain/imagery show through cleanly
// where nothing can see, rather than tinting the whole grid red). 1+
// coverage = green, intensity increasing with count, capped so the
// gradient stays readable regardless of how many emitters overlap.
const VIEWSHED_MAX_VISIBLE_COVERAGE_FOR_COLOR = 5;

function coverageToRgba(count) {
  if (count <= 0) {
    return [0, 0, 0, 0];
  }
  const t = Math.min(count, VIEWSHED_MAX_VISIBLE_COVERAGE_FOR_COLOR) / VIEWSHED_MAX_VISIBLE_COVERAGE_FOR_COLOR;
  // Alpha and green intensity both scale with coverage count - a single-
  // emitter cell reads as a dim green, a many-emitter overlap reads as a
  // bright, more opaque green.
  const alpha = Math.round(60 + t * 140); // 60..200 out of 255
  const green = Math.round(120 + t * 135); // 120..255 out of 255
  return [0, green, 0, alpha];
}

function redrawViewshedOverlay() {
  const grid = viewshedState.grid;
  if (!grid || grid.cols === 0 || grid.rows === 0) {
    return;
  }
  const canvas = document.createElement("canvas");
  canvas.width = grid.cols;
  canvas.height = grid.rows;
  const ctx = canvas.getContext("2d");
  const imageData = ctx.createImageData(grid.cols, grid.rows);
  for (let row = 0; row < grid.rows; row++) {
    for (let col = 0; col < grid.cols; col++) {
      const cellIndex = row * grid.cols + col;
      const [r, g, b, a] = coverageToRgba(viewshedState.coverageCounts[cellIndex]);
      // Canvas image rows run top-to-bottom; grid row 0 is the SOUTH edge
      // (minLat) per gridCellLatLon's own lat formula - flip vertically
      // so the image isn't drawn upside down relative to the ground.
      const flippedRow = grid.rows - 1 - row;
      const pixelIndex = (flippedRow * grid.cols + col) * 4;
      imageData.data[pixelIndex] = r;
      imageData.data[pixelIndex + 1] = g;
      imageData.data[pixelIndex + 2] = b;
      imageData.data[pixelIndex + 3] = a;
    }
  }
  ctx.putImageData(imageData, 0, 0);

  const rectangle = Cesium.Rectangle.fromDegrees(grid.minLon, grid.minLat, grid.maxLon, grid.maxLat);
  if (!viewshedState.overlayEntity) {
    viewshedState.overlayEntity = viewer.entities.add({
      rectangle: {
        coordinates: rectangle,
        material: new Cesium.ImageMaterialProperty({ image: canvas, transparent: true }),
        heightReference: Cesium.HeightReference.CLAMP_TO_GROUND,
      },
    });
  } else {
    viewshedState.overlayEntity.rectangle.coordinates = rectangle;
    // A fresh ImageMaterialProperty each redraw, rather than trying to
    // mutate the existing one's image in place - simpler and guaranteed
    // to actually refresh what Cesium renders, at the cost of one extra
    // small object allocation every few cell-slice updates (cheap).
    viewshedState.overlayEntity.rectangle.material = new Cesium.ImageMaterialProperty({ image: canvas, transparent: true });
  }
}
```

Then modify `updateViewshedFrame` (from Task 3) to call `redrawViewshedOverlay` periodically instead of never — change its final line:

```javascript
  viewshedState.nextCellIndex = (viewshedState.nextCellIndex + cellsThisFrame) % totalCells;
}
```

to:

```javascript
  viewshedState.nextCellIndex = (viewshedState.nextCellIndex + cellsThisFrame) % totalCells;
  viewshedRedrawCounter++;
  if (viewshedRedrawCounter >= VIEWSHED_REDRAW_EVERY_N_SLICES) {
    viewshedRedrawCounter = 0;
    redrawViewshedOverlay();
  }
}
```

(`disableViewshed`'s removal of `viewshedState.overlayEntity` was already written in Task 3, anticipating this task — no change needed there.)

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_viewshed_overlay.py`
Expected: prints Cases 1-3 then `ALL_CHECKS_PASSED`

Also re-run Task 3's `test_viewshed_coverage.py` to confirm nothing regressed.

- [ ] **Step 5: Commit**

```bash
git add fgcore/scene3d/web/viewshed.js
git commit -m "feat: ground overlay rendering for combined visibility surface (Stage 2)"
```

---

### Task 5: Toggle button click handler

**Files:**
- Modify: `fgcore/scene3d/web/viewshed.js` (append)

**Interfaces:**
- Consumes: `enableViewshed`/`disableViewshed` (Task 3), the `#viewshedToggleButton` element (already added to `index.html` in Task 1).

- [ ] **Step 1: Write the failing verification script**

Save to your scratchpad as `test_viewshed_toggle.py`:

```python
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import time

sys.path.insert(0, r"D:\Project jaitra\FlightGear Saves\Flight Core V2")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

app = QApplication.instance() or QApplication(sys.argv)

index_path = r"D:\Project jaitra\FlightGear Saves\Flight Core V2\fgcore\scene3d\web\index.html"

view = QWebEngineView()
view.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
view.load(QUrl.fromLocalFile(index_path))

deadline = time.monotonic() + 20.0
while time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.1)


def run_js(script, timeout=10.0):
    box = {"value": "PENDING", "done": False}

    def cb(value):
        box["value"] = value
        box["done"] = True

    view.page().runJavaScript(script, cb)
    deadline_local = time.monotonic() + timeout
    while not box["done"] and time.monotonic() < deadline_local:
        app.processEvents()
        time.sleep(0.05)
    return box["value"]


# NOTE: runJavaScript's callback converts JS booleans to Python bool
# directly - compare against Python True/False below, not the strings
# "true"/"false" (see this plan's Global Constraints).
assert run_js("viewshedState.enabled") is False
print("Case 1: viewshed starts disabled by default: OK")

run_js("document.getElementById('viewshedToggleButton').click();")
assert run_js("viewshedState.enabled") is True
print("Case 2: clicking the button enables the viewshed: OK")

run_js("document.getElementById('viewshedToggleButton').click();")
assert run_js("viewshedState.enabled") is False
print("Case 3: clicking it again disables the viewshed: OK")

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it, confirm it fails**

Run: `python test_viewshed_toggle.py`
Expected: Case 1 passes (state starts disabled, since `viewshedState` already exists from Task 3), but Case 2 fails — clicking the button does nothing yet, since no click handler is wired, so `viewshedState.enabled` stays `False` after the click.

- [ ] **Step 3: Write the implementation**

Append to `fgcore/scene3d/web/viewshed.js`:

```javascript
// -- Toggle button click handler --

document.getElementById("viewshedToggleButton").addEventListener("click", function () {
  const button = document.getElementById("viewshedToggleButton");
  if (viewshedState.enabled) {
    disableViewshed();
    button.classList.remove("active");
  } else {
    enableViewshed();
    button.classList.add("active");
  }
});
```

- [ ] **Step 4: Run it again, confirm it passes**

Run: `python test_viewshed_toggle.py`
Expected: prints Cases 1-3 then `ALL_CHECKS_PASSED`

Also re-run Tasks 2, 3, and 4's verification scripts once more to confirm nothing regressed (they call `enableViewshed`/`disableViewshed` directly rather than through the button, so they should be unaffected, but confirming costs little).

- [ ] **Step 5: Commit**

```bash
git add fgcore/scene3d/web/viewshed.js
git commit -m "feat: wire Coverage toggle button click handler (Stage 2)"
```

---

### Task 6: Documentation

**Files:**
- Modify: `progress/HOW_TO_USE.md`
- Modify: `progress/PROGRESS_LOG.md`

**Interfaces:** none (docs only).

- [ ] **Step 1: Add a manual verification checklist to HOW_TO_USE.md**

In the existing "3D Map" section (the same section Stage 1c's own manual checklist lives in), add a new dated entry describing this feature and a checklist covering: click "Coverage" to enable it, place several emitters (including at least one airborne) near the Delhi validation patch (the only place real terrain data exists today) at a height above the real ~200-260m local terrain, confirm the terrain visibly colors green in areas the emitters can see and stays uncolored/transparent where terrain blocks them, confirm the overlay keeps updating live as an airborne emitter moves, confirm clicking "Coverage" again removes the overlay, and — since this is the one part of this stage that couldn't be measured for real frame-rate impact in the offscreen test harness — a real frame-rate/responsiveness check with Coverage enabled at a realistic emitter count on the user's own hardware, since that's what actually validates or invalidates the `VIEWSHED_GRID_COLS`/`VIEWSHED_GRID_ROWS`/`VIEWSHED_CELLS_PER_FRAME_SLICE` constants chosen in Tasks 2-3.

- [ ] **Step 2: Add a PROGRESS_LOG.md entry**

Following this file's own established format (newest entry at the top, dated, session-numbered, real specifics not vague summaries), describe: Stage 2 shipped (a live, combined multi-emitter visibility-coverage overlay in the 3D view); that the original shadow-map-per-emitter design from the spec's first draft didn't survive empirical testing (`Cesium.ShadowMap` has no public way to extract its depth texture); that `viewer.scene.globe.getHeight()` was also tried and found unreliable (returned a nonsense height when tiles weren't currently rendered); that the actual shipped mechanism batch-fetches real terrain heights via `Cesium.sampleTerrainMostDetailed` into a cached array, with the per-frame hot path being pure JS array/arithmetic work reusing `fgcore/los/engine.py`'s own straight-line LOS algorithm; that terrain-only occlusion is a real, accepted limitation (3D models don't block the coverage overlay); and that this plan's own verification process caught and fixed two real bugs before implementation even began — a file-loading sequencing issue (the toggle button/script tag needed to land in the first task, not the last, for later tasks to be testable at all) and a missing grid-rebuild-on-emitter-move check. Be accurate that on-screen visual confirmation is still a pending manual step, not yet watched live.

- [ ] **Step 3: Commit**

```bash
git add progress/HOW_TO_USE.md progress/PROGRESS_LOG.md
git commit -m "docs: PROGRESS_LOG + HOW_TO_USE entries for Stage 2 (combined visibility surface)"
```

---

## Explicitly out of scope (per the spec)

- Any change to Stage 1d's existing per-pair LOS lines.
- An emitter-count cap or performance-degradation safeguard.
- Persisting the Coverage toggle's on/off state across app restarts.
- Any Python-side configuration or control surface — this stage is entirely client-side.
- 3D models (Stage 1c) participating as occluders — terrain-only, a real accepted limitation of the height-field-raymarch mechanism, not an oversight.
