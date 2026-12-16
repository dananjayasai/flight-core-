// See app.h.
#include "app.h"

#include <cstdlib>
#include <filesystem>
#include <spdlog/spdlog.h>

#include <cpl_conv.h>
#include <osg/Camera>
#include <osgDB/ReadFile>
#include <osgDB/Registry>
#include <osgEarth/Cache>
#include <osgEarth/EarthManipulator>
#include <osgEarth/GLUtils>
#include <osgEarth/Registry>
#include <osgEarth/Viewpoint>

#include "earth.h"
#include "window.h"

namespace fs = std::filesystem;

namespace fc3d {

// The folder fc3d.exe runs from.
static fs::path exeDir() {
    wchar_t buffer[MAX_PATH];
    GetModuleFileNameW(nullptr, buffer, MAX_PATH);
    return fs::path(buffer).parent_path();
}

App::App(const Options& options) : options_(options) {
    if (options_.dtedDir.empty() && !options_.dataRoot.empty()) {
        options_.dtedDir = (fs::path(options_.dataRoot) / "terrain_data" / "dted").string();
    }
}

void App::configureOffline() {
    fs::path dir = exeDir();
    std::error_code ec;
    // Bundled data (installed copy and viewer3d/bin); a bare build-tree
    // run keeps MSYS2's own defaults.
    if (fs::is_directory(dir / "share" / "gdal", ec)) _putenv_s("GDAL_DATA", (dir / "share" / "gdal").string().c_str());
    if (fs::is_directory(dir / "share" / "proj", ec)) _putenv_s("PROJ_DATA", (dir / "share" / "proj").string().c_str());
    // No disk cache and nothing that could reach a server.
    _putenv_s("OSGEARTH_CACHE_PATH", "");
    _putenv_s("GDAL_DRIVER_PATH", "");
    CPLSetConfigOption("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR");
    CPLSetConfigOption("GDAL_HTTP_TIMEOUT", "1");
    for (const auto& entry : fs::directory_iterator(dir, ec)) {
        if (entry.is_directory() && entry.path().filename().string().rfind("osgPlugins-", 0) == 0) {
            osgDB::Registry::instance()->getLibraryFilePathList().push_front(entry.path().string());
        }
    }
    spdlog::info("program folder: {}", dir.string());
}

bool App::init(std::string& error) {
    configureOffline();
    osgEarth::initialize();
    osgEarth::Registry::instance()->setDefaultCachePolicy(osgEarth::CachePolicy::NO_CACHE);

    const bool selftest = !options_.selftestPng.empty();
    const int width = selftest ? 1920 : 1280;
    const int height = selftest ? 1080 : 720;
    hwnd_ = createHiddenWindow(width, height);
    if (!hwnd_) {
        error = "could not create the window";
        return false;
    }
    osg::ref_ptr<osg::GraphicsContext> gc = createContext(hwnd_, !selftest);
    if (!gc) {
        error = "could not create the OpenGL context";
        return false;
    }
    osg::Camera* camera = viewer_.getCamera();
    camera->setGraphicsContext(gc.get());
    camera->setViewport(0, 0, width, height);
    camera->setProjectionMatrixAsPerspective(30.0, double(width) / double(height), 1.0, 1.0e7);
    camera->setClearColor(osg::Vec4(0.12f, 0.12f, 0.14f, 1.0f));
    camera->setSmallFeatureCullingPixelSize(-1.0f);
    if (selftest) {
        // Render into an off-screen framebuffer: the hidden window's own
        // pixels are undefined, an FBO's are not.
        camera->setRenderTargetImplementation(osg::Camera::FRAME_BUFFER_OBJECT);
        camera->attach(osg::Camera::DEPTH_BUFFER, GL_DEPTH_COMPONENT24);
    }
    viewer_.setThreadingModel(osgViewer::ViewerBase::SingleThreaded);
    viewer_.setKeyEventSetsDone(0);  // Esc must not quit (it leaves full screen)
    // Note: GL "invalid enumerant" warnings after RenderBin::draw meant the
    // osgdb_stbdxt plugin (texture compression) was missing from the bundle;
    // bundle.sh now copies it, so none should appear.
    viewer_.setRealizeOperation(new osgEarth::GL3RealizeOperation());

    fs::path tempDir = fs::temp_directory_path() / "fc3d";
    mapNode_ = buildEarth(options_.dtedDir, tempDir.string());
    root_ = new osg::Group();
    root_->addChild(mapNode_.get());
    viewer_.setSceneData(root_.get());
    std::string basemap = (fs::path(options_.dataRoot) / "fgcore" / "data" / "tile_cache").string();
    setImagery(mapNode_.get(), basemap, "");

    osg::ref_ptr<osgEarth::Util::EarthManipulator> manipulator = new osgEarth::Util::EarthManipulator();
    viewer_.setCameraManipulator(manipulator.get());
    osgEarth::Viewpoint home;
    home.focalPoint() = osgEarth::GeoPoint(mapNode_->getMapSRS()->getGeographicSRS(), 76.5, 13.0, 0.0,
                                           osgEarth::ALTMODE_ABSOLUTE);
    home.heading() = osgEarth::Angle(0.0, osgEarth::Units::DEGREES);
    home.pitch() = osgEarth::Angle(-60.0, osgEarth::Units::DEGREES);
    home.range() = osgEarth::Distance(600000.0, osgEarth::Units::METERS);
    manipulator->setHomeViewpoint(home);
    manipulator->setViewpoint(home);

    viewer_.realize();
    spdlog::info("window {:#x} ready, {}x{}", reinterpret_cast<std::uintptr_t>(hwnd_), width, height);
    return true;
}

int loadModelCheck(const std::string& path) {
    osg::ref_ptr<osg::Node> node = osgDB::readRefNodeFile(path);
    if (!node) {
        spdlog::error("model did not load: {}", path);
        return 1;
    }
    spdlog::info("model loaded: {}", path);
    return 0;
}

}  // namespace fc3d
