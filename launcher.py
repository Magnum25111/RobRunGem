"""Rob Run Gem - starter programmet og holder det opdateret.

Køres af Pythons officielle (signerede) pythonw.exe, som installeres sammen med programmet.

Ved hver start:
  1. Tjekker (hurtigt, max et par sekunder) om der er en ny version paa GitHub.
  2. Henter den, hvis der er, og pakker den ud i sin egen mappe.
  3. Starter nyeste version.
Uden internet startes bare den version, der allerede er hentet.

Dine egne data (indstillinger, rettelser, ikoner) ligger i %APPDATA%\\RobRunGem og roeres ikke af opdateringer.
Programmet laeser kun skaermbilledet. Det roerer ikke spillets filer eller hukommelse.
"""
import ctypes
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import urllib.request
import zipfile

# Bibliotekerne, som programmets kode bruger. Importeres her, saa de kommer med i .exe-filen.
import concurrent.futures  # noqa: F401
import re  # noqa: F401
import tkinter  # noqa: F401
import base64  # noqa: F401
import io  # noqa: F401
import urllib.error  # noqa: F401
import tkinter.filedialog  # noqa: F401
import tkinter.messagebox  # noqa: F401
import tkinter.simpledialog  # noqa: F401
import tkinter.ttk  # noqa: F401
import cv2  # noqa: F401
import mss  # noqa: F401
import numpy  # noqa: F401
import pygame  # noqa: F401
try:
    import dxcam  # noqa: F401
except Exception:
    pass

RUNTIME = 4          # haeves kun hvis .exe-filen selv skal skiftes (nye biblioteker)
APPNAME = "RobRunGem"
FROZEN = getattr(sys, "frozen", False)
EXE_DIR = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
# versionen fra installationen (ligger i "bundled" ved siden af, eller i samme mappe under udvikling)
BUNDLED = os.path.join(EXE_DIR, "bundled") if os.path.isdir(os.path.join(EXE_DIR, "bundled")) else EXE_DIR
USERDIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APPNAME)
VERSIONS = os.path.join(os.environ.get("LOCALAPPDATA") or USERDIR, APPNAME, "versions")
LOG = os.path.join(USERDIR, "log.txt")


def log(msg):
    try:
        os.makedirs(USERDIR, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def vtuple(v):
    try:
        return tuple(int(x) for x in str(v).lstrip("v").split("."))
    except Exception:
        return (0,)


def read_json(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return None


def update_source():
    """{"repo": "ejer/navn", "token": "..."}. Token = laese-noegle til et privat projekt (kun opdateringer)."""
    return read_json(os.path.join(EXE_DIR, "update_source.json")) or read_json(os.path.join(BUNDLED, "update_source.json")) or {}


def current_dir():
    """Mappen med den nyeste version, der er hentet (ellers den der fulgte med installationen)."""
    best = (vtuple((read_json(os.path.join(BUNDLED, "version.json")) or {}).get("version", "0")), BUNDLED)
    cur = os.path.join(VERSIONS, "current.txt")
    if os.path.exists(cur):
        d = os.path.join(VERSIONS, open(cur, encoding="utf-8").read().strip())
        v = (read_json(os.path.join(d, "version.json")) or {}).get("version")
        if v and os.path.exists(os.path.join(d, "app", "app.py")) and vtuple(v) >= best[0]:
            best = (vtuple(v), d)
    return best[1]


class _NoAuthOnOtherHost(urllib.request.HTTPRedirectHandler):
    """GitHub sender downloads videre til en anden server. Noeglen maa kun sendes til GitHub selv."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlparse(newurl).hostname != urllib.parse.urlparse(req.full_url).hostname:
            for k in list(new.headers):
                if k.lower() == "authorization":
                    del new.headers[k]
            new.unredirected_hdrs.pop("Authorization", None)
        return new


_opener = urllib.request.build_opener(_NoAuthOnOtherHost)


def fetch(url, timeout, token=None, accept=None):
    h = {"User-Agent": APPNAME}
    if token:
        h["Authorization"] = "Bearer " + token
    if accept:
        h["Accept"] = accept
    return _opener.open(urllib.request.Request(url, headers=h), timeout=timeout)


class Source:
    """Henter filer fra seneste udgivelse. Offentligt projekt: direkte links. Privat: via GitHub API med noegle."""

    def __init__(self, src):
        self.repo, self.token = src.get("repo"), src.get("token")
        self.assets = None

    def _assets(self, timeout):
        if self.assets is None:
            r = fetch("https://api.github.com/repos/%s/releases/latest" % self.repo, timeout, self.token,
                      "application/vnd.github+json")
            self.assets = {a["name"]: a["url"] for a in json.loads(r.read())["assets"]}
        return self.assets

    def open(self, name, version, timeout):
        if not self.token:
            if version is None:
                return fetch("https://github.com/%s/releases/latest/download/%s" % (self.repo, name), timeout)
            return fetch("https://github.com/%s/releases/download/v%s/%s" % (self.repo, version, name), timeout)
        url = self._assets(timeout)[name]
        return fetch(url, timeout, self.token, "application/octet-stream")


class Progress:
    """Lille vindue, der viser at en opdatering hentes."""

    def __init__(self, text):
        self.text, self.pct, self.done = text, 0, False
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
            root.title("Rob Run Gem")
            root.attributes("-topmost", True)
            root.geometry("360x90+200+200")
            ttk.Label(root, text=self.text, padding=10).pack()
            bar = ttk.Progressbar(root, length=320, maximum=100)
            bar.pack()

            def tick():
                if self.done:
                    root.destroy()
                    return
                bar["value"] = self.pct
                root.after(100, tick)
            tick()
            root.mainloop()
        except Exception:
            pass


def check_update():
    """Henter ny version hvis der er en. Fejl (fx intet internet) ignoreres stille."""
    src = Source(update_source())
    if not src.repo:
        return
    here = current_dir()
    have = vtuple((read_json(os.path.join(here, "version.json")) or {}).get("version", "0"))
    try:
        man = json.loads(src.open("manifest.json", None, 5).read())
    except Exception as e:
        log("opdateringstjek fejlede: %s" % e)
        return
    new = vtuple(man.get("version", "0"))
    if new <= have:
        return
    log("ny version %s (har %s)" % (man["version"], ".".join(map(str, have))))
    if int(man.get("runtime", 1)) > RUNTIME:
        install_full(src, man)
        return
    prog = Progress("Henter ny version %s ..." % man["version"])
    try:
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
        h = hashlib.sha256()
        with src.open(man["zip"], man["version"], 20) as r:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            while True:
                b = r.read(1 << 16)
                if not b:
                    break
                tmp.write(b)
                h.update(b)
                got += len(b)
                if total:
                    prog.pct = 100 * got / total
        tmp.close()
        if man.get("sha256") and h.hexdigest() != man["sha256"]:
            raise RuntimeError("download var beskadiget")
        os.makedirs(VERSIONS, exist_ok=True)
        dest = os.path.join(VERSIONS, man["version"])
        work = dest + ".tmp"
        shutil.rmtree(work, ignore_errors=True)
        with zipfile.ZipFile(tmp.name) as z:
            z.extractall(work)
        os.remove(tmp.name)
        shutil.rmtree(dest, ignore_errors=True)
        os.replace(work, dest)
        with open(os.path.join(VERSIONS, "current.txt"), "w", encoding="utf-8") as f:
            f.write(man["version"])
        # ryd gamle versioner op
        for d in os.listdir(VERSIONS):
            p = os.path.join(VERSIONS, d)
            if os.path.isdir(p) and d != man["version"]:
                shutil.rmtree(p, ignore_errors=True)
        log("opdateret til %s" % man["version"])
        os.environ["ROBRUN_UPDATED"] = man["version"]
    except Exception as e:
        log("opdatering fejlede: %s" % e)
    finally:
        prog.done = True


def install_full(src, man):
    """Den nye version kraever en ny .exe: hent installeren og koer den stille."""
    prog = Progress("Henter ny version %s (fuld) ..." % man["version"])
    try:
        path = os.path.join(tempfile.gettempdir(), "RobRunGem-Setup.exe")
        with src.open(man.get("setup", "RobRunGem-Setup.exe"), man["version"], 30) as r, open(path, "wb") as f:
            shutil.copyfileobj(r, f)
        prog.done = True
        subprocess.Popen([path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
        sys.exit(0)
    except SystemExit:
        raise
    except Exception as e:
        log("fuld opdatering fejlede: %s" % e)
    finally:
        prog.done = True


def show_error(title, text):
    if os.environ.get("ROBRUN_NO_DIALOG"):
        print(title, text)
        return
    try:
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
    except Exception:
        print(title, text)


def run_script(path, extra=()):
    sys.argv = [path] + list(extra)
    sys.path.insert(0, os.path.dirname(path))
    runpy.run_path(path, run_name="__main__")


def stop_others():
    """Lukker andre kørende kopier af programmet (kun dem fra programmets egen mappe)."""
    if os.name != "nt":
        return
    ps = ("Get-Process pythonw,python,RobRunGem -ErrorAction SilentlyContinue | "
          "Where-Object { $_.Path -like '%s*' -and $_.Id -ne %d } | Stop-Process -Force") % (
        EXE_DIR.replace("'", "''"), os.getpid())
    subprocess.call(["powershell", "-NoProfile", "-Command", ps], creationflags=0x08000000)


def single_instance():
    if os.name != "nt":
        return True
    ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\RobRunGem_main")
    return ctypes.windll.kernel32.GetLastError() != 183   # 183 = findes allerede


def main():
    os.makedirs(USERDIR, exist_ok=True)
    os.environ["ROBRUN_USERDIR"] = USERDIR
    if FROZEN:
        os.environ["ROBRUN_LAUNCHER_CMD"] = json.dumps([sys.executable])
    else:
        exe = sys.executable
        if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
            exe = exe[:-10] + "pythonw.exe"
        os.environ["ROBRUN_LAUNCHER_CMD"] = json.dumps([exe, os.path.abspath(__file__)])
    for p in (os.path.join(EXE_DIR, "update_source.json"), os.path.join(BUNDLED, "update_source.json")):
        if os.path.exists(p):
            os.environ.setdefault("ROBRUN_SOURCE", p)   # bruges til at hente faelles rettelser
            break
    args = sys.argv[1:]
    try:
        if args[:1] == ["--script"] and len(args) > 1:
            run_script(args[1], args[2:])
            return
        if args[:1] == ["--menu"]:          # genvejen "Rob Run Gem - Menu"
            run_script(os.path.join(current_dir(), "app", "menu.py"), args[1:])
            return
        if args[:1] == ["--stop"]:
            stop_others()
            return
        if not single_instance():
            show_error("Rob Run Gem", "Programmet kører allerede i baggrunden.\n"
                       "Det dukker op på din anden skærm, når du åbner vault eller inventory.")
            return
        if "--no-update" not in args:
            check_update()
        d = current_dir()
        log("starter %s" % d)
        run_script(os.path.join(d, "app", "app.py"))
    except SystemExit:
        raise
    except Exception:
        tb = traceback.format_exc()
        log(tb)
        show_error("Rob Run Gem - fejl", "Der skete en fejl:\n\n%s\n\nDetaljer i %s" % (tb[-1500:], LOG))


if __name__ == "__main__":
    main()
