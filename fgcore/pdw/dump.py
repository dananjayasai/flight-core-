"""The PDW dump writer (PDW live stream spec 2.3): records pulses as they
come, as CSV, Excel or a UXG binary PDW file. Every format's TOA is the
pulse's time since T0 (the stream's start), so a dump loaded on the UXG
replays the run. A disk error stops the dump (its error is kept) without
raising, so a live stream carries on. Qt-free.
"""
from __future__ import annotations

import csv

from fgcore.gui.widgets.table_export import _safe
from fgcore.pdw.pulses import PS_PER_S

FORMATS = ("uxg", "csv", "xlsx")
FORMAT_LABELS = {"uxg": "UXG binary (.pdw)", "csv": "CSV", "xlsx": "Excel"}
FORMAT_SUFFIXES = {"uxg": ".pdw", "csv": ".csv", "xlsx": ".xlsx"}
# The CSV/Excel columns; the first four are the names RF Studio's importer
# recognises without asking, Emitter says which radar sent the pulse.
COLUMNS = ["TOA (us)", "Frequency (MHz)", "PW (us)", "Amp (dBm)", "Emitter"]
# Excel's last row is 1,048,576; one is the header.
EXCEL_MAX_ROWS = 1_048_575


def pdws_for_file(rf, pulses, t0_ps: int) -> list:
    """RF Studio PDWs for a UXG file: start = toa - T0, power relative to
    the strongest pulse (0 dB = the strongest, as RF Studio's importer sets
    it), the first marked op 1 and an end marker after the last
    (uxgapp.pdw.mark_first_last)."""
    if not pulses:
        return []
    ref_dbm = max(pulse.power_dbm for pulse in pulses)
    pdws = [rf.pdw.PDW(freq=pulse.frequency_mhz * 1e6, start=(pulse.toa_ps - t0_ps) / PS_PER_S,
                       width=pulse.width_us * 1e-6, power_db=pulse.power_dbm - ref_dbm) for pulse in pulses]
    return rf.pdw.mark_first_last(pdws)


class PdwDump:
    """One dump file. fmt: "csv", "xlsx" or "uxg" (uxg needs rf, the loaded
    RF Studio). CSV rows are written as pulses arrive; Excel through
    openpyxl's write-only mode, saved at close; UXG binary collects the
    pulses and writes the file at close with RF Studio's build_file."""

    def __init__(self, path: str, fmt: str, t0_ps: int, rf=None):
        if fmt not in FORMATS:
            raise ValueError(f"unknown PDW dump format {fmt!r}")
        if fmt == "uxg" and rf is None:
            raise ValueError("the UXG binary format needs RF Studio")
        self.path, self.fmt, self.t0_ps, self.rf = path, fmt, t0_ps, rf
        self.count = 0          # pulses written (or collected, for UXG)
        self.dropped = 0        # pulses past Excel's row limit
        self.error: str | None = None
        self._file = self._writer = self._book = self._sheet = None
        self._collected = []
        try:
            if fmt == "csv":
                self._file = open(path, "w", newline="", encoding="utf-8")
                self._writer = csv.writer(self._file)
                self._writer.writerow(COLUMNS)
            elif fmt == "xlsx":
                from openpyxl import Workbook
                self._book = Workbook(write_only=True)
                self._sheet = self._book.create_sheet("PDW")
                self._sheet.append(COLUMNS)
        except OSError as exc:
            self._fail(exc)

    def _fail(self, exc: OSError) -> None:
        """Stops the dump: keeps the error and closes the CSV file."""
        self.error = f"PDW dump stopped: {exc}"
        if self._file is not None:
            try:
                self._file.close()
            except OSError:
                pass
            self._file = None

    def _row(self, pulse) -> list:
        """One CSV/Excel row: TOA since T0 in microseconds (to the ps),
        frequency, width, received power and the radar's label. The label
        is user-typed text, so _safe defuses one that a spreadsheet would
        read as a formula (it starts with =, +, @ ...)."""
        return [round((pulse.toa_ps - self.t0_ps) / 1e6, 6), pulse.frequency_mhz, pulse.width_us,
                round(pulse.power_dbm, 2), _safe(pulse.label)]

    def append(self, pulses) -> None:
        """Records pulses (in time order). Ignored once the dump has failed."""
        if self.error is not None or not pulses:
            return
        try:
            if self.fmt == "csv":
                self._writer.writerows(self._row(pulse) for pulse in pulses)
                self.count += len(pulses)
            elif self.fmt == "xlsx":
                room = max(0, EXCEL_MAX_ROWS - self.count)
                for pulse in pulses[:room]:
                    self._sheet.append(self._row(pulse))
                self.count += min(room, len(pulses))
                self.dropped += len(pulses) - min(room, len(pulses))
            else:
                self._collected.extend(pulses)
                self.count += len(pulses)
        except OSError as exc:
            self._fail(exc)

    def close(self) -> str:
        """Finishes the file and returns a note for the user: how many
        pulses it holds, the error if it failed, and Excel's row-limit note."""
        if self.error is None:
            try:
                if self.fmt == "csv":
                    self._file.close()
                elif self.fmt == "xlsx":
                    if self.dropped:
                        self._sheet.append([f"stopped at Excel's row limit, {self.dropped:,} pulses not written"])
                    self._book.save(self.path)
                else:
                    pdws = pdws_for_file(self.rf, self._collected, self.t0_ps)
                    data = self.rf.pdw.build_file(pdws)
                    issues = self.rf.pdw.file_issues(data)
                    if issues:
                        self.error = "PDW dump not written: " + "; ".join(issues)
                    else:
                        with open(self.path, "wb") as f:
                            f.write(data)
            except OSError as exc:
                self._fail(exc)
        if self.error is not None:
            return self.error
        note = f"{self.count:,} pulses written to {self.path}"
        if self.dropped:
            note += f" (stopped at Excel's row limit, {self.dropped:,} pulses not written)"
        return note
