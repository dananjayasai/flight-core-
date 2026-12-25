// Everything drawn on top of the terrain and the objects:
//   beams   - each radar/sensor volume from state.beams: a translucent
//             cone or az/el sector from its owner's position, turned to
//             the beam's azimuth/elevation (FlightCore computes them every
//             tick, plan ruling 1). Meshes are cached by shape and size;
//             only their matrices change per frame.
//   access  - a line from each emitter to its target, green when
//             detected, red when not, labelled "Pd 0.87". With the E3
//             access_reasons layer on, the colour says why (reasonColour),
//             a missed one's label adds the reason word, and a terrain
//             block puts a red cross label on the blocking ridge point;
//             with it off, exactly the E1 look (none of the three).
//   fence   - (E3) each ground emitter's terrain horizon: from the ridge
//             that hides the most at every 0.5 deg bearing, the sheet of
//             grazing rays out to the display range, plus the ridge outline
//             (segments only between neighbouring bearings that both have a
//             ridge inside the display range).
//   cut beams (E3) - a beam whose owner has a horizon table or a body mask
//             is shortened, vertex by vertex, where terrain or the body
//             blocks it; cached per owner and attachment, rebuilt only when
//             what the cut depends on changes.
//   rings   - "ring": a circle of range_m draped on the terrain around a
//             ground object, or a level circle at an aircraft's altitude;
//             "dome": a translucent hemisphere of range_m.
//   trails  - the last trail_seconds of each moving object's drawn path;
//             points are only appended (old ones are skipped by moving the
//             draw's first index), never rebuilt.
//   routes  - the SUT's and aircraft's routes as 3D lines with a point at
//             each waypoint.
//   contours - each object's own extra range rings (group B), drawn
//             whatever the rings layer says (like the 2D Map's contours).
// Rings, domes, routes and contours are rebuilt only when the scene changes them.
// A hidden object (group B "visible": false) gets no ring, contours or trail.
#pragma once
#include <algorithm>
#include <deque>
#include <map>
#include <string>
#include <tuple>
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
constexpr float kFenceAlphaMax = 0.18f;   // a fence sheet's fill opacity when only a few are drawn

// The access-line colour (opaque) for an E3 reason word: detected green, terrain red, body magenta,
// range grey, sector amber, anything else ("other") orange.
osg::Vec4 reasonColour(const std::string& reason);

// A Mesh as a translucent node of one colour (alpha in colour.a()):
// blend on, depth writes off, unlit, transparent bin. By default no faces
// are culled, so both sides of every triangle draw and winding doesn't
// matter. With farShellOnly the FRONT faces are culled instead, so the mesh
// must be wound outward: only the far shell is drawn, so a closed dome blends
// one layer per pixel, seen from outside or from inside, rather than two.
// The domes and beams use farShellOnly; the edit arrow doesn't.
// With shared (an earlier meshGeode's finished state set, built with the same farShellOnly), the geode
// takes that state set and skips building its own and running the ShaderGenerator; many geodes of one
// look then cost one state change when drawn.
osg::ref_ptr<osg::Geode> meshGeode(const Mesh& mesh, const osg::Vec4& colour, bool farShellOnly = false,
                                   osg::StateSet* shared = nullptr);

class Overlays {
public:
    // Adds the six overlay groups under mapNode (the fence's hidden until a scene turns it on).
    // objects must outlive this.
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
    // Group B: contour rings drawn over all objects, and their distance labels.
    size_t contourCount() const { return contourCount_; }
    size_t contourLabelCount() const { return contourLabels_; }
    // Total vertices over all route lines (0 when no route has points).
    size_t routeVertexCount() const;
    // The fill alpha of the domes as last built (0 when there are none).
    float domeAlpha() const { return domeAlpha_; }
    // The fill alpha of the (non-faint) beams as last built (0 when there are none).
    float beamAlpha() const { return beamAlpha_; }
    size_t trailPoints(const std::string& id) const;

    // Read access to the App's horizon tables and masks entries by emitter id (E3: the fence and the
    // beam cuts). The App calls it at start-up and again after every masks message; each call rebuilds
    // the fences if any table, file or display range changed (rebuildFences). Both maps outlive this.
    void setTables(const std::map<std::string, HorizonTable>* tables, const std::map<std::string, MaskEntry>* entries);

    // E3 counts for the self-test: fences shown (0 while the fence layer is off), ridge markers shown by
    // the last updateAccess, and beams cut by the last applyState.
    size_t fenceCount() const { return fenceRoot_->getNodeMask() ? fenceRoot_->getNumChildren() : 0; }
    size_t ridgeMarkerCount() const { return ridgeMarkers_; }
    size_t cutBeamCount() const { return cutBeams_; }
    // How many of those cut beams the last applyState had to build (the rest came from the cut cache).
    size_t cutBeamsRebuilt() const { return cutRebuilt_; }
    // The texts of the access labels shown now (self-test).
    std::vector<std::string> shownAccessLabels() const;
    // Where ridge marker i (of ridgeMarkerCount()) is placed; false past the end.
    bool ridgeMarkerPosition(size_t i, osgEarth::GeoPoint& out) const;

private:
    // One drawn beam: its owner, its rotation in the owner's East-North-Up
    // frame, and its transform (rotation * owner frame, set per frame).
    struct BeamDraw {
        std::string owner;
        osg::Matrixd rotation;
        osg::ref_ptr<osg::MatrixTransform> transform;
    };
    // A decoded body mask and the hash of its base64 bits (part of the cut-beam cache key).
    struct BodyMask {
        std::vector<uint8_t> grid;
        size_t hash = 0;
    };
    // One cached cut beam: the key it was cut for, its rotation and its node (see cutBeamNode).
    struct CutBeam {
        std::string key;
        osg::Matrixd rotation;
        osg::ref_ptr<osg::Geode> geode;
    };
    using CutKey = std::tuple<std::string, int, bool>;  // owner id, attachment id, faint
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
    // A beam's colour with the stacked alpha of the current beam list.
    osg::Vec4 beamColour(const Beam& beam) const;
    // A fresh node for a beam cut at terrain and/or its owner's body (see applyState).
    osg::ref_ptr<osg::Geode> cutBeamNode(const Beam& beam, const HorizonTable* table, const BodyMask* body,
                                         osg::Matrixd& rotation);
    // Rebuilds every fence (one anchored sheet and ridge outline per table with a display range) when
    // the tables, their files or their display ranges changed since the last build; else does nothing.
    void rebuildFences();
    void rebuildRings(const SceneMsg& scene);
    void rebuildRoutes(const SceneMsg& scene);
    // Group B range contours of every visible object with contours_m: around a ground object, rings and
    // N/E/S/W ticks draped on the terrain with a "25 km" label at each ring's north point; around an
    // aircraft, level rings and ticks moving with it. Rebuilt only when what they depend on changes.
    void rebuildContours(const SceneMsg& scene);
    void updateAccess();
    void updateTrails(double draw_t);
    Trail& trailFor(const std::string& id, const osg::Vec4& colour);

    osgEarth::MapNode* mapNode_;
    const osgEarth::SpatialReference* geoSrs_;
    const ObjectSet& objects_;
    osg::ref_ptr<osg::Group> beamsRoot_, accessRoot_, ringsRoot_, trailsRoot_, routesRoot_, fenceRoot_,
        contoursRoot_;
    std::map<std::string, osg::ref_ptr<osg::Geode>> meshCache_;
    std::vector<BeamDraw> beams_;
    std::vector<Access> access_;
    osg::ref_ptr<osg::MatrixTransform> accessAnchor_;
    osg::ref_ptr<osg::Geometry> accessLines_;
    std::vector<osg::ref_ptr<osgEarth::LabelNode>> accessLabels_;
    std::vector<std::string> accessLabelText_;
    std::vector<osg::ref_ptr<osgEarth::LabelNode>> ridgeLabels_;  // pooled like accessLabels_
    std::vector<osg::ref_ptr<osgEarth::CircleNode>> draped_;
    std::vector<Follower> following_;
    std::vector<Follower> contourFollowers_;  // a moving object's contours, one follower per object
    size_t contourCount_ = 0, contourLabels_ = 0;
    std::map<std::string, Trail> trails_;
    std::string ringsKey_, routesKey_, contoursKey_;
    double trailSeconds_ = 300.0;
    // The last scene's label fonts (group D2) and their fontsKey.
    LabelFonts fonts_;
    std::string fontsKey_ = fontsKey(LabelFonts{});
    float domeAlpha_ = 0.0f;  // set whenever the rings are rebuilt
    float beamAlpha_ = 0.0f;  // set whenever the beam list is replaced
    size_t beamCount_ = 0;    // beams in the current list, the N of stackedAlpha
    const std::map<std::string, HorizonTable>* tables_ = nullptr;  // App's tables (setTables)
    const std::map<std::string, MaskEntry>* maskEntries_ = nullptr;  // App's masks entries (setTables)
    std::string fenceKey_;    // what the fences were built from (id, file, range per table)
    // The decoded body masks of the current scene by (object id, attachment id).
    std::map<std::pair<std::string, int>, BodyMask> bodyMasks_;
    std::map<CutKey, CutBeam> cutCache_;  // the cut beams of the last state, reused while unchanged
    bool cutBeamsOn_ = true, accessReasonsOn_ = true;  // the scene's cut_beams / access_reasons layers
    size_t cutBeams_ = 0;      // beams cut by the last applyState
    size_t cutRebuilt_ = 0;    // of those, how many were built rather than taken from cutCache_
    osg::ref_ptr<osg::StateSet> cutBeamState_;  // shared by every cut beam's node (cutBeamNode)
    size_t ridgeMarkers_ = 0;  // ridge markers shown by the last updateAccess
};

}  // namespace fc3d
