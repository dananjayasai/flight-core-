# Code Walkthrough: `fgcore/los/mask_cache.py` (sub-project E3)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 138 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E3 spec 3.5. Horizon tables take about 83 ms to build, but 64 emitters at start-up would still be several seconds, and the 3D viewer needs the same data. So every table is written to a `.fcmask` file in a `mask_cache/` folder beside the database. The Python side reloads it (about 9.1 ms) and the viewer (`viewer3d/src/masks.cpp`) reads the very same file for the fence, the beam cuts and the viewshed shader.

## 2. Walkthrough

### 2.1 File layout and constants (lines 30-33)

`MAGIC = b"FCMASK1\0"`, `FORMAT_VERSION = 1`, `MAX_CACHE_FILES = 400`, `_HEADER = struct "<8sIIddd"` (40 bytes: magic, `n_az`, `n_range`, `lat`, `lon`, `height_m`). After the header: `float64 ranges_m[n_range]`, `float32 angles_deg[n_az * n_range]` (row-major by bearing), `uint16 ridge[n_az * n_range]`, all little-endian. File length is exactly `40 + 8 n + 6 * 720 n`. At 400 files the folder can reach about 1 GB.

### 2.2 `write_fcmask(path, table)` (line 36)

Writes header and the three arrays (each made contiguous and cast to the little-endian dtype first). No temporary file here; `MaskCache.store` adds that.

### 2.3 `read_fcmask(path)` (line 46)

Reads all bytes and raises `ValueError` when the file is shorter than a header, the magic is wrong, `n_az != 720` or `n_range` is outside 1..65535, or the length is not the expected one. Arrays are `np.frombuffer` views copied with `astype`. Output is a `HorizonTable`.

### 2.4 `terrain_fingerprint(terrain)` (line 68)

SHA-1 of `repr(terrain.fingerprint_items())` (every DTED tile and grid file's path, size and mtime in nanoseconds, sorted; a missing file contributes -1), or the text `"none"` without terrain. It is part of every cache key, so importing or replacing a terrain file rebuilds every table.

### 2.5 `MaskCache` (line 77)

- `key(lat, lon, height_m, fingerprint)`: SHA-1 of `"{version}|{lat:.7f}|{lon:.7f}|{height:.2f}|{fingerprint}"`. Site is rounded to 1e-7 degree (about 1 cm), height to 1 cm. Rounding can straddle at the edge of a rounding step; that gives a miss, never a wrong hit.
- `path(key)`: `folder/<key>.fcmask`.
- `load(key)`: `None` on a miss. A file that fails `read_fcmask` is logged, deleted and reported as a miss. A hit touches the file's mtime (`os.utime`), which is the "recently used" mark the cap uses.
- `store(key, table, in_use=())`: creates the folder, writes `<key>.<pid>.tmp`, `os.replace`s it into place (so a reader never sees half a file) and calls `_prune`. Returns the path.
- `_prune(keep)`: sorts `*.fcmask` by mtime and deletes the oldest beyond 400, never a file in `keep`: the one just written and the tables of the keys in `in_use` (the builder passes every key a marker wants). The cap is therefore soft: with more than 400 tables in use at once the folder holds them all. A delete that fails is skipped.

## 3. Known limitations

- A crash between writing the temporary file and renaming it leaves a `*.pid.tmp` file that `_prune` never sweeps (it only globs `*.fcmask`); a deferred review note.
- Two FlightCore processes sharing one database folder share the cache; the atomic rename keeps that safe, the cap pruning can delete a file the other is using (`in_use` only knows this process's markers), which then counts as a miss.
- The fixture path in `check_mask_cache.py` is relative to the working directory (the brief required it).

## 4. Verification

`tests/check_mask_cache.py` (prints `MASK_CACHE_OK`): round trip, the exact byte layout, the key changing with the fingerprint, atomic write (no `.tmp` left), a corrupt file recovered as a miss and deleted, the 400-file cap keeping the newest (`check_mask_builder.py` checks that it spares tables in use), and the load time (about 9.1 ms). It also writes `tests/data/mask_fixture.fcmask` (an antenna 25 m above MSL at 12.0 N, 77.0 E with a straight north-south ridge 5 km east) and `mask_fixture.json` (expected values), which `viewer3d/tests/test_masks.cpp` and the viewer's self-test read.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 task 11 fix round 1. `MaskCache.store` now holds a `threading.Lock` (`_store_lock`) while it writes the temporary file, replaces it and prunes, because `MaskBuilder` runs two worker threads (`BUILD_WORKERS = 2`). Without it two stores of the same key (two emitters on one spot) could write the same `<key>.<pid>.tmp`, or prune the folder under each other. `load` took no lock at first (a deferred note); the E2 final fix wave (`fe94f2c1`) made `load` take the same `_store_lock`, so a load can no longer read a file a store is replacing (on Windows that could raise `PermissionError` and mark one emitter's mask failed). `tests/check_mask_cache.py` checks it with a held-lock case and a two-thread store/load hammer. The terrain fingerprint now includes each import file and edit tile through `LayeredTerrain.fingerprint_items`, so a changed terrain gives new keys; an undo returns the old keys and finds the old tables. Checked by `tests/check_mask_cache.py` and `check_mask_builder.py`.

## 5. Pros and cons

The strengths of the mask cache's design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- A table reloads from its `.fcmask` file in about 9.1 ms against about 83 ms to rebuild, and the 3D viewer (`viewer3d/src/masks.cpp`) reads the very same file, so Python and the viewer cannot hold different tables.
- The format is fixed and checkable: `read_fcmask` refuses a short file, a wrong magic, `n_az != 720`, an `n_range` outside 1..65535 or a wrong length, so a damaged file is never half-read.
- `store` writes `<key>.<pid>.tmp` and `os.replace`s it, so a reader never sees half a file; a file that fails to read is logged, deleted and treated as a miss.
- The key includes `terrain_fingerprint`, so importing or replacing a terrain file rebuilds every table, and rounding to 1 cm can only give a miss, never a wrong hit.
- `_prune` never deletes a file the builder says is in use, so the cap cannot remove a table the 3D viewer has been told to load.
- `store` and `load` share one lock (`_store_lock`), so two worker threads cannot write the same temporary file or read a file being replaced (important on Windows).
- The fingerprint includes import files and edit tiles through `LayeredTerrain.fingerprint_items`, so an undo returns the old keys and finds the old tables.

**Cons and limits**

- The cap counts files, not bytes, and is soft: with more than 400 tables in use at once the folder holds them all, so the folder has no hard size limit.
- A crash between writing the temporary file and renaming it leaves a `*.pid.tmp` that `_prune` never sweeps, because it only globs `*.fcmask` (a deferred review note).
- Two FlightCore processes sharing one database folder share the cache; the atomic rename keeps that safe, but pruning can delete a file the other process is using (`in_use` only knows this process's markers), which then counts as a miss.
- The lock also serialises loads: two workers cannot read two cached tables at the same moment, and each read takes a few milliseconds.
- `terrain_fingerprint` reads file sizes and times, so a file touched without changing (for example a copy that updates the time) rebuilds the tables though nothing changed.
- The fixture path in `check_mask_cache.py` is relative to the working directory.
