"""A progress bar that runs a list of (label, function) steps without freezing the window."""
import threading
from tkinter import ttk

import theme


def run(root, steps, done, failed):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("W.Horizontal.TProgressbar", background=theme.ACCENT, troughcolor=theme.FIELD)
    label = theme.label(root, "Starting...", muted=True)
    label.pack(anchor="w", pady=(8, 2))
    bar = ttk.Progressbar(root, length=420, maximum=len(steps), style="W.Horizontal.TProgressbar")
    bar.pack(fill="x", pady=(0, 8))
    state = {"at": 0, "error": None, "finished": False}

    def work():
        try:
            for n, (_, step) in enumerate(steps):
                state["at"] = n
                step()
        except Exception as e:
            state["error"] = e
        state["finished"] = True

    def watch():
        n = state["at"]
        if state["finished"]:
            label.destroy()
            bar.destroy()
            return failed(state["error"]) if state["error"] else done()
        label.config(text=f"{steps[n][0]} (step {n + 1} of {len(steps)})")
        # creep within the current step, so a long download still looks alive
        bar["value"] = max(n, min(n + 0.9, bar["value"] + (n + 0.9 - bar["value"]) * 0.01))
        root.after(100, watch)

    threading.Thread(target=work, daemon=True).start()
    watch()
