"""Checks FlightCore's PDW CSV export against the real Jaitra RF Studio (UXG
app) code: FlightCore writes a PDW CSV (fgcore.pdw_export), the UXG app's own
importer (uxgapp/pdw_import.py) reads it, and its own encoder
(uxgapp/pdw.py) builds the binary PDW file the signal generator plays and
parses it back. Nothing in the UXG app is changed; it is only imported.

    python tests/check_pdw_uxg_roundtrip.py ["<UXG app folder>"]

The folder defaults to D:\\Project jaitra\\UXG app - Copy (then
D:\\Project jaitra\\UXG app). With neither present it prints
PDW_UXG_ROUNDTRIP_SKIPPED. Prints PDW_UXG_ROUNDTRIP_OK when every check
passes."""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
candidates = sys.argv[1:] or [r"D:\Project jaitra\UXG app - Copy", r"D:\Project jaitra\UXG app"]
uxg = next((c for c in candidates if os.path.isfile(os.path.join(c, "uxgapp", "pdw_import.py"))), None)
if uxg is None:
    print("PDW_UXG_ROUNDTRIP_SKIPPED (no UXG app folder found)")
    sys.exit(0)
sys.path.insert(0, uxg)

from fgcore.pdw_export import resample_to_pulses, write_pdw_csv  # noqa: E402
from uxgapp import pdw, pdw_import  # noqa: E402

# Two seconds of an emitter's received power rising 10 dB, at a 1 ms PRI: 2001 pulses.
pulses = resample_to_pulses([(0.0, -60.0), (1.0, -55.0), (2.0, -50.0)], pri_us=1000.0)
path = os.path.join(tempfile.mkdtemp(prefix="pdw_uxg_"), "flightcore_pdw.csv")
write_pdw_csv(path, pulses, frequency_mhz=9400.0, pulse_width_us=1.0)

# 1. The UXG importer maps every FlightCore column by itself.
result = pdw_import.import_file(path)
mapped = [(c.field, c.unit) for c in result.columns]
assert mapped == [("start", "us"), ("freq", "MHz"), ("width", "us"), ("abs_power", "dBm")], mapped
assert not result.warnings and not result.skipped, (result.warnings, result.skipped[:3])
print("ok UXG importer maps TOA, frequency, pulse width and dBm power")

# 2. Every pulse arrives with FlightCore's values; dBm becomes dB below the peak.
assert len(result.pdws) == len(pulses) == 2001
first, second, last = result.pdws[0], result.pdws[1], result.pdws[-1]
assert first.freq == 9.4e9 and first.width == 1e-6, first
assert abs((second.start - first.start) - 1e-3) < 1e-9 and abs(last.start - 2.0) < 1e-9
assert result.ref_dbm == -50.0 and abs(first.power_db + 10.0) < 1e-6 and abs(last.power_db) < 1e-6
print("ok 2001 pulses, 1 ms PRI, power relative to the -50 dBm peak")

# 3. The UXG encoder builds a clean binary PDW file that parses back to the same pulses.
data = pdw.build_file(result.pdws)
assert pdw.file_issues(data) == [], pdw.file_issues(data)
back = pdw.parse_file(data)
assert len(back.pdws) == 2001 and abs(back.pdws[-1].start - 2.0) < 1e-6
print(f"ok binary PDW file ({len(data)} bytes) builds and parses back")
print("PDW_UXG_ROUNDTRIP_OK")
