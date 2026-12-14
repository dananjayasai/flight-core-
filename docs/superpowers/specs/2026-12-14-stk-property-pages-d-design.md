# Sub-project D: STK-style property pages (design)

**Status:** written 2026-12-14. Sub-project D of the user's A–E split (session 110): "STK-style Scenario/Aircraft/Facility property pages". The user asked to "continue with next sub project, complete everything then push", so the design calls below are the controller's own; each is listed in section 8 for review.

**Source:** the user's STK 11 screenshots (session 110): Scenario Properties (Basic: Time, Units, Database, Earth Data, Terrain, Global Attributes, SEET, Description; 2D Graphics: Global Attributes, Fonts; 3D Graphics; RF; DIS; Aviator), Aircraft Properties (Basic: Route, Attitude, Ground Ellipses, Description; 2D Graphics; 3D Graphics; Constraints) and Facility Properties (Basic: Position, AzElMask, Terrain Slope, Description; 2D Graphics; 3D Graphics; Constraints). Nothing is copied from STK's help or files; only the page structure is followed.

## 1. Goal

FlightCore's Properties windows today are flat lists (Scenario: Basic, Environment, Platform Library, FlightGear; SUT: Basic, Signature, Attachments, Route; emitters: Basic, Attachments, Route/Pattern, 3D Model). D gives them STK's grouped structure (Basic / 2D Graphics / 3D Graphics) and adds the STK pages that FlightCore has real data for:

- Scenario: **Basic > Terrain** (the DTED tiles line of sight uses) and **2D Graphics > Global Attributes** (the map's display switches).
- Facility, Ship and Marine craft: **Basic > Position** with the ground height under the site and the antenna's height above sea level, and **Basic > AzElMask** (the terrain horizon mask line of sight already computes, drawn as a chart).
- Every emitter: **Basic > Description** (a new free-text field, saved in scenarios) and **2D Graphics > Range** (the range ring, moved off the Basic page).

Out of scope (each needs its own physics or engine first): Units, Database, Earth Data, SEET, Fonts, RF Environment/Clutter (roadmap phase 3), DIS, Constraints pages (roadmap phase E analysis engine), Attitude, Ground Ellipses, Terrain Slope, per-object colours and 3D Graphics sub-pages beyond Model.

## 2. Page trees

Group headers (Basic, 2D Graphics, 3D Graphics) are not pages: selecting one shows its first child.

**Scenario Properties**
```
Basic
  Time              start and stop (UTC)                       Apply
  Terrain           DTED tiles in use, Import/Download/Reload   read-only, buttons act at once
  Description       name and description                       Apply
2D Graphics
  Global Attributes map display switches                       live
3D Graphics
  Models            the Platform Library (was "Platform Library") Apply
Environment         unchanged (hosted Fuel & Weather)          live
FlightGear          unchanged (hosted launcher + emitter setup) live
```

**SUT Properties**
```
Basic
  Start Position    was "Basic"                                Apply
  Route             was "Route" (hosted Route Manager)         live
Signature           unchanged                                  live
Attachments         unchanged
```

**Facility / Ship / Marine craft Properties**
```
Basic
  Position          name, lat, lon, heading, mast height, ground height readout   Apply
  AzElMask          horizon mask chart and summary                                 read-only
  Description       free text                                                      Apply
Attachments         unchanged
2D Graphics
  Range             detection range ring (km)                                      Apply
3D Graphics
  Model             was "3D Model"                                                 read-only + button
```

**Aircraft (airborne emitter) Properties**
```
Basic
  Definition        name, lat/lon (read-only), mast height     Apply
  Route             was "Route/Pattern" (button page)
  Description       free text                                  Apply
Attachments         unchanged
2D Graphics
  Range             detection range ring (km)                  Apply
3D Graphics
  Model             was "3D Model"
```

Waypoint, destination and airport windows are unchanged (one Basic page).

All pages of one emitter share the one EmitterBinding (Position/Definition, Description, Range), so Apply writes the form once, as today. The Scenario Time and Description pages share the one scenario-info binding.

## 3. Properties window changes (`properties_window.py`)

1. **Group headers.** When a page's path has a parent that no page owns (("Basic", "Time") with no ("Basic",) page), the window creates a header item for it. A header has no page of its own: selecting it selects its first child. `select_page(("Basic",))` on a header path selects that first child, so existing callers that open "Basic" keep landing on the page with the name field.
2. **Error page.** `EditBinding.error_page(errors) -> tuple | None` (default None). When Apply finds errors, the window shows the page the binding names, or else the binding's first page. The scenario-info binding returns ("Basic", "Description") for a `name` error and ("Basic", "Time") for `stop_utc`.

## 4. New pages

### 4.1 Scenario > Basic > Terrain
A table with one row per DTED tile the terrain library is using: File (name only, full path in the tooltip), Level (`level_name`), SW Latitude, SW Longitude, NE Latitude, NE Longitude, Spacing (arc-seconds). Files the library skipped are listed under the table with their reason. A summary line says how many tiles are in use, or that line of sight treats the ground as sea level everywhere outside the bundled patch when there are none. Buttons: **Import DTED...** and **Download Region Scenery...** (MainWindow's existing handlers) and **Reload** (re-scans the folder, as Terrain Status does, then refills the table). The table also refills after Import.

### 4.2 Scenario > 2D Graphics > Global Attributes
One checkbox per map display switch, mirrored both ways with the existing control: SUT aircraft and trail, emitter trails, points on map, planned patterns, replay (the map panel's checkboxes) and sensor coverage, comm links (View menu actions). Ticking either one changes the other at once. No Apply.

### 4.3 Emitter > Basic > Position (Facility, Ship, Marine craft)
The existing Basic fields minus the range ring, plus two read-only lines updated as latitude, longitude or mast height change:
- `Ground height: 881.0 m (DTED)`, or `Ground height: no terrain data here (sea level, 0 m, is used)`.
- `Antenna height: 896.0 m above sea level` (ground + mast).
These use the same terrain library and the same 0 m fallback line of sight uses.

### 4.4 Emitter > Basic > AzElMask (Facility, Ship, Marine craft)
A chart of the terrain horizon around the platform's antenna: azimuth 0–360° across, elevation angle up, the area under the curve filled as terrain, a dashed 0° line. It is the mask line of sight already uses (`MainWindow._get_az_el_mask`): for each 2° azimuth step, the highest terrain elevation angle out to 50 km (`AzElMask.horizon_profile()`, new, read from the stored profiles; no new terrain sampling). A summary line under it: highest mask angle and its azimuth, lowest and its azimuth, and whether DTED was found at the site ("smooth earth" otherwise). It shows the applied position: a note says to Apply first after moving the platform. The chart is rebuilt each time the page is shown.

### 4.5 Emitter > Basic > Description
A plain-text box. Stored in a new `MapMarker.description: str = ""`, a new `description TEXT` column in `map_markers` (added by migration; NULL reads as ""), and an optional `"description"` string on each emitter in scenario files (written only when not empty; validated as a string when present). Loading a scenario stores it for every emitter, including pattern-flown aircraft. Scenario files stay schema version 4.

### 4.6 Emitter > 2D Graphics > Range
The existing "Detection range ring (km)" field, moved from Basic. The Add Emitter dialog shows it in its own "Range Ring" box.

## 5. Callers that change
- `MainWindow._on_object_properties_requested`: SUT route row opens ("Basic", "Route").
- `MainWindow._on_platform_library_requested`: opens ("3D Graphics", "Models").
- `MainWindow._on_object_rename_requested`: keeps ("Basic",) (header selects the name page).
- Tools > FlightGear Settings keeps ("FlightGear",).

## 6. Testing
- In-repo `tests/check_property_pages.py` (offscreen Qt, temp database, never the real one): header items and first-child selection; error page routing; every window's page paths per kind; Position readout with and without terrain; AzElMask chart data and the flat-earth horizon (every azimuth equal, about −0.09° for a 10 m mast); Global Attributes mirroring both ways; Terrain table rows from a fake library; description round trip through MarkerStore, the scenario dict validator and the loader; the migration on an old database.
- Existing scratch verify scripts that open pages by their old paths are updated test-side.
- No physics changes: the C3b regression baseline must still match exactly.

## 7. Live checks (user)
Open each Properties window and walk the trees; Terrain page lists the Karnataka tiles; a Facility at VOBG shows ground ≈ 881 m and a non-flat AzElMask; toggling a Global Attributes box changes the map and the map panel's checkbox; a Description survives save, close and reopen.

## 8. Design calls made without the user
1. Only pages backed by real FlightCore data are built; Units, Constraints, Attitude, RF Environment and the other STK pages wait for the features behind them.
2. Group headers select their first child instead of showing an empty page.
3. Range ring moves to 2D Graphics > Range, matching STK.
4. Description is per emitter only (waypoints, destinations and airports aren't saved in scenarios).
5. AzElMask is a Cartesian azimuth/elevation chart, not a polar plot: mask angles are fractions of a degree to a few degrees, unreadable on a sky-view polar plot.
6. The Platform Library page becomes 3D Graphics > Models (it assigns each kind's 3D model).
7. Signature stays top-level on the SUT (it holds RCS and EOIR signature, not 2D/3D graphics).
