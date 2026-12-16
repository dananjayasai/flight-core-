// fc3d.log: one plain-text log file per viewer run, written through spdlog.
// Every part of the viewer logs with spdlog::info/warn/error directly once
// openLog has made the file logger the default.
#pragma once
#include <string>

namespace fc3d {

// Makes a file logger at path (the file is emptied first, so each run has
// its own log) the default spdlog logger, flushing after every line so a
// crash never loses the last messages. An empty path logs to
// %TEMP%/fc3d.log. If the file can't be opened, logging goes nowhere and
// the viewer still runs.
void openLog(const std::string& path);

}  // namespace fc3d
