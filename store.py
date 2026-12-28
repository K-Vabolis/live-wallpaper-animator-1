"""Settings and a private copy of every image, kept in AppData so they survive deletes and updates."""
import hashlib, json, os, shutil

HOME = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "WallpaperMotion")
LIBRARY = os.path.join(HOME, "library")
CONFIG = os.path.join(HOME, "config.json")
STATE = os.path.join(HOME, "state.txt")
ORIGINS = os.path.join(HOME, "origins.json")
os.makedirs(LIBRARY, exist_ok=True)


def digest(path):
    with open(path, "rb") as f:
        h = hashlib.sha1()
        for block in iter(lambda: f.read(1 << 20), b""):  # videos can be large
            h.update(block)
        return h.hexdigest()


def origins():
    try:
        with open(ORIGINS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def remember(copy, source):
    data = origins()
    data[copy] = os.path.abspath(source)
    with open(ORIGINS, "w", encoding="utf-8") as f:
        json.dump(data, f)


def keep(path, name=None):
    """Copy a picture or video into the library and return the copy's path."""
    target = os.path.join(LIBRARY, digest(path)[:10], name or os.path.basename(path))
    if not os.path.exists(target):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(path, target)
    if not os.path.abspath(path).startswith(os.path.abspath(LIBRARY)):
        remember(target, path)
    return target


def saved_images():
    found = [os.path.join(d, f) for d, _, files in os.walk(LIBRARY) for f in files]
    return sorted(found, key=lambda p: os.path.basename(p).lower())
