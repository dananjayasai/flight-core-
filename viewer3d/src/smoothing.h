// Smooth motion for moving objects. FlightCore sends a state message ten
// times a second; drawing every frame at the newest sample would jerk.
// Each moving object keeps its last few samples, timed by when FlightCore
// SENT them (the message's "t", turned into this program's clock by
// SenderClock), and is drawn kRenderDelay seconds in the past, interpolated
// between the two samples around that time. The image runs that much
// behind, but moves smoothly.
//
// Timing by send time rather than arrival matters: FlightCore's 100 ms
// timer and its busy moments make messages arrive unevenly (one late, the
// next early). Timed by arrival, a late one froze the object and an early
// one made it jump; timed by send, the samples stay evenly spaced however
// they arrive, and the delay leaves room for a late one.
#pragma once
#include <deque>
#include <optional>

namespace fc3d {

// How far behind the newest sample objects are drawn: one 100 ms message
// interval plus 50 ms for a message that arrives late.
constexpr double kRenderDelay = 0.15;

// Turns FlightCore's send times (its own monotonic clock, in seconds) into
// this program's clock. The offset between the two clocks is the smallest
// (arrival - send) seen, the message that was delayed least; it creeps up
// by kCreep per message so a lasting shift is followed within about a
// second, and is taken afresh when send times jump by more than kJump
// (FlightCore restarted its clock).
class SenderClock {
public:
    static constexpr double kCreep = 0.001;
    static constexpr double kJump = 1.0;

    // The local time of a message sent at sender_t and received at now_s.
    double toLocal(double sender_t, double now_s);

private:
    std::optional<double> offset_;
};

struct Pose {
    double lat = 0, lon = 0, alt_m = 0, heading_deg = 0, pitch_deg = 0, roll_deg = 0;
};

// The pose a fraction f (0..1) of the way from a to b. Lat, alt and pitch
// are linear. Lon, heading and roll take the short way round, so 350 to 10
// degrees passes through 0, and 179.9 to -179.9 crosses the date line.
Pose interpolate(const Pose& a, const Pose& b, double f);

class Smoother {
public:
    // How many samples are kept: enough that an early message never pushes
    // out the pair the drawing time still needs.
    static constexpr size_t kSamples = 4;

    // Adds a sample at time_s. A time not after the newest sample's
    // restarts the history with this sample alone.
    void push(double time_s, const Pose& pose);

    // The pose at time_s: interpolated between the two samples around it,
    // the oldest one before them all, the newest one after them all, the
    // only one if there is one; empty before the first push.
    std::optional<Pose> at(double time_s) const;

private:
    struct Sample {
        double t;
        Pose pose;
    };
    std::deque<Sample> samples_;  // oldest first
};

}  // namespace fc3d
