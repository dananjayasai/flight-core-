// See terrain_tiles.h. loadHeightTile parses the .hdr's "KEY value" lines (keys case-insensitive), checks
// the .flt's size, and reads the floats in one go. nearest and bilinear copy the arithmetic of
// fgcore/los/height_raster.py (HeightRaster.heights_m and grid_heights) for one point, so both sides
// agree to float precision.
#include "terrain_tiles.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <sstream>

namespace fs = std::filesystem;

namespace fc3d {

namespace {
const double kNaN = std::numeric_limits<double>::quiet_NaN();
}

double HeightTile::nearest(double lat, double lon) const {
    double fr = (north - lat) / latStep, fc = (lon - west) / lonStep;
    // Half a post of margin on every side, so abutting files leave no gap (the rule HeightRaster uses).
    if (!(fr >= -0.5 && fr < rows - 0.5 && fc >= -0.5 && fc < cols - 0.5)) return kNaN;
    int r = std::clamp(static_cast<int>(std::nearbyint(fr)), 0, rows - 1);
    int c = std::clamp(static_cast<int>(std::nearbyint(fc)), 0, cols - 1);
    return heights[static_cast<size_t>(r) * cols + c];
}

double HeightTile::bilinear(double lat, double lon) const {
    double fr = (north - lat) / latStep, fc = (lon - west) / lonStep;
    if (!(fr >= -0.5 && fr < rows - 0.5 && fc >= -0.5 && fc < cols - 0.5)) return kNaN;
    fr = std::clamp(fr, 0.0, rows - 1.0);
    fc = std::clamp(fc, 0.0, cols - 1.0);
    int r0 = static_cast<int>(std::floor(fr)), c0 = static_cast<int>(std::floor(fc));
    int r1 = std::min(r0 + 1, rows - 1), c1 = std::min(c0 + 1, cols - 1);
    double tr = fr - r0, tc = fc - c0;
    const int rs[4] = {r0, r0, r1, r1}, cs[4] = {c0, c1, c0, c1};
    const double ws[4] = {(1 - tr) * (1 - tc), (1 - tr) * tc, tr * (1 - tc), tr * tc};
    double value = 0;
    bool bad = false;
    for (int k = 0; k < 4; ++k) {
        float h = heights[static_cast<size_t>(rs[k]) * cols + cs[k]];
        if (std::isnan(h)) {
            if (ws[k] > 0) bad = true;  // a void corner with weight: fall back to the nearest post
        } else {
            value += h * ws[k];
        }
    }
    if (!bad) return value;
    // Python's rule: the corner on the nearer side in each axis (a tie goes to the later post).
    int nr = tr >= 0.5 ? r1 : r0, nc = tc >= 0.5 ? c1 : c0;
    return heights[static_cast<size_t>(nr) * cols + nc];
}

bool loadHeightTile(const std::string& path, HeightTile& out, std::string& error) {
    fs::path flt(path);
    fs::path hdr = flt;
    hdr.replace_extension(".hdr");
    std::error_code ec;
    auto size = fs::file_size(flt, ec);
    if (ec) {
        error = flt.string() + ": cannot open the height file";
        return false;
    }
    std::ifstream hin(hdr);
    if (!hin) {
        error = hdr.string() + ": cannot open the header";
        return false;
    }
    // KEY value lines, key upper-cased (the same reading as height_raster.read_header).
    std::map<std::string, std::string> keys;
    std::string line;
    while (std::getline(hin, line)) {
        std::istringstream words(line);
        std::string key, value;
        if (words >> key >> value) {
            std::transform(key.begin(), key.end(), key.begin(), [](unsigned char ch) { return std::toupper(ch); });
            std::transform(value.begin(), value.end(), value.begin(), [](unsigned char ch) { return std::toupper(ch); });
            keys[key] = value;
        }
    }
    for (const char* need : {"NROWS", "NCOLS", "ULXMAP", "ULYMAP", "XDIM", "YDIM"}) {
        if (!keys.count(need)) {
            error = hdr.string() + ": header lacks " + need;
            return false;
        }
    }
    auto get = [&](const char* key, const char* fallback) { return keys.count(key) ? keys[key] : std::string(fallback); };
    if (get("PIXELTYPE", "FLOAT") != "FLOAT" || get("NBITS", "32") != "32") {
        error = hdr.string() + ": not 32-bit float heights";
        return false;
    }
    std::string order = get("BYTEORDER", "I");
    if (order != "I" && order != "LSBFIRST") {
        error = hdr.string() + ": not little-endian";
        return false;
    }
    HeightTile tile;
    double nodata = -32768.0;
    try {
        tile.rows = std::stoi(keys["NROWS"]);
        tile.cols = std::stoi(keys["NCOLS"]);
        tile.west = std::stod(keys["ULXMAP"]);
        tile.north = std::stod(keys["ULYMAP"]);
        tile.lonStep = std::stod(keys["XDIM"]);
        tile.latStep = std::stod(keys["YDIM"]);
        if (keys.count("NODATA")) nodata = std::stod(keys["NODATA"]);
    } catch (const std::exception&) {
        error = hdr.string() + ": a header number is not a number";
        return false;
    }
    if (tile.rows <= 0 || tile.cols <= 0 || !(tile.lonStep > 0) || !(tile.latStep > 0)) {
        error = hdr.string() + ": bad rows, columns or post spacing";
        return false;
    }
    std::uint64_t expected = static_cast<std::uint64_t>(tile.rows) * tile.cols * 4;
    if (size != expected) {
        error = flt.string() + ": file size " + std::to_string(size) + " bytes, expected " + std::to_string(expected);
        return false;
    }
    std::ifstream in(flt, std::ios::binary);
    tile.heights.resize(static_cast<size_t>(tile.rows) * tile.cols);
    in.read(reinterpret_cast<char*>(tile.heights.data()), static_cast<std::streamsize>(expected));
    if (!in) {
        error = flt.string() + ": read failed";
        return false;
    }
    for (float& h : tile.heights) {
        if (h == static_cast<float>(nodata) || !std::isfinite(h)) h = std::numeric_limits<float>::quiet_NaN();
    }
    out = std::move(tile);
    return true;
}

}  // namespace fc3d
