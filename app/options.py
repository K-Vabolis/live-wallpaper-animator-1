"""Settings for the whole app, read by the app and by every running wallpaper."""
import json, os
from store import HOME

FILE = os.path.join(HOME, "options.json")
DEFAULTS = {"fps": 30, "pause_full": True, "pause_battery": False, "slides": 0,
            "shuffle": False, "favourites": [], "timed": False, "day": 7, "night": 19, "daynight": {}, "lists": {}, "shuffle_on": 0}  # slides = minutes, 0 = off


def load():
    try:
        with open(FILE) as f:
            return {**DEFAULTS, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def timed_path(opts, monitor, hour):
    """The day or night wallpaper due now on this monitor, or None."""
    pair = opts["daynight"].get(str(monitor), {})
    day, night = opts["day"], opts["night"]
    path = pair.get("day" if day <= hour < night else "night")
    return path if opts["timed"] and path and os.path.isfile(path) else None


def save(data):
    with open(FILE, "w") as f:
        json.dump(data, f)
