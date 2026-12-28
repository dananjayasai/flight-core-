"""Check for fgcore/pdw/dump.py (PDW live stream spec 2.3, 4): the CSV
reads back through RF Studio's own importer with the Emitter column kept,
Excel stops at its row limit with a note, the UXG binary file passes RF
Studio's file checks and parses back, and a disk error stops the dump
without raising. Prints PDW_DUMP_OK; the RF Studio parts are skipped (with
the reason printed) when its folder isn't found.

Run from the repo root:  python tests/check_pdw_dump.py ["<RF Studio folder>"]
"""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fgcore.pdw import dump as dump_module  # noqa: E402
from fgcore.pdw.dump import PdwDump  # noqa: E402
from fgcore.pdw.pulses import PS_PER_S, Pulse  # noqa: E402
from fgcore.pdw.uxg import load_rf_studio  # noqa: E402

FOLDER = sys.argv[1] if len(sys.argv) > 1 else r"D:\Project jaitra\UXG app - Copy"
T0 = 5 * PS_PER_S
# 40 pulses from two radars, 250 us apart, starting 1 ms after T0.
PULSES = [Pulse(T0 + PS_PER_S // 1000 + i * 250_000_000, 9400.0 if i % 2 else 3000.0, 1.0, -40.0 - i * 0.1, i % 2,
                "Site / Radar B" if i % 2 else "Ship / Radar A") for i in range(40)]

with tempfile.TemporaryDirectory() as tmp_name:
    tmp = Path(tmp_name)

    # 1. CSV: written as pulses arrive; TOA relative to T0 in us; Emitter kept.
    path = tmp / "run.csv"
    dump = PdwDump(str(path), "csv", T0)
    dump.append(PULSES[:15])
    dump.append(PULSES[15:])
    assert "40 pulses" in dump.close()
    rows = list(csv.reader(path.open(encoding="utf-8")))
    assert rows[0] == ["TOA (us)", "Frequency (MHz)", "PW (us)", "Amp (dBm)", "Emitter"]
    assert float(rows[1][0]) == 1000.0 and float(rows[2][0]) == 1250.0 and rows[2][4] == "Site / Radar B"

    # 2. Excel: past the row limit, a note row and a note in close().
    dump_module.EXCEL_MAX_ROWS = 25
    path_x = tmp / "run.xlsx"
    dump = PdwDump(str(path_x), "xlsx", T0)
    dump.append(PULSES)
    note = dump.close()
    assert "15 pulses not written" in note, note
    from openpyxl import load_workbook
    book = load_workbook(path_x, read_only=True)
    values = [row for row in book["PDW"].iter_rows(values_only=True)]
    book.close()
    assert len(values) == 1 + 25 + 1 and "row limit" in values[-1][0], values[-1]
    dump_module.EXCEL_MAX_ROWS = 1_048_575

    # 3. A disk error (the path is a folder) stops the dump, no exception.
    dump = PdwDump(str(tmp), "csv", T0)
    dump.append(PULSES)
    assert dump.error and "stopped" in dump.close()

    rf = load_rf_studio(FOLDER)
    if isinstance(rf, str):
        print(f"PDW_DUMP_OK (RF Studio parts skipped: {rf})")
        sys.exit(0)

    # 4. RF Studio's importer reads the CSV: same TOAs, absolute dBm power.
    from uxgapp import pdw_import
    result = pdw_import.import_file(str(path))
    assert len(result.pdws) == 40, len(result.pdws)
    assert abs(result.pdws[1].start - (result.pdws[0].start + 250e-6)) < 1e-12
    assert result.ref_dbm is not None

    # 5. UXG binary: passes file_issues, parses back with the same starts.
    path_u = tmp / "run.pdw"
    dump = PdwDump(str(path_u), "uxg", T0, rf)
    dump.append(PULSES)
    assert "40 pulses" in dump.close()
    data = path_u.read_bytes()
    assert rf.pdw.file_issues(data) == [], rf.pdw.file_issues(data)
    parsed = rf.pdw.parse_file(data)
    pulses_back = [p for p in parsed.pdws if p.op != 2]
    assert len(pulses_back) == 40 and pulses_back[0].op == 1
    assert all(abs(b.start - (p.toa_ps - T0) / PS_PER_S) < 1e-12 for b, p in zip(pulses_back, PULSES))
    assert abs(max(p.power_db for p in pulses_back)) < 0.01, "strongest pulse is 0 dB"

print("PDW_DUMP_OK")
