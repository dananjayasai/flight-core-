@echo off
rem Puts the C++ DevKit's UCRT64 compilers and tools (gcc, clang, cmake,
rem ninja, gdb) on PATH for this Windows console only. Use it as
rem   call C:\msys64\env.cmd
rem from cmd.exe; the "UCRT64 console" Start Menu entry does this for you.
set "PATH=%~dp0ucrt64\bin;%PATH%"
echo C++ DevKit (UCRT64) tools are on PATH for this console.
