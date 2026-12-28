// See app.h.
#include "app.h"

#include <cstdlib>
#include <filesystem>
#include <spdlog/spdlog.h>

#include <cpl_conv.h>
#include <osg/Camera>
#include <osgDB/ReadFile>
#include <osgDB/Registry>
#include <osgViewer/ViewerEventHandlers>
#include <osgEarth/Cache>
#include <osgEarth/EarthManipulator>
#include <osgEarth/GLUtils>
#include <osgEarth/Registry>
#include <osgEarth/Viewpoint>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <vector>

#include "camera.h"
#include "earth.h"
#include "edit.h"
#include "link.h"
#include "objects.h"
#include "overlays.h"
#include "smoothing.h"
#include "terrain_edit.h"
#include "terrain_job.h"
#include "terrain_layer.h"
#include "viewshed.h"
#include "window.h"

namespace fs = std::filesystem;

namespace fc3d {

// The folder fc3d.exe runs from.
static fs::path exeDir() {
    wchar_t buffer[MAX_PATH];
    GetModuleFileNameW(nullptr, buffer, MAX_PATH);
    return fs::path(buffer).parent_path();
}

double nowSeconds() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

// This viewer's scratch folder (the DTED mosaic), set by App::init and
// removed by exitProcess, which skips every destructor.
static fs::path g_tempDir;

void exitProcess(int code) {
    if (!g_tempDir.empty()) {
        std::error_code ec;  // best effort: a file GDAL still holds open just stays
        fs::remove_all(g_tempDir, ec);
    }
    spdlog::default_logger()->flush();
    std::fflush(stdout);
    TerminateProcess(GetCurrentProcess(), static_cast<UINT>(code));
    std::abort();  // not reached
}

namespace {

// Sends F11 and Esc key presses to FlightCore (it toggles and leaves full
// screen), unless an earlier handler already used the key (the edit
// handler uses Esc to cancel a drag).
class KeyForwarder : public osgGA::GUIEventHandler {
public:
    explicit KeyForwarder(App& app) : app_(app) {}
    bool handle(const osgGA::GUIEventAdapter& ea, osgGA::GUIActionAdapter&) override {
        if (ea.getEventType() != osgGA::GUIEventAdapter::KEYDOWN || ea.getHandled()) return false;
        if (ea.getKey() == osgGA::GUIEventAdapter::KEY_F11) {
            app_.send(makeKey("F11"));
            return true;
        }
        if (ea.getKey() == osgGA::GUIEventAdapter::KEY_Escape) {
            app_.send(makeKey("Esc"));
            return true;
        }
        return false;
    }

private:
    App& app_;
};

// Runs just before the main camera draws: sets the viewshed's per-frame uniforms from the view matrix
// this frame is really drawn with. (App::updateScene runs before viewer.frame(), when the camera still
// holds last frame's matrix; using that would make the tint slide over the ground while the view moves.)
class ViewshedUpdater : public osg::Camera::DrawCallback {
public:
    ViewshedUpdater(Viewshed& viewshed, const double& sutAltM) : viewshed_(viewshed), sutAltM_(sutAltM) {}
    void operator()(osg::RenderInfo& info) const override {
        if (const osg::Camera* camera = info.getCurrentCamera()) viewshed_.update(camera, sutAltM_);
    }

private:
    Viewshed& viewshed_;
    const double& sutAltM_;
};

}  // namespace

App::~App() = default;

App::App(const Options& options) : options_(options) {
    if (options_.dtedDir.empty() && !options_.dataRoot.empty()) {
        options_.dtedDir = (fs::path(options_.dataRoot) / "terrain_data" / "dted").string();
    }
}

void App::configureOffline() {
    fs::path dir = exeDir();
    std::error_code ec;
    // GDAL/PROJ data folders, driver path, sidecar probing and HTTP timeout: shared with the terrain converter.
    configureGdalPaths();
    // No disk cache and nothing that could reach a server.
    _putenv_s("OSGEARTH_CACHE_PATH", "");
    // Turns off the rex terrain engine's geometry pool. With it on, a camera
    // close to the ground (about 1 km above it, DTED loaded) crashes this PC
    // with an access violation inside the NVIDIA driver, called from the
    // terrain draw. Found by the self-test's "close" step; with the pool off
    // it passes with full terrain detail and the same frame time.
    _putenv_s("OSGEARTH_REX_NO_POOL", "1");
    for (const auto& entry : fs::directory_iterator(dir, ec)) {
        if (entry.is_directory() && entry.path().filename().string().rfind("osgPlugins-", 0) == 0) {
            osgDB::Registry::instance()->getLibraryFilePathList().push_front(entry.path().string());
        }
    }
    spdlog::info("program folder: {}", dir.string());
}

bool App::init(std::string& error) {
    const double t0 = nowSeconds();
    configureOffline();
    osgEarth::initialize();  // also creates a GL context of its own to read the GPU's capabilities
    const double tEarthLib = nowSeconds();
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
    const double tWindow = nowSeconds();

    // One folder per viewer process, so two viewers never write the same
    // dted.vrt; removed again at exit (exitProcess).
    g_tempDir = fs::temp_directory_path() / ("fc3d-" + std::to_string(GetCurrentProcessId()));
    mapNode_ = buildEarth(options_.dtedDir, g_tempDir.string());
    const double tMap = nowSeconds();
    root_ = new osg::Group();
    root_->addChild(mapNode_.get());
    viewer_.setSceneData(root_.get());
    std::string basemap = (fs::path(options_.dataRoot) / "fgcore" / "data" / "tile_cache").string();
    setImagery(mapNode_.get(), basemap, "");

    manipulator_ = new osgEarth::Util::EarthManipulator();
    // Follow SUT tethers the camera to the aircraft, and a tethered camera
    // cannot pan, so before this only zoom (and rotate) worked until the
    // viewer restarted. A pan (left drag) or a go-to (double-click) now ends
    // the tether and the camera is free again; rotate and zoom keep following.
    using EM = osgEarth::Util::EarthManipulator;
    manipulator_->getSettings()->getBreakTetherActions().push_back(EM::ACTION_PAN);
    manipulator_->getSettings()->getBreakTetherActions().push_back(EM::ACTION_GOTO);
    viewer_.setCameraManipulator(manipulator_.get());
    osgEarth::Viewpoint home;
    home.focalPoint() = osgEarth::GeoPoint(mapNode_->getMapSRS()->getGeographicSRS(), 76.5, 13.0, 0.0,
                                           osgEarth::ALTMODE_ABSOLUTE);
    home.heading() = osgEarth::Angle(0.0, osgEarth::Units::DEGREES);
    home.pitch() = osgEarth::Angle(-60.0, osgEarth::Units::DEGREES);
    home.range() = osgEarth::Distance(600000.0, osgEarth::Units::METERS);
    manipulator_->setHomeViewpoint(home);
    manipulator_->setViewpoint(home);

    objects_ = std::make_unique<ObjectSet>(mapNode_.get());
    overlays_ = std::make_unique<Overlays>(mapNode_.get(), *objects_);
    overlays_->setTables(&tables_, &maskEntries_);
    viewshed_ = std::make_unique<Viewshed>(mapNode_.get());
    terrain_ = std::make_unique<TerrainLayers>(mapNode_.get(), g_tempDir.string());
    camera->setPreDrawCallback(new ViewshedUpdater(*viewshed_, sutAltM_));
    camera_ = std::make_unique<CameraControl>(manipulator_.get(), mapNode_.get());
    // The edit handler goes first: it marks the events it uses as handled,
    // so the key forwarder skips an Esc that cancelled a drag and the
    // EarthManipulator (which always runs after the handlers) ignores a
    // drag that moves an object.
    terrainEdit_ = new TerrainEditHandler(mapNode_.get(), [this](const std::string& line) { send(line); });
    edit_ = new EditHandler(*objects_, mapNode_.get(), [this](const std::string& line) { send(line); });
    keys_ = new KeyForwarder(*this);
    viewer_.addEventHandler(terrainEdit_.get());  // first: the terrain tools see every event before E1's
    viewer_.addEventHandler(edit_.get());
    viewer_.addEventHandler(keys_.get());

    viewer_.realize();
    const double tEnd = nowSeconds();
    // Where start-up time went, one line: osgEarth's initialize (on this PC about 1.5 s, mostly loading the GL
    // driver for its capability context), this window and its GL context, building the map, everything else.
    spdlog::info("window {:#x} ready, {}x{}", reinterpret_cast<std::uintptr_t>(hwnd_), width, height);
    spdlog::info("start-up: {:.0f} ms (osgEarth {:.0f}, window and GL {:.0f}, map {:.0f}, rest {:.0f})",
                 (tEnd - t0) * 1000.0, (tEarthLib - t0) * 1000.0, (tWindow - tEarthLib) * 1000.0,
                 (tMap - tWindow) * 1000.0, (tEnd - tMap) * 1000.0);
    return true;
}

void App::showStandalone() {
    // The window is now the user's own, with nothing from FlightCore around
    // it to toggle full screen, so F11 gets OSG's window-size handler. Its
    // other keys (resolution up/down) are disabled with key 0, which no
    // event carries. It goes first in the handler list so it sees F11 before
    // the key forwarder, which marks the key handled.
    osg::ref_ptr<osgViewer::WindowSizeHandler> sizeHandler = new osgViewer::WindowSizeHandler();
    sizeHandler->setKeyEventToggleFullscreen(osgGA::GUIEventAdapter::KEY_F11);
    sizeHandler->setChangeWindowedResolution(false);
    sizeHandler->setKeyEventWindowedResolutionUp(0);
    sizeHandler->setKeyEventWindowedResolutionDown(0);
    viewer_.getEventHandlers().push_front(sizeHandler.get());
    SetParent(hwnd_, nullptr);
    SetWindowLongPtrW(hwnd_, GWL_STYLE, WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_CLIPSIBLINGS);
    SetWindowPos(hwnd_, nullptr, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED);
    ShowWindow(hwnd_, SW_SHOWNORMAL);
    SetForegroundWindow(hwnd_);
    spdlog::info("standalone: showing the viewer's own window");
}

// Dispatches one message to the part that handles it.
void App::apply(const Incoming& message, double now_s) {
    if (const auto* scene = std::get_if<SceneMsg>(&message)) {
        objects_->applyScene(*scene);
        overlays_->applyScene(*scene);
        setImagery(mapNode_.get(), scene->basemap, scene->layers.labels ? scene->labels_dir : "");
        layers_ = scene->layers;
        objects_->setLabelsVisible(layers_.labels);
        objects_->setHandlesVisible(layers_.edit);
        edit_->applyScene(*scene);  // group E: route handles and height units
        updateEditEnabled();
        viewshed_->setEnabled(layers_.viewshed);
    } else if (const auto* terrain = std::get_if<TerrainMsg>(&message)) {
        terrain_->apply(*terrain);
        objects_->reclamp();  // ground objects take their height from the new ground
    } else if (const auto* ui = std::get_if<TerrainUiMsg>(&message)) {
        terrainEdit_->apply(*ui);
        updateEditEnabled();
    } else if (const auto* masks = std::get_if<MasksMsg>(&message)) {
        applyMasks(*masks);
    } else if (const auto* state = std::get_if<StateMsg>(&message)) {
        objects_->applyState(*state, now_s);
        overlays_->applyState(*state);
    } else if (const auto* camera = std::get_if<CameraMsg>(&message)) {
        camera_->apply(*camera, *objects_);
    } else if (const auto* visible = std::get_if<VisibleMsg>(&message)) {
        visible_ = visible->value;
        spdlog::info("visible: {}", visible_);
    } else if (std::holds_alternative<StandaloneMsg>(message)) {
        showStandalone();
    } else if (std::holds_alternative<QuitMsg>(message)) {
        spdlog::info("quit received");
        viewer_.setDone(true);
    }
}

void App::updateEditEnabled() {
    edit_->setEnabled(layers_.edit && !terrainEdit_->toolLive());
    edit_->setSelectSuppressed(terrainEdit_->toolLive());
}

void App::applyMasks(const MasksMsg& masks) {
    bool tablesChanged = false;
    std::map<std::string, MaskEntry> entries;
    std::vector<std::string> order;
    for (const MaskEntry& entry : masks.emitters) {
        auto old = maskEntries_.find(entry.id);
        bool loaded = tables_.count(entry.id) && old != maskEntries_.end() && old->second.file == entry.file;
        if (!loaded) {
            std::string error;
            std::optional<HorizonTable> table = loadFcmask(entry.file, error);
            if (!table) {
                spdlog::warn("masks: skipping emitter {}: {}", entry.id, error);
                continue;
            }
            tables_[entry.id] = std::move(*table);
            tablesChanged = true;
        }
        if (!entries.count(entry.id)) order.push_back(entry.id);
        entries[entry.id] = entry;
    }
    for (auto it = tables_.begin(); it != tables_.end();) {
        if (entries.count(it->first)) {
            ++it;
        } else {
            it = tables_.erase(it);
            tablesChanged = true;
        }
    }
    maskEntries_ = std::move(entries);
    maskOrder_ = std::move(order);
    // A table reloaded in place (or a new one where an old one was freed) can keep its address, which
    // the viewshed compares to decide on a re-upload: clearing first forces it.
    if (tablesChanged) viewshed_->setEmitters({});
    chooseViewsheds();
    overlays_->setTables(&tables_, &maskEntries_);  // rebuilds the fences if a table or range changed
    spdlog::info("masks: {} table(s) loaded, viewshed on for {}", tables_.size(), viewshed_->layerCount());
}

void App::chooseViewsheds() {
    std::vector<ViewshedEmitter> chosen;
    size_t wanted = 0;
    for (const std::string& id : maskOrder_) {
        const MaskEntry& entry = maskEntries_.at(id);
        auto table = tables_.find(id);
        if (!entry.on || table == tables_.end() || (entry.mode == "sut" && !sutPlaced_)) continue;
        if (++wanted > Viewshed::kMaxEmitters) continue;
        chosen.push_back({&table->second, entry.mode == "agl", entry.mode == "sut", entry.height_m, entry.range_m});
    }
    if (wanted > Viewshed::kMaxEmitters && !warnedTooManyViewsheds_) {
        spdlog::warn("masks: {} emitters have the viewshed on; the 3D view draws the first {}", wanted,
                     Viewshed::kMaxEmitters);
        warnedTooManyViewsheds_ = true;
    }
    viewshed_->setEmitters(chosen);
}

void App::updateScene(double now_s) {
    objects_->update(now_s - kRenderDelay, viewer_.getCamera());
    overlays_->update(now_s - kRenderDelay);
    const ObjectNode* sut = objects_->find("sut");
    const bool placed = sut && sut->placed;
    sutAltM_ = placed ? sut->pose.alt_m : 0.0;  // read by the viewshed just before drawing
    if (placed != sutPlaced_) {
        sutPlaced_ = placed;
        chooseViewsheds();  // the SUT-altitude viewsheds appear or go with the SUT
    }
}

// The interactive loop; see app.h.
int App::run() {
    Link link;
    std::string error;
    if (!link.connect(options_.port, error)) {
        spdlog::error("cannot reach FlightCore on 127.0.0.1:{}: {}", options_.port, error);
        return 3;
    }
    setSender([&link](const std::string& line) { link.send(line); });
    // Models named by a scene are read on a worker thread here (see ObjectSet::setAsyncModels).
    objects_->setAsyncModels(true);
    // Start paused: nothing is drawn until FlightCore's first visible message, which it sends right after
    // embedding the window, the scene and the terrain (View3DController._on_ready). FlightCore's embedding
    // calls (SetParent, SetWindowPos, SetFocus) wait for this thread to answer the messages they send it;
    // drawing a first frame meanwhile (about 0.3 s, the first one compiles the shaders) blocked FlightCore's
    // window for that long and only drew the empty globe before the scene arrived.
    visible_ = false;
    send(makeReady(options_.token, reinterpret_cast<std::uintptr_t>(hwnd_), "1"));
    spdlog::info("ready sent");
    const double readyAt = nowSeconds();  // for the one "first frame" log line
    bool firstFrame = true;

    std::vector<double> frameMs;
    double lastStats = nowSeconds();
    bool linkOpen = true;
    while (!viewer_.done()) {
        std::vector<Incoming> inbox;
        linkOpen = link.drain(inbox);
        double now = nowSeconds();
        for (const Incoming& message : inbox) apply(message, now);
        if (!linkOpen) {
            spdlog::warn("FlightCore closed the link; exiting");
            break;
        }
        if (!visible_) {
            // Paused: keep the window responsive, draw nothing. Waits up to 50 ms for the next window message
            // instead of a plain Sleep, so a message another thread sends this window (FlightCore embedding
            // it) is answered at once rather than after up to 50 ms each.
            MSG msg;
            while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
            MsgWaitForMultipleObjects(0, nullptr, FALSE, 50, QS_ALLINPUT);
            continue;
        }
        double start = nowSeconds();
        updateScene(start);
        viewer_.frame();
        frameMs.push_back((nowSeconds() - start) * 1000.0);
        if (firstFrame) {
            firstFrame = false;
            spdlog::info("first frame: {:.0f} ms after ready, drawn in {:.0f} ms", (nowSeconds() - readyAt) * 1000.0,
                         frameMs.back());
        }
        std::string pose = camera_->poseLineIfMoved(start);
        if (!pose.empty()) send(pose);
        if (start - lastStats >= 60.0 && !frameMs.empty()) {
            std::sort(frameMs.begin(), frameMs.end());
            spdlog::info("frame time: median {:.2f} ms over {} frames", frameMs[frameMs.size() / 2], frameMs.size());
            frameMs.clear();
            lastStats = start;
        }
    }
    if (linkOpen) send(camera_->poseLine());
    link.close();
    setSender(nullptr);
    // A quit and the socket closing can arrive in the same drain(): the
    // quit wins, so a clean shutdown never reports "link lost".
    return (linkOpen || viewer_.done()) ? 0 : 4;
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
