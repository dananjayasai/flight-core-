// FlightCore 3D - Stage 1a: globe + camera controls only, no entities yet
// (see architecture.md's staged build plan). No Cesium ion account/token
// is used anywhere in this file - Cesium.Ion.defaultAccessToken is left
// unset deliberately, so nothing here depends on a paid service.

// Same imagery source as the 2D map (fgcore/gui/widgets/map_view.py's
// tile cache, fetched via scripts/fetch_map_tiles.py from Esri's
// World_Imagery service) - requested directly here for Stage 1a rather
// than reading the 2D map's own on-disk cache, so this view works even
// before the equivalent 3D tile-caching/self-hosting pipeline exists.
const imageryProvider = new Cesium.UrlTemplateImageryProvider({
  url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
  credit: "Esri World Imagery",
});

// No terrain elevation yet - a flat ellipsoid, not the DTED/SRTM
// quantized-mesh terrain architecture.md's terrain_prep/ pipeline will
// eventually build and self-host. Explicit and labeled rather than
// silently absent, so nobody mistakes this for terrain-accurate.
const terrainProvider = new Cesium.EllipsoidTerrainProvider();

const viewer = new Cesium.Viewer("cesiumContainer", {
  imageryProvider: imageryProvider,
  terrainProvider: terrainProvider,
  baseLayerPicker: false,
  geocoder: false,
  homeButton: true,
  sceneModePicker: false,
  navigationHelpButton: false,
  animation: false,
  timeline: false,
  fullscreenButton: false,
  infoBox: false,
  selectionIndicator: false,
});

// Same India bounds map_view.py's INDIA_BOUNDS uses for the 2D map's own
// initial framing, kept in sync manually for now - Stage 1b's
// Scene3DBridge is the natural place to pass this (and other config)
// from Python instead of duplicating it here, once entities need a
// Python<->JS channel anyway.
const INDIA_BOUNDS = { minLat: 6.0, maxLat: 37.5, minLon: 67.5, maxLon: 98.0 };
viewer.camera.setView({
  destination: Cesium.Rectangle.fromDegrees(
    INDIA_BOUNDS.minLon, INDIA_BOUNDS.minLat, INDIA_BOUNDS.maxLon, INDIA_BOUNDS.maxLat
  ),
});

// Cesium's own orbit/pan/zoom camera controls are on by default - nothing
// else needed for Stage 1a's "camera controls work" criterion.
