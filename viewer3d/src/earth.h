// The osgEarth globe: DTED elevation from one GDAL VRT, map imagery from
// FlightCore's local XYZ tile folders, nothing from the network.
#pragma once
#include <string>

#include <osg/ref_ptr>
#include <osgEarth/MapNode>

namespace fc3d {

// Builds a geocentric Map with no cache. If dtedDir holds DTED files, they
// are mosaicked into tempDir/dted.vrt and added as a GDALElevationLayer;
// otherwise the ground is at sea level everywhere (logged). Imagery is added
// later by setImagery.
osg::ref_ptr<osgEarth::MapNode> buildEarth(const std::string& dtedDir, const std::string& tempDir);

// Replaces the imagery layers: basemapDir as an XYZ spherical-Mercator layer
// of {z}/{x}/{y}.jpg tiles (zoom 4 to 12, upsampled beyond), and labelsDir,
// when not empty, as a second transparent layer of .png tiles (zoom 8 to
// 12). An empty or missing basemapDir leaves the plain grey globe. Calling
// it again with the same folders does nothing.
void setImagery(osgEarth::MapNode* mapNode, const std::string& basemapDir, const std::string& labelsDir);

// The DTED height (metres above MSL) at lat/lon, read straight from the
// elevation data (not from drawn tiles). False where there is no data.
bool terrainHeight(osgEarth::MapNode* mapNode, double lat, double lon, double& out);

}  // namespace fc3d
