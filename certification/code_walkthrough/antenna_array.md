# Code Walkthrough: `fgcore/los/antenna_array.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 140
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module gives any aircraft-type entity (the SUT, or an airborne emitter) an 8-antenna RWR-style array: pure geometry answering "which octant covers this bearing, and does that octant's dorsal/ventral elevation limit block this elevation." Per its own header docstring, it is deliberately scoped to geometry only — "no detection physics, no GUI" — with no Qt/PySide6 import, the same testability-without-a-`QApplication` isolation as `fgcore.los.detection`. It is "sub-project B1" of the three-part RWR decomposition referenced in `fgcore/los/rwr.py`'s own header, and is consumed by that module (`rwr.py`'s `check_rwr_detection`, reviewed in `rwr.md`) to provide the antenna-geometry gate of the overall RWR detection check.

## 2. Walkthrough

### 2.1 Module docstring and `NUM_OCTANTS` / `OCTANT_WIDTH_DEG` / `ELEVATION_BLIND_CUTOFF_DEG`

- **What it does:** Documents the ring layout: 8 octants, each 45° wide, centered on the aircraft's own heading (octant 0 = nose, then every 45° around: 1=045, 2=090, 3=135, 4=180/tail, 5=225, 6=270, 7=315), with dorsal (top-mounted, blind below) and ventral (belly-mounted, blind above) antennas alternating starting at the nose (even index = dorsal, odd = ventral). `ELEVATION_BLIND_CUTOFF_DEG = 60.0` is the default blind-cone cutoff for every octant.
- **Why it's built this way:** The docstring is explicit that the alternating dorsal/ventral pattern "was confirmed with the user during brainstorming (see the design spec's own 'Antenna geometry' section) — it produces a deliberately asymmetric blind-zone pattern, not a symmetric one." `ELEVATION_BLIND_CUTOFF_DEG`'s own comment candidly labels it "a first-pass default, not a measured/textbook value."
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Both disclosures are good practice: the alternating-pattern design choice is explicitly attributed to a user decision rather than presented as an engineering derivation, and the blind-cutoff angle is explicitly flagged as a placeholder default rather than a validated real-world antenna specification. A certifier reviewing this module should treat `ELEVATION_BLIND_CUTOFF_DEG` as a tunable, not-yet-validated parameter, exactly as the comment itself already states.

### 2.2 `AntennaCoverageResult` dataclass

- **What it does:** Holds `octant_index` (0–7), `is_dorsal`, and `has_line_of_sight` — explicitly documented as "pure geometry — it says nothing about whether a signal would actually be strong enough to detect there (a separate, later sub-project's job)."
- **Why it's built this way:** Keeps this module's output strictly geometric, consistent with the whole file's stated scope; the actual detection decision (combining this geometry with link-budget range) is deliberately left to `fgcore.los.rwr` (B2), not folded in here.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns — a clean, correctly-scoped separation of concerns between this file (B1, geometry) and `rwr.py` (B2, physics).

### 2.3 `octant_is_dorsal()`

- **What it does:** `return octant_index % 2 == 0` — even octants (0,2,4,6 = nose/090/180/270) are dorsal, odd (1,3,5,7 = 045/135/225/315) are ventral.
- **Why it's built this way:** Directly implements the alternating pattern described in §2.1, with the docstring reiterating the same "confirmed with the user" attribution.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Correct, trivial parity check matching the documented convention exactly.

### 2.4 `resolve_octant()`

- **What it does:** Resolves which of the 8 octants a target bearing falls into relative to the aircraft's own heading. Computes the heading-relative bearing via `angle_diff_deg` (reused from `fgcore.mapping.geo`), folds the signed `(-180, 180]` result into `[0, 360)` via `% 360.0`, then `round(relative_bearing_deg / OCTANT_WIDTH_DEG) % NUM_OCTANTS`.
- **Why it's built this way:** The docstring explains the rounding-based binning precisely: each octant spans ±22.5° around its own center, so this correctly bins, e.g., 22.4° relative bearing into octant 0 and 22.6° into octant 1 — a `round()`-to-nearest-center approach rather than a `floor()`-based bucketing, which is the correct way to assign a continuous bearing to the octant whose *center* it is nearest to, matching the "centered on the aircraft's own heading" framing from §2.1.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The boundary behavior was independently checked: Python's `round()` uses banker's rounding (round-half-to-even) for an exact tie (e.g., exactly 22.5°), which could bin an exact tie bearing into either neighboring octant depending on which octant index is even — a negligible, essentially unreachable edge case for a continuous real-valued bearing input, and not a concern in practice. The final `% NUM_OCTANTS` correctly wraps a `round()` result of `8` (from a relative bearing very close to 360°) back to octant `0`, which is necessary and correctly present.

### 2.5 `_has_line_of_sight()`

- **What it does:** For a dorsal octant, returns `elevation_deg >= -ELEVATION_BLIND_CUTOFF_DEG` (sees down to, and including, that many degrees below local horizontal). For a ventral octant, returns `elevation_deg <= ELEVATION_BLIND_CUTOFF_DEG` (sees up to, and including, that many degrees above local horizontal).
- **Why it's built this way:** The docstring notes both boundaries are inclusive (`>=`/`<=`, not strict), explicitly matching `fgcore/los/engine.py`'s own equivalent boundary convention (`visible = actual_elevation >= required_elevation`) — a deliberate, cross-file consistency choice for how boundary cases are treated across this project's LOS-related modules.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Correct and internally consistent with the dorsal/ventral semantics stated in §2.1 (dorsal = top-mounted, blind *below* — so it must tolerate elevation down to `-CUTOFF`, not up to `+CUTOFF`; the code has this the right way around on inspection).

### 2.6 `antenna_coverage()`

- **What it does:** The module's main entry point. Computes the true bearing and horizontal range from the aircraft to the target fresh (never reusing an existing `AccessReading`'s own azimuth). Explicitly bypasses `elevation_angle_deg`'s own `range_m <= 0` shortcut (which would return a flat `90.0` for *any* co-located point) for this specific caller: when `range_m <= 0`, it derives elevation directly from the sign of the height difference (`+90.0` if target is above, `-90.0` if below, `0.0` if exactly equal), rather than always returning `+90.0`. For `range_m > 0`, it defers to `fgcore.los.engine.elevation_angle_deg` normally. Resolves the octant (§2.4) and its dorsal/ventral-ness (§2.3), then the blind-cone check (§2.5).
- **Why it's built this way:** Both design choices are explicitly justified in the docstring. The "compute bearing/elevation fresh, never from an existing `AccessReading`" rule is explained by a specific, named prior inconsistency: `AccessReading`'s own `azimuth_deg` points in different directions depending on which of `fgcore.los.engine`'s two check functions produced it — an inconsistency the radar detection engine's own aspect-angle calculation (cross-referenced to `docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md`) already had to work around once before. Recomputing fresh here avoids inheriting that same inconsistency a second time. The `range_m <= 0` bypass is explained as necessary because `elevation_angle_deg`'s own shortcut is correct for *its* other caller (a "trivially visible" fixed-distance-zero LOS check) but wrong here, since a target directly overhead and one directly underneath both have `range_m == 0` (same lat/lon) yet must resolve to opposite elevations for the dorsal/ventral blind-cone distinction to mean anything at all.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This is a genuinely careful piece of reasoning: recognizing that a shared helper's shortcut (correct for one caller) is *wrong* for a second caller with a different notion of "co-located," and explicitly working around it at the call site with a clear justification, rather than either accepting the wrong behavior silently or modifying the shared helper and risking breaking its original caller. Both design choices were independently checked against the stated rationale and found sound — recomputing bearing fresh avoids the documented cross-function azimuth-convention inconsistency, and the `±90°`/`0°` co-located resolution correctly distinguishes the two opposite physical configurations that `elevation_angle_deg`'s own shortcut cannot. No defect found.

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — every function is a pure function of its own parameters.
- **§5 (No non-deterministic ordering / no clock reads):** Followed.
- **§6 (Exceptions for I/O failure only):** Followed — no exception used for an in-band result anywhere.
- **§7 (Bounded complexity):** Followed — every function is short and single-purpose.
- **§8 (Named constants, cited source):** Followed — `NUM_OCTANTS`, `OCTANT_WIDTH_DEG` (derived from `NUM_OCTANTS`, not an independent magic number), and `ELEVATION_BLIND_CUTOFF_DEG` are all named, with the latter's "first-pass default, not measured" status explicitly disclosed per §8's spirit of citing the real basis (or lack thereof) for a constant.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- The module is pure geometry (`antenna_array.py`): it imports no Qt and reads no clock or global state, so it can be tested without a `QApplication` and gives the same answer every time.
- Octant binning uses `round(relative_bearing / 45) % 8` in `resolve_octant`, so a bearing is assigned to the antenna whose centre is nearest, and a result of 8 wraps back to octant 0.
- `antenna_coverage` computes bearing and elevation fresh from lat, lon and height instead of reusing an `AccessReading`, so it does not inherit that reading's inconsistent azimuth direction.
- The `range_m <= 0` branch in `antenna_coverage` gives a target directly above `+90`, directly below `-90` and level `0`. The dorsal and ventral blind cones therefore still work when the target is straight over or under the aircraft, where the shared `elevation_angle_deg` shortcut would return `+90` for both.
- Both blind-cone edges are inclusive and match the `>=` rule in `fgcore/los/engine.py`, so edge cases behave the same across the LOS modules.
- The blind-cone angle is a named constant (`ELEVATION_BLIND_CUTOFF_DEG`) and the code and record both state that it is a first-pass default, so a tuning change touches one line.

**Cons and limits**

- `ELEVATION_BLIND_CUTOFF_DEG = 60.0` is a placeholder, not a measured value. Any RWR result that depends on it should be read as illustrative until it has a stated basis.
- One cutoff is shared by all eight octants, and the layout is a fixed 8-antenna alternating dorsal/ventral ring. A different aircraft or antenna fit cannot be described without editing the code.
- The module takes only heading, not pitch or roll. Elevation is measured from local horizontal, so in a steep bank or climb the real antenna blind zones would tilt, and this model does not tilt them.
- Coverage is a yes/no gate (`has_line_of_sight`) with no gain or edge roll-off. A target 1 degree inside the cutoff counts the same as one straight ahead.
- An exact 22.5 degree bearing is split by Python's round-half-to-even, so which neighbour it lands in depends on the octant number. Real bearings almost never hit this tie, so there is no practical effect.
- There are no `PSAC.md` entries or requirement IDs for this module (the `fgcore/los/` scope gap in `INDEX.md`), so nothing links it to a traced requirement.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **Disclosed, not validated, physical parameter:** `ELEVATION_BLIND_CUTOFF_DEG = 60.0` is explicitly labeled a first-pass default rather than a measured value — appropriate for the module's current maturity, but worth flagging for the certification owner as a parameter that would need real validation (or at least a stated basis) before any detection result derived from it could be treated as more than illustrative.
- **Positive finding:** the `elevation_angle_deg` co-located-point bypass (§2.6) is a well-reasoned, correctly-targeted workaround for a real limitation in a shared helper function, clearly explained rather than silently patched.
- No correctness defects were found in the octant-binning, dorsal/ventral parity, or blind-cone logic; all were independently re-checked against the module's own documented conventions and found consistent.
