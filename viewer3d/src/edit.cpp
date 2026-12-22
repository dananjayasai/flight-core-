// See edit.h.
#include "edit.h"

#include <cmath>
#include <cstdio>

#include <osg/ValueObject>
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

}  // namespace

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
    : objects_(objects), mapNode_(mapNode), send_(std::move(send)) {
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

void EditHandler::setEnabled(bool on) {
    if (!on && mode_ != Mode::None) cancel("edit mode turned off");
    enabled_ = on;
}

void EditHandler::showGhost(double scale) {
    osgEarth::GeoPoint point(mapNode_->getMapSRS()->getGeographicSRS(), targetLon_, targetLat_, 2.0,
                             osgEarth::ALTMODE_RELATIVE);
    ghostPlace_->setPosition(point);
    ghostTurn_->setMatrix(osg::Matrixd::scale(scale, scale, scale) * toOsg(rotZ(-targetFacing_)));
    char text[16];
    std::snprintf(text, sizeof text, "%03d\xC2\xB0", static_cast<int>(wrap360(std::round(targetFacing_))) % 360);
    ghostLabel_->setText(text);
    ghostLabel_->setPosition(point);
    ghostRoot_->setNodeMask(~0u);
}

void EditHandler::hideGhost() { ghostRoot_->setNodeMask(0u); }

void EditHandler::cancel(const char* why) {
    spdlog::info("edit of '{}' cancelled: {}", id_, why);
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
    // OSG's Win32 window reports a quick second press as DOUBLECLICK, so it
    // is handled exactly like PUSH.
    case GEA::DOUBLECLICK:
    case GEA::PUSH: {
        // A press an earlier handler (the terrain tools) already used is not ours.
        if (ea.getHandled()) {
            pressed_ = false;
            return false;
        }
        // While a gesture is active (or being swallowed) only its own left
        // button counts: another button's press is swallowed and must not
        // reset the gesture's state.
        if ((mode_ != Mode::None || swallowing_) && ea.getButton() != GEA::LEFT_MOUSE_BUTTON) return true;
        swallowing_ = false;
        pressed_ = ea.getButton() == GEA::LEFT_MOUSE_BUTTON;
        moved_ = false;
        pressX_ = ea.getX();
        pressY_ = ea.getY();
        if (!pressed_ || !enabled_) return false;
        double x, y;
        windowPixel(ea, camera, x, y);
        Pick pick = pickAt(camera, objects_.pickRoot(), x, y);
        const ObjectNode* node = pick.id.empty() ? nullptr : objects_.find(pick.id);
        if (!node || !node->info.editable) return false;
        id_ = pick.id;
        mode_ = pick.handle ? Mode::Rotate : Mode::Move;
        haveTarget_ = false;
        targetLat_ = node->pose.lat;
        targetLon_ = node->pose.lon;
        targetFacing_ = node->info.facing_deg;
        return true;  // the camera must not start orbiting
    }
    case GEA::DRAG: {
        if (pressed_ && !moved_ && std::hypot(ea.getX() - pressX_, ea.getY() - pressY_) >= kClickTolerancePx) {
            moved_ = true;
        }
        if (swallowing_) return true;  // a cancelled gesture's drag: keep it from the camera
        if (mode_ == Mode::None) return false;
        if (!moved_) return true;
        const ObjectNode* node = objects_.find(id_);
        if (!node) {
            cancel("object left the scene");
            return true;
        }
        double x, y;
        windowPixel(ea, camera, x, y);
        osg::Vec3d world;
        haveTarget_ = terrainAt(camera, mapNode_, x, y, world);
        if (!haveTarget_) {
            hideGhost();  // over the sky: releasing here cancels
            return true;
        }
        osgEarth::GeoPoint ground;
        ground.fromWorld(mapNode_->getMapSRS(), world);
        if (mode_ == Mode::Move) {
            targetLat_ = ground.y();
            targetLon_ = ground.x();
        } else {
            Vec3 offset = enuOffset(node->pose.lat, node->pose.lon, ground.y(), ground.x());
            targetFacing_ = bearingEnu(offset.x, offset.y);
        }
        showGhost(node->scale);
        return true;
    }
    case GEA::RELEASE: {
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
                send_(makeSelected(id_));
            } else if (!haveTarget_) {
                spdlog::info("edit of '{}' cancelled: released over the sky", id_);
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
