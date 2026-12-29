"""Helps swap a small picture for a bigger copy of the same one, found with a web image search."""
import os, subprocess, time, webbrowser
from tkinter import messagebox
from PIL import Image

import options
from store import LIBRARY, keep, look, same_picture, saved_images
from upscale import needs_it

DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")
TYPES = (".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp")


def start(path):
    """Open the search page, and show the smallest copy of the picture, ready to drag into it."""
    smallest = min((p for p in saved_images() if same_picture(path, p)), key=lambda p: look(p)[1], default=path)
    webbrowser.open("https://images.google.com/")
    if os.name == "nt":
        subprocess.Popen(f'explorer /select,"{os.path.normpath(smallest)}"')


def arrived(path, screen, since):
    """A newly downloaded file showing the same picture, big enough for the screen, or None."""
    try:
        names = os.listdir(DOWNLOADS)
    except OSError:
        return None
    for name in names:
        new = os.path.join(DOWNLOADS, name)
        if not name.lower().endswith(TYPES):
            continue
        try:
            info = os.stat(new)
            if max(info.st_mtime, info.st_ctime) < since:
                continue
            with Image.open(new) as im:
                im.load()  # fails while the download is still being written
            if not needs_it(new, screen) and same_picture(path, new):
                return new
        except (OSError, ValueError):
            pass
    return None


def swap(path, new):
    """Put the bigger picture in the library in place of the enhanced copies. Returns (old paths, new path)."""
    old = [p for p in saved_images() if same_picture(path, p)
           and os.path.splitext(p)[0].endswith(("_enhanced", "_enhanced2", "_enhanced3", "_enhanced4"))]
    for p in old:  # they have more pixels than the download, so would be picked over it
        os.remove(p)
    copy = keep(new)
    gone = set(old) | {path}
    data = options.load()
    fix = lambda p: copy if p in gone else p
    data["favourites"] = [fix(p) for p in data["favourites"]]
    data["lists"] = {k: [fix(p) for p in v] for k, v in data["lists"].items()}
    data["daynight"] = {k: {t: fix(p) for t, p in v.items()} for k, v in data["daynight"].items()}
    options.save(data)
    return gone, copy


def find(root, path, screen, done, say):
    """Watch Downloads for up to 10 minutes; done(old paths, new path) is called when the picture arrives."""
    since = time.time() - 2
    messagebox.showinfo("Wallpaper Motion", "A search page and your picture's folder will open.\n\n"
                        "1. Drag the highlighted picture into the search box (camera icon).\n"
                        f"2. Download a copy at least {round(screen[0] / 1.2)} pixels wide to your Downloads folder.\n\n"
                        "The app will notice it and swap it in.")
    start(path)
    say("Waiting for the bigger picture in your Downloads folder...")

    def check():
        new = arrived(path, screen, since)
        if new:
            try:
                return done(*swap(path, new))
            except OSError as e:
                return say(f"Could not swap the picture: {e}")
        if time.time() - since < 600:
            root.after(2000, check)
        else:
            say("No bigger copy arrived. Press 'Find bigger copy' to try again.")

    check()
