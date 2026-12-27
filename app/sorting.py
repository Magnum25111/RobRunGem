"""Sortering efter collections: tæller items, regner sets ud og foreslår en plads til alt.

Læser KUN billedet af felterne (som resten af programmet). Flytter ingenting i spillet:
du flytter selv, programmet viser bare hvor tingene hører til.
"""
import colorsys
import json
import os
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


def load_sizes(data_dir):
    """Hvor meget hvert item fylder: slug -> (bredde, højde, største stak). Fra MetaForges database."""
    try:
        with open(os.path.join(data_dir, "item_sizes.json"), encoding="utf-8") as f:
            return {k: tuple(v) for k, v in json.load(f).items()}
    except Exception:
        return {}


# ---------------------------------------------------------------- fast plan for safen
PLAN_ORDER = {"R": 0, "U": 1, "B": 2}      # R1, R2 ... R10, så U1 ... og til sidst B1 ...


def plan_order(db, enabled=None):
    """Sets i den rækkefølge, de ligger i safen, oppefra og ned."""
    badges = set_badges(db)
    sets = [s for s in db["sets"] if s["items"] and (enabled is None or s["id"] in enabled)]
    return sorted(sets, key=lambda s: (PLAN_ORDER[badges[s["id"]][0]], s["id"]))


class _Grid:
    def __init__(self, cols=COLS):
        self.used, self.cols = set(), cols

    def free(self, r, c, w, h):
        return c + w <= self.cols and all((r + i, c + j) not in self.used for i in range(h) for j in range(w))

    def take(self, r, c, w, h):
        self.used.update((r + i, c + j) for i in range(h) for j in range(w))

    def first(self, w, h, start=0):
        """Første ledige plads fra en bestemt række og ned."""
        r = start
        while True:
            for c in range(self.cols - w + 1):
                if self.free(r, c, w, h):
                    return r, c
            r += 1

    def first_open_row(self, r=0):
        while all((r, c) in self.used for c in range(self.cols)):
            r += 1
        return r

    def rows(self):
        return max((r for r, _ in self.used), default=-1) + 1


def _place_block(g, w, h, n, start):
    """Lægger n stakke af samme item ved siden af hinanden (den form, der ender højest oppe)."""
    best = None
    for across in range(1, n + 1):
        if n % across or across * w > g.cols:
            continue
        down = n // across
        r, c = g.first(across * w, down * h, start)
        key = (r + down * h, r, c, -across)
        if best is None or key < best[0]:
            best = (key, r, c, across, down)
    # samlet blok, medmindre stakkene hver for sig kan ligge mindst en række højere oppe
    trial, spots = _Grid(g.cols), []
    trial.used = set(g.used)
    for _ in range(n):
        r, c = trial.first(w, h, start)
        trial.take(r, c, w, h)
        spots.append((r, c))
    if best and best[0][0] <= max(r + h for r, _ in spots):
        _, r, c, across, down = best
        spots = [(r + i * h, c + j * w) for i in range(down) for j in range(across)]
    for r, c in spots:
        g.take(r, c, w, h)
    return spots


def make_plan(db, sizes, enabled, safe, coming, rows_total, stacks=3):
    """Fast plan for safen: hvert item i et set får plads til `stacks` stakke, før næste set begynder.

    safe:   felter, der ligger i safen nu.  coming: felter i tasken/bilen, som skal derover.
    Alt, der ikke hører til i planen, får plads nederst. Et set kommer kun med, hvis der er plads til hele
    settet, og rækkefølgen brydes ikke. Pladserne til et set afhænger ikke af, hvad du har."""
    here = [dict(e, src="safe") for e in safe] + [dict(e, src="bag") for e in coming]
    seen = {e["slug"]: (e["w"], e["h"]) for e in here if e["slug"]}      # målt i spillet vinder over databasen

    def size(slug):
        return seen.get(slug) or tuple(sizes.get(slug, (1, 1))[:2])

    order = plan_order(db, enabled)
    known = {e["slug"] for s in order for e in s["items"]}

    def leftovers(have):
        """Stakke, der ikke er plads til i de valgte sets, og ting uden for sets."""
        room, out = dict(have), []
        for e in sorted(here, key=lambda e: (e["src"] != "safe", -e["n"])):
            if e["slug"] and room.get(e["slug"], 0) > 0:
                room[e["slug"]] -= 1
            elif e["src"] == "safe" or e["slug"] in known:      # værktøj m.m. i tasken skal ikke i safen
                out.append(e)
        return sorted(out, key=lambda e: (e["slug"] not in known, -e["h"], -e["w"], e["slug"] or ""))

    def put_rest(g, rest):
        g2 = _Grid(g.cols)
        g2.used = set(g.used)
        out = []
        for e in rest:
            r, c = g2.first(min(e["w"], g.cols), e["h"], g.first_open_row())
            g2.take(r, c, e["w"], e["h"])
            out.append((e, r, c))
        return out, g2.rows()

    grid, slots, have, fits = _Grid(), [], {}, []
    rest, _ = put_rest(grid, leftovers(have))
    for s in order:
        g = _Grid()
        g.used = set(grid.used)
        start, new, h2 = g.first_open_row(), [], dict(have)
        for e in sorted(s["items"], key=lambda e: (-size(e["slug"])[1], -size(e["slug"])[0])):
            w, h = size(e["slug"])
            for r, c in _place_block(g, w, h, stacks, start):
                new.append({"slug": e["slug"], "sid": s["id"], "r": r, "c": c, "w": w, "h": h, "entry": None})
            h2[e["slug"]] = h2.get(e["slug"], 0) + stacks
        r2, rows = put_rest(g, leftovers(h2))
        if max(rows, g.rows()) > rows_total:
            break
        grid, have, rest = g, h2, r2
        slots += new
        fits.append(s["id"])

    # læg det, du har, på pladserne: det der allerede ligger rigtigt først, så safen, så tasken
    by = {}
    for p in slots:
        by.setdefault(p["slug"], []).append(p)
    todo = sorted((e for e in here if e["slug"] in by), key=lambda e: (e["src"] != "safe", -e["n"]))
    extra_ids = {id(e) for e, _, _ in rest}
    todo = [e for e in todo if id(e) not in extra_ids]
    for e in list(todo):
        p = next((p for p in by[e["slug"]] if e["src"] == "safe" and p["entry"] is None and
                  (p["r"], p["c"]) == (e["row"], e["col"])), None)
        if p:
            p["entry"] = e
            todo.remove(e)
    for e in todo:
        p = next((p for p in by[e["slug"]] if p["entry"] is None), None)
        if p:
            p["entry"] = e
    return {"slots": slots, "extra": [(e, r, c) for e, r, c in rest if r + e["h"] <= rows_total],
            "no_room": sum(1 for e, r, _ in rest if r + e["h"] > rows_total),
            "fits": fits, "not_fits": [s["id"] for s in order if s["id"] not in fits], "rows": rows_total,
            "stacks": stacks}


def owners(db, enabled=None):
    """Hvilket set hører hvert item til? Items i flere sets følger det set, der ligger øverst i planen."""
    own = {}
    for s in plan_order(db, enabled):
        for e in s["items"]:
            own.setdefault(e["slug"], s["id"])
    return own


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
        self.off = 0.0           # hvor langt der er rullet ned, i pixels på skærmen
        self.cells = {}          # (række, kolonne) -> {"slug","n","mark","w","h","sig","seen"}
        self.rows_total = None
        self.bar = None
        self.seen_rows = set()   # rækker, du har haft på skærmen

    def place(self, tiles, img, x_left, sc):
        """Række og kolonne for hvert felt på skærmen. Række 0 er øverst i beholderen."""
        bar = find_scrollbar(img, x_left, sc)
        off, self.rows_total, self.bar = 0.0, None, bar
        if bar:
            ratio = VIEW_H * sc / bar[1]                     # indhold / synlig del
            off = max(0.0, bar[0] - (VIEW_TOP + 3) * sc) * ratio
            self.rows_total = int(round(VIEW_H * ratio / PITCH))
        self.off = off
        p = PITCH * sc
        top = int(round(off / p))
        self.seen_rows.update(range(top, top + VIEW_H // PITCH))
        if bar and bar[0] + bar[1] > (VIEW_BOTTOM - 8) * sc:      # helt i bund
            self.seen_rows.update(range(top, self.rows_total))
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


def has_tabs(img, sc):
    """Bagagerum har faner (TRUNK / CARGO) med en limegrøn knap, hvor en safe har sin første række."""
    y, x = int(208 * sc), int(620 * sc)
    reg = img[y:y + int(24 * sc), x:x + int(440 * sc)].astype(np.int16)
    lime = (reg[:, :, 1] > 220) & (reg[:, :, 2] > 160) & (reg[:, :, 0] < 110)
    return float(lime.mean()) > 0.08


class Inventory:
    """Samlet optælling: safen (huskes, også når den er lukket), en anden åben beholder og tasken."""

    def __init__(self, default_rows=28):
        self.default_rows = default_rows     # så mange rækker har en Large Safe
        self.reset()
        self.version = 0
        self._snap = None

    def reset(self):
        self.safe = None
        self.other = None        # bagagerum eller anden beholder
        self.bag = None
        self.view = None         # hvor safen er på skærmen lige nu: (venstre kant, rullet, skala)
        self.fresh = True        # beholderen er lige blevet åbnet

    def close(self):
        self.fresh = True
        self.view = None

    def update(self, img, tiles, info, now=None):
        """info(tile) -> (slug eller None, antal, lup), eller None mens feltet stadig genkendes."""
        now = time.time() if now is None else now
        sc = img.shape[0] / 1080.0
        # et felt, der er skåret over nederst i panelet, kan ikke aflæses endnu (rul ned)
        tiles = [t for t in tiles if t[1] + t[3] < (VIEW_BOTTOM - 1) * sc]
        panels = sorted(split_panels(tiles, sc), key=lambda q: q[0][0])
        left = [q for q in panels if q[0][0] < 1100 * sc]
        right = [q for q in panels if q[0][0] >= 1100 * sc]
        main = max(left, key=len) if left else None
        self.view = None
        if main is None:
            self.other = None
            self._emptied(img, sc)
        elif not is_table(img, main):       # Collection Table er ikke en beholder
            x_left = self._x_left(main, 614 * sc, sc)
            scrolls = find_scrollbar(img, x_left, sc) is not None
            if scrolls or (not has_tabs(img, sc) and not (self.safe and self.safe.rows_total)):
                self.safe = self._panel(self.safe, main, x_left, img, sc, info, now)
                self.other = None
                self.view = (x_left, self.safe.off, sc)
            else:
                self.other = self._panel(self.other, main, x_left, img, sc, info, now)
        if right:
            q = max(right, key=len)
            self.bag = self._panel(self.bag, q, self._x_left(q, 1119 * sc, sc), img, sc, info, now)
        else:
            self.bag = None
        if main is not None:
            self.fresh = False
        snap = self._snapshot()
        if snap != self._snap:
            self._snap = snap
            self.version += 1

    @staticmethod
    def _x_left(tiles, x_std, sc):
        """Panelets venstre kant. Den er samme sted hver gang, også når første kolonne er tom."""
        p, x0 = PITCH * sc, min(t[0] for t in tiles)
        n = round((x0 - x_std) / p)
        return x0 - n * p if abs(x0 - x_std - n * p) < 9 * sc else x0

    def _emptied(self, img, sc):
        """Ingen felter til venstre, men safens rullebjælke er der: den synlige del er blevet tom."""
        c = self.safe
        if not c or not c.bar:
            return
        bar = find_scrollbar(img, 614 * sc, sc)
        if bar and abs(bar[1] - c.bar[1]) <= 4 * sc:
            c.place([], img, 614 * sc, sc)
            self.view = (614 * sc, c.off, sc)
            self._prune(c, sc, time.time() + 9)

    @staticmethod
    def _prune(cont, sc, now):
        """Felter, der burde være synlige, men ikke har været der i 1 s, er flyttet."""
        p = PITCH * sc
        lo = int(np.ceil((cont.off - 6 * sc) / p))
        hi = int(np.floor((cont.off + (VIEW_H + 6) * sc) / p))
        for k in [k for k, e in cont.cells.items() if lo <= k[0] and k[0] + e["h"] <= hi and now - e["seen"] > 1.0]:
            del cont.cells[k]

    def _panel(self, cont, tiles, x_left, img, sc, info, now):
        sigs = [signature(img, t) for t in tiles]
        cont = cont or Container()
        placed = cont.place(tiles, img, x_left, sc)
        if self.fresh and cont.cells:       # lige åbnet: er det den samme beholder som sidst?
            a = cont.agreement(placed, sigs)
            if a is not None and a < 0.6:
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
        self._prune(cont, sc, now)
        return cont

    def _snapshot(self):
        return tuple(tuple(sorted((k, e["slug"] or "", e["n"], e["mark"], e["w"], e["h"])
                                  for k, e in c.cells.items())) + (c.rows_total, len(c.seen_rows)) if c else ()
                     for c in (self.safe, self.other, self.bag))

    @staticmethod
    def entries(cont):
        return [dict(e, row=k[0], col=k[1]) for k, e in sorted(cont.cells.items())] if cont else []

    def everything(self):
        return self.entries(self.safe) + self.entries(self.other) + self.entries(self.bag)

    def counts(self):
        out = {}
        for e in self.everything():
            if e["slug"]:
                out[e["slug"]] = out.get(e["slug"], 0) + e["n"]
        return out

    def active_slugs(self):
        return {e["slug"] for e in self.everything() if e["mark"] and e["slug"]}

    def unseen_rows(self):
        """Antal rækker i safen, du ikke har rullet forbi endnu."""
        c = self.safe
        return len(set(range(c.rows_total)) - c.seen_rows) if c and c.rows_total else 0

    def rows(self):
        """Hvor mange rækker safen har. Før den har været åbnet: som en Large Safe."""
        if not self.safe:
            return self.default_rows
        return self.safe.rows_total or 9

    def state(self, db, enabled=None, sizes=None, stacks=3):
        """Alt det, sorterings-visningen tegner. Laves kun, når noget har ændret sig."""
        status = set_status(db, self.counts(), enabled, self.active_slugs())
        plan = make_plan(db, sizes or {}, enabled, self.entries(self.safe),
                         self.entries(self.other) + self.entries(self.bag), self.rows(), stacks)
        return {"status": status, "own": owners(db, enabled), "plan": plan, "unseen": self.unseen_rows(),
                "safe_seen": self.safe is not None,
                "ready": sum(s["full"] for s in status), "value": sum(s["full"] * s["value"] for s in status)}
