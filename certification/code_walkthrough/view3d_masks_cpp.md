# Code Walkthrough: masks maths (`viewer3d/src/masks.h`, `masks.cpp`) (sub-project E3)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 91 (`masks.h`) + 202 (`masks.cpp`) + 105 (`viewer3d/tests/test_masks.cpp`) = 398, counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E3 spec sections 3.5, 4 and 7. Window-free C++ (no OSG) in the `fc3dcore` library, unit-tested in `viewer3d/tests/test_masks.cpp` against values Python wrote. It reads the same `.fcmask` files as `mask_cache.py` and repeats the Python rules for the fence, the beam cuts and body masks, so the viewer draws what FlightCore computes. **Ruling 4:** as in Python, the ridge and the cut use the **nearer** of the two table bearings; only the required elevation (in the viewshed shader) blends between them. The file also holds the great-circle and base64 helpers the other code needs.

## 2. Walkthrough

### 2.1 `HorizonTable` and constants (`masks.h`, lines 25-37)

`HorizonTable`: `lat`, `lon`, `height_m`, `nAz`, `nRange`, `ranges` (double), `angles` (float, `[nAz * nRange]` row-major by bearing), `ridge` (uint16). `angle(i, k)` indexes the running maximum. Constants: `kAzStepDeg = 0.5`, `kEarthRadiusM = 6371000`, `kEffectiveEarthRadiusM = 4/3` of it.

### 2.2 `loadFcmask(path, error)` (line 26)

`path` is UTF-8, as the JSON message carries it. It is opened through `std::filesystem::u8path`, a wide path: an `ifstream` given the `std::string` itself reads it in the ANSI code page and fails for a folder with letters outside it (final review fix M4). Reads the whole file, checks it is at least 40 bytes with the magic `FCMASK1\0`, then `nAz == 720`, `1 <= nRange <= 65535` and the exact length `40 + 8n + 6 * 720 n`, and `memcpy`s the three arrays in file order (the file is little-endian; a `static_assert` on `__BYTE_ORDER__` says so, because the project builds as C++17 and `std::endian` is C++20). Returns `std::nullopt` with `error` set to the reason for a missing file or any failed check.

### 2.3 `nearerBearing(az)` (line 64)

`lrint(wrap360(az) / 0.5) % 720`. `std::lrint` rounds halves to even in the default mode, exactly like Python's `round`, so both pick the same bearing at a tie.

### 2.4 `cutRange(table, az, el)` (line 67)

`std::lower_bound` over the nearer bearing's row of running maxima: the first sample whose value is at least `el`. Infinity when none. Same rule as `terrain_mask.cut_range_m` (numpy `searchsorted` side left).

### 2.5 `fencePoint(table, i)` (line 76)

The ridge that hides the most at bearing `i` over the whole table: `k = ridge[i][nRange - 1]`, returning `ranges[k]` and `angle(i, k)`.

### 2.6 `heightAlong(h, r, e)` and `destination(...)` (lines 81, 87)

`heightAlong = h + r tan(e) + r^2 / (2 R_eff)` (the inverse of the elevation angle the table stores). `destination` is the great-circle direct formula on a 6371 km sphere (the same formula as `geo.destination_point_deg`): `phi2 = asin(sin phi1 cos d + cos phi1 sin d cos theta)`, `lambda2 = lambda1 + atan2(sin theta sin d cos phi1, cos d - sin phi1 sin phi2)`; longitude is returned in -180..180.

### 2.7 `base64Encode`, `base64Decode`, `decodeBodyMask` (lines 99, 116, 144)

`base64Encode` is standard RFC 4648 with `=` padding (used by tests). `base64Decode` (internal) turns four characters into three bytes, accepts `=` only as trailing padding and refuses any other character or a length not a multiple of four. `decodeBodyMask(base64, error)` decodes, requires exactly `(181 * 360 + 7) / 8 = 8,145` bytes, and unpacks most significant bit first (bit `j` of the grid is bit `7 - j % 8` of byte `j / 8`, matching numpy `packbits`) into 65,160 bytes of 0 or 1.

### 2.8 `bodyBlocked(grid, az, el)` (line 160)

Row `clamp(lrint(el) + 90, 0, 180)`, column `lrint(az) mod 360` (made positive), the same cell Python looks up.

### 2.9 `bodyDirection(heading, pitch, roll, az, el, azBody, elBody)` (line 167)

A line-for-line port of `body_mask.body_direction` (forward, level right wing, perpendicular up, roll about forward, dot products, `atan2` and `asin`). The Catch2 test holds it to the Python cases.

### 2.10 `cutMesh(mesh, rotation, limit)` (line 185)

For every non-apex vertex (length over 1e-9 m): its ENU direction is the vertex turned by `rotation`; `az = bearingEnu(x, y)`, `el = asin(z / len)`; `lim = limit(az, el)`; when `lim < len` the vertex is scaled by `max(lim, 0) / len` (0 collapses it to the apex). The overlay passes a limit that returns 0 for a body-blocked direction and the table's `cutRange / cos(el)` otherwise (`cutRange` is horizontal, the vertices are slant distances).

## 3. Known limitations

- `loadFcmask` reads the file on the thread that calls it. `App::applyMasks` calls it on the main thread, so a change in a table's file is a one-off frame stall (deferred).
- Little-endian only (checked at compile time).
- `bodyBlocked` and `nearerBearing` rely on the default floating-point rounding mode.
- `cutMesh` limits distance per vertex, so a triangle's interior between a cut and an uncut vertex is a straight chord; with a few hundred vertices per beam this is invisible.

## 4. Verification

`viewer3d/tests/test_masks.cpp` (six `TEST_CASE`s, lines 20-94): `loadFcmask` reads the Python fixture (`tests/data/mask_fixture.fcmask`, expected values in `mask_fixture.json`) and refuses a bad magic, wrong length and missing file; it opens a file in a folder named with accented, Greek and Chinese letters; `cutRange`, `fencePoint` and `heightAlong` match the values Python computed for the fixture; body masks decode and look up like Python (including a bad base64 and a wrong length); `bodyDirection` matches the Python cases; `cutMesh` shortens and collapses vertices. The viewer self-test (`viewshed`, `fence`, `cut_beams`, `cut_body`) exercises the same functions end to end.

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The code is window-free C++ in `fc3dcore` and is tested in `test_masks.cpp` against values Python wrote (`mask_fixture.fcmask` and `mask_fixture.json`), so the viewer draws what FlightCore computes.
- `loadFcmask` validates the magic `FCMASK1\0`, `nAz == 720`, the range count and the exact length `40 + 8n + 6 * 720 n` before copying, so a truncated or wrong file is refused with a reason instead of misread.
- It opens the file through `std::filesystem::u8path`, so a folder with accented, Greek or Chinese letters works (final review fix M4, tested).
- `nearerBearing` uses `std::lrint`, which rounds halves to even like Python's `round`, so both sides pick the same bearing at a tie.
- `cutRange` uses `std::lower_bound` on the running maxima of one bearing's row, so one beam-vertex lookup costs a binary search.
- `bodyDirection` is a line-for-line port of `body_mask.body_direction`, and `decodeBodyMask` unpacks bits in numpy `packbits` order, so body masks match Python exactly.
- `base64Decode` accepts `=` only as trailing padding and refuses any other character or bad length, and `decodeBodyMask` requires exactly 8,145 bytes.

**Cons and limits**

- `loadFcmask` reads the file on the calling thread; `App::applyMasks` calls it on the main thread, so a changed table is a one-off frame stall (deferred).
- The code is little-endian only (a `static_assert` on `__BYTE_ORDER__`), and `bodyBlocked` and `nearerBearing` rely on the default floating-point rounding mode.
- `cutMesh` limits the distance per vertex, so a triangle between a cut and an uncut vertex is a straight chord; this is invisible only because a beam has a few hundred vertices.
- The ridge and the cut use the nearer of the two table bearings (0.5 degree steps), so the cut edge is stepped at that resolution; only the viewshed shader blends between bearings.
- The rules are duplicated from Python (`mask_cache.py`, `terrain_mask`, `body_mask`, `geo`), so a rule changed on one side only would make the two views disagree until the fixture is regenerated.
- `destination` and `heightAlong` use a 6371 km sphere and a 4/3 effective radius, which are approximations of the real Earth and of refraction.
