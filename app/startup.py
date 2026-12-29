"""Starts the saved wallpapers without opening the app (used when Windows starts)."""
import json, os, subprocess, sys, time

import sync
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
    wanted = [i for i, item in data.items()
              if int(i) < len(now) and item.get("on", True) and os.path.isfile(item["path"])]
    try:
        with open(STATE) as f:
            stopped = f.read() == "stop"
    except OSError:
        stopped = False
    sync.reset()
    # running wallpapers swap pictures without restarting, but stopped ones may still look alive for a moment
    keep = [] if stopped else [i for i in wanted if sync.running(i, data[i]["rect"])]
    sync.plan(token, wanted, keep)
    with open(STATE, "w") as f:
        f.write(token)
    for i in [i for i in wanted if i not in keep]:
        subprocess.Popen([sys.executable, os.path.join(HERE, "player.py"), i, token, ",".join(wanted)])
    if not os.path.exists(NO_TRAY):
        subprocess.Popen([sys.executable, os.path.join(HERE, "tray.py"), token])


if __name__ == "__main__":
    time.sleep(8)  # let the Windows desktop finish loading
    dpi_aware()
    if os.path.exists(CONFIG):
        launch(str(time.time()))
