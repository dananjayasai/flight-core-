"""Antenna gain patterns: the gain (dBi) an antenna has toward any
direction, its peak gain, beamwidths and first sidelobe. See
docs/superpowers/specs/2026-12-11-antenna-patterns-c2-design.md, section
2.1. Every formula is a published textbook result (Balanis, Antenna
Theory; Skolnik, Introduction to Radar Systems; Stutzman and Thiele;
Kraus, Antennas); J1 is Abramowitz and Stegun 9.4.4 / 9.4.6. Plain
Python, no Qt, no SciPy.

Directions are compass azimuth and elevation in degrees. gain_dbi takes
the beam's boresight and the target's direction; models with a round
beam use the angle between the two (the dot product of their unit
vectors), "each axis" models use the azimuth and elevation offsets
separately and add their two patterns in dB. Every model returns at
least peak - floor_db, and anything more than 90 degrees behind an
aperture's boresight gets the floor (an aperture radiates forward)."""

import bisect
import math

from fgcore.attachments.model import (
    GAUSSIAN_INPUT_DIAMETER, GAUSSIAN_INPUT_GAIN, MODEL_COSINE, MODEL_CSC2, MODEL_DIPOLE, MODEL_FILE,
    MODEL_GAUSSIAN, MODEL_HELIX, MODEL_ISOTROPIC, MODEL_PARABOLIC, MODEL_PHASED_ARRAY, MODEL_RECTANGULAR,
    MODEL_SECTOR, SIZE_PHYSICAL, AntennaSettings,
)

_C_M_PER_S = 299_792_458.0
# 10*log10(e) * 4*ln(2): a Gaussian beam's power falls by this many dB
# per (offset / beamwidth)^2, which puts -3.01 dB at half the beamwidth.
GAUSSIAN_DB_PER_UNIT = 10.0 * math.log10(math.e) * 4.0 * math.log(2.0)
# Gain of a practical antenna from its two beamwidths in degrees,
# G = 26000 / (az * el) (Stutzman and Thiele), used by the cosecant-squared
# model when no peak gain is given.
BEAMWIDTH_GAIN_CONSTANT = 26000.0
# STK's Gaussian antenna links its main-lobe gain G and -3 dB beamwidth
# theta by G * theta^2 = pi^2 with theta in radians. With theta in degrees
# that is G = 180^2 / theta^2 = 32400 / theta^2; an elliptical beam uses
# az * el for theta^2. (STK: 1.59733 deg <-> 41.0376 dB.)
GAUSSIAN_BEAMWIDTH_GAIN_CONSTANT = 180.0 ** 2
# -3 dB beamwidth in degrees = constant * wavelength / size.
PARABOLIC_BEAMWIDTH_CONSTANT = 58.9
RECTANGULAR_BEAMWIDTH_CONSTANT = 50.8
COSINE_BEAMWIDTH_CONSTANT = 68.1
# A cosine taper's aperture efficiency relative to a uniform aperture, 8 / pi^2.
COSINE_TAPER_EFFICIENCY = 8.0 / math.pi ** 2
DIPOLE_PEAK_LINEAR = 1.64
DIPOLE_ELEVATION_BEAMWIDTH_DEG = 78.0
DBD_TO_DBI = 2.15
FIRST_SIDELOBE_DB = {
    MODEL_PARABOLIC: -17.6, MODEL_RECTANGULAR: -13.3, MODEL_COSINE: -23.0, MODEL_PHASED_ARRAY: -13.3,
}
MAIN_LOBE_DB = -3.0


def wavelength_m(frequency_mhz: float) -> float:
    """Wavelength in metres of a carrier at frequency_mhz."""
    return _C_M_PER_S / (frequency_mhz * 1e6)


def j1(x: float) -> float:
    """Bessel function of the first kind, order 1. |x| <= 3: Abramowitz
    and Stegun 9.4.4, a polynomial in (x/3)^2 for J1(x)/x (error below
    1.3e-8). |x| > 3: 9.4.6, J1(x) = f1 * cos(theta1) / sqrt(x) with f1
    and theta1 polynomials in 3/x. J1 is odd, so negative x uses -J1(-x)."""
    if x < 0:
        return -j1(-x)
    if x <= 3.0:
        y = (x / 3.0) ** 2
        return x * (0.5 + y * (-0.56249985 + y * (0.21093573 + y * (-0.03954289 + y * (
            0.00443319 + y * (-0.00031761 + y * 0.00001109))))))
    y = 3.0 / x
    f1 = 0.79788456 + y * (0.00000156 + y * (0.01659667 + y * (0.00017105 + y * (
        -0.00249511 + y * (0.00113653 + y * -0.00020033)))))
    theta1 = x - 2.35619449 + y * (0.12499612 + y * (0.00005650 + y * (-0.00637879 + y * (
        0.00074348 + y * (0.00079824 + y * -0.00029166)))))
    return f1 * math.cos(theta1) / math.sqrt(x)


def _unit_vector(azimuth_deg: float, elevation_deg: float) -> tuple[float, float, float]:
    """East, north, up components of a direction."""
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    return math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el)


def off_boresight_deg(boresight_az: float, boresight_el: float, target_az: float, target_el: float) -> float:
    """Angle in degrees between the boresight and the target direction,
    from the dot product of their unit vectors (clamped to [-1, 1])."""
    a = _unit_vector(boresight_az, boresight_el)
    b = _unit_vector(target_az, target_el)
    dot = max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))
    return math.degrees(math.acos(dot))


def _offsets(boresight_az: float, boresight_el: float, target_az: float, target_el: float) -> tuple[float, float]:
    """(azimuth offset wrapped to [-180, 180), elevation offset) in degrees."""
    return ((target_az - boresight_az + 180.0) % 360.0) - 180.0, target_el - boresight_el


def _db(linear: float) -> float:
    """10*log10(linear), with -inf for 0 or less (the floor then applies)."""
    return 10.0 * math.log10(linear) if linear > 0.0 else -math.inf


def _sinc_squared(x: float) -> float:
    """(sin x / x)^2, 1 at x = 0."""
    return 1.0 if abs(x) < 1e-12 else (math.sin(x) / x) ** 2


def _cosine_taper_squared(x: float) -> float:
    """[cos x / (1 - (2x/pi)^2)]^2, the cosine-tapered aperture's power
    pattern normalised to 1 at x = 0. At x = +-pi/2 the bracket is 0/0;
    its limit there is pi/4."""
    denominator = 1.0 - (2.0 * x / math.pi) ** 2
    if abs(denominator) < 1e-9:
        return (math.pi / 4.0) ** 2
    return (math.cos(x) / denominator) ** 2


def _airy(u: float) -> float:
    """[2 J1(u) / u]^2, the uniform circular aperture's power pattern, 1 at u = 0."""
    return 1.0 if abs(u) < 1e-12 else (2.0 * j1(u) / u) ** 2


def _array_factor(n: int, spacing_wl: float, angle_deg: float, steer_deg: float) -> float:
    """[sin(N psi/2) / (N sin(psi/2))]^2 with psi = 2 pi d (sin angle -
    sin steer): the power array factor of N uniform elements spaced d
    wavelengths apart, steered to steer_deg. 1 wherever sin(psi/2) = 0
    (the main beam and any grating lobe)."""
    psi = 2.0 * math.pi * spacing_wl * (math.sin(math.radians(angle_deg)) - math.sin(math.radians(steer_deg)))
    denominator = n * math.sin(psi / 2.0)
    if abs(denominator) < 1e-12:
        return 1.0
    return (math.sin(n * psi / 2.0) / denominator) ** 2


def _size_over_wavelength(s: AntennaSettings, frequency_mhz: float | None) -> tuple[float, float]:
    """(azimuth-axis size, elevation-axis size) in wavelengths for the
    parabolic, rectangular and cosine models. Physical mode divides the
    diameter (parabolic, both axes) or width/height by the wavelength and
    needs frequency_mhz. Beamwidth mode inverts the model's beamwidth
    formula: size/wavelength = constant / beamwidth (parabolic: the
    azimuth beamwidth for both axes, the beam is round). Raises
    ValueError for a physical size with no frequency."""
    constant = {
        MODEL_PARABOLIC: PARABOLIC_BEAMWIDTH_CONSTANT, MODEL_RECTANGULAR: RECTANGULAR_BEAMWIDTH_CONSTANT,
        MODEL_COSINE: COSINE_BEAMWIDTH_CONSTANT,
    }[s.model]
    if s.size_mode == SIZE_PHYSICAL:
        if frequency_mhz is None:
            raise ValueError("A physical antenna size needs a frequency.")
        wl = wavelength_m(frequency_mhz)
        if s.model == MODEL_PARABOLIC:
            return s.diameter_m / wl, s.diameter_m / wl
        return s.width_m / wl, s.height_m / wl
    if s.model == MODEL_PARABOLIC:
        return constant / s.beamwidth_az_deg, constant / s.beamwidth_az_deg
    return constant / s.beamwidth_az_deg, constant / s.beamwidth_el_deg


def _helix_hpbw_deg(s: AntennaSettings) -> float:
    """Kraus's axial-mode helix half-power beamwidth, 52 / (C sqrt(N S))
    degrees, with circumference C and turn spacing S in wavelengths."""
    return 52.0 / (s.helix_circumference_wl * math.sqrt(s.helix_turns * s.helix_spacing_wl))


def _gaussian_peak_linear(s: AntennaSettings, frequency_mhz: float | None) -> float:
    """A Gaussian antenna's main-lobe gain as a plain ratio, from the one
    input STK-style gaussian_input says was typed in:
      gain      - peak_gain_dbi as entered;
      diameter  - eta (pi D / lambda)^2, the aperture gain of a D-metre
                  dish at efficiency eta (needs frequency_mhz, else
                  ValueError, like a physical-size parabolic dish);
      beamwidth - peak_gain_dbi when one was entered (older files could
                  set gain and beamwidths separately), otherwise
                  32400 / (az beamwidth * el beamwidth), STK's G theta^2 = pi^2."""
    if s.gaussian_input == GAUSSIAN_INPUT_GAIN:
        return 10.0 ** (s.peak_gain_dbi / 10.0)
    if s.gaussian_input == GAUSSIAN_INPUT_DIAMETER:
        if frequency_mhz is None:
            raise ValueError("A Gaussian antenna given by its diameter needs a frequency.")
        return s.efficiency * (math.pi * s.diameter_m / wavelength_m(frequency_mhz)) ** 2
    if s.peak_gain_dbi is not None:
        return 10.0 ** (s.peak_gain_dbi / 10.0)
    return GAUSSIAN_BEAMWIDTH_GAIN_CONSTANT / (s.beamwidth_az_deg * s.beamwidth_el_deg)


def gaussian_beamwidths_deg(s: AntennaSettings, frequency_mhz: float | None) -> tuple[float, float]:
    """(azimuth, elevation) -3 dB beamwidths of a Gaussian antenna. Given
    by beamwidth: the two entered values. Given by diameter or gain: one
    round beam worked back from the main-lobe gain, theta = pi / sqrt(G)
    radians (STK's G theta^2 = pi^2)."""
    if s.gaussian_input not in (GAUSSIAN_INPUT_DIAMETER, GAUSSIAN_INPUT_GAIN):
        return s.beamwidth_az_deg, s.beamwidth_el_deg
    width = math.degrees(math.pi / math.sqrt(_gaussian_peak_linear(s, frequency_mhz)))
    return width, width


def gaussian_diameter_m(s: AntennaSettings, frequency_mhz: float | None) -> float | None:
    """The dish diameter that gives a Gaussian antenna's main-lobe gain at
    its efficiency, D = lambda sqrt(G / eta) / pi (the inverse of
    G = eta (pi D / lambda)^2); the entered diameter when given by
    diameter. None without a frequency, since a size needs a wavelength."""
    if s.gaussian_input == GAUSSIAN_INPUT_DIAMETER:
        return s.diameter_m
    if frequency_mhz is None:
        return None
    return wavelength_m(frequency_mhz) * math.sqrt(_gaussian_peak_linear(s, frequency_mhz) / s.efficiency) / math.pi


def peak_gain_dbi(s: AntennaSettings, frequency_mhz: float | None) -> float:
    """The antenna's gain at the peak of its beam, in dBi.
    Isotropic 0; dipole 10*log10(1.64) = 2.15. Gaussian: STK's three
    linked inputs, see _gaussian_peak_linear. Csc2: the entered
    peak_gain_dbi, else 10*log10(26000 / (az beamwidth * el
    beamwidth)). Parabolic: peak_gain_dbi if entered, else
    eta (pi D / lambda)^2. Rectangular: eta 4 pi (W/lambda)(H/lambda);
    cosine the same times 8/pi^2. Phased array: 4 pi N_az N_el d^2 eta.
    Helix: 15 N C^2 S. File: the table's peak. Sector: not defined here
    (the radar's own RF gain is used) - raises ValueError."""
    model = s.model
    if model == MODEL_ISOTROPIC:
        return 0.0
    if model == MODEL_DIPOLE:
        return _db(DIPOLE_PEAK_LINEAR)
    if model == MODEL_GAUSSIAN:
        return _db(_gaussian_peak_linear(s, frequency_mhz))
    if model == MODEL_CSC2:
        if s.peak_gain_dbi is not None:
            return s.peak_gain_dbi
        return _db(BEAMWIDTH_GAIN_CONSTANT / (s.beamwidth_az_deg * s.beamwidth_el_deg))
    if model in (MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE):
        if s.peak_gain_dbi is not None:
            return s.peak_gain_dbi
        size_az, size_el = _size_over_wavelength(s, frequency_mhz)
        if model == MODEL_PARABOLIC:
            return _db(s.efficiency * (math.pi * size_az) ** 2)
        taper = COSINE_TAPER_EFFICIENCY if model == MODEL_COSINE else 1.0
        return _db(taper * s.efficiency * 4.0 * math.pi * size_az * size_el)
    if model == MODEL_PHASED_ARRAY:
        return _db(4.0 * math.pi * s.array_n_az * s.array_n_el * s.array_spacing_wl ** 2 * s.efficiency)
    if model == MODEL_HELIX:
        return _db(15.0 * s.helix_turns * s.helix_circumference_wl ** 2 * s.helix_spacing_wl)
    if model == MODEL_FILE:
        return float(s.pattern["peak_dbi"])
    raise ValueError(f"No peak gain for antenna model {model!r}.")


def _file_gain_dbi(pattern: dict, d_az: float, d_el: float) -> float:
    """Gain in dBi from an imported table (fgcore.antennas.pattern_files'
    dict shape). MSI: peak - (A_h(d_az) + A_v(d_el)), each cut linearly
    interpolated with wrap-around at 360; a vertical-cut angle counts
    from the horizon downward, so elevation offset e is angle (-e) mod
    360. CSV: bilinear interpolation over the azimuth x elevation grid
    (azimuths wrap around the circle; an elevation outside the grid takes
    the nearest row); an azimuth-only CSV has no elevation dependence."""
    if pattern["format"] == "msi":
        return pattern["peak_dbi"] - (_interp_cut(pattern["horizontal"], d_az) + _interp_cut(pattern["vertical"], -d_el))
    az_values = pattern["az"]
    gains = pattern["gain"]
    i0, i1, fa = _wrap_bracket(az_values, d_az)
    if pattern.get("el") is None:
        return gains[i0] + (gains[i1] - gains[i0]) * fa
    j0, j1_, fe = _clamp_bracket(pattern["el"], d_el)
    low = gains[i0][j0] + (gains[i1][j0] - gains[i0][j0]) * fa
    high = gains[i0][j1_] + (gains[i1][j1_] - gains[i0][j1_]) * fa
    return low + (high - low) * fe


def _interp_cut(values: list[float], angle_deg: float) -> float:
    """Linear interpolation in a 360-entry cut indexed by whole degrees 0-359, wrapping at 360."""
    a = angle_deg % 360.0
    lower = int(math.floor(a)) % 360
    fraction = a - math.floor(a)
    return values[lower] + (values[(lower + 1) % 360] - values[lower]) * fraction


def _wrap_bracket(axis: list[float], angle_deg: float) -> tuple[int, int, float]:
    """Indices of the two azimuth grid values around angle_deg and the
    interpolation fraction. axis is sorted ascending within [-180, 180);
    the gap between its last and first value wraps through +-180."""
    a = ((angle_deg + 180.0) % 360.0) - 180.0
    n = len(axis)
    if n == 1:
        return 0, 0, 0.0
    # bisect_left finds the first axis value >= a; the pair just below it
    # brackets a (the same pair a front-to-back scan finds first).
    i = bisect.bisect_left(axis, a)
    if i == 0 and a == axis[0]:
        i = 1
    if 0 < i < n:
        index = i - 1
        span = axis[index + 1] - axis[index]
        return index, index + 1, (a - axis[index]) / span if span else 0.0
    span = axis[0] + 360.0 - axis[-1]
    offset = a - axis[-1] if a >= axis[-1] else a + 360.0 - axis[-1]
    return n - 1, 0, offset / span if span else 0.0


def _clamp_bracket(axis: list[float], value: float) -> tuple[int, int, float]:
    """Indices of the two grid values around value and the fraction; a
    value outside the axis takes the nearest end (fraction 0)."""
    if value <= axis[0]:
        return 0, 0, 0.0
    if value >= axis[-1]:
        return len(axis) - 1, len(axis) - 1, 0.0
    # axis[0] < value < axis[-1] here, so bisect_left lands in 1..n-1.
    index = bisect.bisect_left(axis, value) - 1
    return index, index + 1, (value - axis[index]) / (axis[index + 1] - axis[index])


def floor_depth_db(s: AntennaSettings, frequency_mhz: float | None) -> float:
    """How many dB below its peak the antenna's pattern floor sits (group C
    spec 3.3): floor_db ("sidelobe floor, dB below peak"), or, when an
    absolute back-lobe gain back_lobe_dbi is set, peak - back_lobe_dbi
    (never negative, so a back lobe above the peak flattens the pattern
    at the peak instead of raising it). The peak is only worked out in
    the second case, so antennas without a back lobe behave exactly as
    before."""
    if s.back_lobe_dbi is None:
        return s.floor_db
    return max(0.0, peak_gain_dbi(s, frequency_mhz) - s.back_lobe_dbi)


def gain_dbi(
    s: AntennaSettings, boresight_az: float, boresight_el: float, target_az: float, target_el: float,
    frequency_mhz: float | None, steer_az_deg: float = 0.0, steer_el_deg: float = 0.0,
) -> float:
    """Gain in dBi toward (target_az, target_el) for an antenna whose beam
    (or array face) points at (boresight_az, boresight_el), at least
    peak - floor_db. steer_az_deg / steer_el_deg: a phased array's
    electronic steering off its face normal, already clamped by the
    caller; ignored by every other model. Dipole and csc2 read the
    target's absolute elevation (a vertical dipole's pattern depends only
    on elevation; a csc2 fan beam's elevation shape is fixed above the
    horizon), so their callers pass boresight_el 0 and csc2_el_min_deg
    respectively. MODEL_SECTOR is not a pattern (the radar's sector gate
    handles it) and raises ValueError."""
    model = s.model
    if model == MODEL_SECTOR:
        raise ValueError("A sector antenna has no pattern; use the sector gate.")
    peak = peak_gain_dbi(s, frequency_mhz)
    floor = peak - floor_depth_db(s, frequency_mhz)
    if model == MODEL_ISOTROPIC:
        return peak
    d_az, d_el = _offsets(boresight_az, boresight_el, target_az, target_el)
    theta = off_boresight_deg(boresight_az, boresight_el, target_az, target_el)
    if model == MODEL_DIPOLE:
        psi = math.radians(90.0 - target_el)
        if abs(math.sin(psi)) < 1e-9:
            return floor
        linear = DIPOLE_PEAK_LINEAR * (math.cos(math.pi / 2.0 * math.cos(psi)) / math.sin(psi)) ** 2
        return max(floor, _db(linear))
    if model == MODEL_FILE:
        return max(floor, _file_gain_dbi(s.pattern, d_az, d_el))
    if model == MODEL_CSC2:
        if abs(d_az) > 90.0:
            return floor
        rel = -GAUSSIAN_DB_PER_UNIT * (d_az / s.beamwidth_az_deg) ** 2
        el0, el_max = s.csc2_el_min_deg, s.csc2_el_max_deg
        if target_el < el0:
            rel += -GAUSSIAN_DB_PER_UNIT * ((target_el - el0) / s.beamwidth_el_deg) ** 2
        elif target_el <= el_max:
            rel += 20.0 * math.log10(math.sin(math.radians(el0)) / math.sin(math.radians(target_el)))
        else:
            return floor
        return max(floor, peak + rel)
    if model == MODEL_PHASED_ARRAY:
        if theta > 90.0:
            return floor
        rel = (
            _db(_array_factor(s.array_n_az, s.array_spacing_wl, d_az, steer_az_deg))
            + _db(_array_factor(s.array_n_el, s.array_spacing_wl, d_el, steer_el_deg))
            + _db(math.cos(math.radians(theta)) ** s.element_exponent)
        )
        return max(floor, peak + rel)
    if theta > 90.0:
        return floor
    if model == MODEL_GAUSSIAN:
        width_az, width_el = gaussian_beamwidths_deg(s, frequency_mhz)
        rel = -GAUSSIAN_DB_PER_UNIT * ((d_az / width_az) ** 2 + (d_el / width_el) ** 2)
        return max(floor, peak + rel)
    if model == MODEL_HELIX:
        # A very short helix has a formula beamwidth above 180 deg, so its half-beamwidth can reach 90 deg
        # or more and cos() of it goes non-positive, which makes the log raise. Capping the half-beamwidth
        # at 89 deg gives the widest representable cos^q beam instead.
        half = min(_helix_hpbw_deg(s) / 2.0, 89.0)
        q = math.log(0.5) / math.log(math.cos(math.radians(half)))
        return max(floor, peak + _db(math.cos(math.radians(theta)) ** q))
    size_az, size_el = _size_over_wavelength(s, frequency_mhz)
    if model == MODEL_PARABOLIC:
        return max(floor, peak + _db(_airy(math.pi * size_az * math.sin(math.radians(theta)))))
    shape = _cosine_taper_squared if model == MODEL_COSINE else _sinc_squared
    rel = (
        _db(shape(math.pi * size_az * math.sin(math.radians(d_az))))
        + _db(shape(math.pi * size_el * math.sin(math.radians(d_el))))
    )
    return max(floor, peak + rel)


def beamwidths_deg(s: AntennaSettings, frequency_mhz: float | None) -> tuple[float, float]:
    """(azimuth, elevation) -3 dB beamwidths in degrees. Isotropic
    (360, 360); dipole (360, 78); sector (its width or 360, 360);
    Gaussian: gaussian_beamwidths_deg; csc2 the entered values; parabolic, rectangular and
    cosine constant * wavelength / size; phased array 50.8 / (N d) per
    axis (the uniform-array broadside value); helix Kraus's HPBW both
    ways; file: measured from the table by stepping out from boresight in
    0.05 degree steps until the gain is 3 dB below peak."""
    model = s.model
    if model == MODEL_ISOTROPIC:
        return 360.0, 360.0
    if model == MODEL_DIPOLE:
        return 360.0, DIPOLE_ELEVATION_BEAMWIDTH_DEG
    if model == MODEL_SECTOR:
        return (s.sector_width_deg if s.sector_width_deg is not None else 360.0), 360.0
    if model == MODEL_GAUSSIAN:
        return gaussian_beamwidths_deg(s, frequency_mhz)
    if model == MODEL_CSC2:
        return s.beamwidth_az_deg, s.beamwidth_el_deg
    if model in (MODEL_PARABOLIC, MODEL_RECTANGULAR, MODEL_COSINE):
        constant = {
            MODEL_PARABOLIC: PARABOLIC_BEAMWIDTH_CONSTANT, MODEL_RECTANGULAR: RECTANGULAR_BEAMWIDTH_CONSTANT,
            MODEL_COSINE: COSINE_BEAMWIDTH_CONSTANT,
        }[model]
        size_az, size_el = _size_over_wavelength(s, frequency_mhz)
        return constant / size_az, constant / size_el
    if model == MODEL_PHASED_ARRAY:
        return (RECTANGULAR_BEAMWIDTH_CONSTANT / (s.array_n_az * s.array_spacing_wl),
                RECTANGULAR_BEAMWIDTH_CONSTANT / (s.array_n_el * s.array_spacing_wl))
    if model == MODEL_HELIX:
        return _helix_hpbw_deg(s), _helix_hpbw_deg(s)
    return _measured_width(s, frequency_mhz, axis_az=True), _measured_width(s, frequency_mhz, axis_az=False)


# Measured -3 dB widths of imported tables, keyed on id(pattern) (the pattern
# is a dict, so unhashable). Each entry keeps the pattern object itself and
# is reused only when `cached is pattern`, so a recycled id can't return
# another pattern's widths. Bounded: the oldest entry goes first.
_WIDTH_CACHE: dict[tuple[int, float], tuple[dict, tuple[float, float]]] = {}
_WIDTH_CACHE_MAX = 32


def _measured_width(s: AntennaSettings, frequency_mhz: float | None, axis_az: bool) -> float:
    """Full -3 dB width along one axis of a table pattern, stepping out
    0.05 degrees at a time on each side of boresight (up to 180). The
    stepping costs thousands of gain evaluations, so both axes are
    measured once per (pattern, floor) and remembered in _WIDTH_CACHE."""
    key = (id(s.pattern), floor_depth_db(s, frequency_mhz))
    cached = _WIDTH_CACHE.get(key)
    if cached is None or cached[0] is not s.pattern:
        widths = (_step_out_width(s, frequency_mhz, True), _step_out_width(s, frequency_mhz, False))
        if len(_WIDTH_CACHE) >= _WIDTH_CACHE_MAX:
            _WIDTH_CACHE.pop(next(iter(_WIDTH_CACHE)))
        _WIDTH_CACHE[key] = cached = (s.pattern, widths)
    return cached[1][0 if axis_az else 1]


def _step_out_width(s: AntennaSettings, frequency_mhz: float | None, axis_az: bool) -> float:
    """The uncached measurement behind _measured_width."""
    threshold = peak_gain_dbi(s, frequency_mhz) + MAIN_LOBE_DB
    total = 0.0
    for sign in (1.0, -1.0):
        offset = 0.0
        while offset < 180.0:
            step = offset + 0.05
            az, el = (sign * step, 0.0) if axis_az else (0.0, sign * step)
            if gain_dbi(s, 0.0, 0.0, az, el, frequency_mhz) < threshold:
                break
            offset = step
        total += offset
    return total


def first_sidelobe_db(s: AntennaSettings) -> float | None:
    """The first sidelobe level in dB below peak for the aperture models
    that have a fixed one (parabolic -17.6, rectangular -13.3, cosine
    -23.0, uniform phased array -13.3), else None."""
    return FIRST_SIDELOBE_DB.get(s.model)


def grating_lobe_warning(s: AntennaSettings) -> str | None:
    """A phased array grows grating lobes once its element spacing d (in
    wavelengths) exceeds 1 / (1 + |sin theta_s,max|), theta_s,max being
    the steering limit. Returns a warning sentence, or None."""
    if s.model != MODEL_PHASED_ARRAY:
        return None
    limit = 1.0 / (1.0 + abs(math.sin(math.radians(s.steer_limit_deg))))
    if s.array_spacing_wl > limit:
        return (f"Element spacing {s.array_spacing_wl:g} λ is above {limit:.2f} λ: grating lobes appear "
                f"when the beam is steered to ±{s.steer_limit_deg:g}°.")
    return None


def pattern_cuts(s: AntennaSettings, frequency_mhz: float | None, step_deg: float = 1.0) -> dict[str, list[tuple[float, float]]]:
    """Two cuts through the beam's peak, for the pattern plot, as lists of
    (angle in degrees, gain relative to peak in dB, never below
    -floor_db). The boresight is azimuth 0 at the model's boresight
    elevation: csc2_el_min_deg for csc2 (its peak), 0 for every other
    model. "az" steps the target azimuth from -180 to +180 at that
    elevation. "el" steps the target elevation from -90 to +90 at azimuth
    0; for csc2 and the dipole, which read absolute elevation, the angle
    is the absolute elevation, and for every other model it equals the
    offset from boresight. Raises ValueError for a sector antenna and for
    a physical size with no frequency, as gain_dbi does."""
    peak = peak_gain_dbi(s, frequency_mhz)
    depth = floor_depth_db(s, frequency_mhz)
    boresight_el = s.csc2_el_min_deg if s.model == MODEL_CSC2 else 0.0

    def relative(target_az: float, target_el: float) -> float:
        return max(gain_dbi(s, 0.0, boresight_el, target_az, target_el, frequency_mhz) - peak, -depth)

    az_steps = int(round(360.0 / step_deg))
    el_steps = int(round(180.0 / step_deg))
    return {
        "az": [(-180.0 + i * step_deg, relative(-180.0 + i * step_deg, boresight_el)) for i in range(az_steps + 1)],
        "el": [(-90.0 + i * step_deg, relative(0.0, -90.0 + i * step_deg)) for i in range(el_steps + 1)],
    }
