// --selftest: proves the viewer works on this PC without showing anything.
// Each check appends one "OK  <name>  <detail>" or "FAIL <name>  <detail>"
// line to the result printed on stdout and in fc3d.log; the last line is
// "SELFTEST_OK frame_ms=<median>" or "SELFTEST_FAILED". Later tasks add
// checks to runSelftest.
#pragma once

namespace fc3d {

class App;

// Runs every check against an initialised App and writes the last
// rendered frame to options().selftestPng. Returns 0 when all checks
// pass, 1 otherwise.
int runSelftest(App& app);

}  // namespace fc3d
