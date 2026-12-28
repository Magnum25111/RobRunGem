"""Test af sorteringen uden spil: python build/test_sorting.py"""
import os
import sys
import unittest

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import recognizer as R  # noqa: E402
import sorting as S  # noqa: E402

DB = {"sets": [
    {"id": 0, "crate": "Rare Collection Crate", "crate_value": 150000,
     "items": [{"slug": "a", "qty": 1}, {"slug": "b", "qty": 2}]},
    {"id": 1, "crate": "Collection Crate", "crate_value": 50000,
     "items": [{"slug": "a", "qty": 1}, {"slug": "c", "qty": 1}]}]}


BOTTOM = {"R": (110, 58, 100), "U": (28, 150, 175), "B": (38, 76, 45)}


def stamp(img, x, y, w, h, n, color="R", mark=0):
    """Tegner et felt som i spillet: ensfarvet top, sjældenhedens farve nedad, stak-tal nederst til højre."""
    bot = np.array(BOTTOM[color], float)
    for i in range(h):
        t = 0 if i < 3 else (i / h) ** 1.2
        img[y + i, x:x + w] = (38 * (1 - t) + bot * t).astype(np.uint8)
    rng = np.random.RandomState(mark)
    pic = cv2.resize(rng.randint(0, 255, (4, 4, 3), np.uint8), (w - 24, 34), interpolation=cv2.INTER_NEAREST)
    img[y + 14:y + 48, x + 12:x + w - 12] = pic
    if n > 1:
        for k, d in enumerate(reversed(str(n))):
            g = S.GLYPHS[d][1:-1, 1:-1]
            gy, gx = y + h - 20, x + w - 8 - 8 * k
            img[gy:gy + 11, gx:gx + 6][g == 255] = (230, 230, 230)


def scene(rows, scroll=0, total=None, color="R", bar_error=0, tip=None):
    """rows: {(række, kolonne): antal}. scroll i pixels, også midt i en række, med klip øverst og nederst."""
    img = np.full((1080, 1920, 3), (58, 58, 55), np.uint8)
    height = (total or 9) * 76
    sheet = np.full((height + 700, 460, 3), (58, 58, 55), np.uint8)
    for r in range(total or 9):
        for c in range(6):
            sheet[r * 76:r * 76 + 74, c * 76:c * 76 + 68] = 44
    for (r, c), n in rows.items():
        stamp(sheet, c * 76, r * 76, 68, 74, n, color, r * 7 + c)
    img[192:876, 614:614 + 460] = sheet[int(scroll):int(scroll) + 684]
    if total:
        length = int(round(684 * 684 / height)) + bar_error
        top = 195 + int(round(scroll * (678 - length) / max(1, height - 684)))
        img[top:top + length, 614 + 459:614 + 463] = (155, 160, 162)
    if tip:                     # infokort oven på nogle felter
        x, y = tip
        img[y:y + 200, x:x + 220] = 24
        cv2.putText(img, "Item info", (x + 10, y + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (230, 230, 230), 2)
        for i in range(5):
            img[y + 60 + i * 25:y + 70 + i * 25, x + 10:x + 190] = 160
    return img


def feed(inv, img, now, times=3):
    for i in range(times):
        inv.update(img, R.find_tiles(img), lambda t: ("a", S.read_count(img, t), False), now + i * 0.05)


class Sorting(unittest.TestCase):
    def test_digits(self):
        for n in (1, 2, 3, 7, 10, 18, 27, 45, 69, 130):
            img = scene({(0, 0): n})
            t = R.find_tiles(img)
            self.assertEqual(len(t), 1)
            self.assertEqual(S.read_count(img, t[0]), n)

    def test_status(self):
        st = S.set_status(DB, {"a": 3, "b": 5})
        self.assertEqual([(s["id"], s["full"], s["lack"]) for s in st], [(0, 2, 0), (1, 0, 1)])
        self.assertEqual([r["missing"] for r in st[0]["rows"]], [0, 1])
        self.assertEqual(S.owners(DB), {"a": 0, "b": 0, "c": 1})
        self.assertEqual([s["id"] for s in S.set_status(DB, {"a": 1}, enabled={1})], [1])

    def check_plan(self, plan):
        used = [(p["r"] + i, p["c"] + j) for p in plan["slots"] for i in range(p["h"]) for j in range(p["w"])]
        used += [(r + i, c + j) for e, r, c in plan["extra"] for i in range(e["h"]) for j in range(e["w"])]
        self.assertEqual(len(used), len(set(used)))
        self.assertTrue(all(0 <= c < 6 and 0 <= r < plan["rows"] for r, c in used))

    def test_plan_real_data(self):
        db, sizes = R.load_db(), S.load_sizes(R.DATA)
        self.assertEqual({i["slug"] for i in db["items"]} - set(sizes), set())
        badges = S.set_badges(db)
        for n in (3, 4):
            plan = S.make_plan(db, sizes, None, [], [], 28, n)
            self.check_plan(plan)
            fits = [badges[i] for i in plan["fits"]]
            self.assertEqual(fits[:3], ["R1", "R2", "R3"])
            for sid in plan["fits"]:
                for e in next(s for s in db["sets"] if s["id"] == sid)["items"]:
                    self.assertEqual(sum(p["slug"] == e["slug"] and p["sid"] == sid for p in plan["slots"]), n)

    def test_plan_per_safe(self):
        """Lilla og guld-safe har plads til alle deres sets med 3 stakke, uanset hvor meget der ligger i dem."""
        db, sizes, badges = R.load_db(), S.load_sizes(R.DATA), S.set_badges(R.load_db())
        full = [{"slug": "zipit-condoms", "w": 1, "h": 1, "row": r, "col": c, "n": 3} for r in range(28) for c in range(6)]
        for k in "RU":
            for safe in ([], full):
                plan = S.make_plan(db, sizes, None, safe, [], 28, 3, (k,))
                self.check_plan(plan)
                self.assertEqual([badges[i] for i in plan["fits"]], ["%s%d" % (k, i) for i in range(1, 11)])

    def test_plan_with_items(self):
        sizes = {"a": (1, 1, 3), "b": (2, 1, 3), "c": (1, 2, 3)}

        def e(slug, w, h, row, col, n=1):
            return {"slug": slug, "w": w, "h": h, "row": row, "col": col, "n": n}
        safe = [e("a", 1, 1, 8, c) for c in range(5)] + [e(None, 2, 2, 5, 0)]
        plan = S.make_plan(DB, sizes, None, safe, [e("b", 2, 1, 0, 0), e(None, 1, 1, 0, 3)], 9)
        self.check_plan(plan)
        got = [p["entry"]["src"] for p in plan["slots"] if p["slug"] == "b" and p["entry"]]
        self.assertEqual(got, ["bag"])                                 # det i tasken har sin plads med det samme
        # alt i safen er med, men ukendte ting i tasken skal ikke i safen
        placed = [p["entry"] for p in plan["slots"] if p["entry"]] + [x for x, _, _ in plan["extra"]]
        self.assertEqual(len(placed), len(safe) + 1)
        # de faste pladser flytter sig ikke, fordi man har noget
        empty = S.make_plan(DB, sizes, None, [], [], 9)
        spots = lambda p: [(q["slug"], q["r"], q["c"]) for q in p["slots"]]  # noqa: E731
        self.assertEqual(spots(plan), spots(empty))

    def fill(self, total=28, seed=1):
        rng = np.random.RandomState(seed)
        return {(r, c): 1 + rng.randint(3) for r in range(total) for c in range(6) if rng.rand() < 0.8}

    def test_scroll(self):
        """Rul ned og op igen i ujævne ryk, også midt i rækker, mens bjælken måles 1 pixel forkert."""
        rows, end = self.fill(), 28 * 76 - 684
        rng = np.random.RandomState(3)
        inv, now, pos = S.Inventory(), 0.0, 0
        steps = [0]
        while pos < end:
            pos = min(end, pos + int(rng.randint(60, 420)))
            steps.append(pos)
        while pos > 0:
            pos = max(0, pos - int(rng.randint(60, 420)))
            steps.append(pos)
        for i, y in enumerate(steps):
            now += 1
            if i:                                         # billeder midt i bevægelsen
                for f in (0.3, 0.7):
                    img = scene(rows, steps[i - 1] + (y - steps[i - 1]) * f, 28)
                    inv.update(img, R.find_tiles(img), lambda t: ("a", S.read_count(img, t), False), now - 0.5 + f / 9)
            feed(inv, scene(rows, y, 28, bar_error=int(rng.randint(-1, 2))), now)
        got = {k: e["n"] for k, e in inv.safes[0].cells.items()}
        self.assertEqual(got, rows)
        self.assertEqual(len(inv.safes), 1)
        self.assertEqual(inv.safes[0].rows_total, 28)
        self.assertEqual(inv.state(DB)["unseen"], 0)

    def test_scroll_without_bar(self):
        """Kan bjælken pludselig ikke ses, bruges felterne, og intet bliver blandet sammen."""
        rows = self.fill()
        inv = S.Inventory()
        feed(inv, scene(rows, 0, 28), 0)
        for i, y in enumerate((150, 380, 600, 900, 1200, 1444)):
            img = scene(rows, y, 28)
            img[150:900, 614 + 452:614 + 475] = 58
            feed(inv, img, i + 1)
        for k, e in inv.safes[0].cells.items():
            self.assertEqual(e["n"], rows[k])
        self.assertEqual(len(inv.safes[0].cells), len(rows))

    def test_tooltip_and_move(self):
        rows = self.fill()
        inv = S.Inventory()
        feed(inv, scene(rows, 0, 28), 0)
        before = len(inv.safes[0].cells)
        for i in range(4):                                # infokort dækker felter i 4 sekunder
            feed(inv, scene(rows, 0, 28, tip=(700, 260)), 1 + i)
        self.assertEqual(len(inv.safes[0].cells), before)
        k = min(rows)
        free = next((r, c) for r in range(8) for c in range(6) if (r, c) not in rows)
        moved = {q: n for q, n in rows.items() if q != k}
        moved[free] = 3
        for i in range(3):
            feed(inv, scene(moved, 0, 28), 6 + i)
        self.assertNotIn(k, inv.safes[0].cells)
        self.assertEqual(inv.safes[0].cells[free]["n"], 3)

    def test_sorting_in_place(self):
        """Items, der allerede ligger rigtigt, blandet med ens items andre steder (fejlen i 1.7.0)."""
        rows = {(0, 0): 3, (0, 1): 2, (4, 4): 1, (6, 2): 3}
        inv = S.Inventory()
        feed(inv, scene(rows, 0, 28), 0)
        plan = inv.state(DB, None, {"a": (1, 1, 3), "b": (1, 1, 3)})["plan"]
        self.check_plan(plan)
        self.assertTrue(all("thumb" in p["entry"] for p in plan["slots"] if p["entry"]))
        self.assertEqual(sum(p["entry"] is not None for p in plan["slots"]) + len(plan["extra"]), 4)
        spot = next(p for p in plan["slots"] if p["slug"] == "a")
        rows = {(spot["r"], spot["c"]): 3, (8, 5): 1}
        inv.reset()
        feed(inv, scene(rows, 0, 28), 9)
        plan = inv.state(DB, None, {"a": (1, 1, 3), "b": (1, 1, 3)})["plan"]
        here = next(p["entry"] for p in plan["slots"] if (p["r"], p["c"]) == (spot["r"], spot["c"]))
        self.assertEqual((here["row"], here["col"], here["n"]), (spot["r"], spot["c"], 3))

    def test_two_safes(self):
        lilla, guld = self.fill(seed=1), self.fill(seed=2)
        guld = {(r, c): n for (r, c), n in guld.items() if r < 9}
        inv = S.Inventory()
        feed(inv, scene(lilla, 0, 28), 0)
        self.assertEqual(inv.state(DB)["kind"], "R")
        inv.close()
        feed(inv, scene({(r, 5 - c): n for (r, c), n in guld.items()}, 0, 28, "U"), 10)
        self.assertEqual(inv.state(DB)["kind"], "U")
        self.assertEqual({c.kind() for c in inv.safes}, {"R", "U"})
        n = sum(len(c.cells) for c in inv.safes)
        inv.close()
        feed(inv, scene(lilla, 0, 28), 20)                # den lilla genkendes igen
        self.assertEqual(sum(len(c.cells) for c in inv.safes), n)
        self.assertEqual(inv.current.kind(), "R")
        inv.close()
        bag = np.full((1080, 1920, 3), (58, 58, 55), np.uint8)
        stamp(bag, 1119, 192, 68, 74, 3)
        stamp(bag, 1195, 192, 68, 74, 2)
        feed(inv, bag, 30)                                # kun tasken åben: begge safes huskes
        self.assertEqual(sum(len(c.cells) for c in inv.safes), n)


if __name__ == "__main__":
    unittest.main()
