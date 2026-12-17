// Unit tests for dted_index: the folder scan keeps the finest DTED level
// per 1-degree cell and ignores everything that isn't a DTED file.
#include <catch2/catch_test_macros.hpp>

#include <filesystem>
#include <fstream>

#include "dted_index.h"

namespace fs = std::filesystem;

// Creates an empty file (and its folders) under root.
static void touch(const fs::path& root, const std::string& relative) {
    fs::create_directories((root / relative).parent_path());
    std::ofstream(root / relative).put('x');
}

TEST_CASE("findDtedFiles keeps the finest level per cell") {
    fs::path root = fs::temp_directory_path() / "fc3d_test_dted";
    fs::remove_all(root);
    touch(root, "e077/n12.dt2");
    touch(root, "e077/n12.dt1");   // same cell, coarser: dropped
    touch(root, "e077/n13.dt1");
    touch(root, "e078/n12.dt0");
    touch(root, "e078/readme.txt"); // not DTED: ignored

    auto files = fc3d::findDtedFiles(root);
    REQUIRE(files.size() == 3);
    CHECK(files[0] == root / "e077" / "n12.dt2");
    CHECK(files[1] == root / "e077" / "n13.dt1");
    CHECK(files[2] == root / "e078" / "n12.dt0");
    fs::remove_all(root);
}

TEST_CASE("findDtedFiles finds imported tiles one folder deeper") {
    fs::path root = fs::temp_directory_path() / "fc3d_test_dted_imported";
    fs::remove_all(root);
    touch(root, "e077/n13.dt1");
    touch(root, "imported/e077/n12.dt2");   // what File > Import DTED writes
    touch(root, "imported/e077/n13.dt2");   // finer than the bundled n13.dt1: wins
    touch(root, "a/e078/n12.dt1");
    touch(root, "b/e078/n12.dt1");          // equal level, same cell: first sorted path stays

    auto files = fc3d::findDtedFiles(root);
    REQUIRE(files.size() == 3);
    CHECK(files[0] == root / "a" / "e078" / "n12.dt1");
    CHECK(files[1] == root / "imported" / "e077" / "n12.dt2");
    CHECK(files[2] == root / "imported" / "e077" / "n13.dt2");
    fs::remove_all(root);
}

TEST_CASE("findDtedFiles on a missing folder is empty") {
    CHECK(fc3d::findDtedFiles(fs::temp_directory_path() / "fc3d_no_such_folder").empty());
}

TEST_CASE("buildDtedVrt with no files fails with a reason") {
    std::string error;
    CHECK_FALSE(fc3d::buildDtedVrt({}, fs::temp_directory_path() / "fc3d_empty.vrt", error));
    CHECK_FALSE(error.empty());
}
