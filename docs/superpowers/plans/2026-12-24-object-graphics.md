# Per-object graphics (group B) - implementation plan

Spec: docs/superpowers/specs/2026-12-24-object-graphics-design.md. Branch
`feature/object-graphics`, worktree `.claude/worktrees/noon-crash`. Executed
inline (no subagents), one commit per task.

Global constraints: offline only; unset = today's look; display only (never
changes detection); values bounded when read; comments say what the code does
and how; tests are runnable `tests/check_*.py` scripts; MainWindow in tests only
with a temporary db_path.

1. **Settings module** - `fgcore/mapping/object_graphics.py`: `ObjectGraphics`,
   `graphics_to_dict`, `graphics_from_dict` (bounded, lenient),
   `validate_graphics`, `label_for`, `effective_show`. Check:
   `tests/check_object_graphics.py` (module part).
2. **Storage** - `MapMarker.graphics`; `graphics TEXT` column + migration,
   `EDITABLE_MARKER_COLUMNS`, `list_markers`/`insert_marker`; MarkerStore
   load/add/update; scenario schema 7 (`"graphics"` per emitter,
   `meta["sut_graphics"]`, validator); MainWindow save/load and
   `_sut_graphics`. Check: storage part of `check_object_graphics.py`; bump
   schema pins in older checks if any pin 6.
3. **Pages** - `fgcore/gui/widgets/graphics_form.py` (`GraphicsForm`,
   `GraphicsBinding`); emitter Properties (2D Attributes, Contours on Range, 3D
   Attributes); SUT Properties (2D and 3D Attributes); MainWindow apply paths.
   Check: `tests/check_graphics_ui.py` (pages part).
4. **2D Map** - glyph/colour/show/label in `_paint_markers`; contours with
   labels and ticks; trails, previews and planned routes with colour and width;
   SUT show/colour/label. Check: map-picture part of `check_graphics_ui.py`.
5. **3D feed** - object fields, route colour/width, planned and scenario routes,
   hidden owners left out. Check: extend `tests/check_view3d_feed.py`.
6. **Viewer** - messages/objects/overlays C++; rebuild; self-test extended.
7. **Docs and regression** - HOW_TO_USE (2D/3D Graphics pages), PROGRESS_LOG;
   run every `tests/check_*.py`.
