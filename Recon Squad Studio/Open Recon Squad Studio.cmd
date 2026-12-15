@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Recon Squad Studio 1.3.2 beta 4
pushd "%~dp0" || exit /b 1
if not exist "studio\launch.py" goto incomplete
set "run=..\aot3mods\runtime\python"

if not exist "%run%\python.exe" goto missing
for %%I in ("%run%") do set "run=%%~fI"
set "TCLLIBPATH="
if exist "%run%\tcl\tcl8.6\init.tcl" set "TCL_LIBRARY=%run%\tcl\tcl8.6"
if exist "%run%\tcl\tk8.6\tk.tcl" set "TK_LIBRARY=%run%\tcl\tk8.6"
"%run%\python.exe" -I -B "studio\launch.py"
if errorlevel 1 goto failed
popd
exit /b 0

:incomplete
echo Extract the entire Recon Squad Studio folder before opening this launcher.
goto help
:missing
echo Could not find the AOT3 Mod Loader runtime.
echo Extract the full Mod Loader ZIP directly beside AOT3.exe.
echo Check that aot3mods and Recon Squad Studio are side by side.
echo The expected file is aot3mods\runtime\python\python.exe

goto help
:failed
echo Recon Squad Studio closed with an error.
echo Check the files from the full Mod Loader download and re-extract this tool.
:help
echo See START HERE.txt in this folder for setup instructions.
pause
popd
exit /b 1
