// Unit tests for messages: every incoming type parses into its struct, bad
// or partial lines are refused with a reason naming the field, and the
// outgoing builders write the protocol's field names.
#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_string.hpp>

#include <cstdio>
#include <nlohmann/json.hpp>

#include "messages.h"

using Catch::Matchers::ContainsSubstring;

TEST_CASE("scene parses objects, routes and layers") {
    std::string error;
    auto msg = fc3d::parseLine(
        R"({"type":"scene","objects":[)"
        R"({"id":"7","kind":"facility","name":"Radar 1","lat":13.1,"lon":77.6,"alt_m":null,)"
        R"("mast_height_m":12,"facing_deg":45,"range_m":40000,)"
        R"("model":{"path":"C:/m/r.ac","x_m":1,"y_m":0,"z_m":0,"heading_deg":0,"pitch_deg":0,"roll_deg":0},"editable":true},)"
        R"({"id":"sut","kind":"sut","name":"SUT","lat":null,"lon":null,"alt_m":null,)"
        R"("mast_height_m":0,"facing_deg":0,"range_m":null,"model":null,"editable":false}],)"
        R"("routes":[{"owner_id":"sut","points":[{"lat":13,"lon":77,"alt_m":900}]}],)"
        R"("basemap":"D:/tiles","labels_dir":null,)"
        R"("layers":{"beams":true,"access":false,"rings":"dome","trails":true,"routes":true,"labels":false,"edit":true},)"
        R"("trail_seconds":120})",
        error);
    REQUIRE(msg.has_value());
    const auto& scene = std::get<fc3d::SceneMsg>(*msg);
    REQUIRE(scene.objects.size() == 2);
    CHECK(scene.objects[0].id == "7");
    CHECK(scene.objects[0].lat.value() == 13.1);
    CHECK(scene.objects[0].model->path == "C:/m/r.ac");
    CHECK(scene.objects[0].model->x_m == 1.0);
    CHECK(scene.objects[0].editable);
    CHECK_FALSE(scene.objects[1].lat.has_value());
    CHECK_FALSE(scene.objects[1].model.has_value());
    CHECK(scene.routes[0].points[0].alt_m == 900.0);
    CHECK(scene.basemap == "D:/tiles");
    CHECK(scene.labels_dir.empty());
    CHECK(scene.layers.rings == "dome");
    CHECK_FALSE(scene.layers.access);
    CHECK(scene.layers.edit);
    CHECK(scene.trail_seconds == 120.0);
}

TEST_CASE("state parses moving poses, beams and access with null pd") {
    std::string error;
    auto msg = fc3d::parseLine(
        R"({"type":"state","t":12.5,"moving":[{"id":"sut","lat":13,"lon":77,"alt_m":1000,)"
        R"("heading_deg":90,"pitch_deg":2,"roll_deg":-5}],)"
        R"("beams":[{"owner_id":"7","attachment_id":3,"shape":"cone","faint":false,"az_deg":10,)"
        R"("half_az_deg":1.5,"el_deg":2,"half_el_deg":1.5,"range_m":50000,"colour":[1,0.5,0]}],)"
        R"("access":[{"emitter_id":"7","attachment_id":3,"target_id":"sut","detected":true,"pd":0.8},)"
        R"({"emitter_id":"8","attachment_id":null,"target_id":"sut","detected":false,"pd":null}]})",
        error);
    REQUIRE(msg.has_value());
    const auto& state = std::get<fc3d::StateMsg>(*msg);
    CHECK(state.t == 12.5);
    CHECK(state.moving[0].roll_deg == -5.0);
    CHECK(state.beams[0].shape == "cone");
    CHECK(state.beams[0].colour[1] == 0.5f);
    CHECK(state.access[0].pd.value() == 0.8);
    CHECK_FALSE(state.access[1].attachment_id.has_value());
    CHECK_FALSE(state.access[1].pd.has_value());
}

TEST_CASE("small messages parse") {
    std::string error;
    CHECK(std::get<fc3d::VisibleMsg>(*fc3d::parseLine(R"({"type":"visible","value":false})", error)).value == false);
    CHECK(std::holds_alternative<fc3d::StandaloneMsg>(*fc3d::parseLine(R"({"type":"standalone"})", error)));
    CHECK(std::holds_alternative<fc3d::QuitMsg>(*fc3d::parseLine(R"({"type":"quit"})", error)));
    auto camera = std::get<fc3d::CameraMsg>(*fc3d::parseLine(
        R"({"type":"camera","mode":"pose","lat":13,"lon":77,"alt_m":0,"heading_deg":10,"pitch_deg":-40,"range_m":9000})",
        error));
    CHECK(camera.mode == "pose");
    CHECK(camera.range_m == 9000.0);
    auto lookAt = std::get<fc3d::CameraMsg>(*fc3d::parseLine(R"({"type":"camera","mode":"look_at","id":"7"})", error));
    CHECK(lookAt.id == "7");
}

TEST_CASE("bad lines are refused with a reason") {
    std::string error;
    CHECK_FALSE(fc3d::parseLine("{not json", error).has_value());
    CHECK_THAT(error, ContainsSubstring("JSON"));
    CHECK_FALSE(fc3d::parseLine(R"({"type":"teleport"})", error).has_value());
    CHECK_THAT(error, ContainsSubstring("teleport"));
    CHECK_FALSE(fc3d::parseLine(R"({"value":1})", error).has_value());
    CHECK_THAT(error, ContainsSubstring("type"));
    CHECK_FALSE(fc3d::parseLine(
        R"({"type":"scene","objects":[{"id":"1","name":"x","lat":1,"lon":1,"alt_m":null,"mast_height_m":0,)"
        R"("facing_deg":0,"range_m":null,"model":null,"editable":false}],"routes":[],"basemap":null,)"
        R"("labels_dir":null,"layers":{"beams":true,"access":true,"rings":"off","trails":true,"routes":true,)"
        R"("labels":true,"edit":false},"trail_seconds":300})",
        error).has_value());
    CHECK_THAT(error, ContainsSubstring("kind"));
    CHECK_FALSE(fc3d::parseLine(
        R"({"type":"state","t":1,"moving":[{"id":"sut","lat":95,"lon":77,"alt_m":0,"heading_deg":0,)"
        R"("pitch_deg":0,"roll_deg":0}],"beams":[],"access":[]})",
        error).has_value());
    CHECK_THAT(error, ContainsSubstring("lat"));
    CHECK_FALSE(fc3d::parseLine(R"({"type":"camera","mode":"orbit"})", error).has_value());
    CHECK_THAT(error, ContainsSubstring("mode"));
}

// E3: an E1 scene (no fence/viewshed/cut_beams/access_reasons keys, no body_masks) still parses, with
// the defaults; a scene with them reads them.
TEST_CASE("E3 layer keys default when missing and body masks parse") {
    std::string error;
    const std::string objects =
        R"({"type":"scene","objects":[{"id":"sut","kind":"sut","name":"SUT","lat":null,"lon":null,"alt_m":null,)"
        R"("mast_height_m":0,"facing_deg":0,"range_m":null,"model":null,"editable":false%s}],"routes":[],)"
        R"("basemap":null,"labels_dir":null,"layers":{"beams":true,"access":true,"rings":"off","trails":true,)"
        R"("routes":true,"labels":true,"edit":false%s},"trail_seconds":300})";
    auto fill = [&](const char* masks, const char* layers) {
        char line[1024];
        std::snprintf(line, sizeof line, objects.c_str(), masks, layers);
        return std::string(line);
    };
    auto old = fc3d::parseLine(fill("", ""), error);
    REQUIRE(old.has_value());
    const auto& a = std::get<fc3d::SceneMsg>(*old);
    CHECK_FALSE(a.layers.fence);
    CHECK_FALSE(a.layers.viewshed);
    CHECK(a.layers.cut_beams);
    CHECK(a.layers.access_reasons);
    CHECK(a.objects[0].body_masks.empty());

    auto now = fc3d::parseLine(fill(R"(,"body_masks":[{"attachment_id":4,"bits":"AAAA"}])",
                                    R"(,"fence":true,"viewshed":true,"cut_beams":false,"access_reasons":false)"),
                               error);
    REQUIRE(now.has_value());
    const auto& b = std::get<fc3d::SceneMsg>(*now);
    CHECK(b.layers.fence);
    CHECK(b.layers.viewshed);
    CHECK_FALSE(b.layers.cut_beams);
    CHECK_FALSE(b.layers.access_reasons);
    REQUIRE(b.objects[0].body_masks.size() == 1);
    CHECK(b.objects[0].body_masks[0].first == 4);
    CHECK(b.objects[0].body_masks[0].second == "AAAA");

    CHECK_FALSE(fc3d::parseLine(fill("", R"(,"fence":1)"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("fence"));
}

TEST_CASE("group B graphics fields parse leniently and default when missing") {
    std::string error;
    const std::string line =
        R"({"type":"scene","objects":[{"id":"sut","kind":"sut","name":"SUT","lat":null,"lon":null,"alt_m":null,)"
        R"("mast_height_m":0,"facing_deg":0,"range_m":null,"model":null,"editable":false%s}],)"
        R"("routes":[{"owner_id":"sut","points":[{"lat":13,"lon":77,"alt_m":900}]%s}],)"
        R"("basemap":null,"labels_dir":null,"layers":{"beams":true,"access":true,"rings":"off","trails":true,)"
        R"("routes":true,"labels":true,"edit":false},"trail_seconds":300})";
    auto fill = [&](const char* object, const char* route) {
        char text[1400];
        std::snprintf(text, sizeof text, line.c_str(), object, route);
        return std::string(text);
    };
    auto old = fc3d::parseLine(fill("", ""), error);
    REQUIRE(old.has_value());
    const auto& a = std::get<fc3d::SceneMsg>(*old);
    CHECK(a.objects[0].colour.empty());
    CHECK(a.objects[0].visible);
    CHECK_FALSE(a.objects[0].label.has_value());
    CHECK(a.objects[0].contours_m.empty());
    CHECK(a.objects[0].contour_labels);
    CHECK(a.routes[0].colour.empty());
    CHECK(a.routes[0].width == 0.0);

    auto now = fc3d::parseLine(
        fill(R"(,"colour":"#FF8800","visible":false,"label":"","contours_m":[5000,-1,"x",1e9,)"
             R"(1,2,3,4,5,6,7,8,9,10],"contour_labels":false,"contour_ticks":false)",
             R"(,"colour":"#00ff00","width":3)"),
        error);
    REQUIRE(now.has_value());
    const auto& b = std::get<fc3d::SceneMsg>(*now);
    CHECK(b.objects[0].colour == "#FF8800");
    CHECK_FALSE(b.objects[0].visible);
    CHECK(b.objects[0].label.value() == "");
    // -1, "x" and 1e9 are dropped; of the rest only the first 10 are kept.
    REQUIRE(b.objects[0].contours_m.size() == fc3d::kMaxContours);
    CHECK(b.objects[0].contours_m[0] == 5000.0);
    CHECK(b.objects[0].contours_m[9] == 9.0);
    CHECK_FALSE(b.objects[0].contour_labels);
    CHECK_FALSE(b.objects[0].contour_ticks);
    CHECK(b.routes[0].colour == "#00ff00");
    CHECK(b.routes[0].width == 3.0);

    // A bad colour or width is ignored, not an error.
    auto bad = fc3d::parseLine(fill(R"(,"colour":"red")", R"(,"colour":"#12345","width":9)"), error);
    REQUIRE(bad.has_value());
    const auto& c = std::get<fc3d::SceneMsg>(*bad);
    CHECK(c.objects[0].colour.empty());
    CHECK(c.routes[0].colour.empty());
    CHECK(c.routes[0].width == 0.0);
}

TEST_CASE("masks lines parse and a bad mode is refused") {
    std::string error;
    auto msg = fc3d::parseLine(
        R"({"type":"masks","emitters":[{"id":"7","file":"C:/mask_cache/ab.fcmask",)"
        R"("viewshed":{"on":true,"mode":"agl","height_m":10,"range_m":40000}}]})",
        error);
    REQUIRE(msg.has_value());
    const auto& masks = std::get<fc3d::MasksMsg>(*msg);
    REQUIRE(masks.emitters.size() == 1);
    CHECK(masks.emitters[0].id == "7");
    CHECK(masks.emitters[0].file == "C:/mask_cache/ab.fcmask");
    CHECK(masks.emitters[0].on);
    CHECK(masks.emitters[0].mode == "agl");
    CHECK(masks.emitters[0].height_m == 10.0);
    CHECK(masks.emitters[0].range_m == 40000.0);

    CHECK_FALSE(fc3d::parseLine(
        R"({"type":"masks","emitters":[{"id":"7","file":"C:/a.fcmask",)"
        R"("viewshed":{"on":true,"mode":"up","height_m":10,"range_m":40000}}]})",
        error).has_value());
    CHECK_THAT(error, ContainsSubstring("masks.emitters[0]"));
}

TEST_CASE("access reasons and ridges parse; an unknown reason is refused") {
    std::string error;
    const char* head = R"({"type":"state","t":1,"moving":[],"beams":[],"access":[)";
    auto msg = fc3d::parseLine(
        std::string(head) +
            R"({"emitter_id":"7","attachment_id":3,"target_id":"sut","detected":false,"pd":0.1,)"
            R"("reason":"terrain","ridge":{"lat":13.2,"lon":77.5,"alt_m":950}},)"
            R"({"emitter_id":"8","attachment_id":4,"target_id":"sut","detected":true,"pd":0.9},)"
            R"({"emitter_id":"9","attachment_id":5,"target_id":"sut","detected":false,"pd":null,"ridge":null}]})",
        error);
    REQUIRE(msg.has_value());
    const auto& state = std::get<fc3d::StateMsg>(*msg);
    CHECK(state.access[0].reason == "terrain");
    REQUIRE(state.access[0].ridge.has_value());
    CHECK((*state.access[0].ridge)[2] == 950.0);
    CHECK(state.access[1].reason == "detected");
    CHECK_FALSE(state.access[1].ridge.has_value());
    CHECK(state.access[2].reason == "other");

    CHECK_FALSE(fc3d::parseLine(
        std::string(head) +
            R"({"emitter_id":"7","attachment_id":3,"target_id":"sut","detected":false,"pd":0.1,"reason":"x"}]})",
        error).has_value());
    CHECK_THAT(error, ContainsSubstring("reason"));
    CHECK_FALSE(fc3d::parseLine(
        std::string(head) +
            R"({"emitter_id":"7","attachment_id":3,"target_id":"sut","detected":false,"pd":0.1,)"
            R"("reason":"terrain","ridge":{"lat":99,"lon":77.5,"alt_m":950}}]})",
        error).has_value());
    CHECK_THAT(error, ContainsSubstring("ridge"));
}

TEST_CASE("outgoing lines use the protocol's names") {
    using nlohmann::json;
    auto ready = json::parse(fc3d::makeReady("abc", 0x1234, "1"));
    CHECK(ready["type"] == "ready");
    CHECK(ready["token"] == "abc");
    CHECK(ready["hwnd"] == 0x1234);
    CHECK(ready["version"] == "1");
    CHECK(json::parse(fc3d::makeSelected("7"))["id"] == "7");
    auto move = json::parse(fc3d::makeEditPosition("7", 13.5, 77.25));
    CHECK(move["type"] == "edit");
    CHECK(move["lat"] == 13.5);
    CHECK_FALSE(move.contains("facing_deg"));
    auto turn = json::parse(fc3d::makeEditFacing("7", 270.0));
    CHECK(turn["facing_deg"] == 270.0);
    CHECK_FALSE(turn.contains("lat"));
    CHECK(json::parse(fc3d::makeKey("F11"))["key"] == "F11");
    auto pose = json::parse(fc3d::makeCameraPose(13, 77, 0, 10, -40, 9000));
    CHECK(pose["type"] == "camera_pose");
    CHECK(pose["range_m"] == 9000.0);
    // Group E.
    auto sky = json::parse(fc3d::makeContext(10, 20, std::nullopt, std::nullopt, std::nullopt, std::nullopt));
    CHECK(sky["type"] == "context");
    CHECK(sky["screen_x"] == 10);
    CHECK(sky["object_id"].is_null());
    CHECK(sky["route"].is_null());
    CHECK(sky["leg"].is_null());
    CHECK(sky["lat"].is_null());
    auto full = json::parse(fc3d::makeContext(1, 2, std::string("7"), fc3d::RouteRef{"sut", 2},
                                              fc3d::LegRef{"5", 1, 12.5, 77.5}, fc3d::LatLon{12.0, 77.0}));
    CHECK(full["object_id"] == "7");
    CHECK(full["route"]["owner"] == "sut");
    CHECK(full["route"]["index"] == 2);
    CHECK(full["leg"]["after"] == 1);
    CHECK(full["leg"]["lon"] == 77.5);
    CHECK(full["lat"] == 12.0);
    CHECK(json::parse(fc3d::makeOpenProperties("sut"))["type"] == "open_properties");
    auto offset = json::parse(fc3d::makeEditOffset("5", {12.0, 77.0}, {12.1, 77.2}));
    CHECK(offset["from"] == json::array({12.0, 77.0}));
    CHECK(offset["to"][1] == 77.2);
    CHECK(json::parse(fc3d::makeEditAltDelta("5", -30.0))["alt_delta_m"] == -30.0);
    auto point = json::parse(fc3d::makeRoutePoint("sut", 0, 12.0, 77.0));
    CHECK(point["type"] == "route_point");
    CHECK(point["index"] == 0);
    CHECK_FALSE(point.contains("alt_m"));
    auto alt = json::parse(fc3d::makeRoutePointAlt("5", 1, 3048.0));
    CHECK(alt["alt_m"] == 3048.0);
    CHECK_FALSE(alt.contains("lat"));
}

TEST_CASE("group E route handles and units parse; an odd unit keeps the default") {
    std::string error;
    auto msg = fc3d::parseLine(
        R"({"type":"scene","objects":[],"routes":[],"basemap":null,"labels_dir":null,"layers":{"beams":true,)"
        R"("access":true,"rings":"off","trails":true,"routes":true,"labels":true,"edit":true},"trail_seconds":300,)"
        R"("route_handles":[{"owner":"sut","points":[{"lat":12,"lon":77,"alt_m":1500},{"lat":12.1,"lon":77,"alt_m":2000}]}],)"
        R"("units":{"air":"m","ground":"furlong"}})", error);
    REQUIRE(msg);
    const auto& scene = std::get<fc3d::SceneMsg>(*msg);
    REQUIRE(scene.handles.size() == 1);
    CHECK(scene.handles[0].owner_id == "sut");
    CHECK(scene.handles[0].points[1].alt_m == 2000.0);
    CHECK(scene.air_unit == "m");
    CHECK(scene.ground_unit == "m");
    auto bad = fc3d::parseLine(
        R"({"type":"scene","objects":[],"routes":[],"basemap":null,"labels_dir":null,"layers":{"beams":true,)"
        R"("access":true,"rings":"off","trails":true,"routes":true,"labels":true,"edit":true},"trail_seconds":300,)"
        R"("route_handles":[{"owner":"sut","points":[{"lat":95,"lon":77,"alt_m":1}]}]})", error);
    CHECK_FALSE(bad);
    CHECK(error.find("route_handles[0].points[0]") != std::string::npos);
}

// A terrain message with the given fields spliced in (imports, tiles and changed JSON text).
static std::string terrainLine(const std::string& imports, const std::string& tiles, const std::string& changed) {
    std::string line = R"({"type":"terrain")";
    if (!imports.empty()) line += ",\"imports\":" + imports;
    if (!tiles.empty()) line += ",\"tiles\":" + tiles;
    if (!changed.empty()) line += ",\"changed\":" + changed;
    return line + "}";
}

TEST_CASE("terrain parses imports in order, tiles and changed") {
    std::string error;
    auto msg = fc3d::parseLine(
        terrainLine(R"([{"id":"a","files":["C:/x/a1.flt","C:/x/a2.flt"]},{"id":"b","files":["C:/x/b.flt"]}])",
                    R"([{"file":"C:/e/t.flt","ti":266,"tj":1552},{"file":"C:/e/u.flt","ti":-3,"tj":-7}])",
                    "[77.6,13.3,77.65,13.35]"),
        error);
    REQUIRE(msg.has_value());
    const auto& t = std::get<fc3d::TerrainMsg>(*msg);
    REQUIRE(t.imports.size() == 2);
    CHECK(t.imports[0].id == "a");
    CHECK(t.imports[0].files.size() == 2);
    CHECK(t.imports[1].files[0] == "C:/x/b.flt");
    REQUIRE(t.tiles.size() == 2);
    CHECK(t.tiles[0].ti == 266);
    CHECK(t.tiles[0].tj == 1552);
    CHECK(t.tiles[1].tj == -7);
    REQUIRE(t.changed.has_value());
    CHECK((*t.changed)[0] == 77.6);
    CHECK((*t.changed)[3] == 13.35);
    auto all = fc3d::parseLine(terrainLine("[]", "[]", "null"), error);
    REQUIRE(all.has_value());
    CHECK_FALSE(std::get<fc3d::TerrainMsg>(*all).changed.has_value());
}

TEST_CASE("terrain refuses bad fields and names them") {
    std::string error;
    const std::string imports = "[]", tiles = R"([{"file":"C:/e/t.flt","ti":1,"tj":2}])";
    CHECK_FALSE(fc3d::parseLine(terrainLine(imports, "", "null"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain.tiles"));
    CHECK_FALSE(fc3d::parseLine(terrainLine(imports, R"([{"file":"C:/e/t.flt","ti":1.5,"tj":2}])", "null"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain.tiles[0].ti"));
    CHECK_FALSE(fc3d::parseLine(terrainLine(imports, R"([{"file":"C:/e/t.flt","ti":1,"tj":99999}])", "null"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain.tiles[0].tj"));
    CHECK_FALSE(fc3d::parseLine(terrainLine(imports, R"([{"file":"","ti":1,"tj":2}])", "null"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain.tiles[0].file"));
    CHECK_FALSE(fc3d::parseLine(terrainLine(imports, tiles, "[77.6,13.3,77.65]"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain.changed"));
    CHECK_FALSE(fc3d::parseLine(terrainLine(imports, tiles, "[77.65,13.3,77.6,13.35]"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain.changed"));
    CHECK_FALSE(fc3d::parseLine(terrainLine(R"([{"id":"a"}])", tiles, "null"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain.imports[0].files"));
    CHECK_FALSE(fc3d::parseLine(terrainLine(R"([{"id":"a","files":[]}])", tiles, "null"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain.imports[0].files"));
}

// A terrain_ui message with the given gesture, radius and outlines JSON text spliced in.
static std::string terrainUiLine(const std::string& gesture, const std::string& radius, const std::string& outlines) {
    return R"({"type":"terrain_ui","active":true,"tool":{"gesture":")" + gesture + R"(","radius_m":)" + radius +
           R"(},"outlines":)" + outlines + "}";
}

TEST_CASE("terrain_ui parses the tool and every outline field") {
    std::string error;
    auto msg = fc3d::parseLine(
        terrainUiLine("brush", "120.5",
                      R"([{"id":"e1","name":"Hill 1","selected":true,"handle":[13.3,77.6],"lines":[)"
                      R"({"closed":true,"points":[[13.30,77.60],[13.31,77.60],[13.31,77.61]]},)"
                      R"({"closed":false,"points":[[13.3,77.6],[13.4,77.7]]}]}])"),
        error);
    REQUIRE(msg.has_value());
    const auto& ui = std::get<fc3d::TerrainUiMsg>(*msg);
    CHECK(ui.active);
    CHECK(ui.gesture == "brush");
    CHECK(ui.radius_m == 120.5);
    REQUIRE(ui.outlines.size() == 1);
    const auto& o = ui.outlines[0];
    CHECK(o.id == "e1");
    CHECK(o.name == "Hill 1");
    CHECK(o.selected);
    CHECK(o.handle == fc3d::LatLon{13.3, 77.6});
    REQUIRE(o.lines.size() == 2);
    CHECK(o.lines[0].closed);
    CHECK(o.lines[0].points.size() == 3);
    CHECK(o.lines[0].points[2] == fc3d::LatLon{13.31, 77.61});
    CHECK_FALSE(o.lines[1].closed);
    // The same message parses equal; changing any field makes it differ (the viewer rebuilds only on a change).
    auto again = fc3d::parseLine(
        terrainUiLine("brush", "120.5",
                      R"([{"id":"e1","name":"Hill 1","selected":true,"handle":[13.3,77.6],"lines":[)"
                      R"({"closed":true,"points":[[13.30,77.60],[13.31,77.60],[13.31,77.61]]},)"
                      R"({"closed":false,"points":[[13.3,77.6],[13.4,77.7]]}]}])"),
        error);
    REQUIRE(again.has_value());
    CHECK(std::get<fc3d::TerrainUiMsg>(*again).outlines == ui.outlines);
    auto moved = fc3d::parseLine(terrainUiLine("click", "0", R"([{"id":"e1","name":"Hill 1","selected":false,)"
                                               R"("handle":[13.3,77.6],"lines":[]}])"), error);
    REQUIRE(moved.has_value());
    CHECK_FALSE(std::get<fc3d::TerrainUiMsg>(*moved).outlines == ui.outlines);
}

TEST_CASE("terrain_ui refuses a bad gesture and every limit") {
    std::string error;
    CHECK_FALSE(fc3d::parseLine(terrainUiLine("scribble", "0", "[]"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain_ui.tool.gesture"));
    CHECK_FALSE(fc3d::parseLine(terrainUiLine("click", "-1", "[]"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain_ui.tool.radius_m"));
    // 501 outlines: one over the limit.
    std::string many = "[";
    for (int i = 0; i < 501; ++i) {
        many += std::string(i ? "," : "") + R"({"id":"e)" + std::to_string(i) + R"(","name":"n","selected":false,"handle":[1,2],"lines":[]})";
    }
    CHECK_FALSE(fc3d::parseLine(terrainUiLine("select", "0", many + "]"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain_ui.outlines"));
    many.resize(many.rfind(",{"));  // 500 outlines are fine
    CHECK(fc3d::parseLine(terrainUiLine("select", "0", many + "]"), error).has_value());
    // 2,001 points in one line: one over the limit; 2,000 are fine.
    auto lineWith = [](int n) {
        std::string points = "[";
        for (int i = 0; i < n; ++i) points += std::string(i ? "," : "") + "[13.3,77.6]";
        return R"([{"id":"e","name":"n","selected":false,"handle":[1,2],"lines":[{"closed":false,"points":)" + points + "]}]}]";
    };
    CHECK_FALSE(fc3d::parseLine(terrainUiLine("select", "0", lineWith(2001)), error).has_value());
    CHECK_THAT(error, ContainsSubstring("lines[0].points"));
    CHECK(fc3d::parseLine(terrainUiLine("select", "0", lineWith(2000)), error).has_value());
    // A point off the Earth, and a handle that is not a pair.
    CHECK_FALSE(fc3d::parseLine(terrainUiLine("select", "0", R"([{"id":"e","name":"n","selected":false,"handle":[91,2],"lines":[]}])"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("handle.lat"));
    CHECK_FALSE(fc3d::parseLine(terrainUiLine("select", "0", R"([{"id":"e","name":"n","selected":false,"handle":[1],"lines":[]}])"), error).has_value());
    CHECK_THAT(error, ContainsSubstring("handle"));
    CHECK_FALSE(fc3d::parseLine(R"({"type":"terrain_ui","active":true,"outlines":[]})", error).has_value());
    CHECK_THAT(error, ContainsSubstring("terrain_ui.tool"));
}

TEST_CASE("the terrain tool messages use the protocol's field names and round-trip") {
    using nlohmann::json;
    json g = json::parse(fc3d::makeTerrainGesture("polygon", {{13.1, 77.2}, {13.2, 77.3}, {13.3, 77.2}}));
    CHECK(g["type"] == "terrain_gesture");
    CHECK(g["tool"] == "polygon");
    REQUIRE(g["points"].size() == 3);
    CHECK(g["points"][1][0] == 13.2);
    CHECK(g["points"][1][1] == 77.3);
    json s = json::parse(fc3d::makeTerrainSelect(std::string("e7")));
    CHECK(s["type"] == "terrain_select");
    CHECK(s["id"] == "e7");
    json none = json::parse(fc3d::makeTerrainSelect(std::nullopt));
    CHECK(none.contains("id"));
    CHECK(none["id"].is_null());
    json m = json::parse(fc3d::makeTerrainMove("e7", {13.3, 77.6}, {13.301, 77.6}));
    CHECK(m["type"] == "terrain_move");
    CHECK(m["id"] == "e7");
    CHECK(m["from"][0] == 13.3);
    CHECK(m["to"][0] == 13.301);
    CHECK(m["to"][1] == 77.6);
    json k = json::parse(fc3d::makeTerrainKey("Undo"));
    CHECK(k["type"] == "terrain_key");
    CHECK(k["key"] == "Undo");
}
