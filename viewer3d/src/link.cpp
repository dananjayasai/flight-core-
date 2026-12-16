// See link.h.
#include "link.h"

#include <ws2tcpip.h>

#include <spdlog/spdlog.h>

namespace fc3d {

// Longest unterminated line kept while waiting for its newline (4 MiB).
static constexpr size_t kMaxPending = 4u * 1024 * 1024;

Link::~Link() { close(); }

bool Link::connect(int port, std::string& error) {
    // A second connect would leak the first socket and thread.
    if (open_ || reader_.joinable()) {
        error = "already connected";
        return false;
    }
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) {
        error = "WSAStartup failed";
        return false;
    }
    wsaStarted_ = true;
    socket_ = ::socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (socket_ == INVALID_SOCKET) {
        error = "socket() failed";
        return false;
    }
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(static_cast<u_short>(port));
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
    if (::connect(socket_, reinterpret_cast<sockaddr*>(&addr), sizeof addr) != 0) {
        error = "could not connect to 127.0.0.1:" + std::to_string(port);
        closesocket(socket_);
        socket_ = INVALID_SOCKET;
        return false;
    }
    BOOL noDelay = TRUE;  // small lines: send at once
    setsockopt(socket_, IPPROTO_TCP, TCP_NODELAY, reinterpret_cast<const char*>(&noDelay), sizeof noDelay);
    open_ = true;
    reader_ = std::thread(&Link::readLoop, this, socket_);
    return true;
}

// Uses only its own copy of the socket (sock), never socket_, so close()
// invalidating socket_ cannot race with it; shutdown() in close() still
// unblocks the recv below.
void Link::readLoop(SOCKET sock) {
    std::string pending;
    char buffer[65536];
    while (true) {
        int n = recv(sock, buffer, sizeof buffer, 0);
        if (n <= 0) break;
        pending.append(buffer, n);
        if (pending.size() > kMaxPending && pending.find('\n') == std::string::npos) {
            spdlog::warn("dropped {} bytes with no newline from FlightCore", pending.size());
            pending.clear();  // an over-long line: discard and keep reading
            continue;
        }
        size_t start = 0, newline;
        while ((newline = pending.find('\n', start)) != std::string::npos) {
            std::string line = pending.substr(start, newline - start);
            start = newline + 1;
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (line.empty()) continue;
            std::string error;
            if (auto message = parseLine(line, error)) {
                std::lock_guard<std::mutex> lock(inboxMutex_);
                inbox_.push_back(std::move(*message));
            } else {
                spdlog::warn("skipped a bad message from FlightCore: {}", error);
            }
        }
        pending.erase(0, start);
    }
    open_ = false;
}

void Link::send(const std::string& line) {
    if (!open_) return;
    std::string data = line + "\n";
    // sendMutex_ guards socket_: close() invalidates it under the same lock.
    std::lock_guard<std::mutex> lock(sendMutex_);
    if (socket_ == INVALID_SOCKET) return;
    size_t sent = 0;
    while (sent < data.size()) {
        int n = ::send(socket_, data.data() + sent, static_cast<int>(data.size() - sent), 0);
        if (n <= 0) {
            open_ = false;
            return;
        }
        sent += static_cast<size_t>(n);
    }
}

bool Link::drain(std::vector<Incoming>& out) {
    bool stillOpen = open_;
    std::lock_guard<std::mutex> lock(inboxMutex_);
    for (auto& message : inbox_) out.push_back(std::move(message));
    inbox_.clear();
    return stillOpen;
}

void Link::close() {
    {
        // Under sendMutex_ so send() never writes to a closed/reused handle.
        std::lock_guard<std::mutex> lock(sendMutex_);
        if (socket_ != INVALID_SOCKET) {
            shutdown(socket_, SD_BOTH);
            closesocket(socket_);
            socket_ = INVALID_SOCKET;
        }
    }
    if (reader_.joinable()) reader_.join();
    open_ = false;
    if (wsaStarted_) {
        WSACleanup();
        wsaStarted_ = false;
    }
}

}  // namespace fc3d
