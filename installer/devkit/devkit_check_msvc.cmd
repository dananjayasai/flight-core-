@echo off
rem Checks the Microsoft C++ Build Tools and the vcpkg libraries shipped
rem with them: builds hello world with cl.exe, then a program using fmt
rem from the vcpkg export, and runs both. Prints MSVC_DEVKIT_OK when both
rem work. Usage: devkit_check_msvc.cmd [vcpkg export folder] [--no-pause]
rem (the folder defaults to the "vcpkg" folder next to this script).
setlocal
set "EXPORT=%~1"
if "%EXPORT%"=="" set "EXPORT=%~dp0vcpkg"
if "%EXPORT%"=="--no-pause" set "EXPORT=%~dp0vcpkg"
rem The check changes folder below, so a relative export path is made absolute now.
for %%i in ("%EXPORT%") do set "EXPORT=%%~fi"
rem vswhere lives under "Program Files (x86)"; the ")" in that name would end a for (...) block
rem and cmd will not run a program from the current folder, so the folder goes on PATH first.
set "PATH=%PATH%;%ProgramFiles(x86)%\Microsoft Visual Studio\Installer"
for /f "usebackq delims=" %%i in (`vswhere.exe -products * -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VS=%%i"
if not defined VS (echo FAIL  Microsoft C++ Build Tools not found & set "RESULT=1" & goto :end)
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul
set "WORK=%TEMP%\msvc_check_%RANDOM%"
mkdir "%WORK%" & cd /d "%WORK%"
> hello.cpp echo #include ^<iostream^>
>> hello.cpp echo int main() { std::cout ^<^< "hello from MSVC\n"; return 0; }
cl /nologo /EHsc /std:c++20 hello.cpp >hello.log 2>&1 && .\hello.exe || (echo FAIL  cl hello & set "RESULT=1" & goto :end)
echo OK    cl hello
> fmt_check.cpp echo #include ^<fmt/format.h^>
>> fmt_check.cpp echo int main() { fmt::print("fmt {} from vcpkg\n", FMT_VERSION); return 0; }
set "VCPKG_TREE=%EXPORT%\installed\x64-windows"
cl /nologo /EHsc /utf-8 /std:c++20 /I"%VCPKG_TREE%\include" fmt_check.cpp /link /LIBPATH:"%VCPKG_TREE%\lib" fmt.lib >fmt.log 2>&1 || (echo FAIL  vcpkg fmt build & set "RESULT=1" & goto :end)
set "PATH=%VCPKG_TREE%\bin;%PATH%"
.\fmt_check.exe || (echo FAIL  vcpkg fmt run & set "RESULT=1" & goto :end)
echo OK    vcpkg fmt
echo MSVC_DEVKIT_OK
set "RESULT=0"
:end
if not "%~2"=="--no-pause" if not "%~1"=="--no-pause" pause
exit /b %RESULT%
