// The osgEarth globe: DTED elevation from one GDAL VRT, map imagery from
// FlightCore's local XYZ tile folders, nothing from the network.
#pragma once
#include <atomic>
#include <mutex>
#include <string>

#include <osg/ref_ptr>
#include <osgEarth/GDAL>
#include <osgEarth/MapNode>

namespace fc3d {

// A GDAL elevation layer over one raster (the DTED VRT mosaic, or an import's VRT) that fills a terrain tile
// from ONE window read. osgEarth's own GDALElevationLayer reads each of a tile's 257 x 257 posts with four
// 1 x 1 RasterIO calls, about 0.9 s of CPU per tile over the 39-file DTED mosaic; the elevation pool re-reads
// such a tile after every terrain change (its cache is keyed by the map's revision), so each edit's first
// height read waited that long. Here a tile whose posts all fall inside the raster on void-free ground is read
// with one RasterIO of the pixels under it and interpolated exactly as osgEarth does (bilinear between the
// four pixel centres around each post), a few milliseconds. Every other tile (coarse levels whose window would
// be huge, tiles crossing the raster's edge, windows holding a void) goes to osgEarth's own read unchanged.
// Everything else (open, profile, data extents, levels) is GDALElevationLayer's.
class MosaicElevationLayer : public osgEarth::GDALElevationLayer {
public:
    // name: the layer's name; path: the raster file (opened by osgEarth and, for the window reads, here).
    MosaicElevationLayer(const std::string& name, const std::string& path);
    ~MosaicElevationLayer() override;

    // The tile for key: the one-window read when the tile qualifies (see the class comment), else osgEarth's.
    osgEarth::GeoHeightField createHeightFieldImplementation(const osgEarth::TileKey& key,
                                                             osgEarth::ProgressCallback* progress) const override;

    // osgEarth's own per-post read of the same tile, always (the reference the self-test compares with).
    osgEarth::GeoHeightField createHeightFieldReference(const osgEarth::TileKey& key) const {
        return GDALElevationLayer::createHeightFieldImplementation(key, nullptr);
    }

    // How many tiles the one-window read has served (the self-test checks its tiles really took that path).
    unsigned windowReads() const { return windowReads_.load(); }

private:
    // Fills field (257 x 257 or the layer's tile size, row 0 south) for key from one window read; false when
    // the tile does not qualify (the caller then uses osgEarth's read).
    bool readWindow(const osgEarth::TileKey& key, osg::HeightField& field) const;

    std::string path_;
    mutable std::mutex mutex_;              // GDAL datasets are not thread-safe: one reader at a time
    mutable void* dataset_ = nullptr;       // GDALDatasetH, opened on the first window read
    mutable bool openTried_ = false;
    mutable double geo_[6] = {0, 1, 0, 0, 0, -1};  // the raster's geotransform
    mutable int width_ = 0, height_ = 0;
    mutable bool hasNoData_ = false;
    mutable double noData_ = 0.0;
    mutable std::atomic<unsigned> windowReads_{0};  // counted on osgEarth's worker threads
};

// Builds a geocentric Map with no cache. If dtedDir holds DTED files, they
// are mosaicked into tempDir/dted.vrt and added as a MosaicElevationLayer;
// otherwise the ground is at sea level everywhere (logged). Imagery is added
// later by setImagery.
osg::ref_ptr<osgEarth::MapNode> buildEarth(const std::string& dtedDir, const std::string& tempDir);

// Replaces the imagery layers: basemapDir as an XYZ spherical-Mercator layer
// of {z}/{x}/{y}.jpg tiles (zoom 4 to 12, upsampled beyond), and labelsDir,
// when not empty, as a second transparent layer of .png tiles (zoom 8 to
// 12). An empty or missing basemapDir leaves the plain grey globe. Calling
// it again with the same folders does nothing; with only labelsDir changed
// it swaps the labels layer and keeps the basemap layer and its loaded tiles.
void setImagery(osgEarth::MapNode* mapNode, const std::string& basemapDir, const std::string& labelsDir);

// The DTED height (metres above MSL) at lat/lon, read straight from the
// elevation data (not from drawn tiles). False where there is no data.
bool terrainHeight(osgEarth::MapNode* mapNode, double lat, double lon, double& out);

}  // namespace fc3d
