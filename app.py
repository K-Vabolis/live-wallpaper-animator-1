import json, os, shutil, subprocess, sys, threading, time
import tkinter as tk
from tkinter import filedialog, messagebox
import pygame
from PIL import Image, ImageTk

import theme
from finder import open_finder
from effects import ALL, MOTION, PARTICLES, EXTRA, Scene, auto_effects
from media import VIDEO_EXT, is_video
from player import HERE, dpi_aware, monitors
from store import CONFIG, STATE, keep, saved_images
from upscale import enhance, needs_it

dpi_aware()
root = theme.window("Wallpaper Motion")
root.resizable(True, True)
screens = monitors()
try:
    with open(CONFIG) as f:
        saved = json.load(f)
except (OSError, ValueError):
    saved = {}
setups = [{"path": saved.get(str(i), {}).get("path", ""), "effects": saved.get(str(i), {}).get("effects", ["Auto"]),
           "on": saved.get(str(i), {}).get("on", True)}
          for i in range(len(screens))]
current, scene, photo, pending, last = 0, None, None, None, time.time()
busy = set()  # pictures being enhanced right now
ticks = {name: tk.BooleanVar() for name in ["Auto"] + ALL}


def draw_layout():
    layout.delete("all")
    left, top = min(s[0] for s in screens), min(s[1] for s in screens)
    right, bottom = max(s[0] + s[2] for s in screens), max(s[1] + s[3] for s in screens)
    k = min(600 / (right - left), 100 / (bottom - top))
    ox = (620 - (right - left) * k) / 2
    for i, (x, y, w, h) in enumerate(screens):
        box = (ox + (x - left) * k, 5 + (y - top) * k, ox + (x - left + w) * k - 4, 5 + (y - top + h) * k - 4)
        tag = f"m{i}"
        layout.create_rectangle(box, fill=theme.ACCENT if i == current else theme.FIELD, width=0, tags=tag)
        name = os.path.basename(setups[i]["path"]) or "nothing chosen"
        layout.create_text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, fill=theme.TEXT, justify="center",
                           text=f"Monitor {i + 1}{'' if setups[i]['on'] else ' (off)'}\n{w}x{h}\n{name[:18]}", tags=tag, font=("Segoe UI", 8))
        layout.tag_bind(tag, "<Button-1>", lambda _e, n=i: select(n))


def select(n):
    global current
    current = n
    for name, var in ticks.items():
        var.set(name in setups[n]["effects"])
    draw_layout()
    rebuild()


def rebuild(*_):
    """Make a new preview scene at the current preview size, in the monitor's shape."""
    global scene, pending
    pending = None
    path = setups[current]["path"]
    w, h = screens[current][2:]
    k = min(max(stage.winfo_width(), 320) / w, max(stage.winfo_height(), 180) / h)
    scene = None
    if not os.path.isfile(path):
        preview.config(image="", text="Browse for an image or video for this monitor")
        note.config(text="")
        return
    try:
        scene = Scene(path, setups[current]["effects"], (max(2, int(w * k)), max(2, int(h * k))))
        auto = "Auto" in setups[current]["effects"]
        using = ", ".join(auto_effects(path)) or "no effects (video plays as it is)"
        note.config(text=f"Auto is using: {using}" if auto else "")
        if path in busy:
            note.config(text="Enhancing this small picture, please wait...")
    except Exception as e:
        preview.config(image="", text=f"Could not open that file:\n{e}")


def later(_e=None):
    global pending
    if pending:
        root.after_cancel(pending)
    pending = root.after(250, rebuild)


def animate():
    global photo, last
    now = time.time()
    dt, last = min(now - last, 0.1), now
    if scene:
        surface = pygame.Surface((scene.w, scene.h))
        mx = (preview.winfo_pointerx() - preview.winfo_rootx()) / max(1, preview.winfo_width()) * 2 - 1
        my = (preview.winfo_pointery() - preview.winfo_rooty()) / max(1, preview.winfo_height()) * 2 - 1
        scene.draw(surface, dt, (max(-1, min(1, mx)), max(-1, min(1, my))))
        data = pygame.image.tobytes(surface, "RGB")
        photo = ImageTk.PhotoImage(Image.frombytes("RGB", surface.get_size(), data))
        preview.config(image=photo, text="")
    root.after(33, animate)


def ticked(name):
    if name == "Auto":
        for other in ALL:
            ticks[other].set(False)
    else:
        ticks["Auto"].set(False)
    share([n for n, v in ticks.items() if v.get()])
    rebuild()


def share(effects):
    """Give these effects to the selected monitor, and to every ticked one if 'Same effects' is on."""
    for i, s in enumerate(setups):
        if i == current or (same.get() and s["on"]):
            s["effects"] = list(effects)
    save_config()


def browse():
    p = filedialog.askopenfilename(filetypes=[
        ("Images and videos", "*.png *.gif *.jpg *.jpeg *.bmp *.webp " + " ".join("*" + e for e in VIDEO_EXT)),
        ("All files", "*.*")])
    if p:
        use(p)


def use(p):
    try:
        setups[current]["path"] = keep(p)
    except OSError as e:
        return messagebox.showerror("Wallpaper Motion", f"Could not save that file:\n{e}")
    save_config()
    draw_layout()
    rebuild()
    improve(setups[current]["path"], screens[current][2:])


def improve(path, screen):
    """Enhance a small picture in the background, then swap it in wherever the small one is used."""
    try:
        if path in busy or is_video(path) or not needs_it(path, screen):
            return
    except OSError:
        return  # the preview already explains that the file can't be opened
    busy.add(path)
    rebuild()
    result = {}

    def work():
        try:
            result["path"] = enhance(path)
        except Exception as e:
            result["error"] = str(e)

    def check():
        if worker.is_alive():
            return root.after(300, check)
        busy.discard(path)
        if "error" in result:
            rebuild()
            return messagebox.showwarning("Wallpaper Motion", f"Could not enhance that picture:\n{result['error']}")
        for s in setups:
            if s["path"] == path:
                s["path"] = result["path"]
        save_config()
        draw_layout()
        rebuild()
        note.config(text="Picture enhanced. Press 'Set as wallpaper' to show it.")

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    check()


def save_config():
    data = {str(i): dict(s, rect=screens[i]) for i, s in enumerate(setups)}
    with open(CONFIG, "w") as f:
        json.dump(data, f)
    return data


def library():
    """Every image and video ever used, even if the original file was deleted."""
    win = tk.Toplevel(root, bg=theme.BG, padx=12, pady=12)
    win.title("My images and videos")
    items = saved_images()
    box = tk.Listbox(win, width=50, height=12, bg=theme.FIELD, fg=theme.TEXT, selectbackground=theme.ACCENT,
                     relief="flat", highlightthickness=0, font=theme.FONT)
    box.pack()
    for p in items:
        box.insert("end", os.path.basename(p))

    def chosen():
        return items[box.curselection()[0]] if box.curselection() else None

    def pick():
        if chosen():
            use(chosen())
            win.destroy()

    def download():
        p = chosen()
        if not p:
            return
        ext = os.path.splitext(p)[1]
        out = filedialog.asksaveasfilename(parent=win, initialfile=os.path.basename(p), defaultextension=ext,
                                           filetypes=[("Video" if is_video(p) else "Image", "*" + ext)])
        if out:
            try:
                shutil.copyfile(p, out)
            except OSError as e:
                messagebox.showerror("Wallpaper Motion", f"Could not save it:\n{e}", parent=win)

    theme.button(win, "Use on this monitor", pick, primary=True).pack(side="right", pady=(8, 0))
    theme.button(win, "Download copy", download).pack(side="left", pady=(8, 0))


def copy_to_all():
    for s in setups:
        s.update(path=setups[current]["path"], effects=list(setups[current]["effects"]))
    draw_layout()


def set_token(token):
    with open(STATE, "w") as f:
        f.write(token)


def apply():
    data = {str(i): dict(s, rect=screens[i]) for i, s in enumerate(setups) if s["on"] and os.path.isfile(s["path"])}
    if not data:
        return messagebox.showerror("Wallpaper Motion", "Tick at least one monitor that has an image or video.")
    save_config()
    token = str(time.time())
    set_token(token)  # older wallpapers see a new token and close
    for i in data:
        subprocess.Popen([sys.executable, os.path.join(HERE, "player.py"), i, token])


layout = tk.Canvas(root, width=620, height=110, bg=theme.BG, highlightthickness=0)
layout.pack()
show = tk.Frame(root, bg=theme.BG)
show.pack(fill="x")
theme.label(show, "Show wallpaper on").pack(side="left", padx=(0, 10))


def toggle(n, var):
    setups[n]["on"] = var.get()
    save_config()
    draw_layout()


for n in range(len(screens)):
    on = tk.BooleanVar(value=setups[n]["on"])
    tk.Checkbutton(show, text=f"Monitor {n + 1}", variable=on, command=lambda n=n, v=on: toggle(n, v),
                   bg=theme.BG, fg=theme.TEXT, selectcolor=theme.FIELD, activebackground=theme.BG,
                   activeforeground=theme.TEXT, font=theme.FONT).pack(side="left", padx=(0, 12))
same = tk.BooleanVar(value=len({tuple(s["effects"]) for s in setups}) == 1)
tk.Checkbutton(show, text="Same effects on all ticked", variable=same,
               command=lambda: share(setups[current]["effects"]), bg=theme.BG, fg=theme.TEXT,
               selectcolor=theme.FIELD, activebackground=theme.BG, activeforeground=theme.TEXT,
               font=theme.FONT).pack(side="right")
row = tk.Frame(root, bg=theme.BG)
row.pack(fill="x", pady=6)
theme.button(row, "Browse image / video", browse, primary=True).pack(side="left")
theme.button(row, "My library", library).pack(side="left", padx=(8, 0))
theme.button(row, "My desktop wallpaper", lambda: open_finder(root, use)).pack(side="left", padx=(8, 0))
theme.button(row, "Use on all monitors", copy_to_all).pack(side="left", padx=8)
note = theme.label(root, "", muted=True)
note.pack(fill="x")
bottom = tk.Frame(root, bg=theme.BG)
bottom.pack(side="bottom", fill="x")
theme.button(bottom, "Set as wallpaper", apply, primary=True).pack(side="right")
theme.button(bottom, "Stop wallpaper", lambda: set_token("stop")).pack(side="left")
grid = tk.Frame(root, bg=theme.BG)
grid.pack(side="bottom", fill="x", pady=8)
r = 0
for title, names in (("", ["Auto"]), ("Motion", MOTION), ("Weather", list(PARTICLES)), ("Extras", EXTRA)):
    theme.label(grid, title, muted=True).grid(row=r, column=0, sticky="nw", padx=(0, 8))
    for i, name in enumerate(names):
        tk.Checkbutton(grid, text=name, variable=ticks[name], command=lambda n=name: ticked(n), bg=theme.BG,
                       fg=theme.TEXT, selectcolor=theme.FIELD, activebackground=theme.BG,
                       activeforeground=theme.TEXT, font=theme.FONT).grid(row=r + i // 4, column=1 + i % 4, sticky="w")
    r += (len(names) + 3) // 4
stage = tk.Frame(root, bg=theme.CARD, width=620, height=330)
stage.pack(fill="both", expand=True)
stage.pack_propagate(False)
preview = tk.Label(stage, bg=theme.CARD, fg=theme.MUTED, bd=0, font=theme.FONT)
preview.pack(expand=True)
stage.bind("<Configure>", later)
for s in setups:  # keep copies of any image already set
    if os.path.isfile(s["path"]):
        s["path"] = keep(s["path"])
select(0)
for s, screen in zip(setups, screens):  # also enhance small pictures chosen in an older version
    if os.path.isfile(s["path"]):
        improve(s["path"], screen[2:])
animate()
root.protocol("WM_DELETE_WINDOW", lambda: (save_config(), root.destroy()))
root.mainloop()
