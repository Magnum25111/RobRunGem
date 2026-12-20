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


def version():
    try:
        import json
        return json.load(open(os.path.join(ROOT, "version.json"), encoding="utf-8"))["version"]
    except Exception:
        return "udvikling"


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
        import mss
        try:
            cfg = json.load(open(CONFIG_PATH, encoding="utf-8"))
        except Exception:
            cfg = {}
        with mss.mss() as s:
            _, win = pick_monitors(s.monitors, cfg)
        return "+%d+%d" % (win["left"] + dx, win["top"] + dy)
    except Exception:
        return "+%d+%d" % (dx, dy)
