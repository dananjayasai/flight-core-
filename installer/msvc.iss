; Optional Microsoft C++ Build Tools offline setup (sub-project E0, spec
; section 4.2; a separate setup per ruling 5). Installs the Build Tools from
; Microsoft's offline layout with --noweb, and the ready-built vcpkg
; libraries. Compile it with installer\build.py --with-msvc.
#ifndef LayoutDir
  #error LayoutDir is not defined: build this setup with installer\build.py --with-msvc
#endif

[Setup]
AppId={{C5A1E0B7-2F49-4D63-9E18-7B3D6F2A0C95}
AppName=C++ DevKit - Microsoft Build Tools
AppVersion={#AppVersion}
AppPublisher=FlightCore
DefaultDirName={autopf}\CppDevKit-MSVC
DisableProgramGroupPage=yes
; Microsoft's installer needs administrator rights.
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=CppDevKit-MSVC-Setup
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=max
SetupLogging=yes
InfoBeforeFile=devkit\msvc_licence.txt
UninstallDisplayName=C++ DevKit - Microsoft Build Tools (vcpkg libraries)
WizardStyle=modern

[Files]
; Microsoft's layout goes to the temporary folder and is deleted after use.
Source: "{#LayoutDir}\*"; DestDir: "{tmp}\vs-layout"; Flags: recursesubdirs createallsubdirs ignoreversion deleteafterinstall
Source: "{#VcpkgExportDir}\*"; DestDir: "{app}\vcpkg"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "devkit\devkit_check_msvc.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\INSTALL.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\C++ DevKit\Check Microsoft Build Tools"; Filename: "{app}\devkit_check_msvc.cmd"; WorkingDir: "{app}"

[UninstallDelete]
; The install log is written by the installer, not copied, so uninstall
; would not remove it; {app} goes too once it is empty.
Type: files; Name: "{app}\install.log"
Type: dirifempty; Name: "{app}"

#include "common.iss"

[Code]
// After the files are copied: run Microsoft's installer from the layout,
// offline (--noweb). Exit code 3010 means "installed, restart needed".
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then
    Exit;
  RunLogged('Install Microsoft C++ Build Tools', ExpandConstant('{tmp}\vs-layout\vs_BuildTools.exe'),
    '--noweb --passive --wait --norestart --add {#Workload} --includeRecommended',
    ExpandConstant('{app}\install.log'), '0,3010');
end;
