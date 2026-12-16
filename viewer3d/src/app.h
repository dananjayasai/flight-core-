// App owns the viewer's parts and its life cycle: the hidden window and GL
// context, the osgViewer, the osgEarth globe and (from later tasks) the
// objects, overlays, camera, edit handler and FlightCore link. main()
// builds one App from the command line and runs it.
#pragma once
#include <windows.h>

#include <string>

#include <osg/Group>
#include <osg/ref_ptr>
#include <osgEarth/MapNode>
#include <osgViewer/Viewer>

namespace fc3d {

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
};

class App {
public:
    explicit App(const Options& options);

    // Sets the offline environment, creates the hidden window (1920x1080
    // for the self-test, 1280x720 otherwise) and its GL context, the viewer
    // and the globe with the default basemap
    // (<data-root>/fgcore/data/tile_cache). The self-test renders into an
    // off-screen framebuffer, so nothing ever appears on screen. False with
    // error on failure.
    bool init(std::string& error);

    osgViewer::Viewer& viewer() { return viewer_; }
    osgEarth::MapNode* mapNode() { return mapNode_.get(); }
    HWND hwnd() const { return hwnd_; }
    const Options& options() const { return options_; }

private:
    // Points GDAL/PROJ at the data bundled next to fc3d.exe, turns every
    // osgEarth cache off and adds the bundled plugin folder to OSG's search
    // path. Must run before osgEarth::initialize().
    void configureOffline();

    Options options_;
    HWND hwnd_ = nullptr;
    osgViewer::Viewer viewer_;
    osg::ref_ptr<osg::Group> root_;
    osg::ref_ptr<osgEarth::MapNode> mapNode_;
};

// --load-model: reads the model file with OSG and returns 0 if it loaded
// (with a node count logged), 1 if not.
int loadModelCheck(const std::string& path);

}  // namespace fc3d
