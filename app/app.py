import hashlib, json, os, queue, shutil, subprocess, sys, threading, time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import cv2
import pygame
from PIL import Image, ImageDraw, ImageOps, ImageTk

import theme
import options
import sync
from shortcuts import ICON, PLACES, exists, set_shortcut
from startup import NO_TRAY, launch
from alive import arrows_path, load_arrows, still_path
from finder import open_finder, per_monitor_paths
import bigger
from colours import target
from effects import ALL, MOTION, PARTICLES, EXTRA, Scene, auto_effects, decode
from media import VIDEO_EXT, is_video
from player import HERE, dpi_aware, screens_with_names
from layout import apply_positions, arrange, snap
from store import CONFIG, HOME, STATE, keep, library_items, save_looks, saved_images, same_picture
from upscale import enhance, needs_it

dpi_aware()
if os.name == "nt":  # so the taskbar shows our icon, not Python's
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WallpaperMotion")
root = theme.window("Wallpaper Motion")
if os.name == "nt":
    root.iconbitmap(default=ICON)
root.resizable(True, True)
devices, screens = map(list, zip(*screens_with_names()))
try:
    with open(CONFIG) as f:
        saved = json.load(f)
except (OSError, ValueError):
    saved = {}
if saved and not any("device" in v for v in saved.values()):  # older versions numbered screens left to right
    order = sorted(range(len(screens)), key=lambda i: screens[i])
    saved = {str(new): saved[str(old)] for old, new in enumerate(order) if str(old) in saved}
setups = [{"path": saved.get(str(i), {}).get("path", ""), "effects": saved.get(str(i), {}).get("effects", ["Auto"]),
           "on": saved.get(str(i), {}).get("on", True), "copy_from": saved.get(str(i), {}).get("copy_from", -1), "trim": saved.get(str(i), {}).get("trim", 0),
           "adjust": saved.get(str(i), {}).get("adjust", {}), "device": devices[i]}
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


MEMORY = os.path.join(HOME, "wallpaper_settings.json")  # the settings last used with each wallpaper
try:
    with open(MEMORY) as f:
        memory = json.load(f)
except (OSError, ValueError):
    memory = {}
try:
    desktop = per_monitor_paths() if os.name == "nt" else []
except OSError:
    desktop = []
thumbs = {}


THUMBS = os.path.join(HOME, "thumbs")


masters = {}  # path -> one mid-sized copy that every thumbnail size is made from
wanted, arrived = queue.Queue(), threading.Event()


def make_master(path):
    saved_as = os.path.join(THUMBS, hashlib.sha1(path.encode()).hexdigest() + ".png")
    if os.path.exists(saved_as):
        with Image.open(saved_as) as im:
            return im.convert("RGB")
    if is_video(path):
        cap = cv2.VideoCapture(path)
        cap.set(cv2.CAP_PROP_POS_FRAMES, cap.get(cv2.CAP_PROP_FRAME_COUNT) // 2)
        im = Image.fromarray(cv2.cvtColor(cap.read()[1], cv2.COLOR_BGR2RGB))
        cap.release()
    else:
        with Image.open(path) as source_image:
            source_image.draft("RGB", (544, 308))
            im = source_image.convert("RGB")
    im = ImageOps.fit(im, (272, 154))
    os.makedirs(THUMBS, exist_ok=True)
    im.save(saved_as)
    return im


def loader():
    """Opens pictures in the background so the window never waits for them."""
    while True:
        path = wanted.get()
        try:
            masters[path] = make_master(path)
        except Exception:
            masters[path] = None
        arrived.set()


def show_arrivals():
    if arrived.is_set():
        arrived.clear()
        draw_library()
        draw_layout()
    root.after(150, show_arrivals)


def thumb(path, size):
    """A small picture of a wallpaper, or None while it is still loading."""
    if (path, size) in thumbs:
        return thumbs[path, size]
    if path not in masters:
        masters[path] = False  # asked for, not ready yet
        wanted.put(path)
    if masters[path]:
        thumbs[path, size] = ImageTk.PhotoImage(ImageOps.fit(masters[path], size, Image.BILINEAR))
        return thumbs[path, size]
    return None


def draw_layout():
    """The monitors as they sit on the desk, each showing its wallpaper."""
    layout.delete("all")
    shape = proposed or screens
    left, top = min(s[0] for s in shape), min(s[1] for s in shape)
    right, bottom = max(s[0] + s[2] for s in shape), max(s[1] + s[3] for s in shape)
    k = drag["k"] = min(480 / (right - left), 150 / (bottom - top))
    ox = (560 - (right - left) * k) / 2
    for i, (x, y, w, h) in enumerate(shape):
        x0, y0 = ox + (x - left) * k + 3, (y - top) * k + 8
        size = (int(w * k) - 8, int(h * k) - 8)
        path, state = setups[i]["path"], "" if setups[i]["on"] else " (off)"
        if not os.path.isfile(path):
            rank = sorted(screens).index(screens[i])  # Windows lists these left to right
            path = desktop[rank] if rank < len(desktop) and os.path.isfile(desktop[rank]) else ""
            state += " (current desktop)" if path else " (empty)"
        tag = f"m{i}"
        layout.create_rectangle(x0, y0, x0 + size[0], y0 + size[1], fill=theme.FIELD, tags=tag,
                                outline=theme.ACCENT if i == current else theme.CARD, width=6 if i == current else 2)
        picture = thumb(path, (size[0] - 8, size[1] - 8)) if path else None
        if picture:
            layout.create_image(x0 + 4, y0 + 4, image=picture, anchor="nw", tags=tag)
        name = layout.create_text(x0 + size[0] / 2, y0 + 14, text=f"{i + 1}: {w}×{h}{state}", fill=theme.TEXT,
                                  font=("Segoe UI", 8), tags=tag)
        layout.tag_lower(layout.create_rectangle(layout.bbox(name), fill=theme.BG, width=0, tags=tag), name)
        layout.tag_bind(tag, "<ButtonPress-1>", lambda e, n=i: grab(e, n))
        layout.tag_bind(tag, "<B1-Motion>", move)
        layout.tag_bind(tag, "<ButtonRelease-1>", drop)


def recall(path):
    """The settings saved for this picture, whichever copy of the file they were saved under."""
    if path in memory:
        return memory[path]
    for other, settings in reversed(list(memory.items())):
        if os.path.isfile(other) and same_picture(path, other):
            return settings
    return None


drag, proposed = {"k": 1}, []  # proposed: monitor positions not applied yet


def grab(e, n):
    drag.update(n=n, x=e.x, y=e.y, last=(e.x, e.y))


def move(e):
    layout.move(f"m{drag['n']}", e.x - drag["last"][0], e.y - drag["last"][1])
    layout.tag_raise(f"m{drag['n']}")
    drag["last"] = e.x, e.y


def drop(e):
    n, dx, dy = drag["n"], e.x - drag["x"], e.y - drag["y"]
    if abs(dx) + abs(dy) < 6:  # a click, not a drag
        return select(n)
    shape = list(proposed or screens)
    x, y, w, h = shape[n]
    shape[n] = (*snap(shape, n, x + round(dx / drag["k"]), y + round(dy / drag["k"])), w, h)
    proposed[:] = [] if shape == screens else shape
    offer_layout()
    draw_layout()


def offer_layout():
    if proposed:
        layout_row.pack(after=layout, pady=(4, 0))
    else:
        layout_row.pack_forget()


def reset_layout():
    proposed.clear()
    offer_layout()
    draw_layout()


def move_screens(rects):
    apply_positions(devices, rects)
    root.update()
    time.sleep(1.5)  # give Windows a moment to settle
    found = dict(screens_with_names())
    screens[:] = [found.get(d, r) for d, r in zip(devices, screens)]
    reset_layout()
    save_config()
    try:
        with open(STATE) as f:
            running = f.read() != "stop"
    except OSError:
        running = False
    if running:
        launch(str(time.time()))  # restart the wallpaper in the new places


def keep_or_revert(before):
    """Puts the old layout back unless the person says to keep the new one."""
    win = tk.Toplevel(root, bg=theme.BG, padx=18, pady=14)
    win.title("Keep this layout?")
    text = theme.label(win, "")
    text.pack(pady=(0, 10))
    left = [15]

    def revert():
        win.destroy()
        try:
            move_screens(before)
        except OSError as e:
            messagebox.showerror("Wallpaper Motion", str(e))

    def tick():
        if not win.winfo_exists():
            return
        if left[0] <= 0:
            return revert()
        text.config(text=f"Keep this layout? Going back in {left[0]} seconds.")
        left[0] -= 1
        win.after(1000, tick)

    theme.button(win, "Keep", win.destroy, primary=True).pack(side="right")
    theme.button(win, "Go back", revert).pack(side="left")
    win.protocol("WM_DELETE_WINDOW", revert)
    win.attributes("-topmost", True)
    tick()


def apply_layout():
    before = list(screens)
    try:
        move_screens(list(proposed))
    except OSError as e:
        return messagebox.showerror("Wallpaper Motion", str(e))
    keep_or_revert(before)


def identify():
    """Show each monitor's number on the monitor itself for a few seconds."""
    for i, (x, y, w, h) in enumerate(screens):
        tag = tk.Toplevel(root, bg=theme.ACCENT)
        tag.overrideredirect(True)
        tag.attributes("-topmost", True)
        tag.geometry(f"260x220+{x + (w - 260) // 2}+{y + (h - 220) // 2}")
        tk.Label(tag, text=str(i + 1), bg=theme.ACCENT, fg=theme.TEXT, font=("Segoe UI", 96, "bold")).pack(expand=True)
        tag.after(3000, tag.destroy)


def auto_arrange():
    """Ask how the screens sit on the desk, then line them up to match."""
    win = tk.Toplevel(root, bg=theme.BG, padx=18, pady=14)
    win.title("Auto arrange")
    shape = proposed or screens
    tall = max(s[1] + s[3] for s in shape) - min(s[1] for s in shape)
    wide = max(s[0] + s[2] for s in shape) - min(s[0] for s in shape)
    stacked = tk.BooleanVar(value=tall > wide)
    order = sorted(range(len(shape)), key=lambda i: (shape[i][1], shape[i][0]) if stacked.get() else shape[i][:2])
    level = tk.DoubleVar(value=0.5 if stacked.get() else 1.0)
    edges = tk.Frame(win, bg=theme.BG)

    def radio(parent, text, var, value, command):
        tk.Radiobutton(parent, text=text, variable=var, value=value, command=command, bg=theme.BG, fg=theme.TEXT,
                       selectcolor=theme.FIELD, activebackground=theme.BG, activeforeground=theme.TEXT,
                       font=theme.FONT).pack(anchor="w")

    def preview_it():
        made = arrange(screens, order, stacked.get(), level.get())
        proposed[:] = [] if made == screens else made
        offer_layout()
        draw_layout()
        way = "top to bottom" if stacked.get() else "left to right"
        current_order.config(text=f"Order, {way}:  " + "  →  ".join(str(n + 1) for n in order))

    def rebuild_edges():
        for child in edges.winfo_children():
            child.destroy()
        names = ("Left edges", "Centres", "Right edges") if stacked.get() else ("Tops", "Middles", "Bottoms")
        for value, name in zip((0.0, 0.5, 1.0), names):
            radio(edges, name, level, value, preview_it)

    def turned():
        level.set(0.5 if stacked.get() else 1.0)
        rebuild_edges()
        preview_it()

    def rotate():
        order.append(order.pop(0))
        preview_it()

    theme.button(win, "Show numbers on my screens", identify).pack(anchor="w", pady=(0, 10))
    theme.label(win, "How do they sit on your desk?").pack(anchor="w")
    radio(win, "Side by side", stacked, False, turned)
    radio(win, "One above the other", stacked, True, turned)
    current_order = theme.label(win, "")
    current_order.pack(anchor="w", pady=(10, 4))
    theme.button(win, "Change order", rotate).pack(anchor="w")
    theme.label(win, "What is level in real life?").pack(anchor="w", pady=(10, 0))
    edges.pack(anchor="w")
    theme.label(win, "Suggestion: Bottoms if both stand on the desk,\nMiddles if one is raised to eye level.",
                muted=True).pack(anchor="w", pady=8)
    theme.button(win, "Done", win.destroy, primary=True).pack(side="right")
    rebuild_edges()
    preview_it()


def summary(path):
    used = (recall(path) or {}).get("effects")
    return "not set up yet" if used is None else ", ".join(used) or "no effects"


def remember_settings():
    s = setups[current]
    if s["path"]:
        settings = {"effects": list(s["effects"]), "adjust": dict(s["adjust"]), "trim": s["trim"]}
        for copy in [s["path"]] + [p for p in saved_images() if same_picture(p, s["path"])]:
            memory.pop(copy, None)  # newest goes last
            memory[copy] = dict(settings)
        with open(MEMORY, "w") as f:
            json.dump(memory, f)
        draw_library()


listed = [None, []]  # the files on disk, and what the library shows for them
SIZES = [(5, (106, 60)), (4, (134, 76)), (3, (180, 102)), (2, (272, 154))]  # (across, thumbnail)
ZOOM_FILE = os.path.join(HOME, "library_zoom.txt")
try:
    with open(ZOOM_FILE) as f:
        level = max(0, min(len(SIZES) - 1, int(f.read())))
except (OSError, ValueError):
    level = 0


def library_zoom(step):
    """Make the thumbnails bigger or smaller."""
    global level
    level = max(0, min(len(SIZES) - 1, level + step))
    with open(ZOOM_FILE, "w") as f:
        f.write(str(level))
    draw_library()
    shelf.yview_moveto(0)


def draw_library():
    if ready and "shuffle_view" in globals():
        draw_shuffle()
    if not ready:
        shelf.delete("all")
        shelf.create_text(280, 80, text="Loading your library...", fill=theme.MUTED, font=theme.FONT)
        return
    files = tuple(saved_images())
    if files != listed[0]:  # only compare pictures again when files have changed
        listed[:] = files, library_items()
        save_looks()
    words = search.get().lower()
    items = [p for p in listed[1] if words in (os.path.basename(p) + " " + summary(p)).lower()]
    chosen = setups[current]["path"]
    shelf.delete("all")
    columns, tile = SIZES[level]
    across, down = tile[0] + 5, tile[1] + 8
    shelf.config(yscrollincrement=down)
    for n, path in enumerate(items):
        x, y, tag = n % columns * across + 4, n // columns * down + 4, f"w{n}"
        used = os.path.isfile(chosen) and same_picture(path, chosen)
        picture = thumb(path, tile)
        if picture:
            shelf.create_image(x, y, image=picture, anchor="nw", tags=tag)
        shelf.create_rectangle(x - 1, y - 1, x + tile[0], y + tile[1], width=3 if used else 1,
                               outline=theme.ACCENT if used else theme.FIELD, tags=tag)
        hint = f"{os.path.basename(path)[:40]}:  {summary(path)[:60]}"
        starred = is_favourite(path)
        marks = ("star", tag) if starred else ("star", "hover", tag, f"h{n}")  # "hover" ones hide until pointed at
        state = "normal" if starred else "hidden"
        shelf.create_oval(x + 3, y + 3, x + 25, y + 25, fill=theme.BG, outline="", tags=marks, state=state)
        shelf.create_text(x + 14, y + 13, text="★" if starred else "☆", fill="#ffd54a", font=("Segoe UI", 13),
                          tags=marks, state=state)
        shelf.tag_bind(tag, "<Enter>", lambda _e, t=hint: note.config(text=t))
        shelf.tag_bind(tag, "<Button-1>", lambda _e, p=path: clicked(p))
        shelf.tag_bind(tag, "<Button-3>", lambda _e, p=path: view(p))
    shelf.config(scrollregion=(0, 0, 560, max((len(items) + columns - 1) // columns * down + 8, int(shelf["height"]))))


def is_favourite(path):
    return any(os.path.isfile(p) and same_picture(path, p) for p in options.load()["favourites"])


def favourite(path=None):
    """Star or unstar a wallpaper (the selected monitor's, if none is given)."""
    path = path or setups[current]["path"]
    if not os.path.isfile(path):
        return note.config(text="Click a wallpaper in the library first, then ★.")
    data = options.load()
    kept = [p for p in data["favourites"] if os.path.isfile(p) and not same_picture(path, p)]
    added = len(kept) == len([p for p in data["favourites"] if os.path.isfile(p)])
    data["favourites"] = kept + [path] if added else kept
    opts.update(favourites=data["favourites"])
    options.save(data)
    draw_library()
    note.config(text="Added to favourites." if added else "Removed from favourites.")


def day_night():
    win = tk.Toplevel(root, bg=theme.BG, padx=14, pady=12)
    win.title("Day and night")
    monitor = str(current)
    theme.label(win, f"Monitor {current + 1}").pack(anchor="w")
    on = tk.BooleanVar(value=opts["timed"])
    check(win, "Switch wallpapers by time", on, lambda: choose("timed", on.get())).pack(anchor="w")
    names = {}

    def refresh():
        for when, label in names.items():
            path = opts["daynight"].get(monitor, {}).get(when, "")
            label.config(text=os.path.basename(path)[:40] if path else "not set")

    def assign(when):
        path = setups[int(monitor)]["path"]
        if not os.path.isfile(path):
            return messagebox.showinfo("Wallpaper Motion", "Choose a wallpaper for this monitor first.", parent=win)
        opts["daynight"].setdefault(monitor, {})[when] = path
        on.set(True)
        opts["timed"] = True
        options.save(opts)
        refresh()

    for when in ("day", "night"):
        line = tk.Frame(win, bg=theme.BG)
        line.pack(fill="x", pady=3)
        theme.button(line, f"Use current for {when}", lambda w=when: assign(w)).pack(side="left")
        names[when] = theme.label(line, "", muted=True)
        names[when].pack(side="left", padx=8)
    hours = tk.Frame(win, bg=theme.BG)
    hours.pack(anchor="w", pady=(6, 0))
    menu(hours, "Day from", "day", {f"{h}:00": h for h in range(5, 12)})
    menu(hours, "Night from", "night", {f"{h}:00": h for h in range(16, 24)})
    theme.label(win, "Pick a wallpaper, press a button, then repeat. Press 'Set as wallpaper' when done.",
                muted=True).pack(anchor="w", pady=(8, 0))
    refresh()


def clicked(path):
    if "star" in shelf.gettags("current"):
        favourite(path)
    elif picking and opts["shuffle"]:
        add_to_shuffle(path)
    else:
        use(path)


def hover(e=None):
    """Show the star on whichever picture the mouse is over."""
    shelf.itemconfig("hover", state="hidden")
    if e:
        columns, tile = SIZES[level]
        column = int((shelf.canvasx(e.x) - 4) // (tile[0] + 5))
        row = int((shelf.canvasy(e.y) - 4) // (tile[1] + 8))
        if 0 <= column < columns and row >= 0:
            shelf.itemconfig(f"h{row * columns + column}", state="normal")


picking = False  # True while library clicks add to the shuffle list


def shuffle_list():
    return [p for p in opts["lists"].get(str(shuffle_monitor.get()), []) if os.path.isfile(p)]


def set_shuffle_list(paths):
    opts["lists"][str(shuffle_monitor.get())] = paths
    options.save(opts)
    draw_shuffle()


def add_to_shuffle(path):
    if any(same_picture(path, p) for p in shuffle_list()):
        return note.config(text="That one is already in this monitor's shuffle list.")
    set_shuffle_list(shuffle_list() + [path])
    note.config(text=f"Added to monitor {shuffle_monitor.get() + 1}'s shuffle list.")


def pick():
    global picking
    picking = not picking
    pick_button.config(text="Done" if picking else "+ Add from library")
    note.config(text="Click pictures in the library to add them, then press Done." if picking else "")


def shuffling():
    global picking
    choose("shuffle", mix.get())
    picking = False
    pick_button.config(text="+ Add from library")
    if mix.get() and not opts["slides"]:  # shuffle needs a timer
        every.set("5 min")
        choose("slides", 5)
    show_shuffle()


def show_shuffle():
    for child in timing.winfo_children():  # the timer means nothing without Shuffle
        if isinstance(child, tk.OptionMenu) and str(child.cget("textvariable")) == str(every):
            child.config(state="normal" if opts["shuffle"] else "disabled")
    if opts["shuffle"]:
        shuffle_panel.pack(after=pauses, anchor="w", fill="x", pady=(6, 0))
        draw_shuffle()
    else:
        shuffle_panel.pack_forget()


def side_of(i):
    """Where monitor i sits, in words, so the number can't be mistaken."""
    x, y, w, h = screens[i]
    if len(screens) != 2:
        return f"{w}×{h}"
    ox, oy = screens[1 - i][:2]
    if abs(x - ox) >= abs(y - oy):
        return f"{'Left' if x < ox else 'Right'} screen ({w}×{h})"
    return f"{'Top' if y < oy else 'Bottom'} screen ({w}×{h})"


def draw_shuffle():
    if not ready or not opts["shuffle"]:
        return
    shuffle_view.delete("all")
    for i, radio in enumerate(shuffle_radios):
        radio.config(text=f"{i + 1}: {side_of(i)}")
        radio.pack_forget()
    for i in sorted(range(len(screens)), key=lambda i: screens[i]):  # same order as the boxes at the top
        shuffle_radios[i].pack(side="left", padx=(0, 8))
    paths = shuffle_list()
    for n, path in enumerate(paths):
        x, y, tag = n % 5 * 80 + 2, n // 5 * 49 + 2, f"s{n}"
        picture = thumb(path, (74, 42))
        if picture:
            shuffle_view.create_image(x, y, image=picture, anchor="nw", tags=tag)
        shuffle_view.create_rectangle(x, y, x + 74, y + 42, outline=theme.FIELD, tags=tag)
        shuffle_view.create_text(x + 66, y + 8, text="✕", fill=theme.TEXT, tags=tag)
        shuffle_view.tag_bind(tag, "<Button-1>",
                              lambda _e, p=path: set_shuffle_list([q for q in shuffle_list() if q != p]))
    if not paths:
        shuffle_view.create_text(4, 20, anchor="w", fill=theme.MUTED, font=theme.FONT,
                                 text="Empty: this monitor stays as it is.")
    shuffle_view.config(scrollregion=(0, 0, 400, max(100, (len(paths) + 4) // 5 * 49 + 4)))


def expand():
    """Hide the preview to see many more wallpapers at once."""
    big = bool(stage.winfo_manager())
    if big:
        stage.pack_forget()
    else:
        stage.pack(fill="x", before=note)
    shelf.config(height=476 if big else 206)
    wider.config(text="Show preview" if big else "Expand")
    draw_library()


def scroll(e):
    shelf.yview_scroll(-1 if (e.delta > 0 or e.num == 4) else 1, "units")


def view(path):
    """A big look at a wallpaper: scroll to zoom, drag to move around."""
    try:
        if is_video(path):
            cap = cv2.VideoCapture(path)
            cap.set(cv2.CAP_PROP_POS_FRAMES, cap.get(cv2.CAP_PROP_FRAME_COUNT) // 2)
            pic = Image.fromarray(cv2.cvtColor(cap.read()[1], cv2.COLOR_BGR2RGB))
            cap.release()
        else:
            with Image.open(path) as im:
                pic = ImageOps.exif_transpose(im).convert("RGB")
    except Exception as e:
        return messagebox.showerror("Wallpaper Motion", f"Could not open that file:\n{e}")
    win = tk.Toplevel(root, bg=theme.BG, padx=10, pady=10)
    win.title(f"{os.path.basename(path)}  ({pic.width}×{pic.height})")
    bar = tk.Frame(win, bg=theme.BG)
    bar.pack(side="bottom", fill="x", pady=(8, 0))
    w = min(int(win.winfo_screenwidth() * 0.8), 1600)
    h = min(int(win.winfo_screenheight() * 0.7), round(w * pic.height / pic.width))
    canvas = tk.Canvas(win, width=w, height=h, bg="black", highlightthickness=0, cursor="fleur")
    canvas.pack(fill="both", expand=True)
    info = theme.label(bar, "", muted=True)
    at = {"zoom": 0, "x": pic.width / 2, "y": pic.height / 2, "from": (0, 0)}  # zoom 0 = not set yet

    def size():
        return max(canvas.winfo_width(), 2), max(canvas.winfo_height(), 2)

    def fitted():
        cw, ch = size()
        return min(cw / pic.width, ch / pic.height)

    def show(_e=None):
        cw, ch = size()
        z = at["zoom"] = max(fitted(), min(at["zoom"], 8))
        for key, seen, whole in (("x", cw / z, pic.width), ("y", ch / z, pic.height)):
            at[key] = whole / 2 if seen >= whole else max(seen / 2, min(whole - seen / 2, at[key]))
        left, top = at["x"] - cw / z / 2, at["y"] - ch / z / 2
        x0, y0, x1, y1 = max(0, left), max(0, top), min(pic.width, left + cw / z), min(pic.height, top + ch / z)
        out = (max(1, round((x1 - x0) * z)), max(1, round((y1 - y0) * z)))
        part = pic.resize(out, Image.LANCZOS if z < 1 else Image.BICUBIC, box=(x0, y0, x1, y1))
        win.photo = ImageTk.PhotoImage(part)
        canvas.delete("all")
        canvas.create_image(cw / 2, ch / 2, image=win.photo)
        info.config(text=f"{z * 100:.0f}%   Scroll to zoom, drag to move")

    def zoom(factor, x=None, y=None):
        cw, ch = size()
        dx, dy = (0, 0) if x is None else (x - cw / 2, y - ch / 2)
        old = at["zoom"]
        new = max(fitted(), min(old * factor, 8))
        at["x"] += dx / old - dx / new  # keep the spot under the mouse where it is
        at["y"] += dy / old - dy / new
        at["zoom"] = new
        show()

    def drag(e):
        x, y = at["from"]
        at["x"] -= (e.x - x) / at["zoom"]
        at["y"] -= (e.y - y) / at["zoom"]
        at["from"] = e.x, e.y
        show()

    def fit_all():
        at["zoom"] = fitted()
        show()

    canvas.bind("<Configure>", show)
    canvas.bind("<ButtonPress-1>", lambda e: at.update({"from": (e.x, e.y)}))
    canvas.bind("<B1-Motion>", drag)
    for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        canvas.bind(event, lambda e: zoom(1.25 if (e.delta > 0 or e.num == 4) else 0.8, e.x, e.y))
    win.bind("<Escape>", lambda _e: win.destroy())
    theme.button(bar, "−", lambda: zoom(0.8)).pack(side="left")
    theme.button(bar, "+", lambda: zoom(1.25)).pack(side="left", padx=6)
    theme.button(bar, "Fit", fit_all).pack(side="left")
    info.pack(side="left", padx=10)
    theme.button(bar, "Use on selected monitor", lambda: (win.destroy(), use(path)), primary=True).pack(side="right")
    theme.button(bar, "Save a copy", lambda: download(path)).pack(side="right", padx=6)
    win.focus_set()


def download(p):
    ext = os.path.splitext(p)[1]
    out = filedialog.asksaveasfilename(initialfile=os.path.basename(p), defaultextension=ext,
                                       filetypes=[("Video" if is_video(p) else "Image", "*" + ext)])
    if out:
        try:
            shutil.copyfile(p, out)
        except OSError as e:
            messagebox.showerror("Wallpaper Motion", f"Could not save it:\n{e}")


def select(n):
    global current
    current = n
    shown.set(setups[n]["on"])
    for name, var in ticks.items():
        var.set(name in setups[n]["effects"])
    for key, slider in sliders.items():
        slider.set(setups[n]["adjust"].get(key, 100))
    draw_library()
    draw_layout()
    root.update_idletasks()  # show the highlight before loading the preview
    rebuild()


scenes = {}  # recently shown previews, so switching back is instant


def preview_args(n):
    """What the preview of monitor n is made from, and the key it is remembered by."""
    path = setups[n]["path"]
    w, h = screens[n][2:]
    k = min(max(stage.winfo_width(), 320) / w, max(stage.winfo_height(), 180) / h)
    painted = tuple(os.path.getmtime(p) for p in (still_path(path), arrows_path(path)) if os.path.exists(p))
    args = (path, list(setups[n]["effects"]), (max(2, int(w * k)), max(2, int(h * k))),
            colour_goal(n), setups[n]["trim"], dict(setups[n]["adjust"]))
    return args, repr((args, painted))


def keep_scene(key, made):
    scenes[key] = made
    while len(scenes) > 6:
        scenes.pop(next(iter(scenes)), None)


def warm():
    """Get the other monitors' previews ready before they are clicked."""
    jobs = [preview_args(n) for n in range(len(setups))
            if n != current and os.path.isfile(setups[n]["path"])]

    def work():
        for args, key in jobs:
            try:
                if key not in scenes:
                    keep_scene(key, Scene(*args))
                auto_effects(args[0])  # remembered, so the click doesn't wait for it
            except Exception:
                pass  # the preview reports the problem when it is opened

    threading.Thread(target=work, daemon=True).start()


def rebuild(*_):
    """Make (or bring back) the preview scene for the selected monitor."""
    global scene, pending
    pending = None
    trim.set(bool(setups[current]["trim"]))
    path = setups[current]["path"]
    scene = None
    if not ready:
        preview.config(image="", text="Loading...")
        return
    if not os.path.isfile(path):
        preview.config(image="", text="Browse for an image or video for this monitor")
        note.config(text="")
        return
    try:
        args, key = preview_args(current)
        scene = scenes.pop(key, None) or Scene(*args)
        keep_scene(key, scene)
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
    remember_settings()
    rebuild()


def share(effects):
    """Settings belong to the wallpaper, so every monitor showing it gets them."""
    for s in setups:
        if s is setups[current] or (s["path"] and s["path"] == setups[current]["path"]):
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
    old = recall(setups[current]["path"])  # bring back this wallpaper's own settings
    if old:
        setups[current].update(effects=list(old["effects"]), adjust=dict(old["adjust"]), trim=old["trim"])
    else:  # a new wallpaper starts fresh instead of taking the last one's settings
        setups[current].update(effects=["Auto"], adjust={}, trim=0)
    save_config()
    select(current)
    remember_settings()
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
                if result["path"] in memory:  # the enhanced copy already has its own settings
                    s.update(memory[result["path"]])
        save_config()
        draw_layout()
        remember_settings()
        rebuild()
        note.config(text="Picture enhanced. Press 'Set as wallpaper' to show it.")

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    check()


def find_bigger():
    path = setups[current]["path"]
    if not os.path.isfile(path) or is_video(path):
        return note.config(text="Choose a picture first.")

    def done(old, new):
        for s in setups:
            if s["path"] in old:
                s["path"] = new
        for p in old:
            if p in memory:
                memory[new] = memory[p]
        scenes.clear()
        save_config()
        select(current)
        remember_settings()
        draw_library()
        note.config(text="Bigger picture added. Press 'Set as wallpaper' to show it.")

    bigger.find(root, path, screens[current][2:], done, lambda text: note.config(text=text))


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


def add_to_library():
    for p in filedialog.askopenfilenames(filetypes=[
            ("Images and videos", "*.png *.gif *.jpg *.jpeg *.bmp *.webp " + " ".join("*" + e for e in VIDEO_EXT))]):
        try:
            keep(p)
        except OSError as e:
            messagebox.showerror("Wallpaper Motion", f"Could not add that file:\n{e}")
    draw_library()


def remove_from_library():
    path = setups[current]["path"]
    if not os.path.isfile(path):
        return note.config(text="Click a wallpaper in the library first, then Remove.")
    if not messagebox.askyesno("Wallpaper Motion", f"Remove {os.path.basename(path)} from your library?\n"
                               "Your original file is not touched."):
        return
    copies = [p for p in saved_images() if same_picture(p, path)]
    for s in setups:
        if s["path"] in copies:
            s["path"] = ""
    save_config()
    select(current)
    scenes.clear()  # lets go of the file before deleting it
    try:
        for p in copies:
            os.remove(p)
            memory.pop(p, None)
    except OSError as e:
        messagebox.showerror("Wallpaper Motion", f"Press 'Stop wallpaper', then try again.\n\n{e}")
    draw_library()


def copy_to_all():
    for s in setups:
        s.update(path=setups[current]["path"], effects=list(setups[current]["effects"]),
                 adjust=dict(setups[current]["adjust"]), trim=setups[current]["trim"])
    save_config()
    draw_layout()


def remove():
    setups[current]["path"] = ""
    save_config()
    select(current)
    note.config(text="Removed. Press 'Set as wallpaper' to update your desktop.")


def set_token(token):
    with open(STATE, "w") as f:
        f.write(token)


def apply():
    data = {str(i): dict(s, rect=screens[i]) for i, s in enumerate(setups) if s["on"] and os.path.isfile(s["path"])}
    if not data:
        set_token("stop")
        return note.config(text="No wallpaper is chosen for a ticked monitor, so your normal desktop is shown.")
    save_config()
    token = str(time.time())
    set_button.config(text="Applying...", state="disabled")
    progress.pack(side="left", expand=True, padx=8)
    progress.start(12)
    try:
        launch(token)  # running wallpapers swap, others close
    except Exception as e:  # never leave the button stuck on "Applying..."
        progress.stop()
        progress.pack_forget()
        set_button.config(text="Set as wallpaper", state="normal")
        return messagebox.showerror("Wallpaper Motion", f"Could not start the wallpaper:\n{e}")
    finished(token, time.time())


def finished(token, began):
    """Watch for the wallpapers to report that they are on screen."""
    done = os.path.exists(os.path.join(sync.FOLDER, f"{token}-go"))
    if not done and time.time() - began < 25:
        return root.after(50, finished, token, began)
    progress.stop()
    progress.pack_forget()
    set_button.config(text="✓ Done" if done else "Set as wallpaper", state="normal")
    note.config(text="Wallpaper set." if done else "Could not confirm it started. Check your desktop, then try again.")
    root.after(2000, lambda: set_button.config(text="Set as wallpaper") if set_button["text"] == "✓ Done" else None)


def check(parent, text, var, command):
    return tk.Checkbutton(parent, text=text, variable=var, command=command, bg=theme.BG, fg=theme.TEXT,
                          selectcolor=theme.FIELD, activebackground=theme.BG, activeforeground=theme.TEXT,
                          font=theme.FONT)


main = tk.Frame(root, bg=theme.BG)
main.pack(side="left", fill="both", expand=True)
side = tk.Frame(root, bg=theme.BG)  # settings for the selected monitor
side.pack(side="right", fill="y", padx=(16, 0))

layout = tk.Canvas(main, width=560, height=168, bg=theme.BG, highlightthickness=0, cursor="hand2")
layout.pack()
layout_row = tk.Frame(main, bg=theme.BG)  # only shown after a monitor has been dragged
theme.button(layout_row, "Apply layout to Windows", apply_layout, primary=True).pack(side="left")
theme.button(layout_row, "Reset", reset_layout).pack(side="left", padx=6)
row = tk.Frame(main, bg=theme.BG)
row.pack(pady=6)
theme.button(row, "Change wallpaper", browse, primary=True).pack(side="left")
theme.button(row, "Clear monitor", remove).pack(side="left", padx=(6, 0))
theme.button(row, "Desktop wallpaper", lambda: open_finder(root, use)).pack(side="left", padx=6)
theme.button(row, "Use on all", copy_to_all).pack(side="left")
theme.button(row, "Find bigger copy", find_bigger).pack(side="left", padx=(6, 0))
stage = tk.Frame(main, bg=theme.CARD, width=560, height=250)
stage.pack(fill="x")
stage.pack_propagate(False)
preview = tk.Label(stage, bg=theme.CARD, fg=theme.MUTED, bd=0, font=theme.FONT)
preview.pack(expand=True)
note = theme.label(main, "", muted=True)
note.pack(fill="x")
head = tk.Frame(main, bg=theme.BG)
head.pack(fill="x", pady=(4, 2))
theme.label(head, "Library").pack(side="left", padx=(0, 6))
search = tk.StringVar()
box = theme.entry(head, search)
box.config(width=12)
box.pack(side="left")
hint = tk.Label(box, text="Search...", bg=theme.FIELD, fg=theme.MUTED, font=theme.FONT, cursor="xterm", bd=0)


def show_hint(typing=False):
    if search.get() or typing:
        hint.place_forget()
    else:
        hint.place(x=4, rely=0.5, anchor="w")


hint.bind("<Button-1>", lambda _e: box.focus_set())
box.bind("<FocusIn>", lambda _e: show_hint(True))
box.bind("<FocusOut>", lambda _e: show_hint())
search.trace_add("write", lambda *_: show_hint(root.focus_get() is box))
show_hint()
search.trace_add("write", lambda *_: (draw_library(), shelf.yview_moveto(0)))
wider = theme.button(head, "Expand", expand)
wider.pack(side="right", padx=(6, 0))
theme.button(head, "+", lambda: library_zoom(1)).pack(side="right", padx=(4, 0))
theme.button(head, "−", lambda: library_zoom(-1)).pack(side="right", padx=(6, 0))
theme.button(head, "Remove", remove_from_library).pack(side="right")
theme.button(head, "★", favourite).pack(side="right", padx=(0, 6))
theme.button(head, "+ Add", add_to_library, primary=True).pack(side="right", padx=6)
area = tk.Frame(main, bg=theme.BG)
area.pack(fill="x")
shelf = tk.Canvas(area, width=560, height=206, bg=theme.BG, highlightthickness=0, yscrollincrement=68)
shelf.pack(side="left")
style = ttk.Style(root)
style.theme_use("clam")  # the standard Windows scrollbar can't be recoloured
style.configure("Dark.Vertical.TScrollbar", background=theme.FIELD, troughcolor=theme.CARD,
                bordercolor=theme.CARD, lightcolor=theme.FIELD, darkcolor=theme.FIELD, arrowcolor=theme.TEXT)
style.map("Dark.Vertical.TScrollbar", background=[("active", theme.ACCENT)])
bar = ttk.Scrollbar(area, orient="vertical", command=shelf.yview, style="Dark.Vertical.TScrollbar")
bar.pack(side="right", fill="y")
shelf.config(yscrollcommand=bar.set)
for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
    shelf.bind(event, scroll)
shelf.bind("<Motion>", hover)
shelf.bind("<Leave>", lambda _e: hover())

grid = tk.Frame(side, bg=theme.BG)
grid.pack(fill="x")
r = 0
for title, names in (("", ["Auto"]), ("Motion", MOTION), ("Weather", list(PARTICLES)), ("Extras", EXTRA)):
    if title:
        theme.label(grid, title, muted=True).grid(row=r, column=0, columnspan=3, sticky="w")
        r += 1
    for i, name in enumerate(names):
        check(grid, name, ticks[name], lambda n=name: ticked(n)).grid(row=r + i // 3, column=i % 3, sticky="w")
    r += (len(names) + 2) // 3
tools = tk.Frame(side, bg=theme.BG)
tools.pack(anchor="w", pady=4)
theme.button(tools, "Day / night...", day_night).pack(side="right", padx=(6, 0))
theme.button(tools, "Motion arrows...", paint_still).pack(side="left")
theme.button(tools, "Auto arrange monitors...", auto_arrange).pack(side="left", padx=(6, 0))


def slid(_e=None):
    setups[current]["adjust"] = {key: slider.get() for key, slider in sliders.items()}
    save_config()
    remember_settings()
    rebuild()


sliders = {}
for key in ("brightness", "contrast", "saturation", "speed"):
    line = tk.Frame(side, bg=theme.BG)
    line.pack(fill="x")
    theme.label(line, key.title()).pack(side="left")
    sliders[key] = tk.Scale(line, from_=0 if key == "saturation" else 50, to=200 if key in ("saturation", "speed") else 150,
                            orient="horizontal", length=210, bg=theme.BG, fg=theme.TEXT, troughcolor=theme.FIELD,
                            highlightthickness=0, bd=0, font=("Segoe UI", 8))
    sliders[key].pack(side="right")
    sliders[key].bind("<ButtonRelease-1>", slid)

trim = tk.BooleanVar()


def trimming():
    setups[current]["trim"] = 0.06 if trim.get() else 0
    save_config()
    remember_settings()
    rebuild()


def toggle():
    setups[current]["on"] = shown.get()
    save_config()
    draw_layout()
    rebuild()


shown = tk.BooleanVar()
check(side, "Show wallpaper on this monitor", shown, toggle).pack(anchor="w")
check(side, "Trim bottom edge (hides text)", trim, trimming).pack(anchor="w")
start = setups[0]["copy_from"]
source = tk.IntVar(value=start if start < len(setups) else -1)


def matching():
    for s in setups:
        s["copy_from"] = source.get()
    save_config()
    rebuild()


choice = tk.Frame(side, bg=theme.BG)
choice.pack(anchor="w")
theme.label(choice, "Copy colours from:").pack(side="left")
for value, text in [(-1, "Off")] + [(i, str(i + 1)) for i in sorted(range(len(screens)), key=lambda i: screens[i])]:
    tk.Radiobutton(choice, text=text, value=value, variable=source, command=matching, bg=theme.BG, fg=theme.TEXT,
                   selectcolor=theme.FIELD, activebackground=theme.BG, activeforeground=theme.TEXT,
                   font=theme.FONT).pack(side="left")
opts = options.load()


def choose(key, value):
    opts[key] = value
    options.save(opts)


def menu(parent, text, key, choices):
    theme.label(parent, text).pack(side="left")
    var = tk.StringVar(value=next((k for k, v in choices.items() if v == opts[key]), list(choices)[0]))
    box = tk.OptionMenu(parent, var, *choices, command=lambda name: choose(key, choices[str(name)]))
    box.config(bg=theme.FIELD, fg=theme.TEXT, activebackground=theme.FIELD, activeforeground=theme.TEXT,
               relief="flat", highlightthickness=0, font=theme.FONT)
    box.pack(side="left", padx=(4, 10))
    return var


timing = tk.Frame(side, bg=theme.BG)
timing.pack(anchor="w", pady=(4, 0))
menu(timing, "FPS", "fps", {"30": 30, "24": 24, "15": 15})
every = menu(timing, "Slideshow", "slides", {"Off": 0, "20 sec": 1 / 3, "1 min": 1, "5 min": 5, "15 min": 15, "1 hour": 60})
mix = tk.BooleanVar(value=opts["shuffle"])
check(timing, "Shuffle", mix, shuffling).pack(side="left")
pauses = tk.Frame(side, bg=theme.BG)
pauses.pack(anchor="w")
for key, text in (("pause_full", "Pause when covered"), ("pause_battery", "Pause on battery")):
    var = tk.BooleanVar(value=opts[key])
    check(pauses, text, var, lambda k=key, v=var: choose(k, v.get())).pack(side="left")
bottom = tk.Frame(side, bg=theme.BG)
bottom.pack(side="bottom", fill="x", pady=(8, 0))
set_button = theme.button(bottom, "Set as wallpaper", apply, primary=True)
set_button.pack(side="right")
progress = ttk.Progressbar(bottom, mode="indeterminate", length=150)
theme.button(bottom, "Stop wallpaper", lambda: set_token("stop")).pack(side="left")
stage.bind("<Configure>", later)


ready = False  # becomes True once the library and first preview have loaded


def start_loading():
    """The window is already showing; do the slow reading behind it."""
    select(0)
    done = threading.Event()
    path = setups[current]["path"]
    first = preview_args(current) if os.path.isfile(path) else None

    def work():
        try:
            listed[:] = tuple(saved_images()), library_items()
            save_looks()
            for s in setups:  # keep copies of any image already set, with that image's own settings
                if os.path.isfile(s["path"]):
                    s["path"] = keep(s["path"])
                    found = recall(s["path"])
                    if found:
                        s.update(found)
                    else:
                        memory[s["path"]] = {"effects": s["effects"], "adjust": s["adjust"], "trim": s["trim"]}
                    if not is_video(s["path"]):
                        decode(s["path"])
                        auto_effects(s["path"])
            if first:  # build the first preview here too
                keep_scene(first[1], Scene(*first[0]))
        except Exception:
            pass  # the preview reports a file that can't be opened
        finally:
            done.set()

    def check():
        global ready
        if not done.is_set():
            return root.after(50, check)
        ready = True
        select(current)
        for s, screen in zip(setups, screens):  # also enhance small pictures chosen in an older version
            if os.path.isfile(s["path"]):
                improve(s["path"], screen[2:])
        root.after(300, warm)

    threading.Thread(target=work, daemon=True).start()
    check()


threading.Thread(target=loader, daemon=True).start()
show_arrivals()
root.update()  # show the window before anything slow
root.after(10, start_loading)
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


shuffle_panel = tk.Frame(side, bg=theme.BG)
top = tk.Frame(shuffle_panel, bg=theme.BG)
top.pack(fill="x")
theme.label(top, "Shuffle on monitor:").pack(side="left")
shuffle_monitor = tk.IntVar(value=opts["shuffle_on"] if opts["shuffle_on"] < len(screens) else 0)
where = tk.Frame(shuffle_panel, bg=theme.BG)
where.pack(fill="x")
shuffle_radios = []
for i in range(len(screens)):
    shuffle_radios.append(tk.Radiobutton(where, value=i, variable=shuffle_monitor, command=lambda: (choose("shuffle_on", shuffle_monitor.get()), draw_shuffle()),
                   bg=theme.BG, fg=theme.TEXT, selectcolor=theme.FIELD, activebackground=theme.BG,
                   activeforeground=theme.TEXT, font=theme.FONT))
    shuffle_radios[-1].pack(side="left", padx=(0, 8))
pick_button = theme.button(top, "+ Add from library", pick, primary=True)
pick_button.pack(side="right")
shuffle_view = tk.Canvas(shuffle_panel, width=400, height=100, bg=theme.CARD, highlightthickness=0,
                         yscrollincrement=49)
shuffle_view.pack(anchor="w", pady=(4, 0))
for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
    shuffle_view.bind(event, lambda e: shuffle_view.yview_scroll(-1 if (e.delta > 0 or e.num == 4) else 1, "units"))
show_shuffle()
extras = tk.Frame(side, bg=theme.BG)
extras.pack(anchor="w", pady=(8, 0))
for place in PLACES:
    option(extras, place, exists(place), lambda var, place=place: shortcut_changed(place, var))
option(extras, "Tray icon", not os.path.exists(NO_TRAY), tray_changed)
root.mainloop()
