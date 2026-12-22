# fc3d - FlightCore's offline osgEarth 3D viewer (sub-project E1).
# Three targets:
#   fc3dcore   - a static library of the parts that need no window or GPU
#                (messages, link, geometry, smoothing, DTED index, log), so the
#                Catch2 tests can link them directly;
#   fc3d       - the viewer program (WIN32 subsystem: no console window when
#                FlightCore starts it);
#   fc3d_tests - the Catch2 unit tests, run by ctest.
# Built by build.sh with the C++ DevKit's MSYS2 UCRT64 toolchain.
cmake_minimum_required(VERSION 3.20)
project(fc3d LANGUAGES CXX RC)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Lean <windows.h>: no old winsock.h (link.h uses winsock2.h) and no
# min/max macros (they break std::min/std::max).
add_compile_definitions(WIN32_LEAN_AND_MEAN NOMINMAX)

find_package(OpenSceneGraph REQUIRED COMPONENTS osgDB osgGA osgUtil osgViewer osgText)
find_package(osgEarth CONFIG REQUIRED)
find_package(GDAL CONFIG REQUIRED)
find_package(nlohmann_json CONFIG REQUIRED)
find_package(spdlog CONFIG REQUIRED)
find_package(Catch2 3 CONFIG REQUIRED)

# Window-free code, unit-tested. Messages, link, geometry, smoothing, DTED index, log and the E3
# masks maths (.fcmask tables, body masks, beam cuts) and the E2 height-file reader (terrain_tiles) live here.
add_library(fc3dcore STATIC
    src/log.cpp
    src/dted_index.cpp
    src/messages.cpp
    src/link.cpp
    src/geometry.cpp
    src/smoothing.cpp
    src/masks.cpp
    src/terrain_tiles.cpp
    src/terrain_job.cpp
)
target_include_directories(fc3dcore PUBLIC src)
target_link_libraries(fc3dcore PUBLIC nlohmann_json::nlohmann_json spdlog::spdlog GDAL::GDAL ws2_32)

# The viewer program: the window, the globe (earth), the scene objects, the
# camera, the overlays (domes, beams, trails, routes), editing, the E3 terrain viewshed shader, the E2
# terrain layers (baked edit tiles and imports), the
# self-test, and the Windows manifest (fc3d.rc) that makes the program's narrow strings UTF-8.
add_executable(fc3d WIN32
    src/main.cpp
    src/app.cpp
    src/window.cpp
    src/earth.cpp
    src/objects.cpp
    src/camera.cpp
    src/overlays.cpp
    src/edit.cpp
    src/selftest.cpp
    src/viewshed.cpp
    src/terrain_layer.cpp
    src/terrain_edit.cpp
    src/fc3d.rc
)
target_include_directories(fc3d PRIVATE ${OPENSCENEGRAPH_INCLUDE_DIRS})
target_link_libraries(fc3d PRIVATE fc3dcore osgEarth::osgEarth ${OPENSCENEGRAPH_LIBRARIES} opengl32)

add_executable(fc3d_tests
    tests/test_dted_index.cpp
    tests/test_messages.cpp
    tests/test_link.cpp
    tests/test_geometry.cpp
    tests/test_smoothing.cpp
    tests/test_masks.cpp
    tests/test_terrain_tiles.cpp
    tests/test_terrain_job.cpp
)
target_link_libraries(fc3d_tests PRIVATE fc3dcore Catch2::Catch2WithMain)
# The folder of shared test fixtures (tests/data/mask_fixture.fcmask and .json, e2_fixture/ and .json, written by Python).
target_compile_definitions(fc3d_tests PRIVATE FC3D_TEST_DATA="${CMAKE_CURRENT_SOURCE_DIR}/../tests/data")

enable_testing()
add_test(NAME fc3d_tests COMMAND fc3d_tests)

install(TARGETS fc3d RUNTIME DESTINATION .)
