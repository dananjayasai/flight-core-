// Finds FlightCore's DTED files and joins them into one GDAL VRT mosaic
// that osgEarth reads as a single elevation layer.
#pragma once
#include <filesystem>
#include <string>
#include <vector>

namespace fc3d {

// Lists the DTED files under root, laid out as root/<lon folder>/<lat file>
// (e.g. e077/n12.dt2), the layout of terrain_data/dted. Only .dt0, .dt1 and
// .dt2 files count. When a cell has several levels, only the finest is kept
// (dt2 over dt1 over dt0), the same rule as FlightCore's TerrainLibrary.
// Sorted by path; empty if root doesn't exist.
std::vector<std::filesystem::path> findDtedFiles(const std::filesystem::path& root);

// Writes a GDAL VRT at vrt that mosaics files at the highest resolution
// among them (GDALBuildVRT with -resolution highest). Returns false and
// sets error when there are no files or GDAL refuses.
bool buildDtedVrt(const std::vector<std::filesystem::path>& files, const std::filesystem::path& vrt,
                  std::string& error);

}  // namespace fc3d
