// See masks.h.
#include "masks.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>

namespace fc3d {

// The arrays are copied straight from the file's little-endian bytes. (std::endian is C++20; this
// project builds as C++17, so GCC's predefined byte-order macros say the same thing.)
static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, ".fcmask arrays are read as native little-endian");

// Rounding to the nearest whole number uses std::lrint, which in the default rounding mode sends exact
// halves to the even neighbour, as Python's round() does, so ties pick the same bearing / grid cell.
static double rad(double deg) { return deg * kPi / 180.0; }
static double deg(double rad) { return rad * 180.0 / kPi; }

// Reads the whole file into memory, validates the header and the length, then memcpys the three arrays
// in file order (ranges float64, angles float32, ridge uint16). u8path turns the UTF-8 text into a wide
// path; an ifstream given the std::string itself would read it in the ANSI code page.
std::optional<HorizonTable> loadFcmask(const std::string& path, std::string& error) {
    std::ifstream in(std::filesystem::u8path(path), std::ios::binary);
    if (!in) {
        error = "cannot open '" + path + "'";
        return std::nullopt;
    }
    std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    constexpr size_t kHeader = 40;  // magic 8, n_az 4, n_range 4, lat/lon/height 3 x 8
    if (raw.size() < kHeader || std::memcmp(raw.data(), "FCMASK1\0", 8) != 0) {
        error = "'" + path + "' is not an .fcmask file (bad magic)";
        return std::nullopt;
    }
    uint32_t nAz = 0, nRange = 0;
    HorizonTable t;
    std::memcpy(&nAz, raw.data() + 8, 4);
    std::memcpy(&nRange, raw.data() + 12, 4);
    std::memcpy(&t.lat, raw.data() + 16, 8);
    std::memcpy(&t.lon, raw.data() + 24, 8);
    std::memcpy(&t.height_m, raw.data() + 32, 8);
    if (nAz != 720 || nRange < 1 || nRange > 65535) {
        error = "'" + path + "': bad sizes " + std::to_string(nAz) + " x " + std::to_string(nRange);
        return std::nullopt;
    }
    const size_t n = nRange, cells = size_t(nAz) * n;
    if (raw.size() != kHeader + 8 * n + 6 * cells) {
        error = "'" + path + "': wrong length " + std::to_string(raw.size());
        return std::nullopt;
    }
    t.nAz = int(nAz);
    t.nRange = int(nRange);
    t.ranges.resize(n);
    t.angles.resize(cells);
    t.ridge.resize(cells);
    const char* p = raw.data() + kHeader;
    std::memcpy(t.ranges.data(), p, 8 * n);
    std::memcpy(t.angles.data(), p + 8 * n, 4 * cells);
    std::memcpy(t.ridge.data(), p + 8 * n + 4 * cells, 2 * cells);
    return t;
}

int nearerBearing(double az_deg) { return int(std::lrint(wrap360(az_deg) / kAzStepDeg)) % 720; }

// lower_bound over the nearer bearing's row: the first sample whose running maximum is >= el_deg.
double cutRange(const HorizonTable& t, double az_deg, double el_deg) {
    const float* row = t.angles.data() + size_t(nearerBearing(az_deg)) * t.nRange;
    const float* hit = std::lower_bound(row, row + t.nRange, el_deg,
                                        [](float a, double e) { return double(a) < e; });
    if (hit == row + t.nRange) return std::numeric_limits<double>::infinity();
    return t.ranges[size_t(hit - row)];
}

// The last sample's ridge index names the sample that sets the running maximum over the whole row.
FencePoint fencePoint(const HorizonTable& t, int i) {
    int k = t.ridge[size_t(i) * t.nRange + t.nRange - 1];
    return {t.ranges[size_t(k)], double(t.angle(i, k))};
}

double heightAlong(double height_m, double range_m, double el_deg) {
    return height_m + range_m * std::tan(rad(el_deg)) + range_m * range_m / (2.0 * kEffectiveEarthRadiusM);
}

// phi2 = asin(sin phi1 cos d + cos phi1 sin d cos theta);
// lambda2 = lambda1 + atan2(sin theta sin d cos phi1, cos d - sin phi1 sin phi2).
void destination(double lat, double lon, double az_deg, double dist_m, double& outLat, double& outLon) {
    double phi1 = rad(lat), lambda1 = rad(lon), theta = rad(az_deg), d = dist_m / kEarthRadiusM;
    double phi2 = std::asin(std::sin(phi1) * std::cos(d) + std::cos(phi1) * std::sin(d) * std::cos(theta));
    double lambda2 = lambda1 + std::atan2(std::sin(theta) * std::sin(d) * std::cos(phi1),
                                          std::cos(d) - std::sin(phi1) * std::sin(phi2));
    outLat = deg(phi2);
    outLon = std::fmod(deg(lambda2) + 540.0, 360.0) - 180.0;
}

static const char kB64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

// Three bytes to four characters; the last group is padded with '='.
std::string base64Encode(const std::vector<uint8_t>& bytes) {
    std::string out;
    out.reserve((bytes.size() + 2) / 3 * 4);
    for (size_t i = 0; i < bytes.size(); i += 3) {
        uint32_t v = uint32_t(bytes[i]) << 16;
        if (i + 1 < bytes.size()) v |= uint32_t(bytes[i + 1]) << 8;
        if (i + 2 < bytes.size()) v |= bytes[i + 2];
        out += kB64[(v >> 18) & 63];
        out += kB64[(v >> 12) & 63];
        out += i + 1 < bytes.size() ? kB64[(v >> 6) & 63] : '=';
        out += i + 2 < bytes.size() ? kB64[v & 63] : '=';
    }
    return out;
}

// Standard base64 decode: four characters to three bytes, '=' only as trailing padding. False on any
// other character or a length that is not a multiple of four.
static bool base64Decode(const std::string& in, std::vector<uint8_t>& out) {
    if (in.size() % 4 != 0) return false;
    auto value = [](char c) -> int {
        const char* p = std::strchr(kB64, c);
        return c && p ? int(p - kB64) : -1;
    };
    out.clear();
    out.reserve(in.size() / 4 * 3);
    for (size_t i = 0; i < in.size(); i += 4) {
        bool last = i + 4 == in.size();
        int pad = (in[i + 3] == '=') + (in[i + 2] == '=');
        if (pad && !last) return false;
        if (in[i + 2] == '=' && in[i + 3] != '=') return false;
        int a = value(in[i]), b = value(in[i + 1]);
        int c = pad >= 2 ? 0 : value(in[i + 2]);
        int d = pad >= 1 ? 0 : value(in[i + 3]);
        if (a < 0 || b < 0 || c < 0 || d < 0) return false;
        uint32_t v = uint32_t(a) << 18 | uint32_t(b) << 12 | uint32_t(c) << 6 | uint32_t(d);
        out.push_back(uint8_t(v >> 16));
        if (pad < 2) out.push_back(uint8_t(v >> 8));
        if (pad < 1) out.push_back(uint8_t(v));
    }
    return true;
}

constexpr size_t kBodyRows = 181, kBodyCols = 360;

// Base64 to the packed bytes, length check, then bit j of the grid is byte j/8's bit (7 - j%8).
std::optional<std::vector<uint8_t>> decodeBodyMask(const std::string& base64, std::string& error) {
    std::vector<uint8_t> packed;
    if (!base64Decode(base64, packed)) {
        error = "body mask: bad base64";
        return std::nullopt;
    }
    const size_t cells = kBodyRows * kBodyCols;
    if (packed.size() != (cells + 7) / 8) {
        error = "body mask: " + std::to_string(packed.size()) + " bytes, expected " + std::to_string((cells + 7) / 8);
        return std::nullopt;
    }
    std::vector<uint8_t> grid(cells);
    for (size_t j = 0; j < cells; ++j) grid[j] = (packed[j / 8] >> (7 - j % 8)) & 1;
    return grid;
}

bool bodyBlocked(const std::vector<uint8_t>& grid, double az_deg, double el_deg) {
    long row = std::clamp(std::lrint(el_deg) + 90L, 0L, long(kBodyRows) - 1);
    long col = ((std::lrint(az_deg) % 360L) + 360L) % 360L;
    return grid[size_t(row) * kBodyCols + size_t(col)] != 0;
}

// The Python body_direction, step for step (see masks.h).
void bodyDirection(double heading, double pitch, double roll, double az, double el, double& azBody, double& elBody) {
    double h = rad(heading), p = rad(pitch), r = rad(roll), a = rad(az), e = rad(el);
    Vec3 v{std::sin(a) * std::cos(e), std::cos(a) * std::cos(e), std::sin(e)};
    Vec3 f{std::sin(h) * std::cos(p), std::cos(h) * std::cos(p), std::sin(p)};
    Vec3 r0{std::cos(h), -std::sin(h), 0.0};
    Vec3 u0{-std::sin(h) * std::sin(p), -std::cos(h) * std::sin(p), std::cos(p)};
    double cr = std::cos(r), sr = std::sin(r);
    Vec3 right{r0.x * cr - u0.x * sr, r0.y * cr - u0.y * sr, r0.z * cr - u0.z * sr};
    Vec3 up{u0.x * cr + r0.x * sr, u0.y * cr + r0.y * sr, u0.z * cr + r0.z * sr};
    double x = v.x * f.x + v.y * f.y + v.z * f.z;
    double y = v.x * right.x + v.y * right.y + v.z * right.z;
    double z = v.x * up.x + v.y * up.y + v.z * up.z;
    azBody = std::fmod(deg(std::atan2(y, x)) + 360.0, 360.0);
    elBody = deg(std::asin(std::clamp(z, -1.0, 1.0)));
}

// For each vertex: its ENU direction through rotation, the limit there, and a shrink toward the apex
// when the vertex lies beyond it.
void cutMesh(Mesh& mesh, const Mat3& rotation, const std::function<double(double az, double el)>& limit) {
    for (Vec3& v : mesh.vertices) {
        double len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
        if (len <= 1e-9) continue;
        Vec3 dir = rotation.apply(v);
        double az = bearingEnu(dir.x, dir.y);
        double el = deg(std::asin(std::clamp(dir.z / len, -1.0, 1.0)));
        double lim = limit(az, el);
        if (lim < len) {
            double s = std::max(lim, 0.0) / len;
            v = {v.x * s, v.y * s, v.z * s};
        }
    }
}

}  // namespace fc3d
