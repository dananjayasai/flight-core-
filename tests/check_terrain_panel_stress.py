"""Stress check for the Terrain Editor panel: ticks and unticks an edit's check box, selects rows and renames it, many times
in a row, with faulthandler on. The panel rebuilds its tree when the controller's lists change; doing that
while Qt is still inside the item's own setCheckState/itemChanged call used to free the item under Qt (an
intermittent native crash). Prints TERRAIN_PANEL_STRESS_OK."""

import faulthandler
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
faulthandler.enable()

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTreeWidget

from fgcore.gui.terrain_edit_controller import TerrainEditController
from fgcore.gui.widgets.terrain_editor_panel import TerrainEditorPanel

APP = QApplication.instance() or QApplication([])
ITERATIONS = int(os.environ.get("STRESS_ITERATIONS", "200"))


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        c = TerrainEditController(Path(name) / "user")
        panel = TerrainEditorPanel(c, lambda: None)
        panel.show()
        for i in range(3):
            c.add_edit({"id": f"h{i}", "name": f"Hill {i}", "enabled": True, "kind": "hill", "lat": 13.3 + i * 0.01,
                        "lon": 77.6, "height_m": 20.0, "top_width_m": 30.0, "slope_deg": 25.0})
        c.add_import({"id": "imp1", "name": "Import 1", "enabled": True, "files": ["none.flt"], "sources": ["none.flt"], "unit": "m", "offset_m": 0.0})  # files missing: fine
        tree = panel.findChild(QTreeWidget)
        for i in range(ITERATIONS):
            group = tree.topLevelItem(2)  # "This scenario"
            item = group.child(i % group.childCount())
            item.setCheckState(0, Qt.Unchecked if item.checkState(0) == Qt.Checked else Qt.Checked)
            APP.processEvents()  # the deferred enable/disable runs here and rebuilds the tree
            group = tree.topLevelItem(2)
            item = group.child((i + 1) % group.childCount())
            tree.setCurrentItem(item)  # a selection change rebuilds the tree too
            APP.processEvents()
            # Real synthesised clicks (Qt events in the offscreen app) on an edit row, then on the import row.
            for group_index in (2, 0, 2):
                group = tree.topLevelItem(group_index)
                item = group.child(i % group.childCount())
                QTest.mouseClick(tree.viewport(), Qt.LeftButton, Qt.NoModifier, tree.visualItemRect(item).center())
                if i % 2:
                    APP.processEvents()  # sometimes two clicks queue before the deferred selection runs
            APP.processEvents()
            imp = tree.topLevelItem(0).child(0)
            imp.setCheckState(0, Qt.Unchecked if imp.checkState(0) == Qt.Checked else Qt.Checked)
            APP.processEvents()
            # A click followed at once by a delete: the queued change must skip the missing edit quietly.
            if i % 50 == 49:
                last = tree.topLevelItem(2).child(0)
                last.setCheckState(0, Qt.Unchecked if last.checkState(0) == Qt.Checked else Qt.Checked)
                c.delete_edit(last.data(0, Qt.UserRole))
                APP.processEvents()
                c.add_edit({"id": f"n{i}", "name": f"New {i}", "enabled": True, "kind": "hill", "lat": 13.4,
                            "lon": 77.6, "height_m": 20.0, "top_width_m": 30.0, "slope_deg": 25.0})
                APP.processEvents()
            group = tree.topLevelItem(2)
            item = group.child(i % group.childCount())
            ident = item.data(0, Qt.UserRole)
            c.rename(ident, f"Renamed {i}")  # a rename rebuilds the tree too
            APP.processEvents()
        c.shutdown()
    print("TERRAIN_PANEL_STRESS_OK")


if __name__ == "__main__":
    main()
