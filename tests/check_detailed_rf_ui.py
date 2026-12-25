"""Offscreen checks for the group C (detailed RF) property pages:

1. Radar Properties: a plain radar keeps every new setting unset
   (waveform, clutter, polarization, gains/losses = None) through
   open + Apply; set pulses, integration, target type, Pfa, polarization
   and gains/losses, Apply, and the applied radar carries them; reopen
   shows them; Cancel after an edit applies nothing.
2. The pulse-rate inputs: a typed PRF, unambiguous range, unambiguous
   velocity or duty factor writes the PRI / pulse width it means.
3. A bad Pfa text blocks Apply with a message under the box.
4. Transmitter and receiver forms carry polarization and gains/losses;
   the antenna form carries the absolute back-lobe gain.
5. The radar Clutter page: greyed without real RF values; ground type,
   own gamma and cancellation reach the applied radar; off = None.
6. Scenario Properties > RF Environment: Apply stores the rain settings in
   the scenario, Cancel shows the stored ones again.

Run from the repository root:

    python tests/check_detailed_rf_ui.py

Prints DETAILED_RF_UI_OK when every assert passes. No MainWindow is built,
so no database is touched."""

import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from fgcore.attachments.model import (  # noqa: E402
    AntennaSettings, AttachmentType, ReceiverSettings, TransmitterSettings, default_attachment,
)
from fgcore.attachments.rf_detail import POL_LINEAR, POL_RHC  # noqa: E402
from fgcore.gui.widgets.attachment_forms import AntennaForm  # noqa: E402
from fgcore.gui.widgets.attachment_property_pages import build_radar_properties_window  # noqa: E402
from fgcore.gui.widgets.comm_forms import ReceiverForm, TransmitterForm  # noqa: E402

app = QApplication.instance() or QApplication([])
C = 299792458.0


def _radar_window(attachment, applied: list):
    def on_apply(new):
        applied.append(new)
        return True
    return build_radar_properties_window(attachment, "P1", False, "SUT", 5.0, on_apply,
                                         antenna_targets=[("SUT", "sut")], antenna_choices=lambda: [],
                                         resolve_antenna_name=lambda n: None)


def _select(combo, data) -> None:
    combo.setCurrentIndex(combo.findData(data))


def check_radar_page() -> None:
    attachment = default_attachment(AttachmentType.RADAR, None, None, [])
    attachment.id = 1
    applied: list = []
    window = _radar_window(attachment, applied)
    form = window.attachment_form
    # A plain radar: Apply after a name edit keeps all four new settings unset.
    form.name_edit.setText("Plain")
    assert window.apply(), form.validation_errors()
    radar = applied[-1].radar
    assert (radar.waveform, radar.clutter, radar.polarization, radar.gains_losses) == (None,) * 4, radar
    # Edit the group C settings.
    box = form.waveform_box
    box.pulses_spin.setValue(16)
    _select(box.integration_combo, "coherent")
    _select(box.swerling_combo, 3)
    box.pfa_preset_checkbox.setChecked(False)
    box.pfa_edit.setText("1e-8")
    _select(form.polarization_box.type_combo, POL_LINEAR)
    form.polarization_box.tilt_spin.setValue(90.0)
    form.gains_table.set_value([{"name": "Radome", "db": -1.5}])
    form.gains_table.changed.emit()
    assert window.apply(), form.validation_errors()
    radar = applied[-1].radar
    assert radar.waveform["n_pulses"] == 16 and radar.waveform["integration"] == "coherent", radar.waveform
    assert radar.waveform["swerling"] == 3 and radar.waveform["pfa"] == 1e-8, radar.waveform
    assert radar.polarization["type"] == POL_LINEAR and radar.polarization["tilt_deg"] == 90.0, radar.polarization
    assert radar.gains_losses == [{"name": "Radome", "db": -1.5}], radar.gains_losses
    window.reject()
    # Reopen shows the applied values; Cancel after an edit applies nothing.
    reopened = _radar_window(applied[-1], applied)
    form = reopened.attachment_form
    assert form.waveform_box.pulses_spin.value() == 16 and form.waveform_box.pfa_edit.text() in ("1e-08", "1e-8")
    assert form.gains_table.value() == [{"name": "Radome", "db": -1.5}]
    count = len(applied)
    form.waveform_box.pulses_spin.setValue(4)
    reopened.reject()
    assert len(applied) == count, "Cancel applied the edit"


def check_rate_inputs() -> None:
    attachment = default_attachment(AttachmentType.RADAR, None, None, [])
    attachment.id = 2
    window = _radar_window(attachment, [])
    form = window.attachment_form
    form.enable_rf_checkbox.setChecked(True)
    frequency = form.frequency_spin.value()
    _select(form.rate_combo, "prf")
    form.rate_spin.setValue(2.0)                      # 2 kHz -> PRI 500 us
    assert math.isclose(form.pri_spin.value(), 500.0, rel_tol=1e-3), form.pri_spin.value()
    _select(form.rate_combo, "range")
    assert math.isclose(form.rate_spin.value(), C * 500e-6 / 2 / 1000, rel_tol=1e-3), form.rate_spin.value()
    form.rate_spin.setValue(150.0)                    # 150 km -> PRI = 2R/c
    assert math.isclose(form.pri_spin.value(), 150e3 * 2 / C * 1e6, rel_tol=1e-3), form.pri_spin.value()
    _select(form.rate_combo, "velocity")
    form.rate_spin.setValue(100.0)                    # v = c / (4 f PRI)
    expected_pri = C / (4 * frequency * 100.0)
    assert math.isclose(form.pri_spin.value(), expected_pri, rel_tol=1e-2), (form.pri_spin.value(), expected_pri)
    _select(form.length_combo, "duty")
    form.duty_spin.setValue(0.01)
    assert math.isclose(form.pulse_width_spin.value(), 0.01 * form.pri_spin.value(), rel_tol=1e-2)
    out = form.settings().waveform
    assert out["prf_input"] == "velocity" and out["pw_input"] == "duty", out
    window.reject()


def check_bad_pfa() -> None:
    attachment = default_attachment(AttachmentType.RADAR, None, None, [])
    attachment.id = 3
    applied: list = []
    window = _radar_window(attachment, applied)
    form = window.attachment_form
    form.waveform_box.pfa_preset_checkbox.setChecked(False)
    form.waveform_box.pfa_edit.setText("often")
    assert "waveform.pfa" in form.validation_errors(), form.validation_errors()
    assert not window.apply() and not applied
    assert form.waveform_box.pfa_error.text(), "no message under the Pfa box"
    window.reject()


def check_comm_and_antenna_forms() -> None:
    pol = {"type": POL_RHC, "tilt_deg": 0.0}
    rows = [{"name": "Cable", "db": -2.0}]
    tx = TransmitterForm(False, [("SUT", "sut")], lambda: [], lambda n: None, lambda: [])
    tx.set_settings(TransmitterSettings(polarization=pol, gains_losses=rows))
    out = tx.settings()
    assert out.polarization["type"] == POL_RHC and out.gains_losses == rows, (out.polarization, out.gains_losses)
    tx.set_settings(TransmitterSettings())
    assert tx.settings().polarization is None and tx.settings().gains_losses is None
    seen = []
    tx.changed.connect(lambda: seen.append(1))
    _select(tx.polarization_box.type_combo, POL_LINEAR)
    assert seen, "a polarization edit didn't emit changed"

    rx = ReceiverForm(False, [("SUT", "sut")], lambda: [], lambda n: None, lambda: [])
    rx_pol = {"type": POL_LINEAR, "tilt_deg": 45.0, "floor_db": -30.0}
    rx.set_settings(ReceiverSettings(polarization=rx_pol, gains_losses=rows))
    out = rx.settings()
    assert out.polarization["floor_db"] == -30.0 and out.polarization["tilt_deg"] == 45.0, out.polarization
    assert out.gains_losses == rows
    # The name box holds at most 40 characters, so a longer stored name
    # comes back cut to 40 (valid) rather than blocking Apply.
    rx.set_settings(ReceiverSettings(gains_losses=[{"name": "x" * 41, "db": 0.0}]))
    assert rx.settings().gains_losses[0]["name"] == "x" * 40
    rx.show_errors({"gains_losses": "Too many rows."})
    assert rx.gains_table.error_label.text() == "Too many rows."
    rx.show_errors({})
    assert not rx.gains_table.error_label.text()

    antenna = AntennaForm(False, [("SUT", "sut")])
    antenna.set_settings(AntennaSettings(back_lobe_dbi=-15.0))
    assert antenna.settings().back_lobe_dbi == -15.0 and antenna.back_lobe_spin.isEnabled()
    antenna.back_lobe_checkbox.setChecked(False)
    assert antenna.settings().back_lobe_dbi is None and not antenna.back_lobe_spin.isEnabled()


def check_clutter_page() -> None:
    attachment = default_attachment(AttachmentType.RADAR, None, None, [])
    attachment.id = 4
    applied: list = []
    window = _radar_window(attachment, applied)
    assert ("Clutter",) in window.page_paths()
    form = window.attachment_form
    box = form.clutter_box
    assert not box.isEnabled(), "clutter editable without real RF values"
    form.enable_rf_checkbox.setChecked(True)
    assert box.isEnabled()
    box.enabled_checkbox.setChecked(True)
    _select(box.ground_combo, "hills")
    box.gamma_checkbox.setChecked(True)
    box.gamma_spin.setValue(-8.0)
    box.cancellation_spin.setValue(30.0)
    assert window.apply(), form.validation_errors()
    assert applied[-1].radar.clutter == {"ground": "hills", "gamma_db": -8.0, "cancellation_db": 30.0}
    box.enabled_checkbox.setChecked(False)
    assert window.apply() and applied[-1].radar.clutter is None
    window.reject()


def check_rf_environment_page() -> None:
    from dataclasses import replace
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    holder = QWidget()   # where hosted pages hand their widgets back on close
    QVBoxLayout(holder)
    from fgcore.gui.widgets.scenario_property_pages import build_scenario_properties_window
    from fgcore.mapping.scenario_info import ScenarioInfo
    store = {"info": ScenarioInfo(name="Wet")}

    def on_apply(info):
        store["info"] = info
    window = build_scenario_properties_window(lambda: store["info"], on_apply, [], lambda profiles: None,
                                              QWidget(), [], holder)
    assert ("RF", "Environment") in window.page_paths()
    box = window.rf_environment_box
    assert not box.rain_checkbox.isChecked() and not box.rate_spin.isEnabled()
    box.rain_checkbox.setChecked(True)
    box.rate_spin.setValue(8.0)
    box.top_spin.set_value_stored(3.5)                 # km; the field shows it in the altitude unit
    assert window.apply()
    assert store["info"].rf_environment == {"rain": True, "rain_rate_mm_h": 8.0, "rain_top_km": 3.5}
    box.rate_spin.setValue(40.0)
    window.reject()                                    # Cancel: nothing applied
    assert store["info"].rf_environment["rain_rate_mm_h"] == 8.0
    store["info"] = replace(store["info"], rf_environment=None)
    reopened = build_scenario_properties_window(lambda: store["info"], on_apply, [], lambda profiles: None,
                                                QWidget(), [], holder)
    assert reopened.rf_environment_box.value()["rain"] is False
    reopened.reject()


check_radar_page()
check_clutter_page()
check_rf_environment_page()
check_rate_inputs()
check_bad_pfa()
check_comm_and_antenna_forms()
print("DETAILED_RF_UI_OK")
