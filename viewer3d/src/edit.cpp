// See edit.h.
#include "edit.h"

#include <algorithm>
#include <cmath>
#include <cstdio>

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>  // GetCursorPos: where FlightCore's right-click menu opens

#include <osg/AutoTransform>
#include <osg/Geometry>
#include <osg/ShapeDrawable>
#include <osg/ValueObject>
#include <osgEarth/Registry>
#include <osgUtil/IntersectionVisitor>
#include <osgUtil/LineSegmentIntersector>
#include <osgViewer/View>
#include <spdlog/spdlog.h>

#include "geometry.h"
#include "messages.h"
#include "overlays.h"

namespace fc3d {

namespace {

// The ghost arrow, pointing north in the East-North plane, 0.5 m above
// the ground: a head from (0, 30) to (+-12, 6) and a shaft 8 m wide down
// to y = -24. Metres before scaling.
Mesh arrowMesh() {
    Mesh mesh;
    mesh.vertices = {{0, 30, 0.5}, {-12, 6, 0.5}, {12, 6, 0.5}, {-4, 6, 0.5}, {4, 6, 0.5}, {4, -24, 0.5}, {-4, -24, 0.5}};
    mesh.triangles = {0, 1, 2, 3, 4, 5, 3, 5, 6};
    return mesh;
}

// The ghost's heading label: 14 px yellow text with a black halo.
osgEarth::Style ghostLabelStyle() {
    osgEarth::Style style;
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->size() = 14.0f;
    text->fill().mutable_value().color() = osgEarth::Color::Yellow;
    text->halo().mutable_value().color() = osgEarth::Color::Black;
    text->alignment() = osgEarth::TextSymbol::ALIGN_CENTER_BOTTOM;
    text->pixelOffset() = osg::Vec2s(0, 30);
    text->encoding() = osgEarth::TextSymbol::ENCODING_UTF8;
    text->declutter() = false;
    return style;
}

// True when a node on path belongs to something FlightCore draws (a group
// named "fc3d-...") rather than the terrain.
bool isOverlayPath(const osg::NodePath& path) {
    for (const osg::Node* node : path) {
        if (node->getName().rfind("fc3d-", 0) == 0) return true;
    }
    return false;
}

// The world-space ray through window pixel (x, y): its start on the near
// plane and its unit direction.
void rayThrough(const osg::Camera* camera, double x, double y, osg::Vec3d& start, osg::Vec3d& dir) {
    osg::Matrixd toWindow =
        camera->getViewMatrix() * camera->getProjectionMatrix() * camera->getViewport()->computeWindowMatrix();
    osg::Matrixd fromWindow = osg::Matrixd::inverse(toWindow);
    start = osg::Vec3d(x, y, 0.0) * fromWindow;
    dir = osg::Vec3d(x, y, 1.0) * fromWindow - start;
    dir.normalize();
}

// A height in metres as the label shows it in unit ("ft" or "m"), whole units.
std::string heightText(double metres, const std::string& unit, const char* prefix) {
    char text[48];
    double value = unit == "ft" ? metres / 0.3048 : metres;
    std::snprintf(text, sizeof text, "%s%.0f %s", prefix, value, unit.c_str());
    return text;
}

// A route handle dot: a sphere kRouteHandlePx pixels in radius whatever the
// distance (an AutoTransform scaled to the screen makes one unit one pixel).
osg::ref_ptr<osg::Node> handleDot(const osg::Vec3d& world, const osg::Vec4& colour) {
    osg::ref_ptr<osg::ShapeDrawable> sphere =
        new osg::ShapeDrawable(new osg::Sphere(osg::Vec3(), static_cast<float>(kRouteHandlePx)));
    sphere->setColor(colour);
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(sphere.get());
    osg::ref_ptr<osg::AutoTransform> dot = new osg::AutoTransform();
    dot->setPosition(world);
    dot->setAutoScaleToScreen(true);
    dot->addChild(geode.get());
    return dot;
}

// A thin line from world down to ground, kept in a transform at world so
// its vertices stay small (float precision).
osg::ref_ptr<osg::Node> dropLine(const osg::Vec3d& world, const osg::Vec3d& ground, const osg::Vec4& colour) {
    osg::ref_ptr<osg::Geometry> line = new osg::Geometry();
    osg::ref_ptr<osg::Vec3Array> vertices = new osg::Vec3Array();
    vertices->push_back(osg::Vec3());
    vertices->push_back(ground - world);
    line->setVertexArray(vertices.get());
    osg::ref_ptr<osg::Vec4Array> colours = new osg::Vec4Array();
    colours->push_back(osg::Vec4(colour.r(), colour.g(), colour.b(), 0.6f));
    line->setColorArray(colours.get(), osg::Array::BIND_OVERALL);
    line->addPrimitiveSet(new osg::DrawArrays(GL_LINES, 0, 2));
    osg::ref_ptr<osg::Geode> geode = new osg::Geode();
    geode->addDrawable(line.get());
    osg::ref_ptr<osg::MatrixTransform> transform = new osg::MatrixTransform(osg::Matrixd::translate(world));
    transform->addChild(geode.get());
    return transform;
}

}  // namespace

bool heightOnUprightPlane(const osg::Vec3d& eye, const osg::Vec3d& dir, const osg::Vec3d& origin,
                          const osg::Vec3d& up, double& height) {
    // The plane's normal is the horizontal part of the direction from the
    // point to the eye: the plane then stands upright and faces the camera.
    osg::Vec3d toEye = eye - origin;
    osg::Vec3d normal = toEye - up * (toEye * up);
    if (normal.length() < 1e-3 * toEye.length()) return false;  // looking straight down
    normal.normalize();
    double facing = dir * normal;
    if (std::abs(facing) < 1e-9) return false;  // the ray runs along the plane
    double t = ((origin - eye) * normal) / facing;
    if (t <= 0.0) return false;  // the plane is behind the camera
    height = (eye + dir * t - origin) * up;
    return true;
}

RouteHandles::RouteHandles(osgEarth::MapNode* mapNode) : mapNode_(mapNode) {
    root_ = new osg::Group();
    root_->setName("fc3d-route-handles");  // "fc3d-": terrainAt looks through it
    root_->setNodeMask(0u);
    root_->getOrCreateStateSet()->setMode(GL_LIGHTING, osg::StateAttribute::OFF);
    mapNode_->addChild(root_.get());
}

size_t RouteHandles::count() const {
    size_t n = 0;
    for (const Route& r : handles_) n += r.points.size();
    return n;
}

void RouteHandles::apply(const SceneMsg& scene, const ObjectSet& objects) {
    visible_ = scene.layers.edit && scene.layers.routes;
    root_->setNodeMask(visible_ ? ~0u : 0u);
    // Equal key, same dots: the points and each owner's colour.
    std::string key;
    char part[96];
    for (const Route& route : scene.handles) {
        const ObjectNode* owner = objects.find(route.owner_id);
        key += "|" + route.owner_id + " " + (owner ? owner->info.colour + owner->info.kind : std::string());
        for (const RoutePoint& p : route.points) {
            std::snprintf(part, sizeof part, " %.6f %.6f %.1f", p.lat, p.lon, p.alt_m);
            key += part;
        }
    }
    if (key == key_) return;
    key_ = key;
    handles_ = scene.handles;
    world_.clear();
    root_->removeChildren(0, root_->getNumChildren());
    const osgEarth::SpatialReference* geo = mapNode_->getMapSRS()->getGeographicSRS();
    for (const Route& route : handles_) {
        const ObjectNode* owner = objects.find(route.owner_id);
        osg::Vec4 colour = owner ? objectColour(owner->info) : osg::Vec4(1, 1, 1, 1);
        std::vector<osg::Vec3d> worlds;
        for (const RoutePoint& p : route.points) {
            osg::Vec3d world, ground;
            osgEarth::GeoPoint(geo, p.lon, p.lat, p.alt_m, osgEarth::ALTMODE_ABSOLUTE).toWorld(world);
            // The ground under it, on the terrain drawn now (sea level where none is loaded yet).
            osgEarth::GeoPoint below(geo, p.lon, p.lat, 0.0, osgEarth::ALTMODE_RELATIVE);
            below.makeAbsolute(mapNode_->getTerrain());
            below.toWorld(ground);
            root_->addChild(handleDot(world, colour).get());
            root_->addChild(dropLine(world, ground, colour).get());
            worlds.push_back(world);
        }
        world_.push_back(std::move(worlds));
    }
    osgEarth::Registry::shaderGenerator().run(root_.get());
}

std::optional<RouteRef> RouteHandles::handleAt(const osg::Camera* camera, double x, double y) const {
    if (!visible_) return std::nullopt;
    std::optional<RouteRef> best;
    double bestDistance = kRoutePickPx;
    for (size_t r = 0; r < world_.size(); ++r) {
        for (size_t i = 0; i < world_[r].size(); ++i) {
            double px, py;
            if (!projectToWindow(camera, world_[r][i], px, py)) continue;
            double distance = std::hypot(px - x, py - y);
            if (distance <= bestDistance) {
                bestDistance = distance;
                best = RouteRef{handles_[r].owner_id, static_cast<int>(i)};
            }
        }
    }
    return best;
}

std::optional<LegRef> RouteHandles::legAt(const osg::Camera* camera, double x, double y) const {
    if (!visible_) return std::nullopt;
    std::optional<LegRef> best;
    double bestDistance = kRoutePickPx;
    for (size_t r = 0; r < world_.size(); ++r) {
        for (size_t i = 0; i + 1 < world_[r].size(); ++i) {
            double ax, ay, bx, by;
            if (!projectToWindow(camera, world_[r][i], ax, ay) || !projectToWindow(camera, world_[r][i + 1], bx, by)) {
                continue;
            }
            // The nearest point of the leg on screen: t along it, 0 at handle i.
            double dx = bx - ax, dy = by - ay, length2 = dx * dx + dy * dy;
            double t = length2 > 0.0 ? std::clamp(((x - ax) * dx + (y - ay) * dy) / length2, 0.0, 1.0) : 0.0;
            double distance = std::hypot(ax + t * dx - x, ay + t * dy - y);
            if (distance <= bestDistance) {
                bestDistance = distance;
                const RoutePoint& a = handles_[r].points[i];
                const RoutePoint& b = handles_[r].points[i + 1];
                best = LegRef{handles_[r].owner_id, static_cast<int>(i), a.lat + t * (b.lat - a.lat),
                              a.lon + t * (b.lon - a.lon)};
            }
        }
    }
    return best;
}

bool RouteHandles::point(const RouteRef& ref, RoutePoint& point, osg::Vec3d& world) const {
    for (size_t r = 0; r < handles_.size(); ++r) {
        if (handles_[r].owner_id != ref.owner || ref.index < 0 ||
            ref.index >= static_cast<int>(handles_[r].points.size())) {
            continue;
        }
        point = handles_[r].points[ref.index];
        world = world_[r][ref.index];
        return true;
    }
    return false;
}

void windowPixel(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera, double& x, double& y) {
    const osg::Viewport* vp = camera->getViewport();
    x = vp->x() + (ea.getXnormalized() + 1.0) * 0.5 * vp->width();
    y = vp->y() + (ea.getYnormalized() + 1.0) * 0.5 * vp->height();
}

bool terrainAt(const osg::Camera* camera, osgEarth::MapNode* mapNode, double x, double y, osg::Vec3d& world) {
    // A world-space ray through the pixel: the inverse of view * projection
    // * window maps the pixel at depth 0 and depth 1 back to the near and
    // far points. (A WINDOW-frame intersector started at a plain Group finds
    // nothing, so the ray is built here as pickAt does.)
    osg::Matrixd toWindow =
        camera->getViewMatrix() * camera->getProjectionMatrix() * camera->getViewport()->computeWindowMatrix();
    osg::Matrixd fromWindow = osg::Matrixd::inverse(toWindow);
    osg::Vec3d nearPoint = osg::Vec3d(x, y, 0.0) * fromWindow;
    osg::Vec3d farPoint = osg::Vec3d(x, y, 1.0) * fromWindow;
    osg::ref_ptr<osgUtil::LineSegmentIntersector> ray = new osgUtil::LineSegmentIntersector(nearPoint, farPoint);
    osgUtil::IntersectionVisitor visitor(ray.get());
    mapNode->accept(visitor);
    for (const auto& hit : ray->getIntersections()) {  // nearest first
        if (isOverlayPath(hit.nodePath)) continue;
        world = hit.getWorldIntersectPoint();
        return true;
    }
    return false;
}

EditHandler::EditHandler(ObjectSet& objects, osgEarth::MapNode* mapNode, std::function<void(const std::string&)> send)
    : objects_(objects), mapNode_(mapNode), send_(std::move(send)), handles_(mapNode) {
    ghostRoot_ = new osg::Group();
    ghostRoot_->setName("fc3d-ghost");
    ghostPlace_ = new osgEarth::GeoTransform();
    ghostPlace_->setTerrain(mapNode_->getTerrain());
    ghostTurn_ = new osg::MatrixTransform();
    ghostTurn_->addChild(meshGeode(arrowMesh(), osg::Vec4(1.0f, 1.0f, 1.0f, 0.5f)).get());
    ghostPlace_->addChild(ghostTurn_.get());
    ghostLabel_ = new osgEarth::LabelNode("", ghostLabelStyle());
    ghostLabel_->setDynamic(true);  // its text and position change while dragging
    ghostLabel_->setMapNode(mapNode_);
    ghostRoot_->addChild(ghostPlace_.get());
    ghostRoot_->addChild(ghostLabel_.get());
    ghostRoot_->setNodeMask(0u);
    mapNode_->addChild(ghostRoot_.get());
}

void EditHandler::applyScene(const SceneMsg& scene) {
    handles_.apply(scene, objects_);
    airUnit_ = scene.air_unit;
    groundUnit_ = scene.ground_unit;
    // A dragged route point that is no longer in the scene ends the drag.
    RoutePoint p;
    osg::Vec3d world;
    if (mode_ != Mode::None && id_.empty() && !handles_.point(handle_, p, world)) cancel("route point left the scene");
}

void EditHandler::setEnabled(bool on) {
    if (!on && mode_ != Mode::None) cancel("edit mode turned off");
    enabled_ = on;
}

void EditHandler::showGhost(double scale, const std::string& text) {
    osgEarth::GeoPoint point(mapNode_->getMapSRS()->getGeographicSRS(), targetLon_, targetLat_, 2.0,
                             osgEarth::ALTMODE_RELATIVE);
    ghostPlace_->setPosition(point);
    ghostPlace_->setNodeMask(~0u);
    ghostTurn_->setMatrix(osg::Matrixd::scale(scale, scale, scale) * toOsg(rotZ(-targetFacing_)));
    ghostLabel_->setText(text);
    ghostLabel_->setPosition(point);
    ghostRoot_->setNodeMask(~0u);
}

void EditHandler::showGhostLabel(const osg::Vec3d& world, const std::string& text) {
    osgEarth::GeoPoint point;
    point.fromWorld(mapNode_->getMapSRS()->getGeographicSRS(), world);
    ghostPlace_->setNodeMask(0u);  // no arrow: only the label
    ghostLabel_->setText(text);
    ghostLabel_->setPosition(point);
    ghostRoot_->setNodeMask(~0u);
}

// The whole-degree facing as the Rotate ghost's label shows it ("045°").
static std::string facingText(double facing_deg) {
    char text[16];
    std::snprintf(text, sizeof text, "%03d\xC2\xB0", static_cast<int>(wrap360(std::round(facing_deg))) % 360);
    return text;
}

bool EditHandler::startGesture(const osg::Camera* camera, double x, double y, bool shift) {
    // An object under the mouse wins over a route handle there (an aircraft
    // sits on its waypoint 1 at the start): its ray pick is exact, the
    // handle's is anywhere within kRoutePickPx.
    Pick pick = pickAt(camera, objects_.pickRoot(), x, y);
    const ObjectNode* node = pick.id.empty() ? nullptr : objects_.find(pick.id);
    bool aircraft = node && node->info.kind == "aircraft";
    haveTarget_ = haveHeight_ = false;
    if (node && (aircraft || node->info.editable)) {
        id_ = pick.id;
        targetLat_ = node->pose.lat;
        targetLon_ = node->pose.lon;
        targetFacing_ = aircraft ? node->pose.heading_deg : node->info.facing_deg;
        if (shift) {
            // Straight up/down from where the antenna (or the aircraft) is drawn.
            osg::Matrixd frame;
            if (!objects_.frame(id_, frame)) return false;
            heightOrigin_ = frame.getTrans();
            startAlt_ = targetAlt_ = node->pose.alt_m;
            mode_ = Mode::Height;
        } else if (aircraft) {
            osg::Vec3d world;
            pressGround_.reset();
            if (terrainAt(camera, mapNode_, x, y, world)) {
                osgEarth::GeoPoint ground;
                ground.fromWorld(mapNode_->getMapSRS(), world);
                pressGround_ = LatLon{ground.y(), ground.x()};
            }
            mode_ = Mode::Aircraft;
        } else {
            mode_ = pick.handle ? Mode::Rotate : Mode::Move;
        }
    } else if (auto ref = handles_.handleAt(camera, x, y)) {
        RoutePoint p;
        if (!handles_.point(*ref, p, heightOrigin_)) return false;
        id_.clear();
        handle_ = *ref;
        targetLat_ = p.lat;
        targetLon_ = p.lon;
        targetFacing_ = 0.0;
        startAlt_ = targetAlt_ = p.alt_m;
        mode_ = shift ? Mode::Height : Mode::Handle;
    } else {
        return false;
    }
    heightUp_ = heightOrigin_;
    heightUp_.normalize();  // the local vertical: the Earth's centre is the world origin
    return true;
}

void EditHandler::dragHeight(const osg::Camera* camera, double x, double y) {
    osg::Vec3d eye, dir;
    rayThrough(camera, x, y, eye, dir);
    double height = 0.0;
    haveHeight_ = heightOnUprightPlane(eye, dir, heightOrigin_, heightUp_, height);
    if (!haveHeight_) return;
    targetAlt_ = startAlt_ + height;
    // A ground object's height is its mast above the ground, never below it.
    bool mast = !id_.empty() && objects_.find(id_) && !isMovingKind(objects_.find(id_)->info.kind);
    if (mast) targetAlt_ = std::max(0.0, targetAlt_);
    std::string text = mast ? heightText(targetAlt_, groundUnit_, "mast ") : heightText(targetAlt_, airUnit_, "");
    showGhostLabel(heightOrigin_ + heightUp_ * (targetAlt_ - startAlt_), text);
}

void EditHandler::sendContext(const osg::Camera* camera, double x, double y) {
    POINT cursor{0, 0};
    GetCursorPos(&cursor);  // the menu opens where the mouse is on the screen
    Pick pick = pickAt(camera, objects_.pickRoot(), x, y);
    std::optional<std::string> object;
    if (!pick.id.empty()) object = pick.id;
    std::optional<RouteRef> route = handles_.handleAt(camera, x, y);
    std::optional<LegRef> leg;
    if (!route) leg = handles_.legAt(camera, x, y);
    std::optional<LatLon> ground;
    osg::Vec3d world;
    if (terrainAt(camera, mapNode_, x, y, world)) {
        osgEarth::GeoPoint point;
        point.fromWorld(mapNode_->getMapSRS(), world);
        ground = LatLon{point.y(), point.x()};
    }
    send_(makeContext(cursor.x, cursor.y, object, route, leg, ground));
}

void EditHandler::hideGhost() { ghostRoot_->setNodeMask(0u); }

void EditHandler::cancel(const char* why) {
    spdlog::info("edit of '{}' cancelled: {}", id_.empty() ? handle_.owner : id_, why);
    mode_ = Mode::None;
    haveTarget_ = false;
    swallowing_ = pressed_;  // only matters while the left button is held
    hideGhost();
}

bool EditHandler::handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter& aa) {
    using GEA = osgGA::GUIEventAdapter;
    auto* view = dynamic_cast<osgViewer::View*>(aa.asView());
    if (!view) return false;
    const osg::Camera* camera = view->getCamera();

    switch (ea.getEventType()) {
    // OSG's Win32 window reports a quick second press as DOUBLECLICK: on an
    // object it opens the Properties window; anywhere else it is a PUSH.
    case GEA::DOUBLECLICK:
    case GEA::PUSH: {
        // A press an earlier handler (the terrain tools) already used is not ours.
        if (ea.getHandled()) {
            pressed_ = rightPressed_ = false;
            return false;
        }
        // While a gesture is active (or being swallowed) only its own left
        // button counts: another button's press is swallowed and must not
        // reset the gesture's state.
        if ((mode_ != Mode::None || swallowing_) && ea.getButton() != GEA::LEFT_MOUSE_BUTTON) return true;
        double x, y;
        windowPixel(ea, camera, x, y);
        if (ea.getButton() == GEA::RIGHT_MOUSE_BUTTON) {
            // Not used: the camera still zooms with a right drag. A release
            // without a drag opens the menu (RELEASE below).
            rightPressed_ = true;
            rightMoved_ = false;
            rightX_ = ea.getX();
            rightY_ = ea.getY();
            pressed_ = false;
            return false;
        }
        if (ea.getEventType() == GEA::DOUBLECLICK && ea.getButton() == GEA::LEFT_MOUSE_BUTTON && !selectSuppressed_) {
            Pick pick = pickAt(camera, objects_.pickRoot(), x, y);
            if (!pick.id.empty()) {
                send_(makeOpenProperties(pick.id));
                pressed_ = false;  // its release is not a click
                return true;
            }
        }
        swallowing_ = false;
        pressed_ = ea.getButton() == GEA::LEFT_MOUSE_BUTTON;
        moved_ = false;
        pressX_ = ea.getX();
        pressY_ = ea.getY();
        if (!pressed_ || !enabled_) return false;
        return startGesture(camera, x, y, (ea.getModKeyMask() & GEA::MODKEY_SHIFT) != 0);
    }
    case GEA::DRAG: {
        if (pressed_ && !moved_ && std::hypot(ea.getX() - pressX_, ea.getY() - pressY_) >= kClickTolerancePx) {
            moved_ = true;
        }
        if (rightPressed_ && std::hypot(ea.getX() - rightX_, ea.getY() - rightY_) >= kClickTolerancePx) {
            rightMoved_ = true;
        }
        if (swallowing_) return true;  // a cancelled gesture's drag: keep it from the camera
        if (mode_ == Mode::None) return false;
        if (!moved_) return true;
        const ObjectNode* node = id_.empty() ? nullptr : objects_.find(id_);
        if (!id_.empty() && !node) {
            cancel("object left the scene");
            return true;
        }
        double x, y;
        windowPixel(ea, camera, x, y);
        if (mode_ == Mode::Height) {
            dragHeight(camera, x, y);
            if (!haveHeight_) hideGhost();
            return true;
        }
        osg::Vec3d world;
        haveTarget_ = terrainAt(camera, mapNode_, x, y, world);
        if (!haveTarget_) {
            hideGhost();  // over the sky: releasing here cancels
            return true;
        }
        osgEarth::GeoPoint ground;
        ground.fromWorld(mapNode_->getMapSRS(), world);
        if (mode_ == Mode::Rotate) {
            Vec3 offset = enuOffset(node->pose.lat, node->pose.lon, ground.y(), ground.x());
            targetFacing_ = bearingEnu(offset.x, offset.y);
        } else {
            targetLat_ = ground.y();
            targetLon_ = ground.x();
        }
        if (mode_ == Mode::Handle) {
            showGhostLabel(world, "\xE2\x97\x8F");  // a dot where the route point will go
        } else {
            showGhost(node->scale, mode_ == Mode::Aircraft ? node->info.name : facingText(targetFacing_));
        }
        return true;
    }
    case GEA::RELEASE: {
        if (ea.getButton() == GEA::RIGHT_MOUSE_BUTTON && rightPressed_ && mode_ == Mode::None && !swallowing_) {
            bool click = !rightMoved_;
            rightPressed_ = false;
            // While a terrain tool is live the right button is the tool's, as on the 2D Map.
            if (click && !selectSuppressed_) {
                double x, y;
                windowPixel(ea, camera, x, y);
                sendContext(camera, x, y);
            }
            return false;
        }
        bool active = mode_ != Mode::None || swallowing_;
        if (active && ea.getButton() != GEA::LEFT_MOUSE_BUTTON) return true;  // another button: ignore
        if (swallowing_) {  // the end of a cancelled gesture: send nothing
            swallowing_ = false;
            pressed_ = false;
            return true;
        }
        bool wasClick = pressed_ && !moved_ && ea.getButton() == GEA::LEFT_MOUSE_BUTTON;
        pressed_ = false;
        if (mode_ != Mode::None) {
            Mode mode = mode_;
            mode_ = Mode::None;
            hideGhost();
            if (wasClick) {
                if (!id_.empty()) send_(makeSelected(id_));  // a click on a route handle selects nothing
            } else if (mode == Mode::Height) {
                if (!haveHeight_) {
                    spdlog::info("height drag cancelled: no height under the mouse");
                } else if (id_.empty()) {
                    send_(makeRoutePointAlt(handle_.owner, handle_.index, targetAlt_));
                } else {
                    send_(makeEditAltDelta(id_, targetAlt_ - startAlt_));
                }
            } else if (!haveTarget_) {
                spdlog::info("edit of '{}' cancelled: released over the sky", id_.empty() ? handle_.owner : id_);
            } else if (mode == Mode::Handle) {
                send_(makeRoutePoint(handle_.owner, handle_.index, targetLat_, targetLon_));
            } else if (mode == Mode::Aircraft) {
                // The path moves by the mouse's motion over the ground (or, when the press was over the sky,
                // from where the aircraft is to the release point).
                const ObjectNode* node = objects_.find(id_);
                LatLon from = pressGround_ ? *pressGround_
                                           : LatLon{node ? node->pose.lat : targetLat_, node ? node->pose.lon : targetLon_};
                send_(makeEditOffset(id_, from, LatLon{targetLat_, targetLon_}));
            } else if (mode == Mode::Move) {
                send_(makeEditPosition(id_, targetLat_, targetLon_));
            } else {
                send_(makeEditFacing(id_, wrap360(std::round(targetFacing_))));
            }
            return true;
        }
        if (wasClick && !selectSuppressed_) {
            double x, y;
            windowPixel(ea, camera, x, y);
            Pick pick = pickAt(camera, objects_.pickRoot(), x, y);
            if (!pick.id.empty()) send_(makeSelected(pick.id));
        }
        return false;
    }
    case GEA::KEYDOWN:
        if (ea.getKey() == GEA::KEY_Escape && mode_ != Mode::None) {
            cancel("Esc");
            return true;  // used: the key forwarder must not also send Esc
        }
        return false;
    default:
        return false;
    }
}

}  // namespace fc3d
