// See terrain_layer.h. EditElevationLayer is a custom osgEarth ElevationLayer: for each terrain tile key
// osgEarth asks for, it samples the baked edit tiles (HeightTile::bilinear) into a 257 x 257 height field,
// leaving NO_DATA_VALUE where no tile has a height so the layers below (imports, DTED) show through.
// TerrainLayers owns the layer set and the message handling.
#include "terrain_layer.h"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <mutex>
#include <set>
#include <spdlog/spdlog.h>

#include <osg/Shape>
#include <osgEarth/ElevationLayer>
#include <osgEarth/ElevationPool>
#include <osgEarth/GDAL>
#include <osgEarth/GeoData>
#include <osgEarth/Map>
#include <osgEarth/TerrainEngineNode>

#include "dted_index.h"
#include "earth.h"

namespace fs = std::filesystem;

namespace fc3d {

namespace {
const char* kEditsName = "fc3d-edits";
const char* kImportPrefix = "fc3d-import-";
// The edit grid's post spacing in degrees (1/3 arc-second) and the posts per height field served.
const double kPostDeg = 1.0 / 10800.0;
const unsigned kFieldPosts = 257;
// Finest and coarsest terrain levels the layer serves: the global-geodetic tile at level 14 has 257 posts
// about 4.8 m apart, finer than the edit grid's 10.3 m so resampling adds under a metre of error (level 13's
// 9.5 m posts, out of step with the grid, gave up to 2.3 m on 25 degree slopes), and below level 11 (34 m posts) a thin edit would alias into
// lone spikes, so those levels see no edits.
const unsigned kMaxDataLevel = 14;
const unsigned kMinLevel = 11;

}  // namespace

// Serves the baked edit tiles as one elevation layer on the global-geodetic profile.
class EditElevationLayer : public osgEarth::ElevationLayer {
public:
    META_Layer(osgEarth, EditElevationLayer, osgEarth::ElevationLayer::Options, osgEarth::ElevationLayer, FC3DEdits);

    // Replaces the tile list; safe while osgEarth worker threads read it. The layer's data extent is NOT
    // changed here: osgEarth's elevation pool indexes a layer's extents (and so how finely it samples) only
    // when the map's layer list changes, so extents that followed the tiles left the pool sampling edits at
    // the base DTED's coarser level (about 19 m posts, up to 4 m off) until a layer was added or removed.
    void setTiles(std::vector<std::shared_ptr<const HeightTile>> tiles) {
        std::lock_guard<std::mutex> lock(mutex_);
        tiles_ = std::move(tiles);
    }

protected:
    // The layer's fixed setup: global-geodetic profile, 257-post tiles, levels 11..14.
    void init() override {
        osgEarth::ElevationLayer::init();
        setProfile(osgEarth::Profile::create(osgEarth::Profile::GLOBAL_GEODETIC));
        setTileSize(kFieldPosts);
        setMinLevel(kMinLevel);
        setMaxDataLevel(kMaxDataLevel);
        // One fixed extent, the whole globe at levels 11..14 (see setTiles); where no tile lies the layer
        // answers "no data" at once (createHeightFieldImplementation), so the layers below show through.
        osgEarth::DataExtentList extents;
        extents.push_back(osgEarth::DataExtent(
            osgEarth::GeoExtent(osgEarth::SpatialReference::get("wgs84"), -180.0, -90.0, 180.0, 90.0), kMinLevel, kMaxDataLevel));
        setDataExtents(extents);
    }

    // Fills a 257 x 257 height field over key's extent from the tiles that overlap it (bilinear, the void
    // rule of HeightTile). INVALID when no tile overlaps or no post of the field gets a height.
    osgEarth::GeoHeightField createHeightFieldImplementation(const osgEarth::TileKey& key,
                                                             osgEarth::ProgressCallback*) const override {
        std::vector<std::shared_ptr<const HeightTile>> tiles;
        {
            std::lock_guard<std::mutex> lock(mutex_);
            tiles = tiles_;
        }
        const osgEarth::GeoExtent& ext = key.getExtent();
        std::vector<const HeightTile*> hits;
        for (const auto& t : tiles) {
            if (t->west - t->lonStep / 2 < ext.xMax() && t->east() + t->lonStep / 2 > ext.xMin() &&
                t->south() - t->latStep / 2 < ext.yMax() && t->north + t->latStep / 2 > ext.yMin()) {
                hits.push_back(t.get());
            }
        }
        if (hits.empty()) return osgEarth::GeoHeightField::INVALID;
        osg::ref_ptr<osg::HeightField> field = new osg::HeightField();
        field->allocate(kFieldPosts, kFieldPosts);
        double dx = ext.width() / (kFieldPosts - 1), dy = ext.height() / (kFieldPosts - 1);
        bool any = false;
        for (unsigned r = 0; r < kFieldPosts; ++r) {
            double lat = ext.yMin() + r * dy;  // osg::HeightField row 0 is the south edge
            for (unsigned c = 0; c < kFieldPosts; ++c) {
                double lon = ext.xMin() + c * dx, h = std::nan("");
                for (const HeightTile* t : hits) {
                    h = t->bilinear(lat, lon);
                    if (!std::isnan(h)) break;
                }
                if (std::isnan(h)) {
                    field->setHeight(c, r, NO_DATA_VALUE);
                } else {
                    field->setHeight(c, r, static_cast<float>(h));
                    any = true;
                }
            }
        }
        if (!any) return osgEarth::GeoHeightField::INVALID;
        return osgEarth::GeoHeightField(field.get(), ext);
    }

private:
    mutable std::mutex mutex_;
    std::vector<std::shared_ptr<const HeightTile>> tiles_;
};

TerrainLayers::TerrainLayers(osgEarth::MapNode* mapNode, const std::string& tempDir)
    : mapNode_(mapNode), tempDir_(tempDir) {}

TerrainLayers::~TerrainLayers() = default;

size_t TerrainLayers::tileCount() const { return tileCount_; }

// A file-name-safe form of an import id.
static std::string safeId(const std::string& id) {
    std::string out = id;
    for (char& ch : out) {
        if (!std::isalnum(static_cast<unsigned char>(ch))) ch = '_';
    }
    return out;
}

std::optional<std::array<double, 4>> TerrainLayers::apply(const TerrainMsg& message) {
    osgEarth::Map* map = mapNode_->getMap();
    bool importsChanged = false;
    if (!edit_) {
        edit_ = new EditElevationLayer();
        edit_->setName(kEditsName);
        importsChanged = true;  // the first message adds every layer
    }
    auto sameImports = [](const std::vector<ImportRef>& a, const std::vector<ImportRef>& b) {
        if (a.size() != b.size()) return false;
        for (size_t i = 0; i < a.size(); ++i) {
            if (a[i].id != b[i].id || a[i].files != b[i].files) return false;
        }
        return true;
    };
    if (!sameImports(imports_, message.imports)) importsChanged = true;

    // The edit tiles: load files not seen yet, drop the ones no longer listed.
    std::vector<std::shared_ptr<const HeightTile>> tiles;
    std::map<std::string, std::shared_ptr<const HeightTile>> keep;
    for (const TileRef& ref : message.tiles) {
        auto found = loaded_.find(ref.file);
        std::shared_ptr<const HeightTile> tile;
        if (found != loaded_.end()) {
            tile = found->second;
        } else {
            auto fresh = std::make_shared<HeightTile>();
            std::string error;
            if (!loadHeightTile(ref.file, *fresh, error)) {
                spdlog::error("terrain tile skipped: {}", error);
                continue;
            }
            tile = fresh;
        }
        keep[ref.file] = tile;
        tiles.push_back(tile);
    }
    loaded_ = std::move(keep);
    tileCount_ = tiles.size();

    if (importsChanged) {
        // Remove the edit layer and every import layer, then add the imports bottom to top and the edits last.
        osgEarth::LayerVector all;
        map->getLayers(all);
        for (const auto& layer : all) {
            if (layer->getName().rfind(kImportPrefix, 0) == 0) map->removeLayer(layer.get());
        }
        if (std::find(all.begin(), all.end(), edit_) != all.end()) map->removeLayer(edit_.get());
        for (auto it = message.imports.rbegin(); it != message.imports.rend(); ++it) {
            std::vector<fs::path> files(it->files.begin(), it->files.end());
            fs::path vrt = fs::path(tempDir_) / ("import_" + safeId(it->id) + ".vrt");
            std::string error;
            if (!buildDtedVrt(files, vrt, error)) {
                spdlog::error("import '{}' skipped: {}", it->id, error);
                continue;
            }
            // The same one-window tile read as the DTED layer (earth.h), so an edit on top of an import does not
            // wait for osgEarth's per-post read of the import's tiles either.
            osg::ref_ptr<MosaicElevationLayer> layer = new MosaicElevationLayer(std::string(kImportPrefix) + it->id, vrt.string());
            map->addLayer(layer.get());
            if (layer->getStatus().isError()) {
                spdlog::error("import '{}' failed to open: {}", it->id, layer->getStatus().message());
            }
        }
        imports_ = message.imports;
        edit_->setTiles(tiles);
        // The edit layer is on the map only while there are tiles: a layer that spans the globe (its data
        // extent) with nothing in it would still make the elevation pool sample every tile finely, and "no
        // edit tiles" must mean the map is exactly what it was without the layer.
        if (!tiles.empty()) map->addLayer(edit_.get());
        spdlog::info("terrain: {} imports, {} edit tiles", imports_.size(), tiles.size());
        edit_->dirty();
        return std::nullopt;
    }

    // Last tile gone: take the layer off the map (this redraws the whole globe by itself). First tile
    // arriving: put it on (the same whole redraw). Only with the layer staying on does the partial
    // invalidateRegion below apply.
    osgEarth::LayerVector present;
    map->getLayers(present);
    const bool onMap = std::find(present.begin(), present.end(), edit_) != present.end();
    edit_->setTiles(tiles);
    if (tiles.empty()) {
        if (onMap) map->removeLayer(edit_.get());
        return std::nullopt;
    }
    if (!onMap) {
        map->addLayer(edit_.get());
        edit_->dirty();
        return std::nullopt;
    }
    // A new revision makes the elevation pool drop what it cached from this layer, so picks and placed
    // objects read the new ground.
    edit_->dirty();
    if (fallbackRedraw_) {
        map->removeLayer(edit_.get());
        map->addLayer(edit_.get());
        return std::nullopt;
    }
    const osgEarth::SpatialReference* geo = mapNode_->getMapSRS()->getGeographicSRS();
    std::optional<std::array<double, 4>> redrawn;
    if (message.changed) {
        std::array<double, 4> box = *message.changed;
        box[0] -= kPostDeg; box[1] -= kPostDeg; box[2] += kPostDeg; box[3] += kPostDeg;
        mapNode_->getTerrainEngine()->invalidateRegion(osgEarth::GeoExtent(geo, box[0], box[1], box[2], box[3]), kMinLevel);
        redrawn = box;
    } else {
        mapNode_->getTerrainEngine()->invalidateRegion(osgEarth::GeoExtent(geo, -180.0, -90.0, 180.0, 90.0), kMinLevel);
    }
    return redrawn;
}

}  // namespace fc3d
