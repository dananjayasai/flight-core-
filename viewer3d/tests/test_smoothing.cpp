// Unit tests for Smoother: empty before any sample, held at the ends,
// interpolated between, angles taking the short way round.
#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include <cmath>

#include "smoothing.h"

using Catch::Approx;

// Builds a Pose from the four fields these tests care about.
static fc3d::Pose pose(double lat, double lon, double alt, double heading) {
    fc3d::Pose p;
    p.lat = lat;
    p.lon = lon;
    p.alt_m = alt;
    p.heading_deg = heading;
    return p;
}

TEST_CASE("Smoother is empty before the first sample and holds a single one") {
    fc3d::Smoother s;
    CHECK_FALSE(s.at(1.0).has_value());
    s.push(1.0, pose(13, 77, 1000, 90));
    CHECK(s.at(0.0)->lat == 13);
    CHECK(s.at(5.0)->heading_deg == 90);
}

TEST_CASE("Smoother interpolates and clamps") {
    fc3d::Smoother s;
    s.push(0.0, pose(13.0, 77.0, 1000, 350));
    s.push(1.0, pose(13.1, 77.2, 2000, 10));
    auto mid = s.at(0.5);
    CHECK(mid->lat == Approx(13.05));
    CHECK(mid->lon == Approx(77.1));
    CHECK(mid->alt_m == Approx(1500));
    CHECK(mid->heading_deg == Approx(0).margin(1e-9));
    CHECK(s.at(-1.0)->lat == Approx(13.0));
    CHECK(s.at(9.0)->lat == Approx(13.1));
}

TEST_CASE("Smoother restarts on a non-increasing time") {
    fc3d::Smoother s;
    s.push(5.0, pose(10, 70, 0, 0));
    s.push(5.0, pose(11, 71, 0, 0));
    CHECK(s.at(4.0)->lat == 11);
    CHECK(s.at(6.0)->lat == 11);
}

TEST_CASE("interpolate crosses the date line the short way") {
    auto p = fc3d::interpolate(pose(0, 179.9, 0, 0), pose(0, -179.9, 0, 0), 0.5);
    CHECK(std::abs(p.lon) == Approx(180.0));
}
