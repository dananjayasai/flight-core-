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
  // Viewer's old `imageryProvider` constructor option was removed years
  // ago (deprecated in Cesium 1.104, gone by 1.107) in favor of
  // `baseLayer` taking a real ImageryLayer instance, not a bare
  // provider - passing the old option name is simply ignored with no
  // error, silently falling back to Cesium's own default base layer
  // (ImageryLayer.fromWorldImagery(), which needs a Cesium ion access
  // token we never set) instead of throwing anything visible. That
  // fallback failing is exactly what produced a plain, untextured blue
  // globe instead of real imagery. `terrainProvider` (below) was NOT
  // affected by this same deprecation - it's still a valid, current
  // option.
  baseLayer: new Cesium.ImageryLayer(imageryProvider),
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

// Cesium's own orbit/pan/zoom camera controls are on by default, but its
// own default zoomFactor (5.0 - "a multiplier for the speed at which the
// camera will zoom", per ScreenSpaceCameraController's own docs) feels
// slow, especially zooming out from a close-in view - each scroll tick
// covers a smaller fraction of the remaining distance the higher up you
// already are, so getting from ground level back out to a country-wide
// view took many more scroll ticks than felt right. Raised well above
// the default rather than a token bump, confirmed against the
// documented property (not a private/undocumented one).
viewer.scene.screenSpaceCameraController.zoomFactor = 15.0;
