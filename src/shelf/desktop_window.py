"""The Windows app's one window: an address, and sometimes a password, to read or copy. It runs
in a process of its own (Shelf.exe --phone-window), so nothing it does can hold up the menu of
Shelf's icon, nor the other way round."""

from __future__ import annotations

import contextlib
import tkinter as tk
from tkinter import ttk


class InfoWindow:
    def __init__(self, title: str, intro: str, rows: list[tuple[str, str]], note: str):
        """`rows` are (name, value), each with a button that copies the value."""
        with contextlib.suppress(Exception):  # sharp text on a scaled screen
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        self.root = root = tk.Tk()
        root.title(title)
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=20)
        frame.grid()
        width = root.winfo_fpixels("1i") * 4
        ttk.Label(frame, text=intro, wraplength=width).grid(
            columnspan=3, sticky="w", pady=(0, 12))
        self.copy_buttons: dict[str, ttk.Button] = {}
        for i, (name, value) in enumerate(rows, 1):
            ttk.Label(frame, text=name).grid(row=i, column=0, sticky="w", padx=(0, 10), pady=4)
            # Read-only rather than a label, so part of it can be selected too.
            entry = ttk.Entry(frame, width=max(30, len(value) + 2), font="TkFixedFont")
            entry.insert(0, value)
            entry.state(["readonly"])
            entry.grid(row=i, column=1, sticky="ew", pady=4)
            button = ttk.Button(frame, text="Copy")
            button.configure(command=lambda b=button, v=value: self.copy(b, v))
            button.grid(row=i, column=2, padx=(8, 0), pady=4)
            self.copy_buttons[name] = button
        ttk.Label(frame, text=note, wraplength=width).grid(
            columnspan=3, sticky="w", pady=(12, 16))
        self.close_button = ttk.Button(frame, text="Close", command=self.close)
        self.close_button.grid(columnspan=3, sticky="e")
        self.close_button.focus_set()
        root.bind("<Escape>", self.close)
        root.bind_class("TButton", "<Return>", lambda e: e.widget.invoke())
        # In the middle, and in front of the browser when it opens, but not kept there.
        root.eval("tk::PlaceWindow . center")
        root.attributes("-topmost", True)
        root.after(500, lambda: root.attributes("-topmost", False))
        root.focus_force()

    def copy(self, button: ttk.Button, value: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.root.update()  # hand it to Windows now, so it outlives the window
        for other in self.copy_buttons.values():
            other.configure(text="Copy")
        button.configure(text="Copied")

    def close(self, *_) -> None:
        self.root.destroy()

    def show(self) -> None:
        self.root.mainloop()
