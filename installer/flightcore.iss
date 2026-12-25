; FlightCore offline setup (sub-project E0, spec section 3). Compile it with
; installer\build.py (compile stage), which passes every source folder as a
; /D define; running ISCC on this file by hand fails at the check below.
#ifndef AppDir
  #error AppDir is not defined: build this setup with installer\build.py
#endif

[Setup]
AppId={{8E3C7A52-4F1B-4C9A-9B1E-6A2D5C0F7E11}
AppName=FlightCore
AppVersion={#AppVersion}
AppPublisher=FlightCore
DefaultDirName={%USERPROFILE}\FlightCore
DisableProgramGroupPage=yes
; FlightCore installs for the current user only and needs no admin rights
; (FlightGear is copied, not installed: ruling 1).
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=FlightCore-Setup
; Map tiles, DTED and FlightGear data are mostly already compressed, so a
; fast setting keeps compile time reasonable for little size cost.
Compression=lzma2/fast
SolidCompression=no
; The payload is several GB: split it into setup.exe plus .bin parts.
DiskSpanning=yes
DiskSliceSize=max
ChangesEnvironment=yes
SetupLogging=yes
UninstallDisplayName=FlightCore
; The FlightCore logo for the setup program itself and for its entry in
; Windows' installed-apps list (instead of Inno Setup's default icon).
SetupIconFile={#AppDir}\fgcore\gui\icons\flightcore_logo.ico
UninstallDisplayIcon={app}\fgcore\gui\icons\flightcore_logo.ico
WizardStyle=modern

[Types]
Name: "full"; Description: "FlightCore with FlightGear"
Name: "compact"; Description: "FlightCore only (use a FlightGear installed elsewhere)"
Name: "custom"; Description: "Choose components"; Flags: iscustom

[Components]
Name: "core"; Description: "FlightCore, Python 3.14 and libraries (incl. OpenCV), VLC, map data, DTED"; Types: full compact custom; Flags: fixed
Name: "flightgear"; Description: "FlightGear 2024.1.3 with its data and offline scenery"; Types: full

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
; FlightCore itself: every file git tracks, staged by build.py.
Source: "{#AppDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
Source: "{#DtedDir}\*"; DestDir: "{app}\terrain_data\dted"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
; The private Python, the wheels it installs from, and libVLC.
Source: "{#PythonDir}\*"; DestDir: "{app}\python"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
Source: "{#WheelsDir}\*.whl"; DestDir: "{app}\wheels"; Flags: ignoreversion; Components: core
Source: "{#VlcDir}\*"; DestDir: "{app}\runtime\vlc"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
; FlightGear, copied from the installed folder (it carries its own
; Microsoft runtime), its data and the offline scenery.
Source: "{#FGProgramDir}\*"; DestDir: "{app}\FlightGear"; Excludes: "unins000.*"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: flightgear
Source: "{#FGDataDir}\*"; DestDir: "{app}\FlightGear-data\fgdata_2024_1"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: flightgear
Source: "{#TerraSyncDir}\*"; DestDir: "{app}\FlightGear-scenery\TerraSync"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: flightgear

[Registry]
; python-vlc finds libVLC through these two user environment variables.
Root: HKCU; Subkey: "Environment"; ValueType: string; ValueName: "PYTHON_VLC_LIB_PATH"; ValueData: "{app}\runtime\vlc\libvlc.dll"; Flags: uninsdeletevalue; Components: core
Root: HKCU; Subkey: "Environment"; ValueType: string; ValueName: "PYTHON_VLC_MODULE_PATH"; ValueData: "{app}\runtime\vlc\plugins"; Flags: uninsdeletevalue; Components: core

[Icons]
; The shortcuts start pythonw.exe, so without IconFilename they would show
; the Python logo. AppUserModelID matches fgcore/gui/app.py's
; APP_USER_MODEL_ID, so the running app and a pinned shortcut share one
; taskbar button with the FlightCore logo.
Name: "{autoprograms}\FlightCore\FlightCore"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\fgcore\gui\icons\flightcore_logo.ico"; AppUserModelID: "FlightCore.FlightCore"
Name: "{autoprograms}\FlightCore\FlightCore (console)"; Filename: "{app}\python\python.exe"; Parameters: """{app}\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\fgcore\gui\icons\flightcore_logo.ico"
Name: "{autoprograms}\FlightCore\Check FlightCore installation"; Filename: "{cmd}"; Parameters: "/k """"{app}\python\python.exe"" ""{app}\installer\selfcheck.py"""""; WorkingDir: "{app}"
Name: "{autoprograms}\FlightCore\FlightCore install guide"; Filename: "{app}\INSTALL.md"
Name: "{autodesktop}\FlightCore"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\main.py"""; WorkingDir: "{app}"; IconFilename: "{app}\fgcore\gui\icons\flightcore_logo.ico"; AppUserModelID: "FlightCore.FlightCore"; Tasks: desktopicon

[UninstallDelete]
; pip-installed libraries, the install log and the 3D View's log are not
; files the setup copied, so Inno would leave them; the database and the user's own
; scenarios are deliberately kept (ruling 8).
Type: filesandordirs; Name: "{app}\python"
Type: files; Name: "{app}\install.log"
Type: files; Name: "{app}\fc3d.log"

#include "common.iss"

[Code]
// After the files are copied: install pip (it ships inside Python, no
// download), then every library from the bundled wheels with --no-index,
// so pip never contacts the internet. Both steps log to {app}\install.log.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Python, Wheels, LogFile: String;
begin
  if CurStep <> ssPostInstall then
    Exit;
  Python := ExpandConstant('{app}\python\python.exe');
  Wheels := ExpandConstant('{app}\wheels');
  LogFile := ExpandConstant('{app}\install.log');
  if RunLogged('Set up pip', Python, '-m ensurepip --default-pip', LogFile, '0') then
    RunLogged('Install Python libraries', Python,
      '-m pip install --no-index --no-warn-script-location --find-links "' + Wheels + '"' +
      ' -r "' + ExpandConstant('{app}\installer\requirements-runtime.txt') + '"' +
      ' -r "' + ExpandConstant('{app}\installer\requirements-extras.txt') + '"', LogFile, '0');
end;
