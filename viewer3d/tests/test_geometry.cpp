// Unit tests for geometry: every rotation and mesh against hand-worked
// numbers (directions on the compass, FlightGear's nose/right-wing axes,
// vertex and triangle counts, distances from the apex).
#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include <cmath>

#include "geometry.h"

using Catch::Approx;
using fc3d::Vec3;

// Checks two vectors agree to 1e-9.
static void checkVec(const Vec3& a, const Vec3& b) {
    CHECK(a.x == Approx(b.x).margin(1e-9));
    CHECK(a.y == Approx(b.y).margin(1e-9));
    CHECK(a.z == Approx(b.z).margin(1e-9));
}

// Euclidean length of a vector.
static double length(const Vec3& v) { return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z); }

TEST_CASE("directionEnu points along the compass") {
    checkVec(fc3d::directionEnu(0, 0), {0, 1, 0});
    checkVec(fc3d::directionEnu(90, 0), {1, 0, 0});
    checkVec(fc3d::directionEnu(180, 0), {0, -1, 0});
    checkVec(fc3d::directionEnu(0, 90), {0, 0, 1});
}

TEST_CASE("bodyToEnu turns FlightGear's axes into heading, pitch and roll") {
    const Vec3 nose{-1, 0, 0}, rightWing{0, 1, 0}, up{0, 0, 1};
    checkVec(fc3d::bodyToEnu(0, 0, 0).apply(nose), {0, 1, 0});
    checkVec(fc3d::bodyToEnu(0, 0, 0).apply(rightWing), {1, 0, 0});
    checkVec(fc3d::bodyToEnu(0, 0, 0).apply(up), {0, 0, 1});
    checkVec(fc3d::bodyToEnu(90, 0, 0).apply(nose), {1, 0, 0});
    checkVec(fc3d::bodyToEnu(0, 10, 0).apply(nose), fc3d::directionEnu(0, 10));
    const double r = 30.0 * fc3d::kPi / 180.0;
    checkVec(fc3d::bodyToEnu(0, 0, 30).apply(rightWing), {std::cos(r), 0, -std::sin(r)});
    checkVec(fc3d::bodyToEnu(135, 0, 0).apply(nose), fc3d::directionEnu(135, 0));
}

TEST_CASE("angle helpers") {
    CHECK(fc3d::wrap360(-10) == Approx(350));
    CHECK(fc3d::wrap360(725) == Approx(5));
    CHECK(fc3d::shortestDelta(350, 10) == Approx(20));
    CHECK(fc3d::shortestDelta(10, 350) == Approx(-20));
    CHECK(fc3d::bearingEnu(1, 0) == Approx(90));
    CHECK(fc3d::bearingEnu(0, -1) == Approx(180));
    CHECK(fc3d::bearingEnu(-1, 0) == Approx(270));
    CHECK(fc3d::bearingEnu(0, 1) == Approx(0));
}

TEST_CASE("enuOffset gives metres east and north") {
    Vec3 north = fc3d::enuOffset(12.0, 77.0, 12.01, 77.0);
    CHECK(north.y == Approx(1105.74).margin(0.5));
    CHECK(north.x == Approx(0).margin(1e-6));
    Vec3 east = fc3d::enuOffset(12.0, 77.0, 12.0, 77.01);
    CHECK(east.x == Approx(1113.2 * std::cos(12.0 * fc3d::kPi / 180.0)).margin(0.5));
    Vec3 dateline = fc3d::enuOffset(0.0, 179.99, 0.0, -179.99);
    CHECK(dateline.x == Approx(2226.4).margin(1.0));
}

TEST_CASE("coneMesh is an apex, a ring and a cap") {
    fc3d::Mesh cone = fc3d::coneMesh(10, 5, 1000, 24);
    REQUIRE(cone.vertices.size() == 26);
    CHECK(cone.triangles.size() == 2 * 24 * 3);
    checkVec(cone.vertices[0], {0, 0, 0});
    for (int i = 1; i <= 24; ++i) CHECK(length(cone.vertices[i]) == Approx(1000));
    // Ring vertex 0 (t = 0) is at +half_az, elevation 0.
    CHECK(fc3d::bearingEnu(cone.vertices[1].x, cone.vertices[1].y) == Approx(10));
    CHECK(cone.vertices[1].z == Approx(0).margin(1e-9));
    // Ring vertex 6 (t = 90 degrees) is at az 0, elevation +half_el.
    CHECK(cone.vertices[7].z == Approx(1000 * std::sin(5 * fc3d::kPi / 180)));
    checkVec(cone.vertices[25], {0, 1000, 0});
}

TEST_CASE("sectorMesh surface, sides and full circle") {
    fc3d::Mesh wedge = fc3d::sectorMesh(30, 0, 90, 5000, 12, 6);
    REQUIRE(wedge.vertices.size() == 13 * 7 + 1);
    // 144 surface + left 6 + right 6 + bottom 12 (no top: it ends at 90 degrees).
    CHECK(wedge.triangles.size() / 3 == 168);
    for (size_t i = 0; i < wedge.vertices.size() - 1; ++i) CHECK(length(wedge.vertices[i]) == Approx(5000));
    CHECK(fc3d::bearingEnu(wedge.vertices[0].x, wedge.vertices[0].y) == Approx(330));
    fc3d::Mesh dome = fc3d::sectorMesh(180, 0, 90, 5000, 12, 6);
    CHECK(dome.triangles.size() / 3 == 144 + 12);
    fc3d::Mesh band = fc3d::sectorMesh(20, -5, 25, 1000, 4, 3);
    CHECK(band.triangles.size() / 3 == 2 * 4 * 3 + 3 + 3 + 4 + 4);
}

TEST_CASE("modelOffsets matches SimGear: pitch, then roll, then heading, all right-handed") {
    // heading alone: rotZ(90) sends x (aft) to y (right).
    checkVec(fc3d::modelOffsets(90, 0, 0).apply({1, 0, 0}), {0, 1, 0});
    // pitch alone: rotY(90) sends x (aft) down, so the nose goes up.
    checkVec(fc3d::modelOffsets(0, 90, 0).apply({1, 0, 0}), {0, 0, -1});
    // roll alone: rotX(90) sends y (right) to z (up).
    checkVec(fc3d::modelOffsets(0, 0, 90).apply({0, 1, 0}), {0, 0, 1});
    // order: pitch 90 takes z to x, then heading 90 takes x to y (the other order would give x).
    checkVec(fc3d::modelOffsets(90, 90, 0).apply({0, 0, 1}), {0, 1, 0});
    checkVec((fc3d::rotY(90) * fc3d::rotZ(90)).apply({0, 0, 1}), {1, 0, 0});
    // roll then heading: roll 90 takes y to z, heading leaves z alone; pitch first would differ.
    checkVec(fc3d::modelOffsets(90, 0, 90).apply({0, 1, 0}), {0, 0, 1});
    // pitch before roll: pitch 90 leaves y alone, roll 90 then takes y to z (roll first would end at x).
    checkVec(fc3d::modelOffsets(0, 90, 90).apply({0, 1, 0}), {0, 0, 1});
}

TEST_CASE("acToModel turns AC3D's Y-up into FlightGear's Z-up, as SimGear's loader does") {
    // AC3D files are Y-up (a c172p .ac has its 11.3 m wingspan along AC z).
    checkVec(fc3d::acToModel().apply({0, 1, 0}), {0, 0, 1});   // AC up -> FlightGear up
    checkVec(fc3d::acToModel().apply({0, 0, 1}), {0, -1, 0});  // AC z -> FlightGear left
    checkVec(fc3d::acToModel().apply({1, 0, 0}), {1, 0, 0});   // x (aft) unchanged
}

// True when triangle tri of the mesh has its right-hand normal pointing away
// from the interior point (so the face is wound outward).
static bool outward(const fc3d::Mesh& m, size_t tri, const Vec3& interior) {
    const Vec3 &a = m.vertices[m.triangles[3 * tri]], &b = m.vertices[m.triangles[3 * tri + 1]],
               &c = m.vertices[m.triangles[3 * tri + 2]];
    Vec3 u{b.x - a.x, b.y - a.y, b.z - a.z}, v{c.x - a.x, c.y - a.y, c.z - a.z};
    Vec3 n{u.y * v.z - u.z * v.y, u.z * v.x - u.x * v.z, u.x * v.y - u.y * v.x};
    Vec3 g{(a.x + b.x + c.x) / 3 - interior.x, (a.y + b.y + c.y) / 3 - interior.y, (a.z + b.z + c.z) / 3 - interior.z};
    return n.x * g.x + n.y * g.y + n.z * g.z > 0;
}

TEST_CASE("meshes are wound outward") {
    // Faces through the apex have zero normal-dot-from-apex, so test against an interior point.
    fc3d::Mesh cone = fc3d::coneMesh(10, 5, 1000, 24);
    Vec3 in{0, 500, 0};
    CHECK(outward(cone, 0, in));   // side
    CHECK(outward(cone, 1, in));   // far cap
    fc3d::Mesh wedge = fc3d::sectorMesh(30, 0, 90, 5000, 12, 6);
    Vec3 win = fc3d::directionEnu(0, 45);
    win = {win.x * 2500, win.y * 2500, win.z * 2500};
    CHECK(outward(wedge, 0, win));    // surface
    CHECK(outward(wedge, 144, win));  // left side
    CHECK(outward(wedge, 145, win));  // right side
    CHECK(outward(wedge, 156, win));  // bottom (el_min = 0)
    fc3d::Mesh band = fc3d::sectorMesh(20, -5, 25, 1000, 4, 3);
    Vec3 bin = fc3d::directionEnu(0, 10);
    bin = {bin.x * 500, bin.y * 500, bin.z * 500};
    CHECK(outward(band, 2 * 4 * 3 + 3 + 3 + 4, bin));  // top cap (after sides and bottom)
}

TEST_CASE("wrap360 never returns 360") {
    CHECK(fc3d::wrap360(-1e-20) == 0.0);
    CHECK(fc3d::wrap360(360.0) == Approx(0).margin(1e-12));
}

TEST_CASE("zero step counts still give finite meshes") {
    fc3d::Mesh s = fc3d::sectorMesh(30, 0, 90, 1000, 0, 0);
    for (const Vec3& v : s.vertices) CHECK(std::isfinite(length(v)));
    fc3d::Mesh c = fc3d::coneMesh(10, 5, 1000, 0);
    for (const Vec3& v : c.vertices) CHECK(std::isfinite(length(v)));
}
