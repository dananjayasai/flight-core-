// Checks terrain_tiles (E2 Task 4): the viewer reads a baked tile exactly as Python's HeightRaster does,
// within 0.1 m at 200 posts (plan ruling 2), voids read NaN, and broken files are refused with a reason.
#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <filesystem>
#include <fstream>
#include <nlohmann/json.hpp>

#include "terrain_tiles.h"

namespace fs = std::filesystem;
static const fs::path kData = FC3D_TEST_DATA;

// The fixture written by tests/make_e2_fixture.py.
static nlohmann::json fixture() {
    std::ifstream in(kData / "e2_fixture.json");
    return nlohmann::json::parse(in);
}

TEST_CASE("a baked tile reads as Python reads it") {
    auto f = fixture();
    fc3d::HeightTile tile;
    std::string error;
    REQUIRE(fc3d::loadHeightTile((kData / f["tile"]["file"].get<std::string>()).string(), tile, error));
    CHECK(tile.rows == 540);
    CHECK(tile.cols == 540);
    for (const auto& s : f["samples"]) {
        double h = tile.nearest(s[0].get<double>(), s[1].get<double>());
        REQUIRE_FALSE(std::isnan(h));
        CHECK(std::fabs(h - s[2].get<double>()) <= 0.1);
        CHECK(std::fabs(tile.bilinear(s[0].get<double>(), s[1].get<double>()) - s[2].get<double>()) <= 0.1);
    }
    for (const auto& p : f["outside"]) CHECK(std::isnan(tile.nearest(p[0].get<double>(), p[1].get<double>())));
    CHECK(std::isnan(tile.nearest(0.0, 0.0)));
}

TEST_CASE("an import reads as Python reads it, void square included") {
    auto f = fixture();
    fc3d::HeightTile tile;
    std::string error;
    REQUIRE(fc3d::loadHeightTile((kData / f["import"]["files"][0].get<std::string>()).string(), tile, error));
    for (const auto& s : f["import_samples"])
        CHECK(std::fabs(tile.nearest(s[0].get<double>(), s[1].get<double>()) - s[2].get<double>()) <= 0.1);
    double midLat = tile.north - (tile.rows / 2) * tile.latStep, midLon = tile.west + (tile.cols / 2) * tile.lonStep;
    CHECK(std::isnan(tile.nearest(midLat, midLon)));
}

TEST_CASE("broken height files are refused with a reason") {
    fs::path dir = fs::temp_directory_path() / "fc3d_test_terrain_tiles";
    fs::create_directories(dir);
    fc3d::HeightTile tile;
    std::string error;
    CHECK_FALSE(fc3d::loadHeightTile((dir / "missing.flt").string(), tile, error));
    CHECK(error.find("missing.flt") != std::string::npos);
    fs::copy_file(kData / "e2_fixture/edits.hdr", dir / "short.hdr", fs::copy_options::overwrite_existing);
    { std::ofstream(dir / "short.flt", std::ios::binary) << "1234"; }
    CHECK_FALSE(fc3d::loadHeightTile((dir / "short.flt").string(), tile, error));
    CHECK(error.find("size") != std::string::npos);
    { std::ofstream(dir / "bad.hdr") << "NROWS x\n"; std::ofstream(dir / "bad.flt") << "x"; }
    CHECK_FALSE(fc3d::loadHeightTile((dir / "bad.flt").string(), tile, error));
    fs::remove_all(dir);
}
