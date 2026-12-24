# Detailed RF (group C) Implementation Plan

**Goal:** STK-style detailed RF settings (pulse integration, waveform inputs,
polarization, gains/losses, absolute back lobe, rain, clutter) with every
default reproducing today's numbers.

**Spec:** `docs/superpowers/specs/2026-12-25-detailed-rf-design.md` (binding).

**Execution:** inline in this session (the user has not asked for subagents),
branch `feature/detailed-rf` in `.claude/worktrees/noon-crash`, one commit per
task, every existing `tests/check_*.py` re-run before the merge question.

## Global constraints

- Offline only; stdlib maths only (no scipy/numpy for the new maths).
- Unset / missing = today's behaviour, byte-for-byte in results.
- Values from files are type- and range-checked (trust boundary).
- Comments say what the code does and how.
- Tests build MainWindow only with a temporary db_path.

## Part 1

### Task 1: pulse integration maths
- Create `fgcore/los/pulse_integration.py`: `threshold(pfa, n)`,
  `pd_integrated(snr, pfa, n, integration, swerling)`, `required_snr(pd, ...)`,
  `auto_pulses(antenna, frequency_mhz, pri_us, dwell_ms)`.
- Create `tests/check_pulse_integration.py`: simulation agreement, N=1
  Swerling 1 identity, inverse, auto counts, speed.

### Task 2: model fields and checks
- `fgcore/attachments/model.py`: RadarSettings `waveform`, `clutter`,
  `polarization`, `gains_losses`; Transmitter/Receiver `polarization`,
  `gains_losses`; Antenna `back_lobe_dbi`; to/from dict; validation of
  every shape (spec 3.1-3.4).
- Create `tests/check_detailed_rf.py` (model part).

### Task 3: radar Pd through `radar_pd`
- `fgcore/los/pulse_integration.py` `radar_pd`; `attachment_detection.py`
  radar_detects / _jammed / performance curve use it plus radar
  gains/losses; `jamming.py` burn-through uses `required_snr`.
- Extend `tests/check_detailed_rf.py`: unchanged-by-default numbers,
  integration raises range, gains/losses shift.

### Task 4: polarization, gains/losses, back lobe in links
- Create `fgcore/los/rf_environment.py` with `polarization_loss_db`.
- `links.py` hop + `HopResult` fields + `report.py`; jamming power;
  `esm.py`; back lobe in `patterns.py`, `links.py`, `_gain_toward`.
- Create `tests/check_rf_environment.py` (polarization part); extend
  `check_detailed_rf.py`.

### Task 5: Part 1 pages
- Create `fgcore/gui/widgets/rf_widgets.py` (PolarizationBox,
  GainsLossesTable); radar Mode Waveform group + Transmitter/Receiver
  additions; transmitter Signal; receiver Link; antenna back lobe.
- Create `tests/check_detailed_rf_ui.py` (Part 1 pages).

## Part 2

### Task 6: rain and clutter maths + wiring
- `rf_environment.py`: `RfEnvironment`, rain (P.838-3), path fraction,
  clutter (sigma0, cell area, C/S); radar_detects / links / jamming take
  `env`; clutter in the radar SINR.
- Scenario schema 8 + `meta["rf_environment"]`; MainWindow passes env.
- Extend `check_rf_environment.py`, `check_detailed_rf.py`.

### Task 7: Part 2 pages + docs
- Radar Clutter page; Scenario Properties > RF Environment page;
  extend `check_detailed_rf_ui.py`.
- `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`.
