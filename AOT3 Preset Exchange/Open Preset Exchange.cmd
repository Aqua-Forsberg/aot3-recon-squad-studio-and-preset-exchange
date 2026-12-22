@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Preset Exchange 1.0.1
pushd "%~dp0" || exit /b 1
if not exist "exchange\launch.py" goto incomplete
set "run=..\aot3mods\runtime\python"
if not exist "%run%\python.exe" if exist "..\AOT3_Demo.exe" if exist "..\..\AOT3\aot3mods\runtime\python\python.exe" set "run=..\..\AOT3\aot3mods\runtime\python"
if not exist "%run%\python.exe" goto missing
for %%I in ("%run%") do set "run=%%~fI"
set "TCLLIBPATH="
if exist "%run%\tcl\tcl8.6\init.tcl" set "TCL_LIBRARY=%run%\tcl\tcl8.6"
if exist "%run%\tcl\tk8.6\tk.tcl" set "TK_LIBRARY=%run%\tcl\tk8.6"
"%run%\python.exe" -I -S -B "exchange\launch.py"
if errorlevel 1 goto failed
popd
exit /b 0

:incomplete
echo Extract the entire Preset Exchange folder before opening this launcher.
goto help
:missing
echo Could not find the AOT3 Mod Loader runtime.
echo Extract the full Mod Loader ZIP directly beside AOT3.exe.
echo Check that aot3mods and Preset Exchange are side by side.
echo The expected file is aot3mods\runtime\python\python.exe
echo Demo only? Extract just aot3mods\runtime from the loader ZIP as described in START HERE.txt.
goto help
:failed
echo Preset Exchange closed with an error.
echo Check the files from the full Mod Loader download and re-extract this tool.
:help
echo See START HERE.txt in this folder for setup instructions.
pause
popd
exit /b 1
