"""Evaluates every communication link for one tick: which transmitter
each Receiver hears (named or Auto), the hop-by-hop budget through any
relays, end-to-end Eb/N0, BER, margin and status, each transmitter's
status, and the map lines. See
docs/superpowers/specs/2026-12-12-comm-links-jamming-c3-design.md,
sections 2.1 to 2.10. C3b (section 4.5) adds jamming and interference:
every hop's C/N0 becomes C/(N0 + J0 + I0), from the enabled jammers and
the other comm transmitters in the receiver's band; jammer_sources gives
the jammers one victim owner sees, for the radar path in MainWindow.

Owners are keyed as in MainWindow._attachments_by_owner: None for the
SUT, the marker id for a platform. evaluate_links is pure: MainWindow
passes the owners' end states, their attachments, a line-of-sight
callback and the scenario time, and gets a LinkTick back. Plain Python,
no Qt."""

import logging
import math
from dataclasses import dataclass, field, replace

from fgcore.antennas.patterns import floor_depth_db, peak_gain_dbi
from fgcore.attachments.model import (
    BANDWIDTH_AUTO, COMM_COMPLEX, MODEL_SECTOR, NOISE_NF, RELAY_REGENERATIVE, ROLE_COMM, ROLE_JAMMER, SCAN_TRACK,
    TARGET_SUT, Attachment, AttachmentType, resolve_antenna, target_marker_id,
)
from fgcore.comms.jamming import JammerSource
from fgcore.comms.link_budget import (
    STATUS_DOWN, band_overlap_mhz, cn0_dbhz, cn_from_cn0_db, combine_bent_pipe_cn0_db,
    combine_regenerative_ber, ebno_from_cn0_db, g_over_t_dbk, link_status, system_temperature_k,
)
from fgcore.comms.modulation import ber, required_ebno_db, signal_bandwidth_hz
from fgcore.los.attachment_detection import (
    EndState, antenna_boresight, beam_gain, blocked_toward, effective_body_mask, target_az_el_range,
)
from fgcore.attachments.rf_detail import gains_losses_total
from fgcore.los.detection import free_space_path_loss_db
from fgcore.los.rf_environment import polarization_loss_db, rain_loss_db

logger = logging.getLogger(__name__)
# Attachment ids already logged as skipped, so a bad jammer or ESM receiver
# is reported once rather than every 1 Hz tick.
_logged_skipped: set[int] = set()


def log_skipped_once(attachment_id: int, what: str) -> None:
    """Log (once per attachment id) that a jammer or ESM receiver was
    skipped because its maths raised."""
    if attachment_id not in _logged_skipped:
        _logged_skipped.add(attachment_id)
        logger.warning("%s %d skipped: its values can't be evaluated", what, attachment_id, exc_info=True)

# Why a link is Down without a margin to show (spec section 2.7).
REASON_OFF = "off"
REASON_NO_TRANSMITTER = "no transmitter"
REASON_TERRAIN = "terrain"
REASON_BODY = "blocked by own body"
REASON_RELAY_DOWN = "relay input down"
REASON_RELAY_MISSING = "relay input missing"
REASON_RELAY_LOOP = "relay loop"
REASON_INVALID = "invalid values"
# The margin is lost to jamming: positive without the jammers and the
# other transmitters in band, negative with them (spec 4.5).
REASON_JAMMED = "jammed"
# A chain longer than this many hops is reported as a relay loop.
MAX_HOPS = 8

TX_TRANSMITTING = "transmitting"
TX_RELAYING = "relaying"
TX_NO_INPUT = "no input"
TX_OFF = "off"
TX_JAMMING = "jamming"
# jammer_sources' default target_owner: no owner is the radar's target.
_NO_TARGET = object()


@dataclass
class HopResult:
    """One transmitter -> receiver hop. tx_gain_dbi / rx_gain_dbi and
    tsys_k / carrier_dbm are None for the Simple model of that end.
    visible: terrain line of sight between the two owners. body_blocked: the transmitter's or the
    receiver's body mask (E3) blocks the direction to the other end."""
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
    # The Complex-model inputs behind EIRP and G/T, for the Link Budget
    # text (spec 3.5). power_dbm and
    # tx_line_loss_db are None for a Simple transmitter; antenna_temp_k and
    # noise_figure_db are None unless the receiver is Complex with noise
    # mode "nf"; rx_line_loss_db is None for a Simple receiver.
    power_dbm: float | None = None
    tx_line_loss_db: float | None = None
    antenna_temp_k: float | None = None
    noise_figure_db: float | None = None
    rx_line_loss_db: float | None = None
    # C3b (spec 4.5): the jamming and the interference from other comm
    # transmitters in this hop's receiver band, each as a ratio to the
    # receiver's noise in dB (J/N, I/N; J0/N0 is the same ratio), None
    # when nothing of that kind is in band. jammed_by: the attachment ids
    # of the jammers whose own J/N here is above 0 dB.
    jn_db: float | None = None
    in_db: float | None = None
    jammed_by: tuple[int, ...] = ()
    body_blocked: bool = False
    # Group C (spec 4.3, 4.6): the polarization mismatch loss (dB, 0 or
    # more) and the two ends' extra gains and losses (dB, gain positive),
    # already inside rip_dbm, carrier_dbm and cn0_dbhz. 0 when unused.
    pol_loss_db: float = 0.0
    extra_db: float = 0.0
    # The scenario's rain loss along the hop (dB, 0 or more), also inside
    # rip_dbm, carrier_dbm and cn0_dbhz. 0 with no rain.
    rain_db: float = 0.0

    @property
    def effective_cn0_dbhz(self) -> float:
        """C/(N0 + J0 + I0) in dB-Hz: cn0_dbhz less 10 log10(1 + J/N +
        I/N), linear ratios. Exactly cn0_dbhz when there is neither."""
        if self.jn_db is None and self.in_db is None:
            return self.cn0_dbhz
        extra = sum(10.0 ** (value / 10.0) for value in (self.jn_db, self.in_db) if value is not None)
        return self.cn0_dbhz - 10.0 * math.log10(1.0 + extra)


@dataclass
class LinkResult:
    """One receiver's link this tick. status: Up / Marginal / Down;
    reason: "" when the margin decided the status, else a REASON_*.
    hops: source first; empty when there is no transmitter to show.
    The numbers are None when there are no hops. For a chain with
    regenerative relays ebno_db / required_ebno_db / margin_db are the
    worst segment's and ber is the end-to-end BER; modulation and
    coding_gain_db are that same worst segment's, so the figures shown
    belong together. target_ber is the receiver's target BER. C3b:
    ebno_db, margin_db, ber and cn_db include the jamming and
    interference (Eb/(N0 + J0 + I0), C/(N + J + I)); margin_clear_db is
    the same worst-segment margin without them."""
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
    target_ber: float | None = None
    margin_clear_db: float | None = None


@dataclass
class LinkLine:
    """One map line: a hop from a transmitter's owner to a receiver's
    owner, coloured by that receiver's status, dashed when terrain or a body mask
    blocks the hop."""
    from_owner: int | None
    to_owner: int | None
    status: str
    blocked: bool


@dataclass(frozen=True)
class JamLine:
    """One map jamming line (spec 4.7): from a jammer's owner to an
    owner it jams with J/N above 0 dB."""
    from_owner: int | None
    to_owner: int | None


@dataclass
class LinkTick:
    """Everything evaluate_links works out in one tick: results by
    receiver attachment id, a status text by transmitter attachment id,
    the map lines, and the ids of receivers whose values the maths
    could not take this tick (MainWindow logs each once). jam_lines: one
    per jammer owner and comm receiver owner it jams (C3b). esm: each ESM
    receiver's fgcore.comms.esm.EsmHit list by its attachment id, which
    MainWindow fills in after evaluate_esm (empty from evaluate_links)."""
    results: dict[int, LinkResult]
    transmitters: dict[int, str]
    lines: list[LinkLine]
    invalid_ids: set[int] = field(default_factory=set)
    jam_lines: list[JamLine] = field(default_factory=list)
    esm: dict = field(default_factory=dict)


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

    def __init__(self, owners, attachments_by_owner, los, now_s, env=None):
        self.owners = owners
        self.env = env   # the scenario's RfEnvironment (rain), None = none
        self.attachments_by_owner = attachments_by_owner
        self.los = los
        self.now_s = now_s
        self.los_memo: dict = {}
        self.results: dict[int, LinkResult] = {}
        self.in_progress: set[int] = set()
        # Results worked out while part of a relay loop was excluded; they
        # hold only until the outermost receiver is finished (result_for).
        self.provisional: dict[int, LinkResult] = {}
        self.loop_hits = 0
        self.invalid_ids: set[int] = set()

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
            return peak_gain_dbi(antenna, frequency_mhz) - floor_depth_db(antenna, frequency_mhz)
        azimuth, elevation, _range = target_az_el_range(observer, toward)
        return beam_gain(antenna, frequency_mhz, boresight, azimuth, elevation, track).gain_dbi

    def eirp_toward(self, transmitter: Attachment, tx_state: EndState, toward: EndState):
        """(EIRP dBm, antenna gain dBi, power dBm, line loss dB) of a
        transmitter or jammer toward another owner (spec 2.1): Simple
        gives (eirp_dbm, None, None, None); Complex gives power - line
        loss + its antenna's gain toward that owner at its own
        frequency."""
        tx = transmitter.transmitter
        if tx.model != COMM_COMPLEX:
            return tx.eirp_dbm, None, None, None
        gain = self.antenna_gain_dbi(transmitter, tx_state, toward, tx.frequency_mhz)
        return tx.power_dbm - tx.line_loss_db + gain, gain, tx.power_dbm, tx.line_loss_db

    def erp_with_extras(self, transmitter: Attachment, tx_state: EndState, toward: EndState) -> float:
        """eirp_toward's EIRP plus the transmitter's extra gains and losses
        (group C spec 4.6): what actually leaves it toward that owner."""
        return (self.eirp_toward(transmitter, tx_state, toward)[0]
                + gains_losses_total(transmitter.transmitter.gains_losses))

    def gt_toward(self, receiver: Attachment, rx_state: EndState, toward: EndState, frequency_mhz: float):
        """(G/T dB/K, antenna gain dBi, T_sys K, line loss dB, antenna
        temperature K, noise figure dB) of a receiver toward another
        owner at frequency_mhz (spec 2.3). Simple: (gt_dbk, None, ...),
        the same in every direction (an omni-shaped receiver, spec 4.5).
        Complex "nf": the gain over the cascaded T_sys; "tsys": the gain
        less the line loss over the typed T_sys."""
        rx = receiver.receiver
        if rx.model != COMM_COMPLEX:
            return rx.gt_dbk, None, None, None, None, None
        gain = self.antenna_gain_dbi(receiver, rx_state, toward, frequency_mhz)
        if rx.noise_mode == NOISE_NF:
            tsys = system_temperature_k(rx.antenna_temp_k, rx.line_loss_db, rx.noise_figure_db)
            return g_over_t_dbk(gain, tsys), gain, tsys, rx.line_loss_db, rx.antenna_temp_k, rx.noise_figure_db
        return g_over_t_dbk(gain - rx.line_loss_db, rx.tsys_k), gain, rx.tsys_k, rx.line_loss_db, None, None

    def hop(self, transmitter: Attachment, receiver: Attachment) -> HopResult | None:
        """The budget of one hop (spec 2.1 to 2.4), or None when either
        owner isn't placed this tick."""
        tx_owner, rx_owner = transmitter.owner_marker_id, receiver.owner_marker_id
        tx_state, rx_state = self.owners.get(tx_owner), self.owners.get(rx_owner)
        if tx_state is None or rx_state is None:
            return None
        frequency = transmitter.transmitter.frequency_mhz
        _az, _el, range_km = target_az_el_range(tx_state, rx_state)
        eirp, tx_gain, tx_power, tx_line_loss = self.eirp_toward(transmitter, tx_state, rx_state)
        fspl = free_space_path_loss_db(range_km, frequency)
        # Group C: polarization mismatch and both ends' extra gains and losses
        # change the power arriving; with none of them set all are 0.
        pol_loss = polarization_loss_db(transmitter.transmitter.polarization, receiver.receiver.polarization)
        extra = gains_losses_total(transmitter.transmitter.gains_losses) + gains_losses_total(
            receiver.receiver.gains_losses)
        rain = rain_loss_db(self.env, frequency, range_km, tx_state.height_m, rx_state.height_m)
        rip = eirp - fspl - pol_loss - rain + extra
        gt, rx_gain, tsys, rx_line_loss, antenna_temp, noise_figure = self.gt_toward(
            receiver, rx_state, tx_state, frequency)
        carrier = rip + rx_gain - rx_line_loss if rx_gain is not None else None
        # E3: either end's body mask (or its linked Antenna's) hides the other end.
        body = blocked_toward(effective_body_mask(transmitter, self.attachments_by_owner.get(tx_owner, [])),
                              tx_state, rx_state) \
            or blocked_toward(effective_body_mask(receiver, self.attachments_by_owner.get(rx_owner, [])),
                              rx_state, tx_state)
        return HopResult(
            transmitter.id, tx_owner, receiver.id, rx_owner, range_km, frequency, eirp, tx_gain, fspl, rip,
            rx_gain, tsys, gt, carrier, cn0_dbhz(eirp, fspl + pol_loss + rain - extra, gt), self.visible(tx_owner, rx_owner),
            tx_power, tx_line_loss, antenna_temp, noise_figure,
            rx_line_loss, body_blocked=body, pol_loss_db=pol_loss, extra_db=extra,
            rain_db=rain,
        )

    # -- pairing --------------------------------------------------------------

    def find_transmitter(self, owner, name: str) -> Attachment | None:
        """The comm TRANSMITTER called name on owner, or None."""
        for attachment in self.attachments_by_owner.get(owner, []):
            if (attachment.type is AttachmentType.TRANSMITTER and attachment.name == name
                    and attachment.transmitter.role == ROLE_COMM):
                return attachment
        return None

    def relay_input(self, transmitter: Attachment) -> Attachment | None:
        """The comm Receiver on the relay transmitter's own owner that its
        relay_of names, or None (an ESM receiver is never a relay input)."""
        return next(
            (a for a in self.attachments_by_owner.get(transmitter.owner_marker_id, [])
             if a.type is AttachmentType.RECEIVER and a.name == transmitter.transmitter.relay_of
             and a.receiver.role == ROLE_COMM), None)

    def relay_sending(self, relay: Attachment, receiver: Attachment) -> bool:
        """Whether a relay transmitter has something to send to receiver
        (spec 2.9): its input receiver is evaluated (result_for), and the
        relay is silent when that receiver is missing, Down (which
        includes a relay loop), without hops, already MAX_HOPS long, or
        fed through receiver itself."""
        relay_input = self.relay_input(relay)
        if relay_input is None:
            return False
        upstream = self.result_for(relay_input)
        return not (upstream.status == STATUS_DOWN or not upstream.hops or len(upstream.hops) >= MAX_HOPS
                    or any(hop.receiver_id == receiver.id for hop in upstream.hops))

    def jammer_sources(self, victim_owner, target_owner=_NO_TARGET) -> list[JammerSource]:
        """Every enabled jammer on another placed owner with line of sight
        to victim_owner, as a JammerSource seen from the victim: the
        direction and range to it and its ERP toward the victim
        (eirp_toward). self_protection is set for jammers on
        target_owner (the radar's target, spec 4.4)."""
        victim = self.owners.get(victim_owner)
        if victim is None:
            return []
        sources = []
        for owner, attachments in self.attachments_by_owner.items():
            state = self.owners.get(owner)
            if owner == victim_owner or state is None:
                continue
            for attachment in attachments:
                if (attachment.type is not AttachmentType.TRANSMITTER or not attachment.enabled
                        or attachment.transmitter.role != ROLE_JAMMER):
                    continue
                if not self.visible(owner, victim_owner):
                    continue
                settings = attachment.transmitter
                try:
                    azimuth, elevation, range_km = target_az_el_range(victim, state)
                    # Rain on the way to the victim comes off the ERP, so the
                    # jamming maths (which adds free-space loss) needs no change.
                    erp = self.erp_with_extras(attachment, state, victim) - rain_loss_db(
                        self.env, settings.frequency_mhz, range_km, state.height_m, victim.height_m)
                except (ValueError, OverflowError, ZeroDivisionError):
                    # Values the maths can't take: this jammer is left out
                    # (and logged once); the other jammers are still used.
                    log_skipped_once(attachment.id, "Jammer")
                    continue
                sources.append(JammerSource(
                    attachment.id, owner, azimuth, elevation, range_km, erp,
                    settings.frequency_mhz, settings.jammer_bandwidth_mhz, owner == target_owner,
                    polarization=settings.polarization,
                ))
        return sources

    def interference(self, receiver: Attachment, frequency_mhz: float, bandwidth_mhz: float, chain_ids: set[int]):
        """(J/N dB or None, I/N dB or None, jammed_by) in receiver's band
        [frequency_mhz +- bandwidth_mhz / 2] (spec 4.5). Each enabled
        jammer, and each enabled comm transmitter not in chain_ids (the
        linked chain) whose relay, if it is one, has something to send
        (relay_sending), on another placed owner with line of sight to the
        receiver's owner, adds
        EIRP - FSPL(R, f) + G/T toward it + 198.6 + 10 log10(overlap / B)
        - 10 log10(B_rx in Hz), its share of the receiver's noise: B is a
        jammer's own width or a comm signal's bandwidth, overlap the part
        of it inside the receiver's band. Jammers add to J, the comm
        transmitters to I, in linear power. jammed_by lists the jammers
        whose own J/N is above 0 dB."""
        rx_owner = receiver.owner_marker_id
        rx_state = self.owners[rx_owner]
        noise_hz_db = 10.0 * math.log10(bandwidth_mhz * 1e6)
        jamming = interfering = None
        jammed_by = []
        for owner, attachments in self.attachments_by_owner.items():
            state = self.owners.get(owner)
            if owner == rx_owner or state is None:
                continue
            for attachment in attachments:
                if (attachment.type is not AttachmentType.TRANSMITTER or not attachment.enabled
                        or attachment.id in chain_ids):
                    continue
                settings = attachment.transmitter
                if settings.role == ROLE_JAMMER:
                    width = settings.jammer_bandwidth_mhz
                elif settings.role == ROLE_COMM:
                    width = _bandwidth_mhz(attachment)
                else:
                    continue
                overlap = band_overlap_mhz(settings.frequency_mhz, width, frequency_mhz, bandwidth_mhz)
                if overlap <= 0.0 or not self.visible(owner, rx_owner):
                    continue
                if settings.role == ROLE_COMM and settings.relay_of is not None and not self.relay_sending(
                        attachment, receiver):
                    continue
                _az, _el, range_km = target_az_el_range(state, rx_state)
                path_db = (free_space_path_loss_db(range_km, frequency_mhz)
                           + polarization_loss_db(settings.polarization, receiver.receiver.polarization)
                           + rain_loss_db(self.env, frequency_mhz, range_km, state.height_m, rx_state.height_m)
                           - gains_losses_total(receiver.receiver.gains_losses))
                ratio_db = (cn0_dbhz(self.erp_with_extras(attachment, state, rx_state), path_db,
                                     self.gt_toward(receiver, rx_state, state, frequency_mhz)[0])
                            + 10.0 * math.log10(overlap / width) - noise_hz_db)
                ratio = 10.0 ** (ratio_db / 10.0)
                if settings.role == ROLE_JAMMER:
                    jamming = (jamming or 0.0) + ratio
                    if ratio_db > 0.0:
                        jammed_by.append(attachment.id)
                else:
                    interfering = (interfering or 0.0) + ratio
        to_db = lambda value: 10.0 * math.log10(value) if value is not None else None
        return to_db(jamming), to_db(interfering), tuple(sorted(jammed_by))

    def auto_transmitter(self, receiver: Attachment) -> Attachment | None:
        """Auto pairing (spec 2.8): among enabled comm transmitters on
        other placed owners whose band covers the receiver's centre
        frequency (automatic bandwidth) or overlaps its band (manual),
        the one whose hop gives the highest C/N0, visible hops first.
        Ties keep the first in owner then attachment order. A relay
        transmitter is a candidate only while it has something to send
        (spec 2.9): its input receiver is evaluated here, and the relay is
        skipped when that receiver is missing, Down (which includes a relay
        loop), without hops, already MAX_HOPS long, or fed through this very receiver."""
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
                if attachment.transmitter.relay_of is not None and not self.relay_sending(attachment, receiver):
                    continue
                candidate = self.hop(attachment, receiver)
                key = (candidate.visible, candidate.cn0_dbhz)
                if best_key is None or key > best_key:
                    best, best_key = attachment, key
        return best

    # -- results --------------------------------------------------------------

    def result_for(self, receiver: Attachment) -> LinkResult:
        """The receiver's LinkResult, computed once per tick (memoised).
        The exception is a relay input evaluated while a loop excluded one
        of its candidates: that partial answer goes to provisional, is
        reused only until the outermost receiver finishes, and is then
        worked out again, so results don't depend on evaluation order.
        A receiver met again while its own chain is being followed is a
        relay loop. If the maths for this receiver raises ValueError,
        OverflowError or ZeroDivisionError, the exception is caught here,
        not in the caller, so the receiver that raised is the one marked
        Down "invalid values" and added to invalid_ids, and it is memoised
        that way. A downstream relay receiver that reaches this one through
        its relay input then sees a Down input and reports "relay input
        down", whatever order the receivers were evaluated in. The
        in_progress entry is removed in the finally block either way, so
        cycle detection is unaffected."""
        if receiver.id in self.results:
            return self.results[receiver.id]
        if receiver.id in self.provisional:
            self.loop_hits += 1
            return self.provisional[receiver.id]
        if receiver.id in self.in_progress:
            self.loop_hits += 1
            return LinkResult(STATUS_DOWN, REASON_RELAY_LOOP)
        hits_before = self.loop_hits
        self.in_progress.add(receiver.id)
        try:
            try:
                result = self._compute(receiver)
            except (ValueError, OverflowError, ZeroDivisionError):
                result = LinkResult(STATUS_DOWN, REASON_INVALID)
                self.invalid_ids.add(receiver.id)
        finally:
            self.in_progress.discard(receiver.id)
        if self.in_progress and self.loop_hits != hits_before:
            self.provisional[receiver.id] = result
        else:
            self.results[receiver.id] = result
        if not self.in_progress:
            self.provisional.clear()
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
        relay_input = self.relay_input(transmitter)
        if relay_input is None:
            return LinkResult(STATUS_DOWN, REASON_RELAY_MISSING, hops=[last_hop], source_id=transmitter.id)
        upstream = self.result_for(relay_input)
        if upstream.reason == REASON_RELAY_LOOP or any(h.receiver_id == receiver.id for h in upstream.hops):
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
        Down with reason "terrain", and any hop whose body mask blocks it makes it Down with reason
        "blocked by own body" (E3).
        C3b: every hop first gets its jamming and interference
        (interference, in that hop receiver's band: its own manual
        bandwidth, or in automatic mode its transmitter's signal
        bandwidth; the whole chain's transmitters are left out), and the
        segments combine the hops' effective C/N0, C/(N0 + J0 + I0). The
        margin without them is worked out the same way from the plain
        C/N0; a link whose margin is negative only because of them (margin
        without them at least 0, with them below 0) is Down with reason
        "jammed", whatever the source of the loss (jammer or other comm
        transmitter)."""
        rx = receiver.receiver
        source = transmitters[0].transmitter
        data_rate_bps = source.data_rate_kbps * 1000.0
        chain_ids = {hop.transmitter_id for hop in hops}
        interfered = []
        for transmitter, hop in zip(transmitters, hops):
            hop_receiver = self._attachment_by_id(hop.receiver_id, hop.receiver_owner)
            hop_rx = hop_receiver.receiver
            # A manual-bandwidth receiver listens on its own band (spec 2.8: f_rx +- B_rx / 2),
            # so its J and I are taken at its own frequency; an automatic one tracks the linked
            # transmitter, so the hop's frequency stands.
            if hop_rx.bandwidth_mode != BANDWIDTH_AUTO:
                band_mhz, band_centre_mhz = hop_rx.bandwidth_mhz, hop_rx.frequency_mhz
            else:
                band_mhz, band_centre_mhz = _bandwidth_mhz(transmitter), hop.frequency_mhz
            jn_db, in_db, jammed_by = self.interference(hop_receiver, band_centre_mhz, band_mhz, chain_ids)
            interfered.append(replace(hop, jn_db=jn_db, in_db=in_db, jammed_by=jammed_by))
        hops = interfered
        segments: list[tuple[Attachment, list[float], list[float]]] = []
        for transmitter, hop in zip(transmitters, hops):
            starts_segment = not segments or (
                transmitter.transmitter.relay_of is not None and transmitter.transmitter.relay_mode == RELAY_REGENERATIVE)
            if starts_segment:
                segments.append((transmitter, [hop.effective_cn0_dbhz], [hop.cn0_dbhz]))
            else:
                segments[-1][1].append(hop.effective_cn0_dbhz)
                segments[-1][2].append(hop.cn0_dbhz)
        worst = None
        worst_clear = None
        bers = []
        last_cn0 = None
        for head, cn0_values, clear_values in segments:
            settings = head.transmitter
            cn0 = combine_bent_pipe_cn0_db(cn0_values)
            ebno = ebno_from_cn0_db(cn0, data_rate_bps)
            required = required_ebno_db(settings.modulation, rx.target_ber, settings.coding_gain_db)
            margin = ebno - required
            bers.append(ber(settings.modulation, ebno, settings.coding_gain_db))
            if worst is None or margin < worst[2]:
                worst = (ebno, required, margin, settings.modulation, settings.coding_gain_db)
            clear_margin = ebno_from_cn0_db(combine_bent_pipe_cn0_db(clear_values), data_rate_bps) - required
            worst_clear = clear_margin if worst_clear is None else min(worst_clear, clear_margin)
            last_cn0 = cn0
        last_settings = segments[-1][0].transmitter
        if rx.bandwidth_mode == BANDWIDTH_AUTO:
            bandwidth_hz = signal_bandwidth_hz(last_settings.modulation, data_rate_bps)
        else:
            bandwidth_hz = rx.bandwidth_mhz * 1e6
        last_hop = hops[-1]
        received = last_hop.carrier_dbm if last_hop.carrier_dbm is not None else last_hop.rip_dbm
        ebno, required, margin, worst_modulation, worst_coding_gain = worst
        if not all(hop.visible for hop in hops):
            status, reason = STATUS_DOWN, REASON_TERRAIN
        elif any(hop.body_blocked for hop in hops):
            status, reason = STATUS_DOWN, REASON_BODY
        elif margin < 0.0 <= worst_clear:
            status, reason = STATUS_DOWN, REASON_JAMMED
        else:
            status, reason = link_status(margin, rx.marginal_below_db), ""
        return LinkResult(
            status, reason, hops, transmitters[0].id, worst_modulation, data_rate_bps,
            worst_coding_gain, ebno, required, margin, combine_regenerative_ber(bers), bandwidth_hz,
            cn_from_cn0_db(last_cn0, bandwidth_hz), received, rx.target_ber, worst_clear,
        )


def jammer_sources(owners: dict, attachments_by_owner: dict, los, now_s: float, victim_owner,
                   target_owner, env=None) -> list[JammerSource]:
    """The jammers victim_owner sees this tick (_Evaluator.jammer_sources):
    every enabled jammer on another placed owner with line of sight to
    it, with its ERP toward the victim; those on target_owner (the radar
    target's owner, None for the SUT) are marked self-protection. owners,
    attachments_by_owner, los, now_s and env are as for evaluate_links."""
    return _Evaluator(owners, attachments_by_owner, los, now_s, env).jammer_sources(victim_owner, target_owner)


def evaluate_links(owners: dict, attachments_by_owner: dict, los, now_s: float, env=None) -> LinkTick:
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
    every other transmitter is "transmitting"; a jammer is "jamming"
    (or "off"). Each receiver with hops
    draws one line, for its own last hop, so a chain draws each hop
    exactly once, coloured by the status at that hop's receiver. Each
    jammer whose J/N at a receiver's last hop is above 0 dB adds one
    jamming line from its owner to that receiver's owner (one per pair
    of owners). env: the scenario's RfEnvironment (rain on every hop and
    interferer path), None = no rain."""
    evaluator = _Evaluator(owners, attachments_by_owner, los, now_s, env)
    for owner, attachments in attachments_by_owner.items():
        if owner not in owners:
            continue
        for attachment in attachments:
            if attachment.type is AttachmentType.RECEIVER and attachment.receiver.role == ROLE_COMM:
                # result_for does the per-receiver isolation: values the
                # maths can't take (they passed validation but still
                # overflow, or a log of zero) blank only the receiver that
                # raised, as MainWindow._evaluate_attachment does for a
                # radar; every other link is still computed.
                evaluator.result_for(attachment)
    transmitters: dict[int, str] = {}
    owner_of: dict[int, object] = {}
    for owner, attachments in attachments_by_owner.items():
        for attachment in attachments:
            owner_of[attachment.id] = owner
            if attachment.type is not AttachmentType.TRANSMITTER:
                continue
            settings = attachment.transmitter
            if settings.role == ROLE_JAMMER:
                transmitters[attachment.id] = TX_JAMMING if attachment.enabled else TX_OFF
                continue
            if settings.role != ROLE_COMM:
                continue
            if not attachment.enabled:
                transmitters[attachment.id] = TX_OFF
            elif settings.relay_of is None:
                transmitters[attachment.id] = TX_TRANSMITTING
            else:
                relay_input = evaluator.relay_input(attachment)
                upstream = evaluator.results.get(relay_input.id) if relay_input is not None else None
                ok = upstream is not None and upstream.status != STATUS_DOWN
                transmitters[attachment.id] = TX_RELAYING if ok else TX_NO_INPUT
    lines = [
        LinkLine(result.hops[-1].transmitter_owner, result.hops[-1].receiver_owner, result.status,
                 not result.hops[-1].visible or result.hops[-1].body_blocked)
        for result in evaluator.results.values() if result.hops
    ]
    jam_lines = list(dict.fromkeys(
        JamLine(owner_of[jammer_id], result.hops[-1].receiver_owner)
        for result in evaluator.results.values() if result.hops
        for jammer_id in result.hops[-1].jammed_by
    ))
    return LinkTick(evaluator.results, transmitters, lines, evaluator.invalid_ids, jam_lines)
