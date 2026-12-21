// Unit tests for masks.cpp: the .fcmask reader and every lookup against the values Python wrote next to
// the fixture (tests/data/mask_fixture.json, from tests/check_mask_cache.py), plus body masks, the body
// frame turn and the beam cut.
#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include <cmath>
#include <filesystem>
#include <fstream>
#include <limits>
#include <nlohmann/json.hpp>

#include "geometry.h"
#include "masks.h"

using Catch::Approx;

static const std::string kData = FC3D_TEST_DATA;

TEST_CASE("loadFcmask reads the fixture and refuses bad files") {
    std::string error;
    auto table = fc3d::loadFcmask(kData + "/mask_fixture.fcmask", error);
    REQUIRE(table);
    CHECK(table->nAz == 720);
    CHECK(table->lat == 12.0);
    CHECK(table->height_m == 25.0);
    CHECK(table->ranges.size() == size_t(table->nRange));
    CHECK_FALSE(fc3d::loadFcmask(kData + "/mask_fixture.json", error));
    CHECK_FALSE(error.empty());
}

// The path arrives as UTF-8 (JSON): a folder with accented, Greek and Chinese letters must open, although
// this test program runs in the ANSI code page (no single code page has all three).
TEST_CASE("loadFcmask opens a UTF-8 path with non-ASCII letters") {
    namespace fs = std::filesystem;
    fs::path dir = fs::temp_directory_path() / fs::u8path("fc3d-\xC3\xA9-\xCE\xA9-\xE4\xB8\xAD");
    fs::create_directories(dir);
    fs::copy_file(fs::u8path(kData) / "mask_fixture.fcmask", dir / "t.fcmask", fs::copy_options::overwrite_existing);
    std::string error;
    auto table = fc3d::loadFcmask((dir / "t.fcmask").u8string(), error);
    fs::remove_all(dir);
    INFO(error);
    REQUIRE(table);
    CHECK(table->height_m == 25.0);
}

TEST_CASE("cutRange, fencePoint and heightAlong match Python") {
    std::string error;
    auto table = fc3d::loadFcmask(kData + "/mask_fixture.fcmask", error);
    REQUIRE(table);
    std::ifstream in(kData + "/mask_fixture.json");
    nlohmann::json expected = nlohmann::json::parse(in);
    for (const auto& row : expected["cut"]) {
        double cut = fc3d::cutRange(*table, row[0].get<double>(), row[1].get<double>());
        if (row[2].is_null()) CHECK(std::isinf(cut));
        else CHECK(cut == Approx(row[2].get<double>()));
    }
    auto fence = fc3d::fencePoint(*table, 180);
    CHECK(fence.range_m == Approx(expected["fence90"][0].get<double>()));
    CHECK(fence.angle_deg == Approx(expected["fence90"][1].get<double>()));
    const auto& h = expected["height_along"];
    CHECK(fc3d::heightAlong(h[0], h[1], h[2]) == Approx(h[3].get<double>()));
}

TEST_CASE("body masks decode and look up like Python") {
    // 181*360 bits, all zero except grid point (row 90 = el 0, col 0) set: packbits puts it in the
    // first byte's high bit at offset 90*360.
    std::vector<uint8_t> bytes((181 * 360 + 7) / 8, 0);
    size_t bit = 90 * 360;
    bytes[bit / 8] |= uint8_t(0x80 >> (bit % 8));
    std::string b64 = fc3d::base64Encode(bytes);
    std::string error;
    auto grid = fc3d::decodeBodyMask(b64, error);
    REQUIRE(grid);
    CHECK(fc3d::bodyBlocked(*grid, 0.0, 0.0));
    CHECK(fc3d::bodyBlocked(*grid, 359.6, 0.4));
    CHECK_FALSE(fc3d::bodyBlocked(*grid, 1.0, 0.0));
    CHECK_FALSE(fc3d::decodeBodyMask("AAAA", error));
}

TEST_CASE("bodyDirection matches the Python cases") {
    double az, el;
    fc3d::bodyDirection(0, 0, 0, 90, 0, az, el);
    CHECK(az == Approx(90).margin(1e-9));
    CHECK(el == Approx(0).margin(1e-9));
    fc3d::bodyDirection(90, 0, 0, 90, 0, az, el);
    CHECK(std::fmod(az, 360.0) == Approx(0).margin(1e-9));
    fc3d::bodyDirection(0, 10, 0, 0, 0, az, el);
    CHECK(el == Approx(-10).margin(1e-9));
    fc3d::bodyDirection(0, 0, 30, 90, 0, az, el);
    CHECK(el == Approx(30).margin(1e-9));
}

TEST_CASE("cutMesh shortens and collapses vertices") {
    fc3d::Mesh mesh = fc3d::coneMesh(10, 10, 1000, 8);
    fc3d::Mat3 identity;
    fc3d::cutMesh(mesh, identity, [](double az, double) { return az < 180.0 ? 400.0 : 0.0; });
    for (size_t i = 1; i < mesh.vertices.size(); ++i) {
        const auto& v = mesh.vertices[i];
        double r = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
        double az = fc3d::bearingEnu(v.x, v.y);
        if (r > 0) CHECK(r == Approx(400.0).margin(1e-6));
        if (r > 0) CHECK(az < 180.0);
    }
}
