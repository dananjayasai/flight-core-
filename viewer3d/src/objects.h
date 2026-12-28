// The SUT and the emitters in 3D: one chain of nodes per object, built and
// updated from scene messages, moved by state messages.
//
// Each object's chain, parent first:
//   place    osgEarth::GeoTransform - where it is. Ground kinds (facility,
//            marine, ship) use ALTMODE_RELATIVE at mast_height_m, so they
//            sit on the drawn DTED; moving kinds (sut, aircraft) use
//            ALTMODE_ABSOLUTE with the smoothed altitude. Its local frame
//            is East-North-Up (x east, y north, z up).
//   attitude osg::MatrixTransform - the body rotation: bodyToEnu(facing, 0,
//            0) for ground kinds, bodyToEnu(heading, pitch, roll) for
//            moving ones. Carries the user value "fc3d_id" that picking
//            reads.
//   scaler   osg::MatrixTransform - a uniform scale chosen every frame so a
//            model is never drawn smaller than kMinPixelsPerMetre pixels
//            per metre (never below real size, never above kMaxScale).
//   offsets  osg::MatrixTransform - the model's FlightGear XML <offsets>.
//   model    the loaded model, or a sphere in the kind's colour if the
//            model is missing.
// Also under place: the rotate handle (a flat ring at ground level; edit
// mode only, editable objects only), carrying the user value
// "fc3d_rotate". In a separate group under the MapNode: an osgEarth
// LabelNode with the object's name, kept at the object's position.
#pragma once
#include <future>
#include <map>
#include <optional>
#include <set>
#include <string>

#include <osg/Camera>
#include <osg/Group>
#include <osg/MatrixTransform>
#include <osg/ref_ptr>
#include <osgEarth/GeoTransform>
#include <osgEarth/LabelNode>
#include <osgEarth/MapNode>
#include <osgEarth/TextSymbol>

#include "geometry.h"
#include "messages.h"
#include "smoothing.h"

namespace fc3d {

// Models are drawn at least this many pixels per metre (a 19 m jet is at
// least 38 px long), never smaller than real size, never more than
// kMaxScale times bigger.
constexpr double kMinPixelsPerMetre = 2.0;
constexpr double kMaxScale = 5000.0;
// The rotate handle rings the model: its inner radius is 1.3 x the
// model's bounding radius but at least kHandleInner metres (before
// scaling), its outer radius kHandleWidthRatio x the inner.
constexpr double kHandleInner = 22.0;
constexpr double kHandleWidthRatio = 1.35;

// Our Mat3 works on column vectors; OSG multiplies row vectors (v * M).
// The same rotation in OSG is therefore the transpose.
osg::Matrixd toOsg(const Mat3& m);

// The marker colour of each kind: sut yellow, facility red, aircraft
// orange, marine cyan, ship blue (opaque).
osg::Vec4 kindColour(const std::string& kind);

// The "#rrggbb" colour hex as an opaque colour, or fallback when hex is ""
// (the parser keeps only valid "#rrggbb" strings or "").
osg::Vec4 colourOr(const std::string& hex, const osg::Vec4& fallback);
// Group D2: gives a label text the scene font of a size ("small"/"medium"/"large") - its file (unless
// "" = osgEarth's default) and pixel size - and the scene's outline: no halo for "none", otherwise a
// halo in the outline colour, thin (0.07) or thick (0.14).
void applyLabelFont(osgEarth::TextSymbol& text, const LabelFonts& fonts, const std::string& size);

// The object's colour: its own "#rrggbb" colour when it has one, else the
// kind colour.
osg::Vec4 objectColour(const SceneObject& info);

// The object's label text: its label field when sent ("" = no label), else its name.
const std::string& labelText(const SceneObject& info);

// True for "sut" and "aircraft" (positions come in state messages).
bool isMovingKind(const std::string& kind);

// Everything the viewer holds for one object.
struct ObjectNode {
    SceneObject info;                                // the last scene entry
    osg::ref_ptr<osgEarth::GeoTransform> place;
    osg::ref_ptr<osg::MatrixTransform> attitude, scaler, offsets, handle;
    osg::ref_ptr<osgEarth::LabelNode> label;
    Smoother smoother;                               // moving kinds only
    // What is drawn now. pose.alt_m is the mast height above the ground for
    // ground kinds (facility, marine, ship) and the absolute altitude above
    // sea level for moving kinds (sut, aircraft).
    Pose pose;
    bool placed = false;                             // has a position to draw
    bool markerOnly = false;                         // the model is missing, or still being read (async)
    double scale = 1.0;                              // the scaler's current factor
    double handleInner = kHandleInner;               // handle radii, metres before scaling
    double handleOuter = kHandleInner * kHandleWidthRatio;
};

// What a click hit: the object's id (empty: nothing), and whether it was
// the rotate handle rather than the object itself.
struct Pick {
    std::string id;
    bool handle = false;
};

// Casts a ray through window pixel (x, y) (origin bottom-left, as OSG's
// viewport) into root's subtree with the camera's current matrices, and
// returns the nearest node carrying "fc3d_rotate" or "fc3d_id" on its
// path. root must sit under the scene root with no transforms above it.
Pick pickAt(const osg::Camera* camera, osg::Node* root, double x, double y);

// The window pixel (origin bottom-left) where world lies. False when it is
// behind the camera.
bool projectToWindow(const osg::Camera* camera, const osg::Vec3d& world, double& x, double& y);

class ObjectSet {
public:
    // Adds its two groups (objects, labels) under mapNode.
    explicit ObjectSet(osgEarth::MapNode* mapNode);

    // Creates, updates and removes objects to match scene.objects. A
    // changed kind rebuilds the object; a changed model reloads it; ground
    // objects are placed at once.
    void applyScene(const SceneMsg& scene);

    // Feeds each moving pose to its object's smoother, timed by state.t (FlightCore's send time)
    // turned into this program's clock with now_s, the arrival time (see SenderClock). Ids
    // that aren't moving objects in the current scene are ignored.
    void applyState(const StateMsg& state, double now_s);

    // Once per frame: swaps in models whose background read finished
    // (setAsyncModels), moves the moving objects to their smoothed pose at
    // draw_t, and rescales every object for the camera's distance.
    void update(double draw_t, const osg::Camera* camera);

    // Off (the default, used by the self-test): a model file is read the
    // moment a scene names it, so applyScene returns with it drawn. On (the
    // interactive viewer): a model not read yet is read on a worker thread
    // (std::async) and the object draws its kind's marker meanwhile; update()
    // swaps the model in when the read is done. A large aircraft model
    // (FlightGear's Jaguar .ac, 9 MB) takes about 1.7 s to read, which
    // otherwise froze the window and held back everything after it in the
    // same scene message (imagery, labels, the terrain message) on every open.
    void setAsyncModels(bool on) { asyncModels_ = on; }

    // True while a background model read is still running.
    bool modelsPending() const { return !pending_.empty(); }

    // Places every ground object again, so each takes its height above the ground as it is now (after a
    // terrain message changed the elevation under it).
    void reclamp();

    void setLabelsVisible(bool on);
    void setHandlesVisible(bool on);

    const ObjectNode* find(const std::string& id) const;
    const std::map<std::string, ObjectNode>& all() const { return objects_; }
    osg::Group* pickRoot() { return objectsRoot_.get(); }
    osgEarth::MapNode* mapNode() const { return mapNode_; }

    // The object's local East-North-Up -> world matrix. False when the id
    // is unknown or the object has no position yet.
    bool frame(const std::string& id, osg::Matrixd& out) const;

    // The world position of the centre of the object's drawn shape.
    bool worldCenter(const std::string& id, osg::Vec3d& out) const;

private:
    SenderClock senderClock_;  // FlightCore's state send times -> this program's clock
    ObjectNode createNode(const SceneObject& info);
    void setModel(ObjectNode& node, const SceneObject& info);
    void placeGround(ObjectNode& node);
    void removeNode(ObjectNode& node);
    // Shows the object and its label only once it has a position and while it is visible (group B "visible");
    // the label also only when its text isn't empty.
    void applyMask(ObjectNode& node);
    osg::ref_ptr<osg::Node> loadModel(const SceneObject& info, bool& marker);
    // Stores a read model in the cache (after running the shader generator on it) or, for nullptr, warns once
    // that the file is missing.
    void finishModel(const std::string& path, osg::ref_ptr<osg::Node> node);
    // Takes every finished background read (finishModel) and re-runs setModel on the objects showing a marker
    // for a model that loaded (a failed read is warned once and its objects stay markers, as before).
    void collectModels();

    osgEarth::MapNode* mapNode_;
    const osgEarth::SpatialReference* geoSrs_;
    osg::ref_ptr<osg::Group> objectsRoot_, labelsRoot_;
    std::map<std::string, ObjectNode> objects_;
    // The last scene's label fonts (group D2) and their fontsKey, to restyle every label when they change.
    LabelFonts fonts_;
    std::string fontsKey_ = fontsKey(LabelFonts{});
    std::map<std::string, osg::ref_ptr<osg::Node>> modelCache_;  // by file path
    std::set<std::string> warnedModels_;                         // one warning per missing file
    std::map<std::string, std::future<osg::ref_ptr<osg::Node>>> pending_;  // background reads by file path
    bool asyncModels_ = false;
    bool handlesVisible_ = false;
};

}  // namespace fc3d
