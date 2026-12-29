@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Install Python from python.org and tick "Add to PATH". & pause & exit /b 1)
start "" pythonw app\install.py
