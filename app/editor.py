"""Editor: ret sets og items selv, uden at kode.

  * Sets:   opret, omdøb, slet, vælg kasse og værdi
  * Items:  tilføj til et set (eksisterende eller nyt item), fjern, ret antal, omdøb item
  * Egne ikoner: se og slet ikoner du har gemt ved at klikke på felter i videoen

Alt gemmes med det samme i mappen mine_rettelser (standardlisten røres ikke).
"Nulstil" sletter dine set-rettelser, så standardlisten bruges igen.
"""
import os
import re
import sys
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recognizer as R  # noqa: E402

CRATES = [("Collection Crate", "Basis"), ("Rare Collection Crate", "Rare"), ("Unique Collection Crate", "Unique")]
KIND = dict(CRATES)


def set_short(db, sid):
    s = next(o for o in db["sets"] if o["id"] == sid)
    kind = KIND.get(s["crate"], s["crate"])
    n = sum(1 for o in db["sets"] if o["crate"] == s["crate"] and o["id"] <= sid)
    return "%s #%d" % (kind, n)


def new_slug(db, name):
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "item"
    slug, n = base, 2
    used = {i["slug"] for i in db["items"]}
    while slug in used:
        slug, n = "%s-%d" % (base, n), n + 1
    return slug


def item_name(db, slug):
    it = next((i for i in db["items"] if i["slug"] == slug), None)
    return it["name"] if it else slug


def pick_sets(parent, db, title):
    """Lille vindue: vælg et eller flere sets. Returnerer liste af id'er, eller None ved annuller."""
    w = tk.Toplevel(parent)
    w.title(title)
    w.attributes("-topmost", True)
    w.geometry("+%d+%d" % (parent.winfo_rootx() + 40, parent.winfo_rooty() + 30))
    ttk.Label(w, text=title + "  (hold Ctrl for flere)", padding=8).pack(anchor="w")
    lb = tk.Listbox(w, selectmode="extended", width=90, height=20, exportselection=False)
    lb.pack(fill="both", expand=True, padx=8)
    for s in db["sets"]:
        lb.insert("end", "%s:  %s" % (set_short(db, s["id"]), s["name"]))
    out = [None]

    def ok():
        out[0] = [db["sets"][i]["id"] for i in lb.curselection()]
        w.destroy()
    bar = ttk.Frame(w, padding=8)
    bar.pack(fill="x")
    ttk.Button(bar, text="OK", command=ok).pack(side="left")
    ttk.Button(bar, text="Annuller", command=w.destroy).pack(side="left", padx=6)
    w.grab_set()
    parent.wait_window(w)
    return out[0]


def pick_item(parent, db, title):
    """Vælg et eksisterende item eller skriv et nyt navn. Returnerer slug eller None."""
    w = tk.Toplevel(parent)
    w.title(title)
    w.attributes("-topmost", True)
    w.geometry("+%d+%d" % (parent.winfo_rootx() + 40, parent.winfo_rooty() + 30))
    ttk.Label(w, text="Søg, eller skriv navnet på et nyt item:", padding=8).pack(anchor="w")
    q = tk.StringVar()
    e = ttk.Entry(w, textvariable=q, width=60)
    e.pack(fill="x", padx=8)
    lb = tk.Listbox(w, width=70, height=18, exportselection=False)
    lb.pack(fill="both", expand=True, padx=8, pady=6)
    shown = []

    def refresh(*_):
        s = q.get().strip().lower()
        lb.delete(0, "end")
        shown.clear()
        for it in sorted(db["items"], key=lambda i: i["name"].lower()):
            if not s or s in it["name"].lower():
                shown.append(it)
                lb.insert("end", it["name"])
    q.trace_add("write", refresh)
    refresh()
    out = [None]

    def use():
        sel = lb.curselection()
        if not sel:
            messagebox.showwarning(title, "Vælg et item i listen (eller brug 'Opret nyt').", parent=w)
            return
        out[0] = shown[sel[0]]["slug"]
        w.destroy()

    def create():
        name = q.get().strip()
        if not name:
            messagebox.showwarning(title, "Skriv navnet i søgefeltet først.", parent=w)
            return
        if any(i["name"].lower() == name.lower() for i in db["items"]):
            messagebox.showwarning(title, "Der findes allerede et item med det navn.", parent=w)
            return
        slug = new_slug(db, name)
        db["items"].append({"slug": slug, "name": name, "icon": None, "icon_url": None, "sets": []})
        out[0] = slug
        w.destroy()
    bar = ttk.Frame(w, padding=8)
    bar.pack(fill="x")
    ttk.Button(bar, text="Brug valgt item", command=use).pack(side="left")
    ttk.Button(bar, text="Opret nyt item med navnet", command=create).pack(side="left", padx=6)
    ttk.Button(bar, text="Annuller", command=w.destroy).pack(side="right")
    lb.bind("<Double-Button-1>", lambda ev: use())
    e.focus_set()
    w.grab_set()
    parent.wait_window(w)
    return out[0]


def main(select_item=None):
    """Den gamle editor er erstattet af menuen."""
    import menu
    menu.main(start="items" if select_item else "sets", select_item=select_item)


def icons_window(parent, db):
    w = tk.Toplevel(parent)
    w.title("Egne ikoner (fra klik i videoen)")
    w.attributes("-topmost", True)
    w.geometry("+%d+%d" % (parent.winfo_rootx() + 40, parent.winfo_rooty() + 30))
    lb = tk.Listbox(w, width=80, height=18, exportselection=False)
    lb.pack(fill="both", expand=True, padx=8, pady=8)
    lst = []

    def fill():
        lb.delete(0, "end")
        lst[:] = R.load_user_icons()
        for c in lst:
            what = "MARKER ALDRIG" if c["slug"].startswith("_") else item_name(db, c["slug"])
            lb.insert("end", "%s   (%s, %s)" % (what, c.get("added", ""), c["file"]))

    def delete():
        sel = lb.curselection()
        if sel and messagebox.askyesno("Slet ikon", "Slet det valgte ikon?", parent=w):
            R.remove_user_icon(lst[sel[0]]["file"])
            fill()
    fill()
    bar = ttk.Frame(w, padding=8)
    bar.pack(fill="x")
    ttk.Button(bar, text="Slet valgt", command=delete).pack(side="left")
    ttk.Button(bar, text="Luk", command=w.destroy).pack(side="right")


if __name__ == "__main__":
    main()
