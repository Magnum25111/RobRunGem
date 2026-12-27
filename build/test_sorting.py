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
        self.assertEqual(S.assign(st), {"a": 0, "b": 0})
        self.assertEqual([s["id"] for s in S.set_status(DB, {"a": 1}, enabled={1})], [1])

    def test_layout_no_overlap(self):
        st = S.set_status(DB, {"a": 3, "b": 5, "c": 1})
        es = [{"slug": s, "w": w, "h": h} for s, w, h in
              [("a", 2, 1), ("b", 1, 2), ("a", 1, 1), (None, 4, 2), ("c", 1, 1), ("b", 2, 1), (None, 1, 1)]]
        lay, rows = S.plan_layout(es, S.assign(st), st)
        used = [(r + i, c + j) for e, r, c in lay for i in range(e["h"]) for j in range(e["w"])]
        self.assertEqual(len(lay), len(es))
        self.assertEqual(len(used), len(set(used)))
        self.assertTrue(all(c < 6 for _, c in used))
        self.assertEqual(rows, max(r for r, _ in used) + 1)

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


if __name__ == "__main__":
    unittest.main()
