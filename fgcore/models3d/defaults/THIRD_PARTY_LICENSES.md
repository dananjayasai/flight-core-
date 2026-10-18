# Third-Party 3D Model Assets

## Cesium_Air.glb

Source: CesiumGS/cesium repository (`Apps/SampleData/models/CesiumAir/Cesium_Air.glb`),
https://github.com/CesiumGS/cesium

Downloaded from:
https://raw.githubusercontent.com/CesiumGS/cesium/main/Apps/SampleData/models/CesiumAir/Cesium_Air.glb

License: Apache License 2.0 (same as the CesiumJS project itself).

Bundled default for `Scene3DActorKind.SUT` (see
fgcore/models3d/model_manager.py's `_DEFAULT_MODEL_PATHS`) until a user
imports a custom model via the "Models..." dialog.

## military_tank.glb

Source: OpenGameArt.org, "Low Poly Tank Assets" by pixelmannen,
https://opengameart.org/content/low-poly-tank-assets

Downloaded from:
https://opengameart.org/sites/default/files/TankAndProps_0.zip
(`Tanks/Body.dae` + `Tanks/Gun.dae` from the zip - `Bullet.dae` and the
`Props/` cone/sandbags meshes are unused)

License: CC0 1.0 Universal (Public Domain).

Converted from COLLADA (`.dae`) to a single self-contained `.glb` using
`trimesh` (loads each part as a scene, merges into one combined
`trimesh.Scene`, exports as glb) - `pygltflib` (used for the Poly Haven
conversions above) only reads/writes glTF, not COLLADA.

Bundled default for `Scene3DActorKind.EMITTER_STATIC` (session 78,
replacing session 78's earlier `Wood_Tower.glb` choice once a genuinely
military-styled, freely-redistributable model in an already-exported
format was found) - a plain generic tower doesn't read as military the
way an armored vehicle does. Untextured (flat-shaded geometry only, no
material/color data in the source `.dae` files).

## military_fighterjet.glb

Source: OpenGameArt.org, "Future Fighterjet v2" by Julius Krischan
Makowka, Origin, and H-Hour, https://opengameart.org/content/future-fighterjet-v2
- a textured rebuild of the same author's original "Future Fighterjet"
(used as this file's own v1, see git history for that version's entry).

Downloaded from:
https://opengameart.org/sites/default/files/future_fighterjet.zip
(`fighterjet.obj` + `fighterjet.mtl` + `diffuse.png`; `normals.png`/
`normals.tga` and the editable `diffuse.psd` are in the zip but not used
here - see conversion note below)

License: GPL 2.0 or later - this version has no CC-BY-SA alternative
(unlike v1). Attribution, per the zip's own credits.txt: original
concept by Julius; model rebuilt/unwrapped for normal-map baking and
textured by Origin; final color/touches by H-Hour. Any further
redistribution of this specific file (not the FlightCore app as a
whole) should carry the same GPL 2.0+ terms.

Converted from Wavefront OBJ to a single self-contained `.glb` using
`trimesh` (+ Pillow, to decode the texture). The source `.mtl` declared
`Kd`/`Ka`/`Ks` but no `map_Kd` line at all (so the real 1024x1024
`diffuse.png` sitting right next to it in the zip was never actually
wired up) - added one `map_Kd diffuse.png` line to the `.mtl` before
conversion so trimesh's existing OBJ/MTL texture loading picks it up
normally. The normal map (`normals.png`) was NOT carried through (no
`map_Bump`/`norm` line added) - trimesh's OBJ-to-glTF path for PBR
normal textures is less proven than base color, and the real 1823-UV
diffuse texture alone is already a large upgrade over v1 (v1 had only 7
real UV coordinates and shipped fully untextured/flat-shaded).

Bundled default for `Scene3DActorKind.EMITTER_AIRBORNE` (session 78
picked v1's untextured fighter jet over an earlier `CesiumDrone.glb`
choice; this later session swapped in v2 specifically for its real
texture, per user report that the untextured v1 "looked wrong"). An
actual fighter jet silhouette reads as more clearly military than a
drone, and stays visually distinct from the SUT's own Cesium_Air
biplane. NOT yet visually confirmed live - the existing global
`MODEL_HEADING_OFFSET_DEG` heading correction in scene.js was only ever
empirically verified against Cesium_Air.glb's own forward axis, never
against this file's; please check in the 3D view that an airborne
emitter's nose actually points the way it's heading/turning, not
sideways or backwards.

## ocean_buoy.glb

Source: Poly Haven ("Ocean Buoy" model), https://polyhaven.com/a/ocean_buoy

Downloaded (1k resolution) from:
https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/ocean_buoy/ocean_buoy_1k.gltf
(plus its referenced `ocean_buoy.bin` and `textures/*.jpg` files from the
same Poly Haven CDN path)

License: CC0 1.0 Universal (Public Domain) - Poly Haven's entire catalog
is CC0, no attribution legally required; credited here anyway per this
file's existing convention.

Converted from the original multi-file glTF (.gltf + .bin + separate
JPG textures) into one self-contained .glb using `pygltflib`
(`convert_images(ImageFormat.DATAURI)` + `convert_buffers
(BufferFormat.BINARYBLOB)`), since fgcore/models3d/model_manager.py's
`_validate_glb` (and every consumer downstream) expects a single binary
.glb file, not a folder of loose files.

Bundled default for `Scene3DActorKind.EMITTER_MARINE` (session 78).

## dutch_ship_medium.glb

Source: Poly Haven ("Dutch Ship Medium" model), https://polyhaven.com/a/dutch_ship_medium

Downloaded (1k resolution) from:
https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/dutch_ship_medium/dutch_ship_medium_1k.gltf
(plus its referenced `dutch_ship_medium.bin` and `textures/*.jpg` files
from the same Poly Haven CDN path)

License: CC0 1.0 Universal (Public Domain) - Poly Haven's entire catalog
is CC0, no attribution legally required; credited here anyway per this
file's existing convention.

Converted to a single self-contained .glb the same way as ocean_buoy.glb
above.

Bundled default for `Scene3DActorKind.EMITTER_SHIP` (session 78).
