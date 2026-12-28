// See objects.h.
#include "objects.h"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cmath>

#include <osg/BlendFunc>
#include <osg/Depth>
#include <osg/Geode>
#include <osg/Geometry>
#include <osg/ShapeDrawable>
#include <osg/ValueObject>
#include <osgDB/ReadFile>
#include <osgEarth/Registry>
#include <osgEarth/ShaderGenerator>
#include <osgUtil/IntersectionVisitor>
#include <osgUtil/LineSegmentIntersector>
#include <spdlog/spdlog.h>

namespace fc3d {

// OSG's matrices are the transpose of ours (row vectors), so copy m[col][row].
osg::Matrixd toOsg(const Mat3& m) {
    return osg::Matrixd(m.m[0][0], m.m[1][0], m.m[2][0], 0.0,
                        m.m[0][1], m.m[1][1], m.m[2][1], 0.0,
                        m.m[0][2], m.m[1][2], m.m[2][2], 0.0,
                        0.0, 0.0, 0.0, 1.0);
}

// Fixed colour per kind; anything else is a ship.
osg::Vec4 kindColour(const std::string& kind) {
    if (kind == "sut") return {1.0f, 0.9f, 0.2f, 1.0f};
    if (kind == "facility") return {0.9f, 0.25f, 0.25f, 1.0f};
    if (kind == "aircraft") return {1.0f, 0.55f, 0.1f, 1.0f};
    if (kind == "marine") return {0.2f, 0.8f, 0.9f, 1.0f};
    return {0.25f, 0.45f, 1.0f, 1.0f};  // ship
}

osg::Vec4 colourOr(const std::string& hex, const osg::Vec4& fallback) {
    if (hex.size() != 7) return fallback;
    auto channel = [&](int at) { return std::stoi(hex.substr(at, 2), nullptr, 16) / 255.0f; };
    return {channel(1), channel(3), channel(5), 1.0f};
}

osg::Vec4 objectColour(const SceneObject& info) { return colourOr(info.colour, kindColour(info.kind)); }

const std::string& labelText(const SceneObject& info) { return info.label ? *info.label : info.name; }

// Moving kinds take their position from state messages.
bool isMovingKind(const std::string& kind) { return kind == "sut" || kind == "aircraft"; }

void applyLabelFont(osgEarth::TextSymbol& text, const LabelFonts& fonts, const std::string& size) {
    const FontSpec& font = fontOf(fonts, size);
    text.size() = static_cast<float>(font.size_px);
    if (!font.file.empty()) text.font() = font.file;
    if (fonts.outline == "none") {
        text.halo().unset();
        return;
    }
    text.halo().mutable_value().color() = osgEarth::Color(colourOr(fonts.outline_colour, osg::Vec4(0, 0, 0, 1)));
    text.haloOffset() = fonts.outline == "thick" ? 0.14f : 0.07f;
}

namespace {

// The name label's look: the scene's font for the object's label size
// (Medium, 14 px, by default) with the scene's outline (a thin black halo
// by default), centred 24 px above the object's position, never hidden by
// decluttering. White, or the object's own colour when it has one.
osgEarth::Style labelStyle(const SceneObject& info, const LabelFonts& fonts) {
    osgEarth::Style style;
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->fill().mutable_value().color() =
        info.colour.empty() ? osgEarth::Color::White : osgEarth::Color(objectColour(info));
    applyLabelFont(*text, fonts, info.label_font);
    text->alignment() = osgEarth::TextSymbol::ALIGN_CENTER_BOTTOM;
    text->pixelOffset() = osg::Vec2s(0, 24);
    text->declutter() = false;
    return style;
}

// A sphere of 8 m radius in the given colour, drawn when a model is
// missing. The scaler keeps it visible from any distance.
osg::ref_ptr<osg::Node> makeMarker(const osg::Vec4& colour) {
    osg::ref_ptr<osg::ShapeDrawable> sphere = new osg::ShapeDrawable(new osg::Sphere(osg::Vec3(), 8.0f));
    sphere->setColor(colour);
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(sphere.get());
    osgEarth::Registry::shaderGenerator().run(geode.get());
    return geode;
}

// The rotate handle: a flat translucent white ring from inner to outer
// metres (48 segments, one triangle strip) in the East-North plane,
// tagged "fc3d_rotate" = id so picking can tell it from the object.
osg::ref_ptr<osg::Geode> makeHandle(const std::string& id, double inner, double outer) {
    const int segments = 48;
    osg::ref_ptr<osg::Vec3Array> vertices = new osg::Vec3Array();
    for (int i = 0; i <= segments; ++i) {
        double a = 2.0 * kPi * i / segments;
        vertices->push_back(osg::Vec3(inner * std::cos(a), inner * std::sin(a), 0.0f));
        vertices->push_back(osg::Vec3(outer * std::cos(a), outer * std::sin(a), 0.0f));
    }
    osg::ref_ptr<osg::Vec4Array> colours = new osg::Vec4Array(1);
    (*colours)[0] = osg::Vec4(1.0f, 1.0f, 1.0f, 0.55f);
    osg::ref_ptr<osg::Geometry> ring = new osg::Geometry();
    ring->setUseVertexBufferObjects(true);
    ring->setVertexArray(vertices.get());
    ring->setColorArray(colours.get(), osg::Array::BIND_OVERALL);
    ring->addPrimitiveSet(new osg::DrawArrays(GL_TRIANGLE_STRIP, 0, vertices->size()));
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(ring.get());
    osg::StateSet* ss = geode->getOrCreateStateSet();
    ss->setMode(GL_BLEND, osg::StateAttribute::ON);
    ss->setMode(GL_CULL_FACE, osg::StateAttribute::OFF);
    ss->setAttributeAndModes(new osg::Depth(osg::Depth::LEQUAL, 0.0, 1.0, false));
    ss->setRenderingHint(osg::StateSet::TRANSPARENT_BIN);
    geode->setUserValue("fc3d_rotate", id);
    osgEarth::Registry::shaderGenerator().run(geode.get());
    return geode;
}

}  // namespace

// Turns window pixel (x, y) into a world-space line segment (near plane to
// far plane, through the inverse of view * projection * window), runs an
// OSG line-segment intersector over root with it and returns the first
// tagged node on the nearest hit's path. The segment is built by hand
// because a WINDOW-frame intersector is only converted to world space when
// the visitor meets a Camera or Transform above the geometry; started at a
// plain Group it compares window coordinates with world-space bounds and
// finds nothing.
Pick pickAt(const osg::Camera* camera, osg::Node* root, double x, double y) {
    osg::Matrixd toWindow =
        camera->getViewMatrix() * camera->getProjectionMatrix() * camera->getViewport()->computeWindowMatrix();
    osg::Matrixd fromWindow = osg::Matrixd::inverse(toWindow);
    osg::Vec3d nearPoint = osg::Vec3d(x, y, 0.0) * fromWindow;
    osg::Vec3d farPoint = osg::Vec3d(x, y, 1.0) * fromWindow;
    osg::ref_ptr<osgUtil::LineSegmentIntersector> picker =
        new osgUtil::LineSegmentIntersector(nearPoint, farPoint);
    osgUtil::IntersectionVisitor visitor(picker.get());
    root->accept(visitor);
    // Intersections are sorted nearest first. Walk each hit's path from the
    // leaf up to the first tagged node.
    for (const auto& hit : picker->getIntersections()) {
        for (auto it = hit.nodePath.rbegin(); it != hit.nodePath.rend(); ++it) {
            std::string id;
            if ((*it)->getUserValue("fc3d_rotate", id)) return {id, true};
            if ((*it)->getUserValue("fc3d_id", id)) return {id, false};
        }
    }
    return {};
}

// Multiplies world by view * projection * window matrices.
bool projectToWindow(const osg::Camera* camera, const osg::Vec3d& world, double& x, double& y) {
    osg::Vec3d eyeSpace = world * camera->getViewMatrix();
    if (eyeSpace.z() >= 0.0) return false;  // OSG eye space looks down -z
    osg::Matrixd toWindow =
        camera->getViewMatrix() * camera->getProjectionMatrix() * camera->getViewport()->computeWindowMatrix();
    osg::Vec3d window = world * toWindow;
    x = window.x();
    y = window.y();
    return true;
}

// Creates the two groups and hangs them under the map node.
ObjectSet::ObjectSet(osgEarth::MapNode* mapNode)
    : mapNode_(mapNode), geoSrs_(mapNode->getMapSRS()->getGeographicSRS()) {
    objectsRoot_ = new osg::Group();
    objectsRoot_->setName("fc3d-objects");
    labelsRoot_ = new osg::Group();
    labelsRoot_->setName("fc3d-labels");
    mapNode_->addChild(objectsRoot_.get());
    mapNode_->addChild(labelsRoot_.get());
}

// Returns the cached model for ref->path. Not cached yet: reads it now, or with async models on starts a
// background read (one at a time per path) and gives the marker for now. A missing or unreadable file (warned once)
// gives the marker sphere in the object's colour. marker is true whenever the marker is returned.
osg::ref_ptr<osg::Node> ObjectSet::loadModel(const SceneObject& info, bool& marker) {
    const std::optional<ModelRef>& ref = info.model;
    marker = false;
    if (ref && !ref->path.empty()) {
        const std::string& path = ref->path;
        auto cached = modelCache_.find(path);
        if (cached != modelCache_.end()) return cached->second;
        if (!asyncModels_) {
            finishModel(path, osgDB::readRefNodeFile(path));
            cached = modelCache_.find(path);
            if (cached != modelCache_.end()) return cached->second;
        } else if (!pending_.count(path)) {
            // osgDB's readers are safe to run off the main thread (OSG's own database pager does); the node
            // is not in the scene until collectModels hands it out on the main thread.
            pending_[path] = std::async(std::launch::async, [path] { return osgDB::readRefNodeFile(path); });
        }
    }
    marker = true;
    return makeMarker(objectColour(info));
}

// True when path names an AC3D file (".ac", any letter case).
static bool endsWithAc(const std::string& path) {
    if (path.size() < 3) return false;
    std::string ext = path.substr(path.size() - 3);
    std::transform(ext.begin(), ext.end(), ext.begin(), [](unsigned char c) { return std::tolower(c); });
    return ext == ".ac";
}

void ObjectSet::finishModel(const std::string& path, osg::ref_ptr<osg::Node> node) {
    if (node) {
        // Turns the model's fixed-function state (textures, materials)
        // into osgEarth shaders so it draws and is lit like the terrain.
        // A few milliseconds even for the Jaguar, so it stays on the main thread.
        osgEarth::Registry::shaderGenerator().run(node.get());
        // An .ac file is Y-up: wrap it in the turn SimGear gives it on load,
        // so it stands upright in FlightGear's model frame before the XML
        // <offsets> (set on the parent in setModel) are applied.
        if (endsWithAc(path)) {
            osg::ref_ptr<osg::MatrixTransform> upright = new osg::MatrixTransform(toOsg(acToModel()));
            upright->addChild(node.get());
            node = upright;
        }
        modelCache_[path] = node;
        spdlog::info("model loaded: {}", path);
    } else if (warnedModels_.insert(path).second) {
        spdlog::warn("model missing or unreadable: {} - drawing a marker", path);
    }
}

void ObjectSet::collectModels() {
    std::set<std::string> done;
    for (auto it = pending_.begin(); it != pending_.end();) {
        if (it->second.wait_for(std::chrono::seconds(0)) != std::future_status::ready) {
            ++it;
            continue;
        }
        finishModel(it->first, it->second.get());
        if (modelCache_.count(it->first)) done.insert(it->first);  // a failed read leaves its objects as markers
        it = pending_.erase(it);
    }
    if (done.empty()) return;
    for (auto& entry : objects_) {
        ObjectNode& node = entry.second;
        if (node.markerOnly && node.info.model && done.count(node.info.model->path)) setModel(node, node.info);
    }
}

// (Re)fills the offsets node with the model and sets the XML offset matrix,
// then rebuilds the rotate handle sized to the model for editable objects.
void ObjectSet::setModel(ObjectNode& node, const SceneObject& info) {
    node.offsets->removeChildren(0, node.offsets->getNumChildren());
    bool marker = false;
    node.offsets->addChild(loadModel(info, marker).get());
    node.markerOnly = marker;
    osg::Matrixd offsets;  // identity for markers
    if (info.model && !marker) {
        const ModelRef& m = *info.model;
        offsets = toOsg(modelOffsets(m.heading_deg, m.pitch_deg, m.roll_deg)) *
                  osg::Matrixd::translate(m.x_m, m.y_m, m.z_m);
    }
    node.offsets->setMatrix(offsets);

    // The rotate handle rings the model just outside its bounding radius.
    node.handle->removeChildren(0, node.handle->getNumChildren());
    if (info.editable) {
        const osg::BoundingSphere& bound = node.offsets->getBound();
        double radius = bound.valid() ? bound.radius() : 0.0;
        node.handleInner = std::max(kHandleInner, 1.3 * radius);
        node.handleOuter = node.handleInner * kHandleWidthRatio;
        node.handle->addChild(makeHandle(info.id, node.handleInner, node.handleOuter).get());
    }
}

// Builds the whole node chain and label for one object and adds them to
// the scene. Moving objects start hidden until their first state sample.
ObjectNode ObjectSet::createNode(const SceneObject& info) {
    ObjectNode node;
    node.info = info;
    node.place = new osgEarth::GeoTransform();
    node.attitude = new osg::MatrixTransform();
    node.scaler = new osg::MatrixTransform();
    node.offsets = new osg::MatrixTransform();
    node.handle = new osg::MatrixTransform();
    node.place->addChild(node.attitude.get());
    node.attitude->addChild(node.scaler.get());
    node.scaler->addChild(node.offsets.get());
    node.attitude->setUserValue("fc3d_id", info.id);
    node.place->addChild(node.handle.get());
    node.handle->setNodeMask(handlesVisible_ ? ~0u : 0u);
    if (!isMovingKind(info.kind)) {
        // Relative altitude is measured from the terrain under the object.
        node.place->setTerrain(mapNode_->getTerrain());
    }
    setModel(node, info);

    node.label = new osgEarth::LabelNode(labelText(info), labelStyle(info, fonts_));
    // Its text and colour change after creation (a rename, group B label and colour). osgEarth refuses
    // setText/setStyle on a label that isn't dynamic (it only logs a warning), so before this a renamed
    // object kept its old name in the 3D View.
    node.label->setDynamic(true);
    node.label->setMapNode(mapNode_);

    applyMask(node);  // hidden until placed (ground objects are placed right after)
    objectsRoot_->addChild(node.place.get());
    labelsRoot_->addChild(node.label.get());
    return node;
}

// Positions a ground object from its scene entry (mast height above the
// drawn terrain) and points it along facing_deg.
void ObjectSet::placeGround(ObjectNode& node) {
    const SceneObject& info = node.info;
    if (!info.lat || !info.lon) return;  // a ground kind without a position stays unplaced
    osgEarth::GeoPoint point(geoSrs_, *info.lon, *info.lat, info.mast_height_m, osgEarth::ALTMODE_RELATIVE);
    node.place->setPosition(point);
    node.attitude->setMatrix(toOsg(bodyToEnu(info.facing_deg, 0.0, 0.0)));
    node.label->setPosition(point);
    node.pose = Pose{*info.lat, *info.lon, info.mast_height_m, info.facing_deg, 0.0, 0.0};
    node.placed = true;
    applyMask(node);
}

void ObjectSet::applyMask(ObjectNode& node) {
    bool shown = node.placed && node.info.visible;
    node.place->setNodeMask(shown ? ~0u : 0u);
    node.label->setNodeMask(shown && !labelText(node.info).empty() ? ~0u : 0u);
}

// Runs placeGround on every ground object again: setPosition re-reads the ground height under each one.
void ObjectSet::reclamp() {
    for (auto& entry : objects_) {
        if (!isMovingKind(entry.second.info.kind)) placeGround(entry.second);
    }
}

// Takes the object's place and label nodes out of the scene.
void ObjectSet::removeNode(ObjectNode& node) {
    objectsRoot_->removeChild(node.place.get());
    labelsRoot_->removeChild(node.label.get());
}

// Diffs scene.objects against what is drawn: add, rebuild on a kind
// change, reload a changed model, refresh name and ground position, and
// remove objects no longer listed.
void ObjectSet::applyScene(const SceneMsg& scene) {
    // New fonts (group D2) restyle every existing label below; new labels take them in createNode.
    std::string key = fontsKey(scene.fonts);
    bool fontsChanged = key != fontsKey_;
    fonts_ = scene.fonts;
    fontsKey_ = key;
    std::set<std::string> seen;
    for (const SceneObject& info : scene.objects) {
        seen.insert(info.id);
        auto it = objects_.find(info.id);
        if (it != objects_.end() && it->second.info.kind != info.kind) {
            removeNode(it->second);
            objects_.erase(it);
            it = objects_.end();
        }
        if (it == objects_.end()) {
            it = objects_.emplace(info.id, createNode(info)).first;
        } else if (!sameModel(it->second.info.model, info.model) ||
                   (it->second.markerOnly && it->second.info.colour != info.colour)) {
            setModel(it->second, info);  // a new model, or a marker sphere in a new colour
        }
        ObjectNode& node = it->second;
        if (fontsChanged || node.info.colour != info.colour || node.info.label_font != info.label_font) {
            node.label->setStyle(labelStyle(info, fonts_));
        }
        if (labelText(node.info) != labelText(info)) node.label->setText(labelText(info));
        node.info = info;
        applyMask(node);
        if (!isMovingKind(info.kind)) placeGround(node);
    }
    for (auto it = objects_.begin(); it != objects_.end();) {
        if (seen.count(it->first) == 0) {
            removeNode(it->second);
            it = objects_.erase(it);
        } else {
            ++it;
        }
    }
}

// Pushes each known moving pose into its smoother, timed by when FlightCore sent the state (see SenderClock).
void ObjectSet::applyState(const StateMsg& state, double now_s) {
    const double t = senderClock_.toLocal(state.t, now_s);
    for (const MovingPose& m : state.moving) {
        auto it = objects_.find(m.id);
        if (it == objects_.end() || !isMovingKind(it->second.info.kind)) continue;
        it->second.smoother.push(t, Pose{m.lat, m.lon, m.alt_m, m.heading_deg, m.pitch_deg, m.roll_deg});
    }
}

// Moves moving objects to their smoothed pose and sets every object's
// scaler from its distance to the eye and the viewport's pixel size.
void ObjectSet::update(double draw_t, const osg::Camera* camera) {
    if (!pending_.empty()) collectModels();
    // Metres one pixel covers per metre of distance from the eye.
    double fovy = 30.0, aspect = 1.0, znear = 1.0, zfar = 1.0;
    camera->getProjectionMatrixAsPerspective(fovy, aspect, znear, zfar);
    double height = camera->getViewport() ? camera->getViewport()->height() : 1080.0;
    double metresPerPixelPerMetre = 2.0 * std::tan(osg::DegreesToRadians(fovy) / 2.0) / std::max(1.0, height);
    osg::Vec3d eye = osg::Vec3d() * camera->getInverseViewMatrix();

    for (auto& entry : objects_) {
        ObjectNode& node = entry.second;
        if (isMovingKind(node.info.kind)) {
            std::optional<Pose> pose = node.smoother.at(draw_t);
            if (!pose) continue;
            node.pose = *pose;
            osgEarth::GeoPoint point(geoSrs_, pose->lon, pose->lat, pose->alt_m, osgEarth::ALTMODE_ABSOLUTE);
            node.place->setPosition(point);
            node.attitude->setMatrix(toOsg(bodyToEnu(pose->heading_deg, pose->pitch_deg, pose->roll_deg)));
            node.label->setPosition(point);
            if (!node.placed) {
                node.placed = true;
                applyMask(node);
            }
        }
        if (!node.placed) continue;
        double distance = (node.place->getMatrix().getTrans() - eye).length();
        double scale = std::clamp(kMinPixelsPerMetre * distance * metresPerPixelPerMetre, 1.0, kMaxScale);
        node.scale = scale;
        node.scaler->setMatrix(osg::Matrixd::scale(scale, scale, scale));
        // The handle lies on the ground: mast_height_m below the place.
        node.handle->setMatrix(osg::Matrixd::scale(scale, scale, scale) *
                               osg::Matrixd::translate(0.0, 0.0, -node.info.mast_height_m));
    }
}

void ObjectSet::setLabelsVisible(bool on) { labelsRoot_->setNodeMask(on ? ~0u : 0u); }

// Shows or hides every handle, and remembers it for objects created later.
void ObjectSet::setHandlesVisible(bool on) {
    handlesVisible_ = on;
    for (auto& entry : objects_) entry.second.handle->setNodeMask(on ? ~0u : 0u);
}

const ObjectNode* ObjectSet::find(const std::string& id) const {
    auto it = objects_.find(id);
    return it == objects_.end() ? nullptr : &it->second;
}

// The GeoTransform's matrix is its local-ENU -> world matrix.
bool ObjectSet::frame(const std::string& id, osg::Matrixd& out) const {
    const ObjectNode* node = find(id);
    if (!node || !node->placed) return false;
    out = node->place->getMatrix();
    return true;
}

// The bound centre of the attitude node (in place's frame), taken to world.
bool ObjectSet::worldCenter(const std::string& id, osg::Vec3d& out) const {
    const ObjectNode* node = find(id);
    if (!node || !node->placed) return false;
    // attitude's bound is in place's local frame (a Transform's bound
    // includes its own matrix).
    const osg::BoundingSphere& bound = node->attitude->getBound();
    osg::Vec3d local = bound.valid() ? osg::Vec3d(bound.center()) : osg::Vec3d();
    out = local * node->place->getMatrix();
    return true;
}

}  // namespace fc3d
