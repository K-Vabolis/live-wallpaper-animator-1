import json, os, shutil, subprocess, sys, threading, time
import tkinter as tk
from tkinter import filedialog, messagebox
import pygame
from PIL import Image, ImageDraw, ImageOps, ImageTk

import theme
from shortcuts import ICON, PLACES, exists, set_shortcut
from startup import NO_TRAY, launch
from alive import arrows_path, load_arrows, still_path
from finder import open_finder
from colours import target
from effects import ALL, MOTION, PARTICLES, EXTRA, Scene, auto_effects
from media import VIDEO_EXT, is_video
from player import HERE, dpi_aware, monitors
from store import CONFIG, STATE, keep, saved_images
from upscale import enhance, needs_it

dpi_aware()
if os.name == "nt":  # so the taskbar shows our icon, not Python's
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WallpaperMotion")
root = theme.window("Wallpaper Motion")
if os.name == "nt":
    root.iconbitmap(default=ICON)
root.resizable(True, True)
screens = monitors()
try:
    with open(CONFIG) as f:
        saved = json.load(f)
except (OSError, ValueError):
    saved = {}
setups = [{"path": saved.get(str(i), {}).get("path", ""), "effects": saved.get(str(i), {}).get("effects", ["Auto"]),
           "on": saved.get(str(i), {}).get("on", True), "copy_from": saved.get(str(i), {}).get("copy_from", -1), "trim": saved.get(str(i), {}).get("trim", 0)}
          for i in range(len(screens))]
current, scene, photo, pending, last = 0, None, None, None, time.time()
busy = set()  # pictures being enhanced right now
ticks = {name: tk.BooleanVar() for name in ["Auto"] + ALL}


def colour_goal(n):
    """Colours that monitor n should copy, or None if it keeps its own."""
    src = source.get()
    if src < 0 or src == n or not os.path.isfile(setups[src]["path"]):
        return None
    return target([setups[src]["path"]])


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
    trim.set(bool(setups[current]["trim"]))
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
        scene = Scene(path, setups[current]["effects"], (max(2, int(w * k)), max(2, int(h * k))),
                      colour_goal(current), setups[current]["trim"])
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


def paint_still():
    """Left-drag brushes what must not move; right-drag draws the direction something should flow."""
    path = setups[current]["path"]
    if not os.path.isfile(path) or is_video(path):
        return messagebox.showinfo("Wallpaper Motion", "Choose a picture first.")
    mw, mh = screens[current][2:]
    size = (800, round(800 * mh / mw))
    with Image.open(path) as im:
        pic = ImageOps.exif_transpose(im).convert("RGB")
        pic = ImageOps.fit(pic.crop((0, 0, pic.width, round(pic.height * (1 - setups[current]["trim"])))), size)
    saved_mask = still_path(path)
    mask = Image.new("L", size)
    if os.path.exists(saved_mask):
        with Image.open(saved_mask) as im:
            mask = ImageOps.fit(im.convert("L"), size)
    arrows, start = load_arrows(path), []
    win = tk.Toplevel(root, bg=theme.BG, padx=12, pady=12)
    win.title("Motion")
    theme.label(win, "Left-drag: keep still (red).   Right-drag: arrow showing which way to flow.").pack(pady=(0, 8))
    view = tk.Label(win, bd=0, cursor="crosshair")
    view.pack()

    def show():
        red = Image.new("RGB", size, (255, 60, 60))
        shown = Image.composite(red, pic, mask.point(lambda v: v // 2))
        pen = ImageDraw.Draw(shown)
        for x0, y0, x1, y1 in arrows:
            x0, y0, x1, y1 = x0 * size[0], y0 * size[1], x1 * size[0], y1 * size[1]
            pen.line((x0, y0, x1, y1), fill=theme.ACCENT, width=4)
            pen.ellipse((x1 - 7, y1 - 7, x1 + 7, y1 + 7), fill=theme.ACCENT)  # the dot is the head
        win.photo = ImageTk.PhotoImage(shown)
        view.config(image=win.photo)

    def brush(e):
        ImageDraw.Draw(mask).ellipse((e.x - 22, e.y - 22, e.x + 22, e.y + 22), fill=255)
        show()

    def arrow_end(e):
        if start and abs(e.x - start[0][0]) + abs(e.y - start[0][1]) > 10:
            x0, y0 = start[0]
            arrows.append((x0 / size[0], y0 / size[1], e.x / size[0], e.y / size[1]))
            show()

    def undo():
        if arrows:
            arrows.pop()
            show()

    def clear():
        arrows.clear()
        mask.paste(0, (0, 0) + size)
        show()

    def done():
        os.makedirs(os.path.dirname(saved_mask), exist_ok=True)
        mask.save(saved_mask)
        with open(arrows_path(path), "w") as f:
            json.dump(arrows, f)
        win.destroy()
        ticks["Alive"].set(True)  # arrows only work with Alive
        ticked("Alive")

    view.bind("<Button-1>", brush)
    view.bind("<B1-Motion>", brush)
    view.bind("<Button-3>", lambda e: start.__setitem__(slice(None), [(e.x, e.y)]))
    view.bind("<ButtonRelease-3>", arrow_end)
    theme.button(win, "Undo arrow", undo).pack(side="left", padx=(0, 8), pady=(8, 0))
    theme.button(win, "Save", done, primary=True).pack(side="right", pady=(8, 0))
    theme.button(win, "Clear", clear).pack(side="left", pady=(8, 0))
    show()


def save_config():
    data = {str(i): dict(s, rect=screens[i], target=colour_goal(i)) for i, s in enumerate(setups)}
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
    launch(str(time.time()))  # older wallpapers see a new token and close


layout = tk.Canvas(root, width=620, height=110, bg=theme.BG, highlightthickness=0)
layout.pack()
show = tk.Frame(root, bg=theme.BG)
show.pack(fill="x")
theme.label(show, "Show wallpaper on").pack(side="left", padx=(0, 10))


def toggle(n, var):
    setups[n]["on"] = var.get()
    save_config()
    draw_layout()
    rebuild()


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
start = setups[0]["copy_from"]
source = tk.IntVar(value=start if start < len(setups) else -1)


def matching():
    for s in setups:
        s["copy_from"] = source.get()
    save_config()
    rebuild()
    src = source.get()
    if src >= 0:
        note.config(text=f"Other monitors now copy Monitor {src + 1}. Press 'Set as wallpaper' to apply.")


trim = tk.BooleanVar()


def trimming():
    setups[current]["trim"] = 0.06 if trim.get() else 0
    save_config()
    rebuild()


tk.Checkbutton(root, text="Trim the bottom edge of this wallpaper (hides text there)", variable=trim,
               command=trimming, bg=theme.BG, fg=theme.TEXT, selectcolor=theme.FIELD, activebackground=theme.BG,
               activeforeground=theme.TEXT, font=theme.FONT).pack(anchor="w")
choice = tk.Frame(root, bg=theme.BG)
choice.pack(anchor="w", pady=4)
theme.label(choice, "Copy colours from:").pack(side="left", padx=(0, 8))
for value, text in [(-1, "Off")] + [(i, f"Monitor {i + 1} ({s[2]}×{s[3]})") for i, s in enumerate(screens)]:
    tk.Radiobutton(choice, text=text, value=value, variable=source, command=matching, bg=theme.BG, fg=theme.TEXT,
                   selectcolor=theme.FIELD, activebackground=theme.BG, activeforeground=theme.TEXT,
                   font=theme.FONT).pack(side="left", padx=(0, 8))
row = tk.Frame(root, bg=theme.BG)
row.pack(fill="x", pady=6)
theme.button(row, "Browse image / video", browse, primary=True).pack(side="left")
theme.button(row, "My library", library).pack(side="left", padx=(8, 0))
theme.button(row, "My desktop wallpaper", lambda: open_finder(root, use)).pack(side="left", padx=(8, 0))
theme.button(row, "Use on all monitors", copy_to_all).pack(side="left", padx=8)
theme.button(row, "Motion arrows...", paint_still).pack(side="left")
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
def option(parent, text, value, changed):
    var = tk.BooleanVar(value=value)
    tk.Checkbutton(parent, text=text, variable=var, command=lambda: changed(var), bg=theme.BG, fg=theme.TEXT,
                   selectcolor=theme.FIELD, activebackground=theme.BG, activeforeground=theme.TEXT,
                   font=theme.FONT).pack(side="left", padx=(0, 8))


def shortcut_changed(place, var):
    try:
        set_shortcut(place, var.get())
    except (OSError, subprocess.SubprocessError) as e:
        var.set(not var.get())
        messagebox.showerror("Wallpaper Motion", f"Could not change that shortcut:\n{e}")


def tray_changed(var):
    if var.get():
        if os.path.exists(NO_TRAY):
            os.remove(NO_TRAY)
    else:
        open(NO_TRAY, "w").close()


extras = tk.Frame(root, bg=theme.BG)
extras.pack(anchor="w", pady=(8, 0))
for place in PLACES:
    option(extras, place, exists(place), lambda var, place=place: shortcut_changed(place, var))
option(extras, "Tray icon", not os.path.exists(NO_TRAY), tray_changed)
root.mainloop()
