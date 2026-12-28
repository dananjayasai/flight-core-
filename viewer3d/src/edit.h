// Mouse and keyboard editing in the 3D view (E1 spec section 7, group E
// spec docs/superpowers/specs/2026-12-26-edit-from-3d-design.md). The
// handler runs before the camera manipulator: when it uses an event it
// marks it handled, and EarthManipulator ignores handled events, so a drag
// that moves an object never also orbits the camera.
//
// Gestures (drags need Edit mode; clicks always work):
//   left drag        a Facility/Ship/Marine moves; its ring turns it; an
//                    aircraft's whole planned path moves; a route handle moves
//   Shift+left drag  straight up/down: an antenna height, an aircraft's path
//                    altitude, or a route handle's altitude
//   left click       selects the object
//   double-click     opens the object's Properties window in FlightCore
//   right click      FlightCore's right-click menu for what is under the mouse
//   Esc              cancels a drag
#pragma once
#include <functional>
#include <optional>
#include <string>
#include <vector>

#include <osg/Camera>
#include <osg/MatrixTransform>
#include <osgEarth/GeoTransform>
#include <osgEarth/LabelNode>
#include <osgEarth/MapNode>
#include <osgGA/GUIEventHandler>

#include "objects.h"

namespace fc3d {

// A press and release closer than this many pixels is a click, not a drag.
constexpr double kClickTolerancePx = 4.0;

// The event's position as window pixels with the origin at the bottom
// left (OSG's viewport convention), from its normalised coordinates, which
// already account for the event's own input range and y direction.
void windowPixel(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera, double& x, double& y);

// The nearest point of the drawn terrain under window pixel (x, y), in
// world coordinates. Ignores everything FlightCore draws on top (every
// node under a group named "fc3d-..."). False over the sky.
bool terrainAt(const osg::Camera* camera, osgEarth::MapNode* mapNode, double x, double y, osg::Vec3d& world);

// The height above origin, along up (a unit vector), where the ray from eye along dir meets the upright
// plane through origin that faces the camera (the plane holding up and the horizontal at right angles to
// the view). This is how far up a Shift+drag has moved the mouse. False when the ray misses the plane or
// the camera looks almost straight down (no upright plane faces it).
bool heightOnUprightPlane(const osg::Vec3d& eye, const osg::Vec3d& dir, const osg::Vec3d& origin,
                          const osg::Vec3d& up, double& height);

// A right-click this close (window pixels) to a route handle or leg picks it.
constexpr double kRoutePickPx = 8.0;
// Route handles are drawn as dots of this radius in pixels.
constexpr double kRouteHandlePx = 6.0;

// Group E: the route points FlightCore lets the user drag (scene route_handles): drawn while Edit mode and
// the Routes layer are both on, as dots in the owner's colour with a thin line down to the ground. Picking
// projects every point to the window and takes the nearest within kRoutePickPx, so no ray has to hit a
// 6 px dot.
class RouteHandles {
public:
    explicit RouteHandles(osgEarth::MapNode* mapNode);
    // Redraws the dots when the handles (or an owner's colour) changed, and shows them only while Edit
    // and Routes are on.
    void apply(const SceneMsg& scene, const ObjectSet& objects);
    bool visible() const { return visible_; }
    size_t count() const;
    // The handle nearest window pixel (x, y), within kRoutePickPx; nothing while hidden.
    std::optional<RouteRef> handleAt(const osg::Camera* camera, double x, double y) const;
    // The leg (between two consecutive handles of one owner) nearest (x, y), within kRoutePickPx, with the
    // point on it under the mouse; nothing while hidden.
    std::optional<LegRef> legAt(const osg::Camera* camera, double x, double y) const;
    // A handle's point and its world position; false for a handle that isn't there.
    bool point(const RouteRef& ref, RoutePoint& point, osg::Vec3d& world) const;

private:
    osgEarth::MapNode* mapNode_;
    osg::ref_ptr<osg::Group> root_;
    std::vector<Route> handles_;
    std::vector<std::vector<osg::Vec3d>> world_;  // handles_' points as world positions
    std::string key_;
    bool visible_ = false;
};

class EditHandler : public osgGA::GUIEventHandler {
public:
    // send delivers each outgoing line (App::send). The ghost's and the
    // route handles' nodes are added under mapNode.
    EditHandler(ObjectSet& objects, osgEarth::MapNode* mapNode, std::function<void(const std::string&)> send);

    // A new scene: redraws the route handles and keeps the units a dragged
    // height is shown in.
    void applyScene(const SceneMsg& scene);
    const RouteHandles& handles() const { return handles_; }

    // Edit mode on/off (the toolbar's Edit toggle, via scene.layers.edit).
    // Turning it off cancels a drag in progress.
    void setEnabled(bool on);
    bool dragging() const { return mode_ != Mode::None; }

    // While a terrain drawing tool is live a plain click is the tool's, so it must not also select the
    // emitter under the pointer (E2 task 10; App::updateEditEnabled). Moving and turning are off then too.
    void setSelectSuppressed(bool on) { selectSuppressed_ = on; }

    bool handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter& aa) override;

private:
    // Move: a ground object over the ground. Rotate: its facing. Aircraft: an
    // aircraft's planned path over the ground. Handle: a route point over the
    // ground. Height: straight up/down (an object or a route point).
    enum class Mode { None, Move, Rotate, Aircraft, Handle, Height };

    // Starts a left-button gesture at window pixel (x, y): a route handle or
    // an object under it, Shift choosing Height. False when nothing there can
    // be dragged.
    bool startGesture(const osg::Camera* camera, double x, double y, bool shift);
    // Works out the new height from the mouse at (x, y) and shows it.
    void dragHeight(const osg::Camera* camera, double x, double y);
    // Sends FlightCore what is under a right-click at window pixel (x, y).
    void sendContext(const osg::Camera* camera, double x, double y);
    // Points the ghost arrow at targetFacing_, at targetLat_/Lon_, sized
    // like the object being edited, labelled with text.
    void showGhost(double scale, const std::string& text);
    // Shows only the ghost's label, with text, at a world position.
    void showGhostLabel(const osg::Vec3d& world, const std::string& text);
    void hideGhost();
    void cancel(const char* why);

    ObjectSet& objects_;
    osgEarth::MapNode* mapNode_;
    std::function<void(const std::string&)> send_;
    bool enabled_ = false;
    bool selectSuppressed_ = false;  // a terrain tool owns the click: no select-by-click

    RouteHandles handles_;
    std::string airUnit_ = "ft", groundUnit_ = "m";  // units a dragged height is shown in

    Mode mode_ = Mode::None;
    std::string id_;                // the object being moved or turned ("" while a route handle is dragged)
    RouteRef handle_;               // the route handle being dragged, when id_ is ""
    // Height: the dragged point's world position and local up, its height when pressed (absolute for a
    // route point or aircraft, the mast height above the ground for a ground object) and now.
    osg::Vec3d heightOrigin_, heightUp_;
    double startAlt_ = 0, targetAlt_ = 0;
    bool haveHeight_ = false;
    // Aircraft: the ground point under the mouse when pressed (the path moves by the mouse's ground motion).
    std::optional<LatLon> pressGround_;
    bool rightPressed_ = false, rightMoved_ = false;  // a right press in progress, and whether it dragged
    double rightX_ = 0, rightY_ = 0;
    bool pressed_ = false;          // a left press is in progress
    // A gesture was cancelled (Esc, edit turned off, object gone) while the
    // left button is still down: keep swallowing its DRAGs and its RELEASE so
    // the camera manipulator never sees a drag without a PUSH.
    bool swallowing_ = false;
    bool moved_ = false;            // ...and has moved past kClickTolerancePx
    double pressX_ = 0, pressY_ = 0;
    bool haveTarget_ = false;       // the last drag position was over terrain
    double targetLat_ = 0, targetLon_ = 0, targetFacing_ = 0;

    osg::ref_ptr<osg::Group> ghostRoot_;
    osg::ref_ptr<osgEarth::GeoTransform> ghostPlace_;
    osg::ref_ptr<osg::MatrixTransform> ghostTurn_;
    osg::ref_ptr<osgEarth::LabelNode> ghostLabel_;
};

}  // namespace fc3d
