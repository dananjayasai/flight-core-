// E2: reading FlightCore's height files in the viewer. A baked edit tile and an import are the same
// format (spec 3.3): raw little-endian float32 rows north to south in a .flt, described by a GDAL EHdr
// .hdr beside it, -32768 for a void. HeightTile holds one in memory and answers heights exactly as
// Python's HeightRaster does, so the viewer draws the ground the line-of-sight checks read. No window or
// GPU is needed, so the Catch2 tests link it directly.
#pragma once
#include <string>
#include <vector>

namespace fc3d {

// One .flt/.hdr height file held in memory: rows north to south, NaN for voids.
struct HeightTile {
    int rows = 0, cols = 0;
    double west = 0, north = 0, lonStep = 0, latStep = 0;  // west/north: centre of the upper-left post
    std::vector<float> heights;                          // rows * cols, NaN where the file has the NODATA value
    double east() const { return west + (cols - 1) * lonStep; }
    double south() const { return north - (rows - 1) * latStep; }
    // Nearest-post height, as Python's HeightRaster.heights_m; NaN outside (half a post of margin) or void.
    double nearest(double lat, double lon) const;
    // Bilinear height with HeightRaster.grid_heights' void rule; NaN outside or where it gives NaN.
    double bilinear(double lat, double lon) const;
};

// Reads path (.flt) and its .hdr (NROWS, NCOLS, NBITS 32, PIXELTYPE FLOAT, BYTEORDER I, ULXMAP, ULYMAP,
// XDIM, YDIM, NODATA). False with error naming the file and the problem (missing, bad header, wrong size).
bool loadHeightTile(const std::string& path, HeightTile& out, std::string& error);

}  // namespace fc3d
