"""Genkender Rob Run collectable-items i et skærmbillede.

Læser KUN et billede (numpy/BGR). Rører ikke spillet, dets filer eller hukommelse.
"""
import json, os
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
import sys as _sys
_sys.path.insert(0, HERE)
import paths  # noqa: E402
DATA = paths.DATA

ICON_SCALE_1080P = 0.5   # MetaForge-ikoner vises i 50 % størrelse ved 1080p
COARSE = 0.5             # grov søgning på halv opløsning
COARSE_THR = 0.5
FINE_THR = 0.80
WIKI_SCALE_1080P = 0.5   # ROB RUN Wiki-ikoner (128 px) ved 1080p


# Farven i bunden af et felt i spillet (BGR). Toppen er altid moerkegraa.
RARITY_BGR = {"Common": (88, 90, 90), "Uncommon": (38, 110, 47), "Epic": (138, 57, 116),
              "Legendary": (28, 150, 179), "Exotic": (42, 42, 143)}


def _hist(bgr, mask):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h = cv2.calcHist([hsv], [0, 1, 2], mask, [12, 4, 4], [0, 180, 0, 256, 0, 256])
    return cv2.normalize(h, h).flatten()


# Dine egne rettelser (fra editoren / klik paa et felt). Ligger i sin egen mappe,
# saa de overlever naar du pakker en ny version ud ovenpaa.
USER = paths.USER
USER_DB = os.path.join(USER, "collections.json")
USER_ICONS = os.path.join(USER, "ikoner")
USER_ICONS_JSON = os.path.join(USER_ICONS, "ikoner.json")
SHARED = paths.SHARED
SHARED_DB = os.path.join(SHARED, "collections.json")
SHARED_ICONS = os.path.join(SHARED, "ikoner")
SHARED_ICONS_JSON = os.path.join(SHARED_ICONS, "ikoner.json")


def load_db(data_dir=DATA):
    """Sets og items: dine egne rettelser, ellers den faelles liste fra udgiveren, ellers standardlisten."""
    p = next((q for q in (USER_DB, SHARED_DB) if os.path.exists(q)), os.path.join(data_dir, "collections.json"))
    return json.load(open(p, encoding="utf-8"))


def save_user_db(db):
    """Gemmer sets/items i mine_rettelser. Items' "sets" udledes af sets-listen."""
    os.makedirs(USER, exist_ok=True)
    members = {}
    for st in db["sets"]:
        for e in st["items"]:
            members.setdefault(e["slug"], []).append(st["id"])
    for it in db["items"]:
        it["sets"] = sorted(set(members.get(it["slug"], [])))
    paths.write_json(USER_DB, db, indent=1)


def load_user_icons():
    try:
        return json.load(open(USER_ICONS_JSON, encoding="utf-8"))
    except Exception:
        return []


def load_shared_icons():
    try:
        return json.load(open(SHARED_ICONS_JSON, encoding="utf-8"))
    except Exception:
        return []


def save_user_icons(lst):
    os.makedirs(USER_ICONS, exist_ok=True)
    paths.write_json(USER_ICONS_JSON, lst, indent=1)


def add_user_icon(icon_bgra, slug, scale_1080p, note=""):
    """Gemmer et nyt ikon (klippet fra skaermen) for et item. slug der starter med "_" = marker aldrig."""
    import time as _t
    os.makedirs(USER_ICONS, exist_ok=True)
    lst = load_user_icons()
    fn = "%s__%d.png" % (slug.strip("_") or "ikon", int(_t.time() * 1000))
    cv2.imwrite(os.path.join(USER_ICONS, fn), icon_bgra)
    lst.append({"slug": slug, "file": fn, "scale_1080p": scale_1080p, "source": note,
                "added": _t.strftime("%Y-%m-%d %H:%M")})
    save_user_icons(lst)
    return fn


def remove_user_icon(fn):
    lst = [c for c in load_user_icons() if c["file"] != fn]
    save_user_icons(lst)
    try:
        os.remove(os.path.join(USER_ICONS, fn))
    except OSError:
        pass


class Recognizer:
    def __init__(self, data_dir=DATA, enabled_sets=None, only_keep=False):
        """only_keep: genkend kun collectables og egne ikoner (live-programmet). Så læses de ca. 370
        wiki-ikoner slet ikke, og programmet starter hurtigere."""
        self.only_keep = only_keep
        self.db = load_db(data_dir)
        self._item_sets = {it["slug"]: it["sets"] for it in self.db["items"]}
        self.sets = {s["id"]: s for s in self.db["sets"]}
        if enabled_sets is None:
            enabled_sets = list(self.sets)
        self.enabled_sets = set(enabled_sets)
        self.items = []   # (item, billede med alpha, skala ved 1080p)
        for it in self.db["items"]:
            if not it.get("icon"):
                continue      # nyt item uden MetaForge-ikon (har kun egne ikoner)
            ic = cv2.imread(os.path.join(data_dir, "icons", it["icon"] + ".webp"), cv2.IMREAD_UNCHANGED)
            if ic is None:
                continue
            self.items.append((it, ic, ICON_SCALE_1080P))
        # Egne ikoner klippet fra rigtige screenshots (nyere grafik end MetaForge)
        by_slug = {it["slug"]: it for it in self.db["items"]}
        cdir = os.path.join(data_dir, "custom_icons")
        cfile = os.path.join(cdir, "custom_icons.json")
        customs = []
        if os.path.exists(cfile):
            customs += [(cdir, c) for c in json.load(open(cfile, encoding="utf-8"))]
        customs += [(SHARED_ICONS, dict(c, _user=True)) for c in load_shared_icons()]
        customs += [(USER_ICONS, dict(c, _user=True)) for c in load_user_icons()]
        if True:
            for cdir_, c in customs:
                ic = cv2.imread(os.path.join(cdir_, c["file"]), cv2.IMREAD_UNCHANGED)
                if ic is None:
                    continue
                if c["slug"] not in by_slug:   # fx "_cash": genkendes, men ignoreres
                    if not c["slug"].startswith("_"):
                        continue
                    by_slug[c["slug"]] = {"slug": c["slug"], "name": c.get("name") or c["slug"].strip("_"),
                                          "sets": [], "action": "protect"}
                if ic.shape[2] == 3:
                    ic = np.dstack([ic, np.full(ic.shape[:2], 255, np.uint8)])
                it_ = by_slug[c["slug"]]
                if c.get("_user"):
                    it_ = dict(it_, _user=True)   # dine egne rettelser vinder ved lige score
                self.items.append((it_, ic, c.get("scale_1080p", 1.0)))
        # Alle andre items (ROB RUN Wiki) med handling: "sell" eller "protect"
        afile = os.path.join(data_dir, "item_actions.json")
        self.actions = json.load(open(afile, encoding="utf-8")) if os.path.exists(afile) else {}
        coll_icons = {it["icon"] for it in self.db["items"]}
        for it in self.db["items"]:
            it["action"] = self.actions.get(it["icon"], {}).get("action", "sell")
        wdir = os.path.join(data_dir, "wiki_icons")
        for wid, a in ({} if only_keep else self.actions).items():
            if wid in coll_icons:
                continue
            ic = cv2.imread(os.path.join(wdir, a["icon"]), cv2.IMREAD_UNCHANGED)
            if ic is None or ic.ndim != 3 or ic.shape[2] != 4:
                continue
            ys, xs = np.where(ic[:, :, 3] > 128)
            if len(xs) < 50:
                continue
            ic = ic[ys.min():ys.max() + 1, xs.min():xs.max() + 1]   # skær tom kant fra
            self.items.append(({"slug": "wiki:" + wid, "name": a["name"], "sets": [],
                                "action": a["action"], "category": a["category"]}, ic, WIKI_SCALE_1080P))
        self._cache_h = None

    def item_sets(self, slug):
        return self._item_sets.get(slug, [])

    def set_label(self, sid):
        s = self.sets[sid]
        kind = {"Unique Collection Crate": "Unique", "Rare Collection Crate": "Rare"}.get(s["crate"], "Basis")
        n = sum(1 for o in self.db["sets"] if o["crate"] == s["crate"] and o["id"] <= sid)
        return f"{kind} #{n} (${s['crate_value']:,})".replace(",", ".")

    def _prepare(self, screen_h):
        if self._cache_h == screen_h:
            return
        self.tpl = []
        for it, ic, base in self.items:
            if it["slug"].startswith("wiki:"):
                continue
            s = base * screen_h / 1080.0
            full = cv2.resize(ic, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            small = cv2.resize(ic, None, fx=s * COARSE, fy=s * COARSE, interpolation=cv2.INTER_AREA)
            self.tpl.append((it,
                             full[:, :, :3].copy(), (full[:, :, 3] > 128).astype(np.uint8),
                             small[:, :, :3].copy(), (small[:, :, 3] > 128).astype(np.uint8)))
        self._cache_h = screen_h

    def _wiki_prepared(self):
        if getattr(self, "_wiki", None) is None:
            self._wiki = []
            for it, ic, base in self.items:
                if not it["slug"].startswith("wiki:"):
                    continue
                hist = _hist(ic[:, :, :3], (ic[:, :, 3] > 128).astype(np.uint8))
                self._wiki.append((it, ic, hist))
        return self._wiki

    def find_in_tiles(self, img, tiles, top_k=160):
        """Hurtig version: matcher kun inde i de fundne felter."""
        H, W = img.shape[:2]
        self._prepare(H)
        wiki = self._wiki_prepared()
        sc = H / 1080.0
        out = []
        for (x, y, w, h) in tiles:
            x0, y0 = max(x - 4, 0), max(y - 4, 0)
            crop = img[y0:min(y + h + 4, H), x0:min(x + w + 4, W)]
            best = None

            def consider(it, ft, fm):
                nonlocal best
                if ft.shape[0] > crop.shape[0] or ft.shape[1] > crop.shape[1] or ft.shape[0] < 8:
                    return
                r = cv2.matchTemplate(crop, ft, cv2.TM_CCOEFF_NORMED, mask=fm)
                r[~np.isfinite(r)] = -1
                _, mx, _, loc = cv2.minMaxLoc(r)
                if mx >= FINE_THR and (best is None or mx > best["score"]):
                    best = {"slug": it["slug"], "name": it["name"], "score": float(mx),
                            "box": (x0 + loc[0], y0 + loc[1], ft.shape[1], ft.shape[0]),
                            "sets": [s for s in it["sets"] if s in self.enabled_sets],
                            "action": it.get("action", "sell")}

            # 1) collection-items + egne ikoner (faste skalaer)
            for it, ft, fm, st, sm in self.tpl:
                if it["slug"].startswith("wiki:"):
                    continue
                consider(it, ft, fm)
            # 2) alle andre items fra wikien: skaler så ikonet passer i feltet
            if best is None or best["score"] < 0.9:
                th = _hist(crop, None)
                cands = sorted(wiki, key=lambda e: -cv2.compareHist(th, e[2], cv2.HISTCMP_CORREL))[:top_k]
                inner_w, inner_h = w - 8 * sc, h - 8 * sc
                for it, ic, _ in cands:
                    fit = min(inner_w / ic.shape[1], inner_h / ic.shape[0])
                    for k in (0.80, 0.87, 0.94):
                        t = cv2.resize(ic, None, fx=fit * k, fy=fit * k, interpolation=cv2.INTER_AREA)
                        consider(it, t[:, :, :3], (t[:, :, 3] > 128).astype(np.uint8))
            if best:
                best["keep"] = bool(best["sets"])
                best["ignore"] = best["action"] == "protect"
                out.append(best)
        return out

    # ---------- hurtig genkendelse pr. felt (bruges af live-programmet) ----------
    @staticmethod
    def tile_class(w, h, sc=1.0):
        return (max(1, round((w / sc + 8) / 76)), max(1, round((h / sc + 2) / 76)))

    def prepare_fast(self, screen_h):
        """Bygger skabeloner for de almindelige feltstørrelser (resten bygges ved behov)."""
        if getattr(self, "_fast_h", None) == screen_h:
            return
        self._prepare(screen_h)
        self._classes = {}
        self._fast_h = screen_h
        for c in [(1, 1), (2, 1), (1, 2), (2, 2)]:
            self._build_class(c)

    def _build_class(self, c):
        import threading
        if not hasattr(self, "_build_lock"):
            self._build_lock = threading.Lock()
        with self._build_lock:
            if c in self._classes:
                return self._classes[c]
            sc = self._fast_h / 1080.0
            cw, ch = (c[0] * 76 - 8) * sc, (c[1] * 76 - 2) * sc
            groups = []   # pr. item: liste af (it, skabelon, maske) i flere størrelser
            screen = []   # (gruppe-nr, lille grå skabelon) til hurtig forsortering
            for it, ft, fm, st, sm in self.tpl:
                if ft.shape[0] <= ch + 8 * sc and ft.shape[1] <= cw + 8 * sc:
                    groups.append([(it, ft, fm)])
                    screen.append((len(groups) - 1, ft, fm, it.get("rarity")))
            for it, ic, _ in ([] if self.only_keep else self._wiki_prepared()):
                fit = min((cw - 8 * sc) / ic.shape[1], (ch - 8 * sc) / ic.shape[0])
                g = []
                for k in (0.62, 0.70, 0.76, 0.80, 0.84, 0.87, 0.90, 0.94):
                    t = cv2.resize(ic, None, fx=fit * k, fy=fit * k, interpolation=cv2.INTER_AREA)
                    if t.shape[0] < 8 or t.shape[1] < 8:
                        continue
                    g.append((it, t[:, :, :3].copy(), (t[:, :, 3] > 128).astype(np.uint8)))
                if not g:
                    continue
                groups.append(g)
                for k_i in (1, 4, 6):   # forsortér kun med 3 størrelser
                    if k_i < len(g):
                        screen.append((len(groups) - 1, g[k_i][1], g[k_i][2], None))
            small = []
            for gi, ft, fm, rarity in screen:
                backs = [np.full_like(ft, 45)]
                if rarity in RARITY_BGR:
                    # moerke ikoner paa en lys (fx guld) baggrund ligner ikke sig selv paa graat: proev ogsaa
                    # med feltets rigtige farveovergang bag ikonet, som ligger midt i feltet
                    t = ((np.arange(ft.shape[0]) + max(0.0, (ch - ft.shape[0]) / 2)) / ch)[:, None, None] ** 1.3
                    row = TILE_GREY * (1 - t) + np.array(RARITY_BGR[rarity]) * t
                    backs.append(np.broadcast_to(row, ft.shape).astype(np.uint8))
                for back in backs:
                    gimg = cv2.cvtColor(np.where(fm[:, :, None] > 0, ft, back), cv2.COLOR_BGR2GRAY)
                    small.append((gi, cv2.resize(gimg, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)))
            self._classes[c] = (groups, small)
            return self._classes[c]

    def recognize_tile(self, img, tile, top=12):
        """Genkender ét felt: hurtig grå forsortering på halv opløsning, derefter præcis farvetjek."""
        H, W = img.shape[:2]
        self.prepare_fast(H)
        sc = H / 1080.0
        x, y, w, h = tile
        c = self.tile_class(w, h, sc)
        groups, small = self._classes.get(c) or self._build_class((min(c[0], 6), min(c[1], 6)))
        x0, y0 = max(x - 4, 0), max(y - 4, 0)
        crop = img[y0:min(y + h + 4, H), x0:min(x + w + 4, W)]
        clean = _clean_digits(crop, x - x0, y - y0, w, h)
        crops = (crop,) if clean is crop else (crop, clean)   # både med og uden stak-tal
        gs = cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), None, fx=0.5, fy=0.5,
                        interpolation=cv2.INTER_AREA)
        gscore = {}
        for gi, g in small:
            if g.shape[0] <= gs.shape[0] and g.shape[1] <= gs.shape[1]:
                _, v, _, at = cv2.minMaxLoc(cv2.matchTemplate(gs, g, cv2.TM_CCOEFF_NORMED))
                if v > gscore.get(gi, (-1,))[0]:
                    gscore[gi] = (v, at)
        best = None
        best_grey = 0.0
        for n, gi in enumerate(sorted(gscore, key=lambda k: -gscore[k][0])[:top]):
            grey = gscore[gi][0]
            # Det rigtige item ligger foerst i forsorteringen (>= 0,69 i alle tests). Stop derfor, naar der er
            # et sikkert svar, og resten ligner klart mindre, eller naar intet ligner.
            if (best and best["score"] >= 0.88 and grey < best_grey - 0.15) or (n >= 3 and grey < 0.4):
                break
            for it, ft, fm in groups[gi]:
                fh, fw = ft.shape[:2]
                if fh > crop.shape[0] or fw > crop.shape[1]:
                    continue
                wx, wy, ex, ey = 0, 0, crop.shape[1], crop.shape[0]
                if len(groups[gi]) == 1:
                    # forsorteringen har fundet stedet paa halv oploesning: led kun lige omkring det
                    ax, ay = gscore[gi][1]
                    wx, wy = max(0, 2 * ax - 3), max(0, 2 * ay - 3)
                    ex, ey = min(ex, 2 * ax + 5 + fw), min(ey, 2 * ay + 5 + fh)
                    if ex - wx < fw or ey - wy < fh:
                        wx, wy, ex, ey = 0, 0, crop.shape[1], crop.shape[0]
                mx, loc = -1, (0, 0)
                for cc in crops:
                    r = cv2.matchTemplate(cc[wy:ey, wx:ex], ft, cv2.TM_CCOEFF_NORMED, mask=fm)
                    r[~np.isfinite(r)] = -1
                    _, m2, _, l2 = cv2.minMaxLoc(r)
                    if m2 > mx:
                        mx, loc = m2, (l2[0] + wx, l2[1] + wy)
                rank = mx + (0.03 if it.get("_user") else 0.0)
                if mx >= FINE_THR and (best is None or rank > best["_rank"]):
                    best_grey = grey
                    best = {"slug": it["slug"], "name": it["name"], "score": float(mx), "_rank": rank,
                            "box": (x0 + loc[0], y0 + loc[1], ft.shape[1], ft.shape[0]),
                            "action": it.get("action", "sell")}
        if best:
            best.pop("_rank")
            best["sets"] = [s for s in self.item_sets(best["slug"]) if s in self.enabled_sets]
            best["keep"] = bool(best["sets"])
            best["ignore"] = best["action"] == "protect"
        return best

    def find(self, img):
        """img: BGR-billede af spilskærmen. Returnerer liste af fund."""
        H, W = img.shape[:2]
        self._prepare(H)
        small = cv2.resize(img, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA)
        found = []
        for it, ft, fm, st, sm in self.tpl:
            r = cv2.matchTemplate(small, st, cv2.TM_CCOEFF_NORMED, mask=sm)
            r[~np.isfinite(r)] = -1
            ys, xs = np.where(r >= COARSE_THR)
            if len(xs) == 0:
                continue
            # lokale maksima (simpel NMS)
            order = np.argsort(-r[ys, xs])
            taken = []
            for k in order[:30]:
                y, x = ys[k], xs[k]
                if any(abs(x - tx) < st.shape[1] // 2 and abs(y - ty) < st.shape[0] // 2 for tx, ty in taken):
                    continue
                taken.append((x, y))
                # fin verifikation i fuld opløsning
                cx, cy = int(x / COARSE), int(y / COARSE)
                pad = 8
                x0, y0 = max(cx - pad, 0), max(cy - pad, 0)
                x1, y1 = min(cx + ft.shape[1] + pad, W), min(cy + ft.shape[0] + pad, H)
                win = img[y0:y1, x0:x1]
                if win.shape[0] < ft.shape[0] or win.shape[1] < ft.shape[1]:
                    continue
                rf = cv2.matchTemplate(win, ft, cv2.TM_CCOEFF_NORMED, mask=fm)
                rf[~np.isfinite(rf)] = -1
                _, mx, _, loc = cv2.minMaxLoc(rf)
                if mx >= FINE_THR:
                    found.append({"slug": it["slug"], "name": it["name"], "score": float(mx),
                                  "box": (x0 + loc[0], y0 + loc[1], ft.shape[1], ft.shape[0]),
                                  "sets": [s for s in it["sets"] if s in self.enabled_sets]})
        # fjern dobbeltfund samme sted (behold højeste score)
        found.sort(key=lambda f: -f["score"])
        out = []
        for f in found:
            bx, by, bw, bh = f["box"]
            if any(abs(bx - o["box"][0]) < bw * 0.6 and abs(by - o["box"][1]) < bh * 0.6 for o in out):
                continue
            out.append(f)
        for f in out:
            f["keep"] = bool(f["sets"])
            f["ignore"] = f["slug"].startswith("_")
        return out


TILE_GREY = 38  # optagne felter starter med helt ensfarvet grå (38,38,38) i toppen


def _clean_digits(crop, ox, oy, w, h):
    """Fjerner hvide stak-tal (fx "0/10", "x3") nederst til højre, så de ikke forstyrrer ikon-matchet."""
    y1, x1 = oy + int(h * 0.55), ox + int(w * 0.35)
    sub = crop[y1:oy + h, x1:ox + w]
    if sub.size == 0:
        return crop
    m = ((sub.min(axis=2) > 185) & ((sub.max(axis=2).astype(np.int16) - sub.min(axis=2)) < 30)).astype(np.uint8) * 255
    if cv2.countNonZero(m) < 6:
        return crop
    full = np.zeros(crop.shape[:2], np.uint8)
    full[y1:oy + h, x1:ox + w] = cv2.dilate(m, np.ones((3, 3), np.uint8))
    return cv2.inpaint(crop, full, 2, cv2.INPAINT_TELEA)


def cut_icon(img, tile, screen_h=None):
    """Klipper ikonet ud af et felt med gennemsigtig baggrund (bruges til nye ikoner fra skærmen).
    Baggrunden i et felt er en lodret farveovergang, så den estimeres pr. række fra kanterne."""
    x, y, w, h = tile
    sc = (screen_h or img.shape[0]) / 1080.0
    m = max(3, int(4 * sc))
    t = img[y + m:y + h - m, x + m:x + w - m].astype(np.int16)
    edge = np.concatenate([t[:, :3], t[:, -3:]], axis=1)
    bg = np.median(edge, axis=1)[:, None, :]
    diff = np.abs(t - bg).sum(2)
    a = (diff > 30).astype(np.uint8) * 255
    a = cv2.morphologyEx(a, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    a = cv2.dilate(a, np.ones((3, 3), np.uint8))
    ys, xs = np.where(a > 0)
    if len(xs) < 40:
        return None
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    out = np.dstack([t[y0:y1, x0:x1].astype(np.uint8), a[y0:y1, x0:x1]])
    return out, 1.0 / sc   # skala ved 1080p


def _on_grid(v, base, pitch=76, tol=5):
    n = round((v - base) / pitch)
    return n >= 0 and abs(v - (base + n * pitch)) <= tol


def find_tiles(img, x_range=None, sc=None):
    """Finder optagne felter i vaulten/lageret. Returnerer (x, y, w, h). Hurtig (OpenCV).
    sc = skala i forhold til 1080p (standard: billedets hoejde / 1080)."""
    H, W = img.shape[:2]
    sc = sc or H / 1080.0
    if x_range is None:
        x_range = (int(40 * sc), min(W, int(1580 * sc)))   # lager/TRUNK + BAG (ikke EQUIPMENT)
    x0 = x_range[0]
    reg = img[:, x_range[0]:x_range[1]]
    g = cv2.inRange(reg, (TILE_GREY - 2,) * 3, (TILE_GREY + 2,) * 3)        # 255 = helt ensfarvet grå
    edge = np.zeros_like(g)
    cv2.bitwise_and(g[1:], cv2.bitwise_not(g[:-1]), dst=edge[1:])
    minw = int(50 * sc)
    # kun de faa raekker, hvor der er kanter nok til et felt (og deres naboer), behoever at blive undersoegt
    busy = cv2.reduce(edge, 1, cv2.REDUCE_SUM, dtype=cv2.CV_32S).ravel() >= 255 * (minw // 2)
    rows = np.flatnonzero(np.convolve(busy, np.ones(5), "same") > 0)
    if not len(rows):
        return []
    gap = np.flatnonzero(np.diff(rows) > 1) + 1            # raekker, der ikke er naboer, maa ikke haenge sammen
    pick = np.insert(rows, gap, -1)
    part = edge[pick]
    part[pick < 0] = 0
    n, _, stats, _ = cv2.connectedComponentsWithStats(part, connectivity=4)
    tiles = []
    for i in range(1, n):
        a, y, bw, bh = stats[i, 0], pick[stats[i, 1]], stats[i, 2], stats[i, 3]
        if bw < minw or bh > 2:
            continue
        a += x0
        b = a + bw - 1
        # find bunden: følg venstre og højre kant nedad til farven springer
        h = 0
        cols = []
        for cx in (a, a + 1, b - 1, b):
            col = img[y:min(H, y + int(320 * sc)), cx].astype(np.int16)
            d = np.abs(np.diff(col, axis=0)).sum(1)
            jumps = np.where(d > 12)[0]
            h = max(h, (jumps[0] + 1) if len(jumps) else len(col))
            cols.append(jumps + 1)
        if not _on_grid(h / sc, 74):
            # lup-ikon (og stak-tal) rører kanten nederst i feltet: brug den nederste kant, som alle fire
            # kolonner er enige om
            same = [v for v in cols[0] if v >= 50 * sc and all(np.abs(c - v).min(initial=99) <= 1 for c in cols[1:])
                    and _on_grid(v / sc, 74)]
            if same:
                h = same[0]
        if h < int(50 * sc):
            continue
        # felter har faste størrelser: 68 + 76*n bred og 74 + 76*n høj (ved 1080p)
        if not (_on_grid(bw / sc, 68) and _on_grid(h / sc, 74)):
            continue
        tiles.append((int(a), int(y), int(bw), int(h)))
    tiles.sort(key=lambda t: (t[1], t[0]))
    return tiles


def tile_from_grid(img, fx, fy, tiles, sc=None):
    """Reserve, naar feltet under musen ikke blev fundet (fx fordi spillets musemarkoer eller et
    andet lag ligger over det): brug gitteret fra et nabofelt til at regne feltet ud.
    Celler ligger med 76 px afstand (ved 1080p) og er 68 bredde x 74 hoeje. Mellem to felter er der
    en lys kant; fylder et item flere celler, fortsaetter dets baggrund i stedet hen over mellemrummet."""
    if not tiles:
        return None
    H, W = img.shape[:2]
    sc = sc or H / 1080.0
    if abs(W / H - 16 / 9) < 0.02 and not any(l * sc <= fx < r * sc and 186 * sc <= fy < 880 * sc
                                              for l, r in ((604, 1080), (1109, 1585))):
        return None               # uden for beholderen og tasken er der ingen felter at regne ud
    p, cw, ch = 76 * sc, int(round(68 * sc)), int(round(74 * sc))
    ref = min(tiles, key=lambda t: abs(t[0] + t[2] / 2 - fx) + abs(t[1] + t[3] / 2 - fy))
    if abs(ref[0] + ref[2] / 2 - fx) > 700 * sc:      # for langt vaek: nok et andet panel
        return None
    x = int(round(ref[0] + ((fx - ref[0]) // p) * p))
    y = int(round(ref[1] + ((fy - ref[1]) // p) * p))
    im = img.astype(np.int16)

    def px(yy, xx):
        if 0 <= yy < H and 0 <= xx < W:
            return im[int(yy), int(xx)]
        return None

    def same(a, b, tol):
        return a is not None and b is not None and int(np.abs(a - b).sum()) < tol

    gap = int(round(p)) - cw       # mellemrum mellem to celler (8 px ved 1080p)

    def strip_same(cells, body, tol=15):
        cells = [c for c in cells if c is not None]
        return body is not None and len(cells) > 2 and all(same(c, body, tol) for c in cells)

    def joined_x(gx, yy):         # gx = foerste pixel i mellemrummet til hoejre for en celle
        body = px(yy, gx - 3)
        return strip_same([px(yy, gx + d) for d in range(-1, gap + 3)], body)

    def joined_y(gy, xx):         # gy = foerste pixel i mellemrummet under en celle
        body = px(gy - 3, xx)
        return strip_same([px(gy + d, xx) for d in range(-1, int(round(p)) - ch + 3)], body)
    x0, y0, x1, y1 = x, y, x + cw, y + ch
    for _ in range(3):            # bredere/hoejere items: udvid til alle sider
        if joined_x(x1, y1 - 4):
            x1 += int(round(p))
        elif x0 - p >= 0 and joined_x(x0 - int(round(p)) + cw, y1 - 4):
            x0 -= int(round(p))
        else:
            break
    for _ in range(3):
        if joined_y(y1, x0 + 4):
            y1 += int(round(p))
        elif y0 - p >= 0 and joined_y(y0 - int(round(p)) + ch, x0 + 4):
            y0 -= int(round(p))
        else:
            break
    if not (x0 <= fx < x1 and y0 <= fy < y1) or x0 < 0 or y0 < 0 or x1 > W or y1 > H:
        return None               # klik i mellemrummet mellem to felter
    return (x0, y0, x1 - x0, y1 - y0)


def classify(tiles, found):
    """Kobler fund til felter. Felter uden collectable = sælg."""
    out = []
    for (x, y, w, h) in tiles:
        hit = None
        for f in found:
            fx, fy, fw, fh = f["box"]
            cx, cy = fx + fw / 2, fy + fh / 2
            if x <= cx <= x + w and y <= cy <= y + h:
                hit = f
                break
        if hit is None:
            status = "unknown"            # ukendt: marker ikke som sælg (kan være noget værdifuldt)
        elif hit["keep"]:
            status = "keep"
        elif hit.get("action") == "protect":
            status = "ignore"             # våben, ammo, nøgler, decoders, penge osv.
        else:
            status = "sell"
        out.append({"tile": (x, y, w, h), "status": status, "item": hit})
    return out


COLORS = {"keep": (60, 220, 60), "sell": (50, 50, 235), "ignore": (160, 160, 160),
          "unknown": (0, 200, 255), "pending": (230, 230, 230)}
LABELS = {"keep": "GEM", "sell": "SAELG", "ignore": "", "unknown": "?", "pending": "..."}


def analyze(rec, img):
    tiles = find_tiles(img)
    found = [f for f in (rec.recognize_tile(img, t) for t in tiles) if f]
    return classify(tiles, found)


def annotate(img, results, only_keep=False):
    vis = img.copy()
    for r in results:
        if only_keep and r["status"] != "keep":
            continue
        x, y, w, h = r["tile"]
        col = COLORS[r["status"]]
        if r["status"] == "ignore":
            continue
        cv2.rectangle(vis, (x + 1, y + 1), (x + w - 2, y + h - 2), col, 1 if r["status"] == "pending" else 3)
        if r["status"] == "sell":
            cv2.line(vis, (x + 6, y + 6), (x + w - 7, y + h - 7), col, 2)
        cv2.putText(vis, LABELS[r["status"]], (x + 5, y + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 2)
    return vis
