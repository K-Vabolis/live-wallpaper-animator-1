@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Install Python from python.org and tick "Add to PATH". & pause & exit /b 1)
python -c "import importlib.util as u,sys; sys.exit(not all(map(u.find_spec,['PIL','pygame','cv2','pystray'])))" >nul 2>nul || python -m pip install pillow pygame-ce opencv-python-headless pystray || (echo Install failed. & pause & exit /b 1)
start "" pythonw app\app.py
