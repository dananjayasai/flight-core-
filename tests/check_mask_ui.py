"""Checks the E3 table and map additions: reason_text formats a terrain reason with the ridge's
distance and height and leaves other reasons alone; write_table writes .csv and .xlsx with the same
cells; the Emitters panel has a Reason column and an Export Results button; MapView keeps ridge markers
and its toggle; the settings store remembers the toggle. Prints MASK_UI_OK."""

import csv
import sys
import os
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from openpyxl import load_workbook
from PySide6.QtWidgets import QApplication

from fgcore.gui.widgets import emitters_panel as ep
from fgcore.gui.widgets.map_view import MapView
from fgcore.gui.widgets.table_export import write_table
from fgcore.los.attachment_detection import REASON_PD, REASON_TERRAIN
from fgcore.settings_store import AppSettingsStore


def check_body_mask_page():
    """BodyMaskPage: presets per kind, mount edits, no-model disables Generate, CSV import and its error."""
    from fgcore.gui.widgets.body_mask_page import BodyMaskPage
    from fgcore.los import body_mask as bm
    page = BodyMaskPage("aircraft", lambda: None)
    assert [page.preset_combo.itemData(i) for i in range(page.preset_combo.count())] == bm.presets_for_kind("aircraft")
    changes = []
    page.changed.connect(lambda: changes.append(1))
    page.preset_combo.setCurrentIndex(page.preset_combo.findData("top"))
    assert changes and page.mask().source == "preset:top" and bm.body_blocked(page.mask(), 0.0, -30.0)
    page.preset_combo.setCurrentIndex(page.preset_combo.findData("none"))
    assert page.mask() is None
    # With no mask, a mount edit makes none; the value waits and goes into the next mask made.
    changes.clear()
    page.mount_z.setValue(1.5)
    assert page.mask() is None and not changes, "a mount edit created a mask"
    page.preset_combo.setCurrentIndex(page.preset_combo.findData("top"))
    assert page.mask().mount_m == (0.0, 0.0, 1.5) and changes, page.mask().mount_m
    page.set_mask(None)
    page.mount_x.setValue(2.0)
    page.import_text("0,10,0,10\n", "file:m.csv")
    assert page.mask().mount_m == (2.0, 0.0, 0.0), page.mask().mount_m
    # Painting with no mask: a right press does nothing; a left press starts a custom mask with the
    # mount boxes' values, and a drag goes on painting it. set_mask(None) is what Cancel calls.
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    page.set_mask(None)
    page.mount_y.setValue(-1.25)
    page.picture.resize(720, 362)  # 2 pixels a degree
    changes.clear()
    ahead, right_side = QPoint(20, 181), QPoint(180, 181)  # az 10 el 0 and az 90 el 0
    QTest.mousePress(page.picture, Qt.RightButton, Qt.NoModifier, ahead)
    QTest.mouseMove(page.picture, right_side)
    QTest.mouseRelease(page.picture, Qt.RightButton, Qt.NoModifier, right_side)
    assert page.mask() is None and not changes, "a right press made a mask"
    QTest.mousePress(page.picture, Qt.LeftButton, Qt.NoModifier, ahead)
    mask = page.mask()
    assert mask is not None and changes, "a left press on an empty picture painted nothing"
    assert mask.source == "custom" and mask.mount_m == (0.0, -1.25, 0.0), (mask.source, mask.mount_m)
    assert bm.body_blocked(mask, 10.0, 0.0) and not bm.body_blocked(mask, 90.0, 0.0)
    assert page.source_label.text() == "Source: custom" and page.preset_combo.currentIndex() == -1
    QTest.mouseMove(page.picture, right_side)
    QTest.mouseRelease(page.picture, Qt.LeftButton, Qt.NoModifier, right_side)
    assert bm.body_blocked(page.mask(), 90.0, 0.0), "the drag did not go on painting"
    page.set_mask(None)
    assert page.mask() is None and page.source_label.text() == "No body mask."

    page.set_mask(bm.preset_mask("nose"))
    page.mount_x.setValue(4.0)
    assert page.mask().mount_m[0] == 4.0
    assert not page.generate_button.isEnabled()  # get_model returned None: nothing to generate from
    page.import_text("0,10,0,10\n", "file:t.csv")
    assert page.mask().source == "file:t.csv" and bm.body_blocked(page.mask(), 5.0, 5.0)
    assert "line 1" in page.import_text("bad\n", "file:bad.csv")  # returns the error text, mask unchanged
    assert page.mask().source == "file:t.csv"

    # A missing import file shows its error on the page and raises nothing.
    from unittest import mock
    with mock.patch("fgcore.gui.widgets.body_mask_page.QFileDialog.getOpenFileName", return_value=("Z:/no/such.csv", "")):
        page.import_button.click()
    assert page.error_label.text().startswith("Could not read"), page.error_label.text()
    page.set_mask(page.mask())
    assert page.error_label.text() == "", "set_mask clears the error text"

    # A Generate result arriving after set_mask (Cancel) is dropped.
    import time
    from PySide6.QtWidgets import QApplication
    import numpy as np
    triangle = np.array([[[5, -5, -5], [5, 5, -5], [5, 0, 5]]], dtype=float)
    with mock.patch.object(bm, "model_triangles_body", lambda model: (time.sleep(0.2), triangle)[1]):
        gen = BodyMaskPage("aircraft", lambda: {"path": "x"})
        gen.set_mask(None)
        seen = []
        gen.changed.connect(lambda: seen.append(1))
        gen.generate_button.click()
        gen.set_mask(None)  # Cancel while the worker runs
        end = time.monotonic() + 20
        while gen._job is not None and time.monotonic() < end:
            QApplication.processEvents()
            time.sleep(0.02)
        assert gen._job is None and gen.mask() is None and not seen and gen.generate_button.isEnabled()


def check_viewshed_field():
    """The marker viewshed column round-trips through MarkerStore and scenario validation."""
    from fgcore.mapping.marker_store import MarkerStore
    from fgcore.mapping.models import MapMarker, MarkerKind
    from fgcore.mapping import scenario as sc
    with tempfile.TemporaryDirectory() as tmp:
        store = MarkerStore(Path(tmp) / "m.sqlite3")
        m = store.add(MapMarker(MarkerKind.EMITTER_STATIC, "R", 12.0, 77.0))
        assert m.viewshed is None
        store.update_fields(m.id, viewshed={"on": True, "mode": "agl", "height_m": 150.0})
        reopened = MarkerStore(Path(tmp) / "m.sqlite3")
        again = [x for x in reopened.load_all() if x.id == m.id][0]
        store.close()
        reopened.close()  # Windows cannot delete the temp folder while a connection is open
        assert again.viewshed == {"on": True, "mode": "agl", "height_m": 150.0}

        emitter = {"kind": "emitter_static", "name": "R", "lat": 12.0, "lon": 77.0, "attachments": [],
                   "viewshed": {"on": True, "mode": "msl", "height_m": 900.0}}
        data = sc.build_scenario_dict("t", [emitter], None, None)
        path = str(Path(tmp) / "s.json")
        sc.save_scenario_file(path, data)
        loaded = sc.load_scenario_file(path)
        assert sc.validate_scenario_dict(loaded) == [], sc.validate_scenario_dict(loaded)
        assert loaded["emitters"][0]["viewshed"] == emitter["viewshed"]
        for bad in ({"on": 1, "mode": "msl", "height_m": 5}, {"on": True, "mode": "x", "height_m": 5},
                    {"on": True, "mode": "agl", "height_m": 40000}, {"on": True, "mode": "agl", "height_m": float("nan")}):
            emitter["viewshed"] = bad
            errors = sc.validate_scenario_dict(sc.build_scenario_dict("t", [emitter], None, None))
            assert any("viewshed" in e for e in errors), (bad, errors)


def check_azel_page_status_and_form():
    """AzElMaskPage shows the builder status, the building message, and the viewshed form."""
    from fgcore.gui.widgets.object_property_pages import ViewshedForm
    from fgcore.gui.widgets.terrain_widgets import AzElMaskPage
    status = ["building"]
    form = ViewshedForm()
    page = AzElMaskPage(lambda: None, lambda: status[0], form)
    page.refresh()
    assert page.status.text() == "Mask: building" and form.parent() is page
    form.load({"on": True, "mode": "sut", "height_m": 500.0})
    assert not form.height_spin.isEnabled() and form.settings()["on"] is True
    form.mode_combo.setCurrentIndex(form.mode_combo.findData("agl"))
    assert form.height_spin.isEnabled() and form.settings() == {"on": True, "mode": "agl", "height_m": 500.0}


def main():
    app = QApplication.instance() or QApplication([])
    text = ep.reason_text(REASON_TERRAIN, (12.1, 77.0, 812.4), 12.0, 77.0)
    assert text.startswith(REASON_TERRAIN) and "ridge 11.1 km" in text and "812 m" in text, text
    assert ep.reason_text(REASON_PD, None, 12.0, 77.0) == REASON_PD
    assert ep.reason_text(REASON_TERRAIN, None, 12.0, 77.0) == REASON_TERRAIN
    assert "Reason" in ep._TABLE_COLUMNS

    with tempfile.TemporaryDirectory() as tmp:
        headers, rows = ["A", "B"], [["1", "x"], ["  2", ""]]
        write_table(Path(tmp) / "t.csv", headers, rows)
        with open(Path(tmp) / "t.csv", newline="", encoding="utf-8") as f:
            assert list(csv.reader(f)) == [headers] + rows
        write_table(Path(tmp) / "t.xlsx", headers, rows)
        ws = load_workbook(Path(tmp) / "t.xlsx").active
        assert [[c.value or "" for c in r] for r in ws.iter_rows()] == [headers] + rows

        store = AppSettingsStore(Path(tmp) / "s.sqlite3")
        assert store.get_show_ridges() is True
        store.set_show_ridges(False)
        assert AppSettingsStore(Path(tmp) / "s.sqlite3").get_show_ridges() is False

    # Formula injection: risky text gets a leading apostrophe, plain numbers and numeric text do not.
    with tempfile.TemporaryDirectory() as tmp:
        cells = ["=1+1", "@x", "-cmd", "-12.5", -3.0, "plain"]
        want = ["'=1+1", "'@x", "'-cmd", "-12.5", "-3.0", "plain"]
        write_table(Path(tmp) / "i.csv", ["h"], [cells])
        with open(Path(tmp) / "i.csv", newline="", encoding="utf-8") as f:
            assert list(csv.reader(f))[1] == want
        write_table(Path(tmp) / "i.xlsx", ["h"], [cells])
        got = [c.value for c in list(load_workbook(Path(tmp) / "i.xlsx").active.iter_rows())[1]]
        assert got == want[:4] + [-3.0, "plain"], got
        assert all(c.data_type == "s" for c in list(load_workbook(Path(tmp) / "i.xlsx").active.iter_rows())[1][:3])

    # Comm row Reason comes from the link result, for Marginal as well as Down.
    from types import SimpleNamespace
    from PySide6.QtWidgets import QTreeWidgetItem
    from fgcore.attachments.model import Attachment, AttachmentType
    att = Attachment(id=5, type=AttachmentType.RECEIVER, name="rx", receiver=SimpleNamespace(role="comm"))
    result = SimpleNamespace(status="Marginal", reason="low margin", ebno_db=None)
    tick = SimpleNamespace(results={5: result}, transmitters={}, esm={})
    child = QTreeWidgetItem()
    ep.EmittersPanel._fill_comm_item(child, att, tick)
    assert child.text(ep._COL_REASON) == "low margin", child.text(ep._COL_REASON)

    panel = ep.EmittersPanel()
    assert any(b.text() == "Export Results..." for b in panel.findChildren(type(panel._export_chain_log_btn)))
    view = MapView()
    view.set_ridge_markers([(12.1, 77.0)])
    assert view._ridge_markers == [(12.1, 77.0)]
    view.set_show_ridges(False)
    assert view._show_ridges is False
    check_body_mask_page()
    check_viewshed_field()
    check_azel_page_status_and_form()
    print("MASK_UI_OK")


if __name__ == "__main__":
    main()
