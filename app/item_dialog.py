"""Rettevindue: aabnes naar du klikker paa et felt i videoen.

Her siger du hvad feltet er:
  * "Det er dette item"      -> ikonet gemmes, og feltet genkendes som det item fremover
  * "Ikke collectable"       -> feltet markeres aldrig mere
  * "Nyt item ..."           -> opret et nyt item (og vaelg hvilke sets det er med i)
Alt gemmes i mappen mine_rettelser, og programmet genindlaeser selv.
"""
import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402
import recognizer as R  # noqa: E402
import editor  # noqa: E402

KLIK_DIR = os.path.join(R.USER, "_klik")


def main():
    info = paths.read_json(os.path.join(KLIK_DIR, "felt.json"))
    crop = cv2.imread(os.path.join(KLIK_DIR, "felt.png"))
    if not info or crop is None:
        return
    tile, screen_h, guess = info["tile"], info["screen_h"], info.get("guess")
    preset = info.get("preset")        # "laer ikon for X" startet fra menuen
    db = R.load_db()

    root = tk.Tk()
    root.title("Ret felt")
    root.attributes("-topmost", True)
    root.geometry(paths.window_pos(200, 150))
    root.lift()
    root.focus_force()

    top = ttk.Frame(root, padding=10)
    top.pack(fill="x")
    # forstoerret billede af feltet
    zoom = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
    zpath = os.path.join(KLIK_DIR, "felt_zoom.png")
    cv2.imwrite(zpath, zoom)
    photo = tk.PhotoImage(file=zpath)
    ttk.Label(top, image=photo).pack(side="left")
    txt = ttk.Frame(top, padding=(12, 0))
    txt.pack(side="left", fill="both", expand=True)
    sets_by_id = {s["id"]: s for s in db["sets"]}
    pre_it = next((i for i in db["items"] if i["slug"] == preset), None) if preset else None
    if pre_it:
        g = "Er det her %s?  Tryk 'Det er dette item (gem)'." % pre_it["name"]
    elif guess and not guess["slug"].startswith("_"):
        it = next((i for i in db["items"] if i["slug"] == guess["slug"]), None)
        if it and it["sets"]:
            g = "Programmet tror: %s  (GEM, %d %% sikker)" % (guess["name"], guess["score"] * 100)
        else:
            g = "Programmet tror: %s  (ikke i et set)" % guess["name"]
    elif guess:
        g = "Programmet tror: ikke collectable (%s)" % guess["name"]
    else:
        g = "Programmet kender ikke dette felt."
    ttk.Label(txt, text=g, font=("Segoe UI", 11, "bold"), wraplength=420).pack(anchor="w")
    ttk.Label(txt, text="Vælg hvad det rigtigt er, og tryk på en knap nedenfor.",
              wraplength=420).pack(anchor="w", pady=(6, 0))

    mid = ttk.Frame(root, padding=(10, 0))
    mid.pack(fill="both", expand=True)
    ttk.Label(mid, text="Søg:").pack(anchor="w")
    q = tk.StringVar()
    ent = ttk.Entry(mid, textvariable=q, width=60)
    ent.pack(fill="x")
    lb = tk.Listbox(mid, height=16, width=80, exportselection=False)
    lb.pack(fill="both", expand=True, pady=6)
    shown = []

    def label(it):
        names = [editor.set_short(db, sid) for sid in it["sets"]]
        return "%s   —   %s" % (it["name"], ", ".join(names) if names else "ikke i noget set")

    def refresh(*_):
        s = q.get().strip().lower()
        lb.delete(0, "end")
        shown.clear()
        for it in sorted(db["items"], key=lambda i: i["name"].lower()):
            if s and s not in it["name"].lower():
                continue
            shown.append(it)
            lb.insert("end", label(it))
        # forvalg kun ved et sikkert gaet, saa et forkert gaet ikke gemmes ved et hurtigt klik
        want = preset or (guess and guess.get("score", 0) >= 0.85 and guess["slug"])
        if want:
            for i, it in enumerate(shown):
                if it["slug"] == want:
                    lb.selection_set(i)
                    lb.see(i)
    q.trace_add("write", refresh)
    refresh()
    ent.focus_set()

    def icon():
        res = R.cut_icon(crop, tuple(tile), screen_h)
        if res is None:
            messagebox.showerror("Ret felt", "Kunne ikke finde et ikon i feltet.", parent=root)
            return None
        return res

    def done(msg):
        messagebox.showinfo("Ret felt", msg + "\n\nProgrammet genindlæser selv om et øjeblik.", parent=root)
        root.destroy()

    def is_item():
        sel = lb.curselection()
        if not sel:
            messagebox.showwarning("Ret felt", "Vælg et item i listen først.", parent=root)
            return
        it = shown[sel[0]]
        res = icon()
        if res is None:
            return
        R.add_user_icon(res[0], it["slug"], res[1], "klik i video")
        if not it["sets"]:
            if messagebox.askyesno("Ret felt", "%s er ikke med i noget set, så det bliver ikke markeret.\n"
                                   "Vil du åbne menuen og tilføje det til et set?" % it["name"], parent=root):
                info["from_menu"] = False
                root.destroy()
                if paths.menu_running():
                    paths.show_menu("items", reload=True, item=it["slug"])
                else:
                    subprocess.Popen(paths.script_cmd("menu.py") + ["items", it["slug"]])
                return
        done("Gemt: feltet er nu %s." % it["name"])

    def not_coll():
        res = icon()
        if res is None:
            return
        R.add_user_icon(res[0], "_ikke_collectable", res[1], "klik i video: marker aldrig")
        done("Gemt: dette felt markeres ikke mere.")

    def new_item():
        name = simpledialog.askstring("Nyt item", "Navn på det nye item:", parent=root)
        if not name or not name.strip():
            return
        name = name.strip()
        slug = editor.new_slug(db, name)
        chosen = editor.pick_sets(root, db, "Hvilke sets er %s med i?" % name)
        if chosen is None:
            return
        db["items"].append({"slug": slug, "name": name, "icon": None, "icon_url": None, "sets": []})
        for sid in chosen:
            sets_by_id[sid]["items"].append({"slug": slug, "qty": 1})
        R.save_user_db(db)
        res = icon()
        if res is not None:
            R.add_user_icon(res[0], slug, res[1], "klik i video: nyt item")
        done("Oprettet: %s (%d sets)." % (name, len(chosen)))

    bar = ttk.Frame(root, padding=10)
    bar.pack(fill="x")
    ttk.Button(bar, text="Det er dette item (gem)", command=is_item).pack(side="left", padx=4)
    ttk.Button(bar, text="Ikke collectable (marker aldrig)", command=not_coll).pack(side="left", padx=4)
    ttk.Button(bar, text="Nyt item ...", command=new_item).pack(side="left", padx=4)
    ttk.Button(bar, text="Luk", command=root.destroy).pack(side="right", padx=4)
    lb.bind("<Double-Button-1>", lambda e: is_item())
    root.mainloop()
    if info.get("from_menu"):           # menuen blev skjult, mens du klikkede: hent den frem igen
        paths.show_menu(reload=True)


if __name__ == "__main__":
    main()
