"""Templates FlightCore's per-kind model paths into flightcore_emitters.nas
at install time. Model paths aren't live-settable in FlightGear (a loaded
/models/model[n]'s file is fixed), so "Install Emitter Control Script"
rewrites the script's model-path constants and the user restarts
FlightGear - see that script's own comments on FLIGHTCORE_EMITTER_MODEL_PATH
and the FLIGHTCORE_PLACED_MODEL_PATH_* constants.

Pure text-in/text-out (no Qt, no filesystem) so it can be verified on its
own; MainWindow._on_install_emitter_script_requested does the file I/O.
"""

import re

# Pool keys for the placed-object kinds, in the same order as
# fgcore.platform_models.platform_profiles.PLACED_KINDS. Each appears in
# the Nasal constant name (FLIGHTCORE_PLACED_MODEL_PATH_<KEY>) and in the
# property path (/ai/models/flightcore-placed-<key>[n]).
PLACED_KIND_KEYS = ("static", "marine", "ship")


def _nasal_string_body(value: str) -> str:
    """A path made safe inside a Nasal double-quoted string: Windows
    backslashes become forward slashes (FlightGear accepts them on every
    platform, and a backslash would otherwise start a Nasal escape
    sequence), and double quotes are escaped."""
    return value.replace("\\", "/").replace('"', '\\"')


def _substitute(content: str, constant: str, value: str) -> str:
    """Replaces the single `var <constant> = "...";` line's value. Raises
    ValueError unless exactly one such line exists - a changed template
    shape must fail loudly rather than install the wrong model."""
    replacement = f'var {constant} = "{_nasal_string_body(value)}";'
    new_content, count = re.subn(rf'var {constant} = "(?:\\.|[^"\\])*";', lambda _m: replacement, content)
    if count != 1:
        raise ValueError(f"expected exactly one '{constant}' line in flightcore_emitters.nas, found {count}")
    return new_content


def render_emitter_script(template: str, airborne_model_path: str, placed_model_paths: dict[str, str]) -> str:
    """Returns the script text with FLIGHTCORE_EMITTER_MODEL_PATH set to
    airborne_model_path and each FLIGHTCORE_PLACED_MODEL_PATH_<KEY> set to
    placed_model_paths.get(key, "") ("" leaves that kind map-only)."""
    content = _substitute(template, "FLIGHTCORE_EMITTER_MODEL_PATH", airborne_model_path)
    for key in PLACED_KIND_KEYS:
        content = _substitute(content, f"FLIGHTCORE_PLACED_MODEL_PATH_{key.upper()}", placed_model_paths.get(key, ""))
    return content
