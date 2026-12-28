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

TEST_CASE("Smoother keeps the pair in use when the next sample comes early") {
    // With two samples only, the early 0.25 s sample pushed out the 0.1 s one
    // while the drawing time (0.15 s) still needed it: the object jumped.
    fc3d::Smoother s;
    s.push(0.0, pose(10.0, 70, 0, 0));
    s.push(0.1, pose(10.1, 70, 0, 0));
    s.push(0.2, pose(10.2, 70, 0, 0));
    s.push(0.25, pose(10.3, 70, 0, 0));
    CHECK(s.at(0.15)->lat == Approx(10.15));
    CHECK(s.at(0.225)->lat == Approx(10.25));
}

TEST_CASE("SenderClock spaces samples by send time, however unevenly they arrive") {
    fc3d::SenderClock c;
    // Sent every 0.1 s on FlightCore's clock (1000 s), arriving on this one
    // (50 s) 5 ms, 60 ms, 5 ms and 30 ms later.
    double a = c.toLocal(1000.0, 50.005);
    double b = c.toLocal(1000.1, 50.160);
    double d = c.toLocal(1000.2, 50.205);
    double e = c.toLocal(1000.3, 50.330);
    CHECK(b - a == Approx(0.1).margin(0.002));
    CHECK(d - b == Approx(0.1).margin(0.002));
    CHECK(e - d == Approx(0.1).margin(0.002));
    // A restarted sender clock (send times jump back) is taken afresh.
    CHECK(c.toLocal(3.0, 51.0) == Approx(51.0));
}
