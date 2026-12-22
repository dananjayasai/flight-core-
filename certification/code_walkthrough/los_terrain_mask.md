# Code Walkthrough: `fgcore/los/terrain_mask.py` (sub-project E3)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 189 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note, which applies to all of `fgcore/los/`.

## 1. Purpose and Role

E3 spec section 3. For one fixed antenna, a **horizon table** holds, for each of 720 bearings (every 0.5 degrees) and each of several hundred range samples, the highest terrain elevation angle seen so far along that bearing (a running maximum), plus the index of the sample that set it (the ridge). `engine.AzElMask` now wraps one of these (it used to hold 180 profiles of 100 samples out to 50 km). A target is visible when its own elevation angle is at least the table's value for the samples strictly closer than the target. The table runs out to the radio horizon of a 20 km-high target (about 600 km for a 10 m mast), so no access an antenna can have is outside it.

## 2. Walkthrough

### 2.1 Constants (lines 26-33)

- `N_AZ = 720`, `AZ_STEP_DEG = 0.5`; `TARGET_CEILING_M = 20000` (the highest target the table covers); `DEFAULT_POST_M = 90` (used when the terrain does not say its own spacing); `MIN_POST_M = 10` (a floor, so a table never has more than about 60,000 range samples); `_STEP_ANGLE_RAD` is 0.5 degrees in radians.
- `.fcmask` stores the ridge index as `uint16`; at 10 m posts over 600 km the sample count is far below 65,535 (`mask_cache.read_fcmask` also refuses `n_range > 65535`).

### 2.2 `HorizonTable` (line 37)

- **What it does:** A dataclass: `lat`, `lon`, `height_m` (antenna height above MSL = ground + mast), `ranges_m` (float64, strictly increasing), `angles_deg[720, n_range]` (float32, never decreasing along the range axis), `ridge[720, n_range]` (uint16), and `_ranges_list`, a Python list copy of `ranges_m` made in `__post_init__` so `bisect` can search it without converting an array on every lookup (this is what makes a lookup about 1.2 microseconds). `n_range` is a property.

### 2.3 `mask_range_m(height_m)` (line 59)

- **What it does:** The table's reach: `sqrt(2 R_eff max(h,0)) + sqrt(2 R_eff 20000)`, the sum of the antenna's own radio horizon and that of a 20 km target.

### 2.4 `sample_ranges_m(post_m, max_range_m)` (line 67)

- **What it does:** Starts at `post_m` and steps by `max(post_m, r x 0.5 degrees in radians)`, so near the antenna samples are one terrain post apart and far out they are as far apart along a bearing as neighbouring bearings are across (no finer along than across). `max_range_m` is appended as the last sample.

### 2.5 `destination_points(lat, lon, bearings_deg, ranges_m)` (line 79)

- **What it does:** The great-circle direct formula of `geo.destination_point_deg`, broadcast over every bearing and range at once: `phi2 = asin(sin phi1 cos d + cos phi1 sin d cos theta)`, `lambda2 = lambda1 + atan2(sin theta sin d cos phi1, cos d - sin phi1 sin phi2)`, with `d = range / 6371 km`. Longitude is folded into -180..180. `check_destination_points_match_scalar` holds it equal to the scalar function.

### 2.6 `build_horizon_table(lat, lon, height_m, terrain, chunk=60, pause=None)` (line 93)

- **What it does:**
  1. `post` from `terrain.post_spacing_m(lat, lon)` (floored at 10 m, 90 m when the terrain gives none or `terrain` is `None`); ranges from 2.3 and 2.4; `drop = ranges^2 / (2 R_eff)`.
  2. For each chunk of 60 bearings: place every (bearing, range) point (2.5); read all heights in one vectorised `terrain.heights_m(lats, lons)` call (zeros when there is no terrain, which is sea level everywhere); the sample's angle is `degrees(arctan2(height - drop - antenna_height, range))`.
  3. `np.maximum.accumulate` along each row is the running maximum (the table value). A sample "sets a new maximum" when it is above the running maximum just before it; the ridge index is a running maximum of `where(new_max, sample_index, 0)`, i.e. the index of the latest sample that raised the maximum.
  4. `pause()` (the builder passes `time.sleep(0)`) is called between chunks so the GUI thread can take the GIL.
- **Cost:** about 83 ms for a typical site on the build PC (measured by `check_terrain_mask.check_timing`).

### 2.7 `_closer_count`, `_sea_level_beyond_deg` (lines 123, 129)

- `_closer_count` is `bisect_left(ranges, range_m - 1e-3)`: how many samples lie strictly closer than the target (1 mm tolerance so a target exactly on a sample's range does not count that sample, matching the old engine's rule).
- `_sea_level_beyond_deg` is the sea-level horizon term for targets beyond the table's last sample: the smooth-earth angle peaks at the antenna's own horizon distance `sqrt(2 R_eff h)`, so the maximum over the gap is at that distance clamped into the gap.

### 2.8 `required_elevation_deg(table, az_deg, range_m)` (line 137)

- **What it does:** The minimum elevation a target needs. `pos = az / 0.5`; the two table bearings `i0 = floor(pos)` and `i0 + 1` (wrapping) give `a0`, `a1` at index `count - 1`, blended `a0 + t (a1 - a0)`. No closer sample gives -90. Past the last sample it is also at least the sea-level term.
- **Why blended:** it keeps the required angle continuous across a bearing change, so a target crossing a bearing boundary does not flicker.

### 2.9 `_nearer_bearing`, `height_along`, `ridge_point`, `cut_range_m` (lines 158-183)

- `_nearer_bearing(az)` is `round(az / 0.5) mod 720` (Python's round-half-even; the viewer's `std::lrint` does the same).
- `height_along(h, r, e) = h + r tan(e) + r^2 / (2 R_eff)`, the inverse of the elevation formula.
- `ridge_point(table, az, range_m)` returns `(lat, lon, height_m)` of the blocking sample: `k = ridge[nearer bearing, count - 1]`, position by `destination_point_deg` at that bearing and `ranges[k]`, height by `height_along` of the stored angle. `None` when no sample is closer. **Ruling 4:** ridge and cut use the nearer bearing, not the blend, so they name a real sample.
- `cut_range_m(table, az, el)` is `searchsorted(row, el, side="left")` on the nearer bearing's row (rows never decrease, so this is a binary search): the range of the first sample whose running maximum is at least `el`; infinity when the ray clears every sample. The viewer's `cutRange` is the same rule.

## 3. Known limitations

- Nearest-post terrain reads only (no interpolation between posts), the same as `DtedTile.height_m`.
- The table's `ridge` is a `uint16`; a site with posts below 10 m and the 600 km reach could exceed 65,535 samples. `MIN_POST_M` makes that unreachable today; there is no assertion (a deferred review note).
- The table is for a fixed antenna height; a mast edit builds a new table.
- Void DTED posts read as sea level, so a void inland does not block.

## 4. Verification

`tests/check_terrain_mask.py` (prints `TERRAIN_MASK_OK`): `check_sample_ranges` (step rule, last sample); `check_destination_points_match_scalar`; `check_flat_table_matches_analytic_horizon` (smooth earth against `sqrt(2 R_eff h)`); `check_parked_mast_case_visible`; `check_ridge_blocks_and_reports_ridge` (a synthetic ridge blocks behind it, not in front, and `ridge_point` finds it; `cut_range_m` agrees); `check_vectorised_heights_match_scalar`; `check_old_and_new_agree_on_smooth_earth`; `check_timing` (build about 83 ms, lookup about 1.2 microseconds). The regression report (`certification/e3_regression_report.md`) compares the new tables with the pre-E3 mask over 8 sites: 410 flips, all visible-to-blocked, none unexplained.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 spec 4.4 (task 3, with a speed fix in task 11). Edited ground is a thin shape that a horizon table sampled at DTED spacing could step over, so `edit_horizon_samples(lat, lon, height_m, ranges, terrain)` adds the edited ground to the table's cells.

- **Inputs.** A `LayeredTerrain` with edit tiles (`getattr(terrain, "edit_tiles", None)`; a plain `TerrainLibrary` returns `None` at once, so the no-layer path is unchanged).
- **Near ground (closer than `NEAR_RANGE_M` = 2.5 km).** Edited posts are read directly every `NEAR_STEP_M` = 7 m along all 720 bearings through `edit_heights_m`. Task 11 added `_written_within`: the near grid is skipped when no tile's written box lies within 2.5 km + 100 m, because every sample would read only voids.
- **Far ground.** Each edited tile is reduced with `edit_block_maxima` to blocks no larger than half a bearing cell at the tile's nearest point (block sizes are the divisors of 540, `_BLOCK_SIZES`), each block keeping its highest post. A post at range r goes to the first range sample at or beyond r on its nearest bearing (plan ruling 3).
- **Joining.** `build_horizon_table` takes the maximum of the base elevation angle and these samples with `np.maximum.at` per chunk (`_range_bearing` is a vectorised haversine and bearing).
- **Checks.** `tests/check_terrain_edit_los.py` (`TERRAIN_EDIT_LOS_OK`): berms and a pit through a ridge, no edits leaving tables unchanged, block maxima equal to the old whole-tile reduction, and a near-grid skip that gives a bit-identical table. Timing: 64 tables rebuild in 5.18 to 5.53 s after the last edit (target 6 s).

## 5. Pros and cons

The strengths of the horizon-table design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- A table holds a running maximum per bearing, so a visibility check is a `bisect` plus a blend of two entries: about 1.2 microseconds a lookup, with `_ranges_list` kept as a Python list so no array conversion is needed per call.
- A typical site builds in about 83 ms (`check_timing`), because `build_horizon_table` reads all heights of a 60-bearing chunk in one vectorised `terrain.heights_m` call.
- `sample_ranges_m` spaces samples one terrain post apart near the antenna and no finer along a bearing than neighbouring bearings are across, so detail is spent where it matters.
- `required_elevation_deg` blends the two nearest bearings, so the required angle is continuous and a target crossing a bearing boundary does not flicker.
- The table reaches the radio horizon of a 20 km-high target (`mask_range_m`), so no access an antenna can have lies outside it.
- `ridge_point` and `cut_range_m` use the nearer bearing (ruling 4), so they name a real sample, and the stored ridge index lets `ridge_point` report where the blocking sample is.
- `pause()` between chunks lets the GUI thread take the GIL, so a build on a worker thread does not freeze the window.
- The regression report compared the new tables with the pre-E3 mask over 8 sites; every one of the 410 flips went from visible to blocked and none was unexplained.

**Cons and limits**

- Terrain is read nearest-post with no interpolation between posts, the same as `DtedTile.height_m`.
- The ridge index is a `uint16`; a site with posts below 10 m and the 600 km reach could exceed 65,535 samples. `MIN_POST_M` makes that unreachable today but there is no assertion (a deferred review note).
- A table is built for one fixed antenna height; a mast edit builds a new table.
- Void DTED posts read as sea level, so a void inland does not block.
- `ridge_point` and `cut_range_m` use the nearer bearing while `required_elevation_deg` uses the blend, so they can differ slightly at a bearing boundary.
- The table covers targets only up to `TARGET_CEILING_M` = 20,000 m.
- With edits (E2), edited ground beyond 2.5 km (`NEAR_RANGE_M`) is reduced to block maxima and attached to the first range sample at or beyond its range on the nearest bearing, an approximation. 64 tables rebuild in 5.18 to 5.53 s against a 6 s target, so a slower PC may miss it.
- Inside 2.5 km edited ground is sampled every 7 m along each of the 720 bearings, which are about 21.8 m apart at 2.5 km, so a narrow edit lying along a bearing could slip between two rays; the E2 ledger judged this acceptable for the 15 m smallest top width (Task 3 deferred note).
