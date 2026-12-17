// Everything drawn on top of the terrain and the objects:
//   beams   - each radar/sensor volume from state.beams: a translucent
//             cone or az/el sector from its owner's position, turned to
//             the beam's azimuth/elevation (FlightCore computes them every
//             tick, plan ruling 1). Meshes are cached by shape and size;
//             only their matrices change per frame.
//   access  - a line from each emitter to its target, green when
//             detected, red when not, labelled "Pd 0.87".
//   rings   - "ring": a circle of range_m draped on the terrain around a
//             ground object, or a level circle at an aircraft's altitude;
//             "dome": a translucent hemisphere of range_m.
//   trails  - the last trail_seconds of each moving object's drawn path;
//             points are only appended (old ones are skipped by moving the
//             draw's first index), never rebuilt.
//   routes  - the SUT's and aircraft's routes as 3D lines with a point at
//             each waypoint.
// Rings, domes and routes are rebuilt only when the scene changes them.
#pragma once
#include <algorithm>
#include <deque>
#include <map>
#include <string>
#include <vector>

#include <osg/Geode>
#include <osg/Geometry>
#include <osg/Group>
#include <osg/MatrixTransform>
#include <osgEarth/CircleNode>
#include <osgEarth/LabelNode>
#include <osgEarth/MapNode>

#include "geometry.h"
#include "masks.h"
#include "messages.h"
#include "objects.h"

namespace fc3d {

constexpr float kBeamAlphaMax = 0.28f;       // a beam's fill opacity when only a few are drawn
constexpr float kFaintBeamAlphaMax = 0.12f;  // a scan's whole coverage, drawn lighter
// The most opacity a translucent overlay layer may add up to however many
// overlap. N stacked layers of alpha a blend to about 1-(1-a)^N, and for
// a <= 0.35/N that stays at or below roughly 30%, so terrain, models and
// lines always show through.
constexpr float kStackBudget = 0.35f;
constexpr float kDomeAlphaMax = 0.05f;  // a dome's fill opacity when only a few are drawn

// The fill alpha for count overlapping translucent shapes of one kind:
// min(maxAlpha, kStackBudget / count), or maxAlpha for count 0. Used by both
// the domes and the beams (each is drawn as one shell, so one layer per shape).
inline float stackedAlpha(float maxAlpha, size_t count) {
    return count == 0 ? maxAlpha : std::min(maxAlpha, kStackBudget / static_cast<float>(count));
}
constexpr float kDomeOutlineAlpha = 0.6f; // the base-circle outline drawn under each dome
constexpr double kTrailStepM = 20.0;      // trail points at least this far apart...
constexpr double kTrailStepS = 1.0;       // ...or this long apart

// A Mesh as a translucent node of one colour (alpha in colour.a()):
// blend on, depth writes off, unlit, transparent bin. By default no faces
// are culled, so both sides of every triangle draw and winding doesn't
// matter. With farShellOnly the FRONT faces are culled instead, so the mesh
// must be wound outward: only the far shell is drawn, so a closed dome blends
// one layer per pixel, seen from outside or from inside, rather than two.
// The domes and beams use farShellOnly; the edit arrow doesn't.
osg::ref_ptr<osg::Geode> meshGeode(const Mesh& mesh, const osg::Vec4& colour, bool farShellOnly = false);

class Overlays {
public:
    // Adds the five overlay groups under mapNode. objects must outlive this.
    Overlays(osgEarth::MapNode* mapNode, const ObjectSet& objects);

    // Layer visibility, trail length, rings/domes and routes (rebuilt only
    // when their content changed), and forgetting trails of objects that
    // left the scene. Call after ObjectSet::applyScene.
    void applyScene(const SceneMsg& scene);

    // Replaces the beam list and the access list with this tick's.
    void applyState(const StateMsg& state);

    // Once per frame, after ObjectSet::update: moves beams, aircraft rings
    // and domes with their owners, redraws the access lines from the
    // owners' drawn positions, and extends the trails.
    void update(double draw_t);

    size_t beamCount() const { return beams_.size(); }
    size_t accessCount() const { return access_.size(); }
    size_t ringCount() const { return draped_.size() + following_.size(); }
    size_t routeCount() const { return routesRoot_->getNumChildren(); }
    // Total vertices over all route lines (0 when no route has points).
    size_t routeVertexCount() const;
    // The fill alpha of the domes as last built (0 when there are none).
    float domeAlpha() const { return domeAlpha_; }
    // The fill alpha of the (non-faint) beams as last built (0 when there are none).
    float beamAlpha() const { return beamAlpha_; }
    size_t trailPoints(const std::string& id) const;

    // Read access to the App's horizon tables by emitter id (E3: the fence and the beam cuts), set
    // once at start-up. The map outlives this object.
    void setTables(const std::map<std::string, HorizonTable>* tables) { tables_ = tables; }

private:
    // One drawn beam: its owner, its rotation in the owner's East-North-Up
    // frame, and its transform (rotation * owner frame, set per frame).
    struct BeamDraw {
        std::string owner;
        osg::Matrixd rotation;
        osg::ref_ptr<osg::MatrixTransform> transform;
    };
    // A shape that moves with its owner (aircraft ring, any dome).
    struct Follower {
        std::string owner;
        osg::ref_ptr<osg::MatrixTransform> transform;
    };
    // One moving object's trail. vertices[first..] are drawn; times holds
    // the time of each drawn vertex, oldest first.
    struct Trail {
        osg::ref_ptr<osg::MatrixTransform> anchor;
        osg::ref_ptr<osg::Geometry> geometry;
        osg::ref_ptr<osg::Vec3Array> vertices;
        osg::ref_ptr<osg::DrawArrays> draw;
        std::deque<double> times;
        unsigned first = 0;
        osg::Vec3d anchorWorld, last;
        double lastTime = -1.0e9;
    };

    // The cached node for a beam's shape and size, and the rotation that
    // turns it from "pointing north, level" to the beam's direction.
    osg::ref_ptr<osg::Geode> meshFor(const Beam& beam, osg::Matrixd& rotation);
    void rebuildRings(const SceneMsg& scene);
    void rebuildRoutes(const SceneMsg& scene);
    void updateAccess();
    void updateTrails(double draw_t);
    Trail& trailFor(const std::string& id, const osg::Vec4& colour);

    osgEarth::MapNode* mapNode_;
    const osgEarth::SpatialReference* geoSrs_;
    const ObjectSet& objects_;
    osg::ref_ptr<osg::Group> beamsRoot_, accessRoot_, ringsRoot_, trailsRoot_, routesRoot_;
    std::map<std::string, osg::ref_ptr<osg::Geode>> meshCache_;
    std::vector<BeamDraw> beams_;
    std::vector<Access> access_;
    osg::ref_ptr<osg::MatrixTransform> accessAnchor_;
    osg::ref_ptr<osg::Geometry> accessLines_;
    std::vector<osg::ref_ptr<osgEarth::LabelNode>> accessLabels_;
    std::vector<std::string> accessLabelText_;
    std::vector<osg::ref_ptr<osgEarth::CircleNode>> draped_;
    std::vector<Follower> following_;
    std::map<std::string, Trail> trails_;
    std::string ringsKey_, routesKey_;
    double trailSeconds_ = 300.0;
    float domeAlpha_ = 0.0f;  // set whenever the rings are rebuilt
    float beamAlpha_ = 0.0f;  // set whenever the beam list is replaced
    size_t beamCount_ = 0;    // beams in the current list, the N of stackedAlpha
    const std::map<std::string, HorizonTable>* tables_ = nullptr;  // App's tables (setTables)
};

}  // namespace fc3d
