// See geometry.h.
#include "geometry.h"

#include <algorithm>
#include <cmath>

namespace fc3d {

// Degrees to radians.
static double rad(double deg) { return deg * kPi / 180.0; }

// Multiplies the matrix by a column vector, row by row.
Vec3 Mat3::apply(const Vec3& v) const {
    return {m[0][0] * v.x + m[0][1] * v.y + m[0][2] * v.z, m[1][0] * v.x + m[1][1] * v.y + m[1][2] * v.z,
            m[2][0] * v.x + m[2][1] * v.y + m[2][2] * v.z};
}

// Matrix product this * o, so the right-hand rotation is applied first.
Mat3 Mat3::operator*(const Mat3& o) const {
    Mat3 r;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) r.m[i][j] = m[i][0] * o.m[0][j] + m[i][1] * o.m[1][j] + m[i][2] * o.m[2][j];
    return r;
}

// Spherical to Cartesian: east = sin(az)cos(el), north = cos(az)cos(el), up = sin(el).
Vec3 directionEnu(double az_deg, double el_deg) {
    double a = rad(az_deg), e = rad(el_deg);
    return {std::sin(a) * std::cos(e), std::cos(a) * std::cos(e), std::sin(e)};
}

// Right-handed rotation about x: fills the y/z 2x2 block with cos/sin.
Mat3 rotX(double deg) {
    double c = std::cos(rad(deg)), s = std::sin(rad(deg));
    Mat3 r;
    r.m[1][1] = c; r.m[1][2] = -s;
    r.m[2][1] = s; r.m[2][2] = c;
    return r;
}

// Right-handed rotation about y: fills the x/z 2x2 block with cos/sin.
Mat3 rotY(double deg) {
    double c = std::cos(rad(deg)), s = std::sin(rad(deg));
    Mat3 r;
    r.m[0][0] = c; r.m[0][2] = s;
    r.m[2][0] = -s; r.m[2][2] = c;
    return r;
}

// Right-handed rotation about z: fills the x/y 2x2 block with cos/sin.
Mat3 rotZ(double deg) {
    double c = std::cos(rad(deg)), s = std::sin(rad(deg));
    Mat3 r;
    r.m[0][0] = c; r.m[0][1] = -s;
    r.m[1][0] = s; r.m[1][1] = c;
    return r;
}

// Chains the four rotations in the order documented in geometry.h.
Mat3 bodyToEnu(double heading_deg, double pitch_deg, double roll_deg) {
    return rotZ(-heading_deg) * rotX(pitch_deg) * rotY(roll_deg) * rotZ(-90.0);
}

// Chains pitch (y) first, then roll (x), then heading (z), as SimGear does.
Mat3 modelOffsets(double heading_deg, double pitch_deg, double roll_deg) {
    return rotZ(heading_deg) * rotX(roll_deg) * rotY(pitch_deg);
}

// A right-handed quarter turn about x takes AC's up (y) to z and AC's z to -y.
Mat3 acToModel() { return rotX(90.0); }

// fmod into (-360, 360) then shifts negatives up by 360.
double wrap360(double deg) {
    double d = std::fmod(deg, 360.0);
    if (d < 0) d += 360.0;
    return d >= 360.0 ? 0.0 : d;  // -1e-20 + 360 rounds to exactly 360
}

// Wraps the difference into [0, 360) then folds anything above 180 down by 360.
double shortestDelta(double from_deg, double to_deg) {
    double d = wrap360(to_deg - from_deg);
    return d > 180.0 ? d - 360.0 : d;
}

// atan2(east, north) gives clockwise-from-north; wrap360 makes it 0..360.
double bearingEnu(double east_m, double north_m) { return wrap360(std::atan2(east_m, north_m) * 180.0 / kPi); }

// East = shortest longitude delta * metres-per-degree * cos(lat0); north = latitude delta * metres-per-degree.
Vec3 enuOffset(double lat0, double lon0, double lat1, double lon1) {
    return {shortestDelta(lon0, lon1) * 111320.0 * std::cos(rad(lat0)), (lat1 - lat0) * 110574.0, 0.0};
}

// A direction stretched to a length.
static Vec3 scaled(const Vec3& v, double k) { return {v.x * k, v.y * k, v.z * k}; }

// Builds apex, ring vertices at (az, el) = (half_az cos t, half_el sin t), a cap centre, then side and cap triangles.
Mesh coneMesh(double half_az_deg, double half_el_deg, double range_m, int segments) {
    segments = std::max(segments, 3);  // fewer is not a cone (and would divide by zero)
    Mesh mesh;
    mesh.vertices.push_back({0, 0, 0});
    for (int i = 0; i < segments; ++i) {
        double t = 2.0 * kPi * i / segments;
        mesh.vertices.push_back(scaled(directionEnu(half_az_deg * std::cos(t), half_el_deg * std::sin(t)), range_m));
    }
    const unsigned cap = static_cast<unsigned>(mesh.vertices.size());
    mesh.vertices.push_back(scaled(directionEnu(0, 0), range_m));
    for (int i = 0; i < segments; ++i) {
        unsigned a = 1 + i, b = 1 + (i + 1) % segments;
        mesh.triangles.insert(mesh.triangles.end(), {0u, a, b});   // side
        mesh.triangles.insert(mesh.triangles.end(), {cap, b, a});  // far cap
    }
    return mesh;
}

// Builds the az/el grid on the sphere plus an apex, then surface quads and the optional side, bottom and top faces.
Mesh sectorMesh(double half_az_deg, double el_min_deg, double el_max_deg, double range_m, int az_steps,
                int el_steps) {
    az_steps = std::max(az_steps, 1);  // 0 steps would divide by zero
    el_steps = std::max(el_steps, 1);
    Mesh mesh;
    const int cols = az_steps + 1;
    for (int e = 0; e <= el_steps; ++e) {
        double el = el_min_deg + (el_max_deg - el_min_deg) * e / el_steps;
        for (int a = 0; a <= az_steps; ++a) {
            double az = -half_az_deg + 2.0 * half_az_deg * a / az_steps;
            mesh.vertices.push_back(scaled(directionEnu(az, el), range_m));
        }
    }
    const unsigned apex = static_cast<unsigned>(mesh.vertices.size());
    mesh.vertices.push_back({0, 0, 0});
    auto index = [cols](int e, int a) { return static_cast<unsigned>(e * cols + a); };
    for (int e = 0; e < el_steps; ++e) {
        for (int a = 0; a < az_steps; ++a) {
            mesh.triangles.insert(mesh.triangles.end(), {index(e, a), index(e + 1, a + 1), index(e, a + 1)});
            mesh.triangles.insert(mesh.triangles.end(), {index(e, a), index(e + 1, a), index(e + 1, a + 1)});
        }
    }
    if (half_az_deg < 180.0) {
        for (int e = 0; e < el_steps; ++e) {
            mesh.triangles.insert(mesh.triangles.end(), {apex, index(e + 1, 0), index(e, 0)});
            mesh.triangles.insert(mesh.triangles.end(), {apex, index(e, az_steps), index(e + 1, az_steps)});
        }
    }
    if (el_min_deg > -90.0) {
        for (int a = 0; a < az_steps; ++a)
            mesh.triangles.insert(mesh.triangles.end(), {apex, index(0, a), index(0, a + 1)});
    }
    if (el_max_deg < 90.0) {
        for (int a = 0; a < az_steps; ++a)
            mesh.triangles.insert(mesh.triangles.end(), {apex, index(el_steps, a + 1), index(el_steps, a)});
    }
    return mesh;
}

}  // namespace fc3d
