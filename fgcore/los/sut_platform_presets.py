"""Named SUT platform bundles - one choice that sets the SUT's three
existing signature presets together, the STK-style "a platform carries
its own signature" idea applied to the aircraft being tested:

- rcs_preset_id: fgcore.los.rcs_presets - how it reflects radar
  (AppSettingsStore.get_sut_rcs_preset_id).
- radar_preset_id: fgcore.los.radar_presets - its own transmitter. Kept on
  the dataclass but no longer applied or matched: the SUT's radars are
  attachments now.
- eoir_signature_preset_id: fgcore.los.eoir_presets - its IR/visual
  signature (get_sut_eoir_signature_preset_id).

Purely a UI convenience over those three settings (they stay three
independent settings, still individually editable on the launcher panel);
no detection math reads this module.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SutPlatformPreset:
    rcs_preset_id: str
    radar_preset_id: str
    eoir_signature_preset_id: str


SUT_PLATFORM_PRESETS: dict[str, SutPlatformPreset] = {
    "Fighter": SutPlatformPreset("Small fighter", "Fire-control radar", "Small aircraft"),
    "Stealth fighter": SutPlatformPreset("Low-observable", "Fire-control radar", "Low-signature"),
    "Bomber / Transport": SutPlatformPreset("Bomber/Transport", "Long-range search radar", "Large aircraft"),
    "AEW / Surveillance": SutPlatformPreset("Large aircraft", "Long-range search radar", "Large aircraft"),
    "Helicopter": SutPlatformPreset("Helicopter", "Short-range acquisition radar", "Small aircraft"),
    "UAV / Drone": SutPlatformPreset("UAV/Drone (small)", "Short-range acquisition radar", "Low-signature"),
}


def match_sut_platform(rcs_preset_id: str, eoir_signature_preset_id: str) -> str | None:
    """The bundle name whose RCS and IR signature presets exactly equal
    these, or None (shown as "Custom") if no bundle matches. The radar
    preset is not compared: the SUT's radars are attachments now."""
    for name, preset in SUT_PLATFORM_PRESETS.items():
        if (preset.rcs_preset_id, preset.eoir_signature_preset_id) == (rcs_preset_id, eoir_signature_preset_id):
            return name
    return None
