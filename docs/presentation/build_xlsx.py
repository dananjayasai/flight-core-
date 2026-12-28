"""Builds FlightCore_Data.xlsx: features, tech stack, modules, checks, presets
and a sample PDW sheet in the exact columns Jaitra RF Studio imports.
Usage: python build_xlsx.py <repo root> <output .xlsx>"""
import ast
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

root, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, root)
here = os.path.dirname(os.path.abspath(__file__))
facts = json.load(open(os.path.join(here, "facts.json")))
content = json.load(open(os.path.join(here, "content.json"), encoding="utf-8"))

HEAD_FILL = PatternFill("solid", fgColor="1F3A4D")
HEAD_FONT = Font(bold=True, color="FFFFFF")
WRAP = Alignment(wrap_text=True, vertical="top")


def sheet(wb, title, headers, rows, widths):
    """One table sheet: dark header row, frozen, filterable, wrapped text."""
    ws = wb.create_sheet(title)
    ws.append(headers)
    for row in rows:
        ws.append(row)
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for c in ws[1]:
        c.fill, c.font = HEAD_FILL, HEAD_FONT
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = WRAP
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


wb = Workbook()
wb.remove(wb.active)

# Overview: the headline numbers and what each sheet holds.
ov = wb.create_sheet("Overview")
ov.append(["FlightCore: engineering data sheet"])
ov["A1"].font = Font(bold=True, size=16)
ov.append([])
for k, v in [("Python application code", f"{facts['python_lines']:,} lines in {facts['python_files']} files (fgcore/)"),
             ("C++ 3D viewer (fc3d.exe)", f"{facts['cpp_lines']:,} lines in {facts['cpp_files']} files (viewer3d/src/)"),
             ("Automated checks", f"{facts['check_count']} runnable check scripts (tests/check_*.py) + viewer unit tests and self-test"),
             ("Code walkthrough records", f"{facts['walkthrough_docs']} files in certification/code_walkthrough/"),
             ("Commits", f"{facts['commits']} since {facts['first_commit']}")]:
    ov.append([k, v])
ov.append([])
ov.append(["Sheet", "What it holds"])
for k, v in [("Features", "Every feature, what it does, where its code lives, its status"),
             ("Tech stack", "Every library and tool, version, licence, its job, why chosen, pros and cons"),
             ("Python modules", "Each fgcore source file: package, lines, purpose (from its docstring), walkthrough record"),
             ("Viewer modules", "Each fc3d C++ source file and its size"),
             ("Checks", "Each automated check, what it covers, its latest result"),
             ("Radar / RCS / EO-IR / SUT presets", "The built-in presets and their parameter values"),
             ("Sample PDW", "A pulse list in Jaitra RF Studio's import columns, made by FlightCore's own PDW export maths")]:
    ov.append([k, v])
ov.column_dimensions["A"].width, ov.column_dimensions["B"].width = 34, 100
for r in (3, 4, 5, 6, 7, 9):
    ov.cell(r, 1).font = Font(bold=True)

sheet(wb, "Features", ["Area", "Feature", "What it does", "Where the code lives", "Status"],
      [[f["area"], f["name"], f["what"], f["where"], f["status"]] for f in content["features"]], [16, 30, 70, 38, 22])
sheet(wb, "Tech stack", ["Component", "Version", "Licence", "Job in FlightCore", "Why chosen", "Pros", "Cons"],
      [[t["name"], t["version"], t["licence"], t["job"], t["why"], t["pros"], t["cons"]] for t in content["stack"]],
      [22, 12, 14, 40, 40, 40, 40])
sheet(wb, "Python modules", ["File", "Package", "Lines", "Purpose (module docstring)", "Walkthrough record"],
      [[m["path"], m["package"], m["lines"], m["purpose"], m["walkthrough"]]
       for m in sorted(facts["modules"], key=lambda m: m["path"])], [48, 20, 8, 90, 28])
sheet(wb, "Viewer modules", ["File", "Lines"],
      [[c["path"], c["lines"]] for c in sorted(facts["cpp"], key=lambda c: c["path"])], [40, 8])
sheet(wb, "Checks", ["Check", "What it covers", "Latest result"],
      [[c["name"], c["purpose"], c["result"]] for c in facts["checks"]], [30, 90, 50])

p = facts["presets"]
radar_cols = [k for k in p["Radar"][0] if k not in ("id", "name")]
sheet(wb, "Radar presets", ["Preset"] + radar_cols, [[r["id"]] + [r[k] for k in radar_cols] for r in p["Radar"]],
      [26] + [14] * len(radar_cols))
# RCS: one column per aspect angle, from each preset's (angle, m2) curve.
curves = {r["id"]: ast.literal_eval(r["aspect_curve"]) for r in p["RCS"]}
angles = [a for a, _ in next(iter(curves.values()))]
sheet(wb, "RCS presets", ["Preset (RCS m² by aspect angle, 0 = nose)"] + [f"{a:g}°" for a in angles],
      [[k] + [v for _, v in c] for k, c in curves.items()], [34] + [8] * len(angles))
eo = [["Sensor", r["id"], r["reference_range_km"], r["reference_characteristic_size_m"],
       r["reference_radiant_intensity_w_per_sr"]] for r in p["EO/IR sensor"]]
eo += [["Signature", r["id"], "", r["characteristic_size_m"], r["radiant_intensity_w_per_sr"]] for r in p["EO/IR signature"]]
sheet(wb, "EO-IR presets", ["Type", "Preset", "Reference range (km)", "Characteristic size (m)", "Radiant intensity (W/sr)"],
      eo, [12, 26, 20, 22, 24])
sheet(wb, "SUT presets", ["SUT platform", "RCS preset", "EO/IR signature preset"],
      [[r["id"], r["rcs_preset_id"], r["eoir_signature_preset_id"]] for r in p["SUT platform"]], [24, 22, 24])

# Sample PDW: FlightCore's own export maths (fgcore/pdw_export.py) on a
# synthetic 10 s pass: a Fire-control radar at the origin, the SUT flying
# straight at it at 250 kt from 60 km out at 15,000 ft. Logged rows once a
# second, as the Flight Log records them; resampled to the radar's PRI.
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.pdw_export import build_power_timeline, resample_to_pulses

radar = RADAR_PRESETS["Fire-control radar"]
emitter_rows = [{"wall_time": float(t), "lat": 13.0, "lon": 77.5, "altitude_ft": 0.0} for t in range(11)]
km_per_s = 250 * 1.852 / 3600
sut_rows = [{"wall_time": float(t), "latitude_deg": 13.0 + (60 - km_per_s * t) / 111.2, "longitude_deg": 77.5,
             "altitude_ft": 15000.0} for t in range(11)]
timeline = build_power_timeline(sut_rows, emitter_rows, radar.transmit_power_dbm, radar.antenna_gain_dbi,
                                radar.frequency_mhz, radar.system_losses_db)
pulses = resample_to_pulses(timeline, radar.pri_us)
ws = sheet(wb, "Sample PDW", ["TOA (us)", "Frequency (MHz)", "PW (us)", "Amp (dBm)"],
           [[round(t, 3), radar.frequency_mhz, radar.pulse_width_us, round(a, 2)] for t, a in pulses], [14, 16, 10, 12])
ws.auto_filter.ref = None
wb.move_sheet("Sample PDW", offset=-(len(wb.sheetnames) - 2))
wb.save(out)
print("wrote", out, "pdws", len(pulses), "amp", round(pulses[0][1], 2), "->", round(pulses[-1][1], 2))
