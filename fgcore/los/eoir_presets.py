"""Built-in presets for EOIR (electro-optical/infrared) detection - the
sensor side (fgcore.los.eoir's "emitter detects SUT" check) and the
target-signature side (the SUT's own IR/visual signature, mirroring how
fgcore.los.rcs_presets/radar_presets split "what detects" from "what's
detected"). See docs/superpowers/specs/2026-10-06-eoir-detection-design.md
for the full derivation.

Specified the way real spec sheets are - "detects a target THIS big with
THIS much radiant intensity at THIS range" - rather than raw sensor
parameters (angular resolution, noise-equivalent irradiance), the same
convention fgcore.los.radar_presets already established. fgcore.los.eoir
inverts this once per preset into the underlying ifov_rad/nei_threshold
values, exactly mirroring how radar_presets.py's reference_range_km/
reference_rcs_m2 get inverted into a single K constant.
"""

from dataclasses import dataclass


@dataclass
class EoirSensorPreset:
    name: str
    reference_range_km: float
    reference_characteristic_size_m: float
    reference_radiant_intensity_w_per_sr: float


EOIR_SENSOR_PRESETS: dict[str, EoirSensorPreset] = {
    "IR search and track": EoirSensorPreset(
        name="IR search and track", reference_range_km=50.0,
        reference_characteristic_size_m=10.0, reference_radiant_intensity_w_per_sr=500.0,
    ),
    "Optical tracking station": EoirSensorPreset(
        name="Optical tracking station", reference_range_km=100.0,
        reference_characteristic_size_m=10.0, reference_radiant_intensity_w_per_sr=500.0,
    ),
}


@dataclass
class EoirSignaturePreset:
    name: str
    characteristic_size_m: float
    radiant_intensity_w_per_sr: float


EOIR_SIGNATURE_PRESETS: dict[str, EoirSignaturePreset] = {
    "Small aircraft": EoirSignaturePreset(
        name="Small aircraft", characteristic_size_m=8.0, radiant_intensity_w_per_sr=200.0,
    ),
    "Large aircraft": EoirSignaturePreset(
        name="Large aircraft", characteristic_size_m=20.0, radiant_intensity_w_per_sr=600.0,
    ),
    "Low-signature": EoirSignaturePreset(
        name="Low-signature", characteristic_size_m=8.0, radiant_intensity_w_per_sr=60.0,
    ),
}
