"""Runs one monitor's wallpaper.  Usage: player.py MONITOR_NUMBER TOKEN"""
import ctypes, json, os, random, sys, time, traceback
import pygame
from effects import Scene
from store import CONFIG, STATE, HOME, library_items, same_picture
import options
import sync
from preload import Preload
from pause import covered, on_battery

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "log.txt")
WIN = os.name == "nt"
if WIN:
    from ctypes import wintypes as wt


def log(text):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + text + "\n")


def dpi_aware():
    """Use real pixels on every monitor, even when their Windows scaling differs."""
    if not WIN:
        return
    u = ctypes.windll.user32
    u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    if not u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
        u.SetProcessDPIAware()


def screens_with_names():
    """[(device name, (x, y, width, height))] in Windows' display-number order, so moving them keeps the order."""
    if not WIN:
        return [("DISPLAY1", (0, 0, 1920, 1080)), ("DISPLAY2", (1920, 0, 2560, 1440))]

    class Info(ctypes.Structure):
        _fields_ = [("size", wt.DWORD), ("area", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD),
                    ("device", wt.WCHAR * 32)]

    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HANDLE, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
    def each(monitor, _dc, rect, _data):
        r, info = rect.contents, Info()
        info.size = ctypes.sizeof(Info)
        ctypes.windll.user32.GetMonitorInfoW(wt.HANDLE(monitor), ctypes.byref(info))
        found.append((info.device, (r.left, r.top, r.right - r.left, r.bottom - r.top)))
        return True

    ctypes.windll.user32.EnumDisplayMonitors(None, None, each, 0)
    return sorted(found, key=lambda f: (int("".join(c for c in f[0] if c.isdigit()) or 0), f[1]))


def monitors():
    """(x, y, width, height) for every screen, in real pixels."""
    return [rect for _, rect in screens_with_names()]


class BitmapHeader(ctypes.Structure if WIN else object):
    if WIN:
        _fields_ = [("size", wt.DWORD), ("width", wt.LONG), ("height", wt.LONG), ("planes", wt.WORD),
                    ("bits", wt.WORD), ("compression", wt.DWORD), ("image", wt.DWORD), ("xppm", wt.LONG),
                    ("yppm", wt.LONG), ("used", wt.DWORD), ("important", wt.DWORD)]


class DesktopWindow:
    """Our own window behind the desktop icons, painted directly with Windows drawing calls."""

    def __init__(self, x, y, w, h):
        self.w, self.h = w, h
        u = self.u = ctypes.WinDLL("user32", use_last_error=True)
        self.gdi = ctypes.WinDLL("gdi32", use_last_error=True)
        u.FindWindowW.restype = u.FindWindowExW.restype = u.CreateWindowExW.restype = wt.HWND
        u.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
        u.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
        u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD] + [ctypes.c_int] * 4 + [
            wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        u.SetWindowPos.argtypes = [wt.HWND, wt.HWND] + [ctypes.c_int] * 4 + [wt.UINT]
        u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
        u.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.COLORREF, wt.BYTE, wt.DWORD]
        u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        u.GetParent.restype = wt.HWND
        u.GetParent.argtypes = [wt.HWND]
        u.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT, ctypes.c_void_p]
        u.GetDC.restype = wt.HDC
        u.GetDC.argtypes = u.IsWindow.argtypes = u.IsWindowVisible.argtypes = u.DestroyWindow.argtypes = [wt.HWND]
        u.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
        u.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
        u.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
        self.gdi.SetDIBitsToDevice.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD, wt.DWORD, ctypes.c_int,
                                               ctypes.c_int, wt.UINT, wt.UINT, ctypes.c_char_p,
                                               ctypes.c_void_p, wt.UINT]

        self.progman = u.FindWindowW("Progman", None)
        u.SendMessageTimeoutW(self.progman, 0x052C, 0xD, 1, 0, 1000, None)
        self.defview = u.FindWindowExW(self.progman, None, "SHELLDLL_DefView", None)
        self.raised = bool(u.GetWindowLongW(self.progman, -20) & 0x00200000) or (
            sys.getwindowsversion().build >= 26100 and bool(self.defview))
        parent = self.progman
        if not self.raised:
            found = []

            @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
            def each(top, _):
                if u.FindWindowExW(top, None, "SHELLDLL_DefView", None):
                    found.append(u.FindWindowExW(None, top, "WorkerW", None))
                return True

            u.EnumWindows(each, 0)
            parent = next((f for f in found if f), None) or self.progman

        area = wt.RECT()
        u.GetWindowRect(parent, ctypes.byref(area))
        ex = 0x08000000 | (0x00080000 if self.raised else 0)  # no-activate, layered
        self.hwnd = u.CreateWindowExW(ex, "Static", None, 0x50000000, x - area.left, y - area.top, w, h,
                                      parent, None, None, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        layered = u.SetLayeredWindowAttributes(self.hwnd, 0, 255, 2) if self.raised else None
        self.restack(first=True)
        self.info = BitmapHeader(ctypes.sizeof(BitmapHeader), w, -h, 1, 32)
        log(f"v3 raised={self.raised} host={self.hwnd} layered={layered} "
            f"visible={u.IsWindowVisible(self.hwnd)} rect={x},{y},{w},{h}")

    def restack(self, first=False):
        """Icons on top, our windows, then the normal wallpaper.
        Each window is placed once, so two monitors never fight over who is on top."""
        if not self.raised:
            return
        if first:
            self.u.SetWindowPos(self.hwnd, self.defview, 0, 0, 0, 0, 0x0053)
        worker = self.u.FindWindowExW(self.progman, None, "WorkerW", None)
        if worker:
            self.u.SetWindowPos(worker, 1, 0, 0, 0, 0, 0x0013)  # 1 = very bottom

    def follow(self, x, y, w, h):
        """Put the window back over its screen if Windows has moved or resized it."""
        now, area = wt.RECT(), wt.RECT()
        self.u.GetWindowRect(self.hwnd, ctypes.byref(now))
        if (now.left, now.top, now.right - now.left, now.bottom - now.top) == (x, y, w, h):
            return
        self.u.GetWindowRect(self.u.GetParent(self.hwnd), ctypes.byref(area))
        self.u.SetWindowPos(self.hwnd, None, x - area.left, y - area.top, w, h, 0x0014)  # keep z-order, no focus
        self.w, self.h = w, h
        self.info = BitmapHeader(ctypes.sizeof(BitmapHeader), w, -h, 1, 32)
        log(f"moved back to {x},{y},{w},{h}")

    def show(self, surface):
        msg = wt.MSG()
        while self.u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            self.u.DispatchMessageW(ctypes.byref(msg))
        dc = self.u.GetDC(self.hwnd)
        lines = self.gdi.SetDIBitsToDevice(dc, 0, 0, self.w, self.h, 0, 0, 0, self.h,
                                           pygame.image.tobytes(surface, "BGRA"), ctypes.byref(self.info), 0)
        self.u.ReleaseDC(self.hwnd, dc)
        return lines


def mouse_offset(x, y, w, h):
    """Mouse position from -1 to 1 across this monitor."""
    if not WIN:
        return 0, 0
    p = wt.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
    return max(-1, min(1, (p.x - x) / w * 2 - 1)), max(-1, min(1, (p.y - y) / h * 2 - 1))


def token_now():
    try:
        with open(STATE) as f:
            return f.read()
    except OSError:
        return ""


def scene_for(path, item, size):
    """A wallpaper with the settings last used on it."""
    try:
        with open(os.path.join(HOME, "wallpaper_settings.json")) as f:
            saved = json.load(f).get(path, {})
    except (OSError, ValueError):
        saved = {}
    return Scene(path, saved.get("effects", ["Auto"]), size, item.get("target"),
                 saved.get("trim", 0), saved.get("adjust"))


def shuffles(opts, monitor):
    """The slideshow only runs with Shuffle ticked, on the monitor chosen under 'Shuffle on monitor'."""
    return bool(opts["shuffle"]) and str(opts["shuffle_on"]) == str(monitor)


def next_slide(current, opts, monitor="0"):
    """The next wallpaper: from the favourites if there are any, otherwise the whole library."""
    files = library_items()
    starred = [p for p in files if any(os.path.isfile(s) and same_picture(p, s) for s in opts["favourites"])]
    files = starred or files
    if opts["shuffle"]:  # this monitor's own shuffle list wins
        files = [p for p in opts["lists"].get(str(monitor), []) if os.path.isfile(p)]  # empty = leave it alone
    at = next((i for i, p in enumerate(files) if same_picture(p, current)), -1)
    others = [i for i in range(len(files)) if i != at]
    if not others:
        return None
    return files[random.choice(others) if opts["shuffle"] else (at + 1) % len(files)]


def load(index, size):
    """This monitor's saved setup and its scene, with the first frame already drawn."""
    with open(CONFIG) as f:
        item = json.load(f)[index]
    scene = Scene(item["path"], item["effects"], size, item.get("target"), item.get("trim", 0), item.get("adjust"))
    surface = pygame.Surface(size, 0, 32)
    scene.draw(surface, 0)
    return item, scene, surface


def main():
    index, token = sys.argv[1:3]
    dpi_aware()
    with open(CONFIG) as f:
        x, y, w, h = json.load(f)[index]["rect"]
    item, scene, surface = load(index, (w, h))  # do the slow part before showing anything
    everyone = sys.argv[3].split(",") if len(sys.argv) > 3 else [index]
    sync.mark(token, index)
    sync.wait(token, everyone)
    window = DesktopWindow(x, y, w, h) if WIN else None
    if window:
        window.show(surface)
    sync.mark(token, "go")  # the old wallpapers can close now
    clock = pygame.time.Clock()
    frames = 0
    opts, checked, paused, shown_for = options.load(), 0.0, False, 0.0
    chosen = showing = item["path"]  # chosen = the normal wallpaper, showing = what is on screen
    upcoming = Preload(index, (w, h), load, item)
    while not window or window.u.IsWindow(window.hwnd):
        upcoming.watch()
        newest = token_now()
        if newest != token:
            plan = sync.planned(newest)
            if index not in plan["keep"]:
                break
            token = newest
            try:  # swap in place: no new program or window to start
                item, scene, surface = upcoming.take()
                chosen = showing = item["path"]
                shown_for = 0.0
            except Exception:
                log(traceback.format_exc())  # keep the current picture
            sync.mark(token, index)
            sync.wait(token, plan["all"])
            if window:
                window.show(surface)
            sync.mark(token, "go")
        dt = min(clock.tick(opts["fps"]) / 1000, 0.1)
        if time.time() - checked >= 1:  # once a second is enough
            checked, opts = time.time(), options.load()
            try:  # screens can move or change size after sleep, a game or a monitor turning off
                screens = monitors()
                if window and int(index) < len(screens):
                    nx, ny, nw, nh = screens[int(index)]
                    if (nw, nh) != (w, h):  # redraw everything at the new size
                        new_surface = pygame.Surface((nw, nh), 0, 32)
                        new_scene = (Scene(showing, item["effects"], (nw, nh), item.get("target"), item.get("trim", 0),
                                           item.get("adjust")) if showing == item["path"]
                                     else scene_for(showing, item, (nw, nh)))
                        new_scene.draw(new_surface, 0)
                        scene, surface = new_scene, new_surface
                        upcoming = Preload(index, (nw, nh), load, item)
                    x, y, w, h = nx, ny, nw, nh
                    window.follow(x, y, w, h)
            except Exception:
                log(traceback.format_exc())  # try again next second
            sync.beat(index, (x, y, w, h))
            paused = frames > 0 and ((opts["pause_full"] and covered(x, y, w, h))
                                     or (opts["pause_battery"] and on_battery()))
            if not paused:
                shown_for += 1
            try:
                due = options.timed_path(opts, index, time.localtime().tm_hour)
                turn = shuffles(opts, index)
                want = due or (showing if opts["slides"] and turn else chosen)
                if not due and turn and opts["slides"] and shown_for >= opts["slides"] * 60:
                    shown_for = 0
                    want = next_slide(showing, opts, index) or showing
                if want != showing:
                    scene, showing = scene_for(want, item, (w, h)), want
            except Exception:
                log(traceback.format_exc())  # keep the current one
        if paused:
            if window:
                msg = wt.MSG()
                while window.u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    window.u.DispatchMessageW(ctypes.byref(msg))
                window.restack()
            time.sleep(0.25)
            continue
        scene.draw(surface, dt, mouse_offset(x, y, w, h))
        if window:
            lines = window.show(surface)
            if frames == 0:
                log(f"monitor {index}: first frame drew {lines} of {h} lines")
            if frames % opts["fps"] == 0:
                window.restack()
        frames += 1
    newer = token_now()
    if window and newer not in ("stop", token):
        sync.wait(newer, ["go"])  # hold the old picture until the new ones are up
    if window:  # remove our window and repaint the normal wallpaper
        window.u.DestroyWindow(window.hwnd)
        window.u.RedrawWindow.argtypes = [wt.HWND, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
        window.u.RedrawWindow(None, None, None, 0x0185)  # repaint only, never change Windows' wallpaper


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log(traceback.format_exc())
        raise
