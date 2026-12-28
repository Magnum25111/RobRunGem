"""Tegner sorterings-visningen oven på videoen (på din anden skærm, aldrig på spillet).

Venstre side: dine sets, og hvad der mangler. Felterne: farve og nummer pr. set.
Højre side: en fast plan for safen, set for set, med plads til 3-4 stakke af hvert item.
På safen selv: svage ikoner på de tomme pladser viser, hvad der skal ligge der.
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
KIND_NAME = {"R": "Lilla", "U": "Guld", "B": "Grøn"}
KIND_COLOR = {"R": (150, 84, 172), "U": (196, 164, 40), "B": (66, 140, 56)}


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
        self.cells = []            # [(rektangel, item)] i planen, til at fremhæve
        self.buttons = []          # [(rektangel på skærmen, antal stakke)]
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
        self.right = self.build_right(rec, st)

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
            self.text(s, self.f_mid, "Rul gennem hele safen: %d rækker er ikke talt med" % st["unseen"],
                      WARN, (px(14), px(y)), px(552))
        elif not st["safe_seen"]:
            self.text(s, self.f_mid, "Åbn din %s safe én gang, så kommer den med" % KIND_NAME[st["kind"]].lower(), WARN,
                      (px(14), px(y)), px(552))
        else:
            self.text(s, self.f_small, "Tæller dine safes, din taske og bagagerummet, hvis det er åbent", MUTED,
                      (px(14), px(y + 2)))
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
            self.text(s, self.f_mid, "Du har ingen items fra dine valgte sæt", MUTED, (px(14), px(y)))
        return s

    def ghost(self, rec, slug, w, h, alpha=95):
        """Svagt ikon, der passer i en plads på w x h pixels."""
        k = ("ghost", id(rec), slug, w, h, alpha)
        if k not in self.icons:
            ic = next((i for it, i, _ in reversed(rec.items) if it["slug"] == slug), None)
            if ic is not None:
                f = 0.86 * min(w / ic.shape[1], h / ic.shape[0])
                ic = cv2.resize(ic, (max(1, int(ic.shape[1] * f)), max(1, int(ic.shape[0] * f))),
                                interpolation=cv2.INTER_AREA)
                ic = self.to_surface(ic)
                ic.set_alpha(alpha)
            self.icons[k] = ic
        return self.icons[k]

    def button_at(self, pos):
        return next((n for rc, n in self.buttons if rc.collidepoint(pos)), None)

    def set_range(self, ids):
        """[R1, R2, R3, U1] -> "R1-R3, U1" """
        out = []
        for b in (self.badges[i] for i in ids):
            if out and out[-1][1][0] == b[0] and int(out[-1][1][1:]) + 1 == int(b[1:]):
                out[-1][1] = b
            else:
                out.append([b, b])
        return ", ".join(a if a == b else "%s-%s" % (a, b) for a, b in out)

    def build_right(self, rec, st):
        px, pg = self.px, self.pg
        plan = st["plan"]
        self.cells, self.buttons = [], []
        s = pg.Surface((px(320), px(985)), pg.SRCALPHA)
        s.fill(BG + (238,))
        # faner: lilla, guld og grøn safe. Tallet er det, du har på dig til den safe
        for i, k in enumerate(sorting.KINDS):
            rc = pg.Rect(px(8 + i * 102), px(8), px(98), px(30))
            on = k == st["kind"]
            pg.draw.rect(s, KIND_COLOR[k] if on else CARD, rc, border_radius=px(4))
            pg.draw.rect(s, KIND_COLOR[k], rc, max(1, px(2)), border_radius=px(4))
            n = st["on_you"][k]
            t = self.f_mid.render(KIND_NAME[k] + (" +%d" % n if n else ""), True, FG)
            s.blit(t, t.get_rect(center=rc.center))
            self.buttons.append((rc.move(self.W - px(328), px(72)), k))
        for i, n in enumerate((3, 4)):          # 3 eller 4 stakke
            rc = pg.Rect(px(212 + i * 50), px(44), px(44), px(24))
            on = n == plan["stacks"]
            pg.draw.rect(s, ACCENT if on else CARD, rc, border_radius=px(4))
            t = self.f_small.render("%d stk" % n, True, (20, 20, 20) if on else FG)
            s.blit(t, t.get_rect(center=rc.center))
            self.buttons.append((rc.move(self.W - px(328), px(72)), n))
        self.text(s, self.f_tiny, "Hvid ramme = skal flyttes", MUTED, (px(14), px(42)), px(190))
        self.text(s, self.f_tiny, "herover. Svagt = mangler.", MUTED, (px(14), px(56)), px(190))
        top, foot = 78, 46
        cell = min(48, (985 - top - foot) // max(1, plan["rows"]))
        x0 = (320 - 6 * cell) // 2

        def rect(r, c, w, h):
            return pg.Rect(px(x0 + c * cell), px(top + r * cell), px(w * cell) - 1, px(h * cell) - 1)

        def thumb(e, rc):
            th = cv2.resize(e["thumb"], (rc.w, rc.h), interpolation=cv2.INTER_AREA)
            s.blit(pg.image.frombuffer(np.ascontiguousarray(th[:, :, ::-1]).tobytes(), (rc.w, rc.h), "RGB"), rc)

        labelled = set()
        for p in plan["slots"]:
            rc, col, e = rect(p["r"], p["c"], p["w"], p["h"]), self.colors[p["sid"]], p["entry"]
            if e:
                thumb(e, rc)
                pg.draw.rect(s, (255, 255, 255) if e["src"] == "bag" else col, rc, max(2, px(2)))
            else:
                pg.draw.rect(s, (33, 36, 42), rc)
                ic = self.ghost(rec, p["slug"], rc.w, rc.h)
                if ic is not None:
                    s.blit(ic, ic.get_rect(center=rc.center))
                pg.draw.rect(s, tuple(int(v * 0.6) for v in col), rc, 1)
            if (p["sid"], p["slug"]) not in labelled:       # nummeret på den første stak af hvert item
                labelled.add((p["sid"], p["slug"]))
                s.blit(self.badge(self.badges[p["sid"]], col, self.f_tiny), rc.topleft)
            self.cells.append((rc, p["slug"]))
        for e, r, c in plan["extra"]:
            rc = rect(r, c, e["w"], e["h"])
            thumb(e, rc)
            pg.draw.rect(s, (255, 255, 255) if e["src"] == "bag" else GREY, rc, max(2, px(2)))
            self.cells.append((rc, e["slug"]))
        y = top + plan["rows"] * cell + 4
        if plan["fits"]:
            self.text(s, self.f_tiny, "Plads til: " + self.set_range(plan["fits"]), FG, (px(14), px(y)), px(300))
        if plan["not_fits"]:
            self.text(s, self.f_tiny, "Ikke plads til: " + self.set_range(plan["not_fits"]), WARN,
                      (px(14), px(y + 14)), px(300))
        if plan["no_room"]:
            self.text(s, self.f_tiny, "%d stakke er i overskud (ikke plads)" % plan["no_room"], RED,
                      (px(14), px(y + 28)), px(300))
        return s

    def draw_on_safe(self, screen, s, rec, empty):
        """Svage ikoner på safens tomme pladser: her skal tingene ligge."""
        for (x, y, w, h), slug, sid in empty:
            if sid not in self.colors:
                continue
            rc = self.pg.Rect(int(x * s), int(y * s), int(w * s), int(h * s))
            col = self.colors[sid]
            ic = self.ghost(rec, slug, rc.w, rc.h, 80)
            if ic is not None:
                screen.blit(ic, ic.get_rect(center=rc.center))
            self.pg.draw.rect(screen, tuple(int(v * 0.55) for v in col), rc, 1)
            b = self.badge(self.badges[sid], col, self.f_tiny)
            screen.blit(b, (rc.x, rc.bottom - b.get_height()))

    # ---------------------------------------------------------------- hvert billede
    def draw(self, screen, s, rec, st, tiles, cursor, empty=()):
        """s = videoens skala. cursor = musens plads i spillet (eller None)."""
        pg, px = self.pg, self.px
        if self.key is not st:
            self.build(rec, st)
            self.key = st
        self.draw_on_safe(screen, s, rec, empty)
        hover = None
        for (x, y, w, h), sid, slug in tiles:
            if cursor and x <= cursor[0] < x + w and y <= cursor[1] < y + h:
                hover = slug
            if sid is None or sid not in self.colors:
                continue
            col = self.colors[sid]
            rc = pg.Rect(int(x * s), int(y * s), int(w * s), int(h * s))
            pg.draw.rect(screen, col, rc, 3)
            screen.blit(self.badge(self.badges[sid], col, self.f_small), rc.topleft)
        screen.blit(self.left, (px(8), px(72)))
        rx, ry = self.W - px(328), px(72)
        screen.blit(self.right, (rx, ry))
        if hover is not None:          # musen står på et item i spillet: vis hvor det skal ligge
            for rc, slug in self.cells:
                if slug == hover:
                    pg.draw.rect(screen, (255, 255, 255), rc.move(rx, ry).inflate(4, 4), 3)
