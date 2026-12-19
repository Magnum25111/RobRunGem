"""Vindue til at vaelge hvilke sets du samler paa. Gemmer i config.json."""
import json
import os
import sys
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recognizer as R  # noqa: E402

import paths  # noqa: E402
CONFIG_PATH = paths.CONFIG_PATH


def main():
    try:
        cfg = json.load(open(CONFIG_PATH, encoding="utf-8"))
    except Exception:
        cfg = {}
    db = R.load_db()
    disabled = set(cfg.get("disabled_sets", []))
    root = tk.Tk()
    root.title("Vaelg hvilke sets du samler paa")
    root.attributes("-topmost", True)
    frame = ttk.Frame(root)
    frame.pack(fill="both", expand=True, padx=10, pady=10)
    vars_ = {}
    count = {}
    for i, s in enumerate(db["sets"]):
        kind = {"Unique Collection Crate": "Unique", "Rare Collection Crate": "Rare"}.get(s["crate"], "Basis")
        count[kind] = count.get(kind, 0) + 1
        v = tk.BooleanVar(value=s["id"] not in disabled)
        vars_[s["id"]] = v
        ttk.Checkbutton(frame, text=f"{kind} #{count[kind]} (${s['crate_value']:,}): {s['name']}".replace(",", "."),
                        variable=v).grid(row=i % 17, column=i // 17, sticky="w", padx=6)

    def apply():
        cfg["disabled_sets"] = sorted(sid for sid, v in vars_.items() if not v.get())
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        json.dump(cfg, open(CONFIG_PATH, "w", encoding="utf-8"), indent=2)
        root.destroy()

    bar = ttk.Frame(root)
    bar.pack(pady=8)
    ttk.Button(bar, text="Alle", command=lambda: [v.set(True) for v in vars_.values()]).pack(side="left", padx=4)
    ttk.Button(bar, text="Ingen", command=lambda: [v.set(False) for v in vars_.values()]).pack(side="left", padx=4)
    ttk.Button(bar, text="Gem", command=apply).pack(side="left", padx=4)
    root.mainloop()


if __name__ == "__main__":
    main()
