"""Laver programmets ikon (robrun.ico) ud fra et item-ikon. Koeres kun paa byggeserveren."""
import os
import sys

from PIL import Image, ImageDraw

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(root, "data", "icons", "lighter_1.webp")
out = sys.argv[1]
size = 256
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((8, 8, size - 8, size - 8), radius=40, fill=(30, 33, 38, 255), outline=(60, 220, 60, 255), width=14)
try:
    ic = Image.open(src).convert("RGBA")
    ic.thumbnail((170, 170))
    img.alpha_composite(ic, ((size - ic.width) // 2, (size - ic.height) // 2))
except Exception:
    pass
img.save(out, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("ikon:", out)
