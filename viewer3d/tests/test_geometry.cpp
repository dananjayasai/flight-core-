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
