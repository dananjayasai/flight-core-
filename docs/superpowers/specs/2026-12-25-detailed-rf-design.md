# Detailed RF (STK property pages, group C) - design

Date: 2026-12-25. Status: approved in brainstorming (2026-12-24), to be built.

The STK "everything editable" work has five groups: A routes and positions
(merged), B per-object graphics (merged), C detailed RF (this spec), D
scenario-wide settings, E edit from the 3D View. The STK pages this group
follows are transcribed in `docs/stk_reference/stk_property_pages.md`
(Antenna, Transmitter, Receiver, Radar).

## 1. Goal

FlightCore already models radars with a real dBm link budget (peak power,
gain, frequency, pulse width, PRI, bandwidth, noise figure, losses),
pattern antennas, transmitters, receivers and jammers. Missing, against
STK:

- a radar detects with ONE pulse only (Pd = Pfa^(1/(1+SNR)), Swerling 1),
  which is why real spec-sheet ranges come out longer than FlightCore's;
- no PRF / unambiguous range / unambiguous velocity or duty-factor inputs;
- no polarization, no "Additional Gains and Losses", no absolute back-lobe
  gain;
- no rain, no ground clutter.

This group adds all of these. **Every new setting defaults to today's
behaviour**: 1 pulse, Swerling 1, the preset's Pfa, no polarization, no
extra gains or losses, the relative sidelobe floor, no clutter, no rain.
Old database rows, library files and scenario files give exactly today's
numbers.

## 2. User decisions (brainstorming answers)

- Scope: all four offered parts - radar waveform + integration,
  polarization, extra gains/losses + back lobe, rain + ground clutter.
- Pulse integration maths: exact (approach A), checked by simulation.
- Number of pulses: fixed, or Auto from the scan.
- Rain: one rate for the whole scenario (Scenario Properties > RF Environment).
- Clutter: picked per radar.
- Polarization tilt: measured from the horizon (does not roll with the platform).

## 3. Settings and storage

All new settings live in plain dicts / fields on the existing dataclasses
in `fgcore/attachments/model.py`, the same way radar `rf` already does.
Attachments are already saved as dicts (database JSON, scenario files,
platform library files), so the new keys ride along; a missing key means
the default. Every value read from a file is type- and range-checked by
the existing validation path (`validate_attachment_dict`,
`radar_field_errors`, `transmitter_field_errors`,
`receiver_field_errors`, `antenna_field_errors`), and the forms show the
same errors under the field.

### 3.1 Radar (`RadarSettings`)

- `waveform: dict | None = None` (None = 1 pulse, non-coherent, Swerling 1,
  preset Pfa):
  - `n_pulses`: int 1..10000 (used when `pulses_auto` is false);
  - `pulses_auto`: bool; Auto works out N from the scan (4.2);
  - `dwell_ms`: 0.01..100000, the time on target for Auto when the antenna
    does not scan (fixed, track, legacy sector antenna);
  - `integration`: `"coherent"` or `"noncoherent"`;
  - `swerling`: int 0..4;
  - `pfa`: None (the preset's) or 1e-12..0.1;
  - `prf_input`: `"prf"`, `"range"` or `"velocity"` and `pw_input`:
    `"width"` or `"duty"` - which field the user types; UI state only.
    The stored truth stays `rf["pri_us"]` and `rf["pulse_width_us"]`.
- `clutter: dict | None = None` (None = no clutter):
  - `ground`: one of `sea_calm`, `sea_rough`, `desert`, `farmland`,
    `woods`, `hills`, `mountains_city`;
  - `gamma_db`: None (the ground type's value) or -60..10;
  - `cancellation_db`: 0..80 (Doppler/MTI clutter rejection).
- `polarization: dict | None = None` (4.3).
- `gains_losses: list | None = None` (3.4), applied once to the round trip.

Auto pulses and clutter need the RF (dBm) model (`rf` set): they use PRF
and pulse width. On an abstract-preset radar they are ignored (N falls
back to `n_pulses`, clutter to none) and the form greys them out with a
tooltip saying why. `radar_warnings` gains a line for each case.

### 3.2 Transmitter and Receiver (`TransmitterSettings`, `ReceiverSettings`)

- `polarization: dict | None = None` (4.3);
- `gains_losses: list | None = None` (3.4): on a transmitter it adds to
  EIRP, on a receiver to the received power.

### 3.3 Antenna (`AntennaSettings`)

- `back_lobe_dbi: float | None = None`, -60..30. None = today's floor
  (peak - `floor_db`); a value = the pattern never drops below this
  absolute gain (STK's back-lobe gain). Applied wherever the floor is
  applied today (`fgcore/antennas/patterns.py`, `fgcore/comms/links.py`,
  `fgcore/los/attachment_detection.py` `_gain_toward`).

### 3.4 Polarization and gains/losses shapes

- Polarization: `{"type": "linear" | "rhc" | "lhc", "tilt_deg": -90..90,
  "floor_db": -100..0}`. `tilt_deg` only matters for linear (0 =
  horizontal, 90 = vertical, from the horizon). `floor_db` is the cross-pol
  leakage floor used when this end RECEIVES (default -60).
- Gains/losses: a list of at most 20 `{"name": str (at most 40 chars),
  "db": -100..100}`; negative = loss. The total is the sum.

### 3.5 Scenario RF Environment

- `ScenarioInfo.rf_environment: dict | None = None`, saved as
  `meta["rf_environment"]`: `{"rain": bool, "rain_rate_mm_h": 0..300,
  "rain_top_km": 0..20}`. Defaults when the page is first opened: rain off,
  25 mm/h, 5 km.
- Scenario `SCHEMA_VERSION` 7 -> 8; 1..7 still load (no environment = no rain).

## 4. Maths

### 4.1 Pulse integration (`fgcore/los/pulse_integration.py`, new, stdlib only)

Square-law detector, noise power normalised to 1 per pulse, N pulses,
per-pulse mean SNR S (linear).

- Threshold T: the solution of Q(N, T) = Pfa, where Q is the upper
  regularised incomplete gamma for integer N,
  Q(n, x) = e^-x * sum_{k<n} x^k / k!. Found by bisection on T.
- Signal energy: the total non-centrality lambda over the N pulses has
  mean N*S; the target model sets its spread:
  - Swerling 0: lambda = N*S exactly (Poisson mixing weights);
  - Swerling 1 (slow): lambda ~ Gamma(shape 1, scale N*S);
  - Swerling 2 (fast): Gamma(N, S);
  - Swerling 3 (slow): Gamma(2, N*S/2);
  - Swerling 4 (fast): Gamma(2N, S/2).
- The integrated statistic given lambda is a Poisson(lambda) mixture of
  Gamma(N + k) variables, so
  Pd = 1 - sum_k w_k * P(N + k, T),
  where P = 1 - Q (lower regularised) and w_k are the Poisson weights
  (Swerling 0) or the negative-binomial weights a Gamma mixing gives
  (cases 1-4), computed in log space. P(N + k, T) falls to nothing once
  N + k is well past T, so the sum stops at k = T + 10*sqrt(T) + 50 - a
  fixed, small number of terms however large S is.
- Coherent integration: one look with SNR N*S; the fluctuation keeps its
  slow form (cases 1 and 2 -> Swerling 1; cases 3 and 4 -> Swerling 3;
  case 0 stays 0).
- `required_snr(pd, pfa, n, integration, swerling)`: bisection in dB on
  the same function (burn-through uses it).
- N = 1, Swerling 1 equals `detection_probability_from_snr` exactly (the
  check asserts it).
- Interface: `pd_integrated(snr_linear, pfa, n=1, integration="noncoherent",
  swerling=1) -> float` and `required_snr(...)`; plus
  `radar_pd(settings: RadarSettings, preset_pfa, snr_linear, antenna,
  frequency_mhz) -> (pd, n_used)` that reads the waveform (4.2) and is the
  ONE function every radar Pd goes through.

### 4.2 Auto pulse count

N = max(1, floor(time_on_target_s * PRF)), PRF = 1e6 / `pri_us`.
- Rotating antenna: time on target = azimuth beamwidth / (360 /
  `scan_period_s`).
- Sector scan: azimuth beamwidth / sweep rate, the sweep rate being the
  one the existing scan code uses for `scan_width_deg` and `scan_period_s`.
- Fixed or track antenna, or a legacy sector antenna (no beamwidth):
  `dwell_ms`.
Beamwidth comes from `fgcore/antennas/patterns.py` `beamwidths_deg`.

### 4.3 Polarization loss (`fgcore/los/rf_environment.py`, new)

`polarization_loss_db(tx, rx)` (both dicts or None), never more than
-`rx["floor_db"]`:
- either side None: 0 dB;
- linear vs linear: -10 log10(cos^2(tilt difference));
- linear vs circular: 3 dB;
- same-hand circular: 0 dB; opposite-hand: the floor.

Used on one-way paths only: comm link hops, jammer -> victim (a radar
victim receives with its own polarization and floor), radar -> ESM
receiver. A radar's own echo is treated as matched.

### 4.4 Rain (`fgcore/los/rf_environment.py`)

- Specific attenuation gamma_R = k * R^alpha dB/km, k and alpha from
  frequency with the ITU-R P.838-3 formula (horizontal coefficients;
  constants transcribed from memory - a known risk, to be checked against
  the user's copy of the recommendation if one is on disk). Under 1 GHz
  rain is ignored.
- Path loss = gamma_R * (the length of the straight path below the rain
  top), from both ends' altitudes above sea level: both above = 0, both
  below = the whole slant range, one each side = the slant range times the
  fraction below.
- A radar echo pays it twice; one-way links and jamming once.

### 4.5 Clutter (`fgcore/los/rf_environment.py`)

Constant-gamma ground clutter at the target's slant range R:
- radar height above its local ground h (the observer's AGL); no clutter
  when R <= h;
- grazing angle psi = asin(h / R);
- sigma0 = 10^(gamma_db / 10) * sin(psi), gamma from the ground type:
  sea_calm -40, sea_rough -25, desert -20, farmland -15, woods -12,
  hills -10, mountains_city -5 dB (typical values; the user can override);
- cell area A = min(R * theta_az * (c * tau / 2) / cos(psi),
  pi/4 * (R * theta_az) * (R * theta_el) / sin(psi)), theta in radians
  from the beamwidths (legacy sector antennas: the `rf` gain gives no
  beamwidth, so 1 degree is used - `ponytail:` comment);
- clutter-to-signal C/S = sigma0 * A * G_c^2 / (sigma_t * G_t^2), G_c the
  antenna gain toward the ground patch (the target's azimuth, elevation
  -psi) and G_t toward the target, both from the existing gain lookup;
- after cancellation C counts like noise: SINR = S / (N + J + C /
  10^(cancellation_db / 10)), then 4.1.
- `ponytail:` real clutter does not average down like noise over the
  pulses; a per-pulse clutter model is the upgrade if that matters.

### 4.6 Gains and losses

The list total adds to: a transmitter's EIRP, a receiver's received power,
a radar's two-way budget (once, next to `system_losses_db`).

## 5. Where the code changes

- `fgcore/los/pulse_integration.py` (new): 4.1, 4.2.
- `fgcore/los/rf_environment.py` (new): 4.3, 4.4, 4.5 and the
  `RfEnvironment` value (`rain`, `rain_rate_mm_h`, `rain_top_km`) with
  `from_dict`.
- `fgcore/attachments/model.py`: the fields of section 3 and their checks.
- `fgcore/antennas/patterns.py` and `fgcore/comms/links.py`: the absolute
  back lobe.
- `fgcore/los/attachment_detection.py`: `radar_detects`, `_jammed` and the
  Performance-curve function go through `radar_pd`, with rain, clutter and
  the radar's gains/losses in the budget; new optional `env:
  RfEnvironment | None = None` argument.
- `fgcore/comms/jamming.py`: burn-through with `required_snr` of the
  radar's waveform; jamming power with polarization and rain.
- `fgcore/comms/links.py`: each hop adds polarization loss, both ends'
  gains/losses and rain; `HopResult` gains `pol_loss_db`, `extra_db`,
  `rain_db` (all 0 when unused) and `fgcore/comms/report.py` prints them
  when non-zero; `evaluate_links` and `jammer_sources` take `env`.
- `fgcore/comms/esm.py`: radar -> ESM receiver gets polarization and rain.
- `fgcore/mapping/scenario.py`: schema 8, `meta["rf_environment"]`.
- `fgcore/gui/main_window.py`: builds the `RfEnvironment` from the
  scenario and passes it into the detection and link ticks.
- GUI: section 6.

## 6. Pages

Two shared widgets in a new `fgcore/gui/widgets/rf_widgets.py`:
`PolarizationBox` (type None / Linear / RHC / LHC, tilt, leakage floor)
and `GainsLossesTable` (name + dB rows, Add / Remove, total below).

- Radar:
  - Mode: a Waveform group - pulse rate (PRF kHz / unambiguous range km /
    unambiguous velocity m/s, one typed, the others shown greyed:
    range = c * PRI / 2, velocity = lambda * PRF / 4); pulse length (width
    us / duty factor); number of pulses (number or Auto, dwell ms, "N in
    use" readout); integration; target model; Pfa (From preset or a value).
    Typing PRF / range / velocity / duty writes `rf["pri_us"]` /
    `rf["pulse_width_us"]`.
  - Transmitter: PolarizationBox (no floor) and GainsLossesTable "applied
    once to the round trip".
  - Receiver: the radar's leakage floor (stored in its polarization dict).
  - Clutter (new page): Clutter on/off, ground type, gamma override,
    cancellation.
  - Performance: the curve uses everything above; shows N in use.
- Transmitter attachment > Signal: PolarizationBox (no floor) and
  GainsLossesTable.
- Receiver attachment > Link: PolarizationBox (with floor) and
  GainsLossesTable.
- Antenna > Model: Back lobe: "dB below peak" (today's field) or "absolute
  dBi".
- Scenario Properties > RF Environment (new page): rain on/off, rate, top
  height.
- Apply / Cancel / OK as on every page; an error label under a bad value.

## 7. Tests

- `tests/check_pulse_integration.py`: exact Pd vs a seeded random-pulse
  simulation (Swerling 0-4, N = 1, 4, 10, coherent and non-coherent,
  within simulation error); N = 1 Swerling 1 equals today's formula;
  `required_snr` inverts `pd_integrated`; Auto pulse counts; a speed bound.
- `tests/check_rf_environment.py`: the polarization table and floor;
  rain constants at known frequencies and the below-the-top path geometry;
  clutter area, sigma0 and C/S against hand-worked numbers.
- `tests/check_detailed_rf.py`: unset fields give exactly today's
  `radar_detects`, link and jamming numbers; bad values rejected;
  attachment dicts round-trip; scenario 8 round-trip, 7 loads.
- `tests/check_detailed_rf_ui.py` (offscreen, temporary database): every
  new page's edit / Apply / Cancel, the derived PRF fields, the RF
  Environment page, the new link-report lines.
- Every existing `tests/check_*.py` passes unchanged.

## 8. Build order

One branch (`feature/detailed-rf`), one plan, two parts: Part 1 waveform
and integration, polarization, gains/losses, back lobe; Part 2 rain,
clutter, RF Environment page. Merge asked once both parts pass. No 3D View
change.

## 9. Not in this group

STK's Modulator, Filter and Doppler-filter tabs (clutter cancellation
stands in); SAR and bistatic modes; rain outage percent (needs ITU world
rain maps); polarization that rolls with the platform; per-pulse clutter
statistics; clutter from land-cover data.
