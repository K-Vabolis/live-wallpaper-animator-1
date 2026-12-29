@echo off
set "APPDIR=%~dp0"
cd /d "%TEMP%"
start "" pythonw "%APPDIR%app\uninstall.py"
