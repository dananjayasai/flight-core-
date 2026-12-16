// The camera: osgEarth's EarthManipulator (mouse orbit, pan and zoom), plus
// the three modes FlightCore can ask for (camera message) and the
// camera_pose reports FlightCore saves so the view can be restored.
#pragma once
#include <string>

#include <osgEarth/EarthManipulator>
#include <osgEarth/MapNode>

#include "messages.h"
#include "objects.h"

namespace fc3d {

class CameraControl {
public:
    CameraControl(osgEarth::Util::EarthManipulator* manipulator, osgEarth::MapNode* mapNode);

    // follow_sut: tethers the camera to the SUT (3 km back, 20 degrees
    //   down); panning breaks the tether (EarthManipulator's default).
    // look_at: flies to the object id, 5 km back, 30 degrees down.
    // pose: jumps to the given focal point, heading, pitch and range.
    // Unknown or unplaced objects are logged and ignored.
    void apply(const CameraMsg& msg, const ObjectSet& objects);

    // A camera_pose line for the current viewpoint, rounded (lat/lon to
    // 1e-5 degrees, altitude and range to 1 m, angles to 0.1 degree).
    std::string poseLine() const;

    // poseLine() when at least 2 s have passed since the last report and
    // the rounded pose differs from it; otherwise "".
    std::string poseLineIfMoved(double now_s);

private:
    osgEarth::Util::EarthManipulator* manipulator_;
    osgEarth::MapNode* mapNode_;
    double lastSent_ = -1.0e9;
    std::string lastLine_;
};

}  // namespace fc3d
