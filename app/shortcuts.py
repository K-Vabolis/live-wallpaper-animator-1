"""Desktop, Start menu and start-with-Windows shortcuts."""
import ctypes, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(HERE, "..", "assets", "app.ico")
ICON = os.path.normpath(ICON)
# name: (Windows folder number, script the shortcut runs)
PLACES = {"Desktop icon": (0x10, "app.py"), "Start menu": (0x02, "app.py"), "Start with Windows": (0x07, "startup.py")}


def link(place):
    buf = ctypes.create_unicode_buffer(520)
    ctypes.windll.shell32.SHGetFolderPathW(None, PLACES[place][0], None, 0, buf)
    return os.path.join(buf.value, "Wallpaper Motion.lnk")


def pythonw():
    quiet = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return quiet if os.path.exists(quiet) else sys.executable


def exists(place):
    return os.name == "nt" and os.path.exists(link(place))


def set_shortcut(place, on):
    if os.name != "nt":
        raise OSError("Shortcuts are only available on Windows.")
    if not on:
        if os.path.exists(link(place)):
            os.remove(link(place))
        return
    values = dict(os.environ, WM_LINK=link(place), WM_TARGET=pythonw(), WM_ICON=ICON, WM_DIR=HERE,
                  WM_ARGS=f'"{os.path.join(HERE, PLACES[place][1])}"')
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:WM_LINK);"
              "$s.TargetPath=$env:WM_TARGET;$s.Arguments=$env:WM_ARGS;$s.WorkingDirectory=$env:WM_DIR;"
              "$s.IconLocation=$env:WM_ICON;$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], env=values, check=True,
                   capture_output=True, creationflags=0x08000000)


def remove_all():
    """Delete every Wallpaper Motion shortcut we can find. Returns the ones that would not delete."""
    name = "Wallpaper Motion.lnk"
    found = [link(place) for place in PLACES] if os.name == "nt" else []
    menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu")
    for folder, _, files in os.walk(menu):  # includes the Startup folder
        found += [os.path.join(folder, f) for f in files if f == name]
    for base in ("USERPROFILE", "OneDrive", "PUBLIC"):
        if os.environ.get(base):
            found.append(os.path.join(os.environ[base], "Desktop", name))
    left = []
    for path in set(found):
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            left.append(path)
    if os.name == "nt":  # tell Windows to refresh its icons
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    return left
