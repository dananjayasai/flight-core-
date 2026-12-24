# Per-object graphics (STK "everything editable", group B) - design

Date: 2026-12-24. Status: approved in chat (three sections), user said "yes write
the spec and start building it".

## 1. Goal

Give every emitter (Facility, Aircraft, Ship, Marine) and the SUT STK-style
2D Graphics and 3D Graphics pages: colour, show/hide, label, symbol and size,
line width, and range contours. The settings apply on the 2D Map and in the 3D
View. Planned routes (group A) and the SUT's scenario route are drawn in the
3D View.

User answers:
- Settings: colour + show/hide, label, range contours, symbol + line width (all four).
- Both 2D and 3D: one rebuild of fc3d.exe.
- Objects: the four emitter kinds and the SUT. Radar/sensor beams keep their colours.
- Approach A: one "graphics" bundle per object.

## 2. Rules that hold everywhere

- **Unset means today's look.** Every field may be unset (None). An object with no
  graphics, or an old scenario or database, looks exactly as before.
- **Display only.** Hiding an object or changing its colour never changes
  detection, line of sight, coverage, chains or the Emitters table. A hidden
  emitter still detects and is still listed.
- **App-wide layer switches win.** Scenario Properties > 2D Graphics > Global
  Attributes and the 3D View toolbar still turn whole layers (labels, trails,
  routes, rings) off. A per-object setting only matters while its layer is on.
- **Offline.** No new library, nothing fetched.
- **Bounded input.** Values read from a file or the database are limited when
  read (section 4), so a hand-edited file can neither crash the app nor make it
  draw millions of things.

## 3. The settings

| Field | Values | 2D Map | 3D View | Unset |
|---|---|---|---|---|
| `colour` | `#rrggbb` | symbol, label, range ring and contours, trail, route line | sphere (no-model objects), label text colour, contours, route line | 2D: today's automatic colour (emitter_identity); 3D: the kind colour, white label |
| `show` | bool | symbol, label, ring, contours, trail, route all hidden | (see `show_3d`) | shown |
| `label_mode` | `name` / `short_id` / `both` / `custom` / `off` | label text | (see `label_3d`) | `both` (today) |
| `label_text` | up to 40 characters | used when `label_mode` is `custom` | same | - |
| `symbol` | `circle` / `square` / `diamond` / `triangle` / `star` / `cross` | the marker glyph | - (models come from the Platform Library) | today's glyph per kind |
| `symbol_size` | `small` / `medium` / `large` (0.7 / 1.0 / 1.4 x) | glyph size | - | medium |
| `line_width` | 1-5 px | trail and route line | route line | today's widths |
| `contours_km` | list of up to 10 distances, each 0.1-2000 km | extra rings round the object | same rings, draped on terrain | none |
| `contour_style` | `solid` / `dashed` | ring pen | (solid only in 3D) | dashed |
| `contour_labels` | bool | distance text on each ring ("25 km") | same | on |
| `contour_ticks` | bool | N/E/S/W ticks on each ring | same | on |
| `show_3d` | bool | - | model or sphere, label, contours and route hidden | follows `show` |
| `label_3d` | bool | - | label shown | on, with `label_mode`'s text (`both` shows the name in 3D, as today) |
| `route_3d` | bool | - | this object's route line drawn | on |

- The SUT has no `symbol`/`symbol_size` (its aircraft icon stays) and no
  contours (it has no range ring). Its `short_id` label is "SUT".
- Today's "Detection range ring (km)" (`range_km`) is unchanged and still sets
  the radar wedge length; contours are extra rings.
- The SUT's 2D label is unchanged unless the SUT's graphics say otherwise.

## 4. Storage

- `fgcore/mapping/object_graphics.py` (new, no Qt): `ObjectGraphics` (frozen
  dataclass, all fields optional), `graphics_to_dict` (unset fields left out),
  `graphics_from_dict` (lenient: a field of the wrong type or out of range is
  dropped, never a crash; not a dict gives None), `validate_graphics` (field ->
  message, for the pages), and helpers the painters share: `label_for(graphics,
  name, short_id)`, `effective_show(graphics, in_3d)`.
- Limits applied in `graphics_from_dict`: colour must match `#[0-9a-fA-F]{6}`;
  line width 1-5; contours: numbers 0.1-2000, at most 10 (extra entries
  dropped), duplicates removed, sorted; custom label text trimmed to 40
  characters and control characters removed; enum fields must be one of their
  values.
- Emitters: `MapMarker.graphics: ObjectGraphics | None`, a new `graphics TEXT`
  column on `map_markers` (JSON; old databases upgrade as `viewshed` did), in
  `EDITABLE_MARKER_COLUMNS`.
- SUT: `MainWindow._sut_graphics`, saved as `meta["sut_graphics"]`.
- Scenario schema 7: optional `"graphics"` per emitter and
  `meta["sut_graphics"]`. Versions 1-6 load with none. The validator rejects a
  graphics value that is not a dict or that `graphics_from_dict` would change
  (out of range, wrong type), with a message naming the emitter.

## 5. Properties pages

- `fgcore/gui/widgets/graphics_form.py` (new): `GraphicsForm` builds three page
  bodies from one `ObjectGraphics`:
  - **2D Graphics > Attributes**: Show; Colour (a button showing the colour,
    opening QColorDialog, plus **Automatic** to unset it); Symbol and Size
    (emitters only); Label on/off and Name / Short id / Both / Custom text with a
    text box; Line width.
  - **2D Graphics > Contours** (its own page, as in STK's aircraft pages; a page
    holds one edit binding, and the Range page's ring belongs to the emitter's
    Basic binding): a distance list (Add / Remove, km), Style, Distance labels,
    N/E/S/W ticks (emitters only).
  - Page order follows STK: 2D Graphics > Attributes, Range, Contours; 3D
    Graphics > Attributes, Model.
  - **3D Graphics > Attributes**: Show in 3D, Label in 3D, Route line in 3D.
  - `graphics()` returns the edited `ObjectGraphics`; `set_graphics()` loads one;
    `validation_errors()`.
- `GraphicsBinding(EditBinding)`: Apply calls `on_apply(id, {"graphics": ...})`
  for an emitter, `on_apply_sut(graphics)` for the SUT; Cancel reverts.
- Emitter Properties gain the three bodies; SUT Properties gain 2D Graphics >
  Attributes and 3D Graphics > Attributes.
- An applied change redraws the 2D Map at once and goes to the 3D View with the
  next scene message (within 0.5 s), and marks the scenario modified.

## 6. 2D Map

`MapView` reads each marker's graphics (and the SUT's, passed in by
MainWindow):
- `_paint_markers`: skip hidden objects; glyph from `symbol`/`symbol_size`
  (the existing per-kind glyph when unset), colour from `colour` (identity colour
  when unset); label text from `label_for`, none when `off`.
- Range: today's dashed ring, then each contour with its pen style, a distance
  label at the top of the ring, and four short ticks at N/E/S/W.
- Trails, pattern previews and planned routes: colour and `line_width` from the
  owner's graphics; a hidden owner's are skipped.
- The SUT: hidden means no aircraft icon, trail or scenario route; colour tints
  its trail and route; label per `label_for` with short id "SUT".

## 7. 3D View

**Feed** (`fgcore/view3d/scene_feed.py`), optional fields, left out when unset so
an older viewer ignores nothing it needs:
- per object: `colour` ("#rrggbb"), `visible` (bool), `label` (text, or "" for
  none), `contours_m` (list), `contour_labels`, `contour_ticks`;
- per route: `colour`, `width`.
- Routes: the existing pattern previews, plus each airborne emitter's planned
  path (`Timeline.path_points` at its altitude) and the SUT's scenario route
  (with its waypoint altitudes), owned by the object so its graphics apply. A
  hidden owner or `route_3d` off leaves its route out.

**Viewer** (`viewer3d/src`):
- `messages.cpp/.h`: read the new optional fields; a missing field keeps today's
  behaviour; a bad colour string is ignored (today's colour).
- `objects.cpp`: sphere colour and label colour from `colour`; node mask from
  `visible`; label text from `label` (hidden when empty).
- `overlays.cpp`: contour rings per object, draped on the terrain like the range
  ring, in the object's colour, with a distance label per ring and N/E/S/W tick
  marks; routes drawn in their `colour` and `width` (today's colour and width
  when missing). At most 10 contours per object (the feed already limits them;
  the viewer clamps again).
- Rebuild with `viewer3d/build.sh`, run the viewer self-test, and copy the new
  `viewer3d/bin` into the main checkout after merging.

## 8. Tests

- `tests/check_object_graphics.py`: dict round trip; unset fields left out; bad
  fields dropped (colour "red", width 9, 11 contours, 1e9 km, NaN, a 500-character
  label, an unknown symbol); `label_for` for every mode; database upgrade and
  round trip; scenario v7 round trip with emitter and SUT graphics; v6 loads;
  validator rejects bad graphics.
- `tests/check_graphics_ui.py` (offscreen, temporary database): the pages'
  Apply, Cancel and Automatic; an offscreen picture of the map shows the chosen
  colour at the marker, no marker when hidden, a contour ring at its distance;
  the label text per mode; a hidden emitter still has its detection reading;
  the SUT pages store `_sut_graphics` and save it.
- `tests/check_view3d_feed.py` extended: the new object/route fields, left out
  when unset; planned and scenario routes in the route list; hidden owners'
  routes left out.
- Viewer self-test extended: the new fields parse; a bad colour keeps the
  default; contour geometry is built.
- Every existing `tests/check_*.py` must still pass.

## 9. Not in this group

Per-beam colours, fonts (group D), per-kind default graphics in the Platform
Library, 3D-only colour separate from 2D.
