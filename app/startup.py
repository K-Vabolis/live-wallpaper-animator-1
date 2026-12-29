"""Starts the saved wallpapers without opening the app (used when Windows starts)."""
import json, os, subprocess, sys, time

from player import HERE, dpi_aware, monitors
from store import CONFIG, HOME, STATE

NO_TRAY = os.path.join(HOME, "no_tray.txt")


def launch(token):
    """Start a player for each ticked monitor, and the tray icon if wanted."""
    with open(CONFIG) as f:
        data = json.load(f)
    now = monitors()  # the screens may have been moved since the settings were saved
    for i, item in data.items():
        if int(i) < len(now):
            item["rect"] = now[int(i)]
    with open(CONFIG, "w") as f:
        json.dump(data, f)
    with open(STATE, "w") as f:
        f.write(token)
    for i, item in data.items():
        if item.get("on", True) and os.path.isfile(item["path"]):
            subprocess.Popen([sys.executable, os.path.join(HERE, "player.py"), i, token])
    if not os.path.exists(NO_TRAY):
        subprocess.Popen([sys.executable, os.path.join(HERE, "tray.py"), token])


if __name__ == "__main__":
    time.sleep(8)  # let the Windows desktop finish loading
    dpi_aware()
    if os.path.exists(CONFIG):
        launch(str(time.time()))
