@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "run=..\aot3mods\runtime\python\python.exe"
if not exist "%run%" goto missing
"%run%" -I -B "switch.py" install
set "result=%errorlevel%"
popd
pause
exit /b %result%
:missing
echo Extract the test folder beside AOT3.exe and check the full AOT3 Mod Loader installation.
popd
pause
exit /b 1
