"""Settings and a private copy of every image, kept in AppData so they survive deletes and updates."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib, json, os, shutil

HOME = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "WallpaperMotion")
LIBRARY = os.path.join(HOME, "library")
CONFIG = os.path.join(HOME, "config.json")
STATE = os.path.join(HOME, "state.txt")
ORIGINS = os.path.join(HOME, "origins.json")
os.makedirs(LIBRARY, exist_ok=True)


def digest(path):
    """Fingerprint of a file's contents, remembered until the file changes."""
    info = os.stat(path)
    return _digest(path, info.st_size, info.st_mtime_ns)


@lru_cache(maxsize=256)
def _digest(path, _size, _changed):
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


LOOKS = os.path.join(HOME, "looks.json")
try:
    with open(LOOKS) as f:
        looks = {k: (v[0], v[1], bytes.fromhex(v[2])) for k, v in json.load(f).items()}
except (OSError, ValueError):
    looks = {}


def save_looks():
    """So the library doesn't have to open every file again next time."""
    keep_these = {k: (v[0], v[1], v[2].hex()) for k, v in looks.items()
                  if isinstance(v[2], bytes) and k.startswith(LIBRARY)}
    with open(LOOKS, "w") as f:
        json.dump(keep_these, f)


def look(path):
    """(is video, pixel count, tiny copy), used to tell whether two files show the same thing."""
    if path not in looks:
        from PIL import Image
        video = path.lower().endswith((".mp4", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".m4v"))
        try:
            if video:
                import cv2
                cap = cv2.VideoCapture(path)
                cap.set(cv2.CAP_PROP_POS_FRAMES, cap.get(cv2.CAP_PROP_FRAME_COUNT) // 2)
                im = Image.fromarray(cap.read()[1][..., ::-1])
                cap.release()
                size = im.size
            else:
                with Image.open(path) as source:
                    size = source.size
                    source.draft("RGB", (64, 64))
                    im = source.convert("RGB")
            looks[path] = video, size[0] * size[1], im.resize((16, 16), Image.BOX).tobytes()
        except Exception:
            looks[path] = video, 0, path  # unreadable: never matches anything else
    return looks[path]


def same_picture(a, b):
    (va, _, ta), (vb, _, tb) = look(a), look(b)
    if va != vb or isinstance(ta, str) or isinstance(tb, str):
        return a == b
    import numpy as np
    difference = np.frombuffer(ta, np.uint8).astype(np.int16) - np.frombuffer(tb, np.uint8)
    return np.abs(difference).mean() < 6


def library_items():
    """One entry for each different picture or video: the largest copy of it."""
    files = saved_images()
    with ThreadPoolExecutor() as pool:  # open new files several at a time
        list(pool.map(look, files))
    found = []
    for path in sorted(files, key=lambda p: -look(p)[1]):
        if not path.endswith(".part") and not any(same_picture(path, other) for other in found):
            found.append(path)
    return sorted(found, key=lambda p: os.path.basename(p).lower())


def keep(path, name=None):
    """Copy a picture or video into the library and return the copy's path. Never adds a duplicate."""
    if os.path.abspath(path).startswith(os.path.abspath(LIBRARY)):
        return path
    existing = saved_images()
    for other in sorted(existing, key=lambda p: -look(p)[1]):
        if same_picture(path, other) and look(other)[1] >= look(path)[1]:
            return other
    stem, ext = os.path.splitext(name or os.path.basename(path))
    taken = {os.path.basename(p).lower() for p in existing}
    final, n = stem + ext, 2
    while final.lower() in taken:  # a different picture with the same name
        final, n = f"{stem} ({n}){ext}", n + 1
    target = os.path.join(LIBRARY, digest(path)[:10], final)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(path, target)
    remember(target, path)
    return target


def saved_images():
    found = [os.path.join(d, f) for d, _, files in os.walk(LIBRARY) for f in files]
    return sorted(found, key=lambda p: os.path.basename(p).lower())
