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
//
// Terrain-only occlusion: 3D models (Stage 1c) never block these LOS
// checks - only the terrain heights returned by getHeightFn do.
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
  const steps = Math.max(2, Math.trunc(rangeKm / VIEWSHED_RANGE_STEP_KM));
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

// Rebuild hysteresis: when a previous (non-empty) grid exists, the new
// grid's bounds are the UNION of the old grid's bounds and the tight box
// needed for the current emitters - never shrunk back down. Without this,
// an airborne emitter flying a pattern wider than the tight box would
// repeatedly exit/re-enter it, forcing a full reset (coverage zeroed,
// heights re-fetched) on every crossing. A grid larger than strictly
// needed is harmless; repeated overlay blackouts are not.
function rebuildViewshedGrid() {
  const previousGrid = viewshedState.grid;
  const newGrid = buildViewshedGrid(entities);
  if (previousGrid && previousGrid.cols > 0 && previousGrid.rows > 0 && newGrid.cols > 0 && newGrid.rows > 0) {
    newGrid.minLat = Math.min(newGrid.minLat, previousGrid.minLat);
    newGrid.maxLat = Math.max(newGrid.maxLat, previousGrid.maxLat);
    newGrid.minLon = Math.min(newGrid.minLon, previousGrid.minLon);
    newGrid.maxLon = Math.max(newGrid.maxLon, previousGrid.maxLon);
  }
  viewshedState.grid = newGrid;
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

// Observer height above local terrain for every non-airborne emitter
// (static/marine/ship). Mirrors Python's _LOS_DEFAULT_MAST_HEIGHT_M = 10.0
// in fgcore/gui/main_window.py. Python also supports a per-marker
// mast_height_agl_m override, but that value isn't plumbed to the 3D view
// (doing so needs a Python change, out of scope for Stage 2) - so this
// default is applied to every non-airborne emitter here, a deliberate,
// accepted approximation.
const VIEWSHED_DEFAULT_MAST_HEIGHT_M = 10.0;

// Collects every current emitter's (lat, lon, heightM) - excludes "sut"
// (this feature is about what EMITTERS can see, not the SUT).
//
// Non-airborne emitters reach the 3D view at altitude 0.0 (main_window.py
// only applies ground + mast height inside its own Python LOS engine), so
// their carto.height is meaningless here - using it would bury every
// observer below real terrain and every ray would be blocked. Their
// observer height is instead the cached terrain height at their own
// position plus VIEWSHED_DEFAULT_MAST_HEIGHT_M. Airborne emitters carry
// their real altitude through a different path, so carto.height is used
// unchanged for them.
function collectViewshedEmitters(grid) {
  const result = [];
  for (const [entityId, entry] of entities) {
    if (entityId === "sut" || !entry.lastPosition) {
      continue;
    }
    const carto = Cesium.Cartographic.fromCartesian(entry.lastPosition);
    const lat = Cesium.Math.toDegrees(carto.latitude);
    const lon = Cesium.Math.toDegrees(carto.longitude);
    let heightM;
    if (entry.kind === "EMITTER_AIRBORNE") {
      heightM = carto.height;
    } else {
      const groundM = getGridCellHeight(grid, lat, lon);
      heightM = (groundM === null || groundM === undefined ? 0 : groundM) + VIEWSHED_DEFAULT_MAST_HEIGHT_M;
    }
    result.push({ lat, lon, heightM });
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
  const emitters = collectViewshedEmitters(grid);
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
  viewshedRedrawCounter++;
  if (viewshedRedrawCounter >= VIEWSHED_REDRAW_EVERY_N_SLICES) {
    viewshedRedrawCounter = 0;
    redrawViewshedOverlay();
  }
}

// -- Ground overlay rendering --

// Redraws the coverage overlay roughly this often (in cell-slice updates,
// not frames) rather than after every single cell-slice update -
// redrawing the canvas/material every frame regardless of whether enough
// changed would be wasted work for no visible benefit at typical frame
// rates. Set to 25 = ceil(70*70 / VIEWSHED_CELLS_PER_FRAME_SLICE) = one
// redraw per full grid pass: each redraw assigns a new material to a
// terrain-clamped rectangle, which makes Cesium rebuild its ground-
// primitive batch - doing that ~20x/second risks flicker or an overlay
// that rarely finishes rendering. Fixed constant matching the current
// grid dimensions; revisit if VIEWSHED_GRID_COLS/ROWS or the slice size change.
const VIEWSHED_REDRAW_EVERY_N_SLICES = 25;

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
