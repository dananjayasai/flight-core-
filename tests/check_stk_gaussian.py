"""Checks for the STK-style Gaussian antenna: beamwidth, diameter and
main-lobe gain are three linked values, and the user types in one of them
("Beam given by" in the antenna form, STK's "Use Beamwidth" / "Use
Diameter" / "Use Main-lobe Gain").

1. Each of the three inputs reproduces STK's own default antenna:
   14.5 GHz, 55 % efficiency -> 1.59733 deg, 1 m, 41.0376 dB.
2. The beam shape follows the derived beamwidth (-3.01 dB at half of it).
3. Old files (no gaussian_input key) load as given by beamwidth; a
   beamwidth-only Gaussian now uses STK's G theta^2 = pi^2 (+0.95 dB over
   the old 26000 constant); an old file with its own peak gain keeps it.
4. Validation: an unknown input, a gain input with no gain; a diameter
   with no frequency can't be evaluated.
5. The antenna form shows the right rows per input, keeps the typed gain
   in gain mode without the Enter peak gain tick, shows the derived
   diameter, and round-trips the choice.
6. Parabolic and cosecant-squared antennas are unchanged.

Run from the repository root:

    python tests/check_stk_gaussian.py

Qt runs offscreen. Prints STK_GAUSSIAN_OK when every assert passes."""

import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from fgcore.antennas.patterns import beamwidths_deg, gain_dbi, gaussian_diameter_m, peak_gain_dbi  # noqa: E402
from fgcore.attachments.model import (  # noqa: E402
    GAUSSIAN_INPUT_BEAMWIDTH, GAUSSIAN_INPUT_DIAMETER, GAUSSIAN_INPUT_GAIN, MODEL_CSC2, MODEL_GAUSSIAN,
    MODEL_PARABOLIC, SIZE_PHYSICAL, AntennaSettings, antenna_field_errors, antenna_from_dict, antenna_to_dict,
)

STK_FREQUENCY_MHZ = 14500.0
STK_GAIN_DB, STK_BEAMWIDTH_DEG, STK_DIAMETER_M = 41.0376, 1.59733, 1.0


def stk(**kwargs) -> AntennaSettings:
    return AntennaSettings(model=MODEL_GAUSSIAN, efficiency=0.55, **kwargs)


def check_stk_numbers() -> None:
    cases = {
        GAUSSIAN_INPUT_BEAMWIDTH: stk(beamwidth_az_deg=STK_BEAMWIDTH_DEG, beamwidth_el_deg=STK_BEAMWIDTH_DEG),
        GAUSSIAN_INPUT_DIAMETER: stk(gaussian_input=GAUSSIAN_INPUT_DIAMETER, diameter_m=STK_DIAMETER_M),
        GAUSSIAN_INPUT_GAIN: stk(gaussian_input=GAUSSIAN_INPUT_GAIN, peak_gain_dbi=STK_GAIN_DB),
    }
    for name, antenna in cases.items():
        peak = peak_gain_dbi(antenna, STK_FREQUENCY_MHZ)
        width_az, width_el = beamwidths_deg(antenna, STK_FREQUENCY_MHZ)
        diameter = gaussian_diameter_m(antenna, STK_FREQUENCY_MHZ)
        assert abs(peak - STK_GAIN_DB) < 5e-4, (name, peak)
        assert abs(width_az - STK_BEAMWIDTH_DEG) < 2e-5 and width_az == width_el, (name, width_az, width_el)
        assert abs(diameter - STK_DIAMETER_M) < 1e-4, (name, diameter)


def check_beam_shape() -> None:
    antenna = stk(gaussian_input=GAUSSIAN_INPUT_DIAMETER, diameter_m=1.0)
    width = beamwidths_deg(antenna, STK_FREQUENCY_MHZ)[0]
    peak = peak_gain_dbi(antenna, STK_FREQUENCY_MHZ)
    edge = gain_dbi(antenna, 0.0, 0.0, width / 2.0, 0.0, STK_FREQUENCY_MHZ)
    assert abs((peak - edge) - 3.0103) < 1e-3, peak - edge


def check_old_files() -> None:
    data = antenna_to_dict(AntennaSettings(model=MODEL_GAUSSIAN, beamwidth_az_deg=3.0, beamwidth_el_deg=3.0))
    del data["gaussian_input"]                      # a file written before this feature
    old = antenna_from_dict(data)
    assert old.gaussian_input == GAUSSIAN_INPUT_BEAMWIDTH and not antenna_field_errors(old)
    new_peak = peak_gain_dbi(old, None)
    assert abs(new_peak - 10 * math.log10(32400.0 / 9.0)) < 1e-9
    assert abs(new_peak - 10 * math.log10(26000.0 / 9.0) - 0.9555) < 1e-3, "STK's constant is 0.96 dB above 26000"
    entered = AntennaSettings(model=MODEL_GAUSSIAN, peak_gain_dbi=33.0, beamwidth_az_deg=2.0, beamwidth_el_deg=4.0)
    assert peak_gain_dbi(entered, None) == 33.0 and beamwidths_deg(entered, None) == (2.0, 4.0)
    round_trip = antenna_from_dict(antenna_to_dict(stk(gaussian_input=GAUSSIAN_INPUT_GAIN, peak_gain_dbi=20.0)))
    assert round_trip.gaussian_input == GAUSSIAN_INPUT_GAIN and round_trip.peak_gain_dbi == 20.0


def check_validation() -> None:
    assert "gaussian_input" in antenna_field_errors(stk(gaussian_input="width"))
    assert "peak_gain_dbi" in antenna_field_errors(stk(gaussian_input=GAUSSIAN_INPUT_GAIN))
    assert not antenna_field_errors(stk(gaussian_input=GAUSSIAN_INPUT_GAIN, peak_gain_dbi=30.0))
    try:
        peak_gain_dbi(stk(gaussian_input=GAUSSIAN_INPUT_DIAMETER), None)
    except ValueError:
        pass
    else:
        raise AssertionError("a diameter with no frequency must not evaluate")
    assert gaussian_diameter_m(stk(), None) is None


def check_form() -> None:
    from fgcore.gui.widgets.attachment_forms import AntennaForm
    form = AntennaForm(airborne=False, targets=[("SUT", "sut")])
    form.model_combo.setCurrentIndex(form.model_combo.findData(MODEL_GAUSSIAN))
    form.frequency_spin.setValue(STK_FREQUENCY_MHZ)
    form._number_spins["efficiency"].setValue(0.55)
    assert not form._model_form.isRowVisible(form.size_combo)

    form.gaussian_combo.setCurrentIndex(form.gaussian_combo.findData(GAUSSIAN_INPUT_DIAMETER))
    form._number_spins["diameter_m"].setValue(1.0)
    assert form.visible_fields() == {"diameter_m", "efficiency", "floor_db"}
    assert form._model_form.isRowVisible(form.gaussian_combo)
    assert "Peak 41.0 dBi" in form.derived_label.text() and "1.6° az" in form.derived_label.text()
    assert form.settings().gaussian_input == GAUSSIAN_INPUT_DIAMETER

    form.gaussian_combo.setCurrentIndex(form.gaussian_combo.findData(GAUSSIAN_INPUT_GAIN))
    form.peak_gain_checkbox.setChecked(False)
    form._number_spins["peak_gain_dbi"].setValue(STK_GAIN_DB)
    assert form.visible_fields() == {"peak_gain_dbi", "efficiency", "floor_db"}
    assert form._number_spins["peak_gain_dbi"].isEnabled()
    assert not form._model_form.isRowVisible(form.peak_gain_checkbox)
    settings = form.settings()
    assert settings.peak_gain_dbi == round(STK_GAIN_DB, 1) and not form.validation_errors()
    assert "diameter 1.00 m" in form.derived_label.text(), form.derived_label.text()

    form.gaussian_combo.setCurrentIndex(form.gaussian_combo.findData(GAUSSIAN_INPUT_BEAMWIDTH))
    assert form.settings().peak_gain_dbi is None, "given by beamwidth, an unticked gain is derived"
    assert form._model_form.isRowVisible(form.peak_gain_checkbox)

    form.set_settings(settings)
    assert form.gaussian_combo.currentData() == GAUSSIAN_INPUT_GAIN and form.settings() == settings


def check_other_models_unchanged() -> None:
    dish = AntennaSettings(model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL, diameter_m=1.0, efficiency=0.6)
    wavelength = 299_792_458.0 / 9500e6
    assert abs(peak_gain_dbi(dish, 9500.0) - 10 * math.log10(0.6 * (math.pi / wavelength) ** 2)) < 1e-9
    csc2 = AntennaSettings(model=MODEL_CSC2, beamwidth_az_deg=2.0, beamwidth_el_deg=5.0)
    assert abs(peak_gain_dbi(csc2, None) - 10 * math.log10(26000.0 / 10.0)) < 1e-9
    assert beamwidths_deg(csc2, None) == (2.0, 5.0)


if __name__ == "__main__":
    _app = QApplication.instance() or QApplication(sys.argv)
    check_stk_numbers()
    check_beam_shape()
    check_old_files()
    check_validation()
    check_form()
    check_other_models_unchanged()
    print("STK_GAUSSIAN_OK")
