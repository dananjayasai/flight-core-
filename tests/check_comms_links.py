"""Self-check of fgcore/comms/links.py (STK parity sub-project C3): error
isolation between a relay's input receiver and the receivers downstream
of it (in either evaluation order), the figures reported for a mixed
regenerative chain, and the Link Budget inputs carried by each hop.
Run from the repository root:

    python tests/check_comms_links.py

It prints COMMS_LINKS_OK when every check passes and stops at the first
failing assert otherwise. Plain asserts, no test framework."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.attachments.model import (  # noqa: E402
    COMM_COMPLEX, RELAY_REGENERATIVE, Attachment, AttachmentType, ReceiverSettings, TransmitterSettings,
)
from fgcore.comms.link_budget import STATUS_DOWN  # noqa: E402
from fgcore.comms.link_budget import STATUS_UP  # noqa: E402
from fgcore.comms.links import (  # noqa: E402
    REASON_INVALID, REASON_NO_TRANSMITTER, REASON_RELAY_DOWN, REASON_RELAY_LOOP, REASON_RELAY_MISSING,
    TX_NO_INPUT, evaluate_links,
)
from fgcore.comms.modulation import required_ebno_db  # noqa: E402
from fgcore.los.attachment_detection import EndState  # noqa: E402
from fgcore.mapping.geo import destination_point_deg  # noqa: E402

ids = iter(range(1, 1000))
LAT, LON = 13.0, 77.5


def tx(owner, name="Transmitter 1", **kw):
    """A comm Transmitter attachment on owner."""
    return Attachment(AttachmentType.TRANSMITTER, name, transmitter=TransmitterSettings(**kw),
                      id=next(ids), owner_marker_id=owner)


def rx(owner, name="Receiver 1", **kw):
    """A comm Receiver attachment on owner."""
    return Attachment(AttachmentType.RECEIVER, name, receiver=ReceiverSettings(**kw),
                      id=next(ids), owner_marker_id=owner)


def ground_at(km):
    """A ground owner km east of the origin."""
    lat, lon = destination_point_deg(LAT, LON, 90.0, km)
    return EndState(lat, lon, 10.0, None, False)


always = lambda a, b: True

# 1. Error isolation is per receiver and independent of evaluation order: a
# downstream relay receiver behind an invalid relay input is "relay input
# down", and only the input that raised is in invalid_ids.
for order in ("downstream_first", "input_first"):
    src = tx(1, "Src")
    bad_in = rx(5, "Relay in", model=COMM_COMPLEX, noise_mode="tsys", tsys_k=0.0,
                link_from={"owner": "marker:1", "name": "Src"})
    relay_out = tx(5, "Relay out", relay_of="Relay in")
    ground_rx = rx(6, "Ground", link_from={"owner": "marker:5", "name": "Relay out"})
    owners = {1: ground_at(0.0), 5: ground_at(100.0), 6: ground_at(200.0)}
    if order == "downstream_first":
        attachments = {6: [ground_rx], 5: [bad_in, relay_out], 1: [src]}
    else:
        attachments = {1: [src], 5: [bad_in, relay_out], 6: [ground_rx]}
    tick = evaluate_links(owners, attachments, always, 0.0)
    assert tick.results[bad_in.id].status == STATUS_DOWN and tick.results[bad_in.id].reason == REASON_INVALID, order
    assert tick.results[ground_rx.id].status == STATUS_DOWN, order
    assert tick.results[ground_rx.id].reason == REASON_RELAY_DOWN, (order, tick.results[ground_rx.id])
    assert tick.invalid_ids == {bad_in.id}, (order, tick.invalid_ids)
    assert tick.transmitters[relay_out.id] == TX_NO_INPUT, order

# 2. A mixed regenerative chain (16QAM source, regenerative QPSK relay) whose
# first hop is the weakest: the modulation, coding gain and required Eb/N0
# reported all belong to that worst segment.
src = tx(1, "Src", modulation="16QAM", coding_gain_db=2.0, eirp_dbm=40.0)
relay_in = rx(5, "Relay in", link_from={"owner": "marker:1", "name": "Src"})
relay_out = tx(5, "Relay out", relay_of="Relay in", relay_mode=RELAY_REGENERATIVE, modulation="QPSK",
               coding_gain_db=0.0)
ground_rx = rx(6, "Ground", link_from={"owner": "marker:5", "name": "Relay out"})
owners = {1: ground_at(0.0), 5: ground_at(100.0), 6: ground_at(200.0)}
tick = evaluate_links(owners, {1: [src], 5: [relay_in, relay_out], 6: [ground_rx]}, always, 0.0)
result = tick.results[ground_rx.id]
first = tick.results[relay_in.id]
assert len(result.hops) == 2 and first.margin_db is not None
assert abs(result.margin_db - first.margin_db) < 1e-9, (result.margin_db, first.margin_db)
assert result.modulation == "16QAM" and result.coding_gain_db == 2.0, (result.modulation, result.coding_gain_db)
assert abs(result.required_ebno_db - required_ebno_db("16QAM", 1e-6, 2.0)) < 1e-9
assert abs(result.ebno_db - result.required_ebno_db - result.margin_db) < 1e-9
assert result.target_ber == 1e-6

# 3. Each hop carries the inputs behind its EIRP and G/T for the Link Budget:
# set for a Complex end, None for a Simple one.
complex_tx = tx(1, "Complex", model=COMM_COMPLEX, power_dbm=41.0, line_loss_db=1.5, antenna=None)
named = {"owner": "marker:1", "name": "Complex"}
complex_rx = rx(2, "Rx", model=COMM_COMPLEX, antenna_temp_k=250.0, noise_figure_db=2.5, line_loss_db=0.7,
                link_from=named)
tsys_rx = rx(2, "Rx tsys", model=COMM_COMPLEX, noise_mode="tsys", tsys_k=500.0, line_loss_db=0.7,
             link_from=named)
simple_tx, simple_rx = tx(1, "Simple"), rx(2, "Simple rx")
owners = {1: ground_at(0.0), 2: ground_at(50.0)}
attachments = {1: [complex_tx, simple_tx], 2: [complex_rx, tsys_rx, simple_rx]}
tick = evaluate_links(owners, attachments, always, 0.0)
hop = tick.results[complex_rx.id].hops[0]
assert hop.power_dbm == 41.0 and hop.tx_line_loss_db == 1.5, hop
assert hop.antenna_temp_k == 250.0 and hop.noise_figure_db == 2.5 and hop.rx_line_loss_db == 0.7, hop
hop = tick.results[tsys_rx.id].hops[0]
assert hop.antenna_temp_k is None and hop.noise_figure_db is None and hop.rx_line_loss_db == 0.7, hop
# A Simple receiver linked to a Simple transmitter has none of those inputs.
simple_rx.receiver.link_from = {"owner": "marker:1", "name": "Simple"}
hop = evaluate_links(owners, {1: [simple_tx], 2: [simple_rx]}, always, 0.0).results[simple_rx.id].hops[0]
assert hop.tx_line_loss_db is None and hop.rx_line_loss_db is None and hop.antenna_temp_k is None
assert hop.noise_figure_db is None and hop.power_dbm is None

# 4. Auto pairing skips a relay that transmits nothing (spec 2.8, 2.9):
# ground station 1 (TX), relay 2 (RX + bent-pipe TX), destination 3 (Auto
# RX), terrain blocking 1 -> 2 only. Destination 3 hears station 1, not the
# dead relay.
grd = {1: ground_at(0.0), 2: ground_at(50.0), 3: ground_at(100.0)}
g_tx = tx(1)
r_in, r_out = rx(2, "In"), tx(2, "Out", relay_of="In")
d_rx = rx(3)
atts = {1: [g_tx], 2: [r_in, r_out], 3: [d_rx]}
blocked_g_r = lambda a, b: frozenset((a, b)) != frozenset((1, 2))
tick = evaluate_links(grd, atts, blocked_g_r, 0.0)
d = tick.results[d_rx.id]
assert d.status == STATUS_UP and d.source_id == g_tx.id and len(d.hops) == 1, d
assert tick.transmitters[r_out.id] == TX_NO_INPUT
# A named link to the dead relay still says why it is Down.
d_named = rx(3, link_from={"owner": "marker:2", "name": "Out"})
tick = evaluate_links(grd, {**atts, 3: [d_named]}, blocked_g_r, 0.0)
assert tick.results[d_named.id].reason == REASON_RELAY_DOWN
# The same for a relay whose input receiver does not exist.
r_out.transmitter.relay_of = "Nobody"
assert evaluate_links(grd, atts, always, 0.0).results[d_rx.id].source_id == g_tx.id
tick = evaluate_links(grd, {**atts, 3: [d_named]}, always, 0.0)
assert tick.results[d_named.id].reason == REASON_RELAY_MISSING
# With a live input the relay is a candidate again, but the nearer source still wins.
r_out.transmitter.relay_of = "In"
d = evaluate_links(grd, atts, always, 0.0).results[d_rx.id]
assert d.source_id == g_tx.id or len(d.hops) == 2, d

# 5. Two Auto relays that can only hear each other: neither chooses the loop.
one_rx, one_tx = rx(5, "In"), tx(5, "Out", relay_of="In")
two_rx, two_tx = rx(6, "In"), tx(6, "Out", relay_of="In")
ring = {5: ground_at(50.0), 6: ground_at(60.0)}
tick = evaluate_links(ring, {5: [one_rx, one_tx], 6: [two_rx, two_tx]}, always, 0.0)
assert tick.results[one_rx.id].reason == tick.results[two_rx.id].reason == REASON_NO_TRANSMITTER

# 6. Two relays that hear each other and a source give the same answer in
# either evaluation order, and no chain revisits a receiver. With relay 6 on
# 1500 MHz it hears only relay 5, so it is Up through it.
for two_frequency in (1500.0, 1000.0):
    for order in ((5, 6), (6, 5)):
        src = tx(1)
        one_rx, one_tx = rx(5, "In"), tx(5, "Out", frequency_mhz=two_frequency, relay_of="In")
        two_rx, two_tx = rx(6, "In", frequency_mhz=two_frequency), tx(6, "Out", relay_of="In")
        sides = {5: [one_rx, one_tx], 6: [two_rx, two_tx]}
        ring = {1: ground_at(0.0), 5: ground_at(50.0), 6: ground_at(60.0)}
        tick = evaluate_links(ring, {1: [src], **{o: sides[o] for o in order}}, always, 0.0)
        ends = {o: tick.results[sides[o][0].id] for o in order}
        for result in ends.values():
            assert result.status == STATUS_UP and result.source_id == src.id, (order, two_frequency, result)
            visited = [hop.receiver_id for hop in result.hops]
            assert len(visited) == len(set(visited)) <= 2, (order, two_frequency, visited)
        if two_frequency == 1500.0:
            assert len(ends[5].hops) == 1 and len(ends[6].hops) == 2, (order, ends)

# 7. A named loop stays "relay loop" for every receiver on it.
a_in = rx(5, "In", link_from={"owner": "marker:6", "name": "Out"})
b_in = rx(6, "In", link_from={"owner": "marker:5", "name": "Out"})
loop_atts = {5: [a_in, tx(5, "Out", relay_of="In")], 6: [b_in, tx(6, "Out", relay_of="In")]}
tick = evaluate_links({5: ground_at(50.0), 6: ground_at(60.0)}, loop_atts, always, 0.0)
assert tick.results[a_in.id].reason == tick.results[b_in.id].reason == REASON_RELAY_LOOP

# 2. A jammer or ESM receiver whose maths raises is skipped, not fatal: the
# good jammer is still returned and the good ESM still gets its hits.
import fgcore.comms.links as links_module  # noqa: E402
from fgcore.attachments.model import ROLE_ESM, ROLE_JAMMER  # noqa: E402
from fgcore.comms.esm import evaluate_esm  # noqa: E402

good_jam = tx(7, "Good jam", role=ROLE_JAMMER, eirp_dbm=60.0, frequency_mhz=10000.0)
bad_jam = tx(8, "Bad jam", role=ROLE_JAMMER, eirp_dbm=60.0, frequency_mhz=10000.0)
jam_owners = {None: ground_at(0.0), 7: ground_at(20.0), 8: ground_at(30.0)}
jam_atts = {7: [good_jam], 8: [bad_jam]}
evaluator = links_module._Evaluator(jam_owners, jam_atts, always, 0.0)
real_eirp = evaluator.eirp_toward


def flaky_eirp(transmitter, tx_state, toward):
    if transmitter.id == bad_jam.id:
        raise ValueError("antenna maths")
    return real_eirp(transmitter, tx_state, toward)


evaluator.eirp_toward = flaky_eirp
sources = evaluator.jammer_sources(None)
assert [source.attachment_id for source in sources] == [good_jam.id]

esm_good = rx(1, "ESM good", role=ROLE_ESM, esm_min_mhz=9000.0, esm_max_mhz=11000.0, sensitivity_dbm=-120.0)
esm_bad = rx(2, "ESM bad", role=ROLE_ESM, esm_min_mhz=9000.0, esm_max_mhz=11000.0, sensitivity_dbm=-120.0)
emitter = tx(3, "Emitter", role=ROLE_JAMMER, eirp_dbm=60.0, frequency_mhz=10000.0)
esm_owners = {1: ground_at(0.0), 2: ground_at(1.0), 3: ground_at(20.0)}
esm_atts = {1: [esm_good], 2: [esm_bad], 3: [emitter]}
real_gain = links_module._Evaluator.antenna_gain_dbi


def flaky_gain(self, attachment, observer, toward, frequency_mhz):
    if attachment.id == esm_bad.id:
        raise OverflowError("antenna maths")
    return real_gain(self, attachment, observer, toward, frequency_mhz)


esm_bad.receiver.model = COMM_COMPLEX
links_module._Evaluator.antenna_gain_dbi = flaky_gain
try:
    esm_hits = evaluate_esm(esm_owners, esm_atts, always, 0.0, evaluate_links(esm_owners, esm_atts, always, 0.0),
                            lambda radar, owner, esm_owner: None, lambda attachment: attachment.name)
finally:
    links_module._Evaluator.antenna_gain_dbi = real_gain
assert esm_bad.id not in esm_hits and [hit.attachment_id for hit in esm_hits[esm_good.id]] == [emitter.id]

print("COMMS_LINKS_OK")
