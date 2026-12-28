"""Rob Run - Gem-hjaelper (live video).

Kigger KUN paa skaermbilledet, via Windows' egen skaermoptagelse (Desktop Duplication,
samme teknik som OBS og Discord). Laeser ikke spillets filer eller hukommelse, og sender
ingen taster eller klik til spillet. Videoen vises 1:1 paa din ANDEN skaerm.

Taster i videovinduet:  G = sortér efter sets   S = vaelg sets   E = editor   F = vis/skjul fps   Q = luk
Klik paa et felt i videoen for at rette hvad det er (fx "det her er X, skal gemmes").
"""
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recognizer as R  # noqa: E402
import sorting  # noqa: E402

import paths  # noqa: E402
CONFIG_PATH = paths.CONFIG_PATH
CACHE_PATH = paths.CACHE_PATH
ERROR_PATH = os.path.join(paths.USERDIR or HERE, "fejl.txt")
KLIK_DIR = os.path.join(paths.USER, "_klik")
WATCH = [R.USER_DB, R.USER_ICONS_JSON, R.SHARED_DB, R.SHARED_ICONS_JSON]   # aendres de, genindlaeses genkendelsen
DEFAULT_CONFIG = {
    "game_monitor": "auto",    # "auto" = skaermen laengst til venstre, ellers 1, 2, ...
    "window_monitor": "auto",  # "auto" = en anden skaerm end spillets
    "max_fps": 144,            # loft for videoen (saet til din anden skaerms Hz)
    "recognize_per_second": 15,
    "show_fps": True,
    "show_cursor": True,       # vis musens plads i spillet som en pil i videoen
    "disabled_sets": [],
    "sort_view": False,        # sortering efter sets (tast G)
    "sort_stacks": 3,          # plads til saa mange stakke af hvert item i planen (tast 3 / 4)
    "safe_rows": 28,           # raekker i din safe, indtil programmet selv har set den (Large Safe = 28)
}


# ---------------------------------------------------------------- opsaetning
def dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        cfg.update(json.load(open(CONFIG_PATH, encoding="utf-8")))
    except Exception:
        pass
    return cfg


pick_monitors = paths.pick_monitors


# ---------------------------------------------------------------- skaermoptagelse
class Capture:
    """Seneste billede af spilskaermen. Bruger dxcam (hurtig) og falder tilbage til mss."""

    def __init__(self, game_mon, max_fps):
        self.mon = game_mon
        self.frame = None
        self.frame_id = 0
        self.new_frame = threading.Event()     # vaekker genkendelsen, saa vinduet kommer frem med det samme
        self.cap_fps = 0.0
        self.backend = "mss"
        self.running = True
        self.active = False        # True = vault aaben -> fuld fart. False = kig kun 5 gange i sekundet
        self.max_fps = max_fps
        self.cam = self._open_dxcam(max_fps)
        threading.Thread(target=self._loop, daemon=True).start()

    def _open_dxcam(self, max_fps):
        try:
            import dxcam
        except Exception:
            return None
        try:
            with paths.screens() as sct:
                ref = np.asarray(sct.grab(self.mon))[:, :, :3]
            ref_s = cv2.resize(ref, (160, 90))
            best = None
            for d, o, w, h in re.findall(r"Device\[(\d+)\] Output\[(\d+)\]: Res:\((\d+), (\d+)\)",
                                         dxcam.output_info()):
                if (int(w), int(h)) != (self.mon["width"], self.mon["height"]):
                    continue
                cam = dxcam.create(device_idx=int(d), output_idx=int(o), output_color="BGR")
                f = cam.grab(new_frame_only=False)
                if f is None:
                    continue
                diff = float(np.abs(cv2.resize(f, (160, 90)).astype(int) - ref_s).mean())
                if best is None or diff < best[0]:
                    best = (diff, cam)
            if best is None:
                return None
            cam = best[1]
            self.backend = "dxcam"
            return cam
        except Exception:
            return None

    def _loop(self):
        n, t0 = 0, time.perf_counter()
        sct = None if self.cam else paths.screens()
        while self.running:
            t_start = time.perf_counter()
            try:
                if self.cam:
                    f = self.cam.grab(new_frame_only=False)
                else:
                    f = np.asarray(sct.grab(self.mon))[:, :, :3].copy()
            except Exception:
                f = None
            if f is not None:
                self.frame = f
                self.frame_id += 1
                self.new_frame.set()
                n += 1
            dt = time.perf_counter() - t0
            if dt >= 1.0:
                self.cap_fps, n, t0 = n / dt, 0, time.perf_counter()
            period = 1.0 / max(1, self.max_fps) if self.active else 0.1
            rest = period - (time.perf_counter() - t_start)
            if rest > 0:
                time.sleep(rest)

    def stop(self):
        self.running = False
        try:
            if self.cam:
                self.cam.release()
        except Exception:
            pass


# ---------------------------------------------------------------- genkendelse (koerer ved siden af)
def tile_key(img, t):
    x, y, w, h = t
    return "%dx%d-%s" % (w, h, hashlib.md5(img[y:y + h:2, x:x + w:2].tobytes()).hexdigest())


def icons_id():
    """Kendemaerke for programmets egne ikoner og items. Skifter, naar en opdatering aendrer dem."""
    h = hashlib.md5()
    for p in (os.path.join(paths.DATA, "collections.json"), os.path.join(paths.DATA, "custom_icons", "custom_icons.json")):
        try:
            with open(p, "rb") as f:
                h.update(f.read())
        except OSError:
            pass
    return h.hexdigest()


def to_rel(hit, t):
    if hit is None:
        return None
    d = dict(hit)
    bx, by, bw, bh = hit["box"]
    d["box"] = (bx - t[0], by - t[1], bw, bh)
    d.pop("sets", None)
    return d


def to_abs(rel, t):
    d = dict(rel)
    bx, by, bw, bh = rel["box"]
    d["box"] = (bx + t[0], by + t[1], bw, bh)
    return d


class Recognition(threading.Thread):
    def __init__(self, rec, capture, cfg):
        super().__init__(daemon=True)
        self.rec, self.capture, self.cfg = rec, capture, cfg
        self.running = True
        self.results = []          # seneste resultat (bruges af videoen)
        self.vault_open = False
        self.last_vault_frame = None
        self.error = None          # seneste fejl (skrives ogsaa i fejl.txt)
        self.sort_on = bool(cfg.get("sort_view"))
        self.sort_stacks = 4 if cfg.get("sort_stacks") == 4 else 3
        self.sizes = sorting.load_sizes(paths.DATA)
        self.inventory = sorting.Inventory(int(cfg.get("safe_rows") or 28))
        self.sort_kind = None      # "R", "U", "B" eller None = den safe, der er aaben
        self.sort_empty = []       # tomme pladser i safen: [(felt, item, set-id)]
        self.sort_state = None     # det sorterings-visningen tegner (skiftes ud paa en gang)
        self.sort_tiles = []       # [(felt, set-id eller None)] for felterne paa skaermen lige nu
        self.sort_key = None
        self.meta = {}             # felt-indhold -> (antal, lup)
        self.known = {}            # feltstoerrelse -> [(lille billede, svar)] til felter der ligner hinanden
        self.wanted = set()        # felter der er paa skaermen lige nu (gamle opgaver springes over)
        self.last_seen = 0.0
        self.cache = {}
        self.cache_id = icons_id()
        try:
            data = json.load(open(CACHE_PATH, encoding="utf-8"))
            if data.pop("_ikoner", None) != self.cache_id:      # nye ikoner i en opdatering: glem gamle svar
                data = {}
            self.cache = {k: v for k, v in data.items()
                          if v and not v["slug"].startswith("wiki:") and not v["slug"].startswith("_")}
        except Exception:
            pass
        self.dirty = False
        self.new_rec = None        # ny genkender, der tages i brug foer naeste billede
        self.pos_memory = {}       # felt-position -> (gem?, tidspunkt)
        self.shown = {}            # felt-position -> (rektangel, sidst set som gem)
        self.all_tiles = ([], 0.0)     # alle felter paa hele skaermen (til klik), fundet ca. 3 gange i sekundet
        self.pending = set()
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) // 2))

    def similar(self, img, t):
        """Svar fra et felt, der ser ens ud (kun stak-tallet eller et par pixels er anderledes), ellers "missing"."""
        lst = self.known.get(self.rec.tile_class(t[2], t[3], img.shape[0] / 1080.0))
        if not lst:
            return "missing"
        d = np.abs(np.stack([s for s, _ in lst]) - sorting.look(img, t)).mean(axis=(1, 2, 3))
        i = int(d.argmin())
        return lst[i][1] if d[i] < 2.0 else "missing"

    def _recognize(self, img, t, key):
        if key not in self.wanted:       # rullet vaek, inden det blev dets tur
            with self.lock:
                self.pending.discard(key)
            return
        try:
            rec = self.rec
            hit = rec.recognize_tile(img, t)
        except Exception:
            hit = None
        with self.lock:
            if rec is not self.rec:      # genkenderen blev skiftet imens
                self.pending.discard(key)
                return
            self.cache[key] = to_rel(hit, t)
            lst = self.known.setdefault(rec.tile_class(t[2], t[3], img.shape[0] / 1080.0), [])
            lst.append((sorting.look(img, t), self.cache[key]))
            del lst[:-150]
            self.pending.discard(key)
            self.dirty = True

    def log_error(self):
        txt = traceback.format_exc()
        if txt == self.error:
            return
        self.error = txt
        try:
            with open(ERROR_PATH, "w", encoding="utf-8") as f:
                f.write("version %s  %s\n%s" % (paths.version(), time.strftime("%Y-%m-%d %H:%M:%S"), txt))
        except OSError:
            pass

    def reset(self, rec):
        """Ny genkender (efter rettelser). Skiftes foerst mellem to billeder, saa intet aendres midt i en
        udregning, der koerer i en anden traad."""
        self.new_rec = rec

    def _swap(self):
        """Tag den nye genkender i brug, og glem alt der er husket."""
        with self.lock:
            self.rec, self.new_rec = self.new_rec, None
            self.cache = {}
            self.pending = set()
            self.dirty = True
            self.pos_memory = {}
            self.shown = {}
            self.meta = {}
            self.known = {}
            self.inventory.reset()

    def save_cache(self):
        with self.lock:
            if not self.dirty:
                return
            data = {k: v for k, v in list(self.cache.items())[-3000:] if v}
            self.dirty = False
        if not data:
            try:
                os.remove(CACHE_PATH)
            except OSError:
                pass
            return
        try:
            paths.write_json(CACHE_PATH, dict(data, _ikoner=self.cache_id))
        except Exception:
            pass

    def run(self):
        saved = time.time()
        while self.running:
            t0 = time.perf_counter()
            self.capture.new_frame.clear()
            f = self.capture.frame
            if f is not None:
                if self.rec._cache_h != f.shape[0] or getattr(self.rec, "_fast_h", None) != f.shape[0]:
                    self.rec.prepare_fast(f.shape[0])
                try:
                    self.results = self.analyze(f)
                except Exception:
                    # vis aldrig gamle markeringer oven paa nye felter, og gem fejlen, saa den kan findes
                    self.results, self.sort_tiles, self.sort_empty = [], [], []
                    self.log_error()
            if time.time() - saved > 10:
                saved = time.time()
                self.save_cache()
            dt = 1.0 / max(1, self.cfg.get("recognize_per_second", 20))
            if self.sort_on:
                dt = min(dt, 0.033)        # foelg hurtigt med, naar der rulles
            if not self.vault_open:        # lukket: vent paa naeste billede (10 i sekundet)
                self.capture.new_frame.wait(0.2)
                continue
            time.sleep(max(0.005, dt - (time.perf_counter() - t0)))

    def sort_update(self, img, tiles, keys):
        """Tael items i beholderen og regn sets ud (kun naar sorterings-visningen er taendt)."""
        rec = self.rec
        if len(self.meta) > 3000:
            self.meta = {}

        def info(t):
            key = keys[t]
            with self.lock:
                hit = self.cache.get(key, "missing")
            if hit == "missing":
                return None
            m = self.meta.get(key)
            if m is None:
                m = self.meta[key] = (sorting.read_count(img, t), sorting.has_magnifier(img, t))
            return (hit["slug"] if hit and not hit["slug"].startswith("_") else None,) + m

        self.inventory.update(img, tiles, info)
        key = (self.inventory.version, id(rec), frozenset(rec.enabled_sets), self.sort_stacks, self.sort_kind)
        if key != self.sort_key:
            self.sort_state = self.inventory.state(rec.db, rec.enabled_sets, self.sizes, self.sort_stacks,
                                                        self.sort_kind)
            self.sort_key = key
        own = self.sort_state["own"]
        out = []
        edge = 1100 * img.shape[0] / 1080.0
        for t in tiles:
            if self.inventory.moving and t[0] < edge:     # mens der rulles, tegnes intet oven paa safen
                continue
            got = info(t)
            if got is not None:
                out.append((t, own.get(got[0]), got[0]))
        self.sort_tiles = out
        st = self.sort_state
        self.sort_empty = self.inventory.empty_spots(img, st["plan"], tiles) if st["here"] else []

    def analyze(self, img):
        if self.new_rec is not None:
            self._swap()
        tiles = R.find_tiles(img)
        now = time.time()
        if len(tiles) >= 2:          # mindst 2 felter, saa enkelte falske fund ikke aabner vinduet
            self.last_seen = now
            self.last_vault_frame = img      # bruges som stillbillede i "laer ikon"
        # vault regnes for aaben indtil 0,7 s efter sidste fund (undgaar blink)
        self.vault_open = now - self.last_seen < 0.7
        self.capture.active = self.vault_open
        if self.vault_open and now - self.all_tiles[1] > 0.3:
            self.all_tiles = (R.find_tiles(img, x_range=(0, img.shape[1])), now)
        keys = [tile_key(img, t) for t in tiles]
        self.wanted = set(keys)
        with self.lock:
            for t, key in zip(tiles, keys):
                pos = (round(t[0] / 8), round(t[1] / 8), round(t[2] / 8), round(t[3] / 8))
                hit = self.cache.get(key, "missing")
                if hit == "missing" and key not in self.pending:
                    hit = self.similar(img, t)
                    if hit != "missing":
                        self.cache[key] = hit
                if hit == "missing":
                    if key not in self.pending:
                        self.pending.add(key)
                        self.pool.submit(self._recognize, img, t, key)
                    # mens feltet genkendes (fx musen staar over det), brug sidste svar for samme plads
                    mem = self.pos_memory.get(pos)
                    keep = bool(mem and mem[0] and now - mem[1] < 3.0)
                else:
                    keep = bool(hit) and any(s in self.rec.enabled_sets for s in self.rec.item_sets(hit["slug"]))
                    self.pos_memory[pos] = (keep, now)
                if keep:
                    self.shown[pos] = (t, now)
                elif hit != "missing":
                    self.shown.pop(pos, None)
        # vis en groen ramme lidt efter at den forsvandt et enkelt billede (fjerner blink)
        for pos in [p for p, (_, ts) in self.shown.items() if now - ts > 0.3]:
            del self.shown[pos]
        if self.sort_on and self.vault_open and len(tiles) >= 2:
            self.sort_update(img, tiles, dict(zip(tiles, keys)))
        elif not self.vault_open:
            self.inventory.close()
            self.sort_kind = None      # naeste gang vaelges planen igen efter den safe, du aabner
        if len(self.pos_memory) > 500:
            self.pos_memory = {p: v for p, v in self.pos_memory.items() if now - v[1] < 10}
        return [t for t, _ in self.shown.values()] if self.vault_open else []


# ---------------------------------------------------------------- video
def main():
    dpi_aware()
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    cfg = load_config()
    with paths.screens() as sct:
        game_mon, win_mon = pick_monitors(sct.monitors, cfg)
    os.environ["SDL_VIDEO_WINDOW_POS"] = "%d,%d" % (win_mon["left"], win_mon["top"])
    import pygame
    from sort_view import SortView

    rec = R.Recognizer(only_keep=True)
    rec.enabled_sets = set(rec.sets) - set(cfg["disabled_sets"])

    capture = Capture(game_mon, cfg["max_fps"])
    recog = Recognition(rec, capture, cfg)
    recog.start()

    pygame.display.init()
    pygame.font.init()
    W, H = win_mon["width"], win_mon["height"]
    screen = pygame.display.set_mode((W, H), pygame.NOFRAME)
    pygame.display.set_caption("Rob Run - Gem")
    font = pygame.font.SysFont("Segoe UI", 20, bold=True)
    clock = pygame.time.Clock()
    green = (60, 220, 60)

    show_fps = cfg.get("show_fps", True)
    show_cursor = cfg.get("show_cursor", True)

    class _PT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    def game_cursor():
        """Musens plads paa spilskaermen (Windows' egen GetCursorPos: laeser kun hvor musen er,
        roerer ikke spillet). None hvis musen er paa en anden skaerm."""
        if not show_cursor:
            return None
        try:
            pt = _PT()
            if not ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return None
            x, y = pt.x - game_mon["left"], pt.y - game_mon["top"]
        except Exception:
            return None
        if 0 <= x < game_mon["width"] and 0 <= y < game_mon["height"]:
            return (x, y)
        return None

    # pil som Windows' musemarkoer (spidsen i (0, 0))
    ARROW = [(0, 0), (0, 25), (6, 19), (10, 28), (14, 26), (10, 18), (18, 18)]
    last_cursor = [None]
    hwnd = None
    try:
        hwnd = pygame.display.get_wm_info().get("window")
    except Exception:
        pass

    def set_visible(v):
        """Skjul/vis vinduet uden at tage fokus fra spillet."""
        if hwnd:
            try:
                ctypes.windll.user32.ShowWindow(hwnd, 4 if v else 0)  # 4 = vis uden fokus, 0 = skjul
                return
            except Exception:
                pass
        if not v:
            screen.fill((0, 0, 0))
            pygame.display.flip()

    def mtimes():
        return [os.path.getmtime(p) if os.path.exists(p) else 0 for p in WATCH]

    user_mtimes = mtimes()
    reloading = [False]
    message = [None, 0.0]       # (tekst, til tidspunkt)

    def sync_loop():
        """Henter faelles rettelser fra udgiveren ved start og hvert 10. minut."""
        try:
            import sync
        except Exception:
            return
        time.sleep(3)
        while True:
            try:
                msg = sync.check()
                if msg:
                    message[:] = [msg, time.time() + 15]
            except Exception:
                pass
            time.sleep(600)
    threading.Thread(target=sync_loop, daemon=True).start()
    if os.environ.get("ROBRUN_UPDATED"):
        message[:] = ["Opdateret til version %s" % os.environ["ROBRUN_UPDATED"], time.time() + 120]

    def reload_rec():
        try:
            r2 = R.Recognizer(only_keep=True)
            c2 = load_config()
            r2.enabled_sets = set(r2.sets) - set(c2.get("disabled_sets", []))
            if capture.frame is not None:
                r2.prepare_fast(capture.frame.shape[0])
            recog.reset(r2)
            message[:] = ["Rettelser indlæst", time.time() + 3]
        except Exception as e:
            message[:] = ["Fejl i rettelser: %s" % e, time.time() + 8]
        reloading[0] = False

    learn = [None]               # "laer ikon"-tilstand: {"until", "slug", "name", "from_menu"} eller None
    learn_tiles = [[], 0.0]      # felter vist med gult i laer-tilstand (og hvornaar de blev fundet)

    redraw = [False]

    def set_learn(d):
        learn[0] = d
        learn_tiles[1] = 0.0
        redraw[0] = True
        if d is None:
            paths.remove(paths.LEARN_PATH)

    known = {}                   # felter set de sidste sekunder: (x, y) -> (felt, tidspunkt)

    def remember(tiles):
        now = time.time()
        for t in tiles:
            known[(t[0], t[1])] = (t, now)
        for k in [k for k, (_, ts) in known.items() if now - ts > 15]:
            del known[k]

    def inside(t, fx, fy):
        return t[0] <= fx < t[0] + t[2] and t[1] <= fy < t[1] + t[3]

    def tile_at(fx, fy, frame):
        """Feltet PRAECIS under musen. Spillets egen musemarkoer staar ofte over det felt, du kigger
        paa, og saa ser feltet anderledes ud et oejeblik. Derfor huskes felternes pladser i 15 s."""
        tiles = R.find_tiles(frame, x_range=(0, frame.shape[1]))
        remember(tiles)
        hit = next((t for t in tiles if inside(t, fx, fy)), None)
        if hit is None:
            old = [t for t, _ in sorted(known.values(), key=lambda v: -v[1]) if inside(t, fx, fy)]
            # kun et husket felt, som ikke overlapper et felt, der ses lige nu
            old = [t for t in old if not any(t[0] < u[0] + u[2] and u[0] < t[0] + t[2] and
                                             t[1] < u[1] + u[3] and u[1] < t[1] + t[3] for u in tiles)]
            hit = old[0] if old else None
        if hit is None:          # sidste udvej: regn feltet ud fra gitteret (nabofelternes placering)
            hit = R.tile_from_grid(frame, fx, fy, tiles or [t for t, _ in known.values()])
        return hit

    def on_click(mx, my, frame, s):
        """Klik i videoen: find feltet under musen og aabn rettevinduet for det."""
        if frame is None:
            message[:] = ["Åbn din vault i spillet, og klik så på feltet", time.time() + 4]
            return
        fx, fy = int(mx / s), int(my / s)
        hit_t = tile_at(fx, fy, frame)
        if hit_t is None:
            message[:] = ["Klik midt på et felt (item) for at lære programmet det", time.time() + 4]
            return
        x, y, w, h = hit_t
        pad = 8
        x0, y0 = max(0, x - pad), max(0, y - pad)
        crop = frame[y0:y + h + pad, x0:x + w + pad].copy()
        try:
            guess = recog.rec.recognize_tile(frame, hit_t)
        except Exception:
            guess = None
        lr = learn[0] or {}
        set_learn(None)
        os.makedirs(KLIK_DIR, exist_ok=True)
        cv2.imwrite(os.path.join(KLIK_DIR, "felt.png"), crop)
        paths.write_json(os.path.join(KLIK_DIR, "felt.json"),
                         {"tile": [x - x0, y - y0, w, h], "screen_h": frame.shape[0],
                          "guess": guess and {"slug": guess["slug"], "name": guess["name"],
                                              "score": round(guess["score"], 3)},
                          "preset": lr.get("slug"), "from_menu": bool(lr.get("from_menu"))})
        message[:] = ["Åbner vinduet ...", time.time() + 2]
        subprocess.Popen(paths.script_cmd("item_dialog.py"))

    MENU_BTN = pygame.Rect(W - 130, 8, 120, 36)    # knapper oeverst til hoejre i videoen
    LEARN_BTN = pygame.Rect(W - 330, 8, 190, 36)
    SORT_BTN = pygame.Rect(W - 470, 8, 130, 36)
    sort_lbl = font.render("SORTÉR", True, (214, 242, 74))
    sort_lbl_on = font.render("SORTÉR", True, (20, 20, 20))
    sort_view = SortView(pygame, W, H)
    learn_lbl = font.render("+ NYT IKON", True, (214, 242, 74))
    learn_lbl_on = font.render("ANNULLER", True, (20, 20, 20))
    big = pygame.font.SysFont("Segoe UI", 30, bold=True)
    yellow = (242, 200, 60)
    menu_opened = [0.0]
    menu_lbl = font.render("MENU", True, (214, 242, 74))

    def save_setting(key, value):
        redraw[0] = True
        c = paths.read_json(CONFIG_PATH, {}) or {}
        c[key] = value
        paths.write_json(CONFIG_PATH, c, indent=2)

    def toggle_sort():
        recog.sort_on = not recog.sort_on
        save_setting("sort_view", recog.sort_on)

    def set_stacks(n):
        recog.sort_stacks = n
        save_setting("sort_stacks", n)

    def open_menu(page):
        if time.time() - menu_opened[0] < 2:       # undgaa to menuer ved dobbeltklik
            return
        menu_opened[0] = time.time()
        message[:] = ["Åbner menuen på denne skærm ...", time.time() + 3]
        if paths.menu_running():                    # menuen er allerede aaben: hent den frem
            paths.show_menu(page)
        else:
            subprocess.Popen(paths.script_cmd("menu.py") + [page])

    last_shown = [None, 1.0]     # seneste viste billede og skala (til klik)
    visible = True
    set_visible(False)
    visible = False
    cfg_mtime = os.path.getmtime(CONFIG_PATH) if os.path.exists(CONFIG_PATH) else 0
    last_cfg_check = 0
    frames, fps, t_fps = 0, 0.0, time.perf_counter()
    last_id = -1
    running = True
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_q:
                    running = False
                elif ev.key == pygame.K_f:
                    show_fps = not show_fps
                elif ev.key == pygame.K_g:
                    toggle_sort()
                elif ev.key in (pygame.K_3, pygame.K_4) and recog.sort_on:
                    set_stacks(3 if ev.key == pygame.K_3 else 4)
                elif ev.key == pygame.K_s:
                    open_menu("sets")
                elif ev.key == pygame.K_e:
                    open_menu("add")
                elif ev.key == pygame.K_ESCAPE and learn[0]:
                    set_learn(None)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3 and learn[0]:   # hoejreklik = annuller
                was_menu = learn[0].get("from_menu")
                set_learn(None)
                if was_menu:
                    paths.show_menu()
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if MENU_BTN.collidepoint(ev.pos):
                    open_menu("sets")
                elif SORT_BTN.collidepoint(ev.pos):
                    toggle_sort()
                elif LEARN_BTN.collidepoint(ev.pos):
                    set_learn(None if learn[0] else {"until": time.time() + 90})
                elif recog.sort_on and not learn[0] and sort_view.button_at(ev.pos):
                    b = sort_view.button_at(ev.pos)
                    if b in (3, 4):
                        set_stacks(b)
                    else:
                        recog.sort_kind = b
                        redraw[0] = True
                else:
                    on_click(ev.pos[0], ev.pos[1], last_shown[0], last_shown[1])

        # genindlaes set-valg hvis config.json er aendret (fra "vaelg sets")
        now = time.time()
        if now - last_cfg_check > 1:
            last_cfg_check = now
            paths.touch(paths.APP_ALIVE)
            stop_flag = os.path.join(paths.USERDIR or HERE, "stop.flag")
            if os.path.exists(stop_flag):          # "Luk Rob Run Gem"
                try:
                    os.remove(stop_flag)
                except OSError:
                    pass
                running = False
            if os.path.exists(CONFIG_PATH) and os.path.getmtime(CONFIG_PATH) != cfg_mtime:
                cfg_mtime = os.path.getmtime(CONFIG_PATH)
                c2 = load_config()
                for r in (recog.rec, recog.new_rec):
                    if r is not None:
                        r.enabled_sets = set(r.sets) - set(c2.get("disabled_sets", []))
            lr = paths.get_learn()                 # "laer ikon" startet fra menuen
            if lr and lr != learn[0]:
                set_learn(dict(lr, from_menu=True))
                paths.write_json(paths.LEARN_PATH, learn[0])
                if not visible:
                    message[:] = ["Åbn din vault i spillet, og klik på feltet i videoen", time.time() + 10]
            elif learn[0] and learn[0]["until"] < now:   # ingen klik i tide
                was_menu = learn[0].get("from_menu")
                set_learn(None)
                if was_menu:
                    paths.show_menu()
            m = mtimes()
            if m != user_mtimes and not reloading[0]:
                user_mtimes = m
                reloading[0] = True
                threading.Thread(target=reload_rec, daemon=True).start()

        # i "laer ikon" bliver videoen staaende med sidste billede af vaulten, ogsaa hvis spillet
        # mister fokus, naar du klikker paa den anden skaerm (saa kan du stadig ramme feltet)
        frozen = bool(learn[0]) and not recog.vault_open and recog.last_vault_frame is not None
        want = recog.vault_open or frozen
        if want != visible:
            visible = want
            set_visible(visible)
        if not visible:
            time.sleep(0.02)
            continue

        f, fid = (recog.last_vault_frame, last_id) if frozen else (capture.frame, capture.frame_id)
        cur = game_cursor()
        if cur != last_cursor[0]:
            last_cursor[0] = cur
            redraw[0] = True
        if f is not None and (fid != last_id or redraw[0] or learn[0]):
            last_id, redraw[0] = fid, False
            fh, fw = f.shape[:2]
            surf = pygame.image.frombuffer(np.ascontiguousarray(f).data, (fw, fh), "BGR")
            if (fw, fh) != (W, H):
                s = min(W / fw, H / fh)
                surf = pygame.transform.scale(surf, (int(fw * s), int(fh * s)))
            else:
                s = 1.0
            screen.blit(surf, (0, 0))
            last_shown[0], last_shown[1] = f, s
            keep = recog.results
            sorting_now = recog.sort_on and recog.sort_state is not None and not learn[0]
            if sorting_now:
                sort_view.draw(screen, s, recog.rec, recog.sort_state, recog.sort_tiles, cur,
                               recog.sort_empty)
            else:
                for (x, y, w, h) in keep:
                    pygame.draw.rect(screen, green, (int(x * s), int(y * s), int(w * s), int(h * s)), 3)
            # felternes pladser (til klik og gul markering). Findes af genkendelsen, saa videoen ikke hakker
            if frozen:
                if time.time() - learn_tiles[1] > 0.3:
                    learn_tiles[:] = [R.find_tiles(f, x_range=(0, fw)), time.time()]
                    remember(learn_tiles[0])
            elif recog.all_tiles[1] != learn_tiles[1]:
                learn_tiles[:] = recog.all_tiles
                remember(learn_tiles[0])
            if learn[0]:
                for (x, y, w, h) in learn_tiles[0]:
                    pygame.draw.rect(screen, yellow, (int(x * s), int(y * s), int(w * s), int(h * s)), 2)
                mx, my = pygame.mouse.get_pos()          # feltet under musen: tyk ramme = det du vaelger
                if pygame.mouse.get_focused() or (0 < mx < W and 0 < my < H):
                    ht = next((t for t in learn_tiles[0] if inside(t, mx / s, my / s)), None)
                    if ht is None:
                        ht = next((t for t, _ in known.values() if inside(t, mx / s, my / s)), None)
                    if ht is None and learn_tiles[0]:
                        ht = R.tile_from_grid(f, mx / s, my / s, learn_tiles[0])
                    if ht:
                        x, y, w, h = ht
                        pygame.draw.rect(screen, (255, 255, 255), (int(x * s) - 3, int(y * s) - 3,
                                                                    int(w * s) + 6, int(h * s) + 6), 5)
                nm = learn[0].get("name")
                txt = ("KLIK PÅ FELTET MED %s" % nm.upper()) if nm else "KLIK PÅ DET FELT, DU VIL LÆRE PROGRAMMET"
                img = big.render("  " + txt + "   (højreklik = annuller)  ", True, (20, 20, 20), yellow)
                screen.blit(img, img.get_rect(midbottom=(W // 2, H - 30)))
                if frozen:
                    img = font.render("  Stillbillede af din vault (spillet er ikke i fokus)  ", True,
                                      (20, 20, 20), yellow)
                    screen.blit(img, img.get_rect(midbottom=(W // 2, H - 80)))
            if cur is not None:
                cx, cy = cur[0] * s, cur[1] * s
                pts = [(cx + ax, cy + ay) for ax, ay in ARROW]
                pygame.draw.polygon(screen, (255, 255, 255), pts)
                pygame.draw.polygon(screen, (0, 0, 0), pts, 2)
            pygame.draw.rect(screen, (30, 33, 38), MENU_BTN, border_radius=6)
            pygame.draw.rect(screen, (214, 242, 74), MENU_BTN, 2, border_radius=6)
            screen.blit(menu_lbl, menu_lbl.get_rect(center=MENU_BTN.center))
            pygame.draw.rect(screen, (214, 242, 74) if recog.sort_on else (30, 33, 38), SORT_BTN, border_radius=6)
            pygame.draw.rect(screen, (214, 242, 74), SORT_BTN, 2, border_radius=6)
            lbl = sort_lbl_on if recog.sort_on else sort_lbl
            screen.blit(lbl, lbl.get_rect(center=SORT_BTN.center))
            if learn[0]:
                pygame.draw.rect(screen, yellow, LEARN_BTN, border_radius=6)
                screen.blit(learn_lbl_on, learn_lbl_on.get_rect(center=LEARN_BTN.center))
            else:
                pygame.draw.rect(screen, (30, 33, 38), LEARN_BTN, border_radius=6)
                pygame.draw.rect(screen, (214, 242, 74), LEARN_BTN, 2, border_radius=6)
                screen.blit(learn_lbl, learn_lbl.get_rect(center=LEARN_BTN.center))
            if show_fps:
                txt = ("v" + paths.version() + "   %d fps   (optagelse %d fps, %s)   GEM: %d     Klik på felt = ret   "
                       "G = sortér  S = sets  E = menu  F = fps  Q = luk") % (fps, capture.cap_fps, capture.backend, len(keep))
                img = font.render(txt, True, (255, 255, 255), (0, 0, 0))
                screen.blit(img, (10, 10))
            if recog.error:
                img = font.render("Der skete en fejl. Send filen %s" % ERROR_PATH, True, (255, 120, 120), (0, 0, 0))
                screen.blit(img, (10, H - 40))
            if message[0] and time.time() < message[1]:
                img = font.render(message[0], True, (255, 255, 120), (0, 0, 0))
                screen.blit(img, (10, 40))
            pygame.display.flip()
            frames += 1
        dt = time.perf_counter() - t_fps
        if dt >= 0.5:
            fps, frames, t_fps = frames / dt, 0, time.perf_counter()
        clock.tick(cfg["max_fps"])

    paths.remove(paths.APP_ALIVE)
    set_learn(None)
    recog.running = False
    recog.save_cache()
    capture.stop()
    pygame.quit()


if __name__ == "__main__":
    main()
