// See selftest.h.
#include "selftest.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <optional>
#include <string>
#include <vector>

#include <windows.h>

#include <osg/Image>
#include <osgDB/WriteFile>
#include <osgEarth/EarthManipulator>
#include <osgEarth/Map>
#include <osgEarth/Viewpoint>
#include <spdlog/spdlog.h>

#include "app.h"
#include "earth.h"
#include "messages.h"
#include "objects.h"

namespace fc3d {

namespace {

// Collects check results and prints them at the end.
struct Report {
    std::vector<std::string> lines;
    bool ok = true;
    void add(bool passed, const std::string& name, const std::string& detail) {
        lines.push_back(std::string(passed ? "OK    " : "FAIL  ") + name + "  " + detail);
        ok = ok && passed;
    }
};

// Renders frames for up to seconds, so terrain and imagery tiles near the
// camera finish loading.
void renderFor(App& app, double seconds) {
    double end = nowSeconds() + seconds;
    while (nowSeconds() < end && !app.viewer().done()) app.viewer().frame();
}

// Points the camera at lat/lon (focal point alt metres above sea level)
// from range metres, looking down at pitch.
void lookAt(App& app, double lat, double lon, double range, double pitch, double alt = 0.0) {
    auto* manipulator = dynamic_cast<osgEarth::Util::EarthManipulator*>(app.viewer().getCameraManipulator());
    osgEarth::Viewpoint vp;
    vp.focalPoint() = osgEarth::GeoPoint(app.mapNode()->getMapSRS()->getGeographicSRS(), lon, lat, alt,
                                         osgEarth::ALTMODE_ABSOLUTE);
    vp.heading() = osgEarth::Angle(0.0, osgEarth::Units::DEGREES);
    vp.pitch() = osgEarth::Angle(pitch, osgEarth::Units::DEGREES);
    vp.range() = osgEarth::Distance(range, osgEarth::Units::METERS);
    manipulator->setViewpoint(vp, 0.0);
}

// The terrain check: DTED must give Nandi Hills (about 1,450 m) well above
// Bengaluru's plateau (about 900 m), and the Arabian Sea off Mangalore must
// be near sea level. A flat or missing elevation layer fails it.
void checkTerrain(App& app, Report& report) {
    double nandi = 0, city = 0, sea = 0;
    bool haveNandi = terrainHeight(app.mapNode(), 13.3702, 77.6835, nandi);
    bool haveCity = terrainHeight(app.mapNode(), 12.95, 77.67, city);
    bool haveSea = terrainHeight(app.mapNode(), 12.90, 74.50, sea);
    char detail[160];
    std::snprintf(detail, sizeof detail, "Nandi %.0f m, Bengaluru %.0f m, sea %.0f m", nandi, city, sea);
    bool passed = haveNandi && haveCity && nandi > 1000.0 && (nandi - city) > 200.0 && (!haveSea || sea < 50.0);
    report.add(passed, "terrain", detail);
}

// The imagery check, in two parts. (1) The "fc3d-basemap" image layer must
// exist in the map and its Status must not be an error, so a missing or
// unreadable tile cache fails even when lit DTED relief alone would colour
// the frame. (2) The rendered frame must not be one flat colour: the spread
// (standard deviation) of pixel brightness must exceed 10 of 255.
void checkImage(App& app, const osg::Image* image, Report& report) {
    osgEarth::Layer* layer = app.mapNode()->getMap()->getLayerByName("fc3d-basemap");
    std::string layerState;
    bool layerOk = false;
    if (!layer) {
        layerState = "layer fc3d-basemap missing";
    } else if (layer->getStatus().isError()) {
        layerState = "layer fc3d-basemap error: " + layer->getStatus().message();
    } else {
        layerState = "layer fc3d-basemap open";
        layerOk = true;
    }

    const unsigned char* data = image->data();
    const size_t pixels = static_cast<size_t>(image->s()) * image->t();
    double sum = 0, sumSq = 0;
    for (size_t i = 0; i < pixels; ++i) {
        double y = 0.299 * data[i * 4] + 0.587 * data[i * 4 + 1] + 0.114 * data[i * 4 + 2];
        sum += y;
        sumSq += y * y;
    }
    double mean = sum / pixels;
    double spread = std::sqrt(std::max(0.0, sumSq / pixels - mean * mean));
    char detail[96];
    std::snprintf(detail, sizeof detail, ", brightness spread %.1f", spread);
    report.add(layerOk && spread > 10.0, "imagery", layerState + detail);
}

// The fixed self-test scene, as FlightCore would send it: the SUT, a
// facility at Nandi Hills with FlightCore's static ground-radar model and
// a 40 km range, and an aircraft with no model (a marker), all layers on,
// edit mode on.
std::string testSceneJson(const App& app) {
    namespace fs = std::filesystem;
    std::string root = fs::path(app.options().dataRoot).generic_string();
    std::string radar = root + "/fgcore/platform_models/assets/static_emitter_ground_radar.ac";
    return R"({"type":"scene","objects":[)"
           R"({"id":"sut","kind":"sut","name":"SUT","lat":null,"lon":null,"alt_m":null,"mast_height_m":0,)"
           R"("facing_deg":0,"range_m":null,"model":null,"editable":false},)"
           R"({"id":"1","kind":"facility","name":"Nandi radar","lat":13.3702,"lon":77.6835,"alt_m":null,)"
           R"("mast_height_m":10,"facing_deg":45,"range_m":40000,"model":{"path":")" + radar +
           R"(","x_m":0,"y_m":0,"z_m":0,"heading_deg":0,"pitch_deg":0,"roll_deg":0},"editable":true},)"
           R"({"id":"2","kind":"aircraft","name":"Bandit","lat":null,"lon":null,"alt_m":null,"mast_height_m":0,)"
           R"("facing_deg":0,"range_m":30000,"model":null,"editable":false}],)"
           R"("routes":[],"basemap":")" + root + R"(/fgcore/data/tile_cache","labels_dir":null,)"
           R"("layers":{"beams":true,"access":true,"rings":"ring","trails":true,"routes":true,"labels":true,)"
           R"("edit":true},"trail_seconds":300})";
}

// One state for the test scene: the SUT 6 km south-east of the facility at
// 2,500 m heading north-east, the aircraft 4 km north of it at 3,000 m
// heading west.
std::string testStateJson(double t) {
    char line[512];
    std::snprintf(line, sizeof line,
                  R"({"type":"state","t":%.3f,"moving":[)"
                  R"({"id":"sut","lat":13.33,"lon":77.72,"alt_m":2500,"heading_deg":45,"pitch_deg":2,"roll_deg":10},)"
                  R"({"id":"2","lat":13.406,"lon":77.6835,"alt_m":3000,"heading_deg":270,"pitch_deg":0,"roll_deg":0}],)"
                  R"("beams":[],"access":[]})",
                  t);
    return line;
}

// Parses line with the real parser and applies it, failing the named check
// if the parser refuses it.
bool applyJson(App& app, const std::string& line, Report& report, const std::string& name) {
    std::string error;
    std::optional<Incoming> message = parseLine(line, error);
    if (!message) {
        report.add(false, name, "parse failed: " + error);
        return false;
    }
    app.apply(*message, nowSeconds());
    return true;
}

// Loads the test scene and two state samples 0.1 s apart, so the moving
// objects have a smoothed pose.
void loadTestScene(App& app, Report& report) {
    if (!applyJson(app, testSceneJson(app), report, "scene")) return;
    applyJson(app, testStateJson(0.0), report, "state");
    Sleep(100);
    applyJson(app, testStateJson(0.1), report, "state");
}

// The objects check: three objects, the facility's model really loaded
// (not the marker), and both moving objects placed.
void checkObjects(App& app, Report& report) {
    const ObjectNode* facility = app.objects().find("1");
    const ObjectNode* sut = app.objects().find("sut");
    const ObjectNode* aircraft = app.objects().find("2");
    bool passed = app.objects().all().size() == 3 && facility && !facility->markerOnly && sut && sut->placed &&
                  aircraft && aircraft->placed && aircraft->markerOnly;
    char detail[128];
    std::snprintf(detail, sizeof detail, "%zu objects, facility model %s, moving placed %s",
                  app.objects().all().size(), facility && !facility->markerOnly ? "loaded" : "MISSING",
                  sut && sut->placed && aircraft && aircraft->placed ? "yes" : "no");
    report.add(passed, "objects", detail);
}

// The pick check: the ray through the pixel where the facility's centre is
// drawn, or failing that the nearest pixel within 12 px of it (the model is
// a mast and dish, so its bounding-sphere centre can fall in a gap between
// the parts, and at this range it is only about 20 px across), must find
// the facility's id as the object itself, not its rotate handle.
void checkPick(App& app, Report& report) {
    osg::Vec3d centre;
    double x = 0, y = 0;
    bool projected = app.objects().worldCenter("1", centre) &&
                     projectToWindow(app.viewer().getCamera(), centre, x, y);
    // An object off screen cannot be clicked: the pixel must be in the viewport.
    const osg::Viewport* vp = app.viewer().getCamera()->getViewport();
    bool onScreen = projected && x >= 0 && x < vp->width() && y >= 0 && y < vp->height();
    projected = onScreen;
    Pick pick;
    int found = -1;  // distance in px from the centre at which the object was hit
    for (int radius = 0; projected && radius <= 12 && found < 0; ++radius) {
        for (int dy = -radius; dy <= radius && found < 0; ++dy) {
            for (int dx = -radius; dx <= radius && found < 0; ++dx) {
                if (std::max(std::abs(dx), std::abs(dy)) != radius) continue;  // the ring at this radius only
                Pick p = pickAt(app.viewer().getCamera(), app.objects().pickRoot(), x + dx, y + dy);
                if (p.id == "1" && !p.handle) {
                    pick = p;
                    found = radius;
                }
            }
        }
    }
    char detail[128];
    std::snprintf(detail, sizeof detail, "pixel (%.0f, %.0f) -> '%s' (hit %d px from the centre)", x, y,
                  pick.id.c_str(), found);
    report.add(onScreen && found >= 0, "pick", onScreen ? std::string(detail) : std::string(detail) + " OFF SCREEN");

    // Negative probe: a corner pixel shows only terrain, which is not in the
    // pick root, so it must find nothing.
    Pick empty = pickAt(app.viewer().getCamera(), app.objects().pickRoot(), 10, 10);
    report.add(empty.id.empty(), "pick_empty", "corner pixel (10, 10) -> '" + empty.id + "'");
}

}  // namespace

int runSelftest(App& app) {
    Report report;
    osg::ref_ptr<osg::Image> image = new osg::Image();
    image->allocateImage(1920, 1080, 1, GL_RGBA, GL_UNSIGNED_BYTE);
    app.viewer().getCamera()->attach(osg::Camera::COLOR_BUFFER, image.get());
    std::vector<std::string> sent;
    app.setSender([&sent](const std::string& line) { sent.push_back(line); });

    lookAt(app, 13.2, 77.65, 60000.0, -35.0);
    renderFor(app, 20.0);
    checkTerrain(app, report);
    checkImage(app, image.get(), report);

    // Close to the ground: focal point at sea level under Nandi Hills puts
    // the camera about 1 km above the 1,440 m summit. This view crashed the
    // terrain draw before OSGEARTH_REX_NO_POOL was set (see app.cpp), so it
    // passes only if rendering 5 s of frames survives.
    lookAt(app, 13.3702, 77.6835, 3000.0, -60.0, 0.0);
    {
        int frames = 0;
        double end = nowSeconds() + 5.0;
        while (nowSeconds() < end) {
            app.viewer().frame();
            ++frames;
        }
        report.add(frames > 0, "close", std::to_string(frames) + " frames rendered 1 km above the ground");
    }

    // The test scene, seen from 3 km above the facility.
    loadTestScene(app, report);
    double nandiHeight = 0.0;
    if (!terrainHeight(app.mapNode(), 13.3702, 77.6835, nandiHeight)) {
        report.add(false, "scene_view", "no terrain height at Nandi Hills; cannot frame the scene");
    }
    lookAt(app, 13.3702, 77.6835, 3000.0, -60.0, nandiHeight);
    double end = nowSeconds() + 5.0;
    while (nowSeconds() < end) {
        app.updateScene(nowSeconds());
        app.viewer().frame();
    }
    checkObjects(app, report);
    checkPick(app, report);

    // Frame time over 120 frames of the loaded scene, vsync off.
    std::vector<double> frames;
    for (int i = 0; i < 120; ++i) {
        double t0 = nowSeconds();
        app.updateScene(t0);
        app.viewer().frame();
        frames.push_back((nowSeconds() - t0) * 1000.0);
    }
    std::sort(frames.begin(), frames.end());
    double median = frames[frames.size() / 2];

    osgDB::writeImageFile(*image, app.options().selftestPng);
    for (const auto& line : report.lines) {
        std::printf("%s\n", line.c_str());
        spdlog::info("selftest: {}", line);
    }
    if (report.ok) {
        std::printf("SELFTEST_OK frame_ms=%.2f\n", median);
        spdlog::info("SELFTEST_OK frame_ms={:.2f}", median);
    } else {
        std::printf("SELFTEST_FAILED\n");
        spdlog::error("SELFTEST_FAILED");
    }
    std::fflush(stdout);
    app.setSender(nullptr);
    return report.ok ? 0 : 1;
}

}  // namespace fc3d
