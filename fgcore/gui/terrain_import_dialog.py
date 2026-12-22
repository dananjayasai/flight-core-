"""The Import Terrain dialog (E2 spec 5.2 to 5.4): one table row per picked file, the import's name, height
unit and height offset, the coordinate-system field (only when a file needs one), the height-reference
warning, and (for a text file whose columns could not be guessed) three column pickers over a preview.

TerrainImportDialog(entries, reference, parent, user_folder) takes the converter's inspect entries (a text
file's entry carries its TextTable under "text"), the (median, suggested offset) pair of
terrain_import.reference_check or None, and the terrain_user folder the import is built in. Import runs
terrain_import.finish_import on a QThread, so the window stays responsive; Cancel while it runs only raises
the cancel flag and the worker stops the converter. On success the dialog closes with accept() and
result_entry() is the import entry for TerrainEditController.add_import. The caller owns the controller: the
dialog never touches it."""

import threading
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from fgcore.los import terrain_import, terrain_text

_HEADINGS = ["File", "Format", "Area", "Spacing", "Heights"]


class _ImportWorker(QThread):
    """Runs one import off the GUI thread. Signals: progress(fraction, text); done(entry); failed(message);
    cancelled(). cancel() raises the flag finish_import and run_job poll."""

    progress = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, job, parent=None):
        """job: a function(progress, cancelled) returning the import entry (it may raise)."""
        super().__init__(parent)
        self._job = job
        self._flag = threading.Event()

    def cancel(self) -> None:
        """Asks the running import to stop at its next check."""
        self._flag.set()

    def run(self) -> None:
        """Runs the job, turning its outcome into one of the three signals."""
        try:
            entry = self._job(lambda f, t: self.progress.emit(f, t), self._flag.is_set)
        except terrain_import.ImportCancelled:
            self.cancelled.emit()
        except Exception as exc:  # shown to the user in the dialog, never lost
            self.failed.emit(str(exc) or exc.__class__.__name__)
        else:
            self.done.emit(entry)


class TerrainImportDialog(QDialog):
    """See the module docstring."""

    def __init__(self, entries: list[dict], reference, parent=None, user_folder=None):
        super().__init__(parent)
        self.setWindowTitle("Import Terrain")
        self.resize(720, 520)
        self._entries = entries
        self._user_folder = Path(user_folder) if user_folder is not None else None
        self._result: dict | None = None
        self._worker: _ImportWorker | None = None
        self._texts = [e for e in entries if e.get("text") is not None]
        self.setModal(True)
        layout = QVBoxLayout(self)

        # One row per file.
        self.table = QTableWidget(len(entries), len(_HEADINGS))
        self.table.setHorizontalHeaderLabels(_HEADINGS)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        for row, entry in enumerate(entries):
            self._fill_row(row, entry)
        self.table.resizeColumnsToContents()
        layout.addWidget(self.table, 1)

        # Name, unit, offset, coordinate system.
        form = QFormLayout()
        self.name_edit = QLineEdit(Path(entries[0]["file"]).stem if entries else "Imported terrain")
        form.addRow("Name", self.name_edit)
        self.unit_combo = QComboBox()
        self.unit_combo.addItem("Metres", "m")
        self.unit_combo.addItem("Feet", "ft")
        if entries and entries[0].get("unit") == "ft":
            self.unit_combo.setCurrentIndex(1)
        form.addRow("Height unit", self.unit_combo)
        self.offset_spin = QDoubleSpinBox()
        self.offset_spin.setRange(-10000.0, 10000.0)
        self.offset_spin.setDecimals(1)
        self.offset_spin.setSingleStep(0.1)
        self.offset_spin.setSuffix(" m")
        self.offset_spin.setToolTip("Added to every height after the unit is applied (negative lowers the terrain).")
        form.addRow("Height offset", self.offset_spin)
        self.srs_edit = QLineEdit()
        self.srs_edit.setPlaceholderText("EPSG:32643, or a UTM zone like 43N")
        self.srs_label = QLabel("Coordinate system")
        form.addRow(self.srs_label, self.srs_edit)
        layout.addLayout(form)

        # Column pickers for a text file whose columns were not found by name.
        self.picker_box = QWidget()
        picker = QVBoxLayout(self.picker_box)
        picker.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.column_combos: dict[str, QComboBox] = {}
        for key, label in (("lat", "Latitude / northing"), ("lon", "Longitude / easting"), ("height", "Height")):
            combo = QComboBox()
            combo.currentIndexChanged.connect(self._update_fields)
            self.column_combos[key] = combo
            row.addWidget(QLabel(label))
            row.addWidget(combo)
        picker.addLayout(row)
        self.preview = QTableWidget()
        self.preview.setEditTriggers(QTableWidget.NoEditTriggers)
        self.preview.setMaximumHeight(130)
        picker.addWidget(self.preview)
        layout.addWidget(self.picker_box)
        self._fill_pickers()

        # Reference warnings.
        self.reference_label = QLabel()
        self.reference_label.setWordWrap(True)
        self.use_offset_button = QPushButton()
        self.reference_row = QWidget()
        ref_layout = QHBoxLayout(self.reference_row)
        ref_layout.setContentsMargins(0, 0, 0, 0)
        ref_layout.addWidget(self.reference_label, 1)
        ref_layout.addWidget(self.use_offset_button)
        layout.addWidget(self.reference_row)
        self.ellipsoid_label = QLabel(
            "This file says its heights are measured from the ellipsoid, not from mean sea level. "
            "Check the height offset before importing.")
        self.ellipsoid_label.setWordWrap(True)
        self.ellipsoid_label.setStyleSheet("color: #b36b00;")
        layout.addWidget(self.ellipsoid_label)
        self._setup_reference(reference)
        self.ellipsoid_label.setVisible(any(e.get("vertical") == "ellipsoid" for e in entries))

        # Buttons, progress, status.
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.import_button = QPushButton("Import")
        self.import_button.setDefault(True)
        self.cancel_button = QPushButton("Cancel")
        buttons.addWidget(self.import_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.import_button.clicked.connect(self._start_import)
        self.cancel_button.clicked.connect(self.reject)
        self.srs_edit.textChanged.connect(self._update_fields)
        self._update_fields()

    # --- table and fields ---------------------------------------------------------------------------

    def _fill_row(self, row: int, entry: dict) -> None:
        """One table row: name, format, area, spacing and height range; the refusal in red when refused."""
        name = Path(entry["file"]).name
        cells = [name, entry.get("format", ""), "", "", ""]
        if entry.get("text") is not None:
            cells[1] = "Text points"
        if all(k in entry for k in ("west", "east", "south", "north")):
            cells[2] = (f"{entry['south']:.2f}–{entry['north']:.2f}° N, "
                        f"{entry['west']:.2f}–{entry['east']:.2f}° E")
        if "step_x" in entry:
            cells[3] = f"{max(entry['step_x'], entry['step_y']) * 111_320.0:.0f} m"
        if "min" in entry:
            cells[4] = f"{entry['min']:.0f} to {entry['max']:.0f} {entry.get('unit') or 'm'}"
        if entry.get("refused"):
            cells[2] = entry["refused"]
        for col, text in enumerate(cells):
            item = QTableWidgetItem(text)
            if entry.get("refused"):
                item.setForeground(Qt.red)
            self.table.setItem(row, col, item)

    def _fill_pickers(self) -> None:
        """Fills the column pickers and the preview from the first text file; hidden unless the file's columns
        could not all be guessed from its header."""
        needs = bool(self._texts) and not self._texts[0]["text"].guess
        self.picker_box.setVisible(needs)
        if not self._texts:
            return
        table: terrain_text.TextTable = self._texts[0]["text"]
        width = max([len(r) for r in table.rows] + [len(table.header or [])])
        names = table.header or [f"Column {i + 1}" for i in range(width)]
        names = names + [f"Column {i + 1}" for i in range(len(names), width)]
        defaults = table.guess or {"lat": min(1, width - 1), "lon": 0, "height": min(2, width - 1)}
        for key, combo in self.column_combos.items():
            combo.blockSignals(True)
            for i, n in enumerate(names):
                combo.addItem(n, i)
            combo.setCurrentIndex(defaults[key])
            combo.blockSignals(False)
        self.preview.setColumnCount(width)
        self.preview.setHorizontalHeaderLabels(names)
        self.preview.setRowCount(len(table.rows))
        for r, fields in enumerate(table.rows):
            for c, text in enumerate(fields):
                self.preview.setItem(r, c, QTableWidgetItem(text))

    def _setup_reference(self, reference) -> None:
        """Remembers `reference` (a (median, suggested) pair, a bare suggested offset, or a function of the unit
        "m"/"ft" returning either) and shows the warning for the current unit. The button only fills the offset
        field when clicked."""
        self._reference = reference
        self._suggested = None
        self.use_offset_button.clicked.connect(
            lambda: self._suggested is not None and self.offset_spin.setValue(self._suggested))
        self.unit_combo.currentIndexChanged.connect(self._refresh_reference)
        for combo in self.column_combos.values():  # a text file's picked columns decide its sample points
            combo.currentIndexChanged.connect(self._refresh_reference)
        self._refresh_reference()

    def _refresh_reference(self, *_args) -> None:
        """Recomputes the height-reference warning and its button for the chosen height unit (a function
        reference is asked again, so flipping metres/feet changes the suggested offset). A lat/lon text file
        first gets "samples": up to 2,000 points from its top with the picked columns
        (terrain_text.sample_points), so reference_for compares them with the loaded terrain as it does a
        raster's samples.
        ponytail: easting/northing text gets no samples (no warning); project them with the typed
        coordinate system if survey files in UTM turn out to need the check."""
        for text_entry in self._texts:
            columns = {k: c.currentData() for k, c in self.column_combos.items()}
            if self._text_projected() or None in columns.values():
                text_entry["samples"] = []
            else:
                try:
                    text_entry["samples"] = terrain_text.sample_points(text_entry["file"], text_entry["text"], columns)
                except OSError:
                    text_entry["samples"] = []
        reference = self._reference(self.unit_combo.currentData()) if callable(self._reference) else self._reference
        median, suggested = (reference if isinstance(reference, (tuple, list)) else (None, reference))
        self._suggested = suggested
        self.reference_row.setVisible(suggested is not None)
        if suggested is None:
            return
        shown = median if median is not None else -suggested
        self.reference_label.setText(
            f"These heights sit a median of {shown:+.1f} m from the terrain already loaded where they overlap. "
            "That often means they are measured from the ellipsoid, not from mean sea level.")
        self.reference_label.setStyleSheet("color: #b36b00;")
        self.use_offset_button.setText(f"Use {suggested:+.1f} m offset")

    def _text_projected(self) -> bool:
        """True when the text file's chosen columns are easting/northing: its header said so, or a preview
        value of the picked columns cannot be a latitude or longitude."""
        if not self._texts:
            return False
        table = self._texts[0]["text"]
        if table.projected:
            return True
        try:
            lat_col, lon_col = (self.column_combos[k].currentData() for k in ("lat", "lon"))
            return any(abs(float(r[lat_col])) > 90 or abs(float(r[lon_col])) > 180 for r in table.rows)
        except (ValueError, IndexError, TypeError):
            return False

    def needs_srs(self) -> bool:
        """True when the coordinate-system field is needed: a file has no coordinate system of its own and its
        numbers do not fit latitude/longitude (one that fits is read as WGS84), or a text file's coordinates
        do not fit latitude/longitude."""
        return (any(e.get("refused") == "no coordinate system" and not e.get("looks_geographic")
                    for e in self._entries) or self._text_projected())

    def _usable(self) -> list[dict]:
        """The entries that can be imported: not refused, or refused only for lack of a coordinate system
        while its numbers fit lat/lon or one is typed in."""
        has_srs = bool(self.srs_edit.text().strip())
        return [e for e in self._entries
                if not e.get("refused")
                or (e["refused"] == "no coordinate system" and (e.get("looks_geographic") or has_srs))]

    def _update_fields(self, *_args) -> None:
        """Shows the coordinate-system field only when needed and enables Import when something is usable
        (and a needed coordinate system is typed)."""
        need = self.needs_srs()
        self.srs_edit.setVisible(need)
        self.srs_label.setVisible(need)
        ok = bool(self._usable()) and not (need and not self.srs_edit.text().strip())
        self.import_button.setEnabled(ok and self._worker is None)

    # --- the import ---------------------------------------------------------------------------------

    def result_entry(self) -> dict | None:
        """The import entry after a successful Import, else None."""
        return self._result

    def _start_import(self) -> None:
        """Starts the worker: reads text points when the file is text, then runs finish_import."""
        if self._user_folder is None:
            self.status.setText("No terrain folder to import into.")
            return
        try:
            srs = terrain_import.normalize_srs(self.srs_edit.text()) if self.needs_srs() else None
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        name, unit, offset = self.name_edit.text().strip() or "Imported terrain", self.unit_combo.currentData(), \
            self.offset_spin.value()
        usable = self._usable()
        text_entry = self._texts[0] if self._texts else None
        columns = {k: c.currentData() for k, c in self.column_combos.items()} if text_entry else None
        folder = self._user_folder

        def job(progress, cancelled):
            """Reads the text points (if any) and builds the import; runs on the worker thread."""
            points = None
            if text_entry is not None:
                points = terrain_text.read_points(text_entry["file"], text_entry["text"], columns)
                usable_files = [text_entry]
            else:
                usable_files = usable
            return terrain_import.finish_import(folder, name, usable_files, unit, offset, srs, points,
                                                progress, cancelled)

        self._worker = _ImportWorker(job, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.done.connect(self._on_done)
        self._worker.failed.connect(self._on_failed)
        self._worker.cancelled.connect(self._on_cancelled)
        self.import_button.setEnabled(False)
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.status.setStyleSheet("")
        self.status.setText("Importing...")
        self._worker.start()

    def _on_progress(self, fraction: float, text: str) -> None:
        """Moves the progress bar and shows the converter's step."""
        self.progress.setValue(int(fraction * 1000))
        self.status.setText(f"Importing: {text}")

    def _end_worker(self) -> None:
        """Waits for the finished worker thread and lets the user try again."""
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.wait(5000)
        self.progress.setVisible(False)
        self._update_fields()

    def _on_done(self, entry: dict) -> None:
        """Import finished: keep the entry and close with accept()."""
        self._result = entry
        self._end_worker()
        self.accept()

    def _on_failed(self, message: str) -> None:
        """Import failed: show why, in red, and stay open."""
        self._end_worker()
        self.status.setStyleSheet("color: #c00000;")
        self.status.setText(f"Import failed: {message}")

    def _on_cancelled(self) -> None:
        """The cancel reached the worker: nothing was imported."""
        self._end_worker()
        self.status.setText("Import cancelled.")

    def reject(self) -> None:
        """Cancel / Esc: while an import runs, only asks it to stop (the dialog stays until it has);
        otherwise closes."""
        if self._worker is not None:
            self._worker.cancel()
            self.status.setText("Cancelling...")
            return
        super().reject()
