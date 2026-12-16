@echo off
rem Runs the C++ DevKit check (devkit_check.sh) in this MSYS2 folder's
rem UCRT64 environment. Pass --no-pause to skip the final "press a key"
rem (used by automated runs).
setlocal
set "MSYSTEM=UCRT64"
set "CHERE_INVOKING=1"
"%~dp0usr\bin\bash.exe" -lc "/devkit_check.sh"
set "RESULT=%ERRORLEVEL%"
if not "%~1"=="--no-pause" pause
exit /b %RESULT%
