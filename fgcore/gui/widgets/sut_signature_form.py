"""SutSignatureForm - the SUT's signature (docs/superpowers/specs/2026-12-
06-stk-style-workspace-design.md, section 4, SUT Properties > Signature):
its radar cross-section profile (how strongly it reflects radar, used by
Detection %), its transmit radar profile (what its own radar emits, used
by Emitter RWR), its IR/visual signature (used by EOIR %), and a SUT
platform picker that sets all three together
(fgcore/los/sut_platform_presets.py).

Moved out of FlightGearLauncherPanel so the form exists once. It doesn't
persist anything itself: MainWindow connects the three *_changed signals
to AppSettingsStore and restores the saved values with the set_* methods.
Changes apply immediately (detection reads the saved values every tick).
Whenever one of the three changes - by hand, by a platform, or by
MainWindow restoring settings - the platform combo re-syncs to the
matching platform name, or "Custom" when no platform matches."""

import logging

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFormLayout, QWidget

from fgcore.los.eoir_presets import EOIR_SIGNATURE_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.los.rcs_presets import RCS_PRESETS
from fgcore.los.sut_platform_presets import SUT_PLATFORM_PRESETS, match_sut_platform

_logger = logging.getLogger(__name__)
SUT_PLATFORM_CUSTOM = "Custom"


class SutSignatureForm(QWidget):
    sut_rcs_preset_changed = Signal(str)
    sut_radar_preset_changed = Signal(str)
    sut_eoir_signature_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rcs_combo = QComboBox()
        self.rcs_combo.addItems(list(RCS_PRESETS))
        self.rcs_combo.setToolTip(
            "The SUT's radar cross-section preset, used by the Emitters dock's Detection % column to model how "
            "detectable this aircraft is."
        )
        self.rcs_combo.currentTextChanged.connect(self.sut_rcs_preset_changed)
        self.radar_combo = QComboBox()
        self.radar_combo.addItems(list(RADAR_PRESETS))
        self.radar_combo.setToolTip(
            "The SUT's own transmit radar preset, used by the Emitters dock's Emitter RWR column to model how far "
            "an emitter's antenna array can passively detect this aircraft's transmission."
        )
        self.radar_combo.currentTextChanged.connect(self.sut_radar_preset_changed)
        self.eoir_combo = QComboBox()
        self.eoir_combo.addItems(list(EOIR_SIGNATURE_PRESETS))
        self.eoir_combo.setToolTip(
            "The SUT's IR/visual signature preset, used by the Emitters dock's EOIR % column to model how "
            "detectable this aircraft is to an EOIR sensor."
        )
        self.eoir_combo.currentTextChanged.connect(self.sut_eoir_signature_changed)

        # SUT platform: one pick sets the three signature combos together.
        # It drives those combos rather than persisting anything itself;
        # their own *_changed signals, wired to AppSettingsStore by
        # MainWindow, do the saving.
        self._applying_sut_platform = False
        self.platform_combo = QComboBox()
        self.platform_combo.addItem(SUT_PLATFORM_CUSTOM)
        self.platform_combo.addItems(list(SUT_PLATFORM_PRESETS))
        self.platform_combo.setToolTip(
            "Sets the Radar profile, Transmit profile and IR/Visual signature together. "
            "'Custom' = those three were chosen individually."
        )
        self.platform_combo.currentTextChanged.connect(self._on_sut_platform_selected)
        for combo in (self.rcs_combo, self.radar_combo, self.eoir_combo):
            combo.currentTextChanged.connect(self._sync_platform_combo)

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        form.addRow("SUT platform:", self.platform_combo)
        form.addRow("Radar profile (RCS):", self.rcs_combo)
        form.addRow("Transmit profile:", self.radar_combo)
        form.addRow("IR/Visual signature:", self.eoir_combo)
        self._sync_platform_combo()

    def sut_platform(self) -> str:
        return self.platform_combo.currentText()

    def set_sut_rcs_preset(self, preset_id: str) -> None:
        index = self.rcs_combo.findText(preset_id)
        if index >= 0:
            self.rcs_combo.setCurrentIndex(index)
        else:
            # Unknown preset id (e.g. a persisted AppSettingsStore value
            # from before a future preset rename) - fall back to the
            # first/default item rather than silently leaving the combo
            # showing whatever it already had, which would let the UI and
            # the actual persisted setting visibly disagree.
            _logger.warning(
                "Unknown SUT RCS preset id %r - falling back to the first preset in the list.",
                preset_id,
            )
            if self.rcs_combo.count() > 0:
                self.rcs_combo.setCurrentIndex(0)

    def set_sut_radar_preset(self, preset_id: str) -> None:
        index = self.radar_combo.findText(preset_id)
        if index >= 0:
            self.radar_combo.setCurrentIndex(index)
        else:
            _logger.warning(
                "Unknown SUT radar preset id %r - falling back to the first preset in the list.",
                preset_id,
            )
            if self.radar_combo.count() > 0:
                self.radar_combo.setCurrentIndex(0)

    def set_sut_eoir_signature(self, preset_id: str) -> None:
        index = self.eoir_combo.findText(preset_id)
        if index >= 0:
            self.eoir_combo.setCurrentIndex(index)
        else:
            _logger.warning(
                "Unknown SUT EOIR signature preset id %r - falling back to the first preset in the list.",
                preset_id,
            )
            if self.eoir_combo.count() > 0:
                self.eoir_combo.setCurrentIndex(0)

    def _on_sut_platform_selected(self, platform_name: str) -> None:
        """Applies a bundle to the three signature combos (each fires its
        own *_changed signal, which persists it). "Custom" changes nothing.
        The guard stops each combo's own re-sync from running mid-apply,
        when only some of the three have changed yet; one sync at the end
        settles the final state."""
        preset = SUT_PLATFORM_PRESETS.get(platform_name)
        if preset is None:
            return
        self._applying_sut_platform = True
        try:
            self.set_sut_rcs_preset(preset.rcs_preset_id)
            self.set_sut_radar_preset(preset.radar_preset_id)
            self.set_sut_eoir_signature(preset.eoir_signature_preset_id)
        finally:
            self._applying_sut_platform = False
        self._sync_platform_combo()

    def _sync_platform_combo(self, *_args) -> None:
        """Shows the bundle matching the three combos' current values, or
        "Custom" - with this combo's signals blocked so showing a name
        never re-applies it."""
        if self._applying_sut_platform:
            return
        name = match_sut_platform(
            self.rcs_combo.currentText(), self.radar_combo.currentText(), self.eoir_combo.currentText(),
        )
        self.platform_combo.blockSignals(True)
        self.platform_combo.setCurrentText(name or SUT_PLATFORM_CUSTOM)
        self.platform_combo.blockSignals(False)
