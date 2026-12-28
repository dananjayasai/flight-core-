// Pure maths for the viewer, no OSG: 3x3 rotations between FlightGear's
// model frame and local East-North-Up (ENU), compass helpers, flat-Earth
// ENU offsets, and the cone / sector meshes the beam, dome and coverage
// overlays draw. Unit-tested in tests/test_geometry.cpp.
//
// Frames: ENU is x = east, y = north, z = up (osgEarth's local frame at a
// GeoTransform). FlightGear models use x = aft, y = right, z = up.
#pragma once
#include <vector>

namespace fc3d {

constexpr double kPi = 3.14159265358979323846;

struct Vec3 {
    double x = 0, y = 0, z = 0;
};

// A 3x3 matrix used on column vectors: apply(v) = M * v.
struct Mat3 {
    double m[3][3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    Vec3 apply(const Vec3& v) const;
    Mat3 operator*(const Mat3& other) const;
};

// Triangles as index triples into vertices. The meshes are wound outward:
// the domes and beams are drawn far shell only (front faces culled, see
// meshGeode), so a mesh wound the other way would vanish.
struct Mesh {
    std::vector<Vec3> vertices;
    std::vector<unsigned> triangles;
};

// Unit vector in ENU for a compass azimuth (clockwise from north) and an
// elevation above the horizontal, both in degrees.
Vec3 directionEnu(double az_deg, double el_deg);

// Right-handed rotations about the x, y and z axes by deg degrees.
Mat3 rotX(double deg);
Mat3 rotY(double deg);
Mat3 rotZ(double deg);

// FlightGear model frame -> ENU for a body at compass heading h, pitch p
// (nose up positive) and roll r (right wing down positive):
// rotZ(-h) * rotX(p) * rotY(r) * rotZ(-90). rotZ(-90) first turns the
// FlightGear nose (-x) to north and its right wing (+y) to east.
Mat3 bodyToEnu(double heading_deg, double pitch_deg, double roll_deg);

// The rotation part of a FlightGear XML <offsets> block, as SimGear's
// makeOffsetsMatrix (simgear/scene/model/model.cxx) builds it: pitch about
// y first, then roll about x, then heading about z, each right-handed about
// the model axes (x aft, y right, z up), no sign flips. In column-vector
// form: rotZ(heading) * rotX(roll) * rotY(pitch).
Mat3 modelOffsets(double heading_deg, double pitch_deg, double roll_deg);

// AC3D model files are Y-up; FlightGear's model frame is Z-up (x aft,
// y right, z up). SimGear turns every .ac file it loads with this
// rotation (its AC3D model-processing policy in ModelRegistry.cxx):
// AC (x, y, z) -> (x, -z, y), which is rotX(90). OSG's own .ac reader
// does not, so the viewer applies it itself; without it an aircraft
// lies on its side with its wings pointing straight up.
Mat3 acToModel();

// deg folded into [0, 360).
double wrap360(double deg);

// The signed turn from from_deg to to_deg the short way round, in (-180, 180].
double shortestDelta(double from_deg, double to_deg);

// Compass bearing (0..360) of a direction given in metres east and north.
double bearingEnu(double east_m, double north_m);

// Metres east (x) and north (y) from point 0 to point 1 on a local flat
// Earth (111,320 m per degree of longitude at the equator times
// cos(lat0); 110,574 m per degree of latitude). Accurate to well under 1%
// over the few kilometres a drag covers. z is 0.
Vec3 enuOffset(double lat0, double lon0, double lat1, double lon1);

// An elliptical cone from the origin out to range_m, pointing north and
// level (az 0, el 0), half_az_deg wide either side and half_el_deg high
// either side. Vertex 0 is the apex, vertices 1..segments the far ring
// (ring vertex i at angle t = 2*pi*i/segments: azimuth half_az*cos t,
// elevation half_el*sin t), the last vertex the centre of the far cap.
// 2 * segments triangles.
Mesh coneMesh(double half_az_deg, double half_el_deg, double range_m, int segments);

// A spherical sector centred on north: azimuth -half_az..+half_az, elevation
// el_min..el_max, radius range_m. Vertices: an (az_steps+1) x (el_steps+1)
// grid on the outer surface (row by row in elevation, each row west to east),
// then the apex at the origin. Triangles: the outer surface, plus flat side
// faces to the apex. The left and right sides are omitted when half_az >=
// 180 (a full circle has no sides). The bottom face is omitted when el_min
// <= -90 and the top face when el_max >= 90 (those edges collapse to a
// point). Every face is wound counter-clockwise seen from outside, like
// coneMesh.
Mesh sectorMesh(double half_az_deg, double el_min_deg, double el_max_deg, double range_m, int az_steps,
                int el_steps);

}  // namespace fc3d
