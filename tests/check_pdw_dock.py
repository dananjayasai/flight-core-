"""Check for the PDW Stream dock and its MainWindow wiring (PDW live stream
spec 2.4, 2.5, 4):
- the panel's settings round-trip through settings_store;
- without RF Studio, "Stream to UXG" and the UXG binary format are
  disabled, with the reason as their tooltip;
- MainWindow builds a source for a radar in line of sight and none for one
  out of sight; Record only writes the pulses to the dump as the emitter
  tick runs;
- streaming (to RF Studio's fake UXG) locks the speed to 1x and Stop
  unlocks it; Reset to Start and closing the scenario stop the run;
- Start (streaming or recording) is refused over the UXG's PDW rate,
  naming the busiest radar; RF Studio loads only from a confirmed folder.

    python tests/check_pdw_dock.py ["<RF Studio folder>"]

Qt offscreen, temporary database. Prints PDW_DOCK_OK (the streaming part
is skipped with its reason when RF Studio's folder isn't found)."""

import csv
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# RF Studio is another project: write no .pyc files into its folder.
sys.dont_write_bytecode = True

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.attachments.model import Attachment, AttachmentType, RadarSettings  # noqa: E402
from fgcore.gui.widgets.pdw_stream_panel import PdwStreamPanel  # noqa: E402
from fgcore.los.attachment_detection import EndState  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.pdw.dump import FORMATS  # noqa: E402
from fgcore.mapping.scenario_info import ScenarioInfo  # noqa: E402
from fgcore.settings_store import AppSettingsStore  # noqa: E402

FOLDER = sys.argv[1] if len(sys.argv) > 1 else r"D:\Project jaitra\UXG app - Copy"
tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
db = str(Path(tmp.name) / "pdw.sqlite3")

# 1. Settings round-trip; RF Studio missing disables streaming and UXG binary.
store = AppSettingsStore(db)
panel = PdwStreamPanel()
panel.load_settings(store.get_pdw_stream_settings())
panel.set_rf_studio(False, "no RF Studio at X")
assert not panel._mode_stream.isEnabled() and panel._mode_stream.toolTip() == "no RF Studio at X"
assert not panel._format.model().item(FORMATS.index("uxg")).isEnabled()
assert panel.settings()["mode"] == "record"
panel._host_edit.setText("192.168.1.50")
panel._lead.setValue(450)
panel._record.setChecked(True)
store.set_pdw_stream_settings(panel.settings())
again = PdwStreamPanel()
again.load_settings(store.get_pdw_stream_settings())
assert again.settings()["host"] == "192.168.1.50" and again.settings()["lead_ms"] == 450 and again.settings()["record"]
panel.set_rf_studio(True, "")
assert panel._mode_stream.isEnabled() and panel._format.model().item(FORMATS.index("uxg")).isEnabled()

# 2. MainWindow: sources from line of sight, Record only into a CSV.
main = mw.MainWindow(db_path=db)
# No folder saved yet: RF Studio is suggested but not imported until confirmed.
assert main._rf_studio is None and "Confirm" in main._pdw_stream_panel._rf_studio_label.text()
main._scenario_info = ScenarioInfo(name="pdw", folder=tmp.name)
rf = {"transmit_power_dbm": 80.0, "antenna_gain_dbi": 30.0, "frequency_mhz": 9400.0, "pulse_width_us": 1.0,
      "pri_us": 1000.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 3.0, "system_losses_db": 2.0}
seen = MapMarker(MarkerKind.EMITTER_STATIC, "Site", 12.9, 77.6, id=41)
hidden = MapMarker(MarkerKind.EMITTER_STATIC, "Hidden", 12.8, 77.6, id=42)
main._emitter_markers = [seen, hidden]
for marker in (seen, hidden):
    main._attachments_by_owner[marker.id] = [Attachment(AttachmentType.RADAR, "Radar", radar=RadarSettings(
        "Fire-control radar", rf=rf), id=marker.id * 10, owner_marker_id=marker.id)]
states = {41: EndState(12.9, 77.6, 900.0, None, False), 42: EndState(12.8, 77.6, 900.0, None, False)}
sut = EndState(13.2, 77.6, 3000.0, 0.0, True)
placed = [(seen, states[41]), (hidden, states[42])]
sources = main._build_pdw_sources(placed, states, sut, lambda a, b: a == 41, None, 0.0)
assert [s.label for s in sources] == ["Site / Radar"], [s.label for s in sources]

csv_path = Path(tmp.name) / "record.csv"
settings = {**store.get_pdw_stream_settings(), "mode": "record", "record": True, "format": "csv",
            "path": str(csv_path), "sensitivity_dbm": -120.0}
main._on_pdw_start_requested(settings)
assert main._pdw_session is not None and main._pdw_session.stream is None
main._pdw_sources = sources
clock = main._sim_elapsed_clock
start = clock.now()
for _ in range(4):
    main._pdw_session.tick(main._pdw_sources, clock.now())
    time.sleep(0.05)
main.reset_to_start()                      # Reset to Start stops the run
assert main._pdw_session is None
rows = list(csv.reader(csv_path.open(encoding="utf-8")))[1:]
assert rows and all(r[4] == "Site / Radar" for r in rows), len(rows)
assert abs(float(rows[1][0]) - float(rows[0][0]) - 1000.0) < 1e-6, "one PRI apart"

# 2b. Export PDW dump...: the chosen session's pulses, every radar, into the chosen file.
class FakeDialog:
    def __init__(self, sessions, uxg_reason, parent):
        assert uxg_reason, "UXG binary is disabled without RF Studio"
    def exec(self):
        return mw.QDialog.Accepted
    def selected_session_id(self):
        return 7
    def selected_save_path(self):
        return str(Path(tmp.name) / "session.csv")
    def selected_format(self):
        return "csv"
    def deleteLater(self):
        pass


mw.ExportPdwDialog = FakeDialog
mw.database.fetch_session_samples = lambda _conn, sid: [
    {"wall_time": 50.0 + k, "latitude_deg": 13.2, "longitude_deg": 77.6, "altitude_ft": 3000.0, "heading_deg": 0.0}
    for k in range(2)]
mw.database.fetch_session_emitter_samples = lambda _conn, sid: [
    {"wall_time": 50.0 + k, "marker_id": 41, "kind": "emitter_static", "lat": 12.9, "lon": 77.6,
     "altitude_ft": 900.0, "heading_deg": 0.0, "pitch_deg": None, "bank_deg": None} for k in range(2)]
main._get_elevation_grid = lambda: object()
mw.check_access_straight_line = lambda *args: type("Reading", (), {"visible": True})()
main._settings_store.set_pdw_stream_settings({**store.get_pdw_stream_settings(), "sensitivity_dbm": -200.0})
main._on_pdw_export_requested()
rows = list(csv.reader((Path(tmp.name) / "session.csv").open(encoding="utf-8")))[1:]
assert len(rows) == 2000 and {r[4] for r in rows} == {"Site / Radar"}, (len(rows), main.statusBar().currentMessage())
assert "2,000 pulses" in main.statusBar().currentMessage(), main.statusBar().currentMessage()

# 3. Start refused over the UXG's rate, naming the busiest radar.
main._rf_studio = type("Rf", (), {"pdw": type("P", (), {"LAN_PDW_RATE": 1500.0})})()
main._on_pdw_start_requested({**settings, "mode": "stream", "host": "127.0.0.1"})
assert main._pdw_session is None and "Refused" in main._pdw_stream_panel._status.text()
assert "Site / Radar" in main._pdw_stream_panel._status.text()
main._on_pdw_start_requested(settings)     # recording has the same ceiling
assert main._pdw_session is None and "Refused" in main._pdw_stream_panel._status.text()

# 4. Streaming to the fake UXG locks the speed; Stop unlocks; closing the scenario stops.
rf_studio = mw.load_rf_studio(FOLDER)
if isinstance(rf_studio, str):
    print(f"PDW_DOCK_OK (streaming part skipped: {rf_studio})")
    sys.exit(0)
from uxgapp.fakeinst import FakeInstrument  # noqa: E402
from uxgapp.profiles import Registry  # noqa: E402

main._rf_studio = rf_studio
inst = FakeInstrument(Registry().fresh("keysight_n5193a"), port=0, stream_port=0)
toolbar = main._animation_toolbar
toolbar.set_live_enabled(True)
main._on_pdw_start_requested({**settings, "mode": "stream", "record": False, "host": inst.host,
                              "scpi_port": inst.port, "stream_port": inst.stream_port})
assert main._pdw_session is not None and main._pdw_session.stream is not None, main._pdw_stream_panel._status.text()
assert not toolbar._faster_action.isEnabled() and "real time" in toolbar._faster_action.toolTip()
main._pdw_sources = sources
main._pdw_session.tick(sources, clock.now())
deadline = time.perf_counter() + 3
while inst.stream_pdws() == 0 and time.perf_counter() < deadline:
    time.sleep(0.02)
assert inst.stream_pdws() > 0
main.stop_pdw_stream()
assert toolbar._faster_action.isEnabled() and main._pdw_session is None
main._on_pdw_start_requested({**settings, "mode": "stream", "record": False, "host": inst.host,
                              "scpi_port": inst.port, "stream_port": inst.stream_port})
assert main._pdw_session is not None
main._return_to_welcome()                  # closing the scenario stops it
assert main._pdw_session is None and toolbar._faster_action.isEnabled()
inst.close()

print("PDW_DOCK_OK")
