# STK 11 Emitter, Radar and Transmitter Options — Reference and Gap Map

**Status:** Reference for the user's request on 2026-12-06: "see more detailed options for emitters and transmitters aswell". Each option is mapped to what FlightCore has today and the roadmap phase that adds it. Not a build spec by itself.

**Source:** STK 11 help on the user's install (`D:\agi stk\Help\Content\comm\`): Transmitter Models, Simple/Medium/Complex/Multibeam Transmitter, Modulators, Filter Models, Polarization, Antenna Orientation Methods, Complex Receiver, Monostatic Radar, Search/Track Radar, Radar Cross Section, STK Antenna Models. Only the option names and their meaning are recorded here. No help text or AGI data is copied into FlightCore.

**Status key:** **Have** = works in FlightCore today. **0a** = shown in the new Properties window in this phase, using fields that already exist. Any other phase number is where the roadmap adds it (`2026-12-06-stk-parity-roadmap.md`).

## 1. How STK structures a radar emitter

In STK, a **Radar** is an object attached to a platform (aircraft, facility, ship). Its Basic Definition page has these tabs:

| STK tab | Contents | FlightCore |
|---|---|---|
| **System** | Monostatic, Bistatic Transmitter, Bistatic Receiver | Monostatic only (implicit) |
| **Mode** | Search/Track (waveform, detection, integration, Doppler) or SAR | Search/Track, single pulse |
| **Antenna** | Model, orientation, polarization (embedded or linked Antenna object) | Gain + facing + sector |
| **Transmitter** | Frequency, power, polarization, RF filter, gains/losses | Frequency + power |
| **Receiver** | Noise, RF filter, gains/losses, polarization, STC | Bandwidth + noise figure + losses |
| **Jamming** | Jammers this radar sees | Missing (Phase 2) |
| **Clutter** | Clutter geometry and maps | Missing (Phase 3) |

The target side has **RCS** (per-frequency bands, Swerling case, external RCS files).

**Phase 0a decision:** the emitter's Properties window uses this same page tree. The **Radar** page group has **Mode**, **Antenna**, **Transmitter** and **Receiver** sub-pages, holding today's fields regrouped the way STK groups them (section 6). The Jamming and Clutter pages, and every field FlightCore can't compute yet, are **not shown** until the phase that makes them work, so nothing on screen is fake. Phase 0b makes Radar a real attached object (several per platform).

## 2. Radar Mode: Search/Track (STK)

| Option | Meaning | FlightCore | Phase |
|---|---|---|---|
| Waveform: Continuous Wave | CW radar, no pulses | Missing | 1 |
| Waveform: Fixed PRF | Pulsed radar | Have (implicit) | — |
| PRF / pulse period | Pulse repetition | Have (PRI µs) | 0a |
| Pulse width or duty factor | | Have (pulse width) | 0a |
| Number of pulses | Pulses per dwell | Missing | 1 |
| Unambiguous range / velocity | Derived from PRF | Missing (derived display) | 1 |
| Modulator (pulse modulation, signal PSD) | Spectrum of the pulse | Missing | 1 |
| Probability of detection: CFAR / non-CFAR | Constant false alarm rate detector | Fixed Pfa | 1 |
| Probability of false alarm | | Have (preset Pfa) | 0a (read-only) |
| CFAR reference cells | CA-CFAR loss | Missing | 1 |
| Swerling case 0–IV | Target fluctuation model | Swerling I/II only | 1 |
| Pulse integration: perfect, constant efficiency, exponent, integration file | Multi-pulse gain | Missing | 1 |
| Maximum pulses / goal SNR mode | | Missing | 1 |
| Doppler filters: main-lobe and side-lobe clutter notch | MTI/pulse-Doppler blind speeds | Missing | 1 |
| SAR mode (azimuth resolution, IF bandwidth, range/azimuth broadening) | Imaging radar | Missing | later (Phase 1 note) |

## 3. Antenna (STK)

| Option | FlightCore | Phase |
|---|---|---|
| Model: 40+ analytical patterns (isotropic, dipole, helix, parabolic, Gaussian, pencil beam, cosecant², sinc / Bessel / cosine apertures, square horn, phased array, GPS patterns, optical) and external pattern files | Peak gain only, no pattern | 4 |
| Beamwidth, main-lobe gain, side-lobe level, back-lobe gain | Missing | 4 |
| Orientation: Az-El, quaternion, Euler, YPR; position offset | Facing (azimuth) only | 0a shows facing; full in 4 |
| Polarization: horizontal, vertical, linear (tilt), LHC, RHC, elliptical (axial ratio); receiver cross-pol leakage | Missing | 1 (radar) / 8 (comms) |
| Linked antenna object (shared by several transmitters) | Missing | 0b (object model) + 4 |
| Multibeam (beam table, beam selection: aggregate / max gain / min boresight angle) | Missing | 4 |
| Field of regard / sector | Have (sector width) | 0a |

## 4. Transmitter (STK)

STK models a stand-alone **Transmitter** object (communications or a jammer source) in seven forms:

| Model | Main fields |
|---|---|
| Simple | Frequency, EIRP, data rate, polarization |
| Medium | Frequency, power, antenna gain, polarization |
| Complex | Frequency, power, data rate, full antenna model |
| Multibeam | Per-beam frequency, power, antenna, orientation |
| Cable | Wired link (no antenna) |
| Laser | Optical transmitter |
| Script plugin | User code |

Every model also has:
- **Modulator:** BPSK, QPSK, OQPSK, 8PSK, 16PSK, MSK, FSK, DPSK, NFSK, QAM16/64/128/256/1024, BOC; coded variants (BCH, convolutional); jammer modulators (wideband/narrowband Gaussian or uniform; **pulsed signal**: pulse period, width, count); external modulator file. Signal bandwidth auto-scaled from data rate or set by hand (symmetric/asymmetric); CDMA spreading (chips/bit).
- **Filter:** Bessel, Butterworth, Chebyshev, elliptic, raised-cosine / root-raised-cosine, Gaussian / Hamming / cosine windows, rectangular, sinc, FIR / IIR, RC low-pass, external.
- **Additional gains and losses:** a table of named post-transmit gains/losses.
- **Re-transmitter** variants (transponders) for Simple/Medium/Complex.

**FlightCore:** a radar emitter's transmitter side has frequency and peak power (dBm) today. Stand-alone communications transmitters/receivers, modulation, BER and data links are **Phase 8** (new object types: communication links). Jammer transmitters (noise barrage/spot and pulsed) are **Phase 2**.

## 5. Receiver (STK, Complex model)

| Option | FlightCore | Phase |
|---|---|---|
| Frequency (fixed or auto-track) | Same as transmitter (monostatic) | — |
| Antenna-to-LNA line loss, LNA gain, LNA-to-receiver line loss | Lumped into system losses | 3 |
| System noise temperature (constant or computed: antenna noise, sky/sun/Earth, rain) | Noise figure only (290 K reference) | 3 |
| Bandwidth (fixed or auto-scaled) | Have (receiver bandwidth) | 0a |
| Demodulator, link margin (BER, C/N, Eb/No) | Missing | 8 |
| Filter | Missing | 3 |
| Pre-receive / pre-demodulation gains and losses table | Have (one lumped "system losses" value) | 0a; table in 3 |
| Polarization and cross-pol leakage | Missing | 1 |
| STC (sensitivity time control) map | Missing | 1 |

## 6. Phase 0a: Emitter Properties page tree

Shown for every emitter (Aircraft, Facility, Ship, Marine craft). Every field below exists in FlightCore today and keeps its current meaning and validation (`AddEmitterDialog`):

- **Basic:** name, latitude, longitude, detection range ring (km).
- **Radar** (Radar type preset, or "None"; "Use real RF values" switch):
  - **Mode:** search/track, pulsed (fixed PRF). Pulse width (µs), PRI (µs), PRF shown alongside (1/PRI), probability of false alarm (read-only, from the preset).
  - **Antenna:** gain (dBi), mast/antenna height (m AGL), facing (°), sector width (°). Facing and sector are for Facility, Ship and Marine craft only; an Aircraft emitter uses its own heading.
  - **Transmitter:** frequency (MHz), peak power (dBm).
  - **Receiver:** bandwidth (MHz), noise figure (dB), system losses (dB).
- **EOIR:** EOIR sensor preset.
- **Route/Pattern:** Aircraft emitters only.
- **3D Model:** the model its kind uses (from the Platform Library).

Later phases add their fields to these same pages (for example Phase 1 adds number of pulses, Swerling case, integration and CFAR to **Mode**; Phase 4 adds the antenna pattern model to **Antenna**).

## 7. Beyond STK: emitter options FlightCore's EW use needs

STK models a radar mostly for detection. FlightCore also feeds RWR displays and PDW export (Jaitra RF Studio), which need the emitter's *signal behaviour* over time. STK has none of these as radar settings; they are recommended for **Phase 1/2** and listed here so they are not forgotten:

- **PRI type:** fixed, staggered (list of PRIs), jittered (± %), dwell-and-switch, sliding.
- **RF type:** fixed, frequency agile / hopping (list or band + hop rate), pulse-to-pulse diversity.
- **Scan:** circular (rotation period), sector (width, rate), raster, conical, track (no scan), electronic (phased array).
- **Intrapulse modulation:** none, LFM chirp (bandwidth), Barker / polyphase codes.
- **Emission control:** on/off schedule, radiate on detection only.

These change what the RWR and PDW stream see (pulse timing, frequency, scan illumination), not just whether the SUT is detected.
