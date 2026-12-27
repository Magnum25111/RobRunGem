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


def stamp(img, x, y, w, h, n):
    """Tegner et felt som i spillet: ensfarvet top, farve nedad, stak-tal nederst til højre."""
    for i in range(h):
        img[y + i, x:x + w] = (38, 38, 38) if i < 3 else (38 + i // 2, 38, 38 + i // 2)
    if n > 1:
        for k, d in enumerate(reversed(str(n))):
            g = S.GLYPHS[d][1:-1, 1:-1]
            gy, gx = y + h - 20, x + w - 8 - 8 * k
            img[gy:gy + 11, gx:gx + 6][g == 255] = (230, 230, 230)


def scene(rows, scroll=0, total=None):
    """rows: {(række, kolonne): antal}. scroll i pixels."""
    img = np.full((1080, 1920, 3), (58, 58, 55), np.uint8)
    for (r, c), n in rows.items():
        y = 192 + r * 76 - scroll
        if 192 <= y and y + 74 <= 876:
            stamp(img, 614 + c * 76, y, 68, 74, n)
            img[y + 20:y + 40, 614 + c * 76 + 10:614 + c * 76 + 40] = ((r * 37) % 200, (c * 41) % 200, 90)
    if total:
        length = int(684 * 684 / (total * 76))
        top = 195 + int(scroll * length / 684)
        img[top:top + length, 614 + 459:614 + 463] = (155, 160, 162)
    return img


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
        self.assertEqual(spots(plan), spots(empty)[:len(plan["slots"])])

    def test_scroll(self):
        rows = {(r, c): 1 + (r + c) % 3 for r in range(28) for c in range(6)}
        inv, now = S.Inventory(), 0.0
        for scroll in list(range(0, 28 * 76 - 684, 190)) + [28 * 76 - 684, 700, 0]:
            now += 2
            img = scene(rows, scroll, 28)
            inv.update(img, R.find_tiles(img), lambda t: ("a", S.read_count(img, t), False), now)
        self.assertEqual(inv.counts(), {"a": sum(rows.values())})
        self.assertEqual(inv.unseen_rows(), 0)

    def test_move_and_reopen(self):
        inv = S.Inventory()

        def see(rows, now):
            img = scene(rows)
            inv.update(img, R.find_tiles(img), lambda t: ("a", S.read_count(img, t), False), now)
        see({(0, 0): 2, (0, 1): 3, (3, 0): 1}, 0)
        see({(0, 0): 2, (1, 1): 3, (3, 0): 1}, 2)          # flyttet et felt
        self.assertEqual(inv.counts(), {"a": 6})
        inv.close()
        see({(0, 3): 2, (1, 4): 2}, 10)                    # en anden beholder
        self.assertEqual(inv.counts(), {"a": 4})

    def test_safe_remembered_with_bag_only(self):
        inv = S.Inventory()

        def see(img, now):
            inv.update(img, R.find_tiles(img), lambda t: ("a", S.read_count(img, t), False), now)
        see(scene({(0, 0): 2, (1, 1): 3}, 0, 28), 0)
        inv.close()
        bag = np.full((1080, 1920, 3), (58, 58, 55), np.uint8)
        stamp(bag, 1119, 192, 68, 74, 3)
        see(bag, 20)
        self.assertEqual(inv.counts(), {"a": 8})
        self.assertEqual(inv.rows(), 28)


if __name__ == "__main__":
    unittest.main()
