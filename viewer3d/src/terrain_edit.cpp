// See terrain_edit.h.
#include "terrain_edit.h"

#include <algorithm>
#include <cmath>
#include <limits>

#include <osgEarth/AltitudeSymbol>
#include <osgEarth/Feature>
#include <osgEarth/Geometry>
#include <osgEarth/LineSymbol>
#include <osgEarth/PointSymbol>
#include <osgEarth/RenderSymbol>
#include <osgEarth/Style>
#include <osgEarth/TextSymbol>
#include <osg/LOD>
#include <osgViewer/View>
#include <spdlog/spdlog.h>

#include "edit.h"

namespace fc3d {

namespace {

constexpr double kSelectPx = 8.0;       // Select: how near (in screen pixels) a line or handle must be pressed
constexpr double kBrushStepPx = 3.0;    // a brush path point is recorded once the mouse is this far from the last
constexpr double kCursorStepPx = 2.0;   // the rubber band and brush circle follow the mouse in steps of this
constexpr float kLabelRangeM = 20000.0f;  // edit names show only within this distance of the camera
const osg::Vec4 kWhite(1.0f, 1.0f, 1.0f, 1.0f);
const osg::Vec4 kCasing(0.05f, 0.05f, 0.08f, 0.85f);          // the dark line under the white one
const osg::Vec4 kHighlight(1.0f, 0.77f, 0.0f, 1.0f);          // the selected edit (the 2D map's amber)
const osg::Vec4 kProgress(0.4f, 0.9f, 1.0f, 1.0f);            // the gesture in progress

// The geographic SRS the outline points are given in (lon, lat, 0).
const osgEarth::SpatialReference* geoSrs(osgEarth::MapNode* mapNode) { return mapNode->getMapSRS()->getGeographicSRS(); }

// A style that drapes its geometry on the terrain: osgEarth draws it as a texture laid over the ground, so a
// line can never sink into a hill, show gaps or z-fight with the terrain, at any distance. order sets the
// drawing order among draped nodes (higher draws on top).
osgEarth::Style drapedStyle(int order) {
    osgEarth::Style style;
    osgEarth::AltitudeSymbol* altitude = style.getOrCreate<osgEarth::AltitudeSymbol>();
    altitude->clamping() = osgEarth::AltitudeSymbol::CLAMP_TO_TERRAIN;
    altitude->technique() = osgEarth::AltitudeSymbol::TECHNIQUE_DRAPE;
    style.getOrCreate<osgEarth::RenderSymbol>()->order() = order;
    return style;
}

// One draped FeatureNode holding every polyline in lines, in colour with the given pixel width. dashed
// draws it with a stipple pattern (the gesture in progress).
osg::ref_ptr<osgEarth::FeatureNode> lineNode(osgEarth::MapNode* mapNode, const std::vector<std::vector<LatLon>>& lines,
                                             const osg::Vec4& colour, float widthPx, int order, bool dashed = false) {
    osgEarth::FeatureList features;
    for (const auto& line : lines) {
        osg::ref_ptr<osgEarth::LineString> geometry = new osgEarth::LineString();
        for (const LatLon& p : line) geometry->push_back(p[1], p[0], 0.0);  // x = lon, y = lat
        features.push_back(new osgEarth::Feature(geometry.get(), geoSrs(mapNode)));
    }
    osgEarth::Style style = drapedStyle(order);
    osgEarth::LineSymbol* stroke = style.getOrCreate<osgEarth::LineSymbol>();
    stroke->stroke().mutable_value().color() = osgEarth::Color(colour);
    stroke->stroke().mutable_value().width() = osgEarth::Distance(widthPx, osgEarth::Units::PIXELS);
    // The pattern is always set: a Stroke made by getOrCreate has pattern 0, which draws a line as a row of
    // dashes (seen in the first pictures); 0xFFFF is solid.
    stroke->stroke().mutable_value().stipplePattern() = dashed ? 0x00FF : 0xFFFF;
    osg::ref_ptr<osgEarth::FeatureNode> node = new osgEarth::FeatureNode(features, style);
    node->setMapNode(mapNode);
    return node;
}

// One draped FeatureNode with a dot of sizePx at every point.
osg::ref_ptr<osgEarth::FeatureNode> dotNode(osgEarth::MapNode* mapNode, const std::vector<LatLon>& points,
                                            const osg::Vec4& colour, float sizePx, int order) {
    osg::ref_ptr<osgEarth::PointSet> geometry = new osgEarth::PointSet();
    for (const LatLon& p : points) geometry->push_back(p[1], p[0], 0.0);
    osgEarth::Style style = drapedStyle(order);
    osgEarth::PointSymbol* dot = style.getOrCreate<osgEarth::PointSymbol>();
    dot->size() = sizePx;
    dot->fill().mutable_value().color() = osgEarth::Color(colour);
    dot->smooth() = true;
    osg::ref_ptr<osgEarth::FeatureNode> node =
        new osgEarth::FeatureNode(new osgEarth::Feature(geometry.get(), geoSrs(mapNode)), style);
    node->setMapNode(mapNode);
    return node;
}

// An edit's name at its handle: 13 px text with a black halo, 14 px above the handle, never decluttered
// away (like the object labels).
osgEarth::Style nameStyle(bool selected) {
    osgEarth::Style style;
    osgEarth::TextSymbol* text = style.getOrCreate<osgEarth::TextSymbol>();
    text->size() = 13.0f;
    text->fill().mutable_value().color() = selected ? osgEarth::Color(kHighlight) : osgEarth::Color::White;
    text->halo().mutable_value().color() = osgEarth::Color::Black;
    text->alignment() = osgEarth::TextSymbol::ALIGN_CENTER_BOTTOM;
    text->pixelOffset() = osg::Vec2s(0, 14);
    text->encoding() = osgEarth::TextSymbol::ENCODING_UTF8;
    text->declutter() = false;
    return style;
}

// The distance from point p to the segment a-b, in the same (local metre) plane.
double segmentDistance(const osg::Vec2d& p, const osg::Vec2d& a, const osg::Vec2d& b) {
    osg::Vec2d ab = b - a;
    double len2 = ab * ab;
    double t = len2 > 0.0 ? std::clamp(((p - a) * ab) / len2, 0.0, 1.0) : 0.0;
    return (p - (a + ab * t)).length();
}

}  // namespace

osg::ref_ptr<osgEarth::FeatureNode> drapedLines(osgEarth::MapNode* mapNode,
                                                const std::vector<std::vector<LatLon>>& lines,
                                                const osg::Vec4& colour, float widthPx) {
    return lineNode(mapNode, lines, colour, widthPx, 0);
}

TerrainEditHandler::TerrainEditHandler(osgEarth::MapNode* mapNode, std::function<void(const std::string&)> send)
    : mapNode_(mapNode), send_(std::move(send)) {
    root_ = new osg::Group();
    root_->setName("fc3d-terrain-tools");  // terrainAt skips everything under a node named "fc3d-..."
    outlinesRoot_ = new osg::Group();
    progressRoot_ = new osg::Group();
    dragRoot_ = new osg::Group();
    root_->addChild(outlinesRoot_.get());
    root_->addChild(progressRoot_.get());
    root_->addChild(dragRoot_.get());
    // The brush circle: a 2 px white ring draped on the ground, moved under the mouse.
    osgEarth::Style style = drapedStyle(5);
    osgEarth::LineSymbol* ring = style.getOrCreate<osgEarth::LineSymbol>();
    ring->stroke().mutable_value().color() = osgEarth::Color(kWhite);
    ring->stroke().mutable_value().width() = osgEarth::Distance(2.0, osgEarth::Units::PIXELS);
    circle_ = new osgEarth::CircleNode();
    circle_->setMapNode(mapNode_);
    circle_->setStyle(style);
    circle_->setNumSegments(48);
    circle_->setNodeMask(0u);
    root_->addChild(circle_.get());
    root_->setNodeMask(0u);  // nothing is drawn until the Terrain Editor opens
    mapNode_->addChild(root_.get());
}

void TerrainEditHandler::apply(const TerrainUiMsg& ui) {
    const bool outlinesChanged = !(ui.outlines == ui_.outlines);
    const bool toolChanged = ui.active != ui_.active || ui.gesture != ui_.gesture;
    if (toolChanged || !ui.active) resetGesture();
    ui_ = ui;
    if (outlinesChanged) rebuildOutlines();
    root_->setNodeMask(ui_.active ? ~0u : 0u);
    if (ui_.radius_m != circleRadius_ && ui_.radius_m > 0.0) {
        circle_->setRadius(osgEarth::Distance(ui_.radius_m, osgEarth::Units::METERS));
        circleRadius_ = ui_.radius_m;
    }
    if (ui_.gesture != "brush") circle_->setNodeMask(0u);
}

// Replaces every outline node: a dark casing under all lines, white lines for the unselected edits and the
// highlight colour for the selected one, a dot and a name label at each handle.
void TerrainEditHandler::rebuildOutlines() {
    ++rebuilds_;
    outlinesRoot_->removeChildren(0, outlinesRoot_->getNumChildren());
    std::vector<std::vector<LatLon>> all, plain, selected;
    std::vector<LatLon> plainHandles, selectedHandles;
    for (const Outline& outline : ui_.outlines) {
        for (const OutlineLine& line : outline.lines) {
            if (line.points.size() < 2) continue;  // nothing to draw
            std::vector<LatLon> points = line.points;
            if (line.closed) points.push_back(points.front());
            all.push_back(points);
            (outline.selected ? selected : plain).push_back(std::move(points));
        }
        (outline.selected ? selectedHandles : plainHandles).push_back(outline.handle);
        // The name sits at the handle; an osg::LOD hides it beyond kLabelRangeM from the camera (names are
        // unreadable from far out, and 50 labels in view cost about 1 ms a frame).
        osg::ref_ptr<osgEarth::LabelNode> label = new osgEarth::LabelNode(outline.name, nameStyle(outline.selected));
        label->setMapNode(mapNode_);
        osgEarth::GeoPoint at(geoSrs(mapNode_), outline.handle[1], outline.handle[0], 0.0, osgEarth::ALTMODE_RELATIVE);
        label->setPosition(at);
        osg::Vec3d world;
        osgEarth::GeoPoint(at.getSRS(), at.x(), at.y(), 0.0, osgEarth::ALTMODE_ABSOLUTE).toWorld(world);
        osg::ref_ptr<osg::LOD> lod = new osg::LOD();
        lod->setCenterMode(osg::LOD::USER_DEFINED_CENTER);
        lod->setCenter(world);
        lod->setRadius(0.0f);
        lod->addChild(label.get(), 0.0f, kLabelRangeM);
        outlinesRoot_->addChild(lod.get());
    }
    // Drawing order: the casing first, then white, then the selected edit on top, then the dots.
    if (!all.empty()) outlinesRoot_->addChild(lineNode(mapNode_, all, kCasing, 4.0f, 0).get());
    if (!plain.empty()) outlinesRoot_->addChild(lineNode(mapNode_, plain, kWhite, 2.0f, 1).get());
    if (!selected.empty()) outlinesRoot_->addChild(lineNode(mapNode_, selected, kHighlight, 2.5f, 2).get());
    std::vector<LatLon> handles = plainHandles;
    handles.insert(handles.end(), selectedHandles.begin(), selectedHandles.end());
    if (!handles.empty()) outlinesRoot_->addChild(dotNode(mapNode_, handles, kCasing, 10.0f, 3).get());
    if (!plainHandles.empty()) outlinesRoot_->addChild(dotNode(mapNode_, plainHandles, kWhite, 6.0f, 4).get());
    if (!selectedHandles.empty()) outlinesRoot_->addChild(dotNode(mapNode_, selectedHandles, kHighlight, 6.0f, 4).get());
}

// Forgets every gesture in progress without sending anything: the points, the brush path, a handle drag.
void TerrainEditHandler::resetGesture() {
    swallowing_ = pressed_ && mode_ != Mode::None;  // keep its drag and release from the camera
    mode_ = Mode::None;
    points_.clear();
    pendingId_.clear();
    haveCursor_ = false;
    haveDragNow_ = false;
    progressRoot_->removeChildren(0, progressRoot_->getNumChildren());
    hideDrag();
    circle_->setNodeMask(0u);
}

// Redraws the dashed gesture in progress: the clicked points (and, for a line or polygon, a rubber band to the
// mouse; a polygon also closes back to its first point). Nothing is drawn below 2 points.
void TerrainEditHandler::updateProgress(bool withCursor) {
    progressRoot_->removeChildren(0, progressRoot_->getNumChildren());
    std::vector<LatLon> path = points_;
    const bool shape = ui_.gesture == "line" || ui_.gesture == "polygon";
    if (shape && withCursor && haveCursor_ && !path.empty()) path.push_back(cursor_);
    if (shape && ui_.gesture == "polygon" && path.size() >= 3) path.push_back(path.front());
    if (path.size() >= 2) progressRoot_->addChild(lineNode(mapNode_, {path}, kProgress, 2.0f, 6, true).get());
}

// Draws the dragged edit's outline shifted by (dLat, dLon) in the highlight colour.
void TerrainEditHandler::showDrag(double dLat, double dLon) {
    dragRoot_->removeChildren(0, dragRoot_->getNumChildren());
    for (const Outline& outline : ui_.outlines) {
        if (outline.id != dragId_) continue;
        std::vector<std::vector<LatLon>> lines;
        for (const OutlineLine& line : outline.lines) {
            if (line.points.size() < 2) continue;
            std::vector<LatLon> shifted;
            for (const LatLon& p : line.points) shifted.push_back({p[0] + dLat, p[1] + dLon});
            if (line.closed) shifted.push_back(shifted.front());
            lines.push_back(std::move(shifted));
        }
        if (!lines.empty()) dragRoot_->addChild(lineNode(mapNode_, lines, kHighlight, 3.0f, 7).get());
    }
}

void TerrainEditHandler::hideDrag() { dragRoot_->removeChildren(0, dragRoot_->getNumChildren()); }

// Puts the brush circle at lat/lon, or hides it (over the sky, or when the tool is not the brush).
void TerrainEditHandler::moveCircle(bool over, double lat, double lon) {
    if (!over || ui_.gesture != "brush" || ui_.radius_m <= 0.0) {
        circle_->setNodeMask(0u);
        return;
    }
    circle_->setPosition(osgEarth::GeoPoint(geoSrs(mapNode_), lon, lat, 0.0, osgEarth::ALTMODE_RELATIVE));
    circle_->setNodeMask(~0u);
}

// The ground point under window pixel (x, y) as lat/lon, false over the sky.
bool TerrainEditHandler::groundAt(const osg::Camera* camera, double x, double y, LatLon& out) const {
    osg::Vec3d world;
    if (!terrainAt(camera, mapNode_, x, y, world)) return false;
    osgEarth::GeoPoint ground;
    ground.fromWorld(mapNode_->getMapSRS(), world);
    out = {ground.y(), ground.x()};
    return true;
}

// What Select would pick at window pixel (x, y). One ray finds the ground point; the outlines are then compared
// with it in a local metre plane, with kSelectPx converted to metres at that distance from the camera, so the
// test needs no per-point projection however many outlines there are. A handle beats a line.
TerrainEditHandler::Hit TerrainEditHandler::hitTest(const osg::Camera* camera, double x, double y) const {
    Hit hit;
    osg::Vec3d world;
    if (!terrainAt(camera, mapNode_, x, y, world)) return hit;
    osgEarth::GeoPoint ground;
    ground.fromWorld(mapNode_->getMapSRS(), world);
    hit.ground = true;
    hit.at = {ground.y(), ground.x()};
    osg::Vec3d eye, centre, up;
    camera->getViewMatrixAsLookAt(eye, centre, up);
    double fovy = 30.0, aspect = 1.0, zNear = 1.0, zFar = 1.0e7;
    camera->getProjectionMatrixAsPerspective(fovy, aspect, zNear, zFar);
    const double metresPerPixel =
        2.0 * (world - eye).length() * std::tan(osg::DegreesToRadians(fovy) * 0.5) / camera->getViewport()->height();
    const double tolerance = kSelectPx * metresPerPixel;
    const double mLat = 111320.0, mLon = 111320.0 * std::cos(osg::DegreesToRadians(hit.at[0]));
    auto local = [&](const LatLon& p) { return osg::Vec2d((p[1] - hit.at[1]) * mLon, (p[0] - hit.at[0]) * mLat); };
    const osg::Vec2d origin(0.0, 0.0);
    double bestHandle = tolerance, bestLine = tolerance;
    for (const Outline& outline : ui_.outlines) {
        double d = local(outline.handle).length();
        if (d <= bestHandle) {
            bestHandle = d;
            hit.handleId = outline.id;
        }
        for (const OutlineLine& line : outline.lines) {
            const size_t n = line.points.size();
            for (size_t i = 0; i + 1 < n + (line.closed && n > 2 ? 1 : 0); ++i) {
                double dist = segmentDistance(origin, local(line.points[i]), local(line.points[(i + 1) % n]));
                if (dist <= bestLine) {
                    bestLine = dist;
                    hit.lineId = outline.id;
                }
            }
        }
    }
    return hit;
}

bool TerrainEditHandler::anySelected() const {
    return std::any_of(ui_.outlines.begin(), ui_.outlines.end(), [](const Outline& o) { return o.selected; });
}

// Sends the line or polygon clicked so far when it has enough points (2 or 3), then forgets it. True when it
// was sent; with too few points nothing happens and the points stay.
bool TerrainEditHandler::finishPending() {
    const size_t needed = ui_.gesture == "polygon" ? 3 : 2;
    if (points_.size() < needed) return false;
    send_(makeTerrainGesture(ui_.gesture, points_));
    points_.clear();
    progressRoot_->removeChildren(0, progressRoot_->getNumChildren());
    return true;
}

bool TerrainEditHandler::handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter& aa) {
    using GEA = osgGA::GUIEventAdapter;
    if (!ui_.active) return false;
    auto* view = dynamic_cast<osgViewer::View*>(aa.asView());
    if (!view) return false;
    const osg::Camera* camera = view->getCamera();
    switch (ea.getEventType()) {
    case GEA::KEYDOWN: return onKey(ea);
    case GEA::MOVE: onMove(ea, camera); return false;
    // OSG's Win32 window reports a quick second press as DOUBLECLICK.
    case GEA::DOUBLECLICK: return onPush(ea, camera, true);
    case GEA::PUSH: return onPush(ea, camera, false);
    case GEA::DRAG: return onDrag(ea, camera);
    case GEA::RELEASE: return onRelease(ea, camera);
    default: return false;
    }
}

// Keys: Ctrl+Z / Ctrl+Y (Undo / Redo), Esc (drops what is in progress; with nothing in progress it is left
// for FlightCore), Enter (finishes a line or polygon), Backspace (removes its last point), Delete (Select:
// deletes the selected edit). Returns true when the key was used.
bool TerrainEditHandler::onKey(const osgGA::GUIEventAdapter& ea) {
    using GEA = osgGA::GUIEventAdapter;
    const int key = ea.getKey();
    const bool ctrl = (ea.getModKeyMask() & GEA::MODKEY_CTRL) != 0;
    // With Ctrl held, Windows reports the control character (Ctrl+Z is 26, Ctrl+Y is 25) rather than the letter.
    if (ctrl && (key == 'z' || key == 'Z' || key == 26)) {
        send_(makeTerrainKey("Undo"));
        return true;
    }
    if (ctrl && (key == 'y' || key == 'Y' || key == 25)) {
        send_(makeTerrainKey("Redo"));
        return true;
    }
    const bool shape = ui_.gesture == "line" || ui_.gesture == "polygon";
    if (key == GEA::KEY_Escape) {
        if (mode_ == Mode::None && points_.empty()) return false;
        spdlog::info("terrain gesture cancelled: Esc");
        resetGesture();
        return true;
    }
    if ((key == GEA::KEY_Return || key == GEA::KEY_KP_Enter) && shape && !points_.empty()) {
        finishPending();  // too few points: they stay, and the key is still used
        return true;
    }
    if (key == GEA::KEY_BackSpace && shape && !points_.empty()) {
        points_.pop_back();
        updateProgress(false);
        return true;
    }
    if (key == GEA::KEY_Delete && ui_.gesture == "select" && anySelected()) {
        send_(makeTerrainKey("Delete"));
        return true;
    }
    return false;
}

// The mouse moved with no button down: the brush circle and the line/polygon rubber band follow it. Never
// uses the event.
void TerrainEditHandler::onMove(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera) {
    const bool brush = ui_.gesture == "brush";
    const bool shape = (ui_.gesture == "line" || ui_.gesture == "polygon") && !points_.empty();
    if (!brush && !shape) return;
    double x, y;
    windowPixel(ea, camera, x, y);
    if (haveCursor_ && std::hypot(x - lastX_, y - lastY_) < kCursorStepPx) return;
    lastX_ = x;
    lastY_ = y;
    LatLon at;
    haveCursor_ = groundAt(camera, x, y, at);
    if (haveCursor_) cursor_ = at;
    if (brush) moveCircle(haveCursor_, at[0], at[1]);
    if (shape) updateProgress(true);
}

// A left press (or the second press of a double click). Brush and a handle in Select start a gesture that
// uses the press; so does the second press of a double click (it finishes a line or polygon, or places one
// more click-tool edit) - a plain click is taken on release and the press goes on to the camera, so a drag
// from it still orbits. Any other button is left to the camera unless a gesture of ours is running.
bool TerrainEditHandler::onPush(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera, bool doubleClick) {
    using GEA = osgGA::GUIEventAdapter;
    if (ea.getButton() != GEA::LEFT_MOUSE_BUTTON) return mode_ != Mode::None || swallowing_;
    swallowing_ = false;
    pressed_ = true;
    moved_ = false;
    pressX_ = ea.getX();
    pressY_ = ea.getY();
    pendingId_.clear();
    double x, y;
    windowPixel(ea, camera, x, y);
    const std::string& gesture = ui_.gesture;
    if (gesture == "brush") {
        LatLon at;
        if (!groundAt(camera, x, y, at)) return false;  // over the sky: the camera may have it
        mode_ = Mode::Brush;
        points_ = {at};
        lastX_ = x;
        lastY_ = y;
        moveCircle(true, at[0], at[1]);
        return true;
    }
    if (gesture == "select") {
        Hit hit = hitTest(camera, x, y);
        if (!hit.handleId.empty()) {
            for (const Outline& outline : ui_.outlines) {
                if (outline.id == hit.handleId) dragFrom_ = outline.handle;
            }
            mode_ = Mode::Handle;
            dragId_ = hit.handleId;
            dragStart_ = hit.at;
            haveDragNow_ = false;
            return true;
        }
        pendingId_ = hit.lineId;  // selected on release if this stays a click; the camera sees the press
        return false;
    }
    if (doubleClick) {
        if (gesture == "line" || gesture == "polygon") {
            finishPending();
            mode_ = Mode::Finish;
        } else {
            mode_ = Mode::Click;  // another quick click: placed on release like a plain one
        }
        return true;
    }
    return false;
}

// A drag with the left button: records brush points, moves a handle's outline; otherwise the camera's.
bool TerrainEditHandler::onDrag(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera) {
    if (pressed_ && !moved_ && std::hypot(ea.getX() - pressX_, ea.getY() - pressY_) >= kClickTolerancePx) moved_ = true;
    if (swallowing_) return true;  // a cancelled gesture's drag: keep it from the camera
    if (mode_ == Mode::None) return false;
    if (mode_ == Mode::Click || mode_ == Mode::Finish) return true;
    double x, y;
    windowPixel(ea, camera, x, y);
    LatLon at{0, 0};
    if (mode_ == Mode::Brush) {
        if (std::hypot(x - lastX_, y - lastY_) < kBrushStepPx) return true;
        const bool over = groundAt(camera, x, y, at);
        moveCircle(over, at[0], at[1]);
        if (over && points_.size() < kMaxGesturePoints) {
            points_.push_back(at);
            lastX_ = x;
            lastY_ = y;
            updateProgress(false);
        }
        return true;
    }
    // Handle: the outline follows the mouse by the ground shift since the press.
    if (!moved_) return true;
    haveDragNow_ = groundAt(camera, x, y, at);
    if (haveDragNow_) {
        dragNow_ = at;
        showDrag(at[0] - dragStart_[0], at[1] - dragStart_[1]);
    }
    return true;
}

// The left button released: sends the finished brush stroke, handle move or click; the camera gets a plain
// release back (a click in Select that hit an outline selects it; on empty ground it clears the selection).
bool TerrainEditHandler::onRelease(const osgGA::GUIEventAdapter& ea, const osg::Camera* camera) {
    using GEA = osgGA::GUIEventAdapter;
    const bool active = mode_ != Mode::None || swallowing_;
    if (ea.getButton() != GEA::LEFT_MOUSE_BUTTON) return active;  // another button: not ours
    const bool wasPressed = pressed_;
    pressed_ = false;
    if (swallowing_) {  // the end of a cancelled gesture: send nothing
        swallowing_ = false;
        return true;
    }
    const Mode mode = mode_;
    mode_ = Mode::None;
    double x, y;
    windowPixel(ea, camera, x, y);
    LatLon at{0, 0};
    switch (mode) {
    case Mode::Brush:
        circle_->setNodeMask(0u);
        progressRoot_->removeChildren(0, progressRoot_->getNumChildren());
        if (!points_.empty()) send_(makeTerrainGesture("brush", points_));
        points_.clear();
        return true;
    case Mode::Handle:
        hideDrag();
        if (moved_ && haveDragNow_) {
            send_(makeTerrainMove(dragId_, dragFrom_, {dragFrom_[0] + dragNow_[0] - dragStart_[0],
                                                       dragFrom_[1] + dragNow_[1] - dragStart_[1]}));
        } else if (!moved_) {
            send_(makeTerrainSelect(dragId_));
        }
        return true;
    case Mode::Click:
        if (!moved_ && groundAt(camera, x, y, at)) send_(makeTerrainGesture("click", {at}));
        return true;
    case Mode::Finish:
        return true;
    case Mode::None:
        break;
    }
    if (!wasPressed || moved_) return false;  // a drag: the camera's
    const std::string& gesture = ui_.gesture;
    if (gesture == "select") {
        if (!pendingId_.empty()) {
            send_(makeTerrainSelect(pendingId_));
        } else if (anySelected()) {
            send_(makeTerrainSelect(std::nullopt));
        }
    } else if (groundAt(camera, x, y, at)) {
        if (gesture == "click") {
            send_(makeTerrainGesture("click", {at}));
        } else if (points_.size() < kMaxGesturePoints) {  // line or polygon
            points_.push_back(at);
            cursor_ = at;
            haveCursor_ = true;
            updateProgress(true);
        }
    }
    return false;
}

}  // namespace fc3d
