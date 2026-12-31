"""The bot: a small robot with a glowing face, or one of the figures of bot_figures.py. draw() is a generator; every mood has its own colour, eyes and movement."""
import math

import bot_figures
import bot_nerd                                      # adds itself to bot_figures.FIGURES
from bot import ERROR, IDLE, LISTEN, SPEAK, THINK
from bot_theme import C, mix

JOINT, GLASS, RIM = 0x6B6E78, 0x0E121B, 0x2C3342                 # the face stays dark, otherwise nothing glows
# needed room around the middle of the head for s = 1
HALF_W, HALF_H = 162, 132
ROLE = {IDLE: "eyes", LISTEN: "listen", THINK: "think", SPEAK: "eyes", ERROR: "error"}


class Recorder:
    """Takes the place of the display and only writes down the shapes: the browser draws the same picture from them. A shape is [kind, places ..., colour]
    with kind 0 circle, 1 rounded box, 2 arc, 3 triangle; rounded like tiles_bot.Pen"""

    def __init__(self):
        self.shapes = []

    def circle(self, x, y, r, color):
        self.shapes.append((0, int(x), int(y), max(1, int(r)), color))

    def round(self, x, y, w, h, r, color):
        if w > 0 and h > 0:
            self.shapes.append((1, int(x), int(y), int(w), int(h), int(min(r, w // 2, h // 2)), color))

    def arc(self, x, y, r0, r1, a0, a1, color):
        self.shapes.append((2, int(x), int(y), r0, r1, a0, a1, color))

    def triangle(self, x0, y0, x1, y1, x2, y2, color):
        self.shapes.append((3, int(x0), int(y0), int(x1), int(y1), int(x2), int(y2), color))


def draw(d, cx, cy, s, mood, level, now, happy=False, figure="robot"):
    robot = figure == "robot"
    col = C.MOOD[ROLE[mood]]
    dim, faint = mix(GLASS, col, 0.45), mix(C.BG, col, 0.16)
    if robot:
        cy += int(4 * s * math.sin(now / (260 if mood == SPEAK else 620)))       # it floats a little
    loud = min(1.0, level / 900)

    # light behind the head; it grows with the voice
    r = 116 + (14 * loud if mood in (LISTEN, SPEAK) else 3 * math.sin(now / 900))
    d.circle(cx, cy, r * s, mix(C.BG, col, 0.07 if robot else 0.14))
    yield
    d.circle(cx, cy, (r - 14) * s, mix(C.BG, col, 0.12 if robot else 0.24))
    yield
    if mood == LISTEN:                      # waves run towards the ears
        for i in range(3):
            k = 2 - (now // 170 + i) % 3
            rr = int((122 + 17 * k) * s)
            c = mix(C.BG, col, 0.75 - 0.2 * k if loud > 0.08 else 0.3)
            d.arc(cx, cy, rr, rr + max(3, int(4 * s)), 155, 205, c)
            d.arc(cx, cy, rr, rr + max(3, int(4 * s)), 335, 360, c)            # in two parts: angles only from 0 to 360
            d.arc(cx, cy, rr, rr + max(3, int(4 * s)), 0, 25, c)
        yield
    if not robot:
        yield from bot_figures.draw(d, figure, cx, cy, s, mood, level, now, happy, col)
        return

    def box(x, y, w, h, r, c):              # places relative to the middle of the head
        d.round(cx + int(x * s), cy + int(y * s), int(w * s), int(h * s), int(r * s), c)

    # antenna
    lean = 7 * math.sin(now / 300) if mood == THINK else 0
    box(-4, -112, 8, 34, 4, JOINT)
    pulse = 0.5 + 0.5 * math.sin(now / 240) if mood in (THINK, LISTEN) else 0.75
    d.circle(cx + int(lean * s), cy - int(114 * s), 14 * s, faint)
    d.circle(cx + int(lean * s), cy - int(114 * s), 9 * s, mix(dim, col, pulse))
    # ears
    for side in (-1, 1):
        box(side * 116 - 12, -30, 24, 62, 11, JOINT)
        box(side * 121 - 4, -17, 8, 36, 4, mix(dim, col, max(loud, 0.35)) if mood in (LISTEN, SPEAK) else dim)
    yield
    # head: shade below, shell, shine
    box(-112, -78, 224, 164, 62, C.SHADE)
    box(-112, -82, 224, 160, 62, C.SHELL)
    yield
    box(-62, -74, 92, 8, 4, C.SHINE)
    box(38, -74, 14, 8, 4, C.SHINE)
    # glass
    box(-94, -58, 188, 116, 46, RIM)
    box(-90, -54, 180, 108, 43, GLASS)
    yield
    _eyes(d, cx, cy, s, mood, now, col, dim, happy)
    yield
    _mouth(d, cx, cy, s, mood, level, now, col, dim)


def _eyes(d, cx, cy, s, mood, now, col, dim, happy):
    y = cy - int(12 * s)
    blink = now % 4300 < 150 or 4500 < now % 9100 < 4640
    look = 0
    if mood == THINK:
        look, y = int(9 * s * math.sin(now / 700)), y - int(7 * s)
    elif mood == IDLE:                      # looks around now and then
        look = int(8 * s) * ((0, 0, 1, 0, 0, -1, 0)[now // 1700 % 7])
    for side in (-1, 1):
        x = cx + int(side * 43 * s) + look
        if mood in (IDLE, SPEAK, ERROR):
            d.circle(cx + side * int(68 * s), cy + int(19 * s), 9 * s, C.CHEEK)
        if mood == ERROR:                   # sad: lids lean outwards
            d.circle(x, y + int(4 * s), 15 * s, dim)
            d.circle(x, y + int(4 * s), 12 * s, col)
            a, b = int(20 * s), int(12 * s)
            d.triangle(x - a, y - a, x + a, y - a, x + side * a, y + b // 2, GLASS)
        elif happy and mood == IDLE:
            d.arc(x, y + int(9 * s), int(13 * s), int(20 * s), 200, 340, col)
        elif blink and mood != LISTEN:
            d.round(x - int(16 * s), y - int(3 * s), int(32 * s), max(4, int(6 * s)), 3, col)
        else:
            w, h = (17, 21) if mood == LISTEN else (14, 14) if mood == THINK else (15, 19)
            for grow, c in ((4, dim), (0, col)):
                ww, hh = int((w + grow) * s), int((h + grow) * s)
                d.round(x - ww, y - hh, 2 * ww, 2 * hh, ww, c)
            d.circle(x + int(5 * s), y - int(h * 0.42 * s), 5 * s, C.SHINE)        # reflection makes it alive
            d.circle(x - int(5 * s), y + int(h * 0.4 * s), 2.5 * s, mix(col, C.SHINE, 0.6))


def _mouth(d, cx, cy, s, mood, level, now, col, dim):
    y = cy + int(28 * s)
    if mood == IDLE:
        d.arc(cx, y - int(13 * s), int(15 * s), int(20 * s), 30, 150, col)
    elif mood == LISTEN:
        d.circle(cx, y + int(2 * s), (5 + min(5, level / 120)) * s, dim)
        d.circle(cx, y + int(2 * s), (3 + min(5, level / 120)) * s, col)
    elif mood == THINK:
        for i in (-1, 0, 1):
            up = max(0, math.sin(now / 190 - i * 0.9))
            d.circle(cx + int(i * 17 * s), y + int((4 - 7 * up) * s), 4.5 * s, mix(dim, col, up))
    elif mood == SPEAK:                     # bars like the display of a tape recorder, driven by the voice
        k = min(1.0, level / 1500)
        for i, part in enumerate((0.35, 0.65, 0.9, 1, 0.9, 0.65, 0.35)):
            h = int((5 + 27 * k * part * (0.65 + 0.35 * math.sin(now / 70 + i * 1.9))) * s)
            d.round(cx + int((i * 11 - 36) * s), y + int(3 * s) - h // 2, int(7 * s), h, int(3 * s), col)
    else:
        d.arc(cx, y + int(17 * s), int(14 * s), int(19 * s), 215, 325, col)
