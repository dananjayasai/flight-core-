// FlightCore 3D - Stage 1a/1a+: globe, camera controls, a first real
// self-hosted terrain patch, and orientation aids (see architecture.md's
// staged build plan - entities/bridge are still Stage 1b, not here yet).
// No Cesium ion account/token is used anywhere in this file -
// Cesium.Ion.defaultAccessToken is left unset deliberately, so nothing
// here depends on a paid service.

// Same imagery source as the 2D map (fgcore/gui/widgets/map_view.py's
// tile cache, fetched via scripts/fetch_map_tiles.py from Esri's
// World_Imagery service) - requested directly here for Stage 1a rather
// than reading the 2D map's own on-disk cache, so this view works even
// before the equivalent 3D tile-caching/self-hosting pipeline exists.
const imageryProvider = new Cesium.UrlTemplateImageryProvider({
  url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
  credit: "Esri World Imagery",
});

const viewer = new Cesium.Viewer("cesiumContainer", {
  // Viewer's old `imageryProvider` constructor option was removed years
  // ago (deprecated in Cesium 1.104, gone by 1.107) in favor of
  // `baseLayer` taking a real ImageryLayer instance, not a bare
  // provider - passing the old option name is simply ignored with no
  // error, silently falling back to Cesium's own default base layer
  // (ImageryLayer.fromWorldImagery(), which needs a Cesium ion access
  // token we never set) instead of throwing anything visible. That
  // fallback failing is exactly what produced a plain, untextured blue
  // globe instead of real imagery.
  baseLayer: new Cesium.ImageryLayer(imageryProvider),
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

// Real terrain - self-hosted quantized-mesh tiles built by
// fgcore/scene3d/terrain_prep/ (fetch_srtm.py + build_quantized_mesh.py)
// from SRTM_GL1 (~30m/1 arc-sec, the same data USGS/NASA distribute
// natively as DTED Level 2 - see architecture.md). CURRENTLY ONLY A
// SMALL VALIDATION PATCH around Delhi (TERRAIN_VALIDATION_CENTER below),
// not full India coverage yet - real elevation only renders there for
// now; everywhere else still reads as flat because CesiumTerrainProvider
// simply has no tile to serve outside its declared coverage, not because
// anything is broken. Loaded asynchronously (fromUrl returns a promise,
// Cesium's current API - the older synchronous `new
// CesiumTerrainProvider(...)` constructor is deprecated) so the globe
// itself still appears immediately on a slow terrain load.
Cesium.CesiumTerrainProvider.fromUrl("terrain/", {
  requestVertexNormals: false,
  requestWaterMask: false,
}).then(function (terrainProvider) {
  viewer.terrainProvider = terrainProvider;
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
// A Rectangle destination frames the whole country but always looks
// straight down (nadir) - correct, but reads as flat/2D rather than an
// actual 3D scene. Re-pitching from that same eye position gives an
// oblique, genuinely-3D-looking view without changing what's in frame -
// but only within a real safety margin: at this eye height, tilting
// too far off nadir points the camera past the Earth's own horizon
// limit into empty space, showing nothing at all (a real regression a
// too-aggressive -55 degree pitch caused - confirmed and fixed here, not
// just guessed at). 15 degrees off nadir (pitch -75) stays comfortably
// under that limit at any reasonable window aspect ratio while still
// reading as clearly tilted/3D. heading is hardcoded to 0 (north up)
// rather than read back from the camera, since a pure-nadir view's own
// heading is a degenerate/meaningless value to begin with.
viewer.camera.setView({
  destination: viewer.camera.position,
  orientation: { heading: 0.0, pitch: Cesium.Math.toRadians(-75), roll: 0 },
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

// -- Explicit zoom buttons ----------------------------------------------
// Scroll-wheel zoom only works once you already know it's there and have
// the mouse positioned over the globe - these are always visible and
// need only a click. Step size scales with the camera's OWN current
// height rather than a fixed meter amount, so one click always zooms by
// a similar, meaningful fraction of the current view whether zoomed
// close to the ground or far out over the whole country.
function zoomByFraction(fraction) {
  const height = viewer.camera.positionCartographic.height;
  const amount = height * fraction;
  if (fraction > 0) {
    viewer.camera.zoomIn(amount);
  } else {
    viewer.camera.zoomOut(-amount);
  }
}
document.getElementById("zoomInButton").addEventListener("click", function () {
  zoomByFraction(0.5);
});
document.getElementById("zoomOutButton").addEventListener("click", function () {
  zoomByFraction(0.5);
});

// -- Orientation aid: a real East/North/Up axis triad -----------------
// Placed at the terrain validation patch's own center, both to answer
// "which way is which" in a 3D view (unlike the 2D map, north isn't
// always simply "up" once the camera tilts/rotates) and to give a
// visible, obviously-3D reference right where the real elevation data
// actually is. Colored red/green/blue for X(east)/Y(north)/Z(up),
// matching the axis-color convention most 3D tools (Blender, CAD
// software) already use, rather than inventing a new one.
const TERRAIN_VALIDATION_CENTER = { lon: 77.1, lat: 28.6 };
const AXIS_LENGTH_METERS = 3000.0;

function addAxisTriad(lon, lat) {
  const origin = Cesium.Cartesian3.fromDegrees(lon, lat, 0);
  const enuFrame = Cesium.Transforms.eastNorthUpToFixedFrame(origin);

  function axisEndpoint(localX, localY, localZ) {
    const local = new Cesium.Cartesian3(localX, localY, localZ);
    return Cesium.Matrix4.multiplyByPoint(enuFrame, local, new Cesium.Cartesian3());
  }

  const axes = [
    { end: axisEndpoint(AXIS_LENGTH_METERS, 0, 0), color: Cesium.Color.RED, label: "X / East" },
    { end: axisEndpoint(0, AXIS_LENGTH_METERS, 0), color: Cesium.Color.LIME, label: "Y / North" },
    { end: axisEndpoint(0, 0, AXIS_LENGTH_METERS), color: Cesium.Color.DODGERBLUE, label: "Z / Up" },
  ];

  for (const axis of axes) {
    viewer.entities.add({
      polyline: {
        positions: [origin, axis.end],
        width: 4,
        material: axis.color,
        clampToGround: false,
      },
    });
    viewer.entities.add({
      position: axis.end,
      label: {
        text: axis.label,
        font: "14px sans-serif",
        fillColor: axis.color,
        outlineColor: Cesium.Color.BLACK,
        outlineWidth: 2,
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        verticalOrigin: Cesium.VerticalOrigin.BOTTOM,
      },
    });
  }
}

addAxisTriad(TERRAIN_VALIDATION_CENTER.lon, TERRAIN_VALIDATION_CENTER.lat);
