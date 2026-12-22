# Code Walkthrough: `fgcore/comms/link_budget.py`, `fgcore/comms/links.py`, `fgcore/comms/report.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 95 (`link_budget.py`) + 443 (`links.py`) + 91 (`report.py`) = 629 when first written, plus the 19 lines E3 added to `links.py` (see the last section)
**Requirements traced (if any):** None currently tagged — the `fgcore/comms/` directory post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

Together the three files turn Transmitters and Receivers into a link result (design in `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` §§2.1 to 2.10 and 3.5). `link_budget.py` is the arithmetic: noise temperature, G/T, C/N0, Eb/N0, C/N, status, relay combination, band overlap. `links.py` decides, once per tick, which transmitter each Receiver hears, works out each hop's gains and path loss, follows relays and produces the `LinkTick` that the results table, the map and the Link Budget window read. `report.py` writes one receiver's result as the Link Budget window's text. Formulas follow Pozar (*Microwave Engineering*), Sklar and ITU-R P.525 (free-space path loss, through the existing `free_space_path_loss_db`); the BER side is in `comms_modulation.md`. All three are plain Python with no Qt. `evaluate_links` is pure: `MainWindow` passes in the owners' end states, their attachments, a line-of-sight callback and the scenario time.

Callers: `MainWindow` (the 1 Hz line-of-sight tick; map lines through `CommLinkLine`; the Link Budget window through `link_budget_text`), the results table (`status_text`, `format_ber`) and the Receiver Performance panel (`system_temperature_k`, `g_over_t_dbk`, `range_at_zero_margin_km`).

## 2. Walkthrough

### 2.1 `link_budget.py` constants and `system_temperature_k()`

- **What it does:** `BOLTZMANN_DBM_PER_K_HZ = -198.6` (−228.6 dBW/K/Hz + 30), `T0_K = 290.0`, and the status strings `STATUS_UP`, `STATUS_MARGINAL`, `STATUS_DOWN`. `system_temperature_k` returns `T_sys = T_a + T0 (L − 1) + L · T0 (F − 1)` for an antenna at temperature T_a feeding a line of loss L and then a receiver of noise figure F (L and F as linear ratios from dB).
- **Why it's built this way:** This is the cascade of a lossy line at T0 followed by a receiver, referred to the antenna terminal (Pozar, noise chapter). The line loss is counted here, in the noise, and is therefore not also subtracted from the signal (see §2.6).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Check: `tests/check_comms_physics.py` asserts NF 3 dB, no line loss and a 290 K antenna gives 290 + 290 (10^0.3 − 1) = 578.6 K, and that a 2 dB line adds `T0 (L − 1)` and scales the receiver term by L, to 1e-9.

### 2.2 `g_over_t_dbk()`, `cn0_dbhz()`, `ebno_from_cn0_db()`, `cn_from_cn0_db()`

- **What it does:** `G/T = G_dBi − 10 log₁₀ T_sys`. `C/N0 = EIRP − path loss + G/T − k` (dBm, dB, dB/K, with k = −198.6 dBm/K/Hz). `Eb/N0 = C/N0 − 10 log₁₀ R_b`. `C/N = C/N0 − 10 log₁₀ B`.
- **Why it's built this way:** The standard link equation (Sklar ch. 5), with powers in dBm so the Boltzmann constant carries the +30 dB.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `ebno_from_cn0_db` and `cn_from_cn0_db` raise `ValueError` for a data rate or bandwidth at or below zero (a `log10` domain error); the attachment validators keep the fields positive, and `result_for` (§2.9) catches it anyway. Check: the default pair at 100 km (EIRP 50 dBm, G/T −28 dB/K, 1000 MHz, 1 Mbit/s QPSK) gives path loss 132.44 dB, C/N0 88.16 dB-Hz and a margin of 17.63 dB over the 10.53 dB BER-1e-6 requirement, each to 0.01–0.02 dB; the live checklist's "23.6 dB at 50 km" is the same figure plus 6.02 dB for half the range.

### 2.3 `link_status()`, `range_at_zero_margin_km()`

- **What it does:** `link_status(margin, marginal_below)` returns Up when `margin >= marginal_below`, Marginal when `0 <= margin < marginal_below`, Down when the margin is negative. `range_at_zero_margin_km(range, margin)` is `range × 10^(margin/20)`.
- **Why it's built this way:** Free-space path loss grows 20 dB per decade of range, so a margin of m dB is spent after the range grows by 10^(m/20). The Performance page uses it to quote "Range at 0 dB margin".
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Check: Up at 3.0 margin with a 3.0 threshold (the boundary is inclusive), Marginal at 2.0 and 0.0, Down at −0.1; a 20 dB margin at 100 km gives 1000 km. The range figure assumes free space with the same antenna gains; with a tracked or scanned antenna the real answer moves, and the Performance page presents it as an estimate (the Task 7 review noted that on a multi-hop link it mixes the end-to-end margin with the last hop's range).

### 2.4 `combine_bent_pipe_cn0_db()`, `combine_regenerative_ber()`

- **What it does:** Bent pipe: each hop's noise adds, so `1/(C/N0)_end = Σ 1/(C/N0)_hop` in linear terms; the function sums `10^(−x/10)` and returns `−10 log₁₀` of the sum. Regenerative: the BERs of the segments fold pairwise, `p = p_total (1 − p_i) + p_i (1 − p_total)` starting from 0 (a bit arrives wrong when an odd number of segments flip it).
- **Why it's built this way:** An amplify-and-forward relay re-sends its input noise with the signal, so the inverse C/N0 values add (Sklar ch. 5); a decode-and-forward relay restores the bit stream, so only bit-flip probabilities combine.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `combine_bent_pipe_cn0_db([])` raises (`log10(0)`); the caller always passes at least one hop. Check: two equal hops lose 10 log₁₀ 2 = 3.01 dB, one hop returns its own value, `[1e-6, 1e-6]` folds to 2e-6 − 2e-12 and `[0.5, 0.5]` stays exactly 0.5.

### 2.5 `band_overlap_mhz()`

- **What it does:** The overlap, in MHz, of two bands given as centre and full width: `max(0, min(upper edges) − max(lower edges))`. Bands that only touch give 0.
- **Why it's built this way:** Used by Auto pairing for a receiver with a manual bandwidth (§2.8).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Check: full overlap (2.0), partial (1.0), none (0.0) and touching edges (0.0).

### 2.6 `links.py` data classes and constants

- **What it does:** `HopResult` holds one transmitter-to-receiver hop (owners, ids, range, frequency, EIRP, antenna gains (None for a Simple end), path loss, received isotropic power, `tsys_k`, G/T, `carrier_dbm`, C/N0 and the terrain-visible flag, then the inputs behind EIRP and G/T for the Link Budget text: `power_dbm` and `tx_line_loss_db` (None for a Simple transmitter), `antenna_temp_k` and `noise_figure_db` (None unless the receiver is Complex in noise-figure mode) and `rx_line_loss_db` (None for a Simple receiver)). `LinkResult` (which also carries `target_ber`) holds one receiver's status, reason, hops and end-to-end figures. `LinkLine` is one map line. `LinkTick` carries `results` (by receiver id), `transmitters` (a status text by transmitter id), `lines` and `invalid_ids`. The reasons are `REASON_OFF = "off"`, `"no transmitter"`, `"terrain"`, `"relay input down"`, `"relay input missing"`, `"relay loop"` and `"invalid values"`; the transmitter statuses are `"transmitting"`, `"relaying"`, `"no input"`, `"off"`; `MAX_HOPS = 8`. `owner_key("sut" | "marker:<id>")` gives None or the id (ValueError for anything else) and `owner_ref` is its inverse; `_bandwidth_mhz` is a transmitter's own occupied bandwidth.
- **Why it's built this way:** Owners are keyed as in `MainWindow._attachments_by_owner` (None for the SUT), so no translation layer is needed. The reason strings are the text the Link column shows after "Down: ".
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `link_from` stores its owner as a `save_id` reference (plan ruling 2), so a scenario load re-maps it with the same table as sensor targets; an owner the file did not contain becomes `marker:0` and shows "no transmitter" (never silently re-targeted).

### 2.7 `_Evaluator.visible()`, `antenna_gain_dbi()`

- **What it does:** `visible` asks the line-of-sight callback once per unordered owner pair per tick (memo `los_memo`, key `frozenset`); two attachments on one owner always see each other. `antenna_gain_dbi` resolves the attachment's antenna (`resolve_antenna`: embedded, or the named Antenna on the owner) and returns C2's `beam_gain(...)` toward the other end at the antenna's present pointing: fixed, rotating, sector scan, or tracking its `target_ref` (the tracking branch finds the tracked end state with `owner_key`, and `antenna_boresight` gives the boresight). Three cases return something other than a pattern value: a dangling link or a legacy sector antenna (`MODEL_SECTOR`) gives 0.0 dBi (plan ruling 3: a sector has no gain of its own); a tracking antenna whose target is not placed this tick has no boresight and returns `peak_gain_dbi(antenna, frequency) − antenna.floor_db`, as C2's radars do.
- **Why it's built this way:** Reusing C2's `beam_gain` and `antenna_boresight` means a comm antenna and a radar antenna with the same settings have the same gain toward the same direction. A comm antenna's own `frequency_mhz` is None (plan ruling 12), so the transmitter's or receiver's frequency is passed in.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The sector 0 dBi case is a documented simplification rather than an error; the user sees it nowhere in the Link Budget text beyond "0.00 dBi". A tracked target that is the antenna's own owner (`target is observer`) is treated as no track.

### 2.8 `_Evaluator.hop()`, `find_transmitter()`, `auto_transmitter()`

- **What it does:** `hop` returns None unless both owners are placed this tick. The range comes from `target_az_el_range`. For a **Simple** transmitter `EIRP = eirp_dbm`; for a **Complex** one `EIRP = power_dbm − line_loss_db + antenna gain toward the receiver`. Path loss is `free_space_path_loss_db(range_km, frequency)` (ITU-R P.525), received isotropic power `RIP = EIRP − path loss`. For a **Simple** receiver `G/T = gt_dbk`. For a **Complex** receiver the antenna gain toward the transmitter is computed, `carrier = RIP + G_rx − line loss`, and in the noise-figure mode `T_sys = system_temperature_k(antenna temperature, line loss, noise figure)` with `G/T = g_over_t_dbk(G_rx, T_sys)`; in the explicit-T_sys mode `G/T = g_over_t_dbk(G_rx − line loss, T_sys)`. This is where the line loss is treated differently in the two modes: in the noise-figure mode it is already inside `system_temperature_k`, so it is not subtracted from the gain, and in the explicit-T_sys mode the user's temperature does not contain it, so it is subtracted from the gain.
  `find_transmitter(owner, name)` returns the comm transmitter of that name on that owner. `auto_transmitter` is **Auto pairing**: among enabled comm transmitters on other placed owners it keeps those whose band reaches the receiver (with an automatic receiver bandwidth: `|f_rx − f_tx| < transmitter bandwidth / 2`; with a manual one: `band_overlap_mhz(f_tx, bandwidth_tx, f_rx, bandwidth_rx) > 0`) and picks the maximum of the pair `(visible, C/N0)`. A relay transmitter is a candidate only while it has something to send: its input receiver (`relay_input`) is evaluated, and the relay is skipped when that receiver is missing, Down, without hops, already `MAX_HOPS` long, or fed through the very receiver being paired (so Auto never picks a dead relay or builds a loop). A relay input whose answer depended on a loop being excluded is kept only provisionally (`provisional`, `loop_hits`) until the outermost receiver finishes, so no loop-dependent result is memoised. Among the remaining candidates a visible hop always beats a blocked one, and ties keep the first in owner then attachment order. Known limitation: when two Auto receivers can each relay from the other, the receiver evaluated first is memoised with its direct path and the second one may then pick a two-hop chain through it, so which of the two relays through the other follows the (stable) owner and attachment order. The result is the same every tick for a given scenario; spec §2.8/§2.9 define no rule for this case.
- **Why it's built this way:** Pairing by strongest hop, with line of sight first, gives the "strongest in band" behaviour the form promises and keeps a blocked-but-loud transmitter from hiding a quiet visible one. Each candidate's band width is its own modulation-and-rate bandwidth (`_bandwidth_mhz`, plan ruling 7).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The bandwidth rule it relies on is the known `ponytail:` simplification of `signal_bandwidth_hz` (`comms_modulation.md` §2.6). The Auto-chosen hop is computed twice (once in `auto_transmitter`, once in `_compute`); negligible cost. Dangling and sector antenna links are 0 dBi as described in §2.7.

### 2.9 `_Evaluator.result_for()` — error isolation

- **What it does:** Returns the receiver's `LinkResult`, computed once per tick and memoised in `results`. If the receiver is met again while its own chain is being followed (`in_progress`), it returns Down "relay loop". Otherwise it adds the receiver to `in_progress`, calls `_compute` inside a `try`, and **catches `ValueError`, `OverflowError` and `ZeroDivisionError` right there**: that receiver becomes `LinkResult(STATUS_DOWN, "invalid values")`, is added to `invalid_ids`, and is memoised that way. The `finally` removes it from `in_progress` either way.
- **Why it's built this way:** Spec §2.10 requires one receiver's bad values to blank only that receiver. The first version of this code caught the error in `evaluate_links` around the outer call, which blamed the *downstream* receiver when the failing one was reached through a relay input, and did so in an order-dependent way. Catching inside `result_for` makes the receiver that actually raised the one marked "invalid values" (and the one `MainWindow` logs, once), while a receiver relaying from it sees a Down input and reads "relay input down", whatever order the receivers were evaluated in. The loop-detection state is unaffected.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The fix is covered by the relay-ordering case in `tests/check_comms_links.py`. `MainWindow` goes further: any other exception out of the whole comm-link evaluation is logged once, clears the links and lets the rest of the LOS tick (Coverage FoM, chains, timeline) run; it also logs once each dangling `link_from`, `relay_of` and comm `antenna_link`, and each invalid receiver, with its name and owner. Values reaching this path have already passed attachment validation, so it guards overflow and `log10` of zero rather than user typing mistakes.

### 2.10 `_Evaluator._compute()` — selecting the chain

- **What it does:** A disabled receiver is Down "off". `link_from` None means Auto pairing (§2.8); otherwise `find_transmitter(owner_key(owner), name)`, with a bad owner reference treated as no transmitter. No transmitter, or a transmitter whose owner isn't placed (`hop` returns None), is Down "no transmitter"; a disabled transmitter is Down "off". The last hop is `hop(transmitter, receiver)`. A transmitter with no `relay_of` ends the chain: `_combine(receiver, [last_hop], [transmitter])`. A relay looks up the receiver on its own owner named `relay_of`: absent gives Down "relay input missing"; otherwise `result_for(relay_input)` is followed recursively. An upstream "relay loop" propagates as "relay loop"; an upstream that is Down or has no hops gives Down "relay input down"; otherwise the hops are `upstream.hops + [last_hop]` and, if there are more than `MAX_HOPS = 8`, Down "relay loop". The transmitters of every hop are re-found by `_attachment_by_id` and the chain goes to `_combine`.
- **Why it's built this way:** The recursion through `result_for` evaluates each receiver once per tick (the memo) and makes loops (A relays from B relays from A) visible as the re-entry of `in_progress`; the 8-hop limit stops a long legitimate-looking chain, and a Marginal upstream still relays (only a Down upstream does not).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The relay input must be on the relay transmitter's own owner. The relay-input lookup appears twice (here and in `evaluate_links`), a deferred review note.

### 2.11 `_Evaluator._combine()`

- **What it does:** Splits the chain into segments: the first transmitter starts a segment, and every later transmitter that is a regenerative relay (`relay_of` set and `relay_mode == RELAY_REGENERATIVE`) starts a new one; bent-pipe hops join the current segment. For each segment: `C/N0 = combine_bent_pipe_cn0_db(its hops)`, `Eb/N0 = C/N0 − 10 log₁₀(data rate)` (the **source's** data rate throughout), the required Eb/N0 at the receiver's `target_ber` with the segment's first transmitter's modulation and coding gain, the margin `Eb/N0 − required`, and the segment BER. The result reports the **worst** segment's Eb/N0, required Eb/N0, margin, **modulation and coding gain** (so the figures shown belong together; a 16QAM segment followed by a QPSK one never reports "Required 14.40 dB (QPSK)"), the receiver's `target_ber`, the end-to-end BER from `combine_regenerative_ber`, the last segment's C/N, the bandwidth (the receiver's manual bandwidth, or `signal_bandwidth_hz` of the last modulation when automatic), and the received power (the last hop's `carrier_dbm`, or its `rip_dbm` for a Simple receiver). Any hop without line of sight turns the status Down with reason "terrain"; otherwise `link_status(margin, marginal_below_db)`.
- **Why it's built this way:** A regenerative relay restores the bits, so the segments are independent links whose margins are separate and whose bit errors fold; a bent-pipe relay merges noise into one longer segment.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** A blocked link keeps its numbers (hops and margin are still reported) with status Down "terrain", so the table and the Link Budget window show what the margin would be with a clear path.

### 2.12 `evaluate_links()` — transmitters and map lines

- **What it does:** Builds an `_Evaluator`, calls `result_for` for every comm Receiver on every placed owner, then sets every comm Transmitter's text: "off" when disabled, "transmitting" with no `relay_of`, otherwise "relaying" while its input receiver's result exists and is not Down, else "no input". The **map lines** are one `LinkLine(from_owner, to_owner, status, blocked)` per receiver result that has hops, built from its **last** hop only, so a chain draws each hop exactly once, coloured by the status at that hop's receiver and dashed (`blocked`) when that hop has no line of sight. `MainWindow` converts them to `CommLinkLine` coordinates; `MapView._paint_comm_links` draws a 2-pixel line using `_COMM_LINK_RGB` (Up green (90, 230, 130), Marginal amber (255, 200, 60), Down red (255, 90, 90); an unknown status draws red) and View > Show Comm Links (a stored setting, default on) hides them.
- **Why it's built this way:** Colouring each hop by its own receiver's status shows where a relayed chain breaks. A transmitter never evaluated as a receiver's relay input (non-comm role) reads as no input.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Links are evaluated only while the SUT has telemetry (plan ruling 4), so with FlightGear disconnected the tick returns nothing and `MainWindow` clears the results (the table reads "--"). With a missing elevation grid the tick returns early and the last result stays until disconnect (deferred review note).

### 2.13 `report.py`

- **What it does:** `format_ber` writes a BER as scientific notation with one decimal (`3.2e-09`), `< 1e-15` below that and `--` for None. `status_text` is the Link column text: the status, or `"<status>: <reason>"`, or `--` for no result. `link_budget_text(title, result, label_for)` writes the Link Budget window text: the title, a Status row, then for each hop a "Hop n of N: <transmitter> -> <receiver>" block (range, frequency, and when not None the transmit power, transmit line loss and transmit antenna gain, EIRP, free-space path loss, received isotropic power, receive antenna gain, carrier power, receive line loss, antenna temperature, noise figure and system temperature, G/T, Boltzmann's constant, C/N0 and the line-of-sight line "clear" or "blocked by terrain"), then, when the numbers exist, a "Link" block (or "End to end" for more than one hop) with modulation, data rate, Eb/N0, coding gain, required Eb/N0, target BER, margin, BER, bandwidth, C/N and received power. With no result at all it says link budgets are worked out while FlightGear is connected; with a result but no hops it gives status and reason only. `label_for(owner_key, attachment_id)` supplies "Owner / Name".
- **Why it's built this way:** The text lists every term in the order the arithmetic uses them, so a reader can reproduce the margin by hand; the same string feeds the window and its Copy button, so the pasted text always matches the window.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `report.py` imports `HopResult` and `LinkResult` from `links.py` and the Boltzmann constant from `link_budget.py`; there is no import back. Checks: the throwaway `verify_link_budget_report_c3t3.py` (line content, hop headers, the End-to-end block, "--" and "< 1e-15" formats).

### 2.14 Checks covering this module

- **In the repository:** `tests/check_comms_physics.py` covers every function of `link_budget.py` (§§2.1 to 2.5) and, with `comms_modulation.md`, the modulation maths. `tests/check_comms_links.py` (`COMMS_LINKS_OK`) calls `evaluate_links`: relay error isolation in both orders, the mixed regenerative chain, the Link Budget inputs on a hop, Auto skipping a dead relay, two-way relays (both receivers Up, no receiver repeated in a chain, at most two hops; the test does not assert that both orders give identical chains) and a named loop. Neither calls `report.py`.
- **Throwaway verify scripts (project convention, kept in the scratchpad, run from the worktree root, not committed):** `verify_links_c3t3.py` (pairing, hop budgets, relays, loops, error isolation), `verify_link_budget_report_c3t3.py` (the text), `verify_comm_tick_c3t5.py` (the tick, map lines, the toggle, disconnect clearing), `verify_comm_results_c3t6.py` (the table columns and rows) and `verify_link_budget_window_c3t10.py` (one window per receiver, refresh each tick, closing when its receiver or its platform is deleted).

## 3. Standards Conformance

`CODING_STANDARD.md` is explicitly scoped to `fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`, `fgcore/models/telemetry.py`, "and the requirements-bearing parts of anything new added to that in-scope set". That scope has never been extended to `fgcore/comms/` (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules anyway:

- **§1 (Traceability tag):** Not followed — no `Satisfies:` tag and no REQ-* ID.
- **§2 (Type hints mandatory):** Followed for the arithmetic and report functions; `_Evaluator.__init__` and the `los` and `label_for` callbacks are untyped.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — module constants only; per-tick state lives in an `_Evaluator` instance that is thrown away.
- **§5 (No non-deterministic ordering / no clock reads):** Followed — the scenario time is passed in; ordering follows dict insertion order, which is why Auto-pairing ties keep the first in owner then attachment order.
- **§6 (Exceptions for I/O failure only):** Partly — `result_for` deliberately catches `ValueError`, `OverflowError` and `ZeroDivisionError` from arithmetic and turns them into a Down result (spec §2.10); `owner_key` raises `ValueError` for a bad owner reference, caught by its callers.
- **§7 (Bounded complexity):** Followed in effect; the recursion is bounded by `MAX_HOPS` and the loop check, and `_combine` is the longest function (one loop over segments).
- **§8 (Named constants, cited source):** Followed for the Boltzmann constant, T0, `MAX_HOPS` and the reason strings. The inline 2.0 in `band_overlap_mhz`'s half-widths and the 1e6 and 1e3 unit conversions are literals.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- The arithmetic in `link_budget.py` is the standard link equation (C/N0 = EIRP - path loss + G/T - k), with the system temperature built from a lossy line followed by a receiver. `tests/check_comms_physics.py` checks it to 1e-9, for example 578.6 K for NF 3 dB with no line loss.
- The line loss is counted once, in the noise for the noise-figure mode and in the gain for the explicit-T_sys mode, so it is never subtracted twice.
- `_Evaluator.result_for` catches `ValueError`, `OverflowError` and `ZeroDivisionError` where they happen. Only the receiver that raised is marked "invalid values", whatever the evaluation order, and the rest of the tick still runs.
- Each receiver is computed once per tick and memoised. Relay loops show up as a re-entry of `in_progress`, and chains longer than `MAX_HOPS = 8` are stopped.
- `auto_transmitter` ranks candidates by `(visible, C/N0)`, so a blocked but loud transmitter cannot hide a quiet visible one, and it skips dead or looping relays.
- A blocked link keeps its numbers and shows Down "terrain", so the table and Link Budget window show what the margin would be with a clear path.
- `report.py` lists every term in the order the arithmetic uses them, and the same string feeds the window and the Copy button, so a user can reproduce the margin by hand.
- `link_budget.py` and `links.py` have repository checks (`tests/check_comms_physics.py`, `tests/check_comms_links.py`), and the per-tick state is in an `_Evaluator` that is thrown away.

**Cons and limits**

- Free space only (ITU-R P.525): no rain, atmosphere, polarisation or multipath. A real link will usually have a smaller margin than shown.
- Sector and dangling antenna links count as 0 dBi, and the Link Budget text shows only "0.00 dBi" for that case.
- Coding gain is a flat shift and the occupied-bandwidth rule is simplified (both marked `ponytail:` in `modulation.py`), and Auto pairing and C/N depend on that bandwidth rule.
- When two Auto receivers can each relay from the other, the result depends on owner and attachment order. It is the same every tick, but the spec defines no rule for it, and the tests do not assert that both orders give the same chain.
- Links are evaluated only while the SUT has telemetry, and with a missing elevation grid the tick returns early, so the last result stays on screen until disconnect.
- The relay-input lookup is written twice (`_compute` and `evaluate_links`), and the Auto-chosen hop is computed twice (negligible cost).
- `report.py` has no test in the repository, only throwaway scratchpad scripts, and `_Evaluator.__init__` and its callbacks are untyped.
- There are no `PSAC.md` entries or requirement IDs for `fgcore/comms/`.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** New link maths with no `PSAC.md` §1.1 entry and no requirement IDs.
- **Two known simplifications marked `ponytail:` (in `modulation.py`):** coding gain as a flat shift, and the occupied-bandwidth rule used by C/N and by Auto pairing.
- **Free space only:** no rain, atmosphere, polarisation or multipath (spec §5); path loss is ITU-R P.525 free space.
- **Sector and dangling antenna links are 0 dBi** for comms (plan ruling 3).
- **Error isolation:** one receiver's invalid values blank only that receiver, and the failing receiver (not the one relaying from it) is the one marked "invalid values" and logged, independent of evaluation order.
- **Relay chains:** bent pipe adds inverse C/N0, regenerative folds BERs; a loop or a chain over 8 hops is "relay loop"; a Down relay input is "relay input down".
- **Test gap:** `links.py` is checked in the repository by `tests/check_comms_links.py`; `report.py` is covered only by throwaway scratchpad scripts.

## E3 update (terrain and body masking): body masks on a hop (`links.py`)

- **`REASON_BODY = "blocked by own body"`** (line 54), a new reason beside the terrain one.
- **`HopResult.body_blocked`** (line 114, default `False`): the transmitter's or the receiver's body mask blocks the direction to the other end.
- **`_Evaluator.hop`** (line 304; the new code is at lines 320-328): `body = blocked_toward(effective_body_mask(transmitter, <tx owner's attachments>), tx_state, rx_state) or blocked_toward(effective_body_mask(receiver, <rx owner's attachments>), rx_state, tx_state)`, stored as `body_blocked` on the hop. `effective_body_mask` follows a transmitter's or receiver's link to an Antenna attachment, so a linked Antenna's mask blocks the hop (bug-hunt fix, 2026-12-22; before it only radars followed the link and the comment here described behaviour the code didn't have).
- **`_Evaluator._compute`** (line 530; new branch at lines 645-646): after the terrain branch, `any(hop.body_blocked ...)` makes the result `STATUS_DOWN` with reason `REASON_BODY`, so the Reason column (and the 3D reason colour, via `REASON_KIND`) shows it.
- **Map lines** (`evaluate_links`, line 668; the `LinkLine` at line 723): the last hop's line is flagged (dashed) when it is terrain- or body-blocked.
- **Observation:** body masks use the same `EndState` pitch and roll as the radar gates; an airborne SUT supplies live telemetry attitude, ground platforms use their facing and zero attitude.
- Verified by `tests/check_mask_detection.py` `check_comm_hop_body` (a hop through a blocked mask is Down with the body reason).
