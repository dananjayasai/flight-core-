"""Checks the detailed RF settings of STK group C (spec
docs/superpowers/specs/2026-12-25-detailed-rf-design.md):

1. Model: every new field round-trips through the attachment dicts, old
   dicts (no new keys) load with None, bad values from a file are
   reported and never raise.

Run: python tests/check_detailed_rf.py  -> prints DETAILED_RF_OK
"""

import copy
import math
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


def close_enough(a, b, tol=1e-9):
    return abs(a - b) <= tol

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
    ("clutter", {"ground": ["farmland"]}), ("clutter", {"ground": {"a": 1}}), ("waveform", {"dwell_ms": 10 ** 400}),
    ("polarization", {"tilt_deg": 10 ** 400}), ("gains_losses", [{"name": "big", "db": 10 ** 400}]),
    ("waveform", {"integration": ["coherent"]}), ("polarization", {"type": {"x": 1}}),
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

# 3. Radar detection: unset = exactly today's numbers; integration and
# gains/losses move the detection range the way the radar equation says.
from fgcore.attachments.model import SCAN_ROTATING
from fgcore.comms.jamming import burn_through_km
from fgcore.los import attachment_detection as ad
from fgcore.los.detection import compute_detection_probability, compute_detection_probability_from_rf
from fgcore.los.engine import AccessReading
from fgcore.los.pulse_integration import Detector
from fgcore.los.rcs_presets import RCS_PRESETS
from fgcore.mapping.geo import destination_point_deg

rcs_preset = next(iter(RCS_PRESETS.values()))
site = ad.EndState(12.0, 77.0, 30.0, None, False)
pfa = RADAR_PRESETS[PRESET].pfa
for range_km in (5.0, 40.0, 150.0):
    lat, lon = destination_point_deg(12.0, 77.0, 0.0, range_km)
    target = ad.EndState(lat, lon, 3000.0, 180.0, True)
    reading = AccessReading(True, 1.0, 0.0, range_km)
    rcs_m2 = ad.rcs_toward(rcs_preset, target, site)
    rf_radar = Attachment(AttachmentType.RADAR, "RF", radar=RadarSettings(PRESET, dict(RF)))
    expected, signal = compute_detection_probability_from_rf(range_km, rcs_m2, pfa, *(RF[k] for k in (
        "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "receiver_bandwidth_mhz", "noise_figure_db",
        "system_losses_db")))
    got = ad.radar_detects(rf_radar, site, target, rcs_preset, reading)
    assert got.pd == expected and got.signal_dbm == signal, (range_km, got.pd, expected)
    abstract = Attachment(AttachmentType.RADAR, "AB", radar=RadarSettings(PRESET))
    expected = compute_detection_probability(range_km, rcs_m2, ad._radar_k(PRESET), pfa)
    assert ad.radar_detects(abstract, site, target, rcs_preset, reading).pd == expected
print("ok unset radars give exactly today's Pd")

base = RadarSettings(PRESET, dict(RF), default_radar_antenna())
integrated = replace(base, waveform={"n_pulses": 16})
r_base, r_int = ad.range_at_pd(base, 5.0, 0.5), ad.range_at_pd(integrated, 5.0, 0.5)
assert r_int > r_base * 1.3, (r_base, r_int)
for settings in (base, integrated, replace(base, waveform={"n_pulses": 8, "swerling": 0, "integration": "coherent"})):
    for pd in (0.1, 0.5, 0.9):
        assert abs(ad.pd_at_range(settings, 5.0, ad.range_at_pd(settings, 5.0, pd)) - pd) < 1e-6, (settings.waveform, pd)
print(f"ok 16 pulses raise the 50% range from {r_base:.1f} to {r_int:.1f} km, and range/Pd agree")

boosted = replace(base, gains_losses=[{"name": "LNA", "db": 4.0}])
assert abs(ad.range_at_pd(boosted, 5.0, 0.5) / r_base - 10 ** (4.0 / 40.0)) < 1e-9
abstract_settings = RadarSettings(PRESET)
assert abs(ad.range_at_pd(replace(abstract_settings, gains_losses=[{"name": "x", "db": -4.0}]), 5.0, 0.5)
           / ad.range_at_pd(abstract_settings, 5.0, 0.5) - 10 ** (-4.0 / 40.0)) < 1e-9
print("ok gains and losses scale the range by 10^(dB/40)")

# Auto pulses: a 10 s rotating antenna; abstract radars fall back to n_pulses.
rotating = replace(default_radar_antenna(), scan=SCAN_ROTATING, scan_period_s=10.0)
auto = replace(base, antenna=rotating, waveform={"pulses_auto": True, "n_pulses": 3})
from fgcore.antennas.patterns import beamwidths_deg
expected_n = int(beamwidths_deg(rotating, RF["frequency_mhz"])[0] / 36.0 * 1e6 / RF["pri_us"])
assert ad.detector_for(auto, rotating).n == max(1, expected_n), (ad.detector_for(auto, rotating).n, expected_n)
assert ad.detector_for(replace(auto, rf=None), rotating).n == 3
assert ad.detector_for(replace(base, waveform={"pfa": 1e-9}), base.antenna).pfa == 1e-9
assert ad.detector_for(base, base.antenna) == Detector(pfa)
print("ok auto pulses and Pfa override")

# Burn-through with integration reaches further than a single pulse.
single = burn_through_km(2.0, 50.0, 20.0, 0.0, 1e-6)
multi = burn_through_km(2.0, 50.0, 20.0, 0.0, 1e-6, Detector(1e-6, 16))
assert single is not None and multi is not None and multi > single, (single, multi)
assert burn_through_km(2.0, 50.0, 20.0, 0.0, 1e-6, Detector(1e-6)) == single
print("ok burn-through uses the radar's pulses")

# 4. Links: polarization and extra gains/losses move the hop budget, the
# jamming and what an ESM hears; unset changes nothing; the report shows them.
from fgcore.attachments.model import ROLE_ESM, ROLE_JAMMER
from fgcore.comms.esm import evaluate_esm
from fgcore.comms.jamming import JammerSource, jamming_in_band
from fgcore.comms.links import evaluate_links
from fgcore.comms.report import link_budget_text
from fgcore.los.rf_environment import polarization_loss_db

ids = iter(range(500, 900))
always = lambda a, b: True


def comm(kind, owner, name, **kw):
    """A transmitter or receiver attachment on owner."""
    if kind == "tx":
        return Attachment(AttachmentType.TRANSMITTER, name, transmitter=TransmitterSettings(**kw),
                          id=next(ids), owner_marker_id=owner)
    return Attachment(AttachmentType.RECEIVER, name, receiver=ReceiverSettings(**kw), id=next(ids),
                      owner_marker_id=owner)


def ground(km):
    lat, lon = destination_point_deg(13.0, 77.5, 90.0, km)
    return ad.EndState(lat, lon, 10.0, None, False)


owners = {1: ground(0.0), 2: ground(40.0)}
LINK = {"owner": "marker:1", "name": "Tx"}


def hop_for(tx_kw, rx_kw):
    sender = comm("tx", 1, "Tx", **tx_kw)
    receiver = comm("rx", 2, "Rx", link_from=dict(LINK), **rx_kw)
    result = evaluate_links(owners, {1: [sender], 2: [receiver]}, always, 0.0).results[receiver.id]
    return result, result.hops[0]


plain_result, plain = hop_for({}, {})
assert plain.pol_loss_db == 0.0 and plain.extra_db == 0.0
pol_result, polarized = hop_for({"polarization": {"type": "linear", "tilt_deg": 0.0}, "gains_losses": [{"name": "Cable", "db": -2.0}]},
                                {"polarization": {"type": "linear", "tilt_deg": 60.0}, "gains_losses": [{"name": "LNA", "db": 5.0}]})
expected_pol = polarization_loss_db({"type": "linear", "tilt_deg": 0.0}, {"type": "linear", "tilt_deg": 60.0})
assert close_enough(polarized.pol_loss_db, expected_pol) and polarized.extra_db == 3.0
shift = 3.0 - expected_pol
assert close_enough(polarized.rip_dbm - plain.rip_dbm, shift) and close_enough(polarized.cn0_dbhz - plain.cn0_dbhz, shift)
report = link_budget_text("Rx", pol_result, lambda owner, aid: str(aid))
assert "Polarization loss" in report and "Extra gains and losses" in report and "+3.00 dB" in report
assert "Polarization loss" not in link_budget_text("Rx", plain_result, lambda owner, aid: str(aid))
print(f"ok hop budget: polarization {expected_pol:.2f} dB loss, +3 dB extras, report lines")

# Jamming: a vertical jammer against a horizontal victim is cut to the floor.
source = JammerSource(1, 7, 0.0, 0.0, 30.0, 60.0, 3000.0, 10.0, polarization={"type": "linear", "tilt_deg": 90.0})
flat = jamming_in_band([source], 3000.0, 1.0, lambda az, el: 0.0)
cut = jamming_in_band([source], 3000.0, 1.0, lambda az, el: 0.0, {"type": "linear", "tilt_deg": 0.0, "floor_db": -30.0})
assert close_enough(flat.j_dbm - cut.j_dbm, 30.0)
jam = comm("tx", 3, "Jam", role=ROLE_JAMMER, eirp_dbm=60.0, frequency_mhz=10000.0, gains_losses=[{"name": "x", "db": -6.0}],
           polarization={"type": "rhc"})
jam_owners = {1: ground(0.0), 3: ground(20.0)}
from fgcore.comms.links import _Evaluator
sources = _Evaluator(jam_owners, {1: [], 3: [jam]}, always, 0.0).jammer_sources(1)
assert sources[0].erp_dbm == 54.0 and sources[0].polarization == {"type": "rhc"}
print("ok jamming: polarization against the victim, jammer extras in its ERP")

# ESM: mismatch and the ESM's own extras change the power heard.
esm_plain = comm("rx", 1, "ESM", role=ROLE_ESM, esm_min_mhz=9000.0, esm_max_mhz=11000.0, sensitivity_dbm=-150.0)
esm_pol = comm("rx", 1, "ESM2", role=ROLE_ESM, esm_min_mhz=9000.0, esm_max_mhz=11000.0, sensitivity_dbm=-150.0,
               polarization={"type": "linear", "tilt_deg": 0.0}, gains_losses=[{"name": "y", "db": 1.0}])
atts = {1: [esm_plain, esm_pol], 3: [jam]}
hits = evaluate_esm(jam_owners, atts, always, 0.0, evaluate_links(jam_owners, atts, always, 0.0),
                    lambda radar, owner, esm_owner: None, lambda attachment: attachment.name)
heard_plain, heard_pol = hits[esm_plain.id][0].power_dbm, hits[esm_pol.id][0].power_dbm
assert close_enough(heard_plain - heard_pol, 10 * math.log10(2) - 1.0), (heard_plain, heard_pol)
print("ok ESM hears polarization and its own extras")

# 5. Back lobe: an absolute back-lobe gain replaces "peak - floor_db" behind the antenna.
from fgcore.antennas.patterns import floor_depth_db, gain_dbi, pattern_cuts, peak_gain_dbi
dish = replace(default_radar_antenna(), model="gaussian", gaussian_input="beamwidth", beamwidth_az_deg=3.0,
               beamwidth_el_deg=3.0)
peak = peak_gain_dbi(dish, 3000.0)
assert floor_depth_db(dish, 3000.0) == dish.floor_db
assert close_enough(gain_dbi(dish, 0.0, 0.0, 180.0, 0.0, 3000.0), peak - dish.floor_db)
backed = replace(dish, back_lobe_dbi=-5.0)
assert close_enough(floor_depth_db(backed, 3000.0), peak + 5.0)
assert close_enough(gain_dbi(backed, 0.0, 0.0, 180.0, 0.0, 3000.0), -5.0)
assert close_enough(gain_dbi(backed, 0.0, 0.0, 0.0, 0.0, 3000.0), peak)            # the main lobe is untouched
assert floor_depth_db(replace(dish, back_lobe_dbi=peak + 10.0), 3000.0) == 0.0         # never above the peak
assert min(value for _angle, value in pattern_cuts(backed, 3000.0)["az"]) >= -(peak + 5.0) - 1e-9
print("ok absolute back lobe")

# 6. Rain and ground clutter (part 2).
from fgcore.los.rf_environment import RfEnvironment, rain_loss_db
from fgcore.mapping.scenario import build_scenario_dict, validate_scenario_dict
from fgcore.mapping.scenario_info import ScenarioInfo, scenario_info_from_dict, scenario_meta_dict

env = RfEnvironment(50.0, 5.0)
lat, lon = destination_point_deg(12.0, 77.0, 0.0, 40.0)
high_target = ad.EndState(lat, lon, 3000.0, 180.0, True)
reading = AccessReading(True, 1.0, 0.0, 40.0)
x_band = dict(RF, frequency_mhz=10000.0)
radar = Attachment(AttachmentType.RADAR, "X", radar=RadarSettings(PRESET, x_band))
dry = ad.radar_detects(radar, site, high_target, rcs_preset, reading)
wet = ad.radar_detects(radar, site, high_target, rcs_preset, reading, env=env)
rain_db = 2.0 * rain_loss_db(env, 10000.0, 40.0, site.height_m, high_target.height_m)
assert rain_db > 1.0 and close_enough(dry.signal_dbm - wet.signal_dbm, rain_db, 1e-9) and wet.pd < dry.pd
assert ad.radar_detects(radar, site, high_target, rcs_preset, reading, env=None) == dry
print(f"ok rain takes {rain_db:.2f} dB off the round trip at 10 GHz, 50 mm/h")

low_target = ad.EndState(lat, lon, 60.0, 180.0, True)
mast = replace(site, agl_m=30.0)
plain = ad.radar_detects(radar, mast, low_target, rcs_preset, reading)
cluttered_radar = replace(radar, radar=replace(radar.radar, clutter={"ground": "hills"}))
cluttered = ad.radar_detects(cluttered_radar, mast, low_target, rcs_preset, reading)
cancelled_radar = replace(radar, radar=replace(radar.radar, clutter={"ground": "hills", "cancellation_db": 80.0}))
cancelled = ad.radar_detects(cancelled_radar, mast, low_target, rcs_preset, reading)
assert cluttered.pd < plain.pd and abs(cancelled.pd - plain.pd) < 1e-3, (plain.pd, cluttered.pd, cancelled.pd)
assert ad.radar_detects(cluttered_radar, site, low_target, rcs_preset, reading) == plain     # height unknown
abstract_clutter = Attachment(AttachmentType.RADAR, "A", radar=RadarSettings(PRESET, clutter={"ground": "hills"}))
assert ad.radar_detects(abstract_clutter, mast, low_target, rcs_preset, reading).pd == ad.radar_detects(
    Attachment(AttachmentType.RADAR, "A", radar=RadarSettings(PRESET)), mast, low_target, rcs_preset, reading).pd
print(f"ok clutter: Pd {plain.pd:.3f} -> {cluttered.pd:.3f} over hills, back to {cancelled.pd:.3f} with 80 dB cancellation")

rain_result, rained = (lambda r: (r, r.hops[0]))(evaluate_links(
    owners, {1: [comm("tx", 1, "Tx", frequency_mhz=12000.0)],
             2: [comm("rx", 2, "Rx", link_from=dict(LINK), frequency_mhz=12000.0)]}, always, 0.0, env).results[next(ids) - 1])
assert rained.rain_db > 0.0 and close_enough(rained.rain_db, rain_loss_db(env, 12000.0, rained.range_km, 10.0, 10.0))
assert "Rain loss" in link_budget_text("Rx", rain_result, lambda owner, aid: str(aid))
rain_sources = _Evaluator(jam_owners, {1: [], 3: [jam]}, always, 0.0, env).jammer_sources(1)
assert close_enough(sources[0].erp_dbm - rain_sources[0].erp_dbm, rain_loss_db(env, 10000.0, 20.0, 10.0, 10.0), 1e-6)
print(f"ok rain on a link hop ({rained.rain_db:.2f} dB, report line) and on a jammer's path")

info = ScenarioInfo(name="wet", rf_environment={"rain": True, "rain_rate_mm_h": 12.0, "rain_top_km": 4.0})
meta = scenario_meta_dict(info)
assert meta["rf_environment"] == info.rf_environment and "rf_environment" not in scenario_meta_dict(ScenarioInfo("dry"))
data = build_scenario_dict("wet", [], None, None, meta)
assert data["schema_version"] == 8 and validate_scenario_dict(data) == [], validate_scenario_dict(data)
assert scenario_info_from_dict(data, "x/wet.json").rf_environment == info.rf_environment
bad = build_scenario_dict("bad", [], None, None, dict(meta, rf_environment={"rain": True, "rain_rate_mm_h": -1}))
assert any("rain_rate_mm_h" in error for error in validate_scenario_dict(bad)), validate_scenario_dict(bad)
print("ok scenario schema 8 keeps the RF Environment and rejects bad values")

print("DETAILED_RF_OK")
