// See selftest.h.
#include "selftest.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

#include <osg/Image>
#include <osgDB/WriteFile>
#include <osgEarth/EarthManipulator>
#include <osgEarth/Map>
#include <osgEarth/Viewpoint>
#include <spdlog/spdlog.h>

#include "app.h"
#include "earth.h"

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

// Seconds since an arbitrary start, for frame timing.
double nowSeconds() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

// Renders frames for up to seconds, so terrain and imagery tiles near the
// camera finish loading.
void renderFor(App& app, double seconds) {
    double end = nowSeconds() + seconds;
    while (nowSeconds() < end && !app.viewer().done()) app.viewer().frame();
}

// Points the camera at lat/lon from range metres, looking down at pitch.
void lookAt(App& app, double lat, double lon, double range, double pitch) {
    auto* manipulator = dynamic_cast<osgEarth::Util::EarthManipulator*>(app.viewer().getCameraManipulator());
    osgEarth::Viewpoint vp;
    vp.focalPoint() = osgEarth::GeoPoint(app.mapNode()->getMapSRS()->getGeographicSRS(), lon, lat, 0.0,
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

}  // namespace

int runSelftest(App& app) {
    Report report;
    osg::ref_ptr<osg::Image> image = new osg::Image();
    image->allocateImage(1920, 1080, 1, GL_RGBA, GL_UNSIGNED_BYTE);
    app.viewer().getCamera()->attach(osg::Camera::COLOR_BUFFER, image.get());

    lookAt(app, 13.2, 77.65, 60000.0, -35.0);
    renderFor(app, 20.0);
    checkTerrain(app, report);
    checkImage(app, image.get(), report);

    // Frame time over 120 frames of the loaded scene, vsync off.
    std::vector<double> frames;
    for (int i = 0; i < 120; ++i) {
        double t0 = nowSeconds();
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
    return report.ok ? 0 : 1;
}

}  // namespace fc3d
