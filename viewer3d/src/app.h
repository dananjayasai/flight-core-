// App owns the viewer's parts and its life cycle: the hidden window and GL
// context, the osgViewer, the osgEarth globe, the objects, the camera
// control and (from Tasks 5 and 6) the overlays and the edit handler.
// main() builds one App from the command line, then either runs the
// self-test or run(), the interactive loop connected to FlightCore.
#pragma once
#include <windows.h>

#include <functional>
#include <map>
#include <memory>
#include <string>

#include <osg/Group>
#include <osg/ref_ptr>
#include <osgEarth/EarthManipulator>
#include <osgEarth/MapNode>
#include <osgGA/GUIEventHandler>
#include <osgViewer/Viewer>

#include "masks.h"
#include "messages.h"

namespace fc3d {

class ObjectSet;
class CameraControl;
class Overlays;
class EditHandler;
class TerrainEditHandler;
class Viewshed;
class TerrainLayers;

// Seconds on a steady clock (the viewer's own time base for smoothing).
double nowSeconds();

// Flushes the log and stdout, then ends the process with code via
// TerminateProcess. Normal exit hangs on this PC (OpenGL context and
// osgEarth worker-thread teardown), so every way out of main() uses this.
[[noreturn]] void exitProcess(int code);

// Every command-line value (see main.cpp for the flags).
struct Options {
    int port = 0;                 // --port: FlightCore's 127.0.0.1 port
    std::string token;            // --token: one-time token echoed in "ready"
    std::string logPath;          // --log
    std::string dataRoot;         // --data-root: the FlightCore folder
    std::string dtedDir;          // --dted-dir (default <data-root>/terrain_data/dted)
    std::string selftestPng;      // --selftest: run the self-test, write this PNG
    int selftestEmitters = 64;    // --emitters: emitters in the self-test's performance scene
    std::string loadModel;        // --load-model: only check that this model file loads
    std::string terrainJob;       // --terrain-job: run this E2 converter job file (no window), then exit
};

class App {
public:
    explicit App(const Options& options);
    ~App();

    // Sets the offline environment, creates the hidden window (1920x1080
    // for the self-test, 1280x720 otherwise) and its GL context, the viewer
    // the globe with the default basemap
    // (<data-root>/fgcore/data/tile_cache), the objects, the camera control
    // and the F11/Esc forwarder. The self-test renders into an off-screen
    // framebuffer, so nothing ever appears on screen. False with error on
    // failure.
    bool init(std::string& error);

    // The interactive mode: connects to 127.0.0.1:port, turns on background
    // model reads, sends ready with the window handle and starts paused (it
    // draws from FlightCore's first visible message on), then loops: apply
    // received messages, update and
    // draw a frame (or, while not visible, only keep the window's messages
    // flowing), report the camera pose every 2 s while it moves, log the
    // median frame time once a minute. Returns 0 on quit or when the user
    // closes the standalone window, 4 when FlightCore's side of the link
    // closes, 3 if the link can't be opened.
    int run();

    // Applies one message from FlightCore (now_s times state samples).
    void apply(const Incoming& message, double now_s);

    // Moves and rescales everything for the frame drawn at
    // now_s - kRenderDelay.
    void updateScene(double now_s);

    // Where outgoing lines go: the link in run(), a list in the self-test.
    void setSender(std::function<void(const std::string&)> sender) { sender_ = std::move(sender); }
    void send(const std::string& line) {
        if (sender_) sender_(line);
    }

    osgViewer::Viewer& viewer() { return viewer_; }
    osgEarth::MapNode* mapNode() { return mapNode_.get(); }
    osgEarth::Util::EarthManipulator* manipulator() { return manipulator_.get(); }
    HWND hwnd() const { return hwnd_; }
    const Options& options() const { return options_; }
    const Layers& layers() const { return layers_; }
    ObjectSet& objects() { return *objects_; }
    CameraControl& cameraControl() { return *camera_; }
    Overlays& overlays() { return *overlays_; }
    EditHandler& edit() { return *edit_; }
    TerrainEditHandler& terrainTools() { return *terrainEdit_; }
    Viewshed& viewshed() { return *viewshed_; }
    TerrainLayers& terrain() { return *terrain_; }
    // The loaded horizon tables by emitter id (from the masks message).
    const std::map<std::string, HorizonTable>& tables() const { return tables_; }
    osgGA::GUIEventHandler* keyForwarder() { return keys_.get(); }

private:
    // Points GDAL/PROJ at the data bundled next to fc3d.exe, turns every
    // osgEarth cache off and adds the bundled plugin folder to OSG's search
    // path. Must run before osgEarth::initialize().
    void configureOffline();

    // The masks message: (re)loads each entry's .fcmask (only when its file changed; a failure is
    // logged and the entry skipped), drops tables whose id is gone, re-chooses the viewshed's emitters
    // (chooseViewsheds), then re-hands the overlays both maps so they rebuild the fences when something
    // changed.
    void applyMasks(const MasksMsg& masks);

    // Hands the viewshed the entries with viewshed on and a loaded table, first 16 in message order
    // (logging once when more are chosen). Entries that use the SUT's altitude are left out while the
    // SUT has no position: there is no altitude to compare with, and 0 would tint for a sea-level target.
    void chooseViewsheds();

    // E1's drag-to-edit is on when the toolbar's Edit toggle is on and no terrain drawing tool is live (the
    // terrain tools own the left button then).
    void updateEditEnabled();

    // standalone: gives the window back its title bar and borders, takes
    // it out of any parent and shows it as a normal top-level window.
    void showStandalone();

    Options options_;
    HWND hwnd_ = nullptr;
    osgViewer::Viewer viewer_;
    osg::ref_ptr<osg::Group> root_;
    osg::ref_ptr<osgEarth::MapNode> mapNode_;
    osg::ref_ptr<osgEarth::Util::EarthManipulator> manipulator_;
    osg::ref_ptr<osgGA::GUIEventHandler> keys_;
    osg::ref_ptr<EditHandler> edit_;
    osg::ref_ptr<TerrainEditHandler> terrainEdit_;  // E2: the terrain tools, ahead of edit_ in the handler list
    std::unique_ptr<ObjectSet> objects_;
    std::unique_ptr<CameraControl> camera_;
    std::unique_ptr<Overlays> overlays_;
    std::unique_ptr<Viewshed> viewshed_;
    std::unique_ptr<TerrainLayers> terrain_;       // E2: the import and edit elevation layers
    std::map<std::string, HorizonTable> tables_;    // id -> table, reloaded only when the file changes
    std::map<std::string, MaskEntry> maskEntries_;  // id -> the last masks entry with a loaded table
    std::vector<std::string> maskOrder_;            // the ids in maskEntries_, in message order
    bool sutPlaced_ = false;                        // the SUT has a position (updateScene tracks it)
    double sutAltM_ = 0.0;                          // the SUT's drawn altitude (MSL), unused until sutPlaced_
    bool warnedTooManyViewsheds_ = false;
    std::function<void(const std::string&)> sender_;
    Layers layers_;
    bool visible_ = true;
};

// --load-model: reads the model file with OSG and returns 0 if it loaded
// (logging "model loaded"), 1 (logging an error) if it did not.
int loadModelCheck(const std::string& path);

}  // namespace fc3d
