// E2: the window-free terrain converter, run as `fc3d.exe --terrain-job JOB.json [--log PATH]`.
// It uses the GDAL the viewer already ships to inspect, convert and grid terrain files, in its own
// process so a bad file can never crash FlightCore (spec 5.1). A job file names an action
// (inspect, convert, grid, translate); the outcome is written to the job's "result" path as JSON and
// progress goes to stdout as `PROGRESS <0..1> <text>` lines. No window or GPU is touched.
#pragma once
#include <string>
#include <vector>

#include <nlohmann/json.hpp>

namespace fc3d {

// Points GDAL and PROJ at the data bundled beside the program and turns off everything that could
// reach a network (no driver plug-ins, 1 s HTTP timeout, no directory listings but sidecar probing on, which
// EHdr needs to find its .hdr). Shared by App::configureOffline and runTerrainJob.
void configureGdalPaths();

// Converter-process-only GDAL lockdown, called before any file is opened: deregisters every driver except the
// 14 plain raster formats user files may be opened with and MEM, which leaves no driver that follows a path or
// URL stored in a file (VRT, MRF, GTI ...) or talks to a server; restricts /vsicurl/ to an unmatchable extension
// and turns off .aux.xml sidecars. Safe to call again: inspectFile, convertFile and gridPoints call it on entry,
// so drivers re-registered by anything else in the process are removed before a file is opened.
// inspectFile/convertFile also make every path absolute, refuse UNC, /vsi* and URL paths, open only that
// allow-list and hand GDAL an explicit sibling list (GTiff and AAIGrid then look for no overview/mask/.aux
// sidecar; HFA, SRTMHGT, EHdr and ENVI still do), and any sidecar a driver finds can only be read as a plain
// raster. The viewer's own GDAL setup is untouched (it needs VRT for its DTED mosaic).
void configureJobGdal();

// Runs the job file at jobPath. Returns the exit code: 0 finished (the result says ok or not),
// 2 unreadable job or no "result" path, 1 an exception was caught (the result says ok:false).
int runTerrainJob(const std::string& jobPath);

// Reads one terrain file into out (the inspect result entry: file, format, bounds, spacing, srs, geographic,
// unit, vertical, min, max, bands, samples, refused). True when the file is usable; false when out["refused"]
// holds one of the five refusal reasons.
bool inspectFile(const std::string& path, int samples, nlohmann::json& out);

// Writes src as a WGS84 Float32 EHdr file at dst (-32768 void), resampled to the source's own degree
// spacing but never finer than 1/10800 degree, then maps every height h to h*scale + offset. srs overrides
// a missing or wrong source SRS ("" keeps the file's own). False with error on failure.
bool convertFile(const std::string& src, const std::string& dst, double scale, double offset,
                 const std::string& srs, std::string& error);

// Linear-interpolates scattered (lon, lat, height) triples onto a regular EHdr file at dst: cols x rows posts
// at `step` degrees, the upper-left post centred on (west, north). Posts outside the points' convex hull stay void.
bool gridPoints(const std::vector<double>& lonLatH, double west, double north, double step, int cols, int rows,
                const std::string& dst, std::string& error);

}  // namespace fc3d
