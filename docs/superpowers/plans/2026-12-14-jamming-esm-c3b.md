# Jamming, Interference and ESM (C3b) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:**
- A Transmitter can be a **noise jammer** (barrage or spot). It lowers the Detection % of radars in its band and the margin of comm links in its band; the table shows J/S and burn-through range.
- Other comm transmitters in a receiver's band count as **interference**.
- A Receiver can be an **ESM receiver**: it lists what it hears by sensitivity and replaces its owner's RWR model.
- Every existing number stays unchanged while no jammer or ESM receiver exists.

**Architecture:**
- **Physics:** a new pure `fgcore/comms/jamming.py` holds J in a victim's band, S/(N+J), J/S and burn-through.
- **Radars:** `fgcore/los/attachment_detection.py` applies jammer sources to a radar result (`_jammed`), and gives the radar EIRP an ESM receiver sees (`radar_eirp_toward_dbm`, sharing the RWR's sweep logic through `rwr_rel_db`).
- **Comm links:** `fgcore/comms/links.py` adds J0 and I0 to every hop's noise, works out "Down: jammed" and the jam lines, and builds `JammerSource`s for the radar path.
- **ESM:** a new `fgcore/comms/esm.py` decides what each ESM receiver hears.
- **The tick:** `MainWindow._update_los_readings` evaluates comm links and ESM first, over one memoised line-of-sight callback. It then runs the radar loop with jammer sources, takes RWR from ESM receivers where an owner has one, and draws dotted purple jam lines.
- **UI:** the results table, forms, Properties pages, Insert entries and the Link Budget text gain the new fields.

**Tech Stack:** Python 3.14 (`python` on PATH), PySide6 6.11, SQLite (`flightgear_logs.sqlite3`). No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md`. This plan covers C3b: spec section 4, and the C3b parts of sections 1.2, 1.3, 1.5, 1.6, 2.8, 3.6, 6 and 7. C3a (sections 1 to 3) is merged on master `b8591634`. Executors read the spec.

## Global Constraints

- **Existing numbers must not change.** With no jammer and no ESM receiver, every Detection %, Signal (dBm), SUT RWR, Emitter RWR, EOIR, SUT detects, Gain to target, Painted, Eb/N0, BER, Margin and Link value is identical to master `b8591634`.
  - Task 1 Step 1 captures a baseline **before any code change**.
  - Tasks 3, 6 and 11 compare against it.
- **Offline and our own work.** Formulas come from Adamy (*EW 101*), Schleher, Skolnik and ITU-R P.525. Never copy STK code, help text or data.
- **No new dependencies.** No SciPy or NumPy in `fgcore/comms/`.
- **Never run a recursive `grep -r` over `fgcore/`** or over the scratchpad's tree copies: `fgcore/` holds about 300,000 tracked map-tile files. Use `git grep -n "pattern" -- "*.py"`, or name the files.
- **Tests follow the project convention:**
  - A throwaway `verify_<name>.py` is copied into the **worktree root** and run there with `python verify_<name>.py`. It uses plain `assert`s and prints `ALL_CHECKS_PASSED` last.
  - Delete it from the worktree after it runs; never commit it. No pytest.
  - The scratchpad `C:\Users\drrad\AppData\Local\Temp\claude\374ed535d24479d6\e5077fcb-6281-46b0-83c4-226377face5e\scratchpad\` is called `SCRATCH` below. In bash: `SCRATCH="/c/Users/drrad/AppData/Local/Temp/claude/374ed535d24479d6/e5077fcb-6281-46b0-83c4-226377face5e/scratchpad"`.
  - This plan's verify scripts and patches are already saved under `$SCRATCH/c3bdraft/`. Each task also prints them in full. If a file is missing, create it from the task's block, byte for byte.
    A patch recreated from this plan must be saved with LF line endings, or `git apply` rejects it.
  - Known harmless quirks after the `ALL_CHECKS_PASSED` line: exit code 127, or a 0xC0000409 Qt teardown crash. Both happen on master too.
  - The in-repo tests `tests/check_comms_physics.py` (prints `COMMS_PHYSICS_OK`) and `tests/check_comms_links.py` (prints `COMMS_LINKS_OK`) **are** committed. Run them as `python tests/check_comms_physics.py` and `python tests/check_comms_links.py`.
- **MainWindow verify scripts:**
  - Every one passes `db_path=<a temp file>` and patches `QMessageBox`.
  - None ever launches FlightGear or opens the real `flightgear_logs.sqlite3`.
  - The scripts in this plan already do all this.
- **How code arrives in this plan.** Each task's code is a unified diff against the previous task's state, generated from a tested draft.
  - Apply it from the worktree root with `git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/taskN.patch"`.
  - If `git apply` refuses a hunk, stop and report BLOCKED with its message. Do not hand-merge.
  - After applying, **read the whole diff** (`git diff`) and check it against the task's description and the spec section it cites; you own the code you commit.
  - Fix anything wrong in a follow-up edit and say so in your report.
- **Comments and docstrings** explain **what the code does and how**, in full sentences, matching the surrounding code. Never write minimal why-only comments.
- **Staging rules:**
  - Never stage `.claude/settings.json`, `certification.rar`, `.claude/worktrees/`, `graphify-out/cache/` or `fgcore/launcher/flightgear_launcher.py`.
  - Stage by explicit path, never `git add -A` or `git add .`.
- Commit messages end with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Theme:** dark theme only, styled by `fgcore/gui/theme.qss`. No `setStyleSheet(` in new widget code. Field errors use `fgcore/gui/widgets/field_errors.py` (a red border plus a message under the field), never a popup.
- **Scenario files:** stay at version 4. The new fields have defaults, so C3a files load unchanged.
- **Worktree:** `d:\Project jaitra\FlightGear Saves\Flight Core V2\.claude\worktrees\jamming-c3b`, on branch `feature/jamming-c3b`, cut from `master` (`b8591634` or later). All work and commits happen there.

## Rulings made while writing this plan

1. **Where the code goes.**
   - The pure maths is in `fgcore/comms/jamming.py`.
   - The attachment-aware parts are in the existing modules: jammer sources and comm J/I in `links.py`, radar jamming in `attachment_detection.py`.
   - ESM is a new `fgcore/comms/esm.py`. It reuses `links._Evaluator` (the package-private evaluator) for line of sight, EIRP and antenna gain, so a Complex jammer's ERP toward an ESM receiver is the same number the link budget uses.
2. **Tick order.** MainWindow builds the owners' end states and one memoised line-of-sight callback first. It then evaluates the comm links and the ESM receivers *before* the radar loop (the radar loop reads the ESM results; the links don't depend on the radars). The map lines are pushed after the radar loop, so the radar jam lines join them.
3. **ESM is evaluated after the comm links,** so a relay transmitter counts as an emitter only while its link tick status is "relaying".
4. **Only Add Jammer is a menu entry.** An ESM receiver is made by inserting a Receiver and switching its Role to ESM (spec 4.7 asks only for Add Jammer). The menus pass `"jammer"` (`ROLE_JAMMER`) as a type value. `ATTACHED_TYPES` rows gain a fourth element, the role.
5. **`PropertiesWindow.set_page_hidden(path, hidden)`** hides a jammer's Signal and Relay pages and an ESM receiver's Link and Performance pages, following the Role combo as it is loaded or edited.
6. **Forms carry the new fields.**
   - `TransmitterForm.settings()` and `ReceiverForm.settings()` now carry role, technique and bandwidth, and the ESM fields.
   - Picking a technique sets its default bandwidth. A user's switch to jammer turns Relay of off.
   - The Relay of combo lists comm receivers only.
7. **The Link Budget window opens for comm receivers only.** Double-clicking an ESM row opens its Properties.
8. **Dangling-reference logging** covers a jammer's or ESM receiver's `antenna_link` too. `link_from` and `relay_of` are still checked for comm roles only.
9. **Interference** I0 from another comm transmitter is its EIRP toward the receiver, with free-space loss and the receiver's G/T toward it, both at the receiver's frequency. A relay counts only while it is sending. Like Auto pairing, a layout where two relays feed each other can depend on owner order.
10. **Jam lines.** A comm jam line joins a jammer's owner and a receiver's owner when the jammer's J/N at that receiver's last hop is above 0 dB. A radar jam line comes from `AttachmentResult.jammed_by` (jammers whose own J is above the radar's noise).
11. **J/S and Burn-through appear on platform radar rows only;** the SUT's radars have no rows (C3a plan ruling 5).
12. **`REASON_JAMMED = "jammed"`** is the reason for a radar that would detect without jamming but doesn't with it. The links module has its own constant of the same value.
13. **`LinkTick.esm`** holds each ESM receiver's hits (`EsmHit` list, loudest first), filled by MainWindow; the panel reads it for `hears N`. Each hit's label ("Owner / Name") is built by a callback MainWindow passes in.
14. **RWR replacement counts radars only.** An owner's SUT RWR / Emitter RWR / blips come from the radars its ESM receivers hear. Jammers and comm transmitters an ESM hears show in its `hears N` list only. Emitters on an ESM's own owner are not heard (zero range).
15. **The Link Budget's jammer names.** `report.py` names each jammer with `label_for(None, jammer_id)`. MainWindow's `label_for` now names an existing attachment by its own owner, falling back to the hop's owner only for a deleted one.
16. **Test-side updates of older scratch scripts** (spec section 6) are made by `$SCRATCH/c3bdraft/update_c3a_tests.py`, which is idempotent:
    - `verify_comm_model_c3t2.py`: the roles "jammer" and "esm" are now valid; it uses "decoy".
    - `verify_comm_insert_c3t9.py`: `ATTACHED_TYPES` rows carry a role, and there is a Jammer row.
    - `verify_comm_results_c3t6.py`, `verify_results_tree_c1t6.py`, `verify_results_gain_c2t11.py`: two more columns at the end.

    `verify_insert_object_t15.py` already fails on master (it still expects C2's three attached types) and is not in this plan's regression list.

## File Structure

**Create**

| File | Responsibility |
|---|---|
| `fgcore/comms/jamming.py` | `JammerSource`, `JamTotal`, `jammer_dbm`, `jamming_in_band`, `jammed_snr`, `burn_through_km`, `j_to_s_db`, `dbm_to_mw`, `mw_to_dbm`, burn-through constants |
| `fgcore/comms/esm.py` | `EsmHit`, `is_esm`, `esm_owners`, `evaluate_esm` |
| `certification/code_walkthrough/comms_jamming.md` | Code walkthrough of the C3b code |
| `docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md` | Live checks in FlightGear |

**Modify**

| File | Change |
|---|---|
| `fgcore/attachments/model.py` | Roles `jammer`/`esm`, techniques, jammer bandwidth, ESM fields, validation, `default_jammer`, `next_attachment_name(prefix=)` |
| `fgcore/los/attachment_detection.py` | `REASON_JAMMED`; `js_db`/`burn_through_km`/`jammed_by` on results and readouts; `radar_rf_value`, `_sector_gain_dbi`, `_gain_toward`, `_jammed`; `jammers=` on `radar_detects`/`radar_result`; `rwr_rel_db`, `radar_eirp_toward_dbm` |
| `fgcore/comms/links.py` | Hop J/N, I/N, `effective_cn0_dbhz`; `margin_clear_db`; `JamLine`, `jam_lines`, `esm` on `LinkTick`; `eirp_toward`/`gt_toward`; `relay_sending`; `jammer_sources`; `interference`; "Down: jammed"; jammer status |
| `fgcore/comms/report.py` | J/N, I/N, C/(N0+J0+I0), Jammed by, margin without J and I, C/(N+J+I) |
| `fgcore/gui/main_window.py` | Tick order, `_owner_line_of_sight`, ESM-driven RWR, jammer sources on radars, `_push_comm_lines`, dangling `antenna_link` for all roles, Relay-of choices, Add Jammer routing, Link Budget jammer labels |
| `fgcore/gui/widgets/map_view.py` | `JAM_LINE_STATUS`, dotted purple jam lines |
| `fgcore/gui/widgets/emitters_panel.py` | J/S (dB) and Burn-through (km) columns, jammer and ESM rows, ESM double-click |
| `fgcore/gui/widgets/comm_forms.py` | Role, technique, jammer bandwidth; ESM sensitivity, range, gain |
| `fgcore/gui/widgets/properties_window.py` | `set_page_hidden`, `is_page_hidden` |
| `fgcore/gui/widgets/attachment_property_pages.py` | Pages hidden by role; Add Jammer button |
| `fgcore/gui/widgets/insert_object_dialog.py` | Jammer row (`ATTACHED_TYPES` role), `selected_role`, From File check |
| `fgcore/gui/widgets/object_browser_panel.py` | Insert Jammer |
| `tests/check_comms_physics.py` | C3b physics checks |
| `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`, `certification/code_walkthrough/INDEX.md` | Docs |

## Task order and dependencies

Tasks 1 to 11 run in order; each patch applies on top of the previous task's commit.
- Tasks 1 to 5 are model and maths (no GUI).
- Task 6 is the tick.
- Tasks 7 to 10 are UI.
- Task 11 is docs and the full regression.


---

### Task 1: Baseline capture, then the jamming maths

Spec 4.2 to 4.4. A new pure module with no FlightCore imports beyond `dataclasses` and `math`.

**Files:**
- Create: `fgcore/comms/jamming.py`
- Modify (committed test): `tests/check_comms_physics.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces (`fgcore.comms.jamming`):
  - constants `BURN_THROUGH_MIN_KM = 0.001`, `BURN_THROUGH_ITERATIONS = 60`, `BURN_THROUGH_PD = 0.5`;
  - `@dataclass(frozen=True) JammerSource(attachment_id: int, owner: int | None, azimuth_deg: float, elevation_deg: float, range_km: float, erp_dbm: float, frequency_mhz: float, bandwidth_mhz: float, self_protection: bool = False)`. Azimuth, elevation and range are from the victim's owner to the jammer's owner;
  - `@dataclass JamTotal(j_dbm: float, self_mw: float, standoff_mw: float, by_jammer: dict[int, float])`;
  - `dbm_to_mw(dbm) -> float`, `mw_to_dbm(mw) -> float`;
  - `jammer_dbm(erp_dbm, range_km, victim_frequency_mhz, victim_gain_dbi, overlap_mhz, jammer_bandwidth_mhz) -> float`;
  - `jamming_in_band(sources, victim_frequency_mhz, victim_bandwidth_mhz, gain_toward) -> JamTotal | None`. `gain_toward(source) -> float` gives the victim antenna's gain toward one source. Returns None when no source overlaps the band;
  - `jammed_snr(snr_linear, j_over_n_linear) -> float` (SNR / (1 + J/N));
  - `burn_through_km(snr_now, range_now_km, jn_standoff, jn_self_now, pfa) -> float | None`;
  - `j_to_s_db(j_dbm, s_dbm) -> float`.

- [ ] **Step 1: Capture the regression baseline (before ANY code change)**

From the worktree root, in bash:

```bash
SCRATCH="/c/Users/drrad/AppData/Local/Temp/claude/374ed535d24479d6/e5077fcb-6281-46b0-83c4-226377face5e/scratchpad"
cp "$SCRATCH/capture_baseline_c1.py" .
python capture_baseline_c1.py "$SCRATCH/c3b_baseline.json"
rm capture_baseline_c1.py
```

Expected: JSON printed, then `ALL_CHECKS_PASSED`; `$SCRATCH/c3b_baseline.json` exists.

Every later regression check in this plan is:

```bash
cp "$SCRATCH/capture_baseline_c1.py" . && python capture_baseline_c1.py "$SCRATCH/c3b_after.json"; rm -f capture_baseline_c1.py
python -c "import json,sys; a=json.load(open(sys.argv[1])); b=json.load(open(sys.argv[2])); assert a==b, 'NUMBERS CHANGED'; print('REGRESSION_OK')" "$SCRATCH/c3b_baseline.json" "$SCRATCH/c3b_after.json"
```

- [ ] **Step 2: Apply the test half of the patch and see it fail**

The patch (`$SCRATCH/c3bdraft/patches/task1.patch`):

```diff
diff --git a/fgcore/comms/jamming.py b/fgcore/comms/jamming.py
new file mode 100644
index 00000000..9225d6f6
--- /dev/null
+++ b/fgcore/comms/jamming.py
@@ -0,0 +1,158 @@
+"""Noise jamming maths (C3b, spec sections 4.2 to 4.4): the jamming
+power a victim receiver collects in its own band, a radar's Pd and J/S
+under jamming, and its burn-through range. Pure functions over plain
+numbers and JammerSource records; MainWindow and fgcore.comms.links
+build the sources (who jams, from where, with what ERP), this module
+only does the arithmetic. Plain Python, no Qt.
+
+Sources: Adamy, *EW 101* (J/S, burn-through); Schleher, *Electronic
+Warfare in the Information Age* (noise jamming in a receiver's band);
+Skolnik, *Introduction to Radar Systems* (the radar equation); ITU-R
+P.525 (free-space loss)."""
+
+import math
+from dataclasses import dataclass, field
+
+from fgcore.comms.link_budget import band_overlap_mhz
+from fgcore.los.detection import detection_probability_from_snr, free_space_path_loss_db, required_snr_for_pd
+
+# Burn-through search (spec 4.4): bisection between 1 m and twice the
+# radar's unjammed 0.5-Pd range along the current bearing, 60 halvings.
+BURN_THROUGH_MIN_KM = 0.001
+BURN_THROUGH_ITERATIONS = 60
+BURN_THROUGH_PD = 0.5
+
+
+@dataclass(frozen=True)
+class JammerSource:
+    """One enabled jammer as one victim owner sees it this tick.
+    azimuth_deg / elevation_deg / range_km: from the victim owner to the
+    jammer's owner (the victim antenna's gain is read in that
+    direction). erp_dbm: the jammer's ERP toward the victim owner (a
+    Simple jammer's eirp_dbm; a Complex one's power - line loss + its
+    antenna's gain toward the victim). frequency_mhz / bandwidth_mhz:
+    the jammer's centre and width. self_protection: the jammer is on
+    the radar's own target, so it moves with the target in the
+    burn-through search (spec 4.4); False for every other use."""
+    attachment_id: int
+    owner: int | None
+    azimuth_deg: float
+    elevation_deg: float
+    range_km: float
+    erp_dbm: float
+    frequency_mhz: float
+    bandwidth_mhz: float
+    self_protection: bool = False
+
+
+@dataclass
+class JamTotal:
+    """The jamming one victim receiver collects this tick. j_dbm: the
+    total in its band, every jammer added in linear power. self_mw /
+    standoff_mw: the same total split into self-protection and stand-off
+    jammers, in mW, for the burn-through search. by_jammer: each
+    contributing jammer's attachment id -> its own J in dBm (zero-overlap
+    jammers are left out)."""
+    j_dbm: float
+    self_mw: float
+    standoff_mw: float
+    by_jammer: dict[int, float] = field(default_factory=dict)
+
+
+def dbm_to_mw(dbm: float) -> float:
+    """A power in dBm as mW: 10^(dBm / 10)."""
+    return 10.0 ** (dbm / 10.0)
+
+
+def mw_to_dbm(mw: float) -> float:
+    """A power in mW as dBm: 10 log10(mW)."""
+    return 10.0 * math.log10(mw)
+
+
+def jammer_dbm(
+    erp_dbm: float, range_km: float, victim_frequency_mhz: float, victim_gain_dbi: float,
+    overlap_mhz: float, jammer_bandwidth_mhz: float,
+) -> float:
+    """One jammer's power in the victim's band (spec 4.2):
+    J = ERP - FSPL(R, f_victim) + G_victim + 10 log10(overlap / B_j).
+    The jammer spreads its ERP evenly over its own bandwidth B_j, so the
+    victim collects the share that falls inside its band (overlap MHz);
+    the path loss is taken at the victim's frequency, where that share
+    is received."""
+    return (erp_dbm - free_space_path_loss_db(range_km, victim_frequency_mhz) + victim_gain_dbi
+            + 10.0 * math.log10(overlap_mhz / jammer_bandwidth_mhz))
+
+
+def jamming_in_band(sources, victim_frequency_mhz: float, victim_bandwidth_mhz: float, gain_toward) -> JamTotal | None:
+    """The total jamming in a victim's band [f +- B/2] from every source
+    whose band [f_j +- B_j/2] overlaps it; gain_toward(azimuth_deg,
+    elevation_deg) gives the victim antenna's gain in dBi toward a
+    jammer. Sources that don't overlap the band add nothing. None when
+    no source overlaps, so callers can keep their unjammed path exactly
+    as it was."""
+    by_jammer: dict[int, float] = {}
+    self_mw = standoff_mw = 0.0
+    for source in sources:
+        overlap = band_overlap_mhz(source.frequency_mhz, source.bandwidth_mhz, victim_frequency_mhz,
+                                   victim_bandwidth_mhz)
+        if overlap <= 0.0:
+            continue
+        j = jammer_dbm(source.erp_dbm, source.range_km, victim_frequency_mhz,
+                       gain_toward(source.azimuth_deg, source.elevation_deg), overlap, source.bandwidth_mhz)
+        by_jammer[source.attachment_id] = j
+        if source.self_protection:
+            self_mw += dbm_to_mw(j)
+        else:
+            standoff_mw += dbm_to_mw(j)
+    if not by_jammer:
+        return None
+    return JamTotal(mw_to_dbm(self_mw + standoff_mw), self_mw, standoff_mw, by_jammer)
+
+
+def jammed_snr(snr_linear: float, j_over_n_linear: float) -> float:
+    """Signal over noise plus jamming, S/(N+J) = SNR / (1 + J/N), all
+    linear (spec 4.3). With J/N = 0 it returns snr_linear unchanged."""
+    return snr_linear / (1.0 + j_over_n_linear)
+
+
+def burn_through_km(
+    snr_now: float, range_now_km: float, jn_standoff: float, jn_self_now: float, pfa: float,
+) -> float | None:
+    """The range from the radar, along the current bearing, at which its
+    Pd under jamming falls to 0.5 (spec 4.4). snr_now: the unjammed
+    linear SNR at range_now_km; the radar equation makes it scale as
+    (R_now / R)^4 along that line. jn_standoff: linear J/N from stand-off
+    jammers, which stay where they are. jn_self_now: linear J/N now from
+    self-protection jammers, which ride on the target and scale as
+    (R_now / R)^2. Bisection on R between BURN_THROUGH_MIN_KM and twice
+    the unjammed 0.5-Pd range R_now * (SNR_now / SNR_required)^(1/4),
+    BURN_THROUGH_ITERATIONS halvings; Pd falls monotonically with R
+    because S/(N+J) does. None when there is no signal (snr_now <= 0) or
+    the Pd stays below 0.5 even at the shortest range."""
+    if snr_now <= 0.0 or range_now_km <= 0.0:
+        return None
+
+    def pd_at(range_km: float) -> float:
+        ratio = range_now_km / range_km
+        snr = snr_now * ratio ** 4
+        return detection_probability_from_snr(jammed_snr(snr, jn_standoff + jn_self_now * ratio ** 2), pfa)
+
+    unjammed_km = range_now_km * (snr_now / required_snr_for_pd(BURN_THROUGH_PD, pfa)) ** 0.25
+    low, high = BURN_THROUGH_MIN_KM, max(2.0 * unjammed_km, BURN_THROUGH_MIN_KM)
+    if pd_at(low) < BURN_THROUGH_PD:
+        return None
+    if pd_at(high) >= BURN_THROUGH_PD:
+        return high
+    for _ in range(BURN_THROUGH_ITERATIONS):
+        middle = (low + high) / 2.0
+        if pd_at(middle) >= BURN_THROUGH_PD:
+            low = middle
+        else:
+            high = middle
+    return low
+
+
+def j_to_s_db(j_dbm: float, s_dbm: float) -> float:
+    """J/S in dB: jamming power over signal power at the receiver, both
+    dBm (positive = the jamming is stronger)."""
+    return j_dbm - s_dbm
diff --git a/tests/check_comms_physics.py b/tests/check_comms_physics.py
index bade82e8..67d01e04 100644
--- a/tests/check_comms_physics.py
+++ b/tests/check_comms_physics.py
@@ -19,8 +19,14 @@ from fgcore.comms.link_budget import (  # noqa: E402
     combine_regenerative_ber, ebno_from_cn0_db, g_over_t_dbk, link_status, range_at_zero_margin_km,
     system_temperature_k,
 )
+from fgcore.comms.jamming import (  # noqa: E402
+    JammerSource, burn_through_km, jammed_snr, jammer_dbm, jamming_in_band, j_to_s_db,
+)
 from fgcore.comms.modulation import MODULATIONS, ber, ber_uncoded, required_ebno_db, signal_bandwidth_hz  # noqa: E402
-from fgcore.los.detection import free_space_path_loss_db  # noqa: E402
+from fgcore.los.detection import (  # noqa: E402
+    compute_detection_probability_from_rf, detection_probability_from_snr, free_space_path_loss_db,
+    received_power_dbm, receiver_noise_floor_dbm, required_snr_for_pd, snr_linear_from_dbm,
+)
 
 # Required uncoded Eb/N0 (dB) at BER 1e-6 and 1e-5: spec section 2.6.
 TABLE = {
@@ -80,4 +86,56 @@ assert abs(band_overlap_mhz(1000.0, 10.0, 1006.0, 4.0) - 1.0) < 1e-9
 assert band_overlap_mhz(1000.0, 2.0, 1100.0, 2.0) == 0.0
 assert band_overlap_mhz(1000.0, 2.0, 1002.0, 2.0) == 0.0
 
+# C3b jamming (spec 4.1 to 4.4).
+# J = 0 leaves the SNR, and so the Pd, bit-identical to the unjammed radar.
+pr = received_power_dbm(80.0, 38.0, 9500.0, 60.0, 5.0, 0.0)
+pn = receiver_noise_floor_dbm(1.0, 4.0)
+snr = snr_linear_from_dbm(pr, pn)
+assert jammed_snr(snr, 0.0) == snr
+pd_unjammed, _signal = compute_detection_probability_from_rf(60.0, 5.0, 1e-6, 80.0, 38.0, 9500.0, 1.0, 4.0, 0.0)
+assert detection_probability_from_snr(jammed_snr(snr, 0.0), 1e-6) == pd_unjammed
+# The spec 4.1 example: the default barrage jammer (ERP 70 dBm, 10 GHz
+# centre, 4000 MHz wide) against the Fire-control preset (9500 MHz, 38 dBi,
+# 1 MHz, NF 4 dB) at 50 km: J = -74.0 dBm, N = -110 dBm, J/N = 36.0 dB.
+j = jammer_dbm(70.0, 50.0, 9500.0, 38.0, 1.0, 4000.0)
+assert abs(j - (-74.0)) < 0.05, j
+assert abs(receiver_noise_floor_dbm(1.0, 4.0) - (-110.0)) < 1e-9
+assert abs((j - receiver_noise_floor_dbm(1.0, 4.0)) - 36.0) < 0.05
+# J/S is J minus S in dB: positive when the jamming is the stronger.
+s_dbm = received_power_dbm(80.0, 38.0, 9500.0, 50.0, 5.0, 0.0)
+assert abs(j_to_s_db(j, s_dbm) - (j - s_dbm)) < 1e-12 and j_to_s_db(j, s_dbm) > 0.0
+# In-band sum: two equal jammers add 3.01 dB; a jammer outside the band adds nothing.
+def source(attachment_id, frequency, width, self_protection=False):
+    return JammerSource(attachment_id, 7, 0.0, 0.0, 50.0, 70.0, frequency, width, self_protection)
+one = jamming_in_band([source(1, 10000.0, 4000.0)], 9500.0, 1.0, lambda az, el: 38.0)
+two = jamming_in_band([source(1, 10000.0, 4000.0), source(2, 10000.0, 4000.0)], 9500.0, 1.0, lambda az, el: 38.0)
+assert abs(two.j_dbm - one.j_dbm - 10 * math.log10(2)) < 1e-9 and set(two.by_jammer) == {1, 2}
+assert jamming_in_band([source(3, 3000.0, 10.0)], 9500.0, 1.0, lambda az, el: 38.0) is None
+mixed = jamming_in_band([source(1, 10000.0, 4000.0, True), source(2, 10000.0, 4000.0)], 9500.0, 1.0,
+                        lambda az, el: 38.0)
+assert abs(mixed.self_mw - mixed.standoff_mw) < 1e-30 and mixed.self_mw > 0.0
+# Burn-through against the closed form (spec 4.4): a self-protection jammer,
+# J/N >> 1, an RF radar with no losses. R_bt = sqrt(Pt G sigma / (4 pi
+# ERP_inband (S/J)_req)), ERP_inband = ERP x overlap / B_j, G the radar's
+# gain toward the target (the jammer on it shares that direction).
+pt_dbm, gain_dbi, sigma, pfa = 80.0, 38.0, 5.0, 1e-6
+erp_dbm, jam_width, rx_width = 40.0, 10.0, 1.0
+range_now = 100.0
+pr_now = received_power_dbm(pt_dbm, gain_dbi, 9500.0, range_now, sigma, 0.0)
+noise = receiver_noise_floor_dbm(rx_width, 4.0)
+j_now = jammer_dbm(erp_dbm, range_now, 9500.0, gain_dbi, rx_width, jam_width)
+solved = burn_through_km(snr_linear_from_dbm(pr_now, noise), range_now, 0.0, 10 ** ((j_now - noise) / 10.0), pfa)
+erp_inband_mw = 10 ** (erp_dbm / 10.0) * rx_width / jam_width
+closed_m = math.sqrt(10 ** (pt_dbm / 10.0) * 10 ** (gain_dbi / 10.0) * sigma
+                     / (4 * math.pi * erp_inband_mw * required_snr_for_pd(0.5, pfa)))
+assert abs(solved * 1000.0 - closed_m) / closed_m < 0.005, (solved, closed_m / 1000.0)
+# A stand-off jammer that stays put: Pd 0.5 exactly at the solved range.
+snr_now = snr_linear_from_dbm(pr_now, noise)
+standoff = burn_through_km(snr_now, range_now, 1000.0, 0.0, pfa)
+at = snr_now * (range_now / standoff) ** 4
+assert abs(detection_probability_from_snr(jammed_snr(at, 1000.0), pfa) - 0.5) < 1e-6
+# No signal, or a Pd below 0.5 even at 1 m, gives no burn-through range.
+assert burn_through_km(0.0, 50.0, 1.0, 0.0, pfa) is None
+assert burn_through_km(1e-30, 50.0, 1e30, 0.0, pfa) is None
+
 print("COMMS_PHYSICS_OK")
```

```bash
git apply --whitespace=nowarn --include=tests/check_comms_physics.py "$SCRATCH/c3bdraft/patches/task1.patch"
python tests/check_comms_physics.py
```

Expected: `ModuleNotFoundError: No module named 'fgcore.comms.jamming'`.

- [ ] **Step 3: Apply the code half**

```bash
git apply --whitespace=nowarn --exclude=tests/check_comms_physics.py "$SCRATCH/c3bdraft/patches/task1.patch"
git diff
```

Read the whole diff against spec 4.2 to 4.4. Check these points in particular:
- the in-band fraction is overlap / jammer bandwidth;
- jammers add in linear mW;
- the burn-through search scales a self-protection jammer's J/N as (R_now/R)² and keeps a stand-off jammer's J/N constant;
- the search is a bisection over 1 m to twice the unjammed 0.5-Pd range, for 60 iterations.

- [ ] **Step 4: Run the tests**

```bash
python tests/check_comms_physics.py
python tests/check_comms_links.py
```

Expected: `COMMS_PHYSICS_OK`, then `COMMS_LINKS_OK`.

- [ ] **Step 5: Commit**

```bash
git add fgcore/comms/jamming.py tests/check_comms_physics.py
git commit -m "feat(jamming): jammer power in a victim's band, S/(N+J), J/S and burn-through

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Jammer and ESM roles in the attachment model

Spec 1.2, 1.3 and 1.5 (the C3b fields and their ranges), 1.6 (scenario files stay at version 4) and 4.1 (the Insert Default jammer).

**Files:**
- Modify: `fgcore/attachments/model.py`
- Scratch test update: `$SCRATCH/c3bdraft/update_c3a_tests.py` (run it; it edits older scratch scripts, nothing in the repo)

**Interfaces:**
- Consumes: nothing from Task 1.
- Produces (`fgcore.attachments.model`):
  - `ROLE_JAMMER = "jammer"`, `ROLE_ESM = "esm"`, `TRANSMITTER_ROLES = (ROLE_COMM, ROLE_JAMMER)`, `RECEIVER_ROLES = (ROLE_COMM, ROLE_ESM)`;
  - `TECHNIQUE_BARRAGE = "barrage"`, `TECHNIQUE_SPOT = "spot"`, `TECHNIQUE_BANDWIDTH_MHZ = {"barrage": 4000.0, "spot": 10.0}`;
  - `TransmitterSettings` fields `jammer_technique: str = "barrage"` and `jammer_bandwidth_mhz: float = 4000.0`;
  - `ReceiverSettings` fields `sensitivity_dbm: float = -65.0`, `esm_min_mhz: float = 500.0`, `esm_max_mhz: float = 18000.0` and `gain_dbi: float = 0.0`;
  - validation of the new roles, the technique, the jammer bandwidth and the ESM range;
  - `default_jammer(existing_names) -> Attachment`: a Simple jammer, 70 dBm ERP, centre 10000 MHz, barrage 4000 MHz, named "Jammer N";
  - `next_attachment_name(kind, existing_names, prefix: str | None = None) -> str` (the new `prefix` lets a jammer be "Jammer N").

- [ ] **Step 1: Write the failing test**

Save as `verify_jam_model_c3b2.py` in the worktree root (it is also at `$SCRATCH/c3bdraft/verify_jam_model_c3b2.py`):

```python
"""C3b Task 2: jammer and ESM roles in the attachment data model."""
from dataclasses import replace

from fgcore.attachments.model import (
    RECEIVER_FIELD_RANGES, ROLE_COMM, ROLE_ESM, ROLE_JAMMER, TECHNIQUE_BANDWIDTH_MHZ, TECHNIQUE_BARRAGE,
    TECHNIQUE_SPOT, TRANSMITTER_FIELD_RANGES, Attachment, AttachmentType, ReceiverSettings, TransmitterSettings,
    attachment_from_dict, attachment_to_dict, default_jammer, next_attachment_name, receiver_field_errors,
    transmitter_field_errors, validate_attachment_dict,
)

# Defaults (spec 1.2, 1.3, 4.1, 4.6).
tx = TransmitterSettings()
assert tx.role == ROLE_COMM and tx.jammer_technique == TECHNIQUE_BARRAGE and tx.jammer_bandwidth_mhz == 4000.0
rx = ReceiverSettings()
assert (rx.sensitivity_dbm, rx.esm_min_mhz, rx.esm_max_mhz, rx.gain_dbi) == (-65.0, 500.0, 18000.0, 0.0)
assert TECHNIQUE_BANDWIDTH_MHZ == {TECHNIQUE_BARRAGE: 4000.0, TECHNIQUE_SPOT: 10.0}
assert TRANSMITTER_FIELD_RANGES["jammer_bandwidth_mhz"] == (0.001, 20000.0)
assert RECEIVER_FIELD_RANGES["sensitivity_dbm"] == (-130.0, 0.0)
assert RECEIVER_FIELD_RANGES["esm_min_mhz"] == RECEIVER_FIELD_RANGES["esm_max_mhz"] == (1.0, 100000.0)
assert RECEIVER_FIELD_RANGES["gain_dbi"] == (-10.0, 60.0)

# Insert Default jammer: Simple barrage, ERP 70 dBm, 10 GHz centre, 4000 MHz wide.
jammer = default_jammer([])
assert jammer.type is AttachmentType.TRANSMITTER and jammer.name == "Jammer 1"
s = jammer.transmitter
assert (s.role, s.model, s.eirp_dbm, s.frequency_mhz, s.jammer_technique, s.jammer_bandwidth_mhz) == (
    ROLE_JAMMER, "simple", 70.0, 10000.0, TECHNIQUE_BARRAGE, 4000.0)
assert default_jammer(["Jammer 1", "Transmitter 1"]).name == "Jammer 2"
assert next_attachment_name(AttachmentType.TRANSMITTER, ["Transmitter 1"]) == "Transmitter 2"
assert transmitter_field_errors(s) == {}

# Roles: comm and jammer for a transmitter, comm and esm for a receiver.
assert transmitter_field_errors(replace(tx, role=ROLE_JAMMER)) == {}
assert "role" in transmitter_field_errors(replace(tx, role=ROLE_ESM))
assert receiver_field_errors(replace(rx, role=ROLE_ESM)) == {}
assert "role" in receiver_field_errors(replace(rx, role=ROLE_JAMMER))
# A jammer can't relay; a comm transmitter still can.
assert transmitter_field_errors(replace(tx, role=ROLE_JAMMER, relay_of="Receiver 1"))["relay_of"] == \
    "A jammer can't be a relay."
assert transmitter_field_errors(replace(tx, relay_of="Receiver 1")) == {}
assert "relay_of" in transmitter_field_errors(replace(tx, relay_of=" "))
# Technique and the new ranges.
assert "jammer_technique" in transmitter_field_errors(replace(tx, jammer_technique="sweep"))
assert "jammer_bandwidth_mhz" in transmitter_field_errors(replace(tx, jammer_bandwidth_mhz=0.0))
assert "jammer_bandwidth_mhz" in transmitter_field_errors(replace(tx, jammer_bandwidth_mhz=20000.1))
assert "sensitivity_dbm" in receiver_field_errors(replace(rx, sensitivity_dbm=1.0))
assert "gain_dbi" in receiver_field_errors(replace(rx, gain_dbi=-10.5))
assert receiver_field_errors(replace(rx, esm_min_mhz=2000.0, esm_max_mhz=2000.0))["esm_max_mhz"] == \
    "Must be above the lowest frequency."
assert "esm_max_mhz" in receiver_field_errors(replace(rx, esm_min_mhz=3000.0, esm_max_mhz=2000.0))
# An out-of-range minimum reports the range error only, not also the order.
errors = receiver_field_errors(replace(rx, esm_min_mhz=0.0))
assert set(errors) == {"esm_min_mhz"}, errors

# Dicts: the new fields round-trip; a C3a dict without them loads with the defaults.
attachment = Attachment(AttachmentType.TRANSMITTER, "J", transmitter=replace(
    tx, role=ROLE_JAMMER, jammer_technique=TECHNIQUE_SPOT, jammer_bandwidth_mhz=12.5))
data = attachment_to_dict(attachment)
assert data["transmitter"]["jammer_technique"] == TECHNIQUE_SPOT and data["transmitter"]["jammer_bandwidth_mhz"] == 12.5
assert validate_attachment_dict(data, "a") == []
assert attachment_from_dict(data).transmitter == attachment.transmitter
esm = Attachment(AttachmentType.RECEIVER, "E", receiver=replace(rx, role=ROLE_ESM, sensitivity_dbm=-80.0,
                                                                  esm_min_mhz=2000.0, esm_max_mhz=4000.0, gain_dbi=3.0))
esm_data = attachment_to_dict(esm)
assert validate_attachment_dict(esm_data, "a") == []
assert attachment_from_dict(esm_data).receiver == esm.receiver
old = attachment_to_dict(Attachment(AttachmentType.RECEIVER, "R", receiver=ReceiverSettings()))
for key in ("sensitivity_dbm", "esm_min_mhz", "esm_max_mhz", "gain_dbi"):
    del old["receiver"][key]
assert validate_attachment_dict(old, "a") == []
assert attachment_from_dict(old).receiver == ReceiverSettings()
# JSON types and the role values are checked on load, with field names.
bad = attachment_to_dict(attachment)
bad["transmitter"]["jammer_bandwidth_mhz"] = "wide"
assert validate_attachment_dict(bad, "e[0]") == ["e[0].transmitter: 'jammer_bandwidth_mhz' must be numeric"]
bad = attachment_to_dict(attachment)
bad["transmitter"]["role"] = "decoy"
assert validate_attachment_dict(bad, "e[0]") == ["e[0].transmitter.role: Role must be communication or jammer."]
bad = attachment_to_dict(esm)
bad["receiver"]["esm_max_mhz"] = 1000.0
assert validate_attachment_dict(bad, "e[0]") == ["e[0].receiver.esm_max_mhz: Must be above the lowest frequency."]

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_jam_model_c3b2.py`
Expected: `ImportError: cannot import name 'ROLE_ESM'` (or `'ROLE_JAMMER'`).

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task2.patch`):

```diff
diff --git a/fgcore/attachments/model.py b/fgcore/attachments/model.py
index d393ef7d..eb42c81d 100644
--- a/fgcore/attachments/model.py
+++ b/fgcore/attachments/model.py
@@ -111,9 +111,20 @@ SCAN_SECTOR = "sector_scan"
 SCAN_TRACK = "track"
 SCAN_MODES = (SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK)
 
-# Transmitter and Receiver keywords (spec sections 1.2 and 1.3). C3b
-# adds the "jammer" and "esm" roles.
+# Transmitter and Receiver keywords (spec sections 1.2 and 1.3). A
+# Transmitter's role is "comm" or "jammer" (C3b, spec 4.1); a Receiver's
+# is "comm" or "esm" (C3b, spec 4.6).
 ROLE_COMM = "comm"
+ROLE_JAMMER = "jammer"
+ROLE_ESM = "esm"
+TRANSMITTER_ROLES = (ROLE_COMM, ROLE_JAMMER)
+RECEIVER_ROLES = (ROLE_COMM, ROLE_ESM)
+# A jammer's technique (spec 4.1): barrage and spot noise use the same
+# maths; the technique sets the default bandwidth (the form switches to it
+# when the technique changes) and the label shown in the results.
+TECHNIQUE_BARRAGE = "barrage"
+TECHNIQUE_SPOT = "spot"
+TECHNIQUE_BANDWIDTH_MHZ = {TECHNIQUE_BARRAGE: 4000.0, TECHNIQUE_SPOT: 10.0}
 COMM_SIMPLE = "simple"
 COMM_COMPLEX = "complex"
 RELAY_BENT_PIPE = "bent_pipe"
@@ -135,6 +146,7 @@ TRANSMITTER_FIELD_RANGES = {
     "line_loss_db": (0.0, 30.0),
     "data_rate_kbps": (0.001, 10000000.0),
     "coding_gain_db": (0.0, 15.0),
+    "jammer_bandwidth_mhz": (0.001, 20000.0),
 }
 RECEIVER_FIELD_RANGES = {
     "gt_dbk": (-60.0, 40.0),
@@ -146,6 +158,10 @@ RECEIVER_FIELD_RANGES = {
     "bandwidth_mhz": (0.001, 20000.0),
     "target_ber": (1e-12, 1e-2),
     "marginal_below_db": (0.0, 20.0),
+    "sensitivity_dbm": (-130.0, 0.0),
+    "esm_min_mhz": (1.0, 100000.0),
+    "esm_max_mhz": (1.0, 100000.0),
+    "gain_dbi": (-10.0, 60.0),
 }
 
 
@@ -497,8 +513,8 @@ def comm_antenna() -> AntennaSettings:
 
 @dataclass
 class TransmitterSettings:
-    """A communication transmitter (spec section 1.2). role: "comm" (C3b
-    adds "jammer"). model: "simple" (eirp_dbm in every direction) or
+    """A communication transmitter or a jammer (spec sections 1.2 and
+    4.1). role: "comm" or "jammer". model: "simple" (eirp_dbm in every direction) or
     "complex" (power_dbm - line_loss_db + the antenna's gain toward the
     receiver). The signal is data_rate_kbps of modulation (a MODULATIONS
     name) with coding_gain_db of forward error correction. relay_of: the
@@ -506,7 +522,12 @@ class TransmitterSettings:
     re-sends (None = an ordinary transmitter), in relay_mode
     "bent_pipe" or "regenerative". Exactly one of antenna (embedded) and
     antenna_link (the name of an ANTENNA on the same owner) is set, as
-    for a radar."""
+    for a radar. A jammer uses frequency_mhz as its centre,
+    jammer_bandwidth_mhz as its width and eirp_dbm (Simple) or power,
+    line loss and antenna (Complex) as its ERP; jammer_technique is
+    "barrage" or "spot". The signal and relay fields mean nothing for a
+    jammer (it can't relay); the jammer fields mean nothing for a comm
+    transmitter."""
     role: str = "comm"
     model: str = "simple"
     frequency_mhz: float = 1000.0
@@ -520,12 +541,14 @@ class TransmitterSettings:
     relay_mode: str = "bent_pipe"
     antenna: AntennaSettings | None = field(default_factory=comm_antenna)
     antenna_link: str | None = None
+    jammer_technique: str = "barrage"
+    jammer_bandwidth_mhz: float = 4000.0
 
 
 @dataclass
 class ReceiverSettings:
-    """A communication receiver (spec section 1.3). role: "comm" (C3b
-    adds "esm"). model: "simple" (gt_dbk) or "complex" (the antenna's
+    """A communication receiver or an ESM receiver (spec sections 1.3
+    and 4.6). role: "comm" or "esm". model: "simple" (gt_dbk) or "complex" (the antenna's
     gain toward the transmitter and a system temperature from
     noise_mode "nf" - noise_figure_db, antenna_temp_k and line_loss_db -
     or "tsys" - tsys_k typed in, line_loss_db then taken off the gain).
@@ -534,7 +557,12 @@ class ReceiverSettings:
     transmitter's name>}. bandwidth_mode "auto" uses the linked signal's
     own bandwidth, "manual" uses bandwidth_mhz. target_ber sets the
     required Eb/N0; a margin below marginal_below_db reads Marginal.
-    antenna / antenna_link as for a transmitter."""
+    antenna / antenna_link as for a transmitter. An ESM receiver hears
+    every emitter whose band overlaps esm_min_mhz..esm_max_mhz and whose
+    power at it is at least sensitivity_dbm; its antenna gain is gain_dbi
+    in every direction (Simple) or its antenna's gain minus line_loss_db
+    (Complex). The comm fields mean nothing for an ESM receiver, and the
+    ESM fields nothing for a comm one."""
     role: str = "comm"
     model: str = "simple"
     gt_dbk: float = -28.0
@@ -551,6 +579,10 @@ class ReceiverSettings:
     marginal_below_db: float = 3.0
     antenna: AntennaSettings | None = field(default_factory=comm_antenna)
     antenna_link: str | None = None
+    sensitivity_dbm: float = -65.0
+    esm_min_mhz: float = 500.0
+    esm_max_mhz: float = 18000.0
+    gain_dbi: float = 0.0
 
 
 @dataclass
@@ -811,18 +843,24 @@ def _comm_antenna_errors(settings) -> dict[str, str]:
 
 def transmitter_field_errors(settings: TransmitterSettings) -> dict[str, str]:
     """Field name -> message for every invalid transmitter value: role
-    "comm" (C3a), model simple/complex, every number inside
+    comm/jammer, model simple/complex, every number inside
     TRANSMITTER_FIELD_RANGES, a known modulation, relay_of None or a
-    non-empty name, relay_mode bent_pipe/regenerative, and the antenna
-    rule (_comm_antenna_errors)."""
+    non-empty name (and None for a jammer, which can't relay),
+    relay_mode bent_pipe/regenerative, jammer_technique barrage/spot, and
+    the antenna rule (_comm_antenna_errors)."""
     errors = _range_errors(settings, TRANSMITTER_FIELD_RANGES)
-    if settings.role != ROLE_COMM:
-        errors["role"] = "Role must be communication."
+    if settings.role not in TRANSMITTER_ROLES:
+        errors["role"] = "Role must be communication or jammer."
+    if settings.jammer_technique not in TECHNIQUE_BANDWIDTH_MHZ:
+        errors["jammer_technique"] = "Technique must be barrage or spot."
+    if settings.role == ROLE_JAMMER and settings.relay_of is not None:
+        errors["relay_of"] = "A jammer can't be a relay."
     if settings.model not in (COMM_SIMPLE, COMM_COMPLEX):
         errors["model"] = "Model must be simple or complex."
     if settings.modulation not in MODULATIONS:
         errors["modulation"] = f"Unknown modulation {settings.modulation!r}."
-    if settings.relay_of is not None and not (isinstance(settings.relay_of, str) and settings.relay_of.strip()):
+    if (settings.relay_of is not None and "relay_of" not in errors
+            and not (isinstance(settings.relay_of, str) and settings.relay_of.strip())):
         errors["relay_of"] = "The relay's input receiver name is empty."
     if settings.relay_mode not in (RELAY_BENT_PIPE, RELAY_REGENERATIVE):
         errors["relay_mode"] = "Relay mode must be bent-pipe or regenerative."
@@ -849,13 +887,16 @@ def link_from_errors(link_from) -> str | None:
 
 def receiver_field_errors(settings: ReceiverSettings) -> dict[str, str]:
     """Field name -> message for every invalid receiver value: role
-    "comm" (C3a), model simple/complex, noise_mode nf/tsys,
+    comm/esm, model simple/complex, noise_mode nf/tsys,
     bandwidth_mode auto/manual, every number inside
-    RECEIVER_FIELD_RANGES, a valid link_from (link_from_errors), and the
-    antenna rule (_comm_antenna_errors)."""
+    RECEIVER_FIELD_RANGES, esm_min_mhz below esm_max_mhz, a valid
+    link_from (link_from_errors), and the antenna rule
+    (_comm_antenna_errors)."""
     errors = _range_errors(settings, RECEIVER_FIELD_RANGES)
-    if settings.role != ROLE_COMM:
-        errors["role"] = "Role must be communication."
+    if settings.role not in RECEIVER_ROLES:
+        errors["role"] = "Role must be communication or ESM."
+    if "esm_min_mhz" not in errors and "esm_max_mhz" not in errors and settings.esm_min_mhz >= settings.esm_max_mhz:
+        errors["esm_max_mhz"] = "Must be above the lowest frequency."
     if settings.model not in (COMM_SIMPLE, COMM_COMPLEX):
         errors["model"] = "Model must be simple or complex."
     if settings.noise_mode not in (NOISE_NF, NOISE_TSYS):
@@ -1011,14 +1052,15 @@ def radar_warnings(settings: RadarSettings) -> list[str]:
 
 # -- construction ----------------------------------------------------------------
 
-def next_attachment_name(kind: AttachmentType, existing_names) -> str:
-    """"Radar 1", "Radar 2", ...: the type's name plus the lowest number
-    not already used on the same owner."""
+def next_attachment_name(kind: AttachmentType, existing_names, prefix: str | None = None) -> str:
+    """"Radar 1", "Radar 2", ...: the type's name (or prefix, such as
+    "Jammer") plus the lowest number not already used on the same owner."""
     taken = set(existing_names)
+    base = prefix or kind.display_name
     number = 1
-    while f"{kind.display_name} {number}" in taken:
+    while f"{base} {number}" in taken:
         number += 1
-    return f"{kind.display_name} {number}"
+    return f"{base} {number}"
 
 
 def legacy_attachments(
@@ -1084,6 +1126,19 @@ def default_attachment(
     ))
 
 
+def default_jammer(existing_names) -> Attachment:
+    """Insert Default jammer (spec 4.1): a Simple barrage Transmitter,
+    ERP 70 dBm, centred on 10,000 MHz and 4000 MHz wide (8 to 12 GHz),
+    named "Jammer 1", "Jammer 2", ... (next_attachment_name)."""
+    return Attachment(
+        type=AttachmentType.TRANSMITTER, name=next_attachment_name(AttachmentType.TRANSMITTER, existing_names, "Jammer"),
+        transmitter=TransmitterSettings(
+            role=ROLE_JAMMER, eirp_dbm=70.0, frequency_mhz=10000.0, jammer_technique=TECHNIQUE_BARRAGE,
+            jammer_bandwidth_mhz=TECHNIQUE_BANDWIDTH_MHZ[TECHNIQUE_BARRAGE],
+        ),
+    )
+
+
 def antenna_settings_holder(attachment: Attachment):
     """The settings object that carries an attachment's antenna and
     antenna_link: its RadarSettings, TransmitterSettings or
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task2.patch"
git diff
```

Read the whole diff against spec 1.2, 1.3, 1.5, 4.1 and 4.6 (the Insert Default ESM values).

- [ ] **Step 4: Update the older scratch tests**

The script (`$SCRATCH/c3bdraft/update_c3a_tests.py`):

```python
"""Updates older scratch tests for C3b (deliberate test-side changes):
verify_comm_model_c3t2.py used "jammer" and "esm" as invalid roles, which
C3b makes valid ("decoy" is still invalid); verify_comm_insert_c3t9.py
unpacked ATTACHED_TYPES as 3-tuples (C3b adds a role and a Jammer row);
verify_comm_results_c3t6.py pinned the four link columns as the table's last four, and C3b appends
J/S (dB) and Burn-through (km) after them, which also moves the
end-relative indexes in verify_results_tree_c1t6.py and
verify_results_gain_c2t11.py by two. Idempotent.
Run: python update_c3a_tests.py <scratch dir>"""
import pathlib
import sys

scratch = pathlib.Path(sys.argv[1])
EDITS = {
    "verify_comm_model_c3t2.py": [
        ('("role", "jammer", "role")', '("role", "decoy", "role")'),
        ('("role", "esm", "role")', '("role", "decoy", "role")'),
    ],
    "verify_comm_insert_c3t9.py": [
        ('types = [t for t, _label, _icon in insert_object_dialog.ATTACHED_TYPES]\n'
         'assert types == [AttachmentType.RADAR, AttachmentType.SENSOR, AttachmentType.ANTENNA, TX, RX], types',
         'types = [t for t, _label, _icon, _role in insert_object_dialog.ATTACHED_TYPES]\n'
         'assert types == [AttachmentType.RADAR, AttachmentType.SENSOR, AttachmentType.ANTENNA, TX, RX, TX], types'),
    ],
    "verify_results_tree_c1t6.py": [
        ('assert cols[-7] == "SUT detects"', 'assert cols[-9] == "SUT detects"'),
    ],
    "verify_results_gain_c2t11.py": [
        ('assert cols[-6:-4] == ("Gain to target", "Painted"), cols[-6:-4]',
         'assert cols[-8:-6] == ("Gain to target", "Painted"), cols[-8:-6]'),
    ],
    "verify_comm_results_c3t6.py": [
        ('assert cols[-4:] == ("Eb/N0 (dB)", "BER", "Margin (dB)", "Link"), cols[-6:]\n'
         'assert cols.index("Painted") == len(cols) - 5   # appended after every existing column\n'
         'for name in cols[-4:]:',
         'assert cols[-6:-2] == ("Eb/N0 (dB)", "BER", "Margin (dB)", "Link"), cols[-8:]\n'
         'assert cols.index("Painted") == len(cols) - 7   # appended after every existing column\n'
         'for name in cols[-6:-2]:'),
    ],
}
for name, edits in EDITS.items():
    path = scratch / name
    text = path.read_text(encoding="utf-8")
    for old, new in edits:
        if old not in text:
            assert new in text, (name, new)
            continue
        assert text.count(old) == 1, (name, old)
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
print("C3A_TESTS_UPDATED")
```

```bash
python "$SCRATCH/c3bdraft/update_c3a_tests.py" "$SCRATCH"
```

Expected: `C3A_TESTS_UPDATED`. It is idempotent (an edit already made is skipped), and it has already been run once while this plan was written.

Only `verify_comm_model_c3t2.py` is meant to pass from this task on. The other four scripts it edits expect Tasks 7 and 9, and are run there.

- [ ] **Step 5: Run the tests**

```bash
python verify_jam_model_c3b2.py
for s in verify_comm_model_c3t2.py verify_attachment_model_c1t1.py verify_comm_storage_c3t4.py; do cp "$SCRATCH/$s" . && python "$s" 2>&1 | tail -1; rm -f "$s"; done
python tests/check_comms_links.py
```

Expected: `ALL_CHECKS_PASSED` four times, then `COMMS_LINKS_OK`.

- [ ] **Step 6: Commit**

```bash
rm verify_jam_model_c3b2.py
git add fgcore/attachments/model.py
git commit -m "feat(jamming): jammer and ESM roles, technique, bandwidth and ESM fields in the model

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Radar jamming and the radar EIRP an ESM receiver sees

Spec 4.3 (radar S/(N+J), J/S), 4.4 (burn-through) and 4.6 (the radar emitter power an ESM receiver gets).

**Files:**
- Modify: `fgcore/los/attachment_detection.py`

**Interfaces:**
- Consumes: `JammerSource`, `jamming_in_band`, `jammed_snr`, `burn_through_km`, `j_to_s_db`, `dbm_to_mw`, `mw_to_dbm` (Task 1).
- Produces (`fgcore.los.attachment_detection`):
  - `REASON_JAMMED = "jammed"`;
  - `AttachmentResult` fields `js_db: float | None = None`, `burn_through_km: float | None = None`, `jammed_by: tuple[int, ...] = ()`;
  - `AttachmentReadout` fields `js_db`, `burn_through_km`, `jammed_by`, with the same defaults;
  - `radar_rf_value(settings, key) -> float`;
  - `radar_detects(radar, observer, target, target_rcs, reading, antenna=None, beam=None, jammers=(), boresight=None, track_az_el=None) -> AttachmentResult`. `jammers` is a sequence of `JammerSource`; empty gives the master result unchanged;
  - `radar_result(radar, antenna, observer, target, target_key, target_rcs, reading, now_s, track_az_el, tracker, jammers=()) -> AttachmentResult`;
  - `rwr_rel_db(receiver, transmitter, radar, antenna, now_s, track_az_el, tracker, receiver_key) -> float | None`. This is the sweep and sector logic shared by the RWR and by `radar_eirp_toward_dbm`;
  - `radar_eirp_toward_dbm(receiver, transmitter, radar, antenna, now_s, track_az_el, tracker, receiver_key) -> float | None`. It returns None for a radar whose preset has no real power figures.

- [ ] **Step 1: Write the failing test**

Save as `verify_radar_jamming_c3b3.py` in the worktree root (also at `$SCRATCH/c3bdraft/verify_radar_jamming_c3b3.py`):

```python
"""C3b Task 3: radar detection under jamming, and a radar's EIRP toward an ESM receiver."""
import math
from dataclasses import replace

from fgcore.antennas.scan import SweepTracker
from fgcore.attachments.model import (
    MODEL_GAUSSIAN, SCAN_ROTATING, AntennaSettings, Attachment, AttachmentType, RadarSettings, sector_antenna,
)
from fgcore.comms.jamming import JammerSource, jammer_dbm
from fgcore.los.attachment_detection import (
    REASON_DETECTED, REASON_JAMMED, REASON_PD, EndState, radar_detects, radar_eirp_toward_dbm, radar_result,
    radar_rf_value, rwr_rel_db, target_az_el_range,
)
from fgcore.los.detection import (
    detection_probability_from_snr, received_power_dbm, receiver_noise_floor_dbm, snr_linear_from_dbm,
)
from fgcore.los.engine import AccessReading
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RCS_PRESETS
from fgcore.mapping.geo import destination_point_deg

LAT, LON = 13.0, 77.5
FIRE = "Fire-control radar"
RCS = next(iter(RCS_PRESETS.values()))


def at(km, bearing=90.0, height=3000.0, airborne=True, heading=270.0):
    lat, lon = destination_point_deg(LAT, LON, bearing, km)
    return EndState(lat, lon, height, heading if airborne else None, airborne)


radar_site = EndState(LAT, LON, 10.0, None, False)
target = at(50.0)
_az, _el, slant = target_az_el_range(radar_site, target)
reading = AccessReading(True, 0.0, 90.0, slant)


def radar(rf=None, antenna=None, enabled=True):
    return Attachment(AttachmentType.RADAR, "Radar 1", enabled=enabled,
                      radar=RadarSettings(FIRE, rf, antenna or sector_antenna(None, None)), id=1, owner_marker_id=5)


def jammer_on_target(erp=70.0, frequency=10000.0, width=4000.0, self_protection=True, attachment_id=9):
    az, el, rng = target_az_el_range(radar_site, target)
    return JammerSource(attachment_id, None, az, el, rng, erp, frequency, width, self_protection)


preset = RADAR_PRESETS[FIRE]
abstract = radar()
plain = radar_detects(abstract, radar_site, target, RCS, reading)
# 1. No jammers, or none in band: every number exactly as before.
assert radar_detects(abstract, radar_site, target, RCS, reading, jammers=[]) == plain
out_of_band = jammer_on_target(frequency=3000.0, width=10.0)
assert radar_detects(abstract, radar_site, target, RCS, reading, jammers=[out_of_band]) == plain
assert plain.js_db is None and plain.burn_through_km is None and plain.jammed_by == ()

# 2. The spec 4.1 jammer on the target, abstract Fire-control radar (all-round
# sector, preset gain 38 dBi, 9500 MHz, 1 MHz, NF 4 dB): J/N about 36 dB.
jam = jammer_on_target()
jammed = radar_detects(abstract, radar_site, target, RCS, reading, jammers=[jam])
noise = receiver_noise_floor_dbm(1.0, 4.0)
j = jammer_dbm(70.0, jam.range_km, 9500.0, 38.0, 1.0, 4000.0)
assert abs(j - noise - 36.0) < 0.1
from fgcore.los.attachment_detection import _radar_k, rcs_toward  # noqa: E402
rcs = rcs_toward(RCS, target, radar_site)
snr = _radar_k(FIRE) * rcs / (slant * 1000.0) ** 4
expected_pd = detection_probability_from_snr(snr / (1.0 + 10 ** ((j - noise) / 10.0)), preset.pfa)
assert abs(jammed.pd - expected_pd) < 1e-12 and jammed.pd < plain.pd
assert abs(jammed.js_db - (j - (noise + 10 * math.log10(snr)))) < 1e-9
assert jammed.jammed_by == (9,)
assert jammed.burn_through_km is not None and jammed.burn_through_km < slant
assert plain.detected and not jammed.detected and jammed.reason == REASON_JAMMED
assert jammed.signal_dbm is None  # an abstract radar shows no Signal (dBm), jammed or not

# 3. An RF radar: J/S is J minus the received power; Signal (dBm) is unchanged by jamming.
rf = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 38.0, "frequency_mhz": 9500.0, "pulse_width_us": 1.0,
      "pri_us": 500.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 4.0, "system_losses_db": 3.0}
rf_radar = radar(rf=rf)
rf_plain = radar_detects(rf_radar, radar_site, target, RCS, reading)
rf_jammed = radar_detects(rf_radar, radar_site, target, RCS, reading, jammers=[jam])
pr = received_power_dbm(80.0, 38.0, 9500.0, slant, rcs, 3.0)
assert rf_jammed.signal_dbm == rf_plain.signal_dbm == pr
assert abs(rf_jammed.js_db - (j - pr)) < 1e-9  # system losses are on S, never on J
expected_pd = detection_probability_from_snr(snr_linear_from_dbm(pr, noise) / (1 + 10 ** ((j - noise) / 10.0)),
                                             preset.pfa)
assert abs(rf_jammed.pd - expected_pd) < 1e-12
assert radar_rf_value(rf_radar.radar, "receiver_bandwidth_mhz") == 1.0
assert radar_rf_value(abstract.radar, "frequency_mhz") == preset.frequency_mhz

# 4. A stand-off jammer outside a 60-degree sector facing the target is
# received 40 dB (floor_db) down; inside it, at full gain.
facing_target = sector_antenna(90.0, 60.0)
sector_radar = radar(antenna=facing_target)
north = at(80.0, bearing=0.0)
az_n, el_n, rng_n = target_az_el_range(radar_site, north)
standoff_north = JammerSource(11, 3, az_n, el_n, rng_n, 70.0, 10000.0, 4000.0)
inside = radar_detects(sector_radar, radar_site, target, RCS, reading, jammers=[jam])
outside = radar_detects(sector_radar, radar_site, target, RCS, reading, jammers=[standoff_north])
j_north = jammer_dbm(70.0, rng_n, 9500.0, 38.0 - 40.0, 1.0, 4000.0)
assert abs(outside.js_db - (j_north - (noise + 10 * math.log10(snr)))) < 1e-9
# 40 dB down it is below the noise (J/N < 0 dB), so it draws no jamming line.
assert j_north < noise and outside.jammed_by == () and inside.jammed_by == (9,)

# 5. A fixed Gaussian pattern antenna pointing at the target: the jammer on
# the target is in the main beam; the stand-off one to the north is in the floor.
dish = AntennaSettings(model=MODEL_GAUSSIAN, peak_gain_dbi=38.0, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0,
                       az_deg=90.0, el_deg=_el)  # pointed straight at the target
dish_radar = radar(antenna=dish)
tracker = SweepTracker()
fixed = radar_result(dish_radar, dish, radar_site, target, "sut", RCS, reading, 0.0, None, tracker, jammers=[jam])
fixed_north = radar_result(dish_radar, dish, radar_site, target, "sut", RCS, reading, 0.0, None, tracker,
                           jammers=[standoff_north])
assert fixed.js_db is not None and fixed_north.js_db is not None and fixed.js_db > fixed_north.js_db + 30.0
assert fixed.gain_rel_db is not None and fixed.main_lobe  # the pattern path still reports its gain to target

# 6. A rotating antenna: the jamming is worked out at the paint and held with it.
rotating = replace(dish, scan=SCAN_ROTATING, scan_period_s=4.0)
rot_radar = radar(antenna=rotating)
tracker = SweepTracker()
first = radar_result(rot_radar, rotating, radar_site, target, "sut", RCS, reading, 0.0, None, tracker, jammers=[jam])
assert first.painted_age_s == 0.0 and first.js_db is not None and first.jammed_by == (9,)

# 7. Self-protection versus stand-off: the same jammer gives a shorter
# burn-through range when it rides on the target (J falls as 1/R^2 with it).
stand = radar_detects(abstract, radar_site, target, RCS, reading, jammers=[replace(jam, self_protection=False)])
assert stand.pd == jammed.pd and stand.burn_through_km != jammed.burn_through_km

# 8. EIRP toward a receiver (ESM, spec 4.6): sector antennas use the radar's
# own gain inside the sector and the floor outside; off radars radiate nothing.
receiver = at(100.0, bearing=90.0)
assert radar_eirp_toward_dbm(receiver, radar_site, abstract, None, 0.0, None, SweepTracker(), "sut") == 80.0 + 38.0
assert radar_eirp_toward_dbm(receiver, radar_site, rf_radar, None, 0.0, None, SweepTracker(), "sut") == 80.0 + 38.0
behind = at(100.0, bearing=270.0)
assert radar_eirp_toward_dbm(behind, radar_site, sector_radar, facing_target, 0.0, None, SweepTracker(), "sut") == \
    80.0 + 38.0 - 40.0
assert radar_eirp_toward_dbm(receiver, radar_site, radar(enabled=False), None, 0.0, None, SweepTracker(), "s") is None
# A pattern antenna: peak + gain relative to peak toward the receiver; a
# scanning one keeps its paint on the very key rwr_result uses.
eirp = radar_eirp_toward_dbm(target, radar_site, dish_radar, dish, 0.0, None, SweepTracker(), "sut")
assert abs(eirp - (80.0 + 38.0)) < 0.01
tracker = SweepTracker()
rel = rwr_rel_db(target, radar_site, rot_radar, rotating, 0.0, None, tracker, "sut")
assert rel is not None and ("rwr", 1, "sut") in tracker._tracks
eirp_scan = radar_eirp_toward_dbm(target, radar_site, rot_radar, rotating, 0.5, None, tracker, "sut")
assert abs(eirp_scan - (80.0 + 38.0)) < 0.01  # held paint from t=0 is in the main beam

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_radar_jamming_c3b3.py`
Expected: `ImportError: cannot import name 'REASON_JAMMED'`.

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task3.patch`):

```diff
diff --git a/fgcore/los/attachment_detection.py b/fgcore/los/attachment_detection.py
index 41ca28e3..69e02daa 100644
--- a/fgcore/los/attachment_detection.py
+++ b/fgcore/los/attachment_detection.py
@@ -19,6 +19,13 @@ view and range limits) in front of it:
   2026-12-11-antenna-patterns-c2-design.md, section 2).
 - sensor_detects: field of view and range gates, then either terrain line
   of sight (geometry only) or fgcore.los.eoir.check_eoir_detection (EOIR).
+- Jamming (C3b, docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-
+  design.md section 4.3): radar_detects and radar_result take the jammers
+  a radar's owner sees this tick (fgcore.comms.jamming.JammerSource). With
+  none in the radar's band the result is exactly as before; otherwise the
+  SNR becomes S/(N+J) and the result carries J/S and the burn-through range.
+- radar_eirp_toward_dbm / rwr_rel_db: a radar's EIRP toward a receiver,
+  for an ESM receiver (C3b spec 4.6), sharing rwr_result's sweep memory.
 Every result carries a reason, shown as the results table's tooltip.
 
 EndState is one side of a check. heading_deg is None for a ground or sea
@@ -37,9 +44,11 @@ from fgcore.attachments.model import (
 )
 from fgcore.antennas.patterns import MAIN_LOBE_DB, beamwidths_deg, gain_dbi, peak_gain_dbi
 from fgcore.antennas.scan import SweepTracker, beam_azimuth
+from fgcore.comms.jamming import burn_through_km, dbm_to_mw, j_to_s_db, jammed_snr, jamming_in_band
 from fgcore.los.detection import (
-    compute_detection_probability, compute_detection_probability_from_rf, radar_equation_constant,
-    receiver_noise_floor_dbm, required_snr_for_pd, wavelength_m,
+    compute_detection_probability, compute_detection_probability_from_rf, detection_probability_from_snr,
+    radar_equation_constant, received_power_dbm, receiver_noise_floor_dbm, required_snr_for_pd,
+    snr_linear_from_dbm, wavelength_m,
 )
 from fgcore.los.engine import AccessReading, check_access_straight_line
 from fgcore.los.eoir import check_eoir_detection
@@ -60,6 +69,8 @@ REASON_PD = "too far for Pd"
 REASON_UNKNOWN = "unknown preset"
 REASON_NO_TARGET = "target not found"
 REASON_NO_SIGNATURE = "no target signature"
+# A radar that would detect without jamming but doesn't with it (C3b).
+REASON_JAMMED = "jammed"
 # Set by MainWindow's line-of-sight tick, not by this module: the
 # attachment's values made one of the functions below raise ValueError,
 # OverflowError or ZeroDivisionError (for example a receiver bandwidth of 0
@@ -95,7 +106,12 @@ class AttachmentResult:
     gain_rel_db / main_lobe: a pattern antenna's gain toward the target
     relative to its peak, and whether that is within 3 dB (None for sensors
     and sector antennas); painted_age_s: seconds since a scanning beam last
-    painted the target (None when not scanning)."""
+    painted the target (None when not scanning). js_db: jamming over
+    signal at the radar in dB and burn_through_km: the range along the
+    current bearing where its jammed Pd falls to 0.5 (C3b spec 4.3/4.4),
+    both None when no jammer is in the radar's band (burn_through_km also
+    None when no range reaches Pd 0.5); jammed_by: the attachment ids of
+    the jammers whose own J/N is above 0 dB, for the map's jamming lines."""
     detected: bool
     pd: float | None
     signal_dbm: float | None
@@ -103,6 +119,9 @@ class AttachmentResult:
     gain_rel_db: float | None = None
     main_lobe: bool | None = None
     painted_age_s: float | None = None
+    js_db: float | None = None
+    burn_through_km: float | None = None
+    jammed_by: tuple[int, ...] = ()
 
 
 @dataclass
@@ -113,7 +132,8 @@ class AttachmentReadout:
     a pattern antenna's gain toward the target relative to its peak, and
     whether that is within 3 dB (None for sensors and sector antennas);
     painted_age_s: seconds since a scanning beam last painted the target
-    (None when not scanning)."""
+    (None when not scanning). js_db, burn_through_km and jammed_by: as
+    AttachmentResult (C3b), None / () when unjammed."""
     pd: float | None
     signal_dbm: float | None
     heard_by_sut: bool | None
@@ -122,6 +142,9 @@ class AttachmentReadout:
     gain_rel_db: float | None = None
     main_lobe: bool | None = None
     painted_age_s: float | None = None
+    js_db: float | None = None
+    burn_through_km: float | None = None
+    jammed_by: tuple[int, ...] = ()
 
 
 @dataclass
@@ -185,9 +208,95 @@ def _radar_k(preset_id: str) -> float:
     return radar_equation_constant(preset.reference_range_km, preset.reference_rcs_m2, preset.pfa)
 
 
+def radar_rf_value(settings: RadarSettings, key: str) -> float:
+    """One of the radar's RF figures (frequency_mhz, transmit_power_dbm,
+    antenna_gain_dbi, receiver_bandwidth_mhz, noise_figure_db, ...): its
+    own real RF value when it has them, else its preset's (every preset
+    carries the eight RF fields, C3 spec decision 9). Raises KeyError for
+    an unknown preset."""
+    if settings.rf is not None:
+        return settings.rf[key]
+    return getattr(RADAR_PRESETS[settings.preset_id], key)
+
+
+def _sector_gain_dbi(settings: RadarSettings, antenna: AntennaSettings | None, observer: EndState,
+                     azimuth_deg: float) -> float:
+    """A sector (or no) antenna's gain toward a compass azimuth (C3b spec
+    4.3): the radar's own antenna gain (RF value or preset) inside the
+    sector, that gain minus the antenna's floor_db outside it; an
+    all-round sector is always inside."""
+    gain = radar_rf_value(settings, "antenna_gain_dbi")
+    sector = antenna_sector(antenna)
+    if sector is not None and not bearing_within_sector(_nose_relative(sector[0], observer), sector[1], azimuth_deg):
+        return gain - antenna.floor_db
+    return gain
+
+
+def _gain_toward(settings: RadarSettings, antenna: AntennaSettings | None, observer: EndState,
+                 boresight: tuple[float, float] | None, track_az_el: tuple[float, float] | None):
+    """gain(azimuth_deg, elevation_deg) -> dBi: the radar antenna's gain
+    toward a direction with the beam where the signal is evaluated (C3b
+    spec 4.3). A sector antenna: _sector_gain_dbi. A pattern antenna: the
+    pattern's gain (beam_gain) with the beam at boresight (and a tracking
+    phased array steered toward track_az_el); with no boresight (a track
+    target that isn't known), the floor, peak - floor_db."""
+    if not is_pattern_antenna(antenna):
+        return lambda azimuth, _elevation: _sector_gain_dbi(settings, antenna, observer, azimuth)
+    frequency = antenna_frequency_mhz(settings, antenna)
+    if boresight is None:
+        floor = peak_gain_dbi(antenna, frequency) - antenna.floor_db
+        return lambda _azimuth, _elevation: floor
+    return lambda azimuth, elevation: beam_gain(antenna, frequency, boresight, azimuth, elevation, track_az_el).gain_dbi
+
+
+def _jammed(
+    base: AttachmentResult, settings: RadarSettings, range_km: float, rcs_m2: float, antenna_gain_dbi: float,
+    jammers, gain_toward,
+) -> AttachmentResult:
+    """base (the unjammed result) with the jammers applied (C3b spec 4.3
+    and 4.4). The victim band is the radar's frequency and receiver
+    bandwidth (radar_rf_value), its noise N = -174 + 10 log10(B_Hz) + NF.
+    The jamming J in that band comes from jamming_in_band with
+    gain_toward. The unjammed SNR is worked out as the radar does: the RF
+    link budget (received_power_dbm with antenna_gain_dbi, the radar's
+    own system_losses_db, which is not applied to J) over N, or the
+    abstract model K * sigma / R^4 (R floored at 1 m) with rcs_m2 already
+    scaled for a pattern antenna. Pd = Pfa^(1/(1 + SNR / (1 + J/N))). J/S
+    = J - S, S being the RF received power or, abstract, N + 10 log10(SNR).
+    burn_through_km splits J/N into stand-off and self-protection parts.
+    No jammer in band: base unchanged."""
+    frequency = radar_rf_value(settings, "frequency_mhz")
+    bandwidth = radar_rf_value(settings, "receiver_bandwidth_mhz")
+    total = jamming_in_band(jammers, frequency, bandwidth, gain_toward)
+    if total is None:
+        return base
+    preset = RADAR_PRESETS[settings.preset_id]
+    noise_dbm = receiver_noise_floor_dbm(bandwidth, radar_rf_value(settings, "noise_figure_db"))
+    if settings.rf is not None:
+        rf = settings.rf
+        signal_dbm = received_power_dbm(rf["transmit_power_dbm"], antenna_gain_dbi, frequency, range_km, rcs_m2,
+                                        rf["system_losses_db"])
+        snr = snr_linear_from_dbm(signal_dbm, noise_dbm)
+    else:
+        snr = _radar_k(settings.preset_id) * rcs_m2 / max(range_km * 1000.0, 1.0) ** 4
+        signal_dbm = noise_dbm + 10.0 * math.log10(snr) if snr > 0.0 else None
+    noise_mw = dbm_to_mw(noise_dbm)
+    pd = detection_probability_from_snr(jammed_snr(snr, (total.self_mw + total.standoff_mw) / noise_mw), preset.pfa)
+    detected = pd >= 0.5
+    reason = REASON_DETECTED if detected else (REASON_JAMMED if base.detected else REASON_PD)
+    return replace(
+        base, detected=detected, pd=pd, reason=reason,
+        js_db=j_to_s_db(total.j_dbm, signal_dbm) if signal_dbm is not None else None,
+        burn_through_km=burn_through_km(snr, range_km, total.standoff_mw / noise_mw, total.self_mw / noise_mw,
+                                        preset.pfa),
+        jammed_by=tuple(sorted(jammer_id for jammer_id, j_dbm in total.by_jammer.items() if j_dbm > noise_dbm)),
+    )
+
+
 def radar_detects(
     radar: Attachment, observer: EndState, target: EndState, target_rcs: RcsPreset, reading: AccessReading,
-    antenna: AntennaSettings | None = None, beam: "BeamGain | None" = None,
+    antenna: AntennaSettings | None = None, beam: "BeamGain | None" = None, jammers=(),
+    boresight: tuple[float, float] | None = None, track_az_el: tuple[float, float] | None = None,
 ) -> AttachmentResult:
     """Does this radar on the observer detect the target? antenna: the
     radar's resolved antenna (None = its embedded antenna). Gates in
@@ -204,7 +313,12 @@ def radar_detects(
       abstract model, calibrated at the beam peak, takes the RCS times
       10^(2 rel_db / 10). No sector gate. The result carries gain_rel_db
       and main_lobe.
-    Detected = Pd of at least 0.5."""
+    Detected = Pd of at least 0.5.
+    jammers: the JammerSources the observer sees this tick (C3b); when
+    any is in the radar's band, _jammed applies it, reading the antenna's
+    gain toward each jammer with the beam at boresight (pattern antennas;
+    track_az_el steers a tracking phased array). An empty list, or no
+    jammer in band, leaves every number exactly as it was."""
     if not radar.enabled:
         return AttachmentResult(False, None, None, REASON_OFF)
     settings = radar.radar
@@ -234,7 +348,11 @@ def radar_detects(
         else:
             pd = compute_detection_probability(reading.slant_range_km, rcs_m2, _radar_k(settings.preset_id), preset.pfa)
         detected = pd >= 0.5
-        return AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD)
+        result = AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD)
+        if not jammers:
+            return result
+        return _jammed(result, settings, reading.slant_range_km, rcs_m2, radar_rf_value(settings, "antenna_gain_dbi"),
+                       jammers, _gain_toward(settings, antenna, observer, None, None))
     if beam is None:
         return AttachmentResult(False, None, None, REASON_NO_TARGET)
     rcs_m2 = rcs_toward(target_rcs, target, observer)
@@ -251,8 +369,15 @@ def radar_detects(
             reading.slant_range_km, rcs_m2 * 10 ** (2.0 * beam.rel_db / 10.0), _radar_k(settings.preset_id), preset.pfa,
         )
     detected = pd >= 0.5
-    return AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD,
-                            beam.rel_db, beam.main_lobe)
+    result = AttachmentResult(detected, pd, signal_dbm, REASON_DETECTED if detected else REASON_PD,
+                              beam.rel_db, beam.main_lobe)
+    if not jammers:
+        return result
+    # The abstract model is calibrated at the beam peak, so its RCS is
+    # scaled by the two-way pattern value, exactly as above.
+    scaled_rcs = rcs_m2 if settings.rf is not None else rcs_m2 * 10 ** (2.0 * beam.rel_db / 10.0)
+    return _jammed(result, settings, reading.slant_range_km, scaled_rcs, beam.gain_dbi, jammers,
+                   _gain_toward(settings, antenna, observer, boresight, track_az_el))
 
 
 def rwr_hears(
@@ -440,7 +565,7 @@ def scan_coverage(antenna: AntennaSettings, observer: EndState) -> tuple[float,
 def radar_result(
     radar: Attachment, antenna: AntennaSettings | None, observer: EndState, target: EndState, target_key,
     target_rcs: RcsPreset, reading: AccessReading, now_s: float, track_az_el: tuple[float, float] | None,
-    tracker: SweepTracker,
+    tracker: SweepTracker, jammers=(),
 ) -> AttachmentResult:
     """One radar's detection of one target with its resolved antenna,
     the single call MainWindow's tick makes. antenna None (a dangling
@@ -453,11 +578,13 @@ def radar_result(
     azimuth on the target at its own elevation and held; the held result
     is returned with painted_age_s, until 2T + 2 s pass without a paint,
     which gives Pd 0 with "not painted". Fixed and track antennas are
-    evaluated on every tick at their current boresight."""
+    evaluated on every tick at their current boresight. jammers: as
+    radar_detects (C3b); a held paint keeps the jamming worked out at
+    the paint, with the beam at the paint direction."""
     if antenna is None:
         antenna = sector_antenna(None, None)
     if not is_pattern_antenna(antenna) or not radar.enabled or radar.radar.preset_id not in RADAR_PRESETS:
-        return radar_detects(radar, observer, target, target_rcs, reading, antenna)
+        return radar_detects(radar, observer, target, target_rcs, reading, antenna, jammers=jammers)
     frequency = antenna_frequency_mhz(radar.radar, antenna)
     target_az, target_el, _range_km = target_az_el_range(observer, target)
     if is_scanning(antenna):
@@ -466,7 +593,7 @@ def radar_result(
         def on_paint() -> AttachmentResult:
             boresight = (target_az, boresight_elevation(antenna))
             beam = beam_gain(antenna, frequency, boresight, target_az, target_el)
-            return radar_detects(radar, observer, target, target_rcs, reading, antenna, beam)
+            return radar_detects(radar, observer, target, target_rcs, reading, antenna, beam, jammers, boresight)
 
         held, age = tracker.update(
             ("det", radar.id, target_key), antenna, now_s, half_bw,
@@ -477,7 +604,7 @@ def radar_result(
         return replace(held, painted_age_s=age)
     boresight = antenna_boresight(antenna, observer, now_s, track_az_el)
     beam = None if boresight is None else beam_gain(antenna, frequency, boresight, target_az, target_el, track_az_el)
-    return radar_detects(radar, observer, target, target_rcs, reading, antenna, beam)
+    return radar_detects(radar, observer, target, target_rcs, reading, antenna, beam, jammers, boresight, track_az_el)
 
 
 def rwr_result(
@@ -498,6 +625,22 @@ def rwr_result(
         antenna = sector_antenna(None, None)
     if not is_pattern_antenna(antenna) or not radar.enabled or radar.radar.preset_id not in RADAR_PRESETS:
         return rwr_hears(receiver, transmitter, radar, elevation_grid, ground_reading, receiver_sector, antenna)
+    rel_db = rwr_rel_db(receiver, transmitter, radar, antenna, now_s, track_az_el, tracker, receiver_key)
+    return rwr_hears(receiver, transmitter, radar, elevation_grid, ground_reading, receiver_sector, antenna, rel_db)
+
+
+def rwr_rel_db(
+    receiver: EndState, transmitter: EndState, radar: Attachment, antenna: AntennaSettings, now_s: float,
+    track_az_el: tuple[float, float] | None, tracker: SweepTracker, receiver_key,
+) -> float | None:
+    """A pattern antenna's gain toward the receiver relative to its peak,
+    as rwr_result and the ESM receivers (C3b spec 4.6) use it: the beam's
+    current position (None when it has no boresight this tick), and for a
+    scanning antenna also the held sweep paint (tracker key ("rwr",
+    radar.id, receiver_key), hold T + 1 s; the paint gain is at the
+    receiver's azimuth and the beam's own elevation, C2 plan ruling 7),
+    whichever is higher. None when neither is known (callers then use
+    the floor, -floor_db)."""
     frequency = antenna_frequency_mhz(radar.radar, antenna)
     receiver_az, receiver_el, _range_km = target_az_el_range(transmitter, receiver)
     boresight = antenna_boresight(antenna, transmitter, now_s, track_az_el)
@@ -515,7 +658,33 @@ def rwr_result(
         )
         if held is not None:
             rel_db = held if rel_db is None else max(rel_db, held)
-    return rwr_hears(receiver, transmitter, radar, elevation_grid, ground_reading, receiver_sector, antenna, rel_db)
+    return rel_db
+
+
+def radar_eirp_toward_dbm(
+    receiver: EndState, transmitter: EndState, radar: Attachment, antenna: AntennaSettings | None, now_s: float,
+    track_az_el: tuple[float, float] | None, tracker: SweepTracker, receiver_key,
+) -> float | None:
+    """The radar's EIRP toward the receiver in dBm, for an ESM receiver
+    (C3b spec 4.6): its transmit power (RF value or preset) plus its
+    antenna's gain toward the receiver. A sector antenna (or None, plan
+    ruling 9): _sector_gain_dbi. A pattern antenna: its peak gain plus
+    rwr_rel_db (the floor, -floor_db, when that is None), so a scanning
+    radar is heard at the higher of its current beam and its held paint,
+    on the same sweep memory rwr_result uses. None for a radar that is
+    off or has an unknown preset (it radiates nothing)."""
+    if not radar.enabled or radar.radar.preset_id not in RADAR_PRESETS:
+        return None
+    settings = radar.radar
+    if antenna is None:
+        antenna = sector_antenna(None, None)
+    power = radar_rf_value(settings, "transmit_power_dbm")
+    if not is_pattern_antenna(antenna):
+        azimuth = initial_bearing_deg(transmitter.lat, transmitter.lon, receiver.lat, receiver.lon)
+        return power + _sector_gain_dbi(settings, antenna, transmitter, azimuth)
+    rel_db = rwr_rel_db(receiver, transmitter, radar, antenna, now_s, track_az_el, tracker, receiver_key)
+    peak = peak_gain_dbi(antenna, antenna_frequency_mhz(settings, antenna))
+    return power + peak + (rel_db if rel_db is not None else -antenna.floor_db)
 
 
 def sensor_boresight(
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task3.patch"
git diff
```

Read the whole diff against spec 4.3 and 4.4. Check these points in particular:
- J uses the radar's own receive gain toward each jammer, and `system_losses_db` is not applied to J;
- for an abstract radar, S = N + 10·log10(SNR);
- `REASON_JAMMED` is set only when the unjammed result detects and the jammed one doesn't;
- `jammed_by` lists only jammers whose own J is above the radar's noise.

- [ ] **Step 4: Run the tests**

```bash
python verify_radar_jamming_c3b3.py
for s in verify_attachment_detection_c1t2.py verify_antenna_detection_c2t5.py verify_los_attachments_c1t4.py; do cp "$SCRATCH/$s" . && python "$s" 2>&1 | tail -1; rm -f "$s"; done
```

Expected: `ALL_CHECKS_PASSED` four times.

Then run the regression check from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 5: Commit**

```bash
rm verify_radar_jamming_c3b3.py
git add fgcore/los/attachment_detection.py
git commit -m "feat(jamming): radar S/(N+J), J/S and burn-through; radar EIRP toward an ESM receiver

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Jamming and interference on comm links

Spec 4.5 (comm J0 and I0 per hop, "Down: jammed"), 2.8 (a jammer is never named or an Auto candidate), 4.1 and 4.7 (the jammer row status and the jam lines).

**Files:**
- Modify: `fgcore/comms/links.py`

**Interfaces:**
- Consumes: `JammerSource`, `jamming_in_band`, `dbm_to_mw`, `mw_to_dbm` (Task 1); `ROLE_JAMMER`, `ROLE_ESM`, the jammer fields (Task 2).
- Produces (`fgcore.comms.links`):
  - `REASON_JAMMED = "jammed"`, `TX_JAMMING = "jamming"`;
  - `HopBudget` fields `jn_db: float | None`, `in_db: float | None`, `jammed_by: tuple[int, ...]`, and the property `effective_cn0_dbhz` (C/(N0+J0+I0));
  - `LinkResult.margin_clear_db: float | None`, the margin without J and I;
  - `@dataclass(frozen=True) JamLine(from_owner: int | None, to_owner: int | None)`;
  - `LinkTick` fields `jam_lines: list[JamLine]` and `esm: dict = field(default_factory=dict)` (filled in Task 6);
  - module function `jammer_sources(owners, attachments_by_owner, los, now_s, victim_owner, target_owner) -> list[JammerSource]`. It builds the sources a radar on `victim_owner` sees; `target_owner` marks which jammers are self-protection;
  - `_Evaluator` methods `eirp_toward(transmitter, tx_state, toward)`, `gt_toward(receiver, rx_state, toward, frequency_mhz)`, `relay_sending(relay, receiver) -> bool`, `jammer_sources(victim_owner, target_owner=_NO_TARGET)`, `interference(receiver, frequency_mhz, bandwidth_mhz, chain_ids)`. Task 5 uses the first three.

- [ ] **Step 1: Write the failing test**

Save as `verify_comm_jamming_c3b4.py` in the worktree root (also at `$SCRATCH/c3bdraft/verify_comm_jamming_c3b4.py`):

```python
"""C3b Task 4: comm links under jamming and interference, jammer sources, jammer status."""
import math

from fgcore.attachments.model import (
    COMM_COMPLEX, MODEL_GAUSSIAN, ROLE_ESM, ROLE_JAMMER, AntennaSettings, Attachment, AttachmentType,
    ReceiverSettings, TransmitterSettings,
)
from fgcore.comms.link_budget import STATUS_DOWN, STATUS_UP, cn0_dbhz
from fgcore.comms.links import (
    REASON_JAMMED, REASON_NO_TRANSMITTER, REASON_RELAY_MISSING, TX_JAMMING, TX_OFF, JamLine, evaluate_links,
    jammer_sources,
)
from fgcore.comms.modulation import required_ebno_db, signal_bandwidth_hz
from fgcore.los.attachment_detection import EndState, target_az_el_range
from fgcore.los.detection import free_space_path_loss_db
from fgcore.mapping.geo import destination_point_deg

ids = iter(range(1, 1000))
LAT, LON = 13.0, 77.5


def tx(owner, name="Transmitter 1", enabled=True, **kw):
    return Attachment(AttachmentType.TRANSMITTER, name, enabled=enabled, transmitter=TransmitterSettings(**kw),
                      id=next(ids), owner_marker_id=owner)


def jammer(owner, name="Jammer 1", enabled=True, **kw):
    kw.setdefault("eirp_dbm", 70.0)
    kw.setdefault("frequency_mhz", 1000.0)
    kw.setdefault("jammer_bandwidth_mhz", 4000.0)
    return tx(owner, name, enabled, role=ROLE_JAMMER, **kw)


def rx(owner, name="Receiver 1", **kw):
    return Attachment(AttachmentType.RECEIVER, name, receiver=ReceiverSettings(**kw), id=next(ids),
                      owner_marker_id=owner)


def ground_at(km, bearing=90.0):
    lat, lon = destination_point_deg(LAT, LON, bearing, km)
    return EndState(lat, lon, 10.0, None, False)


always = lambda a, b: True
owners = {1: ground_at(0.0), 2: ground_at(100.0), 3: ground_at(150.0), 4: ground_at(100.0, bearing=0.0)}
src, dst = tx(1), rx(2, link_from={"owner": "marker:1", "name": "Transmitter 1"})

# 1. No jammer: exactly the C3a numbers (spec 3.1 default pair, margin 17.63 dB).
clear = evaluate_links(owners, {1: [src], 2: [dst]}, always, 0.0).results[dst.id]
hop = clear.hops[0]
assert hop.jn_db is None and hop.in_db is None and hop.jammed_by == () and hop.effective_cn0_dbhz == hop.cn0_dbhz
assert abs(clear.margin_db - 17.63) < 0.02 and clear.margin_clear_db == clear.margin_db and clear.status == STATUS_UP

# 2. A 70 dBm, 4000 MHz-wide barrage jammer 50 km past the receiver, in band:
# J/N = ERP - FSPL + G/T + 198.6 + 10 log10(B_rx / B_j) - 10 log10(B_rx Hz).
jam = jammer(3)
tick = evaluate_links(owners, {1: [src], 2: [dst], 3: [jam]}, always, 0.0)
result = tick.results[dst.id]
b_rx_mhz = signal_bandwidth_hz("QPSK", 1e6) / 1e6
_az, _el, r_j = target_az_el_range(owners[3], owners[2])
expected_jn = (cn0_dbhz(70.0, free_space_path_loss_db(r_j, 1000.0), -28.0) + 10 * math.log10(b_rx_mhz / 4000.0)
               - 10 * math.log10(b_rx_mhz * 1e6))
hop = result.hops[0]
assert abs(hop.jn_db - expected_jn) < 1e-9, (hop.jn_db, expected_jn)
assert hop.jammed_by == (jam.id,) and hop.in_db is None
assert abs(hop.effective_cn0_dbhz - (hop.cn0_dbhz - 10 * math.log10(1 + 10 ** (expected_jn / 10)))) < 1e-9
assert result.status == STATUS_DOWN and result.reason == REASON_JAMMED, result
assert abs(result.margin_clear_db - clear.margin_db) < 1e-9 and result.margin_db < 0.0
assert abs(result.ebno_db - (result.required_ebno_db + result.margin_db)) < 1e-9
assert tick.transmitters[jam.id] == TX_JAMMING
assert tick.jam_lines == [JamLine(3, 2)], tick.jam_lines
# The jammer itself is never a receiver's transmitter: not by name, not by Auto.
named = rx(2, "Named", link_from={"owner": "marker:3", "name": "Jammer 1"})
auto = rx(2, "Auto", frequency_mhz=1000.0)
results = evaluate_links(owners, {2: [named, auto], 3: [jammer(3)]}, always, 0.0).results
assert results[named.id].reason == REASON_NO_TRANSMITTER and results[auto.id].reason == REASON_NO_TRANSMITTER

# 3. Out of band, off, on the receiver's own owner, or behind terrain: no effect at all.
for case, attachments, los in (
    ("out of band", {1: [src], 2: [dst], 3: [jammer(3, frequency_mhz=5000.0, jammer_bandwidth_mhz=10.0)]}, always),
    ("off", {1: [src], 2: [dst], 3: [jammer(3, enabled=False)]}, always),
    ("own owner", {1: [src], 2: [dst, jammer(2)]}, always),
    ("terrain", {1: [src], 2: [dst], 3: [jammer(3)]}, lambda a, b: {a, b} != {2, 3}),
):
    tick = evaluate_links(owners, attachments, los, 0.0)
    same = tick.results[dst.id]
    assert same.margin_db == clear.margin_db and same.hops[0].jn_db is None, case
    assert tick.jam_lines == [], case
off_tick = evaluate_links(owners, {1: [src], 2: [dst], 3: [jammer(3, enabled=False)]}, always, 0.0)
assert list(off_tick.transmitters.values()).count(TX_OFF) == 1

# 4. A partial overlap scales J by overlap / B_j: a 10 MHz spot jammer
# centred 5 MHz below the signal ends exactly at its centre, so it covers
# the lower half of the receiver band.
spot = jammer(3, frequency_mhz=995.0, jammer_bandwidth_mhz=10.0)
spot_hop = evaluate_links(owners, {1: [src], 2: [dst], 3: [spot]}, always, 0.0).results[dst.id].hops[0]
full_spot = jammer(3, frequency_mhz=1000.0, jammer_bandwidth_mhz=10.0)
full_hop = evaluate_links(owners, {1: [src], 2: [dst], 3: [full_spot]}, always, 0.0).results[dst.id].hops[0]
assert abs((full_hop.jn_db - spot_hop.jn_db) - 10 * math.log10(2.0)) < 1e-9

# 5. Interference: another comm transmitter on another owner in the band
# adds I/N; the link's own transmitter is never counted.
other = tx(4, "Other")
tick = evaluate_links(owners, {1: [src], 2: [dst], 4: [other]}, always, 0.0)
hop = tick.results[dst.id].hops[0]
_az, _el, r_i = target_az_el_range(owners[4], owners[2])
expected_in = cn0_dbhz(50.0, free_space_path_loss_db(r_i, 1000.0), -28.0) - 10 * math.log10(b_rx_mhz * 1e6)
assert hop.jn_db is None and abs(hop.in_db - expected_in) < 1e-9, (hop.in_db, expected_in)
assert tick.results[dst.id].reason == "" and tick.jam_lines == []
# A relay chain's own transmitters are not interference to its hops.
relay_in = rx(4, "Relay in", link_from={"owner": "marker:1", "name": "Transmitter 1"})
relay_out = tx(4, "Relay out", relay_of="Relay in")
end = rx(2, "End", link_from={"owner": "marker:4", "name": "Relay out"})
chain = evaluate_links(owners, {1: [src], 4: [relay_in, relay_out], 2: [end]}, always, 0.0).results[end.id]
assert len(chain.hops) == 2 and all(h.in_db is None for h in chain.hops), chain.hops

# 6. A Complex receiver reads its antenna's gain toward the jammer: a dish
# aimed at the transmitter (west) hears the jammer (east) in its floor,
# while a Complex receiver on the default 0 dBi omni hears it at 0 dBi.
dish = AntennaSettings(model=MODEL_GAUSSIAN, peak_gain_dbi=30.0, beamwidth_az_deg=5.0, beamwidth_el_deg=5.0,
                       az_deg=270.0, el_deg=0.0)
complex_dst = rx(2, "Dish", link_from={"owner": "marker:1", "name": "Transmitter 1"}, model=COMM_COMPLEX,
                 antenna=dish)
omni_dst = rx(2, "Omni", link_from={"owner": "marker:1", "name": "Transmitter 1"}, model=COMM_COMPLEX)
results = evaluate_links(owners, {1: [src], 2: [complex_dst, omni_dst], 3: [jammer(3)]}, always, 0.0).results
# Its floor is peak 30 - floor_db 40 = -10 dBi, against the omni's 0 dBi.
assert abs((results[omni_dst.id].hops[0].jn_db - results[complex_dst.id].hops[0].jn_db) - 10.0) < 1e-9

# 7. jammer_sources: what one victim owner sees, for the radar path.
j3, j4_off = jammer(3), jammer(4, enabled=False)
sources = jammer_sources(owners, {2: [dst], 3: [j3], 4: [j4_off]}, always, 0.0, 2, 3)
assert len(sources) == 1 and sources[0].attachment_id == j3.id and sources[0].self_protection
assert sources[0].erp_dbm == 70.0 and sources[0].bandwidth_mhz == 4000.0 and sources[0].owner == 3
az, el, rng = target_az_el_range(owners[2], owners[3])
assert (sources[0].azimuth_deg, sources[0].elevation_deg, sources[0].range_km) == (az, el, rng)
assert not jammer_sources(owners, {3: [j3]}, always, 0.0, 2, None)[0].self_protection
assert jammer_sources(owners, {3: [j3]}, always, 0.0, 3, None) == []  # its own owner
assert jammer_sources(owners, {3: [j3]}, lambda a, b: False, 0.0, 2, None) == []  # no line of sight
complex_jammer = jammer(3, "CJ", model=COMM_COMPLEX, power_dbm=60.0, line_loss_db=2.0)
assert jammer_sources(owners, {3: [complex_jammer]}, always, 0.0, 2, None)[0].erp_dbm == 58.0

# 8. An ESM receiver is never a relay input.
esm_in = rx(4, "Relay in", role=ROLE_ESM)
relay = tx(4, "Relay out", relay_of="Relay in")
end = rx(2, "End", link_from={"owner": "marker:4", "name": "Relay out"})
assert evaluate_links(owners, {4: [esm_in, relay], 2: [end]}, always, 0.0).results[end.id].reason == \
    REASON_RELAY_MISSING
assert esm_in.id not in evaluate_links(owners, {4: [esm_in]}, always, 0.0).results

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_comm_jamming_c3b4.py`
Expected: `ImportError: cannot import name 'REASON_JAMMED' from 'fgcore.comms.links'`.

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task4.patch`):

```diff
diff --git a/fgcore/comms/links.py b/fgcore/comms/links.py
index ff71c037..158bfaae 100644
--- a/fgcore/comms/links.py
+++ b/fgcore/comms/links.py
@@ -3,7 +3,10 @@ each Receiver hears (named or Auto), the hop-by-hop budget through any
 relays, end-to-end Eb/N0, BER, margin and status, each transmitter's
 status, and the map lines. See
 docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md,
-sections 2.1 to 2.10.
+sections 2.1 to 2.10. C3b (section 4.5) adds jamming and interference:
+every hop's C/N0 becomes C/(N0 + J0 + I0), from the enabled jammers and
+the other comm transmitters in the receiver's band; jammer_sources gives
+the jammers one victim owner sees, for the radar path in MainWindow.
 
 Owners are keyed as in MainWindow._attachments_by_owner: None for the
 SUT, the marker id for a platform. evaluate_links is pure: MainWindow
@@ -11,13 +14,15 @@ passes the owners' end states, their attachments, a line-of-sight
 callback and the scenario time, and gets a LinkTick back. Plain Python,
 no Qt."""
 
-from dataclasses import dataclass, field
+import math
+from dataclasses import dataclass, field, replace
 
 from fgcore.antennas.patterns import peak_gain_dbi
 from fgcore.attachments.model import (
-    BANDWIDTH_AUTO, COMM_COMPLEX, MODEL_SECTOR, NOISE_NF, RELAY_REGENERATIVE, ROLE_COMM, SCAN_TRACK, TARGET_SUT,
-    Attachment, AttachmentType, resolve_antenna, target_marker_id,
+    BANDWIDTH_AUTO, COMM_COMPLEX, MODEL_SECTOR, NOISE_NF, RELAY_REGENERATIVE, ROLE_COMM, ROLE_JAMMER, SCAN_TRACK,
+    TARGET_SUT, Attachment, AttachmentType, resolve_antenna, target_marker_id,
 )
+from fgcore.comms.jamming import JammerSource
 from fgcore.comms.link_budget import (
     STATUS_DOWN, band_overlap_mhz, cn0_dbhz, cn_from_cn0_db, combine_bent_pipe_cn0_db,
     combine_regenerative_ber, ebno_from_cn0_db, g_over_t_dbk, link_status, system_temperature_k,
@@ -34,6 +39,9 @@ REASON_RELAY_DOWN = "relay input down"
 REASON_RELAY_MISSING = "relay input missing"
 REASON_RELAY_LOOP = "relay loop"
 REASON_INVALID = "invalid values"
+# The margin is lost to jamming: positive without the jammers and the
+# other transmitters in band, negative with them (spec 4.5).
+REASON_JAMMED = "jammed"
 # A chain longer than this many hops is reported as a relay loop.
 MAX_HOPS = 8
 
@@ -41,6 +49,9 @@ TX_TRANSMITTING = "transmitting"
 TX_RELAYING = "relaying"
 TX_NO_INPUT = "no input"
 TX_OFF = "off"
+TX_JAMMING = "jamming"
+# jammer_sources' default target_owner: no owner is the radar's target.
+_NO_TARGET = object()
 
 
 @dataclass
@@ -74,6 +85,23 @@ class HopResult:
     antenna_temp_k: float | None = None
     noise_figure_db: float | None = None
     rx_line_loss_db: float | None = None
+    # C3b (spec 4.5): the jamming and the interference from other comm
+    # transmitters in this hop's receiver band, each as a ratio to the
+    # receiver's noise in dB (J/N, I/N; J0/N0 is the same ratio), None
+    # when nothing of that kind is in band. jammed_by: the attachment ids
+    # of the jammers whose own J/N here is above 0 dB.
+    jn_db: float | None = None
+    in_db: float | None = None
+    jammed_by: tuple[int, ...] = ()
+
+    @property
+    def effective_cn0_dbhz(self) -> float:
+        """C/(N0 + J0 + I0) in dB-Hz: cn0_dbhz less 10 log10(1 + J/N +
+        I/N), linear ratios. Exactly cn0_dbhz when there is neither."""
+        if self.jn_db is None and self.in_db is None:
+            return self.cn0_dbhz
+        extra = sum(10.0 ** (value / 10.0) for value in (self.jn_db, self.in_db) if value is not None)
+        return self.cn0_dbhz - 10.0 * math.log10(1.0 + extra)
 
 
 @dataclass
@@ -85,7 +113,10 @@ class LinkResult:
     regenerative relays ebno_db / required_ebno_db / margin_db are the
     worst segment's and ber is the end-to-end BER; modulation and
     coding_gain_db are that same worst segment's, so the figures shown
-    belong together. target_ber is the receiver's target BER."""
+    belong together. target_ber is the receiver's target BER. C3b:
+    ebno_db, margin_db, ber and cn_db include the jamming and
+    interference (Eb/(N0 + J0 + I0), C/(N + J + I)); margin_clear_db is
+    the same worst-segment margin without them."""
     status: str
     reason: str
     hops: list[HopResult] = field(default_factory=list)
@@ -101,6 +132,7 @@ class LinkResult:
     cn_db: float | None = None
     received_dbm: float | None = None
     target_ber: float | None = None
+    margin_clear_db: float | None = None
 
 
 @dataclass
@@ -114,16 +146,26 @@ class LinkLine:
     blocked: bool
 
 
+@dataclass(frozen=True)
+class JamLine:
+    """One map jamming line (spec 4.7): from a jammer's owner to an
+    owner it jams with J/N above 0 dB."""
+    from_owner: int | None
+    to_owner: int | None
+
+
 @dataclass
 class LinkTick:
     """Everything evaluate_links works out in one tick: results by
     receiver attachment id, a status text by transmitter attachment id,
     the map lines, and the ids of receivers whose values the maths
-    could not take this tick (MainWindow logs each once)."""
+    could not take this tick (MainWindow logs each once). jam_lines: one
+    per jammer owner and comm receiver owner it jams (C3b)."""
     results: dict[int, LinkResult]
     transmitters: dict[int, str]
     lines: list[LinkLine]
     invalid_ids: set[int] = field(default_factory=set)
+    jam_lines: list[JamLine] = field(default_factory=list)
 
 
 def owner_key(ref: str):
@@ -209,6 +251,34 @@ class _Evaluator:
         azimuth, elevation, _range = target_az_el_range(observer, toward)
         return beam_gain(antenna, frequency_mhz, boresight, azimuth, elevation, track).gain_dbi
 
+    def eirp_toward(self, transmitter: Attachment, tx_state: EndState, toward: EndState):
+        """(EIRP dBm, antenna gain dBi, power dBm, line loss dB) of a
+        transmitter or jammer toward another owner (spec 2.1): Simple
+        gives (eirp_dbm, None, None, None); Complex gives power - line
+        loss + its antenna's gain toward that owner at its own
+        frequency."""
+        tx = transmitter.transmitter
+        if tx.model != COMM_COMPLEX:
+            return tx.eirp_dbm, None, None, None
+        gain = self.antenna_gain_dbi(transmitter, tx_state, toward, tx.frequency_mhz)
+        return tx.power_dbm - tx.line_loss_db + gain, gain, tx.power_dbm, tx.line_loss_db
+
+    def gt_toward(self, receiver: Attachment, rx_state: EndState, toward: EndState, frequency_mhz: float):
+        """(G/T dB/K, antenna gain dBi, T_sys K, line loss dB, antenna
+        temperature K, noise figure dB) of a receiver toward another
+        owner at frequency_mhz (spec 2.3). Simple: (gt_dbk, None, ...),
+        the same in every direction (an omni-shaped receiver, spec 4.5).
+        Complex "nf": the gain over the cascaded T_sys; "tsys": the gain
+        less the line loss over the typed T_sys."""
+        rx = receiver.receiver
+        if rx.model != COMM_COMPLEX:
+            return rx.gt_dbk, None, None, None, None, None
+        gain = self.antenna_gain_dbi(receiver, rx_state, toward, frequency_mhz)
+        if rx.noise_mode == NOISE_NF:
+            tsys = system_temperature_k(rx.antenna_temp_k, rx.line_loss_db, rx.noise_figure_db)
+            return g_over_t_dbk(gain, tsys), gain, tsys, rx.line_loss_db, rx.antenna_temp_k, rx.noise_figure_db
+        return g_over_t_dbk(gain - rx.line_loss_db, rx.tsys_k), gain, rx.tsys_k, rx.line_loss_db, None, None
+
     def hop(self, transmitter: Attachment, receiver: Attachment) -> HopResult | None:
         """The budget of one hop (spec 2.1 to 2.4), or None when either
         owner isn't placed this tick."""
@@ -216,32 +286,14 @@ class _Evaluator:
         tx_state, rx_state = self.owners.get(tx_owner), self.owners.get(rx_owner)
         if tx_state is None or rx_state is None:
             return None
-        tx, rx = transmitter.transmitter, receiver.receiver
-        frequency = tx.frequency_mhz
+        frequency = transmitter.transmitter.frequency_mhz
         _az, _el, range_km = target_az_el_range(tx_state, rx_state)
-        tx_gain = tx_power = tx_line_loss = None
-        if tx.model == COMM_COMPLEX:
-            tx_power, tx_line_loss = tx.power_dbm, tx.line_loss_db
-            tx_gain = self.antenna_gain_dbi(transmitter, tx_state, rx_state, frequency)
-            eirp = tx.power_dbm - tx.line_loss_db + tx_gain
-        else:
-            eirp = tx.eirp_dbm
+        eirp, tx_gain, tx_power, tx_line_loss = self.eirp_toward(transmitter, tx_state, rx_state)
         fspl = free_space_path_loss_db(range_km, frequency)
         rip = eirp - fspl
-        rx_gain = tsys = carrier = antenna_temp = noise_figure = rx_line_loss = None
-        if rx.model == COMM_COMPLEX:
-            rx_gain = self.antenna_gain_dbi(receiver, rx_state, tx_state, frequency)
-            carrier = rip + rx_gain - rx.line_loss_db
-            rx_line_loss = rx.line_loss_db
-            if rx.noise_mode == NOISE_NF:
-                antenna_temp, noise_figure = rx.antenna_temp_k, rx.noise_figure_db
-                tsys = system_temperature_k(rx.antenna_temp_k, rx.line_loss_db, rx.noise_figure_db)
-                gt = g_over_t_dbk(rx_gain, tsys)
-            else:
-                tsys = rx.tsys_k
-                gt = g_over_t_dbk(rx_gain - rx.line_loss_db, tsys)
-        else:
-            gt = rx.gt_dbk
+        gt, rx_gain, tsys, rx_line_loss, antenna_temp, noise_figure = self.gt_toward(
+            receiver, rx_state, tx_state, frequency)
+        carrier = rip + rx_gain - rx_line_loss if rx_gain is not None else None
         return HopResult(
             transmitter.id, tx_owner, receiver.id, rx_owner, range_km, frequency, eirp, tx_gain, fspl, rip,
             rx_gain, tsys, gt, carrier, cn0_dbhz(eirp, fspl, gt), self.visible(tx_owner, rx_owner),
@@ -260,11 +312,107 @@ class _Evaluator:
         return None
 
     def relay_input(self, transmitter: Attachment) -> Attachment | None:
-        """The Receiver on the relay transmitter's own owner that its
-        relay_of names, or None."""
+        """The comm Receiver on the relay transmitter's own owner that its
+        relay_of names, or None (an ESM receiver is never a relay input)."""
         return next(
             (a for a in self.attachments_by_owner.get(transmitter.owner_marker_id, [])
-             if a.type is AttachmentType.RECEIVER and a.name == transmitter.transmitter.relay_of), None)
+             if a.type is AttachmentType.RECEIVER and a.name == transmitter.transmitter.relay_of
+             and a.receiver.role == ROLE_COMM), None)
+
+    def relay_sending(self, relay: Attachment, receiver: Attachment) -> bool:
+        """Whether a relay transmitter has something to send to receiver
+        (spec 2.9): its input receiver is evaluated (result_for), and the
+        relay is silent when that receiver is missing, Down (which
+        includes a relay loop), without hops, already MAX_HOPS long, or
+        fed through receiver itself."""
+        relay_input = self.relay_input(relay)
+        if relay_input is None:
+            return False
+        upstream = self.result_for(relay_input)
+        return not (upstream.status == STATUS_DOWN or not upstream.hops or len(upstream.hops) >= MAX_HOPS
+                    or any(hop.receiver_id == receiver.id for hop in upstream.hops))
+
+    def jammer_sources(self, victim_owner, target_owner=_NO_TARGET) -> list[JammerSource]:
+        """Every enabled jammer on another placed owner with line of sight
+        to victim_owner, as a JammerSource seen from the victim: the
+        direction and range to it and its ERP toward the victim
+        (eirp_toward). self_protection is set for jammers on
+        target_owner (the radar's target, spec 4.4)."""
+        victim = self.owners.get(victim_owner)
+        if victim is None:
+            return []
+        sources = []
+        for owner, attachments in self.attachments_by_owner.items():
+            state = self.owners.get(owner)
+            if owner == victim_owner or state is None:
+                continue
+            for attachment in attachments:
+                if (attachment.type is not AttachmentType.TRANSMITTER or not attachment.enabled
+                        or attachment.transmitter.role != ROLE_JAMMER):
+                    continue
+                if not self.visible(owner, victim_owner):
+                    continue
+                azimuth, elevation, range_km = target_az_el_range(victim, state)
+                settings = attachment.transmitter
+                sources.append(JammerSource(
+                    attachment.id, owner, azimuth, elevation, range_km, self.eirp_toward(attachment, state, victim)[0],
+                    settings.frequency_mhz, settings.jammer_bandwidth_mhz, owner == target_owner,
+                ))
+        return sources
+
+    def interference(self, receiver: Attachment, frequency_mhz: float, bandwidth_mhz: float, chain_ids: set[int]):
+        """(J/N dB or None, I/N dB or None, jammed_by) in receiver's band
+        [frequency_mhz +- bandwidth_mhz / 2] (spec 4.5). Each enabled
+        jammer, and each enabled comm transmitter not in chain_ids (the
+        linked chain) whose relay, if it is one, has something to send
+        (relay_sending), on another placed owner with line of sight to the
+        receiver's owner, adds
+        EIRP - FSPL(R, f) + G/T toward it + 198.6 + 10 log10(overlap / B)
+        - 10 log10(B_rx in Hz), its share of the receiver's noise: B is a
+        jammer's own width or a comm signal's bandwidth, overlap the part
+        of it inside the receiver's band. Jammers add to J, the comm
+        transmitters to I, in linear power. jammed_by lists the jammers
+        whose own J/N is above 0 dB."""
+        rx_owner = receiver.owner_marker_id
+        rx_state = self.owners[rx_owner]
+        noise_hz_db = 10.0 * math.log10(bandwidth_mhz * 1e6)
+        jamming = interfering = None
+        jammed_by = []
+        for owner, attachments in self.attachments_by_owner.items():
+            state = self.owners.get(owner)
+            if owner == rx_owner or state is None:
+                continue
+            for attachment in attachments:
+                if (attachment.type is not AttachmentType.TRANSMITTER or not attachment.enabled
+                        or attachment.id in chain_ids):
+                    continue
+                settings = attachment.transmitter
+                if settings.role == ROLE_JAMMER:
+                    width = settings.jammer_bandwidth_mhz
+                elif settings.role == ROLE_COMM:
+                    width = _bandwidth_mhz(attachment)
+                else:
+                    continue
+                overlap = band_overlap_mhz(settings.frequency_mhz, width, frequency_mhz, bandwidth_mhz)
+                if overlap <= 0.0 or not self.visible(owner, rx_owner):
+                    continue
+                if settings.role == ROLE_COMM and settings.relay_of is not None and not self.relay_sending(
+                        attachment, receiver):
+                    continue
+                _az, _el, range_km = target_az_el_range(state, rx_state)
+                ratio_db = (cn0_dbhz(self.eirp_toward(attachment, state, rx_state)[0],
+                                     free_space_path_loss_db(range_km, frequency_mhz),
+                                     self.gt_toward(receiver, rx_state, state, frequency_mhz)[0])
+                            + 10.0 * math.log10(overlap / width) - noise_hz_db)
+                ratio = 10.0 ** (ratio_db / 10.0)
+                if settings.role == ROLE_JAMMER:
+                    jamming = (jamming or 0.0) + ratio
+                    if ratio_db > 0.0:
+                        jammed_by.append(attachment.id)
+                else:
+                    interfering = (interfering or 0.0) + ratio
+        to_db = lambda value: 10.0 * math.log10(value) if value is not None else None
+        return to_db(jamming), to_db(interfering), tuple(sorted(jammed_by))
 
     def auto_transmitter(self, receiver: Attachment) -> Attachment | None:
         """Auto pairing (spec 2.8): among enabled comm transmitters on
@@ -293,14 +441,8 @@ class _Evaluator:
                                                rx.frequency_mhz, rx.bandwidth_mhz) > 0.0
                 if not in_band:
                     continue
-                if attachment.transmitter.relay_of is not None:
-                    relay_input = self.relay_input(attachment)
-                    if relay_input is None:
-                        continue
-                    upstream = self.result_for(relay_input)
-                    if (upstream.status == STATUS_DOWN or not upstream.hops or len(upstream.hops) >= MAX_HOPS
-                            or any(hop.receiver_id == receiver.id for hop in upstream.hops)):
-                        continue
+                if attachment.transmitter.relay_of is not None and not self.relay_sending(attachment, receiver):
+                    continue
                 candidate = self.hop(attachment, receiver)
                 key = (candidate.visible, candidate.cn0_dbhz)
                 if best_key is None or key > best_key:
@@ -401,22 +543,42 @@ class _Evaluator:
         receiver's target BER), margin and BER are computed; the result
         reports the worst segment's margin, the end-to-end BER and the
         last segment's C/N. Any hop without line of sight makes the link
-        Down with reason "terrain"."""
+        Down with reason "terrain".
+        C3b: every hop first gets its jamming and interference
+        (interference, in that hop receiver's band: its own manual
+        bandwidth, or in automatic mode its transmitter's signal
+        bandwidth; the whole chain's transmitters are left out), and the
+        segments combine the hops' effective C/N0, C/(N0 + J0 + I0). The
+        margin without them is worked out the same way from the plain
+        C/N0; a link whose margin is negative only because of them, with
+        a jammer in band on any hop, is Down with reason "jammed"."""
         rx = receiver.receiver
         source = transmitters[0].transmitter
         data_rate_bps = source.data_rate_kbps * 1000.0
-        segments: list[tuple[Attachment, list[float]]] = []
+        chain_ids = {hop.transmitter_id for hop in hops}
+        interfered = []
+        for transmitter, hop in zip(transmitters, hops):
+            hop_receiver = self._attachment_by_id(hop.receiver_id, hop.receiver_owner)
+            hop_rx = hop_receiver.receiver
+            band_mhz = (hop_rx.bandwidth_mhz if hop_rx.bandwidth_mode != BANDWIDTH_AUTO
+                        else _bandwidth_mhz(transmitter))
+            jn_db, in_db, jammed_by = self.interference(hop_receiver, hop.frequency_mhz, band_mhz, chain_ids)
+            interfered.append(replace(hop, jn_db=jn_db, in_db=in_db, jammed_by=jammed_by))
+        hops = interfered
+        segments: list[tuple[Attachment, list[float], list[float]]] = []
         for transmitter, hop in zip(transmitters, hops):
             starts_segment = not segments or (
                 transmitter.transmitter.relay_of is not None and transmitter.transmitter.relay_mode == RELAY_REGENERATIVE)
             if starts_segment:
-                segments.append((transmitter, [hop.cn0_dbhz]))
+                segments.append((transmitter, [hop.effective_cn0_dbhz], [hop.cn0_dbhz]))
             else:
-                segments[-1][1].append(hop.cn0_dbhz)
+                segments[-1][1].append(hop.effective_cn0_dbhz)
+                segments[-1][2].append(hop.cn0_dbhz)
         worst = None
+        worst_clear = None
         bers = []
         last_cn0 = None
-        for head, cn0_values in segments:
+        for head, cn0_values, clear_values in segments:
             settings = head.transmitter
             cn0 = combine_bent_pipe_cn0_db(cn0_values)
             ebno = ebno_from_cn0_db(cn0, data_rate_bps)
@@ -425,6 +587,8 @@ class _Evaluator:
             bers.append(ber(settings.modulation, ebno, settings.coding_gain_db))
             if worst is None or margin < worst[2]:
                 worst = (ebno, required, margin, settings.modulation, settings.coding_gain_db)
+            clear_margin = ebno_from_cn0_db(combine_bent_pipe_cn0_db(clear_values), data_rate_bps) - required
+            worst_clear = clear_margin if worst_clear is None else min(worst_clear, clear_margin)
             last_cn0 = cn0
         last_settings = segments[-1][0].transmitter
         if rx.bandwidth_mode == BANDWIDTH_AUTO:
@@ -434,17 +598,29 @@ class _Evaluator:
         last_hop = hops[-1]
         received = last_hop.carrier_dbm if last_hop.carrier_dbm is not None else last_hop.rip_dbm
         ebno, required, margin, worst_modulation, worst_coding_gain = worst
-        if all(hop.visible for hop in hops):
-            status, reason = link_status(margin, rx.marginal_below_db), ""
-        else:
+        if not all(hop.visible for hop in hops):
             status, reason = STATUS_DOWN, REASON_TERRAIN
+        elif margin < 0.0 <= worst_clear and any(hop.jn_db is not None for hop in hops):
+            status, reason = STATUS_DOWN, REASON_JAMMED
+        else:
+            status, reason = link_status(margin, rx.marginal_below_db), ""
         return LinkResult(
             status, reason, hops, transmitters[0].id, worst_modulation, data_rate_bps,
             worst_coding_gain, ebno, required, margin, combine_regenerative_ber(bers), bandwidth_hz,
-            cn_from_cn0_db(last_cn0, bandwidth_hz), received, rx.target_ber,
+            cn_from_cn0_db(last_cn0, bandwidth_hz), received, rx.target_ber, worst_clear,
         )
 
 
+def jammer_sources(owners: dict, attachments_by_owner: dict, los, now_s: float, victim_owner,
+                   target_owner) -> list[JammerSource]:
+    """The jammers victim_owner sees this tick (_Evaluator.jammer_sources):
+    every enabled jammer on another placed owner with line of sight to
+    it, with its ERP toward the victim; those on target_owner (the radar
+    target's owner, None for the SUT) are marked self-protection. owners,
+    attachments_by_owner, los and now_s are as for evaluate_links."""
+    return _Evaluator(owners, attachments_by_owner, los, now_s).jammer_sources(victim_owner, target_owner)
+
+
 def evaluate_links(owners: dict, attachments_by_owner: dict, los, now_s: float) -> LinkTick:
     """Evaluates every comm Receiver on every placed owner, then every
     comm Transmitter's status, then the map lines. A receiver whose
@@ -457,9 +633,13 @@ def evaluate_links(owners: dict, attachments_by_owner: dict, los, now_s: float)
     now_s: scenario time, for scanning antennas.
     A transmitter is "off" when disabled; a relay is "relaying" while
     its input receiver's link is not Down and "no input" otherwise;
-    every other transmitter is "transmitting". Each receiver with hops
+    every other transmitter is "transmitting"; a jammer is "jamming"
+    (or "off"). Each receiver with hops
     draws one line, for its own last hop, so a chain draws each hop
-    exactly once, coloured by the status at that hop's receiver."""
+    exactly once, coloured by the status at that hop's receiver. Each
+    jammer whose J/N at a receiver's last hop is above 0 dB adds one
+    jamming line from its owner to that receiver's owner (one per pair
+    of owners)."""
     evaluator = _Evaluator(owners, attachments_by_owner, los, now_s)
     for owner, attachments in attachments_by_owner.items():
         if owner not in owners:
@@ -473,11 +653,18 @@ def evaluate_links(owners: dict, attachments_by_owner: dict, los, now_s: float)
                 # radar; every other link is still computed.
                 evaluator.result_for(attachment)
     transmitters: dict[int, str] = {}
+    owner_of: dict[int, object] = {}
     for owner, attachments in attachments_by_owner.items():
         for attachment in attachments:
-            if attachment.type is not AttachmentType.TRANSMITTER or attachment.transmitter.role != ROLE_COMM:
+            owner_of[attachment.id] = owner
+            if attachment.type is not AttachmentType.TRANSMITTER:
                 continue
             settings = attachment.transmitter
+            if settings.role == ROLE_JAMMER:
+                transmitters[attachment.id] = TX_JAMMING if attachment.enabled else TX_OFF
+                continue
+            if settings.role != ROLE_COMM:
+                continue
             if not attachment.enabled:
                 transmitters[attachment.id] = TX_OFF
             elif settings.relay_of is None:
@@ -492,4 +679,9 @@ def evaluate_links(owners: dict, attachments_by_owner: dict, los, now_s: float)
                  not result.hops[-1].visible)
         for result in evaluator.results.values() if result.hops
     ]
-    return LinkTick(evaluator.results, transmitters, lines, evaluator.invalid_ids)
+    jam_lines = list(dict.fromkeys(
+        JamLine(owner_of[jammer_id], result.hops[-1].receiver_owner)
+        for result in evaluator.results.values() if result.hops
+        for jammer_id in result.hops[-1].jammed_by
+    ))
+    return LinkTick(evaluator.results, transmitters, lines, evaluator.invalid_ids, jam_lines)
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task4.patch"
git diff
```

Read the whole diff against spec 4.5. Check these points in particular:
- J0 and I0 are added to N0 on every hop;
- "Down: jammed" needs the margin without J and I to be ≥ 0, and the margin with them to be < 0;
- a jammer never counts against a receiver on its own owner;
- a relay transmitter adds interference only while it is sending (`relay_sending`);
- with no jammer and no other in-band transmitter, every number equals master's.

- [ ] **Step 4: Run the tests**

```bash
python verify_comm_jamming_c3b4.py
for s in verify_links_c3t3.py verify_link_budget_report_c3t3.py verify_comm_tick_c3t5.py; do cp "$SCRATCH/$s" . && python "$s" 2>&1 | tail -1; rm -f "$s"; done
python tests/check_comms_links.py
python tests/check_comms_physics.py
```

Expected: `ALL_CHECKS_PASSED` four times, then `COMMS_LINKS_OK` and `COMMS_PHYSICS_OK`.

- [ ] **Step 5: Commit**

```bash
rm verify_comm_jamming_c3b4.py
git add fgcore/comms/links.py
git commit -m "feat(jamming): jamming and interference on every comm hop, Down: jammed, jam lines

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: ESM receivers

Spec 4.6 (what an ESM receiver hears).

**Files:**
- Create: `fgcore/comms/esm.py`
- Modify: `fgcore/comms/links.py` (small: lets ESM read a transmitter's link-tick status)

**Interfaces:**
- Consumes: `links._Evaluator` with `eirp_toward`, `gt_toward` and `relay_sending`, `links._bandwidth_mhz`, `links.TX_RELAYING`, `LinkTick` (Task 4); `ROLE_ESM`, the ESM fields (Task 2).
- Produces (`fgcore.comms.esm`):
  - `@dataclass(frozen=True) EsmHit(attachment_id: int, owner: object, power_dbm: float, label: str)`;
  - `is_esm(attachment) -> bool`;
  - `esm_owners(attachments_by_owner) -> set`: the owners that have an enabled ESM receiver;
  - `evaluate_esm(owners, attachments_by_owner, los, now_s, link_tick, radar_eirp, label) -> dict[int, list[EsmHit]]`. The result is keyed by ESM receiver id, loudest hit first. `radar_eirp(radar, owner, toward_state) -> float | None` gives a radar's EIRP toward the ESM's owner; `label(owner, attachment_id) -> str` names a hit.

- [ ] **Step 1: Write the failing test**

Save as `verify_esm_c3b5.py` in the worktree root (also at `$SCRATCH/c3bdraft/verify_esm_c3b5.py`):

```python
"""C3b Task 5: ESM receivers hear radars, jammers and comm transmitters by sensitivity."""
from fgcore.attachments.model import (
    COMM_COMPLEX, MODEL_GAUSSIAN, ROLE_ESM, ROLE_JAMMER, AntennaSettings, Attachment, AttachmentType, RadarSettings,
    ReceiverSettings, TransmitterSettings,
)
from fgcore.comms.esm import EsmHit, esm_owners, evaluate_esm, is_esm
from fgcore.comms.links import evaluate_links
from fgcore.los.attachment_detection import EndState, target_az_el_range
from fgcore.los.detection import free_space_path_loss_db
from fgcore.mapping.geo import destination_point_deg

ids = iter(range(1, 1000))
LAT, LON = 13.0, 77.5


def att(kind, owner, name, enabled=True, **settings):
    return Attachment(kind, name, enabled=enabled, id=next(ids), owner_marker_id=owner, **settings)


def esm(owner, name="ESM", enabled=True, **kw):
    return att(AttachmentType.RECEIVER, owner, name, enabled, receiver=ReceiverSettings(role=ROLE_ESM, **kw))


def ground_at(km, bearing=90.0):
    lat, lon = destination_point_deg(LAT, LON, bearing, km)
    return EndState(lat, lon, 10.0, None, False)


def fspl(a, b, f):
    return free_space_path_loss_db(target_az_el_range(owners[a], owners[b])[2], f)


always = lambda a, b: True
label = lambda a: f"{a.owner_marker_id} / {a.name}"
owners = {None: ground_at(0.0), 1: ground_at(10.0), 2: ground_at(650.0), 3: ground_at(12.0, bearing=0.0)}
calls = []


def radar_eirp(radar, radar_owner, esm_owner):
    calls.append((radar.id, radar_owner, esm_owner))
    return 125.0


def run(attachments, los=always, eirp=radar_eirp):
    tick = evaluate_links(owners, attachments, los, 0.0)
    return evaluate_esm(owners, attachments, los, 0.0, tick, eirp, label)


# 1. Spec 4.6: Long-range search (1300 MHz) at 650 km with 125 dBm EIRP
# toward a default ESM (-65 dBm, 500-18000 MHz, 0 dBi) arrives at about -26 dBm.
receiver = esm(None)
radar = att(AttachmentType.RADAR, 2, "LRS", radar=RadarSettings(preset_id="Long-range search radar"))
hits = run({None: [receiver], 2: [radar]})[receiver.id]
assert len(hits) == 1 and hits[0].attachment_id == radar.id and hits[0].owner == 2 and hits[0].label == "2 / LRS"
assert abs(hits[0].power_dbm - (125.0 - fspl(None, 2, 1300.0))) < 1e-9 and abs(hits[0].power_dbm + 26.0) < 0.1
assert calls == [(radar.id, 2, None)]
# The radar callback's None (nothing radiated) means not heard; a disabled
# radar or one with an unknown preset is never asked.
assert run({None: [receiver], 2: [radar]}, eirp=lambda *a: None)[receiver.id] == []
calls.clear()
off = att(AttachmentType.RADAR, 2, "Off", enabled=False, radar=RadarSettings(preset_id="Long-range search radar"))
unknown = att(AttachmentType.RADAR, 2, "Bad", radar=RadarSettings(preset_id="No such preset"))
assert run({None: [receiver], 2: [off, unknown]})[receiver.id] == [] and calls == []

# 2. Band: a radar above the ESM's range is not heard; an ESM tuned to
# 1250-1350 MHz hears it; one tuned to 1400-1500 MHz doesn't.
narrow_in, narrow_out = esm(None, "In", esm_min_mhz=1250.0, esm_max_mhz=1350.0), esm(None, "Out", esm_min_mhz=1400.0,
                                                                                    esm_max_mhz=1500.0)
result = run({None: [narrow_in, narrow_out], 2: [radar]})
assert len(result[narrow_in.id]) == 1 and result[narrow_out.id] == []
assert run({None: [esm(None, esm_max_mhz=1200.0)], 2: [radar]}) != {} and \
    all(v == [] for v in run({None: [esm(None, esm_max_mhz=1200.0)], 2: [radar]}).values())

# 3. Sensitivity: a jammer's whole ERP counts (no band scaling); heard at
# exactly the sensitivity, not 0.01 dB below it.
jam = att(AttachmentType.TRANSMITTER, 1, "Jam", transmitter=TransmitterSettings(
    role=ROLE_JAMMER, eirp_dbm=70.0, frequency_mhz=10000.0, jammer_bandwidth_mhz=4000.0))
p_r = 70.0 - fspl(1, None, 10000.0)
at_limit, above_limit = esm(None, "At", sensitivity_dbm=p_r), esm(None, "Above", sensitivity_dbm=p_r + 0.01)
result = run({None: [at_limit, above_limit], 1: [jam]})
assert [h.attachment_id for h in result[at_limit.id]] == [jam.id] and result[above_limit.id] == []
assert abs(result[at_limit.id][0].power_dbm - p_r) < 1e-9

# 4. Comm transmitters: heard while radiating; a relay only while relaying.
comm = att(AttachmentType.TRANSMITTER, 1, "Radio", transmitter=TransmitterSettings())  # 50 dBm, 1000 MHz
relay = att(AttachmentType.TRANSMITTER, 3, "Relay", transmitter=TransmitterSettings(relay_of="Relay in"))
relay_in_up = att(AttachmentType.RECEIVER, 3, "Relay in", receiver=ReceiverSettings(
    link_from={"owner": "marker:1", "name": "Radio"}))
listener = esm(None, sensitivity_dbm=-100.0)
result = run({None: [listener], 1: [comm], 3: [relay, relay_in_up]})
assert {h.attachment_id for h in result[listener.id]} == {comm.id, relay.id}
relay_in_down = att(AttachmentType.RECEIVER, 3, "Relay in", receiver=ReceiverSettings(
    link_from={"owner": "marker:1", "name": "Nobody"}))
result = run({None: [listener], 1: [comm], 3: [relay, relay_in_down]})
assert [h.attachment_id for h in result[listener.id]] == [comm.id]
# Loudest first: a 60 dBm radio at 1000 MHz (-52.45 dBm at 10 km) above the
# 70 dBm jammer at 10 GHz (-62.45 dBm: 20 dB more path loss).
loud = att(AttachmentType.TRANSMITTER, 1, "Loud", transmitter=TransmitterSettings(eirp_dbm=60.0))
result = run({None: [listener], 1: [jam, loud]})
assert [h.attachment_id for h in result[listener.id]] == [loud.id, jam.id]

# 5. No line of sight, the ESM's own owner, an unplaced owner, a disabled
# ESM, a comm receiver: nothing.
assert run({None: [listener], 1: [comm]}, los=lambda a, b: False)[listener.id] == []
assert run({None: [listener, jam]})[listener.id] == []
assert run({None: [listener], 9: [jam]})[listener.id] == []
off_esm = esm(None, enabled=False)
assert run({None: [off_esm], 1: [jam]}) == {}
assert not is_esm(off_esm) and is_esm(listener)
assert not is_esm(att(AttachmentType.RECEIVER, None, "Comm", receiver=ReceiverSettings()))

# 6. A Complex ESM uses its antenna's gain toward the emitter less its
# line loss: a 30 dBi dish aimed at the jammer (east) and one aimed away.
dish = lambda az: AntennaSettings(model=MODEL_GAUSSIAN, peak_gain_dbi=30.0, beamwidth_az_deg=5.0,
                                  beamwidth_el_deg=5.0, az_deg=az, el_deg=0.0)
toward = esm(None, "Toward", model=COMM_COMPLEX, antenna=dish(target_az_el_range(owners[None], owners[1])[0]),
             line_loss_db=3.0, sensitivity_dbm=-120.0)
away = esm(None, "Away", model=COMM_COMPLEX, antenna=dish(270.0), line_loss_db=3.0, sensitivity_dbm=-120.0)
result = run({None: [toward, away], 1: [jam]})
assert abs(result[toward.id][0].power_dbm - (p_r + 30.0 - 3.0)) < 0.05, result[toward.id][0].power_dbm
assert abs(result[away.id][0].power_dbm - (p_r + 30.0 - 40.0 - 3.0)) < 1e-9

# 7. esm_owners: owners with at least one enabled ESM receiver.
assert esm_owners({None: [listener], 1: [off_esm, comm], 2: [radar], 3: [esm(3)]}) == {None, 3}
assert isinstance(hits[0], EsmHit)

print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_esm_c3b5.py`
Expected: `ModuleNotFoundError: No module named 'fgcore.comms.esm'`.

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task5.patch`):

```diff
diff --git a/fgcore/comms/esm.py b/fgcore/comms/esm.py
new file mode 100644
index 00000000..a5639d85
--- /dev/null
+++ b/fgcore/comms/esm.py
@@ -0,0 +1,124 @@
+"""ESM receivers (C3 spec 4.6): which emitters each enabled ESM Receiver
+hears this tick. An ESM hears an emitter on another placed owner when
+the emitter's band overlaps the ESM's [esm_min_mhz, esm_max_mhz], the
+two owners have line of sight, and the received power
+
+    P_r = EIRP toward the ESM + G_r - FSPL(R, f_emitter)
+
+is at or above the ESM's sensitivity_dbm. Emitters are enabled radars
+(their EIRP comes from MainWindow's radar_eirp callback, which holds the
+antennas, tracking directions and sweep memory), enabled jammers (their
+whole ERP, no band scaling) and comm transmitters that are radiating (a
+relay only while its link tick status is "relaying"). G_r: a Simple ESM's
+gain_dbi in every direction; a Complex ESM's antenna gain toward the
+emitter at the emitter's frequency, less its line_loss_db.
+
+Owners are keyed as in fgcore.comms.links (None = SUT, marker id = a
+platform). Pure Python, no Qt."""
+
+from dataclasses import dataclass
+
+from fgcore.attachments.model import COMM_COMPLEX, ROLE_COMM, ROLE_ESM, ROLE_JAMMER, Attachment, AttachmentType
+from fgcore.comms.link_budget import band_overlap_mhz
+from fgcore.comms.links import TX_RELAYING, LinkTick, _bandwidth_mhz, _Evaluator
+from fgcore.los.attachment_detection import radar_rf_value, target_az_el_range
+from fgcore.los.detection import free_space_path_loss_db
+from fgcore.los.radar_presets import RADAR_PRESETS
+
+
+@dataclass(frozen=True)
+class EsmHit:
+    """One emitter an ESM receiver hears: the emitter's attachment id and
+    owner key, its received power P_r in dBm, and its label (owner /
+    name) for the ESM row's tooltip."""
+    attachment_id: int
+    owner: object
+    power_dbm: float
+    label: str
+
+
+def is_esm(attachment: Attachment) -> bool:
+    """True for an enabled Receiver with role "esm"."""
+    return (attachment.enabled and attachment.type is AttachmentType.RECEIVER
+            and attachment.receiver.role == ROLE_ESM)
+
+
+def esm_owners(attachments_by_owner: dict) -> set:
+    """The owner keys with at least one enabled ESM receiver: their RWR
+    readings come from those receivers (spec 4.6)."""
+    return {owner for owner, attachments in attachments_by_owner.items() if any(map(is_esm, attachments))}
+
+
+def _emitter_band(attachment: Attachment, link_tick: LinkTick):
+    """(centre MHz, width MHz) of a radiating emitter, or None for an
+    attachment that radiates nothing this tick: a radar's frequency and
+    receiver bandwidth (RF values or preset; None for an unknown preset,
+    which radiates nothing, as radar_eirp_toward_dbm says),
+    a jammer's centre and jammer_bandwidth_mhz, a comm transmitter's
+    centre and signal bandwidth (a relay only while relaying)."""
+    if not attachment.enabled:
+        return None
+    if attachment.type is AttachmentType.RADAR:
+        settings = attachment.radar
+        if settings.preset_id not in RADAR_PRESETS:
+            return None
+        return radar_rf_value(settings, "frequency_mhz"), radar_rf_value(settings, "receiver_bandwidth_mhz")
+    if attachment.type is not AttachmentType.TRANSMITTER:
+        return None
+    settings = attachment.transmitter
+    if settings.role == ROLE_JAMMER:
+        return settings.frequency_mhz, settings.jammer_bandwidth_mhz
+    if settings.role != ROLE_COMM:
+        return None
+    if settings.relay_of is not None and link_tick.transmitters.get(attachment.id) != TX_RELAYING:
+        return None
+    return settings.frequency_mhz, _bandwidth_mhz(attachment)
+
+
+def evaluate_esm(owners: dict, attachments_by_owner: dict, los, now_s: float, link_tick: LinkTick,
+                 radar_eirp, label) -> dict[int, list[EsmHit]]:
+    """Every enabled ESM receiver's hits, by its attachment id, loudest
+    first. owners, attachments_by_owner, los and now_s are as for
+    fgcore.comms.links.evaluate_links; link_tick is this tick's
+    evaluate_links result (for relay status). radar_eirp(radar, radar_owner,
+    esm_owner) -> EIRP dBm toward the ESM's owner, or None when the radar
+    radiates nothing. label(attachment) -> "Owner / Name". Emitters on the
+    ESM's own owner are not heard (an owner's own radios share its
+    airframe or site)."""
+    evaluator = _Evaluator(owners, attachments_by_owner, los, now_s)
+    hits: dict[int, list[EsmHit]] = {}
+    for esm_owner, attachments in attachments_by_owner.items():
+        esm_state = owners.get(esm_owner)
+        if esm_state is None:
+            continue
+        for esm in filter(is_esm, attachments):
+            settings = esm.receiver
+            esm_centre = (settings.esm_min_mhz + settings.esm_max_mhz) / 2.0
+            esm_width = settings.esm_max_mhz - settings.esm_min_mhz
+            heard: list[EsmHit] = []
+            for owner, emitters in attachments_by_owner.items():
+                state = owners.get(owner)
+                if state is None or owner == esm_owner or not evaluator.visible(owner, esm_owner):
+                    continue
+                for emitter in emitters:
+                    band = _emitter_band(emitter, link_tick)
+                    if band is None or band_overlap_mhz(band[0], band[1], esm_centre, esm_width) <= 0.0:
+                        continue
+                    frequency = band[0]
+                    if emitter.type is AttachmentType.RADAR:
+                        eirp = radar_eirp(emitter, owner, esm_owner)
+                        if eirp is None:
+                            continue
+                    else:
+                        eirp = evaluator.eirp_toward(emitter, state, esm_state)[0]
+                    if settings.model == COMM_COMPLEX:
+                        gain = evaluator.antenna_gain_dbi(esm, esm_state, state, frequency) - settings.line_loss_db
+                    else:
+                        gain = settings.gain_dbi
+                    _az, _el, range_km = target_az_el_range(state, esm_state)
+                    power = eirp + gain - free_space_path_loss_db(range_km, frequency)
+                    if power >= settings.sensitivity_dbm:
+                        heard.append(EsmHit(emitter.id, owner, power, label(emitter)))
+            heard.sort(key=lambda hit: hit.power_dbm, reverse=True)
+            hits[esm.id] = heard
+    return hits
diff --git a/fgcore/comms/links.py b/fgcore/comms/links.py
index 158bfaae..6ce3b20f 100644
--- a/fgcore/comms/links.py
+++ b/fgcore/comms/links.py
@@ -160,12 +160,15 @@ class LinkTick:
     receiver attachment id, a status text by transmitter attachment id,
     the map lines, and the ids of receivers whose values the maths
     could not take this tick (MainWindow logs each once). jam_lines: one
-    per jammer owner and comm receiver owner it jams (C3b)."""
+    per jammer owner and comm receiver owner it jams (C3b). esm: each ESM
+    receiver's fgcore.comms.esm.EsmHit list by its attachment id, which
+    MainWindow fills in after evaluate_esm (empty from evaluate_links)."""
     results: dict[int, LinkResult]
     transmitters: dict[int, str]
     lines: list[LinkLine]
     invalid_ids: set[int] = field(default_factory=set)
     jam_lines: list[JamLine] = field(default_factory=list)
+    esm: dict = field(default_factory=dict)
 
 
 def owner_key(ref: str):
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task5.patch"
git diff
```

Read the whole diff against spec 4.6. Check these points in particular:
- a hit needs band overlap, line of sight, and P_r = EIRP + G_r − FSPL at or above the sensitivity;
- the emitters are radars, jammers (whole ERP) and comm transmitters (a relay only while it is relaying);
- emitters on the ESM receiver's own owner are not heard;
- a radar with an unknown preset is skipped.

- [ ] **Step 4: Run the tests**

```bash
python verify_esm_c3b5.py
cp "$SCRATCH/c3bdraft/verify_comm_jamming_c3b4.py" . && python verify_comm_jamming_c3b4.py 2>&1 | tail -1; rm -f verify_comm_jamming_c3b4.py
python tests/check_comms_links.py
```

Expected: `ALL_CHECKS_PASSED` twice, then `COMMS_LINKS_OK`.

- [ ] **Step 5: Commit**

```bash
rm verify_esm_c3b5.py
git add fgcore/comms/esm.py fgcore/comms/links.py
git commit -m "feat(esm): ESM receivers hear radars, jammers and comm transmitters by sensitivity

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```


---

### Task 6: Jamming and ESM in the LOS tick, jam lines on the map

Spec 4.3 to 4.6 in the live tick (plan rulings 2, 3, 8, 10 and 14), and spec 4.7's map lines.

**Files:**
- Modify: `fgcore/gui/main_window.py`, `fgcore/gui/widgets/map_view.py`

**Interfaces:**
- Consumes:
  - `links.jammer_sources(...)`, `LinkTick.jam_lines`, `LinkTick.esm`, `JamLine` (Task 4);
  - `esm.esm_owners`, `esm.evaluate_esm` (Task 5);
  - `radar_result(..., jammers=...)`, `radar_eirp_toward_dbm`, `rwr_rel_db`, `AttachmentReadout.js_db / burn_through_km / jammed_by` (Task 3).
- Produces:
  - `MainWindow._owner_line_of_sight(owners, markers, elevation_grid)`: one callback `los(owner_a, owner_b) -> bool`, memoised per tick on the unordered owner pair;
  - `MainWindow._update_comm_links(sut, platforms, owners, line_of_sight, now_s) -> dict`. It evaluates the links and ESM receivers, sets `tick.esm`, and returns `{owner: set(ids of radars its ESM receivers hear)}`. The SUT is keyed `None`, a platform by its marker id;
  - `MainWindow._push_comm_lines(owners, radar_jam_pairs: set)`: pushes link lines plus jam lines to the map after the radar loop;
  - `map_view.JAM_LINE_STATUS = "jamming"`: a 1-px dotted purple line, RGB (190, 110, 255).
  - The readouts on platform radar rows carry `js_db`, `burn_through_km` and `jammed_by`. Task 7 shows them.

- [ ] **Step 1: Write the failing test**

Save as `verify_tick_jamming_c3b6.py` in the worktree root (also at `$SCRATCH/c3bdraft/verify_tick_jamming_c3b6.py`):

```python
"""C3b Task 6: jamming and ESM in the LOS tick, jam lines on the map, exact restore, tick time."""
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

from fgcore.attachments.model import ROLE_ESM, AttachmentType, default_attachment, default_jammer
from fgcore.comms.links import TX_JAMMING
from fgcore.gui.widgets.map_view import JAM_LINE_STATUS
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3b", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
clock = [100.0]
window._sim_elapsed_clock.now = lambda: clock[0]


def platform(name, lat, lon, radar=None):
    # Facilities inside the bundled Delhi elevation grid.
    return window._on_emitter_added(lat, lon, MarkerKind.EMITTER_STATIC, name, 50.0, 10.0, radar, None, None, None,
                                    None, altitude_ft=0.0)


def tick(t):
    clock[0] = t
    window._last_aircraft_position = (28.60, 77.20)
    window._last_aircraft_altitude_ft = 8000.0
    window._last_aircraft_heading_deg = 30.0
    window._last_sut_sample_received_at = time.time()
    window._update_los_readings()
    return window._link_tick


def names(owner):
    return [a.name for a in window._attachments_by_owner.get(owner, [])]


def esm(owner, **kw):
    base = default_attachment(AttachmentType.RECEIVER, None, None, names(owner))
    return window._attach_copy(-1 if owner is None else owner,
                               replace(base, receiver=replace(base.receiver, role=ROLE_ESM, **kw)))


def jam_lines():
    return [line for line in window._map_panel.map_view._comm_links if line.status == JAM_LINE_STATUS]


fc = platform("FC", 28.60, 77.40, "Fire-control radar")
fc_radar = next(a for a in window._attachments_by_owner[fc] if a.type is AttachmentType.RADAR)
tick(100.0)
pd_before = window._sut_detection_by_marker_id[fc]
rwr_before = window._sut_rwr_by_marker_id[fc]
blips_before = dict(window._rwr_blips_by_attachment_id)
emitter_rwr_before = window._emitter_rwr_by_marker_id.get(fc)
readout = window._attachment_readouts[fc_radar.id]
assert readout.js_db is None and readout.burn_through_km is None and readout.jammed_by == ()
assert jam_lines() == []
print("before:", pd_before, rwr_before, emitter_rwr_before)

# 1. A self-protection jammer on the SUT (Insert Default: 70 dBm ERP, 8-12 GHz) cuts the
# Fire-control radar's Detection %, fills J/S and burn-through, and draws a jam line SUT -> FC.
jammer = window._attach_copy(-1, default_jammer(names(None)))
lt = tick(101.0)
readout = window._attachment_readouts[fc_radar.id]
pd_jammed = window._sut_detection_by_marker_id[fc]
print("jammed:", pd_jammed, readout.js_db, readout.burn_through_km)
assert pd_jammed < pd_before, (pd_jammed, pd_before)
assert readout.jammed_by == (jammer.id,) and readout.js_db is not None and readout.burn_through_km is not None
assert lt.transmitters[jammer.id] == TX_JAMMING
lines = jam_lines()
assert len(lines) == 1 and abs(lines[0].lat2 - 28.60) < 1e-6 and abs(lines[0].lon2 - 77.40) < 1e-6, lines
# Switched off, then removed: Detection % is back exactly.
window._attachments_by_owner[None] = [replace(a, enabled=False) if a.id == jammer.id else a
                                      for a in window._attachments_by_owner[None]]
tick(102.0)
assert window._sut_detection_by_marker_id[fc] == pd_before and jam_lines() == []
window._remove_attachment(jammer.id)
tick(103.0)
assert window._sut_detection_by_marker_id[fc] == pd_before
assert window._attachment_readouts[fc_radar.id].js_db is None

# 2. An ESM receiver on the SUT replaces its RWR: a deaf one (0 dBm sensitivity) hears
# nothing, so SUT RWR reads No and the blip goes; a default one hears the radar; removed,
# the RWR model is back exactly.
deaf = esm(None, sensitivity_dbm=0.0)
lt = tick(104.0)
assert window._sut_rwr_by_marker_id[fc] is False and fc_radar.id not in window._rwr_blips_by_attachment_id
assert lt.esm[deaf.id] == []
window._remove_attachment(deaf.id)
listener = esm(None)
lt = tick(105.0)
hits = lt.esm[listener.id]
assert [h.attachment_id for h in hits] == [fc_radar.id] and hits[0].label.endswith(f"/ {fc_radar.name}"), hits
assert window._sut_rwr_by_marker_id[fc] is True and fc_radar.id in window._rwr_blips_by_attachment_id
window._remove_attachment(listener.id)
tick(106.0)
assert window._sut_rwr_by_marker_id[fc] == rwr_before
assert window._rwr_blips_by_attachment_id.keys() == blips_before.keys()

# 3. An ESM receiver on the platform drives its Emitter RWR (the SUT's default Radar 1).
assert any(a.type is AttachmentType.RADAR for a in window._attachments_by_owner[None])
fc_esm = esm(fc, sensitivity_dbm=0.0)
tick(107.0)
assert window._emitter_rwr_by_marker_id[fc] is False
window._remove_attachment(fc_esm.id)
fc_esm = esm(fc, sensitivity_dbm=-130.0)
tick(108.0)
assert window._emitter_rwr_by_marker_id[fc] is True
window._remove_attachment(fc_esm.id)
tick(109.0)
assert window._emitter_rwr_by_marker_id.get(fc) == emitter_rwr_before

# 4. A stand-off jammer on another platform jams a comm receiver: Down: jammed and a jam line.
f1, f2, fj = platform("F1", 28.60, 77.50), platform("F2", 28.60, 77.60), platform("FJ", 28.60, 77.70)
tx = window._attach_copy(f1, default_attachment(AttachmentType.TRANSMITTER, None, None, []))
rx = window._attach_copy(f2, default_attachment(AttachmentType.RECEIVER, None, None, []))
clear = tick(110.0).results[rx.id]
comm_jammer = window._attach_copy(fj, replace(default_jammer([]), transmitter=replace(
    default_jammer([]).transmitter, frequency_mhz=tx.transmitter.frequency_mhz, jammer_bandwidth_mhz=10.0)))
jammed = tick(111.0).results[rx.id]
print("comm:", clear.margin_db, jammed.margin_db, jammed.status, jammed.reason)
assert jammed.hops[-1].jammed_by == (comm_jammer.id,) and jammed.margin_db < clear.margin_db
assert any(abs(line.lon1 - 77.70) < 1e-6 and abs(line.lon2 - 77.60) < 1e-6 for line in jam_lines()), jam_lines()
window._remove_attachment(comm_jammer.id)
assert tick(112.0).results[rx.id].margin_db == clear.margin_db

# 5. Tick time: 20 transmitters x 20 receivers + 5 jammers on 45 platforms adds less than 50 ms.
for i in range(45):
    lat, lon = 28.50 + (i % 9) * 0.03, 77.20 + (i // 9) * 0.06
    mid = platform(f"P{i}", lat, lon)
    if i < 20:
        window._attach_copy(mid, default_attachment(AttachmentType.TRANSMITTER, None, None, []))
    elif i < 40:
        window._attach_copy(mid, default_attachment(AttachmentType.RECEIVER, None, None, []))
    else:
        window._attach_copy(mid, default_jammer([]))
tick(113.0)   # warm the Az-El mask cache
t0 = time.perf_counter()
tick(114.0)
with_comms = time.perf_counter() - t0
saved = window._attachments_by_owner
window._attachments_by_owner = {k: [a for a in v if a.type not in (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)]
                                for k, v in saved.items()}
t0 = time.perf_counter()
tick(115.0)
without_comms = time.perf_counter() - t0
window._attachments_by_owner = saved
print(f"tick with comms+jammers {with_comms * 1000:.1f} ms, without {without_comms * 1000:.1f} ms")
assert with_comms - without_comms < 0.05
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_tick_jamming_c3b6.py`
Expected: `ImportError: cannot import name 'JAM_LINE_STATUS' from 'fgcore.gui.widgets.map_view'`.

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task6.patch`):

```diff
diff --git a/fgcore/gui/main_window.py b/fgcore/gui/main_window.py
index bc353ee4..2b8db3b9 100644
--- a/fgcore/gui/main_window.py
+++ b/fgcore/gui/main_window.py
@@ -81,7 +81,7 @@ from fgcore.gui.icons import icon
 from fgcore.gui.widgets.logging_panel import LoggingPanel
 from fgcore.gui.widgets.new_scenario_dialog import NewScenarioDialog
 from fgcore.gui.widgets.map_panel import MapPanel
-from fgcore.gui.widgets.map_view import INDIA_BOUNDS, CommLinkLine, CoverageWedge
+from fgcore.gui.widgets.map_view import JAM_LINE_STATUS, INDIA_BOUNDS, CommLinkLine, CoverageWedge
 from fgcore.gui.widgets.manage_sessions_dialog import ManageSessionsDialog
 from fgcore.gui.widgets.navigation_panel import NavigationPanel
 from fgcore.gui.widgets.object_browser_panel import (
@@ -129,14 +129,15 @@ from fgcore.attachments.model import (
     MODEL_SECTOR, ROLE_COMM, antenna_sector, antenna_settings_holder, comm_antenna, legacy_attachments, next_attachment_name,
     resolve_antenna, target_marker_id,
 )
-from fgcore.comms.links import LinkTick, evaluate_links, owner_key, owner_ref
+from fgcore.comms.esm import esm_owners, evaluate_esm
+from fgcore.comms.links import LinkTick, evaluate_links, jammer_sources, owner_key, owner_ref
 from fgcore.comms.report import link_budget_text
 from fgcore.gui.widgets.link_budget_window import LinkBudgetWindow
 from fgcore.antennas.scan import SweepTracker
 from fgcore.attachments import library as attachment_library
 from fgcore.los.attachment_detection import (
     REASON_INVALID, REASON_NO_SIGNATURE, AttachmentReadout, AttachmentResult, EndState, beam_direction, combine_platform, fov_wedge,
-    is_scanning, radar_result, rwr_result, scan_coverage, sensor_detects, target_az_el_range,
+    is_scanning, radar_eirp_toward_dbm, radar_result, rwr_result, scan_coverage, sensor_detects, target_az_el_range,
 )
 from fgcore.los.chains import ChainEvent, ChainTracker
 from fgcore.los.coverage import CoverageTracker
@@ -4037,6 +4038,27 @@ class MainWindow(QMainWindow):
                 state = self._platform_end_state(marker, *pos)
                 platforms[marker.id] = state
                 placed.append((marker, state))
+            # Every owner's end state (None = the SUT) and one line-of-sight
+            # callback, memoised for this tick, shared by the comm links,
+            # the ESM receivers and the jammers (C3 spec 2.2, 4.2).
+            owners: dict[int | None, EndState] = {None: sut, **platforms}
+            line_of_sight = self._owner_line_of_sight(owners, {m.id: m for m, _state in placed}, elevation_grid)
+            # Communication links and ESM receivers (C3 spec 2.10, 4.6)
+            # come first: an owner with an enabled ESM receiver takes its
+            # RWR from it in the loop below (esm_heard: owner -> ids of the
+            # emitters its ESM receivers hear). Any failure is logged once
+            # and clears the links; those owners then use the RWR model.
+            esm_heard: dict = {}
+            try:
+                esm_heard = self._update_comm_links(sut, platforms, owners, line_of_sight, now_s)
+            except Exception:
+                if not self._comm_links_failed:
+                    logger.exception("Comm link evaluation failed; links are cleared until it works again")
+                self._clear_comm_links()
+                self._comm_links_failed = True
+            # (jammer owner, victim owner) for every radar a jammer jams
+            # (J/N > 0 dB), drawn on the map with the comm jam lines.
+            radar_jam_pairs: set = set()
             readouts: dict[int, AttachmentReadout] = {}
             blips: dict[int, RadarBlip] = {}
             for marker, platform in placed:
@@ -4062,6 +4084,11 @@ class MainWindow(QMainWindow):
                 # old per-marker detection did; rcs_toward would otherwise
                 # use the mean RCS for a target with no heading.
                 sut_as_target = sut if sut.heading_deg is not None else replace(sut, heading_deg=bearing_sut_to_platform)
+                # The jammers this platform's radars hear while looking at
+                # the SUT (C3 spec 4.2): a jammer on the SUT is
+                # self-protection, any other stand-off.
+                platform_jammers = jammer_sources(owners, self._attachments_by_owner, line_of_sight, now_s,
+                                                  marker.id, None)
                 # Directions 1 and 2: each platform attachment detects the
                 # SUT; the SUT's RWR hears each radiating platform radar.
                 # Each call goes through _evaluate_attachment, so one
@@ -4080,15 +4107,24 @@ class MainWindow(QMainWindow):
                             result = self._evaluate_attachment(
                                 attachment,
                                 lambda: radar_result(attachment, antenna, platform, sut_as_target, "sut", sut_rcs,
-                                                     reading, now_s, track, self._sweep_tracker),
+                                                     reading, now_s, track, self._sweep_tracker, platform_jammers),
                                 _INVALID_ATTACHMENT_RESULT,
                             )
-                        heard = self._evaluate_attachment(
-                            attachment,
-                            lambda: rwr_result(sut, platform, attachment, antenna, elevation_grid, now_s, track,
-                                               self._sweep_tracker, "sut"),
-                            False,
-                        )
+                        radar_jam_pairs.update((source.owner, marker.id) for source in platform_jammers
+                                               if source.attachment_id in result.jammed_by)
+                        # An ESM receiver on the SUT replaces its RWR model
+                        # (C3 spec 4.6): heard when any of them hears this
+                        # radar. It already read this radar's sweep memory
+                        # under the same key, so rwr_result isn't called too.
+                        if None in esm_heard:
+                            heard = attachment.id in esm_heard[None]
+                        else:
+                            heard = self._evaluate_attachment(
+                                attachment,
+                                lambda: rwr_result(sut, platform, attachment, antenna, elevation_grid, now_s, track,
+                                                   self._sweep_tracker, "sut"),
+                                False,
+                            )
                         if heard:
                             # True SUT-to-platform bearing, computed
                             # independently of reading.azimuth_deg (see
@@ -4113,6 +4149,7 @@ class MainWindow(QMainWindow):
                     readouts[attachment.id] = AttachmentReadout(
                         result.pd, result.signal_dbm, heard, result.detected, result.reason,
                         result.gain_rel_db, result.main_lobe, result.painted_age_s,
+                        result.js_db, result.burn_through_km, result.jammed_by,
                     )
                 combined = combine_platform(attachments, readouts)
                 for target_dict, value in (
@@ -4132,8 +4169,13 @@ class MainWindow(QMainWindow):
                 # the SUT radar's intercept range); its sector is its first
                 # radar's facing/sector (where the old platform-level
                 # facing migrated to); no radar = all-round. An aircraft
-                # uses the antenna-array model with its own heading.
-                if sut_radars:
+                # uses the antenna-array model with its own heading. A
+                # platform with an enabled ESM receiver hears a SUT radar
+                # when any of its ESM receivers does (C3 spec 4.6).
+                if sut_radars and marker.id in esm_heard:
+                    self._emitter_rwr_by_marker_id[marker.id] = any(
+                        radar.id in esm_heard[marker.id] for radar in sut_radars)
+                elif sut_radars:
                     first_radar = next((a for a in attachments if a.type is AttachmentType.RADAR), None)
                     sector = antenna_sector(self._antenna_for(first_radar)) if first_radar is not None else None
                     heard_any = False
@@ -4160,6 +4202,10 @@ class MainWindow(QMainWindow):
                     platform_rcs = RCS_PRESETS.get(profile.rcs_preset_id)
                     platform_ir = EOIR_SIGNATURE_PRESETS.get(profile.ir_signature_preset_id)
                     detects = False
+                    # The jammers the SUT's radars hear while looking at
+                    # this platform: one on this platform is self-protection.
+                    sut_jammers = jammer_sources(owners, self._attachments_by_owner, line_of_sight, now_s,
+                                                 None, marker.id) if sut_radars else []
                     for attachment in sut_attachments:
                         if attachment.type is AttachmentType.RADAR:
                             if platform_rcs is not None:
@@ -4167,13 +4213,16 @@ class MainWindow(QMainWindow):
                                 sut_track = self._track_az_el(sut_antenna, sut, sut, platforms)
                                 # Evaluated even when an earlier attachment already
                                 # detected, so its sweep memory is kept.
-                                radar_detected = self._evaluate_attachment(
+                                sut_result = self._evaluate_attachment(
                                     attachment,
                                     lambda: radar_result(attachment, sut_antenna, sut, platform, marker.id,
-                                                         platform_rcs, reading, now_s, sut_track, self._sweep_tracker),
+                                                         platform_rcs, reading, now_s, sut_track, self._sweep_tracker,
+                                                         sut_jammers),
                                     _INVALID_ATTACHMENT_RESULT,
-                                ).detected
-                                detects = detects or radar_detected
+                                )
+                                radar_jam_pairs.update((source.owner, None) for source in sut_jammers
+                                                       if source.attachment_id in sut_result.jammed_by)
+                                detects = detects or sut_result.detected
                         elif attachment.type is AttachmentType.SENSOR:
                             detects = detects or self._evaluate_attachment(
                                 attachment,
@@ -4196,17 +4245,7 @@ class MainWindow(QMainWindow):
             self._attachment_readouts = readouts
             self._rwr_blips_by_attachment_id = blips
             self._sweep_tracker.prune_untouched()
-            # Communication links (C3 spec 2.10), after radars and sensors,
-            # over the same end states.
-            # Any failure in the comm links is logged once and clears them;
-            # the rest of the tick (Coverage FoM, chains, timeline) goes on.
-            try:
-                self._update_comm_links(sut, placed, elevation_grid, now_s)
-            except Exception:
-                if not self._comm_links_failed:
-                    logger.exception("Comm link evaluation failed; links are cleared until it works again")
-                self._clear_comm_links()
-                self._comm_links_failed = True
+            self._push_comm_lines(owners, radar_jam_pairs)
 
             # Coverage Figures of Merit: "covered" if ANY emitter marker
             # currently reads as detected by ANY of the four mechanisms
@@ -4271,51 +4310,98 @@ class MainWindow(QMainWindow):
             self._refresh_chain_readout()
             self._update_pattern_markers()
 
-    def _update_comm_links(
-        self, sut: EndState, placed: list[tuple[MapMarker, EndState]], elevation_grid, now_s: float,
-    ) -> None:
-        """Every communication link this tick (fgcore.comms.links.
-        evaluate_links) over the SUT (owner None) and every placed
-        platform, kept in self._link_tick, drawn on the map and announced
-        with comm_links_updated. Line of sight between two owners: when
-        either is a ground or sea platform, its cached Az-El mask reading
-        toward the other end, as the radar path uses; between the SUT and
-        an aircraft, or two aircraft, the straight-line terrain check. A
-        receiver whose values the maths can't take is logged once (it
-        reads Down: invalid values)."""
-        owners: dict[int | None, EndState] = {None: sut}
-        markers: dict[int, MapMarker] = {}
-        for marker, state in placed:
-            owners[marker.id] = state
-            markers[marker.id] = marker
+    def _owner_line_of_sight(self, owners: dict, markers: dict, elevation_grid):
+        """A line_of_sight(owner_a, owner_b) -> bool callback over this
+        tick's owners (None = the SUT), memoised per unordered pair: when
+        either end is a ground or sea platform, its cached Az-El mask
+        reading toward the other end, as the radar path uses; between the
+        SUT and an aircraft, or two aircraft, the straight-line terrain
+        check. markers: platform marker id -> MapMarker."""
+        memo: dict = {}
 
         def line_of_sight(owner_a, owner_b) -> bool:
-            for observer, other in ((owner_a, owner_b), (owner_b, owner_a)):
-                marker = markers.get(observer)
-                if marker is not None and marker.kind is not MarkerKind.EMITTER_AIRBORNE:
-                    end = owners[other]
-                    mask = self._get_az_el_mask(marker, elevation_grid)
-                    return check_access_from_mask(mask, end.lat, end.lon, end.height_m).visible
-            a, b = owners[owner_a], owners[owner_b]
-            return check_access_straight_line(
-                a.lat, a.lon, a.height_m, b.lat, b.lon, b.height_m, elevation_grid,
-            ).visible
-
+            key = frozenset((owner_a, owner_b))
+            if key not in memo:
+                memo[key] = self._owners_visible(owners, markers, elevation_grid, owner_a, owner_b)
+            return memo[key]
+
+        return line_of_sight
+
+    def _owners_visible(self, owners: dict, markers: dict, elevation_grid, owner_a, owner_b) -> bool:
+        """Terrain line of sight between two owners (_owner_line_of_sight)."""
+        for observer, other in ((owner_a, owner_b), (owner_b, owner_a)):
+            marker = markers.get(observer)
+            if marker is not None and marker.kind is not MarkerKind.EMITTER_AIRBORNE:
+                end = owners[other]
+                mask = self._get_az_el_mask(marker, elevation_grid)
+                return check_access_from_mask(mask, end.lat, end.lon, end.height_m).visible
+        a, b = owners[owner_a], owners[owner_b]
+        return check_access_straight_line(
+            a.lat, a.lon, a.height_m, b.lat, b.lon, b.height_m, elevation_grid,
+        ).visible
+
+    def _update_comm_links(self, sut: EndState, platforms: dict, owners: dict, line_of_sight,
+                           now_s: float) -> dict:
+        """Every communication link this tick (fgcore.comms.links.
+        evaluate_links) and every ESM receiver's hits (fgcore.comms.esm.
+        evaluate_esm, kept in the tick's esm field) over the SUT (owner
+        None) and every placed platform, kept in self._link_tick; the map
+        lines follow after the radars (_push_comm_lines). A radar's EIRP
+        toward an ESM receiver's owner is radar_eirp_toward_dbm with the
+        radar's antenna, tracking direction and sweep memory (the RWR's
+        key: "sut" for the SUT, else the marker id); a radar whose values
+        the maths can't take is skipped (_evaluate_attachment). A receiver
+        whose values the maths can't take is logged once (it reads Down:
+        invalid values). Returns each owner with an enabled ESM receiver
+        mapped to the ids of the emitters its ESM receivers hear."""
         tick = evaluate_links(owners, self._attachments_by_owner, line_of_sight, now_s)
         for receiver_id in tick.invalid_ids - self._logged_invalid_link_ids:
             self._logged_invalid_link_ids.add(receiver_id)
             receiver = self._attachment_by_id(receiver_id)
             logger.warning("Comm link skipped for receiver %s: invalid values",
                            self._comm_attachment_label(receiver) if receiver is not None else f"id {receiver_id}")
+
+        def radar_eirp(radar: Attachment, radar_owner, esm_owner):
+            antenna = self._antenna_for(radar)
+            radar_state = owners[radar_owner]
+            track = self._track_az_el(antenna, radar_state, sut, platforms)
+            return self._evaluate_attachment(
+                radar,
+                lambda: radar_eirp_toward_dbm(owners[esm_owner], radar_state, radar, antenna, now_s, track,
+                                              self._sweep_tracker, "sut" if esm_owner is None else esm_owner),
+                None,
+            )
+
+        tick.esm = evaluate_esm(owners, self._attachments_by_owner, line_of_sight, now_s, tick, radar_eirp,
+                                lambda a: f"{self._owner_label(a.owner_marker_id)} / {a.name}")
         self._log_dangling_comm_references()
         self._comm_links_failed = False
         self._link_tick = tick
-        self._map_panel.map_view.set_comm_links([
+        heard: dict = {owner: set() for owner in esm_owners(self._attachments_by_owner) if owner in owners}
+        for owner, attachments in self._attachments_by_owner.items():
+            for attachment in attachments:
+                for hit in tick.esm.get(attachment.id, ()):
+                    heard[owner].add(hit.attachment_id)
+        return heard
+
+    def _push_comm_lines(self, owners: dict, radar_jam_pairs: set) -> None:
+        """Draws this tick's comm link lines (when the links evaluated)
+        and one dotted purple jamming line per (jammer owner, victim
+        owner) pair - the comm receivers' jam lines and radar_jam_pairs -
+        then announces comm_links_updated when the links evaluated."""
+        tick = self._link_tick
+        lines = [] if tick is None else [
             CommLinkLine(owners[line.from_owner].lat, owners[line.from_owner].lon,
                          owners[line.to_owner].lat, owners[line.to_owner].lon, line.status, line.blocked)
             for line in tick.lines
-        ])
-        self.comm_links_updated.emit()
+        ]
+        pairs = dict.fromkeys([*(((line.from_owner, line.to_owner) for line in tick.jam_lines) if tick else ()),
+                               *sorted(radar_jam_pairs, key=repr)])
+        lines.extend(CommLinkLine(owners[a].lat, owners[a].lon, owners[b].lat, owners[b].lon, JAM_LINE_STATUS, False)
+                     for a, b in pairs)
+        self._map_panel.map_view.set_comm_links(lines)
+        if tick is not None:
+            self.comm_links_updated.emit()
 
     def _comm_attachment_label(self, attachment: Attachment) -> str:
         """"<name> on <owner>" for a log line."""
@@ -4324,25 +4410,27 @@ class MainWindow(QMainWindow):
     def _log_dangling_comm_references(self) -> None:
         """Logs, once each (until the next _clear_comm_links), every comm
         reference that names something that no longer exists, with the
-        attachment's name and owner: a receiver's link_from (no such owner
-        or transmitter), a transmitter's relay_of (no such receiver on its
-        owner) and a transmitter's or receiver's antenna_link (no such
-        Antenna on its owner). The links themselves still evaluate and
+        attachment's name and owner: a comm receiver's link_from (no such
+        owner or transmitter), a comm transmitter's relay_of (no such
+        receiver on its owner) and any transmitter's or receiver's
+        antenna_link, jammers and ESM receivers included (no such Antenna
+        on its owner). The links themselves still evaluate and
         show it (spec 1.4): "no transmitter", "relay input missing" or an
         isotropic antenna."""
         for owner, attachments in self._attachments_by_owner.items():
             names = {(a.type, a.name) for a in attachments}
             for attachment in attachments:
                 settings = attachment.transmitter or attachment.receiver
-                if settings is None or settings.role != ROLE_COMM:
+                if settings is None:
                     continue
                 problems = []
                 if settings.antenna_link is not None and (AttachmentType.ANTENNA, settings.antenna_link) not in names:
                     problems.append(("antenna_link", f"antenna {settings.antenna_link!r}"))
-                if attachment.type is AttachmentType.TRANSMITTER:
+                if attachment.type is AttachmentType.TRANSMITTER and settings.role == ROLE_COMM:
                     if settings.relay_of is not None and (AttachmentType.RECEIVER, settings.relay_of) not in names:
                         problems.append(("relay_of", f"relay input {settings.relay_of!r}"))
-                elif settings.link_from is not None:
+                elif attachment.type is AttachmentType.RECEIVER and settings.role == ROLE_COMM \
+                        and settings.link_from is not None:
                     try:
                         source = self._attachments_by_owner.get(owner_key(settings.link_from["owner"]), [])
                     except ValueError:
diff --git a/fgcore/gui/widgets/map_view.py b/fgcore/gui/widgets/map_view.py
index 083b491a..c433d88b 100644
--- a/fgcore/gui/widgets/map_view.py
+++ b/fgcore/gui/widgets/map_view.py
@@ -61,6 +61,10 @@ class CoverageWedge:
 # Comm link line colours by status (C3 spec 3.4): green Up, amber
 # Marginal, red Down; alpha as the sweep line.
 _COMM_LINK_RGB = {STATUS_UP: (90, 230, 130), STATUS_MARGINAL: (255, 200, 60), STATUS_DOWN: (255, 90, 90)}
+# A CommLinkLine with this status is a jamming line (C3 spec 4.7): from a
+# jammer's owner to an owner it jams, drawn 1 pixel wide, dotted, purple.
+JAM_LINE_STATUS = "jamming"
+_JAM_LINE_RGB = (190, 110, 255)
 
 
 @dataclass(frozen=True)
@@ -68,7 +72,8 @@ class CommLinkLine:
     """One communication-link hop for the 2D map: a line from the
     transmitter's owner (lat1, lon1) to the receiver's owner (lat2,
     lon2), coloured by the receiver's status ("Up", "Marginal", "Down")
-    and dashed when terrain blocks the hop."""
+    and dashed when terrain blocks the hop. status JAM_LINE_STATUS makes
+    it a jamming line instead: jammer's owner (1) to victim owner (2)."""
     lat1: float
     lon1: float
     lat2: float
@@ -879,8 +884,15 @@ class MapView(QWidget):
     def _paint_comm_links(self, painter: QPainter) -> None:
         """Each link hop as a 2-pixel line between its two ends' map
         positions, in its status colour (an unknown status draws red),
-        dashed when terrain blocks it."""
+        dashed when terrain blocks it. A jamming line is 1 pixel, purple
+        and dotted."""
         for line in self._comm_links:
+            if line.status == JAM_LINE_STATUS:
+                pen = QPen(QColor(*_JAM_LINE_RGB, _SWEEP_LINE_ALPHA), 1)
+                pen.setStyle(Qt.DotLine)
+                painter.setPen(pen)
+                painter.drawLine(self._to_pixel(line.lat1, line.lon1), self._to_pixel(line.lat2, line.lon2))
+                continue
             rgb = _COMM_LINK_RGB.get(line.status, _COMM_LINK_RGB[STATUS_DOWN])
             pen = QPen(QColor(*rgb, _SWEEP_LINE_ALPHA), 2)
             if line.blocked:
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task6.patch"
git diff
```

Read the whole diff against plan rulings 2, 3, 8, 10 and 14. Check these points in particular:
- the comm links and ESM are evaluated before the radar loop;
- the map lines are pushed after it;
- an owner with an enabled ESM receiver takes its SUT RWR / Emitter RWR from the radars its ESM receivers hear;
- with no jammer and no ESM receiver, the radar loop gets empty jammer lists.

- [ ] **Step 4: Run the tests**

```bash
python verify_tick_jamming_c3b6.py
for s in verify_comm_tick_c3t5.py verify_tick_antennas_c2t6.py verify_los_attachments_c1t4.py verify_antenna_links_c2t7.py; do cp "$SCRATCH/$s" . && python "$s" 2>&1 | tail -1; rm -f "$s"; done
python tests/check_comms_links.py
```

Expected: `ALL_CHECKS_PASSED` five times, then `COMMS_LINKS_OK`. `verify_tick_jamming_c3b6.py` also prints the tick time with five jammers; it must stay under 50 ms.

Then run the regression check from Task 1 Step 1. Expected: `REGRESSION_OK`.

- [ ] **Step 5: Commit**

```bash
rm verify_tick_jamming_c3b6.py
git add fgcore/gui/main_window.py fgcore/gui/widgets/map_view.py
git commit -m "feat(jamming): jammers and ESM receivers in the LOS tick, jam lines on the map

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: J/S and Burn-through columns, jammer and ESM rows

Spec 4.7 (results table) and plan rulings 7 and 11.

**Files:**
- Modify: `fgcore/gui/widgets/emitters_panel.py`

**Interfaces:**
- Consumes: `AttachmentReadout.js_db / burn_through_km` (Task 3); `TX_JAMMING`, `LinkTick.esm` (Tasks 4 and 6); `EsmHit` (Task 5); `ROLE_ESM` (Task 2).
- Produces:
  - two columns appended at the end of the results table: `"J/S (dB)"` and `"Burn-through (km)"`, each with a tooltip;
  - a jammer row reads `jamming` in the Link column;
  - an ESM row reads `hears N`, with a tooltip listing the hits loudest first;
  - double-clicking an ESM row opens its Properties, not the Link Budget window.

- [ ] **Step 1: Write the failing test**

Save as `verify_results_c3b7.py` in the worktree root (also at `$SCRATCH/c3bdraft/verify_results_c3b7.py`):

```python
"""C3b Task 7: J/S and Burn-through columns, jammer and ESM rows, ESM double-click."""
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

import fgcore.gui.widgets.emitters_panel as ep
from fgcore.attachments.model import ROLE_ESM, AttachmentType, default_attachment, default_jammer
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

cols = ep._TABLE_COLUMNS
assert cols[-2:] == ("J/S (dB)", "Burn-through (km)") and cols[-6:-2] == ("Eb/N0 (dB)", "BER", "Margin (dB)", "Link")
for name in cols[-2:]:
    assert name in ep._TABLE_COLUMN_TOOLTIPS, name
JS, BURN, LINK = cols.index("J/S (dB)"), cols.index("Burn-through (km)"), cols.index("Link")

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3b", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
window._sim_elapsed_clock.now = lambda: 100.0
panel = window._emitters_panel


def refresh():
    window._last_aircraft_position = (28.60, 77.20)
    window._last_aircraft_altitude_ft = 8000.0
    window._last_aircraft_heading_deg = 30.0
    window._last_sut_sample_received_at = time.time()
    window._update_los_readings()
    window._refresh_emitters_panel(28.60, 77.20, 30.0)


def child_row(owner_item, attachment_id):
    return next(owner_item.child(i) for i in range(owner_item.childCount())
                if owner_item.child(i).data(0, ep._ROLE_ATTACHMENT_ID) == attachment_id)


def names(owner):
    return [a.name for a in window._attachments_by_owner.get(owner, [])]


fc = window._on_emitter_added(28.60, 77.40, MarkerKind.EMITTER_STATIC, "FC", 50.0, 10.0, "Fire-control radar", None,
                              None, None, None, altitude_ft=0.0)
radar = next(a for a in window._attachments_by_owner[fc] if a.type is AttachmentType.RADAR)
refresh()
# No jammer: J/S and Burn-through read "--" on the radar row.
radar_row = child_row(panel.platform_item(fc), radar.id)
assert radar_row.text(JS) == "--" and radar_row.text(BURN) == "--"

# A jammer on the SUT: the radar row shows J/S and burn-through; the SUT row
# lists the jammer with Link "jamming" and "--" in the jamming columns.
jammer = window._attach_copy(-1, default_jammer(names(None)))
refresh()
readout = window._attachment_readouts[radar.id]
radar_row = child_row(panel.platform_item(fc), radar.id)
assert radar_row.text(JS) == f"{readout.js_db:.1f}" and radar_row.text(BURN) == f"{readout.burn_through_km:.1f}"
sut_item = panel._tree.topLevelItem(0)
assert sut_item.data(0, ep._ROLE_MARKER_ID) == ep._SUT_ROW_ID
jammer_row = child_row(sut_item, jammer.id)
assert jammer_row.text(LINK) == "jamming" and jammer_row.text(JS) == "--" and jammer_row.text(BURN) == "--"

# An ESM receiver on the SUT: Link "hears 1" (the Fire-control radar; the
# jammer is on its own owner), tooltip "FC / <radar> (P_r dBm)".
base = default_attachment(AttachmentType.RECEIVER, None, None, names(None))
listener = window._attach_copy(-1, replace(base, receiver=replace(base.receiver, role=ROLE_ESM)))
refresh()
hit = window._link_tick.esm[listener.id][0]
esm_row = child_row(panel._tree.topLevelItem(0), listener.id)
assert esm_row.text(LINK) == "hears 1", esm_row.text(LINK)
assert esm_row.toolTip(LINK) == f"{hit.label} ({hit.power_dbm:.1f} dBm)" and "FC" in hit.label, esm_row.toolTip(LINK)
assert esm_row.text(cols.index("Eb/N0 (dB)")) == "--" and esm_row.text(JS) == "--"

# Double-click: an ESM row opens Properties, not a Link Budget; a comm receiver still a Link Budget.
budget, props = [], []
panel.link_budget_requested.connect(budget.append)
panel.attachment_properties_requested.connect(props.append)
panel._on_item_double_clicked(esm_row, 0)
comm_rx = window._attach_copy(-1, default_attachment(AttachmentType.RECEIVER, None, None, names(None)))
refresh()
panel._on_item_double_clicked(child_row(panel._tree.topLevelItem(0), comm_rx.id), 0)
assert props == [listener.id] and budget == [comm_rx.id], (props, budget)
assert not panel._is_receiver(listener.id) and panel._is_receiver(comm_rx.id)
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_results_c3b7.py`
Expected: `AssertionError` (there is no `"J/S (dB)"` column yet).

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task7.patch`):

```diff
diff --git a/fgcore/gui/widgets/emitters_panel.py b/fgcore/gui/widgets/emitters_panel.py
index 5bdb6c68..9f2f0c13 100644
--- a/fgcore/gui/widgets/emitters_panel.py
+++ b/fgcore/gui/widgets/emitters_panel.py
@@ -48,7 +48,7 @@ from PySide6.QtWidgets import (
 )
 
 from fgcore.gui.widgets.export_pdw_dialog import ExportPdwDialog
-from fgcore.attachments.model import Attachment, AttachmentType
+from fgcore.attachments.model import ROLE_ESM, Attachment, AttachmentType
 from fgcore.comms.report import format_ber, status_text
 from fgcore.los.attachment_detection import REASON_NOT_PAINTED
 from fgcore.gui.widgets.table_utils import set_cell, set_tree_cell
@@ -145,6 +145,11 @@ _TABLE_COLUMNS = (
     "BER",
     "Margin (dB)",
     "Link",
+    # C3b jamming (spec section 4.7), filled on a platform radar's own
+    # child row while a jammer is in its band; "--" otherwise. Appended at
+    # the end for the same fixed-index reason as "Turn Radius (ft)".
+    "J/S (dB)",
+    "Burn-through (km)",
 )
 # Plain-English tooltips for _TABLE_COLUMNS headers that aren't
 # self-explanatory from the label alone - an acronym (AOA, RTT, RWR,
@@ -195,8 +200,15 @@ _TABLE_COLUMN_TOOLTIPS = {
     "BER": "A Receiver's bit error rate for its link, from the modulation, the Eb/N0 and any coding gain.",
     "Margin (dB)": "How far a Receiver's Eb/N0 is above the Eb/N0 its target BER needs. Below the receiver's "
     "\"Marginal below\" value the link reads Marginal; below 0 it is Down.",
-    "Link": "A Receiver: Up, Marginal, or Down with the reason. A Transmitter: transmitting, relaying, no input "
-    "(a relay whose input is down) or off.",
+    "Link": "A Receiver: Up, Marginal, or Down with the reason (\"Down: jammed\" when jamming or interference "
+    "takes away a margin it would otherwise have). A Transmitter: transmitting, relaying, no input (a relay whose "
+    "input is down) or off; a jammer: jamming or off. An ESM receiver: how many emitters it hears (hover for the "
+    "list).",
+    "J/S (dB)": "A radar's jamming-to-signal ratio: the jamming power in its band over the SUT's echo. \"--\" when "
+    "no jammer is in its band.",
+    "Burn-through (km)": "The range from this radar at which the SUT's echo would be strong enough again for a 50% "
+    "Detection % under the current jamming. A jammer on the SUT itself moves with it; any other jammer stays "
+    "where it is. \"--\" when no jammer is in its band.",
 }
 _COL_ID, _COL_KIND, _COL_NAME = 0, 1, 2
 _COL_DETECTION = _TABLE_COLUMNS.index("Detection %")
@@ -212,6 +224,9 @@ _COL_BER = _TABLE_COLUMNS.index("BER")
 _COL_MARGIN = _TABLE_COLUMNS.index("Margin (dB)")
 _COL_LINK = _TABLE_COLUMNS.index("Link")
 _LINK_COLUMNS = (_COL_EBNO, _COL_BER, _COL_MARGIN, _COL_LINK)
+_COL_JS = _TABLE_COLUMNS.index("J/S (dB)")
+_COL_BURN_THROUGH = _TABLE_COLUMNS.index("Burn-through (km)")
+_JAM_COLUMNS = (_COL_JS, _COL_BURN_THROUGH)
 _COMM_TYPES = (AttachmentType.TRANSMITTER, AttachmentType.RECEIVER)
 # The SUT's top-level row (plan ruling 5) keeps this as its marker-id data;
 # marker ids start at 1, so it never collides (the Object Browser uses the
@@ -1251,15 +1266,23 @@ class EmittersPanel(QWidget):
         don't apply to the type stay empty. "--" = not computed yet (no
         SUT telemetry). Every cell's tooltip is the readout's reason, such
         as "out of sector". The four link columns read "--" here; a Transmitter or
-        Receiver row is filled by _fill_comm_item from link_tick instead."""
+        Receiver row is filled by _fill_comm_item from link_tick instead.
+        A radar also fills J/S (dB) and Burn-through (km) while a jammer is
+        in its band; "--" on every other row and when none is."""
         set_tree_cell(child, _COL_KIND, attachment.type.display_name)
         set_tree_cell(child, _COL_NAME, attachment.name if attachment.enabled else f"{attachment.name} (off)")
         if attachment.type in _COMM_TYPES:
             EmittersPanel._fill_comm_item(child, attachment, link_tick)
             return
-        for col in _LINK_COLUMNS:
+        for col in (*_LINK_COLUMNS, *_JAM_COLUMNS):
             set_tree_cell(child, col, "--")
         if attachment.type is AttachmentType.RADAR:
+            js = readout.js_db if readout else None
+            burn = readout.burn_through_km if readout else None
+            if js is not None:
+                set_tree_cell(child, _COL_JS, f"{js:.1f}")
+            if burn is not None:
+                set_tree_cell(child, _COL_BURN_THROUGH, f"{burn:.1f}")
             set_tree_cell(child, _COL_DETECTION, _percent(readout.pd if readout else None))
             signal = readout.signal_dbm if readout else None
             set_tree_cell(child, _COL_SIGNAL, f"{signal:.1f}" if signal is not None else "--")
@@ -1295,15 +1318,22 @@ class EmittersPanel(QWidget):
         Complex receiver, the received isotropic power (RIP) for a Simple
         one, which the cell's tooltip says - then Eb/N0, BER, Margin and
         Link ("Up", "Marginal", "Down: <reason>"). A Transmitter: Link
-        reads transmitting, relaying, no input or off. Cells without a
+        reads transmitting, relaying, no input or off; a jammer jamming or
+        off. An ESM receiver: Link reads "hears N", with one tooltip line
+        per emitter it hears ("Owner / Name (P_r dBm)", loudest first). Cells without a
         value read "--", every one of them before the first tick, and so do
         the columns that don't apply to a comm row (Detection %, SUT RWR,
         Emitter RWR, EOIR %, SUT detects, Gain to target, Painted)."""
         texts = {col: "--" for col in (_COL_DETECTION, _COL_SIGNAL, _COL_SUT_RWR, _COL_EMITTER_RWR, _COL_EOIR,
-                                       _COL_SUT_DETECTS, _COL_GAIN, _COL_PAINTED, *_LINK_COLUMNS)}
-        signal_tip = ""
+                                       _COL_SUT_DETECTS, _COL_GAIN, _COL_PAINTED, *_LINK_COLUMNS, *_JAM_COLUMNS)}
+        signal_tip = link_tip = ""
         if link_tick is not None and attachment.type is AttachmentType.TRANSMITTER:
             texts[_COL_LINK] = link_tick.transmitters.get(attachment.id, "--")
+        elif link_tick is not None and attachment.receiver.role == ROLE_ESM:
+            hits = link_tick.esm.get(attachment.id)
+            if hits is not None:
+                texts[_COL_LINK] = f"hears {len(hits)}"
+                link_tip = "\n".join(f"{hit.label} ({hit.power_dbm:.1f} dBm)" for hit in hits)
         elif link_tick is not None:
             result = link_tick.results.get(attachment.id)
             texts[_COL_LINK] = status_text(result)
@@ -1319,11 +1349,14 @@ class EmittersPanel(QWidget):
             set_tree_cell(child, col, text)
         if child.toolTip(_COL_SIGNAL) != signal_tip:
             child.setToolTip(_COL_SIGNAL, signal_tip)
+        if child.toolTip(_COL_LINK) != link_tip:
+            child.setToolTip(_COL_LINK, link_tip)
 
     def _is_receiver(self, attachment_id: int | None) -> bool:
-        """True when attachment_id is a Receiver on any owner (from the
-        attachments the last refresh was given)."""
-        return any(a.id == attachment_id and a.type is AttachmentType.RECEIVER
+        """True when attachment_id is a comm Receiver on any owner (from
+        the attachments the last refresh was given). An ESM receiver has
+        no link budget, so it isn't one."""
+        return any(a.id == attachment_id and a.type is AttachmentType.RECEIVER and a.receiver.role != ROLE_ESM
                    for attachments in self._attachments_by_owner.values() for a in attachments)
 
     def platform_item(self, marker_id: int) -> QTreeWidgetItem | None:
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task7.patch"
git diff
```

Read the whole diff against spec 4.7.

- [ ] **Step 4: Run the tests**

`update_c3a_tests.py` (Task 2 Step 4) has already moved the end-relative column indexes in the three older results scripts. Run it again only if they are not updated: it is idempotent.

```bash
python verify_results_c3b7.py
for s in verify_comm_results_c3t6.py verify_results_tree_c1t6.py verify_results_gain_c2t11.py; do cp "$SCRATCH/$s" . && python "$s" 2>&1 | tail -1; rm -f "$s"; done
```

Expected: `ALL_CHECKS_PASSED` four times.

- [ ] **Step 5: Commit**

```bash
rm verify_results_c3b7.py
git add fgcore/gui/widgets/emitters_panel.py
git commit -m "feat(jamming): J/S and Burn-through columns, jammer and ESM rows in the results table

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Role, technique and ESM fields in the forms and Properties

Spec 4.1, 4.6 and 4.7 (the Basic pages), plus plan rulings 5 and 6.

**Files:**
- Modify: `fgcore/gui/widgets/comm_forms.py`, `fgcore/gui/widgets/properties_window.py`, `fgcore/gui/widgets/attachment_property_pages.py`, `fgcore/gui/main_window.py` (Relay of choices: comm receivers only)

**Interfaces:**
- Consumes: `ROLE_JAMMER`, `ROLE_ESM`, `TECHNIQUE_*`, `TECHNIQUE_BANDWIDTH_MHZ`, the new model fields (Task 2).
- Produces:
  - `TransmitterForm` / `ReceiverForm`: `role_combo`, `role() -> str`; on the transmitter, `technique_combo` and `jammer_bandwidth_spin`; on the receiver, `sensitivity_spin`, `esm_min_spin`, `esm_max_spin` and `gain_spin`. `settings()` carries them all;
  - picking a technique sets its default bandwidth (4000 or 10 MHz). Switching a transmitter to jammer turns Relay of off;
  - `PropertiesWindow.set_page_hidden(path: tuple[str, ...], hidden: bool)` and `is_page_hidden(path) -> bool`;
  - `attachment_property_pages._hide_pages_for_role(window, form, role, paths)`: a jammer hides Signal and Relay; an ESM receiver hides Link and Performance. It follows the Role combo live.

- [ ] **Step 1: Write the failing test**

Save as `verify_jam_forms_c3b8.py` in the worktree root (also at `$SCRATCH/c3bdraft/verify_jam_forms_c3b8.py`):

```python
"""C3b Task 8: jammer and ESM roles on the comm forms, hidden pages, offscreen."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from fgcore.attachments.model import (
    COMM_COMPLEX, ROLE_COMM, ROLE_ESM, ROLE_JAMMER, TECHNIQUE_BARRAGE, TECHNIQUE_SPOT, AntennaSettings, Attachment,
    AttachmentType, MODEL_GAUSSIAN, ReceiverSettings, TransmitterSettings, default_jammer,
)
from fgcore.gui.widgets.attachment_property_pages import (
    build_receiver_properties_window, build_transmitter_properties_window,
)
from fgcore.gui.widgets.comm_forms import ReceiverForm, TransmitterForm

app = QApplication.instance() or QApplication([])
antennas = {"Dish": AntennaSettings(model=MODEL_GAUSSIAN)}
targets = [("SUT", "sut")]


def make_tx():
    return TransmitterForm(False, targets, lambda: list(antennas), antennas.get, lambda: ["Receiver 1"])


def make_rx():
    return ReceiverForm(False, targets, lambda: list(antennas), antennas.get, lambda: [])


# 1. Transmitter: the jammer rows show only for a jammer; a jammer round-trips.
t = make_tx()
t.set_identity("Jammer 1", True)
form = t._basic_form
assert t.role() == ROLE_COMM and not form.isRowVisible(t.technique_combo) and not form.isRowVisible(
    t.jammer_bandwidth_spin)
jam = default_jammer([]).transmitter
t.set_settings(jam)
assert t.settings() == jam, t.settings()
assert form.isRowVisible(t.technique_combo) and form.isRowVisible(t.jammer_bandwidth_spin)
assert t.validation_errors() == {}, t.validation_errors()
# A loaded spot jammer keeps its own bandwidth; a user's technique pick sets that technique's default.
spot = TransmitterSettings(role=ROLE_JAMMER, jammer_technique=TECHNIQUE_SPOT, jammer_bandwidth_mhz=25.0,
                           model=COMM_COMPLEX, power_dbm=60.0)
t.set_settings(spot)
assert t.settings() == spot, t.settings()
changes = []
t.changed.connect(lambda: changes.append(1))
t.technique_combo.setCurrentIndex(t.technique_combo.findData(TECHNIQUE_BARRAGE))
assert t.jammer_bandwidth_spin.value() == 4000.0 and changes
t.technique_combo.setCurrentIndex(t.technique_combo.findData(TECHNIQUE_SPOT))
assert t.jammer_bandwidth_spin.value() == 10.0
# A user's switch to jammer turns a relay off (a jammer can't relay); back to comm keeps it off.
t.set_settings(TransmitterSettings(relay_of="Receiver 1"))
assert t.relay_combo.currentData() == "Receiver 1"
t.role_combo.setCurrentIndex(t.role_combo.findData(ROLE_JAMMER))
assert t.relay_combo.currentData() is None and t.settings().relay_of is None and t.validation_errors() == {}

# 2. Receiver: ESM rows replace G/T and the noise rows; Simple shows the gain, Complex the line loss.
r = make_rx()
r.set_identity("ESM", True)
form = r._basic_form
esm = ReceiverSettings(role=ROLE_ESM, sensitivity_dbm=-80.0, esm_min_mhz=2000.0, esm_max_mhz=12000.0, gain_dbi=3.0)
r.set_settings(esm)
assert r.settings() == esm, r.settings()
assert all(form.isRowVisible(w) for w in (r.sensitivity_spin, r.esm_min_spin, r.esm_max_spin, r.gain_spin))
assert not form.isRowVisible(r.gt_spin) and not form.isRowVisible(r.line_loss_spin)
r.model_combo.setCurrentIndex(r.model_combo.findData(COMM_COMPLEX))
assert not form.isRowVisible(r.gain_spin) and form.isRowVisible(r.line_loss_spin)
assert not form.isRowVisible(r.noise_mode_combo) and not form.isRowVisible(r.noise_figure_spin)
# The frequency range's order error lands under Highest frequency.
r.esm_min_spin.setValue(13000.0)
errors = r.validation_errors()
assert errors == {"esm_max_mhz": "Must be above the lowest frequency."}, errors
r.show_errors(errors)
assert r._error("esm_max_mhz").text() == "Must be above the lowest frequency."
r.set_settings(ReceiverSettings())
assert not form.isRowVisible(r.sensitivity_spin) and form.isRowVisible(r.gt_spin)
assert r.settings() == ReceiverSettings()

# 3. Properties windows hide a jammer's Signal and Relay pages and an ESM receiver's
# Link and Performance pages, following the Role combo.
jammer = Attachment(AttachmentType.TRANSMITTER, "Jammer 1", transmitter=jam, id=1, owner_marker_id=None)
window = build_transmitter_properties_window(
    jammer, "SUT", True, targets, lambda a: None, antenna_choices=lambda: [], resolve_antenna_name=lambda n: None,
    receiver_choices=lambda: [])
assert window.is_page_hidden(("Signal",)) and window.is_page_hidden(("Relay",))
assert not window.is_page_hidden(("Basic",)) and not window.is_page_hidden(("Antenna",))
window.select_page(("Antenna",))
window.attachment_form.role_combo.setCurrentIndex(window.attachment_form.role_combo.findData(ROLE_COMM))
assert not window.is_page_hidden(("Signal",)) and not window.is_page_hidden(("Relay",))
window.select_page(("Relay",))
window.attachment_form.role_combo.setCurrentIndex(window.attachment_form.role_combo.findData(ROLE_JAMMER))
assert window.current_page_path() == ("Basic",), window.current_page_path()   # hidden current page -> first page
listener = Attachment(AttachmentType.RECEIVER, "ESM", receiver=esm, id=2, owner_marker_id=None)
window = build_receiver_properties_window(
    listener, "SUT", True, targets, lambda a: None, antenna_choices=lambda: [], resolve_antenna_name=lambda n: None,
    transmitter_choices=lambda: [])
assert window.is_page_hidden(("Link",)) and window.is_page_hidden(("Performance",))
comm_rx = Attachment(AttachmentType.RECEIVER, "Receiver 1", receiver=ReceiverSettings(), id=3, owner_marker_id=None)
window = build_receiver_properties_window(
    comm_rx, "SUT", True, targets, lambda a: None, antenna_choices=lambda: [], resolve_antenna_name=lambda n: None,
    transmitter_choices=lambda: [])
assert not window.is_page_hidden(("Link",)) and not window.is_page_hidden(("Performance",))
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_jam_forms_c3b8.py`
Expected: `AttributeError: 'TransmitterForm' object has no attribute 'role'`.

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task8.patch`):

```diff
diff --git a/fgcore/gui/main_window.py b/fgcore/gui/main_window.py
index 2b8db3b9..1b55e138 100644
--- a/fgcore/gui/main_window.py
+++ b/fgcore/gui/main_window.py
@@ -5319,7 +5319,8 @@ class MainWindow(QMainWindow):
                 return build_transmitter_properties_window(
                     attachment, self._owner_label(owner), self._owner_is_airborne(owner), targets,
                     self._apply_attachment, self,
-                    receiver_choices=lambda: [a.name for a in on_owner() if a.type is AttachmentType.RECEIVER],
+                    receiver_choices=lambda: [a.name for a in on_owner() if a.type is AttachmentType.RECEIVER
+                                              and a.receiver.role == ROLE_COMM],
                     **comm_args,
                 )
             return build_receiver_properties_window(
diff --git a/fgcore/gui/widgets/attachment_property_pages.py b/fgcore/gui/widgets/attachment_property_pages.py
index 5fd5dda3..77a745a5 100644
--- a/fgcore/gui/widgets/attachment_property_pages.py
+++ b/fgcore/gui/widgets/attachment_property_pages.py
@@ -30,7 +30,7 @@ from typing import Callable
 from PySide6.QtCore import Qt, Signal
 from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget
 
-from fgcore.attachments.model import Attachment, AttachmentType, DETECT_EOIR
+from fgcore.attachments.model import ROLE_ESM, ROLE_JAMMER, Attachment, AttachmentType, DETECT_EOIR
 from fgcore.gui.icons import icon
 from fgcore.gui.widgets.attachment_forms import (
     AntennaForm, PatternPlot, RadarForm, RadarPerformancePanel, SensorForm,
@@ -243,6 +243,17 @@ def build_antenna_properties_window(
     return window
 
 
+def _hide_pages_for_role(window: PropertiesWindow, form, role: str, paths) -> None:
+    """Hides the pages at paths while the form's Role combo shows role,
+    now and whenever the combo changes (loading included)."""
+    def update() -> None:
+        for path in paths:
+            window.set_page_hidden(path, form.role() == role)
+
+    form.role_combo.currentIndexChanged.connect(update)
+    update()
+
+
 def build_transmitter_properties_window(
     attachment: Attachment, owner_label: str, airborne: bool, targets: list[tuple[str, str]],
     on_apply: ApplyAttachment, parent=None, *, antenna_choices, resolve_antenna_name, receiver_choices,
@@ -251,7 +262,8 @@ def build_transmitter_properties_window(
     Transmitting, model, frequency, EIRP or power and line loss), Signal
     (data rate, modulation, coding gain), Antenna (embedded or linked;
     used by the Complex model) and Relay - one TransmitterForm committed
-    by one AttachmentBinding."""
+    by one AttachmentBinding. A jammer's Signal and Relay pages are
+    hidden, following the Role combo as it is loaded or edited."""
     form = TransmitterForm(airborne, targets, antenna_choices, resolve_antenna_name, receiver_choices)
     binding = AttachmentBinding(form, attachment, on_apply)
     window = PropertiesWindow(_title(binding, owner_label), [
@@ -260,6 +272,7 @@ def build_transmitter_properties_window(
         PropertyPage(("Antenna",), form.group("antenna"), binding),
         PropertyPage(("Relay",), form.group("relay"), binding),
     ], parent, title_for=lambda: _title(binding, owner_label))
+    _hide_pages_for_role(window, form, ROLE_JAMMER, (("Signal",), ("Relay",)))
     binding.setParent(window)
     form.setParent(window)
     window.attachment_form = form
@@ -276,7 +289,9 @@ def build_receiver_properties_window(
     bandwidth, target BER, Marginal below), Antenna and a read-only
     Performance page. The Performance page follows the form as it is
     edited; MainWindow also points it at the receiver's latest link
-    result (performance_panel.follow) and refreshes it every tick."""
+    result (performance_panel.follow) and refreshes it every tick. An ESM
+    receiver's Link and Performance pages are hidden, following the Role
+    combo as it is loaded or edited."""
     form = ReceiverForm(airborne, targets, antenna_choices, resolve_antenna_name, transmitter_choices)
     binding = AttachmentBinding(form, attachment, on_apply)
     performance = ReceiverPerformancePanel()
@@ -288,6 +303,7 @@ def build_receiver_properties_window(
         PropertyPage(("Performance",), performance,
                      note="Read-only. Follows the latest tick; before the first tick, this window's current values."),
     ], parent, title_for=lambda: _title(binding, owner_label))
+    _hide_pages_for_role(window, form, ROLE_ESM, (("Link",), ("Performance",)))
     binding.setParent(window)
     form.setParent(window)
     window.attachment_form = form
diff --git a/fgcore/gui/widgets/comm_forms.py b/fgcore/gui/widgets/comm_forms.py
index e5c2a859..051d3f65 100644
--- a/fgcore/gui/widgets/comm_forms.py
+++ b/fgcore/gui/widgets/comm_forms.py
@@ -9,8 +9,12 @@ signal for user edits.
   to one of the owner's Antenna attachments (its summary and plot,
   read-only, plus Open antenna...). The antenna is always evaluated at
   the transmitter's or receiver's own frequency.
-- TransmitterForm: Basic, Signal, Antenna and Relay groups.
-- ReceiverForm: Basic, Link and Antenna groups.
+- TransmitterForm: Basic, Signal, Antenna and Relay groups. Its role is
+  communication or jammer (C3b): a jammer has a technique and a jamming
+  bandwidth, and no Signal or Relay page.
+- ReceiverForm: Basic, Link and Antenna groups. Its role is
+  communication or ESM (C3b): an ESM receiver has a sensitivity, a
+  frequency range and (Simple) a gain, and no Link or Performance page.
 - ReceiverPerformancePanel: the read-only Performance page, filled
   from the receiver's settings and its latest LinkResult.
 
@@ -28,7 +32,8 @@ from PySide6.QtWidgets import (
 
 from fgcore.attachments.model import (
     BANDWIDTH_AUTO, BANDWIDTH_MANUAL, COMM_COMPLEX, COMM_SIMPLE, MODEL_SECTOR, NOISE_NF, NOISE_TSYS,
-    RECEIVER_FIELD_RANGES, RELAY_BENT_PIPE, RELAY_REGENERATIVE, TRANSMITTER_FIELD_RANGES, AntennaSettings,
+    RECEIVER_FIELD_RANGES, RELAY_BENT_PIPE, RELAY_REGENERATIVE, ROLE_COMM, ROLE_ESM, ROLE_JAMMER,
+    TECHNIQUE_BANDWIDTH_MHZ, TECHNIQUE_BARRAGE, TECHNIQUE_SPOT, TRANSMITTER_FIELD_RANGES, AntennaSettings,
     ReceiverSettings, TransmitterSettings, comm_antenna, receiver_field_errors, transmitter_field_errors,
 )
 from fgcore.comms.link_budget import range_at_zero_margin_km, system_temperature_k
@@ -40,6 +45,9 @@ from fgcore.gui.widgets.attachment_forms import (
 from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
 
 _MODELS = ((COMM_SIMPLE, "Simple"), (COMM_COMPLEX, "Complex"))
+_TRANSMITTER_ROLES = ((ROLE_COMM, "Communication"), (ROLE_JAMMER, "Jammer"))
+_RECEIVER_ROLES = ((ROLE_COMM, "Communication"), (ROLE_ESM, "ESM (passive intercept)"))
+_TECHNIQUES = ((TECHNIQUE_BARRAGE, "Barrage (wide band)"), (TECHNIQUE_SPOT, "Spot (narrow band)"))
 _RELAY_MODES = ((RELAY_BENT_PIPE, "Bent pipe (amplify and re-send)"),
                 (RELAY_REGENERATIVE, "Regenerative (demodulate and re-send)"))
 _NOISE_MODES = ((NOISE_NF, "Noise figure"), (NOISE_TSYS, "System temperature"))
@@ -308,6 +316,10 @@ class _CommForm(QObject):
     def name(self) -> str:
         return self.name_edit.text().strip()
 
+    def role(self) -> str:
+        """The role the form shows (role_combo, made by the subclass)."""
+        return self.role_combo.currentData()
+
     def is_enabled(self) -> bool:
         return self.enabled_checkbox.isChecked()
 
@@ -345,7 +357,10 @@ class TransmitterForm(_CommForm):
     bent-pipe relay, which passes its source's signal through), "antenna"
     (CommAntennaEditor.widget) and "relay" (off, or relay of one of the
     owner's receivers - receiver_choices() gives their names - and the
-    relay mode)."""
+    relay mode). Basic also holds the role (communication or jammer) and,
+    for a jammer, the technique and the jamming bandwidth; picking a
+    technique sets the bandwidth to that technique's default, and
+    switching to jammer turns Relay of off (a jammer can't relay)."""
 
     def __init__(self, airborne: bool, targets, antenna_choices, resolve_antenna_name,
                  receiver_choices: Callable[[], list[str]], parent=None):
@@ -353,7 +368,15 @@ class TransmitterForm(_CommForm):
                          antenna_choices, resolve_antenna_name, parent)
         self._receiver_choices = receiver_choices
         r = TRANSMITTER_FIELD_RANGES
-        self.frequency_spin = _spin(r, "frequency_mhz", 3, 1000.0, "Carrier frequency.")
+        self.role_combo = _combo(_TRANSMITTER_ROLES, "Communication: sends a data link to receivers. Jammer: "
+                                                     "radiates noise over a band, drowning radars and receivers "
+                                                     "in it.")
+        self.technique_combo = _combo(_TECHNIQUES, "Barrage spreads the power over a wide band, spot puts it into "
+                                                   "a narrow one. Picking one sets its default bandwidth (barrage "
+                                                   "4000 MHz, spot 10 MHz).")
+        self.jammer_bandwidth_spin = _spin(r, "jammer_bandwidth_mhz", 3, TECHNIQUE_BANDWIDTH_MHZ[TECHNIQUE_BARRAGE],
+                                           "Width of the jamming band, centred on the frequency.")
+        self.frequency_spin = _spin(r, "frequency_mhz", 3, 1000.0, "Carrier frequency (a jammer's band centre).")
         self.eirp_spin = _spin(r, "eirp_dbm", 2, 50.0, "Effective isotropic radiated power, the same in every direction.")
         self.power_spin = _spin(r, "power_dbm", 2, 40.0, "Power at the transmitter's output.")
         self.line_loss_spin = _spin(r, "line_loss_db", 2, 1.0, "Loss in the line between the transmitter and its antenna.")
@@ -373,12 +396,17 @@ class TransmitterForm(_CommForm):
         self._groups = {"identity": self._identity_group()}
         widget, form = form_widget()
         self._basic_form = form
+        form.addRow("Role:", self.role_combo)
+        form.addRow("", self._error("role"))
         form.addRow("Model:", self.model_combo)
         form.addRow("Frequency (MHz):", self.frequency_spin)
         form.addRow("", self._error("frequency_mhz"))
         form.addRow("EIRP (dBm):", self.eirp_spin)
         form.addRow("Power (dBm):", self.power_spin)
         form.addRow("Line loss (dB):", self.line_loss_spin)
+        form.addRow("Technique:", self.technique_combo)
+        form.addRow("Bandwidth (MHz):", self.jammer_bandwidth_spin)
+        form.addRow("", self._error("jammer_bandwidth_mhz"))
         self._groups["basic"] = widget
         widget, form = form_widget()
         form.addRow("Data rate (kbit/s):", self.data_rate_spin)
@@ -392,7 +420,13 @@ class TransmitterForm(_CommForm):
         form.addRow("", self._error("relay_of"))
         form.addRow("Relay mode:", self.relay_mode_combo)
         self._groups["relay"] = widget
+        # Connected before _connect, so the defaults are in place when
+        # changed is emitted.
+        self.role_combo.currentIndexChanged.connect(self._on_role_changed)
+        self.technique_combo.currentIndexChanged.connect(self._on_technique_changed)
         self._connect(
+            self.role_combo.currentIndexChanged, self.technique_combo.currentIndexChanged,
+            self.jammer_bandwidth_spin.valueChanged,
             self.name_edit.textChanged, self.enabled_checkbox.toggled, self.model_combo.currentIndexChanged,
             self.frequency_spin.valueChanged, self.eirp_spin.valueChanged, self.power_spin.valueChanged,
             self.line_loss_spin.valueChanged, self.data_rate_spin.valueChanged,
@@ -401,6 +435,16 @@ class TransmitterForm(_CommForm):
         )
         self.set_settings(TransmitterSettings())
 
+    def _on_role_changed(self, *_args) -> None:
+        """A user switch to jammer turns Relay of off."""
+        if not self._loading and self.role() == ROLE_JAMMER:
+            select_data(self.relay_combo, None)
+
+    def _on_technique_changed(self, *_args) -> None:
+        """A user's technique pick sets that technique's default bandwidth."""
+        if not self._loading:
+            self.jammer_bandwidth_spin.setValue(TECHNIQUE_BANDWIDTH_MHZ[self.technique_combo.currentData()])
+
     def _fill_relay_combo(self, selected: str | None) -> None:
         """"Off" first, then each of the owner's receivers. A stored name
         that is no longer a receiver here is still listed, marked
@@ -426,12 +470,16 @@ class TransmitterForm(_CommForm):
         self._fill_relay_combo(latest.relay_of if current == applied.relay_of else current)
 
     def _update_rows(self) -> None:
-        """Simple shows EIRP; Complex shows power and line loss. A bent-pipe
-        relay greys the Signal group. Pushes the frequency to the antenna."""
+        """Simple shows EIRP; Complex shows power and line loss; a jammer
+        also shows its technique and bandwidth. A bent-pipe relay greys
+        the Signal group. Pushes the frequency to the antenna."""
         is_complex = self.model_combo.currentData() == COMM_COMPLEX
+        jammer = self.role() == ROLE_JAMMER
         self._basic_form.setRowVisible(self.eirp_spin, not is_complex)
         self._basic_form.setRowVisible(self.power_spin, is_complex)
         self._basic_form.setRowVisible(self.line_loss_spin, is_complex)
+        self._basic_form.setRowVisible(self.technique_combo, jammer)
+        self._basic_form.setRowVisible(self.jammer_bandwidth_spin, jammer)
         bent_pipe = self.relay_combo.currentData() is not None and self.relay_mode_combo.currentData() == RELAY_BENT_PIPE
         for widget, tooltip in self._signal_tips.items():
             widget.setEnabled(not bent_pipe)
@@ -448,12 +496,17 @@ class TransmitterForm(_CommForm):
             line_loss_db=self.line_loss_spin.value(), data_rate_kbps=self.data_rate_spin.value(),
             modulation=self.modulation_combo.currentData(), coding_gain_db=self.coding_gain_spin.value(),
             relay_of=self.relay_combo.currentData(), relay_mode=self.relay_mode_combo.currentData(),
-            antenna=antenna, antenna_link=link,
+            antenna=antenna, antenna_link=link, role=self.role(),
+            jammer_technique=self.technique_combo.currentData(),
+            jammer_bandwidth_mhz=self.jammer_bandwidth_spin.value(),
         )
 
     def set_settings(self, settings: TransmitterSettings) -> None:
         self._loading = True
         try:
+            select_data(self.role_combo, settings.role)
+            select_data(self.technique_combo, settings.jammer_technique)
+            self.jammer_bandwidth_spin.setValue(settings.jammer_bandwidth_mhz)
             select_data(self.model_combo, settings.model)
             self.frequency_spin.setValue(settings.frequency_mhz)
             self.eirp_spin.setValue(settings.eirp_dbm)
@@ -482,7 +535,8 @@ class TransmitterForm(_CommForm):
 
     def show_errors(self, errors: dict[str, str]) -> None:
         self._show_field_errors(errors, {"frequency_mhz": self.frequency_spin, "data_rate_kbps": self.data_rate_spin,
-                                         "relay_of": self.relay_combo})
+                                         "relay_of": self.relay_combo, "role": self.role_combo,
+                                         "jammer_bandwidth_mhz": self.jammer_bandwidth_spin})
 
 
 class ReceiverForm(_CommForm):
@@ -492,7 +546,9 @@ class ReceiverForm(_CommForm):
     from, Auto centre frequency, bandwidth, target BER, Marginal below)
     and "antenna". transmitter_choices() gives (label "Owner / Name",
     owner reference, transmitter name) for every comm transmitter on
-    every owner."""
+    every owner. Basic also holds the role (communication or ESM); an ESM
+    receiver shows its sensitivity, frequency range and, Simple, its
+    gain in place of G/T (Complex: its antenna and line loss)."""
 
     def __init__(self, airborne: bool, targets, antenna_choices, resolve_antenna_name,
                  transmitter_choices: Callable[[], list[tuple[str, str, str]]], parent=None):
@@ -500,6 +556,14 @@ class ReceiverForm(_CommForm):
                          antenna_choices, resolve_antenna_name, parent)
         self._transmitter_choices = transmitter_choices
         r = RECEIVER_FIELD_RANGES
+        self.role_combo = _combo(_RECEIVER_ROLES, "Communication: receives a data link. ESM: listens for every "
+                                                  "radar, jammer and transmitter in a frequency range; an owner "
+                                                  "with one takes its RWR from it.")
+        self.sensitivity_spin = _spin(r, "sensitivity_dbm", 1, -65.0, "The weakest signal it hears, at its "
+                                                                     "antenna's output.")
+        self.esm_min_spin = _spin(r, "esm_min_mhz", 1, 500.0, "Lowest frequency it listens on.")
+        self.esm_max_spin = _spin(r, "esm_max_mhz", 1, 18000.0, "Highest frequency it listens on.")
+        self.gain_spin = _spin(r, "gain_dbi", 1, 0.0, "Antenna gain, the same in every direction (Simple model).")
         self.gt_spin = _spin(r, "gt_dbk", 2, -28.0, "Figure of merit: antenna gain over system noise temperature.")
         self.noise_mode_combo = _combo(_NOISE_MODES, "Work the system temperature out from a noise figure, "
                                                      "or type it in.")
@@ -522,6 +586,8 @@ class ReceiverForm(_CommForm):
         self._groups = {"identity": self._identity_group()}
         widget, form = form_widget()
         self._basic_form = form
+        form.addRow("Role:", self.role_combo)
+        form.addRow("", self._error("role"))
         form.addRow("Model:", self.model_combo)
         form.addRow("G/T (dB/K):", self.gt_spin)
         form.addRow("Noise:", self.noise_mode_combo)
@@ -529,6 +595,11 @@ class ReceiverForm(_CommForm):
         form.addRow("Antenna temperature (K):", self.antenna_temp_spin)
         form.addRow("System temperature (K):", self.tsys_spin)
         form.addRow("Line loss (dB):", self.line_loss_spin)
+        form.addRow("Sensitivity (dBm):", self.sensitivity_spin)
+        form.addRow("Lowest frequency (MHz):", self.esm_min_spin)
+        form.addRow("Highest frequency (MHz):", self.esm_max_spin)
+        form.addRow("", self._error("esm_max_mhz"))
+        form.addRow("Gain (dBi):", self.gain_spin)
         self._groups["basic"] = widget
         widget, form = form_widget()
         self._link_form = form
@@ -542,6 +613,8 @@ class ReceiverForm(_CommForm):
         self._groups["link"] = widget
         self._groups["antenna"] = self.antenna_editor.widget
         self._connect(
+            self.role_combo.currentIndexChanged, self.sensitivity_spin.valueChanged, self.esm_min_spin.valueChanged,
+            self.esm_max_spin.valueChanged, self.gain_spin.valueChanged,
             self.name_edit.textChanged, self.enabled_checkbox.toggled, self.model_combo.currentIndexChanged,
             self.gt_spin.valueChanged, self.noise_mode_combo.currentIndexChanged,
             self.noise_figure_spin.valueChanged, self.antenna_temp_spin.valueChanged, self.tsys_spin.valueChanged,
@@ -584,16 +657,23 @@ class ReceiverForm(_CommForm):
 
     def _update_rows(self) -> None:
         """Simple shows G/T; Complex the noise rows for its noise mode and
-        the line loss. The Auto centre shows only for Auto, the bandwidth
-        only for Manual. Pushes the frequency to the antenna."""
+        the line loss. An ESM receiver shows its sensitivity and frequency
+        range instead of G/T and the noise rows, plus its gain when Simple
+        (Complex keeps the line loss). The Auto centre shows only for
+        Auto, the bandwidth only for Manual. Pushes the frequency to the
+        antenna."""
         is_complex = self.model_combo.currentData() == COMM_COMPLEX
         nf = self.noise_mode_combo.currentData() == NOISE_NF
-        self._basic_form.setRowVisible(self.gt_spin, not is_complex)
-        self._basic_form.setRowVisible(self.noise_mode_combo, is_complex)
-        self._basic_form.setRowVisible(self.noise_figure_spin, is_complex and nf)
-        self._basic_form.setRowVisible(self.antenna_temp_spin, is_complex and nf)
-        self._basic_form.setRowVisible(self.tsys_spin, is_complex and not nf)
+        esm = self.role() == ROLE_ESM
+        self._basic_form.setRowVisible(self.gt_spin, not is_complex and not esm)
+        self._basic_form.setRowVisible(self.noise_mode_combo, is_complex and not esm)
+        self._basic_form.setRowVisible(self.noise_figure_spin, is_complex and nf and not esm)
+        self._basic_form.setRowVisible(self.antenna_temp_spin, is_complex and nf and not esm)
+        self._basic_form.setRowVisible(self.tsys_spin, is_complex and not nf and not esm)
         self._basic_form.setRowVisible(self.line_loss_spin, is_complex)
+        for widget in (self.sensitivity_spin, self.esm_min_spin, self.esm_max_spin):
+            self._basic_form.setRowVisible(widget, esm)
+        self._basic_form.setRowVisible(self.gain_spin, esm and not is_complex)
         self._link_form.setRowVisible(self.frequency_spin, self.link_combo.currentData() is None)
         self._link_form.setRowVisible(self.bandwidth_spin, self.bandwidth_mode_combo.currentData() == BANDWIDTH_MANUAL)
         self.antenna_editor.set_complex(is_complex)
@@ -608,12 +688,19 @@ class ReceiverForm(_CommForm):
             line_loss_db=self.line_loss_spin.value(), link_from=self._link_from(),
             frequency_mhz=self.frequency_spin.value(), bandwidth_mode=self.bandwidth_mode_combo.currentData(),
             bandwidth_mhz=self.bandwidth_spin.value(), target_ber=self.target_ber_combo.currentData(),
-            marginal_below_db=self.marginal_spin.value(), antenna=antenna, antenna_link=link,
+            marginal_below_db=self.marginal_spin.value(), antenna=antenna, antenna_link=link, role=self.role(),
+            sensitivity_dbm=self.sensitivity_spin.value(), esm_min_mhz=self.esm_min_spin.value(),
+            esm_max_mhz=self.esm_max_spin.value(), gain_dbi=self.gain_spin.value(),
         )
 
     def set_settings(self, settings: ReceiverSettings) -> None:
         self._loading = True
         try:
+            select_data(self.role_combo, settings.role)
+            self.sensitivity_spin.setValue(settings.sensitivity_dbm)
+            self.esm_min_spin.setValue(settings.esm_min_mhz)
+            self.esm_max_spin.setValue(settings.esm_max_mhz)
+            self.gain_spin.setValue(settings.gain_dbi)
             select_data(self.model_combo, settings.model)
             self.gt_spin.setValue(settings.gt_dbk)
             select_data(self.noise_mode_combo, settings.noise_mode)
@@ -652,7 +739,8 @@ class ReceiverForm(_CommForm):
         return errors
 
     def show_errors(self, errors: dict[str, str]) -> None:
-        self._show_field_errors(errors, {"link_from": self.link_combo})
+        self._show_field_errors(errors, {"link_from": self.link_combo, "role": self.role_combo,
+                                         "esm_max_mhz": self.esm_max_spin})
 
 
 class ReceiverPerformancePanel(QWidget):
diff --git a/fgcore/gui/widgets/properties_window.py b/fgcore/gui/widgets/properties_window.py
index 090fb5f1..9bc0cd11 100644
--- a/fgcore/gui/widgets/properties_window.py
+++ b/fgcore/gui/widgets/properties_window.py
@@ -234,6 +234,19 @@ class PropertiesWindow(QDialog):
         if item is not None:
             self._tree.setCurrentItem(item)
 
+    def set_page_hidden(self, path: tuple[str, ...], hidden: bool) -> None:
+        """Hides or shows one page's entry in the page tree (C3b: a jammer
+        has no Signal or Relay page, an ESM receiver no Link or Performance
+        page). Hiding the page on show selects the first page still
+        listed."""
+        item = self._items_by_path[tuple(path)]
+        item.setHidden(hidden)
+        if hidden and self._tree.currentItem() is item:
+            self._tree.setCurrentItem(next(i for i in self._items_by_path.values() if not i.isHidden()))
+
+    def is_page_hidden(self, path: tuple[str, ...]) -> bool:
+        return self._items_by_path[tuple(path)].isHidden()
+
     def current_page_path(self) -> tuple[str, ...] | None:
         page = self._stack.currentWidget()
         return page.path if page is not None else None
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task8.patch"
git diff
```

Read the whole diff against plan rulings 5 and 6. No `setStyleSheet(` may appear in it; field errors go through `field_errors.py`.

- [ ] **Step 4: Run the tests**

```bash
python verify_jam_forms_c3b8.py
for s in verify_comm_forms_c3t7.py verify_comm_properties_c3t8.py verify_attachment_forms_c1t7.py verify_attachment_properties_c1t8.py verify_antenna_properties_c2t9.py; do cp "$SCRATCH/$s" . && python "$s" 2>&1 | tail -1; rm -f "$s"; done
```

Expected: `ALL_CHECKS_PASSED` six times.

- [ ] **Step 5: Commit**

```bash
rm verify_jam_forms_c3b8.py
git add fgcore/gui/widgets/comm_forms.py fgcore/gui/widgets/properties_window.py fgcore/gui/widgets/attachment_property_pages.py fgcore/gui/main_window.py
git commit -m "feat(jamming): role, technique, jammer bandwidth and ESM fields in the forms and Properties

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Insert a Jammer

Spec 4.7 (Add Jammer) and plan ruling 4.

**Files:**
- Modify: `fgcore/gui/widgets/insert_object_dialog.py`, `fgcore/gui/widgets/object_browser_panel.py`, `fgcore/gui/widgets/attachment_property_pages.py`, `fgcore/gui/main_window.py`

**Interfaces:**
- Consumes: `default_jammer`, `ROLE_JAMMER` (Task 2); `TransmitterForm.role()` (Task 8).
- Produces:
  - `insert_object_dialog.ATTACHED_TYPES` rows are 4-tuples `(AttachmentType, label, icon, role | None)`, with a Jammer row `(AttachmentType.TRANSMITTER, "Jammer", ..., "jammer")`;
  - `InsertObjectDialog.select_attachment_type(attachment_type, role=None)` and `selected_role() -> str | None`;
  - the From File check refuses a communication-transmitter file on the Jammer row (a jammer file chosen on the Transmitter row loads as a jammer);
  - the Object Browser menu has "Insert Jammer", and the Attachments page has an Add Jammer button. Both pass `"jammer"` as the type value;
  - `MainWindow._add_menu_attachment(object_id, type_value) -> Attachment | None`, `_add_attachment(object_id, kind, open_properties, role=None)`, `_insert_attachment(kind, method, object_id, loaded=None, role=None)` and `open_insert_object_dialog(kind=None, attachment_type=None, role=None)`.

- [ ] **Step 1: Write the failing test**

Save as `verify_jam_insert_c3b9.py` in the worktree root (also at `$SCRATCH/c3bdraft/verify_jam_insert_c3b9.py`):

```python
"""C3b Task 9: Add Jammer / Insert Jammer wherever Transmitter and Receiver are offered."""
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

from fgcore.attachments import library
from fgcore.attachments.model import (
    ROLE_COMM, ROLE_JAMMER, AttachmentType, default_attachment, default_jammer,
)
from fgcore.gui.widgets import insert_object_dialog as iod
from fgcore.gui.widgets.attachment_property_pages import AttachmentsPage
from fgcore.gui.widgets.welcome_window import WelcomeWindow
from fgcore.mapping.models import MarkerKind
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

TX = AttachmentType.TRANSMITTER
assert iod.ATTACHED_TYPES[-1] == (TX, "Jammer", "transmitter", ROLE_JAMMER), iod.ATTACHED_TYPES[-1]
assert all(role is None for _t, _l, _i, role in iod.ATTACHED_TYPES[:-1])

welcome = WelcomeWindow(db_path=DB, auto_launch=False)
window = welcome.main_window
start = datetime(2026, 12, 6, 6, 30, tzinfo=timezone.utc)
info = ScenarioInfo(name="C3b", folder=TMP, start_utc=start, stop_utc=start + timedelta(hours=2),
                    sut_aircraft="c172p",
                    start_position=StartPosition(mode="runway", airport_icao="VOBG", lat=12.95, lon=77.67))
assert window.start_new_scenario(info)
f1 = window._on_emitter_added(28.60, 77.40, MarkerKind.EMITTER_STATIC, "F1", 50.0, 10.0, None, None, None, None,
                              None, altitude_ft=0.0)
window._properties_windows.open = lambda *a, **k: None   # Insert opens Properties; not needed here


def jammers(owner):
    return [a for a in window._attachments_by_owner.get(owner, [])
            if a.type is TX and a.transmitter.role == ROLE_JAMMER]


# 1. Insert menu: "Jammer..." after "Receiver...".
texts = [a.text() for a in window._menus["insert"].actions()]
assert texts.index("Jammer...") == texts.index("Receiver...") + 1, texts

# 2. Insert Object dialog: the Jammer row is a Transmitter with role jammer; the
# Transmitter row has no role; Insert Default of a Jammer attaches default_jammer.
dialog = iod.InsertObjectDialog([], (28.6, 77.2), None, window, attach_targets=[("F1", f1)], initial_owner=f1,
                                initial_attachment_type=TX, initial_attachment_role=ROLE_JAMMER)
assert dialog.selected_attachment_type() is TX and dialog.selected_role() == ROLE_JAMMER
assert dialog._kind_list.currentItem().text() == "Jammer"
dialog.select_attachment_type(TX)
assert dialog.selected_role() is None and dialog._kind_list.currentItem().text() == "Transmitter"
dialog.select_kind(MarkerKind.EMITTER_STATIC)
assert dialog.selected_role() is None
stored = window._insert_attachment(TX, iod.METHOD_ATTACH_DEFAULT, f1, None, ROLE_JAMMER)
assert stored.name == "Jammer 1" and stored.transmitter == default_jammer([]).transmitter, stored
plain = window._insert_attachment(TX, iod.METHOD_ATTACH_DEFAULT, f1)
assert plain.transmitter.role == ROLE_COMM and plain.name == "Transmitter 1", plain

# 3. From File on the Jammer row refuses a communication Transmitter's file and takes a jammer's.
comm_file, jam_file = Path(TMP) / "radio.fcatt.json", Path(TMP) / "jam.fcatt.json"
library.save_to_library(default_attachment(TX, None, None, []), comm_file)
library.save_to_library(default_jammer([]), jam_file)
dialog.select_attachment_type(TX, ROLE_JAMMER)
dialog._file_edit.setText(str(comm_file))
assert not dialog._load_chosen_file() and "not a Jammer" in dialog._file_error.text(), dialog._file_error.text()
dialog._file_edit.setText(str(jam_file))
assert dialog._load_chosen_file() and dialog.loaded_attachment().transmitter.role == ROLE_JAMMER
dialog.select_attachment_type(TX)
dialog._file_edit.setText(str(jam_file))
assert dialog._load_chosen_file()   # the Transmitter row takes any transmitter file, as in C3a

# 4. Object Browser: Insert Jammer on a platform row adds a jammer and opens Properties.
browser = window._object_browser_panel
menu = browser._context_menu_for(browser._object_items[f1])
labels = [a.text() for a in menu.actions()]
assert labels.index("Insert Jammer") == labels.index("Insert Receiver") + 1, labels
opened = []
window._open_attachment_properties = opened.append
next(a for a in menu.actions() if a.text() == "Insert Jammer").trigger()
assert [a.name for a in jammers(f1)] == ["Jammer 1", "Jammer 2"] and opened == [jammers(f1)[-1].id]

# 5. Attachments page: Add Jammer emits "jammer"; MainWindow's page adds a jammer.
page = AttachmentsPage(lambda: list(window._attachments_by_owner.get(f1, [])))
buttons = {b.text(): b for b in page.findChildren(QPushButton)}
added = []
page.add_requested.connect(added.append)
buttons["Add Jammer"].click()
assert added == [ROLE_JAMMER]
real_page = window._make_attachments_page(f1)
{b.text(): b for b in real_page.findChildren(QPushButton)}["Add Jammer"].click()
assert len(jammers(f1)) == 3
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_jam_insert_c3b9.py`
Expected: `AssertionError` naming a 3-tuple `ATTACHED_TYPES` row (rows have no role and there is no Jammer row yet).

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task9.patch`):

```diff
diff --git a/fgcore/gui/main_window.py b/fgcore/gui/main_window.py
index 1b55e138..207eaca9 100644
--- a/fgcore/gui/main_window.py
+++ b/fgcore/gui/main_window.py
@@ -125,8 +125,8 @@ from fgcore.gui.widgets.waypoint_target_dialog import WaypointTargetDialog
 from fgcore.launcher.flightgear_launcher import FlightGearLauncher, airport_known, discover_aircraft
 from fgcore.attachments.model import (
     POINT_FIXED, POINT_TARGETED, SCAN_FIXED, SCAN_TRACK, AntennaSettings, Attachment, AttachmentType, TARGET_SUT, antenna_from_dict,
-    antenna_to_dict, attachment_from_dict, attachment_to_dict, default_antenna, default_attachment,
-    MODEL_SECTOR, ROLE_COMM, antenna_sector, antenna_settings_holder, comm_antenna, legacy_attachments, next_attachment_name,
+    antenna_to_dict, attachment_from_dict, attachment_to_dict, default_antenna, default_attachment, default_jammer,
+    MODEL_SECTOR, ROLE_COMM, ROLE_JAMMER, antenna_sector, antenna_settings_holder, comm_antenna, legacy_attachments, next_attachment_name,
     resolve_antenna, target_marker_id,
 )
 from fgcore.comms.esm import esm_owners, evaluate_esm
@@ -1034,9 +1034,7 @@ class MainWindow(QMainWindow):
         browser.attachment_toggle_requested.connect(self._toggle_attachment)
         browser.attachment_copy_requested.connect(self._copy_attachment)
         browser.attachment_save_requested.connect(self._save_attachment_to_library)
-        browser.attachment_insert_requested.connect(
-            lambda object_id, type_value: self._add_attachment(object_id, AttachmentType(type_value),
-                                                               open_properties=True))
+        browser.attachment_insert_requested.connect(self._add_menu_attachment)
         browser.attachment_paste_requested.connect(self._paste_attachment)
         browser.follow_requested.connect(self._on_airborne_emitter_view_requested)
         self._map_panel.marker_selected.connect(self._on_map_marker_selected)
@@ -5064,11 +5062,21 @@ class MainWindow(QMainWindow):
             return
         self.statusBar().showMessage(f"Saved '{attachment.name}' to {path}", 6000)
 
-    def _add_attachment(self, object_id: int, kind: AttachmentType, open_properties: bool) -> Attachment | None:
+    def _add_menu_attachment(self, object_id: int, type_value: str) -> Attachment | None:
+        """An Object Browser Insert entry or an Attachments page Add
+        button: type_value is an AttachmentType value, or "jammer" (a
+        Transmitter with role jammer, C3 spec 4.7). Opens its Properties."""
+        if type_value == ROLE_JAMMER:
+            return self._add_attachment(object_id, AttachmentType.TRANSMITTER, open_properties=True, role=ROLE_JAMMER)
+        return self._add_attachment(object_id, AttachmentType(type_value), open_properties=True)
+
+    def _add_attachment(self, object_id: int, kind: AttachmentType, open_properties: bool,
+                        role: str | None = None) -> Attachment | None:
         """Insert Default / Define Properties / Add Radar / Add Sensor / Add Antenna: a
         default radar, sensor or antenna (default_attachment) on the object. A
         platform uses its type's Platform Library presets; the SUT uses the
-        built-in defaults. Opens its Properties when open_properties."""
+        built-in defaults. role ROLE_JAMMER adds the default jammer
+        (default_jammer) instead. Opens its Properties when open_properties."""
         owner = self._owner_for_object(object_id)
         if owner is None:
             radar_preset, eoir_preset = None, None
@@ -5078,7 +5086,9 @@ class MainWindow(QMainWindow):
                 return None
             radar_preset, eoir_preset = self._platform_defaults_for_kind(marker.kind)
         names = [a.name for a in self._attachments_by_owner.get(owner, [])]
-        stored = self._attach_copy(object_id, default_attachment(kind, radar_preset, eoir_preset, names))
+        default = (default_jammer(names) if role == ROLE_JAMMER
+                   else default_attachment(kind, radar_preset, eoir_preset, names))
+        stored = self._attach_copy(object_id, default)
         if stored is not None and open_properties:
             self._open_attachment_properties(stored.id)
         return stored
@@ -5355,9 +5365,7 @@ class MainWindow(QMainWindow):
         window, kept current through attachments_changed."""
         owner = self._owner_for_object(object_id)
         page = AttachmentsPage(lambda: list(self._attachments_by_owner.get(owner, [])))
-        page.add_requested.connect(
-            lambda type_value: self._add_attachment(object_id, AttachmentType(type_value), open_properties=True)
-        )
+        page.add_requested.connect(lambda type_value: self._add_menu_attachment(object_id, type_value))
         page.remove_requested.connect(self._remove_attachment)
         page.properties_requested.connect(self._open_attachment_properties)
         self.attachments_changed.connect(page.reload)
@@ -5379,22 +5387,25 @@ class MainWindow(QMainWindow):
             action = menu.addAction(icon(icon_name), f"{label}...")
             action.triggered.connect(lambda _checked=False, k=kind: self.open_insert_object_dialog(k))
         menu.addSeparator()
-        for attachment_type, label, icon_name in ATTACHED_TYPES:
+        for attachment_type, label, icon_name, role in ATTACHED_TYPES:
             action = menu.addAction(icon(icon_name), f"{label}...")
             action.triggered.connect(
-                lambda _checked=False, t=attachment_type: self.open_insert_object_dialog(attachment_type=t)
+                lambda _checked=False, t=attachment_type, r=role: self.open_insert_object_dialog(attachment_type=t,
+                                                                                               role=r)
             )
         self._scenario_toolbar.addSeparator()
         self._scenario_toolbar.addAction(self._insert_object_action)
 
     def open_insert_object_dialog(
         self, kind: MarkerKind | None = None, attachment_type: AttachmentType | None = None,
+        role: str | None = None,
     ) -> None:
         """Insert > Insert Object... (Ctrl+I, toolbar) and the per-type
         Insert entries. With no scenario open it only says so in the status
         bar. Otherwise it opens InsertObjectDialog with the airport list,
         the 2D map's centre as the Define Properties default, kind
-        (None = Aircraft) or attachment_type (Radar/Sensor/Antenna/Transmitter/Receiver) chosen, and the
+        (None = Aircraft) or attachment_type (Radar/Sensor/Antenna/Transmitter/Receiver;
+        with role ROLE_JAMMER, Jammer) chosen, and the
         SUT plus every platform as Attach to choices (the object selected in
         the Object Browser first). On Insert of an attachment it hands the
         type, method, owner and any loaded file to _insert_attachment;
@@ -5411,12 +5422,13 @@ class MainWindow(QMainWindow):
         dialog = InsertObjectDialog(
             airport_choices(), self._map_panel.map_view.center_latlon(), kind, self,
             attach_targets=targets, initial_owner=initial_owner, initial_attachment_type=attachment_type,
+            initial_attachment_role=role,
         )
         if dialog.exec() != QDialog.Accepted:
             return
         if dialog.selected_attachment_type() is not None:
             self._insert_attachment(dialog.selected_attachment_type(), dialog.method(), dialog.attach_owner_id(),
-                                    dialog.loaded_attachment())
+                                    dialog.loaded_attachment(), dialog.selected_role())
             return
         lat, lon = dialog.position()
         self._insert_object(
@@ -5426,15 +5438,17 @@ class MainWindow(QMainWindow):
 
     def _insert_attachment(
         self, kind: AttachmentType, method: str, object_id: int, loaded: Attachment | None = None,
+        role: str | None = None,
     ) -> Attachment | None:
         """Carries out an Insert window choice for an attached Radar, Sensor,
         Antenna, Transmitter or Receiver on object_id (SUT_OBJECT_ID or a platform): Insert Default
         attaches the default without opening Properties, Define Properties
         attaches it and opens Properties, From File... attaches a copy of
-        loaded (the dialog already checked its type)."""
+        loaded (the dialog already checked its type). role ROLE_JAMMER (the
+        Jammer row) makes the default a jammer."""
         if method == METHOD_ATTACH_FILE:
             return self._attach_copy(object_id, loaded) if loaded is not None else None
-        return self._add_attachment(object_id, kind, open_properties=method == METHOD_ATTACH_DEFINE)
+        return self._add_attachment(object_id, kind, open_properties=method == METHOD_ATTACH_DEFINE, role=role)
 
     def _insert_object(
         self, kind: MarkerKind, method: str, lat: float | None = None, lon: float | None = None,
diff --git a/fgcore/gui/widgets/attachment_property_pages.py b/fgcore/gui/widgets/attachment_property_pages.py
index 77a745a5..2c5c047d 100644
--- a/fgcore/gui/widgets/attachment_property_pages.py
+++ b/fgcore/gui/widgets/attachment_property_pages.py
@@ -361,7 +361,9 @@ class AttachmentsPage(QWidget):
     """The owner's attachments, one list row each ("Radar - Radar 1",
     "(off)" appended when switched off; a linked radar's row names its
     antenna, "Radar - Radar 1 → Main dish"), with Add Radar, Add Sensor,
-    Add Antenna, Add Transmitter, Add Receiver, Remove and Properties... Double-click = Properties. load() returns the
+    Add Antenna, Add Transmitter, Add Receiver, Add Jammer (add_requested
+    emits "jammer": a Transmitter with role jammer), Remove and
+    Properties... Double-click = Properties. load() returns the
     owner's current attachments; reload() re-reads them (MainWindow
     connects its attachments_changed signal here)."""
 
@@ -387,12 +389,15 @@ class AttachmentsPage(QWidget):
         add_transmitter.clicked.connect(lambda: self.add_requested.emit(AttachmentType.TRANSMITTER.value))
         add_receiver = QPushButton(icon("receiver"), "Add Receiver")
         add_receiver.clicked.connect(lambda: self.add_requested.emit(AttachmentType.RECEIVER.value))
+        add_jammer = QPushButton(icon("transmitter"), "Add Jammer")
+        add_jammer.clicked.connect(lambda: self.add_requested.emit(ROLE_JAMMER))
         self._remove_button = QPushButton("Remove")
         self._remove_button.clicked.connect(lambda: self._emit_for_current(self.remove_requested))
         self._properties_button = QPushButton("Properties...")
         self._properties_button.clicked.connect(lambda: self._emit_for_current(self.properties_requested))
         buttons = QHBoxLayout()
-        for button in (add_radar, add_sensor, add_antenna, add_transmitter, add_receiver, self._remove_button, self._properties_button):
+        for button in (add_radar, add_sensor, add_antenna, add_transmitter, add_receiver, add_jammer,
+                       self._remove_button, self._properties_button):
             buttons.addWidget(button)
         buttons.addStretch(1)
         layout = QVBoxLayout(self)
diff --git a/fgcore/gui/widgets/insert_object_dialog.py b/fgcore/gui/widgets/insert_object_dialog.py
index abaaef6e..e6d5e9c5 100644
--- a/fgcore/gui/widgets/insert_object_dialog.py
+++ b/fgcore/gui/widgets/insert_object_dialog.py
@@ -39,7 +39,7 @@ from PySide6.QtWidgets import (
 )
 
 from fgcore.attachments import library
-from fgcore.attachments.model import Attachment, AttachmentType
+from fgcore.attachments.model import ROLE_JAMMER, Attachment, AttachmentType
 from fgcore.gui.icons import icon
 from fgcore.gui.widgets.attachment_forms import select_data
 from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
@@ -66,11 +66,15 @@ OBJECT_TYPES = (
 )
 KIND_LABELS = {kind: label for kind, label, _icon_name in OBJECT_TYPES}
 # The attached-object types the dialog's "Attached Objects" list and the
-# Insert menu offer: (type, label, icon name).
-ATTACHED_TYPES = ((AttachmentType.RADAR, "Radar", "radar"), (AttachmentType.SENSOR, "Sensor", "sensor"),
-                  (AttachmentType.ANTENNA, "Antenna", "antenna"),
-                  (AttachmentType.TRANSMITTER, "Transmitter", "transmitter"),
-                  (AttachmentType.RECEIVER, "Receiver", "receiver"))
+# Insert menu offer: (type, label, icon name, role). role is None, or
+# ROLE_JAMMER for Jammer: a Transmitter with role jammer (C3 spec 4.7).
+ATTACHED_TYPES = ((AttachmentType.RADAR, "Radar", "radar", None), (AttachmentType.SENSOR, "Sensor", "sensor", None),
+                  (AttachmentType.ANTENNA, "Antenna", "antenna", None),
+                  (AttachmentType.TRANSMITTER, "Transmitter", "transmitter", None),
+                  (AttachmentType.RECEIVER, "Receiver", "receiver", None),
+                  (AttachmentType.TRANSMITTER, "Jammer", "transmitter", ROLE_JAMMER))
+# The list item data role holding an attached row's role (None or ROLE_JAMMER).
+_ROLE_ATTACHMENT_ROLE = Qt.UserRole + 1
 _METHODS = (
     (METHOD_MAP_CLICK, "Click on 2D Map", "After Insert, click the 2D map where the object goes. Esc cancels."),
     (METHOD_DEFINE, "Define Properties", "Type the position. The Properties window opens next."),
@@ -147,6 +151,7 @@ class InsertObjectDialog(QDialog):
         attach_targets: list[tuple[str, int]] | None = None,
         initial_owner: int | None = None,
         initial_attachment_type: AttachmentType | None = None,
+        initial_attachment_role: str | None = None,
     ):
         """airports fills the From Airport Database box,
         default_position (lat, lon) pre-fills the Define Properties
@@ -156,8 +161,9 @@ class InsertObjectDialog(QDialog):
         their type already chosen. attach_targets holds (label, object id)
         pairs for the Attach to combo, the SUT first (just the SUT if
         None); initial_owner is the one chosen when the dialog opens;
-        initial_attachment_type, when given, opens the dialog on Radar,
-        Sensor or Antenna instead of an object type."""
+        initial_attachment_type, when given, opens the dialog on that
+        attached type instead of an object type (with
+        initial_attachment_role ROLE_JAMMER, on Jammer)."""
         super().__init__(parent)
         self.setWindowTitle("Insert Object")
         self.setObjectName("insertObjectDialog")
@@ -168,7 +174,7 @@ class InsertObjectDialog(QDialog):
         self._kind_list = QListWidget()
         self._kind_list.setObjectName("insertObjectList")
         self._kind_items: dict[MarkerKind, QListWidgetItem] = {}
-        self._attached_items: dict[AttachmentType, QListWidgetItem] = {}
+        self._attached_items: dict[tuple[AttachmentType, str | None], QListWidgetItem] = {}
         self._loaded_attachment: Attachment | None = None
         self._add_header("Scenario Objects")
         for kind, label, icon_name in OBJECT_TYPES:
@@ -177,11 +183,12 @@ class InsertObjectDialog(QDialog):
             self._kind_list.addItem(item)
             self._kind_items[kind] = item
         self._add_header("Attached Objects")
-        for attachment_type, label, icon_name in ATTACHED_TYPES:
+        for attachment_type, label, icon_name, role in ATTACHED_TYPES:
             item = QListWidgetItem(icon(icon_name), label)
             item.setData(Qt.UserRole, attachment_type)
+            item.setData(_ROLE_ATTACHMENT_ROLE, role)
             self._kind_list.addItem(item)
-            self._attached_items[attachment_type] = item
+            self._attached_items[(attachment_type, role)] = item
         self._kind_list.currentItemChanged.connect(self._on_kind_changed)
         self._kind_list.itemDoubleClicked.connect(self._on_item_double_clicked)
 
@@ -283,7 +290,7 @@ class InsertObjectDialog(QDialog):
         layout.addWidget(buttons)
 
         if initial_attachment_type is not None:
-            self.select_attachment_type(initial_attachment_type)
+            self.select_attachment_type(initial_attachment_type, initial_attachment_role)
         else:
             self.select_kind(initial_kind or MarkerKind.EMITTER_AIRBORNE)
 
@@ -311,16 +318,22 @@ class InsertObjectDialog(QDialog):
         data = item.data(Qt.UserRole) if item is not None else None
         return data if isinstance(data, MarkerKind) else None
 
-    def select_attachment_type(self, attachment_type: AttachmentType) -> None:
-        """Makes an attached type's row current, as a click would."""
-        self._kind_list.setCurrentItem(self._attached_items[attachment_type])
+    def select_attachment_type(self, attachment_type: AttachmentType, role: str | None = None) -> None:
+        """Makes an attached type's row current, as a click would (role
+        ROLE_JAMMER: the Jammer row)."""
+        self._kind_list.setCurrentItem(self._attached_items[(attachment_type, role)])
 
     def selected_attachment_type(self) -> AttachmentType | None:
-        """The attached type of the current row (Radar/Sensor/Antenna), else None."""
+        """The attached type of the current row (Jammer: Transmitter), else None."""
         item = self._kind_list.currentItem()
         data = item.data(Qt.UserRole) if item is not None else None
         return data if isinstance(data, AttachmentType) else None
 
+    def selected_role(self) -> str | None:
+        """ROLE_JAMMER while the Jammer row is current, else None."""
+        item = self._kind_list.currentItem()
+        return item.data(_ROLE_ATTACHMENT_ROLE) if item is not None and self.selected_attachment_type() else None
+
     def attach_owner_id(self) -> int | None:
         """The Attach to choice: SUT_OBJECT_ID or a platform's marker id."""
         return self._attach_combo.currentData()
@@ -478,6 +491,9 @@ class InsertObjectDialog(QDialog):
                 if loaded.type is not wanted:
                     message = (f"That file holds a {loaded.type.display_name}, not a {wanted.display_name}. "
                                f"Choose {wanted.display_name} on the left or another file.")
+                elif self.selected_role() == ROLE_JAMMER and loaded.transmitter.role != ROLE_JAMMER:
+                    message = ("That file holds a communication Transmitter, not a Jammer. Choose Transmitter "
+                               "on the left or another file.")
                 else:
                     self._loaded_attachment = loaded
         set_field_error(self._file_edit, self._file_error, message)
diff --git a/fgcore/gui/widgets/object_browser_panel.py b/fgcore/gui/widgets/object_browser_panel.py
index bbee5272..87ac359e 100644
--- a/fgcore/gui/widgets/object_browser_panel.py
+++ b/fgcore/gui/widgets/object_browser_panel.py
@@ -403,6 +403,9 @@ class ObjectBrowserPanel(QWidget):
                 lambda: self.attachment_insert_requested.emit(object_id, "transmitter"))
             menu.addAction(icon("receiver"), "Insert Receiver").triggered.connect(
                 lambda: self.attachment_insert_requested.emit(object_id, "receiver"))
+            # "jammer": a Transmitter with role jammer (C3 spec 4.7).
+            menu.addAction(icon("transmitter"), "Insert Jammer").triggered.connect(
+                lambda: self.attachment_insert_requested.emit(object_id, "jammer"))
             paste = menu.addAction("Paste Attachment")
             paste.setEnabled(self._paste_enabled)
             if not self._paste_enabled:
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task9.patch"
git diff
```

Read the whole diff against plan ruling 4. An ESM receiver is not a menu entry; it is a Receiver whose Role is switched to ESM.

- [ ] **Step 4: Run the tests**

`verify_comm_insert_c3t9.py` was updated by `update_c3a_tests.py` (Task 2 Step 4) for the 4-tuple rows.

```bash
python verify_jam_insert_c3b9.py
for s in verify_comm_insert_c3t9.py verify_insert_attachments_c1t10.py verify_browser_library_c1t9.py verify_insert_antenna_c2t10.py verify_workspace_smoke_t16.py; do cp "$SCRATCH/$s" . && python "$s" 2>&1 | tail -1; rm -f "$s"; done
```

Expected: `ALL_CHECKS_PASSED` six times.

- [ ] **Step 5: Commit**

```bash
rm verify_jam_insert_c3b9.py
git add fgcore/gui/widgets/insert_object_dialog.py fgcore/gui/widgets/object_browser_panel.py fgcore/gui/widgets/attachment_property_pages.py fgcore/gui/main_window.py
git commit -m "feat(jamming): insert a Jammer from Insert Object, the Object Browser and the Attachments page

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Jamming and interference in the Link Budget window

Spec 4.5 (the Link Budget window adds J/N, I/N, C/(N0+J0+I0) and Jammed by) and plan ruling 15.

**Files:**
- Modify: `fgcore/comms/report.py`, `fgcore/gui/main_window.py` (`_link_budget_text`'s `label_for`)

**Interfaces:**
- Consumes: `HopBudget.jn_db / in_db / jammed_by / effective_cn0_dbhz`, `LinkResult.margin_clear_db` (Task 4).
- Produces:
  - per-hop lines "Jamming J/N", "Interference I/N", "C/(N0+J0+I0)" and "Jammed by". They appear only when the hop has J or I, so an unjammed report reads as before;
  - end-to-end lines "Margin without J and I" and "C/(N+J+I)";
  - `report.py` names each jammer with `label_for(None, jammer_id)`. MainWindow's `label_for` names an existing attachment by its own owner, and falls back to the hop's owner only for a deleted one.

- [ ] **Step 1: Write the failing test**

Save as `verify_jam_report_c3b10.py` in the worktree root (also at `$SCRATCH/c3bdraft/verify_jam_report_c3b10.py`):

```python
"""C3b Task 10: the Link Budget report's jamming and interference lines."""
from fgcore.attachments.model import (
    ROLE_JAMMER, Attachment, AttachmentType, ReceiverSettings, TransmitterSettings,
)
from fgcore.comms.links import evaluate_links
from fgcore.comms.report import link_budget_text
from fgcore.los.attachment_detection import EndState
from fgcore.mapping.geo import destination_point_deg

ids = iter(range(1, 100))
names = {}


def att(kind, owner, name, **settings):
    a = Attachment(kind, name, id=next(ids), owner_marker_id=owner, **settings)
    names[a.id] = (owner, name)
    return a


def at(km, bearing=90.0):
    lat, lon = destination_point_deg(13.0, 77.5, bearing, km)
    return EndState(lat, lon, 10.0, None, False)


def label_for(owner, attachment_id):
    # As MainWindow: an existing attachment is named by its own owner, whatever owner_key says.
    own, name = names[attachment_id]
    return f"P{own} / {name}"


owners = {1: at(0.0), 2: at(100.0), 3: at(150.0), 4: at(100.0, bearing=0.0)}
always = lambda a, b: True
src = att(AttachmentType.TRANSMITTER, 1, "Radio", transmitter=TransmitterSettings())
dst = att(AttachmentType.RECEIVER, 2, "Rx", receiver=ReceiverSettings(link_from={"owner": "marker:1", "name": "Radio"}))
jam = att(AttachmentType.TRANSMITTER, 3, "Jam", transmitter=TransmitterSettings(
    role=ROLE_JAMMER, eirp_dbm=70.0, frequency_mhz=1000.0, jammer_bandwidth_mhz=4000.0))
other = att(AttachmentType.TRANSMITTER, 4, "Other", transmitter=TransmitterSettings())

# No jammer or interferer: none of the new lines, "C/N" as in C3a.
clear = link_budget_text("Rx on P2", evaluate_links(owners, {1: [src], 2: [dst]}, always, 0.0).results[dst.id],
                         label_for)
for word in ("Jamming J/N", "Interference I/N", "C/(N0+J0+I0)", "Jammed by", "Margin without", "C/(N+J+I)"):
    assert word not in clear, word
assert "\n  C/N " in clear

# Jammer and interferer: every new line, Down: jammed, the jammer named by its own owner.
result = evaluate_links(owners, {1: [src], 2: [dst], 3: [jam], 4: [other]}, always, 0.0).results[dst.id]
text = link_budget_text("Rx on P2", result, label_for)
print(text)
hop = result.hops[0]
assert f"Jamming J/N                       {hop.jn_db:.2f} dB" in text
assert f"Interference I/N                  {hop.in_db:.2f} dB" in text
assert f"C/(N0+J0+I0)                      {hop.effective_cn0_dbhz:.2f} dB-Hz" in text
assert "Jammed by                         P3 / Jam" in text and text.count("Jammed by") == 1
assert f"Margin without J and I            {result.margin_clear_db:.2f} dB" in text
assert f"C/(N+J+I)                         {result.cn_db:.2f} dB" in text and "\n  C/N " not in text
assert "Status                            Down: jammed" in text
# Interference alone (no jammer): I/N and C/(N0+J0+I0), no "Jammed by", no J/N.
result = evaluate_links(owners, {1: [src], 2: [dst], 4: [other]}, always, 0.0).results[dst.id]
text = link_budget_text("Rx on P2", result, label_for)
assert "Interference I/N" in text and "Jamming J/N" not in text and "Jammed by" not in text
assert "C/(N+J+I)" in text
print("ALL_CHECKS_PASSED")
```

- [ ] **Step 2: Run it to see it fail**

Run: `python verify_jam_report_c3b10.py`
Expected: `AssertionError` ("Jamming J/N" is not in the text).

- [ ] **Step 3: Apply the patch**

The patch (`$SCRATCH/c3bdraft/patches/task10.patch`):

```diff
diff --git a/fgcore/comms/report.py b/fgcore/comms/report.py
index b3b05b24..e5d0f511 100644
--- a/fgcore/comms/report.py
+++ b/fgcore/comms/report.py
@@ -1,7 +1,10 @@
 """The Link Budget window's text: one receiver's LinkResult written out
 term by term, hop by hop, as plain text (spec section 3.5). Pure: the
 window shows it and its Copy button puts the same text on the
-clipboard. Plain Python, no Qt."""
+clipboard. C3b (spec 4.5) adds each hop's jamming J/N, interference
+I/N, C/(N0 + J0 + I0) and the jammers above the noise ("Jammed by"),
+the end-to-end C/(N + J + I) and the margin without jamming and
+interference. Plain Python, no Qt."""
 
 from fgcore.comms.link_budget import BOLTZMANN_DBM_PER_K_HZ
 from fgcore.comms.links import HopResult, LinkResult
@@ -31,7 +34,9 @@ def _row(label: str, value: str) -> str:
 
 
 def _hop_lines(hop: HopResult, label_for) -> list[str]:
-    """The budget lines of one hop."""
+    """The budget lines of one hop. A hop with jamming or interference
+    also gets J/N, I/N, C/(N0 + J0 + I0) and one "Jammed by" line per
+    jammer whose J/N alone is above 0 dB (label_for(None, jammer id))."""
     lines = [
         f"{label_for(hop.transmitter_owner, hop.transmitter_id)} -> {label_for(hop.receiver_owner, hop.receiver_id)}",
         _row("Range", f"{hop.range_km:.2f} km"),
@@ -64,14 +69,23 @@ def _hop_lines(hop: HopResult, label_for) -> list[str]:
         _row("G/T", f"{hop.gt_dbk:.2f} dB/K"),
         _row("Boltzmann's constant", f"{BOLTZMANN_DBM_PER_K_HZ:.1f} dBm/K/Hz"),
         _row("C/N0", f"{hop.cn0_dbhz:.2f} dB-Hz"),
-        _row("Line of sight", "clear" if hop.visible else "blocked by terrain"),
     ]
+    if hop.jn_db is not None:
+        lines.append(_row("Jamming J/N", f"{hop.jn_db:.2f} dB"))
+    if hop.in_db is not None:
+        lines.append(_row("Interference I/N", f"{hop.in_db:.2f} dB"))
+    if hop.jn_db is not None or hop.in_db is not None:
+        lines.append(_row("C/(N0+J0+I0)", f"{hop.effective_cn0_dbhz:.2f} dB-Hz"))
+    lines += [_row("Jammed by", label_for(None, jammer_id)) for jammer_id in hop.jammed_by]
+    lines.append(_row("Line of sight", "clear" if hop.visible else "blocked by terrain"))
     return lines
 
 
 def link_budget_text(title: str, result: LinkResult | None, label_for) -> str:
     """The whole report. title: the first line ("Receiver 1 on F1").
-    label_for(owner_key, attachment_id) -> "Owner / Name" names each end.
+    label_for(owner_key, attachment_id) -> "Owner / Name" names each end
+    (and each jammer, with owner_key None: label_for names it by its own
+    owner).
     With no result (no SUT telemetry yet) it says so; with no hops it
     gives the status and reason only."""
     lines = [title, ""]
@@ -89,6 +103,7 @@ def link_budget_text(title: str, result: LinkResult | None, label_for) -> str:
     # between regenerative relays with the least margin), so say so.
     multi = len(result.hops) > 1
     worst = " (worst segment)" if multi else ""
+    jammed = any(hop.jn_db is not None or hop.in_db is not None for hop in result.hops)
     lines += [
         "",
         "End to end" if multi else "Link",
@@ -99,9 +114,13 @@ def link_budget_text(title: str, result: LinkResult | None, label_for) -> str:
         _row(f"Required Eb/N0{worst}", f"{result.required_ebno_db:.2f} dB"),
         _row("Target BER", format_ber(result.target_ber)),
         _row(f"Margin{worst}", f"{result.margin_db:.2f} dB"),
+    ]
+    if jammed and result.margin_clear_db is not None:
+        lines.append(_row(f"Margin without J and I{worst}", f"{result.margin_clear_db:.2f} dB"))
+    lines += [
         _row("BER", format_ber(result.ber)),
         _row("Bandwidth", f"{result.bandwidth_hz / 1e6:.4f} MHz"),
-        _row("C/N", f"{result.cn_db:.2f} dB"),
+        _row("C/(N+J+I)" if jammed else "C/N", f"{result.cn_db:.2f} dB"),
         _row("Received power", f"{result.received_dbm:.2f} dBm"),
     ]
     return "\n".join(lines)
diff --git a/fgcore/gui/main_window.py b/fgcore/gui/main_window.py
index 207eaca9..33b94b3a 100644
--- a/fgcore/gui/main_window.py
+++ b/fgcore/gui/main_window.py
@@ -5227,8 +5227,9 @@ class MainWindow(QMainWindow):
 
     def _link_budget_text(self, receiver_id: int) -> str:
         """The Link Budget window's text for one receiver: its latest
-        LinkResult written out by link_budget_text, each hop's ends named
-        "Owner / Name"."""
+        LinkResult written out by link_budget_text, each hop's ends and
+        each jammer named "Owner / Name" (by the attachment's own owner
+        while it exists, else by the owner the hop recorded)."""
         attachment = self._attachment_by_id(receiver_id)
         if attachment is None:
             return "This receiver no longer exists."
@@ -5236,7 +5237,9 @@ class MainWindow(QMainWindow):
 
         def label_for(owner, attachment_id) -> str:
             end = self._attachment_by_id(attachment_id)
-            return f"{self._owner_label(owner)} / {end.name if end is not None else f'#{attachment_id}'}"
+            if end is None:
+                return f"{self._owner_label(owner)} / #{attachment_id}"
+            return f"{self._owner_label(end.owner_marker_id)} / {end.name}"
 
         return link_budget_text(f"{attachment.name} on {self._owner_label(attachment.owner_marker_id)}", result,
                                 label_for)
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task10.patch"
git diff
```

Read the whole diff against spec 4.5 and plan ruling 15.

- [ ] **Step 4: Run the tests**

```bash
python verify_jam_report_c3b10.py
for s in verify_link_budget_report_c3t3.py verify_link_budget_window_c3t10.py; do cp "$SCRATCH/$s" . && python "$s" 2>&1 | tail -1; rm -f "$s"; done
python tests/check_comms_links.py
```

Expected: `ALL_CHECKS_PASSED` three times, then `COMMS_LINKS_OK`.

- [ ] **Step 5: Commit**

```bash
rm verify_jam_report_c3b10.py
git add fgcore/comms/report.py fgcore/gui/main_window.py
git commit -m "feat(jamming): J/N, I/N, C/(N0+J0+I0) and Jammed by in the Link Budget window

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Docs, live checklist, progress log and the full regression

Spec 3.6 (C3b's docs), 4.6 (HOW_TO_USE says ESM ranges reach the radio horizon) and section 7 (the live checks).

**Files:**
- Create: `certification/code_walkthrough/comms_jamming.md`, `docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md`
- Modify: `certification/code_walkthrough/INDEX.md`, `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`

**Interfaces:**
- Consumes: everything above. The docs must match the code as committed: if an earlier task changed anything in review, fix the matching sentence here.
- Produces: no code.

- [ ] **Step 1: Apply the docs patch**

The patch (`$SCRATCH/c3bdraft/patches/task11.patch`):

```diff
diff --git a/certification/code_walkthrough/INDEX.md b/certification/code_walkthrough/INDEX.md
index ecbbf948..a557a69b 100644
--- a/certification/code_walkthrough/INDEX.md
+++ b/certification/code_walkthrough/INDEX.md
@@ -32,5 +32,6 @@ This folder contains one Code Walkthrough Record per in-scope source file, each
 | `fgcore/antennas/pattern_files.py` | [pattern_files.md](pattern_files.md) | 203 | MSI Planet and CSV pattern readers with a line-numbered message for every rejection, dBd-to-dBi conversion and the downward vertical-angle convention; 1 MiB / 100 000-point caps; a mistyped first row of a headerless CSV can be swallowed as a header. |
 | `fgcore/comms/modulation.py` | [comms_modulation.md](comms_modulation.md) | 101 | Bit error rate of eleven modulations (Gray-coded AWGN formulas from Sklar and Proakis, Q(x) from `math.erfc`), the required Eb/N0 by 80-step bisection over -10 to 60 dB, and the signal bandwidth; two known simplifications carry `ponytail:` comments (coding gain as a flat shift of the uncoded curve, bandwidth as rules of thumb), M-PSK and M-QAM are nearest-neighbour approximations clamped at 0.5, and `tests/check_comms_physics.py` checks every table value to 0.02 dB. |
 | `fgcore/comms/link_budget.py`, `links.py`, `report.py` | [comms_link_budget.md](comms_link_budget.md) | 629 | Communication link budget: noise temperature (Pozar), G/T, C/N0, Eb/N0, status and margin, Auto and named transmitter pairing, hop gains through C2's beam gain, bent-pipe and regenerative relays with loop and 8-hop limits, per-receiver error isolation in `result_for`, map lines and the Link Budget text; sector and dangling antennas count as 0 dBi, only the arithmetic is checked in the repository (`links.py` and `report.py` rest on scratchpad verify scripts), and free space only. |
+| `fgcore/comms/jamming.py`, `esm.py` (and the C3b jamming paths in `links.py`, `attachment_detection.py`, `main_window.py`) | [comms_jamming.md](comms_jamming.md) | 282 | Noise jamming, interference and ESM receivers: J in a victim's band (overlap share of the ERP, free-space loss at the victim's frequency), S/(N+J), J/S and burn-through by 60-step bisection (checked against the closed form within 0.5%), comm J0 and I0 added to N0 per hop with "Down: jammed", ESM hits by sensitivity replacing an owner's RWR, the tick order (links and ESM before radars) and the map jam lines; noise jamming only, `system_losses_db` not applied to J, radar pulses not counted as comm interference. |
 
 **Total lines reviewed:** 6,213 across 22 files, every one read and reviewed in full (no excerpting).
diff --git a/certification/code_walkthrough/comms_jamming.md b/certification/code_walkthrough/comms_jamming.md
new file mode 100644
index 00000000..71e751f8
--- /dev/null
+++ b/certification/code_walkthrough/comms_jamming.md
@@ -0,0 +1,86 @@
+# Code Walkthrough: `fgcore/comms/jamming.py`, `fgcore/comms/esm.py` and the C3b jamming paths
+
+**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
+**Lines of code (at time of writing):** 158 (`jamming.py`) + 124 (`esm.py`), plus the C3b additions to `fgcore/comms/links.py`, `fgcore/los/attachment_detection.py` and `fgcore/gui/main_window.py` walked through in §2.5 to §2.9.
+**Requirements traced (if any):** None currently tagged — the `fgcore/comms/` directory post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.
+
+## 1. Purpose and Role
+
+C3b adds noise jamming, co-channel interference and passive ESM receivers to FlightCore (design in `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` §4). A **jammer** is a Transmitter with `role = "jammer"`: it radiates its ERP evenly over a band. Radars and comm receivers in that band collect a share of it as extra noise, which lowers a radar's Detection % and a link's Eb/N0. A **comm transmitter** on another platform in a receiver's band adds interference the same way. An **ESM receiver** is a Receiver with `role = "esm"`: it lists every emitter it can hear above its sensitivity, and on an owner that carries one it replaces the RWR model.
+
+`jamming.py` is the arithmetic: J in a victim's band, S/(N+J), J/S and burn-through range. `esm.py` decides what each ESM receiver hears. `links.py` gains the jammer sources and the comm J/I terms; `attachment_detection.py` applies jamming to radars and gives the radar EIRP an ESM receiver sees; `MainWindow` wires it all into the 1 Hz line-of-sight tick. Sources: Adamy, *EW 101* (J/S, burn-through); Schleher, *Electronic Warfare in the Information Age* (noise jamming in a receiver's band); Skolnik, *Introduction to Radar Systems* (the radar equation); ITU-R P.525 (free-space loss, through the existing `free_space_path_loss_db`). Everything except `MainWindow` is plain Python with no Qt.
+
+Callers: `MainWindow._update_los_readings` (jammer sources per victim owner, radar results with jammers, ESM-driven RWR, jam lines on the map), the results table (J/S, Burn-through, `hears N`) and the Link Budget window (`report.py`'s J/N, I/N and "Jammed by" lines).
+
+## 2. Walkthrough
+
+### 2.1 `jamming.py`: `JammerSource`, `JamTotal`, `dbm_to_mw`, `mw_to_dbm`
+
+- **What it does:** `JammerSource` is one enabled jammer as one victim owner sees it: the jammer's attachment id and owner, the azimuth, elevation and range from the victim to it, its ERP toward the victim, its centre frequency and bandwidth, and `self_protection` (the jammer rides on the radar's own target). `JamTotal` is what one victim collects: the total `j_dbm`, the same power split into `self_mw` and `standoff_mw`, and `by_jammer` (each contributing jammer's own J in dBm). `dbm_to_mw` / `mw_to_dbm` convert between dBm and mW.
+- **Why it's built this way:** The sources are built once per victim owner per tick by `links.jammer_sources` (§2.6); this module never looks at attachments, so its functions can be checked with plain numbers. The self/stand-off split is kept because the two scale differently with range in the burn-through search (§2.3).
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** Several jammers add in linear power (mW), never in dB. Check: two equal jammers give +3.01 dB in `tests/check_comms_physics.py`.
+
+### 2.2 `jammer_dbm()`, `jamming_in_band()`, `jammed_snr()`, `j_to_s_db()`
+
+- **What it does:** `jammer_dbm` is spec 4.2's `J = ERP − FSPL(R, f_victim) + G_victim + 10 log₁₀(overlap ÷ B_j)`. `jamming_in_band(sources, f, B, gain_toward)` loops over the sources, takes each one's overlap with `[f ± B/2]` (`band_overlap_mhz`), skips those with none, reads the victim's gain toward the jammer from `gain_toward(azimuth, elevation)` and adds the powers; it returns None when no source overlaps. `jammed_snr(snr, jn) = snr ÷ (1 + jn)` (linear). `j_to_s_db(j, s) = j − s`.
+- **Why it's built this way:** A noise jammer spreads its ERP evenly over its own band, so a victim receives the fraction `overlap ÷ B_j`; the path loss is taken at the victim's frequency, where that share is received. Returning None for "no jammer in band" lets every caller keep its unjammed result exactly as it was, so the existing Detection % and link numbers are bit-for-bit unchanged without a jammer (the regression baseline confirms it).
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** Check: the spec 4.1 example (70 dBm barrage, 4000 MHz wide, against the Fire-control preset at 50 km: 9500 MHz, 38 dBi, 1 MHz, NF 4 dB) gives J = −74.0 dBm and J/N = 36.0 dB; `jammed_snr` with J/N = 0 returns the SNR unchanged and the Pd is identical.
+
+### 2.3 `burn_through_km()`
+
+- **What it does:** Finds the range R, along the current radar-to-target line, at which Pd under jamming is 0.5. Along that line the unjammed SNR scales as `(R_now ÷ R)⁴` (radar equation), a stand-off jammer's J/N stays constant, and a self-protection jammer's J/N scales as `(R_now ÷ R)²` (one-way path). It bisects 60 times between 1 m (`BURN_THROUGH_MIN_KM`) and twice the unjammed 0.5-Pd range `R_now (SNR_now ÷ SNR_req)^(1/4)`. It returns None when there is no signal or Pd is below 0.5 even at 1 m, and the upper bound when Pd is still at least 0.5 there.
+- **Why it's built this way:** Pd falls monotonically with range (S/(N+J) does), so bisection always converges; 60 halvings take the bracket below a millimetre. A closed form exists only for the pure self-protection case, so the solver is general and the closed form is the check.
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** Check: with J/N ≫ 1 and a self-protection jammer, the solver matches `R_bt = √(Pt·G·σ ÷ (4π·ERP_inband·(S/J)_req))` within 0.5% (Pt 80 dBm, G 38 dBi, σ 5 m², ERP 40 dBm over 10 MHz into a 1 MHz radar: 3.638 km), and a stand-off case gives Pd 0.5 at the solved range. The burn-through is reported even when it is longer than the present range (the radar still detects; the figure says how far out it would lose the target).
+
+### 2.4 `esm.py`: `EsmHit`, `is_esm()`, `esm_owners()`, `_emitter_band()`, `evaluate_esm()`
+
+- **What it does:** `EsmHit` is one emitter an ESM receiver hears (emitter id, owner, received power, "Owner / Name" label). `is_esm` is an enabled Receiver with role "esm"; `esm_owners` lists the owners that carry at least one. `_emitter_band` gives a radiating emitter's centre and width: a radar's frequency and receiver bandwidth (RF values or preset; None for an unknown preset), a jammer's centre and `jammer_bandwidth_mhz`, a comm transmitter's centre and signal bandwidth (a relay only while `link_tick` says "relaying"), None for anything off or not radiating. `evaluate_esm` takes every enabled ESM receiver on every placed owner and every emitter on every *other* placed owner with line of sight. Where the bands overlap it works out `P_r = EIRP toward the ESM + G_r − FSPL(R, f_emitter)` and keeps the emitter when `P_r ≥ sensitivity_dbm`. EIRP: a radar's from the `radar_eirp` callback; a jammer's or comm transmitter's from `links._Evaluator.eirp_toward`. G_r: Simple `gain_dbi`; Complex the antenna's gain toward the emitter at the emitter's frequency, less `line_loss_db`. Hits are sorted loudest first.
+- **Why it's built this way:** A radar's EIRP toward the ESM depends on its antenna, tracking direction and sweep memory, which `MainWindow` holds, so it comes through a callback (§2.8); the comm side reuses the link evaluator so a Complex jammer's ERP toward an ESM is the same number the link budget uses. A jammer counts with its whole ERP (no band scaling), as the spec says. Emitters on the ESM's own owner are not heard (the range would be zero).
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** `esm.py` imports `links._Evaluator` and `links._bandwidth_mhz` (private to `fgcore.comms`, used within the package). Check: the spec 4.6 example (Long-range search, 125 dBm EIRP at 650 km, 1300 MHz) arrives at about −26 dBm on a default ESM; sensitivity is inclusive at the limit; out of band, no line of sight, own owner, a disabled radar and a relay with no input are not heard.
+
+### 2.5 `attachment_detection.py`: radars under jamming
+
+- **What it does:** `radar_rf_value(settings, key)` gives an RF figure from the radar's RF values or its preset. `_sector_gain_dbi` is a sector antenna's gain toward an azimuth: the radar's own gain inside the sector, that gain − `floor_db` outside. `_gain_toward` returns the antenna's gain toward any direction with the beam where the signal is evaluated: sector as above; pattern through `beam_gain` with the beam at the current boresight, or for a held paint of a scanning radar at the paint direction (C2 plan ruling 7); the floor when there is no boresight. `_jammed(base, …)` applies the jammers to an unjammed result: noise `N = −174 + 10 log₁₀(B_Hz) + NF`, J from `jamming_in_band`, the unjammed SNR as the radar computes it (the RF link budget with `system_losses_db`, or the abstract `K·σ ÷ R⁴`), `Pd = Pfa^(1/(1 + SNR ÷ (1 + J/N)))`, J/S (S being the RF received power or, abstract, `N + 10 log₁₀ SNR`), the burn-through range and `jammed_by` (jammers whose own J is above N). A radar that detects without jamming but not with it gets reason `REASON_JAMMED = "jammed"`. `radar_detects` and `radar_result` take `jammers=()` and pass the boresight and track along; with no jammers they return early, unchanged.
+- **Why it's built this way:** Jamming is applied on top of the existing result, so the unjammed code path (and its numbers) is untouched. `system_losses_db` is a lumped transmit-and-receive loss in the radar equation; the spec keeps it off J (documented).
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** The radar's `AttachmentResult` / `AttachmentReadout` gain `js_db`, `burn_through_km` and `jammed_by` (defaults None, None, ()). Check: a jammer cuts Detection % and removing it restores the exact value (the tick probe); a jammer outside a sector antenna is 40 dB down and, below N, is not listed in `jammed_by`.
+
+### 2.6 `attachment_detection.py`: `rwr_rel_db()` and `radar_eirp_toward_dbm()`
+
+- **What it does:** `rwr_result` was split so its gain logic is reusable: `rwr_rel_db(...)` returns the radar's gain toward a receiver relative to peak — the higher of the current beam and the held sweep paint for a scanning radar — on the same `SweepTracker` key `("rwr", radar.id, receiver_key)`. `radar_eirp_toward_dbm(...)` is an ESM receiver's view of a radar: None for a radar that is off or has an unknown preset; sector (or no) antenna: power + `_sector_gain_dbi`; pattern antenna: power + peak + `rwr_rel_db` (or − `floor_db` when that is None).
+- **Why it's built this way:** An owner with an ESM receiver replaces its RWR with the ESM, so the ESM must see a scanning radar exactly as the RWR did; sharing `rwr_rel_db` and the tracker key means the sweep memory is read once per radar and receiver per tick, whichever path reads it.
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** `MainWindow` skips `rwr_result` for an owner with an ESM receiver, so the tracker is never updated twice for one key in one tick (a second update at the same time would also be harmless).
+
+### 2.7 `links.py`: comm jamming and interference
+
+- **What it does:** `HopResult` gains `jn_db`, `in_db`, `jammed_by` and the property `effective_cn0_dbhz` (`C/(N0 + J0 + I0)`, exactly `cn0_dbhz` when both are None); `LinkResult` gains `margin_clear_db`; `LinkTick` gains `jam_lines` (one `JamLine(from_owner, to_owner)` per jammer owner and jammed receiver owner) and `esm` (filled by `MainWindow`). `_Evaluator.eirp_toward` and `gt_toward` are factored out of `hop` (numbers identical). `jammer_sources(victim_owner, target_owner)` lists every enabled jammer on another placed owner with line of sight to the victim, with its ERP toward it, and marks those on the radar target's owner as self-protection; the module-level `jammer_sources(...)` wraps it for `MainWindow`. `interference(receiver, f, B, chain_ids)` adds, in the receiver's band, each in-band jammer (to J) and each other comm transmitter not on the linked chain, a relay only while it is sending (to I): `EIRP − FSPL + G/T toward it + 198.6 + 10 log₁₀(overlap ÷ B_src) − 10 log₁₀ B_rx`, i.e. its share of the receiver's noise. `_combine` applies it to every hop (band: the hop receiver's manual bandwidth, or the transmitter's signal bandwidth in automatic mode), combines the effective C/N0, and also works out the margin without J and I; a link whose margin is negative only because of them, with a jammer on any hop, is Down with reason `"jammed"`. `relay_input` now ignores ESM receivers; jammers report `"jamming"` or `"off"`.
+- **Why it's built this way:** J0 and I0 are noise densities, so they add to N0 and every later formula (Eb/N0, margin, BER, C/N) carries them without change. A Simple receiver has no antenna, so its G/T toward a jammer is the same as toward its transmitter (omni-shaped, spec 4.5).
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** Interference from a relay that depends on another receiver's result follows the same evaluation order as Auto pairing, so in a layout where two relays feed each other the result can depend on owner order (as in `comms_link_budget.md` §2.8). Radar pulses are not counted as interference to comm receivers (documented). Check: J/N matches the hand formula to 1e-9, a half-overlapping spot jammer is 3.01 dB below a full one, a dish's floor hears a jammer 10 dB below an omni, the link's own chain is never its own interference, and with no jammer every number equals C3a's.
+
+### 2.8 `MainWindow._update_los_readings()`: the tick
+
+- **What it does:** After the platforms' end states are known it builds `owners` (None = SUT) and one memoised `line_of_sight` callback (`_owner_line_of_sight`: Az-El mask for a ground or sea platform, straight line otherwise). It then evaluates the comm links and the ESM receivers *before* the radars (`_update_comm_links`, which also fills `LinkTick.esm` and returns each ESM owner's heard emitter ids). In the radar loop, each platform's radars get `jammer_sources(…, victim = platform, target = SUT)` and the SUT's radars get `jammer_sources(…, victim = SUT, target = platform)`. The SUT RWR column, its blips and the RWR scope come from the SUT's ESM receivers when it has an enabled one (`attachment.id in esm_heard[None]`), else from `rwr_result` as before. The Emitter RWR column of a platform with an ESM receiver is "any of them hears a SUT radar". After the loop `_push_comm_lines` draws the comm lines plus one dotted purple line per (jammer owner, victim owner) pair, from both the comm results and the radars' `jammed_by`, and emits `comm_links_updated`.
+- **Why it's built this way:** The ESM results must exist before the radar loop reads them, and the comm links have no data dependency on the radars, so moving them first costs nothing. A failure in the comm or ESM evaluation is still logged once and clears the links; ESM owners then fall back to the RWR model for that tick.
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** The RWR replacement uses only the radars an ESM hears (RWR is radar warning); jammers and comm transmitters an ESM hears appear in its `hears N` row. A radar's ESM EIRP goes through `_evaluate_attachment`, so a radar whose values the maths can't take is skipped, not fatal. Check (tick probe): a self-protection jammer on the SUT cuts the Fire-control radar's Detection % from 0.99999 to 0.94 with J/S −23.5 dB and burn-through 67.6 km, and removing it restores the exact value. A deaf ESM on the SUT turns SUT RWR to No and removing it restores the RWR model's value. 20 transmitters × 20 receivers + 5 jammers add about 17 ms to the tick (limit 50 ms).
+
+### 2.9 Results table, forms, Insert and report
+
+- **What it does:** The Emitters table appends **J/S (dB)** and **Burn-through (km)** (filled on a platform radar's row while a jammer is in its band, "--" otherwise); a jammer row's Link reads "jamming"; an ESM row's Link reads `hears N` with a tooltip of "Owner / Name (P_r dBm)" lines, and double-clicking it opens Properties (no Link Budget). The Transmitter form's Basic page gains Role, Technique and Bandwidth (picking a technique sets its default width; switching to jammer turns Relay of off) and the Receiver form's gains Role, Sensitivity, the frequency range and Gain; `PropertiesWindow.set_page_hidden` hides a jammer's Signal and Relay pages and an ESM receiver's Link and Performance pages. Insert Object, the Insert menu, the Object Browser and the Attachments page offer **Jammer** (a Transmitter with role jammer, from `default_jammer`). The Link Budget text adds per hop J/N, I/N, C/(N0+J0+I0) and "Jammed by", and end to end C/(N+J+I) and the margin without J and I.
+- **Why it's built this way:** Columns are appended at the end so every existing column index stays put (as for C2 and C3a). ESM receivers are made by inserting a Receiver and switching its role (the spec asks only for Add Jammer).
+- **Requirement trace:** Not explicitly tagged.
+- **Observations:** J/S and burn-through appear only on platform radar rows; the SUT's own radars have no rows (C3a plan ruling 5).
+
+## 3. Known simplifications
+
+- Noise jamming only (barrage and spot share the maths); no deception, no sidelobe cancellation, no frequency agility.
+- Free space only, as for the links.
+- `system_losses_db` is not applied to J.
+- Radar pulses are not interference to comm receivers.
+- An ESM receiver's sensitivity is a single threshold; there is no pulse detection, direction finding accuracy or dwell model.
diff --git a/docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md b/docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md
new file mode 100644
index 00000000..e4838ece
--- /dev/null
+++ b/docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md
@@ -0,0 +1,28 @@
+# Jamming and ESM C3b - live checks in FlightGear
+
+Run with FlightGear started from FlightCore, a scenario open, the SUT airborne. Jamming, interference and ESM are worked out on the 1 Hz line-of-sight tick, so give each change a few seconds. Read results in the Emitters dock: **J/S (dB)** and **Burn-through (km)** are the last two columns, **Link** is just before them.
+
+1. **Self-protection jammer against a radar.**
+   - Setup: a Facility with a Fire-control radar about 20 km from the SUT. On the SUT: Insert > Jammer... > Insert Default (70 dBm barrage, 8-12 GHz).
+   - Expected: the Facility's Detection % drops (about 94% at 20 km); its radar row shows a J/S value and a Burn-through value; the SUT row lists the jammer with Link **jamming**; a dotted purple line joins the SUT and the Facility on the 2D map. Untick the jammer (Object Browser > Transmitting): Detection % returns to exactly its old value and the purple line goes.
+2. **Stand-off jammer and burn-through.**
+   - Setup: move the jammer to a second Facility 30 km from the radar (Insert > Jammer... on that Facility; remove the SUT's).
+   - Expected: fly toward the radar; Detection % rises again once the SUT is inside the Burn-through range shown on the radar row.
+3. **Spot jammer.**
+   - Action: open the jammer's Properties, set Technique to **Spot** (Bandwidth becomes 10 MHz) and Frequency to 9500 MHz.
+   - Expected: J/S rises by about 26 dB (the same power in a band 400 times narrower); setting Frequency to 9600 MHz moves it out of the radar's band and J/S reads "--".
+4. **Comm link jammed.**
+   - Setup: the C3a default pair (Transmitter and Receiver on two Facilities 50 km apart, Up). On a third Facility near the receiver: a jammer at 1000 MHz, Spot, 10 MHz.
+   - Expected: the receiver's Link reads **Down: jammed**; its Link Budget window shows Jamming J/N, C/(N0+J0+I0), "Jammed by" naming the jammer, and "Margin without J and I" still positive; a dotted purple line joins the jammer and the receiver. Removing the jammer brings the link back Up with the same margin as before.
+5. **Interference.**
+   - Setup: a second default Transmitter (1000 MHz) on another Facility near the receiver of check 4, no jammer.
+   - Expected: the receiver's margin drops; the Link Budget window shows Interference I/N and C/(N+J+I); no "Jammed by" line.
+6. **ESM receiver on the SUT.**
+   - Setup: on the SUT, Insert > Receiver... > Insert Default, then in its Properties set Role to **ESM** (the Link and Performance pages disappear).
+   - Expected: the ESM row reads **hears N**, its tooltip listing each radar, jammer and transmitter it hears with the received power; SUT RWR and the RWR scope now follow the ESM (radars are heard much further out than with the old intercept ranges, out to the radio horizon). Set Sensitivity to 0 dBm: SUT RWR reads No and the RWR blips go. Delete the ESM: SUT RWR returns to its old values.
+7. **ESM on a platform.**
+   - Setup: a Facility with an ESM receiver (as in 6) and the SUT's default radar.
+   - Expected: the Facility's Emitter RWR column follows its ESM receiver (Yes while it hears the SUT radar).
+8. **Scenario round trip.**
+   - Action: Scenario > Save, close, reopen.
+   - Expected: every jammer (technique, bandwidth) and ESM receiver (sensitivity, range, gain) is back with the same readings; View > **Show Comm Links** hides the purple lines with the comm lines.
diff --git a/progress/HOW_TO_USE.md b/progress/HOW_TO_USE.md
index 1d84af5f..d24d8d7f 100644
--- a/progress/HOW_TO_USE.md
+++ b/progress/HOW_TO_USE.md
@@ -2144,7 +2144,7 @@ At the right-hand end of the Emitters table:
 - **Margin (dB)** - Eb/N0 minus the Eb/N0 the Target BER needs.
 - **Link** - **Up**, **Marginal**, **Down**, or **Down: <reason>** (off, no
   transmitter, terrain, relay input down, relay input missing, relay loop,
-  invalid values).
+  invalid values, jammed).
 
 Transmitters show their state in the Link column: **transmitting**, **relaying**,
 **no input** (a relay whose input is Down) or **off**. When the SUT carries a
@@ -2188,10 +2188,91 @@ page shows **Range at 0 dB margin** as "--" for a relayed chain. It refreshes ev
 text on the clipboard. Each receiver has its own window; deleting the receiver
 or its platform closes it.
 
+### Jamming
+
+A **Jammer** is a Transmitter that sends noise over a band instead of data.
+Radars and receivers whose band it covers hear that noise on top of their own,
+which lowers a radar's Detection % and a link's margin.
+
+- **Adding one:** Insert > **Jammer...**, the Object Browser's **Insert
+  Jammer**, or **Add Jammer** on a platform's Attachments page. Or set an
+  existing Transmitter's **Role** to **Jammer** on its Basic page. A jammer has
+  no Signal or Relay page.
+- **Insert Default:** a Simple barrage jammer, 70 dBm ERP, centred on 10,000
+  MHz and 4000 MHz wide (8-12 GHz, the band of the Fire-control and
+  Short-range acquisition radars).
+- **Technique:** **Barrage** spreads the power over a wide band, **Spot** puts
+  it into a narrow one. Picking one sets its default **Bandwidth** (4000 MHz or
+  10 MHz); you can then type any width. The narrower the band, the more of the
+  power lands in a victim inside it.
+- **Simple or Complex**, as for any transmitter: Simple uses the ERP in every
+  direction; Complex builds it from power, line loss and the antenna's gain
+  toward each victim.
+- A jammer on a platform only affects victims it has line of sight to, and
+  never radars or receivers on its own platform.
+
+**Radars.** Two more columns at the right-hand end of the Emitters table fill
+on a platform radar's row while a jammer is in its band:
+
+- **J/S (dB)** - jamming power over the SUT's echo in the radar's receiver
+  (positive = the jamming is stronger).
+- **Burn-through (km)** - the range from the radar at which the SUT's echo
+  would be strong enough again for a 50% Detection %. A jammer carried by the
+  SUT itself moves with it; any other jammer stays where it is.
+
+A radar that would detect the SUT without the jamming but doesn't with it
+gives the reason "jammed" in its tooltip. The SUT's own radars are jammed too
+(their effect shows in **SUT detects**).
+
+**Links.** A jammer in a receiver's band adds to its noise on every hop; so
+does any other transmitter on another platform whose signal falls in the band
+(**interference**). A link whose margin is negative only because of them reads
+**Down: jammed**. Its Link Budget window then shows **Jamming J/N**,
+**Interference I/N**, **C/(N0+J0+I0)** and **Jammed by** for each hop, and
+**Margin without J and I** and **C/(N+J+I)** end to end.
+
+**Map.** A thin dotted purple line joins each jammer to each platform it jams
+(jamming above the victim's own noise). **View > Show Comm Links** shows or
+hides these with the link lines.
+
+### ESM receivers
+
+An **ESM receiver** listens for every radar, jammer and transmitter in a
+frequency range and lists what it hears.
+
+- **Adding one:** insert a Receiver, then set its **Role** to **ESM** on the
+  Basic page. Its fields: **Sensitivity (dBm)** (the weakest signal it hears),
+  **Lowest** and **Highest frequency (MHz)**, and for a Simple receiver its
+  **Gain (dBi)** in every direction (Complex uses its Antenna page and line
+  loss). An ESM receiver has no Link or Performance page.
+- **Defaults** for a receiver switched to ESM: -65 dBm, 500-18,000 MHz, 0 dBi.
+- **What it hears:** an emitter on another platform with line of sight, whose
+  band overlaps the ESM's range, arriving at or above the sensitivity
+  (transmitted power and antenna gain toward the ESM, less the free-space
+  loss). A scanning radar is heard at the higher of its current beam and its
+  last sweep across the ESM. A relay transmitter counts only while it is
+  relaying.
+- **In the table:** the ESM row's Link column reads **hears N**; hover over it
+  for the list, loudest first, as "Platform / Name (power dBm)".
+  Double-clicking an ESM row opens its Properties.
+- **It replaces the RWR:** a platform, or the SUT, with at least one enabled
+  ESM receiver takes its RWR from them (any one hearing a radar = heard).
+  **SUT RWR**, **Emitter RWR**, the RWR scope and the RWR blips on the map all
+  follow the ESM instead of the old intercept ranges. Without an ESM receiver
+  nothing changes.
+- **Expect long ranges.** A default ESM hears the radar presets' main beams
+  far beyond the old intercept ranges, usually out to the radio horizon (for
+  example a Long-range search radar at 650 km arrives at about -26 dBm). That
+  is what the physics gives: a radar's own signal is far stronger at a
+  listener than the faint echo it receives back.
+
 ### Limits
 
 - **Free space only:** no rain, atmosphere, polarisation or multipath are
   modelled.
+- Jamming is **noise jamming** only (no deception), and radar pulses are not
+  counted as interference to comm receivers. A radar's system losses are not
+  applied to the jamming it receives.
 - Links are worked out **only while FlightGear is connected** (the SUT must be
   sending its position). Before that, the new columns read "--".
 - A sector antenna linked to a comm radio counts as 0 dBi.
diff --git a/progress/PROGRESS_LOG.md b/progress/PROGRESS_LOG.md
index 04062df0..937993a8 100644
--- a/progress/PROGRESS_LOG.md
+++ b/progress/PROGRESS_LOG.md
@@ -7,6 +7,28 @@ Link" through session 9; renamed to FlightCore in session 10.)
 
 ---
 
+## 2026-12-14 (session 115) - Jamming, interference and ESM receivers (sub-project C3b of 5)
+
+Branch `feature/jamming-c3b` (plan `docs/superpowers/plans/2026-12-14-jamming-esm-c3b.md`, spec `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` section 4 and the C3b parts of sections 6 and 7), built task by task with a review after each. **Not yet merged. The live checklist (`docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md`) has not been run yet.** A Transmitter can now be a noise jammer and a Receiver an ESM receiver.
+
+1. **Jamming maths:** new `fgcore/comms/jamming.py` (J in a victim's band, S/(N+J), J/S, burn-through by bisection), checked in `tests/check_comms_physics.py` against the spec 4.1 example and the closed-form burn-through.
+2. **Model:** roles `jammer` and `esm`, technique and jamming bandwidth, ESM sensitivity, frequency range and gain, `default_jammer`; scenario version 4 unchanged (the new fields have defaults).
+3. **Radars under jamming:** `radar_detects`/`radar_result` take jammer sources; J/S, burn-through and `jammed_by` on the readout; reason "jammed"; `rwr_rel_db` and `radar_eirp_toward_dbm` for ESM.
+4. **Comm jamming and interference:** J0 and I0 per hop in `links.py`, "Down: jammed", margin without J and I, jam lines, jammer sources.
+5. **ESM:** new `fgcore/comms/esm.py` (what each ESM receiver hears).
+6. **Tick:** links and ESM evaluated before radars over one memoised line-of-sight callback; ESM replaces an owner's RWR; dotted purple jam lines on the map.
+7. **Results table:** J/S (dB) and Burn-through (km) columns appended; jammer rows "jamming"; ESM rows "hears N" with the list as tooltip.
+8. **Forms:** Role on the Transmitter and Receiver Basic pages, technique/bandwidth and ESM fields, pages hidden by role.
+9. **Insert:** Jammer in Insert Object, the Insert menu, the Object Browser and the Attachments page.
+10. **Link Budget:** J/N, I/N, C/(N0+J0+I0), "Jammed by", margin without J and I, C/(N+J+I).
+11. **Docs and regression** (this entry): HOW_TO_USE sections "Jamming" and "ESM receivers", walkthrough `comms_jamming.md` (added to INDEX), live checklist, full regression.
+
+**Rulings in force:** ESM receivers are made by switching a Receiver's role (only Add Jammer is a menu entry); an owner's RWR from its ESM counts radars only (jammers and transmitters an ESM hears show in its `hears N` list); J/S and burn-through appear on platform radar rows only (the SUT's radars have no rows); emitters on an ESM's own owner are not heard; a relay counts as interference or as an ESM emitter only while it is sending.
+
+**Test-side updates:** `verify_comm_model_c3t2.py` (role "decoy" instead of the now-valid "jammer"/"esm"), `verify_comm_results_c3t6.py` (two more columns at the end) and `verify_comm_insert_c3t9.py` (ATTACHED_TYPES rows carry a role; Jammer added), in their scratchpad copies only. `verify_insert_object_t15.py` already failed on master before C3b (it still expects C2's 3 attached types) and is left out of the regression list. No regression otherwise: `REGRESSION_OK` against the pre-change baseline (existing Detection %, Signal, RWR and EOIR numbers are unchanged with no jammer or ESM).
+
+---
+
 ## 2026-12-12 (session 114) - Communication links: Transmitters and Receivers (sub-project C3a of 5)
 
 Branch `feature/comm-links-c3a`, commits `ff9e3a5c..HEAD` (plan `docs/superpowers/plans/2026-12-12-comm-links-c3a.md`, spec `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` sections 1-3, 6, 7), built task by task with a review after each. **Not yet merged. A final-review fix wave then corrected the Link Budget figures of mixed regenerative chains and added the EIRP/G/T inputs, made Auto skip dead relays, isolated comm-link failures from the rest of the tick and logged dangling references, and added `tests/check_comms_links.py`. The live checklist (`docs/superpowers/plans/2026-12-12-comm-links-c3a-live-checklist.md`) has not been run yet.** Any platform, and the SUT, can now carry a Transmitter and a Receiver; FlightCore works out the link between them.
```

```bash
git apply --whitespace=nowarn "$SCRATCH/c3bdraft/patches/task11.patch"
git diff
```

Read every doc against the code as committed in Tasks 1 to 10. In particular, check function names, field names, defaults (70 dBm ERP, 10000 MHz, 4000/10 MHz, −65 dBm, 500 to 18000 MHz, 0 dBi) and the column names. If review fixes changed anything, edit the doc to match and say so in your report.

The PROGRESS_LOG entry's date and session number are the ones this plan was written with. If the log's top entry is already later, change them to the next session number and today's date.

- [ ] **Step 2: Full regression**

From the worktree root, in bash:

```bash
for s in verify_comm_model_c3t2.py verify_links_c3t3.py verify_link_budget_report_c3t3.py verify_comm_storage_c3t4.py verify_comm_tick_c3t5.py verify_comm_results_c3t6.py verify_comm_forms_c3t7.py verify_comm_properties_c3t8.py verify_comm_insert_c3t9.py verify_link_budget_window_c3t10.py verify_attachment_model_c1t1.py verify_attachment_detection_c1t2.py verify_attachment_storage_c1t3.py verify_los_attachments_c1t4.py verify_scenario_v2_c1t5.py verify_results_tree_c1t6.py verify_attachment_forms_c1t7.py verify_attachment_properties_c1t8.py verify_browser_library_c1t9.py verify_insert_attachments_c1t10.py verify_wedges_library_c1t11.py verify_flat_fields_removed_c1t12.py verify_final_fixes_c1.py verify_antenna_model_c2t1.py verify_patterns_c2t2.py verify_scan_c2t3.py verify_pattern_files_c2t4.py verify_antenna_detection_c2t5.py verify_tick_antennas_c2t6.py verify_antenna_links_c2t7.py verify_antenna_form_c2t8.py verify_antenna_properties_c2t9.py verify_insert_antenna_c2t10.py verify_results_gain_c2t11.py verify_final_fixes_c2.py verify_workspace_smoke_t16.py; do cp "$SCRATCH/$s" . && echo "$s: $(python "$s" 2>&1 | tail -1)"; rm -f "$s"; done
for s in verify_jam_model_c3b2.py verify_radar_jamming_c3b3.py verify_comm_jamming_c3b4.py verify_esm_c3b5.py verify_tick_jamming_c3b6.py verify_results_c3b7.py verify_jam_forms_c3b8.py verify_jam_insert_c3b9.py verify_jam_report_c3b10.py; do cp "$SCRATCH/c3bdraft/$s" . && echo "$s: $(python "$s" 2>&1 | tail -1)"; rm -f "$s"; done
python tests/check_comms_physics.py
python tests/check_comms_links.py
```

Then run the regression check from Task 1 Step 1.

Expected:
- all 45 scripts print `ALL_CHECKS_PASSED`;
- then `COMMS_PHYSICS_OK`, `COMMS_LINKS_OK` and `REGRESSION_OK`.

`verify_final_fixes_c1.py` prints "FAILED: []" before its last line; that is its normal output. `verify_insert_object_t15.py` already fails on master and is not in this list. Record every script's last line in your report.

- [ ] **Step 3: Graph and commit**

Run `graphify update .`. It has failed in several earlier sessions (a segfault, or a silent no-op). If it fails, say so in the report and carry on; never commit `graphify-out/cache/`.

```bash
git add certification/code_walkthrough/comms_jamming.md certification/code_walkthrough/INDEX.md progress/HOW_TO_USE.md progress/PROGRESS_LOG.md docs/superpowers/plans/2026-12-14-jamming-c3b-live-checklist.md
git commit -m "docs(jamming): C3b walkthrough, user guide sections, live checklist, progress log

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

If `graphify update .` changed tracked files under `graphify-out/` other than `cache/`, commit them in a separate commit: `chore(graphify): refresh graph after C3b`.
