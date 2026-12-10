# Attached Objects C1: Radar and Sensor as real attachments — Design Spec

**Status:** Design approved by the user on 2026-12-10, in three parts ("Looks right" ×2, then "Approve, write spec").

**Roadmap:** STK parity sub-project C, part 1 of 3. The user chose the order C1 (this spec) → C2 (Antenna object and pattern formulas) → C3 (Transmitter and Receiver link budgets, BER, jammers). C1 is the roadmap's "Phase 0b" (`2026-12-06-stk-parity-roadmap.md`): platforms carry several attached Radars and Sensors, scenario format v2. The option map it builds on is `2026-12-06-stk-emitter-transmitter-options.md`.

## What the user asked for

The user sent STK 11's **Insert STK Objects** window:
- **Attached Objects:** Antenna, Figure Of Merit, Radar, Receiver, Sensor, Transmitter.
- **Methods:** From Transmitter File (.x), From STK Data Federate, Insert Default, Define Properties.

They asked to "insert Radar, Sensor, Receiver, Transmitter, Antenna with their settings", with researched formulas and setting options, and "any other useful and smart features".

**User decisions in this brainstorm:**
1. Split C into C1 → C2 → C3.
2. Radars and Sensors attached to the **SUT also detect the other platforms**. Each platform type gets an RCS and IR signature so there is something to detect.
3. The results table shows **expandable rows**: one platform row with the combined result, and one child row per attachment.
4. Approach A for the data model (below).

**Left out, with reasons:**
- **Figure Of Merit:** STK attaches it to a Coverage Definition, which is roadmap phase 6. FlightCore's existing Coverage FoM stays under Analysis.
- **STK's `.x` transmitter file and Data Federate:** both are undocumented AGI formats and services. **From File** reads FlightCore's own attachment library instead.
- **Antenna, Transmitter, Receiver:** C2 and C3.

## Hard constraints

- Fully offline. Our own formulas, from published textbook sources. No AGI code, help text or data.
- Nothing may overlap the embedded FlightGear view; Qt can't draw above it. Dialogs and Properties windows are separate top-level windows, which is fine.
- Verify scripts that build a `MainWindow` use a temporary `db_path` and patch `QMessageBox`. They never launch the user's FlightGear through the app.
- **Existing numbers must not change.** After migration, every Detection %, Signal dBm, SUT RWR, emitter RWR and EOIR value for an existing scenario is identical to before. The one intended exception is EOIR on non-Aircraft platforms; see "Fixes included".

## 1. Data model

### 1.1 Approach

**Chosen, A:** each platform (Facility, Aircraft, Ship, Marine craft) and the SUT owns an ordered list of attachments.

**Rejected:**
- **B:** keep today's flat fields on `MapMarker` as a "primary radar" next to an extra list. That means two code paths forever.
- **C:** free-standing objects that point at their platform by ID. Orphan handling, for no benefit.

### 1.2 Attachment types

New module `fgcore/attachments/model.py`. It is plain Python with no Qt.

```python
class AttachmentType(Enum):
    RADAR = "radar"
    SENSOR = "sensor"

@dataclass
class RadarSettings:
    preset_id: str                      # key of RADAR_PRESETS
    rf: RadarRf | None = None           # the 8 real-RF fields, all-or-none, same meaning as MapMarker today
    facing_deg: float | None = None     # None = all-round. Ground/sea: compass bearing. Aircraft: relative to the nose.
    sector_width_deg: float | None = None

@dataclass
class SensorSettings:
    fov_shape: str = "conic"            # "conic" | "rectangular"
    cone_half_angle_deg: float = 180.0  # conic. 180 = whole sphere
    horizontal_half_angle_deg: float = 10.0   # rectangular
    vertical_half_angle_deg: float = 10.0     # rectangular
    pointing: str = "targeted"          # "fixed" | "targeted" | "spinning"
    fixed_az_deg: float = 0.0           # fixed: compass bearing on ground/sea, relative to the nose on aircraft
    fixed_el_deg: float = 0.0
    target_ref: str = "sut"             # targeted: "sut", or "marker:<id>" when the sensor is on the SUT
    spin_rate_deg_s: float = 36.0       # spinning: rotates about the local vertical
    spin_el_deg: float = 0.0
    min_range_km: float = 0.0
    max_range_km: float | None = None   # None = no limit
    detection: str = "geometry"         # "geometry" | "eoir"
    eoir_preset_id: str | None = None   # key of EOIR_SENSOR_PRESETS when detection == "eoir"

@dataclass
class Attachment:
    type: AttachmentType
    name: str                           # "Radar 1", "Sensor 1", unique within its owner
    enabled: bool = True                # Radar: radiating (EMCON). Sensor: active.
    radar: RadarSettings | None = None  # set exactly when type is RADAR
    sensor: SensorSettings | None = None  # set exactly when type is SENSOR
    id: int | None = None
    owner_marker_id: int | None = None  # None = owned by the SUT
```

`to_dict()`/`from_dict()` and `validate_attachment_dict()` live in the same module. The validators reuse the RF rules from `fgcore/mapping/scenario.py`:
- all 8 RF fields present, or none;
- frequency and pulse width above 0;
- PRI longer than the pulse width;
- sector width above 0 and at most 360;
- half-angles above 0 and at most 180;
- minimum range below maximum range;
- an EOIR preset is required when detection is "eoir".

Each of these rules lives in one function, which the scenario validator, the library loader and the Properties pages all call.

### 1.3 Target signatures

STK puts the signature on the vehicle, not on a sensor. FlightCore does the same:
- **SUT:** keeps its RCS and IR signature settings (`get_sut_rcs_preset_id`, `get_sut_eoir_signature_preset_id`).
- **Platform types:** each Platform Library profile (`PlatformProfile`) gains `rcs_preset_id` and `ir_signature_preset_id`. They default by type:
  - Aircraft: "Small fighter" and "Small aircraft".
  - Facility, Ship and Marine craft: the largest RCS preset and "Large aircraft", until ground and sea signature presets are added. Recorded as a known simplification.

### 1.4 Storage

**Database:**
- New table `attachments`: `id`, `owner_marker_id` (nullable, NULL = SUT, foreign key to `map_markers(id)` with `ON DELETE CASCADE`), `position`, `type`, `name`, `enabled`, `settings_json`.
- `marker_store` gains `load_attachments`, `save_attachment`, `delete_attachment`, `reorder`.

**Scenario files:**
- `SCHEMA_VERSION = 2`.
- Each emitter dict and the `sut` dict get an `"attachments": [...]` list of `Attachment.to_dict()`.
- The flat radar/EOIR fields are no longer written.

### 1.5 Migration (one-time, automatic, lossless)

**Database (first start after upgrade):**
- For every emitter marker that has a `radar_preset_id`: create **Radar 1** with:
  - that preset;
  - the 8 RF fields if they are set;
  - `facing_deg` and `sector_width_deg`;
  - `enabled=True`.
- For every emitter marker that has an `eoir_sensor_preset_id`: create **Sensor 1** with conic 180° (whole sphere), targeted at the SUT, `detection="eoir"` and that preset. This reproduces today's all-round EOIR exactly.
- **SUT:** create **Radar 1** from `get_sut_radar_preset_id()`.
- A settings flag `attachments_migrated_v1` prevents a second run.
- The old columns stay in SQLite but are no longer read; SQLite can't drop them cleanly.

**Scenario files:** a version 1 file is converted in memory by the same function (`migrate_v1_emitter`), then loaded. Version 2 files load directly.

**Platform Library:** each profile's `radar_preset_id` and `eoir_preset_id` become its **default attachment list**. Insert Default uses it, and the Platform Library page edits it.

## 2. Detection

### 2.1 Module

New module `fgcore/los/attachment_detection.py`, plain Python. It is the only place attachment results are computed. It wraps the existing, unchanged functions:
- `compute_detection_probability`;
- `compute_detection_probability_from_rf`;
- `check_rwr_detection`;
- `check_eoir_detection`;
- the access checks in `fgcore/los/engine.py`.

```python
@dataclass
class EndState:            # one side of a check
    lat: float; lon: float; height_m: float
    heading_deg: float | None    # None for ground/sea platforms
    is_airborne: bool

@dataclass
class AttachmentResult:
    detected: bool
    pd: float | None             # None when the attachment has no probability model (geometry-only sensor)
    signal_dbm: float | None     # radar with real RF only
    reason: str                  # "detected", "off", "out of sector", "outside field of view",
                                 # "below horizon / terrain", "beyond max range", "inside min range",
                                 # "too far for Pd", "unknown preset"

def radar_detects(radar: Attachment, observer: EndState, target: EndState, target_rcs: RcsPreset,
                  reading: AccessReading) -> AttachmentResult
def sensor_detects(sensor: Attachment, observer: EndState, target: EndState,
                   target_ir: EoirSignaturePreset | None, elevation_grid, now_s: float) -> AttachmentResult
def rwr_hears(receiver: EndState, transmitter: EndState, radar: Attachment, elevation_grid) -> bool
def sensor_boresight(sensor: Attachment, observer: EndState, target: EndState, now_s: float) -> tuple[float, float]
def in_fov(sensor: SensorSettings, boresight_az_el: tuple[float, float], target_az_el: tuple[float, float]) -> bool
def range_at_pd(radar: Attachment, rcs_m2: float, pd: float) -> float   # km, closed form
```

**Formulas:**
- **Pd at range R (existing):** `Pd = Pfa^(1/(1+SNR))`. SNR comes from either `K·σ/R⁴` or the real-RF dBm budget. Unchanged.
- **Range at Pd (new, closed form):**
  - `SNR_req = ln(Pfa)/ln(Pd) − 1` (the existing `required_snr_for_pd`).
  - Abstract path: `R = (K·σ / SNR_req)^(1/4)`.
  - Real-RF path: `R = 10^((Pt + 2G + 20·log10 λ + 10·log10 σ − 30·log10 4π − L − Pn − 10·log10 SNR_req) / 40)` metres. This is the radar equation solved for R.
  - Round-trip property: `Pd(range_at_pd(p)) == p` to 1e-9.
- **Field of view:**
  - **Conic:** the target is inside when the great-circle angle between the boresight unit vector and the target unit vector (local East-North-Up, from azimuth and elevation) is at most the half-angle.
  - **Rectangular:** the target's azimuth offset from the boresight (wrapped to ±180°) is at most the horizontal half-angle, and its elevation offset is at most the vertical half-angle. This is an az-el box approximation, recorded as a known ceiling.
- **Pointing:**
  - **Fixed:** compass bearing on a ground or sea platform. On an aircraft it is `heading + az` (nose-relative). Elevation is unchanged.
  - **Targeted:** the boresight is the azimuth and elevation to the target, so the target is always inside the field of view.
  - **Spinning:** azimuth = `(spin_rate · now_s) mod 360`, with `spin_el`. `now_s` is scenario time, so a paused scenario freezes the spin.
- **Radar sector:** today's `bearing_within_sector(facing, width, bearing)`. On an aircraft, `facing` is relative to its heading (new; it was always all-round before). Migrated radars on non-aircraft keep their compass facing. Migrated aircraft radars have `facing=None`, which stays all-round.
- **EOIR:** today's Johnson-criteria model, gated additionally by field of view and min/max range. Detected when Pd ≥ 0.5, unchanged.

### 2.2 The four directions (1 Hz line-of-sight tick)

`MainWindow._update_los_readings` keeps its loop over platforms and calls the new module once per attachment. Results are stored in `self._attachment_results[(owner_key, attachment_id, direction)]`.

| # | Direction | Which attachments | Target signature |
|---|---|---|---|
| 1 | Platform radar/sensor → SUT | each enabled attachment on the platform | SUT RCS / SUT IR |
| 2 | SUT RWR hears a platform radar | each **radiating** Radar on the platform | (none, one-way) |
| 3 | Platform RWR hears an SUT radar | each **radiating** Radar on the SUT | (none) |
| 4 | SUT radar/sensor → platform (new) | each enabled attachment on the SUT | platform type's RCS / IR |

- **Direction 3:** today a ground platform hears the SUT's radar using its terrain reading, its own sector and the SUT radar's `intercept_range_km`. Aircraft use `check_rwr_detection`. That logic moves unchanged into `rwr_hears` with an `is_airborne` switch. The sector it uses belongs to **the platform's first radar**, because that is where today's platform facing migrates to. If the platform has no radar, there is no sector gate.
- **Direction 4:** the RCS aspect angle is computed from the platform's heading for aircraft. For ground and sea platforms, which have no heading, it uses the aspect curve's mean.
- **Disabled attachments:** each produces `AttachmentResult(False, None, None, "off")`.

**Combining per platform:**
- Detection % is the **best** (max) Pd over that platform's attachments for direction 1.
- SUT RWR, emitter RWR, EOIR and "SUT detects" are true if any attachment is true.
- The combined values feed the existing dictionaries (`_sut_detection_by_marker_id`, `_sut_rwr_by_marker_id`, `_emitter_rwr_by_marker_id`, `_eoir_by_marker_id`). Coverage FoM, Chains, the flight log and the 3D LOS lines therefore keep working with the same meaning.
- New dictionary `_sut_detects_by_marker_id` holds direction 4.
- Max, rather than a joint independent-looks probability, was chosen because it is conservative and explainable. Recorded as a ceiling.

**Moved out of `main_window.py`:** `_compute_sut_detection_probability` and the per-kind branches inside `_update_los_readings`. The behaviour moves into the new module; `main_window` keeps only the loop.

### 2.3 RWR scope

One blip per **radiating** platform radar that the SUT hears. The label is `<platform label>·R<n>`, for example `S1·R2`. A platform with one radar keeps its plain label `S1`, so existing displays look the same.

### 2.4 PDW export

When the platform has more than one Radar with real RF values, the export asks which radar to use. With exactly one, it doesn't ask.

## 3. User interface

### 3.1 Insert window (`insert_object_dialog.py`)

- The Attached Objects section goes live: **Radar** and **Sensor**. The "Phase 0b" tooltip is removed.
- When an attached type is selected:
  - An **Attach to** combo appears listing the SUT and every platform, preselecting the Object Browser's selection.
  - The methods are:
    - **Insert Default:** the platform type's default radar or sensor from the Platform Library. On the SUT, the SUT radar preset or a default sensor.
    - **Define Properties:** insert with defaults, then open its Properties window.
    - **From File...:** a file picker on `attachment_library/` (created on first use, next to `scenarios/`), filtered to `*.fcatt.json`. Wrong-type or invalid files are rejected with the validator's message.
- **Attach to is empty** (no SUT and no platforms is impossible, since the SUT always exists): the combo always has at least the SUT.

### 3.2 Attachment library file

`*.fcatt.json`, containing `{"format": "flightcore-attachment", "version": 1, "attachment": <Attachment.to_dict() without id/owner>}`.
- **Save to Library...** writes one. On a name clash it asks before overwriting.
- On load the name is renamed to the next free name on the target platform.

### 3.3 Object Browser (`object_browser_panel.py`)

- Attachments are real child nodes with radar and sensor icons, in list order. Disabled ones are greyed with "(off)".
- **Right-click an attachment:** Properties, Rename, Delete (with confirmation), Radiating/Active toggle, Copy, Save to Library....
- **Right-click a platform or the SUT:** Insert Radar, Insert Sensor, Paste attachment (enabled only when the clipboard holds one; the clipboard is in-app).
- Double-click opens Properties. Selecting an attachment selects its platform on the map.

### 3.4 Properties windows

These are the existing non-modal `PropertiesWindow`: one per object, OK / Apply / Cancel, Apply enabled only when something changed.

**Radar:**
- **Basic:** name, Radiating.
- **Mode:** pulse width, PRI with PRF alongside, Pfa read-only.
- **Antenna:** gain, plus Pointing (facing and sector; the label reads "relative to nose" on an aircraft).
- **Transmitter:** frequency, peak power.
- **Receiver:** bandwidth, noise figure, losses.
- **Performance (read-only):**
  - PRF = 1/PRI;
  - duty cycle = τ/PRI;
  - average power = Pt + 10·log10(duty) dBm;
  - unambiguous range = c·PRI/2;
  - range resolution = c·τ/2;
  - **range at Pd 50% and 90%** against the SUT's RCS (head-on, from `range_at_pd`);
  - a **Pd-vs-range graph** from 0 to 1.5 × R(Pd 10%), drawn with QPainter (no new dependency).
  - On the abstract path (no real RF values), only the ranges and the graph are shown.

**Sensor:**
- **Basic:** name, Active.
- **Field of View:** shape and angles.
- **Pointing:** mode, plus that mode's fields.
- **Constraints:** min and max range.
- **Detection:** Geometry only, or EOIR preset. With EOIR, range at Pd 50% is shown against the SUT's IR signature, found by bisection on `check_eoir_detection` with flat terrain.

**Platform Properties:**
- The Radar and EOIR pages are replaced by an **Attachments** page: a list with Add Radar, Add Sensor, Remove and Properties buttons.
- The SUT's Signature page keeps RCS and IR. Its radar selector is replaced by that same Attachments page.

**Validation** uses the existing red-border style (`field_errors.py`) and the shared validator in 1.2. Two extra warnings do not block OK: duty cycle above 50%, and a sensor whose range limit is shorter than its EOIR range at Pd 50%.

### 3.5 Results table (`emitters_panel.py`)

- The main detection table becomes a `QTreeWidget` with the same columns plus **SUT detects**.
- **Platform rows** show the combined values (section 2.2).
- **Child rows** (collapsed by default) show each attachment's values. The tooltip shows its `reason`.
- Expansion state is kept across the 1 Hz refresh: rows are updated in place, never cleared and rebuilt.

### 3.6 2D map (`map_view.py`)

- Each enabled Sensor's field of view is drawn as a translucent wedge from its platform:
  - azimuth extent = the field of view's horizontal width;
  - radius = max range, or the platform's range ring when there is no limit.
  - A 180° conic sensor draws no wedge, because it is all-round.
- Spinning sensors update with the 1 Hz tick.
- Radar sectors narrower than 360° are drawn the same way in the radar colour.
- **View → Show Sensor Coverage** toggles all of them; it defaults to on.

## 4. Fixes included

1. **EOIR worked only on Aircraft.** `_update_los_readings` computed EOIR only in the Aircraft branch (`main_window.py` near line 3828). A Facility, Ship or Marine craft with an EOIR preset silently never detected. C1 computes Sensors for every platform. This is the **only intended number change** after migration, and the regression check lists it explicitly.

## 5. Out of scope (later sub-projects)

- Antenna pattern models, linked antennas, beam scanning: **C2**.
- Transmitter and Receiver objects, comms and jammer link budgets, BER, receiver sensitivity replacing `intercept_range_km`: **C3**.
- Multi-pulse integration, Swerling 0/III/IV, CFAR: roadmap phase 1.
- Platform-vs-platform detection other than through the SUT.
- Antenna position offsets: the platform's mast height stays the single antenna height.

## 6. Testing

Verify scripts go in the scratchpad; the smoke test is in the repo.

**Maths (`attachment_detection`, `model`):**
- Pd at a hand-computed range.
- `range_at_pd` round trip on both the abstract and the real-RF paths.
- FOV containment for conic, rectangular, fixed (wrap at 0/360), targeted and spinning (at t=0, t=2.5 s, and frozen time).
- Nose-relative pointing on a 270° heading.
- Validator rejects each bad field.
- `to_dict`/`from_dict` round trip.

**Migration regression (the key check):**
- Build a version 1 scenario covering every platform type, with and without RF fields, with sectors and EOIR. Compute every per-platform value with the **old** code path (captured from master into a fixture before the refactor), then with the new one.
- All Detection %, Signal dBm, SUT RWR and emitter RWR values match exactly.
- EOIR matches for Aircraft. Facility, Ship and Marine craft now produce values (the section 4 fix).
- Database migration runs once. The flag stops a second run.

**Offscreen GUI** (real `MainWindow`, temporary database, `QMessageBox` patched):
- Insert Radar and Sensor with all three methods onto the SUT and onto a Facility.
- Copy/paste between platforms.
- Save and load the library, and reject a bad file.
- Object Browser children and the off state.
- Properties Apply changes the results.
- Tree child rows stay expanded across refreshes.
- Map wedges appear and the toggle hides them.
- Save a version 2 scenario, reload it, and get identical attachments.
- Load a version 1 scenario file.
- Delete a platform and its attachments are gone.

**Regression:** the smoke test, plus the earlier detection, RWR, EOIR, Coverage, Chains and PDW verify scripts still pass.

**Live checklist for the user (FlightGear):**
- A Ship with two radars (forward and aft sectors) shows two RWR blips that appear and disappear by sector.
- Switching one radar off removes its blip.
- An SUT radar detects an Aircraft, shown in the "SUT detects" column.
- A spinning sensor's wedge rotates on the map.
