"""The window: tick trucks, Add rims, or Remove."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import wheel_options as wo

LINK = "https://mod.io/u/doc-windsor"


def title(truck: str) -> str:
    return " ".join(w.upper() if any(c.isdigit() for c in w) or w == "PT" else w.capitalize() for w in truck.split("_"))


class Window(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Wheel Options {wo.VERSION}")
        self.geometry("640x640")
        self.minsize(560, 420)
        ttk.Label(self, text="More rims for the stock trucks", font=("Segoe UI", 13, "bold")).pack(
            anchor="w", padx=14, pady=(12, 0))
        ttk.Label(self, wraplength=600, text="They appear in the garage under Rims, with the stock tires. A rim is offered "
                  "only where its size, lug nuts and hub suit the truck. Trucks that share wheels get them together.").pack(
            anchor="w", padx=14, pady=(2, 8))
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", padx=14, pady=10)
        ttk.Button(bar, text="Add rims", command=self.add).pack(side="left")
        ttk.Button(bar, text="Remove all", command=self.remove).pack(side="left", padx=8)
        ttk.Button(bar, text="Game folder...", command=self.browse).pack(side="left")
        ttk.Button(bar, text="More of my work", command=lambda: webbrowser.open(LINK)).pack(side="right")
        self.note = ttk.Label(self, text="", wraplength=600)
        self.note.pack(side="bottom", anchor="w", padx=14)
        self.tree = ttk.Treeview(self, columns=("stock", "added", "can"), selectmode="none")
        for c, t, w in (("#0", "Truck", 280), ("stock", "Stock rims", 90), ("added", "Added", 80), ("can", "Can add", 80)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w" if c == "#0" else "center")
        self.tree.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        self.tree.bind("<ButtonRelease-1>", self.tick)
        self.on: dict[str, bool] = {}
        self.paks = None
        try:
            self.paks = wo.find_game()
        except wo.Stop as e:
            self.note["text"] = str(e)
        self.load()

    def load(self):
        self.tree.delete(*self.tree.get_children())
        if not self.paks:
            return
        try:
            st = wo.status(self.paks)
        except Exception as e:                      # a game file this tool can't read
            self.note["text"] = f"The game's files couldn't be read: {e}"
            return
        some = any(a for _, a, _ in st.values())
        self.on = {t: self.on.get(t, bool(a) or not some) for t, (_, a, _) in st.items()}
        for t, v in st.items():
            self.tree.insert("", "end", iid=t, text=self.text(t), values=v)
        if not self.note["text"]:
            self.note["text"] = wo.notice(self.paks)

    def text(self, t):
        return ("☑ " if self.on[t] else "☐ ") + title(t)

    def tick(self, e):
        t = self.tree.identify_row(e.y)
        if t:
            self.on[t] = not self.on[t]
            self.tree.item(t, text=self.text(t))

    def do(self, f):
        if not self.paks:
            return self.browse()
        try:
            self.note["text"] = f()
        except wo.Stop as e:
            messagebox.showinfo("Wheel Options", str(e))
        except OSError as e:
            messagebox.showerror("Wheel Options", f"Windows refused to change the game's file, so nothing was changed.\n\n{e}")
        self.load()

    def add(self):
        chosen = {t for t, v in self.on.items() if v}
        self.do(lambda: wo.apply(self.paks, chosen) if chosen else wo.remove(self.paks))

    def remove(self):
        self.do(lambda: wo.remove(self.paks))

    def browse(self):
        d = filedialog.askdirectory(title="The game's install folder")
        if d:
            try:
                self.paks = wo.find_game(d)
                self.note["text"] = ""
            except wo.Stop as e:
                messagebox.showinfo("Wheel Options", str(e))
            self.load()


def main() -> int:
    Window().mainloop()
    return 0
