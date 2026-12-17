// Finds FlightCore's DTED files and joins them into one GDAL VRT mosaic
// that osgEarth reads as a single elevation layer.
#pragma once
#include <filesystem>
#include <string>
#include <vector>

namespace fc3d {

// Lists the DTED files under root at any depth, each laid out as
// <lon folder>/<lat file> (e.g. e077/n12.dt2): terrain_data/dted/e077/n12.dt2
// and what File > Import DTED writes, imported/e077/n12.dt2. Only .dt0, .dt1 and
// .dt2 files count. When a cell has several levels, only the finest is kept
// (dt2 over dt1 over dt0); on an equal level the first path in sorted order
// wins. Both rules are FlightCore's TerrainLibrary's.
// Sorted by path; empty if root doesn't exist.
std::vector<std::filesystem::path> findDtedFiles(const std::filesystem::path& root);

// Writes a GDAL VRT at vrt that mosaics files at the highest resolution
// among them (GDALBuildVRT with -resolution highest). Returns false and
// sets error when there are no files or GDAL refuses.
bool buildDtedVrt(const std::vector<std::filesystem::path>& files, const std::filesystem::path& vrt,
                  std::string& error);

}  // namespace fc3d
