# Code Walkthrough: geometry and smoothing (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 91 (`viewer3d/src/geometry.h`) + 152 (`geometry.cpp`) + 42 (`smoothing.h`) + 46 (`smoothing.cpp`), counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`geometry` is the viewer's pure maths with no OSG: 3 x 3 rotations between FlightGear's model frame and local East-North-Up (ENU), compass helpers, flat-Earth ENU offsets, and the cone and sector triangle meshes that the beam, dome and coverage overlays draw. `smoothing` makes moving objects glide: FlightCore sends a state 10 times a second, so each moving object keeps its last two samples and is drawn 100 ms in the past, interpolated between them. Both are in the window-free `fc3dcore` library and are unit-tested. See [view3d_overview.md](view3d_overview.md) for where they sit in the frame.

**Frames.** ENU: x east, y north, z up (osgEarth's local frame at a `GeoTransform`). FlightGear model frame: x aft, y right, z up, so the nose points to -x. Angles are degrees; lengths metres.

## 2. Walkthrough

### 2.1 Types and rotations (`geometry.cpp`)

**`Vec3`** (x, y, z doubles) and **`Mat3`** (a 3 x 3 array, identity by default). `Mat3` works on column vectors.

- **`Mat3::apply(v)`**: matrix times vector, row by row.
- **`Mat3::operator*(o)`**: the matrix product `this * o`, so the right-hand rotation is applied first.
- **`rad(deg)`** (file-local): degrees to radians.
- **`rotX`, `rotY`, `rotZ`(deg)**: right-handed rotations about each axis. `rotX` fills the y/z block with cos and sin (`m[1][2] = -s`, `m[2][1] = s`), `rotY` the x/z block (`m[0][2] = s`, `m[2][0] = -s`), `rotZ` the x/y block.
- **`directionEnu(az, el)`**: spherical to Cartesian, east = sin(az)cos(el), north = cos(az)cos(el), up = sin(el); azimuth is clockwise from north.

### 2.2 Attitude matrices

**`bodyToEnu(h, p, r)`** returns `rotZ(-h) * rotX(p) * rotY(r) * rotZ(-90)`: a FlightGear model-frame vector goes first through `rotZ(-90)`, which turns the model's nose (-x) to north and its right wing (+y) to east, then roll, pitch and heading. With heading 0, the nose maps to north and the right wing to east; heading 90 turns the nose to east. Positive pitch lifts the nose, and positive roll lowers the right wing. The result is an ENU rotation for a body at compass heading `h`.

**`modelOffsets(h, p, r)`** returns `rotZ(h) * rotX(r) * rotY(p)`, the rotation part of a FlightGear XML `<offsets>` block as SimGear builds it (`makeOffsetsMatrix` in `simgear/scene/model/model.cxx`): pitch about y first, then roll about x, then heading about z, each right-handed about the model's own axes, no sign flips. The implementation plan had `rotZ * rotY * rotX`; the code follows SimGear (a ruling in the progress log), which differs only when pitch and roll offsets are both non-zero.

### 2.3 Angles and offsets

- **`wrap360(deg)`**: `fmod` into (-360, 360), add 360 to negatives, and return 0 if the result is 360 or more. The last guard exists because `-1e-20 + 360` rounds to exactly 360.0 in double arithmetic: `wrap360` never returns 360.
- **`shortestDelta(from, to)`**: `wrap360(to - from)`, minus 360 if above 180; the result is in (-180, 180]. A 180 degree difference gives +180.
- **`bearingEnu(east, north)`**: `wrap360(atan2(east, north) in degrees)`: compass bearing, 0 north, clockwise. `(0, 0)` gives 0.
- **`enuOffset(lat0, lon0, lat1, lon1)`**: metres east = `shortestDelta(lon0, lon1) * 111,320 * cos(lat0)`; north = `(lat1 - lat0) * 110,574`; z = 0. A flat-Earth approximation, accurate to well under 1% over the few kilometres of a drag. It is used to turn a drag's cursor position into a bearing for rotation.

### 2.4 Meshes

**`Mesh`** is a vertex list and a flat list of triangle indices (three per triangle).

**`scaled(v, k)`** (file-local): stretches a direction to a length.

**`coneMesh(half_az, half_el, range, segments)`.** An elliptical cone pointing north and level. `segments` is raised to at least 3. Vertex 0 is the apex at the origin. Vertices 1..`segments` are the far ring: ring vertex i at angle t = 2*pi*i/segments has azimuth `half_az * cos t` and elevation `half_el * sin t`, placed at `range` along that direction. The last vertex is the centre of the far cap at (0, range, 0). Each of the `segments` steps adds a side triangle (apex, a, b) and a cap triangle (cap, b, a): 2 x `segments` triangles.

**`sectorMesh(half_az, el_min, el_max, range, az_steps, el_steps)`.** A spherical sector centred on north. Steps are raised to at least 1. Vertices: an (az_steps + 1) x (el_steps + 1) grid on the outer surface (row by row in elevation, each row west to east), then the apex at the origin. Triangles: two per grid cell for the outer surface; flat side faces to the apex for the left and right edges, omitted when `half_az >= 180` (a full circle has no sides); a bottom face to the apex when `el_min > -90`; a top face when `el_max < 90`. A dome is `sectorMesh(180, 0, 90, range, 36, 9)`. **Every face is wound counter-clockwise seen from outside.** The earlier `sectorMesh` wound the other way; the fix aligns it with `coneMesh`, so a front-face cull works on both (the overlays draw only the far shell with `CullFace::FRONT`, see [view3d_overlays.md](view3d_overlays.md)).

### 2.5 Smoothing (`smoothing.cpp`)

**`kRenderDelay = 0.1`** seconds: how far behind the newest sample an object is drawn. **`Pose`** holds lat, lon, alt, heading, pitch, roll.

**`wrap180(lon)`** (file-local): `wrap360(lon + 180) - 180`, with -180 mapped to +180, so longitude lands in (-180, 180].

**`interpolate(a, b, f)`.** Fraction `f` of the way from `a` to `b`. Latitude, altitude and pitch are linear. Longitude, heading and roll go the short way round: `a + shortestDelta(a, b) * f`, so heading 350 to 10 passes through 0 and longitude 179.9 to -179.9 crosses the date line; longitude is re-wrapped with `wrap180` and heading with `wrap360`. Roll is not wrapped afterwards.

**`Smoother::push(time_s, pose)`.** Keeps two samples. A time not after the newest sample's resets the history to this one sample alone (the clock may have restarted); otherwise the newer becomes the older and the new one becomes the newer.

**`Smoother::at(time_s)`.** Empty before the first push. With one sample, or when `time_s` is at or after the newest, it returns the newest pose; at or before the older, the older pose; between, `interpolate` with `f = (t - older.t) / (newer.t - older.t)`. It clamps and **never extrapolates**, so an object stops at the last sample instead of overshooting when updates stop. The sample times are arrival times in the viewer's own steady-clock seconds.

(Final review fix M5: the `Mesh` comment in `geometry.h` no longer says winding doesn't matter; the meshes are wound outward because the domes and beams draw the far shell only.)

## 3. Known limitations

- Degenerate (zero-area) triangles occur where a sector edge collapses to a point (elevation of 90 degrees or -90 degrees). They draw nothing.
- With only two samples, an uneven arrival (two states in one frame, or a gap) freezes or jerks for up to one interval. Accepted for E1 by the plan.
- (Fixed since this record was written: the `Mesh` comment in `geometry.h` now says the meshes are wound outward because the domes and beams are drawn far shell only.)
- `enuOffset` uses fixed metres-per-degree; at latitudes near the poles or over long distances it is wrong. Only drags of a few kilometres use it.
- `roll_deg` interpolation is not re-wrapped after interpolation; values stay within the input range, which FlightCore keeps in -180..180.
- Tests missing: `shortestDelta` at exactly 180, combined heading+pitch+roll for `bodyToEnu`, and `Smoother::at()` for a time before the older sample is covered only by the single `at(-1.0)` call in one test (progress.md lists "at() before older_" as a gap).

## 4. Verification

`tests/test_geometry.cpp`:

- "directionEnu points along the compass": north, east, south and straight up.
- "bodyToEnu turns FlightGear's axes into heading, pitch and roll": nose to north at 0, nose to east at heading 90, pitch 10 equals `directionEnu(0, 10)`, roll 30 on the right wing, heading 135.
- "angle helpers": `wrap360(-10)` is 350, `wrap360(725)` is 5, `shortestDelta(350, 10)` is +20 and `(10, 350)` is -20, `bearingEnu` at the four compass directions.
- "enuOffset gives metres east and north": 0.01 degree north is 1,105.74 m, 0.01 degree east at 12 degrees is 1,113.2 x cos(12 degrees), and a date-line crossing gives 2,226.4 m.
- "coneMesh is an apex, a ring and a cap": 26 vertices and 48 triangles for 24 segments, ring vertices at the range, the az/el of ring vertices 1 and 7, and the cap centre.
- "sectorMesh surface, sides and full circle": vertex and triangle counts for a wedge, a dome (no sides) and a band with both caps.
- "modelOffsets matches SimGear: pitch, then roll, then heading, all right-handed": each axis alone and the order checks.
- "meshes are wound outward": computes triangle normals against an interior point for cone side and cap, and sector surface, sides, bottom and top.
- "wrap360 never returns 360": `wrap360(-1e-20)` is 0.
- "zero step counts still give finite meshes".

`tests/test_smoothing.cpp`: "Smoother is empty before the first sample and holds a single one", "Smoother interpolates and clamps" (mid sample, heading 350 to 10 gives 0, clamping at both ends), "Smoother restarts on a non-increasing time", "interpolate crosses the date line the short way".

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `geometry` is plain maths with no OSG, in the window-free `fc3dcore` library, so rotations, angle helpers and meshes are unit-tested without a GPU.
- `modelOffsets` follows SimGear's `makeOffsetsMatrix` order (pitch, roll, heading) rather than the implementation plan's, so model offsets match what FlightGear itself does when both pitch and roll offsets are set.
- `wrap360` never returns 360 (the `-1e-20` case is tested) and `shortestDelta` and `interpolate` take the short way round, so heading 350 to 10 and the date line do not spin or jump.
- `coneMesh` and `sectorMesh` are both wound outward and a test checks triangle normals, so drawing only the far shell with a front-face cull works for beams, domes and coverage.
- `Smoother` keeps two samples and clamps, never extrapolating, so an object stops at its last sample instead of overshooting when updates stop.
- Drawing 100 ms in the past (`kRenderDelay`) turns FlightCore's 10 Hz states into continuous motion at any frame rate.
- A non-increasing sample time resets the history, so a restarted clock does not freeze or reverse an object.

**Cons and limits**

- With only two samples, an uneven arrival (two states in one frame, or a gap) freezes or jerks for up to one interval; the plan accepted this for E1.
- The 100 ms render delay is added latency between a telemetry sample and what is drawn.
- `enuOffset` uses fixed metres per degree (111,320 and 110,574), so it is wrong near the poles or over long distances; it is only used for drags of a few kilometres.
- `roll_deg` is not re-wrapped after interpolation, so it relies on FlightCore keeping roll in -180..180.
- Zero-area triangles occur where a sector edge collapses to a point (elevation of 90 or -90 degrees); they draw nothing.
- Some tests are missing: `shortestDelta` at exactly 180, a combined heading, pitch and roll `bodyToEnu`, and `Smoother::at()` before the older sample (one `at(-1.0)` call only).
