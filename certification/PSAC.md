# Plan for Software Aspects of Certification (PSAC)

**Project:** FlightCore
**Software Level:** C (working assumption — see §3)
**Document status:** Draft — foundational pass. Not yet submitted to, or agreed
with, any certification authority. See §7 for what that implies.

---

## 1. Scope and Applicability

**FlightCore, as it exists in this repository, is ground-side prototyping and
simulation tooling. It is not airborne software and is not installed on, or
intended to execute on, any certified aircraft.** It is a Python 3.13 /
PySide6 desktop application, running on general-purpose Windows, that talks
to FlightGear (a flight simulator) over a UDP telemetry stream and a telnet
property-tree control channel. None of that — CPython, PySide6/Qt, Windows,
the telnet/UDP transport — is part of, or a stand-in for, a certified
product baseline. It is a development and validation environment.

This PSAC governs the software development process for a specific, narrow
slice of this repository: the **algorithmic content** that expresses control
and navigation logic intended to be reimplemented in a qualified language and
execution environment (see §2) for eventual airborne deployment. FlightCore's
role is to let that logic be designed, exercised, and validated against a
realistic (if simulated) flight environment *before* that reimplementation
happens — a prototyping and requirements-validation harness, not the
certified deliverable itself.

Everything else in the repository (the GUI, SQLite persistence and export,
performance/process metrics, map rendering, console logging) is ground-tool
plumbing. It is out of scope for this PSAC and is not subject to DO-178C
objectives.

### 1.1 In-scope components

| Component | Path | Role |
|---|---|---|
| Autopilot / emitter command logic | `fgcore/autopilot/controller.py` | Generic FlightGear autopilot axis-mode selection (heading/altitude/speed lock and target properties), the KAP 140 overlay-autopilot engage sequence, and (session 12) airborne-emitter slot position/heading control (`set_airborne_emitter_position`/`clear_airborne_emitter`) — the closest analogs in the repo to actual flight-control-law command logic. |
| Navigation math | `fgcore/mapping/geo.py` | Great-circle initial bearing and haversine distance between two geodetic points (the inverse geodetic problem), plus (session 12) the destination-point formula given a start point/bearing/distance (the direct problem) — the bearing/distance/ETA/dead-reckoning math a real navigation function would need. |
| Telemetry interpretation | `fgcore/models/telemetry.py` | Telemetry sample structure and one derived flight parameter (coordinated-turn radius from roll angle and airspeed). |
| Telemetry interface contract | `fgcore/protocol/telemetry_protocol.xml` | The FlightGear Generic Protocol definition — an external interface contract, not executable code, but a requirements-bearing artifact: it defines the 15-field telemetry vector this software consumes, and is coupled by hard invariant to `telemetry.py::FIELD_ORDER`. |
| Emitter range/AOA/dead-reckoning math | `fgcore/mapping/emitters.py` | Range (great-circle distance) and Angle of Arrival of a static/airborne/marine/ship emitter relative to the main aircraft, plus (session 12) dead-reckoning an airborne emitter's position forward by elapsed time at a constant heading/speed — added session 12, requirements-first (see `requirements/BASELINE_REQUIREMENTS.md`'s REQ-EM-* entries, written before this module existed). |
| Airborne emitter control interface | `fgcore/protocol/flightcore_emitters.nas` | FlightGear-side Nasal script (not Python — same category as `telemetry_protocol.xml` above) that pre-allocates 8 externally-positionable model slots on startup, installed into the user's FlightGear `$FG_HOME/Nasal/` directory (a one-time step, not FG_ROOT/aircraft modification). **Live-verified 2026-08-05 against real FlightGear 2024.1.3** — see `TRACEABILITY.md`'s REQ-EM-110/120/130 rows. |

### 1.2 Out-of-scope components

GUI widgets (`fgcore/gui/`), SQLite persistence and export
(`fgcore/flightlog/`), map
background/marker persistence (`fgcore/mapping/background.py`,
`marker_store.py`), and the network transport clients themselves
(`fgcore/network/telnet_client.py`, `udp_telemetry.py`) are development
tooling — they get the algorithmic content connected to a simulated
environment for validation, but carry no logic that would be reimplemented
on the certified target as-is.

---

## 2. Relationship to the Certified Target

No qualified target language, compiler, or execution environment has been
selected yet (open item, §7). The expectation this PSAC is written against:
the in-scope algorithmic content described in §1.1 is a **reference
implementation and requirements source**, not portable/reusable object code.
The actual airborne implementation will be authored independently in
whatever language/toolchain that later effort selects (e.g. C or Ada on a
qualified RTOS), verified against the requirements and traceability captured
under this process, and is expected to reproduce this logic's *behavior*, not
reuse its Python source.

Because FlightCore itself never ships on the certified target, **DO-330 tool
qualification does not apply to CPython, PySide6/Qt, or any other part of
this development environment** — they are development/verification tools
whose own defects cannot propagate into the certified product, only (at
worst) cause a requirement or design defect to go undetected here, which
downstream verification against the real target implementation would still
need to catch independently. This is noted as a real limitation, not
resolved by this statement: FlightCore's validation results reduce risk in
the future reimplementation but do not, on their own, constitute
certification evidence for that reimplementation.

---

## 3. Software Level

**Working assumption: Level C**, per direct stakeholder direction. This has
**not** been derived from a Functional Hazard Assessment (FHA) or Preliminary
System Safety Assessment (PSSA) — those are systems-safety-engineering
deliverables, outside the authority of a software plan to produce, and none
exist yet for whatever aircraft-level function this logic would eventually
serve. Per DO-178C, software level is properly an output of the system
safety assessment process (failure condition severity → DAL), not a
software-team choice.

**This is an open item, tracked in §7, not a settled input.** All Level C
software-level implications used elsewhere in this document (e.g., §5's
objective set, and the future SVP's structural coverage requirement —
statement coverage) are provisional pending that assessment and would need
to be revisited if the eventual FHA/PSSA yields a different level.

---

## 4. System and Software Overview

FlightCore's current architecture (see repository `README.md` for the full
description):

- **Telemetry (FlightGear → FlightCore):** FlightGear's Generic Protocol,
  streamed over UDP at 10 Hz, per the 14-field contract in
  `fgcore/protocol/telemetry_protocol.xml`.
- **Control (FlightCore → FlightGear):** FlightGear's telnet property-tree
  interface — arbitrary property get/set, used by the autopilot controller
  and route manager.
- **Logging:** every telemetry sample persisted to local SQLite, exportable
  to CSV/Excel/text. (Out of scope — see §1.2.)

The in-scope algorithmic content sits at two points in this architecture:
interpreting inbound telemetry (turn radius derivation) and producing
outbound control decisions (autopilot axis-mode commands, bearing/distance
navigation math feeding the "Fly To" and Navigation panel features).

---

## 5. Software Life Cycle

### 5.1 Life cycle processes and companion plans

DO-178C's planning process (§4 objectives, Table A-1) calls for a coordinated
set of plans. This PSAC is the first. The following are **not yet written**
and are named here so this PSAC doesn't imply they exist:

| Plan | Purpose | Status |
|---|---|---|
| SDP — Software Development Plan | Requirements/design/coding process detail | Not started |
| SVP — Software Verification Plan | Review, analysis, and test methods; structural coverage approach | Not started |
| SCMP — Software Configuration Management Plan | Baseline, problem reporting, change control, configuration status accounting | Not started (see §6 — only the baseline itself exists so far) |
| SQAP — Software Quality Assurance Plan | Independent QA function, conformity review | Not started |

### 5.2 What this pass actually establishes

This document, together with `CODING_STANDARD.md`,
`requirements/BASELINE_REQUIREMENTS.md`, and `TRACEABILITY.md`, establishes:

- Scope and applicability of the DO-178C process to this repository (§1)
- A coding standard for the in-scope modules (partially satisfies DO-178C
  Table A-5 planning objectives; does not itself satisfy the *conformance*
  objectives, which require review against the standard — not yet performed)
- A baseline set of requirements for existing in-scope behavior, and a
  traceability structure to extend from
- A configuration management baseline (§6)

### 5.3 What this pass does not establish

No verification has been performed (no test suite exists), no structural
coverage analysis, no independent SQA review, no requirements-first
development process for the *existing* baseline (it was captured
retrospectively — see `requirements/BASELINE_REQUIREMENTS.md`'s note on
this). New work going forward is expected to follow requirements-first
ordering per the coding standard's traceability tag convention, but that is
a forward commitment, not something already demonstrated.

---

## 6. Configuration Management

As of this pass, the repository has been placed under git version control
for the first time. The initial commit establishing the full current tree
(subject to `.gitignore`: excludes `.venv/`, `__pycache__/`, `*.pyc`, and the
runtime SQLite log database) is the CM baseline referenced throughout this
document set, informally "Rev 0." This establishes a baseline to reference;
it does not by itself constitute an SCMP — problem reporting, formal change
control, and configuration status accounting processes are not yet defined
(tracked in §7).

---

## 7. Open Items and Assumptions Register

| ID | Item | Why it's open |
|---|---|---|
| OI-1 | Software level (Level C) is unconfirmed | No FHA/PSSA has been performed; this is a systems-safety deliverable, not a software-process output. |
| OI-2 | No qualified target language/environment selected | §2 assumes a future C/Ada-on-RTOS reimplementation but nothing has been chosen. |
| OI-3 | No certification authority engagement | No DER, no agreed means of compliance, no submitted PSAC. |
| OI-4 | No independent SQA function | DO-178C requires QA independent of the developer; currently the same person fills both roles. |
| OI-5 | Companion plans not written | SDP, SVP, SCMP, SQAP — see §5.1. |
| OI-6 | No verification infrastructure | No automated test suite, no statement-coverage tooling — required before any Table A-7 objective can be claimed. |
| OI-7 | Existing baseline requirements were reverse-documented | `requirements/BASELINE_REQUIREMENTS.md` captures current behavior after the fact, not requirements-first — disclosed process deviation for the pre-existing code; new work is expected to go requirements-first. |
