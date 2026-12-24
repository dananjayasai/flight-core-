// E2 task 10: the Terrain Editor's tools and outlines in the 3D view (spec 7.2 and 8.1). FlightCore sends
// "terrain_ui" (the panel's tool as a gesture, and the outline of every edit); this handler
//   - draws the outlines draped on the ground (2 px white over a dark casing, the selected edit in the
//     highlight colour, a handle dot and a name label at each edit's handle);
//   - runs the gestures and sends the results back: terrain_gesture (click, line, polygon, brush),
//     terrain_select, terrain_move (a handle dragged) and terrain_key (Delete, Ctrl+Z, Ctrl+Y);
//   - draws the gesture in progress dashed, and the brush circle under the mouse.
// It sits in the viewer's handler list ahead of EditHandler and the camera. It uses an event only while
// terrain_ui.active is true and either a drawing tool is live, or Select is over an outline or handle;
// everything else (camera drags, emitter clicks) falls through unchanged, so with the Terrain Editor closed
// E1's behaviour is exactly as before. A gesture in progress lives only here: if the viewer closes, nothing
// is sent and nothing is kept (FlightCore keeps only finished edits).
#pragma once
#include <functional>
#include <string>
#include <vector>

#include <osg/Group>
#include <osgEarth/CircleNode>
#include <osgEarth/FeatureNode>
#include <osgEarth/LabelNode>
#include <osgEarth/MapNode>
#include <osgGA/GUIEventHandler>

#include "messages.h"

namespace fc3d {

class TerrainEditHandler : public osgGA::GUIEventHandler {
public:
    // send delivers each outgoing line (App::send). The outline nodes go under mapNode.
    TerrainEditHandler(osgEarth::MapNode* mapNode, std::function<void(const std::string&)> send);

    // A new terrain_ui message: drops any gesture in progress when the tool or the open state changed,
    // and rebuilds the outline nodes only when the outlines differ from the last message's.
    void apply(const TerrainUiMsg& ui);

    // True while the Terrain Editor is open (terrain_ui.active).
    bool active() const { return ui_.active; }
    // True while a drawing tool (any gesture but Select) is live: App turns the E1 edit handler off then.
    bool toolLive() const { return ui_.active && ui_.gesture != "select"; }
    // How many times the outline nodes were rebuilt, and how many nodes they hold (the self-test checks
    // the first stays put while the message does not change).
    int rebuildCount() const { return rebuilds_; }
    // Points in the line/polygon being drawn (the self-test reads it).
    size_t pendingPoints() const { return points_.size(); }

    bool handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter& aa) override;

private:
    // What a left press began (and so what the rest of that press's drag and release belong to).
    enum class Mode { None, Brush, Handle, Click, Finish };

    // What is under a pixel in Select: the ground point and the outline whose handle or line is nearest.
    struct Hit {
        bool ground = false;
        LatLon at{0, 0};
        std::string handleId, lineId;
    };

    void rebuildOutlines();
    void resetGesture();
    void updateProgress(bool withCursor);
    void showDrag(double dLat, double dLon);
    void hideDrag();
    void moveCircle(bool over, double lat, double lon);
    bool groundAt(const osg::Camera* camera, double x, double y, LatLon& out) const;
    Hit hitTest(const osg::Camera* camera, double x, double y) const;
    bool finishPending();
    bool anySelected() const;
    bool onKey(const osgGA::GUIEventAdapter& ea);
    bool onPush(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera, bool doubleClick);
    bool onDrag(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera);
    bool onRelease(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera);
    void onMove(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera);

    osgEarth::MapNode* mapNode_;
    std::function<void(const std::string&)> send_;
    TerrainUiMsg ui_;
    int rebuilds_ = 0;

    // The gesture in progress.
    Mode mode_ = Mode::None;
    bool pressed_ = false;            // the left button is down
    bool moved_ = false;              // ...and has moved past kClickTolerancePx
    bool swallowing_ = false;         // a gesture was cancelled with the button down: keep its drag/release
    double pressX_ = 0, pressY_ = 0;  // window pixels of the press
    double lastX_ = 0, lastY_ = 0;    // the last recorded brush pixel / the last cursor pixel drawn
    std::string pendingId_;           // Select: the outline whose line was pressed (selected on a click)
    std::vector<LatLon> points_;      // line/polygon points clicked so far, or the brush path
    LatLon cursor_{0, 0};             // the ground under the mouse (the rubber band's far end)
    bool haveCursor_ = false;
    std::string dragId_;              // Handle: the edit being moved
    LatLon dragFrom_{0, 0}, dragStart_{0, 0}, dragNow_{0, 0};
    bool haveDragNow_ = false;

    // Scene nodes, all under "fc3d-terrain-tools" (so picking ignores them).
    osg::ref_ptr<osg::Group> root_;
    osg::ref_ptr<osg::Group> outlinesRoot_;                 // replaced content on every rebuild
    osg::ref_ptr<osg::Group> progressRoot_;                 // the dashed gesture in progress
    osg::ref_ptr<osg::Group> dragRoot_;                     // the outline being dragged
    osg::ref_ptr<osgEarth::CircleNode> circle_;             // the brush circle
    double circleRadius_ = -1.0;
};

// One FeatureNode draped on the terrain holding every polyline in lines ((lat, lon) points), solid, in
// colour, widthPx pixels wide. Used for the group B range contours too.
osg::ref_ptr<osgEarth::FeatureNode> drapedLines(osgEarth::MapNode* mapNode,
                                                const std::vector<std::vector<LatLon>>& lines,
                                                const osg::Vec4& colour, float widthPx);

}  // namespace fc3d
