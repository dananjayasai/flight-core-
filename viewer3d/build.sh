#!/usr/bin/env bash
# Builds fc3d.exe with the C++ DevKit's MSYS2 UCRT64 toolchain, runs the
# Catch2 unit tests, installs the program into viewer3d/bin and bundles
# everything it needs to run there without MSYS2 (bundle.sh).
#
# Run from Windows (PowerShell or Python):
#   $env:MSYSTEM="UCRT64"; $env:CHERE_INVOKING="1"
#   C:\msys64\usr\bin\bash.exe -lc "cd '<repo>/viewer3d' && ./build.sh"
#
# FC3D_BUILD_DIR may point the build tree elsewhere (a path without spaces)
# if a tool ever chokes on the repository's spaces; it defaults to
# viewer3d/build. FC3D_BIN_DIR likewise moves the installed program (default
# viewer3d/bin), e.g. when a stuck fc3d.exe still locks the old folder.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
build_dir="${FC3D_BUILD_DIR:-$here/build}"
bin_dir="${FC3D_BIN_DIR:-$here/bin}"

cmake -S "$here" -B "$build_dir" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$build_dir"
(cd "$build_dir" && ctest --output-on-failure)
rm -rf "$bin_dir"
cmake --install "$build_dir" --prefix "$bin_dir"
"$here/bundle.sh" "$bin_dir"
echo "BUILD_FC3D_OK"
