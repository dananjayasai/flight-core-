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


DEFAULT_SETTINGS = ConnectionSettings()
