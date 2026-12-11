# Comm Links C3a (Transmitter and Receiver objects, link budgets, BER, relays) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add two new attachment types, Transmitter and Receiver. Every Receiver gets a link budget each LOS tick: Eb/N0, BER, margin and Up/Marginal/Down status, through any chain of bent-pipe or regenerative relays. Results show in the results table, as coloured map lines and in a Link Budget window, and every existing number stays unchanged.

**Architecture:**
- **Data model:** `fgcore/attachments/model.py` gains `TransmitterSettings`, `ReceiverSettings`, the `TRANSMITTER` and `RECEIVER` attachment types, their validators, and `antenna_settings_holder`. `resolve_antenna` now works for any attachment with antenna settings. Storage reuses the `attachments` table, scenario files (version 4) and library files unchanged.
- **Physics:** a new plain-Python package, `fgcore/comms/`:
  - `modulation.py`: BER formulas, required Eb/N0 and signal bandwidth.
  - `link_budget.py`: noise temperature, G/T, C/N0, status, relay combining, band overlap.
  - `links.py`: `evaluate_links`, one tick's pairing, hops, relays and map lines.
  - `report.py`: the Link Budget text.
- **MainWindow:** after radars and sensors in the 1 Hz LOS tick, MainWindow calls `evaluate_links` with a line-of-sight callback and keeps the resulting `LinkTick`. It pushes the tick to:
  - the results table (new columns);
  - the map (`CommLinkLine`s);
  - open Receiver Properties Performance pages;
  - open Link Budget windows.
- **Widgets:**
  - A new `comm_forms.py` (forms plus the Performance panel).
  - Properties windows in `attachment_property_pages.py`.
  - A new `link_budget_window.py`.
  - Insert Object, Object Browser and Attachments-page entries, and two icons.

**Tech Stack:** Python 3.14 (`python` on PATH), PySide6 6.11, SQLite (`flightgear_logs.sqlite3`). No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md`. This plan covers C3a only: spec sections 1 to 3, and the C3a parts of sections 6 and 7. C3b (jammers, interference, ESM) gets its own plan after C3a merges. Executors read the spec.

## Global Constraints

- **Existing numbers must not change.** With no Transmitter or Receiver attached, every Detection %, Signal (dBm), SUT RWR, Emitter RWR, EOIR, SUT detects, Gain to target and Painted value is identical to master `6d001152`. Task 1 captures a baseline **before any code change**. Tasks 2, 5 and 11 compare against it.
- **Offline and our own work.** Formulas come from Sklar, Proakis, Pozar and ITU-R P.525 (spec "Hard constraints"). Never copy STK code, help text or data.
- **No new dependencies.** `math.erfc` gives Q(x). Never import SciPy or NumPy in `fgcore/comms/`.
- **Never run a recursive `grep -r` over `fgcore/`**: it holds about 300,000 tracked map-tile files. Use `git grep -n "pattern" -- "*.py"` or name folders.
- **Tests follow the project convention:**
  - A throwaway `verify_<name>.py` is copied into the **worktree root** and run there with `python verify_<name>.py`. It uses plain `assert`s and prints `ALL_CHECKS_PASSED` last.
  - Delete it from the worktree after it passes; never commit it. No pytest.
  - Keep its copy in the scratchpad `C:\Users\drrad\AppData\Local\Temp\claude\374ed535d24479d6\e5077fcb-6281-46b0-83c4-226377face5e\scratchpad\`, called `SCRATCH` below. In bash, `SCRATCH="/c/Users/drrad/AppData/Local/Temp/claude/374ed535d24479d6/e5077fcb-6281-46b0-83c4-226377face5e/scratchpad"`.
  - Known harmless quirks after the `ALL_CHECKS_PASSED` line: exit code 127, or a 0xC0000409 Qt teardown crash. Both happen on master too.
  - The one exception is the in-repo test `tests/check_comms_physics.py` (spec section 6). It **is** committed, and it prints `COMMS_PHYSICS_OK`.
- **MainWindow verify scripts:**
  - Every one passes `db_path=<a temp file>`, patches `QMessageBox` (`information`, `warning`, `critical`, `question`) and never calls a real `QDialog.exec()`.
  - None ever launches FlightGear or opens the real `flightgear_logs.sqlite3`.
  - Use the boilerplate in Task 5.
- **Comments and docstrings** explain **what the code does and how**, in full sentences, matching the surrounding code. Never write minimal why-only comments.
- **Staging rules:**
  - Never stage `.claude/settings.json`, `certification.rar`, `.claude/worktrees/`, `graphify-out/cache/` or `fgcore/launcher/flightgear_launcher.py`.
  - Stage by explicit path, never `git add -A` or `git add .`.
- Commit messages end with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Theme:** dark theme only, styled by `fgcore/gui/theme.qss`. No `setStyleSheet(` in new widget code. Field validation uses `fgcore/gui/widgets/field_errors.py` (a red border plus a message under the field), never a popup.
- **Windows:** nothing may overlap the embedded FlightGear view. The Properties and Link Budget windows are separate top-level windows.
- **Scenario files:** versions 1, 2 and 3 must keep loading. New saves write `schema_version` 4.
- **Worktree:** `d:\Project jaitra\FlightGear Saves\Flight Core V2\.claude\worktrees\comm-links-c3a`, on branch `feature/comm-links-c3a`, cut from `master` (`6d001152` or later). All work and commits happen there.

## Rulings made while writing this plan

1. **Transmitter and Receiver settings live in `fgcore/attachments/model.py`**, next to Radar/Sensor/Antenna, not in `fgcore/comms/`. `links.py` imports the model, so settings in `comms` would make an import cycle. `model.py` imports only `MODULATIONS` from `fgcore.comms.modulation`, which imports nothing from FlightCore.
2. **`link_from` in scenario files uses the existing `save_id` remap** instead of the spec's `"emitter:<index>"` form (spec 1.4). Since C1, every platform entry carries its database id as `"save_id"`, and `_remap_sensor_targets` already turns `"marker:<old id>"` into `"marker:<new id>"` after a load. `link_from` owners go through the same map. An owner id the file didn't contain becomes `"marker:0"`; database ids start at 1, so it never resolves and the receiver shows "no transmitter" (spec 1.4: never re-target silently). *Cost if wrong:* a hand-written scenario file has to use `"marker:<save_id>"`, not an index.
3. **A dangling comm `antenna_link`** (no Antenna of that name on the owner) evaluates as an isotropic 0 dBi antenna for that hop. Like C2's radars, scenario load embeds `comm_antenna()` in its place and says so in the status bar.
4. **Comm links are evaluated only while the SUT has telemetry.** The existing tick computes every platform's end state inside the "SUT has a position" block, and the spec's lifecycle clears results on disconnect. *Cost if wrong:* platform-to-platform links read "--" until FlightGear sends its first position.
5. **The SUT gets a top-level results-table row** ("SUT"), shown only while the SUT has a Transmitter or Receiver. Its child rows are those attachments. The SUT's radars and sensors still don't get rows; that is unchanged from C2.
6. **Transmitter and Receiver names are unique per owner and type**, checked on rename only, like C2's antenna names. `link_from` and `relay_of` name them.
7. **Auto band** (spec 2.8) compares the receiver's centre frequency with each transmitter's own frequency and its own modulation-and-rate bandwidth, including a bent-pipe relay's. This is what `links.py` does.
8. **`show_comm_links` is a stored setting**, default on (spec 3.4: "remembered in settings"). The older coverage toggle is not stored, and that is unchanged.
9. **`CommAntennaEditor` is a new class.** `RadarForm`'s embedded/linked editor is not refactored to share it, which keeps radar code (and its numbers) untouched.
10. **Error isolation:** a receiver whose values the maths can't take is Down with reason "invalid values", is logged once, and leaves every other link computed (spec 2.10).
11. **Older verify scripts that index results-table columns or expect schema version 3** get test-side updates of their SCRATCH copies only (spec section 6). The new columns are appended at the end, so existing column indexes don't move.
12. **An embedded comm antenna stores `frequency_mhz` as None**, like `comm_antenna()`. It is always evaluated at its transmitter's or receiver's own frequency.
13. **Spec 3.2's "Transmitter Properties > Antenna (Complex only)"** keeps the page visible for both models. On a Simple model the page shows a note ("Used by the Complex model only"), so switching models never hides the stored antenna.
14. **The C3b-only fields** (spec 1.2/1.3 rows marked "(C3b)": `jammer_technique`, `jammer_bandwidth_mhz`, `sensitivity_dbm`, `esm_min_mhz`, `esm_max_mhz`, `gain_dbi`) **are not added in C3a.** `_comm_from_dict` ignores unknown keys and gives missing keys their defaults, so C3b adds them with defaults and scenario version 4 stays as spec 1.6 says. *Cost if wrong:* a C3a build opening a C3b file drops those fields, which C3a can't use anyway.

## File Structure

**Create**

| File | Responsibility |
|---|---|
| `fgcore/comms/__init__.py` | Package marker (one-line docstring) |
| `fgcore/comms/modulation.py` | `MODULATIONS`, `ber`, `ber_uncoded`, `required_ebno_db`, `signal_bandwidth_hz`, `q_function` |
| `fgcore/comms/link_budget.py` | `system_temperature_k`, `g_over_t_dbk`, `cn0_dbhz`, `ebno_from_cn0_db`, `cn_from_cn0_db`, `link_status`, `combine_bent_pipe_cn0_db`, `combine_regenerative_ber`, `band_overlap_mhz`, `range_at_zero_margin_km`, status constants |
| `fgcore/comms/links.py` | `evaluate_links` → `LinkTick` (`LinkResult`, `HopResult`, `LinkLine`), `owner_key`/`owner_ref`, reason and transmitter-status constants |
| `fgcore/comms/report.py` | `link_budget_text`, `format_ber`, `status_text` |
| `tests/check_comms_physics.py` | In-repo pure-physics test (`COMMS_PHYSICS_OK`) |
| `fgcore/gui/widgets/comm_forms.py` | `CommAntennaEditor`, `TransmitterForm`, `ReceiverForm`, `ReceiverPerformancePanel`, `link_choice_data`, `TARGET_BERS` |
| `fgcore/gui/widgets/link_budget_window.py` | `LinkBudgetWindow` (top-level, monospace text, Copy) |
| `fgcore/gui/icons/transmitter.svg`, `fgcore/gui/icons/receiver.svg` | Browser and menu icons |
| `docs/superpowers/plans/2026-12-12-comm-links-c3a-live-checklist.md` | Live checks for the user |
| `certification/code_walkthrough/comms_modulation.md`, `certification/code_walkthrough/comms_link_budget.md` | CEMILAC walkthroughs |

**Modify**

| File | Change |
|---|---|
| `fgcore/attachments/model.py` | New types, settings, constants, validators, dict round trip, `antenna_settings_holder`, generalised `resolve_antenna` |
| `fgcore/mapping/scenario.py` | `SCHEMA_VERSION = 4`, `SUPPORTED_SCHEMA_VERSIONS = (1, 2, 3, 4)` |
| `fgcore/gui/main_window.py` | Storage and reference rules, tick integration, map lines, View toggle, Properties builders, Link Budget windows, lifecycle clears |
| `fgcore/gui/widgets/map_view.py` | `CommLinkLine`, `set_comm_links`, `set_show_comm_links`, `_paint_comm_links` |
| `fgcore/settings_store.py` | `get_show_comm_links` / `set_show_comm_links` |
| `fgcore/gui/widgets/emitters_panel.py` | Four new columns, the SUT row, comm child rows, `link_budget_requested`, context menu |
| `fgcore/gui/widgets/attachment_property_pages.py` | `AttachmentBinding` for TX/RX, `build_transmitter_properties_window`, `build_receiver_properties_window`, Attachments-page buttons |
| `fgcore/gui/widgets/insert_object_dialog.py` | `_ATTACHED_TYPES` gains Transmitter and Receiver |
| `fgcore/gui/widgets/object_browser_panel.py` | Insert Transmitter/Receiver, toggle text, linked-antenna row text for TX/RX |
| `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`, `certification/code_walkthrough/INDEX.md` | Docs |

---

### Task 1: Baseline capture, then the comm physics package

**Files:**
- Create: `fgcore/comms/__init__.py`, `fgcore/comms/modulation.py`, `fgcore/comms/link_budget.py`
- Test (committed): `tests/check_comms_physics.py`

**Interfaces:**
- Consumes: nothing from FlightCore (stdlib `math` only).
- Produces:
  - `fgcore.comms.modulation`: `MODULATIONS` (tuple of names), `BITS_PER_SYMBOL`, `ROLLOFF = 0.35`, `q_function(x)`, `ber_uncoded(modulation, ebno_db) -> float`, `ber(modulation, ebno_db, coding_gain_db=0.0) -> float`, `required_ebno_db(modulation, target_ber, coding_gain_db=0.0) -> float`, `signal_bandwidth_hz(modulation, data_rate_bps) -> float`.
  - `fgcore.comms.link_budget`:
    - constants: `BOLTZMANN_DBM_PER_K_HZ = -198.6`, `T0_K = 290.0`, `STATUS_UP = "Up"`, `STATUS_MARGINAL = "Marginal"`, `STATUS_DOWN = "Down"`;
    - noise and budget: `system_temperature_k(antenna_temp_k, line_loss_db, noise_figure_db)`, `g_over_t_dbk(gain_dbi, system_temp_k)`, `cn0_dbhz(eirp_dbm, path_loss_db, gt_dbk)`, `ebno_from_cn0_db(cn0_dbhz, data_rate_bps)`, `cn_from_cn0_db(cn0_dbhz, bandwidth_hz)`, `link_status(margin_db, marginal_below_db)`;
    - relays: `combine_bent_pipe_cn0_db(list)`, `combine_regenerative_ber(list)`;
    - band and range: `band_overlap_mhz(centre1, width1, centre2, width2)`, `range_at_zero_margin_km(range_km, margin_db)`.

- [ ] **Step 1: Capture the regression baseline (before ANY code change)**

From the worktree root, in bash:

```bash
SCRATCH="/c/Users/drrad/AppData/Local/Temp/claude/374ed535d24479d6/e5077fcb-6281-46b0-83c4-226377face5e/scratchpad"
cp "$SCRATCH/capture_baseline_c1.py" .
python capture_baseline_c1.py "$SCRATCH/c3_baseline.json"
rm capture_baseline_c1.py
```

Expected: JSON printed, then `ALL_CHECKS_PASSED`; `$SCRATCH/c3_baseline.json` exists. Every later regression check in this plan is:

```bash
cp "$SCRATCH/capture_baseline_c1.py" . && python capture_baseline_c1.py "$SCRATCH/c3_after.json"; rm -f capture_baseline_c1.py
python -c "import json,sys; a=json.load(open(sys.argv[1])); b=json.load(open(sys.argv[2])); assert a==b, 'NUMBERS CHANGED'; print('REGRESSION_OK')" "$SCRATCH/c3_baseline.json" "$SCRATCH/c3_after.json"
```

- [ ] **Step 2: Write the failing in-repo test**

Create `tests/check_comms_physics.py` (the `tests/` folder is new):

```python
"""Self-check of the communication-link physics in fgcore/comms (STK
parity sub-project C3): BER and required Eb/N0 against the textbook
table, noise temperature, the default link budget, relay chaining and
band overlap. Run from the repository root:

    python tests/check_comms_physics.py

It prints COMMS_PHYSICS_OK when every check passes and stops at the
first failing assert otherwise. Plain asserts, no test framework."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.comms.link_budget import (  # noqa: E402
    STATUS_DOWN, STATUS_MARGINAL, STATUS_UP, band_overlap_mhz, cn0_dbhz, combine_bent_pipe_cn0_db,
    combine_regenerative_ber, ebno_from_cn0_db, g_over_t_dbk, link_status, range_at_zero_margin_km,
    system_temperature_k,
)
from fgcore.comms.modulation import MODULATIONS, ber, ber_uncoded, required_ebno_db, signal_bandwidth_hz  # noqa: E402
from fgcore.los.detection import free_space_path_loss_db  # noqa: E402

# Required uncoded Eb/N0 (dB) at BER 1e-6 and 1e-5: spec section 2.6.
TABLE = {
    "BPSK": (10.53, 9.59), "QPSK": (10.53, 9.59), "OQPSK": (10.53, 9.59), "MSK": (10.53, 9.59),
    "8PSK": (13.95, 12.97), "16PSK": (18.44, 17.44), "DPSK": (11.18, 10.34), "FSK": (14.19, 13.35),
    "16QAM": (14.40, 13.43), "64QAM": (18.78, 17.79), "256QAM": (23.51, 22.50),
}
assert set(TABLE) == set(MODULATIONS)
for name, (at_1e6, at_1e5) in TABLE.items():
    assert abs(required_ebno_db(name, 1e-6) - at_1e6) <= 0.02, (name, required_ebno_db(name, 1e-6))
    assert abs(required_ebno_db(name, 1e-5) - at_1e5) <= 0.02, (name, required_ebno_db(name, 1e-5))
    # BER falls as Eb/N0 rises, and never exceeds a coin toss.
    values = [ber_uncoded(name, x / 2.0) for x in range(-20, 61)]
    assert all(a >= b for a, b in zip(values, values[1:])), name
    assert max(values) <= 0.5
    # Coding gain shifts the curve and the requirement by exactly its value.
    assert abs(required_ebno_db(name, 1e-6, 5.0) - (required_ebno_db(name, 1e-6) - 5.0)) < 1e-12
    assert ber(name, 7.0, 3.0) == ber_uncoded(name, 10.0)

# Automatic signal bandwidth.
assert abs(signal_bandwidth_hz("QPSK", 1e6) - 0.675e6) < 1e-6
assert signal_bandwidth_hz("MSK", 1e6) == 1.5e6
assert signal_bandwidth_hz("FSK", 1e6) == 2e6

# System temperature: NF 3 dB with no line loss and a 290 K antenna is
# about 580 K; a 2 dB line adds T0 (L - 1) and scales the receiver term by L.
t_3db = system_temperature_k(290.0, 0.0, 3.0)
assert abs(t_3db - (290.0 + 290.0 * (10 ** 0.3 - 1.0))) < 1e-9 and abs(t_3db - 578.6) < 0.1
loss = 10 ** 0.2
expected = 290.0 + 290.0 * (loss - 1.0) + loss * 290.0 * (10 ** 0.3 - 1.0)
assert abs(system_temperature_k(290.0, 2.0, 3.0) - expected) < 1e-9
assert abs(g_over_t_dbk(0.0, 580.0) - (-27.63)) < 0.01

# The default pair at 100 km (spec 3.1): EIRP 50 dBm, G/T -28 dB/K, 1000 MHz, 1 Mbit/s QPSK.
fspl = free_space_path_loss_db(100.0, 1000.0)
assert abs(fspl - 132.44) < 0.01
cn0 = cn0_dbhz(50.0, fspl, -28.0)
assert abs(cn0 - 88.16) < 0.01
ebno = ebno_from_cn0_db(cn0, 1e6)
margin = ebno - required_ebno_db("QPSK", 1e-6)
assert abs(margin - 17.63) < 0.02
assert link_status(margin, 3.0) == STATUS_UP
assert link_status(2.0, 3.0) == STATUS_MARGINAL and link_status(0.0, 3.0) == STATUS_MARGINAL
assert link_status(-0.1, 3.0) == STATUS_DOWN
# 0 dB margin is reached 10^(margin/20) times further out.
assert abs(range_at_zero_margin_km(100.0, 20.0) - 1000.0) < 1e-9

# Relays: two equal bent-pipe hops lose 3.01 dB; regenerative BERs fold.
assert abs(combine_bent_pipe_cn0_db([80.0, 80.0]) - (80.0 - 10 * math.log10(2))) < 1e-9
assert abs(combine_bent_pipe_cn0_db([80.0]) - 80.0) < 1e-9
assert abs(combine_regenerative_ber([1e-6, 1e-6]) - (2e-6 - 2e-12)) < 1e-18
assert combine_regenerative_ber([0.5, 0.5]) == 0.5

# Band overlap: full, partial, none, touching edges.
assert band_overlap_mhz(1000.0, 10.0, 1000.0, 2.0) == 2.0
assert abs(band_overlap_mhz(1000.0, 10.0, 1006.0, 4.0) - 1.0) < 1e-9
assert band_overlap_mhz(1000.0, 2.0, 1100.0, 2.0) == 0.0
assert band_overlap_mhz(1000.0, 2.0, 1002.0, 2.0) == 0.0

print("COMMS_PHYSICS_OK")
```

- [ ] **Step 3: Run it to see it fail**

Run: `python tests/check_comms_physics.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.comms'`.

- [ ] **Step 4: Write the package**

`fgcore/comms/__init__.py`:

```python
"""Communication links: modulation and BER, link budgets and relay chains (STK parity sub-project C3)."""
```

`fgcore/comms/modulation.py`:

```python
"""Digital modulation: bit error rate (BER) against Eb/N0, the Eb/N0 a
target BER needs, and the bandwidth a signal occupies. See
docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md,
sections 2.5 to 2.7.

Every BER formula is the standard AWGN result with Gray coding (Sklar,
Digital Communications; Proakis, Digital Communications): coherent
BPSK, QPSK, OQPSK and MSK share Q(sqrt(2 Eb/N0)); M-PSK and square
M-QAM use the usual nearest-neighbour approximations; DPSK and
non-coherent binary FSK have exact exponential forms. Q(x) comes from
math.erfc, so there is no SciPy dependency. Plain Python, no Qt."""

import math

MODULATIONS = (
    "BPSK", "QPSK", "OQPSK", "8PSK", "16PSK", "MSK", "DPSK", "FSK", "16QAM", "64QAM", "256QAM",
)
# Bits carried by one symbol (log2 of the constellation size M).
BITS_PER_SYMBOL = {
    "BPSK": 1, "QPSK": 2, "OQPSK": 2, "8PSK": 3, "16PSK": 4, "MSK": 1, "DPSK": 1, "FSK": 1,
    "16QAM": 4, "64QAM": 6, "256QAM": 8,
}
# Raised-cosine roll-off used for the automatic bandwidth of the PSK,
# OQPSK, DPSK and QAM signals: bandwidth = symbol rate x (1 + ROLLOFF).
ROLLOFF = 0.35
# The required-Eb/N0 search interval in dB and its number of halvings:
# 80 halvings of a 70 dB interval leave an error far below 1e-15 dB.
_SEARCH_LOW_DB = -10.0
_SEARCH_HIGH_DB = 60.0
_SEARCH_STEPS = 80


def q_function(x: float) -> float:
    """The Gaussian tail probability Q(x) = 0.5 * erfc(x / sqrt(2))."""
    return 0.5 * math.erfc(x / math.sqrt(2.0))


def ber_uncoded(modulation: str, ebno_db: float) -> float:
    """Bit error rate of an uncoded signal at ebno_db (Eb/N0 in dB).
    gamma is the linear Eb/N0 and k the bits per symbol:
    BPSK/QPSK/OQPSK/MSK  Q(sqrt(2 gamma));
    8PSK/16PSK           (2/k) Q(sqrt(2 k gamma) sin(pi/M));
    DPSK                 0.5 exp(-gamma);
    FSK (non-coherent)   0.5 exp(-gamma/2);
    16/64/256QAM         (4/k)(1 - 1/sqrt(M)) Q(sqrt(3 k gamma / (M - 1))).
    The result is clamped to 0.5 (a coin toss), which the approximate
    M-PSK and M-QAM forms can exceed at very low Eb/N0. Raises KeyError
    for an unknown modulation name."""
    k = BITS_PER_SYMBOL[modulation]
    gamma = 10.0 ** (ebno_db / 10.0)
    if modulation in ("BPSK", "QPSK", "OQPSK", "MSK"):
        ber = q_function(math.sqrt(2.0 * gamma))
    elif modulation in ("8PSK", "16PSK"):
        m = 2 ** k
        ber = (2.0 / k) * q_function(math.sqrt(2.0 * k * gamma) * math.sin(math.pi / m))
    elif modulation == "DPSK":
        ber = 0.5 * math.exp(-gamma)
    elif modulation == "FSK":
        ber = 0.5 * math.exp(-gamma / 2.0)
    else:
        m = 2 ** k
        ber = (4.0 / k) * (1.0 - 1.0 / math.sqrt(m)) * q_function(math.sqrt(3.0 * k * gamma / (m - 1)))
    return min(ber, 0.5)


def ber(modulation: str, ebno_db: float, coding_gain_db: float = 0.0) -> float:
    """Bit error rate with forward error correction modelled as a flat
    coding gain: the uncoded curve evaluated at ebno_db + coding_gain_db.
    ponytail: a flat shift of the uncoded curve; a real coded curve is
    steeper. Replace with tabulated curves per named code if that matters."""
    return ber_uncoded(modulation, ebno_db + coding_gain_db)


def required_ebno_db(modulation: str, target_ber: float, coding_gain_db: float = 0.0) -> float:
    """The Eb/N0 (dB) at which the link just reaches target_ber: the
    uncoded curve is inverted by bisection over -10..60 dB (BER falls
    monotonically as Eb/N0 rises), then the coding gain is subtracted.
    A target the curve never reaches in that interval returns the
    interval's end (60 dB, or -10 dB for a target above every BER)."""
    low, high = _SEARCH_LOW_DB, _SEARCH_HIGH_DB
    for _ in range(_SEARCH_STEPS):
        middle = (low + high) / 2.0
        if ber_uncoded(modulation, middle) > target_ber:
            low = middle
        else:
            high = middle
    return high - coding_gain_db


def signal_bandwidth_hz(modulation: str, data_rate_bps: float) -> float:
    """The bandwidth a signal occupies, used as the receiver's noise
    bandwidth when its bandwidth is automatic: MSK 1.5 x data rate,
    non-coherent FSK 2 x data rate, every other modulation its symbol
    rate (data rate / bits per symbol) x (1 + ROLLOFF).
    ponytail: textbook rules of thumb, not a filter design; only C/N
    reads this (Eb/N0, BER and margin do not)."""
    if modulation == "MSK":
        return 1.5 * data_rate_bps
    if modulation == "FSK":
        return 2.0 * data_rate_bps
    return data_rate_bps / BITS_PER_SYMBOL[modulation] * (1.0 + ROLLOFF)
```

`fgcore/comms/link_budget.py`:

```python
"""Communication link budget arithmetic: receiver noise temperature and
G/T, C/N0, Eb/N0, C/N, link status, relay chaining and frequency-band
overlap. See docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md,
sections 2.3 to 2.9.

Powers are in dBm, so Boltzmann's constant is -198.6 dBm/K/Hz
(-228.6 dBW/K/Hz + 30). The noise temperature of a lossy line ahead of
a receiver follows Pozar, Microwave Engineering (cascade formula); the
budget follows Sklar, Digital Communications. Plain Python, no Qt."""

import math

BOLTZMANN_DBM_PER_K_HZ = -198.6
T0_K = 290.0

STATUS_UP = "Up"
STATUS_MARGINAL = "Marginal"
STATUS_DOWN = "Down"


def system_temperature_k(antenna_temp_k: float, line_loss_db: float, noise_figure_db: float) -> float:
    """System noise temperature referred to the antenna terminal, for an
    antenna (temperature T_a) feeding a lossy line (loss L) and then a
    receiver (noise figure F): T_sys = T_a + T0 (L - 1) + L T0 (F - 1),
    with L and F as linear ratios and T0 = 290 K. The line loss is
    counted here, in the noise, and must not also be subtracted from the
    signal."""
    loss = 10.0 ** (line_loss_db / 10.0)
    figure = 10.0 ** (noise_figure_db / 10.0)
    return antenna_temp_k + T0_K * (loss - 1.0) + loss * T0_K * (figure - 1.0)


def g_over_t_dbk(gain_dbi: float, system_temp_k: float) -> float:
    """Receiver figure of merit G/T in dB/K: gain in dBi minus
    10 log10 of the system temperature in kelvin."""
    return gain_dbi - 10.0 * math.log10(system_temp_k)


def cn0_dbhz(eirp_dbm: float, path_loss_db: float, gt_dbk: float) -> float:
    """Carrier-to-noise-density ratio C/N0 in dB-Hz:
    EIRP - path loss + G/T - k, with k = -198.6 dBm/K/Hz."""
    return eirp_dbm - path_loss_db + gt_dbk - BOLTZMANN_DBM_PER_K_HZ


def ebno_from_cn0_db(cn0_db: float, data_rate_bps: float) -> float:
    """Eb/N0 in dB: C/N0 minus 10 log10 of the data rate in bit/s."""
    return cn0_db - 10.0 * math.log10(data_rate_bps)


def cn_from_cn0_db(cn0_db: float, bandwidth_hz: float) -> float:
    """C/N in dB: C/N0 minus 10 log10 of the noise bandwidth in Hz."""
    return cn0_db - 10.0 * math.log10(bandwidth_hz)


def link_status(margin_db: float, marginal_below_db: float) -> str:
    """Up when the margin is at least marginal_below_db, Marginal when it
    is 0 or more but below that, Down when it is negative."""
    if margin_db >= marginal_below_db:
        return STATUS_UP
    if margin_db >= 0.0:
        return STATUS_MARGINAL
    return STATUS_DOWN


def combine_bent_pipe_cn0_db(cn0_values_db: list[float]) -> float:
    """End-to-end C/N0 of hops chained through bent-pipe (amplify and
    forward) relays: each hop's noise adds, so the linear inverses add,
    1 / (C/N0)_end = sum of 1 / (C/N0)_hop. Two equal hops lose 3.01 dB."""
    inverse_sum = sum(10.0 ** (-value / 10.0) for value in cn0_values_db)
    return -10.0 * math.log10(inverse_sum)


def combine_regenerative_ber(bers: list[float]) -> float:
    """End-to-end BER of segments joined by regenerative (decode and
    forward) relays: a bit arrives wrong when an odd number of segments
    flip it, so the segments fold pairwise as p = p1 (1 - p2) + p2 (1 - p1)."""
    total = 0.0
    for value in bers:
        total = total * (1.0 - value) + value * (1.0 - total)
    return total


def band_overlap_mhz(centre1_mhz: float, width1_mhz: float, centre2_mhz: float, width2_mhz: float) -> float:
    """Width in MHz of the overlap of two bands given as centre and full
    width; 0 when they do not overlap or only touch at an edge."""
    low = max(centre1_mhz - width1_mhz / 2.0, centre2_mhz - width2_mhz / 2.0)
    high = min(centre1_mhz + width1_mhz / 2.0, centre2_mhz + width2_mhz / 2.0)
    return max(0.0, high - low)


def range_at_zero_margin_km(range_km: float, margin_db: float) -> float:
    """The free-space range at which a link with margin_db at range_km
    would have exactly 0 dB margin: path loss grows 20 dB per decade of
    range, so the range scales by 10^(margin / 20)."""
    return range_km * 10.0 ** (margin_db / 20.0)
```

- [ ] **Step 5: Run the test**

Run: `python tests/check_comms_physics.py`
Expected: `COMMS_PHYSICS_OK`.

- [ ] **Step 6: Commit**

```bash
git add fgcore/comms/__init__.py fgcore/comms/modulation.py fgcore/comms/link_budget.py tests/check_comms_physics.py
git commit -m "feat(comms): modulation BER and link-budget physics with an in-repo check

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Transmitter and Receiver in the attachment data model

**Files:**
- Modify: `fgcore/attachments/model.py`, via the exact replacements in `SCRATCH\patch_model_c3t2.py`
- Test: `SCRATCH\verify_comm_model_c3t2.py`

**Interfaces:**
- Consumes: Task 1's `fgcore.comms.modulation.MODULATIONS`.
- Produces (all in `fgcore.attachments.model`):
  - `AttachmentType.TRANSMITTER` (`"transmitter"`) and `AttachmentType.RECEIVER` (`"receiver"`); `display_name` "Transmitter" / "Receiver".
  - `TransmitterSettings` and `ReceiverSettings` dataclasses (fields and defaults below), and `Attachment.transmitter` / `Attachment.receiver`.
  - Constants: `ROLE_COMM`, `COMM_SIMPLE`, `COMM_COMPLEX`, `RELAY_BENT_PIPE`, `RELAY_REGENERATIVE`, `NOISE_NF`, `NOISE_TSYS`, `BANDWIDTH_AUTO`, `BANDWIDTH_MANUAL`, `TRANSMITTER_FIELD_RANGES`, `RECEIVER_FIELD_RANGES`.
  - Functions:
    - `comm_antenna() -> AntennaSettings` (isotropic);
    - `transmitter_field_errors(settings) -> dict[str, str]`, `receiver_field_errors(settings) -> dict[str, str]`, `link_from_errors(link_from) -> str | None`;
    - `antenna_settings_holder(attachment)` (the RadarSettings / TransmitterSettings / ReceiverSettings holding `antenna` and `antenna_link`, or None);
    - `resolve_antenna(attachment, owner_attachments)`, which now works for radars, transmitters and receivers.
  - `attachment_to_dict`, `attachment_from_dict`, `validate_attachment_dict` and `default_attachment` handle both new types. Validation messages read `<prefix>.transmitter.<key>: ...` and `<prefix>.receiver.<key>: ...`.

Field reference (spec 1.2 and 1.3):
- **`TransmitterSettings`:**
  - `role="comm"`, `model="simple"`;
  - `frequency_mhz=1000.0`, `eirp_dbm=50.0`, `power_dbm=40.0`, `line_loss_db=1.0`;
  - `data_rate_kbps=1000.0`, `modulation="QPSK"`, `coding_gain_db=0.0`;
  - `relay_of=None` (a RECEIVER name on the same owner), `relay_mode="bent_pipe"`;
  - `antenna=comm_antenna()`, `antenna_link=None`.
- **`ReceiverSettings`:**
  - `role="comm"`, `model="simple"`, `gt_dbk=-28.0`;
  - `noise_mode="nf"`, `noise_figure_db=3.0`, `antenna_temp_k=290.0`, `tsys_k=580.0`, `line_loss_db=0.0`;
  - `link_from=None` (Auto) or `{"owner": "sut" | "marker:<id>", "name": <transmitter name>}`;
  - `frequency_mhz=1000.0`, `bandwidth_mode="auto"`, `bandwidth_mhz=1.0`;
  - `target_ber=1e-6`, `marginal_below_db=3.0`;
  - `antenna=comm_antenna()`, `antenna_link=None`.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_comm_model_c3t2.py`:

```python
"""C3a Task 2: Transmitter and Receiver in the attachment data model."""
from fgcore.attachments.model import (
    MODEL_ISOTROPIC, AntennaSettings, Attachment, AttachmentType, ReceiverSettings, TransmitterSettings,
    attachment_from_dict, attachment_to_dict, default_attachment, next_attachment_name, receiver_field_errors,
    resolve_antenna, transmitter_field_errors, validate_attachment_dict,
)

# Types and names.
assert AttachmentType("transmitter") is AttachmentType.TRANSMITTER
assert AttachmentType.RECEIVER.display_name == "Receiver"
assert next_attachment_name(AttachmentType.TRANSMITTER, ["Transmitter 1"]) == "Transmitter 2"

# Insert Default (spec 3.1): Simple, 1000 MHz, EIRP 50 dBm, 1 Mbit/s QPSK; Simple G/T -28, Auto.
t = default_attachment(AttachmentType.TRANSMITTER, None, None, [])
r = default_attachment(AttachmentType.RECEIVER, None, None, ["Receiver 1"])
assert t.name == "Transmitter 1" and r.name == "Receiver 2"
s = t.transmitter
assert (s.role, s.model, s.frequency_mhz, s.eirp_dbm, s.data_rate_kbps, s.modulation) == (
    "comm", "simple", 1000.0, 50.0, 1000.0, "QPSK")
assert s.relay_of is None and s.antenna.model == MODEL_ISOTROPIC and s.antenna_link is None
q = r.receiver
assert (q.model, q.gt_dbk, q.link_from, q.bandwidth_mode, q.target_ber, q.marginal_below_db) == (
    "simple", -28.0, None, "auto", 1e-6, 3.0)

# Round trips through the dict form, with and without a named link and a linked antenna.
for attachment in (t, r):
    data = attachment_to_dict(attachment)
    assert validate_attachment_dict(data, "x") == [], validate_attachment_dict(data, "x")
    assert attachment_from_dict(data) == attachment
r.receiver.link_from = {"owner": "marker:5", "name": "Transmitter 1"}
data = attachment_to_dict(r)
back = attachment_from_dict(data)
assert back == r and back.receiver.link_from is not r.receiver.link_from
linked = attachment_to_dict(t)
linked["transmitter"]["antenna"] = None
linked["transmitter"]["antenna_link"] = "Antenna 1"
assert validate_attachment_dict(linked, "l") == []
back = attachment_from_dict(linked)
assert back.transmitter.antenna is None and back.transmitter.antenna_link == "Antenna 1"
# Missing optional keys take defaults (an older or hand-written file).
minimal = {"type": "receiver", "name": "R", "enabled": True, "receiver": {}}
assert validate_attachment_dict(minimal, "m") == []
assert attachment_from_dict(minimal).receiver == ReceiverSettings()

# Validation: types first, then ranges and keywords, with field names in the message.
bad = attachment_to_dict(t)
bad["transmitter"]["eirp_dbm"] = "a"
assert validate_attachment_dict(bad, "e") == ["e.transmitter: 'eirp_dbm' must be numeric"]
bad["transmitter"]["eirp_dbm"] = 500
bad["transmitter"]["modulation"] = "XX"
errors = validate_attachment_dict(bad, "e")
assert "e.transmitter.eirp_dbm: Must be between -50 and 150." in errors
assert "e.transmitter.modulation: Unknown modulation 'XX'." in errors
for key, value, field_name in (
    ("role", "jammer", "role"), ("model", "fancy", "model"), ("relay_mode", "x", "relay_mode"),
    ("relay_of", "", "relay_of"), ("data_rate_kbps", 0.0, "data_rate_kbps"),
):
    bad = attachment_to_dict(t)
    bad["transmitter"][key] = value
    assert any(e.startswith(f"e.transmitter.{field_name}:") for e in validate_attachment_dict(bad, "e")), key
for key, value, field_name in (
    ("role", "esm", "role"), ("noise_mode", "x", "noise_mode"), ("bandwidth_mode", "x", "bandwidth_mode"),
    ("target_ber", 0.5, "target_ber"), ("gt_dbk", 99.0, "gt_dbk"),
    ("link_from", {"owner": "bob", "name": "T"}, "link_from"), ("link_from", {"owner": "sut", "name": ""}, "link_from"),
):
    bad = attachment_to_dict(r)
    bad["receiver"][key] = value
    assert any(e.startswith(f"r.receiver.{field_name}:") for e in validate_attachment_dict(bad, "r")), (key, value)
bad = attachment_to_dict(r)
bad["receiver"]["link_from"] = "sut"
assert validate_attachment_dict(bad, "r") == ["r.receiver: 'link_from' must be an object or null"]
sector = attachment_to_dict(r)
sector["receiver"]["antenna"]["model"] = "sector"
assert validate_attachment_dict(sector, "s") == ["s.receiver.antenna: Sector antennas are for radars only."]
# In a dict an embedded antenna wins over a link (as for radars); the settings-level rule still says "not both".
both = attachment_to_dict(t)
both["transmitter"]["antenna_link"] = "Antenna 1"
assert attachment_from_dict(both).transmitter.antenna_link is None
assert "not both" in transmitter_field_errors(TransmitterSettings(antenna_link="Antenna 1"))["antenna"]
assert "not both" in receiver_field_errors(ReceiverSettings(antenna=None))["antenna"]
assert validate_attachment_dict({"type": "transmitter", "name": "T", "enabled": True}, "n") == [
    "n: missing 'transmitter' object"]

# resolve_antenna: embedded, linked, dangling.
assert resolve_antenna(t, []).model == MODEL_ISOTROPIC
dish = Attachment(AttachmentType.ANTENNA, "Antenna 1", antenna=AntennaSettings())
link_tx = Attachment(AttachmentType.TRANSMITTER, "T", transmitter=TransmitterSettings(antenna=None, antenna_link="Antenna 1"))
assert resolve_antenna(link_tx, [dish]) is dish.antenna
assert resolve_antenna(link_tx, []) is None

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `cp "$SCRATCH/verify_comm_model_c3t2.py" . && python verify_comm_model_c3t2.py`
Expected: `ImportError: cannot import name 'ReceiverSettings'`.

- [ ] **Step 3: Apply the model edits**

Save the script below as `SCRATCH\patch_model_c3t2.py` and run it from the worktree root with `python "$SCRATCH/patch_model_c3t2.py" .`. Each replacement's old text must occur exactly once. If one doesn't (master moved), the script writes nothing and names it. The new text inside the script is the code to write; read it as the implementation.

```python
"""Applies the C3a model.py edits to the draft tree (exact old -> new
replacements, each old string must occur exactly once). The same
snippets go verbatim into the plan's Task 1."""
import sys
from pathlib import Path

path = Path(sys.argv[1]) / "fgcore" / "attachments" / "model.py"
text = path.read_text(encoding="utf-8")

EDITS = []

# 1. Import the modulation names.
EDITS.append((
    "from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS\n",
    "from fgcore.comms.modulation import MODULATIONS\n"
    "from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS\n",
))

# 2. AttachmentType gains TRANSMITTER and RECEIVER.
EDITS.append((
    '''    ANTENNA = "antenna"

    @property
    def display_name(self) -> str:
        """The type's name in the GUI and the base of new names ("Radar 1")."""
        return {AttachmentType.RADAR: "Radar", AttachmentType.SENSOR: "Sensor",
                AttachmentType.ANTENNA: "Antenna"}[self]
''',
    '''    ANTENNA = "antenna"
    TRANSMITTER = "transmitter"
    RECEIVER = "receiver"

    @property
    def display_name(self) -> str:
        """The type's name in the GUI and the base of new names ("Radar 1")."""
        return {AttachmentType.RADAR: "Radar", AttachmentType.SENSOR: "Sensor",
                AttachmentType.ANTENNA: "Antenna", AttachmentType.TRANSMITTER: "Transmitter",
                AttachmentType.RECEIVER: "Receiver"}[self]
''',
))

# 3. Settings dataclasses, inserted before Attachment.
EDITS.append((
    '''@dataclass
class Attachment:
    """One attached Radar, Sensor or Antenna. radar is set exactly when
    type is RADAR, sensor exactly when SENSOR, antenna exactly when
    ANTENNA. An Antenna detects nothing itself; its enabled flag has no
    effect on detection. enabled: a radar is
    radiating (off = emission control: it neither detects nor is heard by
    any RWR), a sensor is active. owner_marker_id None = owned by the SUT.
    id and owner_marker_id come from the attachments table and are never
    written to a scenario or library dict."""
    type: AttachmentType
    name: str
    enabled: bool = True
    radar: RadarSettings | None = None
    sensor: SensorSettings | None = None
    antenna: AntennaSettings | None = None
    id: int | None = None
    owner_marker_id: int | None = None
''',
    '''def comm_antenna() -> AntennaSettings:
    """The embedded antenna a new Transmitter or Receiver carries: an
    isotropic (0 dBi, every direction) antenna. Only the Complex model
    reads it; Simple ignores it but keeps it, so switching models loses
    nothing."""
    return AntennaSettings(model=MODEL_ISOTROPIC)


@dataclass
class TransmitterSettings:
    """A communication transmitter (spec section 1.2). role: "comm" (C3b
    adds "jammer"). model: "simple" (eirp_dbm in every direction) or
    "complex" (power_dbm - line_loss_db + the antenna's gain toward the
    receiver). The signal is data_rate_kbps of modulation (a MODULATIONS
    name) with coding_gain_db of forward error correction. relay_of: the
    name of a RECEIVER on the same owner whose signal this transmitter
    re-sends (None = an ordinary transmitter), in relay_mode
    "bent_pipe" or "regenerative". Exactly one of antenna (embedded) and
    antenna_link (the name of an ANTENNA on the same owner) is set, as
    for a radar."""
    role: str = "comm"
    model: str = "simple"
    frequency_mhz: float = 1000.0
    eirp_dbm: float = 50.0
    power_dbm: float = 40.0
    line_loss_db: float = 1.0
    data_rate_kbps: float = 1000.0
    modulation: str = "QPSK"
    coding_gain_db: float = 0.0
    relay_of: str | None = None
    relay_mode: str = "bent_pipe"
    antenna: AntennaSettings | None = field(default_factory=comm_antenna)
    antenna_link: str | None = None


@dataclass
class ReceiverSettings:
    """A communication receiver (spec section 1.3). role: "comm" (C3b
    adds "esm"). model: "simple" (gt_dbk) or "complex" (the antenna's
    gain toward the transmitter and a system temperature from
    noise_mode "nf" - noise_figure_db, antenna_temp_k and line_loss_db -
    or "tsys" - tsys_k typed in, line_loss_db then taken off the gain).
    link_from: None for "Auto: strongest in band" (centred on
    frequency_mhz), or {"owner": "sut" | "marker:<id>", "name": <the
    transmitter's name>}. bandwidth_mode "auto" uses the linked signal's
    own bandwidth, "manual" uses bandwidth_mhz. target_ber sets the
    required Eb/N0; a margin below marginal_below_db reads Marginal.
    antenna / antenna_link as for a transmitter."""
    role: str = "comm"
    model: str = "simple"
    gt_dbk: float = -28.0
    noise_mode: str = "nf"
    noise_figure_db: float = 3.0
    antenna_temp_k: float = 290.0
    tsys_k: float = 580.0
    line_loss_db: float = 0.0
    link_from: dict | None = None
    frequency_mhz: float = 1000.0
    bandwidth_mode: str = "auto"
    bandwidth_mhz: float = 1.0
    target_ber: float = 1e-6
    marginal_below_db: float = 3.0
    antenna: AntennaSettings | None = field(default_factory=comm_antenna)
    antenna_link: str | None = None


@dataclass
class Attachment:
    """One attached Radar, Sensor, Antenna, Transmitter or Receiver. radar
    is set exactly when type is RADAR, sensor exactly when SENSOR, antenna
    exactly when ANTENNA, transmitter exactly when TRANSMITTER, receiver
    exactly when RECEIVER. An Antenna detects nothing itself; its enabled
    flag has no effect on detection. enabled: a radar is
    radiating (off = emission control: it neither detects nor is heard by
    any RWR), a sensor is active, a transmitter transmits, a receiver
    listens. owner_marker_id None = owned by the SUT.
    id and owner_marker_id come from the attachments table and are never
    written to a scenario or library dict."""
    type: AttachmentType
    name: str
    enabled: bool = True
    radar: RadarSettings | None = None
    sensor: SensorSettings | None = None
    antenna: AntennaSettings | None = None
    transmitter: TransmitterSettings | None = None
    receiver: ReceiverSettings | None = None
    id: int | None = None
    owner_marker_id: int | None = None
''',
))

# 4. Comm constants, after the antenna scan constants.
EDITS.append((
    '''SCAN_MODES = (SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK)
''',
    '''SCAN_MODES = (SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK)

# Transmitter and Receiver keywords (spec sections 1.2 and 1.3). C3b
# adds the "jammer" and "esm" roles.
ROLE_COMM = "comm"
COMM_SIMPLE = "simple"
COMM_COMPLEX = "complex"
RELAY_BENT_PIPE = "bent_pipe"
RELAY_REGENERATIVE = "regenerative"
NOISE_NF = "nf"
NOISE_TSYS = "tsys"
BANDWIDTH_AUTO = "auto"
BANDWIDTH_MANUAL = "manual"

# (minimum, maximum), inclusive, of every numeric Transmitter and
# Receiver field: transmitter_field_errors and receiver_field_errors
# reject anything outside, and the Properties forms take their spin box
# ranges from here, so a form, a scenario file and a library file face
# the same limits.
TRANSMITTER_FIELD_RANGES = {
    "frequency_mhz": (1.0, 100000.0),
    "eirp_dbm": (-50.0, 150.0),
    "power_dbm": (-50.0, 120.0),
    "line_loss_db": (0.0, 30.0),
    "data_rate_kbps": (0.001, 10000000.0),
    "coding_gain_db": (0.0, 15.0),
}
RECEIVER_FIELD_RANGES = {
    "gt_dbk": (-60.0, 40.0),
    "noise_figure_db": (0.0, 30.0),
    "antenna_temp_k": (1.0, 10000.0),
    "tsys_k": (1.0, 100000.0),
    "line_loss_db": (0.0, 30.0),
    "frequency_mhz": (1.0, 100000.0),
    "bandwidth_mhz": (0.001, 20000.0),
    "target_ber": (1e-12, 1e-2),
    "marginal_below_db": (0.0, 20.0),
}
''',
))

# 5. attachment_to_dict.
EDITS.append((
    '''    elif attachment.type is AttachmentType.ANTENNA:
        data["antenna"] = antenna_to_dict(attachment.antenna)
    else:
        data["sensor"] = dict(vars(attachment.sensor))
    return data
''',
    '''    elif attachment.type is AttachmentType.ANTENNA:
        data["antenna"] = antenna_to_dict(attachment.antenna)
    elif attachment.type in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER):
        key = attachment.type.value
        settings = attachment.transmitter if attachment.type is AttachmentType.TRANSMITTER else attachment.receiver
        data[key] = _comm_to_dict(settings)
    else:
        data["sensor"] = dict(vars(attachment.sensor))
    return data


def _comm_to_dict(settings) -> dict:
    """A TransmitterSettings or ReceiverSettings as plain JSON: every
    field, with the embedded antenna as its own dict (or None) and a
    receiver's link_from copied so the dict and the settings never share
    it."""
    data = dict(vars(settings))
    data["antenna"] = antenna_to_dict(settings.antenna) if settings.antenna is not None else None
    if "link_from" in data and data["link_from"] is not None:
        data["link_from"] = dict(data["link_from"])
    return data


def _comm_from_dict(cls, data: dict):
    """The inverse of _comm_to_dict for cls (TransmitterSettings or
    ReceiverSettings). Unknown keys are ignored and missing keys take the
    dataclass defaults; an "antenna" object becomes the embedded antenna,
    and a dict with a non-empty "antenna_link" and no antenna object
    links instead. Call validate_attachment_dict first."""
    known = cls.__dataclass_fields__
    values = {key: value for key, value in data.items() if key in known and key != "antenna"}
    if isinstance(values.get("link_from"), dict):
        values["link_from"] = dict(values["link_from"])
    antenna_data = data.get("antenna")
    if antenna_data is not None:
        values["antenna"] = antenna_from_dict(antenna_data)
        values["antenna_link"] = None
    elif data.get("antenna_link"):
        values["antenna"] = None
    return cls(**values)
''',
))

# 6. attachment_from_dict.
EDITS.append((
    '''    if kind is AttachmentType.ANTENNA:
        return Attachment(type=kind, name=data["name"], enabled=data["enabled"],
                          antenna=antenna_from_dict(data["antenna"]))
    known = SensorSettings.__dataclass_fields__
''',
    '''    if kind is AttachmentType.ANTENNA:
        return Attachment(type=kind, name=data["name"], enabled=data["enabled"],
                          antenna=antenna_from_dict(data["antenna"]))
    if kind is AttachmentType.TRANSMITTER:
        return Attachment(type=kind, name=data["name"], enabled=data["enabled"],
                          transmitter=_comm_from_dict(TransmitterSettings, data["transmitter"]))
    if kind is AttachmentType.RECEIVER:
        return Attachment(type=kind, name=data["name"], enabled=data["enabled"],
                          receiver=_comm_from_dict(ReceiverSettings, data["receiver"]))
    known = SensorSettings.__dataclass_fields__
''',
))

# 7. Field-error functions, before validate_attachment_dict.
EDITS.append((
    '''def validate_attachment_dict(data: object, prefix: str) -> list[str]:''',
    '''def _range_errors(settings, ranges: dict) -> dict[str, str]:
    """Field name -> message for every numeric field of settings outside
    its (minimum, maximum) in ranges, or not a finite number."""
    errors = {}
    for name, (minimum, maximum) in ranges.items():
        value = getattr(settings, name)
        if not (_is_number(value) and minimum <= value <= maximum):
            errors[name] = f"Must be between {minimum:g} and {maximum:g}."
    return errors


def _comm_antenna_errors(settings) -> dict[str, str]:
    """The antenna rule shared by transmitters and receivers: exactly one
    of an embedded antenna and an antenna_link; the embedded antenna
    passes antenna_field_errors and is not the legacy sector model
    (which has no gain of its own, spec 1.2); a physical-size antenna
    needs no frequency check here because the comm frequency is always
    known; a link is a non-empty name."""
    errors: dict[str, str] = {}
    if (settings.antenna is None) == (settings.antenna_link is None):
        errors["antenna"] = "Needs either its own antenna or a link to one antenna, not both."
    elif settings.antenna is not None:
        errors.update(antenna_field_errors(settings.antenna))
        if settings.antenna.model == MODEL_SECTOR:
            errors["antenna"] = "Sector antennas are for radars only."
    elif not isinstance(settings.antenna_link, str) or not settings.antenna_link.strip():
        errors["antenna_link"] = "The linked antenna's name is empty."
    return errors


def transmitter_field_errors(settings: TransmitterSettings) -> dict[str, str]:
    """Field name -> message for every invalid transmitter value: role
    "comm" (C3a), model simple/complex, every number inside
    TRANSMITTER_FIELD_RANGES, a known modulation, relay_of None or a
    non-empty name, relay_mode bent_pipe/regenerative, and the antenna
    rule (_comm_antenna_errors)."""
    errors = _range_errors(settings, TRANSMITTER_FIELD_RANGES)
    if settings.role != ROLE_COMM:
        errors["role"] = "Role must be communication."
    if settings.model not in (COMM_SIMPLE, COMM_COMPLEX):
        errors["model"] = "Model must be simple or complex."
    if settings.modulation not in MODULATIONS:
        errors["modulation"] = f"Unknown modulation {settings.modulation!r}."
    if settings.relay_of is not None and not (isinstance(settings.relay_of, str) and settings.relay_of.strip()):
        errors["relay_of"] = "The relay's input receiver name is empty."
    if settings.relay_mode not in (RELAY_BENT_PIPE, RELAY_REGENERATIVE):
        errors["relay_mode"] = "Relay mode must be bent-pipe or regenerative."
    errors.update(_comm_antenna_errors(settings))
    return errors


def link_from_errors(link_from) -> str | None:
    """The message for an invalid receiver link_from, or None when it is
    valid: None (Auto), or a dict whose "owner" is "sut" or
    "marker:<id>" and whose "name" is non-empty text."""
    if link_from is None:
        return None
    if not isinstance(link_from, dict):
        return "Link must name a transmitter or be Auto."
    owner = link_from.get("owner")
    if owner != TARGET_SUT and (not isinstance(owner, str) or target_marker_id(owner) is None):
        return "Link must be to a transmitter on the SUT or a platform."
    name = link_from.get("name")
    if not isinstance(name, str) or not name.strip():
        return "Link must name a transmitter."
    return None


def receiver_field_errors(settings: ReceiverSettings) -> dict[str, str]:
    """Field name -> message for every invalid receiver value: role
    "comm" (C3a), model simple/complex, noise_mode nf/tsys,
    bandwidth_mode auto/manual, every number inside
    RECEIVER_FIELD_RANGES, a valid link_from (link_from_errors), and the
    antenna rule (_comm_antenna_errors)."""
    errors = _range_errors(settings, RECEIVER_FIELD_RANGES)
    if settings.role != ROLE_COMM:
        errors["role"] = "Role must be communication."
    if settings.model not in (COMM_SIMPLE, COMM_COMPLEX):
        errors["model"] = "Model must be simple or complex."
    if settings.noise_mode not in (NOISE_NF, NOISE_TSYS):
        errors["noise_mode"] = "Noise must be a noise figure or a system temperature."
    if settings.bandwidth_mode not in (BANDWIDTH_AUTO, BANDWIDTH_MANUAL):
        errors["bandwidth_mode"] = "Bandwidth must be automatic or manual."
    message = link_from_errors(settings.link_from)
    if message is not None:
        errors["link_from"] = message
    errors.update(_comm_antenna_errors(settings))
    return errors


def _comm_dict_type_errors(data: object, cls, prefix: str) -> list[str]:
    """JSON type problems in a transmitter or receiver dict, checked
    before any settings object is built: each known key's JSON type
    follows the dataclass default (text for str fields, a number for
    float fields); relay_of and antenna_link are text or null;
    link_from is an object or null; antenna is null or an antenna
    object (_antenna_dict_type_errors)."""
    if not isinstance(data, dict):
        return [f"{prefix} is not a JSON object"]
    errors = []
    known = cls.__dataclass_fields__
    for key, value in data.items():
        if key not in known:
            continue
        if key == "antenna":
            if value is not None:
                errors.extend(_antenna_dict_type_errors(value, f"{prefix}.antenna"))
        elif key in ("relay_of", "antenna_link"):
            if value is not None and not isinstance(value, str):
                errors.append(f"{prefix}: '{key}' must be text or null")
        elif key == "link_from":
            if value is not None and not isinstance(value, dict):
                errors.append(f"{prefix}: 'link_from' must be an object or null")
        elif isinstance(known[key].default, str):
            if not isinstance(value, str):
                errors.append(f"{prefix}: '{key}' must be text")
        elif isinstance(known[key].default, float) and not _is_number(value):
            errors.append(f"{prefix}: '{key}' must be numeric")
    return errors


def validate_attachment_dict(data: object, prefix: str) -> list[str]:''',
))

# 8. validate_attachment_dict: accept and check the two new types.
EDITS.append((
    '''    if type_value not in (AttachmentType.RADAR.value, AttachmentType.SENSOR.value, AttachmentType.ANTENNA.value):
        return [f"{prefix}: unknown type {type_value!r}"]
''',
    '''    if type_value not in {kind.value for kind in AttachmentType}:
        return [f"{prefix}: unknown type {type_value!r}"]
''',
))
EDITS.append((
    '''        errors.extend(f"{prefix}.antenna.{key}: {message}"
                      for key, message in antenna_field_errors(antenna_from_dict(antenna_data)).items())
        return errors
    sensor = data.get("sensor")
''',
    '''        errors.extend(f"{prefix}.antenna.{key}: {message}"
                      for key, message in antenna_field_errors(antenna_from_dict(antenna_data)).items())
        return errors
    if type_value in (AttachmentType.TRANSMITTER.value, AttachmentType.RECEIVER.value):
        cls, check = ((TransmitterSettings, transmitter_field_errors) if type_value == AttachmentType.TRANSMITTER.value
                      else (ReceiverSettings, receiver_field_errors))
        settings_data = data.get(type_value)
        if not isinstance(settings_data, dict):
            return errors + [f"{prefix}: missing '{type_value}' object"]
        errors.extend(_comm_dict_type_errors(settings_data, cls, f"{prefix}.{type_value}"))
        if errors:
            return errors
        errors.extend(f"{prefix}.{type_value}.{key}: {message}"
                      for key, message in check(_comm_from_dict(cls, settings_data)).items())
        return errors
    sensor = data.get("sensor")
''',
))

# 9. default_attachment: transmitter and receiver.
EDITS.append((
    '''    if kind is AttachmentType.ANTENNA:
        return Attachment(type=kind, name=name, antenna=default_antenna())
    preset = eoir_preset_id''',
    '''    if kind is AttachmentType.ANTENNA:
        return Attachment(type=kind, name=name, antenna=default_antenna())
    if kind is AttachmentType.TRANSMITTER:
        return Attachment(type=kind, name=name, transmitter=TransmitterSettings())
    if kind is AttachmentType.RECEIVER:
        return Attachment(type=kind, name=name, receiver=ReceiverSettings())
    preset = eoir_preset_id''',
))

# 10. resolve_antenna works for radars, transmitters and receivers.
EDITS.append((
    '''def resolve_antenna(radar: Attachment, owner_attachments) -> AntennaSettings | None:
    """The antenna a radar uses: its embedded antenna, or the settings of
    the ANTENNA attachment on the same owner whose name is the radar's
    antenna_link. None when the link names no antenna there (plan ruling
    9: detection then treats the radar as all-round, C1's behaviour)."""
    settings = radar.radar
''',
    '''def antenna_settings_holder(attachment: Attachment):
    """The settings object that carries an attachment's antenna and
    antenna_link: its RadarSettings, TransmitterSettings or
    ReceiverSettings; None for a sensor or an antenna."""
    return attachment.radar or attachment.transmitter or attachment.receiver


def resolve_antenna(radar: Attachment, owner_attachments) -> AntennaSettings | None:
    """The antenna a radar, transmitter or receiver uses: its embedded
    antenna, or the settings of the ANTENNA attachment on the same owner
    whose name is its antenna_link. None when the link names no antenna
    there (plan ruling 9: detection then treats a radar as all-round,
    C1's behaviour; a transmitter or receiver as isotropic, C3 plan
    ruling 3)."""
    settings = antenna_settings_holder(radar)
''',
))

missing = [old[:60] for old, _new in EDITS if text.count(old) != 1]
if missing:
    raise SystemExit(f"edits not found exactly once: {missing}")
for old, new in EDITS:
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8")
print("MODEL_PATCHED")
```

Expected output: `MODEL_PATCHED`. If it stops with `edits not found exactly once: [...]`, nothing was written: make every edit in the script by hand instead (old text -> new text, in order).

- [ ] **Step 4: Run the test**

Run: `python verify_comm_model_c3t2.py`
Expected: `ALL_CHECKS_PASSED`.

- [ ] **Step 5: Re-run the C1/C2 model scripts and the regression check**

Copy each of these from SCRATCH to the worktree root, run it, then delete it: `verify_attachment_model_c1t1.py`, `verify_antenna_model_c2t1.py`, `verify_patterns_c2t2.py`, `verify_antenna_detection_c2t5.py`, `verify_attachment_detection_c1t2.py`.
Expected: `ALL_CHECKS_PASSED` each. If one asserts that `AttachmentType` has exactly three members, update **its SCRATCH copy** to five and list the change in your report.
Then run the regression check from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 6: Commit**

```bash
rm -f verify_comm_model_c3t2.py
git add fgcore/attachments/model.py
git commit -m "feat(attachments): Transmitter and Receiver attachment types with validation and dict round trip

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Link evaluation (`links.py`) and the Link Budget text (`report.py`)

**Files:**
- Create: `fgcore/comms/links.py`, `fgcore/comms/report.py`
- Test: `SCRATCH\verify_links_c3t3.py`, `SCRATCH\verify_link_budget_report_c3t3.py`

**Interfaces:**
- Consumes:
  - Task 1's physics.
  - Task 2's model: `resolve_antenna`, `TransmitterSettings`, `ReceiverSettings`, the constants and `target_marker_id`.
  - C2's `fgcore.antennas.patterns.peak_gain_dbi`.
  - C2's `fgcore.los.attachment_detection`: `EndState`, `antenna_boresight`, `beam_gain`, `target_az_el_range`.
  - `fgcore.los.detection.free_space_path_loss_db`.
- Produces:
  - `fgcore.comms.links`:
    - `evaluate_links(owners: dict, attachments_by_owner: dict, los, now_s: float) -> LinkTick`. `owners` maps owner key (None = SUT, int = marker id) to `EndState`, only for owners placed this tick. `los(owner_a, owner_b) -> bool`.
    - `LinkTick(results: dict[int, LinkResult], transmitters: dict[int, str], lines: list[LinkLine], invalid_ids: set[int])`.
    - `LinkResult`: `status`, `reason`, `hops`, `source_id`, `modulation`, `data_rate_bps`, `coding_gain_db`, `ebno_db`, `required_ebno_db`, `margin_db`, `ber`, `bandwidth_hz`, `cn_db`, `received_dbm`.
    - `HopResult`: `transmitter_id`, `transmitter_owner`, `receiver_id`, `receiver_owner`, `range_km`, `frequency_mhz`, `eirp_dbm`, `tx_gain_dbi`, `fspl_db`, `rip_dbm`, `rx_gain_dbi`, `tsys_k`, `gt_dbk`, `carrier_dbm`, `cn0_dbhz`, `visible`.
    - `LinkLine(from_owner, to_owner, status, blocked)`.
    - `owner_key(ref)` / `owner_ref(key)`.
    - `REASON_OFF`, `REASON_NO_TRANSMITTER`, `REASON_TERRAIN`, `REASON_RELAY_DOWN`, `REASON_RELAY_MISSING`, `REASON_RELAY_LOOP`, `REASON_INVALID`, `MAX_HOPS = 8`.
    - `TX_TRANSMITTING`, `TX_RELAYING`, `TX_NO_INPUT`, `TX_OFF`.
  - `fgcore.comms.report`: `link_budget_text(title, result, label_for) -> str`, `format_ber(value) -> str`, `status_text(result) -> str`.

- [ ] **Step 1: Write the failing tests**

Save as `SCRATCH\verify_links_c3t3.py`:

```python
"""Verify fgcore/comms/links.py (C3a Task 3): pairing, budget, relays,
loops, status and lines, with hand-made owners and a fake LOS."""
import math

from fgcore.attachments.model import (
    AntennaSettings, Attachment, AttachmentType, ReceiverSettings, TransmitterSettings, MODEL_GAUSSIAN,
    SCAN_TRACK,
)
from fgcore.comms.links import (
    REASON_NO_TRANSMITTER, REASON_OFF, REASON_RELAY_DOWN, REASON_RELAY_LOOP, REASON_RELAY_MISSING,
    REASON_TERRAIN, TX_NO_INPUT, TX_OFF, TX_RELAYING, TX_TRANSMITTING, evaluate_links,
)
from fgcore.comms.link_budget import STATUS_DOWN, STATUS_MARGINAL, STATUS_UP
from fgcore.comms.modulation import required_ebno_db
from fgcore.los.attachment_detection import EndState
from fgcore.mapping.geo import destination_point_deg

ids = iter(range(1, 1000))


def tx(owner, name="Transmitter 1", **kw):
    return Attachment(AttachmentType.TRANSMITTER, name, transmitter=TransmitterSettings(**kw),
                      id=next(ids), owner_marker_id=owner)


def rx(owner, name="Receiver 1", **kw):
    return Attachment(AttachmentType.RECEIVER, name, receiver=ReceiverSettings(**kw),
                      id=next(ids), owner_marker_id=owner)


def ground(lat, lon, h=10.0):
    return EndState(lat, lon, h, None, False)


LAT, LON = 13.0, 77.5
p100 = destination_point_deg(LAT, LON, 90.0, 100.0)
owners = {1: ground(LAT, LON), 2: ground(p100[0], p100[1])}
always = lambda a, b: True

# 1. Default Simple pair, 100 km, Auto: Up with ~17.6 dB margin (heights add a few metres).
t1, r2 = tx(1), rx(2)
tick = evaluate_links(owners, {1: [t1], 2: [r2]}, always, 0.0)
res = tick.results[r2.id]
assert res.status == STATUS_UP and res.reason == "", res
assert abs(res.margin_db - 17.63) < 0.05, res.margin_db
assert abs(res.hops[0].cn0_dbhz - 88.16) < 0.05
assert res.source_id == t1.id and res.received_dbm == res.hops[0].rip_dbm
assert abs(res.bandwidth_hz - 0.675e6) < 1
assert tick.transmitters[t1.id] == TX_TRANSMITTING
assert len(tick.lines) == 1 and tick.lines[0].from_owner == 1 and tick.lines[0].to_owner == 2
assert not tick.lines[0].blocked

# 2. Terrain blocks: Down "terrain", dashed line.
tick = evaluate_links(owners, {1: [t1], 2: [r2]}, lambda a, b: False, 0.0)
res = tick.results[r2.id]
assert res.status == STATUS_DOWN and res.reason == REASON_TERRAIN and tick.lines[0].blocked

# 3. Out of band for Auto; named link auto-tracks the frequency.
t_far = tx(1, frequency_mhz=2000.0)
tick = evaluate_links(owners, {1: [t_far], 2: [r2]}, always, 0.0)
assert tick.results[r2.id].reason == REASON_NO_TRANSMITTER and tick.lines == []
r_named = rx(2, link_from={"owner": "marker:1", "name": "Transmitter 1"})
tick = evaluate_links(owners, {1: [t_far], 2: [r_named]}, always, 0.0)
assert tick.results[r_named.id].status == STATUS_UP
assert tick.results[r_named.id].hops[0].frequency_mhz == 2000.0
# Named link to a missing transmitter, and to a disabled one.
r_missing = rx(2, link_from={"owner": "marker:1", "name": "Nope"})
assert evaluate_links(owners, {1: [t1], 2: [r_missing]}, always, 0.0).results[r_missing.id].reason == REASON_NO_TRANSMITTER
t_off = tx(1); t_off.enabled = False
tick = evaluate_links(owners, {1: [t_off], 2: [r_named]}, always, 0.0)
assert tick.results[r_named.id].reason == REASON_OFF and tick.transmitters[t_off.id] == TX_OFF
r_off = rx(2); r_off.enabled = False
assert evaluate_links(owners, {1: [t1], 2: [r_off]}, always, 0.0).results[r_off.id].reason == REASON_OFF

# 4. Auto picks the strongest; ignores own owner.
t_weak = tx(1, eirp_dbm=30.0)
p50 = destination_point_deg(LAT, LON, 90.0, 50.0)
owners3 = dict(owners); owners3[3] = ground(p50[0], p50[1])
t_strong = tx(3)
own = tx(2, eirp_dbm=100.0)
tick = evaluate_links(owners3, {1: [t_weak], 2: [r2, own], 3: [t_strong]}, always, 0.0)
assert tick.results[r2.id].source_id == t_strong.id

# 5. Margin thresholds: push range to make it Marginal / Down.
far = destination_point_deg(LAT, LON, 90.0, 100.0 * 10 ** (16.0 / 20.0))  # ~1.6 dB margin left
owners_far = {1: owners[1], 2: ground(far[0], far[1])}
res = evaluate_links(owners_far, {1: [t1], 2: [r2]}, always, 0.0).results[r2.id]
assert res.status == STATUS_MARGINAL, res.margin_db
far = destination_point_deg(LAT, LON, 90.0, 100.0 * 10 ** (19.0 / 20.0))
res = evaluate_links({1: owners[1], 2: ground(far[0], far[1])}, {1: [t1], 2: [r2]}, always, 0.0).results[r2.id]
assert res.status == STATUS_DOWN and res.reason == "" and res.margin_db < 0

# 6. Complex receiver: NF 3 dB, isotropic antenna -> G/T = -10log(578.6) = -27.62, close to Simple -28.
r_cx = rx(2, model="complex")
res = evaluate_links(owners, {1: [t1], 2: [r_cx]}, always, 0.0).results[r_cx.id]
hop = res.hops[0]
assert abs(hop.gt_dbk - (-27.624)) < 0.01 and hop.rx_gain_dbi == 0.0 and abs(hop.tsys_k - 578.6) < 0.1
assert res.received_dbm == hop.carrier_dbm == hop.rip_dbm  # 0 dBi, 0 dB line loss
# Complex transmitter with a tracking 30 dBi Gaussian aimed at the receiver: EIRP = 40 - 1 + 30.
dish = AntennaSettings(model=MODEL_GAUSSIAN, peak_gain_dbi=30.0, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0,
                       scan=SCAN_TRACK, target_ref="marker:2")
t_cx = tx(1, model="complex", antenna=dish)
res = evaluate_links(owners, {1: [t_cx], 2: [r2]}, always, 0.0).results[r2.id]
assert abs(res.hops[0].eirp_dbm - 69.0) < 0.01 and abs(res.hops[0].tx_gain_dbi - 30.0) < 0.01
# Same dish fixed pointing north (receiver is east): floor (30 - 40 = -10 dBi).
dish_n = AntennaSettings(model=MODEL_GAUSSIAN, peak_gain_dbi=30.0, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0)
t_cx_n = tx(1, model="complex", antenna=dish_n)
res = evaluate_links(owners, {1: [t_cx_n], 2: [r2]}, always, 0.0).results[r2.id]
assert abs(res.hops[0].tx_gain_dbi - (-10.0)) < 0.01, res.hops[0].tx_gain_dbi
# Dangling antenna link -> isotropic 0 dBi.
t_dang = tx(1, model="complex", antenna=None, antenna_link="Missing")
res = evaluate_links(owners, {1: [t_dang], 2: [r2]}, always, 0.0).results[r2.id]
assert res.hops[0].tx_gain_dbi == 0.0

# 7. Relays. SUT (None) -> relay aircraft 5 -> ground 6, 100 km each hop.
p200 = destination_point_deg(LAT, LON, 90.0, 200.0)
chain_owners = {None: EndState(LAT, LON, 10.0, 0.0, True), 5: ground(p100[0], p100[1]), 6: ground(p200[0], p200[1])}
src = tx(None, "Datalink")
relay_in = rx(5, "Relay in", link_from={"owner": "sut", "name": "Datalink"})
relay_out = tx(5, "Relay out", frequency_mhz=1500.0, relay_of="Relay in")
ground_rx = rx(6, "Ground", link_from={"owner": "marker:5", "name": "Relay out"})
atts = {None: [src], 5: [relay_in, relay_out], 6: [ground_rx]}
tick = evaluate_links(chain_owners, atts, always, 0.0)
one = tick.results[relay_in.id]; end = tick.results[ground_rx.id]
assert len(end.hops) == 2 and end.source_id == src.id
# Bent-pipe: hop 2 at 1500 MHz loses 3.52 dB more path; combined C/N0 below both hops.
c1, c2 = end.hops[0].cn0_dbhz, end.hops[1].cn0_dbhz
combined = -10 * math.log10(10 ** (-c1 / 10) + 10 ** (-c2 / 10))
assert abs(end.ebno_db - (combined - 60.0)) < 1e-9
assert tick.transmitters[relay_out.id] == TX_RELAYING
assert len(tick.lines) == 2 and {(l.from_owner, l.to_owner) for l in tick.lines} == {(None, 5), (5, 6)}
# Regenerative: margin = worst hop, BER folds.
relay_out.transmitter.relay_mode = "regenerative"; relay_out.transmitter.modulation = "BPSK"
end = evaluate_links(chain_owners, atts, always, 0.0).results[ground_rx.id]
m1 = c1 - 60.0 - required_ebno_db("QPSK", 1e-6)
m2 = c2 - 60.0 - required_ebno_db("BPSK", 1e-6)
assert abs(end.margin_db - min(m1, m2)) < 1e-9 and end.modulation == "BPSK"
relay_out.transmitter.relay_mode = "bent_pipe"; relay_out.transmitter.modulation = "QPSK"
# Relay input down (terrain on hop 1) -> end Down "relay input down", relay "no input".
los_hop1_blocked = lambda a, b: frozenset((a, b)) != frozenset((None, 5))
tick = evaluate_links(chain_owners, atts, los_hop1_blocked, 0.0)
assert tick.results[relay_in.id].reason == REASON_TERRAIN
assert tick.results[ground_rx.id].reason == REASON_RELAY_DOWN and tick.transmitters[relay_out.id] == TX_NO_INPUT
# Relay input missing.
relay_out.transmitter.relay_of = "Nobody"
tick = evaluate_links(chain_owners, atts, always, 0.0)
assert tick.results[ground_rx.id].reason == REASON_RELAY_MISSING and tick.transmitters[relay_out.id] == TX_NO_INPUT
relay_out.transmitter.relay_of = "Relay in"
# Relay loop: A relays B's input, B relays A's input.
la_in = rx(5, "A in", link_from={"owner": "marker:6", "name": "B out"})
la_out = tx(5, "A out", relay_of="A in")
lb_in = rx(6, "B in", link_from={"owner": "marker:5", "name": "A out"})
lb_out = tx(6, "B out", relay_of="B in")
tick = evaluate_links(chain_owners, {5: [la_in, la_out], 6: [lb_in, lb_out]}, always, 0.0)
assert tick.results[la_in.id].reason == REASON_RELAY_LOOP and tick.results[lb_in.id].reason == REASON_RELAY_LOOP
# 9-hop chain -> relay loop; 8-hop chain is fine.
def chain(n_hops):
    owners_c, atts_c = {}, {}
    prev_owner, prev_name = None, "Src"
    owners_c[None] = EndState(LAT, LON, 3000.0, 0.0, True)
    atts_c[None] = [tx(None, "Src")]
    for i in range(1, n_hops + 1):
        p = destination_point_deg(LAT, LON, 90.0, 10.0 * i)
        owners_c[100 + i] = EndState(p[0], p[1], 3000.0, 0.0, True)
        r = rx(100 + i, "In", link_from={"owner": "sut" if prev_owner is None else f"marker:{prev_owner}", "name": prev_name})
        atts_c[100 + i] = [r]
        if i < n_hops:
            atts_c[100 + i].append(tx(100 + i, "Out", relay_of="In"))
        prev_owner, prev_name = 100 + i, "Out"
    tick_c = evaluate_links(owners_c, atts_c, always, 0.0)
    return tick_c.results[atts_c[100 + n_hops][0].id]
assert len(chain(8).hops) == 8 and chain(8).reason == ""
assert chain(9).reason == REASON_RELAY_LOOP

# 8. Owner not placed this tick -> no transmitter.
assert evaluate_links({2: owners[2]}, {1: [t1], 2: [r_named]}, always, 0.0).results[r_named.id].reason == REASON_NO_TRANSMITTER

# 9. LOS asked once per owner pair per tick.
calls = []
def counting(a, b):
    calls.append(frozenset((a, b))); return True
r2b = rx(2, "Receiver 2")
evaluate_links(owners, {1: [t1, tx(1, "Transmitter 2")], 2: [r2, r2b]}, counting, 0.0)
assert len(calls) == 1, calls

# 10. Performance: 20 tx x 20 rx, Auto.
import time
many_owners, many_atts = {}, {}
for i in range(40):
    p = destination_point_deg(LAT, LON, (i * 9) % 360, 20.0 + i)
    many_owners[i + 1] = ground(p[0], p[1])
    many_atts[i + 1] = [tx(i + 1, frequency_mhz=1000.0 + (i % 3))] if i < 20 else [rx(i + 1)]
start = time.perf_counter()
evaluate_links(many_owners, many_atts, always, 0.0)
elapsed = time.perf_counter() - start
print(f"20x20 auto: {elapsed * 1000:.1f} ms")
assert elapsed < 0.05

# 11. A receiver whose maths raises is Down "invalid values"; the others are still computed.
from fgcore.comms.links import REASON_INVALID
bad_rx = rx(2, "Bad", model="complex", noise_mode="tsys", tsys_k=0.0)  # log10(0) raises
tick = evaluate_links(owners, {1: [t1], 2: [r2, bad_rx]}, always, 0.0)
assert tick.results[bad_rx.id].reason == REASON_INVALID and tick.invalid_ids == {bad_rx.id}
assert tick.results[r2.id].status == STATUS_UP

# 12. A Complex end linked to an Antenna attachment that is now the legacy sector model counts as 0 dBi.
from fgcore.attachments.model import COMM_COMPLEX, sector_antenna
sector_owner = Attachment(AttachmentType.ANTENNA, "Old", antenna=sector_antenna(90.0, 60.0), id=next(ids),
                          owner_marker_id=1)
t_sec = tx(1, model=COMM_COMPLEX, antenna=None, antenna_link="Old")
r_sec = rx(2, model=COMM_COMPLEX)
res = evaluate_links(owners, {1: [sector_owner, t_sec], 2: [r_sec]}, always, 0.0).results[r_sec.id]
assert res.status == STATUS_UP and res.hops[0].tx_gain_dbi == 0.0, res

print("ALL_CHECKS_PASSED")
```

Save as `SCRATCH\verify_link_budget_report_c3t3.py`:

```python
"""Verify fgcore/comms/report.py (C3a Task 10): the Link Budget text
for a direct link, a relay chain, a Down link and no data yet."""
from fgcore.attachments.model import (
    Attachment, AttachmentType, ReceiverSettings, TransmitterSettings, COMM_COMPLEX,
)
from fgcore.comms.links import evaluate_links
from fgcore.comms.report import format_ber, link_budget_text, status_text
from fgcore.los.attachment_detection import EndState
from fgcore.mapping.geo import destination_point_deg

ids = iter(range(1, 1000))


def tx(owner, name="Transmitter 1", **kw):
    return Attachment(AttachmentType.TRANSMITTER, name, transmitter=TransmitterSettings(**kw),
                      id=next(ids), owner_marker_id=owner)


def rx(owner, name="Receiver 1", **kw):
    return Attachment(AttachmentType.RECEIVER, name, receiver=ReceiverSettings(**kw),
                      id=next(ids), owner_marker_id=owner)


LAT, LON = 13.0, 77.5
p100 = destination_point_deg(LAT, LON, 90.0, 100.0)
p200 = destination_point_deg(LAT, LON, 90.0, 200.0)
owners = {1: EndState(LAT, LON, 10.0, None, False), 2: EndState(p100[0], p100[1], 10.0, None, False),
          3: EndState(p200[0], p200[1], 10.0, None, False)}
label = lambda owner, att_id: f"P{owner} / #{att_id}"

# format_ber / status_text.
assert format_ber(None) == "--" and format_ber(1e-16) == "< 1e-15" and format_ber(3.21e-9) == "3.2e-09"
assert status_text(None) == "--"

# No data yet.
text = link_budget_text("Receiver 1 on P2", None, label)
assert text.startswith("Receiver 1 on P2\n") and "No link data yet" in text

# Direct Simple pair: one hop, the budget lines, end-to-end block titled "Link".
t1, r2 = tx(1), rx(2)
res = evaluate_links(owners, {1: [t1], 2: [r2]}, lambda a, b: True, 0.0).results[r2.id]
text = link_budget_text("Receiver 1 on P2", res, label)
for needle in ("Status", "Up", "Hop 1 of 1: P1 / #1 -> P2 / #2", "EIRP", "50.00 dBm",
               "Free-space path loss", "C/N0", "88.1", "Line of sight", "clear", "\nLink\n",
               "QPSK", "1000 kbit/s", "Margin", "17.6", "BER", "Bandwidth", "0.6750 MHz"):
    assert needle in text, (needle, text)
# Simple ends have no antenna-gain / Tsys / carrier lines.
assert "Transmit antenna gain" not in text and "System temperature" not in text and "Carrier power" not in text

# Complex ends add them.
t1c, r2c = tx(1, model=COMM_COMPLEX), rx(2, model=COMM_COMPLEX)
res = evaluate_links(owners, {1: [t1c], 2: [r2c]}, lambda a, b: True, 0.0).results[r2c.id]
text = link_budget_text("x", res, label)
for needle in ("Transmit antenna gain", "Receive antenna gain", "Carrier power C", "System temperature"):
    assert needle in text, needle

# Relay chain 1 -> 2 (bent pipe) -> 3: two hops, "End to end".
src = tx(1)
relay_rx = rx(2, name="Relay in")
relay_tx = tx(2, name="Relay out", frequency_mhz=1500.0,
              relay_of="Relay in")
end_rx = rx(3, frequency_mhz=1500.0)
res = evaluate_links(owners, {1: [src], 2: [relay_rx, relay_tx], 3: [end_rx]},
                     lambda a, b: True, 0.0).results[end_rx.id]
text = link_budget_text("End", res, label)
assert "Hop 1 of 2" in text and "Hop 2 of 2" in text and "\nEnd to end\n" in text, text

# Down, no transmitter: status and reason only.
lonely = rx(3, frequency_mhz=5000.0)
res = evaluate_links(owners, {3: [lonely]}, lambda a, b: True, 0.0).results[lonely.id]
text = link_budget_text("Lonely", res, label)
assert "Down: no transmitter" in text and "Hop" not in text and "Margin" not in text, text

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run them to see them fail**

Run: `cp "$SCRATCH/verify_links_c3t3.py" "$SCRATCH/verify_link_budget_report_c3t3.py" . && python verify_links_c3t3.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.comms.links'`.

- [ ] **Step 3: Write `fgcore/comms/links.py`**

```python
"""Evaluates every communication link for one tick: which transmitter
each Receiver hears (named or Auto), the hop-by-hop budget through any
relays, end-to-end Eb/N0, BER, margin and status, each transmitter's
status, and the map lines. See
docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md,
sections 2.1 to 2.10.

Owners are keyed as in MainWindow._attachments_by_owner: None for the
SUT, the marker id for a platform. evaluate_links is pure: MainWindow
passes the owners' end states, their attachments, a line-of-sight
callback and the scenario time, and gets a LinkTick back. Plain Python,
no Qt."""

import math
from dataclasses import dataclass, field

from fgcore.antennas.patterns import peak_gain_dbi
from fgcore.attachments.model import (
    BANDWIDTH_AUTO, COMM_COMPLEX, MODEL_SECTOR, NOISE_NF, RELAY_REGENERATIVE, ROLE_COMM, SCAN_TRACK, TARGET_SUT,
    Attachment, AttachmentType, resolve_antenna, target_marker_id,
)
from fgcore.comms.link_budget import (
    STATUS_DOWN, band_overlap_mhz, cn0_dbhz, cn_from_cn0_db, combine_bent_pipe_cn0_db,
    combine_regenerative_ber, ebno_from_cn0_db, g_over_t_dbk, link_status, system_temperature_k,
)
from fgcore.comms.modulation import ber, required_ebno_db, signal_bandwidth_hz
from fgcore.los.attachment_detection import EndState, antenna_boresight, beam_gain, target_az_el_range
from fgcore.los.detection import free_space_path_loss_db

# Why a link is Down without a margin to show (spec section 2.7).
REASON_OFF = "off"
REASON_NO_TRANSMITTER = "no transmitter"
REASON_TERRAIN = "terrain"
REASON_RELAY_DOWN = "relay input down"
REASON_RELAY_MISSING = "relay input missing"
REASON_RELAY_LOOP = "relay loop"
REASON_INVALID = "invalid values"
# A chain longer than this many hops is reported as a relay loop.
MAX_HOPS = 8

TX_TRANSMITTING = "transmitting"
TX_RELAYING = "relaying"
TX_NO_INPUT = "no input"
TX_OFF = "off"


@dataclass
class HopResult:
    """One transmitter -> receiver hop. tx_gain_dbi / rx_gain_dbi and
    tsys_k / carrier_dbm are None for the Simple model of that end.
    visible: terrain line of sight between the two owners."""
    transmitter_id: int | None
    transmitter_owner: int | None
    receiver_id: int | None
    receiver_owner: int | None
    range_km: float
    frequency_mhz: float
    eirp_dbm: float
    tx_gain_dbi: float | None
    fspl_db: float
    rip_dbm: float
    rx_gain_dbi: float | None
    tsys_k: float | None
    gt_dbk: float
    carrier_dbm: float | None
    cn0_dbhz: float
    visible: bool


@dataclass
class LinkResult:
    """One receiver's link this tick. status: Up / Marginal / Down;
    reason: "" when the margin decided the status, else a REASON_*.
    hops: source first; empty when there is no transmitter to show.
    The numbers are None when there are no hops. For a chain with
    regenerative relays ebno_db / required_ebno_db / margin_db are the
    worst segment's and ber is the end-to-end BER."""
    status: str
    reason: str
    hops: list[HopResult] = field(default_factory=list)
    source_id: int | None = None
    modulation: str | None = None
    data_rate_bps: float | None = None
    coding_gain_db: float | None = None
    ebno_db: float | None = None
    required_ebno_db: float | None = None
    margin_db: float | None = None
    ber: float | None = None
    bandwidth_hz: float | None = None
    cn_db: float | None = None
    received_dbm: float | None = None


@dataclass
class LinkLine:
    """One map line: a hop from a transmitter's owner to a receiver's
    owner, coloured by that receiver's status, dashed when terrain
    blocks the hop."""
    from_owner: int | None
    to_owner: int | None
    status: str
    blocked: bool


@dataclass
class LinkTick:
    """Everything evaluate_links works out in one tick: results by
    receiver attachment id, a status text by transmitter attachment id,
    the map lines, and the ids of receivers whose values the maths
    could not take this tick (MainWindow logs each once)."""
    results: dict[int, LinkResult]
    transmitters: dict[int, str]
    lines: list[LinkLine]
    invalid_ids: set[int] = field(default_factory=set)


def owner_key(ref: str):
    """The owner key ("sut" -> None, "marker:<id>" -> id) a link_from
    owner reference names; raises ValueError for anything else."""
    if ref == TARGET_SUT:
        return None
    marker_id = target_marker_id(ref)
    if marker_id is None:
        raise ValueError(f"not an owner reference: {ref!r}")
    return marker_id


def owner_ref(key) -> str:
    """The inverse of owner_key: None -> "sut", id -> "marker:<id>"."""
    return TARGET_SUT if key is None else f"marker:{key}"


def _bandwidth_mhz(transmitter: Attachment) -> float:
    """A transmitter's own signal bandwidth in MHz, from its modulation
    and data rate (modulation.signal_bandwidth_hz)."""
    settings = transmitter.transmitter
    return signal_bandwidth_hz(settings.modulation, settings.data_rate_kbps * 1000.0) / 1e6


class _Evaluator:
    """One tick's evaluation state: the inputs, the memo of finished
    receiver results, and the transmitters on the chain being followed
    (for loop detection)."""

    def __init__(self, owners, attachments_by_owner, los, now_s):
        self.owners = owners
        self.attachments_by_owner = attachments_by_owner
        self.los = los
        self.now_s = now_s
        self.los_memo: dict = {}
        self.results: dict[int, LinkResult] = {}
        self.in_progress: set[int] = set()

    # -- geometry and gains ---------------------------------------------------

    def visible(self, owner_a, owner_b) -> bool:
        """Line of sight between two owners, asked of the los callback
        once per unordered pair per tick. Two attachments on one owner
        always see each other."""
        if owner_a == owner_b:
            return True
        key = frozenset((owner_a, owner_b))
        if key not in self.los_memo:
            self.los_memo[key] = bool(self.los(owner_a, owner_b))
        return self.los_memo[key]

    def antenna_gain_dbi(self, attachment: Attachment, observer: EndState, toward: EndState,
                         frequency_mhz: float) -> float:
        """The gain in dBi of the attachment's antenna toward the other
        end: C2's beam gain at the antenna's current pointing (fixed,
        rotating, sector scan or tracking its target_ref). An antenna
        link that names no antenna gives an isotropic 0 dBi (plan ruling
        3), and so does a link to a legacy sector antenna (an Antenna
        attachment switched to the sector model after the link was made),
        which has no gain of its own. A tracking antenna whose target isn't placed this tick has no
        boresight, so the floor (peak - floor_db) applies, as in C2."""
        antenna = resolve_antenna(attachment, self.attachments_by_owner.get(attachment.owner_marker_id, []))
        if antenna is None or antenna.model == MODEL_SECTOR:
            return 0.0
        track = None
        if antenna.scan == SCAN_TRACK:
            try:
                target = self.owners.get(owner_key(antenna.target_ref))
            except ValueError:
                target = None
            if target is not None and target is not observer:
                azimuth, elevation, _range = target_az_el_range(observer, target)
                track = (azimuth, elevation)
        boresight = antenna_boresight(antenna, observer, self.now_s, track)
        if boresight is None:
            return peak_gain_dbi(antenna, frequency_mhz) - antenna.floor_db
        azimuth, elevation, _range = target_az_el_range(observer, toward)
        return beam_gain(antenna, frequency_mhz, boresight, azimuth, elevation, track).gain_dbi

    def hop(self, transmitter: Attachment, receiver: Attachment) -> HopResult | None:
        """The budget of one hop (spec 2.1 to 2.4), or None when either
        owner isn't placed this tick."""
        tx_owner, rx_owner = transmitter.owner_marker_id, receiver.owner_marker_id
        tx_state, rx_state = self.owners.get(tx_owner), self.owners.get(rx_owner)
        if tx_state is None or rx_state is None:
            return None
        tx, rx = transmitter.transmitter, receiver.receiver
        frequency = tx.frequency_mhz
        _az, _el, range_km = target_az_el_range(tx_state, rx_state)
        tx_gain = None
        if tx.model == COMM_COMPLEX:
            tx_gain = self.antenna_gain_dbi(transmitter, tx_state, rx_state, frequency)
            eirp = tx.power_dbm - tx.line_loss_db + tx_gain
        else:
            eirp = tx.eirp_dbm
        fspl = free_space_path_loss_db(range_km, frequency)
        rip = eirp - fspl
        rx_gain = tsys = carrier = None
        if rx.model == COMM_COMPLEX:
            rx_gain = self.antenna_gain_dbi(receiver, rx_state, tx_state, frequency)
            carrier = rip + rx_gain - rx.line_loss_db
            if rx.noise_mode == NOISE_NF:
                tsys = system_temperature_k(rx.antenna_temp_k, rx.line_loss_db, rx.noise_figure_db)
                gt = g_over_t_dbk(rx_gain, tsys)
            else:
                tsys = rx.tsys_k
                gt = g_over_t_dbk(rx_gain - rx.line_loss_db, tsys)
        else:
            gt = rx.gt_dbk
        return HopResult(
            transmitter.id, tx_owner, receiver.id, rx_owner, range_km, frequency, eirp, tx_gain, fspl, rip,
            rx_gain, tsys, gt, carrier, cn0_dbhz(eirp, fspl, gt), self.visible(tx_owner, rx_owner),
        )

    # -- pairing --------------------------------------------------------------

    def find_transmitter(self, owner, name: str) -> Attachment | None:
        """The comm TRANSMITTER called name on owner, or None."""
        for attachment in self.attachments_by_owner.get(owner, []):
            if (attachment.type is AttachmentType.TRANSMITTER and attachment.name == name
                    and attachment.transmitter.role == ROLE_COMM):
                return attachment
        return None

    def auto_transmitter(self, receiver: Attachment) -> Attachment | None:
        """Auto pairing (spec 2.8): among enabled comm transmitters on
        other placed owners whose band covers the receiver's centre
        frequency (automatic bandwidth) or overlaps its band (manual),
        the one whose hop gives the highest C/N0, visible hops first.
        Ties keep the first in owner then attachment order."""
        rx = receiver.receiver
        best, best_key = None, None
        for owner, attachments in self.attachments_by_owner.items():
            if owner == receiver.owner_marker_id or owner not in self.owners:
                continue
            for attachment in attachments:
                if (attachment.type is not AttachmentType.TRANSMITTER or not attachment.enabled
                        or attachment.transmitter.role != ROLE_COMM):
                    continue
                width = _bandwidth_mhz(attachment)
                if rx.bandwidth_mode == BANDWIDTH_AUTO:
                    in_band = abs(rx.frequency_mhz - attachment.transmitter.frequency_mhz) < width / 2.0
                else:
                    in_band = band_overlap_mhz(attachment.transmitter.frequency_mhz, width,
                                               rx.frequency_mhz, rx.bandwidth_mhz) > 0.0
                if not in_band:
                    continue
                candidate = self.hop(attachment, receiver)
                key = (candidate.visible, candidate.cn0_dbhz)
                if best_key is None or key > best_key:
                    best, best_key = attachment, key
        return best

    # -- results --------------------------------------------------------------

    def result_for(self, receiver: Attachment) -> LinkResult:
        """The receiver's LinkResult, computed once per tick (memoised).
        A receiver met again while its own chain is being followed is a
        relay loop."""
        if receiver.id in self.results:
            return self.results[receiver.id]
        if receiver.id in self.in_progress:
            return LinkResult(STATUS_DOWN, REASON_RELAY_LOOP)
        self.in_progress.add(receiver.id)
        try:
            result = self._compute(receiver)
        finally:
            self.in_progress.discard(receiver.id)
        self.results[receiver.id] = result
        return result

    def _compute(self, receiver: Attachment) -> LinkResult:
        """Picks the transmitter, follows its relay input (recursively,
        through result_for), then combines the chain (spec 2.9)."""
        rx = receiver.receiver
        if not receiver.enabled:
            return LinkResult(STATUS_DOWN, REASON_OFF)
        if rx.link_from is None:
            transmitter = self.auto_transmitter(receiver)
        else:
            try:
                transmitter = self.find_transmitter(owner_key(rx.link_from["owner"]), rx.link_from["name"])
            except ValueError:
                transmitter = None
        if transmitter is None:
            return LinkResult(STATUS_DOWN, REASON_NO_TRANSMITTER)
        if not transmitter.enabled:
            return LinkResult(STATUS_DOWN, REASON_OFF)
        last_hop = self.hop(transmitter, receiver)
        if last_hop is None:
            return LinkResult(STATUS_DOWN, REASON_NO_TRANSMITTER)
        tx = transmitter.transmitter
        if tx.relay_of is None:
            return self._combine(receiver, [last_hop], [transmitter])
        relay_input = next(
            (a for a in self.attachments_by_owner.get(transmitter.owner_marker_id, [])
             if a.type is AttachmentType.RECEIVER and a.name == tx.relay_of), None)
        if relay_input is None:
            return LinkResult(STATUS_DOWN, REASON_RELAY_MISSING, hops=[last_hop], source_id=transmitter.id)
        upstream = self.result_for(relay_input)
        if upstream.reason == REASON_RELAY_LOOP:
            return LinkResult(STATUS_DOWN, REASON_RELAY_LOOP, hops=[last_hop], source_id=transmitter.id)
        if upstream.status == STATUS_DOWN or not upstream.hops:
            return LinkResult(STATUS_DOWN, REASON_RELAY_DOWN, hops=[last_hop], source_id=transmitter.id)
        hops = upstream.hops + [last_hop]
        if len(hops) > MAX_HOPS:
            return LinkResult(STATUS_DOWN, REASON_RELAY_LOOP, hops=[last_hop], source_id=transmitter.id)
        transmitters = [self._attachment_by_id(h.transmitter_id, h.transmitter_owner) for h in hops]
        return self._combine(receiver, hops, transmitters)

    def _attachment_by_id(self, attachment_id, owner) -> Attachment:
        """The attachment with attachment_id on owner."""
        return next(a for a in self.attachments_by_owner.get(owner, []) if a.id == attachment_id)

    def _combine(self, receiver: Attachment, hops: list[HopResult], transmitters: list[Attachment]) -> LinkResult:
        """End-to-end figures for a chain (spec 2.9). The chain splits
        into segments at every regenerative relay; inside a segment the
        hops' C/N0 combine bent-pipe and the segment's modulation and
        coding are its first transmitter's; the data rate is the
        source's throughout. Each segment's Eb/N0, required Eb/N0 (at the
        receiver's target BER), margin and BER are computed; the result
        reports the worst segment's margin, the end-to-end BER and the
        last segment's C/N. Any hop without line of sight makes the link
        Down with reason "terrain"."""
        rx = receiver.receiver
        source = transmitters[0].transmitter
        data_rate_bps = source.data_rate_kbps * 1000.0
        segments: list[tuple[Attachment, list[float]]] = []
        for transmitter, hop in zip(transmitters, hops):
            starts_segment = not segments or (
                transmitter.transmitter.relay_of is not None and transmitter.transmitter.relay_mode == RELAY_REGENERATIVE)
            if starts_segment:
                segments.append((transmitter, [hop.cn0_dbhz]))
            else:
                segments[-1][1].append(hop.cn0_dbhz)
        worst = None
        bers = []
        last_cn0 = None
        for head, cn0_values in segments:
            settings = head.transmitter
            cn0 = combine_bent_pipe_cn0_db(cn0_values)
            ebno = ebno_from_cn0_db(cn0, data_rate_bps)
            required = required_ebno_db(settings.modulation, rx.target_ber, settings.coding_gain_db)
            margin = ebno - required
            bers.append(ber(settings.modulation, ebno, settings.coding_gain_db))
            if worst is None or margin < worst[2]:
                worst = (ebno, required, margin)
            last_cn0 = cn0
        last_settings = segments[-1][0].transmitter
        if rx.bandwidth_mode == BANDWIDTH_AUTO:
            bandwidth_hz = signal_bandwidth_hz(last_settings.modulation, data_rate_bps)
        else:
            bandwidth_hz = rx.bandwidth_mhz * 1e6
        last_hop = hops[-1]
        received = last_hop.carrier_dbm if last_hop.carrier_dbm is not None else last_hop.rip_dbm
        ebno, required, margin = worst
        if all(hop.visible for hop in hops):
            status, reason = link_status(margin, rx.marginal_below_db), ""
        else:
            status, reason = STATUS_DOWN, REASON_TERRAIN
        return LinkResult(
            status, reason, hops, transmitters[0].id, last_settings.modulation, data_rate_bps,
            last_settings.coding_gain_db, ebno, required, margin, combine_regenerative_ber(bers), bandwidth_hz,
            cn_from_cn0_db(last_cn0, bandwidth_hz), received,
        )


def evaluate_links(owners: dict, attachments_by_owner: dict, los, now_s: float) -> LinkTick:
    """Evaluates every comm Receiver on every placed owner, then every
    comm Transmitter's status, then the map lines. A receiver whose
    evaluation raises ValueError, OverflowError or ZeroDivisionError is
    Down with reason "invalid values" and listed in invalid_ids.
    owners: owner key -> EndState, only for owners placed this tick (the
    SUT under None while it has telemetry). attachments_by_owner: owner
    key -> that owner's attachments. los(owner_a, owner_b) -> bool:
    terrain line of sight between two owners (asked once per pair).
    now_s: scenario time, for scanning antennas.
    A transmitter is "off" when disabled; a relay is "relaying" while
    its input receiver's link is not Down and "no input" otherwise;
    every other transmitter is "transmitting". Each receiver with hops
    draws one line, for its own last hop, so a chain draws each hop
    exactly once, coloured by the status at that hop's receiver."""
    evaluator = _Evaluator(owners, attachments_by_owner, los, now_s)
    invalid_ids: set[int] = set()
    for owner, attachments in attachments_by_owner.items():
        if owner not in owners:
            continue
        for attachment in attachments:
            if attachment.type is AttachmentType.RECEIVER and attachment.receiver.role == ROLE_COMM:
                # Values the maths can't take (they passed validation but
                # still overflow, or a log of zero) blank only this
                # receiver, as MainWindow._evaluate_attachment does for a
                # radar; every other link is still computed.
                try:
                    evaluator.result_for(attachment)
                except (ValueError, OverflowError, ZeroDivisionError):
                    evaluator.results[attachment.id] = LinkResult(STATUS_DOWN, REASON_INVALID)
                    invalid_ids.add(attachment.id)
    transmitters: dict[int, str] = {}
    for owner, attachments in attachments_by_owner.items():
        for attachment in attachments:
            if attachment.type is not AttachmentType.TRANSMITTER or attachment.transmitter.role != ROLE_COMM:
                continue
            settings = attachment.transmitter
            if not attachment.enabled:
                transmitters[attachment.id] = TX_OFF
            elif settings.relay_of is None:
                transmitters[attachment.id] = TX_TRANSMITTING
            else:
                relay_input = next(
                    (a for a in attachments if a.type is AttachmentType.RECEIVER and a.name == settings.relay_of), None)
                upstream = evaluator.results.get(relay_input.id) if relay_input is not None else None
                ok = upstream is not None and upstream.status != STATUS_DOWN
                transmitters[attachment.id] = TX_RELAYING if ok else TX_NO_INPUT
    lines = [
        LinkLine(result.hops[-1].transmitter_owner, result.hops[-1].receiver_owner, result.status,
                 not result.hops[-1].visible)
        for result in evaluator.results.values() if result.hops
    ]
    return LinkTick(evaluator.results, transmitters, lines, invalid_ids)
```

- [ ] **Step 4: Write `fgcore/comms/report.py`**

```python
"""The Link Budget window's text: one receiver's LinkResult written out
term by term, hop by hop, as plain text (spec section 3.5). Pure: the
window shows it and its Copy button puts the same text on the
clipboard. Plain Python, no Qt."""

from fgcore.comms.link_budget import BOLTZMANN_DBM_PER_K_HZ
from fgcore.comms.links import HopResult, LinkResult


def format_ber(value: float | None) -> str:
    """A BER for display: scientific with one decimal ("3.2e-09"),
    "< 1e-15" below that, "--" for None."""
    if value is None:
        return "--"
    if value < 1e-15:
        return "< 1e-15"
    return f"{value:.1e}"


def status_text(result: LinkResult | None) -> str:
    """The Link column text: "Up", "Marginal", "Down", or
    "Down: <reason>" when a reason decided it; "--" for no result."""
    if result is None:
        return "--"
    return result.status if not result.reason else f"{result.status}: {result.reason}"


def _row(label: str, value: str) -> str:
    """One aligned "label   value" line."""
    return f"  {label:<34}{value}"


def _hop_lines(hop: HopResult, label_for) -> list[str]:
    """The budget lines of one hop."""
    lines = [
        f"{label_for(hop.transmitter_owner, hop.transmitter_id)} -> {label_for(hop.receiver_owner, hop.receiver_id)}",
        _row("Range", f"{hop.range_km:.2f} km"),
        _row("Frequency", f"{hop.frequency_mhz:.3f} MHz"),
    ]
    if hop.tx_gain_dbi is not None:
        lines.append(_row("Transmit antenna gain", f"{hop.tx_gain_dbi:.2f} dBi"))
    lines += [
        _row("EIRP", f"{hop.eirp_dbm:.2f} dBm"),
        _row("Free-space path loss", f"{hop.fspl_db:.2f} dB"),
        _row("Received isotropic power", f"{hop.rip_dbm:.2f} dBm"),
    ]
    if hop.rx_gain_dbi is not None:
        lines.append(_row("Receive antenna gain", f"{hop.rx_gain_dbi:.2f} dBi"))
    if hop.carrier_dbm is not None:
        lines.append(_row("Carrier power C", f"{hop.carrier_dbm:.2f} dBm"))
    if hop.tsys_k is not None:
        lines.append(_row("System temperature", f"{hop.tsys_k:.1f} K"))
    lines += [
        _row("G/T", f"{hop.gt_dbk:.2f} dB/K"),
        _row("Boltzmann's constant", f"{BOLTZMANN_DBM_PER_K_HZ:.1f} dBm/K/Hz"),
        _row("C/N0", f"{hop.cn0_dbhz:.2f} dB-Hz"),
        _row("Line of sight", "clear" if hop.visible else "blocked by terrain"),
    ]
    return lines


def link_budget_text(title: str, result: LinkResult | None, label_for) -> str:
    """The whole report. title: the first line ("Receiver 1 on F1").
    label_for(owner_key, attachment_id) -> "Owner / Name" names each end.
    With no result (no SUT telemetry yet) it says so; with no hops it
    gives the status and reason only."""
    lines = [title, ""]
    if result is None:
        lines.append("No link data yet: link budgets are worked out while FlightGear is connected.")
        return "\n".join(lines)
    lines.append(_row("Status", status_text(result)))
    for number, hop in enumerate(result.hops, start=1):
        hop_lines = _hop_lines(hop, label_for)
        lines += ["", f"Hop {number} of {len(result.hops)}: {hop_lines[0]}", *hop_lines[1:]]
    if result.ebno_db is None:
        return "\n".join(lines)
    lines += [
        "",
        "End to end" if len(result.hops) > 1 else "Link",
        _row("Modulation", result.modulation),
        _row("Data rate", f"{result.data_rate_bps / 1000.0:g} kbit/s"),
        _row("Eb/N0", f"{result.ebno_db:.2f} dB"),
        _row("Coding gain", f"{result.coding_gain_db:.2f} dB"),
        _row("Required Eb/N0", f"{result.required_ebno_db:.2f} dB"),
        _row("Margin", f"{result.margin_db:.2f} dB"),
        _row("BER", format_ber(result.ber)),
        _row("Bandwidth", f"{result.bandwidth_hz / 1e6:.4f} MHz"),
        _row("C/N", f"{result.cn_db:.2f} dB"),
        _row("Received power", f"{result.received_dbm:.2f} dBm"),
    ]
    return "\n".join(lines)
```

- [ ] **Step 5: Run the tests**

Run: `python verify_links_c3t3.py` then `python verify_link_budget_report_c3t3.py` then `python tests/check_comms_physics.py`.
Expected: `ALL_CHECKS_PASSED`, `ALL_CHECKS_PASSED`, `COMMS_PHYSICS_OK`. The 20×20 Auto timing check in `verify_links_c3t3.py` prints its time; it must stay under 50 ms (spec section 6).

- [ ] **Step 6: Commit**

```bash
rm -f verify_links_c3t3.py verify_link_budget_report_c3t3.py
git add fgcore/comms/links.py fgcore/comms/report.py
git commit -m "feat(comms): per-tick link evaluation with relays, and the Link Budget text

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Storage and reference rules (scenario version 4, antenna links, renames, paste, library)

**Files:**
- Modify: `fgcore/mapping/scenario.py` (lines 32-33), `fgcore/gui/main_window.py` (the attachment helpers around lines 4554-4940 and the scenario-load helpers around lines 7819-7884), `fgcore/gui/widgets/attachment_property_pages.py` (`AttachmentBinding.validation_errors`)
- Test: `SCRATCH\verify_comm_storage_c3t4.py`

**Interfaces:**
- Consumes:
  - Task 2: `antenna_settings_holder`, `comm_antenna`, `resolve_antenna`, `TransmitterSettings`, `ReceiverSettings`, `target_marker_id`, `MODEL_SECTOR`.
  - Task 3: `fgcore.comms.links.owner_ref`.
- Produces (MainWindow):
  - `_name_taken(owner_marker_id, name, exclude_id, kind=AttachmentType.ANTENNA) -> bool`. It replaces `_antenna_name_taken`, and every caller is updated.
  - `_with_antenna(attachment, antenna, antenna_link) -> Attachment` (static).
  - `_embeddable_antenna(attachment, source) -> AntennaSettings` (static).
  - `_renamed_references(old, new_name) -> list[Attachment]`.
  - `_antenna_users`, `_antennas_in`, `_settle_antenna_link`, `_copy_attachment`, `_library_copy`, `_repair_dangling_links` and `_remove_attachment` now cover radars, transmitters and receivers.
  - `_remap_sensor_targets` also remaps receiver `link_from` owners.
  - `scenario.SCHEMA_VERSION == 4`.

Rules (spec 1.4, plan rulings 2, 3 and 6):
- **Antenna links:** a Transmitter's or Receiver's `antenna_link` follows exactly C2's radar rules: rename re-points it, delete embeds a copy, paste and library embed the resolved antenna, and scenario load repairs a dangling one. A comm attachment never embeds a legacy sector antenna; `comm_antenna()` takes its place, because a sector antenna has no gain of its own.
- **Names:** Antenna, Transmitter and Receiver names are unique per owner **and type**, checked on rename only.
- **Renames:**
  - Renaming a Transmitter updates every Receiver (on any owner) whose `link_from` names it.
  - Renaming a Receiver updates every Transmitter on its owner whose `relay_of` names it.
  - The renamed attachment and every changed reference are written in one transaction (`update_attachments`).
- **Deleting** a Transmitter or Receiver leaves references to it dangling. Task 3's evaluator then shows "no transmitter" or "relay input missing".
- **Scenario load:** `link_from` owners `"marker:<old id>"` are remapped through the file's `save_id`s. An id that isn't in the file becomes `"marker:0"`, which never resolves. `"sut"` stays as it is.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_comm_storage_c3t4.py`:

```python
"""C3a Task 4: Transmitter/Receiver storage, names, renames, antenna links, paste, library, scenario v4."""
import copy
import json
import os
import sys
import tempfile
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
WARNINGS = []
QMessageBox.warning = staticmethod(lambda *a, **k: WARNINGS.append(a[2]) or QMessageBox.Ok)
QUESTIONS = []
QMessageBox.question = staticmethod(lambda *a, **k: QUESTIONS.append(a[2]) or QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments import library as attachment_library
from fgcore.attachments.model import (
    MODEL_GAUSSIAN, AntennaSettings, Attachment, AttachmentType, ReceiverSettings, TransmitterSettings,
    comm_antenna, sector_antenna,
)
from fgcore.gui.widgets.object_browser_panel import SUT_OBJECT_ID
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping import scenario
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

assert scenario.SCHEMA_VERSION == 4 and scenario.SUPPORTED_SCHEMA_VERSIONS == (1, 2, 3, 4)

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3a", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
store = window._marker_store
TX, RX, ANT = AttachmentType.TRANSMITTER, AttachmentType.RECEIVER, AttachmentType.ANTENNA


def platform(name, lat):
    return window._on_emitter_added(lat, 77.40, MarkerKind.EMITTER_STATIC, name, 50.0, 10.0, None, None, None, None,
                                    None, altitude_ft=0.0)


def tx(owner, name, **kw):
    return store.add_attachment(Attachment(type=TX, name=name, owner_marker_id=owner,
                                           transmitter=TransmitterSettings(**kw)))


def rx(owner, name, **kw):
    return store.add_attachment(Attachment(type=RX, name=name, owner_marker_id=owner,
                                           receiver=ReceiverSettings(**kw)))


def fresh(attachment_id):
    return window._attachment_by_id(attachment_id)


p1, p2 = platform("P1", 28.60), platform("P2", 28.70)
dish = store.add_attachment(Attachment(type=ANT, name="Dish", owner_marker_id=p1,
                                       antenna=AntennaSettings(model=MODEL_GAUSSIAN)))
t1 = tx(p1, "Uplink", model="complex", antenna=None, antenna_link="Dish")
r_in = rx(p1, "Relay in")
t_relay = tx(p1, "Relay out", relay_of="Relay in")
r2 = rx(p2, "Ground", link_from={"owner": f"marker:{p1}", "name": "Uplink"})
window._reload_attachments()

# 1. Antenna users and carried antennas include transmitters and receivers.
assert [a.name for a in window._antenna_users(fresh(dish.id))] == ["Uplink"]
assert window._antennas_in(fresh(r_in.id)) == [comm_antenna()]
assert window._antennas_in(fresh(t1.id)) == []

# 2. Renames carry their references, in one transaction.
assert window._apply_attachment(replace(fresh(t1.id), name="Uplink A"))
assert fresh(r2.id).receiver.link_from == {"owner": f"marker:{p1}", "name": "Uplink A"}
assert window._apply_attachment(replace(fresh(r_in.id), name="Relay input"))
assert fresh(t_relay.id).transmitter.relay_of == "Relay input"
assert window._apply_attachment(replace(fresh(dish.id), name="Big dish"))
assert fresh(t1.id).transmitter.antenna_link == "Big dish"

# 3. Names are unique per owner and type, on rename.
WARNINGS.clear()
assert window._apply_attachment(replace(fresh(t_relay.id), name="Uplink A")) is False and WARNINGS, WARNINGS
assert "transmitter" in WARNINGS[0], WARNINGS
assert window._name_taken(p1, "Uplink A", None, TX) and not window._name_taken(p1, "Uplink A", None, RX)
assert window._name_taken(p1, "Big dish", None) and not window._name_taken(p2, "Big dish", None)

# 4. Deleting the antenna embeds a copy in the transmitter that linked to it.
QUESTIONS.clear()
window._remove_attachment(dish.id)
assert "1 attachment uses this antenna" in QUESTIONS[0], QUESTIONS
up = fresh(t1.id).transmitter
assert up.antenna_link is None and up.antenna.model == MODEL_GAUSSIAN

# 5. Copy/paste a linked receiver onto P2 (no such antenna there): the resolved antenna is embedded.
dish2 = store.add_attachment(Attachment(type=ANT, name="Dish 2", owner_marker_id=p1,
                                        antenna=AntennaSettings(model=MODEL_GAUSSIAN, beamwidth_az_deg=7.0)))
r_linked = rx(p1, "Linked rx", antenna=None, antenna_link="Dish 2")
window._reload_attachments()
window._copy_attachment(r_linked.id)
window._paste_attachment(p2)
pasted = next(a for a in window._attachments_by_owner[p2] if a.name.startswith("Linked rx"))
assert pasted.receiver.antenna_link is None and pasted.receiver.antenna.beamwidth_az_deg == 7.0, pasted
# A comm attachment never embeds a legacy sector antenna: comm_antenna() replaces it.
old_sector = store.add_attachment(Attachment(type=ANT, name="Sector", owner_marker_id=p1,
                                             antenna=sector_antenna(90.0, 60.0)))
t_sec = tx(p1, "Sector tx", antenna=None, antenna_link="Sector")
window._reload_attachments()
window._copy_attachment(t_sec.id)
window._paste_attachment(p2)
pasted = next(a for a in window._attachments_by_owner[p2] if a.name.startswith("Sector tx"))
assert pasted.transmitter.antenna == comm_antenna(), pasted.transmitter.antenna

# 6. Save to Library embeds a linked comm attachment's antenna; a dangling link gets comm_antenna().
attachment_library.LIBRARY_DIR = Path(TMP) / "library"
lib_path = Path(TMP) / "library" / "rx.fcatt.json"
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(lib_path), ""))
window._save_attachment_to_library(r_linked.id)
saved = json.loads(lib_path.read_text(encoding="utf-8"))["attachment"]
assert saved["receiver"]["antenna_link"] is None and saved["receiver"]["antenna"]["beamwidth_az_deg"] == 7.0
assert fresh(r_linked.id).receiver.antenna_link == "Dish 2", "saving must not change the stored receiver"
stored = window._attach_copy(SUT_OBJECT_ID, Attachment(type=TX, name="Lib tx", transmitter=TransmitterSettings(
    antenna=None, antenna_link="Nowhere")))
assert stored.transmitter.antenna_link is None and stored.transmitter.antenna == comm_antenna()

# 7. Scenario version 4 round trip: link_from owners follow the platforms' new ids; "sut" is kept; an
#    owner the file doesn't contain becomes "marker:0"; relay_of and names are kept.
sut_tx = tx(None, "SUT link")
rx(p2, "From SUT", link_from={"owner": "sut", "name": "SUT link"})
rx(p2, "From nowhere", link_from={"owner": "marker:99999", "name": "X"})
window._reload_attachments()
data = window._build_scenario_data()
assert data["schema_version"] == 4
path = Path(TMP) / "v4.json"
path.write_text(json.dumps(data), encoding="utf-8")
assert window.open_scenario_file(str(path))
new_p1 = next(m for m in store.load_all() if m.name == "P1").id
new_p2 = next(m for m in store.load_all() if m.name == "P2").id
on_p2 = {a.name: a for a in window._attachments_by_owner[new_p2]}
assert on_p2["Ground"].receiver.link_from == {"owner": f"marker:{new_p1}", "name": "Uplink A"}, on_p2["Ground"]
assert on_p2["From SUT"].receiver.link_from == {"owner": "sut", "name": "SUT link"}
assert on_p2["From nowhere"].receiver.link_from == {"owner": "marker:0", "name": "X"}
on_p1 = {a.name: a for a in window._attachments_by_owner[new_p1]}
assert on_p1["Relay out"].transmitter.relay_of == "Relay input"
assert any(a.name == "SUT link" for a in window._attachments_by_owner[None])

# 8. A dangling comm antenna link in a file gets comm_antenna(); a version 3 file still loads.
dangling = copy.deepcopy(data)
entry = next(e for e in dangling["emitters"] if e["name"] == "P1")
relay = next(d for d in entry["attachments"] if d["name"] == "Relay out")
relay["transmitter"]["antenna"], relay["transmitter"]["antenna_link"] = None, "Nowhere"
path3 = Path(TMP) / "dangling.json"
path3.write_text(json.dumps(dangling), encoding="utf-8")
assert window.open_scenario_file(str(path3))
p1_now = next(m for m in store.load_all() if m.name == "P1").id
relay_now = next(a for a in window._attachments_by_owner[p1_now] if a.name == "Relay out")
assert relay_now.transmitter.antenna == comm_antenna() and relay_now.transmitter.antenna_link is None
v3 = copy.deepcopy(data)
v3["schema_version"] = 3
for entry in v3["emitters"]:
    entry["attachments"] = [d for d in entry["attachments"] if d["type"] not in ("transmitter", "receiver")]
v3["sut_attachments"] = [d for d in v3["sut_attachments"] if d["type"] not in ("transmitter", "receiver")]
path4 = Path(TMP) / "v3.json"
path4.write_text(json.dumps(v3), encoding="utf-8")
assert window.open_scenario_file(str(path4))

# 9. Deleting a transmitter leaves the receiver's link_from as written (shown later as "no transmitter").
assert window.open_scenario_file(str(path))
p1_id = next(m for m in store.load_all() if m.name == "P1").id
p2_id = next(m for m in store.load_all() if m.name == "P2").id
uplink = next(a for a in window._attachments_by_owner[p1_id] if a.name == "Uplink A")
window._remove_attachment(uplink.id)
ground = next(a for a in window._attachments_by_owner[p2_id] if a.name == "Ground")
assert ground.receiver.link_from == {"owner": f"marker:{p1_id}", "name": "Uplink A"}
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `cp "$SCRATCH/verify_comm_storage_c3t4.py" . && python verify_comm_storage_c3t4.py`
Expected: `AssertionError` on the first line that checks `SCHEMA_VERSION == 4`.

- [ ] **Step 3: Scenario version 4**

In `fgcore/mapping/scenario.py` replace lines 32-33 with:

```python
SCHEMA_VERSION = 4
SUPPORTED_SCHEMA_VERSIONS = (1, 2, 3, 4)
```

and extend the comment above them (if there is one listing what each version added) with: "4: Transmitter and Receiver attachments (C3a); a receiver's `link_from` owner is `"sut"` or `"marker:<save_id>"`."

- [ ] **Step 4: MainWindow helpers**

In `fgcore/gui/main_window.py` add `antenna_settings_holder` and `comm_antenna` to the existing `from fgcore.attachments.model import (...)` block, together with `MODEL_SECTOR` if it isn't imported yet. Add `from fgcore.comms.links import owner_ref` next to the other `fgcore` imports. Add a module constant next to the other module-level constants:

```python
# Attachment types whose names other attachments refer to (an Antenna by
# antenna_link, a Transmitter by link_from, a Receiver by relay_of): their
# names are unique per owner and type, and renaming one re-points every
# reference to it (C2 spec 1.3, C3 spec 1.4).
_REFERENCED_TYPES = (AttachmentType.ANTENNA, AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)
```

Replace `_antenna_name_taken` with `_name_taken`, and update its callers (`_settle_antenna_link`, `_apply_attachment`, `_build_attachment_properties_window`):

```python
    def _name_taken(
        self, owner_marker_id: int | None, name: str, exclude_id: int | None,
        kind: AttachmentType = AttachmentType.ANTENNA,
    ) -> bool:
        """True when the owner already has an attachment of type kind
        called name, other than the attachment exclude_id (the one being
        renamed). Antenna, Transmitter and Receiver names are unique per
        owner and type (C2 spec 1.3, C3 plan ruling 6), because
        antenna_link, link_from and relay_of name them."""
        return any(
            a.type is kind and a.name == name and a.id != exclude_id
            for a in self._attachments_by_owner.get(owner_marker_id, [])
        )
```

Replace `_antenna_users`:

```python
    def _antenna_users(self, antenna_attachment: Attachment) -> list[Attachment]:
        """The radars, transmitters and receivers on the antenna's owner
        whose antenna_link names it, in list order."""
        return [
            a for a in self._attachments_by_owner.get(antenna_attachment.owner_marker_id, [])
            if (holder := antenna_settings_holder(a)) is not None and holder.antenna_link == antenna_attachment.name
        ]
```

Replace `_antennas_in`:

```python
    @staticmethod
    def _antennas_in(attachment: Attachment) -> list[AntennaSettings]:
        """The antenna settings an attachment carries: an Antenna's own
        settings, or the embedded antenna of a radar, transmitter or
        receiver. Empty for a linked one (its antenna lives in the Antenna
        attachment) and for sensors."""
        if attachment.type is AttachmentType.ANTENNA:
            return [attachment.antenna]
        holder = antenna_settings_holder(attachment)
        if holder is not None and holder.antenna is not None:
            return [holder.antenna]
        return []
```

Add, next to `_antennas_in`:

```python
    @staticmethod
    def _with_antenna(attachment: Attachment, antenna: AntennaSettings | None, antenna_link: str | None) -> Attachment:
        """A copy of a radar, transmitter or receiver whose settings hold
        antenna and antenna_link instead (exactly one of them set). The
        settings field is named after the type's value ("radar",
        "transmitter", "receiver")."""
        holder = antenna_settings_holder(attachment)
        return replace(attachment, **{attachment.type.value: replace(holder, antenna=antenna, antenna_link=antenna_link)})

    @staticmethod
    def _embeddable_antenna(attachment: Attachment, source: AntennaSettings | None) -> AntennaSettings:
        """The antenna a linked radar, transmitter or receiver embeds in
        place of its link: a copy of source (the antenna the link resolved
        to) or, with no source, the type's default - default_antenna() for
        a radar, comm_antenna() (isotropic) for a transmitter or receiver.
        A transmitter or receiver never embeds a legacy sector antenna,
        which has no gain of its own: comm_antenna() replaces it."""
        is_radar = attachment.type is AttachmentType.RADAR
        if source is not None and (is_radar or source.model != MODEL_SECTOR):
            return copy.deepcopy(source)
        return default_antenna() if is_radar else comm_antenna()
```

Replace `_settle_antenna_link`:

```python
    def _settle_antenna_link(
        self, attachment: Attachment, owner_marker_id: int | None, source_antenna: AntennaSettings | None = None,
    ) -> str | None:
        """C2 spec 1.3 / plan ruling 15, C3 ruling 3: a radar, transmitter
        or receiver linked to an antenna name its new owner has no Antenna
        of gets an embedded antenna instead (_embeddable_antenna: a copy of
        source_antenna, the antenna a clipboard copy resolved to, when
        given, else the type's default). Changes attachment in place and
        returns the status-bar note describing the substitution, or None
        when nothing changed (no antenna link, or the owner has that
        antenna)."""
        holder = antenna_settings_holder(attachment)
        if holder is None or holder.antenna_link is None:
            return None
        if self._name_taken(owner_marker_id, holder.antenna_link, None):
            return None
        missing = holder.antenna_link
        holder.antenna = self._embeddable_antenna(attachment, source_antenna)
        holder.antenna_link = None
        what = f"a copy of antenna '{missing}'" if source_antenna is not None else "the default antenna"
        return f"{self._owner_label(owner_marker_id)} has no antenna '{missing}', so '{attachment.name}' got {what}."
```

In `_copy_attachment`, replace the linked-radar block with:

```python
        # A linked radar, transmitter or receiver also carries a copy of the
        # antenna it resolves to now, so a paste onto an owner without that
        # antenna can embed it.
        self._attachment_clipboard_antenna = None
        holder = antenna_settings_holder(attachment)
        if holder is not None and holder.antenna_link is not None:
            source = resolve_antenna(attachment, self._attachments_by_owner.get(attachment.owner_marker_id, []))
            if source is not None:
                self._attachment_clipboard_antenna = antenna_to_dict(source)
```

Replace `_library_copy`:

```python
    def _library_copy(self, attachment: Attachment) -> Attachment:
        """What Save to Library writes (C2 plan ruling 16): the attachment
        itself, except that a linked radar, transmitter or receiver is
        written with its antenna embedded (_embeddable_antenna of the
        antenna it resolves to, or the type's default when the link
        dangles), so the file never depends on an antenna that isn't in
        it. The stored attachment is not changed."""
        holder = antenna_settings_holder(attachment)
        if holder is None or holder.antenna_link is None:
            return attachment
        resolved = resolve_antenna(attachment, self._attachments_by_owner.get(attachment.owner_marker_id, []))
        return self._with_antenna(attachment, self._embeddable_antenna(attachment, resolved), None)
```

Replace `_apply_attachment` and add `_renamed_references` after it:

```python
    def _apply_attachment(self, attachment: Attachment) -> bool:
        """A Properties window's Apply, an Object Browser toggle or a
        rename. An Antenna, Transmitter or Receiver whose new name is
        already used by another of the same type on the same owner is
        refused: a warning says so and nothing is stored (returns False).
        Renaming one also re-points everything that names it
        (_renamed_references); the attachment and those references are
        written in one database transaction (C2 spec 1.3, C3 spec 1.4).
        Returns True when stored."""
        old = self._attachment_by_id(attachment.id)
        renamed = old is None or old.name != attachment.name
        # Only a rename is checked, so a hand-edited file's duplicate
        # names (C2 ruling 17) can still be toggled or edited.
        if (attachment.type in _REFERENCED_TYPES and renamed
                and self._name_taken(attachment.owner_marker_id, attachment.name, attachment.id, attachment.type)):
            QMessageBox.warning(
                self, "Name in use",
                f'{self._owner_label(attachment.owner_marker_id)} already has a '
                f'{attachment.type.display_name.lower()} named "{attachment.name}". Choose another name.',
            )
            return False
        changed = [attachment]
        if old is not None and renamed:
            changed += self._renamed_references(old, attachment.name)
        self._marker_store.update_attachments(changed)
        self._reload_attachments()
        self._set_scenario_modified(True)
        return True

    def _renamed_references(self, old: Attachment, new_name: str) -> list[Attachment]:
        """Copies of every attachment that names old, re-pointed at
        new_name: for an Antenna, the radars, transmitters and receivers
        on its owner linked to it (antenna_link); for a Transmitter, every
        Receiver on any owner whose link_from names it; for a Receiver,
        every Transmitter on its owner relaying it (relay_of). Empty for
        any other type."""
        if old.type is AttachmentType.ANTENNA:
            return [self._with_antenna(user, None, new_name) for user in self._antenna_users(old)]
        if old.type is AttachmentType.TRANSMITTER:
            reference = {"owner": owner_ref(old.owner_marker_id), "name": old.name}
            return [
                replace(a, receiver=replace(a.receiver, link_from={"owner": reference["owner"], "name": new_name}))
                for attachments in self._attachments_by_owner.values() for a in attachments
                if a.type is AttachmentType.RECEIVER and a.receiver.link_from == reference
            ]
        if old.type is AttachmentType.RECEIVER:
            return [
                replace(a, transmitter=replace(a.transmitter, relay_of=new_name))
                for a in self._attachments_by_owner.get(old.owner_marker_id, [])
                if a.type is AttachmentType.TRANSMITTER and a.transmitter.relay_of == old.name
            ]
        return []
```

In `_remove_attachment`, replace the users text and the embedding:

```python
        if users:
            count = len(users)
            noun = "radar" if all(a.type is AttachmentType.RADAR for a in users) else "attachment"
            text += (f"\n\n{count} {noun}{'s' if count != 1 else ''} use{'s' if count == 1 else ''} this antenna. "
                     f"Their antennas will become embedded copies.")
```

```python
        if users:
            # Each linked radar, transmitter or receiver gets its own copy of
            # the antenna (comm_antenna() instead of a legacy sector antenna
            # for a transmitter or receiver), written in one transaction,
            # before the antenna itself is deleted.
            self._marker_store.update_attachments([
                self._with_antenna(user, self._embeddable_antenna(user, attachment.antenna), None) for user in users
            ])
```

Update its docstring's "those radars" to "those radars, transmitters and receivers".

In `_build_attachment_properties_window`, replace the antenna-only `name_taken` line with:

```python
        if attachment.type in _REFERENCED_TYPES:
            binding.name_taken = lambda name: self._name_taken(
                attachment.owner_marker_id, name, attachment.id, attachment.type)
```

- [ ] **Step 5: Scenario-load helpers**

In `_remap_sensor_targets`, inside the `for attachment in ...` loop, after the antenna loop and before the `if attachment_to_dict(attachment) != before:` line, add:

```python
            # A receiver's link_from owner (spec 1.4, plan ruling 2):
            # "marker:<saved id>" becomes the reloaded platform's id; an id
            # the file didn't contain becomes "marker:0", which never
            # resolves (database ids start at 1), so the receiver shows "no
            # transmitter" instead of silently picking another one. "sut"
            # is left alone. A new dict is assigned, so `before` keeps the
            # old one to compare with.
            link = attachment.receiver.link_from if attachment.type is AttachmentType.RECEIVER else None
            old_id = target_marker_id(link["owner"]) if link is not None else None
            if old_id is not None:
                attachment.receiver.link_from = {**link, "owner": f"marker:{new_ids_by_save_id.get(old_id, 0)}"}
```

Add to its docstring: "A receiver's link_from owner is remapped the same way; an id the file didn't contain becomes "marker:0"."

Replace the loop in `_repair_dangling_links`:

```python
        for attachment in stored:
            holder = antenna_settings_holder(attachment)
            if holder is not None and holder.antenna_link is not None and (
                attachment.owner_marker_id, holder.antenna_link
            ) not in antennas:
                holder.antenna, holder.antenna_link = self._embeddable_antenna(attachment, None), None
                repaired.append(attachment)
```

Change its docstring's "every radar whose antenna_link" to "every radar, transmitter or receiver whose antenna_link", and "gets the default antenna embedded" to "gets its type's default antenna embedded".

- [ ] **Step 6: The Properties window's name check message**

In `fgcore/gui/widgets/attachment_property_pages.py`, `AttachmentBinding.validation_errors`, replace the message line with:

```python
            errors["name"] = (f"Another {self._attachment.type.display_name.lower()} on this platform "
                              f"already has this name.")
```

- [ ] **Step 7: Run the test, the C2 link scripts and the regression check**

Run: `python verify_comm_storage_c3t4.py`. Expected: `ALL_CHECKS_PASSED`.

Then from SCRATCH: `verify_antenna_links_c2t7.py`, `verify_scenario_v2_c1t5.py`, `verify_attachment_storage_c1t3.py`, `verify_browser_library_c1t9.py`, `verify_final_fixes_c2.py`. Expected: `ALL_CHECKS_PASSED` each. These are test-side updates (ruling 11). Make them in the **SCRATCH copies**, and list every changed line in your report:
- `_antenna_name_taken(owner, name, exclude)` becomes `_name_taken(owner, name, exclude)`.
- `SCHEMA_VERSION == 3` / `(1, 2, 3)` become `4` / `(1, 2, 3, 4)`.
- A data `["schema_version"] == 3` check becomes `4`.

Then the regression check from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 8: Commit**

```bash
rm -f verify_comm_storage_c3t4.py
git add fgcore/mapping/scenario.py fgcore/gui/main_window.py fgcore/gui/widgets/attachment_property_pages.py
git commit -m "feat(comms): storage and reference rules for transmitters and receivers, scenario version 4

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: The tick: link evaluation, map lines and the Show Comm Links toggle

**Files:**
- Modify: `fgcore/gui/main_window.py` (`__init__` state next to `self._attachment_readouts` at about line 1189; signals at about line 879; View menu at about line 1750; `_coverage_wedges` about line 3713; `_update_los_readings` about lines 3970 and 4149; `_disconnect`; `_clear_scenario_objects`)
- Modify: `fgcore/gui/widgets/map_view.py`, `fgcore/settings_store.py`
- Test: `SCRATCH\verify_comm_tick_c3t5.py`

**Interfaces:**
- Consumes: Task 3's `evaluate_links`, `LinkTick`, `LinkLine`; `fgcore.los.engine.check_access_from_mask` / `check_access_straight_line` (their result has `.visible`).
- Produces:
  - MainWindow:
    - `comm_links_updated = Signal()`, emitted after every link evaluation and every clear;
    - `self._link_tick: LinkTick | None` and `self._logged_invalid_link_ids: set[int]`;
    - `_update_comm_links(sut, placed, elevation_grid, now_s)` and `_clear_comm_links()`;
    - `self._show_comm_links_action`.
  - `fgcore.gui.widgets.map_view`: `CommLinkLine(lat1, lon1, lat2, lon2, status, blocked)` (frozen dataclass), `MapView.set_comm_links(lines)`, `MapView.set_show_comm_links(enabled)`; `MapView._comm_links` holds the current list.
  - `SettingsStore.get_show_comm_links() -> bool` (default True) and `set_show_comm_links(enabled)`.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_comm_tick_c3t5.py`. This is the MainWindow boilerplate for every later GUI test in this plan:

```python
"""C3a Task 5: comm links in the LOS tick, map lines, Show Comm Links, lifecycle clears."""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

import fgcore.gui.main_window as main_window_module
from fgcore.attachments.model import Attachment, AttachmentType, ReceiverSettings, TransmitterSettings, default_attachment
from fgcore.comms.link_budget import STATUS_DOWN, STATUS_UP
from fgcore.comms.links import REASON_TERRAIN, TX_TRANSMITTING
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3a", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
clock = [100.0]
window._sim_elapsed_clock.now = lambda: clock[0]
store = window._marker_store
UPDATES = []
window.comm_links_updated.connect(lambda: UPDATES.append(1))


def platform(name, lat, lon):
    # Facilities inside the bundled Delhi elevation grid.
    return window._on_emitter_added(lat, lon, MarkerKind.EMITTER_STATIC, name, 50.0, 10.0, None, None, None, None,
                                    None, altitude_ft=0.0)


def connect_sut():
    window._last_aircraft_position = (28.60, 77.20)
    window._last_aircraft_altitude_ft = 8000.0
    window._last_aircraft_heading_deg = 30.0


def tick(t=100.0):
    clock[0] = t
    window._last_sut_sample_received_at = time.time()
    window._update_los_readings()
    return window._link_tick


f1, f2 = platform("F1", 28.60, 77.40), platform("F2", 28.60, 77.60)
connect_sut()
before = tick()
# No transmitters or receivers: an empty tick, no lines.
assert before is not None and before.results == {} and before.lines == [], before
assert window._map_panel.map_view._comm_links == []

# 1. Insert Default pair (about 20 km apart): Up, with a better margin than the 100 km example's 17.6 dB.
t1 = window._attach_copy(f1, default_attachment(AttachmentType.TRANSMITTER, None, None, []))
r2 = window._attach_copy(f2, default_attachment(AttachmentType.RECEIVER, None, None, []))
UPDATES.clear()
lt = tick(101.0)
assert UPDATES, "comm_links_updated must fire after a tick"
res = lt.results[r2.id]
assert res.status == STATUS_UP and res.margin_db > 17.6 and res.source_id == t1.id, res
assert lt.transmitters[t1.id] == TX_TRANSMITTING
lines = window._map_panel.map_view._comm_links
assert len(lines) == 1 and lines[0].status == STATUS_UP and not lines[0].blocked, lines
assert abs(lines[0].lat1 - 28.60) < 1e-6 and abs(lines[0].lon1 - 77.40) < 1e-6
assert abs(lines[0].lon2 - 77.60) < 1e-6

# 2. Terrain-blocked: patch both LOS checks to "not visible" -> Down: terrain, a dashed (blocked) line.
real_mask, real_line = main_window_module.check_access_from_mask, main_window_module.check_access_straight_line
main_window_module.check_access_from_mask = lambda *a, **k: SimpleNamespace(
    visible=False, slant_range_km=20.0, azimuth_deg=0.0)
main_window_module.check_access_straight_line = lambda *a, **k: SimpleNamespace(
    visible=False, slant_range_km=20.0, azimuth_deg=0.0)
res = tick(102.0).results[r2.id]
main_window_module.check_access_from_mask, main_window_module.check_access_straight_line = real_mask, real_line
assert res.status == STATUS_DOWN and res.reason == REASON_TERRAIN, res
assert window._map_panel.map_view._comm_links[0].blocked

# 3. A comm-only SUT does not turn "SUT detects" from "--" into "No" (only radars and sensors detect).
window._attach_copy(-1, default_attachment(AttachmentType.TRANSMITTER, None, None, ["Transmitter 1"]))
tick(103.0)
assert f1 not in window._sut_detects_by_marker_id, window._sut_detects_by_marker_id
# Coverage wedges skip transmitters and receivers (they have no field of view): before the fix this
# raised AttributeError on attachment.sensor.pointing.
assert window._coverage_wedges() == [], window._coverage_wedges()

# 4. Relay chain SUT -> F1 (bent pipe) -> F2, then regenerative.
sut_tx = next(a for a in window._attachments_by_owner[None] if a.type is AttachmentType.TRANSMITTER)
relay_in = window._attach_copy(f1, Attachment(type=AttachmentType.RECEIVER, name="Relay in", receiver=ReceiverSettings(
    link_from={"owner": "sut", "name": sut_tx.name})))
relay_out = window._attach_copy(f1, Attachment(type=AttachmentType.TRANSMITTER, name="Relay out",
                                               transmitter=TransmitterSettings(frequency_mhz=2000.0, relay_of="Relay in")))
end = window._attach_copy(f2, Attachment(type=AttachmentType.RECEIVER, name="End", receiver=ReceiverSettings(
    link_from={"owner": f"marker:{f1}", "name": "Relay out"})))
lt = tick(104.0)
chain = lt.results[end.id]
assert len(chain.hops) == 2 and chain.hops[0].transmitter_owner is None, chain
assert len(window._map_panel.map_view._comm_links) >= 3   # default pair + two chain hops

# 5. Show Comm Links: stored setting, default on; the action drives the map.
assert window._settings_store.get_show_comm_links() is True
assert window._show_comm_links_action.isChecked()
window._show_comm_links_action.setChecked(False)
assert window._map_panel.map_view._show_comm_links is False and window._settings_store.get_show_comm_links() is False
window._show_comm_links_action.setChecked(True)
assert window._settings_store.get_show_comm_links() is True

# 6. Disconnect clears results and lines (and fires comm_links_updated); Close/New clears them too.
UPDATES.clear()
window._disconnect()
assert window._link_tick is None and window._map_panel.map_view._comm_links == [] and UPDATES
connect_sut()
tick(105.0)
assert window._link_tick is not None
UPDATES.clear()
window._clear_scenario_objects()
assert window._link_tick is None and window._map_panel.map_view._comm_links == [] and UPDATES

# 7. Tick time: 20 transmitters x 20 receivers on 40 platforms adds less than 50 ms.
ids = []
for i in range(40):
    lat, lon = 28.50 + (i % 8) * 0.03, 77.20 + (i // 8) * 0.06
    mid = platform(f"P{i}", lat, lon)
    kind = AttachmentType.TRANSMITTER if i < 20 else AttachmentType.RECEIVER
    window._attach_copy(mid, default_attachment(kind, None, None, []))
connect_sut()
tick(106.0)   # warm the Az-El mask cache
t0 = time.perf_counter()
tick(107.0)
with_links = time.perf_counter() - t0
saved = window._attachments_by_owner
window._attachments_by_owner = {k: [a for a in v if a.type not in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)]
                                for k, v in saved.items()}
t0 = time.perf_counter()
tick(108.0)
without_links = time.perf_counter() - t0
window._attachments_by_owner = saved
print(f"tick with links {with_links * 1000:.1f} ms, without {without_links * 1000:.1f} ms")
assert with_links - without_links < 0.05
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `cp "$SCRATCH/verify_comm_tick_c3t5.py" . && python verify_comm_tick_c3t5.py`
Expected: `AttributeError: 'MainWindow' object has no attribute 'comm_links_updated'`.

- [ ] **Step 3: Settings**

In `fgcore/settings_store.py` add `_SHOW_COMM_LINKS_KEY = "show_comm_links"` to the key constants, and next to the other boolean getters:

```python
    def get_show_comm_links(self) -> bool:
        """View > Show Comm Links (C3 spec 3.4): whether the 2D map draws
        communication links. On by default, so anything but a stored "0"
        reads True."""
        return self._get(_SHOW_COMM_LINKS_KEY) != "0"

    def set_show_comm_links(self, enabled: bool) -> None:
        self._set(_SHOW_COMM_LINKS_KEY, "1" if enabled else "0")
```

- [ ] **Step 4: Map lines**

In `fgcore/gui/widgets/map_view.py`:
- Import `STATUS_DOWN`, `STATUS_MARGINAL` and `STATUS_UP` from `fgcore.comms.link_budget`.
- After the `CoverageWedge` dataclass add:

```python
# Comm link line colours by status (C3 spec 3.4): green Up, amber
# Marginal, red Down; alpha as the sweep line.
_COMM_LINK_RGB = {STATUS_UP: (90, 230, 130), STATUS_MARGINAL: (255, 200, 60), STATUS_DOWN: (255, 90, 90)}


@dataclass(frozen=True)
class CommLinkLine:
    """One communication-link hop for the 2D map: a line from the
    transmitter's owner (lat1, lon1) to the receiver's owner (lat2,
    lon2), coloured by the receiver's status ("Up", "Marginal", "Down")
    and dashed when terrain blocks the hop."""
    lat1: float
    lon1: float
    lat2: float
    lon2: float
    status: str
    blocked: bool
```

- In `MapView.__init__`, next to `self._show_coverage = True`, add `self._comm_links: list[CommLinkLine] = []` and `self._show_comm_links = True`.
- After `_paint_coverage_wedges` add:

```python
    def set_comm_links(self, lines: list[CommLinkLine]) -> None:
        """Replaces the comm link lines (MainWindow sends them every
        line-of-sight tick, and an empty list when links are cleared).
        Drawn on top of the cached static layer, so no static rebuild is
        needed."""
        self._comm_links = list(lines)
        self.update()

    def set_show_comm_links(self, enabled: bool) -> None:
        """View > Show Comm Links."""
        self._show_comm_links = enabled
        self.update()

    def _paint_comm_links(self, painter: QPainter) -> None:
        """Each link hop as a 2-pixel line between its two ends' map
        positions, in its status colour (an unknown status draws red),
        dashed when terrain blocks it."""
        for line in self._comm_links:
            rgb = _COMM_LINK_RGB.get(line.status, _COMM_LINK_RGB[STATUS_DOWN])
            pen = QPen(QColor(*rgb, _SWEEP_LINE_ALPHA), 2)
            if line.blocked:
                pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            painter.drawLine(self._to_pixel(line.lat1, line.lon1), self._to_pixel(line.lat2, line.lon2))
```

- In `paintEvent`, right after the `if self._show_coverage: self._paint_coverage_wedges(painter)` lines, add:

```python
        if self._show_comm_links and self._comm_links:
            self._paint_comm_links(painter)
```

(If `Qt` is not yet imported in `map_view.py`, add it to the existing `from PySide6.QtCore import ...` line.)

- [ ] **Step 5: MainWindow state, signal and the View toggle**

1. Next to `attachments_changed = Signal()` (about line 879) add:

```python
    # Emitted after every comm link evaluation and every clear of the
    # link results; Receiver Performance pages and Link Budget windows
    # refresh from self._link_tick on it.
    comm_links_updated = Signal()
```

2. Next to `self._attachment_readouts: dict[int, AttachmentReadout] = {}` (about line 1189) add:

```python
        # The latest comm link evaluation (fgcore.comms.links.LinkTick), None
        # before the first tick with SUT telemetry and after a disconnect or
        # Close/New; and the receiver ids already logged as "invalid values".
        self._link_tick: LinkTick | None = None
        self._logged_invalid_link_ids: set[int] = set()
```

3. Add the imports: `from fgcore.comms.links import LinkTick, evaluate_links, owner_ref` (merge with Task 4's `owner_ref` import), and `CommLinkLine` to the existing `from fgcore.gui.widgets.map_view import ...` line.

4. In the View menu, right after the `self._show_coverage_action...toggled.connect(...)` line, add:

```python
        self._show_comm_links_action = view.addAction("Show Comm Links")
        self._show_comm_links_action.setCheckable(True)
        self._show_comm_links_action.setChecked(self._settings_store.get_show_comm_links())
        self._show_comm_links_action.setToolTip(
            "Communication links as lines on the 2D map: green Up, amber Marginal, red Down, dashed when "
            "terrain blocks them")
        self._map_panel.map_view.set_show_comm_links(self._show_comm_links_action.isChecked())
        self._show_comm_links_action.toggled.connect(self._on_show_comm_links_toggled)
```

and the slot, next to other View slots:

```python
    def _on_show_comm_links_toggled(self, enabled: bool) -> None:
        """View > Show Comm Links: shows or hides the map's link lines and
        remembers the choice (C3 plan ruling 8)."""
        self._map_panel.map_view.set_show_comm_links(enabled)
        self._settings_store.set_show_comm_links(enabled)
```

If `self._settings_store` is not yet assigned when the View menu is built, move these lines to the first place after both exist and say so in your report.

- [ ] **Step 6: The tick**

1. In `_update_los_readings`, the line `sut_attachments = self._attachments_by_owner.get(None, [])` becomes:

```python
            # The SUT's detecting attachments (radars, sensors, antennas as
            # before); its transmitters and receivers detect nothing, so a
            # comm-only SUT leaves "SUT detects" at "--" as it was.
            sut_attachments = [a for a in self._attachments_by_owner.get(None, [])
                               if a.type not in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)]
```

2. Right after `self._sweep_tracker.prune_untouched()` add:

```python
            # Communication links (C3 spec 2.10), after radars and sensors,
            # over the same end states.
            self._update_comm_links(sut, placed, elevation_grid, now_s)
```

3. Add these methods after `_update_los_readings`:

```python
    def _update_comm_links(
        self, sut: EndState, placed: list[tuple[MapMarker, EndState]], elevation_grid, now_s: float,
    ) -> None:
        """Every communication link this tick (fgcore.comms.links.
        evaluate_links) over the SUT (owner None) and every placed
        platform, kept in self._link_tick, drawn on the map and announced
        with comm_links_updated. Line of sight between two owners: when
        either is a ground or sea platform, its cached Az-El mask reading
        toward the other end, as the radar path uses; between the SUT and
        an aircraft, or two aircraft, the straight-line terrain check. A
        receiver whose values the maths can't take is logged once (it
        reads Down: invalid values)."""
        owners: dict[int | None, EndState] = {None: sut}
        markers: dict[int, MapMarker] = {}
        for marker, state in placed:
            owners[marker.id] = state
            markers[marker.id] = marker

        def line_of_sight(owner_a, owner_b) -> bool:
            for observer, other in ((owner_a, owner_b), (owner_b, owner_a)):
                marker = markers.get(observer)
                if marker is not None and marker.kind is not MarkerKind.EMITTER_AIRBORNE:
                    end = owners[other]
                    mask = self._get_az_el_mask(marker, elevation_grid)
                    return check_access_from_mask(mask, end.lat, end.lon, end.height_m).visible
            a, b = owners[owner_a], owners[owner_b]
            return check_access_straight_line(
                a.lat, a.lon, a.height_m, b.lat, b.lon, b.height_m, elevation_grid,
            ).visible

        tick = evaluate_links(owners, self._attachments_by_owner, line_of_sight, now_s)
        for receiver_id in tick.invalid_ids - self._logged_invalid_link_ids:
            self._logged_invalid_link_ids.add(receiver_id)
            logger.warning("Comm link skipped for receiver id %s: invalid values", receiver_id)
        self._link_tick = tick
        self._map_panel.map_view.set_comm_links([
            CommLinkLine(owners[line.from_owner].lat, owners[line.from_owner].lon,
                         owners[line.to_owner].lat, owners[line.to_owner].lon, line.status, line.blocked)
            for line in tick.lines
        ])
        self.comm_links_updated.emit()

    def _clear_comm_links(self) -> None:
        """Forgets the comm link results and map lines (on disconnect and
        Close/New, spec 2.10), so the results table, the map, Receiver
        Performance pages and Link Budget windows read "--" until the next
        tick."""
        self._link_tick = None
        self._logged_invalid_link_ids.clear()
        self._map_panel.map_view.set_comm_links([])
        self.comm_links_updated.emit()
```

4. In `_coverage_wedges`, replace

```python
                if attachment.type is AttachmentType.ANTENNA:
                    continue
```

with

```python
                # Only radars and sensors have a coverage wedge; an Antenna,
                # Transmitter or Receiver draws nothing.
                if attachment.type not in (AttachmentType.RADAR, AttachmentType.SENSOR):
                    continue
```

and update its docstring's "Antenna attachments draw nothing" to "Antenna, Transmitter and Receiver attachments draw nothing".

5. In `_disconnect`, right after `self._sweep_tracker.clear()`, add `self._clear_comm_links()`. In `_clear_scenario_objects`, after `self._logged_dangling_link_ids.clear()`, add:

```python
        # And no comm link results or lines of the old scenario.
        self._clear_comm_links()
```

- [ ] **Step 7: Run the test, the C2 tick scripts and the regression check**

Run: `python verify_comm_tick_c3t5.py`. Expected: the timing line, then `ALL_CHECKS_PASSED`.

From SCRATCH run `verify_tick_antennas_c2t6.py`, `verify_los_attachments_c1t4.py`, `verify_wedges_library_c1t11.py` and `verify_workspace_smoke_t16.py`. Expected: `ALL_CHECKS_PASSED` each.

Then run the regression check from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 8: Commit**

```bash
rm -f verify_comm_tick_c3t5.py
git add fgcore/gui/main_window.py fgcore/gui/widgets/map_view.py fgcore/settings_store.py
git commit -m "feat(comms): evaluate comm links in the LOS tick, draw them on the map, Show Comm Links toggle

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Results table: link columns, comm child rows, the SUT row

**Files:**
- Modify: `fgcore/gui/widgets/emitters_panel.py` (`_TABLE_COLUMNS` about line 68, header tooltips about line 140, column constants about line 186, `refresh` about line 985, `_sync_platform_items`, `_fill_attachment_item`, `_on_item_double_clicked`, `_on_tree_context_menu`, the signals about line 618)
- Modify: `fgcore/gui/main_window.py` (`_refresh_emitters_panel` about line 3897)
- Test: `SCRATCH\verify_comm_results_c3t6.py`

**Interfaces:**
- Consumes:
  - Task 3: `LinkTick`, `format_ber`, `status_text`.
  - Task 5: `MainWindow._link_tick`.
- Produces:
  - `EmittersPanel.refresh(..., link_tick=None)` (new keyword).
  - `EmittersPanel.link_budget_requested = Signal(int)` (a receiver's attachment id). Task 10 connects it.
  - The column names `"Eb/N0 (dB)"`, `"BER"`, `"Margin (dB)"` and `"Link"`, appended at the end of `_TABLE_COLUMNS`.
  - A top-level SUT row whose marker-id data is `_SUT_ROW_ID = -1`.

Behaviour (spec 3.3, plan ruling 5):
- **A Receiver child row** fills these cells:
  - **Signal (dBm):** `LinkResult.received_dbm`, which is the carrier power C for a Complex receiver and the RIP for a Simple one. The cell's tooltip says which.
  - **Eb/N0 (dB)** and **Margin (dB):** one decimal.
  - **BER:** `format_ber`.
  - **Link:** `status_text`, for example `Down: terrain`.
  - Before the first tick, or with no numbers (no transmitter, off), the cells read `--`, except that Link still shows its status.
- **A Transmitter child row:** Link shows `transmitting`, `relaying`, `no input` or `off`, and the other new cells read `--`.
- **Radar and sensor child rows:** the four new cells read `--`. Everything else is unchanged.
- **The SUT row** appears at the top only while the SUT has a Transmitter or Receiver. Type and Name read `SUT`; its children are those attachments.
- **Double-clicking a Receiver row** emits `link_budget_requested`. Any other attachment row still emits `attachment_properties_requested`.
- **The context menu on any attachment row**, SUT rows included, offers `Properties...`, plus `Link Budget...` on a Receiver row. `Export PDW list...` stays on platform rows and their attachments only.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_comm_results_c3t6.py`:

```python
"""C3a Task 6: results-table link columns, comm child rows and the SUT row."""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments.model import Attachment, AttachmentType, COMM_COMPLEX, ReceiverSettings, default_attachment
from fgcore.gui.widgets import emitters_panel as ep
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

cols = ep._TABLE_COLUMNS
assert cols[-4:] == ("Eb/N0 (dB)", "BER", "Margin (dB)", "Link"), cols[-6:]
assert cols.index("Painted") == len(cols) - 5   # appended after every existing column
for name in cols[-4:]:
    assert name in ep._TABLE_COLUMN_TOOLTIPS, name

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3a", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
window._sim_elapsed_clock.now = lambda: 100.0
panel = window._emitters_panel
tree = panel._tree


def platform(name, lat, lon):
    return window._on_emitter_added(lat, lon, MarkerKind.EMITTER_STATIC, name, 50.0, 10.0, None, None, None, None,
                                    None, altitude_ft=0.0)


def refresh():
    window._last_aircraft_position = (28.60, 77.20)
    window._last_aircraft_altitude_ft = 8000.0
    window._last_aircraft_heading_deg = 30.0
    window._last_sut_sample_received_at = time.time()
    window._update_los_readings()
    window._refresh_emitters_panel(28.60, 77.20, 30.0)


def row(item, col):
    return item.text(col)


f1, f2 = platform("F1", 28.60, 77.40), platform("F2", 28.60, 77.60)
radar = window._attach_copy(f1, default_attachment(AttachmentType.RADAR, None, None, []))
t1 = window._attach_copy(f1, default_attachment(AttachmentType.TRANSMITTER, None, None, []))
r2 = window._attach_copy(f2, default_attachment(AttachmentType.RECEIVER, None, None, []))
refresh()

# No SUT row while the SUT has no comm attachments: the top rows are the two platforms.
assert [tree.topLevelItem(i).data(0, ep._ROLE_MARKER_ID) for i in range(tree.topLevelItemCount())] == [f1, f2]
f1_item, f2_item = panel.platform_item(f1), panel.platform_item(f2)
radar_row = next(f1_item.child(i) for i in range(f1_item.childCount())
                 if f1_item.child(i).data(0, ep._ROLE_ATTACHMENT_ID) == radar.id)
tx_row = next(f1_item.child(i) for i in range(f1_item.childCount())
              if f1_item.child(i).data(0, ep._ROLE_ATTACHMENT_ID) == t1.id)
rx_row = f2_item.child(0)
assert rx_row.data(0, ep._ROLE_ATTACHMENT_ID) == r2.id
L = {name: cols.index(name) for name in ("Signal (dBm)", "Eb/N0 (dB)", "BER", "Margin (dB)", "Link", "Detection %")}

# Receiver row: received power, Eb/N0, BER, margin, "Up"; the Signal tooltip names RIP for a Simple receiver.
result = window._link_tick.results[r2.id]
assert row(rx_row, L["Link"]) == "Up"
assert row(rx_row, L["Eb/N0 (dB)"]) == f"{result.ebno_db:.1f}"
assert row(rx_row, L["Margin (dB)"]) == f"{result.margin_db:.1f}"
assert row(rx_row, L["Signal (dBm)"]) == f"{result.received_dbm:.1f}"
assert row(rx_row, L["BER"]) in ("< 1e-15",) or "e-" in row(rx_row, L["BER"])
assert "isotropic" in rx_row.toolTip(L["Signal (dBm)"]).lower()
assert row(rx_row, L["Detection %"]) == ""   # radar cells stay empty on a comm row
# Transmitter row: "transmitting", other link cells "--". Radar row: new cells "--", radar cells unchanged.
assert row(tx_row, L["Link"]) == "transmitting" and row(tx_row, L["Eb/N0 (dB)"]) == "--"
assert all(row(radar_row, L[n]) == "--" for n in ("Eb/N0 (dB)", "BER", "Margin (dB)", "Link"))

# A Complex receiver's Signal tooltip names the carrier power.
window._apply_attachment(Attachment(type=AttachmentType.RECEIVER, name=r2.name, id=r2.id, owner_marker_id=f2,
                                    receiver=ReceiverSettings(model=COMM_COMPLEX)))
refresh()
rx_row = panel.platform_item(f2).child(0)
assert "carrier" in rx_row.toolTip(L["Signal (dBm)"]).lower(), rx_row.toolTip(L["Signal (dBm)"])

# SUT row: appears once the SUT has a receiver, first, with its receiver as a child.
sut_rx = window._attach_copy(-1, default_attachment(AttachmentType.RECEIVER, None, None, []))
refresh()
top = tree.topLevelItem(0)
assert top.data(0, ep._ROLE_MARKER_ID) == ep._SUT_ROW_ID and top.text(ep._COL_NAME) == "SUT"
assert top.child(0).data(0, ep._ROLE_ATTACHMENT_ID) == sut_rx.id
assert row(top.child(0), L["Link"]) not in ("", "--"), row(top.child(0), L["Link"])   # evaluated this tick
assert [tree.topLevelItem(i).data(0, ep._ROLE_MARKER_ID) for i in range(tree.topLevelItemCount())] == [
    ep._SUT_ROW_ID, f1, f2]

# Double-click: a receiver row asks for its Link Budget, any other attachment row for its Properties.
budget, props = [], []
panel.link_budget_requested.connect(budget.append)
panel.attachment_properties_requested.connect(props.append)
panel._on_item_double_clicked(top.child(0), 0)
panel._on_item_double_clicked(tx_row, 0)
assert budget == [sut_rx.id] and props == [t1.id], (budget, props)

# Removing the SUT's receiver removes the SUT row.
window._marker_store.remove_attachment(sut_rx.id)
window._reload_attachments()
refresh()
assert tree.topLevelItem(0).data(0, ep._ROLE_MARKER_ID) == f1
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `cp "$SCRATCH/verify_comm_results_c3t6.py" . && python verify_comm_results_c3t6.py`
Expected: `AssertionError` on the `cols[-4:]` line.

- [ ] **Step 3: Columns, constants and tooltips**

In `emitters_panel.py`:
- Add `from fgcore.comms.report import format_ber, status_text`.
- Append to `_TABLE_COLUMNS`, after `"Painted",`:

```python
    # C3a communication links (docs/superpowers/specs/2026-12-12-comm-links-
    # jamming-c3-design.md section 3.3), filled on Transmitter and Receiver
    # child rows; "--" on radar and sensor rows. Appended at the end for the
    # same fixed-index reason as "Turn Radius (ft)".
    "Eb/N0 (dB)",
    "BER",
    "Margin (dB)",
    "Link",
```

- Add to `_TABLE_COLUMN_TOOLTIPS` (the header-tooltip dict with "Gain to target" and "Painted"):

```python
    "Eb/N0 (dB)": "A Receiver's energy per bit over noise density for its link, end to end through any relays.",
    "BER": "A Receiver's bit error rate for its link, from the modulation, the Eb/N0 and any coding gain.",
    "Margin (dB)": "How far a Receiver's Eb/N0 is above the Eb/N0 its target BER needs. Below the receiver's "
    "\"Marginal below\" value the link reads Marginal; below 0 it is Down.",
    "Link": "A Receiver: Up, Marginal, or Down with the reason. A Transmitter: transmitting, relaying, no input "
    "(a relay whose input is down) or off.",
```

- After `_COL_PAINTED` add:

```python
_COL_EBNO = _TABLE_COLUMNS.index("Eb/N0 (dB)")
_COL_BER = _TABLE_COLUMNS.index("BER")
_COL_MARGIN = _TABLE_COLUMNS.index("Margin (dB)")
_COL_LINK = _TABLE_COLUMNS.index("Link")
_LINK_COLUMNS = (_COL_EBNO, _COL_BER, _COL_MARGIN, _COL_LINK)
_COMM_TYPES = (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)
# The SUT's top-level row (plan ruling 5) keeps this as its marker-id data;
# marker ids start at 1, so it never collides (the Object Browser uses the
# same -1 for the SUT).
_SUT_ROW_ID = -1
```

- Add `link_budget_requested = Signal(int)  # a receiver's attachment id` after `attachment_properties_requested`.

- [ ] **Step 4: Rows**

1. `refresh(...)` gains a keyword `link_tick=None` after `attachment_readouts`. Document it in the docstring: "link_tick is the latest fgcore.comms.links.LinkTick (None before the first tick); it fills the Transmitter and Receiver child rows and the SUT row." Store it as `self._link_tick = link_tick`. Replace `items = self._sync_platform_items(readings)` with:

```python
        # The SUT's own row (plan ruling 5): only while it has a transmitter
        # or receiver, whose child rows it holds.
        sut_comm = [a for a in attachments_by_owner.get(None, []) if a.type in _COMM_TYPES]
        items = self._sync_platform_items(readings, with_sut=bool(sut_comm))
        if sut_comm:
            sut_item = self._platform_items[_SUT_ROW_ID]
            set_tree_cell(sut_item, _COL_KIND, "SUT")
            set_tree_cell(sut_item, _COL_NAME, "SUT")
            self._sync_attachment_items(sut_item, sut_comm)
            for child_index, attachment in enumerate(sut_comm):
                self._fill_attachment_item(sut_item.child(child_index), attachment, None, link_tick)
```

and in the platform loop pass `link_tick` as the last argument of `_fill_attachment_item`.

2. `_sync_platform_items(self, readings, with_sut=False)`: put `_SUT_ROW_ID` first in `wanted` when `with_sut`, so the SUT row is built and placed like a platform row:

```python
        wanted = ([_SUT_ROW_ID] if with_sut else []) + [reading.marker.id for reading in readings]
```

Its return value stays the platform rows only, in readings order:

```python
        return [self._platform_items[marker_id] for marker_id in wanted if marker_id != _SUT_ROW_ID]
```

Add "with_sut: put the SUT row first" to its docstring.

3. `_fill_attachment_item(child, attachment, readout, link_tick=None)`: right after the Kind and Name cells, add

```python
        if attachment.type in _COMM_TYPES:
            EmittersPanel._fill_comm_item(child, attachment, link_tick)
            return
        for col in _LINK_COLUMNS:
            set_tree_cell(child, col, "--")
```

and add the static method:

```python
    @staticmethod
    def _fill_comm_item(child: QTreeWidgetItem, attachment: Attachment, link_tick) -> None:
        """A Transmitter's or Receiver's own cells (spec 3.3). A Receiver:
        Signal (dBm) is its received power - the carrier power C for a
        Complex receiver, the received isotropic power (RIP) for a Simple
        one, which the cell's tooltip says - then Eb/N0, BER, Margin and
        Link ("Up", "Marginal", "Down: <reason>"). A Transmitter: Link
        reads transmitting, relaying, no input or off. Cells without a
        value read "--", every one of them before the first tick."""
        texts = {col: "--" for col in (_COL_SIGNAL, *_LINK_COLUMNS)}
        signal_tip = ""
        if link_tick is not None and attachment.type is AttachmentType.TRANSMITTER:
            texts[_COL_LINK] = link_tick.transmitters.get(attachment.id, "--")
        elif link_tick is not None:
            result = link_tick.results.get(attachment.id)
            texts[_COL_LINK] = status_text(result)
            if result is not None and result.ebno_db is not None:
                texts[_COL_SIGNAL] = f"{result.received_dbm:.1f}"
                texts[_COL_EBNO] = f"{result.ebno_db:.1f}"
                texts[_COL_BER] = format_ber(result.ber)
                texts[_COL_MARGIN] = f"{result.margin_db:.1f}"
                signal_tip = ("Carrier power C at the receiver (Complex model)"
                              if result.hops[-1].carrier_dbm is not None
                              else "Received isotropic power, RIP (Simple model)")
        for col, text in texts.items():
            set_tree_cell(child, col, text)
        if child.toolTip(_COL_SIGNAL) != signal_tip:
            child.setToolTip(_COL_SIGNAL, signal_tip)
```

4. Add a lookup used by the next two steps:

```python
    def _is_receiver(self, attachment_id: int | None) -> bool:
        """True when attachment_id is a Receiver on any owner (from the
        attachments the last refresh was given)."""
        return any(a.id == attachment_id and a.type is AttachmentType.RECEIVER
                   for attachments in self._attachments_by_owner.values() for a in attachments)
```

5. `_on_item_double_clicked`: an attachment row emits `link_budget_requested` when `self._is_receiver(id)`, else `attachment_properties_requested` as now. Update the docstring.

6. `_on_tree_context_menu`: an attachment row under the SUT row has no marker, so it must not return early. Replace the part from `marker = self._marker_for_item(platform_item)` up to `chosen = ...` with:

```python
        marker = self._marker_for_item(platform_item)
        attachment_id = item.data(0, _ROLE_ATTACHMENT_ID) if item.parent() is not None else None
        if marker is None and attachment_id is None:
            return
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        export_action = None
        radars = []
        if marker is not None:
            radars = self._rf_radars(marker.id, attachment_id)
            export_action = menu.addAction("Export PDW list...")
            export_action.setEnabled(bool(radars))
            if not radars:
                export_action.setToolTip(
                    "No radar here uses real RF values - turn on \"Use real RF values\" in the radar's Properties first."
                )
        properties_action = menu.addAction("Properties...") if attachment_id is not None else None
        link_budget_action = menu.addAction("Link Budget...") if self._is_receiver(attachment_id) else None
        chosen = menu.exec(self._tree.viewport().mapToGlobal(pos))
        menu.deleteLater()
        if export_action is not None and chosen is export_action:
            self._open_pdw_export_dialog(marker, radars)
        elif properties_action is not None and chosen is properties_action:
            self.attachment_properties_requested.emit(attachment_id)
        elif link_budget_action is not None and chosen is link_budget_action:
            self.link_budget_requested.emit(attachment_id)
```

Update its docstring: "... An attachment row (the SUT's included): Properties..., and Link Budget... for a Receiver."

7. In `MainWindow._refresh_emitters_panel` add `link_tick=self._link_tick,` after `attachment_readouts=self._attachment_readouts,`.

- [ ] **Step 5: Run the test and the older results scripts**

Run: `python verify_comm_results_c3t6.py`. Expected: `ALL_CHECKS_PASSED`.
From SCRATCH: `verify_results_tree_c1t6.py`, `verify_results_gain_c2t11.py`. Expected: `ALL_CHECKS_PASSED` each. If one checks the column count or the last column's name, update **its SCRATCH copy** (ruling 11) and list the change.

- [ ] **Step 6: Commit**

```bash
rm -f verify_comm_results_c3t6.py
git add fgcore/gui/widgets/emitters_panel.py fgcore/gui/main_window.py
git commit -m "feat(comms): results-table link columns, transmitter and receiver rows, SUT row

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Transmitter and Receiver forms

**Files:**
- Create: `fgcore/gui/widgets/comm_forms.py`
- Test: `SCRATCH\verify_comm_forms_c3t7.py`

**Interfaces:**
- Consumes:
  - `attachment_forms`: `AntennaForm`, `PatternPlot`, `antenna_summary_text`, `form_widget`, `make_spin`, `select_data`.
  - `field_errors`: `make_error_label`, `set_field_error`.
  - Task 2: settings, ranges, validators and constants.
  - Task 3: `format_ber`, `status_text`, `range_at_zero_margin_km`, `system_temperature_k`, `MODULATIONS`.
- Produces:
  - `CommAntennaEditor(airborne, targets, antenna_choices, resolve_antenna_name)`:
    - attributes `.widget`, `.antenna_form`, `.source_combo`;
    - signals `changed` and `open_antenna_requested(str)`;
    - methods `set_source(antenna, link)`, `source() -> (antenna, link)`, `set_frequency(mhz)`, `set_complex(bool)`, `fill_sources(selected)`, `refresh()`, `refresh_links(applied_link, latest_antenna, latest_link)`, `validation_errors()`, `show_errors(errors)`.
  - `TransmitterForm(airborne, targets, antenna_choices, resolve_antenna_name, receiver_choices)` and `ReceiverForm(airborne, targets, antenna_choices, resolve_antenna_name, transmitter_choices)`. `transmitter_choices()` returns `[(label, owner_ref, name)]`.
    - Groups: `group("identity" | "basic" | "signal" | "antenna" | "relay")` for transmitters; `"identity" | "basic" | "link" | "antenna"` for receivers.
    - Methods: `set_identity(name, enabled)`, `name()`, `is_enabled()`, `settings()`, `set_settings(s)`, `validation_errors()`, `show_errors(errors)`, `refresh_links(applied, latest)` (`applied` = the settings this window last applied or loaded, `latest` = the settings now in the store; it re-reads the antenna source and adopts a renamed `relay_of` / `link_from`, without marking the window dirty).
    - Signals: `changed`, `open_antenna_requested`.
  - `ReceiverPerformancePanel()`: `follow(settings_fn, result_fn)` (callables giving the form's current settings and the latest link result), `refresh()` (re-reads both), `update_from(settings, result)`, `text(key)`.
  - `link_choice_data(owner_ref, name) -> str`, `TARGET_BERS`, `AUTO_LINK_LABEL`.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_comm_forms_c3t7.py`:

```python
"""Verify fgcore/gui/widgets/comm_forms.py (C3a Task 7), offscreen."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path

from PySide6.QtWidgets import QApplication

from fgcore.attachments.model import (
    AntennaSettings, COMM_COMPLEX, MODEL_GAUSSIAN, MODEL_SECTOR, NOISE_TSYS, RELAY_BENT_PIPE, RELAY_REGENERATIVE,
    ReceiverSettings, TransmitterSettings,
)
from fgcore.comms.links import evaluate_links
from fgcore.gui.widgets.comm_forms import (
    AUTO_LINK_LABEL, ReceiverForm, ReceiverPerformancePanel, TransmitterForm, link_choice_data,
)
from fgcore.attachments.model import Attachment, AttachmentType
from fgcore.los.attachment_detection import EndState
from fgcore.mapping.geo import destination_point_deg

app = QApplication.instance() or QApplication([])
antennas = {"Dish": AntennaSettings(model=MODEL_GAUSSIAN)}
targets = [("SUT", "sut")]
txs = [("SUT / Transmitter 1", "sut", "Transmitter 1"), ("F1 / Uplink", "marker:4", "Uplink")]


def make_tx():
    return TransmitterForm(False, targets, lambda: list(antennas), antennas.get, lambda: ["Receiver 1"])


def make_rx():
    return ReceiverForm(False, targets, lambda: list(antennas), antennas.get, lambda: list(txs))


# 1. Defaults round-trip; sector model is not offered.
t = make_tx()
t.set_identity("Transmitter 1", True)
assert t.settings() == TransmitterSettings(), t.settings()
assert t.antenna_editor.antenna_form.model_combo.findData(MODEL_SECTOR) < 0
assert t.validation_errors() == {}, t.validation_errors()
r = make_rx()
r.set_identity("Receiver 1", True)
assert r.settings() == ReceiverSettings(), r.settings()
assert r.link_combo.itemText(0) == AUTO_LINK_LABEL and r.link_combo.count() == 3
assert r.validation_errors() == {}

# 2. A full non-default transmitter round-trips; linked antenna; regenerative relay.
s = TransmitterSettings(model=COMM_COMPLEX, frequency_mhz=2200.5, power_dbm=33.0, line_loss_db=2.0,
                        data_rate_kbps=64.0, modulation="8PSK", coding_gain_db=5.0, relay_of="Receiver 1",
                        relay_mode=RELAY_REGENERATIVE, antenna=None, antenna_link="Dish")
t.set_settings(s)
assert t.settings() == s, t.settings()
assert t.data_rate_spin.isEnabled()
# Bent pipe greys the Signal group with the pass-through tooltip, and undoing it restores the tooltip.
tip = t.modulation_combo.toolTip()
t.relay_mode_combo.setCurrentIndex(t.relay_mode_combo.findData(RELAY_BENT_PIPE))
assert not t.modulation_combo.isEnabled() and t.modulation_combo.toolTip() == "Passed through from the source."
t.relay_combo.setCurrentIndex(0)
assert t.modulation_combo.isEnabled() and t.modulation_combo.toolTip() == tip
# A relay input that no longer exists stays listed as missing.
t.set_settings(TransmitterSettings(relay_of="Gone"))
assert t.settings().relay_of == "Gone" and "missing" in t.relay_combo.currentText()

# 3. changed fires on edits, not on loading.
hits = []
t.changed.connect(lambda: hits.append(1))
t.set_settings(TransmitterSettings())
assert hits == []
t.eirp_spin.setValue(55.0)
assert hits

# 4. Linked antenna that vanished -> antenna_link error; empty name -> name error.
t.set_settings(TransmitterSettings(antenna=None, antenna_link="Dish"))
del antennas["Dish"]
t.antenna_editor.refresh()
assert "antenna_link" in t.validation_errors()
antennas["Dish"] = AntennaSettings(model=MODEL_GAUSSIAN)
t.set_identity("", True)
assert t.validation_errors().get("name") == "Enter a name."

# 5. Receiver: complex + tsys, named link, manual bandwidth round-trip; missing link stays.
rs = ReceiverSettings(model=COMM_COMPLEX, noise_mode=NOISE_TSYS, tsys_k=800.0, line_loss_db=1.5,
                      link_from={"owner": "marker:4", "name": "Uplink"}, bandwidth_mode="manual",
                      bandwidth_mhz=2.5, target_ber=1e-9, marginal_below_db=6.0)
r.set_settings(rs)
assert r.settings() == rs, r.settings()
assert r.link_combo.currentData() == link_choice_data("marker:4", "Uplink")
r.set_settings(ReceiverSettings(link_from={"owner": "marker:9", "name": "Old"}))
assert r.settings().link_from == {"owner": "marker:9", "name": "Old"} and "missing" in r.link_combo.currentText()
# refresh_links: new choices are listed and the choice made here is kept; a stored rename is adopted while the
# window still shows the applied link.
txs.append(("F2 / New", "marker:5", "New"))
applied = r.settings()
r.refresh_links(applied, applied)
assert r.link_combo.count() == 5 and r.settings().link_from == {"owner": "marker:9", "name": "Old"}
txs.append(("F1 / Uplink B", "marker:4", "Uplink B"))
r.refresh_links(applied, ReceiverSettings(link_from={"owner": "marker:4", "name": "Uplink B"}))
assert r.settings().link_from == {"owner": "marker:4", "name": "Uplink B"}, r.settings().link_from
t2 = make_tx()
t2.set_settings(TransmitterSettings(relay_of="Receiver 1"))
t2._receiver_choices = lambda: ["Renamed"]
t2.refresh_links(TransmitterSettings(relay_of="Receiver 1"), TransmitterSettings(relay_of="Renamed"))
assert t2.settings().relay_of == "Renamed"
seen = []
t2.changed.connect(lambda: seen.append(1))
t2.refresh_links(t2.settings(), t2.settings())
assert seen == [], "refresh_links must not mark the window dirty"

# 6. Performance panel: nothing before follow(); defaults without a link, then with a real result.
p = ReceiverPerformancePanel()
assert p.text("gt") == "--"
p.follow(ReceiverSettings, lambda: None)
assert p.text("gt") == "-28.00 dB/K"
p.update_from(ReceiverSettings(), None)
assert p.text("gt") == "-28.00 dB/K" and p.text("range") == "--" and p.text("status") == "--"
p.update_from(ReceiverSettings(model=COMM_COMPLEX), None)
assert p.text("tsys") == "578.6 K", p.text("tsys")
lat, lon = 13.0, 77.5
far = destination_point_deg(lat, lon, 90.0, 100.0)
tx_a = Attachment(AttachmentType.TRANSMITTER, "T", transmitter=TransmitterSettings(), id=1, owner_marker_id=1)
rx_a = Attachment(AttachmentType.RECEIVER, "R", receiver=ReceiverSettings(), id=2, owner_marker_id=2)
res = evaluate_links({1: EndState(lat, lon, 10.0, None, False), 2: EndState(far[0], far[1], 10.0, None, False)},
                     {1: [tx_a], 2: [rx_a]}, lambda a, b: True, 0.0).results[2]
p.update_from(ReceiverSettings(), res)
assert p.text("status") == "Up" and p.text("margin").startswith("17.6"), p.text("margin")
assert p.text("range").endswith(" km") and float(p.text("range").split()[0]) > 700, p.text("range")
assert "QPSK" in p.text("required")

# 7. No setStyleSheet in the new widget file.
assert "setStyleSheet(" not in Path("fgcore/gui/widgets/comm_forms.py").read_text(encoding="utf-8")
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `cp "$SCRATCH/verify_comm_forms_c3t7.py" . && python verify_comm_forms_c3t7.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.gui.widgets.comm_forms'`.

- [ ] **Step 3: Write `fgcore/gui/widgets/comm_forms.py`**

```python
"""Forms for the Transmitter and Receiver attachments (C3a, spec
section 3.2), built like RadarForm: groups of widgets that the
Properties windows place on their pages, plus settings() /
set_settings() / validation_errors() / show_errors() and a changed
signal for user edits.

- CommAntennaEditor: a comm attachment's Antenna page. Embedded (an
  AntennaForm without the legacy sector model, and its plot) or Linked
  to one of the owner's Antenna attachments (its summary and plot,
  read-only, plus Open antenna...). The antenna is always evaluated at
  the transmitter's or receiver's own frequency.
- TransmitterForm: Basic, Signal, Antenna and Relay groups.
- ReceiverForm: Basic, Link and Antenna groups.
- ReceiverPerformancePanel: the read-only Performance page, filled
  from the receiver's settings and its latest LinkResult.

Field errors use field_errors.py (red border and a message under the
field). Styling comes only from theme.qss."""

from dataclasses import replace
from typing import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from fgcore.attachments.model import (
    BANDWIDTH_AUTO, BANDWIDTH_MANUAL, COMM_COMPLEX, COMM_SIMPLE, MODEL_SECTOR, NOISE_NF, NOISE_TSYS,
    RECEIVER_FIELD_RANGES, RELAY_BENT_PIPE, RELAY_REGENERATIVE, TRANSMITTER_FIELD_RANGES, AntennaSettings,
    ReceiverSettings, TransmitterSettings, comm_antenna, receiver_field_errors, transmitter_field_errors,
)
from fgcore.comms.link_budget import range_at_zero_margin_km, system_temperature_k
from fgcore.comms.modulation import MODULATIONS
from fgcore.comms.report import format_ber, status_text
from fgcore.gui.widgets.attachment_forms import (
    AntennaForm, PatternPlot, antenna_summary_text, form_widget, make_spin, select_data,
)
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error

_MODELS = ((COMM_SIMPLE, "Simple"), (COMM_COMPLEX, "Complex"))
_RELAY_MODES = ((RELAY_BENT_PIPE, "Bent pipe (amplify and re-send)"),
                (RELAY_REGENERATIVE, "Regenerative (demodulate and re-send)"))
_NOISE_MODES = ((NOISE_NF, "Noise figure"), (NOISE_TSYS, "System temperature"))
_BANDWIDTH_MODES = ((BANDWIDTH_AUTO, "Automatic (the signal's own bandwidth)"), (BANDWIDTH_MANUAL, "Manual"))
# The Target BER choices, 1e-2 down to 1e-12.
TARGET_BERS = tuple(10.0 ** -exponent for exponent in range(2, 13))
AUTO_LINK_LABEL = "Auto: strongest in band"
_COMPLEX_ONLY_NOTE = "Used by the Complex model only; the Simple model ignores the antenna."


def _spin(ranges: dict, name: str, decimals: int, value: float, tooltip: str):
    """make_spin with the minimum and maximum from ranges[name], the same
    limits the model's validator enforces on files."""
    minimum, maximum = ranges[name]
    return make_spin(minimum, maximum, decimals, value, tooltip)


def _combo(choices, tooltip: str) -> QComboBox:
    """A combo box of (data, label) choices."""
    combo = QComboBox()
    for value, label in choices:
        combo.addItem(label, value)
    combo.setToolTip(tooltip)
    return combo


def link_choice_data(owner_ref: str, name: str) -> str:
    """The Link from combo's item data for a transmitter: its owner
    reference and name joined by a newline (a name can't hold one, a
    QLineEdit never types it)."""
    return f"{owner_ref}\n{name}"


class CommAntennaEditor(QObject):
    """The Antenna page of a Transmitter or Receiver. airborne/targets as
    for AntennaForm. antenna_choices() gives the owner's Antenna names;
    resolve_antenna_name(name) their current settings (None when gone).
    widget is the page body."""

    changed = Signal()
    open_antenna_requested = Signal(str)

    def __init__(self, airborne: bool, targets: list[tuple[str, str]],
                 antenna_choices: Callable[[], list[str]],
                 resolve_antenna_name: Callable[[str], AntennaSettings | None], parent=None):
        super().__init__(parent)
        self._antenna_choices = antenna_choices
        self._resolve_antenna_name = resolve_antenna_name
        self._loading = False
        self.antenna_form = AntennaForm(airborne, targets, show_identity=False, parent=self)
        # A comm antenna can't be the legacy sector model (it has no gain
        # of its own), so the model list leaves it out.
        self.antenna_form.model_combo.removeItem(self.antenna_form.model_combo.findData(MODEL_SECTOR))
        self.source_combo = QComboBox()
        self.source_combo.setToolTip("This attachment's own antenna, or one of the platform's Antenna attachments.")
        self._link_error = make_error_label()
        self.linked_label = QLabel()
        self.linked_label.setWordWrap(True)
        self.embedded_plot = PatternPlot()
        self.linked_plot = PatternPlot()
        self.open_antenna_button = QPushButton("Open antenna...")
        self.open_antenna_button.clicked.connect(
            lambda: self.open_antenna_requested.emit(self.source_combo.currentData() or "")
        )
        self.complex_note = QLabel(_COMPLEX_ONLY_NOTE)
        self.complex_note.setObjectName("mutedLabel")
        self.complex_note.setWordWrap(True)
        self.widget = self._build()
        self.fill_sources(None)
        self.source_combo.currentIndexChanged.connect(self._on_edit)
        self.antenna_form.changed.connect(self._on_edit)

    def _build(self) -> QWidget:
        """The page: the Complex-only note, the source choice, then the
        embedded model/derived/pointing groups and plot, or the linked
        antenna's summary, plot and Open antenna... button."""
        source_row, source_form = form_widget()
        source_form.addRow("Antenna:", self.source_combo)
        source_form.addRow("", self._link_error)
        self._embedded_box = QWidget()
        embedded_layout = QVBoxLayout(self._embedded_box)
        embedded_layout.setContentsMargins(0, 0, 0, 0)
        for name in ("model", "derived", "pointing"):
            embedded_layout.addWidget(self.antenna_form.group(name))
        embedded_layout.addWidget(self.embedded_plot)
        self._linked_box = QWidget()
        linked_layout = QVBoxLayout(self._linked_box)
        linked_layout.setContentsMargins(0, 0, 0, 0)
        linked_layout.addWidget(self.linked_label)
        linked_layout.addWidget(self.linked_plot)
        linked_layout.addWidget(self.open_antenna_button, alignment=Qt.AlignLeft)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.complex_note)
        layout.addWidget(source_row)
        layout.addWidget(self._embedded_box)
        layout.addWidget(self._linked_box)
        layout.addStretch(1)
        return body

    def fill_sources(self, selected: str | None) -> None:
        """Embedded first, then "Linked to <name>" for each of the owner's
        antennas; selects selected (None = Embedded), or Embedded when that
        antenna is gone. Then refreshes the page."""
        self.source_combo.blockSignals(True)
        try:
            self.source_combo.clear()
            self.source_combo.addItem("Embedded (its own antenna)", None)
            for name in self._antenna_choices():
                self.source_combo.addItem(f"Linked to {name}", name)
            select_data(self.source_combo, selected)
        finally:
            self.source_combo.blockSignals(False)
        self.refresh()

    def set_frequency(self, frequency_mhz: float) -> None:
        """The transmitter's or receiver's frequency: the antenna's size,
        plot and summary are worked out at it."""
        self.antenna_form.set_radar_frequency(frequency_mhz)
        self.refresh()

    def set_complex(self, is_complex: bool) -> None:
        """Shows the "Complex model only" note while the model is Simple."""
        self.complex_note.setVisible(not is_complex)

    def refresh(self) -> None:
        """Shows the embedded or the linked part and redraws the plots."""
        link = self.source_combo.currentData()
        self._embedded_box.setVisible(link is None)
        self._linked_box.setVisible(link is not None)
        frequency = self.antenna_form.effective_frequency()
        if link is not None:
            linked = self._resolve_antenna_name(link)
            self.linked_label.setText(
                antenna_summary_text(linked, frequency) if linked is not None
                else f"The antenna '{link}' no longer exists."
            )
            self.linked_plot.set_antenna(linked, frequency)
        self.embedded_plot.set_antenna(self.antenna_form.settings(), frequency)

    def _on_edit(self, *_args) -> None:
        self.refresh()
        if not self._loading:
            self.changed.emit()

    def set_source(self, antenna: AntennaSettings | None, antenna_link: str | None) -> None:
        """Shows a stored antenna (embedded) or antenna_link (linked). A
        linked attachment's embedded form shows comm_antenna(), ready for
        a switch to Embedded."""
        self._loading = True
        try:
            self.antenna_form.set_settings(antenna if antenna is not None else comm_antenna())
            self.fill_sources(antenna_link)
        finally:
            self._loading = False

    def source(self) -> tuple[AntennaSettings | None, str | None]:
        """(antenna, antenna_link) as the settings store them: exactly one
        is set. An embedded antenna's own frequency_mhz is stored as None
        (as in comm_antenna()): it is always evaluated at the transmitter's
        or receiver's frequency, so the field would only mislead."""
        link = self.source_combo.currentData()
        if link is None:
            return replace(self.antenna_form.settings(), frequency_mhz=None), None
        return None, link

    def refresh_links(self, applied_link: str | None, latest_antenna: AntennaSettings | None,
                      latest_link: str | None) -> None:
        """As RadarForm.refresh_links: re-reads the owner's antenna names.
        While the page still shows applied_link it adopts the stored
        source (a rename elsewhere re-points it; a delete elsewhere, which
        embedded a copy, switches to Embedded showing that copy); a source
        picked here is kept while its antenna exists, else Embedded."""
        current = self.source_combo.currentData()
        follow = current == applied_link
        self._loading = True
        try:
            if follow and applied_link is not None and latest_link is None and latest_antenna is not None:
                self.antenna_form.set_settings(latest_antenna)
            self.fill_sources(latest_link if follow else current)
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """The embedded antenna's errors as "antenna.<field>", or
        "antenna_link" when the linked antenna no longer exists."""
        link = self.source_combo.currentData()
        if link is None:
            return {f"antenna.{key}": msg for key, msg in self.antenna_form.validation_errors().items()}
        if self._resolve_antenna_name(link) is None:
            return {"antenna_link": "That antenna no longer exists."}
        return {}

    def show_errors(self, errors: dict[str, str]) -> None:
        self.antenna_form.show_errors(
            {key[len("antenna."):]: msg for key, msg in errors.items() if key.startswith("antenna.")}
        )
        set_field_error(self.source_combo, self._link_error, errors.get("antenna_link"))


class _CommForm(QObject):
    """What TransmitterForm and ReceiverForm share: the identity group
    (name and an on/off checkbox), the model combo, the antenna editor,
    a changed signal that loading never fires, and the error labels."""

    changed = Signal()

    def __init__(self, enabled_text: str, enabled_tip: str, airborne: bool, targets, antenna_choices,
                 resolve_antenna_name, parent=None):
        super().__init__(parent)
        self._loading = False
        self._errors: dict[str, QLabel] = {}
        self.name_edit = QLineEdit()
        self.enabled_checkbox = QCheckBox(enabled_text)
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.setToolTip(enabled_tip)
        self.model_combo = _combo(_MODELS, "Simple: one figure for the whole end. Complex: power, losses, "
                                           "noise and the antenna's real gain toward the other end.")
        self.antenna_editor = CommAntennaEditor(airborne, targets, antenna_choices, resolve_antenna_name, self)
        self.antenna_editor.changed.connect(self._emit_changed)
        self.open_antenna_requested = self.antenna_editor.open_antenna_requested
        self._groups: dict[str, QWidget] = {}

    def _error(self, key: str) -> QLabel:
        """The error label under field key (made on first use)."""
        if key not in self._errors:
            self._errors[key] = make_error_label()
        return self._errors[key]

    def _identity_group(self) -> QWidget:
        widget, form = form_widget()
        form.addRow("Name:", self.name_edit)
        form.addRow("", self._error("name"))
        form.addRow("", self.enabled_checkbox)
        return widget

    def _connect(self, *signals) -> None:
        """Every widget signal that is a user edit: updates the visible
        rows and emits changed (unless loading)."""
        for signal in signals:
            signal.connect(self._on_edit)

    def _on_edit(self, *_args) -> None:
        self._update_rows()
        self._emit_changed()

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _update_rows(self) -> None:
        raise NotImplementedError

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    def set_identity(self, name: str, enabled: bool) -> None:
        self._loading = True
        try:
            self.name_edit.setText(name)
            self.enabled_checkbox.setChecked(enabled)
        finally:
            self._loading = False

    def name(self) -> str:
        return self.name_edit.text().strip()

    def is_enabled(self) -> bool:
        return self.enabled_checkbox.isChecked()

    def refresh_links(self, applied, latest) -> None:
        """AttachmentBinding.refresh_from_store's hook, called when
        attachments changed anywhere. applied: the settings this window
        last loaded or applied; latest: the stored settings now. Re-reads
        the owner's antennas (CommAntennaEditor.refresh_links) and the
        relay-input or Link-from choices (_refresh_references), adopting
        the stored value wherever this window still shows the applied
        one, so a rename or delete made elsewhere is never written back
        under the old name."""
        self.antenna_editor.refresh_links(applied.antenna_link, latest.antenna, latest.antenna_link)
        self._loading = True
        try:
            self._refresh_references(applied, latest)
            self._update_rows()
        finally:
            self._loading = False

    def _refresh_references(self, applied, latest) -> None:
        raise NotImplementedError

    def _show_field_errors(self, errors: dict[str, str], widgets: dict) -> None:
        set_field_error(self.name_edit, self._error("name"), errors.get("name"))
        for key, widget in widgets.items():
            set_field_error(widget, self._error(key), errors.get(key))
        self.antenna_editor.show_errors(errors)


class TransmitterForm(_CommForm):
    """Every setting of one Transmitter. Groups: "identity", "basic"
    (model, frequency, EIRP for Simple or power and line loss for
    Complex), "signal" (data rate, modulation, coding gain; greyed for a
    bent-pipe relay, which passes its source's signal through), "antenna"
    (CommAntennaEditor.widget) and "relay" (off, or relay of one of the
    owner's receivers - receiver_choices() gives their names - and the
    relay mode)."""

    def __init__(self, airborne: bool, targets, antenna_choices, resolve_antenna_name,
                 receiver_choices: Callable[[], list[str]], parent=None):
        super().__init__("Transmitting", "Off: this transmitter sends nothing.", airborne, targets,
                         antenna_choices, resolve_antenna_name, parent)
        self._receiver_choices = receiver_choices
        r = TRANSMITTER_FIELD_RANGES
        self.frequency_spin = _spin(r, "frequency_mhz", 3, 1000.0, "Carrier frequency.")
        self.eirp_spin = _spin(r, "eirp_dbm", 2, 50.0, "Effective isotropic radiated power, the same in every direction.")
        self.power_spin = _spin(r, "power_dbm", 2, 40.0, "Power at the transmitter's output.")
        self.line_loss_spin = _spin(r, "line_loss_db", 2, 1.0, "Loss in the line between the transmitter and its antenna.")
        self.data_rate_spin = _spin(r, "data_rate_kbps", 3, 1000.0, "Information bit rate.")
        self.modulation_combo = _combo(((m, m) for m in MODULATIONS), "How the bits are put on the carrier.")
        self.coding_gain_spin = _spin(r, "coding_gain_db", 2, 0.0, "Forward error correction gain: lowers the "
                                      "Eb/N0 the receiver needs by this much.")
        self.relay_combo = QComboBox()
        self.relay_combo.setToolTip("Off: an ordinary transmitter. Otherwise it re-sends what this receiver hears.")
        self.relay_mode_combo = _combo(_RELAY_MODES, "Bent pipe adds the uplink's noise to the downlink's; "
                                                     "regenerative demodulates, so only bit errors carry on.")
        # The Signal group's own tooltips, put back when a bent-pipe relay
        # (which greys them with "Passed through from the source.") is undone.
        self._signal_tips = {w: w.toolTip() for w in (self.data_rate_spin, self.modulation_combo,
                                                      self.coding_gain_spin)}
        self._fill_relay_combo(None)
        self._groups = {"identity": self._identity_group()}
        widget, form = form_widget()
        self._basic_form = form
        form.addRow("Model:", self.model_combo)
        form.addRow("Frequency (MHz):", self.frequency_spin)
        form.addRow("", self._error("frequency_mhz"))
        form.addRow("EIRP (dBm):", self.eirp_spin)
        form.addRow("Power (dBm):", self.power_spin)
        form.addRow("Line loss (dB):", self.line_loss_spin)
        self._groups["basic"] = widget
        widget, form = form_widget()
        form.addRow("Data rate (kbit/s):", self.data_rate_spin)
        form.addRow("", self._error("data_rate_kbps"))
        form.addRow("Modulation:", self.modulation_combo)
        form.addRow("Coding gain (dB):", self.coding_gain_spin)
        self._groups["signal"] = widget
        self._groups["antenna"] = self.antenna_editor.widget
        widget, form = form_widget()
        form.addRow("Relay of:", self.relay_combo)
        form.addRow("", self._error("relay_of"))
        form.addRow("Relay mode:", self.relay_mode_combo)
        self._groups["relay"] = widget
        self._connect(
            self.name_edit.textChanged, self.enabled_checkbox.toggled, self.model_combo.currentIndexChanged,
            self.frequency_spin.valueChanged, self.eirp_spin.valueChanged, self.power_spin.valueChanged,
            self.line_loss_spin.valueChanged, self.data_rate_spin.valueChanged,
            self.modulation_combo.currentIndexChanged, self.coding_gain_spin.valueChanged,
            self.relay_combo.currentIndexChanged, self.relay_mode_combo.currentIndexChanged,
        )
        self.set_settings(TransmitterSettings())

    def _fill_relay_combo(self, selected: str | None) -> None:
        """"Off" first, then each of the owner's receivers. A stored name
        that is no longer a receiver here is still listed, marked
        "(missing)", so the setting isn't lost silently."""
        self.relay_combo.blockSignals(True)
        try:
            self.relay_combo.clear()
            self.relay_combo.addItem("Off (an ordinary transmitter)", None)
            names = list(self._receiver_choices())
            for name in names:
                self.relay_combo.addItem(name, name)
            if selected is not None and selected not in names:
                self.relay_combo.addItem(f"{selected} (missing)", selected)
            select_data(self.relay_combo, selected)
        finally:
            self.relay_combo.blockSignals(False)

    def _refresh_references(self, applied: TransmitterSettings, latest: TransmitterSettings) -> None:
        """Re-reads the owner's receivers into Relay of, keeping the choice
        made here, or adopting the stored relay_of (a receiver renamed
        elsewhere) while the combo still shows the applied one."""
        current = self.relay_combo.currentData()
        self._fill_relay_combo(latest.relay_of if current == applied.relay_of else current)

    def _update_rows(self) -> None:
        """Simple shows EIRP; Complex shows power and line loss. A bent-pipe
        relay greys the Signal group. Pushes the frequency to the antenna."""
        is_complex = self.model_combo.currentData() == COMM_COMPLEX
        self._basic_form.setRowVisible(self.eirp_spin, not is_complex)
        self._basic_form.setRowVisible(self.power_spin, is_complex)
        self._basic_form.setRowVisible(self.line_loss_spin, is_complex)
        bent_pipe = self.relay_combo.currentData() is not None and self.relay_mode_combo.currentData() == RELAY_BENT_PIPE
        for widget, tooltip in self._signal_tips.items():
            widget.setEnabled(not bent_pipe)
            widget.setToolTip("Passed through from the source." if bent_pipe else tooltip)
        self.relay_mode_combo.setEnabled(self.relay_combo.currentData() is not None)
        self.antenna_editor.set_complex(is_complex)
        self.antenna_editor.set_frequency(self.frequency_spin.value())

    def settings(self) -> TransmitterSettings:
        antenna, link = self.antenna_editor.source()
        return TransmitterSettings(
            model=self.model_combo.currentData(), frequency_mhz=self.frequency_spin.value(),
            eirp_dbm=self.eirp_spin.value(), power_dbm=self.power_spin.value(),
            line_loss_db=self.line_loss_spin.value(), data_rate_kbps=self.data_rate_spin.value(),
            modulation=self.modulation_combo.currentData(), coding_gain_db=self.coding_gain_spin.value(),
            relay_of=self.relay_combo.currentData(), relay_mode=self.relay_mode_combo.currentData(),
            antenna=antenna, antenna_link=link,
        )

    def set_settings(self, settings: TransmitterSettings) -> None:
        self._loading = True
        try:
            select_data(self.model_combo, settings.model)
            self.frequency_spin.setValue(settings.frequency_mhz)
            self.eirp_spin.setValue(settings.eirp_dbm)
            self.power_spin.setValue(settings.power_dbm)
            self.line_loss_spin.setValue(settings.line_loss_db)
            self.data_rate_spin.setValue(settings.data_rate_kbps)
            select_data(self.modulation_combo, settings.modulation)
            self.coding_gain_spin.setValue(settings.coding_gain_db)
            self._fill_relay_combo(settings.relay_of)
            select_data(self.relay_mode_combo, settings.relay_mode)
            self.antenna_editor.set_source(settings.antenna, settings.antenna_link)
            self._update_rows()
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """An empty name, transmitter_field_errors on the form's values
        (checked against a neutral antenna, so the antenna's own fields
        can't land on the transmitter's), and the antenna editor's
        errors."""
        errors = {} if self.name() else {"name": "Enter a name."}
        settings = self.settings()
        errors.update(transmitter_field_errors(replace(settings, antenna=comm_antenna(), antenna_link=None)))
        errors.update(self.antenna_editor.validation_errors())
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        self._show_field_errors(errors, {"frequency_mhz": self.frequency_spin, "data_rate_kbps": self.data_rate_spin,
                                         "relay_of": self.relay_combo})


class ReceiverForm(_CommForm):
    """Every setting of one Receiver. Groups: "identity", "basic" (model;
    G/T for Simple; for Complex the noise mode with noise figure, antenna
    temperature and line loss, or the system temperature), "link" (Link
    from, Auto centre frequency, bandwidth, target BER, Marginal below)
    and "antenna". transmitter_choices() gives (label "Owner / Name",
    owner reference, transmitter name) for every comm transmitter on
    every owner."""

    def __init__(self, airborne: bool, targets, antenna_choices, resolve_antenna_name,
                 transmitter_choices: Callable[[], list[tuple[str, str, str]]], parent=None):
        super().__init__("Listening", "Off: this receiver hears nothing.", airborne, targets,
                         antenna_choices, resolve_antenna_name, parent)
        self._transmitter_choices = transmitter_choices
        r = RECEIVER_FIELD_RANGES
        self.gt_spin = _spin(r, "gt_dbk", 2, -28.0, "Figure of merit: antenna gain over system noise temperature.")
        self.noise_mode_combo = _combo(_NOISE_MODES, "Work the system temperature out from a noise figure, "
                                                     "or type it in.")
        self.noise_figure_spin = _spin(r, "noise_figure_db", 2, 3.0, "Receiver noise figure.")
        self.antenna_temp_spin = _spin(r, "antenna_temp_k", 1, 290.0, "Noise temperature the antenna sees.")
        self.tsys_spin = _spin(r, "tsys_k", 1, 580.0, "System noise temperature.")
        self.line_loss_spin = _spin(r, "line_loss_db", 2, 0.0, "Loss in the line between the antenna and the receiver.")
        self.link_combo = QComboBox()
        self.link_combo.setToolTip("Which transmitter this receiver listens to.")
        self.frequency_spin = _spin(r, "frequency_mhz", 3, 1000.0, "Centre of the band Auto searches. A named "
                                    "link follows its transmitter's frequency.")
        self.bandwidth_mode_combo = _combo(_BANDWIDTH_MODES, "Receiver noise bandwidth.")
        self.bandwidth_spin = _spin(r, "bandwidth_mhz", 4, 1.0, "Receiver noise bandwidth.")
        self.target_ber_combo = QComboBox()
        for value in TARGET_BERS:
            self.target_ber_combo.addItem(f"{value:.0e}", value)
        self.target_ber_combo.setToolTip("The bit error rate the link must reach: it sets the required Eb/N0.")
        self.marginal_spin = _spin(r, "marginal_below_db", 1, 3.0, "A margin below this reads Marginal.")
        self._fill_link_combo(None)
        self._groups = {"identity": self._identity_group()}
        widget, form = form_widget()
        self._basic_form = form
        form.addRow("Model:", self.model_combo)
        form.addRow("G/T (dB/K):", self.gt_spin)
        form.addRow("Noise:", self.noise_mode_combo)
        form.addRow("Noise figure (dB):", self.noise_figure_spin)
        form.addRow("Antenna temperature (K):", self.antenna_temp_spin)
        form.addRow("System temperature (K):", self.tsys_spin)
        form.addRow("Line loss (dB):", self.line_loss_spin)
        self._groups["basic"] = widget
        widget, form = form_widget()
        self._link_form = form
        form.addRow("Link from:", self.link_combo)
        form.addRow("", self._error("link_from"))
        form.addRow("Auto centre (MHz):", self.frequency_spin)
        form.addRow("Bandwidth:", self.bandwidth_mode_combo)
        form.addRow("Bandwidth (MHz):", self.bandwidth_spin)
        form.addRow("Target BER:", self.target_ber_combo)
        form.addRow("Marginal below (dB):", self.marginal_spin)
        self._groups["link"] = widget
        self._groups["antenna"] = self.antenna_editor.widget
        self._connect(
            self.name_edit.textChanged, self.enabled_checkbox.toggled, self.model_combo.currentIndexChanged,
            self.gt_spin.valueChanged, self.noise_mode_combo.currentIndexChanged,
            self.noise_figure_spin.valueChanged, self.antenna_temp_spin.valueChanged, self.tsys_spin.valueChanged,
            self.line_loss_spin.valueChanged, self.link_combo.currentIndexChanged, self.frequency_spin.valueChanged,
            self.bandwidth_mode_combo.currentIndexChanged, self.bandwidth_spin.valueChanged,
            self.target_ber_combo.currentIndexChanged, self.marginal_spin.valueChanged,
        )
        self.set_settings(ReceiverSettings())

    def _fill_link_combo(self, link_from: dict | None) -> None:
        """Auto first, then every comm transmitter ("Owner / Name"). A
        stored link that names no current transmitter is still listed,
        marked "(missing)", so it isn't changed silently."""
        selected = link_choice_data(link_from["owner"], link_from["name"]) if link_from else None
        self.link_combo.blockSignals(True)
        try:
            self.link_combo.clear()
            self.link_combo.addItem(AUTO_LINK_LABEL, None)
            for label, owner_ref, name in self._transmitter_choices():
                self.link_combo.addItem(label, link_choice_data(owner_ref, name))
            if selected is not None and self.link_combo.findData(selected) < 0:
                self.link_combo.addItem(f"{link_from['name']} (missing)", selected)
            select_data(self.link_combo, selected)
        finally:
            self.link_combo.blockSignals(False)

    def _refresh_references(self, applied: ReceiverSettings, latest: ReceiverSettings) -> None:
        """Re-reads transmitter_choices() into Link from, keeping the
        choice made here, or adopting the stored link_from (a transmitter
        renamed elsewhere) while the combo still shows the applied one."""
        current = self._link_from()
        self._fill_link_combo(latest.link_from if current == applied.link_from else current)

    def _link_from(self) -> dict | None:
        data = self.link_combo.currentData()
        if data is None:
            return None
        owner, name = data.split("\n", 1)
        return {"owner": owner, "name": name}

    def _update_rows(self) -> None:
        """Simple shows G/T; Complex the noise rows for its noise mode and
        the line loss. The Auto centre shows only for Auto, the bandwidth
        only for Manual. Pushes the frequency to the antenna."""
        is_complex = self.model_combo.currentData() == COMM_COMPLEX
        nf = self.noise_mode_combo.currentData() == NOISE_NF
        self._basic_form.setRowVisible(self.gt_spin, not is_complex)
        self._basic_form.setRowVisible(self.noise_mode_combo, is_complex)
        self._basic_form.setRowVisible(self.noise_figure_spin, is_complex and nf)
        self._basic_form.setRowVisible(self.antenna_temp_spin, is_complex and nf)
        self._basic_form.setRowVisible(self.tsys_spin, is_complex and not nf)
        self._basic_form.setRowVisible(self.line_loss_spin, is_complex)
        self._link_form.setRowVisible(self.frequency_spin, self.link_combo.currentData() is None)
        self._link_form.setRowVisible(self.bandwidth_spin, self.bandwidth_mode_combo.currentData() == BANDWIDTH_MANUAL)
        self.antenna_editor.set_complex(is_complex)
        self.antenna_editor.set_frequency(self.frequency_spin.value())

    def settings(self) -> ReceiverSettings:
        antenna, link = self.antenna_editor.source()
        return ReceiverSettings(
            model=self.model_combo.currentData(), gt_dbk=self.gt_spin.value(),
            noise_mode=self.noise_mode_combo.currentData(), noise_figure_db=self.noise_figure_spin.value(),
            antenna_temp_k=self.antenna_temp_spin.value(), tsys_k=self.tsys_spin.value(),
            line_loss_db=self.line_loss_spin.value(), link_from=self._link_from(),
            frequency_mhz=self.frequency_spin.value(), bandwidth_mode=self.bandwidth_mode_combo.currentData(),
            bandwidth_mhz=self.bandwidth_spin.value(), target_ber=self.target_ber_combo.currentData(),
            marginal_below_db=self.marginal_spin.value(), antenna=antenna, antenna_link=link,
        )

    def set_settings(self, settings: ReceiverSettings) -> None:
        self._loading = True
        try:
            select_data(self.model_combo, settings.model)
            self.gt_spin.setValue(settings.gt_dbk)
            select_data(self.noise_mode_combo, settings.noise_mode)
            self.noise_figure_spin.setValue(settings.noise_figure_db)
            self.antenna_temp_spin.setValue(settings.antenna_temp_k)
            self.tsys_spin.setValue(settings.tsys_k)
            self.line_loss_spin.setValue(settings.line_loss_db)
            self._fill_link_combo(settings.link_from)
            self.frequency_spin.setValue(settings.frequency_mhz)
            select_data(self.bandwidth_mode_combo, settings.bandwidth_mode)
            self.bandwidth_spin.setValue(settings.bandwidth_mhz)
            # The nearest listed target BER (a file may hold any value in range).
            nearest = min(range(len(TARGET_BERS)), key=lambda i: abs(TARGET_BERS[i] - settings.target_ber))
            self.target_ber_combo.setCurrentIndex(nearest)
            self.marginal_spin.setValue(settings.marginal_below_db)
            self.antenna_editor.set_source(settings.antenna, settings.antenna_link)
            self._update_rows()
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """As TransmitterForm.validation_errors, with receiver_field_errors."""
        errors = {} if self.name() else {"name": "Enter a name."}
        settings = self.settings()
        errors.update(receiver_field_errors(replace(settings, antenna=comm_antenna(), antenna_link=None)))
        errors.update(self.antenna_editor.validation_errors())
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        self._show_field_errors(errors, {"link_from": self.link_combo})


class ReceiverPerformancePanel(QWidget):
    """The Receiver's read-only Performance page: G/T and T_sys (the
    latest link's when there is one, else what the settings give), the
    required Eb/N0 for the linked signal's modulation at the target BER,
    and the free-space range at 0 dB margin (R0 = R x 10^(margin/20) at
    the current geometry). "--" where there is no current link."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._settings_fn: Callable[[], ReceiverSettings] | None = None
        self._result_fn: Callable[[], object] | None = None
        form = QFormLayout(self)
        self._labels: dict[str, QLabel] = {}
        for key, label in (("gt", "G/T:"), ("tsys", "System temperature:"), ("status", "Link:"),
                           ("required", "Required Eb/N0:"), ("margin", "Margin:"), ("ber", "BER:"),
                           ("range", "Range at 0 dB margin:")):
            value = QLabel("--")
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self._labels[key] = value
            form.addRow(label, value)

    def follow(self, settings: Callable[[], ReceiverSettings], result: Callable[[], object]) -> None:
        """settings() gives the receiver settings to show (the window's
        current form values), result() its latest LinkResult or None.
        refresh() then updates from both; the Receiver window connects it
        to its form's changed signal, MainWindow to comm_links_updated (a
        method of this widget, so Qt drops the connection when the window
        closes)."""
        self._settings_fn, self._result_fn = settings, result
        self.refresh()

    def refresh(self) -> None:
        """update_from with the followed settings and result; nothing
        before follow()."""
        if self._settings_fn is not None:
            self.update_from(self._settings_fn(), self._result_fn())

    def text(self, key: str) -> str:
        """A row's current text (for tests)."""
        return self._labels[key].text()

    def update_from(self, settings: ReceiverSettings, result) -> None:
        """settings: the receiver's settings; result: its latest
        LinkResult, or None (no SUT telemetry yet)."""
        hop = result.hops[-1] if result is not None and result.hops else None
        if hop is not None:
            gt, tsys = hop.gt_dbk, hop.tsys_k
        elif settings.model == COMM_SIMPLE:
            gt, tsys = settings.gt_dbk, None
        else:
            gt = None
            tsys = (system_temperature_k(settings.antenna_temp_k, settings.line_loss_db, settings.noise_figure_db)
                    if settings.noise_mode == NOISE_NF else settings.tsys_k)
        self._labels["gt"].setText(f"{gt:.2f} dB/K" if gt is not None else "--")
        self._labels["tsys"].setText(f"{tsys:.1f} K" if tsys is not None else "--")
        self._labels["status"].setText(status_text(result))
        have = result is not None and result.margin_db is not None
        self._labels["required"].setText(
            f"{result.required_ebno_db:.2f} dB ({result.modulation})" if have else "--")
        self._labels["margin"].setText(f"{result.margin_db:.2f} dB" if have else "--")
        self._labels["ber"].setText(format_ber(result.ber) if have else "--")
        self._labels["range"].setText(
            f"{range_at_zero_margin_km(hop.range_km, result.margin_db):.1f} km"
            if have and hop is not None else "--")
```

- [ ] **Step 4: Run the test and the C2 form scripts**

Run: `python verify_comm_forms_c3t7.py`. Expected: `ALL_CHECKS_PASSED`.
From SCRATCH: `verify_antenna_form_c2t8.py`, `verify_attachment_forms_c1t7.py`. Expected: `ALL_CHECKS_PASSED` each (nothing they test changed).

- [ ] **Step 5: Commit**

```bash
rm -f verify_comm_forms_c3t7.py
git add fgcore/gui/widgets/comm_forms.py
git commit -m "feat(comms): Transmitter and Receiver forms, comm antenna editor, receiver performance panel

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Transmitter and Receiver Properties windows

**Files:**
- Modify: `fgcore/gui/widgets/attachment_property_pages.py` (`AttachmentBinding.refresh_from_store`, `_settings_of`, `apply`; new builders after `build_antenna_properties_window`)
- Modify: `fgcore/gui/main_window.py` (`_build_attachment_properties_window` and `_build_attachment_window_body`, about lines 4893-4941)
- Test: `SCRATCH\verify_comm_properties_c3t8.py`

**Interfaces:**
- Consumes:
  - Task 7's forms and `ReceiverPerformancePanel.follow/refresh`.
  - Task 5's `comm_links_updated` and `_link_tick`.
  - Task 4's `_name_taken` / `_REFERENCED_TYPES`, `owner_ref`.
- Produces:
  - `build_transmitter_properties_window(attachment, owner_label, airborne, targets, on_apply, parent=None, *, antenna_choices, resolve_antenna_name, receiver_choices) -> PropertiesWindow`, with pages Basic, Signal, Antenna and Relay.
  - `build_receiver_properties_window(attachment, owner_label, airborne, targets, on_apply, parent=None, *, antenna_choices, resolve_antenna_name, transmitter_choices) -> PropertiesWindow`, with pages Basic, Link, Antenna and Performance. It has the attribute `window.performance_panel`.
  - MainWindow `_comm_transmitter_choices(receiver_owner) -> list[tuple[str, str, str]]`.

Rules (spec 3.2):
- **Antenna choices:** the Antenna page lists the owner's Antennas except legacy sector ones.
- **Link from:** lists every comm Transmitter on every **other** owner as "Owner / Name". A link to the receiver's own owner would have zero range.
- **Relay of:** lists the Receivers on the transmitter's own owner.
- **Performance page:** follows the form as it is edited, and every tick.
- **Changes made elsewhere** while a window is open (an antenna, receiver or transmitter renamed or deleted) are adopted through `refresh_from_store`, so Apply never writes an old name back.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_comm_properties_c3t8.py`:

```python
"""C3a Task 8: Transmitter and Receiver Properties windows."""
import os
import sys
import tempfile
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments.model import (
    COMM_COMPLEX, MODEL_GAUSSIAN, AntennaSettings, Attachment, AttachmentType, default_attachment, sector_antenna,
)
from fgcore.gui.widgets.comm_forms import ReceiverForm, TransmitterForm, link_choice_data
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3a", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
window._sim_elapsed_clock.now = lambda: 100.0
store = window._marker_store


def platform(name, lat, lon):
    return window._on_emitter_added(lat, lon, MarkerKind.EMITTER_STATIC, name, 50.0, 10.0, None, None, None, None,
                                    None, altitude_ft=0.0)


def tick():
    window._last_aircraft_position = (28.60, 77.20)
    window._last_aircraft_altitude_ft = 8000.0
    window._last_aircraft_heading_deg = 30.0
    window._last_sut_sample_received_at = time.time()
    window._update_los_readings()


def props(attachment_id):
    window._open_attachment_properties(attachment_id)
    return window._properties_windows.window(("attachment", attachment_id))


f1, f2 = platform("F1", 28.60, 77.40), platform("F2", 28.60, 77.60)
store.add_attachment(Attachment(type=AttachmentType.ANTENNA, name="Dish", owner_marker_id=f1,
                                antenna=AntennaSettings(model=MODEL_GAUSSIAN)))
store.add_attachment(Attachment(type=AttachmentType.ANTENNA, name="Old sector", owner_marker_id=f1,
                                antenna=sector_antenna(0.0, 90.0)))
window._reload_attachments()
t1 = window._attach_copy(f1, default_attachment(AttachmentType.TRANSMITTER, None, None, []))
relay_in = window._attach_copy(f1, default_attachment(AttachmentType.RECEIVER, None, None, []))
r2 = window._attach_copy(f2, default_attachment(AttachmentType.RECEIVER, None, None, []))

# 1. Transmitter window: its form, antenna choices without the sector antenna, relay choices from F1's receivers.
tw = props(t1.id)
tf = tw.attachment_form
assert isinstance(tf, TransmitterForm)
sources = [tf.antenna_editor.source_combo.itemData(i) for i in range(tf.antenna_editor.source_combo.count())]
assert sources == [None, "Dish"], sources
relays = [tf.relay_combo.itemData(i) for i in range(tf.relay_combo.count())]
assert relays == [None, relay_in.name], relays
# Edit and Apply: Complex, linked to Dish.
tf.model_combo.setCurrentIndex(tf.model_combo.findData(COMM_COMPLEX))
tf.antenna_editor.source_combo.setCurrentIndex(1)
assert tw.apply()
stored = window._attachment_by_id(t1.id).transmitter
assert stored.model == COMM_COMPLEX and stored.antenna_link == "Dish" and stored.antenna is None

# 2. Receiver window: Link from lists F1's transmitter (another owner) but not F2's own; Performance follows ticks.
rw = props(r2.id)
rf = rw.attachment_form
assert isinstance(rf, ReceiverForm)
links = [rf.link_combo.itemData(i) for i in range(rf.link_combo.count())]
assert links == [None, link_choice_data(f"marker:{f1}", t1.name)], links
assert rf.link_combo.itemText(1) == f"F1 / {t1.name}"
assert rw.performance_panel.text("status") == "--"
# Before the first tick the Performance page follows the form's values as they are edited (Simple G/T).
rf.gt_spin.setValue(-20.0)
assert rw.performance_panel.text("gt") == "-20.00 dB/K", rw.performance_panel.text("gt")
rf.gt_spin.setValue(-28.0)
tick()
assert rw.performance_panel.text("status") == "Up", rw.performance_panel.text("status")
assert rw.performance_panel.text("range").endswith(" km")
# Link to the transmitter by name and Apply.
rf.link_combo.setCurrentIndex(1)
assert rw.apply()
assert window._attachment_by_id(r2.id).receiver.link_from == {"owner": f"marker:{f1}", "name": t1.name}

# 3. A transmitter renamed elsewhere while the receiver window is open: the window adopts the new link,
#    and a later Apply keeps it.
assert window._apply_attachment(replace(window._attachment_by_id(t1.id), name="Uplink"))
assert rf.settings().link_from == {"owner": f"marker:{f1}", "name": "Uplink"}, rf.settings().link_from
rf.marginal_spin.setValue(5.0)
assert rw.apply()
assert window._attachment_by_id(r2.id).receiver.link_from["name"] == "Uplink"
# The same for a receiver renamed under an open transmitter window that relays it.
tf.relay_combo.setCurrentIndex(1)
assert tw.apply()
assert window._apply_attachment(replace(window._attachment_by_id(relay_in.id), name="Relay input"))
assert tf.settings().relay_of == "Relay input"
assert window._attachment_by_id(t1.id).transmitter.relay_of == "Relay input"

# 4. Names: a second transmitter on F1 can't take "Uplink" (shown on the name field, nothing stored).
t_other = window._attach_copy(f1, default_attachment(AttachmentType.TRANSMITTER, None, None, ["Uplink"]))
ow = props(t_other.id)
ow.attachment_form.name_edit.setText("Uplink")
errors = ow.attachment_binding.validation_errors()
assert "name" in errors and "transmitter" in errors["name"], errors
assert not ow.apply()

# 5. Open antenna... opens the linked antenna's Properties.
tf.antenna_editor.open_antenna_requested.emit("Dish")
dish = next(a for a in window._attachments_by_owner[f1] if a.name == "Dish")
assert window._properties_windows.window(("attachment", dish.id)) is not None
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `cp "$SCRATCH/verify_comm_properties_c3t8.py" . && python verify_comm_properties_c3t8.py`
Expected: a `KeyError` from `AttachmentBinding._settings_of`, or `build_radar_properties_window` failing on a Transmitter.

- [ ] **Step 3: `AttachmentBinding`**

In `attachment_property_pages.py`:
- Import `ReceiverForm`, `ReceiverPerformancePanel` and `TransmitterForm` from `fgcore.gui.widgets.comm_forms`.
- Update the module docstring's list with a Transmitter line and a Receiver line (their pages, as below).

`_settings_of`:

```python
    @staticmethod
    def _settings_of(attachment: Attachment):
        """The attachment's own settings object: radar, sensor, antenna,
        transmitter or receiver (the field named after its type)."""
        return getattr(attachment, attachment.type.value)
```

`apply`: build `edited` with all five settings fields:

```python
        edited = replace(
            self._attachment, name=self._form.name(), enabled=self._form.is_enabled(),
            **{kind_.value: (settings if kind_ is kind else None) for kind_ in AttachmentType},
        )
```

`refresh_from_store`: after the radar block, add:

```python
        if latest.type in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER):
            # Adopt what other windows and renames change: the antenna source
            # (an Antenna renamed or deleted) and the relay input (a receiver
            # renamed) or the link (a transmitter renamed). The form shows the
            # stored value wherever it still showed the applied one.
            field_name = latest.type.value
            applied, stored = getattr(self._attachment, field_name), getattr(latest, field_name)
            self._form.refresh_links(applied, stored)
            reference = "relay_of" if latest.type is AttachmentType.TRANSMITTER else "link_from"
            self._attachment = replace(self._attachment, **{field_name: replace(
                applied, antenna=stored.antenna, antenna_link=stored.antenna_link,
                **{reference: getattr(stored, reference)})})
```

and extend its docstring: "For a transmitter or receiver it also adopts the stored antenna source and relay_of / link_from (CommForm.refresh_links)."

- [ ] **Step 4: The two builders**

After `build_antenna_properties_window` add:

```python
def build_transmitter_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    on_apply: ApplyAttachment, parent=None, *, antenna_choices, resolve_antenna_name, receiver_choices,
) -> PropertiesWindow:
    """A Transmitter's Properties (C3 spec 3.2): Basic (name,
    Transmitting, model, frequency, EIRP or power and line loss), Signal
    (data rate, modulation, coding gain), Antenna (embedded or linked;
    used by the Complex model) and Relay - one TransmitterForm committed
    by one AttachmentBinding."""
    form = TransmitterForm(airborne, targets, antenna_choices, resolve_antenna_name, receiver_choices)
    binding = AttachmentBinding(form, attachment, on_apply)
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("basic")), binding),
        PropertyPage(("Signal",), form.group("signal"), binding),
        PropertyPage(("Antenna",), form.group("antenna"), binding),
        PropertyPage(("Relay",), form.group("relay"), binding),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    return window


def build_receiver_properties_window(
    attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
    on_apply: ApplyAttachment, parent=None, *, antenna_choices, resolve_antenna_name, transmitter_choices,
) -> PropertiesWindow:
    """A Receiver's Properties (C3 spec 3.2): Basic (name, Listening,
    model, G/T or the noise settings), Link (Link from, Auto centre,
    bandwidth, target BER, Marginal below), Antenna and a read-only
    Performance page. The Performance page follows the form as it is
    edited; MainWindow also points it at the receiver's latest link
    result (performance_panel.follow) and refreshes it every tick."""
    form = ReceiverForm(airborne, targets, antenna_choices, resolve_antenna_name, transmitter_choices)
    binding = AttachmentBinding(form, attachment, on_apply)
    performance = ReceiverPerformancePanel()
    form.changed.connect(performance.refresh)
    window = PropertiesWindow(_title(binding, owner_label), [
        PropertyPage(("Basic",), _stack(form.group("identity"), form.group("basic")), binding),
        PropertyPage(("Link",), form.group("link"), binding),
        PropertyPage(("Antenna",), form.group("antenna"), binding),
        PropertyPage(("Performance",), performance,
                     note="Read-only. Follows the latest tick; before the first tick, this window's current values."),
    ], parent, title_for=lambda: _title(binding, owner_label))
    binding.setParent(window)
    form.setParent(window)
    window.attachment_form = form
    window.attachment_binding = binding
    window.performance_panel = performance
    return window
```

- [ ] **Step 5: MainWindow**

Import the two builders next to `build_antenna_properties_window`. In `_build_attachment_window_body`, before the `if attachment.type is AttachmentType.ANTENNA:` branch, add:

```python
        if attachment.type in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER):
            on_owner = lambda: self._attachments_by_owner.get(owner, [])
            comm_args = dict(
                # Legacy sector antennas have no gain of their own, so a
                # transmitter or receiver can't link to one.
                antenna_choices=lambda: [a.name for a in on_owner()
                                         if a.type is AttachmentType.ANTENNA and a.antenna.model != MODEL_SECTOR],
                resolve_antenna_name=lambda name: next(
                    (a.antenna for a in on_owner() if a.type is AttachmentType.ANTENNA and a.name == name), None),
            )
            if attachment.type is AttachmentType.TRANSMITTER:
                return build_transmitter_properties_window(
                    attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets,
                    self._apply_attachment, self,
                    receiver_choices=lambda: [a.name for a in on_owner() if a.type is AttachmentType.RECEIVER],
                    **comm_args,
                )
            return build_receiver_properties_window(
                attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets,
                self._apply_attachment, self,
                transmitter_choices=lambda: self._comm_transmitter_choices(owner), **comm_args,
            )
```

Add the helper next to `_owner_label`:

```python
    def _comm_transmitter_choices(self, receiver_owner: int | None) -> list[tuple[str, str, str]]:
        """A Receiver's Link from choices (spec 3.2): (label "Owner /
        Name", owner reference "sut" or "marker:<id>", transmitter name)
        for every comm Transmitter on every owner except the receiver's
        own (a link to the same owner would have zero range), the SUT
        first, then the platforms in map order."""
        owners = [None] + [marker.id for marker in self._emitter_markers if marker.id is not None]
        return [
            (f"{self._owner_label(owner)} / {a.name}", owner_ref(owner), a.name)
            for owner in owners if owner != receiver_owner
            for a in self._attachments_by_owner.get(owner, [])
            if a.type is AttachmentType.TRANSMITTER and a.transmitter.role == ROLE_COMM
        ]
```

(import `ROLE_COMM` from the model block). In `_build_attachment_properties_window`, replace the radar-only `open_antenna_requested` connection with:

```python
        if attachment.type in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER) or (
                attachment.type is AttachmentType.RADAR and form.antenna_form is not None):
            form.open_antenna_requested.connect(
                lambda name: self._open_antenna_by_name(attachment.owner_marker_id, name)
            )
        if attachment.type is AttachmentType.RECEIVER:
            # The Performance page shows the form's current values against
            # the receiver's latest link result, refreshed every tick.
            window.performance_panel.follow(
                form.settings,
                lambda: self._link_tick.results.get(attachment.id) if self._link_tick is not None else None,
            )
            self.comm_links_updated.connect(window.performance_panel.refresh)
```

Update the docstrings of both methods ("a radar, sensor, antenna, transmitter or receiver Properties window").

- [ ] **Step 6: Run the test and the older Properties scripts**

Run: `python verify_comm_properties_c3t8.py`. Expected: `ALL_CHECKS_PASSED`.
From SCRATCH: `verify_attachment_properties_c1t8.py`, `verify_antenna_properties_c2t9.py`. Expected: `ALL_CHECKS_PASSED` each. If a script checks the name-in-use message text "Another antenna on this platform", it still matches: the message names the type, and an antenna's reads the same.

- [ ] **Step 7: Commit**

```bash
rm -f verify_comm_properties_c3t8.py
git add fgcore/gui/widgets/attachment_property_pages.py fgcore/gui/main_window.py
git commit -m "feat(comms): Transmitter and Receiver Properties windows with a live Performance page

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Inserting: Insert Object, Insert menu, Object Browser, Attachments page, icons

**Files:**
- Create: `fgcore/gui/icons/transmitter.svg`, `fgcore/gui/icons/receiver.svg`
- Modify:
  - `fgcore/gui/widgets/insert_object_dialog.py`: `_ATTACHED_TYPES` becomes the public `ATTACHED_TYPES`.
  - `fgcore/gui/main_window.py`: `_build_insert_menu` reuses `ATTACHED_TYPES`.
  - `fgcore/gui/widgets/object_browser_panel.py`: `attachment_row_text`, the platform menu and the toggle text.
  - `fgcore/gui/widgets/attachment_property_pages.py`: `AttachmentsPage` buttons.
- Test: `SCRATCH\verify_comm_insert_c3t9.py`

**Interfaces:**
- Consumes: Task 2's types; `icon(name)` from `fgcore.gui.icons`.
- Produces:
  - `insert_object_dialog.ATTACHED_TYPES`, which lists Radar, Sensor, Antenna, Transmitter and Receiver.
  - Object Browser menu entries "Insert Transmitter" and "Insert Receiver", emitting `attachment_insert_requested(object_id, "transmitter" | "receiver")`.
  - Toggle text "Transmitting" / "Listening".
  - `AttachmentsPage` buttons "Add Transmitter" and "Add Receiver".

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_comm_insert_c3t9.py`:

```python
"""C3a Task 9: Transmitter and Receiver wherever Radar, Sensor and Antenna are offered."""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments.model import Attachment, AttachmentType, TransmitterSettings
from fgcore.gui.icons import icon
from fgcore.gui.widgets import insert_object_dialog
from fgcore.gui.widgets.attachment_property_pages import AttachmentsPage
from fgcore.gui.widgets.object_browser_panel import attachment_row_text
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

TX, RX = AttachmentType.TRANSMITTER, AttachmentType.RECEIVER
types = [t for t, _label, _icon in insert_object_dialog.ATTACHED_TYPES]
assert types == [AttachmentType.RADAR, AttachmentType.SENSOR, AttachmentType.ANTENNA, TX, RX], types
for name in ("transmitter", "receiver"):
    path = Path("fgcore/gui/icons") / f"{name}.svg"
    assert path.exists() and "<svg" in path.read_text(encoding="utf-8")
    assert not icon(name).isNull()

# Row text: a linked transmitter names its antenna, like a linked radar.
linked = Attachment(type=TX, name="Uplink", transmitter=TransmitterSettings(antenna=None, antenna_link="Dish"))
assert attachment_row_text(linked) == "Uplink → Dish"

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3a", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
f1 = window._on_emitter_added(28.60, 77.40, MarkerKind.EMITTER_STATIC, "F1", 50.0, 10.0, None, None, None, None,
                              None, altitude_ft=0.0)

# The Insert menu lists both new types.
texts = [a.text() for a in window._menus["insert"].actions()]
assert "Transmitter..." in texts and "Receiver..." in texts, texts

# Object Browser: Insert Transmitter / Insert Receiver on a platform row; the toggle reads Transmitting / Listening.
browser = window._object_browser_panel
menu = browser._context_menu_for(browser._object_items[f1])
emitted = []
browser.attachment_insert_requested.connect(lambda oid, kind: emitted.append((oid, kind)))
window._properties_windows.open = lambda *a, **k: None   # Insert opens Properties; not needed here
labels = [a.text() for a in menu.actions()]
assert "Insert Transmitter" in labels and "Insert Receiver" in labels, labels
next(a for a in menu.actions() if a.text() == "Insert Receiver").trigger()
assert emitted == [(f1, "receiver")], emitted
rx = next(a for a in window._attachments_by_owner[f1] if a.type is RX)
toggle = [a.text() for a in browser._attachment_menu(rx.id).actions()]
assert "Listening" in toggle, toggle
tx = window._add_attachment(f1, TX, open_properties=False)
assert "Transmitting" in [a.text() for a in browser._attachment_menu(tx.id).actions()]

# Attachments page: Add Transmitter / Add Receiver buttons.
page = AttachmentsPage(lambda: list(window._attachments_by_owner.get(f1, [])))
buttons = {b.text(): b for b in page.findChildren(QPushButton)}
assert "Add Transmitter" in buttons and "Add Receiver" in buttons, list(buttons)
added = []
page.add_requested.connect(added.append)
buttons["Add Receiver"].click()
assert added == ["receiver"]
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `cp "$SCRATCH/verify_comm_insert_c3t9.py" . && python verify_comm_insert_c3t9.py`
Expected: `AttributeError: module ... has no attribute 'ATTACHED_TYPES'`.

- [ ] **Step 3: Icons**

`fgcore/gui/icons/transmitter.svg` (a mast radiating waves, the same stroke style as `antenna.svg`):

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="#dce6ef" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 10v11"/><path d="M8 21h8"/><circle cx="12" cy="8" r="1.6" fill="#dce6ef" stroke="none"/><path d="M8.5 4.5a5 5 0 0 0 0 7"/><path d="M15.5 4.5a5 5 0 0 1 0 7"/><path d="M5.5 2a9 9 0 0 0 0 12"/><path d="M18.5 2a9 9 0 0 1 0 12"/></svg>
```

`fgcore/gui/icons/receiver.svg` (a dish with an incoming arrow):

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="#dce6ef" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10a8 8 0 0 0 10 10z"/><path d="M9 15l-3 6h8"/><path d="M20 4l-7 7"/><path d="M13 7v4h4"/></svg>
```

- [ ] **Step 4: Insert Object dialog and the Insert menu**

In `insert_object_dialog.py`, rename `_ATTACHED_TYPES` to `ATTACHED_TYPES` (its two uses) and extend it:

```python
# The attached-object types the dialog's "Attached Objects" list and the
# Insert menu offer: (type, label, icon name).
ATTACHED_TYPES = ((AttachmentType.RADAR, "Radar", "radar"), (AttachmentType.SENSOR, "Sensor", "sensor"),
                  (AttachmentType.ANTENNA, "Antenna", "antenna"),
                  (AttachmentType.TRANSMITTER, "Transmitter", "transmitter"),
                  (AttachmentType.RECEIVER, "Receiver", "receiver"))
```

In `main_window.py` add `ATTACHED_TYPES` to the existing import from `insert_object_dialog`. In `_build_insert_menu` replace the inline three-tuple loop header with `for attachment_type, label, icon_name in ATTACHED_TYPES:` (body unchanged). In `open_insert_object_dialog`'s docstring, "(Radar/Sensor/Antenna)" becomes "(Radar/Sensor/Antenna/Transmitter/Receiver)". `_insert_attachment` (about line 5019) already passes the type through generically to `_attach_copy` / `_add_attachment`; only its docstring changes: "an attached Radar, Sensor or Antenna" becomes "an attached Radar, Sensor, Antenna, Transmitter or Receiver". If `_add_attachment` names only radar/sensor/antenna in a branch (it calls `default_attachment(kind, ...)`, which Task 2 extended), extend it the same way and list it in your report.

- [ ] **Step 5: Object Browser**

In `object_browser_panel.py`:
- Import `antenna_settings_holder` from the model.
- `attachment_row_text`:

```python
def attachment_row_text(attachment: Attachment) -> str:
    """An attachment's row text: its name, then " → <antenna>" for a
    radar, transmitter or receiver linked to an Antenna attachment (C2
    spec 3.4), then " (off)" when it is switched off."""
    text = attachment.name
    holder = antenna_settings_holder(attachment)
    if holder is not None and holder.antenna_link is not None:
        text += f" → {holder.antenna_link}"
    return text if attachment.enabled else f"{text} (off)"
```

- After the "Insert Antenna" action add:

```python
            menu.addAction(icon("transmitter"), "Insert Transmitter").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "transmitter"))
            menu.addAction(icon("receiver"), "Insert Receiver").triggered.connect(
                lambda: self.attachment_insert_requested.emit(object_id, "receiver"))
```

  and add "Insert Transmitter, Insert Receiver" to `_context_menu_for`'s and the module's docstring lists. The Paste Attachment tooltip "Copy a radar, sensor or antenna first (right-click it > Copy)" becomes "Copy an attachment first (right-click it > Copy)".

- The toggle text map:

```python
        toggle_text = {AttachmentType.RADAR: "Radiating", AttachmentType.SENSOR: "Active",
                       AttachmentType.TRANSMITTER: "Transmitting",
                       AttachmentType.RECEIVER: "Listening"}.get(attachment.type, "Enabled")
```

  and the `_attachment_menu` docstring's list.

- [ ] **Step 6: Attachments page**

In `AttachmentsPage.__init__` add, after `add_antenna`:

```python
        add_transmitter = QPushButton(icon("transmitter"), "Add Transmitter")
        add_transmitter.clicked.connect(lambda: self.add_requested.emit(AttachmentType.TRANSMITTER.value))
        add_receiver = QPushButton(icon("receiver"), "Add Receiver")
        add_receiver.clicked.connect(lambda: self.add_requested.emit(AttachmentType.RECEIVER.value))
```

Put both in the buttons loop after `add_antenna`, and add them to the class docstring.

- [ ] **Step 7: Run the test and the older insert/browser scripts**

Run: `python verify_comm_insert_c3t9.py`. Expected: `ALL_CHECKS_PASSED`.
From SCRATCH: `verify_insert_attachments_c1t10.py`, `verify_insert_antenna_c2t10.py`, `verify_browser_library_c1t9.py`. Expected: `ALL_CHECKS_PASSED` each. A script that imports `_ATTACHED_TYPES` or counts exactly three attached types gets a test-side update in its **SCRATCH copy** (ruling 11); list it.

- [ ] **Step 8: Commit**

```bash
rm -f verify_comm_insert_c3t9.py
git add fgcore/gui/icons/transmitter.svg fgcore/gui/icons/receiver.svg fgcore/gui/widgets/insert_object_dialog.py fgcore/gui/main_window.py fgcore/gui/widgets/object_browser_panel.py fgcore/gui/widgets/attachment_property_pages.py
git commit -m "feat(comms): insert Transmitters and Receivers from Insert Object, the Object Browser and Attachments pages

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: The Link Budget window

**Files:**
- Create: `fgcore/gui/widgets/link_budget_window.py`
- Modify: `fgcore/gui/main_window.py` (state next to `self._link_tick`; signal wiring next to `attachment_properties_requested` at about line 1465; `_remove_attachment`; `_clear_scenario_objects`)
- Test: `SCRATCH\verify_link_budget_window_c3t10.py`

**Interfaces:**
- Consumes:
  - Task 3: `link_budget_text`.
  - Task 5: `comm_links_updated`, `_link_tick`.
  - Task 6: `EmittersPanel.link_budget_requested`.
- Produces:
  - `LinkBudgetWindow(title, text_fn, parent=None)` (a top-level `QWidget` window): `refresh()`, `text() -> str`, `copy_button`.
  - MainWindow: `self._link_budget_windows: dict[int, LinkBudgetWindow]`, `_open_link_budget(receiver_id)`, `_link_budget_text(receiver_id) -> str`, `_close_link_budget(receiver_id)`.

Behaviour (spec 3.5):
- **Opening:** one window per receiver; opening it again raises the open one. It is top-level and non-modal.
- **Updates:** refreshed on every `comm_links_updated` (every tick and every clear) and on `attachments_changed` (renames).
- **After a disconnect** it reads "No link data yet".
- **Closing:** closed when its receiver is deleted, and all of them on Close/New.
- **Copy** puts the text on the clipboard.

- [ ] **Step 1: Write the failing test**

Save as `SCRATCH\verify_link_budget_window_c3t10.py`:

```python
"""C3a Task 10: the Link Budget window."""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)
for _name in ("information", "warning", "critical"):
    setattr(QMessageBox, _name, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
TMP = tempfile.mkdtemp(prefix="fc_verify_")
DB = os.path.join(TMP, "verify.sqlite3")

from fgcore.attachments.model import AttachmentType, default_attachment
from fgcore.gui.widgets.link_budget_window import LinkBudgetWindow
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3a", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
window._sim_elapsed_clock.now = lambda: 100.0


def platform(name, lat, lon):
    return window._on_emitter_added(lat, lon, MarkerKind.EMITTER_STATIC, name, 50.0, 10.0, None, None, None, None,
                                    None, altitude_ft=0.0)


def tick():
    window._last_aircraft_position = (28.60, 77.20)
    window._last_aircraft_altitude_ft = 8000.0
    window._last_aircraft_heading_deg = 30.0
    window._last_sut_sample_received_at = time.time()
    window._update_los_readings()


f1, f2 = platform("F1", 28.60, 77.40), platform("F2", 28.60, 77.60)
t1 = window._attach_copy(f1, default_attachment(AttachmentType.TRANSMITTER, None, None, []))
r2 = window._attach_copy(f2, default_attachment(AttachmentType.RECEIVER, None, None, []))

# Opened from the results table's signal (double-click / Link Budget...); before a tick it says there's no data.
window._emitters_panel.link_budget_requested.emit(r2.id)
lb = window._link_budget_windows[r2.id]
assert isinstance(lb, LinkBudgetWindow) and lb.isWindow() and not lb.isModal()
assert "No link data yet" in lb.text()
# Every tick refreshes it: one hop, F1 -> F2, Up.
tick()
assert "Hop 1 of 1: F1 / " in lb.text() and "Up" in lb.text() and "Margin" in lb.text(), lb.text()
# Reopening raises the same window; a transmitter's id opens nothing.
window._open_link_budget(r2.id)
assert window._link_budget_windows[r2.id] is lb and len(window._link_budget_windows) == 1
window._open_link_budget(t1.id)
assert t1.id not in window._link_budget_windows
# Copy puts the budget on the clipboard.
lb.copy_button.click()
assert QGuiApplication.clipboard().text() == lb.text()
# Disconnect: back to "No link data yet".
window._disconnect()
assert "No link data yet" in lb.text()
# Deleting the receiver closes its window.
window._remove_attachment(r2.id)
assert r2.id not in window._link_budget_windows
# Close/New closes every Link Budget window.
r3 = window._attach_copy(f2, default_attachment(AttachmentType.RECEIVER, None, None, []))
window._open_link_budget(r3.id)
assert r3.id in window._link_budget_windows
window._clear_scenario_objects()
assert window._link_budget_windows == {}
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `cp "$SCRATCH/verify_link_budget_window_c3t10.py" . && python verify_link_budget_window_c3t10.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.gui.widgets.link_budget_window'`.

- [ ] **Step 3: Write `fgcore/gui/widgets/link_budget_window.py`**

```python
"""The Link Budget window (C3a, docs/superpowers/specs/2026-12-12-comm-
links-jamming-c3-design.md section 3.5): one receiver's link budget,
term by term and hop by hop, as read-only monospace text
(fgcore.comms.report.link_budget_text), with a Copy button that puts
the same text on the clipboard. A separate top-level, non-modal window,
so it never covers the embedded FlightGear view. MainWindow refreshes
it every tick. Styling comes only from theme.qss."""

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget


class LinkBudgetWindow(QWidget):
    """title: the window title. text_fn() returns the budget text to
    show now; refresh() re-reads it (MainWindow connects its
    comm_links_updated and attachments_changed signals to refresh, a
    method of this widget, so Qt drops those connections when the
    window is deleted). Closing the window deletes it."""

    def __init__(self, title: str, text_fn: Callable[[], str], parent=None):
        super().__init__(parent, Qt.Window)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self._text_fn = text_fn
        self._view = QPlainTextEdit()
        self._view.setReadOnly(True)
        self._view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self._view.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.copy_button = QPushButton("Copy")
        self.copy_button.setToolTip("Copy the whole budget to the clipboard as plain text.")
        self.copy_button.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.text()))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.copy_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self._view, stretch=1)
        layout.addLayout(buttons)
        self.resize(560, 640)
        self.refresh()

    def refresh(self) -> None:
        """Shows text_fn()'s text. Unchanged text is not set again, so
        the scroll position and any selection survive a tick."""
        text = self._text_fn()
        if text != self._view.toPlainText():
            self._view.setPlainText(text)

    def text(self) -> str:
        """The text shown now."""
        return self._view.toPlainText()
```

- [ ] **Step 4: MainWindow**

- Import `LinkBudgetWindow` and `from fgcore.comms.report import link_budget_text`.
- Next to `self._link_tick` add:

```python
        # Open Link Budget windows by receiver attachment id (spec 3.5).
        self._link_budget_windows: dict[int, LinkBudgetWindow] = {}
```

- Next to the `attachment_properties_requested` connection (about line 1465) add `self._emitters_panel.link_budget_requested.connect(self._open_link_budget)`.
- Add the methods, next to `_open_attachment_properties`:

```python
    def _open_link_budget(self, receiver_id: int) -> None:
        """Link Budget... / double-clicking a Receiver row (spec 3.5): opens
        that receiver's Link Budget window, or raises it when it is open
        already. Anything but a Receiver id is ignored. The window follows
        every tick and every rename."""
        window = self._link_budget_windows.get(receiver_id)
        if window is None:
            attachment = self._attachment_by_id(receiver_id)
            if attachment is None or attachment.type is not AttachmentType.RECEIVER:
                return
            window = LinkBudgetWindow(
                f"Link Budget - {attachment.name} on {self._owner_label(attachment.owner_marker_id)}",
                lambda: self._link_budget_text(receiver_id), self,
            )
            self._link_budget_windows[receiver_id] = window
            window.destroyed.connect(lambda _obj=None, rid=receiver_id: self._link_budget_windows.pop(rid, None))
            self.comm_links_updated.connect(window.refresh)
            self.attachments_changed.connect(window.refresh)
        window.show()
        window.raise_()
        window.activateWindow()

    def _link_budget_text(self, receiver_id: int) -> str:
        """The Link Budget window's text for one receiver: its latest
        LinkResult written out by link_budget_text, each hop's ends named
        "Owner / Name"."""
        attachment = self._attachment_by_id(receiver_id)
        if attachment is None:
            return "This receiver no longer exists."
        result = self._link_tick.results.get(receiver_id) if self._link_tick is not None else None

        def label_for(owner, attachment_id) -> str:
            end = self._attachment_by_id(attachment_id)
            return f"{self._owner_label(owner)} / {end.name if end is not None else f'#{attachment_id}'}"

        return link_budget_text(f"{attachment.name} on {self._owner_label(attachment.owner_marker_id)}", result,
                                label_for)

    def _close_link_budget(self, receiver_id: int | None = None) -> None:
        """Closes one receiver's Link Budget window (receiver_id), or
        every one of them (None)."""
        ids = list(self._link_budget_windows) if receiver_id is None else [receiver_id]
        for rid in ids:
            window = self._link_budget_windows.pop(rid, None)
            if window is not None:
                window.close()
```

- In `_remove_attachment`, after `self._properties_windows.close(("attachment", attachment_id))`, add `self._close_link_budget(attachment_id)`.
- In `_clear_scenario_objects`, after `self._properties_windows.close_all()`, add `self._close_link_budget()`.

- [ ] **Step 5: Run the test**

Run: `python verify_link_budget_window_c3t10.py`. Expected: `ALL_CHECKS_PASSED`.

- [ ] **Step 6: Commit**

```bash
rm -f verify_link_budget_window_c3t10.py
git add fgcore/gui/widgets/link_budget_window.py fgcore/gui/main_window.py
git commit -m "feat(comms): Link Budget window, one per receiver, refreshed every tick

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Documentation, live checklist, the full regression

**Files:**
- Create:
  - `certification/code_walkthrough/comms_modulation.md` and `certification/code_walkthrough/comms_link_budget.md`
  - `docs/superpowers/plans/2026-12-12-comm-links-c3a-live-checklist.md`
- Modify: `certification/code_walkthrough/INDEX.md`, `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`

**Interfaces:**
- Consumes: everything above.
- Produces: docs only.

- [ ] **Step 1: The two walkthroughs**

Open `certification/code_walkthrough/antenna_patterns.md`. It is the format to follow (DO-178C-style code walkthrough: purpose, inputs and outputs, each function's steps, the formulas with their published source, and the checks that cover them). Write:
- **`comms_modulation.md`** covers `fgcore/comms/modulation.py`:
  - Q(x) via `math.erfc`;
  - each modulation's BER expression, with Gray coding and the source (Sklar or Proakis);
  - the 0.5 clamp;
  - coding gain as a flat shift;
  - the required-Eb/N0 bisection (range −10 to 60 dB, 80 steps) and its accuracy;
  - the signal bandwidth (roll-off 0.35, MSK 1.5·Rb, FSK 2·Rb);
  - the checks in `tests/check_comms_physics.py` that cover each item.
- **`comms_link_budget.md`** covers `fgcore/comms/link_budget.py`, `links.py` and `report.py`:
  - noise temperature (Pozar);
  - G/T, C/N0, Eb/N0 and C/N;
  - status and margin;
  - Auto and named pairing, and band overlap;
  - the hop (Simple and Complex, antenna gain via C2's `beam_gain`, tracking, dangling and sector links as 0 dBi);
  - relays: bent-pipe 1/C/N0 addition, regenerative BER folding, loop detection and the 8-hop limit;
  - error isolation ("invalid values");
  - map lines;
  - the Link Budget text;
  - the checks that cover each item.
- Name every function by its real name, quote the constants, and mark the two known simplifications that carry `ponytail:` comments: coding gain as a flat shift, and the bandwidth rule.

Add both to `INDEX.md` in its existing table format.

- [ ] **Step 2: HOW_TO_USE**

In `progress/HOW_TO_USE.md`, add a section **"Communication links"** after the antenna section. Plain user wording:
- Inserting a Transmitter or Receiver (Insert Object > Attached Objects, the Object Browser's Insert Transmitter / Insert Receiver, or a platform's Attachments page).
- Simple and Complex models, and what each field means.
- Link from: Auto (strongest in band) or a named transmitter.
- Target BER and "Marginal below".
- Reading the results table's Eb/N0, BER, Margin and Link columns, and the SUT row.
- Map lines (green, amber, red, dashed) and View > Show Comm Links.
- Relays (bent pipe or regenerative; the transmitter's Relay page).
- The Link Budget window (double-click a Receiver row; Copy).
- Limits: free-space only, with no rain, atmosphere or multipath (spec section 5). Links are worked out only while FlightGear is connected.

- [ ] **Step 3: Live checklist**

Create `docs/superpowers/plans/2026-12-12-comm-links-c3a-live-checklist.md` with exactly this content:

```markdown
# Comm Links C3a - live checks in FlightGear

Run with FlightGear started from FlightCore, a scenario open, the SUT airborne. Links are worked out on the 1 Hz line-of-sight tick, so give each change a few seconds. Read results in the Emitters dock: the new columns **Eb/N0 (dB)**, **BER**, **Margin (dB)** and **Link** are at the right-hand end.

1. **Default pair.**
   - Setup: insert two Facilities about 50 km apart on open ground. On the first, Insert > Transmitter... > Insert Default; on the second, Insert > Receiver... > Insert Default.
   - Expected: the receiver's row reads Link **Up** with a margin of about 23.6 dB (17.6 dB at 100 km, plus 6 dB for half the range); the transmitter's row reads **transmitting**; a green line joins the two Facilities on the 2D map.
2. **Out of range.**
   - Setup: give the SUT a Receiver (Insert Default) and fly away from the transmitting Facility in a straight line.
   - Expected: the SUT row appears at the top of the table with the receiver under it; Margin falls as range grows; Link changes Up → **Marginal** (margin under 3 dB) → **Down** once the margin is negative, near the range the receiver's Properties > Performance page gave as "Range at 0 dB margin". The line turns green → amber → red.
3. **Terrain.**
   - Setup: fly the SUT low behind a ridge from the transmitting Facility.
   - Expected: Link reads **Down: terrain** and the map line is dashed red; climbing back into view restores it.
4. **Relay.**
   - Setup: an Aircraft platform flying between the SUT and a distant Facility. On the Aircraft: a Receiver with Link from = the SUT's Transmitter (give the SUT one), and a Transmitter at 2000 MHz whose Relay page says Relay of that receiver, bent pipe. On the Facility: a Receiver with Link from = the Aircraft's relay transmitter.
   - Expected: the Facility receiver is Up through two hops; its Link Budget window (double-click its row) shows "Hop 1 of 2" and "Hop 2 of 2" and an "End to end" block; the relay transmitter's row reads **relaying**. Switching the relay to **regenerative** changes the BER; turning the SUT's transmitter off makes the relay read **no input** and the Facility receiver **Down: relay input down**.
5. **Link Budget window.**
   - Action: press Copy in a Link Budget window and paste into Notepad; then rename the transmitter it uses (Object Browser > Rename...); then delete that transmitter.
   - Expected: the pasted text matches the window; after the rename the receiver still links to it (the window shows the new name); after the delete the receiver reads **Down: no transmitter**.
6. **Complex model with a tracking dish.**
   - Setup: set the transmitting Facility's Transmitter to Complex, power 40 dBm, line loss 1 dB, with an embedded Gaussian 5° x 5° antenna whose Pointing is Track, target SUT.
   - Expected: the SUT receiver's margin rises by roughly the dish's peak gain (about 30 dB) compared with the isotropic Simple transmitter, and stays up as the SUT moves (the dish follows it).
7. **Scenario round trip and the toggle.**
   - Action: Scenario > Save, close, reopen; then untick View > **Show Comm Links**, restart FlightCore.
   - Expected: every transmitter, receiver, link and relay is back with the same Link values; the map lines are hidden after the restart until the toggle is ticked again.
```

- [ ] **Step 4: PROGRESS_LOG**

Add an entry at the top of `progress/PROGRESS_LOG.md`, in its usual format, covering:
- what C3a added;
- the plan rulings (link_from through `save_id`; links only while FlightGear is connected; the SUT row; sector antennas as 0 dBi for comms);
- the test-side updates made to older verify scripts;
- that the live checklist has not been run yet.

- [ ] **Step 5: Full regression**

From the worktree root, run each of these SCRATCH scripts (copy, run, delete) and record the last line of each in your report:
- `verify_comm_model_c3t2.py`, `verify_links_c3t3.py`, `verify_link_budget_report_c3t3.py`, `verify_comm_storage_c3t4.py`, `verify_comm_tick_c3t5.py`, `verify_comm_results_c3t6.py`, `verify_comm_forms_c3t7.py`, `verify_comm_properties_c3t8.py`, `verify_comm_insert_c3t9.py`, `verify_link_budget_window_c3t10.py`;
- every C1/C2 script: `verify_attachment_model_c1t1.py`, `verify_attachment_detection_c1t2.py`, `verify_attachment_storage_c1t3.py`, `verify_los_attachments_c1t4.py`, `verify_scenario_v2_c1t5.py`, `verify_results_tree_c1t6.py`, `verify_attachment_forms_c1t7.py`, `verify_attachment_properties_c1t8.py`, `verify_browser_library_c1t9.py`, `verify_insert_attachments_c1t10.py`, `verify_wedges_library_c1t11.py`, `verify_flat_fields_removed_c1t12.py`, `verify_final_fixes_c1.py`, `verify_antenna_model_c2t1.py`, `verify_patterns_c2t2.py`, `verify_scan_c2t3.py`, `verify_pattern_files_c2t4.py`, `verify_antenna_detection_c2t5.py`, `verify_tick_antennas_c2t6.py`, `verify_antenna_links_c2t7.py`, `verify_antenna_form_c2t8.py`, `verify_antenna_properties_c2t9.py`, `verify_insert_antenna_c2t10.py`, `verify_results_gain_c2t11.py`, `verify_final_fixes_c2.py`, `verify_workspace_smoke_t16.py`.

Then run:
- `python tests/check_comms_physics.py`. Expected: `COMMS_PHYSICS_OK`.
- The regression check from Task 1 Step 1. Expected: `REGRESSION_OK`.

Every script must print `ALL_CHECKS_PASSED`; `verify_final_fixes_c1.py` also prints "FAILED: []" before that line, which is its normal output.

- [ ] **Step 6: Graph and commit**

Run `graphify update .`. It has failed in several earlier sessions (a segfault, or a silent no-op). If it fails, say so in the report and carry on; never commit `graphify-out/cache/`.

```bash
git add certification/code_walkthrough/comms_modulation.md certification/code_walkthrough/comms_link_budget.md certification/code_walkthrough/INDEX.md progress/HOW_TO_USE.md progress/PROGRESS_LOG.md docs/superpowers/plans/2026-12-12-comm-links-c3a-live-checklist.md
git commit -m "docs(comms): C3a walkthroughs, user guide section, live checklist, progress log

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

If `graphify update .` changed tracked files under `graphify-out/` other than `cache/`, commit them in a separate commit: `chore(graphify): refresh graph after C3a`.
