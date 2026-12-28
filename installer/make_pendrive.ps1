# Copies everything needed to run, change and rebuild FlightCore onto a pen
# drive (or any external disk), for a PC with no internet. Run from the repo
# root in PowerShell, with the pen drive plugged in:
#   .\installer\make_pendrive.ps1 -Drive E:
#   .\installer\make_pendrive.ps1 -Drive E: -WithMsvc   (also the optional
#                                   Microsoft Build Tools setup, +2.9 GB)
#   .\installer\make_pendrive.ps1 -Drive E: -SizeOnly   (only say how much
#                                   space the copy needs; copies nothing)
#
# What is copied, each kept at the same path below its drive letter, so
# D:\Project jaitra\... lands in E:\FlightCore-DevKit\D\Project jaitra\...
# and copying that back to D:\ on the other PC gives identical paths (the
# saved FlightGear paths and installer\local_paths.json then still work):
#   - this repo folder: source, the whole git history (every branch), the
#     database and scenarios, terrain_data (DTED), the built 3D viewer,
#     installer\dist (the setups) and installer\cache (every file the setup
#     build needs, so the other PC can rebuild the setups offline);
#   - the three FlightGear folders named in installer\local_paths.json
#     (program, data, TerraSync);
#   - the UXG app folder (RF Studio) beside the project, if it exists.
# Left out because they are rebuilt or are only scratch: Claude worktrees,
# installer\cache\stage and \tools, graphify's cache, __pycache__, logs of
# the viewer, git's leftover temp packs.
#
# The copy is robocopy, so running the script again only copies what
# changed (handy to refresh the pen drive, or to resume an interrupted copy).
# START-HERE.md (installer\PENDRIVE.md) at the top of the copy says what to
# do on the other PC.
param(
    [Parameter(Mandatory = $true)][string]$Drive,
    [switch]$WithMsvc,
    [switch]$SizeOnly,
    # Where the copy goes; normally left out (<Drive>:\FlightCore-DevKit).
    # tests\check_make_pendrive.py points it at a temporary folder.
    [string]$Target = ""
)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path "$PSScriptRoot\..").Path
$letter = $Drive.TrimEnd(":\").ToUpper()

# The pen drive must exist and must not be FAT32: FAT32 can't hold a file
# over 4 GB, and FlightCore-Setup's .bin is about 6 GB.
$volume = Get-Volume -DriveLetter $letter -ErrorAction SilentlyContinue
if ($null -eq $volume) { throw "Drive ${letter}: not found - plug in the pen drive and check its letter." }
if ($volume.FileSystem -notin @("NTFS", "exFAT")) {
    throw "Drive ${letter}: is $($volume.FileSystem). Format it as exFAT (or NTFS) first: FAT32 can't hold files over 4 GB."
}
$target = if ($Target) { $Target } else { "${letter}:\FlightCore-DevKit" }

# The folders to copy: the repo, the FlightGear folders from local_paths.json
# and the UXG app beside the project (D:\Project jaitra\UXG app - Copy).
$paths = Get-Content "$repo\installer\local_paths.json" -Raw | ConvertFrom-Json
$sources = @($repo, $paths.flightgear_program_dir, $paths.flightgear_data_dir, $paths.terrasync_dir)
$uxg = Join-Path (Split-Path (Split-Path $repo)) "UXG app - Copy"
if (Test-Path $uxg) { $sources += $uxg }
$sources = $sources | ForEach-Object { (Resolve-Path $_).Path }

# Skipped folders and files (robocopy /XD and /XF take names or full paths).
$skipDirs = @("$repo\.claude\worktrees", "$repo\installer\cache\stage", "$repo\installer\cache\tools",
              "$repo\installer\cache\wheels.new", "$repo\graphify-out\cache", "__pycache__")
if (-not $WithMsvc) {
    $skipDirs += @("$repo\installer\dist\CppDevKit-MSVC-Setup", "$repo\installer\cache\vcpkg", "$repo\installer\cache\vcpkg-export")
}
$skipFiles = @("fc3d.log", "tmp_pack_*", "tmp_obj_*")

# Where a folder goes on the pen drive: D:\a\b -> <target>\D\a\b.
function Get-DestPath([string]$path) { Join-Path $target ($path.Substring(0, 1) + $path.Substring(2)) }

# robocopy options: /E every subfolder, /MT:16 16 files at a time, /R:2 /W:2
# retry a locked file twice, /NFL /NDL /NP keep the log to the summary.
$common = @("/E", "/MT:16", "/R:2", "/W:2", "/NFL", "/NDL", "/NP", "/XD") + $skipDirs + @("/XF") + $skipFiles

# Dry run first (/L lists without copying, /BYTES gives exact numbers): adds
# up what still has to be copied and stops early if the drive is too small.
$needed = 0
foreach ($src in $sources) {
    $summary = & robocopy $src (Get-DestPath $src) @common /L /BYTES /NJH
    # The summary's "Bytes :" line holds Total, Copied, ...; Copied is what
    # this run would still copy (less than Total when refreshing the drive).
    $bytesLine = $summary | Where-Object { $_ -match '^\s*Bytes\s*:' } | Select-Object -Last 1
    $needed += [int64](($bytesLine -split '\s+' | Where-Object { $_ -match '^\d+$' })[1])
}
$free = (Get-Volume -DriveLetter $letter).SizeRemaining
"To copy: {0:N1} GB, free on ${letter}: {1:N1} GB" -f ($needed / 1GB), ($free / 1GB)
# robocopy's own exit code (1 = "files would be copied") isn't an error, so
# the script exits 0 itself.
if ($SizeOnly) { exit 0 }
if ($needed -gt $free) { throw "Not enough space on ${letter}: - use a bigger drive." }

foreach ($src in $sources) {
    $dest = Get-DestPath $src
    "Copying $src -> $dest"
    & robocopy $src $dest @common /NJH | Select-Object -Last 6
    # robocopy exit codes 0-7 mean success (with or without copies); 8+ failed.
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed on $src (exit $LASTEXITCODE) - run the script again to retry." }
}
Copy-Item "$repo\installer\PENDRIVE.md" "$target\START-HERE.md" -Force
"PENDRIVE_OK - open $target\START-HERE.md on the other PC."
exit 0
