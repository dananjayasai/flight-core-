# Code Walkthrough: messages and the TCP link (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 131 (`viewer3d/src/messages.h`) + 344 (`messages.cpp`) + 55 (`link.h`) + 126 (`link.cpp`), counted with `wc -l` (112 and 287 when first written; E3 added 21 and 57).
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`messages` defines the typed form of every line FlightCore sends the viewer (`scene`, `state`, `camera`, `visible`, `standalone`, `quit`), parses a received line into one of them, and builds the lines the viewer sends back (`ready`, `selected`, `edit`, `key`, `camera_pose`). `link` carries those lines over one TCP connection to `127.0.0.1`: a reader thread splits and parses incoming bytes, the render thread collects the parsed messages once per frame. Both are in the window-free `fc3dcore` library and are unit-tested. The field-by-field message tables are in [view3d_overview.md](view3d_overview.md) section 2; this record walks the code.

## 2. Walkthrough

### 2.1 Types (`messages.h`)

Plain structs. `ModelRef` (path and six offsets, metres and degrees). `SceneObject` (id, kind, name, optional lat/lon/alt_m, `mast_height_m`, `facing_deg`, optional `range_m`, optional `model`, `editable`). `RoutePoint`, `Route`. `Layers` (`beams`, `access`, `rings` string, `trails`, `routes`, `labels`, `edit`; defaults beams/access/trails/routes/labels true, rings "off", edit false). `SceneMsg`, `MovingPose`, `Beam` (colour `std::array<float, 3>`), `Access` (optional `attachment_id`, optional `pd`), `StateMsg`, `CameraMsg`, `VisibleMsg`, `StandaloneMsg`, `QuitMsg`. `Incoming` is a `std::variant` of the six message types.

### 2.2 Field helpers (`messages.cpp`, anonymous namespace)

All throw the file-local `FieldError` (a `std::runtime_error`) naming the full path, such as `scene.objects[2].kind: missing`.

- **`field(j, key, where)`**: the JSON value at `key`, or throws "`where.key: missing`".
- **`num`**: a finite number; throws "not a number" or "not finite".
- **`optNum`**: a number, or null/missing as `std::nullopt`.
- **`str`**: a string; throws "not a string".
- **`optStr`**: a string; null and missing give `""`.
- **`boolean`**: a JSON boolean; throws "not true/false".
- **`array`**: an array; throws "not a list".
- **`checkLatLon(lat, lon, where)`**: latitude within [-90, 90] and longitude within [-180, 180], else "where.lat: out of range" or "where.lon: out of range".

### 2.3 `parseScene`, `parseState`, `parseCamera` (anonymous namespace)

**`parseScene(j)`.** For each entry in `objects`: `id` and `kind` strings; `kind` must be `sut`, `facility`, `aircraft`, `marine` or `ship`; `name` string; optional `lat`, `lon`, `alt_m`. A non-moving kind (anything but `sut` and `aircraft`) must have both `lat` and `lon`, and they are range-checked. A moving kind's `lat`/`lon` are read but not range-checked, and are never used. `mast_height_m` and `facing_deg` are required finite numbers, `range_m` is optional. `model` must be present; null means none, otherwise `path` and the six offsets are required. `editable` is a required boolean. Then `routes` (each `owner_id`, `points` with finite `lat`, `lon`, `alt_m` and a range check), optional `basemap` and `labels_dir`, `layers` with the seven fields (`rings` must be `off`, `ring` or `dome`), and `trail_seconds`. A bad value anywhere throws; nothing half-parsed is returned.

**`parseState(j)`.** `t` number; `moving` entries with `id` and six numbers and a lat/lon range check; `beams` entries with `owner_id`, `attachment_id` (read as a number, cast to `int`), `shape` (`cone` or `sector`), `faint`, five numbers (`az_deg`, `half_az_deg`, `el_deg`, `half_el_deg`, `range_m`) and `colour`, a list of exactly 3 numbers; `access` entries with `emitter_id`, optional `attachment_id`, `target_id`, `detected`, optional `pd`.

**`parseCamera(j)`.** `mode` string. `look_at` needs `id`; `pose` needs `lat`, `lon` (range-checked), `alt_m`, `heading_deg`, `pitch_deg`, `range_m`; `follow_sut` needs nothing; any other mode throws "camera.mode: unknown".

### 2.4 `parseLine(line, error)`

Parses with `nlohmann::json::parse`; a parse error sets "bad JSON: ..." and returns nothing. The value must be an object with a string `type`. `scene`, `state`, `camera` go to the parsers above; `visible` reads the boolean `value`; `standalone` and `quit` carry no fields. An unknown type, a `FieldError` or any other `json::exception` sets `error` and returns `std::nullopt`. The function never throws.

### 2.5 `sameModel(a, b)`

True when both are empty, or both hold the same path and all six offsets (exact double equality). `ObjectSet::applyScene` uses it to decide whether to reload a model.

### 2.6 Outgoing builders

`makeReady(token, hwnd, version)` gives `{"type":"ready","token":..,"hwnd":..,"version":..}`; `makeSelected(id)`; `makeEditPosition(id, lat, lon)` and `makeEditFacing(id, facing_deg)` (two different shapes: one has `lat`/`lon`, the other `facing_deg`); `makeKey(key)`; `makeCameraPose(lat, lon, alt_m, heading_deg, pitch_deg, range_m)`. Each returns one compact JSON line without the newline. nlohmann's default object type keeps keys sorted, so key order in the output is alphabetical; readers do not depend on order.

### 2.7 `Link` (`link.h`, `link.cpp`)

**Members.** `socket_` (guarded by `sendMutex_` once connected), `wsaStarted_`, `reader_` (a `std::thread`), `inboxMutex_` and `sendMutex_`, `inbox_` (parsed messages), `open_` (`std::atomic<bool>`). `kMaxPending` is 4 MiB.

**`Link::~Link`.** Calls `close()`.

**`Link::connect(port, error)`.** Refuses a second connect ("already connected"). `WSAStartup(2.2)`, a TCP socket, an `inet_pton` address of `127.0.0.1` (the only address ever used), blocking `connect`. On failure it closes the socket and returns false with "could not connect to 127.0.0.1:N". On success it sets `TCP_NODELAY` (small lines go out at once), sets `open_`, and starts `readLoop` with a copy of the socket handle.

**`Link::readLoop(sock)`.** Runs on the reader thread. `recv` into a 64 KiB buffer and append to `pending`; zero or negative ends the loop. If `pending` exceeds 4 MiB with no newline, it logs "dropped N bytes with no newline", clears it and keeps reading. Otherwise it splits on `\n`: strips a trailing `\r`, skips empty lines, calls `parseLine`; a good message is pushed to `inbox_` under `inboxMutex_`, a bad line logs "skipped a bad message from FlightCore: <reason>" and is dropped. Consumed bytes are erased. When the loop ends it sets `open_ = false`. It uses only its own copy of the socket, never `socket_`, so `close()` invalidating `socket_` cannot race with it; `shutdown` in `close()` makes `recv` return.

**`Link::send(line)`.** Does nothing if not open. Appends `"\n"`, takes `sendMutex_`, and writes in a loop until everything is sent. A failed or zero-byte `send` sets `open_ = false` and returns. Safe to call from any thread (the render thread, and the self-test).

**`Link::drain(out)`.** Reads `open_` first, then takes `inboxMutex_`, moves every queued message to `out` and clears the queue; returns the `open_` value read before. Because `open_` goes false only after the reader has pushed everything it parsed, messages that arrived before the close are returned by the same call that first reports the close.

**`Link::close()`.** Under `sendMutex_`: `shutdown(SD_BOTH)`, `closesocket`, `socket_ = INVALID_SOCKET`. Then joins the reader, sets `open_ = false` and calls `WSACleanup` if it started Winsock. Idempotent.

**Mutex use.** `inboxMutex_` guards `inbox_` between the reader thread (push) and the render thread (drain). `sendMutex_` guards `socket_` between `send` and `close`.

## 3. Known limitations

- `attachment_id` is read as a double and cast to `int` without a range check; a value far outside the `int` range is undefined behaviour. FlightCore only sends small integers.
- A moving object's `lat`/`lon` in a scene are not range-checked (they are unused).
- `connect` calls `WSAStartup` on every attempt but `close()` calls `WSACleanup` once, so repeated failed `connect` calls on one `Link` leak Winsock reference counts. The viewer connects once.
- A failed `send` marks the link closed but does not close the socket; the reader thread ends when the peer's close arrives or `close()` runs.
- `makeReady`'s key order is alphabetical, not the plan's order. Harmless.
- Wrong-type values (for example a string where a number is expected) are rejected by the helpers, but the Catch2 tests do not exercise that path.

## 4. Verification

- `tests/test_messages.cpp`: "scene parses objects, routes and layers", "state parses moving poses, beams and access with null pd", "small messages parse" (visible, standalone, quit, and the camera modes pose and look_at), "bad lines are refused with a reason" (bad JSON, unknown type, missing type, missing `kind`, `lat` 95 out of range, unknown camera mode, each checked for the field name in the error), "outgoing lines use the protocol's names".
- `tests/test_link.cpp`: "Link receives, skips bad lines, sends and notices close" (a real listening socket on `127.0.0.1`: a good line, a bad line and a quit arrive, only two messages come out; `send` delivers `{"type":"key","key":"F11"}\n`; closing the peer makes `drain` return false) and "Link reassembles a split line and refuses a second connect" (a line split across two `send` calls with a 100 ms gap arrives as one message; the second `connect` fails with "already connected").
- `tests/check_view3d_feed.py` (Task 8) checks the Python side that produces these fields. No check feeds real `build_scene`/`build_state` output to the C++ parser; the self-test's JSON text is hand-written to the same field names.

## 5. E3 update (terrain and body masking)

- **`optBoolean(j, key, where, fallback)`** (`messages.cpp` line 68): a boolean at `key`, or `fallback` when the key is missing, so an E1-style `scene` without the new layer keys still parses.
- **Scene layers** (lines 162-165): `fence` false, `viewshed` false, `cut_beams` true, `access_reasons` true by default (`messages.h` `Layers`, line 48).
- **Body masks per object** (lines 125-130): `body_masks` is an optional array of `{attachment_id, bits}`; `SceneObject.body_masks` (`messages.h` line 35) holds `(id, base64)` pairs. The base64 is decoded later by `decodeBodyMask`, so a bad mask is logged and ignored there rather than refusing the whole scene.
- **Access reasons** (lines 222-234): `reason` is optional (default `detected` when detected, else `other`) and must be one of detected, terrain, body, range, sector, other, or the entry is refused with a `FieldError` naming `access[i].reason`; `ridge` is optional (`null` allowed), an object with finite `lat`, `lon`, `alt_m` checked by `checkLatLon`.
- **`parseMasks`** (line 242) and the dispatch `type == "masks"` (line 302): `MasksMsg { std::vector<MaskEntry> emitters }`; each entry needs `id`, `file`, and a `viewshed` object with `on` (bool), `mode` (sut, msl or agl, else refused), `height_m`, `range_m`. `Incoming` (`messages.h` line 113) gains `MasksMsg`.
- **Tests:** `viewer3d/tests/test_messages.cpp` (now 220 lines): "E3 layer keys default when missing and body masks parse", "masks lines parse and a bad mode is refused", "access reasons and ridges parse; an unknown reason is refused".

## 6. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `parseLine` never throws: bad JSON, an unknown type or any missing or wrong field returns `std::nullopt` with a reason that names the full field path (for example `scene.objects[2].kind: missing`), so a bad line is easy to diagnose.
- Nothing half-parsed is returned; a bad value anywhere in a message rejects the whole message, so the scene never holds partial data.
- Latitude and longitude, `kind`, the `rings` value, camera mode, colour length and the E3 access reasons are range- or value-checked at the boundary.
- `Link` talks only to `127.0.0.1` over one TCP connection with `TCP_NODELAY`, so small lines go out at once and nothing leaves the PC.
- A reader thread parses off the render thread and the render thread only collects with `drain`, with `inboxMutex_` and `sendMutex_` each guarding one thing; the reader uses its own copy of the socket so `close()` cannot race with it.
- `drain` reads `open_` before taking the queue, so messages that arrived before a close are delivered by the same call that first reports the close.
- A line with no newline beyond 4 MiB is dropped and logged rather than growing memory without limit, and `Link` tests cover a bad line, a split line and a peer close over a real socket.
- E3 keys use `optBoolean` with defaults, so an older-style `scene` without the new layer keys still parses, and a bad body mask is logged and ignored later instead of refusing the whole scene.

**Cons and limits**

- `attachment_id` is read as a double and cast to `int` with no range check; a value far outside `int` is undefined behaviour (FlightCore only sends small integers).
- `connect` calls `WSAStartup` on every attempt but `close()` calls `WSACleanup` once, so repeated failed connects on one `Link` leak Winsock reference counts (the viewer connects once).
- A failed `send` marks the link closed but does not close the socket; the reader thread ends only when the peer closes or `close()` runs. In the viewer this costs little: the next `drain` reports the close and `run` then calls `close()`.
- A moving object's `lat` and `lon` in a scene are not range-checked (they are unused).
- The wrong-type paths of the field helpers are not exercised by the Catch2 tests, and no check feeds real `build_scene` or `build_state` output to the C++ parser; the self-test JSON is hand-written to the same field names.
- The code is Windows-only (Winsock), and keys in outgoing lines are in alphabetical order, which readers must not depend on.
- The `terrain_ui` message tests were written after the code (a noted deviation).

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 tasks 4 and 10, in `viewer3d/src/messages.{h,cpp}` (170 lines added).

- **Incoming `terrain`** (`TerrainMsg`, with `ImportRef {id, files}` and `TileRef {file, ti, tj}`): tiles are given as grid indices, not bounds (plan ruling 1). Limits: `ti` within +/-1600, `tj` within +/-3600, `changed` four finite numbers with west < east, south < north and inside +/-180 / +/-90. Errors name the field, for example `terrain.tiles[0].ti: not an integer`.
- **Incoming `terrain_ui`** (`TerrainUiMsg`): `active`, `gesture` (`select`, `click`, `line`, `polygon` or `brush`), `radius_m` (the brush radius) and the outlines (at most 500, 2,000 points per line, 2,000 gesture points).
- **Outgoing** `terrain_gesture` (`tool`: click, line, polygon, brush; `points` as `[lat, lon]`), `terrain_select` (`id` or null), `terrain_move` (`id`, `from` and `to` as `[lat, lon]`; FlightCore moves the edit by the difference, `validate_terrain_move`) and `terrain_key` (`Delete`, `Undo`, `Redo`).
- **Checks.** `viewer3d/tests/test_messages.cpp` (terrain cases and three `terrain_ui` cases; the message cases for `terrain_ui` were written after the code, a noted deviation).
