// fc3d.exe - FlightCore's offline osgEarth 3D viewer (sub-project E1).
//
// FlightCore starts it as:
//   fc3d.exe --port N --token T --log PATH --data-root DIR --dted-dir DIR
// and it then connects back to 127.0.0.1:N (see app.cpp). Two other modes:
//   fc3d.exe --selftest OUT.png [--emitters N] --data-root DIR [--dted-dir DIR]
//       renders a fixed scene off-screen and prints SELFTEST_OK/FAILED;
//   fc3d.exe --load-model FILE
//       only checks that a model file loads;
//   fc3d.exe --terrain-job JOB.json [--log PATH]
//       the E2 terrain converter (inspect/convert/grid), no window (see terrain_job.h).
// Exit codes: 0 success, 1 self-test or model check failed, 2 bad command
// line, 3 start-up failed or FlightCore unreachable, 4 FlightCore closed the link.
#include <cstdio>
#include <cstdlib>
#include <string>

#include <windows.h>

#include <spdlog/spdlog.h>

#include "app.h"
#include "log.h"
#include "selftest.h"
#include "terrain_job.h"

namespace {

// Reads "--name value" pairs into options. Returns false with error set
// for an unknown flag or a flag missing its value.
bool parseArgs(int argc, char** argv, fc3d::Options& options, std::string& error) {
    for (int i = 1; i < argc; ++i) {
        std::string flag = argv[i];
        if (i + 1 >= argc) {
            error = "missing value after " + flag;
            return false;
        }
        std::string value = argv[++i];
        if (flag == "--port") options.port = std::atoi(value.c_str());
        else if (flag == "--token") options.token = value;
        else if (flag == "--log") options.logPath = value;
        else if (flag == "--data-root") options.dataRoot = value;
        else if (flag == "--dted-dir") options.dtedDir = value;
        else if (flag == "--selftest") options.selftestPng = value;
        else if (flag == "--emitters") options.selftestEmitters = std::atoi(value.c_str());
        else if (flag == "--load-model") options.loadModel = value;
        else if (flag == "--terrain-job") options.terrainJob = value;
        else {
            error = "unknown option " + flag;
            return false;
        }
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    fc3d::Options options;
    std::string error;
    if (!parseArgs(argc, argv, options, error)) {
        std::fprintf(stderr, "%s\n", error.c_str());
        return 2;
    }
    fc3d::openLog(options.logPath);
    if (!options.loadModel.empty()) return fc3d::loadModelCheck(options.loadModel);
    // E2 converter: runs before any App exists, so no window or GL context is ever made.
    if (!options.terrainJob.empty()) fc3d::exitProcess(fc3d::runTerrainJob(options.terrainJob));

    fc3d::App app(options);
    if (!app.init(error)) {
        spdlog::error("start-up failed: {}", error);
        std::fprintf(stderr, "start-up failed: %s\n", error.c_str());
        fc3d::exitProcess(3);
    }
    if (!options.selftestPng.empty()) {
        fc3d::exitProcess(fc3d::runSelftest(app));
    }
    if (options.port <= 0 || options.token.empty()) {
        spdlog::error("interactive mode needs --port and --token");
        fc3d::exitProcess(2);
    }
    // Same direct exit as the self-test (see exitProcess in app.h).
    fc3d::exitProcess(app.run());
}
