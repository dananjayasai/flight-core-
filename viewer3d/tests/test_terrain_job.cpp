// Checks the E2 terrain converter (terrain_job): inspect reads and refuses files, convert warps to a WGS84
// EHdr file with unit, offset and voids, grid linear-interpolates scattered points (spec risk 13.4), and
// runTerrainJob writes its result file and exit codes. Inputs are made with GDAL's C API in a temp folder.
#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <functional>
#include <chrono>
#include <random>
#include <vector>

#include <gdal.h>
#include <ogr_spatialref.h>

#include "terrain_job.h"
#include "terrain_tiles.h"

namespace fs = std::filesystem;

namespace {

// A fresh empty folder for this process's test files.
fs::path tmpDir(const std::string& name) {
    fs::path p = fs::temp_directory_path() / ("fc3d_tj_" + std::to_string(std::rand()) + "_" + name);
    fs::remove_all(p);
    fs::create_directories(p);
    return p;
}

// Writes a GeoTIFF: nb Float32 bands, value f(band, col, row), geotransform gt, EPSG epsg (0 = none), and an
// optional description for band 2 (for the height-band choice).
void writeTif(const fs::path& path, int cols, int rows, int nb, const double gt[6], int epsg,
              const std::function<float(int, int, int)>& f, bool hasNd = false, double nd = 0,
              const char* band2 = nullptr) {
    GDALAllRegister();
    GDALDatasetH mem = GDALCreate(GDALGetDriverByName("MEM"), "", cols, rows, nb, GDT_Float32, nullptr);
    GDALSetGeoTransform(mem, const_cast<double*>(gt));
    if (epsg) {
        OGRSpatialReference s;
        s.importFromEPSG(epsg);
        char* wkt = nullptr;
        s.exportToWkt(&wkt);
        GDALSetProjection(mem, wkt);
        CPLFree(wkt);
    }
    for (int b = 1; b <= nb; ++b) {
        GDALRasterBandH band = GDALGetRasterBand(mem, b);
        std::vector<float> buf(size_t(cols) * rows);
        for (int r = 0; r < rows; ++r)
            for (int c = 0; c < cols; ++c) buf[size_t(r) * cols + c] = f(b, c, r);
        GDALRasterIO(band, GF_Write, 0, 0, cols, rows, buf.data(), cols, rows, GDT_Float32, 0, 0);
        if (hasNd) GDALSetRasterNoDataValue(band, nd);
        if (b == 2 && band2) GDALSetDescription(band, band2);
    }
    GDALDatasetH tif = GDALCreateCopy(GDALGetDriverByName("GTiff"), path.string().c_str(), mem, FALSE, nullptr, nullptr, nullptr);
    REQUIRE(tif != nullptr);
    GDALClose(tif);
    GDALClose(mem);
}

// The 100 x 80 UTM 43N file: heights 500 + col.
fs::path makeUtm(const fs::path& dir, const char* name, int epsg = 32643, int bands = 1, const char* band2 = nullptr) {
    double gt[6] = {700000, 30, 0, 1470000, 0, -30};
    fs::path p = dir / name;
    writeTif(p, 100, 80, bands, gt, epsg, [](int b, int c, int) { return b == 2 ? 800.0f : 500.0f + c; }, false, 0, band2);
    return p;
}

// Locks GDAL down as the converter process does, once before any test runs.
struct JobSetup { JobSetup() { fc3d::configureJobGdal(); } } g_jobSetup;

double rng01(std::mt19937& g) { return std::uniform_real_distribution<double>(0.0, 1.0)(g); }

}  // namespace

TEST_CASE("inspect reads a UTM file into WGS84") {
    fs::path dir = tmpDir("utm");
    nlohmann::json out;
    REQUIRE(fc3d::inspectFile(makeUtm(dir, "a.tif").string(), 2000, out));
    CHECK(out["refused"].is_null());
    CHECK(out["geographic"] == false);
    CHECK(out["min"].get<double>() == 500.0);
    CHECK(out["max"].get<double>() == 599.0);
    CHECK(out["south"].get<double>() > 13.2);
    CHECK(out["north"].get<double>() < 13.3);
    CHECK(out["west"].get<double>() > 76.8);
    CHECK(out["east"].get<double>() < 76.9);
    REQUIRE(out["samples"].size() == 2000);
    for (const auto& s : out["samples"]) {
        CHECK(s[2].get<double>() >= 500.0);
        CHECK(s[2].get<double>() <= 599.0);
        CHECK(std::fabs(s[0].get<double>() - 13.28) < 0.05);
        CHECK(std::fabs(s[1].get<double>() - 76.85) < 0.05);
    }
}

TEST_CASE("inspect refuses with the five reasons") {
    fs::path dir = tmpDir("refuse");
    nlohmann::json out;
    // Three bands, no names.
    CHECK_FALSE(fc3d::inspectFile(makeUtm(dir, "b3.tif", 32643, 3).string(), 100, out));
    CHECK(out["refused"] == "more than one band without a clear height band");
    // The same with band 2 named: accepted, reads band 2 (all 800).
    REQUIRE(fc3d::inspectFile(makeUtm(dir, "b3e.tif", 32643, 3, "Elevation").string(), 100, out));
    CHECK(out["min"].get<double>() == 800.0);
    // 20000 m.
    double gt[6] = {700000, 30, 0, 1470000, 0, -30};
    writeTif(dir / "hi.tif", 10, 10, 1, gt, 32643, [](int, int, int) { return 20000.0f; });
    CHECK_FALSE(fc3d::inspectFile((dir / "hi.tif").string(), 100, out));
    CHECK(out["refused"] == "heights outside -12000 to 9000 m");
    // No SRS.
    CHECK_FALSE(fc3d::inspectFile(makeUtm(dir, "nosrs.tif", 0).string(), 100, out));
    CHECK(out["refused"] == "no coordinate system");
    // A text file named .tif.
    { std::ofstream(dir / "t.tif") << "not a raster"; }
    CHECK_FALSE(fc3d::inspectFile((dir / "t.tif").string(), 100, out));
    CHECK(out["refused"] == "not readable");
    // Nothing but nodata.
    writeTif(dir / "nd.tif", 10, 10, 1, gt, 32643, [](int, int, int) { return -9999.0f; }, true, -9999.0);
    CHECK_FALSE(fc3d::inspectFile((dir / "nd.tif").string(), 100, out));
    CHECK(out["refused"] == "no heights");
}

TEST_CASE("convert applies unit and offset, keeps voids and spacing") {
    fs::path dir = tmpDir("conv");
    double gt[6] = {77.0, 1.0 / 1200, 0, 13.05, 0, -1.0 / 1200};
    writeTif(dir / "g.tif", 60, 60, 1, gt, 4326,
             [](int, int c, int r) { return (c >= 25 && c < 35 && r >= 25 && r < 35) ? -9999.0f : 1000.0f; }, true, -9999.0);
    std::string error;
    fs::path dst = dir / "out" / "g.flt";
    REQUIRE(fc3d::convertFile((dir / "g.tif").string(), dst.string(), 0.3048, 5.0, "", error));
    CHECK(fs::exists(dir / "out" / "g.prj"));
    fc3d::HeightTile t;
    REQUIRE(fc3d::loadHeightTile(dst.string(), t, error));
    CHECK(t.cols == 60);
    CHECK(t.rows == 60);
    CHECK(std::fabs(t.lonStep - 1.0 / 1200) < 1e-9);
    CHECK(std::fabs(t.latStep - 1.0 / 1200) < 1e-9);
    CHECK(std::fabs(t.heights[10 * 60 + 10] - 309.8) < 0.01);
    CHECK(std::fabs(t.heights[50 * 60 + 40] - 309.8) < 0.01);
    for (int r = 28; r < 32; ++r)
        for (int c = 28; c < 32; ++c) CHECK(std::isnan(t.heights[r * 60 + c]));
}

TEST_CASE("convert never goes finer than 1/10800 degree and averages") {
    fs::path dir = tmpDir("floor");
    std::string error;
    // 0.1 arc-second source (1/36000 degree): the output is no finer than 1/10800 degree.
    {
        double gt[6] = {77.0, 1.0 / 36000, 0, 13.0, 0, -1.0 / 36000};
        writeTif(dir / "f1.tif", 90, 90, 1, gt, 4326, [](int, int c, int r) { return float(c + r); });
        REQUIRE(fc3d::convertFile((dir / "f1.tif").string(), (dir / "f1.flt").string(), 1.0, 0.0, "", error));
        fc3d::HeightTile t;
        REQUIRE(fc3d::loadHeightTile((dir / "f1.flt").string(), t, error));
        CHECK(std::fabs(t.lonStep - 1.0 / 10800) < 1e-9);
        CHECK(std::fabs(t.latStep - 1.0 / 10800) < 1e-9);
    }
    // 1/32400 degree source = exactly 3 x 3 source posts per output post: value col + row, so a block's
    // mean is 3i + 3j + 2.
    double gt[6] = {77.0, 1.0 / 32400, 0, 13.0, 0, -1.0 / 32400};
    writeTif(dir / "f.tif", 90, 90, 1, gt, 4326, [](int, int c, int r) { return float(c + r); });
    fs::path dst = dir / "f.flt";
    REQUIRE(fc3d::convertFile((dir / "f.tif").string(), dst.string(), 1.0, 0.0, "", error));
    fc3d::HeightTile t;
    REQUIRE(fc3d::loadHeightTile(dst.string(), t, error));
    CHECK(t.cols == 30);
    CHECK(t.rows == 30);
    CHECK(std::fabs(t.lonStep - 1.0 / 10800) < 1e-9);
    CHECK(std::fabs(t.latStep - 1.0 / 10800) < 1e-9);
    for (int j : {3, 12, 25})
        for (int i : {4, 15, 22}) CHECK(std::fabs(t.heights[j * 30 + i] - (3.0 * i + 3.0 * j + 2.0)) < 0.01);
}

TEST_CASE("convert takes a given coordinate system for a file with none") {
    fs::path dir = tmpDir("given");
    std::string error;
    fs::path src = makeUtm(dir, "n.tif", 0);
    CHECK_FALSE(fc3d::convertFile(src.string(), (dir / "x.flt").string(), 1.0, 0.0, "", error));
    REQUIRE(fc3d::convertFile(src.string(), (dir / "y.flt").string(), 1.0, 0.0, "EPSG:32643", error));
    fc3d::HeightTile t;
    REQUIRE(fc3d::loadHeightTile((dir / "y.flt").string(), t, error));
    CHECK(t.north > 13.2);
    CHECK(t.north < 13.3);
}

TEST_CASE("grid interpolates linearly inside the hull and leaves the rest void (risk 13.4)") {
    fs::path dir = tmpDir("grid");
    std::mt19937 g(7);
    std::vector<double> pts;
    std::vector<std::pair<double, double>> ll;
    auto plane = [](double lon, double lat) { return 100.0 + 2000.0 * (lon - 77.0) + 1000.0 * (lat - 13.0); };
    for (int i = 0; i < 400; ++i) {
        double lon = 77.0 + 0.01 * rng01(g), lat = 13.0 + 0.01 * rng01(g);
        pts.insert(pts.end(), {lon, lat, plane(lon, lat)});
        ll.push_back({lon, lat});
    }
    // Convex hull (monotone chain) of the points.
    std::sort(ll.begin(), ll.end());
    auto cross = [](auto o, auto a, auto b) { return (a.first - o.first) * (b.second - o.second) - (a.second - o.second) * (b.first - o.first); };
    std::vector<std::pair<double, double>> hull(2 * ll.size());
    size_t k = 0;
    for (size_t i = 0; i < ll.size(); ++i) { while (k >= 2 && cross(hull[k - 2], hull[k - 1], ll[i]) <= 0) --k; hull[k++] = ll[i]; }
    for (size_t i = ll.size() - 1, t = k + 1; i > 0; --i) { while (k >= t && cross(hull[k - 2], hull[k - 1], ll[i - 1]) <= 0) --k; hull[k++] = ll[i - 1]; }
    hull.resize(k - 1);
    // Signed distance of p inside the (counter-clockwise) hull: positive inside.
    auto depth = [&](double lon, double lat) {
        double d = 1e9;
        for (size_t i = 0; i < hull.size(); ++i) {
            auto a = hull[i], b = hull[(i + 1) % hull.size()];
            double len = std::hypot(b.first - a.first, b.second - a.second);
            d = std::min(d, cross(a, b, std::make_pair(lon, lat)) / len);
        }
        return d;
    };

    const double step = 1.0 / 3600;
    int n = 72;  // 0.02 degree
    double west = 76.995 + step / 2, north = 13.015 - step / 2;
    std::string error;
    fs::path dst = dir / "g.flt";
    REQUIRE(fc3d::gridPoints(pts, west, north, step, n, n, dst.string(), error));
    CHECK(error.empty());
    fc3d::HeightTile t;
    REQUIRE(fc3d::loadHeightTile(dst.string(), t, error));
    int inside = 0, outside = 0;
    for (int r = 0; r < n; ++r) {
        for (int c = 0; c < n; ++c) {
            double lon = west + c * step, lat = north - r * step;
            double d = depth(lon, lat);
            float h = t.heights[r * n + c];
            if (d > 1e-6) { ++inside; CHECK(std::fabs(h - plane(lon, lat)) < 0.01); }
            else if (d < -1e-6) { ++outside; CHECK(std::isnan(h)); }
        }
    }
    CHECK(inside > 1000);
    CHECK(outside > 500);
}

TEST_CASE("runTerrainJob writes its result and exit codes") {
    fs::path dir = tmpDir("job");
    auto write = [&](const char* name, const nlohmann::json& j) {
        std::ofstream((dir / name).string()) << j.dump();
        return (dir / name).string();
    };
    std::string tif = makeUtm(dir, "a.tif").string();
    std::string res = (dir / "r.json").string();
    CHECK(fc3d::runTerrainJob(write("j.json", {{"action", "inspect"}, {"files", {tif}}, {"samples", 50}, {"result", res}})) == 0);
    nlohmann::json r = nlohmann::json::parse(std::ifstream(res));
    CHECK(r["ok"] == true);
    CHECK(r["files"][0]["geographic"] == false);
    CHECK_FALSE(fs::exists(res + ".tmp"));

    std::string res2 = (dir / "r2.json").string();
    CHECK(fc3d::runTerrainJob(write("j2.json", {{"action", "dance"}, {"result", res2}})) == 0);
    CHECK(nlohmann::json::parse(std::ifstream(res2))["ok"] == false);

    CHECK(fc3d::runTerrainJob((dir / "missing.json").string()) == 2);
}

TEST_CASE("remote and network-reaching inputs are refused fast, with no network attempt") {
    fs::path dir = tmpDir("remote");
    { std::ofstream(dir / "r.vrt") << "<VRTDataset rasterXSize=\"10\" rasterYSize=\"10\"><VRTRasterBand dataType=\"Float32\" band=\"1\">"
        "<SimpleSource><SourceFilename relativeToVRT=\"0\">http://127.0.0.1:9/x.tif</SourceFilename><SourceBand>1</SourceBand>"
        "</SimpleSource></VRTRasterBand></VRTDataset>"; }
    std::string error;
    for (std::string p : {(dir / "r.vrt").string(), std::string("\\\\nohost\\share\\x.tif"), std::string("//nohost/share/x.tif"),
                          std::string("/vsicurl/http://127.0.0.1:9/x.tif"), std::string("http://127.0.0.1:9/x.tif")}) {
        auto t0 = std::chrono::steady_clock::now();
        nlohmann::json out;
        CHECK_FALSE(fc3d::inspectFile(p, 100, out));
        CHECK(out["refused"] == "not readable");
        CHECK_FALSE(fc3d::convertFile(p, (dir / "o.flt").string(), 1.0, 0.0, "", error));
        CHECK(error == "not readable");
        CHECK(std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() < 1.0);
    }
}

TEST_CASE("a VRT planted as an overview sidecar is refused, a real overview is accepted") {
    fs::path dir = tmpDir("sidecar");
    std::string error;
    fs::path bad = makeUtm(dir, "bad.tif");
    { std::ofstream(dir / "bad.tif.ovr") << "\xEF\xBB\xBF \n<VRTDataset rasterXSize=\"10\" rasterYSize=\"10\"><VRTRasterBand dataType=\"Float32\" band=\"1\">"
        "<SimpleSource><SourceFilename relativeToVRT=\"0\">\\\\nohost\\share\\y.tif</SourceFilename><SourceBand>1</SourceBand>"
        "</SimpleSource></VRTRasterBand></VRTDataset>"; }
    auto t0 = std::chrono::steady_clock::now();
    nlohmann::json out;
    CHECK_FALSE(fc3d::inspectFile(bad.string(), 100, out));
    CHECK(out["refused"] == "not readable");
    CHECK_FALSE(fc3d::convertFile(bad.string(), (dir / "o.flt").string(), 1.0, 0.0, "", error));
    CHECK(std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() < 1.0);
    // The same kind of file with a genuine GTiff overview next to it still reads.
    fs::path good = makeUtm(dir, "good.tif");
    double gt[6] = {0, 1, 0, 0, 0, -1};
    writeTif(dir / "good.tif.ovr", 50, 40, 1, gt, 0, [](int, int, int) { return 1.0f; });
    REQUIRE(fc3d::inspectFile(good.string(), 100, out));
    CHECK(out["max"].get<double>() == 599.0);
}

TEST_CASE("a URL as the source coordinate system is refused without a fetch") {
    fs::path dir = tmpDir("srsurl");
    std::string error;
    auto t0 = std::chrono::steady_clock::now();
    CHECK_FALSE(fc3d::convertFile(makeUtm(dir, "n.tif", 0).string(), (dir / "x.flt").string(), 1.0, 0.0,
                                  "http://127.0.0.1:9/x.prj", error));
    CHECK(error.find("URL or network path") != std::string::npos);
    CHECK_FALSE(fc3d::convertFile(makeUtm(dir, "n2.tif", 0).string(), (dir / "x2.flt").string(), 1.0, 0.0,
                                  "\\\\nohost\\share\\a.prj", error));
    CHECK(std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() < 1.0);
}

TEST_CASE("a local file path as the source coordinate system is refused") {
    fs::path dir = tmpDir("srsfile");
    std::string error;
    fs::path prj = dir / "utm.prj";
    { OGRSpatialReference s; s.importFromEPSG(32643); char* w = nullptr; s.exportToWkt(&w); std::ofstream(prj) << w; CPLFree(w); }
    CHECK_FALSE(fc3d::convertFile(makeUtm(dir, "n.tif", 0).string(), (dir / "x.flt").string(), 1.0, 0.0, prj.string(), error));
    CHECK(error.find("coordinate system") != std::string::npos);
    // EPSG codes still work.
    CHECK(fc3d::convertFile(makeUtm(dir, "n2.tif", 0).string(), (dir / "y.flt").string(), 1.0, 0.0, "EPSG:32643", error));
}

TEST_CASE("round 3: allow-list drivers, TIFF-only sidecars") {
    fs::path dir = tmpDir("allow");
    std::string error;
    nlohmann::json out;
    // An MRF file naming a UNC source: not an allowed driver, refused fast.
    { std::ofstream(dir / "m.mrf") << "<MRF_META><Raster><Size x=\"10\" y=\"10\" c=\"1\"/><PageSize x=\"10\" y=\"10\" c=\"1\"/></Raster>"
        "<CachedSource><Source>\\\\nohost\\share\\x.tif</Source></CachedSource></MRF_META>"; }
    // A GTI tile index (text) naming a UNC tile.
    { std::ofstream(dir / "t.gti") << "<GDALTileIndexDataset><IndexDataset>\\\\nohost\\share\\idx.gpkg</IndexDataset></GDALTileIndexDataset>"; }
    auto t0 = std::chrono::steady_clock::now();
    for (const char* f : {"m.mrf", "t.gti"}) {
        CHECK_FALSE(fc3d::inspectFile((dir / f).string(), 10, out));
        CHECK(out["refused"] == "not readable");
    }
    // A non-TIFF .msk sidecar and an .aux file refuse their raster.
    fs::path a = makeUtm(dir, "a.tif");
    { std::ofstream(dir / "a.tif.msk") << "not a tiff at all"; }
    CHECK_FALSE(fc3d::inspectFile(a.string(), 10, out));
    CHECK(out["refused"] == "not readable");
    fs::path b = makeUtm(dir, "b.tif");
    { std::ofstream(dir / "b.aux") << "x"; }
    CHECK_FALSE(fc3d::inspectFile(b.string(), 10, out));
    CHECK(std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() < 1.0);
    // Real GTiff .ovr and .msk are still accepted.
    fs::path g = makeUtm(dir, "g.tif");
    double gt[6] = {0, 1, 0, 0, 0, -1};
    writeTif(dir / "g.tif.ovr", 50, 40, 1, gt, 0, [](int, int, int) { return 1.0f; });
    writeTif(dir / "g.tif.msk", 100, 80, 1, gt, 0, [](int, int, int) { return 1.0f; });
    REQUIRE(fc3d::inspectFile(g.string(), 10, out));
    // The test-only translate action still writes HFA, AAIGrid and SRTMHGT from an EHdr source.
    double gg[6] = {77.0, 1.0 / 1200, 0, 13.05, 0, -1.0 / 1200};
    writeTif(dir / "s.tif", 60, 60, 1, gg, 4326, [](int, int c, int) { return float(100 + c); });
    REQUIRE(fc3d::convertFile((dir / "s.tif").string(), (dir / "s.flt").string(), 1.0, 0.0, "", error));
    // SRTMHGT needs a 1201 x 1201 grid, so it gets its own source.
    double g2[6] = {77.0, 1.0 / 1200, 0, 14.0, 0, -1.0 / 1200};
    writeTif(dir / "h.tif", 1201, 1201, 1, g2, 4326, [](int, int c, int) { return float(100 + c % 50); });
    REQUIRE(fc3d::convertFile((dir / "h.tif").string(), (dir / "h.flt").string(), 1.0, 0.0, "", error));
    for (auto fmt : {std::make_pair("HFA", "o.img"), std::make_pair("AAIGrid", "o.asc"), std::make_pair("SRTMHGT", "N13E077.hgt")}) {
        fs::path j = dir / (std::string(fmt.first) + ".json"), r = dir / (std::string(fmt.first) + "_r.json");
        std::string src = std::string(fmt.first) == "SRTMHGT" ? (dir / "h.flt").string() : (dir / "s.flt").string();
        std::ofstream(j) << nlohmann::json{{"action", "translate"}, {"src", src},
                                           {"dst", (dir / fmt.second).string()}, {"format", fmt.first}, {"result", r.string()}}.dump();
        CHECK(fc3d::runTerrainJob(j.string()) == 0);
        CHECK(nlohmann::json::parse(std::ifstream(r))["ok"] == true);
        CHECK(fs::exists(dir / fmt.second));
    }
    // The translated files read back through the allow-list.
    CHECK(fc3d::inspectFile((dir / "o.img").string(), 10, out));
    CHECK(fc3d::inspectFile((dir / "o.asc").string(), 10, out));
}
