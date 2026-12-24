"""Checks the detailed RF settings of STK group C (spec
docs/superpowers/specs/2026-12-25-detailed-rf-design.md):

1. Model: every new field round-trips through the attachment dicts, old
   dicts (no new keys) load with None, bad values from a file are
   reported and never raise.

Run: python tests/check_detailed_rf.py  -> prints DETAILED_RF_OK
"""

import copy
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.attachments.model import (
    Attachment, AttachmentType, RadarSettings, ReceiverSettings, TransmitterSettings, attachment_from_dict,
    attachment_to_dict, default_radar_antenna, radar_field_errors, receiver_field_errors,
    transmitter_field_errors, validate_attachment_dict,
)
from fgcore.attachments.rf_detail import clutter_gamma_db, gains_losses_total, waveform_value
from fgcore.los.radar_presets import RADAR_PRESETS

PRESET = next(iter(RADAR_PRESETS))
RF = {"transmit_power_dbm": 90.0, "antenna_gain_dbi": 35.0, "frequency_mhz": 3000.0, "pulse_width_us": 1.0,
      "pri_us": 1000.0, "receiver_bandwidth_mhz": 1.0, "noise_figure_db": 3.0, "system_losses_db": 6.0}

WAVEFORM = {"n_pulses": 20, "pulses_auto": False, "dwell_ms": 40.0, "integration": "coherent", "swerling": 3,
            "pfa": 1e-6, "prf_input": "range", "pw_input": "duty"}
CLUTTER = {"ground": "woods", "gamma_db": None, "cancellation_db": 30.0}
POL = {"type": "linear", "tilt_deg": 90.0, "floor_db": -40.0}
ROWS = [{"name": "Radome", "db": -1.5}, {"name": "LNA", "db": 2.0}]

# 1. Round trip: radar, transmitter, receiver, antenna back lobe.
radar = Attachment(AttachmentType.RADAR, "R1", radar=RadarSettings(
    PRESET, dict(RF), replace(default_radar_antenna(), back_lobe_dbi=-10.0), None,
    waveform=dict(WAVEFORM), clutter=dict(CLUTTER), polarization=dict(POL), gains_losses=copy.deepcopy(ROWS)))
assert radar_field_errors(radar.radar) == {}, radar_field_errors(radar.radar)
data = attachment_to_dict(radar)
assert validate_attachment_dict(data, "r") == [], validate_attachment_dict(data, "r")
back = attachment_from_dict(data)
assert back.radar.waveform == WAVEFORM and back.radar.clutter == CLUTTER
assert back.radar.polarization == POL and back.radar.gains_losses == ROWS
assert back.radar.antenna.back_lobe_dbi == -10.0
data["radar"]["gains_losses"][0]["db"] = -99.0                    # the dict and the settings share nothing
assert back.radar.gains_losses[0]["db"] == -1.5 and radar.radar.gains_losses[0]["db"] == -1.5

tx = Attachment(AttachmentType.TRANSMITTER, "T1", transmitter=TransmitterSettings(
    polarization={"type": "rhc"}, gains_losses=[{"name": "Cable", "db": -2.0}]))
rx = Attachment(AttachmentType.RECEIVER, "X1", receiver=ReceiverSettings(
    polarization={"type": "lhc", "floor_db": -30.0}, gains_losses=[]))
for item, settings_key in ((tx, "transmitter"), (rx, "receiver")):
    item_data = attachment_to_dict(item)
    assert validate_attachment_dict(item_data, "c") == [], validate_attachment_dict(item_data, "c")
    restored = getattr(attachment_from_dict(item_data), settings_key)
    assert restored.polarization == getattr(item, settings_key).polarization
    assert restored.gains_losses == getattr(item, settings_key).gains_losses
print("ok group C fields round-trip")

# Old dicts (no group C keys) load as None, and an unset radar writes no new keys.
plain = Attachment(AttachmentType.RADAR, "R0", radar=RadarSettings(PRESET, dict(RF)))
plain_data = attachment_to_dict(plain)
assert not {"waveform", "clutter", "polarization", "gains_losses"} & set(plain_data["radar"])
plain_back = attachment_from_dict(plain_data)
assert (plain_back.radar.waveform, plain_back.radar.clutter, plain_back.radar.polarization,
        plain_back.radar.gains_losses) == (None, None, None, None)
old_tx = attachment_to_dict(Attachment(AttachmentType.TRANSMITTER, "T0", transmitter=TransmitterSettings()))
del old_tx["transmitter"]["polarization"], old_tx["transmitter"]["gains_losses"]
assert validate_attachment_dict(old_tx, "t") == []
assert attachment_from_dict(old_tx).transmitter.polarization is None
print("ok old dicts load with the group C fields unset")

# Partial dicts take the defaults; helpers.
assert waveform_value({"n_pulses": 5}, "swerling") == 1 and waveform_value(None, "n_pulses") == 1
assert clutter_gamma_db({"ground": "desert"}) == -20.0 and clutter_gamma_db({"gamma_db": -7.0}) == -7.0
assert gains_losses_total(ROWS) == 0.5 and gains_losses_total(None) == 0.0

# 2. Bad values from a file: reported, never raised.
BAD = [
    ("waveform", "text"), ("waveform", {"n_pulses": 0}), ("waveform", {"n_pulses": 2.5}),
    ("waveform", {"swerling": 7}), ("waveform", {"pfa": 0.5}), ("waveform", {"integration": "magic"}),
    ("waveform", {"pulses_auto": "yes"}), ("waveform", {"dwell_ms": float("nan")}),
    ("waveform", {"prf_input": "x"}), ("clutter", {"ground": "moon"}), ("clutter", {"cancellation_db": 200}),
    ("clutter", {"gamma_db": "loud"}), ("polarization", {"type": "elliptic"}),
    ("polarization", {"tilt_deg": 180}), ("polarization", {"floor_db": 5}), ("polarization", []),
    ("gains_losses", {"a": 1}), ("gains_losses", [{"name": "x" * 41, "db": 1}]),
    ("gains_losses", [{"name": "ok", "db": 1e9}]), ("gains_losses", [{"name": "ok"}]),
    ("gains_losses", [{"name": "ok", "db": True}]), ("gains_losses", [{"name": "r", "db": 0}] * 21),
]
for key, value in BAD:
    bad = attachment_to_dict(plain)
    bad["radar"][key] = value
    assert validate_attachment_dict(bad, "f"), (key, value)
    for kind, settings_key in (("transmitter", "transmitter"), ("receiver", "receiver")):
        if key in ("polarization", "gains_losses"):
            comm = attachment_to_dict(tx if kind == "transmitter" else rx)
            comm[settings_key][key] = value
            assert validate_attachment_dict(comm, "f"), (kind, key, value)
bad_antenna = attachment_to_dict(radar)
bad_antenna["radar"]["antenna"]["back_lobe_dbi"] = "deep"
assert validate_attachment_dict(bad_antenna, "f")
bad_antenna["radar"]["antenna"]["back_lobe_dbi"] = 99.0
assert validate_attachment_dict(bad_antenna, "f")
assert transmitter_field_errors(TransmitterSettings(polarization={"type": "x"}))
assert receiver_field_errors(ReceiverSettings(gains_losses="x"))
print("ok bad group C values rejected without raising")

print("DETAILED_RF_OK")
