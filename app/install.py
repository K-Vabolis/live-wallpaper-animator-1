"""Small setup window: copies the app to a permanent folder and makes the chosen shortcuts."""
import importlib.util, os, shutil, site, subprocess, sys
import tkinter as tk
from tkinter import messagebox

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the folder above app\
DEST = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Programs", "WallpaperMotion")


PACKAGES = {"pillow": "PIL", "pygame-ce": "pygame", "opencv-python-headless": "cv2", "pystray": "pystray"}


def get_package(name):
    if importlib.util.find_spec(PACKAGES[name]):
        return  # already installed
    console = os.path.join(os.path.dirname(sys.executable), "python.exe")
    done = subprocess.run([console if os.path.exists(console) else sys.executable, "-m", "pip", "install", name],
                          capture_output=True, text=True, creationflags=0x08000000 if os.name == "nt" else 0)
    if done.returncode:
        raise OSError(f"Could not download {name}. Check your internet connection.\n{done.stderr[-400:]}")
    site.addsitedir(site.getusersitepackages())
    importlib.invalidate_caches()


def main():
    import progress
    import theme
    root = theme.window("Wallpaper Motion Setup")
    theme.label(root, "Choose what you want:").pack(anchor="w", pady=(0, 6))
    choices = {}
    for name, on in (("Desktop icon", True), ("Start menu", True), ("Start with Windows", False),
                     ("Tray icon", True), ("Open the app when finished", True)):
        choices[name] = tk.BooleanVar(value=on)
        tk.Checkbutton(root, text=name, variable=choices[name], bg=theme.BG, fg=theme.TEXT, selectcolor=theme.FIELD,
                       activebackground=theme.BG, activeforeground=theme.TEXT, font=theme.FONT).pack(anchor="w")
    theme.label(root, f"Installs to: {DEST}", muted=True).pack(anchor="w", pady=8)

    def install():
        wanted = {name: var.get() for name, var in choices.items()}
        for button in buttons:
            button.pack_forget()

        def copy():
            if os.path.normcase(HERE) != os.path.normcase(DEST):
                shutil.copytree(HERE, DEST, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("__pycache__", "log.txt"))
                for name in os.listdir(DEST):  # files left loose by older versions
                    if name.endswith((".py", ".onnx", ".ico")) or name == "upscale_LICENSE.txt":
                        os.remove(os.path.join(DEST, name))

        def shortcuts():
            sys.path.insert(0, os.path.join(DEST, "app"))  # so the shortcuts point at the installed copy
            sys.modules.pop("shortcuts", None)
            from shortcuts import PLACES, set_shortcut
            from startup import NO_TRAY
            for place in PLACES:
                set_shortcut(place, wanted[place])
            if not wanted["Tray icon"]:
                open(NO_TRAY, "w").close()
            elif os.path.exists(NO_TRAY):
                os.remove(NO_TRAY)

        def done():
            if wanted["Open the app when finished"]:
                from shortcuts import pythonw
                subprocess.Popen([pythonw(), os.path.join(DEST, "app", "app.py")], cwd=DEST)
            messagebox.showinfo("Wallpaper Motion Setup", "Wallpaper Motion is installed.")
            root.destroy()

        def failed(error):
            messagebox.showerror("Wallpaper Motion Setup", f"Setup could not finish:\n{error}")
            root.destroy()

        steps = [(f"Getting {name}", lambda name=name: get_package(name)) for name in PACKAGES]
        steps += [("Copying the app", copy), ("Creating shortcuts", shortcuts)]
        progress.run(root, steps, done, failed)

    buttons = [theme.button(root, "Install", install, primary=True), theme.button(root, "Cancel", root.destroy)]
    buttons[0].pack(side="right")
    buttons[1].pack(side="left")
    root.mainloop()


if __name__ == "__main__":
    main()
