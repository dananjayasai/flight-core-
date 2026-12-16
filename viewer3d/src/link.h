// The viewer's connection to FlightCore: one TCP socket to 127.0.0.1:port.
// A reader thread splits incoming bytes into lines, parses each with
// parseLine (bad lines are logged and skipped) and queues the messages;
// the render thread collects them with drain() once per frame and sends
// with send(). Nothing here ever connects anywhere but 127.0.0.1.
#pragma once
#include <winsock2.h>

#include <atomic>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "messages.h"

namespace fc3d {

class Link {
public:
    Link() = default;
    ~Link();
    Link(const Link&) = delete;
    Link& operator=(const Link&) = delete;

    // Connects to 127.0.0.1:port (blocking; localhost answers at once) and
    // starts the reader thread. False with error set on failure.
    bool connect(int port, std::string& error);

    // Sends line plus "\n". Safe from any thread; a failed send marks the
    // link closed.
    void send(const std::string& line);

    // Appends every message received since the last call to out. Returns
    // false once the connection has closed (messages that arrived before
    // the close are still appended by that same call).
    bool drain(std::vector<Incoming>& out);

    // Closes the socket and waits for the reader thread. Idempotent.
    void close();

private:
    // The reader thread: recv, split on '\n', parse, queue; ends when the
    // socket closes.
    void readLoop(SOCKET sock);

    SOCKET socket_ = INVALID_SOCKET;  // guarded by sendMutex_ once connected
    bool wsaStarted_ = false;
    std::thread reader_;
    std::mutex inboxMutex_, sendMutex_;
    std::vector<Incoming> inbox_;
    std::atomic<bool> open_{false};
};

}  // namespace fc3d
