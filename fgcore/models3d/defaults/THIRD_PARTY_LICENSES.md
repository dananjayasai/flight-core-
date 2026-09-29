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

Source: OpenGameArt.org, "Future Fighterjet" by Julius Krischan Makowka,
https://opengameart.org/content/future-fighterjet

Downloaded from:
https://opengameart.org/sites/default/files/future_figherjet.zip
(`future_figherjet.obj`)

License: dual-licensed by the author, GPL v2 (or later) OR Creative
Commons Attribution-ShareAlike 3.0 (CC-BY-SA) - used here under the
CC-BY-SA 3.0 option, consistent with this file's attribution convention
for every other asset. Attribution: "Future Fighterjet" by Julius
Krischan Makowka (jkmakowka@yahoo.de), 2010, CC-BY-SA 3.0. Any further
redistribution of this specific file (not the FlightCore app as a
whole) should carry the same attribution and share-alike terms.

Converted from Wavefront OBJ to a single self-contained `.glb` using
`trimesh`. The zip's own `.obj` referenced a `.mtl`/texture file
(`figher_update3.mtl`) that wasn't actually included in the download,
and the mesh's few real UV coordinates (7, for an 887-vertex mesh)
couldn't have textured it meaningfully even if it had been - the
converted model is untextured (flat-shaded default material), same
practical result the source file would have rendered as regardless.

Bundled default for `Scene3DActorKind.EMITTER_AIRBORNE` (session 78,
replacing session 78's earlier `CesiumDrone.glb` choice) - an actual
fighter jet silhouette reads as more clearly military than a drone, and
stays visually distinct from the SUT's own Cesium_Air biplane.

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
