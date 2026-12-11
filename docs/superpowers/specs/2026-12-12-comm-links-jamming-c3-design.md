# Comm Links and Jamming C3: Transmitter and Receiver objects — Design Spec

**Status:** Design approved by the user on 2026-12-11/12, in four sections ("looks right" ×4, then "write the spec").

**Roadmap:** STK parity sub-project C, part 3 of 3: C1 (attachments, merged `27208ce8`) → C2 (antenna patterns, merged `80de1b35`) → **C3 (this spec)**. It covers the roadmap's Phase 2 "Electronic warfare: jammers" (`2026-12-06-stk-parity-roadmap.md`) and the communication-link part of Phase 8, plus the C1 spec's deferred "receiver sensitivity replacing `intercept_range_km`". Option map: `2026-12-06-stk-emitter-transmitter-options.md`, sections 4 and 5.

## What the user decided

1. **Scope:** all four parts: comm links with BER, jammers, RWR by receiver sensitivity, and re-transmitters (relays).
2. **Build split:** one design, built and merged in **two steps**. **C3a:** Transmitter and Receiver objects, comm links, BER, relays. **C3b:** jammers, interference and ESM/RWR by sensitivity, on top of C3a.
3. **Approach A:** Transmitter and Receiver are two more attachment types next to Radar, Sensor and Antenna. Physics lives in a new GUI-free package `fgcore/comms/`.
4. **Pairing:** each Receiver picks its transmitter ("Link from" a named Transmitter, or "Auto: strongest in band").
5. **Fidelity:** a **Simple** and a **Complex** model for both, like STK.
6. **Modulation:** BPSK, QPSK, OQPSK, 8PSK, 16PSK, MSK, DPSK, non-coherent FSK, 16QAM, 64QAM, 256QAM, plus a coding-gain field.
7. **Results:** results-table child rows, map link lines, and a Link Budget window.
8. **Jammers:** barrage and spot noise only.
9. **Abstract radars:** jamming and sensitivity use the RF values every radar preset already carries (frequency, power, gain, bandwidth, noise figure), so they work on every radar.
10. **Relays:** bent-pipe or regenerative, chosen per relay.

## Hard constraints

- Fully offline. Our own formulas from published sources: Sklar, *Digital Communications* (link budget, BER, noise temperature); Proakis, *Digital Communications* (M-PSK and M-QAM BER); Pozar, *Microwave Engineering* (cascaded noise temperature of a lossy line); Adamy, *EW 101* and Schleher, *Electronic Warfare in the Information Age* (J/S, burn-through); Skolnik, *Introduction to Radar Systems*; ITU-R P.525 (free-space loss). No AGI code, help text or data.
- No new dependencies. `math.erfc` gives Q(x); the required-Eb/N0 inverse is our own bisection.
- Nothing may overlap the embedded FlightGear view. The Properties and Link Budget windows are separate top-level windows.
- Verify scripts that build a `MainWindow` use a temporary `db_path` and patch `QMessageBox`. They never launch the user's FlightGear and never touch the real `flightgear_logs.sqlite3`.
- **Existing numbers must not change.** With no Transmitter or Receiver attached, every Detection %, Signal dBm, SUT RWR, emitter RWR, EOIR, Gain to target and Painted value is identical to C2's. This is checked against a baseline captured before any C3a code change, re-checked after C3a and again after C3b.
- Comments explain what the code does and how.

---

## 1. Data model (C3a, with the C3b fields reserved)

### 1.1 New attachment types

`AttachmentType` gains `TRANSMITTER = "transmitter"` and `RECEIVER = "receiver"` (display names "Transmitter", "Receiver"; new names "Transmitter 1", "Receiver 1"). `Attachment` gains `transmitter: TransmitterSettings | None` and `receiver: ReceiverSettings | None`; exactly one settings field matches the type, as today. Any platform kind and the SUT can carry any number of each. `enabled` off = the transmitter is silent / the receiver is off.

### 1.2 `TransmitterSettings`

| Field | Values (inclusive range) | Default | Used by |
|---|---|---|---|
| `role` | `"comm"`; C3b adds `"jammer"` | `"comm"` | all |
| `model` | `"simple"`, `"complex"` | `"simple"` | all |
| `frequency_mhz` | 1 – 100,000 (jammer: centre frequency) | 1000 | all |
| `eirp_dbm` | −50 – 150 (jammer: ERP) | 50 | Simple |
| `power_dbm` | −50 – 120 | 40 | Complex |
| `line_loss_db` | 0 – 30 | 1 | Complex |
| `data_rate_kbps` | 0.001 – 10,000,000 | 1000 | comm |
| `modulation` | one of the 11 names in 2.6 | `"QPSK"` | comm |
| `coding_gain_db` | 0 – 15 | 0 | comm |
| `relay_of` | name of a RECEIVER on the same owner, or None | None | comm |
| `relay_mode` | `"bent_pipe"`, `"regenerative"` | `"bent_pipe"` | relay |
| `antenna` / `antenna_link` | as `RadarSettings` (exactly one set) | embedded isotropic | Complex |
| `jammer_technique` (C3b) | `"barrage"`, `"spot"` | `"barrage"` | jammer |
| `jammer_bandwidth_mhz` (C3b) | 0.001 – 20,000 | 4000 | jammer |

The antenna is always stored (so switching Simple ↔ Complex loses nothing); Simple ignores it. A transmitter's or receiver's antenna may not use `MODEL_SECTOR` (that legacy model has no gain of its own; `peak_gain_dbi` raises for it). The form does not offer it, and the validator rejects an embedded or linked sector antenna with "sector antennas are for radars only".

### 1.3 `ReceiverSettings`

| Field | Values (inclusive range) | Default | Used by |
|---|---|---|---|
| `role` | `"comm"`; C3b adds `"esm"` | `"comm"` | all |
| `model` | `"simple"`, `"complex"` | `"simple"` | all |
| `gt_dbk` | −60 – 40 | −28 | Simple comm |
| `noise_mode` | `"nf"` (noise figure + antenna temperature), `"tsys"` (typed) | `"nf"` | Complex |
| `noise_figure_db` | 0 – 30 | 3 | Complex, nf |
| `antenna_temp_k` | 1 – 10,000 | 290 | Complex, nf |
| `tsys_k` | 1 – 100,000 | 580 | Complex, tsys |
| `line_loss_db` | 0 – 30 | 0 | Complex |
| `link_from` | None (= Auto) or `{"owner": "sut" \| "marker:<id>", "name": "<transmitter name>"}` | None | comm |
| `frequency_mhz` | 1 – 100,000 (Auto's centre frequency) | 1000 | comm, Auto |
| `bandwidth_mode` | `"auto"`, `"manual"` | `"auto"` | comm |
| `bandwidth_mhz` | 0.001 – 20,000 | 1.0 | comm, manual |
| `target_ber` | 1e-12 – 1e-2 | 1e-6 | comm |
| `marginal_below_db` | 0 – 20 | 3 | comm |
| `antenna` / `antenna_link` | as transmitter | embedded isotropic | Complex |
| `sensitivity_dbm` (C3b) | −130 – 0 | −65 | esm |
| `esm_min_mhz`, `esm_max_mhz` (C3b) | 1 – 100,000, min < max | 500, 18,000 | esm |
| `gain_dbi` (C3b) | −10 – 60 | 0 | Simple esm |

The Simple default G/T of −28 dB/K is an omni (0 dBi) antenna with a 3 dB noise figure: Tsys = 290 + 290 = 580 K, 10·log₁₀(580) = 27.6.

### 1.4 References

- **Antenna links** work exactly like C2's radar `antenna_link`: the name of an ANTENNA attachment on the same owner, found with the same resolver (generalised from `resolve_antenna(radar, ...)` to any attachment with antenna settings).
- **`relay_of`** names a RECEIVER on the same owner.
- **`link_from`** names a transmitter on any owner. In the database and the clipboard the owner is `"sut"` or `"marker:<id>"`. In a **scenario file** marker ids are not stable, so the owner is written as `"sut"` or `"emitter:<index>"` (the platform's index in the file's `emitters` list) and turned back into `"marker:<new id>"` after the platforms are created on load. A library file or paste on another platform keeps `link_from` as written; if it no longer resolves, the receiver shows "no transmitter" (it never crashes and never silently re-targets).
- **Renaming** a transmitter updates every `link_from` that named it; renaming a receiver updates every `relay_of` that named it. **Deleting** one leaves the references dangling, shown as "no transmitter" / "relay input missing" (the same "dangling, shown, logged once" rule C2 uses for antenna links).

### 1.5 Validation

One function per settings type (`transmitter_field_errors`, `receiver_field_errors`) holds the range table above and is called by the scenario validator, the library loader and the Properties pages, as in C1/C2. Load errors carry field names (`.transmitter.<key>`, `.receiver.<key>`). Enumerated fields reject unknown values. In C3a the validator rejects `role` values `"jammer"` and `"esm"`; C3b accepts them.

### 1.6 Storage

- **Database:** the existing `attachments` table; settings go in `settings_json` as for the other types. No table change.
- **Scenario files:** `SCHEMA_VERSION = 4`, `SUPPORTED_SCHEMA_VERSIONS = (1, 2, 3, 4)`. Version 1–3 files load unchanged (they have no transmitters or receivers). C3b keeps version 4 and only widens the allowed `role` values.
- **Library (`*.fcatt.json`), Copy/Paste:** work for both new types with the same wrapper, 4 MiB cap and compact JSON as C2.

---

## 2. Link physics (C3a)

All in `fgcore/comms/` (`modulation.py`, `link_budget.py`), pure functions with no Qt. Powers are in dBm; Boltzmann's constant is k = −198.6 dBm/K/Hz.

### 2.1 Transmitter EIRP toward the receiver

- **Simple:** `eirp_dbm`, the same in every direction.
- **Complex:** `power_dbm − line_loss_db + G_t`, where G_t = `peak_gain_dbi(antenna, frequency) + rel_db` and rel_db is C2's pattern value toward the receiver at the antenna's current pointing (fixed, scanning or tracking — C2's `antenna_boresight` and `beam_gain`). A tracking antenna points at its own `target_ref` as in C2.

### 2.2 Path and line of sight

- Free-space path loss: the existing `free_space_path_loss_db(range_km, frequency_mhz)` on the slant range.
- Line of sight: the existing engine — `check_access_from_mask` when one end is a fixed facility with an Az-El mask, otherwise `check_access_straight_line` (DTED terrain plus 4/3-Earth radio horizon). Computed **once per pair of owners per tick** and shared by every transmitter–receiver pair on those owners.
- Blocked = link Down, reason "terrain".
- Atmospheric and rain loss: not modelled (roadmap Phase 3, RF environment).

### 2.3 Receiver G/T (dB/K)

- **Simple:** `gt_dbk`.
- **Complex:** G/T = G_r − 10·log₁₀(T_sys), with G_r the receive antenna's gain toward the transmitter (as 2.1).
  - `noise_mode = "nf"`: T_sys = T_a + T₀(L − 1) + L·T₀(F − 1), referred to the antenna terminal; T₀ = 290 K, L = 10^(line_loss/10), F = 10^(NF/10), T_a = `antenna_temp_k`.
  - `noise_mode = "tsys"`: T_sys = `tsys_k`, and the line loss is subtracted from G_r instead (a typed T_sys is taken at the receiver input).
  - In `"nf"` mode the line loss is counted only in T_sys, never also subtracted from the signal.

### 2.4 Budget

| Quantity | Formula |
|---|---|
| Received isotropic power, RIP (dBm) | EIRP − FSPL |
| Carrier power C (dBm, Complex only) | RIP + G_r − line loss |
| C/N0 (dB-Hz) | EIRP − FSPL + G/T + 198.6 |
| Eb/N0 (dB) | C/N0 − 10·log₁₀(data rate in bit/s) |
| C/N (dB) | C/N0 − 10·log₁₀(bandwidth in Hz) |

### 2.5 Bandwidth

A transmitter's **signal bandwidth** B_s: symbol rate × (1 + 0.35), symbol rate = data rate ÷ log₂M, for the PSK, OQPSK, DPSK and QAM types; MSK 1.5 × data rate; non-coherent FSK 2 × data rate. A receiver in `"auto"` bandwidth uses the B_s of the transmitter it ends up linked to; in `"manual"` it uses `bandwidth_mhz`. These are noise-bandwidth approximations (`ponytail:` comment in code); Eb/N0, BER and margin don't depend on them, only C/N does.

### 2.6 BER

Gray coding, AWGN, Q(x) = ½·erfc(x/√2), γ = linear Eb/N0, k = log₂M:

| Modulation | BER |
|---|---|
| BPSK, QPSK, OQPSK, MSK | Q(√(2γ)) |
| 8PSK, 16PSK | (2/k)·Q(√(2kγ)·sin(π/M)) |
| DPSK | ½·e^(−γ) |
| FSK (non-coherent, binary) | ½·e^(−γ/2) |
| 16QAM, 64QAM, 256QAM | (4/k)·(1 − 1/√M)·Q(√(3kγ/(M − 1))) |

**Coding gain** adds to γ in dB before the formula: BER = f(γ_dB + coding_gain_db). This is a flat-shift simplification of a real coded curve (`ponytail:` comment; named-code curves can replace it later).

Reference values the formulas give (checked numerically 2026-12-11; they match the textbook figures), uncoded required Eb/N0 in dB:

| | BPSK/QPSK/OQPSK/MSK | 8PSK | 16PSK | DPSK | FSK | 16QAM | 64QAM | 256QAM |
|---|---|---|---|---|---|---|---|---|
| BER 1e-6 | 10.53 | 13.95 | 18.44 | 11.18 | 14.19 | 14.40 | 18.78 | 23.51 |
| BER 1e-5 | 9.59 | 12.97 | 17.44 | 10.34 | 13.35 | 13.43 | 17.79 | 22.50 |

### 2.7 Required Eb/N0, margin and status

- Required Eb/N0 = the γ_dB at which the uncoded BER equals `target_ber` (bisection over −10…60 dB, 80 iterations), minus `coding_gain_db`.
- Margin = Eb/N0 − required Eb/N0.
- **Status:** **Up** when margin ≥ `marginal_below_db`; **Marginal** when 0 ≤ margin < `marginal_below_db`; **Down** when margin < 0, or with a reason: "terrain", "off" (either end disabled), "no transmitter" (Auto found none in band, or `link_from` doesn't resolve), "relay input down", "relay input missing", "relay loop".

### 2.8 Pairing

- **Named:** the receiver evaluates the transmitter `link_from` names, at that transmitter's frequency (auto-tracking, like STK). A Jammer cannot be named (C3b).
- **Auto:** candidates are the enabled comm transmitters on **other** owners whose band overlaps the receiver's: with `"auto"` bandwidth, the receiver's `frequency_mhz` lies inside the transmitter's f ± B_s/2; with `"manual"`, the intervals f_tx ± B_s/2 and f_rx ± B_rx/2 overlap. The candidate with the highest C/N0 this tick wins. Ties go to the first in owner order, then attachment order. The rest are ignored in C3a and become interference in C3b.

### 2.9 Relays

- A comm Transmitter with `relay_of` set re-sends what that Receiver (same owner) gets. If the input receiver is Down or missing, the relay transmits nothing, and receivers linked to it show "relay input down" / "relay input missing".
- **Bent-pipe:** the end-to-end C/N0 combines in linear terms, 1/(C/N0)_end = Σ 1/(C/N0)_hop. The source transmitter's modulation, data rate and coding gain pass through; the relay's own Signal fields are ignored.
- **Regenerative:** each hop is evaluated with its own transmitter's modulation, coding gain and the source's data rate. End-to-end BER combines hop by hop as p = p₁(1 − p₂) + p₂(1 − p₁). The reported margin is the worst hop's margin; the status is from that margin.
- Mixed chains are evaluated hop by hop from the source: each regenerative relay starts a new segment; bent-pipe relays inside a segment combine as above; segments combine by BER.
- Up to **8 hops**. A chain that revisits a transmitter is "relay loop"; longer than 8 hops is "relay loop" too. Neither raises.
- Relays are evaluated in dependency order within one tick (a relay's input is evaluated before anything linked to it), so a chain settles in the same tick.

### 2.10 Where it runs

In MainWindow's existing 1 Hz LOS tick, after radars and sensors, over the same platform end states (`EndState`). Results are a per-receiver `LinkResult` (status, reason, range, EIRP, FSPL, RIP, C, G/T, T_sys, C/N0, Eb/N0, required Eb/N0, margin, BER, bandwidth, C/N, source transmitter, hop list). Every evaluation is wrapped like the radar path: one bad attachment is logged once and shows "--", it never kills the tick. Results are cleared on disconnect and on Close/New together with the link lines and any open Link Budget windows' contents (C1/C2's lifecycle lessons).

---

## 3. User interface (C3a)

### 3.1 Inserting

- Transmitter and Receiver appear wherever Radar, Sensor and Antenna are offered: the Insert Object dialog's attached-object list (Insert Default, Define Properties, From File…), the Object Browser's right-click **Add Transmitter** / **Add Receiver**, Copy / Paste / Save to Library.
- New icons `transmitter.svg` and `receiver.svg` (own simple SVGs) in the browser tree.
- **Insert Default:** the defaults in 1.2 and 1.3 (Simple, 1000 MHz, EIRP 50 dBm, 1 Mbit/s, QPSK; Simple, G/T −28 dB/K, Auto). Two default platforms 100 km apart: FSPL 132.4 dB, C/N0 = 50 − 132.4 − 28 + 198.6 = 88.2 dB-Hz, Eb/N0 = 28.2 dB, margin ≈ 17.7 dB → Up.

### 3.2 Properties windows

Same tree-of-pages window as radars.

- **Transmitter:** *Basic* (name, on/off, model, frequency, EIRP or power + line loss); *Signal* (data rate, modulation, coding gain — greyed with tooltip "passed through from the source" while the relay is bent-pipe); *Antenna* (Complex only: C2's embedded-or-linked antenna page, without the sector model); *Relay* (off / relay of a receiver on this platform, bent-pipe / regenerative).
- **Receiver:** *Basic* (name, on/off, model, G/T or noise mode with NF + antenna temperature + line loss or T_sys); *Link* (Link from: "Auto: strongest in band" plus every comm transmitter on every owner, listed "Owner / Name"; Auto centre frequency; bandwidth auto/manual; target BER; Marginal below); *Antenna* (Complex only); *Performance* (live G/T and T_sys, required Eb/N0 for the linked or last-chosen modulation and the target BER, and the free-space range at 0 dB margin: R₀ = R · 10^(margin/20) at the current geometry, "--" when there is no current link).

### 3.3 Results table

- Each Receiver is a child row under its owner; each Transmitter too.
- New columns, after the existing ones: **Eb/N0 (dB)**, **BER** (scientific, e.g. `3.2e-09`; `< 1e-15` below that), **Margin (dB)**, **Link** (`Up`, `Marginal`, `Down: <reason>`).
- Received power goes in the existing **Signal (dBm)** column (C for Complex, RIP for Simple; the tooltip says which).
- Transmitter rows: Link column `transmitting`, or for a relay `relaying` / `no input`. Other columns `--`.
- Radar and sensor rows: unchanged; the new columns read `--`.

### 3.4 Map

- A line between the owners of each evaluated pair (source → receiver, and every relay hop): **green** Up, **amber** Marginal, **red** Down, **dashed** when the reason is terrain. Pairs with reason "off" or "no transmitter" draw nothing.
- New **Show comm links** toggle next to the coverage toggle, on by default, remembered in settings.
- 2D map only (no FlightGear 3D drawing).

### 3.5 Link Budget window

- Opened by double-clicking a Receiver row or its context menu **Link Budget…**. One window per receiver; reopening raises it. Top-level, non-modal, updated every tick, closed automatically when its receiver is deleted.
- Lists in order: transmitter (owner / name) and receiver, range, frequency, EIRP (Complex: power, line loss, antenna gain), FSPL, RIP, G/T (Complex: G_r, T_a, NF, line loss, T_sys), C/N0, data rate, Eb/N0, coding gain, required Eb/N0 at the target BER, margin, BER, bandwidth, C/N, status.
- For a relay chain: one block per hop, then the end-to-end block.
- **Copy** puts the budget on the clipboard as plain text.

### 3.6 Docs

- `progress/HOW_TO_USE.md`: a "Communication links" section (C3a); "Jamming" and "ESM receivers" sections (C3b).
- CEMILAC code walkthroughs: `certification/code_walkthrough/comms_modulation.md`, `comms_link_budget.md` (C3a), `comms_jamming.md` (C3b); `INDEX.md` updated.
- `progress/PROGRESS_LOG.md` entry per build.
- Live checklists: `docs/superpowers/plans/<date>-comm-links-c3a-live-checklist.md` and `...-jamming-c3b-live-checklist.md`.

---

## 4. Jammers, interference and ESM (C3b)

New module `fgcore/comms/jamming.py`.

### 4.1 Jammer transmitter

- A Transmitter with `role = "jammer"`. Simple: `eirp_dbm` is the ERP. Complex: power, line loss and antenna as 2.1. `frequency_mhz` is the centre; `jammer_bandwidth_mhz` the width. **Barrage** and **spot** use the same maths; the technique sets the Insert Default bandwidth and the label (barrage 4000 MHz, spot 10 MHz) and is shown in the results.
- **Insert Default jammer:** Simple barrage, ERP 70 dBm, centre 10,000 MHz, 4000 MHz wide (8–12 GHz). Against the Fire-control preset (9500 MHz, 38 dBi all-round sector, 1 MHz, NF 4 dB) at 50 km: J = 70 − 146.0 (FSPL at 9500 MHz) + 38 − 36.0 (1 MHz of 4000) = −74.0 dBm in band, N = −110 dBm, J/N ≈ 36.0 dB.
- Jammers have no data rate or modulation; their Signal page is hidden. They can't be named in `link_from` and are never Auto candidates.

### 4.2 Jamming power in a victim's band

For each enabled jammer with line of sight (2.2) to the victim's owner, and not on the victim's own owner:

J (dBm) = ERP toward the victim − FSPL(R_j, f_victim) + G_victim toward the jammer + 10·log₁₀(overlap ÷ B_j)

where overlap is the width of the intersection of [f_j ± B_j/2] and [f_victim ± B_victim/2]. Zero overlap = no jamming from that jammer. Several jammers add in linear power.

### 4.3 Radar under jamming

- Victim band: the radar's frequency and receiver bandwidth, from its RF values or else its preset. N = −174 + 10·log₁₀(B_Hz) + NF (the existing `receiver_noise_floor_dbm`).
- Radar gain toward the jammer: pattern antenna = peak gain + pattern value; sector antenna = the radar's own antenna gain (RF or preset) inside the sector, that gain − `floor_db` outside. It is evaluated with the beam where the signal is evaluated: the current boresight, or for a held paint of a scanning radar, the paint direction (target azimuth, beam elevation — C2 plan ruling 7).
- S/(N+J) = SNR ÷ (1 + J/N) in linear terms; SNR is exactly what the radar computes today (abstract or RF). Pd = Pfa^(1/(1 + S/(N+J))). J = 0 → identical to today.
- The radar's `system_losses_db` is not applied to J (it is a lumped transmit-and-receive loss; documented).
- **J/S (dB)** = J − S, with S the received signal power: the RF model's received power, or for an abstract radar S = N + 10·log₁₀(SNR).

### 4.4 Burn-through range

The range R_bt from the radar, along the current radar→target bearing and elevation, at which Pd with jamming = 0.5 for this target's RCS toward the radar. Solved by bisection on range (1 m … 2 × the radar's unjammed 0.5-Pd range, 60 iterations). A jammer on the **target's own owner** moves with the target (self-protection: J ∝ 1/R²); any other jammer stays where it is (stand-off). "--" when no jammer is in band. Check: with J/N ≫ 1 and a self-protection jammer, the solver matches the closed form for an RF radar with no losses, R_bt = √(P_t·G·σ ÷ (4π·ERP_inband·(S/J)_req)), where ERP_inband = ERP_j × overlap ÷ B_j, G is the radar gain toward the target (the jammer on it shares that direction) and (S/J)_req = the SNR needed for Pd 0.5.

### 4.5 Comms under jamming and interference

- J₀ = J ÷ B_rx (4.2, with the comm receiver's band and its gain toward the jammer: Complex = antenna gain; Simple = the same G/T as the signal, i.e. an omni-shaped receiver).
- I₀: the same calculation for every other enabled comm transmitter on another owner whose signal band overlaps the receiver's (not the linked one, not relays of the linked chain), with B_j replaced by its B_s.
- Eb/(N₀ + J₀ + I₀) replaces Eb/N0 in 2.4–2.7; C/(N+J+I) replaces C/N. Each relay hop gets its own J and I.
- The Link Budget window adds J, I, C/(N+J+I) and "jammed by …" lines; the Link column says `Down: jammed` when the margin is lost to jamming (margin without J and I ≥ 0, with them < 0).
- Radar pulses as interference to comm receivers: not modelled (documented).

### 4.6 ESM/RWR receiver

- A Receiver with `role = "esm"`. Simple: `gain_dbi` in every direction. Complex: C2 antenna gain toward the emitter, minus `line_loss_db`.
- **Hears** an emitter when its frequency band overlaps [esm_min, esm_max], it has line of sight, and P_r = EIRP toward the ESM + G_r − FSPL(R, f) ≥ `sensitivity_dbm`.
- Emitters: enabled radars (EIRP = power + gain toward the ESM, from RF values or preset, with C2's pattern/sector gain), jammers (total ERP, no band scaling) and comm transmitters.
- **Scanning radars:** the gain toward the ESM uses C2's `rwr_result` logic — the current beam position or the held sweep paint, whichever is higher — refactored so the gain is shared and the `SweepTracker` key is unchanged.
- **Replacing the RWR (opt-in):** an owner (platform or SUT) with **at least one enabled ESM receiver** takes its RWR result from those receivers (any one hears = heard), replacing the preset intercept range and the 8-octant model for that owner. SUT RWR and Emitter RWR columns, the RWR scope and the RWR map blips all read it. Owners without one are exactly as before.
- **Insert Default ESM:** Simple, −65 dBm, 500–18,000 MHz, 0 dBi. It hears the presets' main lobes well beyond their old intercept ranges, usually out to the radio horizon (e.g. Long-range search, 125 dBm EIRP at 650 km, 1300 MHz: P_r ≈ −26 dBm). This is physically correct; HOW_TO_USE says so, as the dBm-radar work documented its shorter ranges.
- The ESM child row shows `hears N` with a tooltip listing "Owner / Name (P_r dBm)".

### 4.7 C3b UI additions

- Jammer role on the Transmitter *Basic* page (role, technique, ERP/power, centre frequency, bandwidth); Insert Object and Add menus get **Add Jammer** (a Transmitter with role jammer).
- ESM role on the Receiver *Basic* page (role, sensitivity, frequency range, gain or antenna).
- Results table: two more columns, **J/S (dB)** and **Burn-through (km)**, filled on radar rows when a jammer is in band; `--` otherwise. Jammer rows: Link column `jamming`.
- Map: a thin dotted purple line from each jammer to each victim owner it jams (J/N > 0 dB), under the same **Show comm links** toggle.

---

## 5. Out of scope

- Atmospheric absorption, rain loss, multipath, sky/sun noise temperature: roadmap Phase 3.
- Named FEC codes with tabulated coded-BER curves (coding gain is a flat shift).
- Deception jamming (false targets, range-gate pull-off), DRFM.
- Radar pulses interfering with comm receivers; comm signals interfering with radars.
- Polarization and cross-pol loss.
- Doppler, fading, multi-path BER.
- Platform-vs-platform radar detection other than through the SUT (unchanged from C1).
- 3D FlightGear drawing of links.
- STK's `.x` transmitter files (undocumented AGI format); From File reads FlightCore's own library.

---

## 6. Testing

Verify scripts go in the scratchpad (copied to the repo root to run, then deleted); pass line `ALL_CHECKS_PASSED`.

**Baseline (before any C3a code change):** extend the C2 capture script to the C3 baseline (`c3_baseline.json`) on master `80de1b35`. Re-check `REGRESSION_OK` after C3a and after C3b with no transmitter or receiver attached.

**In-repo test:** `tests/check_comms_physics.py`, plain `assert`s, run with `python tests/check_comms_physics.py`, printing `COMMS_PHYSICS_OK`. It holds the pure-physics checks below so `fgcore/comms` has a test in the repo.

**Pure physics:**
- The required-Eb/N0 table in 2.6, to ±0.02 dB, for both BERs.
- BER monotonic in γ for every modulation; coding gain shifts required Eb/N0 by exactly its value.
- T_sys and G/T against hand-worked examples (NF 3 dB, L 0 dB, T_a 290 → 580 K; L 2 dB adds T₀(L−1) and scales the receiver term by L).
- The 3.1 default-pair C/N0 example (88.2 dB-Hz at 100 km).
- Bent-pipe: two equal hops lose exactly 3.01 dB of C/N0. Regenerative: p₁ = p₂ = 1e-6 → 2e-6 (to 1e-12).
- Band overlap: full, partial, none, touching edges.
- C3b: J = 0 gives a Pd bit-identical to today's; burn-through solver vs the closed form in 4.4 within 0.5%; J/S sign and units against a hand example (the 4.1 numbers).

**Offscreen MainWindow probes** (temporary `db_path`, `QMessageBox` patched, no FlightGear):
- Insert Default transmitter + receiver on two platforms → Up with the expected margin.
- Terrain-blocked pair → `Down: terrain`, dashed red line.
- Relay chain SUT → relay aircraft → ground, both modes; relay loop; 9-hop chain → `relay loop`.
- Deleting a linked transmitter → `no transmitter`; renaming updates `link_from`.
- Disconnect, and Close → New, clear link rows, link lines and Link Budget window contents.
- Scenario v4 save → load round trip with cross-owner `link_from` remapped; v1, v2, v3 files load unchanged.
- Library save → load at the 4 MiB cap; paste onto another platform.
- Tick time: 20 transmitters × 20 receivers (plus 5 jammers in C3b) adds < 50 ms per tick on the development PC.
- C3b: a jammer cuts a radar's Detection %; removing it restores the exact old value; an ESM on the SUT replaces SUT RWR; removing it restores the old SUT RWR exactly.

**Older scripts:** the C1/C2 verify scripts still pass (test-side updates only for deliberate changes: the new results-table columns shift column indexes, and scenario files are version 4).

## 7. Live check

After each merge, the user runs the matching live checklist with FlightGear: insert a default pair, fly the SUT out of range and behind terrain, watch Up → Marginal → Down and the map line change; a relay aircraft restores the link (C3a); a barrage jammer near a fire-control radar shortens its detection range and the burn-through figure tracks the SUT's approach; an ESM on the SUT hears a search radar beyond its old intercept range (C3b).
