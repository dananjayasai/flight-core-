# Code Walkthrough: `fgcore/los/earth_model.py` (sub-project E3)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 27 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note, which applies to all of `fgcore/los/`.

## 1. Purpose and Role

E3 spec section 3 needs the Earth model in two places that must not import each other: `engine.py` (straight-line checks, `check_access_from_mask`) and the new `terrain_mask.py` (horizon tables). The constants and the two curvature functions were moved out of `engine.py` into this file. `engine.py` re-exports the same names (`_EARTH_RADIUS_M`, `_EFFECTIVE_EARTH_RADIUS_M`, `curvature_drop_m`, `elevation_angle_deg`), so every existing caller keeps working unchanged.

## 2. Walkthrough

### 2.1 Constants (lines 10-11)

- **What they do:** `EARTH_RADIUS_M = 6371000.0` is the mean radius used for great-circle positions and for the viewer's shader; `EFFECTIVE_EARTH_RADIUS_M = EARTH_RADIUS_M * 4/3` is the standard-atmosphere refraction model (a ray bends slightly around the Earth, so the Earth is treated as 4/3 larger for rays).
- **Observations:** The C++ viewer repeats both values (`masks.h` `kEarthRadiusM`, `kEffectiveEarthRadiusM`) and the shader's `R` and `REFF`; the Catch2 fixture test and the viewshed self-test are what hold them equal.

### 2.2 `curvature_drop_m(range_m)` (line 14)

- **What it does:** How far a point at horizontal `range_m` lies below the observer's flat tangent plane: `range^2 / (2 R_eff)`.
- **Inputs/outputs:** metres in, metres out. No error handling; a negative range gives the same drop as its absolute value.

### 2.3 `elevation_angle_deg(observer_height_m, target_height_m, range_m)` (line 20)

- **What it does:** Lowers the target by `curvature_drop_m(range_m)`, then returns `degrees(atan2(target' - observer, range))`. 0 is level, positive is above the horizon. A range of zero or less returns 90 (the caller's geometry is degenerate; straight up is the safe answer for "very close").
- **Inverse:** `terrain_mask.height_along` (`h + r tan e + r^2/(2 R_eff)`) undoes this, so a table's angle can be turned back into a ridge height.

## 3. Known limitations

- Free-space 4/3-Earth refraction only; no ducting, no atmosphere layers.
- The mean radius is a sphere; the WGS84 ellipsoid differs by up to about 0.3% (the 3D view and DTED are geodetic, the maths here is spherical, as in `geo.py`).

## 4. Verification

- `tests/check_terrain_mask.py` `check_flat_table_matches_analytic_horizon` compares a table over sea level with the analytic horizon distance `sqrt(2 R_eff h)`, using these two functions.
- `tests/check_mask_detection.py` and the existing LOS checks run through the `engine.py` re-exports, which proves the aliases still resolve.

## 5. Pros and cons

The strengths of this small module, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The constants and the two curvature functions live in one 27-line file that `engine.py` and `terrain_mask.py` both import, so the two cannot import each other and cannot disagree about the Earth.
- `engine.py` re-exports the same names (`_EARTH_RADIUS_M`, `curvature_drop_m` and so on), so every existing caller keeps working unchanged.
- `elevation_angle_deg` and `terrain_mask.height_along` are exact inverses, so a stored table angle can be turned back into a ridge height.
- `elevation_angle_deg` returns 90 for a range of zero or less instead of dividing by zero, a safe answer for "very close".
- `check_flat_table_matches_analytic_horizon` compares a table over sea level with the closed form `sqrt(2 R_eff h)`, so the maths is checked against an independent answer.

**Cons and limits**

- Refraction is only the standard 4/3-Earth radius; there is no ducting, no weather and no atmosphere layers.
- The Earth is a sphere; the WGS84 ellipsoid differs by up to about 0.3%, while the 3D view and DTED are geodetic.
- The C++ viewer repeats both radii (`masks.h` and the shader's `R` and `REFF`); only the Catch2 fixture test and the viewshed self-test hold them equal.
- There is no input checking: a negative range gives the same drop as its absolute value, and a range of zero or less silently returns 90, which could hide a caller's bad geometry.
