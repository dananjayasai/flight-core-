"""Checks the E3 detection gates (spec section 5): a radar whose body mask blocks the SUT's direction
reports "blocked by own body" with Pd 0.0; a sensor likewise; the RWR does not hear a radar whose mask
blocks the receiver; a comm hop through a blocked mask is Down with the body reason; a terrain-blocked
radar result carries blocked_at; facing turns a ground platform's mask; and REASON_KIND covers every
reason. Prints MASK_DETECTION_OK."""

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.attachments.model import AttachmentType, default_attachment
from fgcore.los import attachment_detection as ad
from fgcore.los import body_mask as bm
from fgcore.los.engine import AccessReading
from fgcore.mapping.geo import destination_point_deg


def ground(lat, lon, h, facing=None):
    return ad.EndState(lat, lon, h, None, False, facing_deg=facing)


def main():
    site = ground(12.0, 77.0, 30.0, facing=0.0)
    lat, lon = destination_point_deg(12.0, 77.0, 0.0, 20.0)  # target due north, 20 km
    sut = ad.EndState(lat, lon, 3000.0, 180.0, True)
    clear = AccessReading(True, 8.0, 0.0, 20.2)
    radar = default_attachment(AttachmentType.RADAR, None, None, [])
    rcs = next(iter(__import__("fgcore.los.rcs_presets", fromlist=["RCS_PRESETS"]).RCS_PRESETS.values()))

    base = ad.radar_detects(radar, site, sut, rcs, clear)
    assert base.reason != ad.REASON_BODY

    radar.body_mask = bm.preset_mask("tail")  # blocks body az within 30 deg of the nose: north here
    blocked = ad.radar_detects(radar, site, sut, rcs, clear)
    assert blocked.reason == ad.REASON_BODY and blocked.pd == 0.0 and not blocked.detected

    turned = ad.radar_detects(radar, replace(site, facing_deg=180.0), sut, rcs, clear)  # nose south: north is the tail
    assert turned.reason != ad.REASON_BODY

    terrain = ad.radar_detects(replace(radar, body_mask=None), site, sut, rcs,
                               AccessReading(False, 8.0, 0.0, 20.2, (12.05, 77.0), blocking_height_m=812.0))
    assert terrain.reason == ad.REASON_TERRAIN and terrain.blocked_at == (12.05, 77.0, 812.0)

    sensor = default_attachment(AttachmentType.SENSOR, None, None, [])
    sensor.body_mask = bm.preset_mask("tail")
    # A wide field of view and no max range, so the body gate is what decides.
    sensor.sensor.cone_half_angle_deg = 180.0
    sensor.sensor.max_range_km = None
    result = ad.sensor_detects(sensor, site, sut, None, None, 0.0, ad.target_az_el_range(site, sut)[:2])
    assert result.reason == ad.REASON_BODY, result.reason
    assert ad.blocked_toward(sensor.body_mask, site, sut)

    assert not ad.rwr_hears(sut, site, radar, None, ground_reading=None)  # radar's mask blocks the receiver

    for reason in (ad.REASON_DETECTED, ad.REASON_OFF, ad.REASON_SECTOR, ad.REASON_FOV, ad.REASON_TERRAIN,
                   ad.REASON_MAX_RANGE, ad.REASON_MIN_RANGE, ad.REASON_PD, ad.REASON_UNKNOWN, ad.REASON_NO_TARGET,
                   ad.REASON_NO_SIGNATURE, ad.REASON_JAMMED, ad.REASON_INVALID, ad.REASON_NOT_PAINTED, ad.REASON_BODY):
        assert ad.REASON_KIND[reason] in ("detected", "terrain", "body", "range", "sector", "other"), reason

    check_comm_hop_body()
    check_esm_body()
    print("MASK_DETECTION_OK")


def check_comm_hop_body():
    """A transmitter on a ground site whose mask blocks the receiver: the hop is body_blocked and the
    link is Down with links.REASON_BODY; with no mask the same pair is not body blocked."""
    from fgcore.attachments.model import Attachment, ReceiverSettings, TransmitterSettings
    from fgcore.comms import links
    from fgcore.comms.link_budget import STATUS_DOWN

    lat, lon = destination_point_deg(12.0, 77.0, 0.0, 50.0)  # receiver due north of the site
    owners = {1: ground(12.0, 77.0, 10.0, facing=0.0), 2: ground(lat, lon, 10.0)}
    transmitter = Attachment(AttachmentType.TRANSMITTER, "Tx", transmitter=TransmitterSettings(), id=1,
                             owner_marker_id=1)
    receiver = Attachment(AttachmentType.RECEIVER, "Rx", receiver=ReceiverSettings(
        link_from={"owner": "marker:1", "name": "Tx"}), id=2, owner_marker_id=2)
    attachments = {1: [transmitter], 2: [receiver]}
    clear = links.evaluate_links(owners, attachments, lambda a, b: True, 0.0)
    assert not clear.results[receiver.id].hops[-1].body_blocked and clear.results[receiver.id].reason != links.REASON_BODY
    transmitter.body_mask = bm.preset_mask("tail")
    tick = links.evaluate_links(owners, attachments, lambda a, b: True, 0.0)
    assert tick.results[receiver.id].status == STATUS_DOWN
    assert tick.results[receiver.id].reason == links.REASON_BODY
    assert tick.results[receiver.id].hops[-1].body_blocked
    assert tick.lines[0].blocked  # drawn dashed like a terrain-blocked hop


def check_esm_body():
    """An ESM receiver hears an emitter with no masks; not when its own mask blocks the direction to
    the emitter; not when the emitter's mask blocks the direction to the ESM."""
    from fgcore.attachments.model import ROLE_ESM, ROLE_JAMMER, Attachment, ReceiverSettings, TransmitterSettings
    from fgcore.comms import links
    from fgcore.comms.esm import evaluate_esm

    lat, lon = destination_point_deg(12.0, 77.0, 0.0, 20.0)  # emitter due north of the ESM
    owners = {1: ground(12.0, 77.0, 10.0, facing=0.0), 2: ground(lat, lon, 10.0, facing=0.0)}
    esm = Attachment(AttachmentType.RECEIVER, "ESM", receiver=ReceiverSettings(
        role=ROLE_ESM, esm_min_mhz=9000.0, esm_max_mhz=11000.0, sensitivity_dbm=-120.0), id=1, owner_marker_id=1)
    emitter = Attachment(AttachmentType.TRANSMITTER, "Jam", transmitter=TransmitterSettings(
        role=ROLE_JAMMER, eirp_dbm=60.0, frequency_mhz=10000.0), id=2, owner_marker_id=2)
    attachments = {1: [esm], 2: [emitter]}

    def heard():
        tick = links.evaluate_links(owners, attachments, lambda a, b: True, 0.0)
        hits = evaluate_esm(owners, attachments, lambda a, b: True, 0.0, tick,
                            lambda radar, owner, esm_owner: None, lambda a: a.name)
        return [hit.attachment_id for hit in hits[esm.id]]

    assert heard() == [emitter.id]
    esm.body_mask = bm.preset_mask("tail")
    assert heard() == []
    esm.body_mask = None
    emitter.body_mask = bm.preset_mask("tail")  # the ESM is due south of it, behind its nose (facing 0)
    assert heard() == [emitter.id]
    owners[2].facing_deg = 180.0  # now the ESM (south) is at the emitter's nose
    assert heard() == []


if __name__ == "__main__":
    main()
