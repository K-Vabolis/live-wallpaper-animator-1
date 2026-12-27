"""Shows the desktop picture Windows is using, separate from anything this app displays."""
import ctypes, os, shutil, subprocess, uuid
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageOps, ImageTk

import theme
from store import keep


def per_monitor_paths():
    """Ask Windows (IDesktopWallpaper) for each monitor's picture, left to right."""
    from ctypes import wintypes as wt
    ole = ctypes.OleDLL("ole32")
    free = ctypes.windll.ole32.CoTaskMemFree
    free.argtypes = [ctypes.c_void_p]
    clsid = ctypes.create_string_buffer(uuid.UUID("{C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD}").bytes_le)
    iid = ctypes.create_string_buffer(uuid.UUID("{B92B56A9-8B55-4E14-9A89-0199BBB6F93B}").bytes_le)
    ctypes.windll.ole32.CoInitialize(None)
    obj = ctypes.c_void_p()
    ole.CoCreateInstance(clsid, None, 4, iid, ctypes.byref(obj))
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents

    def call(index, types, *args):
        ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])(obj, *args)

    def text(index, types, arg):
        out = ctypes.c_void_p()
        call(index, types + [ctypes.POINTER(ctypes.c_void_p)], arg, ctypes.byref(out))
        value = ctypes.wstring_at(out.value)
        free(out)
        return value

    count = wt.UINT()
    call(6, [ctypes.POINTER(wt.UINT)], ctypes.byref(count))
    found = []
    for i in range(count.value):
        monitor = text(5, [wt.UINT], i)
        rect = wt.RECT()
        try:
            call(7, [wt.LPCWSTR, ctypes.POINTER(wt.RECT)], monitor, ctypes.byref(rect))
        except OSError:
            continue  # remembered by Windows but unplugged
        found.append((rect.left, rect.top, text(4, [wt.LPCWSTR], monitor)))
    call(2, [])  # release
    return [path for _, _, path in sorted(found)]


def desktop_wallpapers():
    """[(title, path or None, note)] for the user's own Windows wallpaper."""
    if os.name != "nt":
        return [("Desktop wallpaper", None, "Only available on Windows.")]
    try:
        paths = per_monitor_paths()
    except OSError:
        buf = ctypes.create_unicode_buffer(520)
        ctypes.windll.user32.SystemParametersInfoW(0x73, 520, buf, 0)
        paths = [buf.value]
    result = []
    for i, path in enumerate(paths):
        title, note = f"Monitor {i + 1}", path
        if not (path and os.path.isfile(path)):
            path, note = saved_copy()
        result.append((title, path, note))
    return result


def saved_copy():
    """Windows keeps its own copy of the wallpaper; use it if the original file is gone."""
    cache = os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Themes", "TranscodedWallpaper")
    if not os.path.isfile(cache):
        return None, "No picture is set (it may be a plain colour)."
    with Image.open(cache) as im:
        ext = {"JPEG": ".jpg"}.get(im.format, "." + im.format.lower())
    return keep(cache, "windows_wallpaper" + ext), "Original not found. This is the copy Windows kept."


def download(path, parent):
    ext = os.path.splitext(path)[1]
    out = filedialog.asksaveasfilename(parent=parent, initialfile=os.path.basename(path), defaultextension=ext,
                                       filetypes=[("Image", "*" + ext)])
    if out:
        try:
            shutil.copyfile(path, out)
        except OSError as e:
            messagebox.showerror("Wallpaper Motion", f"Could not save it:\n{e}", parent=parent)


def open_finder(root, use):
    win = tk.Toplevel(root, bg=theme.BG, padx=14, pady=8)
    win.title("My desktop wallpaper")
    win.pictures = []  # keeps the thumbnails alive
    for title, path, note in desktop_wallpapers():
        theme.label(win, title).pack(fill="x", pady=(10, 2))
        if path:
            try:
                with Image.open(path) as im:
                    win.pictures.append(ImageTk.PhotoImage(ImageOps.contain(im.convert("RGB"), (320, 180))))
                tk.Label(win, image=win.pictures[-1], bg=theme.BG, bd=0).pack(anchor="w")
            except OSError:
                pass
        tk.Label(win, text=note, bg=theme.BG, fg=theme.MUTED, font=theme.FONT, anchor="w", justify="left",
                 wraplength=460).pack(fill="x")
        if not path:
            continue
        row = tk.Frame(win, bg=theme.BG)
        row.pack(fill="x", pady=4)
        theme.button(row, "Download copy", lambda p=path: download(p, win), primary=True).pack(side="left")
        theme.button(row, "Open folder",
                     lambda p=path: subprocess.Popen(f'explorer /select,"{os.path.normpath(p)}"')
                     ).pack(side="left", padx=8)
        theme.button(row, "Use in this app", lambda p=path: (use(p), win.destroy())).pack(side="left")
