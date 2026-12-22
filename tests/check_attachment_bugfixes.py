"""Regression checks for nine attachment-settings bugs (bug hunt B):

1. an owner whose every ESM receiver failed (its maths raised) falls back
   to the RWR model instead of hearing nothing;
2. a transmitter, receiver or ESM linked to an Antenna uses that
   Antenna's body mask, like a radar;
3. deleting an Antenna, Save to Library and paste keep the body mask a
   linked attachment was using;
4. Radar Properties shows a linked antenna at the frequency detection
   uses for it;
5. opening a radar with real RF values and a pattern antenna keeps the
   stored rf antenna_gain_dbi;
6. CSV pattern import accepts files listing both ends of the azimuth wrap
   (gains equal to within 0.01 dB, as rounded files give);
7. Receiver Properties shows its antenna at the frequency the link / ESM
   maths uses;
8. the Radar Performance page clears while the form is invalid;
9. sensor and antenna forms don't clamp values the validator accepts.

Run from the repository root:

    python tests/check_attachment_bugfixes.py

Qt runs offscreen and every MainWindow gets a temporary database (never
the real flightgear_logs.sqlite3). Each bug is one function; the script
runs them in order, stops at the first failing assert and prints
ATTACHMENT_BUGFIXES_OK when all pass. Plain asserts, no test framework."""

import math
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from fgcore.antennas.patterns import peak_gain_dbi  # noqa: E402
from fgcore.attachments.model import (  # noqa: E402
    MODEL_GAUSSIAN, MODEL_ISOTROPIC, MODEL_PARABOLIC, MODEL_SECTOR, POINT_SPINNING, RF_FIELD_NAMES, ROLE_ESM,
    SCAN_FIXED, SIZE_PHYSICAL, AntennaSettings, Attachment, AttachmentType, RadarSettings, ReceiverSettings,
    SensorSettings, TransmitterSettings, antenna_field_errors, default_antenna, default_radar_antenna,
    sensor_field_errors,
)
from fgcore.los.attachment_detection import EndState, effective_body_mask  # noqa: E402
from fgcore.los.body_mask import BodyMask  # noqa: E402
from fgcore.los.radar_presets import RADAR_PRESETS  # noqa: E402
from fgcore.mapping.models import MarkerKind  # noqa: E402

app = QApplication.instance() or QApplication([])
_temp_dir = tempfile.TemporaryDirectory()
_main = None


def _all_blocked(source: str = "custom") -> BodyMask:
    """A body mask that blocks every direction."""
    return BodyMask(source, (0.0, 0.0, 0.0), np.ones((181, 360), dtype=bool))


def _main_window():
    """One MainWindow on a temporary database, shared by bugs 1 and 3."""
    global _main
    if _main is None:
        import fgcore.gui.main_window as mw
        _main = mw.MainWindow(db_path=str(Path(_temp_dir.name) / "bugfixes.sqlite3"))
    return _main


# Two placed owners 5.5 km apart: the SUT (None) and platform 7.
_OWNERS = {None: EndState(12.9, 77.6, 1000.0, 0.0, True), 7: EndState(12.95, 77.6, 1000.0, None, False)}


def bug1_failed_esm_falls_back_to_rwr() -> None:
    import fgcore.comms.esm as esm_mod
    main = _main_window()
    radar = Attachment(AttachmentType.RADAR, "Radar 1", radar=RadarSettings("Fire-control radar",
                       antenna=default_radar_antenna()), id=9010, owner_marker_id=7)
    esm = Attachment(AttachmentType.RECEIVER, "ESM", receiver=ReceiverSettings(role=ROLE_ESM), id=9011,
                     owner_marker_id=None)
    saved = main._attachments_by_owner
    main._attachments_by_owner = {None: [esm], 7: [radar]}
    try:
        heard = main._update_comm_links(_OWNERS[None], {7: _OWNERS[7]}, _OWNERS, lambda a, b: True, 0.0)
        assert None in heard, "a working ESM receiver gives its owner a heard set (it replaces the RWR model)"
        real = esm_mod.free_space_path_loss_db

        def boom(*_args, **_kwargs):
            raise ValueError("values the maths can't take")
        esm_mod.free_space_path_loss_db = boom
        try:
            heard = main._update_comm_links(_OWNERS[None], {7: _OWNERS[7]}, _OWNERS, lambda a, b: True, 0.0)
        finally:
            esm_mod.free_space_path_loss_db = real
        assert esm.id not in main._link_tick.esm, "the failed ESM receiver is left out of the hits"
        assert None not in heard, f"an owner whose only ESM failed must fall back to the RWR model, got {heard}"
    finally:
        main._attachments_by_owner = saved


def bug2_comm_and_esm_use_linked_antenna_mask() -> None:
    from fgcore.comms.esm import evaluate_esm
    from fgcore.comms.links import evaluate_links
    mask = _all_blocked()
    ant = Attachment(AttachmentType.ANTENNA, "Ant", antenna=AntennaSettings(model=MODEL_ISOTROPIC), id=1,
                     owner_marker_id=None, body_mask=mask)
    tx = Attachment(AttachmentType.TRANSMITTER, "Tx", transmitter=TransmitterSettings(
        model="complex", antenna=None, antenna_link="Ant"), id=2, owner_marker_id=None)
    rx = Attachment(AttachmentType.RECEIVER, "Rx", receiver=ReceiverSettings(), id=3, owner_marker_id=7)
    assert effective_body_mask(tx, [ant, tx]) is mask, "a transmitter linked to an Antenna uses its mask"
    result = evaluate_links(_OWNERS, {None: [ant, tx], 7: [rx]}, lambda a, b: True, 0.0).results[3]
    assert result.hops[-1].body_blocked and result.status == "Down", (result.status, result.reason)
    # An ESM linked to the masked Antenna hears nothing; without the mask it hears the radar.
    radar = Attachment(AttachmentType.RADAR, "Radar 1", radar=RadarSettings("Fire-control radar",
                       antenna=default_radar_antenna()), id=10, owner_marker_id=7)
    esm = Attachment(AttachmentType.RECEIVER, "ESM", receiver=ReceiverSettings(
        role=ROLE_ESM, model="complex", antenna=None, antenna_link="Ant"), id=11, owner_marker_id=None)
    by_owner = {None: [ant, esm], 7: [radar]}
    assert effective_body_mask(esm, by_owner[None]) is mask, "an ESM linked to an Antenna uses its mask"
    link_tick = evaluate_links(_OWNERS, by_owner, lambda a, b: True, 0.0)
    hits = evaluate_esm(_OWNERS, by_owner, lambda a, b: True, 0.0, link_tick, lambda r, ro, eo: 100.0,
                        lambda a: a.name)
    assert hits[esm.id] == [], "the linked Antenna's mask hides the radar from the ESM"
    open_ant = Attachment(AttachmentType.ANTENNA, "Ant", antenna=AntennaSettings(model=MODEL_ISOTROPIC), id=1,
                          owner_marker_id=None)
    by_owner[None] = [open_ant, esm]
    hits = evaluate_esm(_OWNERS, by_owner, lambda a, b: True, 0.0, link_tick, lambda r, ro, eo: 100.0,
                        lambda a: a.name)
    assert [hit.attachment_id for hit in hits[esm.id]] == [radar.id], "unmasked, the ESM hears the radar"


def bug3_embedding_keeps_antenna_mask() -> None:
    main = _main_window()
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "Site A", 50.0, 10.0, None, None, None, None, None)
    main._on_emitter_added(13.3, 77.8, MarkerKind.EMITTER_STATIC, "Site B", 50.0, 10.0, None, None, None, None, None)
    site_a, site_b = (next(m.id for m in main._marker_store.load_all() if m.name == name)
                      for name in ("Site A", "Site B"))
    store = main._marker_store
    dish = store.add_attachment(Attachment(AttachmentType.ANTENNA, "Dish", antenna=default_antenna(),
                                           owner_marker_id=site_a, body_mask=_all_blocked("preset:x")))
    radar = store.add_attachment(Attachment(AttachmentType.RADAR, "Radar 1", radar=RadarSettings(
        "Fire-control radar", None, None, "Dish"), owner_marker_id=site_a))
    main._reload_attachments()
    radar = main._attachment_by_id(radar.id)
    assert effective_body_mask(radar, main._attachments_by_owner[site_a]).source == "preset:x"
    # Save to Library: the written copy embeds the antenna and keeps its mask.
    library = main._library_copy(radar)
    assert library.radar.antenna_link is None and library.body_mask is not None, "Save to Library keeps the mask"
    assert library.body_mask.source == "preset:x" and library.body_mask.blocked.all()
    # Paste onto an owner without "Dish": the pasted radar embeds it and keeps its mask.
    main._copy_attachment(radar.id)
    main._paste_attachment(site_b)
    pasted = next(a for a in main._attachments_by_owner[site_b] if a.type is AttachmentType.RADAR)
    assert pasted.radar.antenna_link is None, "the paste embedded the antenna"
    assert pasted.body_mask is not None and pasted.body_mask.source == "preset:x", "paste keeps the mask"
    # Delete the Antenna: the radar embeds a copy and keeps the mask it was using.
    main._remove_attachment(dish.id)
    after = main._attachment_by_id(radar.id)
    assert after.radar.antenna_link is None and after.radar.antenna is not None
    assert after.body_mask is not None and after.body_mask.source == "preset:x", "deleting the Antenna keeps its mask"
    assert after.body_mask.blocked.all()


def _linked_dish() -> AntennaSettings:
    return AntennaSettings(model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL, diameter_m=1.0, efficiency=0.6,
                           frequency_mhz=3000.0)


def bug4_radar_linked_antenna_frequency() -> None:
    from fgcore.gui.widgets.attachment_forms import RadarForm
    linked = _linked_dish()
    form = RadarForm(airborne=False, antenna_targets=[("SUT", "sut")], antenna_choices=lambda: ["Dish"],
                     resolve_antenna_name=lambda n: linked if n == "Dish" else None)
    form.set_settings(RadarSettings("Fire-control radar", None, None, "Dish"))
    expected = peak_gain_dbi(linked, 3000.0)   # detection: antenna_frequency_mhz = the antenna's own 3000 MHz
    assert abs(form.antenna_gain_spin.value() - expected) < 0.06, (form.antenna_gain_spin.value(), expected)
    assert f"Peak {expected:.1f} dBi" in form.linked_label.text(), form.linked_label.text()


def bug5_radar_open_keeps_rf_gain() -> None:
    from fgcore.gui.widgets.attachment_forms import RadarForm
    preset = RADAR_PRESETS["Fire-control radar"]
    rf = {key: getattr(preset, key) for key in RF_FIELD_NAMES}
    rf["antenna_gain_dbi"] = 30.0
    form = RadarForm(airborne=False, antenna_targets=[("SUT", "sut")], antenna_choices=lambda: [],
                     resolve_antenna_name=lambda n: None)
    form.set_settings(RadarSettings("Fire-control radar", rf, default_radar_antenna(), None))
    assert form.settings().rf["antenna_gain_dbi"] == 30.0, form.settings().rf["antenna_gain_dbi"]
    assert not form.antenna_gain_spin.isEnabled(), "a pattern antenna still drives the shown gain"
    antenna_form = form.antenna_form
    antenna_form.model_combo.setCurrentIndex(antenna_form.model_combo.findData(MODEL_SECTOR))
    assert form.antenna_gain_spin.isEnabled() and form.antenna_gain_spin.value() == 30.0
    assert form.settings().rf["antenna_gain_dbi"] == 30.0, "switching to Sector shows the stored gain again"
    form.antenna_gain_spin.setValue(25.0)   # a user edit is kept
    antenna_form.model_combo.setCurrentIndex(antenna_form.model_combo.findData(MODEL_GAUSSIAN))
    assert form.settings().rf["antenna_gain_dbi"] == 25.0


def bug6_csv_closed_circle_import() -> None:
    from fgcore.antennas.pattern_files import PatternFileError, read_csv

    def write(name: str, rows: list[str], header: str = "az_deg,gain_dbi") -> str:
        path = os.path.join(_temp_dir.name, name)
        with open(path, "w") as handle:
            handle.write(header + "\n" + "\n".join(rows) + "\n")
        return path

    def rows_for(azimuths) -> list[str]:
        return [f"{a},{10 * math.cos(math.radians(a)):.2f}" for a in azimuths]

    assert len(read_csv(write("a.csv", rows_for(range(0, 361, 10))))["az"]) == 36
    assert len(read_csv(write("b.csv", rows_for(range(-180, 181, 10))))["az"]) == 36
    grid = read_csv(write("g.csv", [f"{a},{e},0" for a in range(0, 361, 90) for e in (-10, 0, 10)], "az,el,gain"))
    assert len(grid["az"]) == 4 and len(grid["el"]) == 3
    # The two wrap ends written with rounding (0.001 dB apart) are one row; the first row's gain is kept.
    assert read_csv(write("round.csv", ["0,10.0", "90,3", "180,0", "270,3", "360,10.001"]))["gain"][2] == 10.0
    for name, rows in (("differ.csv", ["0,1", "90,2", "360,5"]), ("dup.csv", ["0,1", "90,2", "0,1"]),
                       ("near.csv", ["0,1", "90,2", "360,1.02"])):
        try:
            read_csv(write(name, rows))
        except PatternFileError as error:
            assert "appears twice" in str(error), error
        else:
            raise AssertionError(f"{name}: a repeated azimuth that isn't an equal wrap end must still fail")


def bug7_receiver_antenna_frequency() -> None:
    from fgcore.gui.widgets.comm_forms import ReceiverForm
    dish = AntennaSettings(model=MODEL_PARABOLIC, size_mode=SIZE_PHYSICAL, diameter_m=1.0, efficiency=0.6)
    at_10ghz = f"Peak {peak_gain_dbi(dish, 10000.0):.1f} dBi"
    # ESM 8-12 GHz: shown at the band centre, 10 GHz (not the hidden 1000 MHz Auto centre).
    esm_form = ReceiverForm(False, [("SUT", "sut")], lambda: [], lambda n: None, lambda: [])
    esm_form.set_settings(ReceiverSettings(role=ROLE_ESM, model="complex", antenna=dish, esm_min_mhz=8000.0,
                                           esm_max_mhz=12000.0))
    summary = esm_form.antenna_editor.antenna_form.derived_label.text()
    assert at_10ghz in summary, f"ESM 8-12 GHz: the band centre 10 GHz, got {summary}"
    # A named link: shown at the transmitter's frequency (the 4th item of transmitter_choices).
    form = ReceiverForm(False, [("SUT", "sut")], lambda: [], lambda n: None,
                        lambda: [("P / Tx", "marker:5", "Tx", 10000.0)])
    form.set_settings(ReceiverSettings(antenna=dish, frequency_mhz=1000.0, model="complex",
                                       link_from={"owner": "marker:5", "name": "Tx"}))
    summary = form.antenna_editor.antenna_form.derived_label.text()
    assert at_10ghz in summary, f"named link: the transmitter's 10 GHz, got {summary}"
    form.set_settings(ReceiverSettings(antenna=dish, frequency_mhz=1000.0, model="complex"))
    summary = form.antenna_editor.antenna_form.derived_label.text()
    assert f"Peak {peak_gain_dbi(dish, 1000.0):.1f} dBi" in summary, f"Auto: the Auto centre, got {summary}"


def bug8_performance_clears_when_invalid() -> None:
    from fgcore.attachments.model import default_attachment
    from fgcore.gui.widgets.attachment_property_pages import build_radar_properties_window
    attachment = default_attachment(AttachmentType.RADAR, None, None, [])
    attachment.id = 1
    window = build_radar_properties_window(attachment, "P1", False, "SUT", 5.0, lambda a: True,
                                           antenna_targets=[("SUT", "sut")], antenna_choices=lambda: [],
                                           resolve_antenna_name=lambda n: None)
    form, panel = window.attachment_form, window.performance_panel
    form.enable_rf_checkbox.setChecked(True)
    assert panel.values["prf"] not in ("", "--") and panel.values["range_pd50"] not in ("", "--")
    form.pulse_width_spin.setValue(900.0)
    form.pri_spin.setValue(800.0)   # PRI shorter than the pulse: invalid
    assert form.validation_errors()
    assert panel.values["prf"] == "--" and panel.values["duty"] == "--", panel.values
    assert panel.values["range_pd50"] == "--" and panel.values["range_pd90"] == "--", panel.values
    form.pri_spin.setValue(2000.0)  # valid again: the figures come back
    assert panel.values["prf"] == "500.0 Hz", panel.values["prf"]
    window.reject()


def bug9_forms_keep_valid_values() -> None:
    from fgcore.gui.widgets.attachment_forms import AntennaForm, SensorForm
    sensor = SensorSettings(pointing=POINT_SPINNING, spin_rate_deg_s=1000.0, min_range_km=6000.0, max_range_km=8000.0)
    assert sensor_field_errors(sensor) == {}
    form = SensorForm(False, [("SUT", "sut")])
    form.set_settings(sensor)
    out = form.settings()
    assert (out.spin_rate_deg_s, out.min_range_km, out.max_range_km) == (1000.0, 6000.0, 8000.0), out
    errors = {key: message for key, message in form.validation_errors().items() if key != "name"}
    assert errors == {}, errors
    antenna = AntennaSettings(model=MODEL_GAUSSIAN, az_deg=400.0, scan=SCAN_FIXED)
    assert antenna_field_errors(antenna) == {}
    antenna_form = AntennaForm(False, [("SUT", "sut")])
    antenna_form.set_settings(antenna)
    assert antenna_form.settings().az_deg == 40.0, antenna_form.settings().az_deg   # 400 deg = 40 deg, same direction
    antenna_form.set_settings(replace(antenna, az_deg=-170.0))
    assert antenna_form.settings().az_deg == -170.0, "an in-range azimuth is kept as written"


BUGS = [
    bug1_failed_esm_falls_back_to_rwr, bug2_comm_and_esm_use_linked_antenna_mask, bug3_embedding_keeps_antenna_mask,
    bug4_radar_linked_antenna_frequency, bug5_radar_open_keeps_rf_gain, bug6_csv_closed_circle_import,
    bug7_receiver_antenna_frequency, bug8_performance_clears_when_invalid, bug9_forms_keep_valid_values,
]


def _close_main() -> None:
    if _main is not None:
        _main._set_scenario_modified(False)
        _main.close()


if __name__ == "__main__":
    try:
        for bug in BUGS:
            bug()
            print(f"{bug.__name__}: ok")
    finally:
        _close_main()
    print("ATTACHMENT_BUGFIXES_OK")
