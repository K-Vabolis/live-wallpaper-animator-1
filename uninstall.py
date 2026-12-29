"""Removes the shortcuts and the installed copy. Settings and saved wallpapers are kept unless ticked."""
import os, shutil, tempfile, time
import tkinter as tk
from tkinter import messagebox

import progress
import theme
from install import DEST
from shortcuts import remove_all
from store import HOME, STATE

TITLE = "Uninstall Wallpaper Motion"


def main():
    os.chdir(tempfile.gettempdir())  # Windows can't delete a folder we are standing in
    root = theme.window(TITLE)
    theme.label(root, "Remove Wallpaper Motion and its shortcuts?\nClose the app first if it is open.").pack(anchor="w")
    wipe = tk.BooleanVar(value=False)
    tk.Checkbutton(root, text="Also delete my settings and saved wallpapers", variable=wipe, bg=theme.BG,
                   fg=theme.TEXT, selectcolor=theme.FIELD, activebackground=theme.BG, activeforeground=theme.TEXT,
                   font=theme.FONT).pack(anchor="w", pady=8)

    def uninstall():
        also_wipe = wipe.get()
        for button in buttons:
            button.pack_forget()

        def stop():
            with open(STATE, "w") as f:
                f.write("stop")  # closes the wallpaper and tray icon
            time.sleep(3)

        def shortcuts():
            left = remove_all()
            if left:
                raise OSError("These shortcuts could not be deleted:\n" + "\n".join(left))

        def files():
            if os.path.isdir(DEST):
                shutil.rmtree(DEST)

        def settings():
            if also_wipe:
                shutil.rmtree(HOME)

        def done():
            messagebox.showinfo(TITLE, "Wallpaper Motion has been removed.")
            root.destroy()

        def failed(error):
            messagebox.showerror(TITLE, f"Could not remove everything. Close the app and try again.\n\n{error}")
            root.destroy()

        progress.run(root, [("Stopping the wallpaper", stop), ("Removing shortcuts", shortcuts),
                            ("Deleting the app", files), ("Finishing", settings)], done, failed)

    buttons = [theme.button(root, "Uninstall", uninstall, primary=True), theme.button(root, "Cancel", root.destroy)]
    buttons[0].pack(side="right")
    buttons[1].pack(side="left")
    root.mainloop()


if __name__ == "__main__":
    main()
