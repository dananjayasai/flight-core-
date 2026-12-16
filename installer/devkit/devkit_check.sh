#!/usr/bin/env bash
# Checks the C++ DevKit by building and running small programs in a fresh
# temporary folder: hello world with g++ and clang++, a CMake + Ninja
# project, an OpenCV program that draws into an image in memory, and an
# osgEarth program that prints its version. Prints OK or FAIL per check
# and DEVKIT_OK last when all pass; the exit code is the number of failures.
# Run it through devkit_check.cmd (which starts the UCRT64 environment).
set -u
work=$(mktemp -d)
cd "$work" || exit 1
failures=0

# Runs one check: its command's output goes to <name>.log in the work folder.
check() {
    local name=$1
    shift
    if "$@" >"$work/${name// /_}.log" 2>&1; then
        echo "OK    $name"
    else
        echo "FAIL  $name (see $work/${name// /_}.log)"
        failures=$((failures + 1))
    fi
}

cat > hello.cpp <<'EOT'
// Prints one line; proves the compiler, its C++ library and the linker work.
#include <iostream>
int main() { std::cout << "hello from the C++ DevKit\n"; return 0; }
EOT
check "g++ hello" bash -c 'g++ -std=c++20 hello.cpp -o hello_gcc.exe && ./hello_gcc.exe'
check "clang++ hello" bash -c 'clang++ -std=c++20 hello.cpp -o hello_clang.exe && ./hello_clang.exe'

mkdir -p cmake_hello
cp hello.cpp cmake_hello/
cat > cmake_hello/CMakeLists.txt <<'EOT'
# The smallest CMake project: one executable from hello.cpp.
cmake_minimum_required(VERSION 3.20)
project(devkit_hello CXX)
add_executable(devkit_hello hello.cpp)
EOT
check "cmake + ninja" bash -c 'cmake -S cmake_hello -B cmake_build -G Ninja && cmake --build cmake_build && ./cmake_build/devkit_hello.exe'

cat > cv.cpp <<'EOT'
// Draws a filled white circle into a black image and checks pixels changed.
#include <opencv2/core.hpp>
#include <opencv2/imgproc.hpp>
#include <iostream>
int main() {
    cv::Mat image(64, 64, CV_8UC1, cv::Scalar(0));
    cv::circle(image, cv::Point(32, 32), 20, cv::Scalar(255), -1);
    int lit = cv::countNonZero(image);
    std::cout << "OpenCV " << CV_VERSION << ", lit pixels " << lit << "\n";
    return lit > 0 ? 0 : 1;
}
EOT
# The MSYS2 opencv5 package puts its headers in include/opencv5, but its
# pkg-config file only names include, so that folder is added with -I. Only
# the library names are taken from pkg-config (--libs-only-l): its path
# output breaks when the MSYS2 folder's path contains spaces.
check "OpenCV" bash -c 'g++ -std=c++17 cv.cpp -o cv.exe -I/ucrt64/include/opencv5 $(pkg-config --libs-only-l opencv5) && ./cv.exe'

cat > osgearth.cpp <<'EOT'
// Prints osgEarth's version; proves its headers and DLLs are installed.
#include <osgEarth/Version>
#include <iostream>
int main() { std::cout << "osgEarth " << osgEarthGetVersion() << "\n"; return 0; }
EOT
check "osgEarth" bash -c 'g++ -std=c++17 osgearth.cpp -o osgearth.exe -losgEarth -losg -lOpenThreads && ./osgearth.exe'

if [ "$failures" -eq 0 ]; then
    echo "DEVKIT_OK"
    rm -rf "$work"
else
    echo "DEVKIT_FAILED ($failures)"
fi
exit "$failures"
