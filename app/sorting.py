"""Sortering efter collections: tæller items, regner sets ud og foreslår en plads til alt.

Læser KUN billedet af felterne (som resten af programmet). Flytter ingenting i spillet:
du flytter selv, programmet viser bare hvor tingene hører til.
"""
import colorsys
import time

import cv2
import numpy as np

PITCH = 76                   # afstand mellem to celler ved 1080p
COLS = 6                     # safe, storage, bagagerum og taske er alle 6 celler brede
VIEW_TOP, VIEW_H = 192, 684  # den synlige del af et panel ved 1080p (9 rækker)
VIEW_BOTTOM = VIEW_TOP + VIEW_H
KIND = {"Rare Collection Crate": "R", "Unique Collection Crate": "U"}

# ---------------------------------------------------------------- stak-tal
# Spillets tal er altid 6x11 pixels ved 1080p med 8 pixels mellem hvert ciffer.
_GLYPHS = {
    "0": ".####. ###### ##..## ##..## ##..## ##..## ##..## ##..## ##..## ###### .####.",
    "1": "..###. #####. #####. ..###. ..###. ..###. ..###. ..###. ..###. ..###. ..###.",
    "2": ".####. ###### ##..## ##..## ....## ...##. ..###. .###.. ###... ###### ######",
    "3": ".####. ###### ##..## ....## ..###. .####. ....## ....## ##..## ###### .####.",
    "4": "...### ..#### ..#### .##### .##### ##.### ##.### ###### ###### ...### ...###",
    "5": "###### ###### ##.... #####. ###### ##..## ....## ....## ##..## ###### .####.",
    "6": "..###. .####. .##... ##.... #####. ###### ##..## ##..## ##..## ###### .####.",
    "7": "###### ###### ....## ...##. ...##. ..###. ..##.. .###.. .##... ##.... ##....",
    "8": ".####. ###### ##..## ##..## ###### .####. ##..## ##..## ##..## ###### .####.",
    "9": ".####. ###### ##..## ##..## ##..## ##..## ###### ..#### ...### .####. .###..",
}


def _glyph(s):
    g = np.array([[255 if c == "#" else 60 for c in row] for row in s.split()], np.uint8)
    return cv2.copyMakeBorder(g, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=60)


GLYPHS = {k: _glyph(v) for k, v in _GLYPHS.items()}
DIGIT_THR = 0.72


def _norm_tile(img, tile):
    """Feltets mørkeste farvekanal (hvide tal står klart frem), skaleret til 1080p."""
    x, y, w, h = tile
    sc = img.shape[0] / 1080.0
    t = img[y:y + h, x:x + w].min(axis=2)
    if abs(sc - 1) > 0.01:
        t = cv2.resize(t, (max(1, round(w / sc)), max(1, round(h / sc))), interpolation=cv2.INTER_AREA)
    return t


def read_count(img, tile):
    """Stak-tallet nederst til højre. 1 hvis der ikke står noget."""
    t = _norm_tile(img, tile)
    H, W = t.shape
    if H < 40 or W < 40:
        return 1
    s = cv2.copyMakeBorder(t[H - 24:H - 2, max(0, W - 60):], 0, 0, 0, 3, cv2.BORDER_REPLICATE)
    right = s.shape[1] - 3 - 9          # sidste ciffer inkl. kant starter ca. her
    digits, y_ref = "", None
    for k in range(5):
        x = right - 8 * k
        if x - 1 < 0:
            break
        best = (DIGIT_THR, None, 0)
        for d, g in GLYPHS.items():
            win = s[:, x - 1:x + 2 + g.shape[1] - 1]
            if y_ref is not None:
                win = win[max(0, y_ref - 1):y_ref + 1 + g.shape[0]]
            if win.shape[0] < g.shape[0] or win.shape[1] < g.shape[1]:
                continue
            _, v, _, loc = cv2.minMaxLoc(cv2.matchTemplate(win, g, cv2.TM_CCOEFF_NORMED))
            if v > best[0]:
                best = (v, d, loc[1] + (max(0, y_ref - 1) if y_ref is not None else 0))
        if best[1] is None:
            break
        digits = best[1] + digits
        if y_ref is None:
            y_ref = best[2]
    return int(digits) if digits and int(digits) > 0 else 1


_SLASH = _glyph("....## ....## ....## ...##. ...##. ...##. ...##. ..##.. ..##.. ..##.. .##... .##... .##...")


def is_table(img, tiles):
    """Er panelet Collection Table? Dér står der fx "0/10" på felterne: et krav, ikke noget du har."""
    if not tiles or len(tiles) > 8:
        return False
    n = 0
    for t in tiles:
        s = _norm_tile(img, t)
        s = s[max(0, s.shape[0] - 24):s.shape[0] - 2, max(0, s.shape[1] - 60):]
        if s.shape[0] >= _SLASH.shape[0] and s.shape[1] >= _SLASH.shape[1]:
            n += float(cv2.matchTemplate(s, _SLASH, cv2.TM_CCOEFF_NORMED).max()) > 0.6
    return n >= 2 and n >= 0.7 * len(tiles)


_MAG = _glyph("....#######.. ...#########. ...##.....##. ..###......## ..##.......## ..##.......## ..##.......## "
              "...##.....##. ..##########. ###########.. ####......... ###..........")


def has_magnifier(img, tile):
    """Lup-ikonet nederst til venstre: spillet viser det på items, som et AKTIVT set mangler."""
    t = _norm_tile(img, tile)
    H, W = t.shape
    s = t[max(0, H - 24):H - 2, 0:26]
    if s.shape[0] < _MAG.shape[0] or s.shape[1] < _MAG.shape[1]:
        return False
    return float(cv2.matchTemplate(s, _MAG, cv2.TM_CCOEFF_NORMED).max()) > 0.72


# ---------------------------------------------------------------- sets
def set_badges(db):
    """Kort navn pr. set, samme nummer som i menuen: Basis #3 -> B3, Rare #8 -> R8, Unique #1 -> U1."""
    n, out = {}, {}
    for s in sorted(db["sets"], key=lambda s: s["id"]):
        k = KIND.get(s["crate"], "B")
        n[k] = n.get(k, 0) + 1
        out[s["id"]] = "%s%d" % (k, n[k])
    return out


def set_color(i):
    """Fast farve pr. set. Nabo-sets får farver langt fra hinanden."""
    r, g, b = colorsys.hls_to_rgb((i * 0.618034 + 0.05) % 1.0, 0.62 if i % 2 else 0.52, 0.85)
    return int(r * 255), int(g * 255), int(b * 255)


def set_status(db, counts, enabled=None, active_slugs=()):
    """Status for hvert set, du har noget til: hvor mange hele sets, og hvad mangler til det næste."""
    out = []
    for s in db["sets"]:
        if not s["items"] or (enabled is not None and s["id"] not in enabled):
            continue
        rows = [{"slug": e["slug"], "need": max(1, e.get("qty", 1)), "have": counts.get(e["slug"], 0)}
                for e in s["items"]]
        if not any(r["have"] for r in rows):
            continue
        full = min(r["have"] // r["need"] for r in rows)
        for r in rows:
            r["missing"] = max(0, r["need"] * (full + 1) - r["have"])
        # hvor tæt er det første set på at være helt (0-1)
        done = sum(min(1.0, r["have"] / r["need"]) for r in rows) / len(rows)
        out.append({"id": s["id"], "value": s.get("crate_value", 0), "full": full, "rows": rows, "done": done,
                    "lack": sum(1 for r in rows if r["have"] < r["need"]),
                    "active": any(r["slug"] in active_slugs for r in rows)})
    # klar til at pakke først, så dem der mangler færrest, dyreste først
    out.sort(key=lambda s: (s["full"] == 0, s["lack"], -s["value"], -s["done"], s["id"]))
    return out


def assign(status):
    """Hvilket set hører hvert item til? Items i flere sets følger det set, der står øverst."""
    own = {}
    for s in status:
        for r in s["rows"]:
            if r["have"]:
                own.setdefault(r["slug"], s["id"])
    return own


def plan_layout(entries, own, status, cols=COLS):
    """Foreslår en plads til alle felter: sets samlet, i samme rækkefølge som listen, resten nederst.
    entries: [{"slug", "w", "h", ...}] i celler. Returnerer [(entry, række, kolonne)] og antal rækker."""
    order = {s["id"]: i for i, s in enumerate(status)}
    groups = {}
    for e in entries:
        groups.setdefault(order.get(own.get(e["slug"]), len(order)), []).append(e)
    used, out = set(), []

    def free(r, c, e):
        return c + e["w"] <= cols and all((r + i, c + j) not in used for i in range(e["h"]) for j in range(e["w"]))

    start = 0
    for g in sorted(groups):
        # høje og brede ting først i hver gruppe, ens items ved siden af hinanden
        for e in sorted(groups[g], key=lambda e: (-e["h"], -e["w"], e["slug"] or "", -e.get("n", 1))):
            if e["w"] > cols:
                continue
            r = start
            while True:
                c = next((c for c in range(cols) if free(r, c, e)), None)
                if c is not None:
                    break
                r += 1
            used.update((r + i, c + j) for i in range(e["h"]) for j in range(e["w"]))
            out.append((e, r, c))
        # næste gruppe må fylde hullerne fra denne gruppes første ledige celle
        while all((start, c) in used for c in range(cols)):
            start += 1
    return out, max((r + e["h"] for e, r, _ in out), default=0)


# ---------------------------------------------------------------- hele beholderen, også når man ruller
def split_panels(tiles, sc):
    """Deler felterne op i paneler (beholder til venstre, taske til højre). De har hver sit gitter."""
    panels = []
    p = PITCH * sc
    for t in sorted(tiles):
        for q in panels:
            d = (t[0] - q[0][0]) / p
            if abs(d - round(d)) * p <= 5 * sc and round(d) < COLS:
                q.append(t)
                break
        else:
            panels.append([t])
    return panels


def find_scrollbar(img, x_left, sc):
    """(top, længde) for rullebjælkens greb lige til højre for et panel, eller None."""
    x = int(round(x_left + (COLS * PITCH - 8 + 4) * sc))
    y0, y1 = int(150 * sc), int((VIEW_BOTTOM + 6) * sc)
    strip = img[y0:y1, x:x + int(round(14 * sc))].astype(np.int16)
    if strip.shape[1] < 6:
        return None
    ok = ((strip.min(axis=2) > 125) & (strip.max(axis=2) < 200) & (strip.max(axis=2) - strip.min(axis=2) < 16))
    ok = ok.sum(axis=1) >= 3 * sc
    best, run = (0, 0), 0
    for i, v in enumerate(np.append(ok, False)):
        if v:
            run += 1
        else:
            if run > best[1]:
                best = (i - run, run)
            run = 0
    if best[1] < 24 * sc:
        return None
    return y0 + best[0], best[1]


class Container:
    """Husker felterne i én beholder, mens du ruller. Rullebjælken fortæller, hvor langt nede du er."""

    def __init__(self):
        self.cells = {}          # (række, kolonne) -> {"slug","n","mark","w","h","sig","seen"}
        self.rows_total = None

    def place(self, tiles, img, x_left, sc):
        """Række og kolonne for hvert felt på skærmen. Række 0 er øverst i beholderen."""
        bar = find_scrollbar(img, x_left, sc)
        off, self.rows_total = 0.0, None
        if bar:
            ratio = VIEW_H * sc / bar[1]                     # indhold / synlig del
            off = max(0.0, bar[0] - (VIEW_TOP + 3) * sc) * ratio
            self.rows_total = int(round(VIEW_H * ratio / PITCH))
        p = PITCH * sc
        return [(t, int(round((t[1] + off - VIEW_TOP * sc) / p)), int(round((t[0] - x_left) / p))) for t in tiles]

    def agreement(self, placed, sigs):
        """Hvor stor en del af det, vi ser, passer med det vi husker (0-1)? None = intet overlap."""
        hit = n = 0
        for (t, r, c), s in zip(placed, sigs):
            old = self.cells.get((r, c))
            if old is not None:
                n += 1
                hit += old["sig"] is not None and float(np.abs(old["sig"] - s).mean()) < 14
        return hit / n if n else None


def signature(img, tile):
    x, y, w, h = tile
    return cv2.resize(img[y:y + h, x:x + w], (8, 8), interpolation=cv2.INTER_AREA).astype(np.int16)


def thumbnail(img, tile, w, h, cell=40):
    x, y, tw, th = tile
    return cv2.resize(img[y:y + th, x:x + tw], (w * cell, h * cell), interpolation=cv2.INTER_AREA)


class Inventory:
    """Samlet optælling af den åbne beholder og tasken."""

    def __init__(self):
        self.main = None         # beholderen (safe, storage, bagagerum)
        self.bag = None
        self.closed = True
        self.version = 0
        self._snap = None

    def close(self):
        self.closed = True

    def reset(self):
        self.main = self.bag = None
        self.closed = True

    def update(self, img, tiles, info, now=None):
        """info(tile) -> (slug eller None, antal, lup), eller None mens feltet stadig genkendes."""
        now = time.time() if now is None else now
        sc = img.shape[0] / 1080.0
        # et felt, der er skåret over nederst i panelet, kan ikke aflæses endnu (rul ned)
        tiles = [t for t in tiles if t[1] + t[3] < (VIEW_BOTTOM - 1) * sc]
        panels = sorted(split_panels(tiles, sc), key=lambda q: q[0][0])
        left = [q for q in panels if q[0][0] < 1100 * sc]
        right = [q for q in panels if q[0][0] >= 1100 * sc]
        # beholderen skal have den samme venstre kant hver gang (614 ved 1080p)
        main = max(left, key=len) if left else None
        if not is_table(img, main):         # Collection Table er ikke en beholder: behold det, vi husker
            self.main = self._panel(self.main, main, 614 * sc, img, sc, info, now)
        self.bag = self._panel(self.bag, max(right, key=len) if right else None, 1119 * sc, img, sc, info, now)
        self.closed = False
        snap = self._snapshot()
        if snap != self._snap:
            self._snap = snap
            self.version += 1

    def _panel(self, cont, tiles, x_std, img, sc, info, now):
        if not tiles:
            # tom beholder: glem den først, når den har været tom lidt (ikke bare et enkelt billede)
            if cont and cont.cells and now - max(e["seen"] for e in cont.cells.values()) > 1.0:
                return None
            return cont
        p = PITCH * sc
        x0 = min(t[0] for t in tiles)
        x_left = x0 - round((x0 - x_std) / p) * p if abs((x0 - x_std) / p - round((x0 - x_std) / p)) * p < 9 * sc else x0
        sigs = [signature(img, t) for t in tiles]
        cont = cont or Container()
        placed = cont.place(tiles, img, x_left, sc)
        if self.closed and cont.cells:      # lige åbnet: er det den samme beholder som sidst?
            a = cont.agreement(placed, sigs)
            if a is None or a < 0.6:
                cont = Container()
                placed = cont.place(tiles, img, x_left, sc)
        for (t, r, c), sig in zip(placed, sigs):
            got = info(t)
            if got is None:                 # genkendes stadig (fx fordi musen står over feltet)
                if (r, c) in cont.cells:
                    cont.cells[(r, c)]["seen"] = now
                continue
            slug, n, mark = got
            w, h = max(1, round((t[2] / sc + 8) / PITCH)), max(1, round((t[3] / sc + 2) / PITCH))
            for k in [k for k, e in cont.cells.items() if k != (r, c) and
                      k[0] < r + h and r < k[0] + e["h"] and k[1] < c + w and c < k[1] + e["w"]]:
                del cont.cells[k]
            cont.cells[(r, c)] = {"slug": slug, "n": n, "mark": mark, "w": w, "h": h, "sig": sig, "seen": now,
                                  "thumb": thumbnail(img, t, w, h)}
        # felter der skulle være synlige, men ikke har været der i 1 s, er flyttet
        rows = [(r, r + max(1, round((t[3] / sc + 2) / PITCH))) for t, r, _ in placed]
        lo, hi = min(r for r, _ in rows), max(b for _, b in rows)
        for k in [k for k, e in cont.cells.items() if lo <= k[0] and k[0] + e["h"] <= hi and now - e["seen"] > 1.0]:
            del cont.cells[k]
        return cont

    def _snapshot(self):
        return tuple(tuple(sorted((k, e["slug"] or "", e["n"], e["mark"], e["w"], e["h"])
                                  for k, e in c.cells.items())) if c else () for c in (self.main, self.bag))

    def entries(self, which="main"):
        c = self.main if which == "main" else self.bag
        return [dict(e, row=k[0], col=k[1]) for k, e in sorted(c.cells.items())] if c else []

    def counts(self):
        out = {}
        for e in self.entries("main") + self.entries("bag"):
            if e["slug"]:
                out[e["slug"]] = out.get(e["slug"], 0) + e["n"]
        return out

    def active_slugs(self):
        return {e["slug"] for e in self.entries("main") + self.entries("bag") if e["mark"] and e["slug"]}

    def unseen_rows(self):
        """Antal rækker i beholderen, du ikke har rullet forbi endnu."""
        c = self.main
        if not c or not c.rows_total or not c.cells:
            return 0
        return max(0, c.rows_total - max(k[0] + e["h"] for k, e in c.cells.items()))

    def state(self, db, enabled=None):
        """Alt det, sorterings-visningen tegner. Laves kun, når noget har ændret sig."""
        status = set_status(db, self.counts(), enabled, self.active_slugs())
        own = assign(status)
        layout, rows = plan_layout(self.entries("main"), own, status)
        return {"status": status, "own": own, "layout": layout, "rows": rows, "unseen": self.unseen_rows(),
                "ready": sum(s["full"] for s in status), "value": sum(s["full"] * s["value"] for s in status)}
