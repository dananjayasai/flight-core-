// Mouse and keyboard editing in the 3D view (spec section 7). The handler
// runs before the camera manipulator: when it uses an event it marks it
// handled, and EarthManipulator ignores handled events, so a drag that
// moves an object never also orbits the camera.
#pragma once
#include <functional>
#include <string>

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

class EditHandler : public osgGA::GUIEventHandler {
public:
    // send delivers each outgoing line (App::send). The ghost's nodes are
    // added under mapNode.
    EditHandler(ObjectSet& objects, osgEarth::MapNode* mapNode, std::function<void(const std::string&)> send);

    // Edit mode on/off (the toolbar's Edit toggle, via scene.layers.edit).
    // Turning it off cancels a drag in progress.
    void setEnabled(bool on);
    bool dragging() const { return mode_ != Mode::None; }

    // While a terrain drawing tool is live a plain click is the tool's, so it must not also select the
    // emitter under the pointer (E2 task 10; App::updateEditEnabled). Moving and turning are off then too.
    void setSelectSuppressed(bool on) { selectSuppressed_ = on; }

    bool handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter& aa) override;

private:
    enum class Mode { None, Move, Rotate };

    // Points the ghost arrow at targetFacing_, at targetLat_/Lon_, sized
    // like the object being edited, labelled with the whole-degree facing.
    void showGhost(double scale);
    void hideGhost();
    void cancel(const char* why);

    ObjectSet& objects_;
    osgEarth::MapNode* mapNode_;
    std::function<void(const std::string&)> send_;
    bool enabled_ = false;
    bool selectSuppressed_ = false;  // a terrain tool owns the click: no select-by-click

    Mode mode_ = Mode::None;
    std::string id_;                // the object being moved or turned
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
