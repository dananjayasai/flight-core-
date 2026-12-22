# Code Walkthrough: `viewer3d/src/terrain_layer.h`, `terrain_layer.cpp` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 304 (`wc -l`: header 55, source 249)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 8. The terrain layers on the globe above the DTED base. One GDAL elevation layer per import (each over a VRT of its files, named `fc3d-import-<id>`, a `MosaicElevationLayer`) and, on top, one `EditElevationLayer` (`fc3d-edits`) that serves the baked tiles FlightCore wrote. osgEarth lets the later layer win where it has data, so the order is DTED, imports bottom to top, edits. A `terrain` message (`messages.h`) swaps them in and redraws only the changed area.

**Inputs and outputs.** `TerrainLayers(mapNode, tempDir)`; `apply(TerrainMsg)` takes the import list, the tile list (`{file, ti, tj}`) and `changed` bounds, and returns the bounds redrawn (nothing for the whole globe). The import VRTs are written under `tempDir`.

## 2. Walkthrough

### 2.1 `EditElevationLayer` (terrain_layer.cpp, line 45)

A custom `osgEarth::ElevationLayer` registered with `META_Layer`. `init` sets the global-geodetic profile, 257-post tiles, `kMinLevel = 11`, `kMaxDataLevel = 14` and one fixed data extent covering the whole globe at those levels. Level 14's 257 posts are about 4.8 m apart, finer than the edit grid's 10.3 m, so resampling adds under a metre of error (level 13's 9.5 m posts gave up to 2.3 m on 25-degree slopes); below level 11 a thin edit would alias into lone spikes, so those levels see no edits. The extent is fixed because osgEarth's elevation pool reads a layer's extents only when the map's layer list changes: extents that followed the tiles left the pool sampling edits at DTED's coarser level.

`setTiles` replaces the tile list under a mutex, safe while osgEarth worker threads read it. `createHeightFieldImplementation(key)` finds the tiles overlapping the key's extent, then fills a 257 x 257 `osg::HeightField` post by post from `HeightTile::bilinear`, leaving `NO_DATA_VALUE` where no tile has a height so the layers below show through. It returns `INVALID` at once when no tile overlaps or no post got a height.

### 2.2 `TerrainLayers::apply` (line 137)

Rebuilds the import layers only when the list differs (`sameImports`); loads edit tiles not seen yet (files are never rewritten, so `loaded_` caches by path) and drops the ones no longer listed; skips and logs a file it cannot read. The edit layer is on the map only while it has tiles: a layer that spans the globe with nothing in it would still make the pool sample every tile finely, and "no edit tiles" must mean the map is exactly what it was without the layer. The last tile going removes the layer and the first tile arriving adds it (each redraws the whole globe by itself); only a change with the layer staying on calls `TerrainEngine::invalidateRegion(extent, minLevel = 11)` (all levels would also regenerate the coarse parents that cover the far view and flash). A new layer revision (`dirty()`) makes the elevation pool drop what it cached, so picks and placed objects read the new ground, and `ObjectSet::reclamp()` re-clamps objects to it. Import layers use `MosaicElevationLayer` (`view3d_dted_earth.md`) so an edit on top of an import does not wait for osgEarth's per-post read either.

`setFallbackRedraw` switches to removing and re-adding the edit layer (the spec's fallback; the self-test times both and `invalidateRegion` is kept). `tileCount` reports the tiles served. `safeId` (line 129) makes an import id file-name safe.

## 3. Error handling

An unreadable tile file or import is logged and skipped. A `terrain` message the parser refuses (limits in `messages.cpp`, errors that name the field, for example `terrain.tiles[0].ti: not an integer`) never reaches `apply`. A tile with no data in a requested key returns `INVALID`, which osgEarth treats as "not here".

## 4. Known limitations

- Adding the first edit tile or removing the last redraws the whole globe (a layer-list change); only later edits are partial.
- Edits on a DTED-edge or void tile still pay osgEarth's 0.2 to 0.9 s first read, because only void-free interior tiles take the one-window read.
- A tile edge can show a hairline crack where neighbouring terrain tiles of different detail disagree; the map is built with a 2% height-field skirt (`heightFieldSkirtRatio = 0.02` in `earth.cpp`), which leaves at most one crack in the self-test pictures (limit 2).

## 5. Verification

Catch2: `test_messages.cpp` (the `terrain` message). Viewer self-test (`fc3d --selftest`): `terrain_apply` (new ground read by the elevation pool 16 ms after the message, apply call 1 ms), `terrain_no_flash`, `terrain_heights` (200 posts, largest difference 0.755 m, limit 1.0), `terrain_edges` (2.72 m, limit 3), `terrain_objects`, `terrain_detail`, `terrain_seam`, `terrain_import`, four pictures with a crack count, `terrain_perf` (+0.34 ms against a +1 ms limit with 2 imports and 50 edit tiles). Numbers are in `progress/PROGRESS_LOG.md`.

## 6. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- Layers are stacked DTED, imports bottom to top, then `EditElevationLayer`, with later layers winning where they have data, so edits override imports and imports override the base.
- `EditElevationLayer` uses level 14 (about 4.8 m posts, finer than the 10.3 m edit grid), so resampling adds under a metre of error; level 13 gave up to 2.3 m on 25-degree slopes.
- Only the changed area is redrawn through `invalidateRegion(extent, minLevel = 11)`, so most edits do not flash the globe; the self-test `terrain_apply` saw new ground in the elevation pool 16 ms after the message.
- The edit layer is on the map only while it has tiles, so with no edits the map is exactly what it was without the layer and sampling costs nothing.
- Edit tiles are cached by path (`loaded_`) because files are never rewritten, and an unreadable tile or import is logged and skipped.
- `setTiles` swaps the tile list under a mutex, safe while osgEarth worker threads read it.
- Import layers use `MosaicElevationLayer`, so an edit on top of an import avoids osgEarth's slow per-post read.
- Self-test results are measured: `terrain_heights` largest difference 0.755 m (limit 1.0), `terrain_edges` 2.72 m (limit 3), `terrain_perf` +0.34 ms (limit +1 ms).

**Cons and limits**

- Adding the first edit tile or removing the last redraws the whole globe (a layer-list change); only later edits are partial.
- Edits on a DTED-edge or void tile still pay osgEarth's 0.2 to 0.9 s first read, because only void-free interior tiles take the one-window read.
- A hairline crack can still show at a tile edge between terrain tiles of different detail; a 2% skirt (`heightFieldSkirtRatio = 0.02`) leaves at most one in the self-test pictures (limit 2).
- Levels below 11 see no edits, because a thin edit would alias into lone spikes there.
- The edit layer's data extent is fixed to the whole globe at levels 11 to 14, because osgEarth's elevation pool reads extents only when the layer list changes; while any edit exists, the pool therefore samples everywhere at the fine edit level, not only where the edits are (the code comment in `terrain_layer.cpp` says so).
- `setFallbackRedraw` (remove and re-add the layer) exists as the spec's fallback but is used only by the self-test timing.
