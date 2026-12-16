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
    // Cell key: "<lon folder>/<lat stem>", e.g. "e077/n12". Value: the finest file seen.
    std::map<std::string, std::pair<int, fs::path>> best;
    for (const auto& lonDir : fs::directory_iterator(root, ec)) {
        if (!lonDir.is_directory()) continue;
        std::error_code subEc;
        for (const auto& entry : fs::directory_iterator(lonDir.path(), subEc)) {
            int level = dtedLevel(entry.path());
            if (level < 0 || !entry.is_regular_file()) continue;
            std::string key = lonDir.path().filename().string() + "/" + entry.path().stem().string();
            auto it = best.find(key);
            if (it == best.end() || level > it->second.first) best[key] = {level, entry.path()};
        }
        if (subEc) spdlog::warn("DTED folder '{}' not fully read: {}", lonDir.path().string(), subEc.message());
    }
    if (ec) spdlog::warn("DTED root '{}' not fully read: {}", root.string(), ec.message());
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
