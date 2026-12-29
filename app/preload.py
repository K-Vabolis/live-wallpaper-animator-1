"""Gets the next wallpaper ready while the current one keeps playing, so the switch is immediate."""
import json, os, threading

from store import CONFIG


def key(item):
    return json.dumps([item.get(k) for k in ("path", "effects", "trim", "adjust", "target")])


class Preload:
    def __init__(self, index, size, load, shown):
        self.index, self.size, self.load = index, size, load
        self.shown, self.made, self.thread, self.seen = key(shown), None, None, None

    def saved(self):
        with open(CONFIG) as f:
            return json.load(f)[self.index]

    def build(self):
        try:
            self.made = self.load(self.index, self.size)
        except Exception:
            self.made = None  # it is loaded again, and the error logged, when the button is pressed

    def watch(self):
        """Call every frame: starts loading when the app saves a different choice for this monitor."""
        if self.thread and self.thread.is_alive():
            return
        try:
            changed = os.path.getmtime(CONFIG)
            if changed == self.seen:
                return
            item = self.saved()
            self.seen = changed
        except (OSError, ValueError, KeyError):
            return  # the app is in the middle of saving
        wanted = key(item)
        if wanted != self.shown and not (self.made and key(self.made[0]) == wanted):
            self.thread = threading.Thread(target=self.build, daemon=True)
            self.thread.start()

    def take(self):
        """(item, scene, surface) for what is saved now, using the prepared one if it matches."""
        if self.thread:
            self.thread.join()
        wanted = key(self.saved())
        made = self.made if self.made and key(self.made[0]) == wanted else self.load(self.index, self.size)
        self.made, self.shown = None, wanted
        return made
