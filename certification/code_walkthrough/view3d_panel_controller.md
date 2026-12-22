# Code Walkthrough: the 3D View frame, controller and MainWindow wiring (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 309 (`fgcore/view3d/panel.py`) + 545 (`fgcore/view3d/controller.py`), counted with `wc -l`; E3 then added 6 lines to `panel.py`, 14 to `controller.py` and 187 to `main_window.py` (section 5). E1 additions in existing files, counted from `git diff e27f4e49..HEAD` (these files are much larger than the E1 part, so only the E1 ranges are counted): `fgcore/gui/main_window.py` 226 lines added and 34 removed, in the ranges listed in section 2.3 (the file is 8,903 lines in all); `fgcore/settings_store.py` lines 92 and 288-304 (19 added); `fgcore/gui/widgets/map_view.py` lines 701-710 and 828-833 (18 added); `fgcore/gui/widgets/emitter_form.py` lines 242-254 (14 added); `fgcore/gui/widgets/object_property_pages.py` lines 59-66 (9 added); `fgcore/gui/widgets/properties_window.py` lines 257-261 (5 added).
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This record covers everything on the FlightCore side that is not the link, the message builders or the model and beam helpers:

- `panel.py`: the toolbar and the page that holds the viewer's window, with no logic about what the buttons mean;
- `controller.py`: `View3DController`, which owns the link, the panel and the frame the panel sits in (a dock or a plain window), runs the 100 ms and 500 ms feed timers, and acts on the viewer's messages;
- the E1 additions to `MainWindow`: the `view3d_*` methods the controller calls (the "host contract"), the shared `_coverage_items` that now feeds both the 2D wedges and the 3D beams, the menu action and the shutdown call;
- the small getters and setters E1 added elsewhere: the settings store's `get_view3d_state`/`set_view3d_state`, `MapView.active_tile_dirs` and `pattern_previews`, and the three methods that let an open Properties window follow a 3D edit.

The link is in [view3d_py_link.md](view3d_py_link.md), the messages in [view3d_scene_feed.md](view3d_scene_feed.md), models and beams in [view3d_models_beams.md](view3d_models_beams.md). The two end-to-end traces (a telemetry sample becoming a frame; a 3D drag becoming a saved change) walk through this code and are in [view3d_overview.md](view3d_overview.md), sections 3 and 4; they are not repeated here.

## 2. Walkthrough

### 2.1 `panel.py`

**Module level (lines 1-75).** Three message texts: `STARTING_TEXT` ("Starting 3D View…"), `NOT_BUILT_TEXT` (the viewer is not built yet, how to build it) and `STANDALONE_TEXT` ("3D View is open in its own window."). `_TOGGLES` lists the six on/off buttons in toolbar order: Beams, Access, Trails, Routes, Labels, Edit, each with its layers key and a tooltip. `_RING_CHOICES` is the Rings combo's three entries (Off, Ring, Dome). On Windows, `ctypes` declarations for `GetAncestor` and `IsWindow`.

**`is_window(hwnd)` (line 61).** True when `hwnd` names an existing window (Win32 `IsWindow`); always False off Windows.

**`window_root(hwnd)` (line 67).** The top-level window `hwnd` sits in (`GetAncestor` with `GA_ROOT`): FlightCore's main window or the popped-out 3D View window when embedding worked, `hwnd` itself when it is still its own top-level window. 0 when `hwnd` is not a window or off Windows.

**`_EmbedHost` (line 77), the widget that holds the viewer's foreign window.** It does the same steps as the FlightGear view container (`fgcore/gui/widgets/flightgear_view_container.py`, `fgcore/launcher/window_embed.py`) without its placeholder.
- `__init__`: no window yet; a zero-margin vertical layout.
- `set_window(hwnd)` (line 88): clears any earlier window; `strip_window_decorations(hwnd)` removes the title bar and borders; `QWindow.fromWinId(hwnd)` wraps the foreign window and `QWidget.createWindowContainer` makes a widget for it (minimum size 0, expanding); the container fills the layout; the window is resized by hand to this widget's size (the container alone does not resize it promptly) and given the keyboard (`set_window_focus`).
- `clear()` (line 103): gives the mouse cursor back (`recover_cursor_from_embedded_window`), removes and deletes the container, forgets the window.
- `nativeEvent(event_type, message)` (line 115): a mouse press inside the child window (`WM_PARENTNOTIFY`, found by `is_child_mouse_press`) gives it the keyboard, since Qt's own focus cannot reach a foreign window. It always returns `(False, 0)`, so Qt keeps processing the message.
- `resizeEvent(event)` (line 125): resizes the foreign window to this widget's size.

**`View3DPanel` (line 134).** Its class docstring now says what it holds: a toolbar above a stacked message page or embedded viewer window, emitting signals only (final review fix M5). Signals: `layers_changed(dict)`, `camera_requested(dict)`, `look_at_requested`, `pop_out_toggled`, `full_screen_requested`, `leave_full_screen_requested`, `restart_requested`.
- `__init__` (line 156): a `QToolBar` with one checkable action per `_TOGGLES` entry (the Rings combo is inserted right after Access), a separator, **Follow SUT** (sends `{"mode":"follow_sut"}`), **Look at selected**, a separator, **Pop out** (becomes **Dock**), **Full screen**, a stretch spacer and a status label at the right end. Below it a `QStackedLayout`: page 0 is a centred message label with a **Restart** button (hidden unless asked for), page 1 is the `_EmbedHost`. Two `QShortcut`s, F11 and Esc, with `WidgetWithChildrenShortcut` context, so they work anywhere inside the panel, docked or popped out. It ends by showing the default layers, "Pop out", and the starting message.
- `layers()` (line 234): the six toggles' states plus the Rings choice's data value, as a dict with `DEFAULT_LAYERS`' keys.
- `set_layers(layers)` (line 240): shows these toggles (a missing key keeps its default; an unknown Rings value falls back to "Off") with signals blocked, so no `layers_changed` is emitted.
- `_emit_layers(*_args)` (line 253): a toggle or the combo changed: clears the status note and emits `layers_changed(self.layers())`.
- `show_message(text, restart=False)` (line 261): shows page 0 with that text; the Restart button is visible only when `restart` is true.
- `message_text()`, `restart_visible()`, `status_text()` (lines 262, 266, 274): read-backs for the checks.
- `set_status(text)` (line 276): the toolbar's right-end note ('' clears it).
- `set_popped_out(popped_out)` (line 284): the button reads "Dock" with a tooltip "Put the 3D View back in the main window", or "Pop out" with "Move the 3D View to a window of its own".
- `hwnd` property (line 287): the embedded window or None.
- `embed(hwnd)` (line 297): False, with nothing changed, if `hwnd` is not a window; otherwise embeds it and shows page 1.
- `release()` (line 306): takes the window out (the caller shows a message next).

### 2.2 `controller.py`

**Module level (lines 1-47).** `REPO_ROOT` is two folders above the file. `VIEWER_EXE = REPO_ROOT/viewer3d/bin/fc3d.exe`: the installer ships the viewer at the same place under the app folder, so one path works in a checkout and in an installed copy. `STATE_INTERVAL_MS = 100`, `SCENE_INTERVAL_MS = 500`, `EMBED_CHECK_MS = 1000`, `_DEFAULT_WINDOW_SIZE = (1280, 800)`, `_CAMERA_KEYS` (lat, lon, alt_m, heading_deg, pitch_deg, range_m).

**`_View3DDock` (line 49).** A `QDockWidget` with only the movable and closable features, not floatable. A floating `QDockWidget` has its window flags overridden by Qt (session 78), which is why Pop out uses a plain window instead. `closeEvent` (line 62) lets Qt close the dock, then emits `closed`; it and `__init__` have docstrings (fix M5).

**`_View3DDock.__init__(parent)` (line 54).** Creates the dock titled "3D View" with the object name `view3dDock` and sets only the movable and closable features.

**`_View3DWindow` (line 69).** A plain top-level `QWidget` (`Qt.Window`) titled "FlightCore 3D View": normal minimise, maximise and close buttons and its own taskbar button. `__init__()` (line 75) makes a parentless window titled "FlightCore 3D View" with a zero-margin vertical layout. `hold(panel)` adds the panel to its layout (moving it out of the dock). `closeEvent` (line 87) lets Qt close the window, then emits `closed`; `__init__`, `closeEvent` and the `View3DController` class now have docstrings (fix M5).

**`View3DController.__init__(host, settings_store, command, log_path, data_root, dted_dir, env, parent)` (line 102).** `host` is the `QMainWindow` that docks the frame and answers the `view3d_*` calls. `command` defaults to the real viewer; the checks pass the fake. `log_path` defaults to `<repo>/fc3d.log`; `MainWindow` passes a path next to the database. The DTED folder defaults to `<data_root>/terrain_data/dted`. The saved frame state is read from the settings database, so each part is type-checked (a wrong type is logged and replaced by its default instead of raising out of `MainWindow.__init__` or `open()`): `popped_out` and `full_screen` through `bool()`, `geometry` must be text, `camera` goes through `_valid_camera`, `layers` must be a dict. The panel is created with the saved toggles and its signals connected: `layers_changed` forces a scene send, `camera_requested`, `look_at_requested`, `pop_out_toggled`, `full_screen_requested`, `leave_full_screen_requested` and `restart_requested` go to the methods below. State flags: `_open`, `_closing`, `_standalone`, `_visible` (None until first sent), `_last_scene` (text of the last scene sent), `_stop_pending` (a `close()` asked the viewer to quit and it has not ended) and `_restart_pending` (`open()` was called meanwhile). The link is created and its five signals connected. Two timers (100 ms state, 500 ms scene) are created but not started.

**`is_open` (line 174).** True from `open()` until the 3D View is closed.

**`open()` (line 178).** View ▸ 3D View. Sets `_open`, shows the frame as it was left (docked or popped out, size, full screen) and raises it. Then: if the link is not running, `_start()`. If it is still running and a close is waiting for it to end (`_stop_pending`), it sets `_restart_pending` and shows the starting message: the `exited` signal then starts a fresh viewer. This is the fix for reopening within the 3 s quit grace, which used to leave a dead blank frame.

**`close()` (line 192).** Ignored if already closing or not open. Saves the frame state, clears `_open`, stops both timers, clears `_restart_pending`, records `_stop_pending = link.running`, releases the embedded window, leaves the "Starting 3D View…" message showing (so a reopen before the viewer is up never shows a blank), calls `link.stop()` (quit, then kill by PID after 3 s) and hides the dock and the window.

**`shutdown()` (line 214).** FlightCore is quitting: saves the state if open; clears `_open`, sets `_closing`, clears `_restart_pending`, stops the timers, releases the panel, calls `link.stop_blocking()` (waits for the viewer to end, killing it if needed) and deletes the window. Called from `MainWindow.closeEvent`.

**`_save_state()` (line 231).** If the popped-out window exists, reads its full-screen flag and geometry (Qt `saveGeometry`, base64 text). Writes `popped_out`, `full_screen` (true only when also popped out), `geometry`, the panel's toggles and the last camera to the settings store.

**`_ensure_dock()` (line 243).** Creates the dock once and adds it to the main window's right dock area. It is not one of MainWindow's managed `_docks`, so the Layout presets never move it. Created hidden.

**`_ensure_window()` (line 254).** Creates the popped-out window once, with the main window's icon, restoring the saved geometry or sizing it 1280 x 800.

**`_show_frame()` (line 268).** Puts the panel in the frame that `_popped_out` names, shows and raises it and hides the other. Popped out: the window holds the panel, the dock is hidden, and the window is shown full screen or normal per `_full_screen`. Docked: the dock holds the panel, the window is hidden, the dock is shown and raised. `hide()` does not run `closeEvent`, so moving the panel never closes the 3D View. Finally the panel's button text is set.

**`_on_frame_closed()` (line 292).** The user closed the dock or the window (not a move): calls `close()` unless already closing.

**`_toggle_pop_out()` (line 297).** Pop out/Dock. Leaving the popped-out window first leaves full screen (`_full_screen = False`) and saves its geometry. It flips `_popped_out`, shows the other frame and, if a viewer window is embedded, schedules `_check_embed` 1 s later. The viewer process keeps running; only its window is re-parented.

**`_toggle_full_screen()` (line 310).** F11 or the Full screen button. A docked view pops out first, then the window switches between full screen and normal, and `_full_screen` follows. So F11 from the docked view pops it out and goes full screen.

**`_leave_full_screen()` (line 322).** Esc: back to a normal window if the window is full screen, else nothing. It does not dock again: after F11 from the docked view, Esc leaves full screen but the view stays popped out; **Dock** puts it back (a deliberate state of the code, noted in HOW_TO_USE).

**`_start()` (line 330).** If the link is still running (Restart pressed just after a start time-out, while the killed process has not finished) it sets `_restart_pending`, shows the starting message and returns; `_on_exited` then starts the viewer (fix M9; before, the press did nothing). Otherwise: releases the panel, clears `_standalone`, `_visible` and `_last_scene`. If no custom `command` was given and `VIEWER_EXE` does not exist, it shows `NOT_BUILT_TEXT` with Restart and logs a warning, and starts nothing. Else it shows the starting message and starts the link with `--log <path> --data-root <root> --dted-dir <folder>`.

**`_on_ready(hwnd)` (line 363).** Embeds the window (and schedules the 1 s check), or, if `hwnd` is not a window, goes standalone. Then it sends, each inside its own `try`/`except Exception` (a failure is logged with `logger.exception` and the next one still goes out): the scene with force, the masks with force, the terrain, the terrain_ui with force, and the saved camera (`_send_saved_camera`, line 392: `{"type":"camera","mode":"pose",…}` if there is one). After them it always sends the visibility with force and starts both timers. Bug-hunt fix (2026-12-22): before, the sends sat in one `try`/`finally`, so a scene that raised while being built skipped the terrain and the saved camera, which no timer resends (the scene timer resends only scene, masks and terrain_ui); `tests/check_view3d_bugfixes.py` check 1.

**`_check_embed()` (line 366).** After ready or a move: if the embedded window's top-level ancestor is not the panel's own top-level window, it goes standalone ("its window did not move into FlightCore's").

**`_go_standalone(reason)` (line 375).** Embedding failed: logs a warning, releases the embed page, shows `STANDALONE_TEXT`, sets `_standalone`, sends `{"type":"standalone"}` (the viewer shows its own window) and forces a visibility send. Standalone makes the view "always visible", since the frame can no longer tell whether the viewer is on screen.

**`_on_failed(reason)` (line 387).** The viewer never became ready: stops the feed, releases the panel, shows "3D View did not start: <reason> (see <log path>)" with Restart.

**`_on_stopped(closed_by_user)` (line 395).** An exit nobody asked for. Stops the feed and releases the panel. Exit code 0 means the user closed the viewer's own window: the 3D View closes (plan ruling 4). Anything else shows "3D View stopped (see <log path>)" with Restart.

**`_on_exited()` (line 407).** The process has ended, for any reason: clears `_stop_pending`; if `_restart_pending` was set and the 3D View is still open, starts a new viewer.

**`_valid_camera(camera)` (line 417, static).** The six camera numbers as floats, or None when the value is not a dict, lacks a key, holds a non-number or a NaN or infinity. Used for the saved state and for `camera_pose` messages.

**`_stop_feed()` (line 429).** Stops both timers.

**`_tick_state()` (line 436).** Every 100 ms: if the link is ready and the view is visible, sends `host.view3d_state()`.

**`_tick_scene()` (line 442).** Every 500 ms: updates the visibility, then sends the scene only if the view is visible. While hidden or minimised the scene is not even built; `_update_visible` forces one when the view becomes visible again.

**`_send_scene(force)` (line 450).** Does nothing before ready. Builds the scene from the host with the panel's current layers, turns it into text with `scene_text`, and sends it when the text differs from the last one sent, or always with `force`. `_last_scene` is updated only if the send succeeded, so a refused send (NaN) is retried every 500 ms.

**`_frame_visible()` (line 460).** True when the viewer is on screen: always in standalone mode; popped out, when the window exists, is visible and is not minimised; docked, when the dock is visible and the main window is not minimised.

**`_update_visible(force)` (line 470).** Sends `{"type":"visible","value":…}` when it changed (or always with `force`). When the view becomes visible (and it was not a forced call), the scene is forced out too, because it may have changed while it was not being sent.

**`_send_camera(camera)` (line 481).** Clears the status note and sends a camera message (silently dropped by the link before ready).

**`_look_at_selected()` (line 488).** Asks the host for the selected emitter's id; with none, shows "Select an object on the map or in the Object Browser first" in the toolbar; else sends `{"mode":"look_at","id":…}`.

**`_on_message(message)` (line 500).** Acts on a viewer message by type:
- `selected`: an id of digits only (the SUT, `"sut"`, has no marker and is ignored, plan ruling 5) goes to `host.view3d_select`.
- `edit`: `host.view3d_edit(message)`; on success the status note is cleared; on `EditRejected` it is logged and shown as "Not applied: <reason>". Either way a forced scene is sent, so the viewer redraws the object where FlightCore has it (a refused drag snaps back).
- `key`: ignored while standalone (the viewer's own window handles F11 and Esc; acting here would full-screen FlightCore's placeholder frame). Otherwise F11 toggles full screen and Esc leaves it.
- `camera_pose`: kept if `_valid_camera` accepts it, else a warning is logged. When the 3D View is already closed (the viewer's final pose arrives after `close()` saved the state) the camera is also merged into the stored state with `set_view3d_state({**get_view3d_state(), "camera": camera})` (fix M3; before, the last pose of a session was lost). The `key` comment now says the viewer's own window handles F11 itself in standalone mode (fix M1).
- anything else is logged as unknown.

### 2.3 E1 additions to `fgcore/gui/main_window.py`

Line ranges at HEAD (`git diff e27f4e49..HEAD`): 11 (`NamedTuple` import); 206-210 (imports from `fgcore.view3d`); 339-356 (`_VIEW3D_TRAIL_SECONDS` and `_CoverageItem`); 1137-1140 (`_last_sut_sample`); 1565-1569 (cache invalidation signals); 1705-1707 (the controller); 1799-1802 (menu action); 2180 and 2205 (`_last_sut_sample` cleared and set); 3774-3866 (`_platform_map_state`, `_coverage_items` and the rewritten `_coverage_wedges`); 3868-3984 (the `view3d_*` host methods); 7566 (cache invalidation); 8900 (shutdown).

- **`_VIEW3D_TRAIL_SECONDS = 300.0`**, passed to the scene as the trail length.
- **`_CoverageItem` (NamedTuple).** One enabled radar or sensor attachment ready to draw: `owner_id` (None is the SUT), `observer` (an `EndState`), `attachment`, `antenna` (a radar's resolved antenna, else None), `ref` (the direction it tracks or points at, None when unknown) and `radius_km`.
- **`_last_sut_sample`.** The last telemetry sample, stored in `_on_sample` and set to None in `_disconnect`, so the 3D View shows no stale pose or access lines after a disconnect. It exists because the SUT's heading, pitch and roll are not otherwise kept.
- **Signals to `_invalidate_view3d_settings`.** The launcher panel's `fg_root_path_changed`, `aircraft_changed` and `custom_aircraft_dir_changed`, and `_on_emitter_model_path_changed` (line 7566), drop the cached settings.
- **The controller (line 1705).** Built in `__init__` before the menus, with `log_path=<database folder>/fc3d.log` and `dted_dir=DEFAULT_DTED_FOLDER`; started only from the menu.
- **The menu action (line 1799).** View ▸ "3D View" (tooltip describing it), connected to `_open_view3d`. It sits after the dock toggles and a separator, before the Layout menu.
- **`_platform_map_state(marker, elevation_grid=None)` (line 3774).** A platform's position for drawing. With no grid (the 2D wedges) a ground platform is at its bare mast height; with one (the 3D beams) at terrain plus mast, from `_emitter_lat_lon_height_m`, exactly as detection places it. Final review fix I1: the 3D path used the above-ground mast as an above-sea-level height, so over a 900 m plateau a beam at 20 km was drawn at 4.3 degrees where the true angle to the SUT at 1,524 m is 1.8.
- **`_coverage_items(terrain_heights=False)` (line 3792).** Takes the terrain flag (`view3d_state` passes True; the 2D wedges keep the old behaviour, so their output is unchanged). Returns FlightCore's simulation time and a list of `_CoverageItem`s: every enabled radar and sensor of the SUT and of each platform that has a position this tick (an aircraft before its first tick and the SUT before telemetry are skipped). For a radar, `ref` is where its antenna tracks; for a targeted sensor, its target's direction. The radius is the owner's range ring (or the default 50 km), or a sensor's own maximum range. This is the loop that `_coverage_wedges` used to hold, moved out unchanged in behaviour so the 2D wedges and the 3D beams use the same items.
- **`_coverage_wedges()` (line 3838).** Now calls `_coverage_items` and builds the 2D `CoverageWedge`s from them with the same `fov_wedge`, `scan_coverage` and `beam_direction` calls as before. (Its docstring no longer says "Radius: plan ruling 19"; that note moved into `_coverage_items`.)
- **`_open_view3d()` (line 3868).** Drops the cached settings (so a changed FG_ROOT or aircraft is seen) and calls `controller.open()`.
- **`_view3d_settings()` (line 3873).** FG_ROOT, the airborne emitter's model path, the SUT's aircraft id and the custom aircraft folder, read from the settings store once and kept in `_view3d_settings_cache`. Each read opens a database connection, which cost about 12 ms per scene when done every 500 ms; the scene build fell from 5.9 ms to 0.02 ms with the cache (Task 9 fix round).
- **`_invalidate_view3d_settings(*_args)` (line 3886).** Forgets the cache; any signal argument is ignored.
- **`view3d_scene(layers)` (line 3890).** For each emitter marker with an id and a known kind: an airborne emitter's model is the app-wide emitter-model setting, any other kind's is its Platform Profile's model path (profile paths are looked up once per kind); the path goes through `resolve_model`. The SUT's model is `sut_model(aircraft_id, fg_root, custom_dir)` and its name is the aircraft id, or "SUT" when unset. Routes: the SUT's pattern preview from `MapView.pattern_previews()` at the SUT's altitude rounded to 500 ft (0 m before telemetry); each airborne emitter's at its `target_altitude_ft` (falling back to its current altitude), and only once it has a live state. The imagery folders come from `MapView.active_tile_dirs()`. All of it goes to `build_scene`.
- **`view3d_state()` (line 3926).** Calls `_coverage_items(terrain_heights=True)`. The SUT's pose from `_last_sut_sample` (altitude feet to metres), the airborne emitters' live state dicts, one `beam_shapes` call per `_coverage_items` item (owner `"sut"` or the marker id, radius in metres), and the access lines (only when there is a SUT sample), all through `build_state` with `time.monotonic()`.
- **`view3d_select(marker_id)` (line 3948).** Ignored for an unknown id; else selects the marker on the map and runs `_on_map_marker_selected`, like a map click.
- **`view3d_edit(message)` (line 3956).** `validate_edit` against the emitter markers (an `EditRejected` propagates to the controller), then `_apply_marker_fields(marker_id, fields)`, the same function the Properties window's Apply uses (see trace 2 in the overview). Then, if a Properties window is open for that marker, each of its bindings that has `update_position` gets the stored marker, so the form shows the new position and the next Apply does not write the old one back.
- **`view3d_selected_id()` (line 3975).** The selected emitter's id as text for Look at selected, or None when nothing, a waypoint, the scenario or the SUT row is selected.
- **Shutdown (line 8900).** `self._view3d.shutdown()` in the window's close handling, before the workspace is saved and the connections are closed.

### 2.4 Settings store, map view and Properties additions

- **`AppSettingsStore.get_view3d_state()` and `set_view3d_state(state)` (`settings_store.py` lines 288-304; key `view3d_state`, line 92).** The state is stored as JSON text. `get` returns `{}` when nothing is stored, when the text is not valid JSON, or when it is not an object.
- **`MapView.active_tile_dirs()` (`map_view.py` lines 701-710).** The active layer's tile folder (`{z}/{x}/{y}.jpg`) and the place-names overlay's folder (`{z}/{x}/{y}.png`). The overlay is returned only on the satellite layer, else None. `(None, None)` when the map uses one background image instead of tiles.
- **`MapView.pattern_previews()` (`map_view.py` lines 828-833).** Copies of the drawn route previews: the SUT's `(lat, lon)` list and each airborne emitter's by marker id. Copies, so the 3D code cannot change the map's lists.
- **`EmitterForm.set_position(lat, lon, facing_deg)` (`emitter_form.py` lines 270-285).** Shows a new latitude, longitude and heading without touching any other field and without reporting a user change (the same `_loading` guard `set_from_marker` uses). Fields the form does not have are skipped; a missing facing shows as 0. This overwrites any unapplied edit to those three fields, and drops them from the form's touched set (see `property_pages.md`, emitter Apply).
- **`EmitterBinding.update_position(marker)` (`object_property_pages.py` lines 134-145).** Calls `set_position` and updates the binding's last-applied marker copy with the new lat, lon and facing, keeping every other field and the dirty flag. The binding's baseline takes the form's reading of the three moved fields, so a later Apply that doesn't touch them writes none of them.
- **`PropertiesWindow.bindings()` (`properties_window.py` lines 257-261).** The distinct bindings behind the window's pages, as a list copy.

## 3. Known limitations

- Esc after F11 from the docked view leaves full screen but stays popped out (Task 9 minor, documented in HOW_TO_USE). In the viewer's own (standalone) window F11 toggles full screen and Esc does not leave it.
- `EmitterForm.set_position` suppresses the form's change signal, so the Position page's ground and antenna height labels stay stale until the next edit on that page (Task 9 minor, deferred).
- A 3D edit's latitude and longitude are shown through the form's spin boxes, which hold 6 decimals, so the next Apply on that window rounds the position to 6 decimals (about 0.1 m; Task 9 minor, deferred).
- `_stop_pending` can stay true after `FailedToStart` because `exited` is not emitted there (harmless; the next `open()` starts a viewer).
- The settings cache is dropped by the four signals listed above and by View ▸ 3D View. A change to FG_ROOT, the aircraft id, the custom folder or the emitter model by any other route while the 3D View stays open is seen only after the next View ▸ 3D View. Platform Profile model paths are not cached (read every scene).
- Only an `EmitterBinding` has `update_position`; any other binding behind an emitter's Properties window is left as it is.
- While `host.view3d_scene` or `view3d_state` runs, it runs on the Qt main thread: a slow telemetry-driven refresh cannot be measured separately from the 2D map's (Task 9 measured 0.02 ms for the cached scene and about 1.2 ms for the state).
- The 3D View's frame is not part of the Layout presets or the workspace save: its own state is saved separately through `set_view3d_state`.
- `check_view3d_panel.py` does not compare the 2D wedges before and after the `_coverage_items` refactor; the Task 9 review verified the refactor equivalent by reading.
- No requirement IDs trace to these files (see `INDEX.md`'s scope-gap note).

## 4. Verification

`tests/check_view3d_panel.py` (476 lines, Qt offscreen; prints `VIEW3D_PANEL_OK`) runs against the fake viewer and, in check 13, a real `MainWindow` on a temporary database:
1. The settings round trip: nothing saved reads `{}`; a saved state reads back equal.
2. `MapView.active_tile_dirs` (none, then satellite with labels, then terrain without labels) and `pattern_previews` (equal and returned as copies).
3. The panel alone: default toggles, a toggle emits the whole dict, the Rings choice, a partial `set_layers` that keeps the other defaults, and the message page with Restart.
4. A normal start with the chatty fake: embed receives hwnd 12345; the first line the viewer gets is the scene, then `visible` true, then at least 3 states; the fake's `selected` reaches `view3d_select` and its two `edit` messages reach `view3d_edit` (the stand-in host refuses one, and the toolbar then shows "Not applied: …"); its `camera_pose` is kept; its F11 pops the view out to full screen.
5. A toolbar change resends the scene at once; Look at selected with no selection says "Select an object…" and with one sends `look_at` for that id; Follow SUT sends `follow_sut`.
6. Esc leaves full screen; Dock puts the panel in the main window and Pop out puts it back; minimising the popped-out window sends `visible` false and the states stop; no scene is built (the stand-in host's counter does not move) while it is minimised; showing it again sends `visible` true and a scene even though the scene text is unchanged.
7. Closing sends quit, ends the viewer and saves the frame state.
8. Reopening restores the toggles and the camera, sent as a pose.
9. Embedding refused: the viewer is told to go standalone.
10. A crash shows "3D View stopped" with Restart; Restart starts again.
11. The user closing a standalone viewer (exit 0) closes the 3D View.
12. No viewer built: the frame says so, with Restart, and starts nothing. Then (12b) closing and reopening within the quit grace gives a fresh viewer and no blank frame; an `edit` message forces a scene resend even when the scene text is unchanged; F11 while standalone does nothing; bad saved settings (`layers: "oops"`, geometry 12345, a camera with a string) fall back to defaults.
13. `MainWindow`: the View menu action exists, `view3d_scene` has the SUT first and the marker as an editable facility at its position, `view3d_state` with no telemetry has no SUT pose and no access lines, a facing edit of 450 degrees is stored as 90, an unknown id is refused, and with a Properties window open (and its name field edited but not applied) a position edit reaches the store and the form, the unapplied name survives, and Apply does not undo the move. Also `view3d_select`, `view3d_selected_id`, `_coverage_items`, `_coverage_wedges` and `shutdown`.
14. (I1) A facility with a tracking radar on a synthetic 900 m plateau, the SUT at 1,524 m about 20 km away: its 3D beam's `el_deg` equals the detection track elevation (1.757 degrees both; the old bare-mast value was 4.352) and the 2D item's observer keeps the bare mast height.
15. (M6) The real `view3d_state()` with 64 emitters, each with a tracking radar: min of 5 batches of 20 calls, 0.605 to 0.72 ms per call (budget 2 ms), printed by the check.
16. (M3) After `close()`, a `camera_pose` message is written into the stored state. (M9) Restart pressed while the old viewer is still ending starts a new one when it exits.

`tests/check_view3d_embed.py` (103 lines; prints `VIEW3D_EMBED_OK`, or `VIEW3D_EMBED_SKIPPED` and exit 2 when no viewer is built) starts the real `fc3d.exe` in a real, briefly shown FlightCore frame and checks, with `GetAncestor`, that after ready the viewer's window sits inside the main window, after Pop out inside the popped-out window with the same process, after Dock inside the main window again, and that closing ends the process. Nothing is clicked or typed. The environment variable `FC3D_EXE` points it at a viewer kept elsewhere (the worktree's `viewer3d/bin` was locked by two hung viewers; the run used `C:\fc3d-bin2\fc3d.exe`).

Not covered by any committed check: real mouse or keyboard input reaching the embedded window (F11 from inside the viewer, a drag, the focus hand-over), minimising with a real viewer, and FlightGear flying with the 3D View open. These are the user's live checklist (spec section 10).

## 5. E3 update (terrain and body masking)

- **`panel.py` `_TOGGLES` (lines 38-48):** four new toolbar toggles between Access and Trails: **Reasons** (`access_reasons`, default on), **Cut beams** (`cut_beams`, on), **Fence** (`fence`, off), **Viewshed** (`viewshed`, off), each with a tooltip.
- **`controller.py` `_send_masks(force=False)` (line 454):** sends `MainWindow.view3d_masks()` as a `masks` line only when its JSON text changed since the last one (`_last_masks`), or always with `force`. It is called with every scene tick (line 452) and with `force=True` once after `ready` (line 362); `_last_masks` is cleared on a reconnect (line 344).
- **`MainWindow`:**
  - `__init__` builds the `MaskBuilder` on `<database folder>/mask_cache` (line 1213; see `los_mask_builder.md`), and `_last_aircraft_pitch_deg` / `_roll_deg` (lines 1316, 2230, reset at 2178) hold the latest telemetry attitude for the body-mask gates.
  - `_platform_end_state` (line 3805) and the SUT/aircraft end states pass `pitch_deg`, `roll_deg` (from telemetry; an aircraft's state `bank_deg` is the roll) and, for ground and sea platforms, the marker's `facing_deg`.
  - `_update_los_readings` (line 4304) uses the straight-line check when a marker's table is still building (a `None` mask), passes `effective_body_mask(...)` to every radar, RWR and sensor call, copies `blocked_at` into the readouts, and sends `map_view.set_ridge_markers(sorted({r.blocked_at[:2] ...}))` (line 4567).
  - `_model_for_owner(owner_id, marker=None)` (line 3944): the resolved 3D model dict for the SUT, an airborne emitter (app-wide emitter model) or another kind (its Platform Profile); shared by the scene build and the Body Mask page's Generate. The scene passes the marker it already has, because the `_marker_by_id` lookup reads the whole marker table (about 0.3 ms each, 17 ms per scene at 64 emitters) and the timing check found that.
  - `view3d_scene` (line 3964) passes `body_masks`; `_body_mask_bits(mask)` (4000) caches the base64 encoding per `BodyMask` object (encoding is about 0.27 ms and the scene rebuilds every 0.5 s; the mask is kept alongside so its `id` cannot be reused) and `_prune_body_mask_bits` (4010) drops entries for masks no longer attached.
  - `view3d_masks()` (line 4020): for each non-airborne emitter marker that has a ready table and file, an entry `{"id", "file" (posix path), "viewshed": {on, mode, height_m, range_m}}`; `range_m = min(table reach, range_km x 1000)`, or the reach when the marker has no range, as its docstring now says (**ruling:** the viewer cannot draw past the table, so the cap is a strict refinement of the display-range ruling). Defaults: off, mode `sut`, 1000 m. It also requests a missing table (the next tick sends it).
  - View > **Show Blocking Ridges** (lines 1842-1847, handler `_on_show_ridges_toggled` line 2099), see `gui_table_export.md`.
  - `mask_args` (line 5654): `owner_kind` (`"sut"` or the marker kind's name) and `get_model` handed to the five attachment windows and, via `get_status`, the AzElMask page; scenario save and load carry each emitter's `viewshed` (`update_fields(viewshed=...)`).
- **Findings:** `view3d_masks` rebuilds a dict per ground emitter on every call (0.20 ms at 64 emitters, so negligible). `tests/check_view3d_panel.py` step 16 checks, with a real `MainWindow` and the fake viewer, that the message is sent when it changes and not otherwise.

## 6. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `panel.py` has no logic about what its buttons mean; it only emits signals, so `View3DController` owns every decision and the panel can be checked on its own offscreen.
- The viewer window is embedded with `QWindow.fromWinId` and a window container, and `_check_embed` plus `_go_standalone` give a working fallback (the viewer shows its own window) if embedding fails.
- The 3D frame is a dock that is movable and closable but not floatable, plus a plain pop-out window, because Qt overrides a floating dock's window flags (session 78); moving the panel never runs `closeEvent`, so it never closes the 3D View.
- `_send_scene` sends only when the scene text changed, and while the view is hidden or minimised no scene is built at all; `_update_visible` forces one when it reappears, so a hidden view costs almost nothing.
- The settings cache in `MainWindow._view3d_settings` cut the scene build from 5.9 ms to 0.02 ms by avoiding a database connection every 500 ms, and `view3d_state` with 64 emitters measured 0.605 to 0.72 ms per call (budget 2 ms).
- The saved frame state is type-checked field by field, so a corrupt settings entry falls back to defaults instead of raising out of `MainWindow.__init__` or `open()`.
- Reopening within the 3 s quit grace (`_restart_pending`) and Restart pressed while the old viewer is ending (fix M9) both start a fresh viewer when `exited` arrives, instead of leaving a dead blank frame.
- `_coverage_items` feeds both the 2D wedges and the 3D beams, so the two views use the same radar and sensor items, and the I1 fix places the 3D beam at terrain plus mast so its elevation matches detection (1.757 degrees both).

**Cons and limits**

- Esc after F11 from the docked view leaves full screen but the view stays popped out until Dock is pressed (documented in HOW_TO_USE).
- `EmitterForm.set_position` suppresses the form's change signal, so the Position page's ground and antenna height labels stay stale until the next edit; a 3D edit's position is rounded to 6 decimals (about 0.1 m) by `validate_edit` when it is stored, the precision the form keeps. A later Apply of another field does not move the object in any case, because `EmitterBinding` writes only fields that differ from its baseline or that the user touched; the rounding is kept as the stored precision of a drag (finer than 0.1 m means nothing for a mouse drag on a globe).
- The settings cache is dropped only by four signals and by View > 3D View, so a change to FG_ROOT, the aircraft or the emitter model by any other route is seen only after the next View > 3D View; Platform Profile model paths are not cached.
- A start-up message that raised in `_on_ready` is only logged: the scene, masks and terrain_ui are resent by the scene timer, but the terrain waits for the next terrain change and the saved camera is not retried.
- The scene and state builders run on the Qt main thread, so a slow refresh cannot be measured separately from the 2D map's.
- Only an `EmitterBinding` has `update_position`; any other binding behind an emitter's Properties window is not updated by a 3D edit.
- `_stop_pending` can stay true after `FailedToStart` because `exited` is not emitted there (harmless; the next `open()` starts a viewer).
- No committed check covers real mouse or keyboard input reaching the embedded window, minimising with a real viewer, or FlightGear flying with the 3D View open; these are the live checklist.
- `check_view3d_panel.py` does not compare the 2D wedges before and after the `_coverage_items` refactor (the review checked it by reading), and the 3D View's frame is not part of Layout presets or the workspace save.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 tasks 6, 9 and 10, in `fgcore/view3d/controller.py` and `fgcore/gui/main_window.py`.

- **`View3DController`.** `send_terrain()` sends the `terrain` message (with `changed`) when it differs from the last one, validated first; `send_terrain_ui(force)` sends `terrain_ui` when its text changed (the 500 ms scene tick also calls it, which catches a changed brush radius); both are sent once after the viewer is ready and again after a restart. The four viewer replies (`terrain_gesture`, `terrain_select`, `terrain_move`, `terrain_key`) go to `MainWindow.view3d_terrain_*`; a refusal shows "Not applied: <reason>" and `terrain_ui` is resent so the outline snaps back. Esc leaves full screen, otherwise it calls `view3d_escape` (a drawing tool goes back to Select).
- **`MainWindow`.** Builds `TerrainEditController(db_path.parent / "terrain_user")` (a test passes a temporary `db_path`, so it never touches the user's terrain); `_get_elevation_grid()` returns `compose(base)`, which is the plain `TerrainLibrary` while nothing is on; the Terrain Editor dock is closed by default; Tools > Terrain holds Terrain Editor, Import Terrain..., Download Region Scenery... and Terrain Status... (Import DTED... became Import Terrain...; its DTED picks still go to the DTED import). `_on_import_terrain_requested` / `_show_import_dialog` run the import. `_on_terrain_changed(bounds)` makes the mask builder forget every table (`forget_all(wait=False)`), clears the AzElMask cache, holds new requests for 1 s (line of sight uses the straight-line check meanwhile), refreshes the pages of every open emitter Properties window (the selected one only, before the bug-fix update H) and the 2D map (`redraw_static()`) and tells the 3D View. `_on_terrain_gesture` turns a finished gesture into an edit (named "Hill 3" and so on) and is shared by the 2D map and the 3D View. The ground line on Properties pages reads "(terrain)" when an import or edit is in use. Mask progress ("Masks rebuilding (done of total)") is fed to the panel.
- **`scenario.py`.** Schema version 5 adds a top-level `terrain_edits` list (versions 1 to 4 still load, with no edits), validated whenever present with `validate_edit` and duplicate ids refused; `save_scenario_file` now writes `<path>.tmp` and `os.replace`s it, because a scenario holds user-authored edits. (No separate walkthrough record exists for `scenario.py`.)
- **Checks.** `tests/check_terrain_editor_ui.py`, `check_view3d_link.py` (section 13), `check_view3d_panel.py`, `check_view3d_embed.py` (real viewer).
