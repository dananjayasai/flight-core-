// See smoothing.h.
#include "smoothing.h"

#include "geometry.h"

namespace fc3d {

// lon folded into (-180, 180].
static double wrap180(double lon) {
    double w = wrap360(lon + 180.0) - 180.0;
    return w == -180.0 ? 180.0 : w;
}

// Linear for lat/alt/pitch; short-way-round via shortestDelta for lon/heading/roll.
Pose interpolate(const Pose& a, const Pose& b, double f) {
    Pose p;
    p.lat = a.lat + (b.lat - a.lat) * f;
    p.lon = wrap180(a.lon + shortestDelta(a.lon, b.lon) * f);
    p.alt_m = a.alt_m + (b.alt_m - a.alt_m) * f;
    p.heading_deg = wrap360(a.heading_deg + shortestDelta(a.heading_deg, b.heading_deg) * f);
    p.pitch_deg = a.pitch_deg + (b.pitch_deg - a.pitch_deg) * f;
    p.roll_deg = a.roll_deg + shortestDelta(a.roll_deg, b.roll_deg) * f;
    return p;
}

// Shifts newer to older and stores the new sample; resets the history on a non-increasing time.
void Smoother::push(double time_s, const Pose& pose) {
    if (newer_ && time_s <= newer_->t) {
        older_.reset();
        newer_ = Sample{time_s, pose};
        return;
    }
    older_ = newer_;
    newer_ = Sample{time_s, pose};
}

// Clamps to the ends and linearly interpolates between the two stored samples.
std::optional<Pose> Smoother::at(double time_s) const {
    if (!newer_) return std::nullopt;
    if (!older_ || time_s >= newer_->t) return newer_->pose;
    if (time_s <= older_->t) return older_->pose;
    double f = (time_s - older_->t) / (newer_->t - older_->t);
    return interpolate(older_->pose, newer_->pose, f);
}

}  // namespace fc3d
