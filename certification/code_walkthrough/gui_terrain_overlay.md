# Code Walkthrough: `fgcore/gui/widgets/terrain_overlay.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 464 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 7.2. The 2D map's terrain tools and the outlines of the elevation edits. `TerrainOverlay` sits on top of `MapView`. `MapView` offers it every mouse and key event first (`mouse_press`, `mouse_move`, `mouse_release`, `mouse_double_click`, `key_press`); a method returns True when it used the event and the map then does nothing else with it. `MapView.paintEvent` calls `paint()` after the cached static layer, so outlines and the gesture in progress are drawn fresh with the current projection: panning never needs the static layer rebuilt and a mouse move only asks for a plain repaint.

**Gestures, by the panel's tool.** click (hill, pit, pad, point: one click gives `[[lat, lon]]`); line (ridge, berm: a click adds a point, Enter or a double-click finishes, two points at least); polygon (area: the same, three points at least); brush (press, drag, release gives the whole path); select (a click on an outline selects it; dragging its handle moves it). Backspace removes the last point, Esc drops the points (a second Esc returns to Select), Delete removes the selected edit.

**Outputs.** Signals only; `MainWindow` turns them into edits through the controller: `gesture_finished(gesture, [[lat, lon], ...])`, `edit_selected(id or None)`, `edit_moved(id, d_lat, d_lon)`, `edit_delete_requested(id)`, `tool_reset_requested()`.

## 2. Walkthrough

- State: `__init__` (52); `set_active` (72) and `is_active` (81; outlines and tools exist only while the panel is open); `set_tool` (85; drops a gesture in progress; `radius_m` sizes the brush circle and `radius_source`, when set, overrides it live); `is_live` (97) and `drawing_tool` (102) (the overlay owns the mouse only when a drawing tool is active and no other placement such as the route builder or an emitter placement is armed: left draws, right pans, no context menu); `cancel` (106; `MapView.disarm_all`); `set_outlines` (114; `[{"id","name","selected","handle","lines"}]` with a bounding box per outline so `paint` skips off-screen ones); `cursor_left` (127); `_reset_gesture`, `_live`, `_gesture`.
- Events: `mouse_press` (150; a drawing tool takes the press and judges click or brush on release; Select takes it only on a handle (starts a drag and selects) or an outline (selects), else the map pans and selects emitters as before; other buttons are never taken), `mouse_move` (177; tracks the cursor, extends a brush path, moves a handle drag; takes the event only while dragging), `mouse_release` (202), `mouse_double_click` (241), `key_press` (250), `_finish` (277), `_handle_at` (288) and `_segment_at` (298) (nearest handle or line within a pixel tolerance), `_point_segment_px` (459).
- Painting: `paint` (314) draws nothing when the panel is closed; otherwise the outlines from a cache, the edit being dragged fresh, then the gesture in progress. `_outline_layer` (341) returns a pixmap of every outline except the dragged one, rebuilt only when the centre, zoom, size, pixel ratio, outlines or dragged edit changed (while panning the old pixmap is shifted, like the map's static layer); a repaint with an unchanged view (each 10 Hz telemetry update) costs one pixmap draw. `_draw_outline` (378; thin white over a dark halo, amber when selected, a handle dot and a name), `_projector` (394; works out the map's centre in world pixels once per paint), `_paint_gesture` (406), `_radius_px` (425), `_stroke` (433), `_dot` (443), `_label` (451), `_set_font` (334).

## 3. Error handling

The overlay validates nothing: a gesture with too few points does nothing, and every finished gesture goes to `MainWindow._on_terrain_gesture`, which builds the edit and lets the controller refuse it (the message shows in the panel status). A mouse leaving the map clears the brush circle and rubber band.

## 4. Known limitations

- Painting 51 visible outlines cost about 18 ms per full paint offscreen before the cache; the cache makes the 10 Hz repaint cheap but a pan or zoom still pays one rebuild.
- The overlay is 2D-map only; the 3D View has its own handler (`view3d_terrain_edit.md`) that follows the same gesture rules but is separate code, so a change to a gesture must be made in both places.
- Outline hit-testing uses a fixed pixel tolerance (`_HANDLE_HIT_PX`, `_SEGMENT_HIT_PX`), so what can be picked changes with the zoom level.

## 5. Verification

`tests/check_terrain_editor_ui.py` (`TERRAIN_EDITOR_UI_OK`), `check_map_tools`: each gesture (click, line, polygon, brush) through simulated Qt events (press, release, double-click, release, as an OS sends them), select and move, Delete, Esc, an armed placement taking priority, quick clicks counting, outline caching. Matching 3D behaviour is covered by the viewer self-test (`view3d_terrain_edit.md`).

## 6. Pros and cons

The strengths of this overlay's design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `TerrainOverlay` draws in `paint()` with the current projection, after `MapView`'s cached static layer, so panning never rebuilds the static layer and a mouse move asks only for a plain repaint.
- `_outline_layer` (341) caches every outline except the dragged one in a pixmap and rebuilds it only when the centre, zoom, size, pixel ratio, outlines or dragged edit change, so a 10 Hz telemetry repaint with an unchanged view costs one pixmap draw.
- Each outline carries a bounding box so `paint` skips off-screen ones.
- `MapView` offers the overlay every event first and a method returns True only when it used the event, so existing map behaviour (pan, emitter select) is unchanged while a tool is not active; `is_live` stops the overlay taking the mouse while a route builder or emitter placement is armed.
- The overlay validates nothing and emits only signals; the controller refuses a bad edit and its message shows in the panel status, so there is one set of rules.
- `check_map_tools` sends simulated press, release and double-click events the way an OS does, which catches ordering bugs a direct method call would miss.

**Cons and limits**

- Painting 51 visible outlines cost about 18 ms per full paint offscreen before the cache; the cache makes the 10 Hz repaint cheap but a pan or zoom still pays one rebuild.
- The overlay is 2D-map only; the 3D View has its own handler (`view3d_terrain_edit.md`) that follows the same gesture rules but is separate code, so a change to a gesture must be made in both places.
- Hit-testing uses a fixed pixel tolerance (`_HANDLE_HIT_PX`, `_SEGMENT_HIT_PX`), so the ground distance a click can reach changes with the zoom level.
- While the panel is open, Select takes the press when an outline passes under an emitter, or when a pan starts within 6 px of an outline, so those clicks no longer reach the map (Task 9 deferred minor).
- Esc during a handle drag does not cancel the drag, and while panning the map exposes a blank outline strip until the mouse is released (Task 9 deferred minors).
