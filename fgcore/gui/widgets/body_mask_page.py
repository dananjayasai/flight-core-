"""The Body Mask page of every attachment's Properties window (E3 spec 4.4-4.7): a preset list for the
owner's kind, the mount point, Import (STK .bmsk or CSV boxes), Generate from 3D model (ray casting on a
worker thread with a progress bar), Clear, and an az-el picture of the mask that can be painted
(left drag blocks, right drag clears, 5 degree brush). The page edits a working copy; the attachment's
binding reads mask() on Apply and calls set_mask() on Cancel."""

import threading

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from fgcore.los import body_mask as bm

_BRUSH_DEG = 5.0


class MaskPicture(QWidget):
    """The mask as an image: azimuth 0-360 across, elevation -90 (bottom) to +90 (top); blocked points
    in the highlight colour. Mouse drags paint through bm.paint and emit painted(). A left press with no
    mask first emits mask_needed(); whoever handles it gives the picture a mask (set_mask) to paint on."""
    painted = Signal()
    mask_needed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 181)
        self._mask: bm.BodyMask | None = None
        self._button = None

    def set_mask(self, mask: bm.BodyMask | None) -> None:
        self._mask = mask
        self.update()

    def _az_el(self, pos) -> tuple[float, float]:
        return pos.x() / self.width() * 360.0, 90.0 - pos.y() / self.height() * 180.0

    def mousePressEvent(self, event) -> None:
        if self._mask is None and event.button() == Qt.LeftButton:
            self.mask_needed.emit()  # answered at once (a direct connection), so the press paints below
        if self._mask is not None and event.button() in (Qt.LeftButton, Qt.RightButton):
            self._button = event.button()
            self._paint_at(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._button is not None:
            self._paint_at(event.position())

    def mouseReleaseEvent(self, event) -> None:
        self._button = None

    def _paint_at(self, pos) -> None:
        az, el = self._az_el(pos)
        bm.paint(self._mask, az % 360.0, max(-90.0, min(90.0, el)), _BRUSH_DEG, self._button == Qt.LeftButton)
        self.update()
        self.painted.emit()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), self.palette().base())
        if self._mask is not None:
            rgba = np.zeros((bm.N_EL, bm.N_AZ, 4), dtype=np.uint8)
            colour = self.palette().highlight().color()
            rgba[self._mask.blocked[::-1]] = (colour.red(), colour.green(), colour.blue(), 200)
            image = QImage(rgba.tobytes(), bm.N_AZ, bm.N_EL, 4 * bm.N_AZ, QImage.Format_RGBA8888)
            p.drawImage(QRectF(self.rect()), image)
        p.setPen(QPen(self.palette().mid().color(), 1, Qt.DashLine))
        mid = self.height() / 2.0
        p.drawLine(QPointF(0, mid), QPointF(self.width(), mid))  # elevation 0


class BodyMaskPage(QWidget):
    """owner_kind: "sut", "aircraft", "ship", "facility" or "marine" (the preset list). get_model():
    the owner's resolved model dict ({"path", "offsets"}) or None (no model: Generate is disabled)."""
    changed = Signal()

    def __init__(self, owner_kind: str, get_model, parent=None):
        super().__init__(parent)
        self._get_model = get_model
        self._mask: bm.BodyMask | None = None
        self.preset_combo = QComboBox()
        for preset_id in bm.presets_for_kind(owner_kind):
            self.preset_combo.addItem(bm.PRESETS[preset_id], preset_id)
        self.preset_combo.currentIndexChanged.connect(self._on_preset)
        self.mount_x, self.mount_y, self.mount_z = (self._spin() for _ in range(3))
        self.source_label = QLabel()
        self.picture = MaskPicture()
        self.picture.painted.connect(self._on_painted)
        self.picture.mask_needed.connect(self._start_custom_mask)
        self.import_button = QPushButton("Import...")
        self.import_button.setToolTip("STK body mask (.bmsk) or CSV boxes: az_min,az_max,el_min,el_max per line")
        self.import_button.clicked.connect(self._on_import)
        self.generate_button = QPushButton("Generate from 3D model")
        self.generate_button.setToolTip("Cast rays from the mount point against the platform's 3D model")
        self.generate_button.clicked.connect(self._on_generate)
        self.generate_button.setEnabled(get_model() is not None)
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(lambda: self._set_and_notify(None))
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)

        form = QFormLayout()
        form.addRow("Preset:", self.preset_combo)
        mount = QHBoxLayout()
        for label, spin in (("x (forward)", self.mount_x), ("y (right)", self.mount_y), ("z (up)", self.mount_z)):
            mount.addWidget(QLabel(label))
            mount.addWidget(spin)
        form.addRow("Mount point (m):", mount)
        buttons = QHBoxLayout()
        for button in (self.import_button, self.generate_button, self.clear_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        note = QLabel("Directions the platform's own body blocks for this attachment: azimuth across from the nose "
                      "(0) clockwise, elevation up. Drag with the left button to block, the right button to clear.")
        note.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.progress)
        layout.addWidget(self.picture, stretch=1)
        layout.addWidget(self.source_label)
        layout.addWidget(self.error_label)
        for spin in (self.mount_x, self.mount_y, self.mount_z):
            spin.valueChanged.connect(self._on_mount)
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._poll_generate)
        self._job = None

    @staticmethod
    def _spin() -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(-500.0, 500.0)
        spin.setDecimals(2)
        spin.setSingleStep(0.1)
        return spin

    # -- the working copy --------------------------------------------------
    def mask(self) -> bm.BodyMask | None:
        """The page's mask (None = no body mask); the binding stores it on Apply."""
        m = self._mask
        # A copy, so the stored attachment never shares an object with the page's painting.
        return None if m is None else bm.BodyMask(m.source, tuple(m.mount_m), m.blocked.copy())

    def set_mask(self, mask: bm.BodyMask | None) -> None:
        """Shows mask (a copy, so painting never touches the stored attachment) without emitting changed.
        Also abandons a Generate still running (its result is dropped) and clears the error text."""
        if self._job is not None:
            self._job["cancelled"] = True
        self.error_label.setText("")
        self._mask = None if mask is None else bm.BodyMask(mask.source, tuple(mask.mount_m), mask.blocked.copy())
        self._sync_widgets()

    def _set_and_notify(self, mask) -> None:
        self._mask = mask
        self._sync_widgets()
        self.changed.emit()

    def _sync_widgets(self) -> None:
        """Puts the combo, mount boxes, picture and source line in step with the working copy, with
        their signals blocked so no change is reported back."""
        for w in (self.preset_combo, self.mount_x, self.mount_y, self.mount_z):
            w.blockSignals(True)
        source = self._mask.source if self._mask is not None else "preset:none"
        index = self.preset_combo.findData(source.split(":", 1)[1]) if source.startswith("preset:") else -1
        self.preset_combo.setCurrentIndex(index)
        mount = self._mask.mount_m if self._mask is not None else (0.0, 0.0, 0.0)
        for spin, value in zip((self.mount_x, self.mount_y, self.mount_z), mount):
            spin.setValue(value)
        for w in (self.preset_combo, self.mount_x, self.mount_y, self.mount_z):
            w.blockSignals(False)
        self.picture.set_mask(self._mask)
        self.source_label.setText("No body mask." if self._mask is None else f"Source: {self._mask.source}")

    # -- user actions ------------------------------------------------------
    def _on_preset(self, _index) -> None:
        if self.preset_combo.currentData() is None:  # no entry selected (a facility only lists "None")
            return
        preset = bm.preset_mask(self.preset_combo.currentData())
        if preset is not None:
            preset.mount_m = self._mount()
        self._set_and_notify(preset)

    def _mount(self) -> tuple[float, float, float]:
        """The mount point for a mask about to be made: the current mask's, else what the boxes show."""
        if self._mask is not None:
            return self._mask.mount_m
        return self.mount_x.value(), self.mount_y.value(), self.mount_z.value()

    def _on_mount(self, _value) -> None:
        """A mount box changed: goes into the mask. With no mask nothing is created or reported; the
        value stays in the box and the next mask made (preset, import, generate) takes it."""
        if self._mask is None:
            return
        self._mask.mount_m = (self.mount_x.value(), self.mount_y.value(), self.mount_z.value())
        self.changed.emit()

    def _start_custom_mask(self) -> None:
        """A left press on the empty picture: starts an empty custom mask at the mount point in the boxes.
        changed comes from the stroke that follows (_on_painted)."""
        self._mask = bm.BodyMask("custom", self._mount())
        self._sync_widgets()

    def _on_painted(self) -> None:
        """A stroke changed the mask (bm.paint makes it "custom"). _sync_widgets clears the preset combo
        (index -1 for a non-preset source) and the source line, so picking the preset that was painted
        over is a real index change again and _on_preset restores it."""
        self._sync_widgets()
        self.changed.emit()

    def import_text(self, text: str, source: str) -> str:
        """Imports a .bmsk (by content: it starts with "stk.v.") or CSV text. Returns "" on success, else
        the error text (also shown on the page); the working copy is unchanged on error."""
        try:
            mask = bm.parse_bmsk(text, source) if text.lstrip().startswith("stk.v.") else bm.parse_csv_mask(text, source)
        except bm.BodyMaskImportError as exc:
            self.error_label.setText(str(exc))
            return str(exc)
        mask.mount_m = self._mount()
        self.error_label.setText("")
        self._set_and_notify(mask)
        return ""

    def _on_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Body Mask", "", "Body masks (*.bmsk *.csv);;All files (*)")
        if path:
            try:
                with open(path, encoding="latin-1") as f:
                    text = f.read()
            except OSError as exc:
                self.error_label.setText(f"Could not read {path}: {exc}")
                return
            self.import_text(text, f"file:{path.replace(chr(92), '/').rsplit('/', 1)[-1]}")

    def _on_generate(self) -> None:
        """Starts generation on a worker thread; _poll_generate shows progress and takes the result."""
        model = self._get_model()
        if model is None or self._job is not None:
            return
        mount = (self.mount_x.value(), self.mount_y.value(), self.mount_z.value())
        job = {"done": 0, "total": 1, "result": None, "error": "", "cancelled": False}

        def work():
            try:
                tris = bm.model_triangles_body(model)
                job["result"] = bm.generate_from_triangles(
                    tris, mount, progress=lambda d, t: job.update(done=d, total=t))
            except Exception as exc:  # noqa: BLE001 - shown on the page, never lost
                job["error"] = f"{type(exc).__name__}: {exc}"

        self._job = job
        self.progress.setVisible(True)
        self.generate_button.setEnabled(False)
        threading.Thread(target=work, name="body-mask-generate", daemon=True).start()
        self._timer.start()

    def _poll_generate(self) -> None:
        job = self._job
        self.progress.setMaximum(max(1, job["total"]))
        self.progress.setValue(job["done"])
        if job["result"] is None and not job["error"]:
            return
        self._timer.stop()
        self._job = None
        self.progress.setVisible(False)
        self.generate_button.setEnabled(True)
        if job["cancelled"]:  # set_mask ran meanwhile (Cancel): the late result must not overwrite it
            return
        if job["error"]:
            self.error_label.setText(f"Could not generate: {job['error']}")
            return
        self.error_label.setText("")
        self._set_and_notify(job["result"])
