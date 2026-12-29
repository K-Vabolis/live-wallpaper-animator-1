"""Lets the wallpapers on all monitors appear at the same moment."""
import json, os, shutil, time
from store import HOME

FOLDER = os.path.join(HOME, "ready")


def reset():
    shutil.rmtree(FOLDER, ignore_errors=True)
    os.makedirs(FOLDER, exist_ok=True)


def mark(token, name):
    try:
        os.makedirs(FOLDER, exist_ok=True)
        open(os.path.join(FOLDER, f"{token}-{name}"), "w").close()
    except OSError:
        pass  # worst case the others wait for the time limit


def wait(token, names, limit=15):
    """Until every name has been marked, giving up after the limit so one failure can't block the rest."""
    end = time.time() + limit
    while time.time() < end and not all(os.path.exists(os.path.join(FOLDER, f"{token}-{n}")) for n in names):
        time.sleep(0.02)


def beat(index, rect):
    """A running wallpaper says it is still here, and where."""
    try:
        os.makedirs(HOME, exist_ok=True)
        with open(os.path.join(HOME, f"alive-{index}.txt"), "w") as f:
            f.write(",".join(map(str, rect)))
    except OSError:
        pass


def running(index, rect):
    path = os.path.join(HOME, f"alive-{index}.txt")
    try:
        with open(path) as f:
            return f.read() == ",".join(map(str, rect)) and time.time() - os.path.getmtime(path) < 3
    except OSError:
        return False


def plan(token, everyone, keep):
    with open(os.path.join(FOLDER, f"{token}-plan.json"), "w") as f:
        json.dump({"all": everyone, "keep": keep}, f)


def planned(token):
    try:
        with open(os.path.join(FOLDER, f"{token}-plan.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"all": [], "keep": []}
