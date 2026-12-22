# Traceability Matrix

Requirement → source → verification status. Source requirements are defined
in `requirements/BASELINE_REQUIREMENTS.md`. No automated test suite exists
yet (`PSAC.md` §7 OI-6), so every row is currently "Not Yet Verified" —
that's expected at this stage, not an error to fix in this pass. This table
exists so verification work, whenever it starts, has a structure to fill in
rather than starting from nothing.

| Requirement | Source (file :: function) | Verification method (planned) | Status |
|---|---|---|---|
| REQ-IF-010 | `fgcore/protocol/telemetry_protocol.xml` (chunk list) | Review against `FIELD_ORDER` | Not Yet Verified |
| REQ-IF-020 | `fgcore/protocol/telemetry_protocol.xml` (chunk `<type>`) | Review | Not Yet Verified |
| REQ-IF-030 | `fgcore/protocol/telemetry_protocol.xml` + `fgcore/models/telemetry.py::FIELD_ORDER` | Review (cross-file consistency check) | Not Yet Verified |
| REQ-TLM-010 | `fgcore/models/telemetry.py::TelemetrySample.from_csv_line` | Requirements-based test | Not Yet Verified |
| REQ-TLM-020 | `fgcore/models/telemetry.py::TelemetrySample.from_csv_line` | Requirements-based test (malformed input) | Not Yet Verified |
| REQ-TLM-030 | `fgcore/models/telemetry.py::TelemetrySample.from_csv_line` | Requirements-based test | Not Yet Verified |
| REQ-TLM-040 | `fgcore/models/telemetry.py::_turn_radius_ft` | Requirements-based test (known-value check) | Not Yet Verified |
| REQ-TLM-050 | `fgcore/models/telemetry.py::_turn_radius_ft` | Requirements-based test (boundary at 1.0 deg) | Not Yet Verified |
| REQ-TLM-060 | `fgcore/models/telemetry.py::_turn_radius_ft` | Requirements-based test (sign/direction) | Not Yet Verified |
| REQ-NAV-010 | `fgcore/mapping/geo.py::initial_bearing_deg` | Requirements-based test (known-value check) | Not Yet Verified |
| REQ-NAV-020 | `fgcore/mapping/geo.py::haversine_distance_km` | Requirements-based test (known-value check) | Not Yet Verified |
| REQ-AP-010 | `fgcore/autopilot/controller.py::AutopilotController.set_axis_mode` | Requirements-based test / live FlightGear check | Not Yet Verified |
| REQ-AP-020 | `fgcore/autopilot/controller.py::AutopilotController.set_heading_bug` | Requirements-based test / live FlightGear check | Not Yet Verified |
| REQ-AP-030 | `fgcore/autopilot/controller.py::AutopilotController.fly_ils_approach` | Live FlightGear check (per `PROGRESS_LOG.md` session 8, not yet done end-to-end) | Not Yet Verified |
| REQ-AP-031 | `fgcore/gui/main_window.py` (out-of-scope trigger) + REQ-AP-030 | Live FlightGear check | Not Yet Verified — **also flagged as a scope-boundary gap, not just an unverified item** |
| REQ-AP-040 | `fgcore/autopilot/controller.py::AutopilotController._kap140_activate` | Live FlightGear check (per `PROGRESS_LOG.md`, never confirmed against a live session) | Not Yet Verified |
| REQ-AP-041 | `fgcore/autopilot/controller.py::AutopilotController._kap140_activate` | Requirements-based test (missing-property path) | Not Yet Verified |
| REQ-AP-050 | `fgcore/autopilot/controller.py::AutopilotController.engage_kap140_heading` | Live FlightGear check | Not Yet Verified |
| REQ-AP-060 | `fgcore/autopilot/controller.py::AutopilotController.engage_kap140_altitude` | Live FlightGear check | Not Yet Verified |
| REQ-AP-070 | `fgcore/autopilot/controller.py::AutopilotController.route_manager_input` | Requirements-based test (command passthrough) | Not Yet Verified |
| REQ-AP-080 | `fgcore/autopilot/controller.py::AutopilotController.set_route_active` | Requirements-based test | Not Yet Verified |
| REQ-EM-010 | `fgcore/mapping/emitters.py::compute_range_km` | Requirements-based test (known-value check) | Not Yet Verified |
| REQ-EM-020 | `fgcore/mapping/emitters.py::compute_aoa_deg` | Requirements-based test (known-value check, sign convention) | Not Yet Verified |
| REQ-EM-030 | `fgcore/mapping/emitters.py::compute_emitter_readings` | Requirements-based test (kind filtering) | Not Yet Verified |
| REQ-EM-040 | `fgcore/mapping/emitters.py::compute_emitter_readings` | Requirements-based test (no caching/staleness) | Not Yet Verified |
| REQ-NAV-030 | `fgcore/mapping/geo.py::destination_point_deg` | Requirements-based test (known-value check) | Not Yet Verified |
| REQ-EM-050 | `fgcore/mapping/emitters.py::advance_airborne_position` | Requirements-based test (known-value check) | Not Yet Verified |
| REQ-EM-060 | `fgcore/mapping/emitters.py::advance_along_route` | Requirements-based test (arrival/wrap/hold/empty-route known-value checks) | **Verified 2026-08-13** — repeat=True wraps past the last waypoint, repeat=False holds at the last waypoint with reached_final_waypoint=True, empty-route no-op, all confirmed by direct test |
| REQ-EM-070 | `fgcore/mapping/emitters.py::generate_circle_waypoints` | Requirements-based test (known-value check) | **Verified 2026-08-13** — every generated point confirmed within 0.0001km of the requested radius via haversine_distance_km round-trip |
| REQ-EM-080 | `fgcore/mapping/emitters.py::generate_racetrack_waypoints` | Requirements-based test (known-value check) | **Verified 2026-08-13** — leg-endpoint distance from center confirmed to match √(half_length² + turn_radius²) exactly, as the stadium geometry requires |
| REQ-EM-090 | `fgcore/mapping/emitters.py::generate_figure8_waypoints` | Requirements-based test (known-value check) | **Verified 2026-08-13** — point count and center-distance bounds confirmed; not yet confirmed the two loops visually cross at the shared center when actually flown (dead-reckoned route-following, not the generator itself) |
| REQ-EM-100 | `fgcore/autopilot/controller.py::AIRBORNE_EMITTER_SLOT_COUNT` | Review | Verified (review) |
| REQ-EM-110 | `fgcore/autopilot/controller.py::AutopilotController.set_airborne_emitter_position` / `.clear_airborne_emitter` | Live FlightGear check | **Verified 2026-08-05** — live telnet write/read-back against real FlightGear 2024.1.3 confirmed lat/lon/altitude/heading stick exactly as written and hold steady 2s later (nothing else overwrites them) |
| REQ-EM-120 | `fgcore/protocol/flightcore_emitters.nas` | Live FlightGear check (visual, real 3D view) | **Verified 2026-08-18 (session 15)** — visual rendering confirmed with a real screenshot. The model was swapped from `Models/Maritime/Misc/MarkerBuoy.xml` (a small marker buoy) to `Models/Aircraft/F-15-lowpoly.xml` (`FLIGHTCORE_EMITTER_MODEL_PATH`, line 118 of the script). Telnet `ls /ai/models` and `ls /models` confirmed the session-13 `load` trigger fix was installed and all 8 slots were linked. The emitter was placed dead ahead at 50 m and a forward-view screenshot showed the F-15 in frame. It was then moved (new lat/lon, +100 ft, new heading) and re-screenshotted, and it visibly moved and re-oriented. Sources: `progress/PROGRESS_LOG.md`'s session 15 entry ("Airborne emitter visibility - the actual long-standing open item from sessions 12-14, now closed with a real screenshot"; session 16, the same day, calls itself "Follow-up to session 15's work") and `progress/NOTES.md`'s "Property-tree round-trips aren't proof of visual rendering (session 15)". Earlier note, for the record: **Corrected 2026-08-14** — session 12's 2026-08-05 verification (below, kept for the record) only confirmed the property-tree/model-link layer, not actual rendering. Session 13 tested visual rendering directly and found the model never actually appeared - property values were correct the whole time (confirmed via telnet readback), but `/models/model[n]`'s model manager was never triggered to instantiate it. Root-caused by comparing against FlightGear's own `Nasal/tanker.nas` (this script's stated reference), which does one more step after setting the same properties: create-then-remove a `load` child node. That line was missing here. Added; fix installed and FlightGear relaunched with it live, but a clean, unambiguous "here is the model on screen" screenshot was not obtained before this session's testing time ran out (camera-aiming via remote telnet control proved difficult independent of the fix itself) - visual confirmation of the fix was then still the next real open item, not claimed as done (closed in session 15, above). Original 2026-08-05 note, for the record: installed into real `$FG_HOME/Nasal/`, confirmed via telnet that all 8 `/ai/models/flightcore-emitter[N]` slots exist and all 8 corresponding `/models/model[n]` entries have `latitude-deg-prop`/etc. correctly pointed at their own slot (slot 0's model entry shows the path without a `[0]` suffix - confirmed to be the same node via SimGear's index-0-is-optional path convention, not a bug) |
| REQ-EM-130 | `fgcore/protocol/flightcore_emitters.nas` + install flow (`fgcore/gui/widgets/emitters_panel.py`'s "Install Emitter Control Script" button) | Live FlightGear check (confirm auto-load on a fresh startup) | **Verified 2026-08-05** — script auto-loaded with no launch flag and no FG_ROOT/aircraft changes, exactly as designed |

## Coverage notes

- Every requirement in `BASELINE_REQUIREMENTS.md` has exactly one row here.
  If a future requirement is added without a matching row (or vice versa),
  that's a defect in this document to fix immediately, not something to
  defer.
- Statement coverage (Level C's structural coverage requirement, `PSAC.md`
  §3) is not tracked per-row here — it applies once a test suite exists and
  will be reported at the module level in the future SVP, not fabricated
  here in its absence.
- REQ-AP-030/REQ-AP-040/REQ-AP-050/REQ-AP-060's "Live FlightGear check"
  method is carried over directly from `progress/PROGRESS_LOG.md`'s own
  "Known open items / not yet verified live" section (sessions 4 and 8) —
  this matrix does not duplicate that investigation, it points at the same
  real gap from the certification side.
