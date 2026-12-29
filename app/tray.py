"""Icon beside the clock while the wallpaper runs.  Usage: tray.py TOKEN"""
import os, subprocess, sys, time

import pystray
from PIL import Image

from player import HERE, token_now
from shortcuts import ICON
from store import STATE


def open_app():
    subprocess.Popen([sys.executable, os.path.join(HERE, "app.py")])


def stop(icon):
    with open(STATE, "w") as f:
        f.write("stop")
    icon.stop()


def watch(icon):
    icon.visible = True
    while token_now() == sys.argv[1]:  # closes when the wallpaper is stopped or restarted
        time.sleep(1)
    icon.stop()


pystray.Icon("WallpaperMotion", Image.open(ICON), "Wallpaper Motion", pystray.Menu(
    pystray.MenuItem("Open Wallpaper Motion", open_app, default=True),
    pystray.MenuItem("Stop wallpaper", stop))).run(watch)
