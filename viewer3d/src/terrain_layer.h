// E2: the terrain layers on the globe above the DTED base. One GDAL elevation layer per import (each over a
// VRT of its files, named "fc3d-import-<id>") and, on top, one EditElevationLayer ("fc3d-edits") serving the
// baked tiles FlightCore wrote. osgEarth lets the later layer win where it has data, so the order is DTED,
// imports bottom to top, edits. A "terrain" message (messages.h) swaps them in and redraws just the changed
// area.
#pragma once
#include <array>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include <osg/ref_ptr>
#include <osgEarth/MapNode>

#include "messages.h"
#include "terrain_tiles.h"

namespace fc3d {

class EditElevationLayer;  // defined in terrain_layer.cpp

class TerrainLayers {
public:
    // mapNode: the globe the layers go on; tempDir: where the import VRTs are written.
    TerrainLayers(osgEarth::MapNode* mapNode, const std::string& tempDir);
    ~TerrainLayers();

    // Applies one terrain message: rebuilds the import layers when the imports list changed, hands the
    // edit layer its new tile list (loading new files, dropping unused ones), then redraws the changed
    // area (the whole globe when changed is null or the imports changed) through
    // TerrainEngine::invalidateRegion, and clears the elevation pool so placed objects and picks read the
    // new ground. Returns the bounds redrawn (or nothing for everything). Logs and skips a file it can't
    // read; the rest still applies.
    std::optional<std::array<double, 4>> apply(const TerrainMsg& message);

    // Redraw by removing and re-adding the edit layer instead of invalidateRegion (spec 13.1's fallback; the
    // self-test times both).
    void setFallbackRedraw(bool on) { fallbackRedraw_ = on; }

    // How many baked tiles the edit layer serves now.
    size_t tileCount() const;

private:
    osgEarth::MapNode* mapNode_;
    std::string tempDir_;
    osg::ref_ptr<EditElevationLayer> edit_;
    std::vector<ImportRef> imports_;                           // the import list now on the map
    std::map<std::string, std::shared_ptr<const HeightTile>> loaded_;  // edit tiles by file path (never rewritten)
    size_t tileCount_ = 0;
    bool fallbackRedraw_ = false;
};

}  // namespace fc3d
