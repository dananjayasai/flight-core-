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
