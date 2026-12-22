# Code Walkthrough: `viewer3d/src/terrain_edit.h`, `terrain_edit.cpp` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 641 (`wc -l`: header 106, source 535)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 7.2 and 8.1, task 10. The Terrain Editor's tools and outlines in the 3D View. FlightCore sends `terrain_ui` (whether the editor is open, the panel's tool as a gesture, and the outline of every edit). `TerrainEditHandler` draws the outlines draped on the ground, runs the gestures and sends the results back: `terrain_gesture` (`tool` is `click`, `line`, `polygon` or `brush`, with `points` as `[lat, lon]` pairs), `terrain_select`, `terrain_move` (a handle dragged, with its `from` and `to` points) and `terrain_key` (`Delete`, `Undo`, `Redo`). FlightCore applies them through the same controller as the 2D map, so an edit drawn in either view is the same edit.

It sits in the viewer's handler list ahead of `EditHandler` (E1) and the camera. It uses an event only while `terrain_ui.active` is true and either a drawing tool is live, or Select is over an outline or handle; everything else falls through unchanged, so with the Terrain Editor closed E1's behaviour is exactly as before. A gesture in progress lives only here: if the viewer closes nothing is sent and nothing is kept (FlightCore keeps only finished edits).

**Inputs and outputs.** `apply(TerrainUiMsg)` in; outgoing lines through the `send` function `App` passes in. Scene nodes all live under one node named `fc3d-terrain-tools`, so picking ignores them.

## 2. Walkthrough

- `TerrainEditHandler(mapNode, send)` (header): builds the root, the outline, progress and drag groups and the brush `CircleNode`. `apply` (cpp 138): drops any gesture in progress when the tool or the open state changed, and rebuilds the outline nodes only when the outlines differ from the last message's (`rebuildCount()` lets the self-test prove an unchanged message rebuilds nothing). `active`, `toolLive` (True while a drawing tool is live: `App::updateEditEnabled` then turns E1's drag-to-edit off, and `EditHandler::setSelectSuppressed` stops a plain click also selecting an emitter) and `pendingPoints`.
- Drawing: `rebuildOutlines` (154) makes draped `FeatureNode`s (`CLAMP_TO_TERRAIN` with the `DRAPE` technique, so a line can never sink into a hill or z-fight) batched into three line nodes (dark casing, white, selected in the highlight colour) and three dot nodes for the handles, using `RenderSymbol::order` for drawing order; names are `LabelNode`s inside an `osg::LOD` (0 to 20 km), because 50 labels cost about 1.1 ms without it. `updateProgress` (209) draws the line or polygon in progress dashed with its rubber band to the cursor; `showDrag` / `hideDrag` (219, 235) draw the outline being dragged; `moveCircle` (238) places the brush circle.
- Picking: `groundAt` (248) finds the ground under a pixel with one ray. `hitTest` (260) compares the outlines in a local metre plane with an 8 px tolerance converted to metres; a handle beats a line. `anySelected` (299).
- Events: `handle` (314) dispatches. `onKey` (335): Ctrl+Z and Ctrl+Y (Windows reports the control characters 26 and 25 with Ctrl held) send `terrain_key` Undo and Redo; Esc drops a gesture (ignored, so it falls through, when there is none); Enter finishes a line or polygon; Backspace removes the last point; Delete sends `terrain_key` Delete in Select with something selected. `onMove` (373): the brush circle and rubber band follow the mouse every 2 px, and never use the event. `onPush` (393): a brush or a handle in Select starts a gesture; the second press of a double click finishes a line or polygon. `onDrag` (443): records a brush point every 3 px, or moves the handle's ghost. `onRelease` (475): a click gesture sends one point, a brush sends its path (at least one point), a handle drag sends `terrain_move` with the press point and the release point, and a Select click without a drag sends `terrain_select` for the outline whose line was pressed (the camera still gets the press), and a click on empty ground sends `id: null`, which clears the selection. `finishPending` (305) sends a line (two points at least) or polygon (three).
- Esc handling when nothing in the viewer is cancelled is forwarded to FlightCore (`view3d_escape`), which returns the panel to Select, like Esc on the 2D map.

## 3. Error handling

The handler only reports what the user did; whether FlightCore accepts it is FlightCore's decision. A refused edit shows "Not applied: <reason>" in the 3D toolbar and FlightCore resends `terrain_ui`, so the outline snaps back. `terrain_ui` is parsed with limits (2,000 gesture points, 500 outlines, 2,000 line points per outline) and a malformed message is refused by `messages.cpp` with the field named. A gesture cancelled with the button down is swallowed until release so its drag and release never reach the camera.

## 4. Known limitations

- The select tolerance is 8 px converted to metres at the ground point, so at shallow camera angles it is only approximate.
- `resetGesture` overwrites an existing swallow state (a deferred review note, not reachable by the self-test).
- A press over the sky is left to the camera (the ground ray finds nothing), so a gesture cannot start there.
- More than 500 outlines are not drawn (`scene_feed.py` drops the rest).

## 5. Verification

Viewer self-test `checkTerrainTools` (all `terrain_tools_*` lines OK): ground under the screen centre, click (0.0 m from the clicked ground), line (Esc drops the points, a second Esc is forwarded, Enter sends), Backspace, polygon with a double click, brush (a stroke of 4 points), no rebuild for an unchanged message, handle select, move (73.9 m east with an error under 1e-9 degrees), line select, empty select, Delete / Ctrl+Z / Ctrl+Y, inactive editor leaves E1 click handling unchanged, a picture, and `terrain_ui_perf` (+0.24 to +0.73 ms, limit +2 ms). `viewer3d/tests/test_messages.cpp` covers the `terrain_ui` parser and the four outgoing messages; `tests/check_view3d_feed.py`, `check_view3d_link.py`, `check_view3d_panel.py` and `check_view3d_embed.py` cover the Python side.

## 6. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The handler only reports what the user did (`terrain_gesture`, `terrain_select`, `terrain_move`, `terrain_key`); FlightCore decides whether to apply it, so an edit drawn in 3D is the same edit as one drawn on the 2D map.
- Outlines are draped `FeatureNode`s (`CLAMP_TO_TERRAIN` with `DRAPE`), so a line can never sink into a hill or z-fight with the ground.
- Name labels sit in an `osg::LOD` (0 to 20 km) because 50 labels cost about 1.1 ms without it; outline nodes are rebuilt only when the outlines differ from the last message (`rebuildCount()` proves this).
- With the editor closed every event falls through untouched, so E1 picking and the camera behave exactly as before; in Select, a press that misses every outline still goes to the camera (a click there only clears the selection).
- `terrain_ui` is parsed with limits (500 outlines, 2,000 points per line) and a malformed message is refused with the field named; the handler itself stops adding points at 2,000 per gesture.
- A refused edit shows "Not applied: <reason>" in the toolbar and the outline snaps back because FlightCore resends `terrain_ui`.
- The self-test checks every tool and key (click, line, polygon, brush, select, move, Delete, Ctrl+Z, Ctrl+Y) and the cost of the layer (+0.24 to +0.73 ms against a +2 ms limit).

**Cons and limits**

- The select tolerance is 8 px converted to metres at the ground point, so at shallow camera angles it is only approximate.
- `resetGesture` overwrites an existing swallow state; this is a deferred review note that the self-test cannot reach.
- A press over the sky is left to the camera (the ground ray finds nothing), so no gesture can start there.
- More than 500 outlines are not drawn (`scene_feed.py` drops the rest).
- A gesture in progress lives only in the viewer; if the viewer closes, it is lost and nothing is sent.
- Ctrl+Z and Ctrl+Y rely on Windows reporting control characters 26 and 25 with Ctrl held, so the key handling is Windows-specific.
