"""Should a wallpaper stop moving? True when it is covered, or (if chosen) on battery."""
import ctypes, os

if os.name == "nt":
    from ctypes import wintypes as wt


def on_battery():
    if os.name != "nt":
        return False
    status = (ctypes.c_ubyte * 12)()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(status)) and status[0] == 0


def covered(x, y, w, h):
    """Is a maximised or fullscreen window on this monitor?"""
    if os.name != "nt":
        return False
    u, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
    u.IsWindowVisible.argtypes = u.IsIconic.argtypes = u.IsZoomed.argtypes = [wt.HWND]
    u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    dwm.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(win, _):
        if not u.IsWindowVisible(win) or u.IsIconic(win):
            return True
        hidden, name, r = wt.DWORD(0), ctypes.create_unicode_buffer(64), wt.RECT()
        dwm.DwmGetWindowAttribute(win, 14, ctypes.byref(hidden), 4)  # other virtual desktop etc.
        u.GetClassNameW(win, name, 64)
        style = u.GetWindowLongW(win, -20)
        if hidden.value or name.value in ("Progman", "WorkerW", "Shell_TrayWnd") or style & 0x20:  # click-through overlay
            return True
        u.GetWindowRect(win, ctypes.byref(r))
        full = r.left <= x and r.top <= y and r.right >= x + w and r.bottom >= y + h
        big = u.IsZoomed(win) and x <= (r.left + r.right) / 2 < x + w and y <= (r.top + r.bottom) / 2 < y + h
        if full or big:
            found.append(win)
            return False
        return True

    u.EnumWindows(each, 0)
    return bool(found)
