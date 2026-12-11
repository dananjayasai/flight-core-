"""Named SUT platform bundles - one choice that sets the SUT's two
existing signature presets together, the STK-style "a platform carries
its own signature" idea applied to the aircraft being tested:

- rcs_preset_id: fgcore.los.rcs_presets - how it reflects radar
  (AppSettingsStore.get_sut_rcs_preset_id).
- eoir_signature_preset_id: fgcore.los.eoir_presets - its IR/visual
  signature (get_sut_eoir_signature_preset_id).

Purely a UI convenience over those two settings (they stay two
independent settings, still individually editable on the launcher panel);
no detection math reads this module.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SutPlatformPreset:
    rcs_preset_id: str
    eoir_signature_preset_id: str


SUT_PLATFORM_PRESETS: dict[str, SutPlatformPreset] = {
    "Fighter": SutPlatformPreset("Small fighter", "Small aircraft"),
    "Stealth fighter": SutPlatformPreset("Low-observable", "Low-signature"),
    "Bomber / Transport": SutPlatformPreset("Bomber/Transport", "Large aircraft"),
    "AEW / Surveillance": SutPlatformPreset("Large aircraft", "Large aircraft"),
    "Helicopter": SutPlatformPreset("Helicopter", "Small aircraft"),
    "UAV / Drone": SutPlatformPreset("UAV/Drone (small)", "Low-signature"),
}


def match_sut_platform(rcs_preset_id: str, eoir_signature_preset_id: str) -> str | None:
    """The bundle name whose RCS and IR signature presets exactly equal
    these, or None (shown as "Custom") if no bundle matches."""
    for name, preset in SUT_PLATFORM_PRESETS.items():
        if (preset.rcs_preset_id, preset.eoir_signature_preset_id) == (rcs_preset_id, eoir_signature_preset_id):
            return name
    return None
