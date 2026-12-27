import tkinter as tk
from tkinter import ttk

BG, CARD, FIELD, TEXT, MUTED, ACCENT = "#1e1f22", "#2b2d31", "#383a40", "#f2f3f5", "#a6a9b0", "#4c7dff"
FONT = ("Segoe UI", 10)


def window(title):
    try:  # sharp text on scaled screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    root.title(title)
    root.configure(bg=BG, padx=18, pady=14)
    root.resizable(False, False)
    return root


def label(parent, text, muted=False, bg=BG):
    return tk.Label(parent, text=text, bg=bg, fg=MUTED if muted else TEXT, font=FONT, anchor="w")


def entry(parent, var):
    return tk.Entry(parent, textvariable=var, width=48, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                    relief="flat", font=FONT, highlightthickness=1,
                    highlightbackground=FIELD, highlightcolor=ACCENT)


def button(parent, text, cmd, primary=False):
    colour = ACCENT if primary else FIELD
    return tk.Button(parent, text=text, command=cmd, bg=colour, fg=TEXT, activebackground=colour,
                     activeforeground=TEXT, relief="flat", font=FONT, padx=14, pady=4, cursor="hand2")
