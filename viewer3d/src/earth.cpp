// See earth.h.
#include "earth.h"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <vector>
#include <spdlog/spdlog.h>

#include <gdal.h>
#include <ogr_srs_api.h>

#include <osgEarth/ElevationPool>
#include <osgEarth/GDAL>
#include <osgEarth/Map>
#include <osgEarth/XYZ>

#include "dted_index.h"

namespace fs = std::filesystem;

namespace fc3d {

MosaicElevationLayer::MosaicElevationLayer(const std::string& name, const std::string& path) : path_(path) {
    setName(name);
    setURL(osgEarth::URI(path));
}

MosaicElevationLayer::~MosaicElevationLayer() {
    if (dataset_) GDALClose(static_cast<GDALDatasetH>(dataset_));
}

osgEarth::GeoHeightField MosaicElevationLayer::createHeightFieldImplementation(const osgEarth::TileKey& key,
                                                                             osgEarth::ProgressCallback* progress) const {
    osg::ref_ptr<osg::HeightField> field = new osg::HeightField();
    if (readWindow(key, *field)) return osgEarth::GeoHeightField(field.get(), key.getExtent());
    return GDALElevationLayer::createHeightFieldImplementation(key, progress);
}

bool MosaicElevationLayer::readWindow(const osgEarth::TileKey& key, osg::HeightField& field) const {
    // Only keys osgEarth itself would fill: at or below the data extents' finest level (beyond it the
    // GDAL layer answers INVALID, which its own read reproduces).
    osgEarth::DataExtentList extents;
    getDataExtents(extents);
    unsigned maxLevel = 0;
    for (const auto& extent : extents) {
        if (!extent.maxLevel().isSet()) return false;
        maxLevel = std::max(maxLevel, extent.maxLevel().get());
    }
    if (extents.empty() || key.getLOD() > maxLevel) return false;
    if (!key.getProfile()->getSRS()->isGeographic()) return false;

    std::lock_guard<std::mutex> lock(mutex_);
    if (!openTried_) {
        openTried_ = true;
        // Only a north-up raster in geographic degrees, the key's own units (DTED and FlightCore's converted
        // imports are WGS84 lat/lon); anything else keeps osgEarth's read, which reprojects.
        GDALDatasetH ds = GDALOpen(path_.c_str(), GA_ReadOnly);
        OGRSpatialReferenceH srs = ds ? GDALGetSpatialRef(ds) : nullptr;
        if (ds && srs && OSRIsGeographic(srs) && GDALGetGeoTransform(ds, geo_) == CE_None && geo_[2] == 0.0 &&
            geo_[4] == 0.0) {
            dataset_ = ds;
            width_ = GDALGetRasterXSize(ds);
            height_ = GDALGetRasterYSize(ds);
            int has = 0;
            noData_ = GDALGetRasterNoDataValue(GDALGetRasterBand(ds, 1), &has);
            hasNoData_ = has != 0;
        } else if (ds) {
            GDALClose(ds);
        }
    }
    if (!dataset_) return false;

    // Each post's position in pixel units, centre-based (pixel i's centre is at i): the column of lon x is
    // (x - geo0) / geo1 - 0.5, the row of lat y is (y - geo3) / geo5 - 0.5, as osgEarth's GDAL read does.
    const unsigned posts = getTileSize();
    const osgEarth::GeoExtent& ext = key.getExtent();
    const double dx = ext.width() / (posts - 1), dy = ext.height() / (posts - 1);
    const double colWest = (ext.xMin() - geo_[0]) / geo_[1] - 0.5, colEast = (ext.xMax() - geo_[0]) / geo_[1] - 0.5;
    const double rowNorth = (ext.yMax() - geo_[3]) / geo_[5] - 0.5, rowSouth = (ext.yMin() - geo_[3]) / geo_[5] - 0.5;
    // Every post strictly inside the raster's pixel centres (no edge clamping case), and a window of at most
    // 2048 x 2048 pixels (levels 11 and finer here; coarser tiles go to osgEarth's read).
    // ponytail: coarse tiles, edge tiles and tiles over voids keep osgEarth's 0.9 s read; they are loaded once
    // at start-up or are rare (DTED voids, the coverage boundary), and terrain changes redraw levels >= 11 only.
    if (colWest < 1.0 || rowNorth < 1.0 || colEast > width_ - 2.0 || rowSouth > height_ - 2.0) return false;
    const int x0 = static_cast<int>(std::floor(colWest)), y0 = static_cast<int>(std::floor(rowNorth));
    const int x1 = static_cast<int>(std::ceil(colEast)), y1 = static_cast<int>(std::ceil(rowSouth));
    const int w = x1 - x0 + 1, h = y1 - y0 + 1;
    if (w > 2048 || h > 2048) return false;
    std::vector<float> pixels(static_cast<size_t>(w) * h);
    GDALRasterBandH band = GDALGetRasterBand(static_cast<GDALDatasetH>(dataset_), 1);
    if (GDALRasterIO(band, GF_Read, x0, y0, w, h, pixels.data(), w, h, GDT_Float32, 0, 0) != CE_None) return false;
    if (hasNoData_ && std::any_of(pixels.begin(), pixels.end(), [&](float v) { return v == static_cast<float>(noData_); })) {
        return false;  // a void under the tile: osgEarth's read decides what each post next to it gets
    }

    // Bilinear between the four pixel centres around each post, in the same arithmetic as osgEarth's GDAL
    // read (getInterpolatedDEMValue): rowMin/rowMax = floor/ceil of the row (one row when it is whole), the same
    // for columns, then the two-step blend in float.
    field.allocate(posts, posts);
    auto at = [&](int col, int row) { return pixels[static_cast<size_t>(row - y0) * w + (col - x0)]; };
    for (unsigned r = 0; r < posts; ++r) {
        const double row = (ext.yMin() + dy * r - geo_[3]) / geo_[5] - 0.5;  // field row 0 is the south edge
        const int rowMin = static_cast<int>(std::floor(row)), rowMax = static_cast<int>(std::ceil(row));
        for (unsigned c = 0; c < posts; ++c) {
            const double col = (ext.xMin() + dx * c - geo_[0]) / geo_[1] - 0.5;
            const int colMin = static_cast<int>(std::floor(col)), colMax = static_cast<int>(std::ceil(col));
            const float ll = at(colMin, rowMin), ul = at(colMin, rowMax), lr = at(colMax, rowMin), ur = at(colMax, rowMax);
            float value;
            if (colMax == colMin && rowMax == rowMin) {
                value = ll;
            } else if (colMax == colMin) {
                value = static_cast<float>((rowMax - row) * ll + (row - rowMin) * ul);
            } else if (rowMax == rowMin) {
                value = static_cast<float>((colMax - col) * ll + (col - colMin) * lr);
            } else {
                const float r1 = static_cast<float>((colMax - col) * ll + (col - colMin) * lr);
                const float r2 = static_cast<float>((colMax - col) * ul + (col - colMin) * ur);
                value = static_cast<float>((rowMax - row) * r1 + (row - rowMin) * r2);
            }
            field.setHeight(c, r, value);
        }
    }
    ++windowReads_;
    return true;
}

// Names of the two imagery layers, so setImagery can find and replace them.
static const char* kBasemapLayer = "fc3d-basemap";
static const char* kLabelsLayer = "fc3d-labels";

osg::ref_ptr<osgEarth::MapNode> buildEarth(const std::string& dtedDir, const std::string& tempDir) {
    osg::ref_ptr<osgEarth::Map> map = new osgEarth::Map();
    auto files = findDtedFiles(dtedDir);
    if (files.empty()) {
        spdlog::warn("no DTED files under '{}': terrain is flat at sea level", dtedDir);
    } else {
        fs::path vrt = fs::path(tempDir) / "dted.vrt";
        std::string error;
        if (buildDtedVrt(files, vrt, error)) {
            osg::ref_ptr<MosaicElevationLayer> elevation = new MosaicElevationLayer("fc3d-dted", vrt.string());
            map->addLayer(elevation.get());
            if (elevation->getStatus().isError()) {
                spdlog::error("DTED layer failed: {}", elevation->getStatus().message());
            } else {
                spdlog::info("DTED: {} files from '{}' via {}", files.size(), dtedDir, vrt.string());
            }
        } else {
            spdlog::error("DTED mosaic failed: {}", error);
        }
    }
    // Skirts: each terrain tile hangs a short skirt (2% of its size) below its edge, so the hairline gaps
    // that open between neighbouring tiles of different detail (seen along the edges of an edit tile, where
    // the height changes sharply from one level of detail to the next) show terrain and not the sky behind.
    osgEarth::MapNode::Options mapOptions;
    mapOptions.terrain().mutable_value().heightFieldSkirtRatio() = 0.02f;
    return new osgEarth::MapNode(map.get(), mapOptions);
}

// The layer named name, or nullptr.
static osgEarth::Layer* findLayer(osgEarth::Map* map, const char* name) {
    return map->getLayerByName(name);
}

// Builds one local XYZ image layer reading dir/{z}/{x}/{y}.<extension>.
static osg::ref_ptr<osgEarth::XYZImageLayer> makeTileLayer(const std::string& name, const std::string& dir,
                                                           const std::string& extension, unsigned minLevel) {
    osg::ref_ptr<osgEarth::XYZImageLayer> layer = new osgEarth::XYZImageLayer();
    layer->setName(name);
    layer->setURL(osgEarth::URI(dir + "/{z}/{x}/{y}." + extension));
    layer->setProfile(osgEarth::Profile::create(osgEarth::Profile::SPHERICAL_MERCATOR));
    layer->setMinLevel(minLevel);
    layer->setMaxDataLevel(12);  // the tile caches hold zoom 4..12; deeper tiles are upsampled
    return layer;
}

void setImagery(osgEarth::MapNode* mapNode, const std::string& basemapDir, const std::string& labelsDir) {
    osgEarth::Map* map = mapNode->getMap();
    static std::string currentBasemap, currentLabels;
    // The last basemap request found no tiles and added no layer, on this
    // map: the same request again has nothing to redo and nothing to log.
    static bool lastHadNoTiles = false;
    static const osgEarth::Map* lastMap = nullptr;
    // Compare normalised paths: init passes backslashes, scene messages forward slashes.
    auto norm = [](const std::string& path) {
        return path.empty() ? path : fs::path(path).lexically_normal().generic_string();
    };
    const std::string basemap = norm(basemapDir), labels = norm(labelsDir);
    // The basemap layer stays when its folder is the one already shown. Only a changed labels folder then
    // swaps the labels layer alone: replacing both (as this did before) threw away every basemap tile
    // already loaded, which happened on each open, as init shows the default basemap with no labels and
    // FlightCore's first scene names the same basemap with the labels folder.
    const bool keepBasemap = map == lastMap && basemap == currentBasemap &&
                             (findLayer(map, kBasemapLayer) || lastHadNoTiles);
    if (keepBasemap && labels == currentLabels) return;
    if (osgEarth::Layer* old = findLayer(map, kLabelsLayer)) map->removeLayer(old);
    currentLabels = labels;
    std::error_code ec;
    if (!keepBasemap) {
        if (osgEarth::Layer* old = findLayer(map, kBasemapLayer)) map->removeLayer(old);
        currentBasemap = basemap;
        lastMap = map;
        lastHadNoTiles = basemapDir.empty() || !fs::is_directory(basemapDir, ec);
        if (lastHadNoTiles) {
            spdlog::warn("no map tiles at '{}': plain globe", basemapDir);
            return;
        }
        map->addLayer(makeTileLayer(kBasemapLayer, basemapDir, "jpg", 4).get());
        spdlog::info("imagery: {}", basemapDir);
    }
    // Labels are drawn only over a basemap (as before); added after it, so they lie on top.
    if (lastHadNoTiles) return;
    if (!labelsDir.empty() && fs::is_directory(labelsDir, ec)) {
        map->addLayer(makeTileLayer(kLabelsLayer, labelsDir, "png", 8).get());
        spdlog::info("labels: {}", labelsDir);
    }
}

bool terrainHeight(osgEarth::MapNode* mapNode, double lat, double lon, double& out) {
    osgEarth::ElevationPool* pool = mapNode->getMap()->getElevationPool();
    osgEarth::ElevationPool::WorkingSet workingSet;
    osgEarth::GeoPoint point(mapNode->getMapSRS()->getGeographicSRS(), lon, lat, 0.0, osgEarth::ALTMODE_ABSOLUTE);
    osgEarth::ElevationSample sample = pool->getSample(point, &workingSet);
    if (!sample.hasData()) return false;
    out = sample.elevation().as(osgEarth::Units::METERS);
    return true;
}

}  // namespace fc3d
