"""Koeres af byggeserveren inde i RobRunGem.exe: tjekker at alle biblioteker og genkendelsen virker."""
import os
import sys
import traceback

out = os.path.join(os.environ.get("ROBRUN_USERDIR", "."), "selftest.txt")
lines = []
ok = True
try:
    import cv2, numpy as np, mss, pygame, tkinter  # noqa: F401,E401
    lines.append("biblioteker ok: cv2 %s, numpy %s, pygame %s" % (cv2.__version__, np.__version__, pygame.version.ver))
    try:
        import dxcam  # noqa: F401
        lines.append("dxcam ok")
    except Exception as e:
        lines.append("dxcam mangler: %s" % e)
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dist", "bundled")
    sys.path.insert(0, os.path.join(root, "app"))
    import recognizer as R
    rec = R.Recognizer()
    rec.only_keep = True
    img = np.full((1080, 1920, 3), 20, np.uint8)
    import menu, sync, item_dialog, sort_view  # noqa: F401,E401
    lines.append("menu/deling ok, kilde: %s" % (sync.source()[0],))
    lines.append("genkender ok: %d items, %d felter i tomt billede" % (len(rec.items), len(R.find_tiles(img))))
    with menu.paths.screens() as s:
        lines.append("skaerme: %d" % (len(s.monitors) - 1))
except Exception:
    ok = False
    lines.append(traceback.format_exc())
os.makedirs(os.path.dirname(out), exist_ok=True)
open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
sys.exit(0 if ok else 1)
