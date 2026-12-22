# Code Walkthrough: `fgcore/comms/modulation.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 101
**Requirements traced (if any):** None currently tagged — this file (and the new `fgcore/comms/` directory, like `fgcore/los/` and `fgcore/antennas/`) post-dates `PSAC.md` §1.1's current in-scope table and has no `BASELINE_REQUIREMENTS.md` REQ-* entries at all. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This module gives the digital-modulation half of a communication link budget (design in `docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md` §§2.5 to 2.7): the bit error rate (BER) of eleven modulations against Eb/N0, the Eb/N0 a target BER needs, and the bandwidth a signal occupies. Every BER formula is the standard additive-white-Gaussian-noise result with Gray coding from Sklar (*Digital Communications*) or Proakis (*Digital Communications*). The Gaussian tail function Q(x) comes from `math.erfc`, so there is no SciPy or NumPy dependency, and the module imports nothing from FlightCore (plain Python, no Qt).

Its callers are `fgcore/comms/links.py` (`_combine` calls `ber` and `required_ebno_db`, `_bandwidth_mhz` and `_combine` call `signal_bandwidth_hz`) and `fgcore/attachments/model.py`, which imports only `MODULATIONS` to validate a Transmitter's modulation name. The pure checks that cover it are in `tests/check_comms_physics.py` (run: `python tests/check_comms_physics.py`, prints `COMMS_PHYSICS_OK`).

## 2. Walkthrough

### 2.1 Constants

- **What it does:** `MODULATIONS` is the tuple of eleven names (`BPSK`, `QPSK`, `OQPSK`, `8PSK`, `16PSK`, `MSK`, `DPSK`, `FSK`, `16QAM`, `64QAM`, `256QAM`). `BITS_PER_SYMBOL` maps each to k, the log₂ of its constellation size M (1, 2, 2, 3, 4, 1, 1, 1, 4, 6, 8). `ROLLOFF = 0.35` is the raised-cosine roll-off of the automatic bandwidth. `_SEARCH_LOW_DB = -10.0`, `_SEARCH_HIGH_DB = 60.0` and `_SEARCH_STEPS = 80` bound the required-Eb/N0 search.
- **Why it's built this way:** Named constants so a number in a formula can be traced; the module-level `MODULATIONS` tuple is the single list the validator, the forms and the BER code share.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `check_comms_physics.py` asserts that its table covers exactly `set(MODULATIONS)`, so adding a modulation without a BER expression and a table row fails the check.

### 2.2 `q_function()`

- **What it does:** `Q(x) = 0.5 · erfc(x / √2)` using `math.erfc`.
- **Why it's built this way:** The identity between the Gaussian tail and the complementary error function (Sklar appendix B) avoids a numerical-integration or SciPy dependency; `erfc` keeps full relative precision in the far tail, which matters at BERs near 1e-15.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Covered indirectly: every BER and every required-Eb/N0 value in the check's table goes through it (§2.3, §2.4).

### 2.3 `ber_uncoded()`

- **What it does:** Looks up k, converts Eb/N0 from dB to the linear ratio γ = 10^(dB/10), and evaluates the modulation's expression with Gray coding:
  - BPSK, QPSK, OQPSK, MSK: `Q(√(2γ))` (QPSK and OQPSK are two independent BPSK channels in quadrature; coherent MSK has the same curve; Sklar ch. 4).
  - 8PSK, 16PSK: `(2/k) · Q(√(2kγ) · sin(π/M))`, the nearest-neighbour approximation (Proakis ch. 4).
  - DPSK: `0.5 · exp(−γ)`, exact for binary differential detection.
  - FSK (non-coherent binary): `0.5 · exp(−γ/2)`, exact.
  - 16QAM, 64QAM, 256QAM: `(4/k) · (1 − 1/√M) · Q(√(3kγ/(M−1)))`, the square-QAM nearest-neighbour approximation (Proakis ch. 4).
  The result is clamped with `min(ber, 0.5)`. An unknown name raises `KeyError` at the `BITS_PER_SYMBOL` lookup.
- **Why it's built this way:** One function with one branch per formula family, so the curve a link evaluates and the curve the required-Eb/N0 search inverts are the same code.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The 0.5 clamp: the approximate M-PSK and M-QAM forms can exceed 0.5 at very low Eb/N0 (the multiplier 2/k or 4/k times a Q value near 0.5), which is not a probability; 0.5 is a coin toss. The check asserts `max(values) <= 0.5` over Eb/N0 −10 to 30 dB and that each curve is monotonically non-increasing (`a >= b` over 81 steps of 0.5 dB). The local name `ber` inside this function shadows the module-level `ber()` function; harmless, since the function never calls it, but a reader should not take them for the same thing. The M-PSK and M-QAM forms are approximations (they ignore multi-bit-error symbol events), accurate at the BERs a link cares about (below 1e-2) and loose near 0.5.

### 2.4 `ber()` — coding gain

- **What it does:** `ber_uncoded(modulation, ebno_db + coding_gain_db)`: forward error correction is a flat shift of the uncoded curve to the left by the coding gain in dB.
- **Why it's built this way:** A named code's real BER curve needs a table per code; the flat shift gives the one number users actually quote (coding gain at a target BER) without that.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** **Known simplification, carries a `ponytail:` comment in the code:** a real coded curve is steeper than the uncoded curve shifted, so a flat shift under-states the BER at high Eb/N0 and over-states it near the threshold; replace with tabulated curves per code if that matters. The check asserts `ber(name, 7.0, 3.0) == ber_uncoded(name, 10.0)` for every modulation.

### 2.5 `required_ebno_db()`

- **What it does:** Inverts the uncoded curve by bisection. It starts with `low = -10 dB`, `high = 60 dB` and repeats `_SEARCH_STEPS = 80` times: `middle = (low + high)/2`; if `ber_uncoded(middle) > target_ber` the answer is above (`low = middle`), otherwise `high = middle`. It returns `high − coding_gain_db`.
- **Why it's built this way:** BER falls monotonically as Eb/N0 rises (asserted by the check), so bisection is guaranteed to converge and needs no derivative or closed-form inverse (there is none for the M-QAM and M-PSK forms). Each halving of a 70 dB interval 80 times leaves an interval of 70/2⁸⁰ dB ≈ 6e-23, far below double-precision resolution, so the accuracy is limited by `ber_uncoded`, not by the search. Because the search runs on the uncoded curve, subtracting the coding gain afterwards is exactly equivalent to evaluating the coded curve.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** A target the curve never reaches inside the interval returns the interval's end: 60 dB for an unreachably small target, or −10 dB for a target above every BER in range (for example, one above 0.5). The check compares every modulation's required Eb/N0 at BER 1e-6 and 1e-5 with the textbook table in spec §2.6 to within 0.02 dB (for example BPSK/QPSK 10.53 and 9.59 dB, 8PSK 13.95 and 12.97, 256QAM 23.51 and 22.50), and asserts that `required_ebno_db(name, 1e-6, 5.0)` equals the uncoded value minus 5.0 to within 1e-12.

### 2.6 `signal_bandwidth_hz()`

- **What it does:** The bandwidth the signal occupies, used as the receiver's noise bandwidth when its bandwidth mode is automatic: MSK `1.5 × data rate`; non-coherent FSK `2 × data rate`; every other modulation `data rate / k × (1 + ROLLOFF)`, that is the symbol rate times 1.35.
- **Why it's built this way:** Textbook occupied-bandwidth rules of thumb for a raised-cosine filtered PSK/QAM signal (Sklar ch. 1), for MSK's main lobe and for binary FSK with tone separation near the bit rate.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** **Known simplification, carries a `ponytail:` comment in the code:** these are rules of thumb, not a filter design. Only the C/N figure reads this; Eb/N0, BER and margin do not, because Eb/N0 divides C/N0 by the data rate alone. The same width also feeds the Auto-band test in `links.auto_transmitter` (see `comms_link_budget.md` §2.8). The check asserts QPSK at 1 Mbit/s gives 0.675 MHz (1e6/2 × 1.35), MSK 1.5 MHz and FSK 2 MHz.

## 3. Standards Conformance

`CODING_STANDARD.md` is explicitly scoped to `fgcore/autopilot/controller.py`, `fgcore/mapping/geo.py`, `fgcore/models/telemetry.py`, "and the requirements-bearing parts of anything new added to that in-scope set". That scope has never been extended to `fgcore/comms/` (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules anyway:

- **§1 (Traceability tag):** Not followed — no `Satisfies:` tag and no REQ-* ID.
- **§2 (Type hints mandatory):** Followed for every function signature.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed — module constants only.
- **§5 (No non-deterministic ordering / no clock reads):** Followed.
- **§6 (Exceptions for I/O failure only):** Partly — `ber_uncoded` raises `KeyError` for an unknown modulation name (a caller-contract error; the attachment validator rejects unknown names before they reach here).
- **§7 (Bounded complexity):** Followed; `ber_uncoded` is a flat branch per formula family and the search is a fixed 80-iteration loop.
- **§8 (Named constants, cited source):** Followed for the roll-off, the search bounds and the source of every formula. The MSK 1.5 and FSK 2 bandwidth multipliers are inline literals.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- `q_function` uses `math.erfc`, so there is no SciPy or numerical-integration dependency, and `erfc` keeps full precision in the far tail, which matters near BERs of 1e-15.
- `ber_uncoded` has one branch per formula family, and `required_ebno_db` inverts the same function. The curve a link evaluates and the curve the search inverts are therefore the same code.
- `required_ebno_db` is a fixed 80-step bisection between -10 and 60 dB. It always converges because BER falls monotonically (asserted by the check), needs no closed-form inverse, and its accuracy is limited by the BER formula, not the search.
- Because the search runs on the uncoded curve, subtracting the coding gain afterwards is exactly the same as evaluating the coded curve.
- The check compares every modulation's required Eb/N0 at BER 1e-6 and 1e-5 with the textbook table to within 0.02 dB (for example BPSK/QPSK 10.53 and 9.59 dB), and asserts that the table covers exactly `MODULATIONS`, so a modulation added without a BER formula fails the check.
- `ber_uncoded` is clamped at 0.5, and the check asserts the curves never exceed it and never rise with Eb/N0.
- Everything is pure maths with named constants (`ROLLOFF`, the search bounds) and no state, so it is fast and deterministic.

**Cons and limits**

- Coding gain is a flat shift of the uncoded curve (`ber`, marked `ponytail:`). A real coded curve is steeper, so this understates BER at high Eb/N0 and overstates it near the threshold.
- Occupied bandwidth (`signal_bandwidth_hz`, marked `ponytail:`) is a rule of thumb, not a filter design. It feeds the C/N figure and the Auto-band test in `links.auto_transmitter`, so a poor value can change which transmitter Auto pairing picks.
- The M-PSK and M-QAM BERs are nearest-neighbour approximations. They are accurate below about 1e-2 and loose near 0.5.
- An unreachable target returns the search interval's end (60 or -10 dB) instead of an error, so a caller cannot tell "very hard" from "impossible".
- An unknown modulation name raises `KeyError`. The attachment validator is relied on to stop it earlier.
- The local `ber` variable in `ber_uncoded` shadows the module-level `ber()` function. It is harmless today but easy to misread.
- The MSK 1.5 and FSK 2 multipliers are inline literals, and `tests/check_comms_physics.py` is the only in-repo test of this module.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** New link-budget maths with no `PSAC.md` §1.1 entry and no requirement IDs.
- **Two known simplifications, each marked `ponytail:` in the code:** coding gain as a flat shift of the uncoded curve (`ber`), and the occupied-bandwidth rules of thumb (`signal_bandwidth_hz`).
- **M-PSK and M-QAM BERs are nearest-neighbour approximations,** clamped at 0.5.
- **Required Eb/N0 is exact to double precision** apart from the BER formula itself; unreachable targets return the interval's end (−10 or 60 dB) rather than raising.
- **Every table value is checked** against the textbook figures to 0.02 dB in `tests/check_comms_physics.py`; that file is committed and is the only in-repo test of this module.
