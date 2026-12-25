"""ESM receivers (C3 spec 4.6): which emitters each enabled ESM Receiver
hears this tick. An ESM hears an emitter on another placed owner when
the emitter's band overlaps the ESM's [esm_min_mhz, esm_max_mhz], the
two owners have line of sight, and the received power

    P_r = EIRP toward the ESM + G_r - FSPL(R, f_emitter)

is at or above the ESM's sensitivity_dbm. Emitters are enabled radars
(their EIRP comes from MainWindow's radar_eirp callback, which holds the
antennas, tracking directions and sweep memory), enabled jammers (their
whole ERP, no band scaling) and comm transmitters that are radiating (a
relay only while its link tick status is "relaying"). G_r: a Simple ESM's
gain_dbi in every direction; a Complex ESM's antenna gain toward the
emitter at the emitter's frequency, less its line_loss_db.

Owners are keyed as in fgcore.comms.links (None = SUT, marker id = a
platform). Pure Python, no Qt."""

from dataclasses import dataclass

from fgcore.attachments.model import COMM_COMPLEX, ROLE_COMM, ROLE_ESM, ROLE_JAMMER, Attachment, AttachmentType
from fgcore.comms.link_budget import band_overlap_mhz
from fgcore.comms.links import TX_RELAYING, LinkTick, _bandwidth_mhz, _Evaluator, log_skipped_once
from fgcore.los.attachment_detection import blocked_toward, effective_body_mask, radar_rf_value, target_az_el_range
from fgcore.attachments.rf_detail import gains_losses_total
from fgcore.los.detection import free_space_path_loss_db
from fgcore.los.rf_environment import polarization_loss_db, rain_loss_db
from fgcore.los.radar_presets import RADAR_PRESETS


@dataclass(frozen=True)
class EsmHit:
    """One emitter an ESM receiver hears: the emitter's attachment id and
    owner key, its received power P_r in dBm, and its label (owner /
    name) for the ESM row's tooltip."""
    attachment_id: int
    owner: object
    power_dbm: float
    label: str


def is_esm(attachment: Attachment) -> bool:
    """True for an enabled Receiver with role "esm"."""
    return (attachment.enabled and attachment.type is AttachmentType.RECEIVER
            and attachment.receiver.role == ROLE_ESM)


def esm_owners(attachments_by_owner: dict) -> set:
    """The owner keys with at least one enabled ESM receiver: their RWR
    readings come from those receivers (spec 4.6)."""
    return {owner for owner, attachments in attachments_by_owner.items() if any(map(is_esm, attachments))}


def _emitter_band(attachment: Attachment, link_tick: LinkTick):
    """(centre MHz, width MHz) of a radiating emitter, or None for an
    attachment that radiates nothing this tick: a radar's frequency and
    receiver bandwidth (RF values or preset; None for an unknown preset,
    which radiates nothing, as radar_eirp_toward_dbm says),
    a jammer's centre and jammer_bandwidth_mhz, a comm transmitter's
    centre and signal bandwidth (a relay only while relaying)."""
    if not attachment.enabled:
        return None
    if attachment.type is AttachmentType.RADAR:
        settings = attachment.radar
        if settings.preset_id not in RADAR_PRESETS:
            return None
        return radar_rf_value(settings, "frequency_mhz"), radar_rf_value(settings, "receiver_bandwidth_mhz")
    if attachment.type is not AttachmentType.TRANSMITTER:
        return None
    settings = attachment.transmitter
    if settings.role == ROLE_JAMMER:
        return settings.frequency_mhz, settings.jammer_bandwidth_mhz
    if settings.role != ROLE_COMM:
        return None
    if settings.relay_of is not None and link_tick.transmitters.get(attachment.id) != TX_RELAYING:
        return None
    return settings.frequency_mhz, _bandwidth_mhz(attachment)


def evaluate_esm(owners: dict, attachments_by_owner: dict, los, now_s: float, link_tick: LinkTick,
                 radar_eirp, label, env=None) -> dict[int, list[EsmHit]]:
    """Every enabled ESM receiver's hits, by its attachment id, loudest
    first. owners, attachments_by_owner, los and now_s are as for
    fgcore.comms.links.evaluate_links; link_tick is this tick's
    evaluate_links result (for relay status). radar_eirp(radar, radar_owner,
    esm_owner) -> EIRP dBm toward the ESM's owner, or None when the radar
    radiates nothing. label(attachment) -> "Owner / Name". Emitters on the
    ESM's own owner are not heard (an owner's own radios share its
    airframe or site). env: the scenario's RfEnvironment (rain on each
    emitter's path), None = no rain."""
    evaluator = _Evaluator(owners, attachments_by_owner, los, now_s, env)
    hits: dict[int, list[EsmHit]] = {}
    for esm_owner, attachments in attachments_by_owner.items():
        esm_state = owners.get(esm_owner)
        if esm_state is None:
            continue
        for esm in filter(is_esm, attachments):
            # An ESM receiver whose maths raises (values it can't take) is
            # left out of hits, so its owner falls back to the RWR model;
            # the other receivers are still evaluated. Logged once.
            try:
                settings = esm.receiver
                esm_centre = (settings.esm_min_mhz + settings.esm_max_mhz) / 2.0
                esm_width = settings.esm_max_mhz - settings.esm_min_mhz
                heard: list[EsmHit] = []
                for owner, emitters in attachments_by_owner.items():
                    state = owners.get(owner)
                    if state is None or owner == esm_owner or not evaluator.visible(owner, esm_owner):
                        continue
                    for emitter in emitters:
                        band = _emitter_band(emitter, link_tick)
                        if band is None or band_overlap_mhz(band[0], band[1], esm_centre, esm_width) <= 0.0:
                            continue
                        # E3 body masks: the ESM's own mask hides emitters in blocked directions, and an
                        # emitter's mask hides the ESM from it.
                        if (blocked_toward(effective_body_mask(esm, attachments), esm_state, state)
                                or blocked_toward(effective_body_mask(emitter, emitters), state, esm_state)):
                            continue
                        frequency = band[0]
                        if emitter.type is AttachmentType.RADAR:
                            eirp = radar_eirp(emitter, owner, esm_owner)
                            if eirp is None:
                                continue
                            emitter_pol = emitter.radar.polarization
                        else:
                            eirp = evaluator.erp_with_extras(emitter, state, esm_state)
                            emitter_pol = emitter.transmitter.polarization
                        if settings.model == COMM_COMPLEX:
                            gain = evaluator.antenna_gain_dbi(esm, esm_state, state, frequency) - settings.line_loss_db
                        else:
                            gain = settings.gain_dbi
                        _az, _el, range_km = target_az_el_range(state, esm_state)
                        # Group C: polarization mismatch and the ESM's own extra gains/losses.
                        power = (eirp + gain - free_space_path_loss_db(range_km, frequency)
                                 - polarization_loss_db(emitter_pol, settings.polarization)
                                 - rain_loss_db(env, frequency, range_km, state.height_m, esm_state.height_m)
                                 + gains_losses_total(settings.gains_losses))
                        if power >= settings.sensitivity_dbm:
                            heard.append(EsmHit(emitter.id, owner, power, label(emitter)))
                heard.sort(key=lambda hit: hit.power_dbm, reverse=True)
                hits[esm.id] = heard
            except (ValueError, OverflowError, ZeroDivisionError):
                hits.pop(esm.id, None)
                log_skipped_once(esm.id, "ESM receiver")
    return hits
