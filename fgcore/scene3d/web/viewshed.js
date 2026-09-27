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
