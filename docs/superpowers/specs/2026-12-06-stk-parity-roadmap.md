# STK 11 Feature Parity — Gap Analysis and Roadmap

**Status:** Draft decomposition for user review (2026-12-06). Not a spec for any single sub-project. Each phase below gets its own spec → plan → build cycle.

**Goal (user's words):** "we are building our own updated software but we need all these features of the stk to be in our software for our military purposes", "except we'd be using flight gear for all the flight dynamics".

**Source:** the user's licensed STK 11 install at `D:\agi stk`. STK's own help (`Help\Data\Toc*.js`, 1,303 topics) was rebuilt into an outline and the Communications & Radar pages were read directly. FlightCore's side was checked against the current `master` code, not memory.

**Ground rules for every phase:**
- Fully offline, built by us. No Cesium, no network services, no third-party models or data at runtime.
- We reproduce STK's *capabilities* from published sources (Skolnik, Mitchell–Walker 1971, Gandhi–Kassam 1988 CFAR, ITU-R P.676/P.838/P.834, Swerling). We do not copy STK's installed code, help text or data files (for example `GACoeff.dat` or the RAE clutter database). The one exception is AGI's public STKCodeExamples repository, which is MIT-licensed (see "STKCodeExamples" below): it may be reused, keeping its copyright notice in any file that copies from it.
- FlightGear stays the flight-dynamics engine. We don't rebuild STK Aviator's aircraft performance models (climb/cruise/descent tables), because FlightGear's FDM already flies the real aircraft.

## The one architectural difference that matters

STK is a **fast-time analysis tool**. It propagates every object over a scenario time period, then computes access intervals, coverage and reports over that whole period. FlightCore is a **live, real-time tool**: it computes detection tick by tick while FlightGear flies.

Most of STK's analysis features (access intervals, coverage over time, link-budget reports, graphs) therefore need one new foundation: **a time-indexed track to analyse**. FlightCore already has two sources for one:
1. **Recorded sessions.** Every flight is already logged to SQLite (`telemetry_samples`), so post-flight analysis over a real FlightGear track is possible.
2. **Planned routes.** Waypoints/patterns exist; a simple kinematic preview along the route would allow pre-flight "what will this route be exposed to" analysis.

Phase 5 builds this foundation. Phases 1–4 improve the physics, which works live today *and* will feed the analysis engine later.

## Gap analysis

Legend: **Have** = exists in FlightCore today; **Partial** = exists in a simpler form; **Missing**; **Skip?** = space-specific, user to confirm.

### A. Scenario and objects
| STK | FlightCore | Status |
|---|---|---|
| Scenario (time period, epoch, animation, save/load) | Scenario save/load, live real-time with FlightGear, Replay of logged sessions | Partial (no scenario time period / fast-time) |
| Object Browser | `object_browser_panel` | Have |
| Aircraft | SUT (any FlightGear aircraft) + Airborne emitters (32-slot pool) | Have |
| Facility / Place / Target | Static emitter (now with its own 3D ground-radar model) | Have |
| Ship | Marine / Ship emitters (fixed position) | Partial (don't move) |
| Ground Vehicle (moving) | none | Missing |
| Missile / Launch Vehicle | none | Missing |
| Area Target / Line Target | none | Missing |
| Sensor / Antenna / Transmitter / Receiver / Radar as attachable sub-objects | Per-emitter radar + EOIR presets; Platform Profiles bundle per kind | Partial (one radar per platform, not attachable sub-objects) |
| Chain | `los/chains.py` multi-hop access | Have |
| Constellation (group of objects) | none | Missing |
| CommSystem (interference set) | none | Missing |
| Coverage Definition / Figure of Merit | `CoverageTracker` (live % time covered) | Partial (no grid/area coverage) |
| Volumetric | none | Missing |
| Multi-Track Object (MTO, many tracks in one object) | none | Missing |
| Object databases (aircraft, city, facility) | Airports DB (`mapping/airports`), emitter identity | Partial |
| Satellite, Star, Planet, propagators (SGP4, HPOP, J2/J4, SPICE...) | none | Skip? |

### B. Radar (Communications & Radar module)
| STK | FlightCore | Status |
|---|---|---|
| Monostatic Search/Track radar | `los/detection.py` | Have |
| Link budget from Pt, gain, frequency, bandwidth, noise figure, losses | dBm path (`received_power_dbm`, `receiver_noise_floor_dbm`) | Have |
| Pd from SNR + Pfa | Closed form Pd = Pfa^(1/(1+SNR)), Swerling I/II **single pulse** | Partial |
| Swerling 0, I, II, III, IV selectable per target/band | Only I/II | Missing |
| Multi-pulse integration: perfect / constant-efficiency / exponent / gain file; Goal-SNR vs fixed pulse count | Explicitly out of scope today | Missing |
| Fixed PRF ↔ unambiguous range ↔ unambiguous velocity; pulse width ↔ duty factor | PRI and pulse width stored, not used for ambiguity | Partial |
| Continuous-wave radar | none | Missing |
| CFAR: CA-CFAR, OS-CFAR, non-CFAR, reference cells | none | Missing |
| Doppler filters: main-lobe clutter (MLC) and side-lobe clutter (SLC) notch bandwidths (the "notch/beaming" manoeuvre) | none | Missing |
| Aspect-dependent RCS | 13-point aspect tables (0–180°) | Have |
| RCS per frequency band, external RCS files | Single table, no frequency bands | Partial |
| Clutter maps (constant coefficient, RAE terrain clutter, speckle) | none | Missing |
| Jamming: S/T with jamming, J/S, burn-through | none | Missing |
| Polarization and orthogonal-polarization channel | none | Missing |
| Bistatic radar (separate Tx and Rx) | none (noted in `detection.py` as absent) | Missing |
| SAR radar | none | Missing |
| Radar constraints (min/max SNR, Pd, range, Doppler...) as access gates | Pd threshold only | Partial |
| Facing / sector / Az-El mask on emitters | Facing + sector gating, `AzElMask` | Have |
| PDW output | PDW CSV export for Jaitra RF Studio | Have (beyond STK) |

### C. Antennas, transmitters, receivers, RF environment
| STK | FlightCore | Status |
|---|---|---|
| 40+ antenna pattern models (parabolic, Gaussian, sinc apertures, cosecant², phased array, helix, dipole, ITU-R ...) + external pattern files | Fixed gain value; sector edge is hard | Missing |
| Antenna orientation and mount on a sensor/gimbal | Facing only | Partial |
| Multibeam / phased-array beam steering | none | Missing |
| Receiver models (simple/medium/complex) with G/T, system temperature | RWR receiver, 8-octant antenna array model | Partial (RWR only) |
| Transmitter models, modulators, link margin, Eb/No, BER (communication links / datalinks) | none | Missing |
| Free-space loss | Have | Have |
| Atmospheric absorption (ITU-R P.676, Simple Satcom) | none in RF path (EOIR has its own visibility model) | Missing |
| Rain loss (ITU-R P.838 / Crane) | none | Missing |
| Refraction: 4/3 Earth radius, ITU-R P.834 | 4/3 Earth radio horizon in `los/engine.py` | Partial |
| Two-ray multipath (low-altitude) | none | Missing |
| System / antenna noise temperature (sky, sun, rain) | Noise figure only | Partial |
| Interference / RFI analysis, spectrum analyser | none | Missing |
| Urban propagation | none | Skip for now |

### D. EOIR
| STK | FlightCore | Status |
|---|---|---|
| EOIR sensor detection (Johnson criteria, atmosphere) | `los/eoir.py` | Have |
| Target shape/material signatures, missile plume stages | SUT EOIR signature presets | Partial |
| Synthetic sensor scene image generation | none | Missing |

### E. Access, constraints and analysis
| STK | FlightCore | Status |
|---|---|---|
| Live access (is it visible now) | Live LOS / detection per tick | Have |
| Access **intervals** over a time period (start/stop/duration), AER report | none | Missing |
| Constraint editor per object: range, elevation, azimuth, LOS, terrain mask, lighting (sun), temporal, zone, vector | Fixed built-in constraints | Partial |
| Terrain line of sight | `AzElMask` from SRTM elevation grid | Have (data limited: Karnataka DTED pending) |
| Sensor obscuration, deck access | none | Missing |
| Analysis Workbench (custom vectors, angles, time intervals, calculation scalars) | none | Missing |
| Analyzer (parametric sweeps / trade studies) | none | Missing |
| T&E Toolkit (compare test data against truth) | Session logs + Excel export | Partial |

### F. Coverage
| STK | FlightCore | Status |
|---|---|---|
| Coverage grid over a region with FoMs (coverage time, revisit, number of assets, response time) | Live % time covered for the SUT | Partial |
| Grid inspector, coverage contours on 2D map | none | Missing |
| Volumetric detection volumes (3D radar coverage) | none | Missing |
| Terrain viewshed overlay | Built in Stage 2 (`bbab9bbc`) but no longer in the current code | Missing (was removed) |

### G. Aircraft missions (Aviator) — flown by FlightGear
| STK | FlightCore | Status |
|---|---|---|
| Waypoint routes, point-to-point | Route builder, waypoints, pursuit guidance | Have |
| Basic manoeuvres, orbits/patterns | Patterns panel, pattern teleport | Have |
| Holding: racetrack, figure-8, circular | Some patterns | Partial (to confirm per pattern) |
| Terrain following | none | Missing |
| Formation / in-formation | none | Missing |
| Area target search, parallel flight lines (survey) | none | Missing |
| Takeoff / landing / VTOL procedures | FlightGear only | Partial |
| Time/fuel ruler, mission timeline | none | Missing |
| Aircraft performance models (climb/cruise tables, engine models) | FlightGear FDM | Not needed (FlightGear does it) |

### H. Reports, graphs and data providers
| STK | FlightCore | Status |
|---|---|---|
| Report/graph manager with hundreds of data providers (AER, link budget, radar S/T, access intervals...) | Excel export, turn-analysis logging, session logs | Partial |
| In-app graphs (time plots) | none | Missing |
| Custom report styles, quick reports | none | Missing |

### I. 2D / 3D graphics
| STK | FlightCore | Status |
|---|---|---|
| 2D map with ground tracks, labels, range rings | Map panel | Have |
| Sensor footprints / radar coverage contours on 2D map | Sector display | Partial |
| 3D view | FlightGear's own view | Have |
| Custom 3D models per object | Static emitter ground radar (`a2229f56`, live check pending) | Partial |
| 3D sensor cones / radar beams / access lines | none | Missing |
| Movie capture | Screenshot only | Partial |

### J. Terrain, GIS and data
| STK | FlightCore | Status |
|---|---|---|
| DTED / terrain servers | SRTM fetch, elevation grid; Karnataka CartoDEM pending | Partial |
| Shapefile / KML import (area targets, borders) | GeoTIFF bounds only | Missing |
| Imagery | Offline map background | Have |

### K. Integration and automation
| STK | FlightCore | Status |
|---|---|---|
| Connect command API / Object Model scripting | none (FlightCore drives FlightGear over telnet internally) | Missing |
| Real-time data feeds (RT3, DSim) | UDP telemetry and emitter feeds | Partial |
| Link-16 simulation | none | Missing |
| Plugin points (RCS, antenna, constraint scripts) | none | Missing |

### L. Space-only modules — **Skip?**
Astrogator, SatPro, HPOP, Conjunction Analysis (CAT/AdvCAT), SEET (radiation), SOLIS, Walker constellations, GPS almanac, Planets/Stars. These model spacecraft. One exception may matter militarily: **SGP4 satellite pass prediction from TLEs** ("when is a reconnaissance satellite overhead"). That's small and could be added late.

## Proposed build order

Ordered by military value and by how directly each builds on what exists. Each phase is its own spec → plan → build → live check.

0. **STK-style workspace** (added 2026-12-06 after the user showed STK's own screens). Every later phase plugs into it.
   - **0a**, the workspace: Welcome dialog + Quick Fly, New Scenario wizard, menu bar, Object Browser + Properties windows, 2D/3D tiles, animation toolbar, Timeline, Insert Object, visual refresh and a bug sweep. Spec: `2026-12-06-stk-style-workspace-design.md`.
   - **0b**, platforms carrying several attached Radars/Sensors, scenario format v2.
1. **Radar fidelity.** Swerling 0–IV, multi-pulse integration (all four modes), PRF/unambiguous range/velocity, CFAR (CA/OS), MLC/SLC Doppler notch, RCS per frequency band. Builds directly on the dBm link budget.
2. **Electronic warfare: jammers.** Jammer as an emitter payload (noise barrage/spot), J/S, burn-through range, "S/T with jamming" Pd, RWR/PDW awareness of jammers.
3. **RF propagation environment.** ITU-R P.676 gaseous absorption, P.838 rain, P.834 refraction, two-ray multipath, constant-gamma ground clutter, system noise temperature.
4. **Antenna pattern library.** Parabolic, Gaussian, sinc apertures, cosecant², phased array with steering, plus a 3D beam/coverage-cone model in FlightGear (the deferred follow-up from the Platform Profiles spec).
5. **Analysis engine.** Fast-time access intervals over a recorded session or planned route, constraint editor, AER/link-budget/radar reports and in-app graphs.
6. **Area and volumetric coverage.** Grid coverage over a region with FoMs and contours; 3D radar detection volumes; bring back the terrain viewshed overlay.
7. **Mission procedures (Aviator-like, flown by FlightGear).** Racetrack/figure-8 holds, terrain following, area search, parallel survey lines, formation, timeline.
8. **New object types.** Moving ground vehicles and ships, area/line targets (shapefile/KML import), missiles/SAM engagement, communication links (transmitter/receiver/datalink).
9. **Integration.** A local scripting/command API (Connect-like) for test automation, video capture, plugin hooks.
10. **Optional.** Satellites (SGP4 pass prediction) if wanted.

## Emitter, radar and transmitter option detail

STK's full Radar / Transmitter / Receiver / Antenna option tree, mapped option by option to FlightCore and to the phases above, plus EW emitter behaviours STK lacks (PRI stagger/jitter, frequency agility, scan types, intrapulse modulation): `2026-12-06-stk-emitter-transmitter-options.md`.

## STKCodeExamples (AGI's public sample code)

The user supplied a copy at `D:\Project jaitra\FlightGear Saves\STKCodeExamples-master\STKCodeExamples-master` (upstream: github.com/AnalyticalGraphicsInc/STKCodeExamples). Surveyed 2026-12-06.

- **License:** MIT, "Copyright (c) 2023 ANSYS, Inc." Reusable, but keep that notice in any file that copies from it.
- **What it is:** about 3,200 files of sample code that *drive* STK through its COM / Python API (`agi.stk12`, `comtypes`, Connect commands). Nearly all of it needs a running, licensed STK, so none of it runs inside FlightCore as-is.
- **What it is not:** it contains no STK physics. The radar plugin samples (`StkExtensionPlugins/Radar/RCS`, `ClutterMap`, `ClutterGeometry`) are interface stubs: a constant RCS, a constant clutter coefficient scaled by grazing angle, and four fixed ground points. Our radar physics still comes from the published sources above.

What each later phase can take from it:

| Phase | Useful content | Where |
|---|---|---|
| 1 Radar fidelity | STK's RCS split into co-/cross-polarised channels on a primary and an orthogonal polarisation; the `.rcs` file layout (`BEGIN RCS`, `RCSPatternType`, `RCSScatterMatrixBasis`, `BEGIN rcsdata`) so FlightCore can import RCS tables users already have | `StkExtensionPlugins/Radar/RCS`, `StkAutomation/Python/General_Utilities/writeComplexBistaticRCS.py`, `HFSS_RCS_Complex_Export_AEDTLib.py` |
| 3 RF environment | Clutter-map plugin shape: per-patch area × coefficient, grazing angle from surface normal | `StkExtensionPlugins/Radar/ClutterMap` |
| 5 Analysis engine | **Export a recorded FlightGear flight as an STK `.e` ephemeris** (`stk.v.10.0`, `BEGIN Ephemeris`, `TimeFormat ISO-YMD`, `EphemerisMSLLLATimePos` rows of time/lat/lon/alt), so flights flown in FlightCore load straight into STK; `.int` interval files for access intervals; the data-provider pattern (named groups → time-varying elements over start/stop/step) as the model for our reports | `KmlToStkEphemeris.py`, `CombineEphemeris.py`, `EditIntervalFile.py`, `StkCodeSnippets/DataProviders` |
| 6 Coverage | Volumetric "percent satisfied" post-processing | `Scenario_Analysis/Volumetric_Percent_Satisfied.py` |
| 7 Mission procedures | Aviator's mission structure: a phase holds procedures (Takeoff, Enroute, Basic Maneuver, Holding Racetrack, Terrain Follow, Landing); each procedure has a *site* (runway, waypoint, end of previous procedure, offset bearing/range from a moving object such as a ship) | `Scenario_Building/Aviator_ObjectModel_CarrierLanding.py`, `PythonAPI12.2_Demo/Aircraft_PythonAPI.py`, `StkExtensionPlugins/AviatorStrategy` |
| 9 Integration | STK's scripting shape, to copy so existing STK scripts port easily: `root.NewScenario`, `scenario.Children.New(type, name)`, `root.GetObjectFromPath("*/Aircraft/X")`, `obj.GetAccessToObject(other).ComputeAccess()`, `obj.DataProviders.Item(...).ExecElements(start, stop, step, elems)`; Connect text commands over TCP (STK listens on port 5001; one command per line, `New / */Satellite X`) | `Scenario_Building/STK_OM_Tutorial`, `General_Utilities/stkSocket.py`, `StkCodeSnippets/Connect` |

Phase 0a does not need anything from it.

Separately tracked, not part of this order:
- Karnataka DTED terrain: blocked on the user's Bhoonidhi CartoDEM download.
- Live FlightGear check of the Static emitter model: pending (see PROGRESS_LOG).
