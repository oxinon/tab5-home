"""Figures of the AI-Bot tile besides the robot: people, anime and a cat (from our CoreP4X bot, only simple shapes).

draw(d, name, cx, cy, s, ...) is a generator like bot_face.draw. Places are relative to the middle of the figure: from -106 (hair) to 88 (clothes)."""
import math

from bot import ERROR, IDLE, LISTEN, SPEAK, THINK
from bot_theme import C, figure, mix

WHITE, INK, LIP = 0xFFFFFF, 0x2A1E22, 0xB4505A
MOUTH, TONGUE = 0x7A2630, 0xE77F86


class Pen:
    """Shapes in the measure of the figure"""

    def __init__(self, d, cx, cy, s):
        self.d, self.cx, self.cy, self.s = d, cx, cy, s

    def dot(self, x, y, r, c):
        s = self.s
        self.d.circle(self.cx + x * s, self.cy + y * s, r * s, c)

    def box(self, x, y, w, h, r, c):
        s = self.s
        self.d.round(self.cx + x * s, self.cy + y * s, max(1, w * s), max(1, h * s), r * s, c)

    def oval(self, x, y, w, h, c):
        """w, h: half of the size"""
        self.box(x - w, y - h, 2 * w, 2 * h, min(w, h), c)

    def arc(self, x, y, r, wide, a0, a1, c):
        s = self.s
        r0 = int(r * s)
        self.d.arc(self.cx + x * s, self.cy + y * s, r0, r0 + max(2, int(wide * s + 0.5)), a0, a1, c)

    def tri(self, x0, y0, x1, y1, x2, y2, c):
        s, a, b = self.s, self.cx, self.cy
        self.d.triangle(a + x0 * s, b + y0 * s, a + x1 * s, b + y1 * s, a + x2 * s, b + y2 * s, c)

    def limb(self, x0, y0, r0, x1, y1, r1, c):
        """Two circles and everything between them: chin, strand of hair, shoulder"""
        dx, dy = x1 - x0, y1 - y0
        n = math.sqrt(dx * dx + dy * dy) or 1
        k = max(-0.99, min(0.99, (r0 - r1) / n))             # the edges touch both circles
        q = math.sqrt(1 - k * k)
        dx, dy = dx / n, dy / n
        ax, ay, bx, by = dx * k - dy * q, dy * k + dx * q, dx * k + dy * q, dy * k - dx * q
        self.dot(x0, y0, r0, c)
        if r1 > 0.8:
            self.dot(x1, y1, r1, c)
        self.tri(x0 + ax * r0, y0 + ay * r0, x0 + bx * r0, y0 + by * r0, x1 + ax * r1, y1 + ay * r1, c)
        self.tri(x0 + bx * r0, y0 + by * r0, x1 + ax * r1, y1 + ay * r1, x1 + bx * r1, y1 + by * r1, c)

    def strands(self, rows, c):
        for r in rows:
            self.limb(*r, c)


def draw(d, name, cx, cy, s, mood, level, now, happy, col):
    p = Pen(d, cx, cy, s)
    sway = 2.2 * math.sin(now / (330 if mood == SPEAK else 900))                    # the head moves, the shoulders stay
    head = Pen(d, cx + int(sway * s), cy + int((1.6 * math.sin(now / 620) + (1.5 if mood == ERROR else 0)) * s), s)
    look = Look(mood, level, now, happy, col)
    look.skin, look.hair, look.clothes, look.iris = figure(name)
    yield from FIGURES[name](p, head, look)
    if mood == THINK:
        yield
        _thoughts(p, look)


class Look:
    """What the face does at the moment"""

    def __init__(self, mood, level, now, happy, col):
        self.mood, self.now, self.col, self.happy = mood, now, col, happy and mood == IDLE
        self.blink = mood != LISTEN and (now % 4300 < 150 or 4500 < now % 9100 < 4640)
        self.open = min(1.0, level / 1500) * (0.7 + 0.3 * math.sin(now / 75)) if mood == SPEAK else 0
        self.x = self.y = 0
        if mood == THINK:
            self.x, self.y = 3 + 1.5 * math.sin(now / 700), -4
        elif mood == IDLE:
            self.x = 4 * (0, 0, 1, 0, 0, -1, 0)[now // 1700 % 7]
        self.glow = 0.55 + 0.45 * math.sin(now / 240) if mood in (THINK, LISTEN) else 0.8


def _tones(c):
    """dark, light"""
    return mix(c, 0x140A1E, 0.3), mix(c, WHITE, 0.32)


def _headset(h, look, side, x, y):
    """The lamp has the colour of the mood"""
    h.box(side * x - 8, y - 15, 16, 30, 7, 0x3A3E4A)
    h.box(side * x - 4, y - 9, 8, 18, 4, mix(0x3A3E4A, look.col, look.glow))


def _thoughts(p, look):
    """Bubbles that rise beside the head"""
    for i, (x, y, r) in enumerate(((84, -58, 5), (97, -76, 7), (112, -98, 10))):
        p.dot(x, y, r, mix(C.BG, look.col, 0.4 + 0.6 * max(0, math.sin(look.now / 260 - i * 0.9))))


def _mouth(h, look, y, wide, lip=None, color=LIP):
    if look.mood == SPEAK and look.open > 0.06:
        up = 2.5 + 8 * look.open
        w = wide * (0.95 - 0.2 * look.open)
        if lip is not None:
            h.oval(0, y + 1, w + 2.2, up + 2.2, lip)
        h.oval(0, y + 1, w, up, MOUTH)
        if up > 5:
            h.oval(0, y + 1 + up * 0.55, w * 0.6, up * 0.38, TONGUE)
            h.box(-w * 0.55, y + 1 - up + 1, w * 1.1, 2.4, 1, WHITE)
    elif look.mood == LISTEN:
        h.oval(0, y + 1, 3.4, 3, color)
    elif look.mood == THINK:
        h.limb(-1, y + 1, 1.3, 7, y - 1, 1.3, color)
    elif look.mood == ERROR:
        h.arc(0, y + wide + 1, wide, 2.4, 235, 305, color)
    else:
        if lip is not None:
            h.arc(0, y - wide, wide, 4, 45, 135, lip)
        h.arc(0, y - wide * (1.05 if look.happy else 1), wide, 2.4, 35, 145, color)


def _brows(h, look, x, y, long, wide, c):
    for side in (-1, 1):
        inner = {ERROR: -5, THINK: -3 if side > 0 else 1, LISTEN: -2}.get(look.mood, 0)
        up = {LISTEN: -4, THINK: -3 if side > 0 else 0}.get(look.mood, 0)
        h.limb(side * (x - long), y + up + inner, wide, side * (x + long), y + up + (3 if look.mood == ERROR else 1), wide * 0.6, c)


def _eyes(h, look, x, y, w, high, lash, wide):
    """Eyes of people: white, iris, light"""
    for side in (-1, 1):
        ex = side * x
        if look.blink or look.happy:
            if look.happy:
                h.arc(ex, y + w * 0.7, w * 0.95, wide, 205, 335, lash)
            else:
                h.arc(ex, y - w * 0.4, w * 0.95, wide, 25, 155, lash)
            continue
        hh = high * (1.12 if look.mood == LISTEN else 0.8 if look.mood == ERROR else 1)
        h.oval(ex, y, w, hh, WHITE)
        r = min(hh, w * 0.66)
        ix, iy = ex + look.x * w / 13, y + look.y * w / 16
        h.dot(ix, iy, r, mix(look.iris, 0, 0.35))
        h.dot(ix, iy, r * 0.8, look.iris)
        h.dot(ix, iy, r * 0.45, 0x14101A)
        h.dot(ix + r * 0.35, iy - r * 0.38, max(1.2, r * 0.27), WHITE)
        h.arc(ex, y + w * 0.55, w * 1.22, wide, 220, 320, lash)


def _anime_eyes(h, look, x, y, w, high, lash, wide, flick):
    """Large eyes with a shaded iris and two lights"""
    for side in (-1, 1):
        ex = side * x
        if look.blink or look.happy:
            if look.happy:
                h.arc(ex, y + w * 0.75, w * 0.95, wide, 200, 340, lash)
            else:
                h.arc(ex, y - w * 0.2, w * 0.95, wide, 20, 160, lash)
            continue
        hh = high * (1.08 if look.mood == LISTEN else 0.86 if look.mood == ERROR else 1)
        h.oval(ex, y, w, hh, WHITE)
        ix, iy, iw, ih = ex + look.x * 0.7, y + look.y * 0.7 + 1, w * 0.76, hh * 0.86
        h.oval(ix, iy, iw, ih, mix(look.iris, 0x100820, 0.6))
        h.oval(ix, iy + ih * 0.22, iw * 0.86, ih * 0.72, look.iris)
        h.oval(ix, iy + ih * 0.52, iw * 0.6, ih * 0.36, mix(look.iris, WHITE, 0.45))
        h.oval(ix, iy - ih * 0.05, iw * 0.36, ih * 0.42, 0x140C1C)
        h.dot(ix + iw * 0.36, iy - ih * 0.42, iw * 0.34, WHITE)
        h.dot(ix - iw * 0.4, iy + ih * 0.42, iw * 0.17, WHITE)
        h.arc(ex, y - hh + w * 1.0, w * 0.96, wide, 195, 345, lash)
        if flick:                           # lashes at the outer end
            h.limb(ex + side * w * 0.8, y - hh * 0.55, wide * 0.55, ex + side * (w + 6), y - hh * 0.95, 0.6, lash)
            h.limb(ex + side * w * 0.95, y - hh * 0.3, wide * 0.45, ex + side * (w + 6), y - hh * 0.45, 0.6, lash)


def _neck(p, skin, dark, w, top=14):
    p.box(-w, top, 2 * w, 44, w * 0.5, dark)
    p.box(-w, top + 14, 2 * w, 32, w * 0.5, skin)


# -- People --------------------------------------------------------------------------
def _woman(p, h, look):
    skin, hair, cloth = look.skin, look.hair, look.clothes
    shade, shine = _tones(hair)
    dark, soft = mix(skin, 0x8A3A2A, 0.25), mix(skin, 0xFF6A6A, 0.3)
    h.limb(0, -44, 64, 0, 26, 58, shade)                     # long hair behind the shoulders
    yield
    _neck(p, skin, dark, 14)
    p.box(-70, 50, 140, 39, 19, cloth)
    p.tri(-22, 51, 22, 51, 0, 74, skin)
    p.box(-14, 42, 28, 14, 7, skin)
    yield
    for side in (-1, 1):                                     # strands in front of the shoulders
        h.limb(side * 55, -24, 14, side * 58, 50, 10, hair)
        h.limb(side * 58, 40, 11, side * 50, 72, 4, hair)
    h.dot(0, -42, 63, hair)
    yield
    h.limb(0, -30, 50, 0, 8, 23, skin)
    for side in (-1, 1):
        h.oval(side * 31, -1, 9, 5, soft)
    yield
    _brows(h, look, 21, -41, 9, 2, mix(hair, INK, 0.45))
    _eyes(h, look, 21, -23, 12, 9, INK, 3.4)
    yield
    if not look.happy and not look.blink:
        for side in (-1, 1):
            h.limb(side * 31, -27, 1.6, side * 37, -32, 0.6, INK)
    h.arc(0, -8, 4, 1.8, 40, 140, dark)
    _mouth(h, look, 13, 10, mix(skin, 0xD0405A, 0.65), 0xA83A4C)
    yield
    h.limb(-14, -86, 16, -48, -52, 12, hair)                 # parting on the side
    h.limb(-48, -56, 12, -54, -8, 8, hair)
    h.limb(-14, -86, 17, 34, -68, 17, hair)
    h.limb(34, -68, 17, 54, -36, 9, hair)
    h.limb(54, -40, 9, 55, -2, 7, hair)
    yield
    h.limb(-12, -90, 2.5, 26, -80, 3.5, shine)
    h.limb(26, -80, 3.5, 46, -58, 1.5, shine)
    h.limb(-26, -84, 2, -48, -58, 1.2, shine)
    _headset(h, look, 1, 60, -22)


def _man(p, h, look):
    skin, hair, cloth = look.skin, look.hair, look.clothes
    shade, shine = _tones(hair)
    dark = mix(skin, 0x7A3A24, 0.28)
    _neck(p, skin, dark, 20)
    p.box(-80, 47, 160, 42, 20, cloth)
    p.tri(-22, 45, 22, 45, 0, 70, skin)
    for side in (-1, 1):                                     # collar
        p.limb(side * 20, 46, 5, side * 5, 70, 4, mix(cloth, WHITE, 0.25))
    yield
    for side in (-1, 1):
        h.oval(side * 52, -22, 8, 13, dark)
        h.oval(side * 52, -22, 5, 9, skin)
    h.dot(0, -46, 56, shade)
    yield
    h.limb(0, -36, 51, 0, 3, 32, skin)
    for side in (-1, 1):                                     # short beard along the chin
        h.limb(side * 46, -14, 4, side * 30, 20, 7, mix(skin, hair, 0.6))
    h.limb(-28, 24, 8, 28, 24, 8, mix(skin, hair, 0.6))
    h.limb(-14, 13, 14, 14, 13, 14, mix(skin, hair, 0.6))
    h.limb(-13, 8, 12, 13, 8, 12, skin)
    yield
    _brows(h, look, 21, -41, 10, 3.6, mix(hair, INK, 0.3))
    _eyes(h, look, 21, -25, 11, 7.5, INK, 2.6)
    yield
    h.arc(0, -11, 6, 2.2, 30, 150, dark)
    _mouth(h, look, 10, 11, None, 0x9C4A44)
    yield
    h.limb(-42, -68, 15, 34, -84, 17, hair)                  # short hair, combed to the side
    h.limb(34, -84, 17, 47, -60, 10, hair)
    h.limb(-46, -66, 12, -50, -36, 5, hair)
    h.limb(47, -62, 9, 50, -36, 5, hair)
    h.limb(-20, -88, 13, 26, -98, 9, hair)
    yield
    h.limb(-30, -78, 2, 20, -92, 3, shine)
    h.limb(20, -92, 3, 38, -84, 1, shine)
    h.limb(-20, -66, 1.5, 24, -76, 1.5, shade)
    _headset(h, look, 1, 58, -22)


# -- Anime ------------------------------------------------------------------------------
def _anime_woman(p, h, look):
    skin, hair, cloth = look.skin, look.hair, look.clothes
    shade, shine = _tones(hair)
    dark, soft = mix(skin, 0xB04A5A, 0.28), mix(skin, 0xFF5A78, 0.38)
    wave = 3 * math.sin(look.now / 700)
    h.limb(0, -44, 66, 0, 10, 54, shade)
    for side in (-1, 1):                                     # two long tails that swing
        h.limb(side * 64, -62, 15, side * 92 + wave, 0, 17, hair)
        h.limb(side * 92 + wave, 0, 17, side * 88 + 2 * wave, 58, 3, hair)
        h.limb(side * 70, -52, 3, side * 90 + wave, 4, 2, shine)
        yield
    _neck(p, skin, dark, 10)
    p.box(-55, 56, 110, 33, 16, cloth)
    p.tri(-24, 56, 24, 56, 0, 80, WHITE)
    p.tri(-12, 54, 12, 54, 0, 68, skin)
    p.tri(0, 74, -16, 66, -16, 84, look.col)                 # the ribbon has the colour of the mood
    p.tri(0, 74, 16, 66, 16, 84, look.col)
    p.dot(0, 75, 5, mix(look.col, 0, 0.25))
    yield
    h.dot(0, -42, 66, hair)
    yield
    h.limb(0, -30, 54, 0, 22, 12, skin)
    for side in (-1, 1):
        h.oval(side * 32, 1, 9, 4.5, soft)
    yield
    _anime_eyes(h, look, 25, -21, 15, 18, INK, 4.2, True)
    yield
    h.limb(0, 1, 0.9, 1, 3, 0.9, dark)
    _mouth(h, look, 14, 8, None, 0xB4465A)
    yield
    h.strands(((-4, -88, 20, -42, -66, 16), (-4, -88, 20, 42, -66, 16)), hair)
    h.strands(((-40, -70, 14, -50, -30, 3), (-22, -76, 14, -24, -40, 1.5), (0, -78, 14, -5, -42, 1.5), (20, -76, 14, 17, -41, 1.5), (40, -70, 14, 40, -38, 2)), hair)
    _brows(h, look, 25, -47, 8, 1.5, mix(shade, INK, 0.35))
    yield
    for side in (-1, 1):
        h.limb(side * 55, -52, 9, side * 57, 4, 7, hair)
        h.limb(side * 57, 0, 7, side * 50, 32, 1.5, hair)
        h.dot(side * 64, -66, 9, look.col)
        h.dot(side * 64, -66, 5, mix(look.col, WHITE, 0.5))
    h.limb(-38, -80, 2.5, -8, -92, 3.5, shine)
    h.limb(-8, -92, 3.5, 32, -84, 2, shine)
    yield
    h.limb(0, -104, 4, 14 + wave, -112, 1, hair)             # a hair that never lies flat


def _anime_man(p, h, look):
    skin, hair, cloth = look.skin, look.hair, look.clothes
    shade, shine = _tones(hair)
    dark = mix(skin, 0x9A4A4A, 0.28)
    h.dot(0, -46, 60, shade)
    h.strands(((-44, -30, 16, -66, 14, 1), (44, -30, 16, 66, 14, 1), (-30, -10, 18, -40, 30, 1), (30, -10, 18, 40, 30, 1)), shade)
    yield
    _neck(p, skin, dark, 13)
    p.box(-70, 52, 140, 37, 18, cloth)
    p.tri(-18, 52, 18, 52, 0, 72, mix(cloth, 0, 0.45))
    for side in (-1, 1):                                     # high collar with a line in the colour of the mood
        p.limb(side * 26, 44, 7, side * 10, 78, 5, mix(cloth, WHITE, 0.16))
        p.limb(side * 26, 44, 1.6, side * 10, 78, 1.6, look.col)
    yield
    h.strands(((-20, -72, 28, -84, -76, 1), (20, -72, 28, 84, -76, 1), (-28, -52, 28, -80, -36, 1), (28, -52, 28, 80, -36, 1)), hair)
    yield
    h.strands(((-10, -76, 26, -50, -108, 1), (6, -76, 26, 4, -118, 1), (20, -74, 24, 56, -106, 1)), hair)
    yield
    h.limb(0, -32, 52, 0, 20, 14, skin)
    for side in (-1, 1):
        h.limb(side * 30, 2, 0.8, side * 34, -1, 0.8, dark)
        h.limb(side * 35, 2, 0.8, side * 39, -1, 0.8, dark)
    yield
    _anime_eyes(h, look, 24, -21, 13.5, 13.5, INK, 4, False)
    yield
    h.limb(0, -2, 0.9, 2, 3, 0.9, dark)
    _mouth(h, look, 14, 9, None, 0xA04A50)
    yield
    h.limb(-34, -74, 17, 34, -74, 17, hair)
    h.strands(((-36, -72, 15, -54, -26, 1), (-18, -74, 14, -32, -36, 1), (0, -74, 14, -8, -32, 1), (14, -76, 14, 14, -40, 1), (32, -74, 15, 38, -34, 1), (44, -66, 12, 55, -20, 1)), hair)
    _brows(h, look, 24, -42, 9, 2.2, mix(shade, INK, 0.35))
    yield
    h.strands(((-34, -84, 2, -12, -92, 3), (-12, -92, 3, 20, -88, 1.5), (-20, -70, 1.4, -28, -46, 0.8), (16, -72, 1.4, 15, -52, 0.8)), shine)
    _headset(h, look, -1, 58, -14)


def _cat(p, h, look):
    fur, inner, collar = look.hair, look.skin, look.clothes
    shade, shine = _tones(fur)
    twitch = 4 if look.now % 5200 < 180 or look.mood == LISTEN else 0
    p.limb(0, 58, 34, 0, 70, 18, fur)
    p.box(-42, 56, 84, 33, 16, fur)
    p.oval(0, 78, 20, 11, inner)
    yield
    for side in (-1, 1):
        h.limb(side * 48, -48, 26, side * (74 + twitch), -102, 5, fur)
        h.limb(side * 50, -54, 14, side * (69 + twitch), -90, 2, mix(inner, 0xFF7A8C, 0.45))
    yield
    h.limb(-34, -18, 52, 34, -18, 52, fur)
    yield
    h.limb(-22, 18, 22, 22, 18, 22, inner)
    h.limb(0, -10, 6, 0, 10, 20, inner)
    h.strands(((0, -68, 5, 0, -44, 1.5), (-16, -66, 4, -12, -48, 1.2), (16, -66, 4, 12, -48, 1.2)), shade)
    for side in (-1, 1):
        h.strands(((side * 84, -14, 3, side * 66, -10, 1), (side * 82, 4, 3, side * 66, 4, 1)), shade)
        h.oval(side * 52, 10, 10, 5, mix(fur, 0xFF5A78, 0.45))
    yield
    _anime_eyes(h, look, 36, -18, 17, 18, INK, 4, False)
    yield
    h.tri(-6, 5, 6, 5, 0, 12, 0xE8707E)
    if look.mood in (SPEAK, LISTEN) and (look.open > 0.06 or look.mood == LISTEN):
        _mouth(h, look, 20, 9)
    elif look.mood == ERROR:
        h.arc(0, 26, 8, 2.4, 220, 320, INK)
    else:
        for side in (-1, 1):
            h.arc(side * 7, 12, 6, 2.4, 20, 160, INK)
    for side in (-1, 1):                                     # whiskers
        h.limb(side * 58, 16, 0.9, side * 98, 10 + twitch, 0.7, shine)
        h.limb(side * 58, 23, 0.9, side * 96, 28 + twitch, 0.7, shine)
    yield
    p.box(-36, 44, 72, 11, 5, collar)
    p.dot(0, 57, 9, mix(look.col, 0, 0.3))                   # the bell has the colour of the mood
    p.dot(0, 56, 7.5, mix(0x3A3E4A, look.col, look.glow))
    p.dot(-2, 53, 2, WHITE)


FIGURES = {"woman": _woman, "man": _man, "anime_woman": _anime_woman, "anime_man": _anime_man, "cat": _cat}
