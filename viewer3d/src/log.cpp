// See log.h.
#include "log.h"

#include <filesystem>
#include <spdlog/sinks/basic_file_sink.h>
#include <spdlog/sinks/null_sink.h>
#include <spdlog/spdlog.h>

namespace fc3d {

void openLog(const std::string& path) {
    std::string target = path;
    if (target.empty()) {
        target = (std::filesystem::temp_directory_path() / "fc3d.log").string();
    }
    try {
        // truncate=true: each run starts an empty log.
        auto logger = spdlog::basic_logger_mt("fc3d", target, true);
        logger->set_pattern("[%Y-%m-%d %H:%M:%S.%e] [%l] %v");
        logger->flush_on(spdlog::level::info);
        spdlog::set_default_logger(logger);
    } catch (const spdlog::spdlog_ex&) {
        // No writable log file: keep running, silently.
        spdlog::set_default_logger(spdlog::null_logger_mt("fc3d-null"));
    }
}

}  // namespace fc3d
