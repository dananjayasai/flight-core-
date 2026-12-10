"""Tools > Terrain > Download Region Scenery... window.

Pick a named region (Karnataka) or type a lat/lon box, press Download,
and FlightGear's scenery for that box lands in the TerraSync folder set
in Tools > FlightGear Settings (see fgcore/launcher/scenery_download.py
for exactly what is fetched). The download runs on a QThread; progress
comes back through a queued signal, and Cancel sets the downloader's
cancelled flag so it stops before the next file. Files already present
and correct are skipped, so running it again resumes.
"""

import urllib.error

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from fgcore.launcher.scenery_download import REGION_PRESETS, DownloadCancelled, SceneryDownloader, tile_folders

_CUSTOM = "Custom box"


class _DownloadThread(QThread):
    """Runs SceneryDownloader.download_region off the GUI thread.
    progress carries (current item, bytes downloaded so far); done carries
    "" on success, "cancelled", or an error message."""

    progress = Signal(str, int)
    done = Signal(str)

    def __init__(self, downloader: SceneryDownloader, box: tuple[float, float, float, float]):
        super().__init__()
        self.downloader = downloader
        self.downloader.progress = lambda message, done: self.progress.emit(message, done)
        self._box = box

    def run(self) -> None:
        try:
            self.downloader.download_region(*self._box)
            self.done.emit("")
        except DownloadCancelled:
            self.done.emit("cancelled")
        except (OSError, urllib.error.URLError, ValueError) as exc:
            self.done.emit(str(exc))


class SceneryDownloadDialog(QDialog):
    def __init__(self, terrasync_dir: str, fg_root: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Download Region Scenery")
        self._terrasync_dir = terrasync_dir
        self._fg_root = fg_root
        self._thread: _DownloadThread | None = None

        self._region = QComboBox()
        self._region.addItems([*REGION_PRESETS, _CUSTOM])
        self._region.currentTextChanged.connect(self._on_region_changed)
        self._spins = []
        for _ in range(4):
            spin = QDoubleSpinBox()
            spin.setDecimals(2)
            spin.setSingleStep(0.5)
            self._spins.append(spin)
        for spin in self._spins[0::2]:
            spin.setRange(-90.0, 90.0)
        for spin in self._spins[1::2]:
            spin.setRange(-180.0, 180.0)
        for spin in self._spins:
            spin.valueChanged.connect(self._update_summary)

        form = QFormLayout()
        form.addRow("Region:", self._region)
        form.addRow("South latitude:", self._spins[0])
        form.addRow("West longitude:", self._spins[1])
        form.addRow("North latitude:", self._spins[2])
        form.addRow("East longitude:", self._spins[3])
        form.addRow("Into:", QLabel(terrasync_dir))

        self._summary = QLabel()
        self._summary.setWordWrap(True)
        self._status = QLabel("Ready.")
        self._status.setWordWrap(True)
        self._bar = QProgressBar()
        self._bar.setRange(0, 1)
        self._bar.setValue(0)

        buttons = QDialogButtonBox()
        self._download_button = QPushButton("Download")
        self._download_button.setObjectName("primaryButton")
        self._download_button.clicked.connect(self._start)
        self._cancel_button = QPushButton("Cancel")
        self._cancel_button.setEnabled(False)
        self._cancel_button.clicked.connect(self._cancel)
        close_button = buttons.addButton(QDialogButtonBox.Close)
        close_button.clicked.connect(self.close)
        buttons.addButton(self._download_button, QDialogButtonBox.ActionRole)
        buttons.addButton(self._cancel_button, QDialogButtonBox.ActionRole)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self._summary)
        layout.addWidget(self._bar)
        layout.addWidget(self._status)
        layout.addWidget(buttons)
        self._on_region_changed(self._region.currentText())

    def box(self) -> tuple[float, float, float, float]:
        """(south, west, north, east) as typed."""
        return tuple(spin.value() for spin in self._spins)

    def _on_region_changed(self, name: str) -> None:
        """A preset fills the four boxes and locks them; Custom unlocks them."""
        preset = REGION_PRESETS.get(name)
        for spin, value in zip(self._spins, preset or ()):
            spin.setValue(value)
        for spin in self._spins:
            spin.setEnabled(preset is None)
        self._update_summary()

    def _update_summary(self) -> None:
        south, west, north, east = self.box()
        valid = north > south and east > west
        tiles = len(tile_folders(south, west, north, east)) if valid else 0
        self._summary.setText(
            f"{tiles} one-degree tile(s): ground mesh, objects, the 3D models they use, and world airport data. "
            "Karnataka is about 270 MB. Files already downloaded are checked and skipped."
            if valid else "North must be above south and east must be east of west."
        )
        self._download_button.setEnabled(valid and self._thread is None)

    def _start(self) -> None:
        self._thread = _DownloadThread(SceneryDownloader(self._terrasync_dir, self._fg_root), self.box())
        self._thread.progress.connect(self._on_progress)
        self._thread.done.connect(self._on_done)
        self._bar.setRange(0, 0)  # busy: the total isn't known up front
        self._download_button.setEnabled(False)
        self._cancel_button.setEnabled(True)
        self._region.setEnabled(False)
        self._status.setText("Starting...")
        self._thread.start()

    def _cancel(self) -> None:
        if self._thread is not None:
            self._thread.downloader.cancelled = True
            self._status.setText("Stopping after the current file...")

    def _on_progress(self, message: str, done: int) -> None:
        self._status.setText(f"{done / 1048576:.1f} MB downloaded. {message}")

    def _on_done(self, error: str) -> None:
        downloader = self._thread.downloader
        self._thread.wait()
        self._thread = None
        self._bar.setRange(0, 1)
        self._bar.setValue(1 if not error else 0)
        self._cancel_button.setEnabled(False)
        self._region.setEnabled(True)
        self._on_region_changed(self._region.currentText())
        counts = (
            f"{downloader.files_downloaded} file(s) downloaded ({downloader.bytes_done / 1048576:.1f} MB), "
            f"{downloader.files_current} already up to date."
        )
        if not error:
            self._status.setText(f"Done. {counts} Tick \"Offline scenery only\" in the launcher to fly with no internet.")
        elif error == "cancelled":
            self._status.setText(f"Cancelled. {counts} Press Download again to resume.")
        else:
            self._status.setText(f"Stopped by an error: {error}\n{counts} Press Download again to retry.")

    def closeEvent(self, event) -> None:
        """Closing mid-download stops the thread first, so it never
        outlives the window."""
        if self._thread is not None:
            self._thread.downloader.cancelled = True
            self._thread.wait()
        super().closeEvent(event)
