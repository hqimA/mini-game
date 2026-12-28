import tkinter as tk
from tkinter import ttk


COLORS = {
    "bg": "#101827",
    "panel": "#182438",
    "card": "#22324b",
    "text": "#edf3fb",
    "muted": "#9fb0c6",
    "accent": "#56d6a6",
    "danger": "#ff6b6b",
    "gold": "#ffd166",
}


def configure_styles(root: tk.Misc) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TNotebook", background=COLORS["bg"], borderwidth=0)
    style.configure(
        "TNotebook.Tab",
        background=COLORS["panel"],
        foreground=COLORS["muted"],
        padding=(14, 8),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", COLORS["accent"])],
        foreground=[("selected", "#102018")],
    )
    style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8)
    style.configure("Accent.TButton", background=COLORS["accent"], foreground="#102018")
    style.configure("Danger.TButton", background=COLORS["danger"], foreground="#ffffff")
    style.configure("TCombobox", fieldbackground=COLORS["card"], foreground=COLORS["text"])


def card(parent: tk.Misc) -> tk.Frame:
    return tk.Frame(parent, bg=COLORS["card"], bd=0, highlightthickness=0)