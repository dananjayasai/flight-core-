// The FlightCore <-> viewer protocol: one JSON object per line over
// 127.0.0.1. parseLine turns a received line into one typed message (or
// refuses it with a reason naming the field); the make* functions build
// the lines the viewer sends. Field names are documented in the E1 plan,
// Task 2, and mirrored by fgcore/view3d/scene_feed.py.
#pragma once
#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <utility>
#include <variant>
#include <vector>

namespace fc3d {

// A model file plus the offsets from its FlightGear XML wrapper (metres
// and degrees, in the model's own frame).
struct ModelRef {
    std::string path;
    double x_m = 0, y_m = 0, z_m = 0, heading_deg = 0, pitch_deg = 0, roll_deg = 0;
};

// One SUT or emitter in a scene. Moving kinds (sut, aircraft) have no
// position here; their positions come in state messages.
struct SceneObject {
    std::string id, kind, name;
    std::optional<double> lat, lon, alt_m;
    double mast_height_m = 0, facing_deg = 0;
    std::optional<double> range_m;
    std::optional<ModelRef> model;
    bool editable = false;
    // E3: the encoded body masks of this platform's attachments, (attachment_id, base64 bits);
    // decodeBodyMask (masks.h) unpacks the bits. Empty when the scene has none.
    std::vector<std::pair<int, std::string>> body_masks;
    // Group B per-object graphics, all optional (missing = today's look):
    // colour "#rrggbb" ("" = the kind colour); visible false hides the object,
    // its label, contours and route; label replaces the name as label text
    // ("" = no label); contours_m are extra rings (at most kMaxContours) with
    // a distance label and N/E/S/W ticks unless switched off.
    std::string colour;
    bool visible = true;
    std::optional<std::string> label;
    std::vector<double> contours_m;
    bool contour_labels = true, contour_ticks = true;
    // Group D2: which of the scene's fonts the label uses ("small", "medium" or "large"); its contour
    // labels use one size smaller.
    std::string label_font = "medium";
};

// The most contours drawn per object (FlightCore sends at most 10 too).
constexpr size_t kMaxContours = 10;

struct RoutePoint { double lat = 0, lon = 0, alt_m = 0; };
// colour "" and width 0 mean the owner's colour and the usual 2 px line.
struct Route { std::string owner_id; std::vector<RoutePoint> points; std::string colour; double width = 0; };

// The toolbar's layer toggles. rings is "off", "ring" or "dome". The E3 four (terrain fence,
// viewshed, beams cut at terrain, access lines coloured by reason) are optional in the message, so an
// E1 scene without them parses with these defaults.
struct Layers {
    bool beams = true, access = true;
    std::string rings = "off";
    bool trails = true, routes = true, labels = true, edit = false;
    bool fence = false, viewshed = false, cut_beams = true, access_reasons = true;
};

// Group D2 label fonts (Scenario Properties > 3D Graphics > Fonts): a font file on disk ("" =
// osgEarth's own default font) and its size in screen pixels.
struct FontSpec {
    std::string file;
    double size_px = 14;
};
// The scene's three label fonts and the label outline: "none", "thin" or "thick", in outline_colour
// ("#rrggbb"). A scene without fonts keeps these defaults (today's 12/14/20 px with a black halo).
struct LabelFonts {
    FontSpec small{"", 12}, medium{"", 14}, large{"", 20};
    std::string outline = "thin", outline_colour = "#000000";
};
// The font of a size name ("small", "medium", "large"; anything else is medium).
const FontSpec& fontOf(const LabelFonts& fonts, const std::string& size);
// The size one step smaller: "large" -> "medium", "medium" and "small" -> "small".
std::string smallerFont(const std::string& size);
// Everything a label's look depends on, as one string: equal keys mean equal looks.
std::string fontsKey(const LabelFonts& fonts);

struct SceneMsg {
    std::vector<SceneObject> objects;
    std::vector<Route> routes;
    std::string basemap, labels_dir;  // empty when null
    Layers layers;
    double trail_seconds = 300;
    LabelFonts fonts;
    // Group E: the route points the user may drag in Edit mode (owner_id, then the points at their
    // altitudes above sea level; "sut": its start point, then its waypoints), and the units ("ft" or "m")
    // a dragged height is shown in: air for flight altitudes, ground for antenna heights.
    std::vector<Route> handles;
    std::string air_unit = "ft", ground_unit = "m";
};

struct MovingPose {
    std::string id;
    double lat = 0, lon = 0, alt_m = 0, heading_deg = 0, pitch_deg = 0, roll_deg = 0;
};

// One radar/sensor volume this tick: a "cone" (elliptical, centred on
// az/el) or a "sector" (az +-half_az by el +-half_el, the volume a sector
// or scan covers). faint marks coverage drawn lighter.
struct Beam {
    std::string owner_id;
    int attachment_id = 0;
    std::string shape;
    bool faint = false;
    double az_deg = 0, half_az_deg = 0, el_deg = 0, half_el_deg = 0, range_m = 0;
    std::array<float, 3> colour{1.0f, 1.0f, 1.0f};
};

struct Access {
    std::string emitter_id;
    std::optional<int> attachment_id;
    std::string target_id;
    bool detected = false;
    std::optional<double> pd;
    // E3: why: "detected", "terrain", "body", "range", "sector" or "other" (default: "detected" when
    // detected, else "other"), and the blocking ridge point (lat, lon, alt_m) when terrain blocked it.
    std::string reason = "detected";
    std::optional<std::array<double, 3>> ridge;
};

struct StateMsg {
    double t = 0;
    std::vector<MovingPose> moving;
    std::vector<Beam> beams;
    std::vector<Access> access;
};

// mode is "follow_sut", "look_at" (uses id) or "pose" (uses the numbers).
struct CameraMsg {
    std::string mode, id;
    double lat = 0, lon = 0, alt_m = 0, heading_deg = 0, pitch_deg = -45, range_m = 10000;
};

// One ground emitter's horizon table and viewshed choice (E3 "masks" message).
struct MaskEntry {
    std::string id, file, mode;  // mode: "sut", "msl" or "agl"
    bool on = false;
    double height_m = 0, range_m = 0;
};
struct MasksMsg { std::vector<MaskEntry> emitters; };

// E2: the terrain layers to show (see terrain_layer.h). imports top first.
struct ImportRef { std::string id; std::vector<std::string> files; };
struct TileRef { std::string file; int ti = 0, tj = 0; };
struct TerrainMsg {
    std::vector<ImportRef> imports;
    std::vector<TileRef> tiles;
    std::optional<std::array<double, 4>> changed;  // west, south, east, north; nothing = redraw everything
};

// E2 task 10: the Terrain Editor's state for the 3D View ("terrain_ui"). While active the viewer runs the
// edit gestures and draws the outlines. gesture is "click", "line", "polygon", "brush" or "select";
// radius_m sizes the brush circle. Each outline is one edit: its id and name, whether it is selected, its
// move handle and its lines (lat/lon points; closed lines are not repeated at the end).
using LatLon = std::array<double, 2>;  // lat, lon in degrees
struct OutlineLine {
    bool closed = false;
    std::vector<LatLon> points;
    bool operator==(const OutlineLine& o) const { return closed == o.closed && points == o.points; }
};
struct Outline {
    std::string id, name;
    bool selected = false;
    LatLon handle{0, 0};
    std::vector<OutlineLine> lines;
    bool operator==(const Outline& o) const {
        return id == o.id && name == o.name && selected == o.selected && handle == o.handle && lines == o.lines;
    }
};
struct TerrainUiMsg {
    bool active = false;
    std::string gesture = "select";
    double radius_m = 0;
    std::vector<Outline> outlines;
};
// The most a terrain_ui or terrain_gesture message may carry (spec 8.1); the sender thins to fit.
constexpr size_t kMaxGesturePoints = 2000, kMaxOutlines = 500, kMaxLinePoints = 2000;

struct VisibleMsg { bool value = true; };
struct StandaloneMsg {};
struct QuitMsg {};

using Incoming = std::variant<SceneMsg, StateMsg, CameraMsg, VisibleMsg, StandaloneMsg, QuitMsg, MasksMsg, TerrainMsg, TerrainUiMsg>;

// Parses one received line. Returns the message, or nothing with error set
// ("bad JSON: ...", "unknown type 'x'", "scene.objects[2].kind: missing",
// "state.moving[0].lat: out of range"). Nothing half-parsed is returned.
std::optional<Incoming> parseLine(const std::string& line, std::string& error);

// True when both are empty, or both name the same path with the same offsets.
bool sameModel(const std::optional<ModelRef>& a, const std::optional<ModelRef>& b);

// Outgoing lines, without the trailing newline (Link::send adds it).
std::string makeReady(const std::string& token, std::uint64_t hwnd, const std::string& version);
std::string makeSelected(const std::string& id);
std::string makeEditPosition(const std::string& id, double lat, double lon);
std::string makeEditFacing(const std::string& id, double facing_deg);
// Group E. A route handle: its owner and index (scene handles numbering). A route leg: the owner, the index
// of the handle the leg starts at, and the point on the leg nearest the click.
struct RouteRef { std::string owner; int index = 0; };
struct LegRef { std::string owner; int after = 0; double lat = 0, lon = 0; };
// A right-click: the screen pixel (for the menu), the object, route handle or leg under it (each JSON null
// when there is none) and the ground point under it (null over the sky).
std::string makeContext(int screen_x, int screen_y, const std::optional<std::string>& object_id,
                        const std::optional<RouteRef>& route, const std::optional<LegRef>& leg,
                        const std::optional<LatLon>& ground);
// A double-click on an object: open its Properties window.
std::string makeOpenProperties(const std::string& id);
// An aircraft dragged from one ground point to another (its whole planned path moves by as much).
std::string makeEditOffset(const std::string& id, const LatLon& from, const LatLon& to);
// A Shift+drag of an object: how far up (negative: down) its antenna or flight path went.
std::string makeEditAltDelta(const std::string& id, double delta_m);
// A route handle dragged over the ground, or Shift+dragged to a new altitude above sea level.
std::string makeRoutePoint(const std::string& owner, int index, double lat, double lon);
std::string makeRoutePointAlt(const std::string& owner, int index, double alt_m);
std::string makeKey(const std::string& key);
// E2 task 10: the terrain tools' messages to FlightCore. tool is "click", "line", "polygon" or "brush";
// makeTerrainSelect with no id says "nothing selected" (JSON null); key is "Delete", "Undo" or "Redo".
std::string makeTerrainGesture(const std::string& tool, const std::vector<LatLon>& points);
std::string makeTerrainSelect(const std::optional<std::string>& id);
std::string makeTerrainMove(const std::string& id, const LatLon& from, const LatLon& to);
std::string makeTerrainKey(const std::string& key);
std::string makeCameraPose(double lat, double lon, double alt_m, double heading_deg, double pitch_deg, double range_m);

}  // namespace fc3d
