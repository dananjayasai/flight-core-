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

## Wood_Tower.glb

Source: CesiumGS/cesium repository (`Apps/SampleData/models/WoodTower/Wood_Tower.glb`),
https://github.com/CesiumGS/cesium

Downloaded from:
https://raw.githubusercontent.com/CesiumGS/cesium/main/Apps/SampleData/models/WoodTower/Wood_Tower.glb

License: Apache License 2.0 (same as the CesiumJS project itself).

Bundled default for `Scene3DActorKind.EMITTER_STATIC` (session 78) - a
ground-based tower stands in for a static radar/antenna installation far
better than the aircraft model every kind previously shared.

## CesiumDrone.glb

Source: CesiumGS/cesium repository (`Apps/SampleData/models/CesiumDrone/CesiumDrone.glb`),
https://github.com/CesiumGS/cesium

Downloaded from:
https://raw.githubusercontent.com/CesiumGS/cesium/main/Apps/SampleData/models/CesiumDrone/CesiumDrone.glb

License: Apache License 2.0 (same as the CesiumJS project itself).

Bundled default for `Scene3DActorKind.EMITTER_AIRBORNE` (session 78) -
visually distinct from the SUT's own Cesium_Air biplane, so the two
don't look identical in the 3D view.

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
