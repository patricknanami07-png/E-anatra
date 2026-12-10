#!/usr/bin/env python3
"""Génère une courte vidéo animée explicative (étape par étape) pour chaque leçon.

Dessin avec Pillow (maquettes génériques, sans reprendre l'apparence d'une vraie plateforme) puis encodage ffmpeg.
Sorties :
  - frontend/public/videos/NN-slug.mp4
  - backend/courses/video_map.py  (titre de leçon -> vidéo + affiche)

Usage : python3 scripts/make_lesson_videos.py [--only N ...] [--still N:T]   (--still = enregistre une image PNG de test)
"""
import math
import os
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_illustrations import LESSONS, THEMES, slugify  # noqa: E402
from lesson_steps import STEPS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "frontend" / "public" / "videos"
MAP_FILE = ROOT / "backend" / "courses" / "video_map.py"

W, H, S, FPS = 800, 450, 2, 12
INTRO, STEP, OUTRO = 1.5, 4.2, 2.6
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

INK, MUTED, LINE, PAPER, BG = "#0f172a", "#64748b", "#cbd5e1", "#ffffff", "#eef2f7"
GREEN, AMBER = "#16a34a", "#f59e0b"

_fonts = {}


def font(size, bold=False):
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_B if bold else FONT_R, int(size * S))
    return _fonts[key]


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(c1, c2, t):
    a, b = hex_rgb(c1), hex_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def sc(box):
    return [v * S for v in box]


def wrap(text, fnt, width, max_lines=None):
    words, lines, cur = text.split(), [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if fnt.getlength(trial) <= width * S or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .,;") + "…"
    return lines


def text(d, xy, s, size, fill=INK, bold=False, anchor="la"):
    d.text((xy[0] * S, xy[1] * S), s, font=font(size, bold), fill=fill, anchor=anchor)


def para(d, xy, s, size, width, fill=INK, bold=False, max_lines=None, gap=3, center=False):
    fnt = font(size, bold)
    y = xy[1]
    for line in wrap(s, fnt, width, max_lines):
        x = xy[0] + (width - fnt.getlength(line) / S) / 2 if center else xy[0]
        d.text((x * S, y * S), line, font=fnt, fill=fill)
        y += size + gap
    return y


def rr(d, box, r, fill=None, outline=None, width=1):
    """box = (x, y, largeur, hauteur) ; r est borné pour rester valide."""
    x, y, w, h = box
    r = max(0, min(r, w / 2, h / 2))
    d.rounded_rectangle(sc((x, y, x + w, y + h)), radius=r * S, fill=fill, outline=outline, width=max(1, int(width * S)))


def split(label):
    main, _, sub = (label or "").partition("|")
    return main.strip(), sub.strip()


# ---------------------------------------------------------------- scènes (coordonnées dans la zone de contenu 500 x 264)
def scene_layout(kind):
    if kind == "form":
        return [("input", (30, 14, 440, 38)), ("input", (30, 62, 440, 38)), ("input", (30, 110, 440, 38)),
                ("textarea", (30, 158, 440, 56)), ("button", (340, 224, 130, 30))]
    if kind == "profile":
        return [("avatar", (30, 22, 76, 76)), ("title", (122, 26, 340, 28)), ("bio", (122, 60, 346, 44)),
                ("tags", (30, 124, 440, 30)), ("stars", (30, 168, 300, 28)), ("button", (340, 220, 130, 32))]
    if kind == "listing":
        return [("search", (30, 14, 440, 34)), ("card", (30, 60, 136, 150)), ("card", (182, 60, 136, 150)),
                ("card", (334, 60, 136, 150)), ("button", (30, 222, 160, 32))]
    if kind == "chat":
        return [("bubble", (30, 14, 310, 50)), ("bubble_r", (160, 76, 310, 50)), ("bubble", (30, 138, 310, 50)),
                ("input", (30, 214, 330, 38)), ("button", (372, 214, 98, 38))]
    if kind == "chart":
        return [("bar", (36 + i * 56, 20, 40, 200)) for i in range(5)] + [("stat", (322, 20, 150, 92)), ("stat", (322, 126, 150, 92))]
    if kind == "doc":
        return [("heading", (36, 14, 428, 30)), ("para", (36, 54, 428, 52)), ("para", (36, 116, 428, 52)),
                ("para", (36, 178, 428, 52)), ("button", (350, 236, 114, 26))]
    if kind == "flow":
        return [("box", (24, 28, 140, 66)), ("box", (180, 28, 140, 66)), ("box", (336, 28, 140, 66)),
                ("box", (336, 150, 140, 66)), ("box", (180, 150, 140, 66)), ("box", (24, 150, 140, 66))]
    if kind == "calc":
        return [("row", (30, 12, 440, 38)), ("row", (30, 58, 440, 38)), ("row", (30, 104, 440, 38)),
                ("row", (30, 150, 440, 38)), ("total", (30, 200, 440, 52))]
    if kind == "settings":
        return [("toggle", (30, 14, 440, 46)), ("toggle", (30, 68, 440, 46)), ("toggle", (30, 122, 440, 46)),
                ("button", (30, 184, 150, 34)), ("status", (200, 180, 270, 66))]
    raise ValueError(kind)


def default_label(kind, kind_el, i):
    return {"input": "Champ", "textarea": "Fanazavana", "button": "Tohiny", "card": "Vokatra", "search": "Karohy"}.get(kind_el, f"Dingana {i + 1}")


def star(d, cx, cy, r, fill):
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        rad = r if k % 2 == 0 else r * 0.45
        pts.append(((cx + rad * math.cos(ang)) * S, (cy + rad * math.sin(ang)) * S))
    d.polygon(pts, fill=fill)


def draw_element(d, kind_el, box, label, state, typed, accent, tint, anchor_info, pulse):
    """state : 'idle' | 'active' | 'done'. typed : texte visible pour les champs (None = tout afficher)."""
    x, y, w, h = box
    main, sub = split(label)
    border = {"idle": LINE, "active": accent, "done": mix(GREEN, "#ffffff", .35)}[state]
    fill = {"idle": PAPER, "active": tint, "done": "#f0fdf4"}[state]
    bw = 2.5 + pulse * 1.2 if state == "active" else 1.5

    if kind_el in ("input", "textarea"):
        rr(d, box, 7, fill, border, bw)
        text(d, (x + 10, y + 5), main, 9.5, MUTED)
        shown = sub if typed is None else sub[: int(len(sub) * typed)]
        if state == "idle":
            shown = ""
        if kind_el == "textarea":
            para(d, (x + 10, y + 20), shown, 12, w - 20, INK, max_lines=2)
        else:
            text(d, (x + 10, y + 19), shown, 13, INK)
    elif kind_el == "button":
        rr(d, box, 8, accent if state != "idle" else mix(accent, "#ffffff", .25), None)
        if state == "active":
            rr(d, (x - 3, y - 3, w + 6, h + 6), 10, None, accent, 2 + pulse)
        text(d, (x + w / 2, y + h / 2), main or "Tohiny", 12.5, "#ffffff", True, "mm")
    elif kind_el == "search":
        rr(d, box, h / 2, fill, border, bw)
        cx, cy = x + 18, y + h / 2
        d.ellipse(sc((cx - 6, cy - 7, cx + 6, cy + 5)), outline=MUTED, width=int(2 * S))
        d.line(sc((cx + 4, cy + 3, cx + 9, cy + 9)), fill=MUTED, width=int(2 * S))
        shown = sub if state != "idle" else ""
        if typed is not None and state == "active":
            shown = sub[: int(len(sub) * typed)]
        text(d, (x + 36, y + h / 2), shown or main, 12.5, INK if shown else MUTED, False, "lm")
    elif kind_el == "card":
        rr(d, box, 10, fill, border, bw)
        rr(d, (x + 8, y + 8, w - 16, h * 0.5), 7, mix(accent, "#ffffff", .8 if state != "done" else .6), None)
        text(d, (x + w / 2, y + 8 + h * 0.25), "▲" if False else "", 10)
        para(d, (x + 10, y + h * 0.5 + 16), main, 12.5, w - 20, INK, True, max_lines=2)
        para(d, (x + 10, y + h * 0.5 + 36), sub, 10.5, w - 20, MUTED, max_lines=2)
    elif kind_el == "avatar":
        d.ellipse(sc((x, y, x + w, y + h)), fill=mix(accent, "#ffffff", .7), outline=border, width=int(bw * S))
        d.ellipse(sc((x + w * .35, y + h * .2, x + w * .65, y + h * .48)), fill=accent)
        d.pieslice(sc((x + w * .2, y + h * .52, x + w * .8, y + h * 1.2)), 180, 360, fill=accent)
    elif kind_el == "title":
        rr(d, (x - 6, y - 4, w + 12, h + 8), 7, fill if state != "idle" else None, border if state != "idle" else None, bw)
        para(d, (x, y), main, 17, w, INK, True, max_lines=1)
    elif kind_el == "bio":
        rr(d, (x - 6, y - 4, w + 12, h + 8), 7, fill if state != "idle" else None, border if state != "idle" else None, bw)
        para(d, (x, y), main, 11.5, w, MUTED, max_lines=3)
    elif kind_el == "tags":
        rr(d, box, 8, fill if state != "idle" else None, border if state != "idle" else None, bw)
        tx = x + 8
        for tag in [t.strip() for t in main.split(",") if t.strip()]:
            tw = font(11, True).getlength(tag) / S + 20
            rr(d, (tx, y + 4, tw, h - 8), (h - 8) / 2, mix(accent, "#ffffff", .8), None)
            text(d, (tx + tw / 2, y + h / 2), tag, 11, accent, True, "mm")
            tx += tw + 8
    elif kind_el == "stars":
        rr(d, box, 8, fill if state != "idle" else None, border if state != "idle" else None, bw)
        for i in range(5):
            star(d, x + 18 + i * 24, y + h / 2, 10, AMBER)
        text(d, (x + 140, y + h / 2), (sub or main), 13, INK, True, "lm")
    elif kind_el in ("bubble", "bubble_r"):
        mine = kind_el == "bubble_r"
        rr(d, box, 12, mix(accent, "#ffffff", .15) if mine else fill, border, bw)
        para(d, (x + 12, y + 8), main, 12, w - 24, "#ffffff" if mine else INK, max_lines=3)
    elif kind_el == "bar":
        value = 60
        try:
            value = int(sub)
        except ValueError:
            pass
        bh = (h - 24) * value / 100
        rr(d, (x, y + h - 24 - bh, w, bh), 6, accent if state != "idle" else mix(accent, "#ffffff", .55), border if state == "active" else None, bw if state == "active" else 1)
        lab = main
        while font(8, False).getlength(lab) > 58 * S and len(lab) > 3:
            lab = lab[:-2].rstrip() + "…" if not lab.endswith("…") else lab[:-2] + "…"
        text(d, (x + w / 2, y + h - 10), lab, 8, MUTED, False, "mm")
        if state == "done":
            text(d, (x + w / 2, y + h - 24 - bh - 8), "✓", 11, GREEN, True, "mm") if False else None
    elif kind_el == "stat":
        rr(d, box, 10, fill, border, bw)
        text(d, (x + 12, y + 12), main, 13, INK, True)
        para(d, (x + 12, y + 34), sub, 11, w - 24, MUTED, max_lines=3)
    elif kind_el == "heading":
        text(d, (x, y + 2), main, 16, INK, True)
        d.line(sc((x, y + h, x + w, y + h)), fill=accent if state != "idle" else LINE, width=int((3 if state == "active" else 2) * S))
        if state == "active":
            rr(d, (x - 6, y - 4, w + 12, h + 10), 7, None, accent, 2 + pulse)
    elif kind_el == "para":
        rr(d, box, 8, fill, border, bw)
        text(d, (x + 12, y + 8), main, 12.5, INK, True)
        text(d, (x + 12, y + 26), sub, 11, MUTED)
        d.line(sc((x + 12, y + 44, x + w * .8, y + 44)), fill=LINE, width=int(2 * S))
    elif kind_el == "box":
        rr(d, box, 12, fill, border, bw)
        para(d, (x + 8, y + h / 2 - (len(wrap(main, font(12.5, True), w - 16, 2)) * 16) / 2), main, 12.5, w - 16, INK, True, max_lines=2, center=True)
        if sub:
            text(d, (x + w / 2, y + h - 9), sub, 9, MUTED, False, "mm")
    elif kind_el == "row":
        rr(d, box, 8, fill, border, bw)
        text(d, (x + 14, y + h / 2), main, 13, INK, False, "lm")
        text(d, (x + w - 14, y + h / 2), sub, 13.5, INK, True, "rm")
    elif kind_el == "total":
        rr(d, box, 10, mix(accent, "#ffffff", .85) if state == "idle" else tint, accent if state != "idle" else LINE, bw)
        text(d, (x + 14, y + h / 2), main, 14, INK, True, "lm")
        text(d, (x + w - 14, y + h / 2), sub, 15, accent, True, "rm")
    elif kind_el == "toggle":
        rr(d, box, 9, fill, border, bw)
        text(d, (x + 14, y + 12), main, 13.5, INK, True)
        text(d, (x + 14, y + 30), sub, 11, MUTED)
        on = state == "done"
        tx = x + w - 56
        rr(d, (tx, y + h / 2 - 11, 40, 22), 11, GREEN if on else LINE, None)
        d.ellipse(sc((tx + (20 if on else 2), y + h / 2 - 9, tx + (38 if on else 20), y + h / 2 + 9)), fill="#ffffff")
    elif kind_el == "status":
        rr(d, box, 10, fill if state != "idle" else "#f8fafc", border, bw)
        text(d, (x + 14, y + 14), main, 13.5, INK, True)
        text(d, (x + 14, y + 38), sub, 12, GREEN if state == "done" else MUTED, True)

    if state == "done" and kind_el not in ("bar",):
        cx, cy = x + w - 4, y + 4
        d.ellipse(sc((cx - 9, cy - 9, cx + 9, cy + 9)), fill=GREEN, outline="#ffffff", width=int(1.5 * S))
        d.line(sc((cx - 4, cy, cx - 1, cy + 3, cx + 4, cy - 3)), fill="#ffffff", width=int(2 * S), joint="curve")


def draw_cursor(d, x, y, click):
    if click > 0:
        r = 6 + click * 22
        d.ellipse(sc((x - r, y - r, x + r, y + r)), outline="#ffffff", width=int(2.5 * S))
        d.ellipse(sc((x - r, y - r, x + r, y + r)), outline=INK, width=int(1 * S))
    pts = [(0, 0), (0, 17), (4.5, 13), (7.5, 20), (10, 19), (7, 12), (13, 12)]
    poly = [((x + px) * S, (y + py) * S) for px, py in pts]
    d.polygon(poly, fill=INK, outline="#ffffff")
    d.line(poly + [poly[0]], fill="#ffffff", width=int(1.4 * S))


def gradient(c1, c2):
    img = Image.new("RGB", (W * S, H * S))
    d = ImageDraw.Draw(img)
    for yy in range(H * S):
        d.line((0, yy, W * S, yy), fill=mix(c1, c2, yy / (H * S - 1)))
    return img


def check_mark(d, cx, cy, r, color="#ffffff"):
    d.ellipse(sc((cx - r, cy - r, cx + r, cy + r)), outline=color, width=int(4 * S))
    d.line(sc((cx - r * .45, cy + r * .02, cx - r * .1, cy + r * .38, cx + r * .5, cy - r * .32)), fill=color, width=int(5 * S), joint="curve")


class Video:
    def __init__(self, index, title, theme, label):
        self.index, self.title, self.theme, self.label = index, title, theme, label
        self.c1, self.c2 = THEMES[theme]
        self.scene, self.labels, self.steps = STEPS[title]
        self.layout = scene_layout(self.scene)
        self.n = len(self.steps)
        self.total = INTRO + STEP * self.n + OUTRO
        self.tint = mix(self.c1, "#ffffff", .88)
        self.grad = gradient(self.c1, self.c2)
        self.shorts = [s.split(":", 1)[0].strip() for _, s in self.steps]
        self.caps = [s.split(":", 1)[1].strip() if ":" in s else s for _, s in self.steps]

    # position de la souris pour un élément (coordonnées écran)
    def anchor(self, elem):
        kind_el, (x, y, w, h) = self.layout[elem]
        return 24 + x + w * (0.55 if kind_el not in ("avatar",) else 0.5), 70 + 26 + y + h * 0.6

    def intro_outro(self, t, outro):
        img = self.grad.copy()
        d = ImageDraw.Draw(img)
        d.ellipse(sc((560, -120, 960, 280)), fill=mix(self.c1, "#ffffff", .1))
        d.ellipse(sc((-120, 300, 220, 640)), fill=mix(self.c2, "#000000", .12))
        chip_w = 24 + font(12, True).getlength(self.label) / S
        rr(d, (40, 40, chip_w, 28), 14, mix(self.c1, "#ffffff", .25), None)
        text(d, (40 + chip_w / 2, 54), self.label, 12, "#ffffff", True, "mm")
        if not outro:
            para(d, (40, 150), self.title, 34, 700, "#ffffff", True, max_lines=4, gap=8)
            text(d, (40, 392), "Fanazavana dingana amin'ny dingana", 16, mix("#ffffff", self.c1, .25))
            text(d, (40, 416), f"{self.n} dingana", 13, mix("#ffffff", self.c1, .35))
        else:
            check_mark(d, 86, 140, 34)
            text(d, (140, 124), "Fintina", 30, "#ffffff", True)
            y = 190
            for i, s in enumerate(self.shorts):
                appear = ease((t - 0.2 - i * 0.15) / 0.3)
                col = mix(self.c2, "#ffffff", appear)
                d.ellipse(sc((60, y + 2, 78, y + 20)), fill=col)
                text(d, (69, y + 11), str(i + 1), 11, self.c2, True, "mm")
                text(d, (92, y + 11), s, 17, col, False, "lm")
                y += 34
        return img

    def ui(self, t):
        # t : secondes depuis le début des étapes
        idx = min(self.n - 1, int(t // STEP))
        tau = t - idx * STEP
        img = Image.new("RGB", (W * S, H * S), BG)
        d = ImageDraw.Draw(img)
        # bandeau
        d.rectangle(sc((0, 0, W, 54)), fill=self.c1)
        chip_w = 20 + font(10.5, True).getlength(self.label) / S
        rr(d, (20, 15, chip_w, 24), 12, mix(self.c1, "#ffffff", .25), None)
        text(d, (20 + chip_w / 2, 27), self.label, 10.5, "#ffffff", True, "mm")
        fnt = 17
        while font(fnt, True).getlength(self.title) / S > W - chip_w - 70 and fnt > 11:
            fnt -= 1
        text(d, (20 + chip_w + 14, 27), self.title, fnt, "#ffffff", True, "lm")
        # fenêtre
        rr(d, (24, 70, 500, 290), 12, PAPER, LINE, 1.5)
        d.rounded_rectangle(sc((24, 70, 524, 96)), radius=12 * S, fill="#f1f5f9", corners=(True, True, False, False))
        for k, col in enumerate(("#f87171", "#fbbf24", "#4ade80")):
            d.ellipse(sc((36 + k * 16, 79, 46 + k * 16, 89)), fill=col)
        rr(d, (110, 76, 300, 14), 7, "#e2e8f0", None)
        # éléments
        elem_idx = [e for e, _ in self.steps]
        pulse = (math.sin(tau * 6) + 1) / 2
        active = elem_idx[idx]
        done = set(elem_idx[:idx])
        typed = None
        if tau > 1.2:
            typed = ease((tau - 1.2) / 1.6)
        elif tau <= 1.2:
            typed = 0.0
        active_phase = tau >= 0.9
        ox, oy = 24, 96
        for i, (kind_el, box) in enumerate(self.layout):
            lab = self.labels.get(i, default_label(self.scene, kind_el, i))
            if i == active and active_phase:
                state = "active"
            elif i in done:
                state = "done"
            else:
                state = "idle"
            if self.scene == "flow" and i > 0:
                pass
            abs_box = (ox + box[0], oy + box[1], box[2], box[3])
            draw_element(d, kind_el, abs_box, lab, state, typed if state == "active" else None, self.c1, self.tint, None, pulse)
        if self.scene == "flow":
            pairs = [(0, 1, "h"), (1, 2, "h"), (2, 3, "v"), (3, 4, "hl"), (4, 5, "hl")]
            for a, b, mode in pairs:
                (_, ba), (_, bb) = self.layout[a], self.layout[b]
                ax, ay, aw, ah = ba
                bx, by, bw_, bh = bb
                if mode == "h":
                    p1, p2 = (ox + ax + aw, oy + ay + ah / 2), (ox + bx, oy + by + bh / 2)
                elif mode == "hl":
                    p1, p2 = (ox + ax, oy + ay + ah / 2), (ox + bx + bw_, oy + by + bh / 2)
                else:
                    p1, p2 = (ox + ax + aw / 2, oy + ay + ah), (ox + bx + bw_ / 2, oy + by)
                d.line(sc((*p1, *p2)), fill=MUTED, width=int(2 * S))
                ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
                tip = p2
                wing = [(tip[0] - 9 * math.cos(ang - .45), tip[1] - 9 * math.sin(ang - .45)), tip,
                        (tip[0] - 9 * math.cos(ang + .45), tip[1] - 9 * math.sin(ang + .45))]
                d.polygon([(px * S, py * S) for px, py in wing], fill=MUTED)
        # curseur
        tx, ty = self.anchor(active)
        if idx == 0:
            sx, sy = 480, 300
        else:
            sx, sy = self.anchor(elem_idx[idx - 1])
        k = ease(tau / 0.9)
        cx, cy = sx + (tx - sx) * k, sy + (ty - sy) * k
        click = (tau - 0.9) / 0.5 if 0.9 <= tau <= 1.4 else 0
        draw_cursor(d, cx, cy, click)
        # panneau des étapes
        rr(d, (542, 70, 234, 290), 12, PAPER, LINE, 1.5)
        text(d, (558, 88), "DINGANA", 11, MUTED, True)
        slot = min(52, 236 / self.n)
        for i, short in enumerate(self.shorts):
            yy = 108 + i * slot
            if i < idx:
                d.ellipse(sc((556, yy, 578, yy + 22)), fill=GREEN)
                d.line(sc((561, yy + 11, 565, yy + 15, 573, yy + 7)), fill="#ffffff", width=int(2 * S), joint="curve")
                col, bold = MUTED, False
            elif i == idx:
                d.ellipse(sc((554, yy - 2, 580, yy + 24)), fill=self.c1)
                text(d, (567, yy + 11), str(i + 1), 12, "#ffffff", True, "mm")
                col, bold = INK, True
            else:
                d.ellipse(sc((556, yy, 578, yy + 22)), outline=LINE, width=int(2 * S))
                text(d, (567, yy + 11), str(i + 1), 11, MUTED, True, "mm")
                col, bold = MUTED, False
            para(d, (590, yy + 1), short, 12, 176, col, bold, max_lines=2, gap=2)
        # légende
        rr(d, (24, 374, 96, 22), 11, self.c1, None)
        text(d, (72, 385), f"Dingana {idx + 1}/{self.n}", 11, "#ffffff", True, "mm")
        para(d, (24, 402), self.caps[idx], 17, 752, INK, True, max_lines=2, gap=4)
        # progression
        d.rectangle(sc((0, 444, W, 450)), fill="#dbe3ec")
        d.rectangle(sc((0, 444, W * min(1, (t) / (STEP * self.n)), 450)), fill=self.c1)
        return img

    def frame(self, t):
        steps_end = INTRO + STEP * self.n
        if t < INTRO:
            img = self.intro_outro(t, False)
            if t > INTRO - 0.25:
                img = Image.blend(img, self.ui(0), ease((t - (INTRO - 0.25)) / 0.25))
        elif t < steps_end:
            img = self.ui(t - INTRO)
            if t < steps_end:
                pass
        else:
            to = t - steps_end
            img = self.intro_outro(to, True)
            if to < 0.25:
                img = Image.blend(self.ui(STEP * self.n - 0.01), img, ease(to / 0.25))
        return img.reduce(S)


def render(args):
    index, title, theme, label, out_name = args
    video = Video(index, title, theme, label)
    out = OUT_DIR / out_name
    tmp = OUT_DIR / (out_name + ".part.mp4")
    frames = int(video.total * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", "-an", str(tmp)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(frames):
        proc.stdin.write(video.frame(f / FPS).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg a échoué pour {title}")
    os.replace(tmp, out)
    return out_name


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    missing = [t for t, *_ in LESSONS if t not in STEPS]
    if missing:
        raise SystemExit(f"Scénarios manquants : {missing}")
    jobs, mapping = [], {}
    for index, (title, _icon, theme, label) in enumerate(LESSONS, start=1):
        name = f"{index:02d}-{slugify(title)}"
        jobs.append((index, title, theme, label, name + ".mp4"))
        mapping[title] = (f"/videos/{name}.mp4", f"/illustrations/{name}.svg")
    args = sys.argv[1:]
    if args and args[0] == "--still":
        n, t = args[1].split(":")
        i, title, theme, label, _ = jobs[int(n) - 1]
        Video(i, title, theme, label).frame(float(t)).save(args[2] if len(args) > 2 else f"/tmp/still-{n}-{t}.png")
        return
    if args and args[0] == "--only":
        wanted = {int(a) for a in args[1:]}
        jobs = [j for j in jobs if j[0] in wanted]
    with Pool(2) as pool:
        for done in pool.imap_unordered(render, jobs):
            print("OK", done, flush=True)
    lines = ['"""Fichier généré par scripts/make_lesson_videos.py : titre de leçon -> (vidéo, affiche)."""', "", "VIDEOS = {"]
    lines += [f"    {title!r}: ({video!r}, {poster!r})," for title, (video, poster) in mapping.items()]
    lines += ["}", ""]
    MAP_FILE.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
