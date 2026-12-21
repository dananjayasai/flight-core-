// Terrain and body masks for the viewer (E3), pure C++ with no OSG, unit-tested in
// tests/test_masks.cpp against values Python wrote (tests/data/mask_fixture.*).
//
// A HorizonTable is one ground emitter's .fcmask file (fgcore/los/mask_cache.py writes it): for each of
// 720 bearings (0.5 deg apart) and each range sample, the running maximum of the elevation angle the
// terrain subtends from the antenna, and the index of the sample that set it (the ridge). The viewer
// reads the same files Python built for the fence, the beam cuts and the viewshed shader. Like Python
// (ruling 4), the ridge and the cut use the nearer of the two table bearings; only the required
// elevation (in the shader) blends between them.
//
// A body mask is the [181, 360] 1-degree Az-El grid of an attachment's own platform blocking its view,
// sent base64-encoded (numpy packbits, row = round(el) + 90, column = round(az) % 360).
#pragma once
#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <vector>

#include "geometry.h"

namespace fc3d {

// One .fcmask file in memory.
struct HorizonTable {
    double lat = 0, lon = 0, height_m = 0;  // antenna position, height above MSL
    int nAz = 0, nRange = 0;
    std::vector<double> ranges;    // [nRange] horizontal ranges of the samples, metres, increasing
    std::vector<float> angles;     // [nAz * nRange], row-major by bearing: running max angle, degrees
    std::vector<uint16_t> ridge;   // [nAz * nRange]: index of the sample that set that maximum
    // The running maximum angle at bearing index i, range sample k.
    float angle(int i, int k) const { return angles[size_t(i) * nRange + k]; }
};

constexpr double kAzStepDeg = 0.5;
constexpr double kEarthRadiusM = 6371000.0;
constexpr double kEffectiveEarthRadiusM = kEarthRadiusM * 4.0 / 3.0;

// Reads an .fcmask file: checks the magic "FCMASK1\0", nAz == 720, 1 <= nRange <= 65535 and the exact
// file length 40 + 8n + 6*720*n, then copies the little-endian arrays. Nothing, with error set to the
// reason, when the file is missing or any check fails. path is UTF-8 (as it arrives in the JSON message)
// and is opened through its wide form, so a folder with non-ASCII letters works on every Windows locale.
std::optional<HorizonTable> loadFcmask(const std::string& path, std::string& error);

// The table bearing index nearest az_deg: round(wrap360(az) / 0.5) % 720 (halves to even, as Python).
int nearerBearing(double az_deg);

// Horizontal range (metres) where a ray from the antenna at this bearing (nearer table bearing) and
// elevation first meets terrain: the first sample whose running maximum is at least el_deg, found by
// binary search (rows never decrease, like numpy searchsorted side="left"). +infinity when the ray
// clears every sample.
double cutRange(const HorizonTable& t, double az_deg, double el_deg);

// One fence post: the ridge that hides the most at bearing i over the whole table, i.e. the sample
// ridge[i][nRange-1] points at, with its range and its angle from the antenna.
struct FencePoint { double range_m = 0, angle_deg = 0; };
FencePoint fencePoint(const HorizonTable& t, int i);

// Height above MSL of the point at horizontal range_m on a ray leaving height_m at el_deg, on the 4/3
// Earth: h + r tan(e) + r^2 / (2 R_eff). The inverse of the elevation angle the table stores.
double heightAlong(double height_m, double range_m, double el_deg);

// The great-circle destination from lat/lon along compass bearing az_deg for dist_m metres on a sphere
// of radius 6371000 (the direct formula fgcore/mapping/geo.py uses). Longitude comes back in -180..180.
void destination(double lat, double lon, double az_deg, double dist_m, double& outLat, double& outLon);

// Standard base64 (RFC 4648, '=' padding) of bytes. Used by the tests to build body-mask input.
std::string base64Encode(const std::vector<uint8_t>& bytes);

// Decodes a body mask: base64 to exactly (181*360 + 7) / 8 bytes, then unpacked most significant bit
// first into 181*360 bytes of 0 (clear) or 1 (blocked), row-major by elevation row. Nothing, with
// error set, on bad base64 or a wrong length.
std::optional<std::vector<uint8_t>> decodeBodyMask(const std::string& base64, std::string& error);

// True when the grid blocks body direction (az_deg, el_deg): row clamp(round(el) + 90, 0, 180),
// column round(az) mod 360 (halves to even, as Python's round).
bool bodyBlocked(const std::vector<uint8_t>& grid, double az_deg, double el_deg);

// The body-frame azimuth (0..360, clockwise from the nose seen from above) and elevation (above the
// body x-y plane) of a world direction (compass az, el above the local horizontal) for a platform at
// heading/pitch/roll, all degrees. A line-for-line port of fgcore/los/body_mask.py body_direction:
// forward f from heading and pitch, the level right wing r0 and its perpendicular up u0, roll turns
// r0/u0 about f, and the direction's components along forward/right/up give the angles.
void bodyDirection(double heading, double pitch, double roll, double az, double el, double& azBody, double& elBody);

// Scales every non-apex vertex of a beam mesh (drawn north/level, then turned by `rotation` into ENU)
// so its distance from the apex is at most limit(az, el) of its ENU direction; 0 collapses it to the apex.
// The apex is the origin; vertices shorter than 1e-9 m are left alone.
void cutMesh(Mesh& mesh, const Mat3& rotation, const std::function<double(double az, double el)>& limit);

}  // namespace fc3d
