"""Rob Run Gem - Menu. Ét overskueligt vindue til alt, du selv kan ændre:

  Sets          se alle sets med billeder, vælg hvilke du samler på, ret et set
  Items         søg i alle items, se hvilke der mangler ikon, ret et item
  Tilføj nyt    guide: nyt item, nyt set, eller lær et ikon fra et skærmbillede
  Mine ikoner   de ikoner, du selv har lært programmet

Alt gemmes med det samme i mappen mine_rettelser. Programmet indlæser det selv.
"""
import base64
import json
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402
import recognizer as R  # noqa: E402
from editor import CRATES, KIND, item_name, new_slug, set_short  # noqa: E402

# Items, hvor spillet har fået ny grafik, som ikke findes online endnu
NEEDS_NEW_ART = {"car-parts", "weapon-parts", "medications"}

BG = "#1e2126"
PANEL = "#2a2e35"
CARD = "#323741"
FG = "#e8eaed"
MUTED = "#9aa0a6"
GREEN = "#3cdc3c"
ACCENT = "#d6f24a"      # samme limegrønne som i spillet
WARN = "#f2b84a"
RED = "#e25c5c"

# Sjældenhed som i spillet: feltets baggrund går fra mørkegrå i toppen til farven i bunden
RARITY = {            # navn i data: (dansk navn, farve i bunden af feltet)
    "Common": ("Grå", "#5a5a58"),
    "Uncommon": ("Grøn", "#2f6e26"),
    "Epic": ("Lilla", "#74398a"),
    "Legendary": ("Guld", "#b3961c"),
    "Exotic": ("Rød", "#8f2a2a"),
}
TILE_TOP = (40, 40, 40)


def base_rarity():
    """Sjældenhed fra standardlisten, så den også virker i ældre rettelser/fælles lister."""
    try:
        d = json.load(open(os.path.join(paths.DATA, "collections.json"), encoding="utf-8"))
        return {i["slug"]: i.get("rarity") for i in d["items"] if i.get("rarity")}
    except Exception:
        return {}


def set_order(st):
    """Rækkefølge som i spillets Collection Table: stak-items (x10) først, så resten."""
    return sorted(st["items"], key=lambda e: e.get("qty", 1) == 1)


# ---------------------------------------------------------------- data
def load_cfg():
    try:
        return json.load(open(paths.CONFIG_PATH, encoding="utf-8"))
    except Exception:
        return {}


def save_cfg(cfg):
    """Gemmer de valgte sets. Resten af indstillingerne ejes af videoen og kan vaere aendret, siden menuen
    blev aabnet (fx sortering med tast G), saa de laeses igen i stedet for at blive skrevet tilbage."""
    cur = load_cfg()
    cur["disabled_sets"] = cfg.get("disabled_sets", [])
    paths.write_json(paths.CONFIG_PATH, cur, indent=2)


class Icons:
    """Små billeder af items til menuen (egne ikoner først, så ny grafik, så MetaForge)."""

    def __init__(self):
        self.cache = {}
        self.reload()

    def reload(self):
        self.cache.clear()
        self.rarity = base_rarity()
        self.src = {}
        cdir = os.path.join(paths.DATA, "custom_icons")
        try:
            for c in json.load(open(os.path.join(cdir, "custom_icons.json"), encoding="utf-8")):
                self.src[c["slug"]] = os.path.join(cdir, c["file"])
        except Exception:
            pass
        self.user = {}
        for c in R.load_user_icons():
            self.user[c["slug"]] = os.path.join(R.USER_ICONS, c["file"])

    def has_icon(self, it):
        return bool(it.get("icon")) or it["slug"] in self.src or it["slug"] in self.user

    def needs_art(self, it):
        return it["slug"] in NEEDS_NEW_ART and it["slug"] not in self.user and it["slug"] not in self.src

    def path(self, it):
        if it["slug"] in self.user:
            return self.user[it["slug"]]
        if it["slug"] in self.src:
            return self.src[it["slug"]]
        if it.get("icon"):
            return os.path.join(paths.DATA, "icons", it["icon"] + ".webp")
        return None

    def rarity_of(self, it):
        if not isinstance(it, dict):
            return None
        r = it.get("rarity", self.rarity.get(it["slug"]))
        return r if r in RARITY else None

    def photo(self, it_or_path, size=44, bg=CARD):
        p = it_or_path if isinstance(it_or_path, str) or it_or_path is None else self.path(it_or_path)
        rar = self.rarity_of(it_or_path)
        key = (p, size, bg, rar)
        if key in self.cache:
            return self.cache[key]
        img = cv2.imread(p, cv2.IMREAD_UNCHANGED) if p else None
        rgb = tuple(int(bg[i:i + 2], 16) for i in (1, 3, 5))[::-1]
        canvas = np.full((size, size, 3), rgb, np.uint8)
        if rar:
            # farvet felt som i spillet: gradient fra mørkegrå (top) til sjældenhedsfarven (bund), runde hjørner
            hx = RARITY[rar][1]
            bot = np.array([int(hx[i:i + 2], 16) for i in (5, 3, 1)], np.float32)
            top = np.array(TILE_TOP[::-1], np.float32)
            t = (np.linspace(0, 1, size, dtype=np.float32) ** 1.4)[:, None]
            grad = (top * (1 - t) + bot * t).astype(np.uint8)
            mask = np.zeros((size, size), np.uint8)
            r = max(2, size // 12)
            cv2.rectangle(mask, (r, 0), (size - 1 - r, size - 1), 255, -1)
            cv2.rectangle(mask, (0, r), (size - 1, size - 1 - r), 255, -1)
            for cx, cy in ((r, r), (size - 1 - r, r), (r, size - 1 - r), (size - 1 - r, size - 1 - r)):
                cv2.circle(mask, (cx, cy), r, 255, -1, cv2.LINE_AA)
            m = mask[:, :, None].astype(np.float32) / 255
            canvas = (grad[:, None, :] * m + canvas * (1 - m)).astype(np.uint8)
            inner = int(size * 0.84)
        else:
            inner = size
        if img is not None:
            if img.ndim == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
            if img.shape[2] == 3:
                img = np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
            s = min(inner / img.shape[1], inner / img.shape[0])
            img = cv2.resize(img, (max(1, int(img.shape[1] * s)), max(1, int(img.shape[0] * s))),
                             interpolation=cv2.INTER_AREA)
            y0, x0 = (size - img.shape[0]) // 2, (size - img.shape[1]) // 2
            roi = canvas[y0:y0 + img.shape[0], x0:x0 + img.shape[1]].astype(np.float32)
            a = img[:, :, 3:].astype(np.float32) / 255
            canvas[y0:y0 + img.shape[0], x0:x0 + img.shape[1]] = (img[:, :, :3] * a + roi * (1 - a)).astype(np.uint8)
        else:
            cv2.putText(canvas, "?", (size // 2 - 8, size // 2 + 9), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (74, 184, 242), 2)
        ok, png = cv2.imencode(".png", canvas)
        ph = tk.PhotoImage(data=base64.b64encode(png.tobytes()).decode())
        self.cache[key] = ph
        return ph


# ---------------------------------------------------------------- små byggeklodser
class Scroll(tk.Frame):
    """Lodret rullbar ramme (musehjul virker)."""

    def __init__(self, parent, bg=BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.bind_all("<MouseWheel>", self._wheel, add="+")
        self.bind_all("<Button-4>", lambda e: self._scroll(-3), add="+")
        self.bind_all("<Button-5>", lambda e: self._scroll(3), add="+")

    def _wheel(self, e):
        self._scroll(int(-e.delta / 40) or (-1 if e.delta > 0 else 1))

    def _scroll(self, n):
        try:
            w = self.winfo_containing(*self.winfo_pointerxy())
        except Exception:
            return
        while w is not None:
            if w is self.canvas:
                self.canvas.yview_scroll(n, "units")
                return
            w = getattr(w, "master", None)

    def clear(self):
        for c in self.inner.winfo_children():
            c.destroy()
        self.canvas.yview_moveto(0)


def label(parent, text, size=10, bold=False, fg=FG, bg=None, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=bg or parent["bg"],
                    font=("Segoe UI", size, "bold" if bold else "normal"), **kw)


def button(parent, text, cmd, kind="normal", **kw):
    colors = {"normal": ("#454b56", FG), "main": (ACCENT, "#111"), "danger": ("#5a2b2b", FG)}[kind]
    b = tk.Button(parent, text=text, command=cmd, bg=colors[0], fg=colors[1], activebackground=colors[0],
                  activeforeground=colors[1], relief="flat", bd=0, padx=12, pady=5,
                  font=("Segoe UI", 10, "bold" if kind == "main" else "normal"), cursor="hand2", **kw)
    return b


def search_entry(parent, var, width=34):
    e = tk.Entry(parent, textvariable=var, width=width, bg="#15171b", fg=FG, insertbackground=FG,
                 relief="flat", font=("Segoe UI", 11))
    return e


# ---------------------------------------------------------------- hovedvindue
class Menu:
    def __init__(self, root, start="sets", select_item=None):
        self.root = root
        self.db = R.load_db()
        self.cfg = load_cfg()
        self.icons = Icons()
        root.title("Rob Run Gem - Menu")
        root.configure(bg=BG)
        root.geometry("1180x760" + paths.window_pos(120, 60))
        root.minsize(900, 560)
        self.bring_front()
        root.protocol("WM_DELETE_WINDOW", self.close)

        side = tk.Frame(root, bg=PANEL, width=200)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        label(side, "ROB RUN GEM", 14, True, fg=ACCENT).pack(anchor="w", padx=16, pady=(18, 2))
        label(side, "version " + paths.version(), 9, fg=MUTED).pack(anchor="w", padx=16, pady=(0, 18))
        self.nav = {}
        for key, txt in (("sets", "Sets"), ("items", "Items"), ("add", "＋  Tilføj nyt"), ("icons", "Mine ikoner"),
                         ("share", "Del med alle")):
            b = tk.Button(side, text=txt, anchor="w", relief="flat", bd=0, highlightthickness=0, padx=18, pady=10,
                          font=("Segoe UI", 12, "bold" if key == "add" else "normal"), cursor="hand2",
                          command=lambda k=key: self.show(k))
            b.pack(fill="x")
            self.nav[key] = b
        self.status = tk.StringVar(value="Ændringer gemmes med det samme.")
        label(side, "", bg=PANEL).pack(expand=True)
        tk.Label(side, textvariable=self.status, fg=MUTED, bg=PANEL, wraplength=170, justify="left",
                 font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=12)

        self.body = tk.Frame(root, bg=BG)
        self.body.pack(side="left", fill="both", expand=True)
        self.show(start, select_item=select_item)
        self.poll()

    def bring_front(self):
        """Frem paa den anden skaerm. Kun 'altid oeverst' et kort oejeblik, saa menuen ikke
        bliver liggende hen over felterne i videoen (dem skal du kunne klikke paa)."""
        root = self.root
        try:
            root.deiconify()
            root.attributes("-topmost", True)
            root.lift()
            root.focus_force()
            root.after(1500, lambda: root.attributes("-topmost", False))
        except Exception:
            pass

    def poll(self):
        """Hvert halve sekund: fortael videoen at menuen er aaben, og se om den beder os komme frem."""
        paths.touch(paths.MENU_ALIVE)
        req = paths.read_json(paths.MENU_SHOW)
        if req is not None:
            paths.remove(paths.MENU_SHOW)
            if req.get("reload"):
                self.db = R.load_db()
                self.icons.reload()
                self.status.set("Ikon gemt. Programmet indlæser det selv.")
            self.bring_front()
            page = req.get("page") or self.page
            if req.get("item"):
                self.show("items", select_item=req["item"])
            elif req.get("page") or req.get("reload"):
                self.show(page)
        self.root.after(500, self.poll)

    def close(self):
        paths.remove(paths.MENU_ALIVE)
        self.root.destroy()

    def learn(self, it=None):
        """Laer et ikon fra spillet: menuen gaar til side, og naeste klik paa et felt i videoen bruges."""
        if not paths.video_running():
            messagebox.showinfo("Lær ikon", "Start Rob Run Gem først (\"Start Rob Run Gem.bat\"), og åbn din vault "
                                "i spillet. Så kan du klikke på feltet i videoen.", parent=self.root)
            return
        paths.start_learn(it["slug"] if it else None, it["name"] if it else None)
        self.status.set("Klik på feltet i videoen. Højreklik i videoen for at annullere.")
        self.root.iconify()

    # -- fælles
    def save(self, msg="Gemt. Programmet indlæser det selv."):
        R.save_user_db(self.db)
        self.status.set(msg)

    def item(self, slug):
        return next((i for i in self.db["items"] if i["slug"] == slug), None)

    def set_by_id(self, sid):
        return next((s for s in self.db["sets"] if s["id"] == sid), None)

    def show(self, key, **kw):
        for k, b in self.nav.items():
            on = k == key
            b.configure(bg=BG if on else PANEL, fg=ACCENT if on else FG, activebackground=BG,
                        activeforeground=ACCENT)
        for c in self.body.winfo_children():
            c.destroy()
        self.page = key
        getattr(self, "page_" + key)(**kw)

    def header(self, title, sub=""):
        h = tk.Frame(self.body, bg=BG)
        h.pack(fill="x", padx=24, pady=(20, 8))
        label(h, title, 18, True).pack(anchor="w")
        if sub:
            label(h, sub, 10, fg=MUTED, wraplength=850, justify="left").pack(anchor="w", pady=(2, 0))
        return h

    # ------------------------------------------------------------ Sets
    def page_sets(self, **_):
        self.header("Sets", "Sæt flueben ved de sets, du samler på. Kun items fra dem bliver markeret grønt.")
        bar = tk.Frame(self.body, bg=BG)
        bar.pack(fill="x", padx=24, pady=(0, 8))
        q = tk.StringVar()
        label(bar, "Søg:").pack(side="left")
        search_entry(bar, q, 28).pack(side="left", padx=(6, 14), ipady=3)
        kind = tk.StringVar(value="Alle")
        for k in ("Alle", "Basis", "Rare", "Unique"):
            tk.Radiobutton(bar, text=k, variable=kind, value=k, bg=BG, fg=FG, selectcolor=PANEL,
                           activebackground=BG, activeforeground=FG, font=("Segoe UI", 10),
                           command=lambda: fill()).pack(side="left", padx=4)
        button(bar, "Vælg alle", lambda: set_all(True)).pack(side="right", padx=(6, 0))
        button(bar, "Fravælg alle", lambda: set_all(False)).pack(side="right")
        sc = Scroll(self.body)
        sc.pack(fill="both", expand=True, padx=(24, 8), pady=(0, 12))
        disabled = set(self.cfg.get("disabled_sets", []))

        def toggle(sid, v):
            if v.get():
                disabled.discard(sid)
            else:
                disabled.add(sid)
            self.cfg["disabled_sets"] = sorted(disabled)
            save_cfg(self.cfg)
            self.status.set("Gemt: du samler på %d af %d sets." % (len(self.db["sets"]) - len(disabled),
                                                                     len(self.db["sets"])))

        def set_all(v):
            disabled.clear()
            if not v:
                disabled.update(s["id"] for s in self.db["sets"])
            self.cfg["disabled_sets"] = sorted(disabled)
            save_cfg(self.cfg)
            fill()

        def fill(*_):
            sc.clear()
            s_ = q.get().strip().lower()
            last_kind = None
            for st in self.db["sets"]:
                k = KIND.get(st["crate"], "Basis")
                if kind.get() != "Alle" and k != kind.get():
                    continue
                names = " ".join(item_name(self.db, e["slug"]).lower() for e in st["items"])
                if s_ and s_ not in st["name"].lower() and s_ not in names:
                    continue
                if k != last_kind:
                    last_kind = k
                    label(sc.inner, {"Basis": "Basis (Collection Crate)", "Rare": "Rare Collection Crate",
                                     "Unique": "Unique Collection Crate"}.get(k, k), 12, True,
                          fg=ACCENT).pack(anchor="w", pady=(12, 4))
                self.set_card(sc.inner, st, st["id"] not in disabled, toggle)
            if not sc.inner.winfo_children():
                label(sc.inner, "Ingen sets passer på søgningen.", fg=MUTED).pack(anchor="w", pady=20)
        q.trace_add("write", fill)
        fill()

    def set_card(self, parent, st, on, toggle):
        card = tk.Frame(parent, bg=CARD, padx=12, pady=8)
        card.pack(fill="x", pady=3, padx=(0, 8))
        top = tk.Frame(card, bg=CARD)
        top.pack(fill="x")
        v = tk.BooleanVar(value=on)
        tk.Checkbutton(top, variable=v, bg=CARD, activebackground=CARD, selectcolor="white",
                       command=lambda: toggle(st["id"], v)).pack(side="left")
        label(top, "%s   $%s" % (set_short(self.db, st["id"]), format(st.get("crate_value", 0), ",").replace(",", ".")),
              11, True).pack(side="left")
        button(top, "Ret set", lambda: self.edit_set(st)).pack(side="right")
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", pady=(6, 0), padx=(26, 0))
        if not st["items"]:
            label(row, "(ingen items endnu - tryk 'Ret set')", fg=MUTED).pack(side="left")
        for e in set_order(st):
            it = self.item(e["slug"])
            cell = tk.Frame(row, bg=CARD)
            cell.pack(side="left", padx=(0, 14))
            ph = self.icons.photo(it, 56) if it else self.icons.photo(None, 56)
            tk.Label(cell, image=ph, bg=CARD).pack()
            t = (it["name"] if it else e["slug"]) + ("  ×%d" % e["qty"] if e.get("qty", 1) != 1 else "")
            label(cell, t, 9, wraplength=120).pack()
            if it and (not self.icons.has_icon(it) or self.icons.needs_art(it)):
                label(cell, "mangler ikon", 8, fg=WARN).pack()

    def edit_set(self, st=None):
        SetDialog(self, st)

    # ------------------------------------------------------------ Items
    def page_items(self, select_item=None, **_):
        self.header("Items", "Alle items i dine sets og dem, du selv har oprettet. "
                    "Gul = programmet mangler et (nyt) ikon. Klik 'Ret' for at ændre.")
        bar = tk.Frame(self.body, bg=BG)
        bar.pack(fill="x", padx=24, pady=(0, 8))
        q = tk.StringVar(value=item_name(self.db, select_item) if select_item else "")
        label(bar, "Søg:").pack(side="left")
        e = search_entry(bar, q, 30)
        e.pack(side="left", padx=(6, 14), ipady=3)
        only = tk.BooleanVar(value=False)
        tk.Checkbutton(bar, text="Vis kun dem der mangler ikon", variable=only, bg=BG, fg=FG, selectcolor=PANEL,
                       activebackground=BG, activeforeground=FG, command=lambda: fill()).pack(side="left")
        button(bar, "＋ Nyt item", lambda: ItemDialog(self, None), "main").pack(side="right")
        sc = Scroll(self.body)
        sc.pack(fill="both", expand=True, padx=(24, 8), pady=(0, 12))

        def fill(*_):
            sc.clear()
            s_ = q.get().strip().lower()
            n = 0
            for it in sorted(self.db["items"], key=lambda i: i["name"].lower()):
                if s_ and s_ not in it["name"].lower():
                    continue
                missing = not self.icons.has_icon(it) or self.icons.needs_art(it)
                if only.get() and not missing:
                    continue
                n += 1
                r = tk.Frame(sc.inner, bg=CARD, padx=10, pady=6)
                r.pack(fill="x", pady=2, padx=(0, 8))
                tk.Label(r, image=self.icons.photo(it), bg=CARD).pack(side="left")
                mid = tk.Frame(r, bg=CARD)
                mid.pack(side="left", padx=12, fill="x", expand=True)
                label(mid, it["name"], 11, True).pack(anchor="w")
                sets = ", ".join(set_short(self.db, sid) for sid in it["sets"]) or "ikke i noget set"
                label(mid, sets, 9, fg=MUTED).pack(anchor="w")
                if missing:
                    label(r, "mangler ikon", 9, fg=WARN).pack(side="left", padx=8)
                elif it["slug"] in self.icons.user:
                    label(r, "dit ikon", 9, fg=GREEN).pack(side="left", padx=8)
                button(r, "Ret", lambda i=it: ItemDialog(self, i)).pack(side="right")
                button(r, "Lær ikon i videoen", lambda i=it: self.learn(i),
                       "main" if missing else "normal").pack(side="right", padx=6)
            if n == 0:
                label(sc.inner, "Ingen items passer.", fg=MUTED).pack(anchor="w", pady=20)
        q.trace_add("write", fill)
        fill()
        e.focus_set()

    # ------------------------------------------------------------ Tilføj nyt
    def page_add(self, **_):
        self.header("Tilføj nyt", "Hvad vil du tilføje?")
        grid = tk.Frame(self.body, bg=BG)
        grid.pack(fill="x", padx=24, pady=8)
        choices = [
            ("Nyt item", "Et item, der ikke er på listen endnu.\nDu vælger navn og hvilke sets det er med i.",
             lambda: ItemDialog(self, None)),
            ("Nyt set", "Et nyt set til Collection Table.\nDu vælger kasse, værdi og items.",
             lambda: SetDialog(self, None)),
            ("Lær et ikon fra et skærmbillede", "Har spillet fået ny grafik? Vælg et skærmbillede,\n"
             "klik på feltet og sig hvad det er.", lambda: ScreenshotDialog(self)),
            ("Lær et ikon fra spillet", "Det hurtigste: åbn vaulten i spillet, tryk Start,\nog klik på feltet i "
             "videoen. Menuen går til side imens.", lambda: self.learn()),
        ]
        for i, (title, text, cmd) in enumerate(choices):
            c = tk.Frame(grid, bg=CARD, padx=18, pady=16, cursor="hand2" if cmd else "")
            c.grid(row=i // 2, column=i % 2, sticky="nsew", padx=6, pady=6)
            label(c, title, 13, True, fg=ACCENT if cmd else FG).pack(anchor="w")
            label(c, text, 10, fg=MUTED, justify="left").pack(anchor="w", pady=(6, 10))
            if cmd:
                button(c, "Start", cmd, "main").pack(anchor="w")
            else:
                label(c, "Ingen knap: det sker i videovinduet.", 9, fg=MUTED).pack(anchor="w")
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        tips = tk.Frame(self.body, bg=BG)
        tips.pack(fill="x", padx=30, pady=16)
        label(tips, "Tips", 11, True).pack(anchor="w")
        for t in ("Et item skal både være med i et set og have et ikon, før det bliver markeret.",
                  "Under Items kan du sætte flueben ved 'Vis kun dem der mangler ikon'.",
                  "Skærmbilleder skal være taget i fuld størrelse (tryk PrtScn eller Win+PrtScn), ikke formindsket."):
            label(tips, "•  " + t, 10, fg=MUTED).pack(anchor="w", pady=1)

    # ------------------------------------------------------------ Mine ikoner
    def page_icons(self, **_):
        self.header("Mine ikoner", "Ikoner du har lært programmet. Slet et, hvis det er forkert.")
        sc = Scroll(self.body)
        sc.pack(fill="both", expand=True, padx=(24, 8), pady=(0, 12))

        def fill():
            sc.clear()
            lst = R.load_user_icons()
            if not lst:
                label(sc.inner, "Du har ikke lært programmet nogen ikoner endnu.\n"
                      "Klik på et felt i videoen, eller brug 'Tilføj nyt'.", fg=MUTED, justify="left").pack(anchor="w", pady=20)
                return
            grid = tk.Frame(sc.inner, bg=BG)
            grid.pack(fill="x")
            for i, c in enumerate(reversed(lst)):
                cell = tk.Frame(grid, bg=CARD, padx=10, pady=8)
                cell.grid(row=i // 5, column=i % 5, padx=4, pady=4, sticky="nsew")
                tk.Label(cell, image=self.icons.photo(os.path.join(R.USER_ICONS, c["file"]), 64), bg=CARD).pack()
                name = "Marker aldrig" if c["slug"].startswith("_") else item_name(self.db, c["slug"])
                label(cell, name, 10, True, wraplength=150).pack()
                label(cell, c.get("added", ""), 8, fg=MUTED).pack()
                button(cell, "Slet", lambda f=c["file"]: delete(f), "danger").pack(pady=(6, 0))
            for k in range(5):
                grid.columnconfigure(k, weight=1)

        def delete(fn):
            if messagebox.askyesno("Slet ikon", "Slet dette ikon?", parent=self.root):
                R.remove_user_icon(fn)
                self.icons.reload()
                self.status.set("Ikon slettet.")
                fill()
        fill()

    # ------------------------------------------------------------ Del med alle
    def run_bg(self, fn, done):
        """Kør netværkskald i baggrunden, så vinduet ikke fryser."""
        import threading
        box = {}

        def work():
            try:
                box["ok"] = fn()
            except Exception as e:      # noqa: BLE001
                box["err"] = e
        threading.Thread(target=work, daemon=True).start()

        def poll():
            if "ok" in box or "err" in box:
                done(box.get("ok"), box.get("err"))
            else:
                self.root.after(150, poll)
        poll()

    def page_share(self, **_):
        import sync
        self.header("Del med alle", "Rettelser fra udgiveren (sets, items og ikoner) hentes automatisk af alle, "
                    "der har programmet: når det starter, og hvert 10. minut.")
        sc = Scroll(self.body)
        sc.pack(fill="both", expand=True, padx=(24, 8), pady=(0, 12))
        box = sc.inner

        # -- hvad har jeg
        c = tk.Frame(box, bg=CARD, padx=16, pady=12)
        c.pack(fill="x", pady=4, padx=(0, 8))
        label(c, "Fælles rettelser på denne PC", 12, True).pack(anchor="w")
        r = sync.local_rev()
        txt = ("Nr. %s, delt %s. %s" % (r["rev"], r.get("date") or "", r.get("note") or "")) if r.get("rev") else \
            "Ingen hentet endnu."
        label(c, txt, 10, fg=MUTED).pack(anchor="w", pady=(4, 8))
        st = tk.StringVar()
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x")

        def check_now():
            st.set("Tjekker ...")
            self.run_bg(lambda: sync.check(), lambda ok, err: (
                st.set("Fejl: %s" % err if err else (ok or "Du har allerede de nyeste.")),
                self.reload_after_sync() if ok else None))
        button(row, "Tjek for nye nu", check_now).pack(side="left")
        tk.Label(row, textvariable=st, fg=MUTED, bg=CARD, font=("Segoe UI", 10)).pack(side="left", padx=10)
        if os.path.exists(R.USER_DB):
            w = tk.Frame(c, bg=CARD)
            w.pack(fill="x", pady=(10, 0))
            label(w, "Du har dine egne ændringer af sets/items. De bruges i stedet for den fælles liste "
                  "(dine ikoner bruges altid).", 10, fg=WARN, wraplength=700, justify="left").pack(anchor="w")
            button(w, "Brug den fælles liste (slet mine set-ændringer)", self.use_shared, "danger").pack(anchor="w", pady=6)

        # -- udgiver
        c = tk.Frame(box, bg=CARD, padx=16, pady=12)
        c.pack(fill="x", pady=8, padx=(0, 8))
        label(c, "Udgiver (kun den, der laver rettelser til alle)", 12, True).pack(anchor="w")
        repo, _ = sync.source()
        if not repo:
            label(c, "Deling virker kun i den udgave, der er hentet fra GitHub (RobRunGem.zip).", 10, fg=MUTED).pack(anchor="w", pady=4)
            return
        if not sync.publisher_token():
            label(c, "Lav en udgiver-nøgle på GitHub (som læse-nøglen, men med Contents: Read and write), "
                  "og indsæt den her. Den gemmes kun på denne PC.", 10, fg=MUTED, wraplength=700,
                  justify="left").pack(anchor="w", pady=4)
            tv = tk.StringVar()
            row = tk.Frame(c, bg=CARD)
            row.pack(fill="x", pady=4)
            e = tk.Entry(row, textvariable=tv, show="•", width=50, bg="#15171b", fg=FG, insertbackground=FG,
                         relief="flat")
            e.pack(side="left", ipady=3)

            def save_tok():
                if len(tv.get().strip()) < 20:
                    messagebox.showwarning("Udgiver-nøgle", "Det ligner ikke en nøgle.", parent=self.root)
                    return
                sync.save_publisher_token(tv.get())
                self.status.set("Udgiver-nøgle gemt på denne PC.")
                self.show("share")
            button(row, "Gem nøgle", save_tok, "main").pack(side="left", padx=8)
            return
        data, n_icons, n_sets, n_items = sync.build_package()
        label(c, "Det, der deles: %d sets, %d items og %d egne ikoner (%d kB)." % (n_sets, n_items, n_icons,
              len(data) // 1024), 10, fg=MUTED).pack(anchor="w", pady=(4, 6))
        note = tk.StringVar()
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x")
        label(row, "Note (valgfri):").pack(side="left")
        search_entry(row, note, 44).pack(side="left", padx=6, ipady=3)
        st2 = tk.StringVar()

        def publish():
            if not messagebox.askyesno("Del med alle", "Del dine rettelser med alle, der har programmet?",
                                       parent=self.root):
                return
            st2.set("Deler ...")
            self.run_bg(lambda: sync.publish(note.get().strip()), lambda ok, err: (
                st2.set("Fejl: %s" % err if err else "Delt som nr. %s. Alle får det inden for 10 minutter." % ok["rev"]),
                self.status.set("Delt med alle.") if ok else None))
        row2 = tk.Frame(c, bg=CARD)
        row2.pack(fill="x", pady=(10, 0))
        button(row2, "Del mine rettelser med alle", publish, "main").pack(side="left")
        tk.Label(row2, textvariable=st2, fg=MUTED, bg=CARD, font=("Segoe UI", 10), wraplength=500,
                 justify="left").pack(side="left", padx=10)

        def forget():
            if messagebox.askyesno("Fjern nøgle", "Fjern udgiver-nøglen fra denne PC?", parent=self.root):
                sync.remove_publisher_token()
                self.show("share")
        button(c, "Fjern udgiver-nøgle fra denne PC", forget, "danger").pack(anchor="w", pady=(12, 0))

    def reload_after_sync(self):
        self.db.clear()
        self.db.update(R.load_db())
        self.icons.reload()

    def use_shared(self):
        if not messagebox.askyesno("Brug fælles liste", "Slet dine egne ændringer af sets/items og brug den fælles "
                                   "liste?\n(Dine egne ikoner beholdes.)", parent=self.root):
            return
        try:
            os.remove(R.USER_DB)
        except OSError:
            pass
        self.reload_after_sync()
        self.status.set("Bruger nu den fælles liste.")
        self.show("share")


# ---------------------------------------------------------------- dialoger
class Dialog(tk.Toplevel):
    def __init__(self, menu, title, size="620x640"):
        super().__init__(menu.root, bg=BG)
        self.menu, self.db = menu, menu.db
        self.title(title)
        self.geometry(size + "+%d+%d" % (menu.root.winfo_rootx() + 60, menu.root.winfo_rooty() + 30))
        self.transient(menu.root)
        self.grab_set()
        label(self, title, 16, True).pack(anchor="w", padx=20, pady=(16, 8))

    def field(self, text, var, width=40):
        f = tk.Frame(self, bg=BG)
        f.pack(fill="x", padx=20, pady=4)
        label(f, text, width=14, anchor="w").pack(side="left")
        e = search_entry(f, var, width)
        e.pack(side="left", ipady=3, fill="x", expand=True)
        return e

    def checklist(self, entries, checked, height=300):
        """Søgbar liste med flueben. entries: [(nøgle, tekst, foto)] -> dict nøgle->BooleanVar."""
        f = tk.Frame(self, bg=BG)
        f.pack(fill="both", expand=True, padx=20, pady=6)
        q = tk.StringVar()
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        label(top, "Søg:").pack(side="left")
        search_entry(top, q, 30).pack(side="left", padx=6, ipady=2)
        sc = Scroll(f, bg=PANEL)
        sc.pack(fill="both", expand=True, pady=(6, 0))
        vars_ = {k: tk.BooleanVar(value=k in checked) for k, _, _ in entries}

        def fill(*_):
            sc.clear()
            s_ = q.get().strip().lower()
            for k, text, ph in entries:
                if s_ and s_ not in text.lower() and not vars_[k].get():
                    continue
                r = tk.Frame(sc.inner, bg=PANEL)
                r.pack(fill="x", pady=1)
                tk.Checkbutton(r, variable=vars_[k], bg=PANEL, activebackground=PANEL,
                               selectcolor="white").pack(side="left")
                if ph:
                    tk.Label(r, image=ph, bg=PANEL).pack(side="left", padx=4)
                label(r, text, 10, bg=PANEL).pack(side="left", padx=4)
        q.trace_add("write", fill)
        fill()
        return vars_

    def buttons(self, ok_text, ok, extra=None):
        b = tk.Frame(self, bg=BG)
        b.pack(fill="x", padx=20, pady=14)
        button(b, ok_text, ok, "main").pack(side="right")
        button(b, "Annuller", self.destroy).pack(side="right", padx=8)
        if extra:
            button(b, extra[0], extra[1], "danger").pack(side="left")


class ItemDialog(Dialog):
    """Nyt item eller ret et item: navn, sets, (ikon fra skærmbillede)."""

    def __init__(self, menu, it):
        super().__init__(menu, "Ret item" if it else "Nyt item")
        self.it = it
        self.name = tk.StringVar(value=it["name"] if it else "")
        e = self.field("Navn:", self.name)
        self.rar = tk.StringVar(value=(menu.icons.rarity_of(it) if it else None) or "")
        rf = tk.Frame(self, bg=BG)
        rf.pack(fill="x", padx=20, pady=4)
        label(rf, "Farve:", width=14, anchor="w").pack(side="left")
        for key, (txt, col) in [("", ("Ingen", MUTED))] + list(RARITY.items()):
            tk.Radiobutton(rf, text=txt, value=key, variable=self.rar, bg=BG, fg=FG, selectcolor=col if key else PANEL,
                           activebackground=BG, activeforeground=FG, indicatoron=False, relief="flat",
                           padx=8, pady=2, highlightthickness=2, highlightbackground=col if key else BG,
                           bd=0).pack(side="left", padx=2)
        label(self, "Hvilke sets er det med i?", 11, True).pack(anchor="w", padx=20, pady=(10, 0))
        cur = set(it["sets"]) if it else set()
        entries = [(s["id"], "%s:  %s" % (set_short(self.db, s["id"]), s["name"]), None)
                   for s in sorted(self.db["sets"], key=lambda s: s["id"] not in cur)]
        self.vars = self.checklist(entries, cur)
        ic = tk.Frame(self, bg=BG)
        ic.pack(fill="x", padx=20, pady=(8, 0))
        if it:
            tk.Label(ic, image=menu.icons.photo(it, 44, BG), bg=BG).pack(side="left")
        label(ic, "Ikon:", 10, fg=MUTED).pack(side="left", padx=8)
        button(ic, "klik på det i videoen", self.pick_video, "main").pack(side="left")
        button(ic, "vælg skærmbillede ...", self.pick_shot).pack(side="left", padx=6)
        extra = ("Slet item", self.delete) if it else None
        self.buttons("Gem", self.ok, extra)
        e.focus_set()

    def _store(self):
        name = self.name.get().strip()
        if not name:
            messagebox.showwarning("Item", "Skriv et navn.", parent=self)
            return None
        if any(i["name"].lower() == name.lower() and i is not self.it for i in self.db["items"]):
            messagebox.showwarning("Item", "Der findes allerede et item med det navn.", parent=self)
            return None
        it = self.it
        if it is None:
            it = {"slug": new_slug(self.db, name), "name": name, "icon": None, "icon_url": None, "sets": []}
            self.db["items"].append(it)
            self.it = it
        it["name"] = name
        it["rarity"] = self.rar.get() or "none"
        chosen = {sid for sid, v in self.vars.items() if v.get()}
        for st in self.db["sets"]:
            has = any(e["slug"] == it["slug"] for e in st["items"])
            if st["id"] in chosen and not has:
                st["items"].append({"slug": it["slug"], "qty": 1})
            elif st["id"] not in chosen and has:
                st["items"] = [e for e in st["items"] if e["slug"] != it["slug"]]
        self.menu.save("Gemt: %s." % name)
        return it

    def ok(self):
        if self._store():
            self.destroy()
            self.menu.show(self.menu.page)

    def pick_video(self):
        it = self._store()
        if it:
            self.destroy()
            self.menu.learn(it)

    def pick_shot(self):
        it = self._store()
        if it:
            self.destroy()
            ScreenshotDialog(self.menu, preset=it["slug"])

    def delete(self):
        if not messagebox.askyesno("Slet item", "Slet %s og fjern det fra alle sets?" % self.it["name"], parent=self):
            return
        slug = self.it["slug"]
        self.db["items"] = [i for i in self.db["items"] if i["slug"] != slug]
        for st in self.db["sets"]:
            st["items"] = [e for e in st["items"] if e["slug"] != slug]
        for c in R.load_user_icons():
            if c["slug"] == slug:
                R.remove_user_icon(c["file"])
        self.menu.icons.reload()
        self.menu.save("Slettet: %s." % self.it["name"])
        self.destroy()
        self.menu.show(self.menu.page)


class SetDialog(Dialog):
    """Nyt set eller ret et set: navn, kasse, værdi, items (med antal)."""

    def __init__(self, menu, st):
        super().__init__(menu, "Ret set" if st else "Nyt set", "640x720")
        self.st = st
        self.name = tk.StringVar(value=st["name"] if st else "")
        self.field("Navn:", self.name).focus_set()
        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=20, pady=4)
        label(row, "Kasse:", width=14, anchor="w").pack(side="left")
        self.kind = tk.StringVar(value=KIND.get(st["crate"], "Basis") if st else "Basis")
        for k in ("Basis", "Rare", "Unique"):
            tk.Radiobutton(row, text=k, variable=self.kind, value=k, bg=BG, fg=FG, selectcolor=PANEL,
                           activebackground=BG, activeforeground=FG, command=self.kind_changed).pack(side="left", padx=4)
        self.value = tk.StringVar(value=str(st.get("crate_value", 50000)) if st else "50000")
        self.field("Værdi ($):", self.value, 14)
        label(self, "Items i sættet (sæt flueben):", 11, True).pack(anchor="w", padx=20, pady=(10, 0))
        cur = {e["slug"] for e in st["items"]} if st else set()
        items = sorted(self.db["items"], key=lambda i: (i["slug"] not in cur, i["name"].lower()))  # valgte øverst
        entries = [(i["slug"], i["name"], menu.icons.photo(i, 28, PANEL)) for i in items]
        self.qty = {e["slug"]: e.get("qty", 1) for e in st["items"]} if st else {}
        self.vars = self.checklist(entries, cur)
        tip = tk.Frame(self, bg=BG)
        tip.pack(fill="x", padx=20)
        label(tip, "Mangler et item på listen? Opret det først under Items -> Nyt item.", 9, fg=MUTED).pack(side="left")
        button(tip, "Antal ...", self.set_qty).pack(side="right")
        extra = ("Slet set", self.delete) if st else None
        self.buttons("Gem", self.ok, extra)

    def forget_disabled(self, sid):
        """Et nyt set kan faa samme nummer som et, der er slettet, og maa ikke arve dets fravalg."""
        off = self.menu.cfg.get("disabled_sets", [])
        if sid in off:
            self.menu.cfg["disabled_sets"] = [i for i in off if i != sid]
            save_cfg(self.menu.cfg)

    def kind_changed(self):
        default = {"Basis": 50000, "Rare": 150000, "Unique": 500000}[self.kind.get()]
        if self.value.get().strip() in ("", "50000", "150000", "500000"):
            self.value.set(str(default))

    def set_qty(self):
        chosen = [s for s, v in self.vars.items() if v.get()]
        if not chosen:
            messagebox.showinfo("Antal", "Sæt flueben ved et item først.", parent=self)
            return
        for slug in chosen:
            n = simpledialog.askinteger("Antal", "Hvor mange %s skal der bruges?" % item_name(self.db, slug),
                                        initialvalue=self.qty.get(slug, 1), minvalue=1, maxvalue=999, parent=self)
            if n:
                self.qty[slug] = n

    def ok(self):
        chosen = [s for s, v in self.vars.items() if v.get()]
        try:
            value = int(self.value.get().replace(".", "").replace(",", "").strip() or 0)
        except ValueError:
            messagebox.showwarning("Set", "Værdien skal være et tal.", parent=self)
            return
        name = self.name.get().strip() or " + ".join(item_name(self.db, s) for s in chosen) or "Nyt set"
        st = self.st
        if st is None:
            st = {"id": max([s["id"] for s in self.db["sets"]] + [-1]) + 1, "items": []}
            self.db["sets"].append(st)
            self.forget_disabled(st["id"])
        rev = {k: c for c, k in CRATES}
        st["name"], st["crate"], st["crate_value"] = name, rev[self.kind.get()], value
        old = [e["slug"] for e in st["items"] if e["slug"] in chosen]
        st["items"] = [{"slug": s, "qty": self.qty.get(s, 1)} for s in old + [s for s in chosen if s not in old]]
        self.menu.save("Gemt: %s." % name)
        self.destroy()
        self.menu.show(self.menu.page)

    def delete(self):
        if messagebox.askyesno("Slet set", "Slet sættet?\n%s" % self.st["name"], parent=self):
            self.db["sets"] = [s for s in self.db["sets"] if s is not self.st]
            self.forget_disabled(self.st["id"])
            self.menu.save("Set slettet.")
            self.destroy()
            self.menu.show(self.menu.page)


class ScreenshotDialog(Dialog):
    """Lær et ikon fra et skærmbillede: vælg billede, klik på feltet, vælg item."""

    def __init__(self, menu, preset=None):
        path = filedialog.askopenfilename(parent=menu.root, title="Vælg et skærmbillede af din vault",
                                          initialdir=os.path.join(os.path.expanduser("~"), "Pictures"),
                                          filetypes=[("Billeder", "*.png *.jpg *.jpeg *.bmp"), ("Alle filer", "*.*")])
        if not path:
            return
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            messagebox.showerror("Skærmbillede", "Kunne ikke åbne billedet.", parent=menu.root)
            return
        if img.shape[1] >= 2 * img.shape[0] * 16 / 9 * 0.95:    # to skærme i ét billede: brug venstre
            img = img[:, :img.shape[1] // 2]
        tiles, sc = [], None
        for s in (img.shape[0] / 1080.0, 1.0):
            tiles = R.find_tiles(img, x_range=(0, img.shape[1]), sc=s)
            if tiles:
                sc = s
                break
        if not tiles:
            messagebox.showwarning("Skærmbillede", "Jeg kunne ikke finde nogen felter i billedet.\n"
                                   "Tag billedet i fuld størrelse, mens vaulten er åben.", parent=menu.root)
            return
        super().__init__(menu, "Klik på det felt, du vil lære programmet", "1100x760")
        self.img, self.tiles, self.sc, self.preset = img, tiles, sc, preset
        label(self, "Felterne er markeret med gult. Klik på det, du vil lære programmet.", 10, fg=MUTED).pack(anchor="w", padx=20)
        H, W = img.shape[:2]
        self.k = min(1060 / W, 600 / H, 1.0)
        view = cv2.resize(img, (int(W * self.k), int(H * self.k)), interpolation=cv2.INTER_AREA)
        for (x, y, w, h) in tiles:
            cv2.rectangle(view, (int(x * self.k), int(y * self.k)), (int((x + w) * self.k), int((y + h) * self.k)),
                          (74, 184, 242), 2)
        ok, png = cv2.imencode(".png", view)
        self.photo = tk.PhotoImage(data=base64.b64encode(png.tobytes()).decode())
        cv_ = tk.Canvas(self, width=view.shape[1], height=view.shape[0], bg=BG, highlightthickness=0, cursor="hand2")
        cv_.pack(padx=20, pady=8)
        cv_.create_image(0, 0, image=self.photo, anchor="nw")
        cv_.bind("<Button-1>", self.click)
        self.buttons("Luk", self.destroy)

    def click(self, e):
        fx, fy = e.x / self.k, e.y / self.k
        t = next((t for t in self.tiles if t[0] <= fx < t[0] + t[2] and t[1] <= fy < t[1] + t[3]), None)
        if not t:
            return
        res = R.cut_icon(self.img, t, int(1080 * self.sc))
        if res is None:
            messagebox.showwarning("Ikon", "Der er intet ikon i det felt.", parent=self)
            return
        slug = self.preset or pick_item_visual(self, self.menu, res[0])
        if not slug:
            return
        R.add_user_icon(res[0], slug, res[1], "skærmbillede")
        self.menu.icons.reload()
        self.menu.status.set("Ikon gemt for %s." % (
            "'marker aldrig'" if slug.startswith("_") else item_name(self.db, slug)))
        if self.preset:
            self.destroy()
            self.menu.show(self.menu.page)
        else:
            messagebox.showinfo("Ikon", "Gemt. Klik på et andet felt, eller luk vinduet.", parent=self)


def pick_item_visual(parent, menu, icon_bgra):
    """Vælg hvilket item et ikon er (søgbar liste med billeder). Returnerer slug, '_ikke_collectable' eller None."""
    w = tk.Toplevel(parent, bg=BG)
    w.title("Hvad er det?")
    w.geometry("560x620+%d+%d" % (parent.winfo_rootx() + 40, parent.winfo_rooty() + 30))
    w.transient(parent)
    w.grab_set()
    top = tk.Frame(w, bg=BG)
    top.pack(fill="x", padx=16, pady=12)
    ok, png = cv2.imencode(".png", cv2.resize(icon_bgra, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST))
    ph = tk.PhotoImage(data=base64.b64encode(png.tobytes()).decode())
    tk.Label(top, image=ph, bg=BG).pack(side="left")
    label(top, "Hvad er det her?", 14, True).pack(side="left", padx=12)
    q = tk.StringVar()
    e = search_entry(w, q, 40)
    e.pack(fill="x", padx=16, ipady=4)
    sc = Scroll(w, bg=PANEL)
    sc.pack(fill="both", expand=True, padx=16, pady=8)
    out = [None]

    def pick(slug):
        out[0] = slug
        w.destroy()

    def fill(*_):
        sc.clear()
        s_ = q.get().strip().lower()
        for it in sorted(menu.db["items"], key=lambda i: i["name"].lower()):
            if s_ and s_ not in it["name"].lower():
                continue
            r = tk.Frame(sc.inner, bg=PANEL, cursor="hand2")
            r.pack(fill="x", pady=1)
            a = tk.Label(r, image=menu.icons.photo(it, 32, PANEL), bg=PANEL)
            a.pack(side="left", padx=4)
            b = label(r, it["name"] + ("" if it["sets"] else "   (ikke i et set)"), 10, bg=PANEL)
            b.pack(side="left", padx=6)
            for wd in (r, a, b):
                wd.bind("<Button-1>", lambda ev, s=it["slug"]: pick(s))
    q.trace_add("write", fill)
    fill()
    bar = tk.Frame(w, bg=BG)
    bar.pack(fill="x", padx=16, pady=(0, 12))
    button(bar, "Ikke collectable (marker aldrig)", lambda: pick("_ikke_collectable")).pack(side="left")
    button(bar, "Annuller", w.destroy).pack(side="right")
    e.focus_set()
    parent.wait_window(w)
    return out[0]


def main(start="sets", select_item=None):
    root = tk.Tk()
    try:
        ttk.Style(root).theme_use("clam")
    except Exception:
        pass
    Menu(root, start=start, select_item=select_item)
    root.mainloop()


if __name__ == "__main__":
    args = sys.argv[1:]
    main(start=args[0] if args else "sets", select_item=args[1] if len(args) > 1 else None)
