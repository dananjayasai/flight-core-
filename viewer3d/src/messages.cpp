// See messages.h. Parsing uses nlohmann::json; every field read goes
// through the small helpers below, which throw FieldError naming the full
// path (e.g. "scene.objects[2].kind"), so parseLine reports exactly which
// field was wrong.
#include "messages.h"

#include <cmath>
#include <stdexcept>

#include <nlohmann/json.hpp>

namespace fc3d {

using nlohmann::json;

namespace {

// Thrown by the helpers; parseLine turns it into the error text.
struct FieldError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

// The JSON value at j[key]; throws "<where>.<key>: missing" if absent.
const json& field(const json& j, const char* key, const std::string& where) {
    auto it = j.find(key);
    if (it == j.end()) throw FieldError(where + "." + key + ": missing");
    return *it;
}

// A finite number at j[key].
double num(const json& j, const char* key, const std::string& where) {
    const json& v = field(j, key, where);
    if (!v.is_number()) throw FieldError(where + "." + key + ": not a number");
    double d = v.get<double>();
    if (!std::isfinite(d)) throw FieldError(where + "." + key + ": not finite");
    return d;
}

// A number or null at j[key] (a missing key counts as null).
std::optional<double> optNum(const json& j, const char* key, const std::string& where) {
    auto it = j.find(key);
    if (it == j.end() || it->is_null()) return std::nullopt;
    return num(j, key, where);
}

// A string at j[key].
std::string str(const json& j, const char* key, const std::string& where) {
    const json& v = field(j, key, where);
    if (!v.is_string()) throw FieldError(where + "." + key + ": not a string");
    return v.get<std::string>();
}

// A string or null at j[key]; null and missing give "".
std::string optStr(const json& j, const char* key, const std::string& where) {
    auto it = j.find(key);
    if (it == j.end() || it->is_null()) return "";
    return str(j, key, where);
}

// A boolean at j[key].
bool boolean(const json& j, const char* key, const std::string& where) {
    const json& v = field(j, key, where);
    if (!v.is_boolean()) throw FieldError(where + "." + key + ": not true/false");
    return v.get<bool>();
}

// A boolean at j[key], or fallback when the key is missing (E3 additions to older messages).
bool optBoolean(const json& j, const char* key, const std::string& where, bool fallback) {
    return j.contains(key) ? boolean(j, key, where) : fallback;
}

// The array at j[key].
const json& array(const json& j, const char* key, const std::string& where) {
    const json& v = field(j, key, where);
    if (!v.is_array()) throw FieldError(where + "." + key + ": not a list");
    return v;
}

// A "#rrggbb" colour at j[key], or "" when it is missing or isn't one: a bad
// colour is ignored (the object keeps today's colour), not an error.
std::string optColour(const json& j, const char* key) {
    auto it = j.find(key);
    if (it == j.end() || !it->is_string()) return "";
    std::string s = it->get<std::string>();
    bool hex = s.size() == 7 && s[0] == '#' && s.find_first_not_of("0123456789abcdefABCDEF", 1) == std::string::npos;
    return hex ? s : "";
}

// Checks a latitude/longitude pair is on the Earth.
void checkLatLon(double lat, double lon, const std::string& where) {
    if (lat < -90.0 || lat > 90.0) throw FieldError(where + ".lat: out of range");
    if (lon < -180.0 || lon > 180.0) throw FieldError(where + ".lon: out of range");
}

// The "scene" message: objects, routes, imagery folders, layers, trail length.
SceneMsg parseScene(const json& j) {
    SceneMsg scene;
    const json& objects = array(j, "objects", "scene");
    for (size_t i = 0; i < objects.size(); ++i) {
        std::string where = "scene.objects[" + std::to_string(i) + "]";
        const json& o = objects[i];
        SceneObject obj;
        obj.id = str(o, "id", where);
        obj.kind = str(o, "kind", where);
        if (obj.kind != "sut" && obj.kind != "facility" && obj.kind != "aircraft" && obj.kind != "marine" &&
            obj.kind != "ship") {
            throw FieldError(where + ".kind: unknown '" + obj.kind + "'");
        }
        obj.name = str(o, "name", where);
        obj.lat = optNum(o, "lat", where);
        obj.lon = optNum(o, "lon", where);
        obj.alt_m = optNum(o, "alt_m", where);
        bool moving = obj.kind == "sut" || obj.kind == "aircraft";
        if (!moving) {
            if (!obj.lat || !obj.lon) throw FieldError(where + ".lat: missing for a ground object");
            checkLatLon(*obj.lat, *obj.lon, where);
        }
        obj.mast_height_m = num(o, "mast_height_m", where);
        obj.facing_deg = num(o, "facing_deg", where);
        obj.range_m = optNum(o, "range_m", where);
        const json& model = field(o, "model", where);
        if (!model.is_null()) {
            std::string mw = where + ".model";
            ModelRef ref;
            ref.path = str(model, "path", mw);
            ref.x_m = num(model, "x_m", mw);
            ref.y_m = num(model, "y_m", mw);
            ref.z_m = num(model, "z_m", mw);
            ref.heading_deg = num(model, "heading_deg", mw);
            ref.pitch_deg = num(model, "pitch_deg", mw);
            ref.roll_deg = num(model, "roll_deg", mw);
            obj.model = ref;
        }
        obj.editable = boolean(o, "editable", where);
        if (o.contains("body_masks")) {
            const json& masks = array(o, "body_masks", where);
            for (size_t k = 0; k < masks.size(); ++k) {
                std::string mw = where + ".body_masks[" + std::to_string(k) + "]";
                obj.body_masks.emplace_back(static_cast<int>(num(masks[k], "attachment_id", mw)),
                                            str(masks[k], "bits", mw));
            }
        }
        // Group B graphics: lenient, since they only change the look.
        obj.colour = optColour(o, "colour");
        obj.visible = optBoolean(o, "visible", where, true);
        if (o.contains("label") && o["label"].is_string()) obj.label = o["label"].get<std::string>();
        if (o.contains("contours_m") && o["contours_m"].is_array()) {
            // Keeps finite distances from 1 m to 5,000 km, at most kMaxContours of them.
            for (const json& d : o["contours_m"]) {
                if (obj.contours_m.size() >= kMaxContours) break;
                if (d.is_number() && std::isfinite(d.get<double>()) && d.get<double>() >= 1.0 &&
                    d.get<double>() <= 5.0e6) {
                    obj.contours_m.push_back(d.get<double>());
                }
            }
        }
        obj.contour_labels = optBoolean(o, "contour_labels", where, true);
        obj.contour_ticks = optBoolean(o, "contour_ticks", where, true);
        // Group D2 label font: lenient, an unknown size keeps Medium.
        if (o.contains("label_font") && o["label_font"].is_string()) {
            std::string size = o["label_font"].get<std::string>();
            if (size == "small" || size == "large") obj.label_font = size;
        }
        scene.objects.push_back(std::move(obj));
    }
    const json& routes = array(j, "routes", "scene");
    for (size_t i = 0; i < routes.size(); ++i) {
        std::string where = "scene.routes[" + std::to_string(i) + "]";
        Route route;
        route.owner_id = str(routes[i], "owner_id", where);
        const json& points = array(routes[i], "points", where);
        for (size_t k = 0; k < points.size(); ++k) {
            std::string pw = where + ".points[" + std::to_string(k) + "]";
            RoutePoint p{num(points[k], "lat", pw), num(points[k], "lon", pw), num(points[k], "alt_m", pw)};
            checkLatLon(p.lat, p.lon, pw);
            route.points.push_back(p);
        }
        route.colour = optColour(routes[i], "colour");
        // A width outside 1-5 px is ignored (the usual 2 px line).
        std::optional<double> width = routes[i].contains("width") && routes[i]["width"].is_number()
                                          ? std::optional<double>(routes[i]["width"].get<double>()) : std::nullopt;
        if (width && *width >= 1.0 && *width <= 5.0) route.width = *width;
        scene.routes.push_back(std::move(route));
    }
    // Group E route handles: optional (an older FlightCore sends none), checked like routes when present.
    if (j.contains("route_handles") && j["route_handles"].is_array()) {
        const json& handles = j["route_handles"];
        for (size_t i = 0; i < handles.size(); ++i) {
            std::string where = "scene.route_handles[" + std::to_string(i) + "]";
            Route handle;
            handle.owner_id = str(handles[i], "owner", where);
            const json& points = array(handles[i], "points", where);
            for (size_t k = 0; k < points.size(); ++k) {
                std::string pw = where + ".points[" + std::to_string(k) + "]";
                RoutePoint p{num(points[k], "lat", pw), num(points[k], "lon", pw), num(points[k], "alt_m", pw)};
                checkLatLon(p.lat, p.lon, pw);
                handle.points.push_back(p);
            }
            scene.handles.push_back(std::move(handle));
        }
    }
    // Group E units: lenient, anything but "ft" or "m" keeps the default.
    if (j.contains("units") && j["units"].is_object()) {
        const json& units = j["units"];
        for (auto [key, target] : {std::pair<const char*, std::string*>{"air", &scene.air_unit},
                                   std::pair<const char*, std::string*>{"ground", &scene.ground_unit}}) {
            if (units.contains(key) && units[key].is_string() &&
                (units[key].get<std::string>() == "ft" || units[key].get<std::string>() == "m")) {
                *target = units[key].get<std::string>();
            }
        }
    }
    scene.basemap = optStr(j, "basemap", "scene");
    scene.labels_dir = optStr(j, "labels_dir", "scene");
    const json& layers = field(j, "layers", "scene");
    scene.layers.beams = boolean(layers, "beams", "scene.layers");
    scene.layers.access = boolean(layers, "access", "scene.layers");
    scene.layers.rings = str(layers, "rings", "scene.layers");
    if (scene.layers.rings != "off" && scene.layers.rings != "ring" && scene.layers.rings != "dome") {
        throw FieldError("scene.layers.rings: unknown '" + scene.layers.rings + "'");
    }
    scene.layers.trails = boolean(layers, "trails", "scene.layers");
    scene.layers.routes = boolean(layers, "routes", "scene.layers");
    scene.layers.labels = boolean(layers, "labels", "scene.layers");
    scene.layers.edit = boolean(layers, "edit", "scene.layers");
    scene.layers.fence = optBoolean(layers, "fence", "scene.layers", false);
    scene.layers.viewshed = optBoolean(layers, "viewshed", "scene.layers", false);
    scene.layers.cut_beams = optBoolean(layers, "cut_beams", "scene.layers", true);
    scene.layers.access_reasons = optBoolean(layers, "access_reasons", "scene.layers", true);
    scene.trail_seconds = num(j, "trail_seconds", "scene");
    // Group D2 fonts and outline: lenient (a missing or odd value keeps its default), since they only
    // change the look. A size outside 4-200 px is ignored.
    if (j.contains("fonts") && j["fonts"].is_object()) {
        const json& fonts = j["fonts"];
        const std::pair<const char*, FontSpec*> sizes[] = {
            {"small", &scene.fonts.small}, {"medium", &scene.fonts.medium}, {"large", &scene.fonts.large}};
        for (const auto& [name, spec] : sizes) {
            if (!fonts.contains(name) || !fonts[name].is_object()) continue;
            const json& f = fonts[name];
            if (f.contains("file") && f["file"].is_string()) spec->file = f["file"].get<std::string>();
            if (f.contains("size_px") && f["size_px"].is_number()) {
                double px = f["size_px"].get<double>();
                if (std::isfinite(px) && px >= 4.0 && px <= 200.0) spec->size_px = px;
            }
        }
    }
    if (j.contains("outline") && j["outline"].is_object()) {
        const json& outline = j["outline"];
        if (outline.contains("style") && outline["style"].is_string()) {
            std::string style = outline["style"].get<std::string>();
            if (style == "none" || style == "thin" || style == "thick") scene.fonts.outline = style;
        }
        std::string colour = optColour(outline, "colour");
        if (!colour.empty()) scene.fonts.outline_colour = colour;
    }
    return scene;
}

// The "state" message: moving poses, beam volumes, access results.
StateMsg parseState(const json& j) {
    StateMsg state;
    state.t = num(j, "t", "state");
    const json& moving = array(j, "moving", "state");
    for (size_t i = 0; i < moving.size(); ++i) {
        std::string where = "state.moving[" + std::to_string(i) + "]";
        const json& m = moving[i];
        MovingPose p;
        p.id = str(m, "id", where);
        p.lat = num(m, "lat", where);
        p.lon = num(m, "lon", where);
        checkLatLon(p.lat, p.lon, where);
        p.alt_m = num(m, "alt_m", where);
        p.heading_deg = num(m, "heading_deg", where);
        p.pitch_deg = num(m, "pitch_deg", where);
        p.roll_deg = num(m, "roll_deg", where);
        state.moving.push_back(p);
    }
    const json& beams = array(j, "beams", "state");
    for (size_t i = 0; i < beams.size(); ++i) {
        std::string where = "state.beams[" + std::to_string(i) + "]";
        const json& b = beams[i];
        Beam beam;
        beam.owner_id = str(b, "owner_id", where);
        beam.attachment_id = static_cast<int>(num(b, "attachment_id", where));
        beam.shape = str(b, "shape", where);
        if (beam.shape != "cone" && beam.shape != "sector") throw FieldError(where + ".shape: unknown '" + beam.shape + "'");
        beam.faint = boolean(b, "faint", where);
        beam.az_deg = num(b, "az_deg", where);
        beam.half_az_deg = num(b, "half_az_deg", where);
        beam.el_deg = num(b, "el_deg", where);
        beam.half_el_deg = num(b, "half_el_deg", where);
        beam.range_m = num(b, "range_m", where);
        const json& colour = array(b, "colour", where);
        if (colour.size() != 3) throw FieldError(where + ".colour: needs 3 numbers");
        for (int c = 0; c < 3; ++c) {
            if (!colour[c].is_number()) throw FieldError(where + ".colour: not a number");
            beam.colour[c] = colour[c].get<float>();
        }
        state.beams.push_back(beam);
    }
    const json& access = array(j, "access", "state");
    for (size_t i = 0; i < access.size(); ++i) {
        std::string where = "state.access[" + std::to_string(i) + "]";
        const json& a = access[i];
        Access entry;
        entry.emitter_id = str(a, "emitter_id", where);
        if (auto id = optNum(a, "attachment_id", where)) entry.attachment_id = static_cast<int>(*id);
        entry.target_id = str(a, "target_id", where);
        entry.detected = boolean(a, "detected", where);
        entry.pd = optNum(a, "pd", where);
        entry.reason = optStr(a, "reason", where);
        if (entry.reason.empty()) entry.reason = entry.detected ? "detected" : "other";
        if (entry.reason != "detected" && entry.reason != "terrain" && entry.reason != "body" &&
            entry.reason != "range" && entry.reason != "sector" && entry.reason != "other") {
            throw FieldError(where + ".reason: unknown '" + entry.reason + "'");
        }
        auto ridge = a.find("ridge");
        if (ridge != a.end() && !ridge->is_null()) {
            std::string rw = where + ".ridge";
            if (!ridge->is_object()) throw FieldError(rw + ": not an object");
            std::array<double, 3> point{num(*ridge, "lat", rw), num(*ridge, "lon", rw), num(*ridge, "alt_m", rw)};
            checkLatLon(point[0], point[1], rw);
            entry.ridge = point;
        }
        state.access.push_back(entry);
    }
    return state;
}

// The "masks" message: one entry per ground emitter with a horizon table, its file and viewshed choice.
MasksMsg parseMasks(const json& j) {
    MasksMsg masks;
    const json& emitters = array(j, "emitters", "masks");
    for (size_t i = 0; i < emitters.size(); ++i) {
        std::string where = "masks.emitters[" + std::to_string(i) + "]";
        const json& e = emitters[i];
        MaskEntry entry;
        entry.id = str(e, "id", where);
        entry.file = str(e, "file", where);
        std::string vw = where + ".viewshed";
        const json& vs = field(e, "viewshed", where);
        if (!vs.is_object()) throw FieldError(vw + ": not an object");
        entry.on = boolean(vs, "on", vw);
        entry.mode = str(vs, "mode", vw);
        if (entry.mode != "sut" && entry.mode != "msl" && entry.mode != "agl") {
            throw FieldError(vw + ".mode: unknown '" + entry.mode + "'");
        }
        entry.height_m = num(vs, "height_m", vw);
        entry.range_m = num(vs, "range_m", vw);
        masks.emitters.push_back(std::move(entry));
    }
    return masks;
}

// An integer at j[key] within [lo, hi].
int integer(const json& j, const char* key, const std::string& where, int lo, int hi) {
    const json& v = field(j, key, where);
    if (!v.is_number_integer()) throw FieldError(where + "." + key + ": not an integer");
    long long n = v.get<long long>();
    if (n < lo || n > hi) throw FieldError(where + "." + key + ": out of range");
    return static_cast<int>(n);
}

// The "terrain" message (E2): the imports (top first), the baked edit tiles and the redraw bounds.
TerrainMsg parseTerrain(const json& j) {
    TerrainMsg terrain;
    const json& imports = array(j, "imports", "terrain");
    for (size_t i = 0; i < imports.size(); ++i) {
        std::string where = "terrain.imports[" + std::to_string(i) + "]";
        ImportRef ref;
        ref.id = str(imports[i], "id", where);
        const json& files = array(imports[i], "files", where);
        if (files.empty()) throw FieldError(where + ".files: empty");
        for (size_t k = 0; k < files.size(); ++k) {
            if (!files[k].is_string() || files[k].get<std::string>().empty()) {
                throw FieldError(where + ".files[" + std::to_string(k) + "]: not a path");
            }
            ref.files.push_back(files[k].get<std::string>());
        }
        terrain.imports.push_back(std::move(ref));
    }
    const json& tiles = array(j, "tiles", "terrain");
    for (size_t i = 0; i < tiles.size(); ++i) {
        std::string where = "terrain.tiles[" + std::to_string(i) + "]";
        TileRef tile;
        tile.file = str(tiles[i], "file", where);
        if (tile.file.empty()) throw FieldError(where + ".file: empty");
        tile.ti = integer(tiles[i], "ti", where, -1600, 1600);   // 0.05 degree tiles: lat -80..80
        tile.tj = integer(tiles[i], "tj", where, -3600, 3600);
        terrain.tiles.push_back(std::move(tile));
    }
    auto it = j.find("changed");
    if (it != j.end() && !it->is_null()) {
        if (!it->is_array() || it->size() != 4) throw FieldError("terrain.changed: needs 4 numbers");
        std::array<double, 4> box{};
        for (int k = 0; k < 4; ++k) {
            if (!(*it)[k].is_number()) throw FieldError("terrain.changed: not a number");
            box[k] = (*it)[k].get<double>();
            if (!std::isfinite(box[k])) throw FieldError("terrain.changed: not finite");
        }
        if (box[0] < -180 || box[2] > 180 || box[1] < -90 || box[3] > 90) throw FieldError("terrain.changed: out of range");
        if (!(box[0] < box[2]) || !(box[1] < box[3])) throw FieldError("terrain.changed: west/south must be below east/north");
        terrain.changed = box;
    }
    return terrain;
}

// A [lat, lon] pair at where, finite and on the Earth.
LatLon latLon(const json& v, const std::string& where) {
    if (!v.is_array() || v.size() != 2 || !v[0].is_number() || !v[1].is_number()) {
        throw FieldError(where + ": needs [lat, lon]");
    }
    LatLon p{v[0].get<double>(), v[1].get<double>()};
    if (!std::isfinite(p[0]) || !std::isfinite(p[1])) throw FieldError(where + ": not finite");
    if (p[0] < -90.0 || p[0] > 90.0) throw FieldError(where + ".lat: out of range");
    if (p[1] < -180.0 || p[1] > 180.0) throw FieldError(where + ".lon: out of range");
    return p;
}

// The "terrain_ui" message (E2 task 10): the panel's tool and the edits' outlines. Refuses an unknown
// gesture name, a negative radius, more than kMaxOutlines outlines or kMaxLinePoints points in a line.
TerrainUiMsg parseTerrainUi(const json& j) {
    TerrainUiMsg ui;
    ui.active = boolean(j, "active", "terrain_ui");
    const json& tool = field(j, "tool", "terrain_ui");
    if (!tool.is_object()) throw FieldError("terrain_ui.tool: not an object");
    ui.gesture = str(tool, "gesture", "terrain_ui.tool");
    if (ui.gesture != "click" && ui.gesture != "line" && ui.gesture != "polygon" && ui.gesture != "brush" &&
        ui.gesture != "select") {
        throw FieldError("terrain_ui.tool.gesture: unknown '" + ui.gesture + "'");
    }
    ui.radius_m = num(tool, "radius_m", "terrain_ui.tool");
    if (ui.radius_m < 0.0) throw FieldError("terrain_ui.tool.radius_m: out of range");
    const json& outlines = array(j, "outlines", "terrain_ui");
    if (outlines.size() > kMaxOutlines) throw FieldError("terrain_ui.outlines: too many");
    for (size_t i = 0; i < outlines.size(); ++i) {
        std::string where = "terrain_ui.outlines[" + std::to_string(i) + "]";
        const json& o = outlines[i];
        Outline outline;
        outline.id = str(o, "id", where);
        outline.name = str(o, "name", where);
        outline.selected = boolean(o, "selected", where);
        outline.handle = latLon(field(o, "handle", where), where + ".handle");
        const json& lines = array(o, "lines", where);
        for (size_t k = 0; k < lines.size(); ++k) {
            std::string lw = where + ".lines[" + std::to_string(k) + "]";
            OutlineLine line;
            line.closed = boolean(lines[k], "closed", lw);
            const json& points = array(lines[k], "points", lw);
            if (points.size() > kMaxLinePoints) throw FieldError(lw + ".points: too many");
            for (size_t m = 0; m < points.size(); ++m) {
                line.points.push_back(latLon(points[m], lw + ".points[" + std::to_string(m) + "]"));
            }
            outline.lines.push_back(std::move(line));
        }
        ui.outlines.push_back(std::move(outline));
    }
    return ui;
}

// The "camera" message; which fields are needed depends on the mode.
CameraMsg parseCamera(const json& j) {
    CameraMsg camera;
    camera.mode = str(j, "mode", "camera");
    if (camera.mode == "look_at") {
        camera.id = str(j, "id", "camera");
    } else if (camera.mode == "pose") {
        camera.lat = num(j, "lat", "camera");
        camera.lon = num(j, "lon", "camera");
        checkLatLon(camera.lat, camera.lon, "camera");
        camera.alt_m = num(j, "alt_m", "camera");
        camera.heading_deg = num(j, "heading_deg", "camera");
        camera.pitch_deg = num(j, "pitch_deg", "camera");
        camera.range_m = num(j, "range_m", "camera");
    } else if (camera.mode != "follow_sut") {
        throw FieldError("camera.mode: unknown '" + camera.mode + "'");
    }
    return camera;
}

}  // namespace

const FontSpec& fontOf(const LabelFonts& fonts, const std::string& size) {
    if (size == "small") return fonts.small;
    if (size == "large") return fonts.large;
    return fonts.medium;
}

std::string smallerFont(const std::string& size) { return size == "large" ? "medium" : "small"; }

std::string fontsKey(const LabelFonts& fonts) {
    std::string key = fonts.outline + " " + fonts.outline_colour;
    for (const FontSpec* spec : {&fonts.small, &fonts.medium, &fonts.large}) {
        key += "|" + spec->file + " " + std::to_string(spec->size_px);
    }
    return key;
}

std::optional<Incoming> parseLine(const std::string& line, std::string& error) {
    json j;
    try {
        j = json::parse(line);
    } catch (const json::parse_error& e) {
        error = std::string("bad JSON: ") + e.what();
        return std::nullopt;
    }
    try {
        if (!j.is_object()) throw FieldError("message: not an object");
        std::string type = str(j, "type", "message");
        if (type == "scene") return Incoming{parseScene(j)};
        if (type == "state") return Incoming{parseState(j)};
        if (type == "camera") return Incoming{parseCamera(j)};
        if (type == "terrain") return Incoming{parseTerrain(j)};
        if (type == "terrain_ui") return Incoming{parseTerrainUi(j)};
        if (type == "masks") return Incoming{parseMasks(j)};
        if (type == "visible") return Incoming{VisibleMsg{boolean(j, "value", "visible")}};
        if (type == "standalone") return Incoming{StandaloneMsg{}};
        if (type == "quit") return Incoming{QuitMsg{}};
        throw FieldError("unknown type '" + type + "'");
    } catch (const FieldError& e) {
        error = e.what();
    } catch (const json::exception& e) {
        error = std::string("bad value: ") + e.what();
    }
    return std::nullopt;
}

bool sameModel(const std::optional<ModelRef>& a, const std::optional<ModelRef>& b) {
    if (a.has_value() != b.has_value()) return false;
    if (!a) return true;
    return a->path == b->path && a->x_m == b->x_m && a->y_m == b->y_m && a->z_m == b->z_m &&
           a->heading_deg == b->heading_deg && a->pitch_deg == b->pitch_deg && a->roll_deg == b->roll_deg;
}

std::string makeReady(const std::string& token, std::uint64_t hwnd, const std::string& version) {
    return json{{"type", "ready"}, {"token", token}, {"hwnd", hwnd}, {"version", version}}.dump();
}

std::string makeSelected(const std::string& id) { return json{{"type", "selected"}, {"id", id}}.dump(); }

std::string makeEditPosition(const std::string& id, double lat, double lon) {
    return json{{"type", "edit"}, {"id", id}, {"lat", lat}, {"lon", lon}}.dump();
}

std::string makeEditFacing(const std::string& id, double facing_deg) {
    return json{{"type", "edit"}, {"id", id}, {"facing_deg", facing_deg}}.dump();
}

std::string makeContext(int screen_x, int screen_y, const std::optional<std::string>& object_id,
                        const std::optional<RouteRef>& route, const std::optional<LegRef>& leg,
                        const std::optional<LatLon>& ground) {
    json j{{"type", "context"}, {"screen_x", screen_x}, {"screen_y", screen_y}};
    j["object_id"] = object_id ? json(*object_id) : json(nullptr);
    j["route"] = route ? json{{"owner", route->owner}, {"index", route->index}} : json(nullptr);
    j["leg"] = leg ? json{{"owner", leg->owner}, {"after", leg->after}, {"lat", leg->lat}, {"lon", leg->lon}}
                   : json(nullptr);
    j["lat"] = ground ? json((*ground)[0]) : json(nullptr);
    j["lon"] = ground ? json((*ground)[1]) : json(nullptr);
    return j.dump();
}

std::string makeOpenProperties(const std::string& id) {
    return json{{"type", "open_properties"}, {"id", id}}.dump();
}

std::string makeEditOffset(const std::string& id, const LatLon& from, const LatLon& to) {
    return json{{"type", "edit"}, {"id", id}, {"from", {from[0], from[1]}}, {"to", {to[0], to[1]}}}.dump();
}

std::string makeEditAltDelta(const std::string& id, double delta_m) {
    return json{{"type", "edit"}, {"id", id}, {"alt_delta_m", delta_m}}.dump();
}

std::string makeRoutePoint(const std::string& owner, int index, double lat, double lon) {
    return json{{"type", "route_point"}, {"owner", owner}, {"index", index}, {"lat", lat}, {"lon", lon}}.dump();
}

std::string makeRoutePointAlt(const std::string& owner, int index, double alt_m) {
    return json{{"type", "route_point"}, {"owner", owner}, {"index", index}, {"alt_m", alt_m}}.dump();
}

std::string makeKey(const std::string& key) { return json{{"type", "key"}, {"key", key}}.dump(); }

std::string makeTerrainGesture(const std::string& tool, const std::vector<LatLon>& points) {
    json list = json::array();
    for (const LatLon& p : points) list.push_back(json::array({p[0], p[1]}));
    return json{{"type", "terrain_gesture"}, {"tool", tool}, {"points", list}}.dump();
}

std::string makeTerrainSelect(const std::optional<std::string>& id) {
    return json{{"type", "terrain_select"}, {"id", id ? json(*id) : json(nullptr)}}.dump();
}

std::string makeTerrainMove(const std::string& id, const LatLon& from, const LatLon& to) {
    return json{{"type", "terrain_move"}, {"id", id}, {"from", json::array({from[0], from[1]})},
                {"to", json::array({to[0], to[1]})}}.dump();
}

std::string makeTerrainKey(const std::string& key) { return json{{"type", "terrain_key"}, {"key", key}}.dump(); }

std::string makeCameraPose(double lat, double lon, double alt_m, double heading_deg, double pitch_deg, double range_m) {
    return json{{"type", "camera_pose"}, {"lat", lat}, {"lon", lon}, {"alt_m", alt_m},
                {"heading_deg", heading_deg}, {"pitch_deg", pitch_deg}, {"range_m", range_m}}
        .dump();
}

}  // namespace fc3d
