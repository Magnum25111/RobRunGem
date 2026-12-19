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
    db = R.load_db()
    root = tk.Tk()
    root.title("Rob Run - Editor (gemmes automatisk i mine_rettelser)")
    root.attributes("-topmost", True)
    root.geometry("1100x620+150+100")

    def save():
        R.save_user_db(db)
        status.set("Gemt. Programmet genindlæser selv.")

    pan = ttk.Panedwindow(root, orient="horizontal")
    pan.pack(fill="both", expand=True, padx=8, pady=8)

    # ---- venstre: sets
    left = ttk.Frame(pan)
    pan.add(left, weight=3)
    ttk.Label(left, text="Sets", font=("Segoe UI", 11, "bold")).pack(anchor="w")
    sets_lb = tk.Listbox(left, exportselection=False, width=70)
    sets_lb.pack(fill="both", expand=True)
    lbar = ttk.Frame(left)
    lbar.pack(fill="x", pady=4)

    # ---- højre: items i valgt set
    right = ttk.Frame(pan)
    pan.add(right, weight=2)
    head = tk.StringVar(value="Vælg et set")
    ttk.Label(right, textvariable=head, font=("Segoe UI", 11, "bold"), wraplength=420).pack(anchor="w")
    crate_row = ttk.Frame(right)
    crate_row.pack(fill="x", pady=4)
    ttk.Label(crate_row, text="Kasse:").pack(side="left")
    crate_var = tk.StringVar()
    crate_cb = ttk.Combobox(crate_row, textvariable=crate_var, state="readonly", width=12,
                            values=[k for _, k in CRATES])
    crate_cb.pack(side="left", padx=4)
    ttk.Label(crate_row, text="Værdi $:").pack(side="left", padx=(10, 0))
    value_var = tk.StringVar()
    value_e = ttk.Entry(crate_row, textvariable=value_var, width=10)
    value_e.pack(side="left", padx=4)
    items_lb = tk.Listbox(right, exportselection=False)
    items_lb.pack(fill="both", expand=True)
    rbar = ttk.Frame(right)
    rbar.pack(fill="x", pady=4)

    status = tk.StringVar(value="Ændringer gemmes med det samme.")
    ttk.Label(root, textvariable=status, padding=(10, 0, 10, 8)).pack(anchor="w")

    def cur_set():
        sel = sets_lb.curselection()
        return db["sets"][sel[0]] if sel else None

    def fill_sets(keep=None):
        sets_lb.delete(0, "end")
        for s in db["sets"]:
            sets_lb.insert("end", "%s ($%s):  %s" % (set_short(db, s["id"]), format(s.get("crate_value", 0), ",").replace(",", "."),
                                                     s["name"]))
        if keep is not None and 0 <= keep < len(db["sets"]):
            sets_lb.selection_set(keep)
            sets_lb.see(keep)
        fill_items()

    def fill_items(*_):
        items_lb.delete(0, "end")
        s = cur_set()
        if not s:
            head.set("Vælg et set")
            return
        head.set(s["name"])
        crate_var.set(KIND.get(s["crate"], "Basis"))
        value_var.set(str(s.get("crate_value", 0)))
        for e in s["items"]:
            q = "  ×%d" % e["qty"] if e.get("qty", 1) != 1 else ""
            items_lb.insert("end", item_name(db, e["slug"]) + q)

    sets_lb.bind("<<ListboxSelect>>", fill_items)

    def auto_name(s):
        return " + ".join(item_name(db, e["slug"]) for e in s["items"]) or "Nyt set"

    def idx():
        sel = sets_lb.curselection()
        return sel[0] if sel else None

    # ---- set-knapper
    def new_set():
        name = simpledialog.askstring("Nyt set", "Navn (tomt = laves af items):", parent=root)
        if name is None:
            return
        sid = max([s["id"] for s in db["sets"]] + [-1]) + 1
        db["sets"].append({"id": sid, "crate": "Collection Crate", "crate_value": 50000,
                           "items": [], "name": name.strip() or "Nyt set", "_auto": not name.strip()})
        save()
        fill_sets(len(db["sets"]) - 1)

    def rename_set():
        s = cur_set()
        if not s:
            return
        name = simpledialog.askstring("Omdøb set", "Nyt navn:", initialvalue=s["name"], parent=root)
        if name and name.strip():
            s["name"] = name.strip()
            s.pop("_auto", None)
            save()
            fill_sets(idx())

    def delete_set():
        s = cur_set()
        if not s or not messagebox.askyesno("Slet set", "Slet sættet:\n%s ?" % s["name"], parent=root):
            return
        i = idx()
        db["sets"].remove(s)
        save()
        fill_sets(min(i, len(db["sets"]) - 1))

    def crate_changed(*_):
        s = cur_set()
        if not s:
            return
        rev = {k: c for c, k in CRATES}
        before = (s["crate"], s.get("crate_value"))
        s["crate"] = rev.get(crate_var.get(), s["crate"])
        try:
            s["crate_value"] = int(value_var.get().replace(".", "").replace(",", ""))
        except ValueError:
            pass
        if (s["crate"], s.get("crate_value")) == before:
            return
        save()
        fill_sets(idx())
    crate_cb.bind("<<ComboboxSelected>>", crate_changed)
    value_e.bind("<Return>", crate_changed)
    value_e.bind("<FocusOut>", crate_changed)

    def reset_all():
        if not messagebox.askyesno("Nulstil", "Slet alle dine set/item-rettelser og brug standardlisten igen?\n"
                                   "(Dine egne ikoner beholdes.)", parent=root):
            return
        try:
            os.remove(R.USER_DB)
        except OSError:
            pass
        db.clear()
        db.update(R.load_db())
        status.set("Nulstillet til standardlisten.")
        fill_sets(0)

    ttk.Button(lbar, text="Nyt set", command=new_set).pack(side="left", padx=2)
    ttk.Button(lbar, text="Omdøb set", command=rename_set).pack(side="left", padx=2)
    ttk.Button(lbar, text="Slet set", command=delete_set).pack(side="left", padx=2)
    ttk.Button(lbar, text="Egne ikoner ...", command=lambda: icons_window(root, db)).pack(side="left", padx=12)
    ttk.Button(lbar, text="Nulstil til standard", command=reset_all).pack(side="right", padx=2)

    # ---- item-knapper
    def cur_entry():
        s, sel = cur_set(), items_lb.curselection()
        return (s, s["items"][sel[0]]) if s and sel else (s, None)

    def touch_name(s):
        if s.get("_auto"):
            s["name"] = auto_name(s)

    def add_item():
        s = cur_set()
        if not s:
            messagebox.showwarning("Tilføj", "Vælg et set først.", parent=root)
            return
        slug = pick_item(root, db, "Tilføj item til set")
        if not slug:
            return
        if any(e["slug"] == slug for e in s["items"]):
            messagebox.showinfo("Tilføj", "Det item er allerede i sættet.", parent=root)
            return
        s["items"].append({"slug": slug, "qty": 1})
        touch_name(s)
        save()
        fill_sets(idx())
        it = next(i for i in db["items"] if i["slug"] == slug)
        if not it.get("icon") and not any(c["slug"] == slug for c in R.load_user_icons()):
            messagebox.showinfo("Tilføj", "%s har endnu intet ikon.\nÅbn vaulten med itemet i, og klik på "
                                "feltet i videoen for at lære programmet det." % it["name"], parent=root)

    def remove_item():
        s, e = cur_entry()
        if not e:
            return
        s["items"].remove(e)
        touch_name(s)
        save()
        fill_sets(idx())

    def set_qty():
        s, e = cur_entry()
        if not e:
            return
        n = simpledialog.askinteger("Antal", "Hvor mange skal der bruges?", initialvalue=e.get("qty", 1),
                                    minvalue=1, maxvalue=999, parent=root)
        if n:
            e["qty"] = n
            save()
            fill_sets(idx())

    def rename_item():
        s, e = cur_entry()
        if not e:
            return
        it = next(i for i in db["items"] if i["slug"] == e["slug"])
        name = simpledialog.askstring("Omdøb item", "Nyt navn:", initialvalue=it["name"], parent=root)
        if name and name.strip():
            it["name"] = name.strip()
            for o in db["sets"]:
                touch_name(o)
            save()
            fill_sets(idx())

    ttk.Button(rbar, text="Tilføj item", command=add_item).pack(side="left", padx=2)
    ttk.Button(rbar, text="Fjern item", command=remove_item).pack(side="left", padx=2)
    ttk.Button(rbar, text="Antal", command=set_qty).pack(side="left", padx=2)
    ttk.Button(rbar, text="Omdøb item", command=rename_item).pack(side="left", padx=2)
    items_lb.bind("<Double-Button-1>", lambda ev: set_qty())

    start = 0
    if select_item:
        start = next((i for i, s in enumerate(db["sets"]) if any(e["slug"] == select_item for e in s["items"])), 0)
        status.set("Vælg det set, %s skal med i, og tryk 'Tilføj item'." % item_name(db, select_item))
    fill_sets(start)
    root.mainloop()


def icons_window(parent, db):
    w = tk.Toplevel(parent)
    w.title("Egne ikoner (fra klik i videoen)")
    w.attributes("-topmost", True)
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
