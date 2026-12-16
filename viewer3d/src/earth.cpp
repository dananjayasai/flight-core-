// See earth.h.
#include "earth.h"

#include <filesystem>
#include <spdlog/spdlog.h>

#include <osgEarth/ElevationPool>
#include <osgEarth/GDAL>
#include <osgEarth/Map>
#include <osgEarth/XYZ>

#include "dted_index.h"

namespace fs = std::filesystem;

namespace fc3d {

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
            osg::ref_ptr<osgEarth::GDALElevationLayer> elevation = new osgEarth::GDALElevationLayer();
            elevation->setName("fc3d-dted");
            // Cap the elevation detail at level 9 (about 150 m posts, close to
            // the DTED 90 m data). Asking for level 10 or deeper (a camera
            // under ~4 km from the ground) crashes this PC's NVIDIA driver
            // inside the terrain draw call; deeper tiles are upsampled.
            elevation->setMaxDataLevel(9);
            elevation->setURL(osgEarth::URI(vrt.string()));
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
    return new osgEarth::MapNode(map.get());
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
    if (basemapDir == currentBasemap && labelsDir == currentLabels && findLayer(map, kBasemapLayer)) return;
    for (const char* name : {kBasemapLayer, kLabelsLayer}) {
        if (osgEarth::Layer* old = findLayer(map, name)) map->removeLayer(old);
    }
    currentBasemap = basemapDir;
    currentLabels = labelsDir;
    std::error_code ec;
    if (basemapDir.empty() || !fs::is_directory(basemapDir, ec)) {
        spdlog::warn("no map tiles at '{}': plain globe", basemapDir);
        return;
    }
    map->addLayer(makeTileLayer(kBasemapLayer, basemapDir, "jpg", 4).get());
    spdlog::info("imagery: {}", basemapDir);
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
