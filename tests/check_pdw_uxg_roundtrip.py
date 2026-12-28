"""Checks FlightCore's Export PDW dump (fgcore.pdw_export.export_session_pdws)
against the real Jaitra RF Studio (UXG app) code: a synthetic two-sample
Flight Log session is exported to CSV, RF Studio's own importer
(uxgapp/pdw_import.py) reads it, and its own encoder (uxgapp/pdw.py) builds
the binary PDW file the signal generator plays and parses it back. Nothing
in the UXG app is changed; it is only imported (no .pyc written there).

    python tests/check_pdw_uxg_roundtrip.py ["<UXG app folder>"]

The folder defaults to D:\\Project jaitra\\UXG app - Copy (then
D:\\Project jaitra\\UXG app). Without it the RF Studio part is skipped
and PDW_UXG_ROUNDTRIP_SKIPPED is printed after the export checks. Prints
PDW_UXG_ROUNDTRIP_OK when every check passes."""

import csv
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True          # RF Studio is another project: write nothing into it
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fgcore.attachments.model import Attachment, AttachmentType, RadarSettings  # noqa: E402
from fgcore.pdw.dump import PdwDump  # noqa: E402
from fgcore.pdw.pulses import received_power_dbm  # noqa: E402
from fgcore.pdw_export import _emitter_state, _sut_state, export_session_pdws  # noqa: E402

rf = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 30.0, "frequency_mhz": 9400.0, "pulse_width_us": 1.0,
      "pri_us": 1000.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 3.0, "system_losses_db": 2.0}
radar = Attachment(AttachmentType.RADAR, "Radar", radar=RadarSettings("Fire-control radar", rf=rf), id=410,
                   owner_marker_id=41)
sut_rows = [{"wall_time": t, "latitude_deg": 13.2, "longitude_deg": 77.6, "altitude_ft": 3000.0, "heading_deg": 0.0}
            for t in (100.0, 101.0)]
emitter_rows = [{"wall_time": t, "marker_id": 41, "kind": "emitter_static", "lat": 12.9, "lon": 77.6,
                 "altitude_ft": 900.0, "heading_deg": 0.0, "pitch_deg": None, "bank_deg": None} for t in (100.0, 101.0)]
radars = [(41, radar, None, "Site / Radar")]
tmp = tempfile.mkdtemp(prefix="pdw_uxg_")


def export(path, sut, emitters, line_of_sight=lambda _tx, _sut: True, progress=None):
    dump = PdwDump(path, "csv", 0)
    count = export_session_pdws(sut, emitters, radars, line_of_sight, None, dump, -200.0, progress=progress)
    dump.close()
    return count, list(csv.reader(open(path, encoding="utf-8")))[1:]


# 1. Two seconds at a 1 ms PRI: 2000 pulses, one PRI apart, the link budget's power.
path = os.path.join(tmp, "flightcore_pdw.csv")
count, rows = export(path, sut_rows, emitter_rows)
assert count == len(rows) == 2000, count
assert float(rows[0][0]) == 0.0 and abs(float(rows[1][0]) - 1000.0) < 1e-6 and abs(float(rows[-1][0]) - 1_999_000.0) < 1e-3
expected = received_power_dbm(radar, None, _emitter_state(emitter_rows[0]), _sut_state(sut_rows[0]), 0.0, None, None)
assert abs(float(rows[0][3]) - expected) < 0.01 and rows[0][4] == "Site / Radar", (rows[0], expected)
print("ok 2000 pulses, 1 ms PRI, power from the link budget")

# 2. Out of sight: nothing. An emitter logged only at the start stops 2 s after its last sample.
assert export(os.path.join(tmp, "hidden.csv"), sut_rows, emitter_rows, lambda _tx, _sut: False)[0] == 0
long_sut = [{**sut_rows[0], "wall_time": 100.0 + k} for k in range(10)]
_count, rows = export(os.path.join(tmp, "gap.csv"), long_sut, emitter_rows[:1])
assert max(float(r[0]) for r in rows) < 3e6, "no pulses past MAX_SAMPLE_GAP_S"
# Cancel after the first second keeps only that second.
assert export(os.path.join(tmp, "cancel.csv"), long_sut, emitter_rows, progress=lambda done, _total: done < 1)[0] == 1000
print("ok line of sight, sample gaps and Cancel")

candidates = sys.argv[1:] or [r"D:\Project jaitra\UXG app - Copy", r"D:\Project jaitra\UXG app"]
uxg = next((c for c in candidates if os.path.isfile(os.path.join(c, "uxgapp", "pdw_import.py"))), None)
if uxg is None:
    print("PDW_UXG_ROUNDTRIP_SKIPPED (no UXG app folder found)")
    sys.exit(0)
sys.path.append(uxg)
from uxgapp import pdw, pdw_import  # noqa: E402

# 3. The UXG importer maps FlightCore's columns by itself and keeps every pulse.
result = pdw_import.import_file(path)
mapped = [(c.field, c.unit) for c in result.columns][:4]
assert mapped == [("start", "us"), ("freq", "MHz"), ("width", "us"), ("abs_power", "dBm")], mapped
assert len(result.pdws) == 2000 and result.pdws[0].freq == 9.4e9 and result.pdws[0].width == 1e-6
assert abs((result.pdws[1].start - result.pdws[0].start) - 1e-3) < 1e-9
print("ok UXG importer maps TOA, frequency, pulse width and dBm power")

# 4. The UXG encoder builds a clean binary PDW file that parses back to the same pulses.
data = pdw.build_file(result.pdws)
assert pdw.file_issues(data) == [], pdw.file_issues(data)
back = pdw.parse_file(data)
assert len(back.pdws) == 2000 and abs(back.pdws[-1].start - 1.999) < 1e-6
print(f"ok binary PDW file ({len(data)} bytes) builds and parses back")
print("PDW_UXG_ROUNDTRIP_OK")
