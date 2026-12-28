"""Test af resten af programmet uden spil: python build/test_app.py

Bruger en midlertidig brugermappe og efterlignede felter. Rører hverken dine egne indstillinger eller nettet."""
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile

HOME = tempfile.mkdtemp()
os.environ["ROBRUN_USERDIR"] = HOME
os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = HOME       # launcher.py bruger dem direkte
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "app"), ROOT]

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import app as A  # noqa: E402
import launcher  # noqa: E402
import paths  # noqa: E402
import recognizer as R  # noqa: E402
import sorting as S  # noqa: E402
import sync  # noqa: E402


def draw(img, x, y, w, h, icon, scale, rarity, n=1):
    """Et felt som i spillet: grå top, sjældenhedens farve nedad, ikonet i midten, stak-tal nederst til højre."""
    t = (np.arange(h) / h)[:, None] ** 1.3
    t[:3] = 0
    tile = np.repeat((38 * (1 - t) + np.array(R.RARITY_BGR.get(rarity, (38, 110, 47))) * t)[:, None], w, 1)
    ic = cv2.resize(icon, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    oy, ox = max(3, (h - ic.shape[0]) // 2 + 1), max(0, (w - ic.shape[1]) // 2)
    a = ic[:, :, 3:] / 255.0
    part = tile[oy:oy + ic.shape[0], ox:ox + ic.shape[1]]
    part[:] = ic[:, :, :3] * a + part * (1 - a)
    tile = tile.astype(np.uint8)
    if n > 1:
        cv2.putText(tile, str(n), (w - 9 * len(str(n)) - 6, h - 8), 0, 0.45, (235, 235, 235), 1, cv2.LINE_AA)
    img[y:y + h, x:x + w] = tile


def blank():
    return np.full((1080, 1920, 3), 58, np.uint8)


class FakeCapture:
    active = False
    frame = None


class Recognizing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rec = R.Recognizer(only_keep=True)
        cls.rec.prepare_fast(1080)
        cls.sizes = S.load_sizes(R.DATA)

    def icon(self, slug):
        return next((it, ic, k) for it, ic, k in self.rec.items if it["slug"] == slug)

    def vault(self, slugs):
        """Felter ved siden af hinanden i tasken og bagagerummet: slug -> felt."""
        img, spots = blank(), {}
        for i, slug in enumerate(slugs):
            it, ic, k = self.icon(slug)
            x, y = (614 if i < 6 else 1119) + 76 * (i % 6), 268
            draw(img, x, y, 68, 74, ic, k, it.get("rarity"))
            spots[slug] = (x, y, 68, 74)
        return img, spots

    def test_every_collectable(self):
        """Alle collectables genkendes, med og uden stak-tal (Dental Loupes blev aldrig fundet før 1.9.0)."""
        wrong, n = [], 0
        for it, ic, k in self.rec.items:
            w, h = (self.sizes.get(it["slug"], (1, 1))[i] * 76 - (8, 2)[i] for i in (0, 1))
            if it["slug"].startswith("_") or ic.shape[0] * k > h - 3 or ic.shape[1] * k > w:
                continue
            for count in (1, 12):
                img = blank()
                draw(img, 614, 192, w, h, ic, k, it.get("rarity"), count)
                hit = self.rec.recognize_tile(img, (614, 192, w, h))
                n += 1
                if not hit or hit["slug"] != it["slug"]:
                    wrong.append((it["slug"], count, hit and hit["slug"]))
        self.assertEqual(wrong, [])
        self.assertGreater(n, 200)

    def live(self, img, r=None):
        r = r or A.Recognition(self.rec, FakeCapture(), dict(A.DEFAULT_CONFIG))
        r.analyze(img)
        end = time.time() + 10
        while r.pending and time.time() < end:
            time.sleep(0.005)
        return r, r.analyze(img)

    def test_live_and_new_icons(self):
        slugs = ["sugi-earrings", "airheads-headphones", "zipit-condoms"]
        img, spots = self.vault(slugs)
        r, keep = self.live(img)
        self.assertEqual(sorted(keep), sorted(spots.values()))
        self.assertEqual(len(r.all_tiles[0]), 3)
        self.assertEqual(r.analyze(blank()) and r.vault_open, True)      # lukker først efter 0,7 s
        # nye ikoner: den nye genkender tages i brug ved næste billede, og alt gammelt er glemt
        new = R.Recognizer(only_keep=True)
        new.enabled_sets = set()
        new.prepare_fast(1080)
        r.reset(new)
        self.assertIsNot(r.rec, new)
        self.assertEqual(self.live(img, r)[1], [])
        self.assertIs(r.rec, new)
        self.assertIsNone(r.error)

    def test_click(self):
        img, spots = self.vault(["sugi-earrings", "airheads-headphones"])
        tiles = R.find_tiles(img)
        self.assertEqual(sorted(tiles), sorted(spots.values()))
        self.assertIsNone(R.tile_from_grid(img, 100, 900, tiles))        # ude i spillet: intet felt
        self.assertIsNone(R.tile_from_grid(img, 900, 1000, tiles))
        self.assertEqual(R.tile_from_grid(img, 614 + 76 * 3 + 20, 300, tiles)[:2], (614 + 76 * 3, 268))

    def test_empty_picture(self):
        for img in (blank(), np.zeros((1080, 1920, 3), np.uint8), np.full((1440, 2560, 3), 38, np.uint8)):
            self.assertEqual(R.find_tiles(img), [])


class Fetching(unittest.TestCase):
    def test_shared_corrections(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("collections.json", json.dumps(R.load_db()))
            z.writestr("ikoner/ikoner.json", "[]")
            for bad in ("../ude.txt", "ikoner/..\\..\\ude.txt", "C:/ude.txt", "andet.py"):
                z.writestr(bad, "x")
        pack = buf.getvalue()
        man = {"rev": 3, "zip": "faelles-3.zip", "sha256": hashlib.sha256(pack).hexdigest()}
        files = {"m": json.dumps(man).encode(), "z": pack}
        old = sync.source, sync._release, sync.http
        sync.source = lambda: ("a/b", None)
        sync._release = lambda *_: {"assets": [{"name": "data.json", "url": "m"}, {"name": "faelles-3.zip", "url": "z"}]}
        sync.http = lambda method, url, *a, **k: files[url]
        try:
            self.assertIn("nr. 3", sync.check())
            self.assertIsNone(sync.check())                              # har den allerede
            got = sorted(os.path.relpath(os.path.join(d, f), paths.SHARED).replace(os.sep, "/")
                         for d, _, fs in os.walk(paths.SHARED) for f in fs)
            self.assertEqual(got, ["collections.json", "ikoner/ikoner.json", "rev.json"])
            files["z"] = pack[:-1] + b"?"
            with self.assertRaises(RuntimeError):                        # beskadiget pakke: behold den gamle
                sync.check(force=True)
            self.assertEqual(sync.local_rev()["rev"], 3)
        finally:
            sync.source, sync._release, sync.http = old
            import shutil
            shutil.rmtree(paths.SHARED, ignore_errors=True)

    def test_update(self):
        """Opdateringen hentes, pakkes ud og bruges. En beskadiget pakke ændrer ingenting."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("version.json", '{"version": "99.0.0"}')
            z.writestr("app/app.py", "")
        pack = buf.getvalue()

        class Reply(io.BytesIO):
            headers = {}

        class Source:
            repo, sha = "a/b", "forkert"

            def __init__(self, *_):
                pass

            def open(self, name, *_):
                man = {"version": "99.0.0", "runtime": launcher.RUNTIME, "zip": "p.zip", "sha256": self.sha}
                return Reply(json.dumps(man).encode() if name == "manifest.json" else pack)

        class Quiet:
            def __init__(self, *_):
                self.pct, self.done = 0, False
        old = launcher.Source, launcher.Progress
        launcher.Source, launcher.Progress = Source, Quiet
        try:
            before = launcher.current_dir()
            launcher.check_update()
            self.assertEqual(launcher.current_dir(), before)
            Source.sha = hashlib.sha256(pack).hexdigest()
            launcher.check_update()
            self.assertTrue(launcher.current_dir().endswith("99.0.0"))
        finally:
            launcher.Source, launcher.Progress = old
            os.environ.pop("ROBRUN_UPDATED", None)


class MenuTest(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError as e:
            self.skipTest("ingen skærm: %s" % e)
        import menu
        self.M, self.menu = menu, menu.Menu(self.root)

    def test_settings_and_sets(self):
        M, m = self.M, self.menu
        for page in ("sets", "items", "add", "icons", "share"):
            m.show(page)
            self.root.update()
        # videoen har ændret en indstilling, mens menuen var åben: den må ikke blive skrevet tilbage
        paths.write_json(paths.CONFIG_PATH, {"sort_view": True})
        m.cfg = {"sort_view": False, "disabled_sets": [34]}
        M.save_cfg(m.cfg)
        self.assertEqual(M.load_cfg(), {"sort_view": True, "disabled_sets": [34]})
        # et nyt set må ikke arve fravalget fra et slettet set med samme nummer
        d = M.SetDialog(m, None)
        d.name.set("Test")
        d.ok()
        self.assertEqual(m.db["sets"][-1]["id"], 34)
        self.assertEqual(M.load_cfg()["disabled_sets"], [])
        m.close()
        os.remove(R.USER_DB)
        os.remove(paths.CONFIG_PATH)


if __name__ == "__main__":
    unittest.main()
