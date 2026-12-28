// See smoothing.h.
#include "smoothing.h"

#include <algorithm>
#include <cmath>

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

// The smallest arrival-minus-send seen, creeping up; restarted on a jump.
double SenderClock::toLocal(double sender_t, double now_s) {
    double d = now_s - sender_t;
    if (!offset_ || std::abs(d - *offset_) > kJump) {
        offset_ = d;
    } else {
        offset_ = std::min(*offset_ + kCreep, d);
    }
    return sender_t + *offset_;
}

// Appends the sample (dropping the oldest past kSamples); restarts the history on a non-increasing time.
void Smoother::push(double time_s, const Pose& pose) {
    if (!samples_.empty() && time_s <= samples_.back().t) samples_.clear();
    samples_.push_back(Sample{time_s, pose});
    if (samples_.size() > kSamples) samples_.pop_front();
}

// Clamps to the ends and linearly interpolates between the two samples around time_s.
std::optional<Pose> Smoother::at(double time_s) const {
    if (samples_.empty()) return std::nullopt;
    if (time_s <= samples_.front().t) return samples_.front().pose;
    for (size_t i = 1; i < samples_.size(); ++i) {
        const Sample& a = samples_[i - 1];
        const Sample& b = samples_[i];
        if (time_s < b.t) return interpolate(a.pose, b.pose, (time_s - a.t) / (b.t - a.t));
    }
    return samples_.back().pose;
}

}  // namespace fc3d
