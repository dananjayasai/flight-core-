// See overlays.h.
#include "overlays.h"
#include "terrain_edit.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <optional>
#include <set>

#include <osg/CullFace>
#include <osg/Depth>
#include <osg/LineWidth>
#include <osg/Point>
#include <osgEarth/GLUtils>
#include <osgEarth/Registry>
#include <osgEarth/ShaderGenerator>
#include <osgEarth/Style>
#include <spdlog/spdlog.h>

namespace fc3d {

namespace {

// value rounded to the nearest multiple of step.
double roundTo(double value, double step) { return std::round(value / step) * step; }

// The translucent drawing state described in overlays.h.
void makeTranslucent(osg::StateSet* ss) {
    ss->setMode(GL_BLEND, osg::StateAttribute::ON);
    ss->setMode(GL_CULL_FACE, osg::StateAttribute::OFF);
    ss->setAttributeAndModes(new osg::Depth(osg::Depth::LEQUAL, 0.0, 1.0, false));
    ss->setRenderingHint(osg::StateSet::TRANSPARENT_BIN);
    osgEarth::GLUtils::setLighting(ss, osg::StateAttribute::OFF);
}

// An empty, growable line geometry: one colour for all of it, or (when
// perVertex) a colour per vertex. Its vertex array and DrawArrays are
// filled by the caller.
osg::ref_ptr<osg::Geometry> makeLines(GLenum mode, bool perVertex, const osg::Vec4& colour) {
    osg::ref_ptr<osg::Geometry> geometry = new osg::Geometry();
    geometry->setUseVertexBufferObjects(true);
    geometry->setDataVariance(osg::Object::DYNAMIC);
    geometry->setVertexArray(new osg::Vec3Array());
    osg::ref_ptr<osg::Vec4Array> colours = new osg::Vec4Array();
    if (perVertex) {
        geometry->setColorArray(colours.get(), osg::Array::BIND_PER_VERTEX);
    } else {
        colours->push_back(colour);
        geometry->setColorArray(colours.get(), osg::Array::BIND_OVERALL);
    }
    geometry->addPrimitiveSet(new osg::DrawArrays(mode, 0, 0));
    return geometry;
}

// Line drawing state: 2 px wide, unlit.
void lineState(osg::StateSet* ss) {
    ss->setAttributeAndModes(new osg::LineWidth(2.0f));
    osgEarth::GLUtils::setLighting(ss, osg::StateAttribute::OFF);
}

// world for a geographic point at an absolute altitude.
osg::Vec3d worldOf(const osgEarth::SpatialReference* geoSrs, double lat, double lon, double alt_m) {
    osg::Vec3d world;
    osgEarth::GeoPoint(geoSrs, lon, lat, alt_m, osgEarth::ALTMODE_ABSOLUTE).toWorld(world);
    return world;
}

// The access label look: white text in the scene's Small font (12 px by
// default) with the scene's outline (a thin black halo by default), centred.
osgEarth::Style accessLabelStyle(const LabelFonts& fonts) {
    osgEarth::Style style;
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->fill().mutable_value().color() = osgEarth::Color::White;
    applyLabelFont(*text, fonts, "small");
    text->alignment() = osgEarth::TextSymbol::ALIGN_CENTER_CENTER;
    text->declutter() = false;
    text->encoding() = osgEarth::TextSymbol::ENCODING_UTF8;  // the "·" in "Pd 0.20 · terrain"
    return style;
}

// A contour's distance label: text in the object's colour, one font size
// below its name label (Small, 12 px, by default), just above its point.
osgEarth::Style contourLabelStyle(const osg::Vec4& colour, const LabelFonts& fonts, const std::string& size) {
    osgEarth::Style style = accessLabelStyle(fonts);
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->fill().mutable_value().color() = osgEarth::Color(colour);
    applyLabelFont(*text, fonts, smallerFont(size));
    text->alignment() = osgEarth::TextSymbol::ALIGN_CENTER_BOTTOM;
    return style;
}

// The point north_m north and east_m east of (lat, lon) on a spherical Earth, as (lat, lon). Good to a
// fraction of a percent at contour distances; it only places drawn lines and labels.
LatLon offsetLatLon(double lat, double lon, double north_m, double east_m) {
    const double earthRadius = 6371000.0;
    double dLat = north_m / earthRadius * 180.0 / kPi;
    double dLon = east_m / (earthRadius * std::max(1.0e-6, std::cos(lat * kPi / 180.0))) * 180.0 / kPi;
    return {lat + dLat, lon + dLon};
}

// A contour distance as text: "25 km", "2.5 km", "800 m".
std::string distanceText(double metres) {
    char text[32];
    if (metres < 1000.0) {
        std::snprintf(text, sizeof text, "%.0f m", metres);
    } else {
        std::snprintf(text, sizeof text, "%g km", std::round(metres / 100.0) / 10.0);
    }
    return text;
}

// The ridge marker look: the access label style with a red fill, 16 px, in
// osgEarth's default font whatever the scene's fonts (its "×" glyph is in it).
osgEarth::Style ridgeLabelStyle() {
    osgEarth::Style style = accessLabelStyle(LabelFonts{});
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->fill().mutable_value().color() = osgEarth::Color(0.95f, 0.15f, 0.1f, 1.0f);
    text->size() = 16.0f;
    return style;
}

// A beam's shape rounded for the mesh cache (sector: half_az, el_min..el_max; cone: half_az, half_el;
// both: range). beamShape fills it, the rotation (ENU, column vectors) that turns the mesh from
// "pointing north, level" to the beam's azimuth and elevation, and key, the cache key naming shape and
// size (the caller appends the colour); it builds no mesh, so a cache hit costs only this.
// Sectors carry their elevation span in the mesh and turn only in azimuth; cones are raised to the
// elevation, then turned.
struct BeamShape {
    bool sector = false;
    double halfAz = 0, halfEl = 0, elMin = 0, elMax = 0, range = 0;
};
BeamShape beamShape(const Beam& beam, Mat3& rotation, std::string& key) {
    BeamShape shape;
    shape.range = std::max(100.0, roundTo(beam.range_m, 100.0));
    char text[120];
    if (beam.shape == "sector") {
        shape.sector = true;
        shape.halfAz = std::clamp(roundTo(beam.half_az_deg, 0.1), 0.5, 180.0);
        double halfEl = std::clamp(roundTo(beam.half_el_deg, 0.1), 0.5, 90.0);
        shape.elMin = std::max(-90.0, roundTo(beam.el_deg, 0.1) - halfEl);
        shape.elMax = std::min(90.0, roundTo(beam.el_deg, 0.1) + halfEl);
        std::snprintf(text, sizeof text, "S %.1f %.1f %.1f %.0f", shape.halfAz, shape.elMin, shape.elMax, shape.range);
        rotation = rotZ(-beam.az_deg);
    } else {
        // A cone wider than 89.9 degrees isn't a cone (FlightCore never sends one).
        shape.halfAz = std::clamp(roundTo(beam.half_az_deg, 0.1), 0.2, 89.9);
        shape.halfEl = std::clamp(roundTo(beam.half_el_deg, 0.1), 0.2, 89.9);
        std::snprintf(text, sizeof text, "C %.1f %.1f %.0f", shape.halfAz, shape.halfEl, shape.range);
        rotation = rotZ(-beam.az_deg) * rotX(beam.el_deg);
    }
    key = text;
    return shape;
}

// The mesh of a beam shape, pointing north and level from the apex at the origin: a sector mesh with
// about 5 degree steps, or a 24-segment cone.
Mesh buildBeamMesh(const BeamShape& shape) {
    if (!shape.sector) return coneMesh(shape.halfAz, shape.halfEl, shape.range, 24);
    int azSteps = std::clamp(static_cast<int>(std::ceil(2.0 * shape.halfAz / 5.0)), 4, 72);
    int elSteps = std::clamp(static_cast<int>(std::ceil((shape.elMax - shape.elMin) / 5.0)), 2, 36);
    return sectorMesh(shape.halfAz, shape.elMin, shape.elMax, shape.range, azSteps, elSteps);
}

}  // namespace

osg::Vec4 reasonColour(const std::string& reason) {
    if (reason == "detected") return {0.2f, 0.9f, 0.3f, 1.0f};
    if (reason == "terrain") return {0.95f, 0.25f, 0.2f, 1.0f};
    if (reason == "body") return {0.9f, 0.2f, 0.85f, 1.0f};
    if (reason == "range") return {0.6f, 0.6f, 0.6f, 1.0f};
    if (reason == "sector") return {1.0f, 0.7f, 0.1f, 1.0f};
    return {1.0f, 0.45f, 0.2f, 1.0f};
}

osg::ref_ptr<osg::Geode> meshGeode(const Mesh& mesh, const osg::Vec4& colour, bool farShellOnly,
                                   osg::StateSet* shared) {
    osg::ref_ptr<osg::Vec3Array> vertices = new osg::Vec3Array();
    vertices->reserve(mesh.vertices.size());
    for (const Vec3& v : mesh.vertices) vertices->push_back(osg::Vec3(v.x, v.y, v.z));
    osg::ref_ptr<osg::DrawElementsUInt> triangles = new osg::DrawElementsUInt(GL_TRIANGLES);
    triangles->assign(mesh.triangles.begin(), mesh.triangles.end());
    osg::ref_ptr<osg::Vec4Array> colours = new osg::Vec4Array(1);
    (*colours)[0] = colour;
    osg::ref_ptr<osg::Geometry> geometry = new osg::Geometry();
    geometry->setUseVertexBufferObjects(true);
    geometry->setVertexArray(vertices.get());
    geometry->setColorArray(colours.get(), osg::Array::BIND_OVERALL);
    geometry->addPrimitiveSet(triangles.get());
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(geometry.get());
    if (shared) {
        geode->setStateSet(shared);  // an earlier geode's finished state: nothing to build or generate
        return geode;
    }
    makeTranslucent(geode->getOrCreateStateSet());
    if (farShellOnly) {
        // Cull the shell facing the camera (front faces), keep the far one.
        // Culling back faces instead would make a dome vanish from inside.
        geode->getStateSet()->setAttributeAndModes(new osg::CullFace(osg::CullFace::FRONT),
                                                   osg::StateAttribute::ON);
    }
    osgEarth::Registry::shaderGenerator().run(geode.get());
    return geode;
}

Overlays::Overlays(osgEarth::MapNode* mapNode, const ObjectSet& objects)
    : mapNode_(mapNode), geoSrs_(mapNode->getMapSRS()->getGeographicSRS()), objects_(objects) {
    auto makeGroup = [this](const char* name) {
        osg::ref_ptr<osg::Group> group = new osg::Group();
        group->setName(name);
        mapNode_->addChild(group.get());
        return group;
    };
    beamsRoot_ = makeGroup("fc3d-beams");
    accessRoot_ = makeGroup("fc3d-access");
    ringsRoot_ = makeGroup("fc3d-rings");
    trailsRoot_ = makeGroup("fc3d-trails");
    routesRoot_ = makeGroup("fc3d-routes");
    contoursRoot_ = makeGroup("fc3d-contours");
    fenceRoot_ = makeGroup("fc3d-fence");
    fenceRoot_->setNodeMask(0u);  // the fence layer is off until a scene turns it on

    accessAnchor_ = new osg::MatrixTransform();
    accessLines_ = makeLines(GL_LINES, true, osg::Vec4());
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(accessLines_.get());
    lineState(geode->getOrCreateStateSet());
    osgEarth::Registry::shaderGenerator().run(geode.get());
    accessAnchor_->addChild(geode.get());
    accessRoot_->addChild(accessAnchor_.get());
}

osg::Vec4 Overlays::beamColour(const Beam& beam) const {
    float alpha = stackedAlpha(beam.faint ? kFaintBeamAlphaMax : kBeamAlphaMax, beamCount_);
    return osg::Vec4(beam.colour[0], beam.colour[1], beam.colour[2], alpha);
}

osg::ref_ptr<osg::Geode> Overlays::meshFor(const Beam& beam, osg::Matrixd& rotation) {
    osg::Vec4 colour = beamColour(beam);
    Mat3 turn;
    std::string key;
    BeamShape shape = beamShape(beam, turn, key);
    rotation = toOsg(turn);
    char part[80];
    std::snprintf(part, sizeof part, " %.3f %.3f %.3f %.5f", colour.r(), colour.g(), colour.b(), colour.a());
    key += part;
    auto found = meshCache_.find(key);
    if (found != meshCache_.end()) return found->second;
    // ponytail: the cache is simply emptied past 512 shapes; an LRU would
    // keep hot shapes, needed only if attachments change size constantly.
    if (meshCache_.size() >= 512) meshCache_.clear();
    // One shell only (front faces culled): beams stack as much as domes do.
    osg::ref_ptr<osg::Geode> geode = meshGeode(buildBeamMesh(shape), colour, true);
    meshCache_[key] = geode;
    return geode;
}

// The beam's mesh with every non-apex vertex pulled in by cutMesh to the limit of its ENU direction
// (az, el from the owner's position): 0 when the owner's body mask for this attachment blocks that
// direction at the owner's drawn heading/pitch/roll (ground kinds: facing, 0, 0), else the table's cut
// range. cutRange is a horizontal range and the vertices are at slant distances, so it is divided by
// cos(el) (el clamped to +-89 deg); +infinity (no table, or the ray clears all terrain) leaves the vertex
// alone. Drawn far shell only with the current beam alpha, like a cached beam.
// Cached per (owner, attachment, faint) in cutCache_: the key holds everything the cut depends on (shape,
// colour and alpha, the exact az/el, the table's identity and file, and for a body mask its bits' hash
// and the pose to 0.1 deg), so a beam that hasn't moved reuses its node and nothing is rebuilt. Every
// cut beam shares one state set (its colour is per geometry): the first one built makes it, the rest
// skip that work (meshGeode's shared argument).
osg::ref_ptr<osg::Geode> Overlays::cutBeamNode(const Beam& beam, const HorizonTable* table, const BodyMask* body,
                                               osg::Matrixd& rotation) {
    Mat3 turn;
    std::string key;
    BeamShape shape = beamShape(beam, turn, key);
    const osg::Vec4 colour = beamColour(beam);
    const ObjectNode* owner = objects_.find(beam.owner_id);
    const Pose pose = owner ? owner->pose : Pose{};
    char part[160];
    std::snprintf(part, sizeof part, " %.3f %.3f %.3f %.5f az %.3f el %.3f", colour.r(), colour.g(), colour.b(),
                  colour.a(), beam.az_deg, beam.el_deg);
    key += part;
    if (table) {
        std::snprintf(part, sizeof part, " table %p", static_cast<const void*>(table));
        key += part;
        if (maskEntries_) {
            auto entry = maskEntries_->find(beam.owner_id);
            if (entry != maskEntries_->end()) key += " " + entry->second.file;
        }
    }
    if (body) {
        std::snprintf(part, sizeof part, " body %zx pose %.1f %.1f %.1f", body->hash, pose.heading_deg,
                      pose.pitch_deg, pose.roll_deg);
        key += part;
    }
    CutBeam& cached = cutCache_[{beam.owner_id, beam.attachment_id, beam.faint}];
    if (cached.geode && cached.key == key) {
        rotation = cached.rotation;
        return cached.geode;
    }
    Mesh mesh = buildBeamMesh(shape);
    cutMesh(mesh, turn, [&](double az, double el) {
        if (body) {
            double azBody = 0, elBody = 0;
            bodyDirection(pose.heading_deg, pose.pitch_deg, pose.roll_deg, az, el, azBody, elBody);
            if (bodyBlocked(body->grid, azBody, elBody)) return 0.0;
        }
        if (!table) return std::numeric_limits<double>::infinity();
        return cutRange(*table, az, el) / std::cos(std::clamp(el, -89.0, 89.0) * kPi / 180.0);
    });
    osg::ref_ptr<osg::Geode> geode = meshGeode(mesh, colour, true, cutBeamState_.get());
    if (!cutBeamState_) cutBeamState_ = geode->getStateSet();
    rotation = toOsg(turn);
    cached = CutBeam{key, rotation, geode};
    ++cutRebuilt_;
    return geode;
}

void Overlays::applyScene(const SceneMsg& scene) {
    beamsRoot_->setNodeMask(scene.layers.beams ? ~0u : 0u);
    accessRoot_->setNodeMask(scene.layers.access ? ~0u : 0u);
    ringsRoot_->setNodeMask(scene.layers.rings != "off" ? ~0u : 0u);
    trailsRoot_->setNodeMask(scene.layers.trails ? ~0u : 0u);
    routesRoot_->setNodeMask(scene.layers.routes ? ~0u : 0u);
    fenceRoot_->setNodeMask(scene.layers.fence ? ~0u : 0u);
    cutBeamsOn_ = scene.layers.cut_beams;
    accessReasonsOn_ = scene.layers.access_reasons;
    // The body masks, decoded once per scene; a mask that fails to decode is logged and not applied.
    bodyMasks_.clear();
    for (const SceneObject& o : scene.objects) {
        for (const auto& [attachment, bits] : o.body_masks) {
            std::string error;
            std::optional<std::vector<uint8_t>> grid = decodeBodyMask(bits, error);
            if (grid) {
                bodyMasks_[{o.id, attachment}] = BodyMask{std::move(*grid), std::hash<std::string>{}(bits)};
            } else {
                spdlog::warn("scene: body mask of {} attachment {} ignored: {}", o.id, attachment, error);
            }
        }
    }
    trailSeconds_ = std::max(1.0, scene.trail_seconds);
    // New fonts (group D2): the pooled access labels take them now; contours rebuild (their key has them).
    std::string fontsNow = fontsKey(scene.fonts);
    fonts_ = scene.fonts;
    if (fontsNow != fontsKey_) {
        fontsKey_ = fontsNow;
        for (auto& label : accessLabels_) label->setStyle(accessLabelStyle(fonts_));
    }
    rebuildRings(scene);
    rebuildRoutes(scene);
    rebuildContours(scene);
    std::set<std::string> moving;
    for (const SceneObject& o : scene.objects) {
        if (isMovingKind(o.kind)) moving.insert(o.id);
    }
    for (auto it = trails_.begin(); it != trails_.end();) {
        if (moving.count(it->first) == 0) {
            trailsRoot_->removeChild(it->second.anchor.get());
            it = trails_.erase(it);
        } else {
            ++it;
        }
    }
}

void Overlays::applyState(const StateMsg& state) {
    beamsRoot_->removeChildren(0, beamsRoot_->getNumChildren());
    beams_.clear();
    // N for the stacked alpha: the beams that will actually be drawn.
    beamCount_ = 0;
    for (const Beam& beam : state.beams) {
        if (beam.range_m > 0.0) ++beamCount_;
    }
    beamAlpha_ = beamCount_ ? stackedAlpha(kBeamAlphaMax, beamCount_) : 0.0f;
    cutBeams_ = 0;
    cutRebuilt_ = 0;
    std::set<CutKey> cutSeen;  // the cut beams of this state; cached ones not among them are dropped
    for (const Beam& beam : state.beams) {
        if (beam.range_m <= 0.0) continue;
        BeamDraw draw{beam.owner_id, osg::Matrixd(), new osg::MatrixTransform()};
        // With cut_beams on, a beam whose owner has a horizon table (a ground emitter) or a body mask
        // for this attachment is cut and built fresh; every other beam uses the mesh cache.
        const HorizonTable* table = nullptr;
        const BodyMask* body = nullptr;
        if (cutBeamsOn_) {
            if (tables_) {
                auto found = tables_->find(beam.owner_id);
                if (found != tables_->end()) table = &found->second;
            }
            auto mask = bodyMasks_.find({beam.owner_id, beam.attachment_id});
            if (mask != bodyMasks_.end()) body = &mask->second;
        }
        if (table || body) {
            draw.transform->addChild(cutBeamNode(beam, table, body, draw.rotation).get());
            cutSeen.insert({beam.owner_id, beam.attachment_id, beam.faint});
            ++cutBeams_;
        } else {
            draw.transform->addChild(meshFor(beam, draw.rotation).get());
        }
        draw.transform->setNodeMask(0u);  // shown by update() once its owner is placed
        beamsRoot_->addChild(draw.transform.get());
        beams_.push_back(draw);
    }
    for (auto it = cutCache_.begin(); it != cutCache_.end();) {
        it = cutSeen.count(it->first) ? std::next(it) : cutCache_.erase(it);
    }
    access_ = state.access;
}

void Overlays::setTables(const std::map<std::string, HorizonTable>* tables,
                         const std::map<std::string, MaskEntry>* entries) {
    tables_ = tables;
    maskEntries_ = entries;
    rebuildFences();
}

void Overlays::rebuildFences() {
    // The key: every table's id with the file it came from (the App reloads a table only when its file
    // changes) and its display range. Equal key, same fences.
    std::string key;
    char part[64];
    if (tables_ && maskEntries_) {
        for (const auto& [id, table] : *tables_) {
            auto entry = maskEntries_->find(id);
            if (entry == maskEntries_->end()) continue;
            std::snprintf(part, sizeof part, " %.1f", entry->second.range_m);
            key += "|" + id + " " + entry->second.file + part;
        }
    }
    if (key == fenceKey_) return;
    fenceKey_ = key;
    fenceRoot_->removeChildren(0, fenceRoot_->getNumChildren());
    if (!tables_ || !maskEntries_) return;
    // Every fence gets the same alpha, from how many are built (see kStackBudget).
    size_t fences = 0;
    for (const auto& [id, table] : *tables_) {
        auto entry = maskEntries_->find(id);
        if (entry != maskEntries_->end() && entry->second.range_m > 0.0) ++fences;
    }
    osg::ref_ptr<osg::StateSet> sheetState, outlineState;  // set by the first fence, shared by the rest
    for (const auto& [id, t] : *tables_) {
        auto entry = maskEntries_->find(id);
        if (entry == maskEntries_->end() || entry->second.range_m <= 0.0) continue;
        const double range = entry->second.range_m;
        // One emitter's fence (spec 7.3): for each bearing i, the horizon ray from the ridge point out to the
        // display range at that bearing's final horizon angle; neighbouring bearings joined into quads; the
        // ridge points joined into a solid outline. Positions in world space relative to the emitter's ECEF
        // point (an anchor transform), so float vertices keep centimetre precision.
        const osg::Vec3d anchor = worldOf(geoSrs_, t.lat, t.lon, t.height_m);
        auto pointAt = [&](int i, double r, double angle) {
            double lat = 0, lon = 0;
            destination(t.lat, t.lon, i * kAzStepDeg, r, lat, lon);
            return worldOf(geoSrs_, lat, lon, heightAlong(t.height_m, r, angle)) - anchor;
        };
        // inner[i] / outer[i]: the mesh vertex indices of bearing i's two points, -1 when skipped (its
        // ridge is at or beyond the display range).
        Mesh mesh;
        std::vector<int> inner(t.nAz, -1), outer(t.nAz, -1);
        // The outline: one GL_LINES segment between the ridge points of each pair of neighbouring bearings
        // that are both present (the same test as the sheet's quads), so a skipped bearing leaves a gap
        // rather than a straight chord through the air to the next ridge point.
        osg::ref_ptr<osg::Geometry> outline = makeLines(GL_LINES, false, osg::Vec4(0.95f, 0.55f, 0.15f, 0.8f));
        auto* outlineVertices = static_cast<osg::Vec3Array*>(outline->getVertexArray());
        for (int i = 0; i < t.nAz; ++i) {
            FencePoint fp = fencePoint(t, i);
            if (fp.range_m >= range) continue;
            osg::Vec3d in = pointAt(i, fp.range_m, fp.angle_deg), out = pointAt(i, range, fp.angle_deg);
            inner[i] = static_cast<int>(mesh.vertices.size());
            mesh.vertices.push_back({in.x(), in.y(), in.z()});
            outer[i] = static_cast<int>(mesh.vertices.size());
            mesh.vertices.push_back({out.x(), out.y(), out.z()});
        }
        // Two triangles per quad between bearing i and i + 1 (clockwise from above), both present. The
        // winding (inner i, outer i, inner i+1) makes each front face point down and away from the
        // emitter, so with front faces culled (meshGeode farShellOnly, as the domes and beams) the sheet
        // shows from above, the usual view, as one layer per pixel.
        for (int i = 0; i < t.nAz; ++i) {
            int j = (i + 1) % t.nAz;
            if (inner[i] < 0 || inner[j] < 0) continue;
            unsigned quad[6] = {unsigned(inner[i]), unsigned(outer[i]), unsigned(inner[j]),
                                unsigned(inner[j]), unsigned(outer[i]), unsigned(outer[j])};
            mesh.triangles.insert(mesh.triangles.end(), quad, quad + 6);
            for (int k : {inner[i], inner[j]}) {
                const Vec3& v = mesh.vertices[size_t(k)];
                outlineVertices->push_back(osg::Vec3(v.x, v.y, v.z));
            }
        }
        osg::ref_ptr<osg::MatrixTransform> transform = new osg::MatrixTransform(osg::Matrixd::translate(anchor));
        // Every fence shares the first one's state sets (sheet and outline), so drawing them all costs one
        // shader program and state change, not one per fence, and only the first is generated.
        osg::ref_ptr<osg::Geode> sheet = meshGeode(
            mesh, osg::Vec4(0.95f, 0.55f, 0.15f, stackedAlpha(kFenceAlphaMax, fences)), true, sheetState.get());
        if (!sheetState) sheetState = sheet->getStateSet();
        transform->addChild(sheet.get());
        static_cast<osg::DrawArrays*>(outline->getPrimitiveSet(0))->setCount(outlineVertices->size());
        osg::ref_ptr<osg::Geode> outlineGeode = new osg::Geode();
        outlineGeode->addDrawable(outline.get());
        if (outlineState) {
            outlineGeode->setStateSet(outlineState.get());
        } else {
            lineState(outlineGeode->getOrCreateStateSet());
            outlineGeode->getStateSet()->setMode(GL_BLEND, osg::StateAttribute::ON);  // the outline is translucent
            osgEarth::Registry::shaderGenerator().run(outlineGeode.get());
            outlineState = outlineGeode->getStateSet();
        }
        transform->addChild(outlineGeode.get());
        fenceRoot_->addChild(transform.get());
    }
}

void Overlays::rebuildRings(const SceneMsg& scene) {
    // The key holds everything the rings depend on; equal key, same rings.
    std::string key = scene.layers.rings;
    char part[160];
    for (const SceneObject& o : scene.objects) {
        if (!o.range_m || *o.range_m <= 0.0 || !o.visible) continue;
        std::snprintf(part, sizeof part, "|%s %s %.6f %.6f %.0f %.1f %s", o.id.c_str(), o.kind.c_str(),
                      o.lat.value_or(0.0), o.lon.value_or(0.0), *o.range_m, o.mast_height_m, o.colour.c_str());
        key += part;
    }
    if (key == ringsKey_) return;
    ringsKey_ = key;
    ringsRoot_->removeChildren(0, ringsRoot_->getNumChildren());
    draped_.clear();
    following_.clear();
    domeAlpha_ = 0.0f;
    if (scene.layers.rings == "off") return;
    // Every dome gets the same alpha, chosen from how many are being built,
    // so the stacked opacity stays bounded (see kStackBudget). Recomputed
    // here, i.e. exactly when the dome set changes; the meshes are built with it.
    if (scene.layers.rings == "dome") {
        size_t domes = 0;
        for (const SceneObject& o : scene.objects) {
            if (o.range_m && *o.range_m > 0.0 && o.visible) ++domes;
        }
        if (domes > 0) domeAlpha_ = stackedAlpha(kDomeAlphaMax, domes);
    }

    for (const SceneObject& o : scene.objects) {
        if (!o.range_m || *o.range_m <= 0.0 || !o.visible) continue;
        osg::Vec4 colour = objectColour(o);
        if (scene.layers.rings != "dome" && !isMovingKind(o.kind) && !(o.lat && o.lon)) continue;  // nowhere to drape
        if (scene.layers.rings == "dome") {
            colour.a() = domeAlpha_;
            Follower follower{o.id, new osg::MatrixTransform()};
            follower.transform->addChild(meshGeode(sectorMesh(180.0, 0.0, 90.0, *o.range_m, 36, 9), colour, true).get());
            // A thin outline at the dome's base circle, so its extent stays
            // readable at the dome's very low alpha. Same ENU frame as the dome.
            osg::Vec4 outline(colour.r(), colour.g(), colour.b(), kDomeOutlineAlpha);
            osg::ref_ptr<osg::Geometry> base = makeLines(GL_LINE_LOOP, false, outline);
            auto* baseVertices = static_cast<osg::Vec3Array*>(base->getVertexArray());
            for (int i = 0; i < 72; ++i) {
                double a = 2.0 * kPi * i / 72.0;
                baseVertices->push_back(osg::Vec3(*o.range_m * std::sin(a), *o.range_m * std::cos(a), 0.0f));
            }
            static_cast<osg::DrawArrays*>(base->getPrimitiveSet(0))->setCount(baseVertices->size());
            osg::ref_ptr<osg::Geode> baseGeode = new osg::Geode();
            baseGeode->addDrawable(base.get());
            lineState(baseGeode->getOrCreateStateSet());
            baseGeode->getStateSet()->setMode(GL_BLEND, osg::StateAttribute::ON);  // the outline is translucent
            osgEarth::Registry::shaderGenerator().run(baseGeode.get());
            follower.transform->addChild(baseGeode.get());
            follower.transform->setNodeMask(0u);
            ringsRoot_->addChild(follower.transform.get());
            following_.push_back(follower);
        } else if (isMovingKind(o.kind)) {
            // A level circle in the aircraft's East-North-Up frame.
            osg::ref_ptr<osg::Geometry> loop = makeLines(GL_LINE_LOOP, false, colour);
            auto* vertices = static_cast<osg::Vec3Array*>(loop->getVertexArray());
            for (int i = 0; i < 72; ++i) {
                double a = 2.0 * kPi * i / 72.0;
                vertices->push_back(osg::Vec3(*o.range_m * std::sin(a), *o.range_m * std::cos(a), 0.0f));
            }
            static_cast<osg::DrawArrays*>(loop->getPrimitiveSet(0))->setCount(vertices->size());
            osg::ref_ptr<osg::Geode> geode = new osg::Geode();
            geode->addDrawable(loop.get());
            lineState(geode->getOrCreateStateSet());
            osgEarth::Registry::shaderGenerator().run(geode.get());
            Follower follower{o.id, new osg::MatrixTransform()};
            follower.transform->addChild(geode.get());
            follower.transform->setNodeMask(0u);
            ringsRoot_->addChild(follower.transform.get());
            following_.push_back(follower);
        } else {
            // Draped on the terrain by osgEarth (it follows every hill).
            osgEarth::Style style;
            osgEarth::LineSymbol* line = style.getOrCreate<osgEarth::LineSymbol>();
            line->stroke().mutable_value().color() = osgEarth::Color(colour);
            line->stroke().mutable_value().width() = osgEarth::Distance(2.0, osgEarth::Units::PIXELS);
            osgEarth::AltitudeSymbol* altitude = style.getOrCreate<osgEarth::AltitudeSymbol>();
            altitude->clamping() = osgEarth::AltitudeSymbol::CLAMP_TO_TERRAIN;
            altitude->technique() = osgEarth::AltitudeSymbol::TECHNIQUE_DRAPE;
            osg::ref_ptr<osgEarth::CircleNode> circle = new osgEarth::CircleNode();
            circle->setMapNode(mapNode_);
            circle->setStyle(style);
            circle->setRadius(osgEarth::Distance(*o.range_m, osgEarth::Units::METERS));
            circle->setNumSegments(72);
            circle->setPosition(osgEarth::GeoPoint(geoSrs_, *o.lon, *o.lat, 0.0, osgEarth::ALTMODE_RELATIVE));
            ringsRoot_->addChild(circle.get());
            draped_.push_back(circle);
        }
    }
}

void Overlays::rebuildRoutes(const SceneMsg& scene) {
    std::string key;
    char part[96];
    for (const Route& route : scene.routes) {
        key += "|" + route.owner_id + " " + route.colour + " " + std::to_string(route.width);
        for (const RoutePoint& p : route.points) {
            std::snprintf(part, sizeof part, " %.6f %.6f %.0f", p.lat, p.lon, p.alt_m);
            key += part;
        }
    }
    if (key == routesKey_) return;
    routesKey_ = key;
    routesRoot_->removeChildren(0, routesRoot_->getNumChildren());
    for (const Route& route : scene.routes) {
        if (route.points.empty()) continue;
        const ObjectNode* owner = objects_.find(route.owner_id);
        // The route's own colour, else its owner's (own or kind) colour.
        osg::Vec4 colour = colourOr(route.colour, owner ? objectColour(owner->info) : osg::Vec4(1, 1, 1, 1));
        osg::Vec3d anchor = worldOf(geoSrs_, route.points[0].lat, route.points[0].lon, route.points[0].alt_m);
        osg::ref_ptr<osg::Geometry> lines = makeLines(GL_LINE_STRIP, false, colour);
        auto* vertices = static_cast<osg::Vec3Array*>(lines->getVertexArray());
        for (const RoutePoint& p : route.points) vertices->push_back(worldOf(geoSrs_, p.lat, p.lon, p.alt_m) - anchor);
        static_cast<osg::DrawArrays*>(lines->getPrimitiveSet(0))->setCount(vertices->size());
        // The same vertices again as 6 px waypoint dots.
        lines->addPrimitiveSet(new osg::DrawArrays(GL_POINTS, 0, vertices->size()));
        osg::ref_ptr<osg::Geode> geode = new osg::Geode();
        geode->addDrawable(lines.get());
        lineState(geode->getOrCreateStateSet());
        if (route.width > 0.0) geode->getStateSet()->setAttributeAndModes(new osg::LineWidth(route.width));
        geode->getOrCreateStateSet()->setAttributeAndModes(new osg::Point(6.0f));
        osgEarth::Registry::shaderGenerator().run(geode.get());
        osg::ref_ptr<osg::MatrixTransform> transform = new osg::MatrixTransform(osg::Matrixd::translate(anchor));
        transform->addChild(geode.get());
        routesRoot_->addChild(transform.get());
    }
}

void Overlays::rebuildContours(const SceneMsg& scene) {
    // The key holds everything the contours depend on; equal key, same contours. The Labels layer is in it:
    // its button hides the distance labels too.
    std::string key = (scene.layers.labels ? "L" : "-") + fontsKey(scene.fonts);
    char part[160];
    for (const SceneObject& o : scene.objects) {
        if (!o.visible || o.contours_m.empty()) continue;
        std::snprintf(part, sizeof part, "|%s %s %s %.6f %.6f %d%d", o.id.c_str(), o.kind.c_str(), o.colour.c_str(),
                      o.lat.value_or(0.0), o.lon.value_or(0.0), o.contour_labels ? 1 : 0, o.contour_ticks ? 1 : 0);
        key += part + (" " + o.label_font);
        for (double r : o.contours_m) key += " " + std::to_string(static_cast<long long>(r));
    }
    if (key == contoursKey_) return;
    contoursKey_ = key;
    contoursRoot_->removeChildren(0, contoursRoot_->getNumChildren());
    contourFollowers_.clear();
    contourCount_ = contourLabels_ = 0;
    const double ticks[4][2] = {{1, 0}, {0, 1}, {-1, 0}, {0, -1}};  // N, E, S, W as (north, east)
    for (const SceneObject& o : scene.objects) {
        if (!o.visible || o.contours_m.empty()) continue;
        bool moving = isMovingKind(o.kind);
        if (!moving && !(o.lat && o.lon)) continue;  // nowhere to drape
        osg::Vec4 colour = objectColour(o);
        size_t count = std::min(o.contours_m.size(), kMaxContours);
        if (moving) {
            // Level rings and ticks as line segments in the aircraft's East-North-Up frame (x east, y north).
            // ponytail: no distance labels on a moving object's contours (each would need moving every
            // frame); add LabelNodes positioned in update() if they are wanted.
            osg::ref_ptr<osg::Geometry> lines = makeLines(GL_LINES, false, colour);
            auto* vertices = static_cast<osg::Vec3Array*>(lines->getVertexArray());
            for (size_t k = 0; k < count; ++k) {
                double r = o.contours_m[k];
                for (int i = 0; i < 72; ++i) {
                    double a = 2.0 * kPi * i / 72.0, b = 2.0 * kPi * (i + 1) / 72.0;
                    vertices->push_back(osg::Vec3(r * std::sin(a), r * std::cos(a), 0.0f));
                    vertices->push_back(osg::Vec3(r * std::sin(b), r * std::cos(b), 0.0f));
                }
                for (const auto& t : ticks) {
                    if (!o.contour_ticks) break;
                    vertices->push_back(osg::Vec3(t[1] * r * 0.96, t[0] * r * 0.96, 0.0f));
                    vertices->push_back(osg::Vec3(t[1] * r * 1.04, t[0] * r * 1.04, 0.0f));
                }
            }
            static_cast<osg::DrawArrays*>(lines->getPrimitiveSet(0))->setCount(vertices->size());
            osg::ref_ptr<osg::Geode> geode = new osg::Geode();
            geode->addDrawable(lines.get());
            lineState(geode->getOrCreateStateSet());
            osgEarth::Registry::shaderGenerator().run(geode.get());
            Follower follower{o.id, new osg::MatrixTransform()};
            follower.transform->addChild(geode.get());
            follower.transform->setNodeMask(0u);  // until update() finds the aircraft
            contoursRoot_->addChild(follower.transform.get());
            contourFollowers_.push_back(follower);
        } else {
            // Rings (73-point polylines) and ticks (2-point lines) in one node draped on the terrain.
            std::vector<std::vector<LatLon>> lines;
            for (size_t k = 0; k < count; ++k) {
                double r = o.contours_m[k];
                std::vector<LatLon> ring;
                for (int i = 0; i <= 72; ++i) {
                    double a = 2.0 * kPi * i / 72.0;
                    ring.push_back(offsetLatLon(*o.lat, *o.lon, r * std::cos(a), r * std::sin(a)));
                }
                lines.push_back(std::move(ring));
                for (const auto& t : ticks) {
                    if (!o.contour_ticks) break;
                    lines.push_back({offsetLatLon(*o.lat, *o.lon, t[0] * r * 0.96, t[1] * r * 0.96),
                                     offsetLatLon(*o.lat, *o.lon, t[0] * r * 1.04, t[1] * r * 1.04)});
                }
                if (o.contour_labels && scene.layers.labels) {
                    LatLon top = offsetLatLon(*o.lat, *o.lon, r, 0.0);
                    osg::ref_ptr<osgEarth::LabelNode> label =
                        new osgEarth::LabelNode(distanceText(r), contourLabelStyle(colour, fonts_, o.label_font));
                    label->setMapNode(mapNode_);
                    label->setPosition(osgEarth::GeoPoint(geoSrs_, top[1], top[0], 0.0, osgEarth::ALTMODE_RELATIVE));
                    contoursRoot_->addChild(label.get());
                    ++contourLabels_;
                }
            }
            contoursRoot_->addChild(drapedLines(mapNode_, lines, colour, 2.0f).get());
        }
        contourCount_ += count;
    }
}

void Overlays::updateAccess() {
    auto* vertices = static_cast<osg::Vec3Array*>(accessLines_->getVertexArray());
    auto* colours = static_cast<osg::Vec4Array*>(accessLines_->getColorArray());
    vertices->clear();
    colours->clear();
    bool haveAnchor = false;
    osg::Vec3d anchor;
    size_t labelsUsed = 0;
    ridgeMarkers_ = 0;
    for (const Access& a : access_) {
        osg::Matrixd from, to;
        if (!objects_.frame(a.emitter_id, from) || !objects_.frame(a.target_id, to)) continue;
        osg::Vec3d p0 = from.getTrans(), p1 = to.getTrans();
        if (!haveAnchor) {
            anchor = p0;
            haveAnchor = true;
            accessAnchor_->setMatrix(osg::Matrixd::translate(anchor));
        }
        vertices->push_back(p0 - anchor);
        vertices->push_back(p1 - anchor);
        // E1's green/red, or with access_reasons on the reason's colour.
        osg::Vec4 colour = accessReasonsOn_ ? reasonColour(a.reason)
                           : a.detected     ? osg::Vec4(0.2f, 0.9f, 0.3f, 1.0f)
                                            : osg::Vec4(0.95f, 0.25f, 0.2f, 1.0f);
        colours->push_back(colour);
        colours->push_back(colour);
        // With access_reasons on, a pooled red cross at the ridge point that blocked a terrain-masked
        // line. The cross is "×" (U+00D7): the labels' font (Arial) has no "✕" (U+2715) glyph and would
        // draw an empty box.
        if (accessReasonsOn_ && a.ridge && a.reason == "terrain") {
            if (ridgeMarkers_ == ridgeLabels_.size()) {
                osg::ref_ptr<osgEarth::LabelNode> label = new osgEarth::LabelNode("\u00d7", ridgeLabelStyle());
                label->setDynamic(true);  // its position changes after creation
                label->setMapNode(mapNode_);
                accessRoot_->addChild(label.get());
                ridgeLabels_.push_back(label);
            }
            const auto& ridge = *a.ridge;  // lat, lon, alt_m
            ridgeLabels_[ridgeMarkers_]->setPosition(
                osgEarth::GeoPoint(geoSrs_, ridge[1], ridge[0], ridge[2], osgEarth::ALTMODE_ABSOLUTE));
            ridgeLabels_[ridgeMarkers_]->setNodeMask(~0u);
            ++ridgeMarkers_;
        }
        if (!a.pd) continue;
        // A pooled label at the line's midpoint; text set only when it changes.
        if (labelsUsed == accessLabels_.size()) {
            osg::ref_ptr<osgEarth::LabelNode> label = new osgEarth::LabelNode("", accessLabelStyle(fonts_));
            label->setDynamic(true);  // its text and position change after creation
            label->setMapNode(mapNode_);
            accessRoot_->addChild(label.get());
            accessLabels_.push_back(label);
            accessLabelText_.push_back("");
        }
        // With access_reasons on, a missed line says why: "Pd 0.20 · terrain" (UTF-8 middle dot).
        char text[48];
        if (a.detected || !accessReasonsOn_) {
            std::snprintf(text, sizeof text, "Pd %.2f", *a.pd);
        } else {
            std::snprintf(text, sizeof text, "Pd %.2f \u00b7 %s", *a.pd, a.reason.c_str());
        }
        if (accessLabelText_[labelsUsed] != text) {
            accessLabels_[labelsUsed]->setText(text);
            accessLabelText_[labelsUsed] = text;
        }
        osgEarth::GeoPoint middle;
        middle.fromWorld(mapNode_->getMapSRS(), (p0 + p1) * 0.5);
        accessLabels_[labelsUsed]->setPosition(middle);
        accessLabels_[labelsUsed]->setNodeMask(~0u);
        ++labelsUsed;
    }
    for (size_t i = labelsUsed; i < accessLabels_.size(); ++i) accessLabels_[i]->setNodeMask(0u);
    for (size_t i = ridgeMarkers_; i < ridgeLabels_.size(); ++i) ridgeLabels_[i]->setNodeMask(0u);
    static_cast<osg::DrawArrays*>(accessLines_->getPrimitiveSet(0))->setCount(vertices->size());
    vertices->dirty();
    colours->dirty();
    accessLines_->dirtyBound();
}

Overlays::Trail& Overlays::trailFor(const std::string& id, const osg::Vec4& colour) {
    auto found = trails_.find(id);
    if (found != trails_.end()) return found->second;
    Trail trail;
    trail.anchor = new osg::MatrixTransform();
    trail.geometry = makeLines(GL_LINE_STRIP, false, osg::Vec4(colour.r(), colour.g(), colour.b(), 0.9f));
    trail.vertices = static_cast<osg::Vec3Array*>(trail.geometry->getVertexArray());
    trail.draw = static_cast<osg::DrawArrays*>(trail.geometry->getPrimitiveSet(0));
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(trail.geometry.get());
    lineState(geode->getOrCreateStateSet());
    geode->getOrCreateStateSet()->setMode(GL_BLEND, osg::StateAttribute::ON);
    osgEarth::Registry::shaderGenerator().run(geode.get());
    trail.anchor->addChild(geode.get());
    trailsRoot_->addChild(trail.anchor.get());
    return trails_.emplace(id, trail).first->second;
}

void Overlays::updateTrails(double draw_t) {
    for (const auto& entry : objects_.all()) {
        const ObjectNode& node = entry.second;
        if (!isMovingKind(node.info.kind) || !node.placed) continue;
        osg::Vec4 colour = objectColour(node.info);
        Trail& trail = trailFor(entry.first, colour);
        // A colour change recolours the trail; a hidden object's trail is hidden but keeps growing.
        auto* colours = static_cast<osg::Vec4Array*>(trail.geometry->getColorArray());
        osg::Vec4 wanted(colour.r(), colour.g(), colour.b(), 0.9f);
        if ((*colours)[0] != wanted) {
            (*colours)[0] = wanted;
            colours->dirty();
        }
        trail.anchor->setNodeMask(node.info.visible ? ~0u : 0u);
        osg::Vec3d world = node.place->getMatrix().getTrans();
        if (trail.times.empty() && trail.vertices->empty()) {
            trail.anchorWorld = world;
            trail.anchor->setMatrix(osg::Matrixd::translate(world));
        } else if ((world - trail.last).length() < kTrailStepM && draw_t - trail.lastTime < kTrailStepS) {
            continue;
        }
        trail.vertices->push_back(world - trail.anchorWorld);
        trail.times.push_back(draw_t);
        trail.last = world;
        trail.lastTime = draw_t;
        // Points older than trail_seconds stop being drawn.
        while (!trail.times.empty() && trail.times.front() < draw_t - trailSeconds_) {
            trail.times.pop_front();
            ++trail.first;
        }
        // Now and then, really drop the skipped points.
        if (trail.first > 500) {
            trail.vertices->erase(trail.vertices->begin(), trail.vertices->begin() + trail.first);
            trail.first = 0;
        }
        trail.draw->setFirst(trail.first);
        trail.draw->setCount(trail.vertices->size() - trail.first);
        trail.vertices->dirty();
        trail.geometry->dirtyBound();
    }
}

size_t Overlays::routeVertexCount() const {
    size_t total = 0;
    for (unsigned i = 0; i < routesRoot_->getNumChildren(); ++i) {
        auto* geode = routesRoot_->getChild(i)->asGroup()->getChild(0)->asGeode();
        for (unsigned d = 0; d < geode->getNumDrawables(); ++d) {
            auto* geometry = geode->getDrawable(d)->asGeometry();
            if (geometry && geometry->getVertexArray()) total += geometry->getVertexArray()->getNumElements();
        }
    }
    return total;
}

std::vector<std::string> Overlays::shownAccessLabels() const {
    std::vector<std::string> shown;
    for (size_t i = 0; i < accessLabels_.size(); ++i) {
        if (accessLabels_[i]->getNodeMask()) shown.push_back(accessLabelText_[i]);
    }
    return shown;
}

bool Overlays::ridgeMarkerPosition(size_t i, osgEarth::GeoPoint& out) const {
    if (i >= ridgeMarkers_) return false;
    out = ridgeLabels_[i]->getPosition();
    return true;
}

size_t Overlays::trailPoints(const std::string& id) const {
    auto found = trails_.find(id);
    return found == trails_.end() ? 0 : found->second.times.size();
}

void Overlays::update(double draw_t) {
    for (BeamDraw& beam : beams_) {
        osg::Matrixd frame;
        if (objects_.frame(beam.owner, frame)) {
            beam.transform->setMatrix(beam.rotation * frame);
            beam.transform->setNodeMask(~0u);
        } else {
            beam.transform->setNodeMask(0u);
        }
    }
    for (Follower& follower : contourFollowers_) {
        osg::Matrixd frame;
        if (objects_.frame(follower.owner, frame)) {
            follower.transform->setMatrix(frame);
            follower.transform->setNodeMask(~0u);
        } else {
            follower.transform->setNodeMask(0u);
        }
    }
    for (Follower& follower : following_) {
        osg::Matrixd frame;
        if (objects_.frame(follower.owner, frame)) {
            follower.transform->setMatrix(frame);
            follower.transform->setNodeMask(~0u);
        } else {
            follower.transform->setNodeMask(0u);
        }
    }
    updateAccess();
    updateTrails(draw_t);
}

}  // namespace fc3d
