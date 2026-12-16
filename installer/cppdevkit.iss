; C++ DevKit offline setup (sub-project E0, spec section 4.1): MSYS2 with
; its UCRT64 toolchain and libraries, pre-installed by build.py's stage step
; (ruling 4), plus Git for Windows when the PC has no git. Compile it with
; installer\build.py; running ISCC by hand fails at the check below.
#ifndef Msys64Dir
  #error Msys64Dir is not defined: build this setup with installer\build.py
#endif

[Setup]
AppId={{3B9F1C64-7D2E-4A8B-8C51-2E7F0D4A9B36}
AppName=C++ DevKit (MSYS2 UCRT64)
AppVersion={#AppVersion}
AppPublisher=FlightCore
; MSYS2's usual home. Any folder without spaces works.
DefaultDirName=C:\msys64
DisableProgramGroupPage=yes
; Ordinary users may create a folder at the root of C:, so no admin is
; needed; Git for Windows then installs for the current user too.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=CppDevKit-Setup
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=max
SetupLogging=yes
InfoBeforeFile=devkit\devkit_notes.txt
UninstallDisplayName=C++ DevKit (MSYS2 UCRT64)
WizardStyle=modern

[Components]
Name: "core"; Description: "MSYS2 UCRT64: GCC, Clang, GDB, LLDB, CMake, Ninja and the libraries"; Types: full compact custom; Flags: fixed
Name: "git"; Description: "Git for Windows (installed only if this PC has no git)"; Types: full compact custom

[Files]
Source: "{#Msys64Dir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: core
Source: "{#GitInstaller}"; DestDir: "{tmp}"; DestName: "git-setup.exe"; Flags: deleteafterinstall; Components: git; Check: NoGitOnPath
Source: "..\INSTALL.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist; Components: core

[Icons]
Name: "{autoprograms}\C++ DevKit\UCRT64 shell"; Filename: "{app}\ucrt64.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\C++ DevKit\UCRT64 console (Windows cmd)"; Filename: "{cmd}"; Parameters: "/k call ""{app}\env.cmd"""
Name: "{autoprograms}\C++ DevKit\Check C++ DevKit"; Filename: "{app}\devkit_check.cmd"; WorkingDir: "{app}"
Name: "{autoprograms}\C++ DevKit\Install guide"; Filename: "{app}\INSTALL.md"

[UninstallDelete]
; Files MSYS2 creates after installation (the keyring, packages installed
; later, temp files) are removed with it. The home folder is deliberately
; kept: it holds the user's own projects.
Type: filesandordirs; Name: "{app}\ucrt64"
Type: filesandordirs; Name: "{app}\usr"
Type: filesandordirs; Name: "{app}\etc"
Type: filesandordirs; Name: "{app}\var"
Type: filesandordirs; Name: "{app}\tmp"
Type: files; Name: "{app}\install.log"

#include "common.iss"

[Code]
// True when no git.exe is found on PATH, so Git for Windows is installed
// only on PCs that do not already have it.
function NoGitOnPath(): Boolean;
begin
  Result := FileSearch('git.exe', GetEnv('PATH')) = '';
end;

// After the files are copied: run MSYS2's first login once (it creates the
// home folder and a pacman keyring unique to this installation), then
// install Git for Windows for the current user if it was copied.
procedure CurStepChanged(CurStep: TSetupStep);
var
  LogFile: String;
begin
  if CurStep <> ssPostInstall then
    Exit;
  LogFile := ExpandConstant('{app}\install.log');
  RunLogged('First MSYS2 start', ExpandConstant('{app}\usr\bin\bash.exe'), '-lc "exit 0"', LogFile, '0');
  if FileExists(ExpandConstant('{tmp}\git-setup.exe')) then
    RunLogged('Install Git for Windows', ExpandConstant('{tmp}\git-setup.exe'),
      '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER', LogFile, '0');
end;
