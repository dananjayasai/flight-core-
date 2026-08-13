<#
.SYNOPSIS
    Launches FlightGear already positioned over India, with TerraSync
    enabled so real scenery downloads on demand as you fly, and with the
    telemetry/telnet flags FlightCore needs already set - no manual typing
    into the FlightGear Launcher's "Additional Settings" box each time.

.DESCRIPTION
    TerraSync downloads scenery tiles on demand as the aircraft approaches
    them (not a bulk pre-download of all of India, which would be tens of
    GB) - the first flight over a new area will be slower/lower-detail
    until its tiles finish downloading, same as it would be if you'd typed
    --enable-terrasync into the Launcher by hand. Needs internet on THIS
    machine while FlightGear runs; FlightCore itself never touches the
    network.

.PARAMETER Airport
    ICAO code to start at. Defaults to VABB (Mumbai). Any of the 120
    airports in fgcore/data/major_airports.csv work, or any other real
    Indian ICAO FlightGear itself recognizes.

.EXAMPLE
    .\scripts\Launch-FlightGear-India.ps1
    .\scripts\Launch-FlightGear-India.ps1 -Airport VIDP
#>

param(
    [string]$Airport = "VABB"
)

# ---- Edit these two if your install paths differ ---------------------
$FgfsPath = "D:\Project jaitra\Flight gear\folder 1\FlightGear 2024.1\bin\fgfs.exe"
$FgRoot = "D:\Project jaitra\Flight gear\FlightGear-2024.1.3-data\fgdata_2024_1"
# TerraSync's own download folder - kept outside fg-root's Scenery/ so a
# future fg-root upgrade/reinstall doesn't wipe downloaded scenery.
$TerraSyncDir = "D:\Project jaitra\Flight gear\TerraSync"
# -----------------------------------------------------------------------

if (-not (Test-Path $FgfsPath)) {
    Write-Error "fgfs.exe not found at: $FgfsPath`nEdit the `$FgfsPath variable at the top of this script to match your install."
    exit 1
}
if (-not (Test-Path $FgRoot)) {
    Write-Error "FlightGear data folder not found at: $FgRoot`nEdit the `$FgRoot variable at the top of this script to match your install."
    exit 1
}
if (-not (Test-Path $TerraSyncDir)) {
    New-Item -ItemType Directory -Path $TerraSyncDir -Force | Out-Null
}

$fgArgs = @(
    "--fg-root=$FgRoot",
    "--airport=$Airport",
    "--enable-terrasync",
    "--terrasync-dir=$TerraSyncDir",
    # Same telemetry/telnet flags documented in README.md's "Launching
    # FlightGear" section - matches fgcore/config.py's defaults, so
    # FlightCore's Connect button works immediately with no extra setup.
    "--generic=socket,out,10,127.0.0.1,5500,udp,telemetry",
    "--telnet=5501",
    "--altitude=3000",
    "--vc=100",
    "--heading=270"
)

Write-Output "Launching FlightGear at $Airport with TerraSync enabled..."
Write-Output "  fgfs.exe: $FgfsPath"
Write-Output "  fg-root:  $FgRoot"
Write-Output "  TerraSync: $TerraSyncDir (scenery downloads here as you fly - needs internet)"
Write-Output ""

& $FgfsPath $fgArgs
