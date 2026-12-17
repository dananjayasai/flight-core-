// See dted_index.h.
#include "dted_index.h"

#include <algorithm>
#include <cctype>
#include <map>

#include <gdal.h>
#include <gdal_utils.h>
#include <spdlog/spdlog.h>

namespace fs = std::filesystem;

namespace fc3d {

// The DTED level of an extension: 2 for .dt2, 1 for .dt1, 0 for .dt0,
// -1 for anything else (case-insensitive).
static int dtedLevel(const fs::path& file) {
    std::string ext = file.extension().string();
    std::transform(ext.begin(), ext.end(), ext.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    if (ext == ".dt2") return 2;
    if (ext == ".dt1") return 1;
    if (ext == ".dt0") return 0;
    return -1;
}

std::vector<fs::path> findDtedFiles(const fs::path& root) {
    std::vector<fs::path> result;
    std::error_code ec;
    if (!fs::is_directory(root, ec)) return result;
    // Walk the whole tree, at any depth: File > Import DTED writes
    // imported/e077/n12.dt2, one folder deeper than the bundled e077/n12.dt2,
    // and FlightCore's TerrainLibrary uses rglob for the same reason. The
    // iterator is stepped by hand with an error code so an unreadable folder
    // or file is skipped with a warning instead of throwing out of the scan.
    std::vector<std::pair<int, fs::path>> candidates;  // (level, path)
    fs::recursive_directory_iterator it(root, fs::directory_options::skip_permission_denied, ec);
    const fs::recursive_directory_iterator end;
    while (!ec && it != end) {
        std::error_code entryEc;
        int level = dtedLevel(it->path());
        if (level >= 0 && it->is_regular_file(entryEc)) candidates.emplace_back(level, it->path());
        it.increment(ec);
    }
    if (ec) spdlog::warn("DTED root '{}' not fully read: {}", root.string(), ec.message());

    // Same pick as TerrainLibrary: paths in sorted order, and a cell's file is
    // replaced only by a strictly finer level (its "spacing < current"), so on
    // an equal level the first path in sorted order stays. The cell key is
    // "<lon folder>/<lat stem>" (e.g. "e077/n12"), whatever folders sit above.
    std::sort(candidates.begin(), candidates.end(),
              [](const auto& a, const auto& b) { return a.second < b.second; });
    std::map<std::string, std::pair<int, fs::path>> best;
    for (const auto& [level, path] : candidates) {
        std::string key = path.parent_path().filename().string() + "/" + path.stem().string();
        auto found = best.find(key);
        if (found == best.end() || level > found->second.first) best[key] = {level, path};
    }
    for (const auto& [key, value] : best) result.push_back(value.second);
    std::sort(result.begin(), result.end());
    return result;
}

bool buildDtedVrt(const std::vector<fs::path>& files, const fs::path& vrt, std::string& error) {
    if (files.empty()) {
        error = "no DTED files";
        return false;
    }
    GDALAllRegister();
    std::vector<std::string> names;
    for (const auto& f : files) names.push_back(f.string());
    std::vector<const char*> namePtrs;
    for (const auto& n : names) namePtrs.push_back(n.c_str());

    // "-resolution highest": DTED levels can differ per cell; keep the finest.
    char* argv[] = {const_cast<char*>("-resolution"), const_cast<char*>("highest"), nullptr};
    GDALBuildVRTOptions* options = GDALBuildVRTOptionsNew(argv, nullptr);
    int usageError = 0;
    fs::create_directories(vrt.parent_path());
    GDALDatasetH ds = GDALBuildVRT(vrt.string().c_str(), static_cast<int>(namePtrs.size()), nullptr,
                                   namePtrs.data(), options, &usageError);
    GDALBuildVRTOptionsFree(options);
    if (ds == nullptr || usageError) {
        error = "GDALBuildVRT failed for " + vrt.string();
        return false;
    }
    GDALClose(ds);  // writes the .vrt file
    return true;
}

}  // namespace fc3d
