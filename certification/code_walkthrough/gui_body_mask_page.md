# Code Walkthrough: the Body Mask page, the AzElMask status line and the viewshed form (sub-project E3)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 278 (`fgcore/gui/widgets/body_mask_page.py`) + 41 added in `attachment_property_pages.py` = 319, counted with `wc -l` and `git diff --numstat`; the changes to `object_property_pages.py` and `terrain_widgets.py` are counted in `property_pages.md`.
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E3 spec 4.4-4.7 and 3.7. Every attachment's Properties window (Radar, Sensor, Antenna, Transmitter, Receiver) gets a **Body Mask** page: a preset list for the owner's kind, a mount point, Import (STK `.bmsk` or CSV boxes), Generate from 3D model, Clear, and an az-el picture of the mask that can be painted. The emitter's **AzElMask** page gets a status line for the background builder and a **3D viewshed** box.

## 2. Walkthrough

### 2.1 `MaskPicture` (line 22)

A widget that draws the mask as an image: azimuth 0-360 across, elevation -90 at the bottom to +90 at the top (the `blocked` array is flipped vertically), blocked cells in the palette's highlight colour at alpha 200, a dashed line at elevation 0. `_az_el(pos)` maps a pixel to az/el. Left drag blocks, right drag clears: `_paint_at` calls `body_mask.paint(mask, az, el, 5 degrees, blocked)` and emits `painted()`. With no mask a left press first emits `mask_needed()`, the page answers with an empty custom mask, and the same press paints on it; a right press does nothing.

### 2.2 `BodyMaskPage.__init__(owner_kind, get_model)` (line 77)

Builds the widgets: the preset combo (`presets_for_kind(owner_kind)`, so an aircraft sees five presets, a ship two, a facility one), three mount spin boxes (-500..500 m, 2 decimals), the picture, Import, **Generate from 3D model** (enabled only when `get_model()` returns a model), Clear, a progress bar, a source line and an error label. A 100 ms `QTimer` polls the Generate job.

### 2.3 The working copy: `mask()`, `set_mask(mask)`, `_set_and_notify`, `_sync_widgets` (lines 146-182)

The page edits a **copy**. `mask()` returns a copy (so the stored attachment never shares an object with the page's painting); `set_mask(mask)` stores a copy, abandons a Generate still running (its late result is dropped), clears the error text and syncs the widgets **without** emitting `changed`. `_sync_widgets` sets the combo, mounts and picture with signals blocked: the combo shows the preset named by `source` (`preset:<id>`) or nothing for imported, model or custom masks.

### 2.4 User actions (lines 184-278)

- `_on_preset` builds `preset_mask(id)` with the mount point from `_mount()` (the current mask's, else what the boxes show) and emits `changed`; a facility's only entry is "None".
- `_on_mount` updates `mount_m` and emits `changed`. With no mask it does nothing: the value waits in the boxes and goes into the next mask made by a preset, an import, Generate or painting (final review fix M2; it used to create an empty `custom` mask).
- `_start_custom_mask` answers the picture's `mask_needed`: an empty `custom` mask at the mount point in the boxes. `changed` comes from the stroke that follows, and Cancel returns to no mask (spec 4.7, fix wave A2).
- `import_text(text, source)` decides by content: text starting with `stk.v.` is `.bmsk`, else CSV boxes. On a `BodyMaskImportError` it shows the message (which names the line), returns it and leaves the working copy unchanged. `_on_import` opens a file dialog, reads the file (latin-1) and reports an unreadable file on the page.
- `_on_generate` starts a daemon thread that runs `model_triangles_body` and `generate_from_triangles` with a progress callback; `_poll_generate` updates the progress bar and, when done, drops the result if the page was cancelled or reset meanwhile, shows an error on failure, else sets the mask and emits `changed`.
- Clear sets the mask to `None`.
- `_on_painted` (each stroke) calls `_sync_widgets`, so the preset combo is cleared (index -1) once `bm.paint` has made the mask `custom`. Picking the preset that was painted over is then a real index change and restores it (bug-fix update E; before, the combo kept showing the old preset and re-picking it did nothing).

### 2.5 `AttachmentBinding` (`attachment_property_pages.py`, line 49)

Takes `body_page` (default `None`); the page's `changed` marks the window dirty; the commit passes `body_mask=self._body_page.mask()` into the applied attachment (line 151) and `revert()` calls `set_mask` with the stored one (line 124), so **Cancel after painting restores the original** (a review finding: aliasing used to make Cancel keep the edit). Each of the five attachment window builders (lines 190, 236, 286, 319, 348) creates a `BodyMaskPage(owner_kind, get_model)` and adds a `PropertyPage(("Body Mask",), ...)`. `MainWindow` supplies `owner_kind` (`"sut"` or the marker kind's name) and `get_model` (`_model_for_owner`) as `mask_args`.

### 2.6 `AzElMaskPage` status (`terrain_widgets.py`, line 130)

`get_status()` returns the builder's text (`"building"`, `"ready (cached)"`, `"ready (built in 0.4 s)"`, `"failed: ..."`, or empty). `refresh()` (line 167) shows `Mask: <status>` under the chart; with no mask and status `building` the chart says "Mask: building in the background..."; while `building` and visible a single-shot 300 ms timer re-reads, so the chart appears when the build finishes. The note now says the chart reaches the radio horizon of a 20 km target (about 600 km), not 50 km.

### 2.7 `ViewshedForm` and `EmitterBinding` (`object_property_pages.py`, lines 45 and 93)

`ViewshedForm` is a group box "3D viewshed": a checkbox, a height mode combo (SUT altitude, fixed height above sea level, fixed height above ground) and a height in metres (0..30000, disabled in SUT mode). `settings()` returns `{"on", "mode", "height_m"}`; `load(dict)` shows a stored dict without emitting. It is shown only for ground and sea emitters (not airborne ones). `EmitterBinding` stores it with the other emitter fields: off and never set stays `None`; once set, off is stored as `{"on": False, ...}`; Cancel reloads the stored dict.

## 3. Known limitations

- After a cancelled Generate the button stays disabled until the abandoned worker finishes (deferred).
- Painting is a 5 degree circular brush on the az/el plane; near the poles one brush stroke covers many azimuths (the grid is equirectangular).
- The page does not preview what the mask does to a beam; the 3D View's cut beams do.
- A page edits one attachment's mask; there is no copy to other attachments except by saving the attachment to a library file.
- No test fills a results row or presses Export; the UI check covers the page, the form and the status label only.

## 4. Verification

`tests/check_mask_ui.py` (`MASK_UI_OK`): `check_body_mask_page` (the preset list per kind, picking a preset and None, mount edits, a mount edit with no mask staying `None` and going into the next preset or import, painting from an empty picture (left press and drag, right press ignored, back to no mask), Generate disabled without a model, a CSV import's error text naming the line with the mask unchanged, a missing import file showing its error on the page, a Generate result arriving after Cancel being dropped), `check_viewshed_field` (a marker's viewshed stored and reloaded through the database and marker store, a scenario file carrying it validating and loading, bad values rejected), `check_azel_page_status_and_form` (the page shows `Mask: building`, hosts the form, the height box disables in SUT mode and `settings()` returns the chosen values). `tests/check_property_pages.py` was extended for the new `AzElMaskPage` arguments. There is no committed test of the Generate worker itself (its engine is covered by `check_body_mask_model.py`).

## 5. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- The page edits a copy (`mask()` returns a copy and `set_mask` stores one), so Cancel after painting restores the original. A review found that sharing one object used to make Cancel keep the edit.
- One page serves all five attachment windows (Radar, Sensor, Antenna, Transmitter, Receiver), and `presets_for_kind` offers only the presets that fit the owner (five for an aircraft, two for a ship, one for a facility).
- Generate from 3D model runs on a daemon thread with a progress bar polled every 100 ms, so the window stays usable, and a result that arrives after Cancel or a reset is dropped.
- `import_text` chooses by content (`stk.v.` means `.bmsk`, otherwise CSV boxes). A bad file shows a message that names the line and leaves the working copy unchanged.
- The `MaskPicture` az-el image can be painted directly (left drag blocks, right drag clears), so a small fix needs no file round trip.
- A mount edit with no mask does nothing and waits in the boxes for the next mask, instead of silently creating an empty custom mask (final review fix M2).
- `AzElMaskPage` shows the background builder's status ("building", "ready (cached)", "ready (built in 0.4 s)", "failed") and refreshes itself, so the user can see when the chart is real.
- `tests/check_mask_ui.py` (`MASK_UI_OK`) covers the page, the viewshed form and the status label, including the late-Generate and import-error cases.

**Cons and limits**

- After a cancelled Generate the button stays disabled until the abandoned worker finishes (deferred).
- Painting is a 5 degree circular brush on an equirectangular az-el grid, so near the poles one stroke covers many azimuths.
- The page does not preview what the mask does to a beam. Only the 3D View's cut beams show that.
- A page edits one attachment's mask. Copying to other attachments is only possible by saving the attachment to a library file.
- No committed test runs a real Generate on the page (its engine is covered by `check_body_mask_model.py`); the page check only uses a stubbed worker to show that a late result after Cancel is dropped.
- A CSV or `.bmsk` file is read as latin-1, so a file in another encoding could be misread rather than rejected.
