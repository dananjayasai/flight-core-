"""Measures real round-trip latency of TelnetPropertyClient against a running
FlightGear (or scripts/simulate_fg.py) instance - uses the actual production
client class, not a reimplementation, so the numbers reflect what the app
really experiences.

Reports get() and set() timing separately: get() is a true network/FlightGear
round trip, while set() additionally includes TelnetPropertyClient's fixed
150ms drain wait (see telnet_client.py's _drain_pending) - so don't be
surprised set() comes back ~150ms slower per call almost no matter what.

Usage:
    python scripts/benchmark_telnet.py [host] [port] [iterations]
    python scripts/benchmark_telnet.py 127.0.0.1 5501 50
"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.network.telnet_client import TelnetPropertyClient

_GET_PATH = "/position/altitude-ft"
_SET_PATH = "/autopilot/settings/heading-bug-deg"


def _stats_ms(samples_sec: list[float]) -> str:
    ms = sorted(s * 1000 for s in samples_sec)
    n = len(ms)
    mean = statistics.mean(ms)
    p95 = ms[int(n * 0.95) - 1] if n >= 20 else ms[-1]
    return f"min={ms[0]:.1f}ms  mean={mean:.1f}ms  p95={p95:.1f}ms  max={ms[-1]:.1f}ms  (n={n})"


def main() -> int:
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 5501
    iterations = int(sys.argv[3]) if len(sys.argv) > 3 else 50

    client = TelnetPropertyClient(host, port, timeout=3.0)
    print(f"Connecting to {host}:{port} ...")
    client.connect()
    print("Connected.\n")

    # Read back whatever the property currently holds, so the set()
    # benchmark restores it afterward instead of leaving the heading bug
    # changed.
    original_bug = client.get(_SET_PATH)

    get_times: list[float] = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        client.get(_GET_PATH)
        get_times.append(time.perf_counter() - t0)

    set_times: list[float] = []
    for i in range(iterations):
        t0 = time.perf_counter()
        client.set(_SET_PATH, float(i % 360))
        set_times.append(time.perf_counter() - t0)

    try:
        client.set(_SET_PATH, original_bug)
    except ValueError:
        pass
    client.close()

    print(f"get('{_GET_PATH}')  x{iterations}:")
    print(f"  {_stats_ms(get_times)}")
    print()
    print(f"set('{_SET_PATH}', ...)  x{iterations}:")
    print(f"  {_stats_ms(set_times)}")
    print("  (expect this ~150ms higher than get() - that's the fixed")
    print("   drain wait in TelnetPropertyClient._drain_pending, not FlightGear)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
