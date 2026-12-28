"""The pulse generator (PDW live stream spec 2.1): every pulse each radar
sends toward the SUT in a time window, merged by time of arrival.

A RadarSource describes one radar for the windows until the next line-of-
sight tick: its frequency, PRI and pulse width, and power_at(t_s), the power
that radar's pulse at scenario time t_s delivers to the SUT (None = no
pulse). PulseGenerator keeps each radar's next pulse time as an integer
picosecond counter, so pulses stay exactly one PRI apart across windows and
over any run length. Qt-free.
"""
from __future__ import annotations

import math

from dataclasses import dataclass
from typing import Callable

from fgcore.attachments.model import sector_antenna
from fgcore.attachments.rf_detail import gains_losses_total
from fgcore.los.attachment_detection import (
    EndState, _gain_toward, antenna_boresight, is_pattern_antenna, radar_rf_value, target_az_el_range,
)
from fgcore.los.detection import free_space_path_loss_db
from fgcore.los.rf_environment import rain_loss_db

# Picoseconds per second: every time stamp is an integer count of these.
PS_PER_S = 10 ** 12


@dataclass(frozen=True)
class Pulse:
    """One pulse at the SUT: time of arrival (integer ps of scenario time),
    carrier frequency, width, received power, and which radar sent it
    (source_key = the radar attachment's id, label = "Owner / Radar")."""
    toa_ps: int
    frequency_mhz: float
    width_us: float
    power_dbm: float
    source_key: object
    label: str


@dataclass
class RadarSource:
    """One radar for the pulse windows: key (attachment id), label, its
    frequency, PRI and pulse width, and power_at(t_s) -> dBm at the SUT for
    a pulse sent at scenario time t_s, or None for no pulse."""
    key: object
    label: str
    frequency_mhz: float
    pri_us: float
    width_us: float
    power_at: Callable[[float], float | None]


def received_power_dbm(radar, antenna, tx: EndState, sut: EndState, t_s: float, track, env) -> float:
    """The power (dBm) of one pulse from radar (an Attachment) on tx at the
    SUT at scenario time t_s, with an isotropic, polarization-matched SUT
    receiver: transmit power + the antenna's gain toward the SUT with the
    beam where it points at t_s (a sector antenna: inside or outside its
    sector) - free-space path loss - one-way rain loss + the radar's extra
    gains and losses. track: the tracking direction (azimuth, elevation) a
    track-scan antenna follows, or None. env: the scenario RfEnvironment."""
    settings = radar.radar
    if antenna is None:
        antenna = sector_antenna(None, None)
    azimuth, elevation, range_km = target_az_el_range(tx, sut)
    frequency = radar_rf_value(settings, "frequency_mhz")
    # A pattern antenna's beam is read at this pulse's own time, so a
    # scanning radar's pulses rise and fall as the beam sweeps past.
    boresight = antenna_boresight(antenna, tx, t_s, track) if is_pattern_antenna(antenna) else None
    gain = _gain_toward(settings, antenna, tx, boresight, track)(azimuth, elevation)
    return (radar_rf_value(settings, "transmit_power_dbm") + gain
            - free_space_path_loss_db(range_km, frequency)
            - rain_loss_db(env, frequency, range_km, tx.height_m, sut.height_m)
            + gains_losses_total(settings.gains_losses))


def radar_source(radar, antenna, label: str, tx: EndState, sut: EndState, track, env) -> RadarSource:
    """A RadarSource for radar on tx with the geometry held at tx and sut
    (plan ruling 1): frequency, PRI and width from the radar's RF values or
    preset, and power_at bound to received_power_dbm."""
    settings = radar.radar
    return RadarSource(
        radar.id, label, radar_rf_value(settings, "frequency_mhz"), radar_rf_value(settings, "pri_us"),
        radar_rf_value(settings, "pulse_width_us"),
        lambda t_s: received_power_dbm(radar, antenna, tx, sut, t_s, track, env),
    )


class PulseGenerator:
    """Makes the pulses of every source in consecutive windows. A pulse
    whose power is None or below sensitivity_dbm is left out (the SUT
    receiver doesn't hear it), but its time slot is still used, so the
    next pulse stays one PRI later."""

    def __init__(self, sensitivity_dbm: float):
        self.sensitivity_dbm = sensitivity_dbm
        # Source key -> the time (ps) of that source's next pulse.
        self._next_ps: dict = {}

    def reset(self) -> None:
        """Forgets every source's pulse counter (a new stream)."""
        self._next_ps.clear()

    def window(self, sources: list[RadarSource], t0_ps: int, t1_ps: int) -> list[Pulse]:
        """Every pulse in [t0_ps, t1_ps) from every source, sorted by time
        of arrival. A source that is new (or whose counter fell behind t0)
        starts at t0; a source missing from this call (off, deleted, out of
        sight) forgets its counter, so it starts afresh when it returns."""
        keys = {source.key for source in sources}
        for key in list(self._next_ps):
            if key not in keys:
                del self._next_ps[key]
        pulses = []
        # ponytail: one Python call per pulse, fine to ~50k pulses/s; a
        # numpy evaluation per window is the upgrade if radars get busier.
        for source in sources:
            if not math.isfinite(_rate(source.pri_us)):
                continue            # unusable PRI: the rate checks refuse these; never loop on one
            pri_ps = max(1, round(source.pri_us * 1e6))
            next_ps = max(self._next_ps.get(source.key, t0_ps), t0_ps)
            while next_ps < t1_ps:
                power = source.power_at(next_ps / PS_PER_S)
                if power is not None and power >= self.sensitivity_dbm:
                    pulses.append(Pulse(next_ps, source.frequency_mhz, source.width_us, power,
                                        source.key, source.label))
                next_ps += pri_ps
            self._next_ps[source.key] = next_ps
        pulses.sort(key=lambda pulse: pulse.toa_ps)
        return pulses


# The most PDWs per second a run may ask for: the UXG's LAN limit (RF
# Studio's LAN_PDW_RATE). Streaming, recording and the session export all
# refuse more, so no caller can start an unbounded pulse loop.
MAX_PDW_RATE = 750e3


def _rate(pri_us) -> float:
    """One source's PDWs per second, 1/PRI. A PRI that isn't a positive
    finite number counts as infinite, so every rate check refuses it
    (fails closed) instead of letting NaN or a negative slip past."""
    try:
        pri = float(pri_us)
    except (TypeError, ValueError):
        return math.inf
    return 1e6 / pri if pri > 0 and math.isfinite(pri) else math.inf


def pdw_rate(sources: list[RadarSource]) -> float:
    """PDWs per second all sources would send if every pulse were heard:
    the sum of 1/PRI (infinite if any PRI is unusable)."""
    return sum(_rate(source.pri_us) for source in sources)


def busiest(sources: list[RadarSource], n: int = 3) -> list[tuple[str, float]]:
    """The n sources with the most PDWs per second, as (label, PDW/s),
    busiest first, for the refusal message at Start."""
    rates = sorted(((source.label, _rate(source.pri_us)) for source in sources), key=lambda item: -item[1])
    return rates[:n]
