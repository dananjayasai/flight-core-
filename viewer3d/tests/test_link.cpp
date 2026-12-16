// Unit test for Link: connects to a listening socket on 127.0.0.1, receives
// lines (a bad one in the middle is skipped), sends a line back, and
// reports the connection closed when the server goes away.
#include <catch2/catch_test_macros.hpp>

#include <winsock2.h>
#include <ws2tcpip.h>

#include <chrono>
#include <string>
#include <thread>

#include "link.h"
#include "messages.h"

TEST_CASE("Link receives, skips bad lines, sends and notices close") {
    WSADATA wsa;
    REQUIRE(WSAStartup(MAKEWORD(2, 2), &wsa) == 0);
    SOCKET server = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
    addr.sin_port = 0;
    REQUIRE(bind(server, reinterpret_cast<sockaddr*>(&addr), sizeof addr) == 0);
    REQUIRE(listen(server, 1) == 0);
    int len = sizeof addr;
    getsockname(server, reinterpret_cast<sockaddr*>(&addr), &len);
    int port = ntohs(addr.sin_port);

    fc3d::Link link;
    std::string error;
    REQUIRE(link.connect(port, error));
    SOCKET client = accept(server, nullptr, nullptr);
    REQUIRE(client != INVALID_SOCKET);

    std::string lines = "{\"type\":\"visible\",\"value\":false}\n{\"bad\n{\"type\":\"quit\"}\n";
    send(client, lines.data(), static_cast<int>(lines.size()), 0);

    std::vector<fc3d::Incoming> got;
    for (int i = 0; i < 200 && got.size() < 2; ++i) {
        link.drain(got);
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    REQUIRE(got.size() == 2);
    CHECK(std::holds_alternative<fc3d::VisibleMsg>(got[0]));
    CHECK(std::holds_alternative<fc3d::QuitMsg>(got[1]));

    link.send(fc3d::makeKey("F11"));
    char buffer[256] = {};
    int n = recv(client, buffer, sizeof buffer - 1, 0);
    REQUIRE(n > 0);
    CHECK(std::string(buffer, n) == fc3d::makeKey("F11") + "\n");

    closesocket(client);
    bool open = true;
    for (int i = 0; i < 200 && open; ++i) {
        std::vector<fc3d::Incoming> none;
        open = link.drain(none);
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    CHECK_FALSE(open);
    link.close();
    closesocket(server);
    WSACleanup();
}

// A line split across two send() calls must arrive as one message, and a
// second connect() must be refused rather than leak.
TEST_CASE("Link reassembles a split line and refuses a second connect") {
    WSADATA wsa;
    REQUIRE(WSAStartup(MAKEWORD(2, 2), &wsa) == 0);
    SOCKET server = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
    REQUIRE(bind(server, reinterpret_cast<sockaddr*>(&addr), sizeof addr) == 0);
    REQUIRE(listen(server, 1) == 0);
    int len = sizeof addr;
    getsockname(server, reinterpret_cast<sockaddr*>(&addr), &len);
    fc3d::Link link;
    std::string error;
    REQUIRE(link.connect(ntohs(addr.sin_port), error));
    CHECK_FALSE(link.connect(ntohs(addr.sin_port), error));
    CHECK(error == "already connected");
    SOCKET client = accept(server, nullptr, nullptr);
    REQUIRE(client != INVALID_SOCKET);
    std::string a = "{\"type\":\"vis", b = "ible\",\"value\":true}\n";
    send(client, a.data(), static_cast<int>(a.size()), 0);
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
    send(client, b.data(), static_cast<int>(b.size()), 0);
    std::vector<fc3d::Incoming> got;
    for (int i = 0; i < 200 && got.empty(); ++i) {
        link.drain(got);
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    REQUIRE(got.size() == 1);
    CHECK(std::get<fc3d::VisibleMsg>(got[0]).value);
    link.close();
    closesocket(client);
    closesocket(server);
    WSACleanup();
}
