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
KINDS = ("R", "U", "B")                   # lilla safe (Rare), guld-safe (Unique), grønne (Basis)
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


def set_status(db, counts, enabled=None, active_slugs=(), kinds=KINDS):
    """Status for hvert set, du har noget til: hvor mange hele sets, og hvad mangler til det næste."""
    out, badges = [], set_badges(db)
    for s in db["sets"]:
        if badges[s["id"]][0] not in kinds or not s["items"] or (enabled is not None and s["id"] not in enabled):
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
PLAN_ORDER = {"R": 0, "U": 1, "B": 2}


def plan_order(db, enabled=None, kinds=KINDS):
    """Sets i den rækkefølge, de ligger i safen, oppefra og ned: R1, R2 ... eller U1, U2 ..."""
    badges = set_badges(db)
    sets = [s for s in db["sets"] if s["items"] and (enabled is None or s["id"] in enabled) and
            badges[s["id"]][0] in kinds]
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


def make_plan(db, sizes, enabled, safe, coming, rows_total, stacks=3, kinds=KINDS):
    """Fast plan for safen: hvert item i et set får plads til `stacks` stakke, før næste set begynder.

    safe:   felter, der ligger i safen nu.  coming: felter i tasken, bilen eller en anden safe, som skal derover.
    kinds:  hvilke slags sets der hører til i denne safe.
    Et set kommer kun med, hvis der er plads til hele settet, og rækkefølgen brydes ikke. Pladserne flytter
    sig aldrig, uanset hvad du har. Alt andet (overskud, andre ting) får den plads, der er tilbage nederst."""
    here = [dict(e, src="safe") for e in safe] + [dict(e, src="bag") for e in coming]
    seen = {e["slug"]: (e["w"], e["h"]) for e in here if e["slug"]}      # målt i spillet vinder over databasen

    def size(slug):
        return seen.get(slug) or tuple(sizes.get(slug, (1, 1))[:2])

    order = plan_order(db, enabled, kinds)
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
        return out

    grid, slots, have, fits = _Grid(), [], {}, []
    for s in order:
        g = _Grid()
        g.used = set(grid.used)
        start, new, h2 = g.first_open_row(), [], dict(have)
        for e in sorted(s["items"], key=lambda e: (-size(e["slug"])[1], -size(e["slug"])[0])):
            w, h = size(e["slug"])
            for r, c in _place_block(g, w, h, stacks, start):
                new.append({"slug": e["slug"], "sid": s["id"], "r": r, "c": c, "w": w, "h": h, "entry": None})
            h2[e["slug"]] = h2.get(e["slug"], 0) + stacks
        if g.rows() > rows_total:
            break
        grid, have = g, h2
        slots += new
        fits.append(s["id"])

    rest = put_rest(grid, leftovers(have))
    # læg det, du har, på pladserne: det der allerede ligger rigtigt først, så safen, så tasken
    by = {}
    for p in slots:
        by.setdefault(p["slug"], []).append(p)
    todo = sorted((e for e in here if e["slug"] in by), key=lambda e: (e["src"] != "safe", -e["n"]))
    extra_ids = {id(e) for e, _, _ in rest}
    todo = [e for e in todo if id(e) not in extra_ids]
    placed = set()          # id(e), for felterne indeholder billeder og kan ikke sammenlignes med ==
    for e in todo:
        p = next((p for p in by[e["slug"]] if e["src"] == "safe" and p["entry"] is None and
                  (p["r"], p["c"]) == (e["row"], e["col"])), None)
        if p:
            p["entry"] = e
            placed.add(id(e))
    for e in todo:
        if id(e) in placed:
            continue
        p = next((p for p in by[e["slug"]] if p["entry"] is None), None)
        if p:
            p["entry"] = e
    return {"slots": slots, "extra": [(e, r, c) for e, r, c in rest if r + e["h"] <= rows_total],
            "no_room": sum(1 for e, r, _ in rest if r + e["h"] > rows_total),
            "fits": fits, "not_fits": [s["id"] for s in order if s["id"] not in fits], "rows": rows_total,
            "stacks": stacks}


def owners(db, enabled=None, kinds=KINDS):
    """Hvilket set hører hvert item til? Items i flere sets følger det set, der ligger øverst i planen."""
    own = {}
    for s in plan_order(db, enabled, kinds):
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
    """(top, længde) for rullebjælkens greb lige til højre for et panel, eller None.
    Grebet kendes på, at det er tydeligt lysere end panelet på begge sider (også når musen er på det)."""
    x = int(round(x_left + (COLS * PITCH - 8 + 3) * sc))
    y0, y1 = int((VIEW_TOP - 6) * sc), int((VIEW_BOTTOM + 12) * sc)
    g = img[y0:y1, x:x + int(round(16 * sc))].astype(np.int16).mean(axis=2)
    if g.shape[1] < 12 * sc:
        return None
    k = max(1, int(round(2 * sc)))
    side = np.maximum(g[:, :k].mean(axis=1), g[:, -k:].mean(axis=1))
    ok = (g > side[:, None] + 45).sum(axis=1)
    ok = (ok >= 2 * sc) & (ok <= 7 * sc)
    # små huller (fx musemarkøren) deler ikke grebet i to
    best, start, last = (0, 0), None, None
    for i in np.flatnonzero(ok):
        if start is None or i - last > 4 * sc:
            start = i
        last = i
        if last - start + 1 > best[1]:
            best = (int(start), int(last - start + 1))
    if best[1] < 24 * sc or best[1] > 660 * sc:
        return None
    return y0 + best[0], best[1]


class Container:
    """Husker felterne i én beholder, mens du ruller.

    Hvor langt der er rullet, findes på tre måder, som støtter hinanden: felternes højde på skærmen giver
    den præcise forskydning inden for en række, felter vi kender i forvejen giver rækken, og rullebjælken
    afgør tvivl. Er vi ikke sikre, springes billedet over, så det huskede ikke bliver blandet sammen."""

    def __init__(self):
        self.off = 0.0           # hvor langt der er rullet ned, i pixels på skærmen
        self.cells = {}          # (række, kolonne) -> {"slug","n","mark","w","h","sig","seen","kind"}
        self.rows_total = None   # None = ingen rullebjælke set
        self.rows_exact = False
        self.seen_rows = set()   # rækker, du har haft på skærmen

    def locate(self, tiles, sigs, bar, x_left, sc):
        """Hvor langt der er rullet, eller None hvis det ikke kan afgøres sikkert."""
        p = PITCH * sc
        base = tiles[0][1] - VIEW_TOP * sc
        phase = -(base + float(np.median([(t[1] - tiles[0][1] + p / 2) % p - p / 2 for t in tiles]))) % p
        near = None
        if bar:
            near = max(0.0, bar[0] - (VIEW_TOP + 3) * sc) * VIEW_H * sc / bar[1]
        elif self.rows_total is None:
            near = 0.0                       # beholderen kan ikke rulles
        cand = []
        for k in range(-1, 60):
            off = k * p + phase
            if off < -6 * sc:
                continue
            if near is not None and abs(off - near) > (0.75 if bar else 0.12) * p + 0.03 * near:
                continue
            hit = miss = 0
            for t, sig in zip(tiles, sigs):
                old = self.cells.get((int(round((t[1] + off - VIEW_TOP * sc) / p)), int(round((t[0] - x_left) / p))))
                if old is not None:
                    same = float(np.abs(old["sig"] - sig).mean()) < 14
                    hit, miss = hit + same, miss + (not same)
            dist = abs(off - (near if near is not None else self.off)) / p
            cand.append((hit - miss - (1.0 if near is not None else 0.1) * dist, hit, miss, max(0.0, off)))
        if not cand:
            return None
        cand.sort(key=lambda c: -c[0])
        score, hit, miss, off = cand[0]
        if hit + miss >= 4 and miss > hit:
            return None                      # ligner ikke det, vi husker
        if near is None and (hit < 2 or (len(cand) > 1 and cand[1][0] > score - 1)):
            return None                      # ingen bjælke og for lidt at genkende
        return off

    def apply(self, off, bar, sc):
        p = PITCH * sc
        self.off = off
        if bar:
            n = VIEW_H * sc / bar[1] * VIEW_H / PITCH
            # antal rækker ændrer sig ikke, bare fordi bjælken måles 1 pixel anderledes
            if self.rows_total is None or (not self.rows_exact and abs(n - self.rows_total) > 0.9):
                self.rows_total = int(round(n))
            if bar[0] + bar[1] > (VIEW_BOTTOM - 7) * sc:         # helt i bund: nu kan de tælles
                self.rows_total, self.rows_exact = int(round((off + VIEW_H * sc) / p)), True
        lo, hi = self.visible(sc)
        self.seen_rows.update(range(lo, hi))

    def visible(self, sc):
        """Første og sidste række, der er helt synlige: [lo, hi)."""
        p = PITCH * sc
        return max(0, int(np.ceil((self.off - 6 * sc) / p))), int(np.floor((self.off + (VIEW_H + 6) * sc) / p))

    def kind(self):
        """Hvad beholderen bruges til: "R" (lilla), "U" (guld), "B" (grøn) eller None."""
        n = {}
        for e in self.cells.values():
            if e["kind"]:
                n[e["kind"]] = n.get(e["kind"], 0) + 1
        if not n:
            return None
        k = max(n, key=n.get)
        return k if n[k] > 0.5 * sum(n.values()) else None

    def agreement(self, tiles, sigs, x_left, sc):
        """Hvor meget ligner det, vi ser, noget vi husker (0-1), når der ikke er rullet?"""
        p, hit = PITCH * sc, 0
        for t, s in zip(tiles, sigs):
            old = [e["sig"] for (r, c), e in self.cells.items() if c == int(round((t[0] - x_left) / p))]
            hit += any(float(np.abs(o - s).mean()) < 14 for o in old)
        return hit / len(tiles)


def tile_kind(sig):
    """Sjældenhed ud fra feltets farve i bunden: lilla -> R, guld -> U, grøn -> B."""
    b, g, r = (int(v) for v in np.median(sig[7, 1:7], axis=0))
    if b > g + 20 and r > g + 20:
        return "R"
    if r > b + 60 and g > b + 60:
        return "U"
    if g > r + 12 and g > b + 12:
        return "B"
    return None


def looks_empty(img, x, y, w, h, sc):
    """Er pladsen tom? Kræver en rolig, mørk flade med lysere streger over og under. Et infokort eller en
    musemarkør oven på feltet tæller derfor ikke som tomt."""
    x, y, w, h = (int(round(v)) for v in (x, y, w, h))
    m, k = int(9 * sc), max(1, int(round(3 * sc)))
    if y - k < 0 or y + h + k > img.shape[0] or x < 0 or x + w > img.shape[1]:
        return False
    col = img[y - k:y + h + k, x + m:x + w - m].mean(axis=2)
    g = col[k + m:-k - m]
    if g.size == 0 or g.mean() > 95 or g.std() > 11:
        return False
    line = col.mean(axis=1)
    top, bottom = line[:2 * k].max(), line[-2 * k:].max()
    return top > line[2 * k + 2:2 * k + 8].mean() + 2.5 and bottom > line[-2 * k - 8:-2 * k - 2].mean() + 2.5


def signature(img, tile):
    x, y, w, h = tile
    return cv2.resize(img[y:y + h, x:x + w], (8, 8), interpolation=cv2.INTER_AREA).astype(np.int16)


def closed_below(img, tile, sc):
    """Slutter feltet med en streg under sig, som felter i spillet gør?"""
    x, y, w, h = tile
    m, k = int(8 * sc), max(1, int(round(sc)))
    gap = img[y + h:y + h + k, x + m:x + w - m].astype(np.int16)
    end = img[y + h - 3 * k:y + h - 2 * k, x + m:x + w - m].astype(np.int16)
    if gap.size == 0:
        return False
    return float(gap.std(axis=1).max()) < 8 and gap.mean() < 100 and float(np.abs(gap.mean((0, 1)) - end.mean((0, 1))).sum()) > 20


def look(img, tile):
    """Feltets udseende uden stak-tal og lup (16x16), til at se om to felter viser det samme item."""
    x, y, w, h = tile
    a = cv2.resize(img[y:y + h, x:x + w], (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32)
    a[11:] = 0
    return a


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
    """Samlet optælling: dine safes (huskes, også når de er lukket), en anden åben beholder og tasken.
    Der huskes én safe af hver slags: lilla, guld og grøn."""

    def __init__(self, default_rows=28):
        self.default_rows = default_rows     # så mange rækker har en Large Safe
        self.reset()
        self.version = 0
        self._snap = None

    def reset(self):
        self.safes = []          # huskede safes, den åbne først
        self.current = None      # den safe, der er åben nu
        self.other = None        # bagagerum
        self.bag = None
        self.view = None         # hvor safen er på skærmen lige nu: (venstre kant, rullet, skala)
        self.moving = False      # der rulles lige nu
        self.fresh = True        # beholderen er lige blevet åbnet
        self._prev = None
        self._lost = None

    def close(self):
        self.fresh = True
        self.current = self.view = self._prev = self._lost = None
        self.moving = False

    def update(self, img, tiles, info, now=None):
        """info(tile) -> (slug eller None, antal, lup), eller None mens feltet stadig genkendes."""
        now = time.time() if now is None else now
        sc = img.shape[0] / 1080.0
        # et felt, der er skåret over nederst i panelet, kan ikke aflæses endnu (rul ned)
        # (intet i spillet er mere end 2 rækker højt: højere fund skyldes et infokort oven på felterne)
        tiles = [t for t in tiles if t[1] >= (VIEW_TOP - 4) * sc and t[1] + t[3] < (VIEW_BOTTOM - 1) * sc and
                 t[3] < 2.3 * PITCH * sc]
        panels = sorted(split_panels(tiles, sc), key=lambda q: q[0][0])
        left = [q for q in panels if q[0][0] < 1100 * sc]
        right = [q for q in panels if q[0][0] >= 1100 * sc]
        main = max(left, key=len) if left else None
        self.view = None
        if main is None:
            self.other, self.moving, self._prev = None, False, None
        elif is_table(img, main):           # Collection Table er ikke en beholder
            self.moving = False
        else:
            x_left = self._x_left(main, 614 * sc, sc)
            sigs = [signature(img, t) for t in main]
            if has_tabs(img, sc):
                self.moving = False
                self.other = self.other or Container()
                self._store(self.other, main, sigs, x_left, img, sc, info, now)
            else:
                self.other = None
                self._safe(main, sigs, x_left, img, sc, info, now)
        if right:
            q = max(right, key=len)
            self.bag = self.bag or Container()
            self._store(self.bag, q, [signature(img, t) for t in q], self._x_left(q, 1119 * sc, sc), img, sc, info,
                        now)
        else:
            self.bag = None
        snap = self._snapshot()
        if snap != self._snap:
            self._snap = snap
            self.version += 1

    def _still(self, tiles, sigs, sc):
        """Står felterne stille? Mens der rulles, aflæses intet."""
        prev, self._prev = self._prev, list(zip(tiles, sigs))
        if prev is None:
            return False
        n = sum(any(abs(t[0] - u[0]) <= 1 and abs(t[1] - u[1]) <= 1 and float(np.abs(s - v).mean()) < 14
                    for u, v in prev) for t, s in self._prev)
        return n >= 0.6 * len(tiles)

    def _safe(self, tiles, sigs, x_left, img, sc, info, now):
        self.moving = not self._still(tiles, sigs, sc)
        if self.moving:
            return
        bar = find_scrollbar(img, x_left, sc)
        if self.fresh or self.current is None:
            # lige åbnet: en safe, vi kender, eller en ny?
            best = max(self.safes, key=lambda c: c.agreement(tiles, sigs, x_left, sc), default=None)
            if best is None or best.agreement(tiles, sigs, x_left, sc) < 0.6:
                best = Container()
            self.current, self.fresh = best, False
        off = self.current.locate(tiles, sigs, bar, x_left, sc)
        if off is None:
            # ligner ikke det, vi husker. Bliver det ved i 0,6 s, er det en anden beholder
            self._lost = self._lost or now
            if now - self._lost > 0.6:
                self.fresh, self._lost = True, None
                if self.current in self.safes and self.current.agreement(tiles, sigs, x_left, sc) >= 0.6:
                    self.safes.remove(self.current)      # samme safe, men flyttet helt rundt: start forfra
            return
        self._lost = None
        self.current.apply(off, bar, sc)
        self._store(self.current, tiles, sigs, x_left, img, sc, info, now)
        self.view = (x_left, off, sc)
        k = self.current.kind()
        self.safes = [self.current] + [c for c in self.safes if c is not self.current and (k is None or c.kind() != k)]

    @staticmethod
    def _x_left(tiles, x_std, sc):
        """Panelets venstre kant. Den er samme sted hver gang, også når første kolonne er tom."""
        p, x0 = PITCH * sc, min(t[0] for t in tiles)
        n = round((x0 - x_std) / p)
        return x0 - n * p if abs(x0 - x_std - n * p) < 9 * sc else x0

    @staticmethod
    def _store(cont, tiles, sigs, x_left, img, sc, info, now):
        p = PITCH * sc
        for t, sig in zip(tiles, sigs):
            r, c = int(round((t[1] + cont.off - VIEW_TOP * sc) / p)), int(round((t[0] - x_left) / p))
            got = info(t)
            if got is None:                 # genkendes stadig (fx fordi musen står over feltet)
                if (r, c) in cont.cells:
                    cont.cells[(r, c)]["seen"] = now
                continue
            slug, n, mark = got
            w, h = max(1, round((t[2] / sc + 8) / PITCH)), max(1, round((t[3] / sc + 2) / PITCH))
            over = [k for k, e in cont.cells.items() if k != (r, c) and
                    k[0] < r + h and r < k[0] + e["h"] and k[1] < c + w and c < k[1] + e["w"]]
            if over and not closed_below(img, t, sc) and any(now - cont.cells[k]["seen"] < 5 for k in over):
                continue                    # et infokort dækker bunden, så feltet ser højere ud, end det er
            for k in over:
                del cont.cells[k]
            cont.cells[(r, c)] = {"slug": slug, "n": n, "mark": mark, "w": w, "h": h, "sig": sig, "seen": now,
                                  "kind": tile_kind(sig), "thumb": thumbnail(img, t, w, h)}
        # felter, der ikke er set i 0,6 s, er flyttet, hvis pladsen nu er tom (og ikke bare dækket)
        lo, hi = cont.visible(sc)
        for (r, c), e in list(cont.cells.items()):
            if lo <= r and r + e["h"] <= hi and now - e["seen"] > 0.6 and looks_empty(
                    img, x_left + c * p, VIEW_TOP * sc + r * p - cont.off, e["w"] * p - 8 * sc, e["h"] * p - 2 * sc, sc):
                del cont.cells[(r, c)]

    def empty_spots(self, img, plan, tiles):
        """Planens pladser, der er synlige og tomme lige nu: [(felt på skærmen, item, set-id)]."""
        if not self.view:
            return []
        x_left, off, sc = self.view
        p, out = PITCH * sc, []
        for q in plan["slots"]:
            x, y = x_left + q["c"] * p, VIEW_TOP * sc + q["r"] * p - off
            w, h = q["w"] * p - 8 * sc, q["h"] * p - 2 * sc
            if y < (VIEW_TOP - 4) * sc or y + h > (VIEW_BOTTOM + 2) * sc:
                continue
            if any(t[0] < x + w - 4 and x + 4 < t[0] + t[2] and t[1] < y + h - 4 and y + 4 < t[1] + t[3]
                   for t in tiles):
                continue
            # alle celler i pladsen skal være tomme hver for sig
            if all(looks_empty(img, x + j * p, y + i * p, p - 8 * sc, p - 2 * sc, sc)
                   for i in range(q["h"]) for j in range(q["w"])):
                out.append(((int(x), int(y), int(w), int(h)), q["slug"], q["sid"]))
        return out

    def _snapshot(self):
        return tuple(tuple(sorted((k, e["slug"] or "", e["n"], e["mark"], e["w"], e["h"])
                                  for k, e in c.cells.items())) + (c.rows_total, len(c.seen_rows))
                     for c in self.safes) + tuple(
            tuple(sorted((k, e["slug"] or "", e["n"]) for k, e in c.cells.items())) if c else ()
            for c in (self.other, self.bag)) + (self.current is None,)

    @staticmethod
    def entries(cont):
        return [dict(e, row=k[0], col=k[1]) for k, e in sorted(cont.cells.items())] if cont else []

    def everything(self):
        return [e for c in self.safes + [self.other, self.bag] for e in self.entries(c)]

    def counts(self):
        out = {}
        for e in self.everything():
            if e["slug"]:
                out[e["slug"]] = out.get(e["slug"], 0) + e["n"]
        return out

    def active_slugs(self):
        return {e["slug"] for e in self.everything() if e["mark"] and e["slug"]}

    def on_you(self, db):
        """Hvor mange felter i tasken og bagagerummet hører til hver slags safe."""
        badges = set_badges(db)
        kind = {e["slug"]: badges[s["id"]][0] for s in db["sets"] for e in s["items"]}
        out = {k: 0 for k in KINDS}
        for e in self.entries(self.other) + self.entries(self.bag):
            if e["slug"] in kind:
                out[kind[e["slug"]]] += 1
        return out

    def auto_kind(self, db):
        """Hvilken plan skal vises: den åbne safes, ellers den, du har mest med til."""
        k = self.current.kind() if self.current else None
        if k:
            return k
        n = self.on_you(db)
        return "U" if n["U"] > n["R"] else "R"

    def state(self, db, enabled=None, sizes=None, stacks=3, kind=None):
        """Alt det, sorterings-visningen tegner. kind = "R", "U", "B" eller None (vælg selv)."""
        kind = kind or self.auto_kind(db)
        shown = ("B",) if kind == "B" else ("R", "U")       # grønne sets vises kun, når man vælger dem
        safe = next((c for c in self.safes if c.kind() == kind), None)
        if safe is None and self.current and self.current.kind() is None:
            safe = self.current                             # en tom eller blandet safe, du står ved
        rest = [e for c in self.safes + [self.other, self.bag] if c is not safe for e in self.entries(c)]
        rows = (safe.rows_total if safe else None) or self.default_rows
        plan = make_plan(db, sizes or {}, enabled, self.entries(safe), rest, rows, stacks, (kind,))
        status = set_status(db, self.counts(), enabled, self.active_slugs(), shown)
        return {"status": status, "own": owners(db, enabled, shown), "plan": plan, "kind": kind,
                "unseen": len(set(range(rows)) - safe.seen_rows) if safe else 0, "safe_seen": safe is not None,
                "here": safe is not None and safe is self.current, "on_you": self.on_you(db),
                "ready": sum(s["full"] for s in status), "value": sum(s["full"] * s["value"] for s in status)}
