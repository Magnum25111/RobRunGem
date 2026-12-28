"""Faelles stier. Installeret version (via RobRunGem.exe) gemmer dine data i %APPDATA%\\RobRunGem,
saa de overlever opdateringer. Koerer du fra zip/kildekode, ligger de ved siden af programmet."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
USERDIR = os.environ.get("ROBRUN_USERDIR") or ""

CONFIG_PATH = os.path.join(USERDIR or HERE, "config.json")
CACHE_PATH = os.path.join(USERDIR or HERE, "seen_cache.json")
USER = os.path.join(USERDIR or ROOT, "mine_rettelser")
SHARED = os.path.join(USERDIR or ROOT, "faelles")      # rettelser hentet fra udgiveren (Magnus)


def script_cmd(name):
    """Kommando der starter et af programmets smaa vinduer (editor, sets, ret felt)."""
    path = os.path.join(HERE, name)
    cmd = os.environ.get("ROBRUN_LAUNCHER_CMD")
    if cmd:
        import json
        return json.loads(cmd) + ["--script", path]
    exe = os.environ.get("ROBRUN_LAUNCHER")      # aeldre version (RobRunGem.exe)
    if exe:
        return [exe, "--script", path]
    return [sys.executable.replace("python.exe", "pythonw.exe"), path]


_version = None


def version():
    """Versionsnummeret. Huskes, for videoen spoerger ved hvert billede."""
    global _version
    if _version is None:
        _version = (read_json(os.path.join(ROOT, "version.json")) or {}).get("version") or "udvikling"
    return _version


def screens():
    """Adgang til skaermene. mss har skiftet navn paa sin klasse, saa baade gamle og nye versioner virker."""
    import mss
    return mss.MSS() if hasattr(mss, "MSS") else mss.mss()


def pick_monitors(mons, cfg):
    """Returnerer (spillets skaerm, programmets skaerm). mons[0] er alle skaerme samlet (mss)."""
    real = mons[1:] or mons
    g = cfg.get("game_monitor", "auto")
    game = min(real, key=lambda m: m["left"]) if g == "auto" else real[min(int(g), len(real)) - 1]
    w = cfg.get("window_monitor", "auto")
    if w == "auto":
        others = [m for m in real if m is not game]
        win = others[0] if others else game
    else:
        win = real[min(int(w), len(real)) - 1]
    return game, win


def window_pos(dx=120, dy=60):
    """'+x+y' paa programmets skaerm (den anden skaerm), saa vinduer aldrig aabner bag spillet."""
    try:
        import json
        try:
            cfg = json.load(open(CONFIG_PATH, encoding="utf-8"))
        except Exception:
            cfg = {}
        with screens() as s:
            _, win = pick_monitors(s.monitors, cfg)
        return "+%d+%d" % (win["left"] + dx, win["top"] + dy)
    except Exception:
        return "+%d+%d" % (dx, dy)


# ---------------------------------------------------------------- beskeder mellem videoen og menuen
# Smaa filer i brugermappen. Videoen og menuen er to separate programmer, saa de "taler" via dem.
SIGNAL_DIR = USERDIR or HERE
LEARN_PATH = os.path.join(SIGNAL_DIR, "laer_ikon.json")      # menuen -> videoen: "naeste klik = laer ikon"
MENU_ALIVE = os.path.join(SIGNAL_DIR, "menu.alive")         # menuen opdaterer den hvert sekund
MENU_SHOW = os.path.join(SIGNAL_DIR, "menu_vis.json")       # videoen -> menuen: "kom frem (og vis side X)"
APP_ALIVE = os.path.join(SIGNAL_DIR, "video.alive")         # videoen opdaterer den hvert sekund


def write_json(path, data, indent=None):
    """Skriv json sikkert: foerst til en midlertidig fil, saa den byttes ind paa en gang.
    Saa laeser videoen/menuen aldrig en halvt skrevet fil (fx config.json midt i et klik)."""
    import json
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)
    for _ in range(5):                  # Windows: filen kan vaere laast et kort oejeblik af en laeser
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            import time
            time.sleep(0.05)
    os.replace(tmp, path)


def read_json(path, default=None):
    import json
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _alive(path):
    import time
    try:
        return time.time() - os.path.getmtime(path) < 4
    except OSError:
        return False


def menu_running():
    return _alive(MENU_ALIVE)


def video_running():
    return _alive(APP_ALIVE)


def touch(path):
    try:
        with open(path, "w") as f:
            f.write("1")
    except OSError:
        pass


def start_learn(slug=None, name=None, seconds=90):
    """Naeste klik paa et felt i videoen laerer programmet et ikon (evt. for et bestemt item)."""
    import time
    write_json(LEARN_PATH, {"until": time.time() + seconds, "slug": slug, "name": name})


def get_learn():
    import time
    d = read_json(LEARN_PATH)
    if d and d.get("until", 0) > time.time():
        return d
    return None


def show_menu(page=None, reload=False, item=None):
    write_json(MENU_SHOW, {"page": page, "reload": reload, "item": item})
