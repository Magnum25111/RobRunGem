"""Tegner sorterings-visningen oven på videoen (på din anden skærm, aldrig på spillet).

Venstre side: dine sets, og hvad der mangler. Felterne: farve og nummer pr. set.
Højre side: forslag til hvor tingene kan ligge, når de er samlet set for set.
"""
import cv2
import numpy as np

import sorting

BG = (24, 27, 31)
CARD = (42, 46, 53)
FG = (232, 234, 237)
MUTED = (154, 160, 166)
ACCENT = (214, 242, 74)
RED = (240, 110, 110)
WARN = (242, 200, 60)
GREY = (120, 124, 130)


def money(v):
    return "$" + format(v, ",").replace(",", ".")


class SortView:
    def __init__(self, pygame, W, H):
        self.pg = pygame
        self.W, self.H = W, H
        self.u = min(W / 1920.0, H / 1080.0)          # alt er tegnet til 1920x1080 og skaleres
        f = lambda px, b=True: pygame.font.SysFont("Segoe UI", max(8, int(px * self.u)), bold=b)  # noqa: E731
        self.f_big, self.f_mid, self.f_small, self.f_tiny = f(26), f(19), f(15), f(12, False)
        self.icons = {}
        self.key = None
        self.left = self.right = None
        self.cells = []            # [(rektangel, set-id)] i forslaget, til at fremhæve
        self.badge_cache = {}

    # ---------------------------------------------------------------- hjælpere
    def px(self, v):
        return int(round(v * self.u))

    def text(self, surf, font, s, color, pos, max_w=None):
        if max_w and font.size(s)[0] > max_w:
            while s and font.size(s + "…")[0] > max_w:
                s = s[:-1]
            s += "…"
        img = font.render(s, True, color)
        surf.blit(img, pos)
        return img.get_width()

    def to_surface(self, bgra):
        rgba = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA)
        return self.pg.image.frombuffer(rgba.tobytes(), (rgba.shape[1], rgba.shape[0]), "RGBA").convert_alpha()

    def icon(self, rec, slug, size):
        k = (id(rec), slug, size)
        if k not in self.icons:
            # det sidst tilføjede ikon er det nyeste (egne ikoner ligger efter standardikonerne)
            ic = next((i for it, i, _ in reversed(rec.items) if it["slug"] == slug), None)
            if ic is not None:
                s = size / max(ic.shape[:2])
                ic = cv2.resize(ic, (max(1, int(ic.shape[1] * s)), max(1, int(ic.shape[0] * s))),
                                interpolation=cv2.INTER_AREA)
                ic = self.to_surface(ic)
            self.icons[k] = ic
        return self.icons[k]

    def badge(self, text, color, font):
        k = (text, color, id(font))
        if k not in self.badge_cache:
            dark = 0.3 * color[0] + 0.59 * color[1] + 0.11 * color[2] < 120
            t = font.render(text, True, (255, 255, 255) if dark else (15, 15, 15))
            b = self.pg.Surface((t.get_width() + self.px(8), t.get_height()), self.pg.SRCALPHA)
            self.pg.draw.rect(b, color, b.get_rect(), border_radius=self.px(4))
            b.blit(t, (self.px(4), 0))
            self.badge_cache[k] = b
        return self.badge_cache[k]

    # ---------------------------------------------------------------- panelerne (tegnes kun ved ændringer)
    def build(self, rec, st):
        self.badges = sorting.set_badges(rec.db)
        order = sorted(self.badges)
        self.colors = {sid: sorting.set_color(i) for i, sid in enumerate(order)}
        self.names = {i["slug"]: i["name"] for i in rec.db["items"]}
        self.left = self.build_left(rec, st)
        self.right = self.build_right(st)

    def build_left(self, rec, st):
        px, pg = self.px, self.pg
        s = pg.Surface((px(580), px(985)), pg.SRCALPHA)
        s.fill(BG + (238,))
        if st["ready"]:
            head = "%d %s klar til at pakke  (%s)" % (st["ready"], "sæt" if st["ready"] == 1 else "hele sæt",
                                                       money(st["value"]))
        else:
            head = "Ingen hele sæt endnu"
        self.text(s, self.f_big, head, ACCENT, (px(14), px(8)), px(552))
        y = 46
        if st["unseen"]:
            self.text(s, self.f_mid, "Rul ned gennem hele beholderen: %d rækker er ikke talt med" % st["unseen"],
                      WARN, (px(14), px(y)), px(552))
        else:
            self.text(s, self.f_small, "Tæller den åbne beholder og din taske", MUTED, (px(14), px(y + 2)))
        y += 32
        row_h = 84
        fit = (985 - y - 24) // row_h
        for n, r in enumerate(st["status"][:fit]):
            top = y + n * row_h
            col = self.colors[r["id"]]
            pg.draw.rect(s, CARD, (px(8), px(top), px(564), px(row_h - 6)), border_radius=px(6))
            pg.draw.rect(s, col, (px(8), px(top), px(8), px(row_h - 6)), border_radius=px(3))
            s.blit(self.badge(self.badges[r["id"]], col, self.f_mid), (px(24), px(top + 6)))
            if r["full"]:
                self.text(s, self.f_small, "%d KLAR" % r["full"], ACCENT, (px(24), px(top + 34)))
            else:
                self.text(s, self.f_small, "mangler %d" % r["lack"], MUTED, (px(24), px(top + 34)))
            if r["active"]:
                self.text(s, self.f_small, "AKTIVT", WARN, (px(24), px(top + 54)))
            else:
                self.text(s, self.f_tiny, money(r["value"]), MUTED, (px(24), px(top + 56)))
            w = min(150, 452 // len(r["rows"]))
            for i, e in enumerate(r["rows"]):
                x = 116 + i * w
                ic = self.icon(rec, e["slug"], px(48))
                lacks = e["have"] < e["need"]
                if ic is not None:
                    ic.set_alpha(90 if lacks and not e["have"] else 255)
                    s.blit(ic, ic.get_rect(center=(px(x + 24), px(top + 29))))
                txt = "%d/%d" % (e["have"], e["need"]) if lacks else "%d" % e["have"]
                self.text(s, self.f_mid, txt, RED if lacks else FG, (px(x + 52), px(top + 16)))
                self.text(s, self.f_tiny, self.names.get(e["slug"], e["slug"]), RED if lacks else MUTED,
                          (px(x), px(top + 57)), px(w - 6))
        more = len(st["status"]) - fit
        if more > 0:
            self.text(s, self.f_small, "+ %d sæt mere længere nede på listen" % more, MUTED, (px(14), px(958)))
        elif not st["status"]:
            self.text(s, self.f_mid, "Ingen items fra dine valgte sæt her", MUTED, (px(14), px(y)))
        return s

    def build_right(self, st):
        px, pg = self.px, self.pg
        self.cells = []
        s = pg.Surface((px(320), px(985)), pg.SRCALPHA)
        s.fill(BG + (238,))
        self.text(s, self.f_mid, "Sådan kan det ligge", ACCENT, (px(14), px(8)))
        self.text(s, self.f_tiny, "Samlet sæt for sæt. Du flytter selv i spillet.", MUTED, (px(14), px(34)))
        if not st["layout"]:
            return s
        cell = min(48, (985 - 70) // max(1, st["rows"]))
        x0, y0 = (320 - 6 * cell) // 2, 60
        for e, r, c in st["layout"]:
            sid = st["own"].get(e["slug"])
            col = self.colors[sid] if sid is not None else GREY
            rc = pg.Rect(px(x0 + c * cell), px(y0 + r * cell), px(e["w"] * cell) - 1, px(e["h"] * cell) - 1)
            th = cv2.resize(e["thumb"], (rc.w, rc.h), interpolation=cv2.INTER_AREA)
            rgb = np.ascontiguousarray(th[:, :, ::-1])
            s.blit(pg.image.frombuffer(rgb.tobytes(), (rc.w, rc.h), "RGB"), rc)
            pg.draw.rect(s, col, rc, max(2, px(2)))
            if sid is not None:
                s.blit(self.badge(self.badges[sid], col, self.f_tiny), rc.topleft)
            self.cells.append((rc, sid))
        return s

    # ---------------------------------------------------------------- hvert billede
    def draw(self, screen, s, rec, st, tiles, cursor):
        """s = videoens skala. cursor = musens plads i spillet (eller None)."""
        pg, px = self.pg, self.px
        if self.key is not st:
            self.build(rec, st)
            self.key = st
        hover = None
        for (x, y, w, h), sid in tiles:
            if cursor and x <= cursor[0] < x + w and y <= cursor[1] < y + h:
                hover = sid
            if sid is None or sid not in self.colors:
                continue
            col = self.colors[sid]
            rc = pg.Rect(int(x * s), int(y * s), int(w * s), int(h * s))
            pg.draw.rect(screen, col, rc, 3)
            screen.blit(self.badge(self.badges[sid], col, self.f_small), rc.topleft)
        screen.blit(self.left, (px(8), px(72)))
        rx, ry = self.W - px(328), px(72)
        screen.blit(self.right, (rx, ry))
        if hover is not None:          # musen står på et item i spillet: vis hvor resten af sættet skal ligge
            for rc, sid in self.cells:
                if sid == hover:
                    pg.draw.rect(screen, (255, 255, 255), rc.move(rx, ry).inflate(4, 4), 3)
