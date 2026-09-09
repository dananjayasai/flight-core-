"""Central configuration for the FlightGear <-> Python link.

These values must match the flags FlightGear is launched with, e.g.::

    --generic=socket,out,10,127.0.0.1,5500,udp,telemetry
    --telnet=5501

See README.md for the full launch command and setup steps.
"""

from dataclasses import dataclass


@dataclass
class ConnectionSettings:
    fg_host: str = "127.0.0.1"

    # UDP Generic Protocol (telemetry stream FG -> Python)
    telemetry_udp_port: int = 5500
    telemetry_rate_hz: int = 10

    # Telnet property-tree interface (control Python -> FG, and ad-hoc reads)
    telnet_port: int = 5501
    telnet_timeout_sec: float = 3.0

    # Session 57 - fast airborne-emitter position feed (Python -> FG),
    # EXPERIMENTAL/opt-in (see fgcore/protocol/flightcore_emitter_feed.xml's
    # own header comment for why this exists: getting meaningfully below
    # telnet's own ~0.3-0.4s per-command service delay needs a fire-and-
    # forget channel, not a faster request/response one). A distinct port
    # from telemetry_udp_port since they're opposite directions on the
    # same conceptual "generic protocol" mechanism - FlightGear binds one
    # socket per <generic> instance, out and in are never the same socket.
    emitter_feed_udp_port: int = 5502
    # How often FlightGear itself checks this socket for new data - independent
    # of how often FlightCore actually sends (see udp_emitter_feed.py), just
    # needs to be at least that fast with margin so a send is never left
    # waiting an extra tick to be noticed.
    emitter_feed_rate_hz: int = 20


DEFAULT_SETTINGS = ConnectionSettings()
