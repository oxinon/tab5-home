"""The story of the tile Castaway: a man on a very small island. A homage to a story-telling screen saver of 1992; pictures and program are our own.

Eleven days: everyday life in any order, an incident now and then, and one scene each day that carries the story on. Then it begins again.
A scene is a function (p, t, q): pen, seconds since it began, circumstances (Q). SCENES says how long it takes and where the man stands before and after."""
import math
import random

import island_art as art
from island_art import (GREY, GROUND, HAIR, INK, LEAF, RED, SAND, SEA, SHORTS, SKIN, WHITE, WOOD, YELLOW, bottle, bubble, dwarf, fin, fish, flame, gull, head, heart,
                        hop, lying, man, mermaid, mix, note, party, ramp, splash, suzy)

DAYS = 11
SPOT = -20                                                   # here he stands when nothing happens


class Q:
    """raft: stage 0-4, night, tide, holiday, left: half of the width of the picture, n: number that changes with every scene,
    back: only what is behind the island"""
    raft, night, tide, holiday, left, n, back = 0, False, 0, "", 160, 0, False


# -- Everyday life ---------------------------------------------------------------------------
def look(p, t, q):
    f = 1 if int(t / 2.2 + q.n) % 2 else -1
    if t > 4.5:                                              # nobody there?
        man(p, SPOT, f=f, hands=((-4, 11), (9, -6)))
    else:
        man(p, SPOT, f=f, face="sleep" if t % 2.6 < 0.15 else "")


def run(p, t, q):
    """Around the island: in front, and behind the palm"""
    a = t * 1.15
    x, y = SPOT + 20 - 68 * math.cos(a) - 0, GROUND + 9 * math.sin(a)
    man(p, x, y, 1 if math.sin(a) > 0 else -1, step=t * 11, hands=((5 * math.sin(t * 11), 6), (7 - 5 * math.sin(t * 11), 6)), face="oh")
    for i in range(2):
        p.dot(x - 6, y - 44 - (t * 14 + i * 7) % 14, 1, 0x9ADCFF)


def _rod(p, h, f, bx, by):
    x, y = h[0] + f * 27, h[1] - 25
    p.line(h[0] - f * 5, h[1] + 4, x, y, 1.6, WOOD)
    p.line(x, y, bx, by, 0.8, WHITE)


def fishing(p, t, q):
    kind = q.n % 4                                           # fish, boot, fish that spits, a very small one
    x, wx, wy = 66, 112, 172 + 1.5 * math.sin(p.t * 3)
    bite = 7 < t < 8.5
    if t < 8.5:
        h = man(p, x, GROUND + 4, sit=True, hands=((9, 6), (11, 5)), face="oh" if bite else "sleep" if 4 < t < 6 else "")
        _rod(p, h, 1, wx, wy + (3 if bite and int(t * 8) % 2 else 0))
        p.dot(wx, wy, 1.8, RED)
        return
    k = ramp(t, 8.5, 9.3)
    h = man(p, x, GROUND + 2, hands=((8, 2), (12, -6)), face="smile" if kind == 0 else "oh" if kind == 2 and t > 10 else "sad")
    fx, fy = wx + (h[0] + 27 - wx) * k, wy + (h[1] - 8 - wy) * k
    _rod(p, h, 1, fx, fy)
    if kind == 1:
        p.box(fx - 4, fy, 6, 10, 1.5, 0x5A4030)
        p.box(fx - 4, fy + 7, 12, 4, 1.5, 0x5A4030)
    else:
        fish(p, fx, fy + 3, -1, 0x5AB4E0 if kind == 2 else 0xF08A3A, 0.6 if kind == 3 else 1.5)
        if kind == 2 and 10 < t < 11.5:
            for i in range(5):
                a = (t * 2.4 + i / 5) % 1
                p.dot(fx - 7 - (fx - 82) * a, fy + 2 - 12 * math.sin(a * 3.1), 1.8, 0x9ADCFF)
    splash(p, wx, wy, min(1, (t - 8.5) * 1.5)) if t < 9.1 else None


def castle(p, t, q):
    n = min(4, int(t / 1.7))
    x = 4
    h = 0 if t < 10.5 else ramp(t, 10.5, 11.4)               # a wave takes it
    for i, (dx, w, hh) in enumerate(((0, 26, 9), (-9, 8, 18), (9, 8, 18), (0, 9, 26))):
        if i < n:
            hh *= 1 - h * 0.85
            p.box(x + dx - w / 2, GROUND + 8 - hh, w, hh, 0, (SAND, mix(SAND, WOOD, 0.35), mix(SAND, WOOD, 0.35), mix(SAND, WOOD, 0.22))[i])
    if 7.5 < t < 10.5:
        p.line(x, GROUND - 18, x, GROUND - 31, 1.2, WOOD)
        p.tri(x + 1, GROUND - 31, x + 1, GROUND - 24, x + 11, GROUND - 28, RED)
    if h:
        p.oval(x, GROUND + 9, 24 * math.sin(h * 3.14) + 2, 5, mix(SEA, WHITE, 0.6))
    man(p, SPOT - 6, GROUND + 3, sit=t < 8, hands=((9, 8), (12 + 3 * math.sin(t * 6), 7)) if t < 8 else ((-3, 12), (3, 12)), face="smile" if 8 < t < 10.5 else "sad" if t > 10.5 else "")


def coconut(p, t, q):
    """Shakes the palm until it answers"""
    x = 12
    if t < 5:
        man(p, x + 1.2 * math.sin(t * 16), hands=((9, 0), (10, 4)), face="oh")
    y = 70 + 34 * min(1, max(0, (t - 5) / 0.55)) ** 2
    if t < 5.55:
        p.dot(43 - 30 * max(0, t - 5) / 0.55, y, 4.2, 0x6A4426)
        if t >= 5:
            man(p, x, face="oh", hands=((-4, 11), (8, -8)))
    elif t < 9:                                              # stars
        lean = 2 * math.sin(t * 5)
        man(p, x, face="sleep", hands=((-6, 12), (6, 12)), lean=lean)
        for i in range(4):
            a = t * 5 + i * 1.57
            p.dot(x + 13 * math.cos(a), GROUND - 59 + 4 * math.sin(a), 1.8, YELLOW, True)
        p.dot(x + 14 + 8 * min(1, t - 5.55), GROUND + 2 - 9 * hop(t, 5.55, 6.4), 4.2, 0x6A4426)
    else:
        h = man(p, x, sit=True, hands=((8, 3), (9, -3 + 2 * math.sin(t * 5))), face="smile")
        p.dot(h[0] + 1, h[1] - 2, 4.4, 0x6A4426)
        p.oval(h[0] + 1, h[1] - 5, 3.4, 1.4, WHITE)


def fire(p, t, q):
    x = -46
    p.line(x - 9, GROUND + 6, x + 9, GROUND + 2, 3, WOOD)
    p.line(x - 9, GROUND + 2, x + 9, GROUND + 6, 3, mix(WOOD, INK, 0.25))
    if t < 7:
        w = 3 * math.sin(t * 17)
        h = man(p, x + 22, GROUND + 3, -1, sit=True, hands=((11, 7 + w * 0.4), (13, 7 - w)), face="oh" if t > 4 else "")
        p.line(h[0] + 4, h[1] - 8, h[0] - 6, h[1] + 9, 1.4, WOOD)
        for i in range(int(t / 1.8)):
            k = (t * 0.6 + i * 0.3) % 1
            p.dot(x + 3 * math.sin(i + t * 2), GROUND - 2 - 22 * k, 1 + 3 * k, GREY)
        return
    flame(p, x, GROUND + 3, 1 + 0.6 * ramp(t, 7, 8.5))
    if t < 9:                                                # that went better than expected
        man(p, x + 24, GROUND + 3 - 7 * abs(math.sin(t * 7)), -1, hands=((-12, -13), (12, -13)), face="smile")
    else:
        h = man(p, x + 24, GROUND + 3, -1, sit=True, hands=((7, 8), (13, 3)))
        p.line(h[0], h[1], h[0] - 13, h[1] + 1, 1, WOOD)
        fish(p, h[0] - 13, h[1] + 1, -1, 0xE08040)


def reading(p, t, q):
    h = man(p, 8, GROUND + 2, -1, sit=True, hands=((9, 4), (10, 5)), face="smile" if t % 6 > 4.6 else "")
    p.box(h[0] - 7, h[1] - 7, 8, 11, 0.5, 0xA83A3A)
    p.box(h[0] + 0.5, h[1] - 7, 8, 11, 0.5, 0xC04A44)
    turn = t % 3
    if turn < 0.5:
        p.tri(h[0] + 1, h[1] - 7, h[0] + 1, h[1] + 3, h[0] + 8 - 28 * turn, h[1] - 10, WHITE)
    if t > 9:                                                # the gull reads as well, and takes the book with it
        k = ramp(t, 9, 10.5)
        gull(p, h[0] + 60 * (1 - k), h[1] - 14 - 50 * (1 - k), -1)


def sos(p, t, q):
    _write(p, t, None)


def _write(p, t, picture):
    """A message in a bottle; picture(pen) is what he thinks of"""
    x = 30
    if t < 7:
        h = man(p, x, GROUND + 4, sit=True, hands=((8, 7), (10 + 1.5 * math.sin(t * 9), 7)))
        p.box(h[0] - 5, h[1] + 1, 10, 7, 0.5, WHITE)
        for i in range(min(3, int(t / 1.6))):
            p.box(h[0] - 3.5, h[1] + 2.5 + i * 1.7, 7, 0.8, 0, INK)
        p.line(h[0], h[1], h[0] + 3, h[1] - 7, 1, YELLOW)
        bottle(p, x + 26, GROUND + 6, False)
        if t > 1:
            bubble(p, x - 34, 78, 32, 21, x - 3, 118, ramp(t, 1, 1.6))
            if t > 1.6:
                if picture:
                    picture(p.at(x - 34, 78))
                else:
                    p.text(x - 34, 78, "S O S", RED)
    elif t < 9:
        k = ramp(t, 8, 8.6)
        h = man(p, x + 28, GROUND + 3, hands=((-5, 9), (-6 + 17 * k, -9)), face="oh")
        if t < 8.3:
            bottle(p, h[0], h[1] - 1)
    else:
        man(p, x + 28, GROUND + 3, hands=((-4, 11), (13 + 2 * math.sin(t * 8), -13)), face="smile")
    if t >= 8.3:
        k = min(1, (t - 8.3) / 0.9)
        bx, by = 66 + 48 * k, 120 + 50 * k * k - 26 * k * (1 - k) * 4
        if k == 1:
            bx, by = 114 + (t - 9.2) * 9, 170 - (t - 9.2) * 4 + 1.5 * math.sin(t * 4)
            if t < 9.9:
                splash(p, 114, 172, (t - 9.2) / 0.7)
        bottle(p, bx, by)


def building(p, t, q):
    x = -52
    if t < 4:                                                # brings a trunk
        k = t / 4
        man(p, 10 - 44 * k, GROUND + 2, -1, step=t * 7, hands=((-6, -4), (6, -4)))
        p.limb(10 - 44 * k - 22, GROUND - 48, 10 - 44 * k + 22, GROUND - 48, 2.8, WOOD)
        return
    p.limb(x - 30, GROUND + 9, x + 10, GROUND + 9, 2.7, WOOD)
    b = abs(math.sin(t * 4))
    ouch = 9.5 < t < 11.3
    if ouch:
        h = man(p, x + 20, GROUND + 2 - 5 * abs(math.sin(t * 9)), -1, hands=((6, -6), (8, -5)), face="oh")
        p.dot(h[0], h[1], 3.4, RED)
        p.text(x + 20, GROUND - 72, "!!!", RED)
    else:
        h = man(p, x + 20, GROUND + 3, -1, sit=True, hands=((9, 9), (11, 7 - 15 * b)))
        p.line(h[0], h[1], h[0] - 3, h[1] - 10, 1.6, WOOD)
        p.box(h[0] - 8, h[1] - 14, 10, 5, 1, GREY)
        if b < 0.25:
            p.dot(x + 5, GROUND + 4, 2.4, YELLOW, True)


def sleeping(p, t, q):
    b = math.sin(t * 1.8)
    lying(p, -30, GROUND + 5, breath=max(0, b))
    for i in range(3):
        k = (t * 0.32 + i / 3) % 1
        p.text(-38 + 16 * k, GROUND - 16 - 44 * k, "z" if k < 0.5 else "Z", WHITE)
    if q.n % 2 and t > 5:                                    # a guest
        k = ramp(t, 5, 6.5) * (1 - ramp(t, 10.5, 12))
        gull(p, -24 + 90 * (1 - k), GROUND - 10 - 70 * (1 - k), -1, sits=k > 0.97)


def bath(p, t, q):
    """The gull likes his trousers"""
    x, theft = 94, t > 5.5
    p.box(x + 10, 166, 40, 2, 1, mix(SEA, WHITE, 0.5))
    man(p, x + 30, 190 - 6 * ramp(t, 7, 7.6), -1, dress="none", hands=((-5, 2 + 4 * math.sin(t * 7)), (6, -6 + 4 * math.sin(t * 7 + 2))) if not theft else ((7, -9), (9, -10)), face="oh" if theft else "smile", hat="wet")
    p.box(x + 8, 169, 44, 34, 6, SEA)
    p.box(x + 8, 168, 44, 2, 1, mix(SEA, WHITE, 0.55))
    if not theft:
        for i in range(6):
            p.dot(x + 22 + i * 4 + 2 * math.sin(t * 3 + i), 134 + 5 * math.sin(i * 2.2 + t), 2.6, WHITE)
    k = ramp(t, 4, 5.5)
    if t < 5.5:
        p.box(38, GROUND + 1, 13, 7, 2.5, SHORTS)
        if t > 4:
            gull(p, 44 + 100 * (1 - k), GROUND - 4 - 80 * (1 - k), -1)
    else:
        a = (t - 5.5) * 30
        gull(p, 44 - a, GROUND - 6 - a * 0.62, -1)
        p.box(44 - a - 6, GROUND - 3 - a * 0.62, 13, 7.5, 2.5, SHORTS)


def barrel(p, t, q):
    """What one wears without trousers"""
    man(p, SPOT + 90 * (1 - ramp(t, 0, 5)), step=t * 6 if t < 5 else None, f=-1, dress="towel" if t < 8.5 else "shorts", face="sad" if t < 8.5 else "smile")
    if 6 < t < 8.5:
        k = (t - 6) / 2.5
        gull(p, 120 - 240 * k, 70, -1)
        p.box(SPOT - 6, 74 + 70 * min(1, k * 1.3), 13, 7.5, 2.5, SHORTS)


def dive(p, t, q):
    x = 70
    if t < 1.5:
        man(p, x, GROUND + 2 + 3 * hop(t, 0.6, 1.4), hands=((4, -12), (7, -12)))
    elif t < 2.4:
        k = (t - 1.5) / 0.9
        cx, cy = x + 44 * k, 138 - 34 * math.sin(k * 3.1) + 32 * k
        p.limb(cx - 16, cy - 12 + 16 * k, cx, cy, 3, SKIN, 5)
        p.box(cx - 11, cy - 8, 9, 7, 2, SHORTS)
        head(p, cx + 8, cy + 4 + 6 * k, 1, "", True)
    elif t < 3.2:
        splash(p, 116, 172, (t - 2.4) / 0.8)
    elif t < 9:
        a = 128 + 20 * math.sin((t - 3.2) * 0.9)
        head(p.at(a, 167 + math.sin(t * 4), 1.2), 0, 0, 1 if math.cos((t - 3.2) * 0.9) > 0 else -1, "smile", True)
        w = math.sin(t * 6)
        p.limb(a - 8, 172, a - 14, 170 - 7 * max(0, w), 2, SKIN)
        p.limb(a + 8, 172, a + 14, 170 - 7 * max(0, -w), 2, SKIN)
        p.box(a - 19, 173, 38, 12, 4, SEA)
        p.box(a - 19, 172, 38, 2, 1, mix(SEA, WHITE, 0.55))
        if t > 6:
            fin(p, a + 60 * (1 - ramp(t, 6, 8.6)) + 26, 178, -1)
    else:                                                    # so fast nobody has ever swum
        k = ramp(t, 9, 9.9)
        man(p, 116 - 60 * k, 172 - 12 * k, -1, step=t * 22, hands=((-9, -7), (9, -7)), face="oh", hat="wet")
        fin(p, 128, 178, -1)


def rain_dance(p, t, q):
    """It is hot. He dances until it rains, and then it does not stop"""
    if t < 4:
        man(p, SPOT, hands=((-3, 12), (6, -6 + math.sin(t * 8))), face="sad")
        for i in range(3):
            p.dot(SPOT + 13, GROUND - 48 + (t * 16 + i * 9) % 27, 1.3, 0x9ADCFF)
    elif t < 9:
        a = t * 7
        man(p, SPOT + 10 * math.sin(a / 3), GROUND - 4 * abs(math.sin(a)), 1 if int(t * 2) % 2 else -1, step=a, hands=((-12, -11 + 5 * math.sin(a)), (12, -11 - 5 * math.sin(a))), face="oh")
        p.tri(SPOT + 10 * math.sin(a / 3) - 3, GROUND - 57, SPOT + 10 * math.sin(a / 3) + 1, GROUND - 57, SPOT + 10 * math.sin(a / 3) - 6, GROUND - 74, RED)
    if t > 7:
        k = ramp(t, 7, 9)
        x = SPOT + 120 * (1 - k)
        for dx, dy, r in ((-22, 2, 11), (-6, -4, 15), (12, -2, 13), (26, 3, 9)):
            p.dot(x + dx, 62 + dy, r, 0x6E7A88)
        p.box(x - 32, 62, 66, 13, 6, 0x6E7A88)
    if t >= 9:
        man(p, SPOT, hands=((-12, -13), (12, -13)) if t < 11.5 else ((-3, 12), (3, 12)), face="smile" if t < 11.5 else "sad", hat="wet")
        for i in range(12):
            y = (t * 90 + i * 41) % 92
            p.line(SPOT - 30 + i * 5.4, 75 + y, SPOT - 32 + i * 5.4, 81 + y, 0.9, 0xA8DCFF)


def melting(p, t, q):
    k = ramp(t, 3, 8) * (1 - ramp(t, 11, 12.8))              # in the end he pulls himself together
    p.dot(q.left * 0.68, 26, 15 + 2 * math.sin(t * 5), 0xFFC040, True)
    if k < 0.85:
        man(p.at(SPOT, GROUND + 2, 1 - 0.75 * k), 0, 0, hands=((-4 - 3 * k, 13), (4 + 3 * k, 13)), face="sad" if t < 4 else "oh")
    p.oval(SPOT, GROUND + 2, 5 + 17 * k, 1 + 4.5 * k, SKIN)
    if k >= 0.85:                                            # only the eyes are left
        for d in (-5, 5):
            p.dot(SPOT + d, GROUND, 3, WHITE)
            p.dot(SPOT + d + math.sin(t * 2), GROUND - 0.5, 1.4, INK)
        p.box(SPOT - 5, GROUND + 4, 10, 1.4, 0, HAIR)


# -- Incidents ------------------------------------------------------------------------------------
def shark(p, t, q):
    x = 170 - 90 * ramp(t, 0, 3) + 20 * ramp(t, 4, 6)
    if t < 6:
        fin(p, x + 24, 193, -1)
        man(p, SPOT + 78 * ramp(t, 2, 5), GROUND + 1, 1, step=t * 6 if 2 < t < 5 else None, face="oh" if t > 5 else "")
    else:
        j = abs(math.sin(t * 5))
        art.shark(p, 118, 186 - 9 * hop(t, 6, 10), -1, j)
        man(p, 58 - 60 * ramp(t, 7, 8), GROUND - 6 * abs(math.sin(t * 8)), 1, hands=((-12, -13), (12, -13)), face="oh")


def tiny_pirates(p, t, q):
    """They come ashore, tie him up and find nothing worth taking"""
    x = -30
    art.pirates(p, -150 + 62 * ramp(t, 0, 3.5) - 80 * ramp(t, 14, 17), 187 + math.sin(p.t * 3))
    lying(p, x, GROUND + 5, "sleep" if t < 9.5 else "oh")
    if 3.5 < t < 14.2:
        for i in range(5):
            k = ramp(t, 3.5 + i * 0.4, 6 + i * 0.4) * (1 - ramp(t, 12 + i * 0.2, 13.8))
            dwarf(p, -88 + (32 + i * 13) * k, 170 - 3 * k + i % 2 * 3, 1 if t < 12 else -1, t * 12 + i)
    for i in range(min(5, max(0, int((t - 6.5) * 2)))):
        p.line(x - 6 + i * 7, GROUND - 9, x - 9 + i * 7, GROUND + 6, 1.2, 0xE8DCC0)
    if 9.5 < t < 12:
        p.text(x + 4, GROUND - 44, "Arrr!", WHITE)


def party_boat(p, t, q):
    """They are very friendly. And they do not stop"""
    x = -q.left - 60 + (2 * q.left + 120) * t / 14
    if q.back:
        return party(p, x)
    if t < 10:
        man(p, SPOT, GROUND - 7 * abs(math.sin(t * 7)), 1 if x > SPOT else -1, hands=((-12, -13), (12, -13)), face="oh")
    else:
        man(p, SPOT, f=1, face="sad")


def freighter(p, t, q):
    """The only ship for weeks, and he looks the other way"""
    x = q.left + 60 - (2 * q.left + 120) * t / 14
    if q.back:
        return art.freighter(p, x, f=-1)
    if t < 10.5:
        h = man(p, SPOT + 4, GROUND + 3, 1, sit=True, hands=((9, 8), (12 + 3 * math.sin(t * 6), 7)), face="smile")
        p.box(h[0] - 3, GROUND + 1, 12, 6, 1, mix(SAND, WOOD, 0.35))
    elif t < 11.5:
        man(p, SPOT + 4, f=-1, face="oh")
    else:
        man(p, SPOT + 4, GROUND - 7 * abs(math.sin(t * 7)), -1, hands=((-12, -13), (12, -13)), face="oh")


def rescue_plane(p, t, q):
    x = -q.left - 40 + (2 * q.left + 80) * t / 7
    art.plane(p, x, 44 + 3 * math.sin(t * 2))
    if t < 5.5:
        man(p, SPOT, GROUND - 6 * abs(math.sin(t * 7)), 1 if x > SPOT else -1, hands=((-12, -13), (12, -13)), face="smile")
    else:
        k = ramp(t, 6, 7.4)
        man(p, SPOT, hands=((-3, 12), (3, 12)) if t < 7.5 else ((7, -8), (8, -8)), face="sad")
        if t > 5.6:                                          # they threw something down: rubbish
            p.dot(SPOT, 40 + 58 * k, 4, 0x4A5058)
            if t > 7.4:
                p.box(SPOT - 7, GROUND - 60, 14, 6, 1, YELLOW)


def big_octopus(p, t, q):
    k = ramp(t, 1.5, 4) * (1 - ramp(t, 10, 12))
    if k > 0.02:
        art.octopus(p, 130, 186, k)
    if t < 5:
        man(p, SPOT, face="oh" if t > 2 else "", f=1)
    elif t < 9.5:                                            # it only wants to play
        a = (t * 0.8) % 2
        k2 = a if a < 1 else 2 - a
        p.dot(116 - 120 * k2, 146 - 34 * math.sin(k2 * 3.14), 4, 0x6A4426)
        man(p, SPOT, hands=((7, -2), (9, -2)), face="smile")
    else:
        man(p, SPOT, hands=((-4, 11), (13 + 2 * math.sin(t * 8), -13)), face="smile")


def gull_head(p, t, q):
    k = ramp(t, 1, 3)
    angry = t > 6
    x = SPOT + (2 * math.sin(t * 13) if angry and t < 8.5 else 0)
    man(p, x, face="oh" if angry else "", hands=((-13, -12 + 4 * math.sin(t * 13)), (13, -12 - 4 * math.sin(t * 13))) if angry and t < 8.5 else None)
    if t < 8.5:
        gull(p, SPOT + 80 * (1 - k) - 1, GROUND - 58 - 50 * (1 - k), -1, sits=k > 0.97)
    else:
        a = (t - 8.5) * 40
        gull(p, SPOT - a, GROUND - 58 - a * 0.6, -1)
        p.dot(SPOT + 1, GROUND - 55, 3, WHITE)
        p.dot(SPOT + 6, GROUND - 52, 1.8, WHITE)


# -- The story -----------------------------------------------------------------------------------------
def day1(p, t, q):
    """The mermaid watches him fishing"""
    h = man(p, 66, GROUND + 4, sit=True, hands=((9, 6), (11, 5)), face="oh" if 11 < t < 13 else "")
    _rod(p, h, 1, 112, 174 + 1.5 * math.sin(p.t * 3))
    p.dot(112, 174 + 1.5 * math.sin(p.t * 3), 1.8, RED)
    k = ramp(t, 2, 4) * (1 - ramp(t, 11, 12.2))
    if k > 0.05:
        x = -128 + 5 * math.sin(t * 0.7)
        mermaid(p, x, 184 + 30 * (1 - k), 1, ((-4, 9), (4, -5) if t > 5 else (5, 9)), "closed" if t % 3 < 0.2 else "", k * (1 + 0.4 * math.sin(t * 3)))
        p.box(x - 40, 186, 80, 40, 6, SEA)
        if t > 7:
            heart(p, x + 4, 144 - (t * 9) % 26, 1)
    if 12 < t < 13:
        splash(p, -128, 184, t - 12)
    if t > 13:
        bubble(p, 36, 92, 11, 9, 62, 122)
        p.text(36, 92, "?", INK)


def _small_island(s):
    s.box(-27, 2, 54, 9, 4, SEA)
    s.oval(0, 3, 17, 5, SAND)
    s.line(5, 2, 9, -12, 1.6, WOOD)
    for dx, dy in ((-9, 0), (-6, -6), (7, -5), (9, 1)):
        s.line(9, -12, 9 + dx, -12 + dy, 2.2, LEAF)
    man(s.at(-5, 3, 0.36), 0, 0)


def day2(p, t, q):
    """He puts the whole island into a bottle"""
    _write(p, t, _small_island)


def _handsome(s):
    s.box(-14, 6, 28, 11, 5, SHORTS)
    s.tri(-5, 6, 5, 6, 0, 13, SKIN)
    s.box(-3, 1, 6, 7, 1, SKIN)
    s.box(-7, -12, 14, 16, 4, SKIN)
    s.limb(-6, -13, 5, -14, 3.6, 0x3A2A20)
    s.dot(6, -11, 2.4, 0x3A2A20)
    for dx in (-3.2, 3.2):
        s.box(dx - 2, -8.4, 4, 1, 0, 0x3A2A20)
        s.dot(dx, -5.4, 1.2, 0x3A78B8)
    s.box(-3.6, -0.8, 7.2, 2.2, 1, WHITE)


def day3(p, t, q):
    """Far away in the city somebody finds a bottle"""
    x = 10
    if t < 5:
        k = t / 5
        bottle(p, -q.left * 0.5 + 60 * k, 180 + math.sin(t * 4))
        suzy(p, 110 - 70 * k, 176, -1, step=t * 6)
    elif t < 8:
        suzy(p, x + 16, 176, -1, ((9, 6), (10, 4)), "oh")
        bottle(p, x + 4, 156)
    else:
        suzy(p, x + 16, 176, -1, ((8, 4), (10, 3)))
        p.box(x + 1, 146, 9, 10, 0.5, WHITE)
        p.box(x + 2.5, 148, 6, 1, 0, INK)
        p.box(x + 2.5, 151, 6, 1, 0, INK)
        bubble(p, x + 66, 84, 32, 24, x + 26, 132, ramp(t, 8, 8.6))
        if t > 8.6:
            _handsome(p.at(x + 66, 86))
        if t > 10:
            heart(p, x + 12 + 5 * math.sin(t * 2), 128 - (t * 11) % 34, 1.1)


def day4(p, t, q):
    """He asks the mermaid for a date"""
    x = 116
    if t < 7:
        k = ramp(t, 0, 2)
        mermaid(p, x, 184 + 30 * (1 - k), -1, tail=k)
        p.box(x - 30, 186, 70, 40, 6, SEA)
    else:
        mermaid(p, x + 26 * ramp(t, 14, 16), 184 + 34 * ramp(t, 14.5, 16), -1, ((-4, 9), (7, -4)), tail=1)
        p.box(x - 30, 186, 100, 40, 6, SEA)
    if t < 4:                                                # a present
        h = man(p, 40 + 24 * ramp(t, 1, 3), GROUND + 3, step=t * 7 if 1 < t < 3 else None, hands=((8, 2), (11, 2)), face="smile")
    else:
        h = man(p, 64, GROUND + 3 - (5 * abs(math.sin(t * 7)) if t > 12 else 0), hands=((-3, 11), (9, 4)) if t < 12 else ((-12, -13), (12, -13)), face="oh" if 5 < t < 7 else "smile")
    a = ramp(t, 4, 4.6)
    if t < 6:                                                # she does not want a lifebelt
        rx, ry = h[0] + 4 + (x - 12 - h[0] - 4) * a, h[1] + 4 + 14 * a
    else:
        a = min(1, (t - 6) / 1.4)
        rx, ry = x - 12 + 70 * a, 163 - 60 * a * (1 - a) * 2 + 12 * a
    if rx < q.left + 20:
        p.dot(rx, ry, 7.5, WHITE)
        for d in (-5.5, 5.5):
            p.dot(rx + d, ry, 2.4, RED)
        p.dot(rx, ry, 3.8, mix(SEA, WHITE, 0.3))
    if 7.5 < t < 12:
        bubble(p, 34, 84, 30, 20, 60, 118, ramp(t, 7.5, 8))
        if t > 8:                                            # dinner for two
            s = p.at(34, 86)
            s.box(-9, 3, 18, 2, 0, WOOD)
            s.box(-1, 5, 2, 7, 0, WOOD)
            s.box(-0.8, -5, 1.6, 8, 0, WHITE)
            flame(s, 0, -4, 0.4)
            s.dot(-16, -1, 4, HAIR)
            s.dot(16, -1, 4, 0xC83E2A)
    if t > 11:
        heart(p, x - 6, 146 - (t * 10) % 30, 1.3)


def day5(p, t, q):
    """Dinner by candlelight, with top hat and bare feet"""
    if t < 9:
        p.box(-22, GROUND - 14, 32, 3, 1, WHITE)
        p.box(-8, GROUND - 12, 4, 15, 1, WOOD)
        p.box(-7, GROUND - 23, 2, 9, 0.5, WHITE)
        flame(p, -6, GROUND - 23, 0.5)
        p.dot(-6, GROUND - 27, 1, YELLOW, True)
        bite = 3 * math.sin(t * 4)
        man(p, -46, GROUND + 3, 1, sit=True, dress="suit", hat="top", hands=((8, 6), (11, 2 + bite)), face="smile")
        _on_land(p, 36, GROUND + 3, -1, ((-8, 5), (9, 3 - bite)))
        fish(p, -14, GROUND - 16, 1, 0xE08040, 0.8)
    else:                                                    # they dance
        a = t * 2.2
        x = -10 + 24 * math.sin(a * 0.5)
        man(p, x - 9, GROUND + 2, 1, step=a * 2, dress="suit", hat="top", hands=((8, 4), (15, -3)), face="smile")
        _on_land(p, x + 17, GROUND + 2 - 2 * abs(math.sin(a * 2)), -1, ((8, 1), (9, -3)))
        for i in range(3):
            k = (t * 0.35 + i / 3) % 1
            note(p, x - 34 + i * 34 + 5 * math.sin(t * 2 + i), 112 - 44 * k, WHITE)
        if t > 14:
            heart(p, x + 2, 104 - (t * 10) % 24, 1.6)


def _on_land(p, x, y, f, hands):
    """The mermaid with all of her tail"""
    c = 0x2FA98A
    p, x, y = p.at(x, y, art.BIG), 0, 0
    p.limb(x, y - 16, x - f * 3, y - 6, 5, c, 3.6)
    p.limb(x - f * 3, y - 6, x - f * 13, y - 2, 3.6, c, 2)
    p.tri(x - f * 11, y - 2, x - f * 23, y - 9, x - f * 21, y + 1, 0x47CDA8)
    mermaid(p.at(x, y - 16, 1 / art.BIG), 0, 0, f, hands, water=False)


def _hug(s):
    man(s.at(-5, 15, 0.62), 0, 0, 1, hands=((7, 4), (11, 3)), face="smile")
    suzy(s.at(6, 15, 0.62), 0, 0, -1, ((8, 3), (10, 2)))
    heart(s, 1, -18, 0.9)


def day6(p, t, q):
    """The next bottle: he and Suzy. And the raft is ready"""
    _write(p, t, _hug)


def day7(p, t, q):
    """He invites the mermaid to the city. She does not want to leave the sea"""
    x = 114
    cry = t > 7
    k = ramp(t, 0, 1.5) * (1 - ramp(t, 12, 14))
    mermaid(p, x + 40 * ramp(t, 11, 14), 184 + 34 * (1 - k), -1 if t < 11 else 1, ((-4, 9), (6, -7) if cry else (5, 9)), "sad" if cry else "", tail=k)
    p.box(x - 30, 186, 130, 40, 6, SEA)
    if t < 11:
        man(p, 62, GROUND + 3, hands=((-3, 11), (11, 1)) if t < 7 else ((-3, 12), (3, 12)), face="smile" if t < 7 else "oh")
    else:
        man(p, 62, GROUND + 3, hands=((-3, 12), (3, 12)), face="sad")
    if 1.5 < t < 7:
        bubble(p, 30, 82, 32, 22, 58, 118, ramp(t, 1.5, 2))
        if t > 2:
            s = p.at(30, 84)
            for i in range(6):
                h = 9 + i * 11 % 14
                s.box(-23 + i * 8, 12 - h, 7, h, 0, (0x8A97A8, 0x7A6E88, 0x9A8878)[i % 3])
                s.box(-21 + i * 8, 14 - h, 2, 2, 0, YELLOW)


def day8(p, t, q):
    """Farewell"""
    k = ramp(t, 5, 16)
    x, y, s = -104 - 40 * k, 184 - 62 * k, 1 - 0.62 * k
    r = p.at(x, y, s)
    art.raft(r, 0, 0, 4)
    man(r, -10, -2, 1 if t < 9 else -1, hands=((-3, 11), (13 + 2 * math.sin(t * 7), -13)) if t < 11 else None, face="smile")
    a = 1 - ramp(t, 13, 15.5)
    if a > 0.05:
        mermaid(p, 126, 184 + 34 * (1 - a), -1, ((-4, 9), (11 + 2 * math.sin(t * 7), -11)), "sad" if t > 5 else "", tail=a)
        p.box(96, 186, 80, 40, 6, SEA)
        art.shark(p, 40, 194 + 30 * (1 - a), -1, 0.2)
        p.limb(44, 182 + 30 * (1 - a), 52, 166 + 4 * math.sin(t * 8) + 30 * (1 - a), 3, 0x6F8194, 1.4)     # it waves too
        p.box(8, 195, 66, 30, 6, SEA)


def adrift(p, t, q):
    y = 172 + 3 * math.sin(p.t * 1.4)
    art.raft(p, 0, y, 4)
    if q.n % 3 == 0:                                         # where is the land?
        man(p, -8, y - 3, 1 if t % 6 < 3 else -1, hands=((-3, 11), (9, -7)))
    elif q.n % 3 == 1:
        h = man(p, -8, y - 2, 1, sit=True, hands=((8, 5), (11, 4)), face="sleep" if t > 5 else "")
        _rod(p, h, 1, 62, 184)
    else:
        lying(p, -4, y - 2, breath=max(0, math.sin(t * 1.8)))
    if q.n % 2:
        fin(p, -q.left + 2 * q.left * (t / 11 % 1), 192, 1)
    else:
        gull(p, q.left - 2 * q.left * (t / 11 % 1), 60 + 6 * math.sin(t), -1)


def day9(p, t, q):
    """Land! And somebody is waiting there"""
    k = ramp(t, 0, 5)
    rx = -q.left - 40 + (q.left * 0.62) * k
    art.raft(p, rx, 178 + (2 * math.sin(t * 3) if k < 1 else 0), 4, k < 1)
    if t < 5:
        man(p, rx - 8, 174, 1, hands=((-12, -13), (12, -13)), face="smile")
        suzy(p, 90, 176, -1, ((-3, 12), (9, -8)) if t > 3 else ((-3, 12), (3, 12)), "oh" if t > 3 else "")
    else:
        a = ramp(t, 5, 8)
        x = rx - 8 + (24 - rx) * a
        man(p, x, 176, 1, step=t * 11 if a < 1 else None, hands=((8, -2), (11, -2)), face="smile")
        suzy(p, 90 - 54 * a, 176, -1, ((9, -2), (11, -3)), "oh" if t < 8 or 10 < t < 12 else "", t * 11 if a < 1 else None)
        if 9.5 < t < 13:                                     # not quite what she had imagined
            bubble(p, 84, 84, 30, 24, 46, 128, ramp(t, 9.5, 10))
            if t > 10:
                _handsome(p.at(84, 86))
                p.text(84 + 22, 78, "?", RED)
        if t > 13:
            for i in range(3):
                heart(p, 26 + i * 10 - 6, 124 - (t * 13 + i * 15) % 46, 1.4)


def _office(p, q):
    p.box(-q.left - 1, p.top, 2 * q.left + 2, 201 - p.top, 0, 0xC8CCD4)
    p.box(-q.left - 1, 172, 2 * q.left + 2, 30, 0, 0x7A808C)
    p.box(-90, 44, 56, 46, 2, 0x5A6068)
    p.box(-87, 47, 50, 40, 0, 0x8AA8C4)
    for i in range(5):
        h = 12 + i * 17 % 20
        p.box(-86 + i * 10, 87 - h, 8, h, 0, 0x66727E)
    for i in range(7):
        p.line(-86 + (i * 13 + p.t * 5) % 48, 47 + (p.t * 70 + i * 23) % 34, -87 + (i * 13 + p.t * 5) % 48, 52 + (p.t * 70 + i * 23) % 34, 0.8, 0xC8E0F4)
    p.dot(66, 58, 12, WHITE)
    p.line(66, 58, 66, 50, 1.4, INK)
    p.line(66, 58, 66 + 6 * math.cos(p.t), 58 + 6 * math.sin(p.t), 1.2, RED)


def _desk(p, screen=0x9AD8A8):
    p.box(-6, 146, 92, 5, 1, WOOD)
    p.box(0, 150, 5, 30, 0, mix(WOOD, INK, 0.3))
    p.box(75, 150, 5, 30, 0, mix(WOOD, INK, 0.3))
    p.box(32, 114, 32, 26, 3, 0xD8D4C4)
    p.box(35, 117, 26, 18, 1, screen, True)
    p.box(42, 139, 12, 7, 1, 0xC0BCAC)
    for i in range(6):
        p.box(66 + i % 2, 143 - i * 3, 14, 2.6, 0, WHITE if i % 2 else 0xE4E0D4)


def office(p, t, q):
    """Civilisation"""
    h = man(p, -14, 174, 1, sit=True, dress="shirt", hands=((14, 0 + math.sin(t * 15)), (17, 0 - math.sin(t * 15))), face="sad" if t % 7 > 4 else "")
    _desk(p)
    for i in range(3):
        p.box(37, 119 + i * 4, 6 + (int(t * 4) + i * 7) % 16, 1.6, 0, 0x2A6A40)
    if q.n % 2 and t > 5:
        k = ramp(t, 5, 6) * (1 - ramp(t, 9.5, 10.5))
        p.box(q.left - 40 * k, 104, 40, 70, 8, 0x4A5068)                 # the boss
        p.dot(q.left - 20 * k, 94, 11, SKIN)
        p.dot(q.left - 26 * k, 92, 1.6, INK)
        if k > 0.9:
            p.text(q.left - 62, 78, "!", RED)
    return h


def day10(p, t, q):
    """He dreams of the island"""
    man(p, -14, 174, 1, sit=True, dress="shirt", hands=((12, 2), (14, 1)), face="sleep", lean=5)
    _desk(p, 0x20242C)
    k = ramp(t, 2, 3)
    bubble(p, 10, 66, 50, 30, 0, 116, k)
    if k > 0.7:
        s = p.at(10, 72, 1.45)
        _small_island(s)
        if t > 7:
            mermaid(s.at(21, 6, 0.4), 0, 0, -1)
    if t > 3:
        for i in range(2):
            a = (t * 0.32 + i / 2) % 1
            p.text(-26 - 14 * a, 116 - 30 * a, "Z", 0x4A5068)


def day11(p, t, q):
    """Back where he belongs"""
    x = -q.left - 40 + (2 * q.left + 90) * t / 8
    if t < 8:
        art.plane(p, x, 34)
    if t > 3:
        k = min(1, (t - 3) / 8)
        px, py = -40 + 22 * k + 9 * math.sin(t * 1.3) * (1 - k), 60 + (GROUND - 60) * k
        if k < 1:
            for d in (-13, -4, 5, 13):
                p.line(px + d, py - 78, px, py - 40, 0.7, WHITE)
            p.oval(px, py - 80, 21, 10, RED)
            p.oval(px, py - 80, 9, 10, WHITE)
            p.box(px - 21, py - 78, 42, 3, 1, mix(RED, INK, 0.2))
            man(p, px, py, 1, hands=((-7, -15), (7, -15)), dress="shirt", face="smile")
        else:
            man(p, SPOT, GROUND - 6 * abs(math.sin(t * 6)), 1, hands=((-12, -13), (12, -13)), face="smile")
            mermaid(p, 112, 184 + 30 * (1 - ramp(t, 12, 13.5)), -1, ((-4, 9), (11 + 2 * math.sin(t * 7), -11)), tail=1)
            p.box(82, 186, 70, 40, 6, SEA)
    if t > 13:
        p.text(-60, 42, "THE END", WHITE, True)


# name: function, seconds, where he stands before and after (None: it does not matter), what it says below the picture
SCENES = {
    "look": (look, 8, SPOT, SPOT, "Is there a ship?"),
    "run": (run, 11, -68, -68, "Once around the island, and again"),
    "fishing": (fishing, 13, 66, 66, "Fishing"),
    "castle": (castle, 13, SPOT, SPOT, "A castle of his own"),
    "coconut": (coconut, 14, 12, 12, "Lunch hangs up there"),
    "fire": (fire, 14, -24, -24, "It worked in the film"),
    "reading": (reading, 11, 8, 8, "He knows the book by heart"),
    "sos": (sos, 14, 30, 58, "Mail"),
    "building": (building, 15, 10, -32, "The raft makes progress"),
    "sleeping": (sleeping, 13, -30, -30, "A hard day"),
    "bath": (bath, 11, 70, None, "Bath time"),
    "barrel": (barrel, 11, None, SPOT, "Give them back!"),
    "dive": (dive, 11, 70, 56, "A quick swim"),
    "rain_dance": (rain_dance, 15, SPOT, SPOT, "The rain dance"),
    "melting": (melting, 13, SPOT, SPOT, "Really hot today"),
    "shark": (shark, 11, SPOT, SPOT, "Visitors"),
    "pirates": (tiny_pirates, 17, -30, -30, "Pirates!"),
    "party": (party_boat, 14, SPOT, SPOT, "A party goes by"),
    "freighter": (freighter, 14, SPOT, SPOT, "Behind you!"),
    "plane": (rescue_plane, 11, SPOT, SPOT, "Rescue from above"),
    "octopus": (big_octopus, 13, SPOT, SPOT, "Something big"),
    "gull": (gull_head, 11, SPOT, SPOT, "A good place to sit"),
    "day1": (day1, 16, 66, 66, "Somebody is watching him"),
    "day2": (day2, 14, 30, 58, "An island in a bottle"),
    "day3": (day3, 16, None, None, "Meanwhile in the city: Suzy finds a bottle"),
    "day4": (day4, 17, 40, 64, "He asks the mermaid for a date"),
    "day5": (day5, 20, SPOT, SPOT, "Dinner for two"),
    "day6": (day6, 14, 30, 58, "A picture for Suzy"),
    "day7": (day7, 15, 62, 62, "Come with me to the city!"),
    "day8": (day8, 17, -76, None, "Farewell"),
    "adrift": (adrift, 11, None, None, "Somewhere on the sea"),
    "day9": (day9, 18, None, None, "Land! And Suzy"),
    "office": (office, 12, None, None, "Civilisation"),
    "day10": (day10, 15, None, None, "He dreams of the island"),
    "day11": (day11, 18, None, SPOT, "Home again"),
}
ISLAND = ("look", "run", "fishing", "castle", "coconut", "fire", "reading", "sos", "sleeping", "dive", "rain_dance", "melting", "fishing", "building")
INCIDENTS = ("shark", "pirates", "party", "freighter", "plane", "octopus", "gull", "bath")
NO_ISLAND = ("day3", "day9", "office", "day10", "adrift")
RAFT = (0, 1, 1, 2, 3, 3, 4, 4, 0, 0, 0, 0)                  # by day; day 3 a little larger, day 4 nearly complete
AT_NIGHT = ("day5",)
BEHIND = ("party", "freighter")
TIDE = 600000                                                # ms from one low tide to the next


def holiday(month, mday):
    if (month, mday) >= (12, 29) or (month, mday) == (1, 1):
        return "newyear"
    if month == 12 and mday >= 20:
        return "christmas"
    if month == 10 and mday >= 29:
        return "halloween"
    return "clover" if month == 3 and 15 <= mday <= 17 else ""


class Show:
    """What is on now. All tiles show the same."""

    def __init__(self):
        self.day, self.name, self.t0, self.seen, self.n = 0, "", 0, 0, 0
        self.x = SPOT
        self.queue, self.walk = [], None

    def plan(self):
        """The next piece of the day: something ordinary, then an incident or the scene of the day"""
        self.round = (self.round + 1) % 3 if self.day else 0
        story = "day%d" % self.day
        if self.day == 9:
            return ["adrift", "adrift", story]
        if self.day == 10:
            return ["office", story]
        if self.day == 11 and self.round == 0:
            return [story]
        out = []
        if self.day == 8 and self.round == 0:
            return ["look", story]
        while len(out) < 3:
            s = random.choice(ISLAND)
            if s not in out and s != self.name and (s != "building" or self.day < 7):
                out.append(s)
        if self.round == 0:
            return out[:1] + [story]
        s = random.choice(INCIDENTS)
        return out + (["bath", "barrel"] if s == "bath" else [s])

    def set_day(self, day, now):
        if day != self.day:
            self.day, self.round, self.queue, self.name = day, 2, [], ""
            self.next(now)

    def next(self, now, cut=True):
        """cut: at once (touch, other day); otherwise he walks to the place where it begins"""
        if not self.queue:
            self.queue = self.plan()
        self.name = self.queue.pop(0)
        self.n = (self.n + 1 + random.randrange(3)) % 1000
        self.walk = None
        first = SCENES[self.name][2]
        if not cut and first is not None and self.x is not None and abs(first - self.x) > 4:
            self.walk = (self.x, first, int(abs(first - self.x) * 38))
        self.t0 = now

    def tick(self, now):
        """-> (name of the scene, seconds in it, None or place and direction while he walks to the place where it begins)"""
        gap = now - self.seen
        if gap > 2000 or gap < 0:                            # nobody has looked: nothing is missed
            self.t0 += gap
        self.seen = now
        t = now - self.t0
        if self.walk:
            a, b, ms = self.walk
            if t < ms:
                return self.name, 0, (a + (b - a) * t / ms, 1 if b > a else -1)
            self.t0, self.walk, t = self.t0 + ms, None, t - ms
        s = SCENES[self.name]
        if t >= s[1] * 1000:
            self.x = s[3]
            self.next(now, False)
            return self.tick(now)
        return self.name, t / 1000, None


def picture(p, show, now, q):
    """Generator: the whole picture as shapes in p.out. p.top: upper edge of the stage (<= 0)"""
    name, t, walk = show.tick(now)
    q.n, q.tide = show.n, 0.5 - 0.5 * math.cos(now % TIDE / TIDE * 6.2832)
    q.raft = RAFT[show.day]
    q.night = p.night = name in AT_NIGHT or q.night and name not in ("office", "day10")
    if name not in NO_ISLAND or name == "adrift":
        art.sea(p, q.left, p.top, now)
        yield
    if name not in NO_ISLAND:
        if name in BEHIND and not walk:
            q.back = True
            SCENES[name][0](p, t, q)
            q.back = False
            yield
        if name != "day8":
            art.raft(p, -104, 176, q.raft)
            yield
        art.island(p, q.tide, q.holiday)
        yield
    elif name != "adrift":
        if name in ("office", "day10"):
            _office(p, q)
        else:
            art.city(p, q.left, p.top)
        yield
    if walk:
        man(p, walk[0], f=walk[1], step=now % 100000 / 95)
    else:
        SCENES[name][0](p, t, q)
