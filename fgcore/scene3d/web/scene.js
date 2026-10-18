// FlightCore 3D - Stage 1b: globe, camera controls, a real terrain
// patch, orientation aids, and now live entities (the SUT and every
// emitter) pushed from Python via Scene3DBridge/QWebChannel - see
// architecture.md's staged build plan for what's still ahead (custom
// models, line-of-sight). No Cesium ion account/token is used anywhere
// in this file - Cesium.Ion.defaultAccessToken is left unset
// deliberately, so nothing here depends on a paid service.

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
  // Floored to a real minimum distance - height can be very small (or,
  // right over the terrain validation patch's own elevated ground,
  // briefly negative relative to the ellipsoid) once zoomed in close,
  // and a fraction of a near-zero or negative height produced a
  // near-zero or negative zoom amount - clicking "zoom in" doing
  // nothing, or even reversing, right when it should matter most.
  const MIN_ZOOM_STEP_METERS = 50.0;
  const amount = Math.max(Math.abs(height) * Math.abs(fraction), MIN_ZOOM_STEP_METERS);
  if (fraction > 0) {
    viewer.camera.zoomIn(amount);
  } else {
    viewer.camera.zoomOut(amount);
  }
}
document.getElementById("zoomInButton").addEventListener("click", function () {
  zoomByFraction(0.5);
});
document.getElementById("zoomOutButton").addEventListener("click", function () {
  // Was calling zoomByFraction(0.5) here too - a real copy-paste bug
  // that made both buttons zoom in, so "zoom out" visibly did nothing
  // different from "zoom in" (or, depending on how it read, seemed to
  // do nothing at all).
  zoomByFraction(-0.5);
});

// -- Orientation aid: a real East/North/Up axis triad -----------------
// Answers "which way is which" in a 3D view (unlike the 2D map, north
// isn't always simply "up" once the camera tilts/rotates). Colored red/
// green/blue for X(east)/Y(north)/Z(up), matching the axis-color
// convention most 3D tools (Blender, CAD software) already use, rather
// than inventing a new one.
//
// Follows the SUT once it exists (updateAxisTriadPosition, called from
// onEntityUpdated) - a fixed-in-place triad far from wherever the
// aircraft actually is reads as "tiny" and disconnected from what you're
// looking at. Starts at TERRAIN_VALIDATION_CENTER (the one place real
// elevation data exists) purely as a sensible default before any
// telemetry has arrived, not because it's meant to remain a fixed
// reference marker.
const TERRAIN_VALIDATION_CENTER = { lon: 77.1, lat: 28.6 };
const AXIS_LENGTH_METERS = 3000.0;

function createAxisTriad(origin) {
  const specs = [
    { local: new Cesium.Cartesian3(AXIS_LENGTH_METERS, 0, 0), color: Cesium.Color.RED, label: "X / East" },
    { local: new Cesium.Cartesian3(0, AXIS_LENGTH_METERS, 0), color: Cesium.Color.LIME, label: "Y / North" },
    { local: new Cesium.Cartesian3(0, 0, AXIS_LENGTH_METERS), color: Cesium.Color.DODGERBLUE, label: "Z / Up" },
  ];
  const axes = specs.map(function (spec) {
    const line = viewer.entities.add({
      polyline: { positions: [origin, origin], width: 4, material: spec.color, clampToGround: false },
    });
    const label = viewer.entities.add({
      position: origin,
      label: {
        text: spec.label,
        font: "14px sans-serif",
        fillColor: spec.color,
        outlineColor: Cesium.Color.BLACK,
        outlineWidth: 2,
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        verticalOrigin: Cesium.VerticalOrigin.BOTTOM,
      },
    });
    return { local: spec.local, line: line, label: label };
  });
  const triad = { axes: axes };
  updateAxisTriadPosition(triad, origin);
  return triad;
}

function updateAxisTriadPosition(triad, origin) {
  const enuFrame = Cesium.Transforms.eastNorthUpToFixedFrame(origin);
  for (const axis of triad.axes) {
    const end = Cesium.Matrix4.multiplyByPoint(enuFrame, axis.local, new Cesium.Cartesian3());
    axis.line.polyline.positions = [origin, end];
    axis.label.position = end;
  }
}

const axisTriad = createAxisTriad(Cesium.Cartesian3.fromDegrees(TERRAIN_VALIDATION_CENTER.lon, TERRAIN_VALIDATION_CENTER.lat, 0));

// -- Camera view-snap buttons ---------------------------------------------
// Scroll/drag-to-orbit works but needs trial and error to land on a clean
// axis-aligned view. These jump straight to looking along the East/
// North/Up axis - pivoting on wherever the camera is CURRENTLY looking
// (see cameraViewCenter below), not the SUT or a fixed point, so
// navigating/zooming somewhere else and then clicking X/Y/Z looks along
// that axis from there instead of yanking the view back to a "start
// point" every time (a real bug: this used to always pivot on the SUT,
// or the fixed terrain-validation point before the SUT existed,
// regardless of where you'd actually navigated to). camera.lookAt +
// immediately releasing the transform lock (lookAtTransform(IDENTITY)) is
// the standard Cesium pattern for "snap to this view, then hand normal
// orbit/zoom control back to the user" - without releasing it, mouse
// orbit afterward would stay locked relative to this one target instead
// of behaving normally again.
function cameraViewCenter() {
  const canvas = viewer.scene.canvas;
  const screenCenter = new Cesium.Cartesian2(canvas.clientWidth / 2, canvas.clientHeight / 2);
  // globe.pick (a real ray-vs-terrain intersection against the loaded
  // quantized-mesh terrain) replaces pickEllipsoid (which only ever hits
  // the smooth mathematical WGS84 ellipsoid, ignoring real elevation) -
  // without this, every X/Y/Z snap pivoted on where screen-center would
  // land at sea level, not on the real ground/hillside actually under
  // it, visibly wrong wherever the loaded terrain has real relief.
  const ray = viewer.camera.getPickRay(screenCenter);
  const picked = ray && viewer.scene.globe.pick(ray, viewer.scene);
  if (picked) {
    return picked;
  }
  // The camera can be tilted such that screen-center points off into
  // space above the horizon, with no terrain intersection at all (or no
  // terrain tile loaded yet at this location) - falls back to directly
  // below the camera's own current position rather than an arbitrary
  // fixed point, so the view still pivots somewhere near where you've
  // actually navigated to. Uses real terrain height here too (falling
  // back to 0 only if no terrain tile covers this location at all),
  // same reasoning as the ray-pick above.
  const carto = viewer.camera.positionCartographic;
  const terrainHeight = viewer.scene.globe.getHeight(carto);
  return Cesium.Cartesian3.fromRadians(carto.longitude, carto.latitude, terrainHeight || 0);
}

function snapCameraToAxis(headingDeg, pitchDeg) {
  const origin = cameraViewCenter();
  const range = AXIS_LENGTH_METERS * 3.0;
  viewer.camera.lookAt(
    origin,
    new Cesium.HeadingPitchRange(Cesium.Math.toRadians(headingDeg), Cesium.Math.toRadians(pitchDeg), range)
  );
  viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
}

// Verified empirically (not assumed): HeadingPitchRange's heading/pitch
// become the resulting camera.heading/camera.pitch directly - heading=90
// really does leave the camera FACING east (heading property reads 90
// afterward), not offset-to-the-east-facing-west as the HeadingPitchRange
// name might suggest. Confirmed with a real test reading viewer.camera.
// heading/pitch straight from Cesium after each snap.
document.getElementById("axisXButton").addEventListener("click", function () {
  snapCameraToAxis(90, 0); // face east, looking along +X
});
document.getElementById("axisYButton").addEventListener("click", function () {
  snapCameraToAxis(0, 0); // face north, looking along +Y
});
document.getElementById("axisZButton").addEventListener("click", function () {
  snapCameraToAxis(0, -90); // pitch straight down, looking along +Z (heading is irrelevant at pitch=-90)
});

// -- Live entities (Stage 1b) --------------------------------------------
// A point + a short heading-direction line + a text label, not an
// oriented 3D shape yet - deliberately. A bare cylinder/box's own local
// "up" axis points along Cesium's local zenith by default, not along the
// heading direction, so making one point the right way needs composing
// an extra fixed tilt into the entity's own heading/pitch/roll
// quaternion - real, doable, but a genuine way to ship a subtly-
// sideways-pointing placeholder that can't be visually verified from
// here. Stage 1c's real glTF models sidestep this entirely (a model's
// own forward axis is authored into the file, so
// Transforms.headingPitchRollQuaternion just works) - this simpler,
// unambiguous marker carries Stage 1b's actual point (proving live
// position/heading data really reaches this view) without that risk.
const HEADING_LINE_LENGTH_METERS = 400.0;
const entities = new Map(); // entity_id -> { point, headingLine, rangeCircle, kind, rangeKm }

// -- Stage 1c: real glTF models (replacing the placeholder point/line) ---
// modelAssignments: kind NAME (e.g. "SUT", "EMITTER_STATIC") -> {modelPath, scale}.
// Populated once at startup via bridge.get_all_model_assignments() (a
// JS->Python round trip - avoids a race against MainWindow's own startup
// state, which could be pushed before or after this page's own
// QWebChannel connection finishes), and updated live whenever
// ModelAssignmentDialog changes something (model_assignment_changed).
const modelAssignments = new Map();
let scene3dBridge = null; // set once the QWebChannel connects, at the bottom of this file

function kindForEntityId(entityId, kindHint) {
  if (entityId === "sut") {
    return "SUT";
  }
  return kindHint || (entities.get(entityId) || {}).kind;
}

function ensureModelForEntity(entityId, entry) {
  if (!entry.point) {
    // No position yet (emitter_style_updated can arrive before an
    // emitter's first entity_updated) - nothing to place a model at, and
    // the preRender listener below needs entry.lastPosition. The
    // entity-creation branch of onEntityUpdated calls this again once
    // the entity actually exists.
    return;
  }
  const kind = kindForEntityId(entityId, entry.kind);
  const assignment = kind && modelAssignments.get(kind);
  if (!assignment) {
    return; // no assignment known yet (channel round trip hasn't returned) - keep the placeholder for now
  }
  if (entry.modelPath === assignment.modelPath && entry.modelScale === assignment.scale) {
    return; // already showing this exact model/scale - nothing to do
  }
  entry.modelPath = assignment.modelPath;
  entry.modelScale = assignment.scale;
  // A newer assignment may have superseded this one while the load was
  // in flight - checked by both .then and .catch below.
  function isStale() {
    return entry.modelPath !== assignment.modelPath || entry.modelScale !== assignment.scale;
  }
  // minimumPixelSize: Cesium_Air.glb is ~21m nose-to-tail at scale 1.0,
  // far below one pixel at the default all-of-India camera framing -
  // without a floor every model would be invisible at normal zoom while
  // the placeholder dot is already hidden. 64 is the low end of what
  // Cesium's own samples use (64-128).
  Cesium.Model.fromGltfAsync({ url: assignment.modelPath, scale: assignment.scale, minimumPixelSize: 64 })
    .then(function (model) {
      // Discard a stale result rather than showing it. Same if the
      // entity itself was removed meanwhile (otherwise an orphaned model
      // would stay frozen at its last position forever). Either way the
      // discarded model is never added to the scene, so destroy it here
      // to release its loader/ResourceCache references.
      if (isStale() || entities.get(entityId) !== entry) {
        model.destroy();
        return;
      }
      if (entry.model) {
        viewer.scene.primitives.remove(entry.model);
      }
      entry.model = viewer.scene.primitives.add(model);
      // The placeholder point/heading-line has served its purpose (Stage
      // 1b proved live position/heading data reaches this view) - a real
      // model replaces it visually. The text label stays, since it's
      // still the only way to tell same-kind entities apart.
      entry.point.point.show = false;
      entry.headingLine.polyline.show = false;
    })
    .catch(function (error) {
      // A superseded load's failure is no longer relevant - same
      // staleness condition .then uses.
      if (isStale()) {
        return;
      }
      // Report once per (kind, modelPath) per import attempt, not once
      // per entity - N emitters of one kind would otherwise produce N
      // reports (and N stacked modal warnings if the dialog is open).
      if (reportedModelFailures.get(kind) === assignment.modelPath) {
        return;
      }
      reportedModelFailures.set(kind, assignment.modelPath);
      // console.error too, not just the bridge: model_load_failed's only
      // consumer is ModelAssignmentDialog, which only exists while it's
      // open. panel.py's _LoggingWebEnginePage routes this into the
      // Console tab, so a failure at app startup is still visible.
      console.error("3D model failed to load for kind " + kind + " (" + assignment.modelPath + "): " + String(error));
      if (scene3dBridge) {
        scene3dBridge.report_model_load_error(kind, String(error));
      }
    });
}

// kind NAME -> the modelPath whose load failure has already been
// reported. Cleared per kind whenever a new assignment arrives for it
// (a new import/scale/reset attempt), so each attempt reports at most once.
const reportedModelFailures = new Map();

function onModelAssignmentChanged(kindName, modelPath, scale) {
  reportedModelFailures.delete(kindName);
  modelAssignments.set(kindName, { modelPath: modelPath, scale: scale });
  for (const [entityId, entry] of entities) {
    if (kindForEntityId(entityId, entry.kind) === kindName) {
      ensureModelForEntity(entityId, entry);
    }
  }
}

// Cesium.Model has no CallbackProperty-style auto-tracking the way an
// Entity's own position does - its modelMatrix must be reassigned
// explicitly on every rendered frame to follow a moving entity. One
// listener for every model-bearing entry, rather than one per entity,
// since preRender already fires once per frame for the whole scene.
//
// Verified empirically (not assumed), per Stage 1c Task 8 Step 2 - by
// evaluating Cesium 1.120's own Transforms.headingPitchRollToFixedFrame
// (the same CDN build index.html loads) in a bare page and reading back
// where the model's local axes land in the local East/North/Up frame:
// - HEADING: Cesium heading 0 points the model's forward axis (+X, which
//   is where Cesium's glTF axis correction puts a spec-conformant glTF's
//   +Z-forward - also confirmed, as is Cesium_Air.glb's own nose really
//   being +Z) EAST, not north, and positive heading turns it clockwise
//   (heading 90 -> south). So compass heading H (0 = north) needs
//   H - 90 here - passing H straight through would fly every model
//   visibly 90 degrees sideways.
// - PITCH: positive pitch raises the nose (forward axis gains +Up) - same
//   sign as the pushed pitchDeg, no change needed.
// - ROLL: positive roll lowers the RIGHT wing (the model's up axis tilts
//   toward its own right-hand side) - same sign as compute_bank_deg's
//   "positive = right bank" (fgcore/mapping/emitters.py) and FlightGear's
//   own roll convention, so entry.lastBankDeg is used un-negated.
const MODEL_HEADING_OFFSET_DEG = -90.0;
viewer.scene.preRender.addEventListener(function () {
  const nowMs = performance.now();
  for (const [entityId, entry] of entities) {
    if (!entry.model) {
      continue;
    }
    const position = evalAnimatedPosition(entry, nowMs);
    const headingRad = Cesium.Math.toRadians((entry.lastHeadingDeg || 0) + MODEL_HEADING_OFFSET_DEG);
    const pitchRad = Cesium.Math.toRadians(entry.lastPitchDeg || 0);
    const rollRad = Cesium.Math.toRadians(entry.lastBankDeg || 0);
    const hpr = new Cesium.HeadingPitchRoll(headingRad, pitchRad, rollRad);
    entry.model.modelMatrix = Cesium.Transforms.headingPitchRollToFixedFrame(position, hpr);
  }
});

// Mirrors fgcore/gui/widgets/map_view.py's _MARKER_COLORS - kept here since
// JS has no import path into that Python GUI module. If that palette
// changes, update both so the 2D map and 3D view stay visually consistent.
const KIND_COLORS = {
  EMITTER_STATIC: Cesium.Color.fromBytes(255, 90, 90),
  EMITTER_AIRBORNE: Cesium.Color.fromBytes(255, 160, 60),
  EMITTER_MARINE: Cesium.Color.fromBytes(120, 200, 255),
  EMITTER_SHIP: Cesium.Color.fromBytes(190, 150, 255),
};

function colorForEntityId(entityId, kindHint) {
  if (entityId === "sut") {
    return Cesium.Color.CYAN;
  }
  const kind = kindHint || (entities.get(entityId) || {}).kind;
  return (kind && KIND_COLORS[kind]) || Cesium.Color.ORANGE;
}

function headingEndpoint(lon, lat, altitudeMeters, headingDeg) {
  const origin = Cesium.Cartesian3.fromDegrees(lon, lat, altitudeMeters);
  const enuFrame = Cesium.Transforms.eastNorthUpToFixedFrame(origin);
  const headingRad = Cesium.Math.toRadians(headingDeg);
  // Local ENU: heading 0 = north (+Y), 90 = east (+X) - standard
  // compass-to-ENU conversion, same convention already proven correct
  // in addAxisTriad's own East/North axes above.
  const local = new Cesium.Cartesian3(
    Math.sin(headingRad) * HEADING_LINE_LENGTH_METERS,
    Math.cos(headingRad) * HEADING_LINE_LENGTH_METERS,
    0
  );
  return Cesium.Matrix4.multiplyByPoint(enuFrame, local, new Cesium.Cartesian3());
}

// How far back (in real seconds) SampledPositionProperty keeps old
// samples for each entity - trimmed on every update so a long-running
// live session's position history doesn't grow unbounded in memory.
//
// Smoothing uses plain wall-clock time (performance.now()), not Cesium's
// own viewer.clock: that clock only advances when Cesium's internal
// render loop calls tick(), which is itself driven by
// requestAnimationFrame - fine in the real, visible app, but tying the
// interpolation MATH to it would make the two impossible to separate
// (and impossible to test without a real compositor). A plain lerp keyed
// off real elapsed time is correct regardless of whether/how often a
// frame actually gets painted.
const ENTITY_SMOOTH_DURATION_MS = 300; // comfortably more than one tick at the SUT's ~100ms or an emitter's 50ms cadence, so motion reads as continuous without visibly lagging behind new data

function evalAnimatedPosition(entry, nowMs, result) {
  result = result || new Cesium.Cartesian3();
  const anim = entry.anim;
  if (!anim) {
    return Cesium.Cartesian3.clone(entry.lastPosition, result);
  }
  const span = anim.toTime - anim.fromTime;
  const t = span > 0 ? Cesium.Math.clamp((nowMs - anim.fromTime) / span, 0, 1) : 1;
  return Cesium.Cartesian3.lerp(anim.from, anim.to, t, result);
}

function onEntityUpdated(entityId, lat, lon, altitudeFt, headingDeg, bankDeg, pitchDeg) {
  const altitudeMeters = altitudeFt * 0.3048;
  const newPosition = Cesium.Cartesian3.fromDegrees(lon, lat, altitudeMeters);
  const nowMs = performance.now();

  let entry = entities.get(entityId);
  const color = colorForEntityId(entityId, entry ? entry.kind : undefined);

  if (!entry || !entry.point) {
    // entry may already exist (with kind/rangeKm) if emitter_style_updated
    // arrived before this entity's first position - preserve it rather
    // than overwriting with a fresh object.
    entry = entry || {};
    entry.lastPosition = newPosition;
    entry.anim = null; // brand new - nothing to animate FROM yet, just show it
    entry.lastHeadingDeg = headingDeg;
    entry.lastBankDeg = bankDeg;
    entry.lastPitchDeg = pitchDeg;
    const point = viewer.entities.add({
      position: new Cesium.CallbackProperty(function (time, result) {
        return evalAnimatedPosition(entry, performance.now(), result);
      }, false),
      point: { pixelSize: 10, color: color, outlineColor: Cesium.Color.BLACK, outlineWidth: 1 },
      label: {
        text: entityId,
        font: "12px sans-serif",
        fillColor: color,
        outlineColor: Cesium.Color.BLACK,
        outlineWidth: 2,
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        verticalOrigin: Cesium.VerticalOrigin.TOP,
        pixelOffset: new Cesium.Cartesian2(0, 8),
      },
    });
    const headingLine = viewer.entities.add({
      polyline: {
        // A CallbackProperty (not a fixed [start, end] pair) so the line
        // tracks the SAME interpolated position the point is animating
        // through, instead of jumping to a new fixed segment only when a
        // fresh sample arrives.
        positions: new Cesium.CallbackProperty(function () {
          const currentPos = evalAnimatedPosition(entry, performance.now());
          const carto = Cesium.Cartographic.fromCartesian(currentPos);
          const end = headingEndpoint(
            Cesium.Math.toDegrees(carto.longitude),
            Cesium.Math.toDegrees(carto.latitude),
            carto.height,
            entry.lastHeadingDeg
          );
          return [currentPos, end];
        }, false),
        width: 3,
        material: color,
        clampToGround: false,
      },
    });
    entry.point = point;
    entry.headingLine = headingLine;
    entities.set(entityId, entry);
    ensureModelForEntity(entityId, entry);
  } else {
    // Animate FROM wherever the marker visually is right now (not from
    // its last *target*) - starting a new lerp from the in-progress
    // point avoids a visible snap-back if updates arrive faster than
    // ENTITY_SMOOTH_DURATION_MS.
    const fromPosition = evalAnimatedPosition(entry, nowMs);
    entry.anim = { from: fromPosition, to: newPosition, fromTime: nowMs, toTime: nowMs + ENTITY_SMOOTH_DURATION_MS };
    entry.lastPosition = newPosition;
    entry.lastHeadingDeg = headingDeg;
    entry.lastBankDeg = bankDeg;
    entry.lastPitchDeg = pitchDeg;
  }
  // bankDeg/pitchDeg are only displayed once a real model replaces the
  // placeholder (Stage 1c's preRender listener above) - a point/line
  // marker has no meaningful way to show bank/pitch on its own.
  updateRangeCircle(entityId);
  if (entityId === "sut") {
    updateAxisTriadPosition(axisTriad, newPosition);
  }
}

function onEntityRemoved(entityId) {
  const entry = entities.get(entityId);
  if (!entry) {
    return;
  }
  if (entry.point) {
    viewer.entities.remove(entry.point);
  }
  if (entry.headingLine) {
    viewer.entities.remove(entry.headingLine);
  }
  if (entry.rangeCircle) {
    viewer.entities.remove(entry.rangeCircle);
  }
  if (entry.model) {
    viewer.scene.primitives.remove(entry.model);
  }
  entities.delete(entityId);
}

function onEmitterStyleUpdated(entityId, kind, rangeKm) {
  let entry = entities.get(entityId);
  if (!entry) {
    // Style can arrive before this emitter's first position tick (e.g. a
    // static/marine/ship emitter pushed once from _refresh_markers) -
    // hold the style until onEntityUpdated creates the actual entities.
    entry = {};
    entities.set(entityId, entry);
  }
  entry.kind = kind;
  entry.rangeKm = rangeKm;
  ensureModelForEntity(entityId, entry);
  if (entry.point) {
    const color = colorForEntityId(entityId, kind);
    entry.point.point.color = color;
    entry.point.label.fillColor = color;
    entry.headingLine.polyline.material = color;
  }
  updateRangeCircle(entityId);
}

function updateRangeCircle(entityId) {
  const entry = entities.get(entityId);
  if (!entry || !entry.point) {
    return; // no known position yet - nothing to center a ring on
  }
  const hasRange = entry.rangeKm && entry.rangeKm > 0;
  if (!hasRange) {
    if (entry.rangeCircle) {
      viewer.entities.remove(entry.rangeCircle);
      entry.rangeCircle = null;
    }
    return;
  }
  const cartographic = Cesium.Cartographic.fromCartesian(
    entry.point.position.getValue(viewer.clock.currentTime)
  );
  const groundPosition = Cesium.Cartesian3.fromRadians(
    cartographic.longitude,
    cartographic.latitude
  );
  const color = colorForEntityId(entityId, entry.kind);
  const radiusMeters = entry.rangeKm * 1000.0;
  if (!entry.rangeCircle) {
    entry.rangeCircle = viewer.entities.add({
      position: groundPosition,
      ellipse: {
        semiMinorAxis: radiusMeters,
        semiMajorAxis: radiusMeters,
        material: color.withAlpha(0.15),
        outline: true,
        outlineColor: color,
        outlineWidth: 2,
        heightReference: Cesium.HeightReference.CLAMP_TO_GROUND,
      },
    });
  } else {
    entry.rangeCircle.position = groundPosition;
    entry.rangeCircle.ellipse.semiMinorAxis = radiusMeters;
    entry.rangeCircle.ellipse.semiMajorAxis = radiusMeters;
  }
}

// -- Stage 1d: line-of-sight access lines --------------------------------
// One colored polyline per tracked (entityIdA, entityIdB) pair, pushed
// from MainWindow._update_los_readings (fgcore.los.engine) - this file
// does no LOS math of its own, only renders what Python already computed
// (same "thin relay" principle as everything else in this bridge). The
// line's own endpoints are a CallbackProperty tracking both entities'
// CURRENT animated position every frame, so it stays visually attached
// to both as they move smoothly between the ~once-a-second access
// recomputations - only the color/dashing changes when a fresh
// access_updated arrives, not the line's positions.
const losLines = new Map(); // "entityIdA|entityIdB" -> { line }

function losLineKey(entityIdA, entityIdB) {
  return entityIdA + "|" + entityIdB;
}

function currentEntityPosition(entityId) {
  const entry = entities.get(entityId);
  if (!entry || !entry.point) {
    return null;
  }
  return evalAnimatedPosition(entry, performance.now());
}

function onAccessUpdated(entityIdA, entityIdB, visible, elevationDeg, azimuthDeg, slantRangeKm) {
  const key = losLineKey(entityIdA, entityIdB);
  let entry = losLines.get(key);
  const color = visible ? Cesium.Color.LIME : Cesium.Color.RED;
  if (!entry) {
    const line = viewer.entities.add({
      polyline: {
        positions: new Cesium.CallbackProperty(function () {
          const posA = currentEntityPosition(entityIdA);
          const posB = currentEntityPosition(entityIdB);
          return posA && posB ? [posA, posB] : [];
        }, false),
        width: 2,
        material: new Cesium.PolylineDashMaterialProperty({ color: color, dashLength: 12.0 }),
        clampToGround: false,
      },
    });
    entry = { line: line };
    losLines.set(key, entry);
  } else {
    entry.line.polyline.material = new Cesium.PolylineDashMaterialProperty({ color: color, dashLength: 12.0 });
  }
}

function onAccessCleared(entityIdA, entityIdB) {
  const key = losLineKey(entityIdA, entityIdB);
  const entry = losLines.get(key);
  if (!entry) {
    return;
  }
  viewer.entities.remove(entry.line);
  losLines.delete(key);
}

new QWebChannel(qt.webChannelTransport, function (channel) {
  const bridge = channel.objects.bridge;
  scene3dBridge = bridge;
  bridge.entity_updated.connect(onEntityUpdated);
  bridge.entity_removed.connect(onEntityRemoved);
  bridge.emitter_style_updated.connect(onEmitterStyleUpdated);
  bridge.access_updated.connect(onAccessUpdated);
  bridge.access_cleared.connect(onAccessCleared);
  bridge.model_assignment_changed.connect(onModelAssignmentChanged);
  bridge.get_all_model_assignments(function (assignmentsJson) {
    const assignments = JSON.parse(assignmentsJson);
    for (const a of assignments) {
      // onModelAssignmentChanged (not just modelAssignments.set) so any
      // entity whose entity_updated already arrived while this round trip
      // was in flight gets its model now too - the SUT in particular has
      // no emitter_style_updated to trigger ensureModelForEntity later,
      // and onEntityUpdated's update branch deliberately doesn't either.
      onModelAssignmentChanged(a.kind, a.model_path, a.scale);
    }
  });
});
