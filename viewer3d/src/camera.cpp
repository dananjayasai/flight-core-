// See camera.h.
#include "camera.h"

#include <cmath>

#include <osgEarth/Viewpoint>
#include <spdlog/spdlog.h>

namespace fc3d {

namespace {

// value rounded to 1/perUnit (perUnit 1e5 = 1e-5 steps). Dividing by an
// exact integer scale, rather than multiplying by 1e-5, keeps 13.0 as 13.0.
double roundTo(double value, double perUnit) { return std::round(value * perUnit) / perUnit; }

}  // namespace

CameraControl::CameraControl(osgEarth::Util::EarthManipulator* manipulator, osgEarth::MapNode* mapNode)
    : manipulator_(manipulator), mapNode_(mapNode) {}

// Builds a Viewpoint for the requested mode and hands it to the
// manipulator (1 s flight, or an instant jump for "pose").
void CameraControl::apply(const CameraMsg& msg, const ObjectSet& objects) {
    using osgEarth::Angle;
    using osgEarth::Distance;
    namespace Units = osgEarth::Units;
    osgEarth::Viewpoint vp;
    if (msg.mode == "follow_sut") {
        const ObjectNode* sut = objects.find("sut");
        if (!sut || !sut->placed) {
            spdlog::warn("camera follow_sut: no SUT position yet");
            return;
        }
        // Tether to the SUT's node following its position and heading only
        // (not its pitch and roll), with a heading of 0 relative to the
        // SUT's nose: the camera sits behind the aircraft, looking along
        // its heading, and swings round as it turns.
        manipulator_->getSettings()->setTetherMode(osgEarth::Util::EarthManipulator::TETHER_CENTER_AND_HEADING);
        vp.setNode(sut->attitude.get());
        vp.heading() = Angle(0.0, Units::DEGREES);
        vp.range() = Distance(3000.0, Units::METERS);
        vp.pitch() = Angle(-20.0, Units::DEGREES);
        manipulator_->setViewpoint(vp, 1.0);
    } else if (msg.mode == "look_at") {
        const ObjectNode* node = objects.find(msg.id);
        if (!node || !node->placed) {
            spdlog::warn("camera look_at: object '{}' not drawn", msg.id);
            return;
        }
        osgEarth::GeoPoint focal;
        focal.fromWorld(mapNode_->getMapSRS(), node->place->getMatrix().getTrans());
        vp.focalPoint() = focal;
        vp.range() = Distance(5000.0, Units::METERS);
        vp.pitch() = Angle(-30.0, Units::DEGREES);
        manipulator_->setViewpoint(vp, 1.0);
    } else {  // pose
        vp.focalPoint() = osgEarth::GeoPoint(mapNode_->getMapSRS()->getGeographicSRS(), msg.lon, msg.lat,
                                             msg.alt_m, osgEarth::ALTMODE_ABSOLUTE);
        vp.heading() = Angle(msg.heading_deg, Units::DEGREES);
        vp.pitch() = Angle(msg.pitch_deg, Units::DEGREES);
        vp.range() = Distance(msg.range_m, Units::METERS);
        manipulator_->setViewpoint(vp, 0.0);
    }
    spdlog::info("camera: {}", msg.mode);
}

// Reads the manipulator's viewpoint and formats it as a camera_pose line.
std::string CameraControl::poseLine() const {
    osgEarth::Viewpoint vp = manipulator_->getViewpoint();
    osgEarth::GeoPoint focal = vp.focalPoint().get();
    // A tethered viewpoint may carry its focal point in the map SRS.
    focal = focal.transform(mapNode_->getMapSRS()->getGeographicSRS());
    return makeCameraPose(roundTo(focal.y(), 1e5), roundTo(focal.x(), 1e5), roundTo(focal.z(), 1.0),
                          roundTo(vp.heading()->as(osgEarth::Units::DEGREES), 10.0),
                          roundTo(vp.pitch()->as(osgEarth::Units::DEGREES), 10.0),
                          roundTo(vp.range()->as(osgEarth::Units::METERS), 1.0));
}

// Rate-limits poseLine(): the pose is read and formatted at most once per
// 2 s (lastSent_ is the time of the last check, not of the last send, so a
// still camera costs nothing between checks), and a line is returned only
// when it differs from the last one returned.
std::string CameraControl::poseLineIfMoved(double now_s) {
    if (now_s - lastSent_ < 2.0) return "";
    lastSent_ = now_s;
    std::string line = poseLine();
    if (line == lastLine_) return "";
    lastLine_ = line;
    return line;
}

}  // namespace fc3d
