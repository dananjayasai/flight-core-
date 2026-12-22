# Code Walkthrough: `fgcore/comms/jamming.py`, `fgcore/comms/esm.py` and the C3b jamming paths

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 158 (`jamming.py`) + 124 (`esm.py`; 136 after E3), plus the C3b additions to `fgcore/comms/links.py`, `fgcore/los/attachment_detection.py` and `fgcore/gui/main_window.py` walked through in §2.5 to §2.9.
**Requirements traced (if any):** None currently tagged — the `fgcore/comms/` directory post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

C3b adds noise jamming, co-channel interference and passive ESM receivers to FlightCore (design in `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` §4). A **jammer** is a Transmitter with `role = "jammer"`: it radiates its ERP evenly over a band. Radars and comm receivers in that band collect a share of it as extra noise, which lowers a radar's Detection % and a link's Eb/N0. A **comm transmitter** on another platform in a receiver's band adds interference the same way. An **ESM receiver** is a Receiver with `role = "esm"`: it lists every emitter it can hear above its sensitivity, and on an owner that carries one it replaces the RWR model.

`jamming.py` is the arithmetic: J in a victim's band, S/(N+J), J/S and burn-through range. `esm.py` decides what each ESM receiver hears. `links.py` gains the jammer sources and the comm J/I terms; `attachment_detection.py` applies jamming to radars and gives the radar EIRP an ESM receiver sees; `MainWindow` wires it all into the 1 Hz line-of-sight tick. Sources: Adamy, *EW 101* (J/S, burn-through); Schleher, *Electronic Warfare in the Information Age* (noise jamming in a receiver's band); Skolnik, *Introduction to Radar Systems* (the radar equation); ITU-R P.525 (free-space loss, through the existing `free_space_path_loss_db`). Everything except `MainWindow` is plain Python with no Qt.

Callers: `MainWindow._update_los_readings` (jammer sources per victim owner, radar results with jammers, ESM-driven RWR, jam lines on the map), the results table (J/S, Burn-through, `hears N`) and the Link Budget window (`report.py`'s J/N, I/N and "Jammed by" lines).

## 2. Walkthrough

### 2.1 `jamming.py`: `JammerSource`, `JamTotal`, `dbm_to_mw`, `mw_to_dbm`

- **What it does:** `JammerSource` is one enabled jammer as one victim owner sees it: the jammer's attachment id and owner, the azimuth, elevation and range from the victim to it, its ERP toward the victim, its centre frequency and bandwidth, and `self_protection` (the jammer rides on the radar's own target). `JamTotal` is what one victim collects: the total `j_dbm`, the same power split into `self_mw` and `standoff_mw`, and `by_jammer` (each contributing jammer's own J in dBm). `dbm_to_mw` / `mw_to_dbm` convert between dBm and mW.
- **Why it's built this way:** The sources are built once per victim owner per tick by `links.jammer_sources` (§2.7); this module never looks at attachments, so its functions can be checked with plain numbers. The self/stand-off split is kept because the two scale differently with range in the burn-through search (§2.3).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Several jammers add in linear power (mW), never in dB. Check: two equal jammers give +3.01 dB in `tests/check_comms_physics.py`.

### 2.2 `jammer_dbm()`, `jamming_in_band()`, `jammed_snr()`, `j_to_s_db()`

- **What it does:** `jammer_dbm` is spec 4.2's `J = ERP − FSPL(R, f_victim) + G_victim + 10 log₁₀(overlap ÷ B_j)`. `jamming_in_band(sources, f, B, gain_toward)` loops over the sources, takes each one's overlap with `[f ± B/2]` (`band_overlap_mhz`), skips those with none, reads the victim's gain toward the jammer from `gain_toward(azimuth, elevation)` and adds the powers; it returns None when no source overlaps. `jammed_snr(snr, jn) = snr ÷ (1 + jn)` (linear). `j_to_s_db(j, s) = j − s`.
- **Why it's built this way:** A noise jammer spreads its ERP evenly over its own band, so a victim receives the fraction `overlap ÷ B_j`; the path loss is taken at the victim's frequency, where that share is received. Returning None for "no jammer in band" lets every caller keep its unjammed result exactly as it was, so the existing Detection % and link numbers are bit-for-bit unchanged without a jammer (the regression baseline confirms it).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Check: the spec 4.1 example (70 dBm barrage, 4000 MHz wide, against the Fire-control preset at 50 km: 9500 MHz, 38 dBi, 1 MHz, NF 4 dB) gives J = −74.0 dBm and J/N = 36.0 dB; `jammed_snr` with J/N = 0 returns the SNR unchanged and the Pd is identical.

### 2.3 `burn_through_km()`

- **What it does:** Finds the range R, along the current radar-to-target line, at which Pd under jamming is 0.5. Along that line the unjammed SNR scales as `(R_now ÷ R)⁴` (radar equation), a stand-off jammer's J/N stays constant, and a self-protection jammer's J/N scales as `(R_now ÷ R)²` (one-way path). It bisects 60 times between 1 m (`BURN_THROUGH_MIN_KM`) and twice the unjammed 0.5-Pd range `R_now (SNR_now ÷ SNR_req)^(1/4)`. It returns None when there is no signal or Pd is below 0.5 even at 1 m, and the upper bound when Pd is still at least 0.5 there.
- **Why it's built this way:** Pd falls monotonically with range (S/(N+J) does), so bisection always converges; 60 halvings take the bracket below a millimetre. A closed form exists only for the pure self-protection case, so the solver is general and the closed form is the check.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Check: with J/N ≫ 1 and a self-protection jammer, the solver matches `R_bt = √(Pt·G·σ ÷ (4π·ERP_inband·(S/J)_req))` within 0.5% (Pt 80 dBm, G 38 dBi, σ 5 m², ERP 40 dBm over 10 MHz into a 1 MHz radar: 3.638 km), and a stand-off case gives Pd 0.5 at the solved range. The burn-through is reported even when it is longer than the present range (the radar still detects; the figure says how far out it would lose the target).

### 2.4 `esm.py`: `EsmHit`, `is_esm()`, `esm_owners()`, `_emitter_band()`, `evaluate_esm()`

- **What it does:** `EsmHit` is one emitter an ESM receiver hears (emitter id, owner, received power, "Owner / Name" label). `is_esm` is an enabled Receiver with role "esm"; `esm_owners` lists the owners that carry at least one. `_emitter_band` gives a radiating emitter's centre and width: a radar's frequency and receiver bandwidth (RF values or preset; None for an unknown preset), a jammer's centre and `jammer_bandwidth_mhz`, a comm transmitter's centre and signal bandwidth (a relay only while `link_tick` says "relaying"), None for anything off or not radiating. `evaluate_esm` takes every enabled ESM receiver on every placed owner and every emitter on every *other* placed owner with line of sight. Where the bands overlap it works out `P_r = EIRP toward the ESM + G_r − FSPL(R, f_emitter)` and keeps the emitter when `P_r ≥ sensitivity_dbm`. EIRP: a radar's from the `radar_eirp` callback; a jammer's or comm transmitter's from `links._Evaluator.eirp_toward`. G_r: Simple `gain_dbi`; Complex the antenna's gain toward the emitter at the emitter's frequency, less `line_loss_db`. Hits are sorted loudest first. An ESM receiver whose maths raises is skipped and logged once: it gets no entry, so its owner falls back to the RWR model, and the other ESM receivers are still evaluated.
- **Why it's built this way:** A radar's EIRP toward the ESM depends on its antenna, tracking direction and sweep memory, which `MainWindow` holds, so it comes through a callback (§2.8); the comm side reuses the link evaluator so a Complex jammer's ERP toward an ESM is the same number the link budget uses. A jammer counts with its whole ERP (no band scaling), as the spec says. Emitters on the ESM's own owner are not heard (the range would be zero).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `esm.py` imports `links._Evaluator` and `links._bandwidth_mhz` (private to `fgcore.comms`, used within the package). Check: the spec 4.6 example (Long-range search, 125 dBm EIRP at 650 km, 1300 MHz) arrives at about −26 dBm on a default ESM; sensitivity is inclusive at the limit; out of band, no line of sight, own owner, a disabled radar and a relay with no input are not heard.

### 2.5 `attachment_detection.py`: radars under jamming

- **What it does:** `radar_rf_value(settings, key)` gives an RF figure from the radar's RF values or its preset. `_sector_gain_dbi` is a sector antenna's gain toward an azimuth: the radar's own gain inside the sector, that gain − `floor_db` outside. `_gain_toward` returns the antenna's gain toward any direction with the beam where the signal is evaluated: sector as above; pattern through `beam_gain` with the beam at the current boresight, or for a held paint of a scanning radar at the paint direction (C2 plan ruling 7); the floor when there is no boresight. `_jammed(base, …)` applies the jammers to an unjammed result: noise `N = −174 + 10 log₁₀(B_Hz) + NF`, J from `jamming_in_band`, the unjammed SNR as the radar computes it (the RF link budget with `system_losses_db`, or the abstract `K·σ ÷ R⁴`), `Pd = Pfa^(1/(1 + SNR ÷ (1 + J/N)))`, J/S (S being the RF received power or, abstract, `N + 10 log₁₀ SNR`), the burn-through range and `jammed_by` (jammers whose own J is above N). A radar that detects without jamming but not with it gets reason `REASON_JAMMED = "jammed"`. `radar_detects` and `radar_result` take `jammers=()` and pass the boresight and track along; with no jammers they return early, unchanged.
- **Why it's built this way:** Jamming is applied on top of the existing result, so the unjammed code path (and its numbers) is untouched. `system_losses_db` is a lumped transmit-and-receive loss in the radar equation; the spec keeps it off J (documented).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The radar's `AttachmentResult` / `AttachmentReadout` gain `js_db`, `burn_through_km` and `jammed_by` (defaults None, None, ()). Check: a jammer cuts Detection % and removing it restores the exact value (the tick probe); a jammer outside a sector antenna is 40 dB down and, below N, is not listed in `jammed_by`.

### 2.6 `attachment_detection.py`: `rwr_rel_db()` and `radar_eirp_toward_dbm()`

- **What it does:** `rwr_result` was split so its gain logic is reusable: `rwr_rel_db(...)` returns the radar's gain toward a receiver relative to peak — the higher of the current beam and the held sweep paint for a scanning radar — on the same `SweepTracker` key `("rwr", radar.id, receiver_key)`. `radar_eirp_toward_dbm(...)` is an ESM receiver's view of a radar: None for a radar that is off or has an unknown preset; sector (or no) antenna: power + `_sector_gain_dbi`; pattern antenna: power + peak + `rwr_rel_db` (or − `floor_db` when that is None).
- **Why it's built this way:** An owner with an ESM receiver replaces its RWR with the ESM, so the ESM must see a scanning radar exactly as the RWR did; sharing `rwr_rel_db` and the tracker key means the sweep memory is read once per radar and receiver per tick, whichever path reads it.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `MainWindow` skips `rwr_result` for an owner with an ESM receiver, so the tracker is never updated twice for one key in one tick (a second update at the same time would also be harmless).

### 2.7 `links.py`: comm jamming and interference

- **What it does:** `HopResult` gains `jn_db`, `in_db`, `jammed_by` and the property `effective_cn0_dbhz` (`C/(N0 + J0 + I0)`, exactly `cn0_dbhz` when both are None); `LinkResult` gains `margin_clear_db`; `LinkTick` gains `jam_lines` (one `JamLine(from_owner, to_owner)` per jammer owner and jammed receiver owner) and `esm` (filled by `MainWindow`). `_Evaluator.eirp_toward` and `gt_toward` are factored out of `hop` (numbers identical). `jammer_sources(victim_owner, target_owner)` lists every enabled jammer on another placed owner with line of sight to the victim, with its ERP toward it, and marks those on the radar target's owner as self-protection (a jammer whose maths raises, e.g. a Complex antenna with values it can't take, is skipped and logged once, and the other jammers are still listed); the module-level `jammer_sources(...)` wraps it for `MainWindow`. `interference(receiver, f, B, chain_ids)` adds, in the receiver's band, each in-band jammer (to J) and each other comm transmitter not on the linked chain, a relay only while it is sending (to I): `EIRP − FSPL + G/T toward it + 198.6 + 10 log₁₀(overlap ÷ B_src) − 10 log₁₀ B_rx`, i.e. its share of the receiver's noise. `_combine` applies it to every hop (a manual-bandwidth receiver takes its own bandwidth and its own `frequency_mhz` as the band centre, which also fixes the frequency for the J/I free-space loss and G/T; an automatic-bandwidth receiver uses the linked transmitter's frequency and signal bandwidth), combines the effective C/N0, and also works out the margin without J and I; a link whose margin without them is at least 0 and with them is below 0 is Down with reason `"jammed"` (spec 4.5; there is no "a jammer is present" condition, so a link lost to interference alone also reads "Down: jammed"). `relay_input` now ignores ESM receivers; jammers report `"jamming"` or `"off"`.
- **Why it's built this way:** J0 and I0 are noise densities, so they add to N0 and every later formula (Eb/N0, margin, BER, C/N) carries them without change. A Simple receiver has no antenna, so its G/T toward a jammer is the same as toward its transmitter (omni-shaped, spec 4.5).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Interference from a relay that depends on another receiver's result follows the same evaluation order as Auto pairing, so in a layout where two relays feed each other the result can depend on owner order (as in `comms_link_budget.md` §2.8). Radar pulses are not counted as interference to comm receivers (documented). Check: J/N matches the hand formula to 1e-9, a half-overlapping spot jammer is 3.01 dB below a full one, a dish's floor hears a jammer 10 dB below an omni, the link's own chain is never its own interference, and with no jammer every number equals C3a's.

### 2.8 `MainWindow._update_los_readings()`: the tick

- **What it does:** After the platforms' end states are known it builds `owners` (None = SUT) and one memoised `line_of_sight` callback (`_owner_line_of_sight`: Az-El mask for a ground or sea platform, straight line otherwise; memoised per tick on the ordered pair, so each direction is computed once, because a ground observer's mask makes line of sight directional). It then evaluates the comm links and the ESM receivers *before* the radars (`_update_comm_links`, which also fills `LinkTick.esm` and returns each ESM owner's heard emitter ids). In the radar loop, each platform's radars get `jammer_sources(…, victim = platform, target = SUT)` and the SUT's radars get `jammer_sources(…, victim = SUT, target = platform)`. The SUT RWR column, its blips and the RWR scope come from the SUT's ESM receivers when it has an enabled one (`attachment.id in esm_heard[None]`), else from `rwr_result` as before. The Emitter RWR column of a platform with an ESM receiver is "any of them hears a SUT radar". After the loop `_push_comm_lines` draws the comm lines plus one dotted purple line per (jammer owner, victim owner) pair, from both the comm results and the radars' `jammed_by`, and emits `comm_links_updated`.
- **Why it's built this way:** The ESM results must exist before the radar loop reads them, and the comm links have no data dependency on the radars, so moving them first costs nothing. A failure in the comm or ESM evaluation is still logged once and clears the links; ESM owners then fall back to the RWR model for that tick. A single ESM receiver whose maths raises is left out of `LinkTick.esm` by `evaluate_esm`; `_update_comm_links` builds the heard sets only from receivers that have an entry there, so an owner whose every ESM receiver failed has no heard set and its RWR comes from the RWR model (`rwr_result` for the SUT, the platform RWR model otherwise), as `esm.py` documents. **Change (bug-hunt fix, 2026-12-22):** the heard sets used to be seeded from `esm_owners` (every owner with an enabled ESM, evaluated or not), so such an owner got an empty set and its RWR read "nothing heard" for every radar. Asserted by `tests/check_attachment_bugfixes.py` (bug 1).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The RWR replacement uses only the radars an ESM hears (RWR is radar warning); jammers and comm transmitters an ESM hears appear in its `hears N` row. A radar's ESM EIRP goes through `_evaluate_attachment`, so a radar whose values the maths can't take is skipped, not fatal. Check (tick probe): a self-protection jammer on the SUT cuts the Fire-control radar's Detection % from 0.99999 to 0.94 with J/S −23.5 dB and burn-through 67.6 km, and removing it restores the exact value. A deaf ESM on the SUT turns SUT RWR to No and removing it restores the RWR model's value. 20 transmitters × 20 receivers + 5 jammers add about 17 ms to the tick (limit 50 ms).

### 2.9 Results table, forms, Insert and report

- **What it does:** The Emitters table appends **J/S (dB)** and **Burn-through (km)** (filled on a platform radar's row while a jammer is in its band, "--" otherwise); a jammer row's Link reads "jamming"; an ESM row's Link reads `hears N` with a tooltip of "Owner / Name (P_r dBm)" lines, and double-clicking it opens Properties (no Link Budget). The Transmitter form's Basic page gains Role, Technique and Bandwidth (picking a technique sets its default width; switching to jammer turns Relay of off) and the Receiver form's gains Role, Sensitivity, the frequency range and Gain; `PropertiesWindow.set_page_hidden` hides a jammer's Signal and Relay pages and an ESM receiver's Link and Performance pages. Insert Object, the Insert menu, the Object Browser and the Attachments page offer **Jammer** (a Transmitter with role jammer, from `default_jammer`). The Link Budget text adds per hop J/N, I/N, C/(N0+J0+I0) and "Jammed by", and end to end C/(N+J+I) and the margin without J and I.
- **Why it's built this way:** Columns are appended at the end so every existing column index stays put (as for C2 and C3a). ESM receivers are made by inserting a Receiver and switching its role (the spec asks only for Add Jammer).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** J/S and burn-through appear only on platform radar rows; the SUT's own radars have no rows (C3a plan ruling 5).

## 3. Known simplifications

- Noise jamming only (barrage and spot share the maths); no deception, no sidelobe cancellation, no frequency agility.
- Free space only, as for the links.
- `system_losses_db` is not applied to J.
- Radar pulses are not interference to comm receivers.
- An ESM receiver's sensitivity is a single threshold; there is no pulse detection, direction finding accuracy or dwell model.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- `jamming.py` never looks at attachments, so its maths (`jammer_dbm`, `jamming_in_band`, `jammed_snr`) can be checked with plain numbers. The spec 4.1 example gives J = -74.0 dBm and J/N = 36.0 dB.
- `jamming_in_band` returns None when no jammer overlaps the band, so every caller keeps its unjammed result unchanged. With no jammer, the Detection % and link numbers are identical to the earlier baseline.
- Jammers add in linear milliwatts, not decibels, and the unit check shows two equal jammers give +3.01 dB.
- `burn_through_km` bisects 60 times between `BURN_THROUGH_MIN_KM` (1 m) and twice the unjammed range, so it always converges, and for a self-protection jammer it was checked against the closed form to within 0.5% (3.638 km in the check case).
- J0 and I0 are added to N0 in `HopResult.effective_cn0_dbhz`, so Eb/N0, margin, BER and C/N all carry the jamming without extra code.
- ESM reuses the RWR's sweep memory (`rwr_rel_db`, the same `SweepTracker` key) and the link evaluator's `eirp_toward`, so an ESM sees a scanning radar exactly as the RWR did and a Complex jammer's ERP is the same number the link budget uses.
- A jammer or ESM receiver whose maths raises is skipped and logged once and the others still run, and a failed ESM evaluation falls back to the RWR model for that tick instead of breaking the tick: for the whole evaluation, and (since the 2026-12-22 fix) for an owner whose every ESM receiver failed on its own.
- The measured cost is small: 20 transmitters by 20 receivers plus 5 jammers add about 17 ms to the tick, against a 50 ms limit.

**Cons and limits**

- Only noise jamming is modelled (barrage and spot share the maths). There is no deception, sidelobe cancellation or frequency agility.
- Everything is free-space only, `system_losses_db` is not applied to J, and radar pulses are not counted as interference to comm receivers.
- An ESM receiver is a single sensitivity threshold: no pulse detection, direction-finding accuracy or dwell model.
- A link lost to interference alone also reads "Down: jammed", because the rule has no "a jammer is present" condition.
- Interference from a relay that depends on another receiver's result follows the evaluation order of Auto pairing, so two relays feeding each other can give an answer that depends on owner order.
- `esm.py` imports `links._Evaluator` and `links._bandwidth_mhz`, which are private to the package, so a rename in `links.py` breaks it.
- An owner with an ESM receiver has its RWR replaced, and the RWR column uses only the radars the ESM hears. A jammer or comm transmitter the ESM hears shows only in its `hears N` row.
- There are no `PSAC.md` entries or requirement IDs for `fgcore/comms/`.

## E3 update (terrain and body masking): body masks in `esm.py`

`evaluate_esm` (`esm.py` lines 113-114) now skips a hit when the ESM's own body mask hides the emitter's direction or the emitter's own mask hides the ESM: `blocked_toward(effective_body_mask(esm, attachments), esm_state, state) or blocked_toward(effective_body_mask(emitter, emitters), state, esm_state)`. `effective_body_mask` follows an ESM receiver's or an emitter's link to an Antenna attachment, so the linked Antenna's mask applies (since the 2026-12-22 bug-hunt fix; before it only radars followed the link). This was a **gap found in the Task 6 review**: the spec says an attachment's mask applies to every direction it transmits or receives in, and the ESM path had no gate. It is covered by `check_mask_detection.py` `check_esm_body`. The radar-under-jamming and comm-jamming paths (sections 2.5 to 2.7) are unchanged except that they run after the new body gates.
