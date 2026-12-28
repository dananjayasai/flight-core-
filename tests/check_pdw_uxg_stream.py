"""Check for fgcore/pdw/uxg.py (PDW live stream spec 2.2, 4) against RF
Studio's FakeInstrument (a fake N5193A with a LAN stream port):
- setup, *TRG and stream: PDW starts equal lead + (toa - T0) to 1 ps, op 1
  only on the first, no +714 expirations;
- pulses already past their play time are counted late and not sent;
- a dropped stream connection sets state "lost";
- a refused stream port gives the "in use (perhaps by RF Studio)" message;
- the drift query, or a note that the fake doesn't answer it;
- load_rf_studio on a wrong folder.
Prints PDW_UXG_STREAM_OK, or PDW_UXG_STREAM_SKIPPED (reason) without RF Studio.

Run from the repo root:  python tests/check_pdw_uxg_stream.py ["<RF Studio folder>"]
"""
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# RF Studio is another project: write no .pyc files into its folder.
sys.dont_write_bytecode = True

from fgcore.pdw import uxg  # noqa: E402
from fgcore.pdw.pulses import PS_PER_S, Pulse  # noqa: E402
from fgcore.pdw.uxg import UxgError, UxgStream, load_rf_studio, test_connection  # noqa: E402

FOLDER = sys.argv[1] if len(sys.argv) > 1 else r"D:\Project jaitra\UXG app - Copy"
assert load_rf_studio(r"C:\nowhere").startswith("no RF Studio at")
rf = load_rf_studio(FOLDER)
if isinstance(rf, str):
    print(f"PDW_UXG_STREAM_SKIPPED ({rf})")
    sys.exit(0)
from uxgapp.fakeinst import FakeInstrument  # noqa: E402
from uxgapp.profiles import Registry  # noqa: E402

T0 = 2 * PS_PER_S
LEAD = 0.3


def fake():
    """A fresh fake N5193A on free local ports."""
    return FakeInstrument(Registry().fresh("keysight_n5193a"), port=0, stream_port=0)


def wait_for(condition, seconds=3.0):
    """Polls condition() until true or seconds pass; returns its last value."""
    end = time.perf_counter() + seconds
    while time.perf_counter() < end and not condition():
        time.sleep(0.02)
    return condition()


def pulses(start_ps, count, step_ps=100_000_000):
    """count pulses from start_ps, step_ps apart (100 us by default)."""
    return [Pulse(start_ps + i * step_ps, 9400.0, 1.0, -30.0 + i * 0.01, 1, "Site / Radar") for i in range(count)]


# 1. Setup, trigger and a live stream.
inst = fake()
assert "N5193A" in test_connection(rf, inst.host, inst.port) or "UXG" in test_connection(rf, inst.host, inst.port)
stream = UxgStream(rf, inst.host, inst.port, inst.stream_port, lead_s=LEAD, max_level_dbm=-20.0)
stream.start(T0)
sent = pulses(T0 + 1000, 50)
stream.send(sent)
assert wait_for(lambda: inst.stream_pdws() == 50), inst.stream_pdws()
decoded = rf.pdw.decode_many(bytes(inst.stream_rx))
for got, pulse in zip(decoded, sent):
    assert abs(got.start - (LEAD + (pulse.toa_ps - T0) / PS_PER_S)) < 1e-12, (got.start, pulse.toa_ps)
assert [p.op for p in decoded].count(1) == 1 and decoded[0].op == 1
assert abs(decoded[0].power_db - (-10.0)) < 0.1, "power relative to the max level (-30 - -20)"
assert inst.stream_expired == 0 and stream.stats()["clipped"] == 0
assert stream.stats()["sent"] == 50 and stream.stats()["state"] == "streaming"

# 2. Pulses whose play time has passed are late: counted, never sent.
time.sleep(0.4)
stream.send(pulses(T0, 20))          # their play times were 0.3 s after *TRG: past
assert wait_for(lambda: stream.stats()["late"] == 20), stream.stats()
assert inst.stream_pdws() == 50 and inst.stream_expired == 0

# 3. Dropping the stream connection: state "lost", no exception.
inst.drop_clients()
for _ in range(20):
    stream.send(pulses(T0 + 10 * PS_PER_S, 1000))
    if wait_for(lambda: stream.stats()["state"] == "lost", 0.2):
        break
assert stream.stats()["state"] == "lost", stream.stats()
assert any("lost" in e for e in stream.stats()["errors"])
started = time.perf_counter()
stream.stop()
assert time.perf_counter() - started < uxg.STOP_CAP_S + 0.5 and stream.stats()["state"] == "stopped"
inst.close()

# 4. A refused stream port (nothing listening there) gives its message, setup undone.
inst = fake()
probe = socket.socket()
probe.bind(("127.0.0.1", 0))
free_port = probe.getsockname()[1]
probe.close()
try:
    UxgStream(rf, inst.host, inst.port, free_port).start(T0)
    raise AssertionError("start should fail on a refused stream port")
except UxgError as exc:
    assert "in use (perhaps by RF Studio)" in str(exc), exc
inst.close()

# 5. The drift query (shortened period): handled, or the fake doesn't answer it.
uxg.DRIFT_CHECK_S = 0.3
inst = fake()
stream = UxgStream(rf, inst.host, inst.port, inst.stream_port)
stream.start(T0)
time.sleep(1.0)
errors = stream.stats()["errors"]
stream.stop()
inst.close()
if any("not readable" in e for e in errors):
    print("note: the fake UXG doesn't answer :STR:INF:TIME:CPL?, so there was no drift correction (reported once)")
    assert len([e for e in errors if "not readable" in e]) == 1
else:
    print(f"drift check ran: {stream.stats()['drift_ms']:.1f} ms")

print("PDW_UXG_STREAM_OK")
