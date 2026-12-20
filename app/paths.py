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
