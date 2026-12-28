# Builds FlightCore's offline setups (sub-project E0). A thin wrapper: all
# the logic lives in installer\build.py, run with this PC's Python, which
# takes the same choices. Examples, from the repo root:
#   .\installer\build_installers.ps1
#   .\installer\build_installers.ps1 -Stage gather -Only flightcore
#   .\installer\build_installers.ps1 -WithMsvc
#   .\installer\build_installers.ps1 -Offline     (no internet: installer\cache only)
param(
    [ValidateSet("all", "gather", "stage", "compile")][string]$Stage = "all",
    [ValidateSet("", "flightcore", "cppdevkit")][string]$Only = "",
    [switch]$WithMsvc,
    [switch]$Offline
)
$arguments = @("$PSScriptRoot\build.py", "--stage", $Stage)
if ($Only) { $arguments += @("--only", $Only) }
if ($WithMsvc) { $arguments += "--with-msvc" }
if ($Offline) { $arguments += "--offline" }
& python @arguments
exit $LASTEXITCODE
