"""Pictures of the tile Castaway: pen, island, people, animals and ships, everything from simple shapes (our own drawings).

The stage is 200 units high, x = 0 in the middle, the sea begins at HORIZON, the man walks at y = GROUND. A Pen only collects shapes; tiles_fun.py
draws those parts of the picture that have changed. Colours of the night come from Pen.night."""
import math

HORIZON, GROUND = 104, 158
SKIN, HAIR, SHORTS, WHITE, INK = 0xF0B98A, 0x6B4023, 0x3B6FB0, 0xFFFFFF, 0x1E1A22
SAND, WOOD, LEAF, SEA, SKY = 0xF0D48A, 0x9A6536, 0x2F9A4A, 0x2378BE, 0x7CC8F2
RED, YELLOW, GREY = 0xD8443A, 0xF6CB45, 0x9AA3AD
BIG = 1.22                                                   # people are drawn 46 units high and shown this much larger
_MIX = {}


def mix(a, b, k):
    """k 0: a, 1: b"""
    out = 0
    for shift in (16, 8, 0):
        x, y = a >> shift & 255, b >> shift & 255
        out |= int(x + (y - x) * k) << shift
    return out


def ramp(t, a, b):
    """0 before a, 1 after b, soft in between"""
    k = max(0.0, min(1.0, (t - a) / (b - a)))
    return k * k * (3 - 2 * k)


def hop(t, a, b):
    """0 - 1 - 0 between a and b, like a jump"""
    return math.sin((t - a) / (b - a) * math.pi) if a < t < b else 0


class Pen:
    """Shapes as (top, bottom, kind, ...) in pixels; kind 0 circle, 1 rounded box, 2 triangle, 3 text, 4 ellipse"""

    def __init__(self, out, ox, oy, s, night=False, t=0.0):
        self.out, self.ox, self.oy, self.s, self.night, self.t = out, ox, oy, s, night, t

    def at(self, x, y, k=1):
        """The same pen for a smaller picture at (x, y)"""
        return Pen(self.out, self.ox + x * self.s, self.oy + y * self.s, self.s * k, self.night, self.t)

    def tone(self, c):
        if not self.night:
            return c
        n = _MIX.get(c)
        if n is None:
            if len(_MIX) > 200:
                _MIX.clear()
            n = _MIX[c] = mix(c, 0x0A1238, 0.45)
        return n

    def dot(self, x, y, r, c, glow=False):
        s = self.s
        x, y, r = int(self.ox + x * s), int(self.oy + y * s), max(1, int(r * s + 0.4))
        self.out.append((y - r, y + r, 0, x, y, r, c if glow else self.tone(c)))

    def box(self, x, y, w, h, r, c, glow=False):
        s = self.s
        x, y, w, h = int(self.ox + x * s), int(self.oy + y * s), max(1, int(w * s + 0.5)), max(1, int(h * s + 0.5))
        self.out.append((y, y + h, 1, x, y, w, h, min(int(r * s), w // 2, h // 2), c if glow else self.tone(c)))

    def oval(self, x, y, w, h, c):
        """w, h: half of the size"""
        s = self.s
        x, y, w, h = int(self.ox + x * s), int(self.oy + y * s), max(1, int(w * s + 0.4)), max(1, int(h * s + 0.4))
        self.out.append((y - h, y + h, 4, x, y, w, h, self.tone(c)))

    def tri(self, x0, y0, x1, y1, x2, y2, c, glow=False):
        s, a, b = self.s, self.ox, self.oy
        y0, y1, y2 = int(b + y0 * s), int(b + y1 * s), int(b + y2 * s)
        self.out.append((min(y0, y1, y2), max(y0, y1, y2), 2, int(a + x0 * s), y0, int(a + x1 * s), y1, int(a + x2 * s), y2, c if glow else self.tone(c)))

    def limb(self, x0, y0, x1, y1, r0, c, r1=None):
        """A thick line with round ends"""
        r1 = r0 if r1 is None else r1
        dx, dy = x1 - x0, y1 - y0
        n = math.sqrt(dx * dx + dy * dy) or 1
        ax, ay = -dy / n, dx / n
        self.dot(x0, y0, r0, c)
        if r1 * self.s > 0.9:
            self.dot(x1, y1, r1, c)
        self.tri(x0 + ax * r0, y0 + ay * r0, x0 - ax * r0, y0 - ay * r0, x1 + ax * r1, y1 + ay * r1, c)
        self.tri(x0 - ax * r0, y0 - ay * r0, x1 + ax * r1, y1 + ay * r1, x1 - ax * r1, y1 - ay * r1, c)

    def line(self, x0, y0, x1, y1, w, c):
        """A line without round ends: ropes, poles"""
        dx, dy = x1 - x0, y1 - y0
        n = (math.sqrt(dx * dx + dy * dy) or 1) / w * 2
        ax, ay = -dy / n, dx / n
        self.tri(x0 + ax, y0 + ay, x0 - ax, y0 - ay, x1 + ax, y1 + ay, c)
        self.tri(x0 - ax, y0 - ay, x1 + ax, y1 + ay, x1 - ax, y1 - ay, c)

    def text(self, x, y, s, c, big=False):
        """Centred at (x, y)"""
        y = int(self.oy + y * self.s)
        self.out.append((y - 30, y + 30, 3, int(self.ox + x * self.s), y, s, big, c))


# -- Landscape ---------------------------------------------------------------------------
def sea(p, left, top, now, clouds=True):
    """left: half of the width, top: upper edge (<= 0)"""
    night, t = p.night, p.t
    p.box(-left - 1, top, 2 * left + 2, HORIZON - top + 1, 0, 0x101A48 if night else SKY, True)
    if night:
        for i in range(16):
            x, y = (i * 73 % 100) / 50 * left - left, 6 + i * 37 % 84
            p.dot(x, y, 0.7 if (i + int(t * 2)) % 9 else 1.3, 0xF4F0D8, True)
        p.dot(left * 0.62, 28, 11, 0xF4EEC8, True)
        p.dot(left * 0.62 - 5, 25, 10, 0x101A48, True)
    else:
        p.box(-left - 1, 78, 2 * left + 2, HORIZON - 77, 0, mix(SKY, WHITE, 0.3))
        p.dot(left * 0.68, 26, 12, 0xFFE27A)
    if clouds:
        for i in range(3):
            w = 2 * left + 90
            x = (i * 0.37 * w + now // 400) % w - left - 45
            y, k = 20 + i * 19, 1 - i * 0.2
            for dx, dy, r in ((-16, 2, 8), (-4, -3, 11), (10, 0, 9)):
                p.dot(x + dx * k, y + dy * k, r * k, WHITE)
            p.box(x - 24 * k, y + 1, 44 * k, 9 * k, 4, WHITE)
    p.box(-left - 1, HORIZON, 2 * left + 2, 97, 0, SEA)
    p.box(-left - 1, HORIZON, 2 * left + 2, 14, 0, mix(SEA, 0x0A3A78, 0.3))
    foam = mix(SEA, WHITE, 0.4)
    for i in range(11):                                      # waves that come and go
        k = (now // 260 + i * 5) % 16
        if k < 10:
            y = HORIZON + 9 + i * 8.4
            n = (4 + k if k < 5 else 14 - k) * (0.6 + i * 0.06)
            x = (i * 61 % 97) / 48.5 * left - left
            p.box(x - n, y, 2 * n, 1.6, 0.8, foam)


def island(p, tide=0, holiday=""):
    """tide 0 high ... 1 low: more sand, and two stones"""
    k = 1 + 0.03 * math.sin(p.t * 1.6) + tide * 0.1
    p.oval(0, 164, 98 * k, 25 * k, mix(SEA, WHITE, 0.62))
    p.oval(0, 163, 93 + tide * 9, 22 + tide * 2, mix(SAND, 0x9A7040, 0.35))
    p.oval(0, 160, 90 + tide * 8, 20, SAND)
    p.oval(-14, 154, 58, 10, mix(SAND, WHITE, 0.3))
    if tide > 0.4:
        a = (tide - 0.4) / 0.6
        p.oval(-82, 181 - 5 * a, 9 * a, 5 * a, GREY)
        p.oval(-70, 184 - 4 * a, 6 * a, 3.5 * a, mix(GREY, INK, 0.2))
    palm(p, holiday)


def palm(p, holiday=""):
    sway = 1.5 * math.sin(p.t * 0.9)
    pts = ((22, 152, 5), (24, 128, 4.2), (30, 104, 3.6), (39 + sway * 0.4, 82, 3), (48 + sway, 64, 2.6))
    for i in range(4):
        a, b = pts[i], pts[i + 1]
        p.limb(a[0], a[1], b[0], b[1], a[2], WOOD, b[2])
        p.line(a[0] - a[2], a[1] - 9, a[0] + a[2] + 2, a[1] - 11, 1.4, mix(WOOD, INK, 0.35))
    x, y = pts[4][:2]
    for i, (dx, dy, ex, ey) in enumerate(((-18, -15, -42, 2), (-20, -3, -36, 22), (-6, -20, -20, -30), (14, -18, 36, -10), (20, -6, 42, 14), (8, 8, 22, 30))):
        c = LEAF if i % 2 else mix(LEAF, 0x0A4A20, 0.25)
        m = sway * (1 + i % 3 * 0.4)
        p.limb(x, y, x + dx + m, y + dy, 2.6, c, 4.4)
        p.limb(x + dx + m, y + dy, x + ex + 2 * m, y + ey, 4.4, c, 0.7)
    for dx, dy in ((-5, 4), (3, 6)):
        p.dot(x + dx, y + dy, 4, 0x6A4426)
    if holiday == "newyear":
        p.line(-86, 78, -80, 156, 2.4, WOOD)
        if p.s > 1.4:
            p.box(-86, 79, 140, 19, 2, WHITE)
            p.text(-16, 88.5, "Happy New Year", RED)
        else:                                                # the letters do not become smaller: flags
            for i in range(9):
                x0, y0 = -86 + i * 14, 80 + 10 * math.sin(i * 0.39)
                p.tri(x0, y0, x0 + 11, y0 + 1, x0 + 6, y0 + 12, (RED, YELLOW, 0x3FA66B, WHITE)[i % 4])
    elif holiday == "halloween":
        p.oval(48, 156, 12, 9, 0xF08020)
        p.box(46, 144, 4, 5, 1, LEAF)
        lit = YELLOW if int(p.t * 5) % 7 else 0xFFF0A0
        for dx in (-5, 5):
            p.tri(48 + dx - 3, 155, 48 + dx + 3, 155, 48 + dx, 150, lit, True)
        p.box(42, 159, 12, 3, 1, lit, True)
    elif holiday == "christmas":
        for i in range(3):
            p.tri(54 - 15 + i * 4, 154 - i * 11, 54 + 15 - i * 4, 154 - i * 11, 54, 134 - i * 11, 0x1E7A3A)
        for i, (dx, dy) in enumerate(((-7, -3), (6, -5), (-3, -14), (4, -17), (0, -26))):
            p.dot(54 + dx, 154 + dy, 1.8, (RED, YELLOW, 0x5AB4FF)[(i + int(p.t * 2)) % 3], True)
        p.dot(54, 111, 3, YELLOW, True)
    elif holiday == "clover":
        for dx, dy in ((-4, 0), (4, 0), (0, -6)):
            p.dot(-6 + dx, 118 + dy, 4.5, 0x27A84A)
        p.line(-6, 120, -4, 132, 1.6, 0x27A84A)
        p.line(-6, 132, 22, 130, 1.5, WOOD)


def raft(p, x, y, stage, flag=True):
    """stage 0 nothing ... 4 ready with sail"""
    if stage < 1:
        return
    n = (0, 2, 4, 6, 6)[stage]
    for i in range(n):
        p.limb(x - 24 + i * 2, y - i * 2.4 + 6, x + 20 + i * 2, y - i * 2.4 + 6, 2.6, WOOD if i % 2 else mix(WOOD, INK, 0.2))
    if stage > 2:
        for dx in (-14, 14):
            p.line(x + dx, y + 8, x + dx + 10, y - 8, 2.2, 0xD8C090)
    if stage > 3:
        p.line(x + 4, y, x + 4, y - 52, 3, WOOD)
        f = 3 * math.sin(p.t * 1.7) if flag else 0
        p.tri(x + 6, y - 50, x + 6, y - 14, x + 32 + f, y - 18, 0xF4ECD8)
        p.tri(x + 2, y - 46, x + 2, y - 14, x - 14 - f * 0.5, y - 16, 0xE4D8BC)
        p.dot(x + 14, y - 27, 3, RED)


# -- The man --------------------------------------------------------------------------------
def head(p, x, y, f=1, face="", wet=False):
    """face: "" calm, smile, oh, sad, sleep, heart"""
    p.dot(x - f * 1.5, y - 1.5, 8.2, HAIR)
    if not wet:
        p.tri(x - f * 4, y - 7, x + f * 3, y - 8, x - f * 6, y - 14, HAIR)
        p.tri(x - f * 1, y - 7, x + f * 6, y - 5, x + f * 2, y - 13, HAIR)
    p.dot(x + f * 1.6, y + 0.4, 6.4, SKIN)
    p.dot(x + f * 1.2, y + 6, 5.4, HAIR)
    p.dot(x + f * 7.4, y + 1.4, 2.2, mix(SKIN, RED, 0.25))
    if face == "sleep":
        p.box(x + f * 2.2 - 1.8, y - 1, 3.6, 1.2, 0, INK)
    else:
        for dx in (1, 5.4):
            p.dot(x + f * dx, y - 1.4, 1.9, WHITE)
            p.dot(x + f * (dx + 0.6), y - 1.2, 1.0, INK)
    if face == "oh":
        p.dot(x + f * 3.4, y + 5.6, 2.2, 0x7A2630)
    elif face == "smile":
        p.box(x + f * 3 - 2.8, y + 4.4, 5.6, 2, 1, WHITE)
    elif face == "sad":
        p.box(x + f * 3 - 2, y + 6, 4, 1.2, 0, 0x7A2630)


def man(p, x, y=GROUND, f=1, **how):
    """-> place of the hand in front"""
    h = _man(p.at(x, y, BIG), 0, 0, f, **how)
    return x + h[0] * BIG, y + h[1] * BIG


def _man(p, x, y, f, step=None, hands=None, face="", sit=False, dress="shorts", hat="", lean=0):
    """y: feet. step: phase of walking. hands: two places relative to the shoulder, x in the direction of view"""
    hip = y - (5 if sit else 15)
    sh = hip - 14
    lean *= f
    skin = SKIN
    trousers = SHORTS if dress in ("shorts", "towel") else 0x23252E
    if step is not None:
        a = math.sin(step)
        up = abs(math.cos(step)) * 1.5
        hip, sh = hip - up, sh - up
        if hands is None:
            hands = ((-a * 7, 11), (a * 7, 11))
    if hands is None:
        hands = ((-3, 13), (3, 13))
    hx, hy = hands[0]                                         # arm behind
    sleeve = {"suit": 0x23252E, "shirt": 0xF2F2F2}.get(dress, skin)
    p.limb(x + lean, sh + 2, x + lean + f * hx, sh + 2 + hy, 2.1, mix(sleeve, INK, 0.15), 1.9)
    if sit:
        for d in (0, 2):
            p.limb(x, hip, x + f * (13 - d), hip + 2 + d, 2.8, skin if dress == "shorts" else trousers, 2.3)
            p.limb(x + f * (13 - d), hip + 2 + d, x + f * (16 - d), hip + 3 + d, 2, skin)
    else:
        for i, d in enumerate((-1, 1)):
            if step is None:
                fx, fy = x + d * 3.4, y
            else:
                b = math.sin(step + (0 if i else math.pi))
                fx, fy = x + f * b * 7, y - max(0, math.cos(step + (0 if i else math.pi))) * 4
            p.limb(x + d * 1.6, hip, fx, fy - 1, 2.7, skin if dress in ("shorts", "none", "towel") else trousers, 2.2)
            p.oval(fx + f * 1.6, fy, 3.4, 1.7, skin)
    p.limb(x, hip - 1, x + lean, sh + 3, 6.4, skin if dress in ("shorts", "none", "towel") else sleeve, 5.6)
    if dress == "shorts":
        p.box(x - 6.6, hip - 4, 13.2, 7.5, 2.5, SHORTS)
    elif dress == "towel":
        p.box(x - 7.5, hip - 6, 15, 13, 2, WOOD)
        p.box(x - 7.5, hip - 3, 15, 1.6, 0, GREY)
        p.box(x - 7.5, hip + 3, 15, 1.6, 0, GREY)
    elif dress == "suit":
        p.tri(x + lean + f * 1, sh, x + lean + f * 6, sh + 1, x + f * 4, sh + 10, WHITE)
        p.dot(x + lean + f * 4, sh + 1.5, 1.5, RED)
    elif dress == "shirt":
        p.line(x + lean + f * 3, sh, x + f * 4, hip - 2, 2.6, RED)
    head(p, x + lean + f * 1, sh - 8, f, face, hat == "wet")
    if hat == "top":
        p.box(x + lean + f - 9, sh - 16, 18, 2.4, 1, INK)
        p.box(x + lean + f - 5.5, sh - 27, 11, 12, 1, INK)
        p.box(x + lean + f - 5.5, sh - 18, 11, 1.8, 0, RED)
    hx, hy = hands[1]
    p.limb(x + lean, sh + 2, x + lean + f * hx, sh + 2 + hy, 2.3, sleeve, 2)
    p.dot(x + lean + f * hx, sh + 2 + hy, 2.4, skin)
    return x + lean + f * hx, sh + 2 + hy                     # the hand in front


def lying(p, x, y=GROUND, face="sleep", breath=0):
    """On his back, head on the left"""
    p, x, y = p.at(x, y, BIG), 0, 0
    p.limb(x + 8, y - 4, x + 27, y - 2, 3, SKIN, 2.3)
    p.limb(x + 8, y - 4, x + 22, y - 10, 2.8, SKIN, 2.4)
    p.limb(x + 22, y - 10, x + 26, y - 1, 2.4, SKIN, 2.1)
    p.limb(x - 8, y - 5, x + 7, y - 5 - breath, 5, SKIN, 5.6 + breath)
    p.box(x + 3, y - 10.5, 9, 10, 2.5, SHORTS)
    p.limb(x - 6, y - 8, x + 4, y - 10 - breath, 2, SKIN)
    head(p, x - 16, y - 7, 1, face)


# -- The women ----------------------------------------------------------------------------------
def mermaid(p, x, y, f=1, hands=((-4, 9), (5, 9)), face="", tail=0, water=True):
    """y: surface of the water; she looks out of it down to the waist"""
    p, x, y = p.at(x, y, BIG), 0, 0
    red = 0xC83E2A
    if tail:                                                  # the fin behind her
        q = 7 * tail
        p.limb(x - f * 14, y + 2, x - f * 22, y - q, 3.4, 0x2FA98A, 2)
        p.tri(x - f * 22, y - q + 2, x - f * 32, y - q - 8, x - f * 20, y - q - 9, 0x47CDA8)
    p.limb(x - f * 3, y - 24, x - f * 6, y - 5, 6, red, 3.5)
    p.limb(x + f * 0, y - 14, x + f * hands[0][0], y - 14 + hands[0][1], 1.8, mix(SKIN, INK, 0.12), 1.6)
    p.limb(x, y - 14, x, y, 4.4, SKIN, 5)
    p.oval(x + f * 1.5, y - 10, 4.6, 2.4, 0xB06AD0)
    p.box(x - 5.5, y - 3, 11, 4.5, 1.5, 0x2FA98A)
    p.dot(x - f, y - 25.5, 7.6, red)
    p.dot(x + f * 1.4, y - 23.5, 5.8, 0xFFD2B0)
    if face == "closed":
        p.box(x + f * 2.6 - 2, y - 24.5, 4, 1.1, 0, INK)
    else:
        for dx in (1, 4.6):
            p.dot(x + f * dx, y - 24.4, 1.2, INK)
    if face == "sad":
        p.box(x + f * 3 - 1.8, y - 20, 3.6, 1.1, 0, RED)
        k = p.t * 1.6 % 1
        p.dot(x + f * 1.4, y - 22 + k * 14, 1.4, 0x8AD8FF)
    else:
        p.box(x + f * 3 - 1.6, y - 20.6, 3.2, 1.6, 0.8, RED)
    p.limb(x + f * 1, y - 14, x + f * hands[1][0], y - 14 + hands[1][1], 1.9, SKIN, 1.7)
    if water:
        p.box(x - 12, y, 24, 1.8, 0.9, mix(SEA, WHITE, 0.55))


def suzy(p, x, y=GROUND, f=1, hands=((-3, 12), (3, 12)), face="", step=None):
    p, x, y = p.at(x, y, BIG), 0, 0
    blond, dress = 0xF2CB52, 0xD8437A
    a = 0 if step is None else 5 * math.sin(step)
    p.limb(x - 2, y - 13, x - 2 - a, y - 1, 1.9, SKIN)
    p.limb(x + 2, y - 13, x + 2 + a, y - 1, 1.9, SKIN)
    p.box(x - 2 - a - 1.5, y - 1.5, 5, 2.4, 1, RED)
    p.box(x + 2 + a - 1.5, y - 1.5, 5, 2.4, 1, RED)
    p.limb(x, y - 27, x + f * hands[0][0], y - 27 + hands[0][1], 1.8, mix(SKIN, INK, 0.12))
    p.limb(x - f * 2, y - 38, x - f * 5, y - 25, 6.4, blond, 4)
    p.tri(x, y - 32, x - 9, y - 9, x + 9, y - 9, dress)
    p.limb(x, y - 28, x, y - 19, 4, dress, 4.4)
    p.dot(x - f, y - 38.5, 7.6, blond)
    p.dot(x + f * 1.4, y - 36.5, 5.8, 0xFFD2B0)
    for dx in (1, 4.6):
        p.dot(x + f * dx, y - 37.4, 1.2, INK)
    if face == "oh":
        p.dot(x + f * 3, y - 33, 1.7, RED)
    else:
        p.box(x + f * 3 - 1.8, y - 33.6, 3.6, 1.6, 0.8, RED)
    p.limb(x, y - 27, x + f * hands[1][0], y - 27 + hands[1][1], 1.9, SKIN)


# -- Animals, ships and things --------------------------------------------------------------------
def fin(p, x, y, f=1):
    p.tri(x - f * 8, y, x + f * 7, y, x - f * 5, y - 15, 0x5F6F80)
    p.box(x - 13, y - 0.5, 26, 2, 1, mix(SEA, WHITE, 0.55))


def shark(p, x, y, f=1, jaw=0.0):
    """Looks out of the water"""
    c = 0x6F8194
    p.limb(x - f * 6, y + 2, x + f * 8, y - 17, 10, c, 8)
    p.tri(x - f * 12, y - 2, x - f * 1, y - 14, x - f * 17, y - 19, mix(c, INK, 0.2))
    p.limb(x + f * 8, y - 18, x + f * 22, y - 21 - jaw * 5, 5.4, c, 3)
    p.limb(x + f * 6, y - 9, x + f * 19, y - 12 + jaw * 5, 4, 0xDCE4EA, 2)
    for i in range(3):
        p.tri(x + f * (11 + i * 4), y - 16 - jaw * 3, x + f * (14 + i * 4), y - 16 - jaw * 3, x + f * (12.5 + i * 4), y - 12 - jaw * 2, WHITE)
    p.dot(x + f * 9, y - 21, 2.2, WHITE)
    p.dot(x + f * 9.6, y - 21, 1.2, INK)
    p.box(x - 20, y + 1, 40, 13, 3, SEA)
    p.box(x - 20, y, 40, 2.4, 1.2, mix(SEA, WHITE, 0.55))


def gull(p, x, y, f=1, sits=False):
    p.limb(x - f * 5, y + 1, x + f * 4, y, 2.4, WHITE, 3.2)
    p.dot(x + f * 6, y - 3, 2.8, WHITE)
    p.tri(x + f * 8, y - 4, x + f * 8, y - 1.5, x + f * 13, y - 2, 0xF0A030)
    p.dot(x + f * 6.8, y - 3.8, 0.8, INK)
    if sits:
        p.limb(x - f * 1, y, x - f * 9, y + 2, 2, GREY, 0.6)
    else:
        w = 9 * math.sin(p.t * 9)
        for d in (-1, 1):
            p.tri(x - 2, y, x + 3, y, x + d * 13, y - 3 - w, GREY if d < 0 else 0xE4E8EC)


def fish(p, x, y, f=1, c=0xF08A3A, k=1.0):
    p.oval(x, y, 5 * k, 2.8 * k, c)
    p.tri(x - f * 4 * k, y, x - f * 9 * k, y - 3.4 * k, x - f * 9 * k, y + 3.4 * k, c)
    p.dot(x + f * 2.6 * k, y - 0.8 * k, 0.9 * k, INK)


def bottle(p, x, y, paper=True):
    p.box(x - 2.5, y - 8, 5, 9, 1.8, 0x5FB890)
    p.box(x - 1.1, y - 12, 2.2, 4.5, 0.5, 0x5FB890)
    if paper:
        p.box(x - 1.2, y - 6, 2.4, 5, 0, WHITE)


def heart(p, x, y, k=1.0, c=RED):
    p.dot(x - 2.2 * k, y, 2.7 * k, c)
    p.dot(x + 2.2 * k, y, 2.7 * k, c)
    p.tri(x - 4.6 * k, y + 1 * k, x + 4.6 * k, y + 1 * k, x, y + 7 * k, c)


def bubble(p, x, y, w, h, fx, fy, k=1.0):
    """Thought: a cloud and small dots down to (fx, fy). w, h: half of the size"""
    for i in (0.2, 0.55):
        p.dot(fx + (x - fx) * i, fy + (y + h - fy) * i, 1.6 + 2.4 * i, WHITE, True)
    if k > 0.6:
        for dx, dy, r in ((-0.75, 0.1, 0.62), (0.75, 0.1, 0.62), (-0.3, -0.5, 0.62), (0.35, -0.5, 0.62), (0, 0.5, 0.6)):
            p.dot(x + dx * w, y + dy * h, r * h, WHITE, True)
        p.box(x - w, y - h * 0.62, 2 * w, 1.3 * h, h * 0.5, WHITE, True)


def splash(p, x, y, k):
    """k 0 ... 1"""
    for i in range(5):
        a = -2.6 + i * 0.52
        p.dot(x + 20 * k * math.cos(a), y + 26 * k * math.sin(a) + 24 * k * k, 2.4 * (1.2 - k), mix(SEA, WHITE, 0.7))


def freighter(p, x, y=HORIZON + 5, f=1):
    p.tri(x - 42, y - 12, x + 42, y - 12, x - 36, y, 0x7A2A2A)
    p.tri(x + 48, y - 12, x - 36, y, x + 38, y, 0x7A2A2A)
    for i in range(4):
        p.box(x - 24 + i * 13, y - 21, 12, 9, 0, (RED, 0x3A78B8, YELLOW, 0x3C9A5A)[i])
    p.box(x - f * 32 - 6, y - 30, 12, 19, 1, WHITE)
    p.box(x - f * 32 - 4, y - 27, 8, 3, 0, 0x2A3A50)
    for i in range(3):
        k = (p.t * 0.4 + i / 3) % 1
        p.dot(x - f * (32 + 20 * k), y - 34 - 14 * k, 2 + 4 * k, 0xB8BEC6)


def party(p, x, y=HORIZON + 24):
    p.tri(x - 48, y - 12, x + 52, y - 12, x - 38, y, WHITE)
    p.tri(x + 52, y - 12, x - 38, y, x + 36, y, WHITE)
    p.box(x - 40, y - 9, 78, 2.4, 0, 0x3A78B8)
    p.box(x - 34, y - 27, 50, 15, 3, 0xE8EEF4)
    for i in range(4):
        p.box(x - 29 + i * 11, y - 23, 7, 6, 1, 0xFFE27A, True)
    for i in range(7):
        p.dot(x - 38 + i * 12, y - 31 + (i % 2) * 2, 1.7, (RED, YELLOW, 0x5AD88A)[(i + int(p.t * 4)) % 3], True)
    for i in range(4):
        h = abs(math.sin(p.t * 6 + i * 1.3)) * 4
        c = (0xD8437A, 0x3FA66B, 0xE89030, 0x6A5AD0)[i]
        p.limb(x - 24 + i * 13, y - 29 - h, x - 24 + i * 13, y - 34 - h, 2.2, c)
        p.dot(x - 24 + i * 13, y - 39 - h, 2.6, SKIN)
    for i in range(2):
        k = (p.t * 0.6 + i * 0.5) % 1
        note(p, x + 22 + 10 * k, y - 34 - 22 * k)


def note(p, x, y, c=INK):
    p.dot(x, y, 1.9, c)
    p.line(x + 1.4, y, x + 1.4, y - 7, 1, c)
    p.line(x + 1.4, y - 7, x + 4.5, y - 5, 1.4, c)


def pirates(p, x, y, f=1):
    """A ship as small as a shoe"""
    p.tri(x - 14, y - 6, x + 15, y - 6, x - 10, y, 0x7A4A24)
    p.tri(x + 15, y - 6, x - 10, y, x + 10, y, 0x7A4A24)
    p.line(x, y - 6, x, y - 25, 1.4, WOOD)
    p.box(x - 8, y - 22, 16, 11, 1.5, 0x23252E)
    p.dot(x, y - 18, 2.4, WHITE)
    p.box(x - 1.6, y - 16, 3.2, 2.2, 0, WHITE)
    for d in (-3, 3):
        p.line(x - d, y - 14.5, x + d, y - 12.5, 1, WHITE)


def dwarf(p, x, y, f=1, step=0.0):
    p.box(x - 1.5, y - 5, 3, 4, 1, RED)
    p.dot(x, y - 6.6, 1.7, SKIN)
    p.box(x - 2.4, y - 8.6, 4.8, 1.4, 0, INK)
    a = 1.4 * math.sin(step)
    p.box(x - 1 + a, y - 1.4, 1.2, 1.6, 0, INK)
    p.box(x + 0.2 - a, y - 1.4, 1.2, 1.6, 0, INK)
    p.line(x + f, y - 4, x + f * 4.5, y - 8, 0.9, GREY)


def plane(p, x, y, f=1):
    p.limb(x - f * 22, y - 3, x + f * 18, y, 3, 0xE8ECF0, 6)
    p.tri(x - f * 26, y - 14, x - f * 24, y - 1, x - f * 14, y - 2, RED)
    p.limb(x - f * 3, y + 2, x + f * 8, y + 6, 1.8, RED)
    p.box(x + f * 14 - 4, y - 5, 8, 4, 1.5, 0x7CC8F2)
    w = 9 * abs(math.sin(p.t * 21))
    p.box(x + f * 25 - 1, y - w, 2, 2 * w, 1, GREY)


def octopus(p, x, y, k):
    """k 0 under water ... 1 up"""
    c, top = 0x9A4AB8, y - 34 * k
    for i in range(6):
        a = 3 * math.sin(p.t * 3 + i)
        bx = x - 30 + i * 12
        p.limb(bx, y, bx + a, y - 13 * k, 3.4, c, 2.6)
        p.limb(bx + a, y - 13 * k, bx + a * 2 + (-5 if i < 3 else 5), y - 20 * k, 2.6, c, 1.2)
    p.limb(x, top + 6, x, y, 13, c, 11)
    for d in (-5, 5):
        p.dot(x + d, top + 5, 4, WHITE)
        p.dot(x + d + 1, top + 6, 2, INK)
    p.box(x - 40, y, 80, 14, 4, SEA)
    p.box(x - 42, y - 1, 84, 3, 1.5, mix(SEA, WHITE, 0.5))


def flame(p, x, y, k=1.0):
    for i, (dx, h, c) in enumerate(((-3, 11, 0xF0602A), (3, 13, 0xF0602A), (0, 10, YELLOW))):
        j = math.sin(p.t * 11 + i * 2) * 2
        p.tri(x + dx - 4 * k, y, x + dx + 4 * k, y, x + dx + j, y - (h + j) * k, c, True)


def city(p, left, top, beach=True):
    """The mainland"""
    p.box(-left - 1, top, 2 * left + 2, 201 - top, 0, 0x101A48 if p.night else 0x9AD4F4, True)
    for i in range(12):
        x, h = -left + i * left / 6, 40 + i * 37 % 46
        c = (0x8A97A8, 0x7A6E88, 0x9A8878)[i % 3]
        p.box(x, 150 - h, left / 6 - 3, h + 4, 0, c)
        for k in range(6):
            if (i * 3 + k * 5) % 4:
                p.box(x + 4 + k % 2 * 10, 155 - h + k // 2 * 12, 5, 6, 0, 0xFFE9A0, p.night)
    if beach:
        p.box(-left - 1, 146, 2 * left + 2, 55, 0, SAND)
        p.oval(-left, 190, left * 0.95, 34, mix(SEA, WHITE, 0.5))
        p.oval(-left, 192, left * 0.9, 33, SEA)
    else:
        p.box(-left - 1, 150, 2 * left + 2, 51, 0, 0xB8BCC4)
        p.box(-left - 1, 168, 2 * left + 2, 33, 0, 0x5A6068)
