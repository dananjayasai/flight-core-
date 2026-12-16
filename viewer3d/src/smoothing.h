// Smooth motion for moving objects. FlightCore sends a state message ten
// times a second; drawing every frame at the newest sample would jerk.
// Each moving object keeps its last two samples, timed by when they
// arrived, and is drawn kRenderDelay seconds in the past, interpolated
// between them. The image runs that much behind, but moves smoothly.
#pragma once
#include <optional>

namespace fc3d {

// How far behind the newest sample objects are drawn (spec: about 100 ms).
constexpr double kRenderDelay = 0.1;

struct Pose {
    double lat = 0, lon = 0, alt_m = 0, heading_deg = 0, pitch_deg = 0, roll_deg = 0;
};

// The pose a fraction f (0..1) of the way from a to b. Lat, alt and pitch
// are linear. Lon, heading and roll take the short way round, so 350 to 10
// degrees passes through 0, and 179.9 to -179.9 crosses the date line.
Pose interpolate(const Pose& a, const Pose& b, double f);

class Smoother {
public:
    // Adds a sample received at time_s. A time not after the newest
    // sample's restarts the history with this sample alone.
    void push(double time_s, const Pose& pose);

    // The pose at time_s: interpolated between the two samples, the older
    // one before it, the newer one after it, the only one if there is one;
    // empty before the first push.
    std::optional<Pose> at(double time_s) const;

private:
    struct Sample {
        double t;
        Pose pose;
    };
    std::optional<Sample> older_, newer_;
};

}  // namespace fc3d
