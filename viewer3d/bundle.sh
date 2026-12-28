#!/usr/bin/env bash
# Makes viewer3d/bin self-contained, so fc3d.exe runs on a PC with no MSYS2:
#   1. copies the OpenSceneGraph and osgEarth plugins fc3d loads at run time
#      (image readers, the .ac model reader, every osgEarth plugin) into
#      bin/osgPlugins-<version>;
#   2. copies every UCRT64 DLL that fc3d.exe or those plugins depend on,
#      read from each file's import table with objdump -p (only DLLs found
#      in /ucrt64/bin; Windows' own DLLs are already on every PC). objdump
#      reads the file without running it; ldd, used before, loads each DLL
#      into a process and since 2026-12-28 crashed on several osgEarth
#      plugins ("Mingw-w64 runtime failure: 32 bit pseudo relocation ...
#      out of range"), which stopped the bundle half done;
#   3. copies GDAL's and PROJ's data folders into bin/share, which
#      App::configureOffline points GDAL_DATA and PROJ_DATA at.
# Usage: bundle.sh <bin folder>
set -euo pipefail
bin="$1"
plugin_dir_name="$(basename "$(ls -d /ucrt64/bin/osgPlugins-* | head -1)")"
src_plugins="/ucrt64/bin/$plugin_dir_name"
mkdir -p "$bin/$plugin_dir_name" "$bin/share"

# 1. Plugins: OSG readers fc3d uses, plus every osgEarth plugin.
# osgdb_stbdxt is OSG's DXT/S3TC image processor: osgEarth compresses tile
# textures through it, and without it every draw raised GL 'invalid enumerant'.
# MSYS2 names every OSG plugin mingw_osgdb_<name>.dll; OSG finds it by that name.
for name in osgdb_ac osgdb_jpeg osgdb_png osgdb_rgb osgdb_osg osgdb_freetype osgdb_glsl osgdb_earth osgdb_stbdxt; do
    if [ -f "$src_plugins/mingw_$name.dll" ]; then cp "$src_plugins/mingw_$name.dll" "$bin/$plugin_dir_name/"; fi
done
cp "$src_plugins"/mingw_osgdb_osgearth_*.dll "$bin/$plugin_dir_name/" 2>/dev/null || true
# OSG's serializer wrappers, needed by osgdb_osg.
cp "$src_plugins"/mingw_osgdb_serializers_osg*.dll "$bin/$plugin_dir_name/" 2>/dev/null || true
cp "$src_plugins"/mingw_osgdb_deprecated_osg*.dll "$bin/$plugin_dir_name/" 2>/dev/null || true

# 2. DLL closure of the program and every copied plugin, repeated until no
# new DLL appears (a newly copied DLL can need further DLLs).
while true; do
    before=$(find "$bin" -maxdepth 1 -name "*.dll" | wc -l)
    for f in "$bin/fc3d.exe" "$bin"/*.dll "$bin/$plugin_dir_name"/*.dll; do
        [ -f "$f" ] || continue
        # "DLL Name: foo.dll" lines are the DLLs this file imports.
        objdump -p "$f" | awk '/DLL Name:/ {print $3}' | while read -r name; do
            [ -f "/ucrt64/bin/$name" ] || continue  # a Windows DLL
            [ -f "$bin/$name" ] || cp "/ucrt64/bin/$name" "$bin/"
        done
    done
    after=$(find "$bin" -maxdepth 1 -name "*.dll" | wc -l)
    [ "$before" -eq "$after" ] && break
done

# 3. GDAL and PROJ data (coordinate systems, proj.db).
rm -rf "$bin/share/gdal" "$bin/share/proj"
cp -r /ucrt64/share/gdal "$bin/share/gdal"
cp -r /ucrt64/share/proj "$bin/share/proj"

# 4. Keep every bundled DLL within 2 GB of the others, with ASLR still on.
# MinGW DLLs reach data in other DLLs through 32-bit offsets ("pseudo
# relocations"), which only work while the two DLLs sit within 2 GB of each
# other. MSYS2 marks its DLLs HIGH_ENTROPY_VA, so 64-bit Windows may place
# each one anywhere in a very wide range; a fresh bin folder then crashed at
# start with "32 bit pseudo relocation ... out of range" (exit 0xC0000409)
# while another copy of the same files ran. peflags clears only that flag
# (-e0) and keeps DYNAMICBASE (-d1): Windows still randomises every DLL, but
# packs DLLs without the flag into a narrow band, far smaller than 2 GB for
# these ~350 MB. -d1 also restores ASLR on DLLs an earlier bundle had
# rebased to fixed addresses. The .exe files are left alone.
find "$bin" -iname "*.dll" -print0 | xargs -0 peflags -d1 -e0 > /dev/null
echo "bundled $(find "$bin" -maxdepth 1 -name "*.dll" | wc -l) DLLs and $(ls "$bin/$plugin_dir_name" | wc -l) plugins"
