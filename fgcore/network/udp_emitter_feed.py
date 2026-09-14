"""Fast, fire-and-forget UDP position feed for airborne emitters (session
57, EXPERIMENTAL - not yet confirmed against a real FlightGear session).

User ask: "we need 15 ms or even less per emitter." Even a perfectly
batched telnet round trip (session 56's fix) still costs FlightGear's own
real per-command service delay (~0.3-0.4s, documented in
autopilot/controller.py) - there is no way to get meaningfully below that
while waiting for any reply at all. The only way to actually reach
millisecond-scale latency is to stop waiting for a reply: this sends
plain UDP datagrams matching FlightGear's OWN generic-protocol INPUT
format (see fgcore/protocol/flightcore_emitter_feed.xml's own header
comment) - a `sendto()` call returns as soon as the OS accepts the
packet, no socket read, no drain, no round trip, matching exactly how
this app's own telemetry RECEIVER already treats FlightGear's outbound
UDP stream (fgcore/network/udp_telemetry.py) - the same one-way,
best-effort delivery model, just in the opposite direction.

Deliberately NOT built on TelnetPropertyClient/AutopilotController's
worker thread at all - a plain synchronous UDP send from the GUI thread
is safe here specifically because it can never block waiting for a
reply (unlike telnet's request/response model, which is exactly why that
needs a background thread in the first place - see AutopilotController's
own module docstring). A `sendto()` on a connected UDP socket is a single
non-blocking-in-practice syscall.

Always sends all EMITTER_SLOT_COUNT slots' worth of fields in every
packet, in the exact fixed order flightcore_emitter_feed.xml's chunks
were generated in (slot 0's lat/lon/alt/heading/roll/pitch, then slot
1's, ...) - the chunk count/order is fixed once FlightGear loads that
file, so a packet can't vary its own field count the way a telnet
command list can. An unregistered/inactive slot sends (0.0, 0.0, 0.0,
0.0, 0.0, 0.0) - the same "parked at 0,0" convention AutopilotController.
clear_airborne_emitter already uses, so a slot with nothing in it reads
as "parked", not as a fabricated real position.

EMITTER_SLOT_COUNT is 24, NOT AutopilotController.AIRBORNE_EMITTER_
SLOT_COUNT's full 32 - deliberately excludes the top 8 slots reserved
for session Replay's own ghosts (fgcore/gui/main_window.py's
_REPLAY_RESERVED_SLOT_COUNT), which stay on the telnet path always. This
feed resending its own idea of a slot's position (parked, if nothing
live is registered there) on its own schedule would otherwise fight with
Replay's own telnet-based ghost push on ITS schedule over the exact same
property - splitting the slot ranges avoids that outright instead of
trying to reconcile two independent writers of the same property.

Session 63 - pitch added as a 6th field per slot (was 5: lat/lon/alt/
heading/roll), following session 62's "emitters should be realistic like
SUT" work giving pitch a genuine, derived, non-zero value during a
climb/descent for the first time. EXPERIMENTAL, like the rest of this
module: flightcore_emitters.nas's new pitch-deg-prop indirection hasn't
been independently confirmed against a live FlightGear render this
session (only heading-deg-prop/roll-deg-prop, the two properties it
mirrors, are session 12/13/33 live-confirmed) - see that file's own
header comment.
"""

import socket

# Live-emitter slot pool only - see this module's own docstring for why
# this is 24, not AutopilotController.AIRBORNE_EMITTER_SLOT_COUNT's full
# 32. Must match flightcore_emitter_feed.xml's own actual chunk count
# (144 = this x 6 fields, since session 63 added pitch) - both need to
# change together if it's ever raised, same as flightcore_emitters.nas's
# own slot-count comment already requires for the telnet path. Not
# imported from controller.py to avoid this lightweight, telnet-
# independent module pulling in Qt/threading just for one integer.
EMITTER_SLOT_COUNT = 24

_PARKED_SLOT = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)


class UdpEmitterFeedSender:
    """One UDP socket, opened once and reused for this sender's whole
    lifetime - matches every other long-lived socket in this app (the
    telemetry receiver, the telnet client) rather than opening/closing a
    socket per send, which would be needless per-call overhead working
    directly against the entire point of this class."""

    def __init__(self, host: str, port: int):
        self._addr = (host, port)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, slots: dict[int, tuple[float, float, float, float, float, float]]) -> None:
        """slots maps slot index -> (lat_deg, lon_deg, alt_ft, heading_deg,
        roll_deg, pitch_deg) for every slot that currently has something
        real in it - any slot 0..EMITTER_SLOT_COUNT-1 not present sends as
        parked (0,0,0,0,0,0). Out-of-range slot indices (shouldn't happen -
        see AIRBORNE_EMITTER_SLOT_COUNT's own wraparound comment in
        controller.py) are silently ignored rather than raising, since a
        dropped display update is far preferable to crashing the tick
        loop over a display-only feed."""
        fields: list[str] = []
        for slot in range(EMITTER_SLOT_COUNT):
            lat, lon, alt, heading, roll, pitch = slots.get(slot, _PARKED_SLOT)
            fields.extend((
                f"{lat:.7f}", f"{lon:.7f}", f"{alt:.1f}", f"{heading:.2f}", f"{roll:.2f}", f"{pitch:.2f}",
            ))
        line = ",".join(fields) + "\n"
        try:
            self._sock.sendto(line.encode("ascii"), self._addr)
        except OSError:
            # Best-effort, same as the telemetry receiver's own outbound
            # counterpart - a single dropped packet just means this tick's
            # positions are skipped, the next tick's send corrects it, no
            # different in effect from an ordinary lost UDP datagram.
            pass

    def close(self) -> None:
        self._sock.close()
