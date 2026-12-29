"""Settings for the whole app, read by the app and by every running wallpaper."""
import json, os
from store import HOME

FILE = os.path.join(HOME, "options.json")
DEFAULTS = {"fps": 30, "pause_full": True, "pause_battery": False, "slides": 0}  # slides = minutes, 0 = off


def load():
    try:
        with open(FILE) as f:
            return {**DEFAULTS, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(data):
    with open(FILE, "w") as f:
        json.dump(data, f)
