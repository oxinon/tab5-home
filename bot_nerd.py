"""The nerd: a figure of the bot with a propeller cap, thick glasses and nonsense in its head. It adds itself to bot_figures.FIGURES.

While nothing is going on it does one of the ACTS every SLOT ms; a question ends it at once. Everything is calculated from the time, so nothing
has to be remembered except when the last conversation ended: an act never begins in the middle."""
import math

import bot_figures as figures
from bot import ERROR, IDLE, LISTEN, SPEAK, THINK
from bot_figures import INK, MOUTH, TONGUE, WHITE
from bot_theme import mix

FRAME, LENS, GREEN, GUM = 0x17181E, 0xEAF3FA, 0x46E07A, 0xFF8FC0
RED, YELLOW, BLUE = 0xE0483E, 0xF4C542, 0x3C82DC
SLOT, START, LONG = 11000, 6000, 4600                    # ms: one act in each slot, when it begins and how long it takes
ACTS = ("bottle", "shades", "duck", "code", "silly", "gum", "cap", "reboot")
_BUSY = [0]                                              # time of the last picture in a conversation


def act(now, busy=0):
    """-> (name, seconds since it began), ("", 0) = nothing special"""
    n, t = now // SLOT, now % SLOT - START
    if not 0 <= t < LONG or 0 <= now - busy < t:
        return "", 0
    return ACTS[(n * 3 + n // 8) % 8], t / 1000          # another order in every round, never the same twice in a row


def acting(now):
    return bool(act(now, _BUSY[0])[0])


def _ramp(t, a, b):
    """0 before a, 1 after b, soft in between"""
    k = max(0.0, min(1.0, (t - a) / (b - a)))
    return k * k * (3 - 2 * k)


def _nerd(p, h, look):
    skin, hair, cloth, now, mood = look.skin, look.hair, look.clothes, look.now, look.mood
    what, t = "", 0
    if mood == IDLE:
        what, t = act(now, _BUSY[0])
    else:
        _BUSY[0] = now
    both = _ramp(t, 0, 0.5) * (1 - _ramp(t, 4.1, 4.6))   # comes and goes
    dark, shade, shine = mix(skin, 0x8A3A2A, 0.28), mix(hair, 0x140A1E, 0.3), mix(hair, WHITE, 0.32)
    dx = dy = lift = 0
    turn = now / {LISTEN: 1e9, THINK: 120, SPEAK: 90 if look.open > 0.06 else 200}.get(mood, 420)
    if what == "bottle" and t > 2.9:                     # too much caffeine
        dx, dy, turn = 2.5 * math.sin(now / 17) * both, 1.5 * math.sin(now / 13) * both, now / 45
    elif what == "shades":
        dy = 4 * abs(math.sin((t - 1.4) * 4)) if 1.4 < t < 3.8 else 0
    elif what == "silly":
        dx, dy, turn = 9 * math.sin(t * 5) * both, 4 * abs(math.cos(t * 5)) * both, -now / 80
    elif what == "cap":                                  # it takes off without him
        k = _ramp(t, 0.6, 1.6) * (1 - _ramp(t, 3.3, 3.5))
        dy, lift, turn = 26 * k, (42 + 3 * math.sin(now / 130)) * k, now / 45
    elif what == "reboot" and t < 1:
        dx = (0, 11, -8, 5, -12, 7)[now // 70 % 6]
    elif what == "gum" and 2.7 < t < 3:
        dy = -4
    h.cx += int(dx * h.s)
    h.cy += int(dy * h.s)

    # hood, neck, hoodie
    p.oval(0, 48, 60, 20, mix(cloth, 0, 0.35))
    p.box(-15, 14, 30, 44, 7, dark)
    p.box(-78, 52, 156, 37, 19, cloth)
    p.limb(-46, 46, 9, 0, 60, 8, mix(cloth, WHITE, 0.14))
    p.limb(46, 46, 9, 0, 60, 8, mix(cloth, WHITE, 0.14))
    yield
    for side in (-1, 1):                                 # strings, one is always longer
        p.limb(side * 15, 58, 1.8, side * 17, 74 + 5 * side, 1.8, WHITE)
    p.limb(-52, 68, 1.8, -44, 74, 1.8, look.col)         # prompt with a cursor
    p.limb(-52, 80, 1.8, -44, 74, 1.8, look.col)
    if now % 1000 < 550:
        p.box(-39, 78, 11, 4, 1, look.col)
    if what == "duck":
        yield
        _duck(p, t)
    yield

    # hair and head
    h.dot(0, -44, 53, shade)
    for side in (-1, 1):
        h.strands(((side * 36, -42, 17, side * 79, -48, 1), (side * 38, -30, 16, side * 80, -20, 1), (side * 36, -18, 14, side * 70, 4, 1)), hair)
    yield
    if lift > 1:                                         # what the cap hides
        h.dot(0, -48, 51, hair)
        h.strands(((-24, -80, 14, -44, -108, 1), (-4, -84, 14, -8, -118, 1), (18, -82, 14, 34, -110, 1)), hair)
        yield
    for side in (-1, 1):
        h.oval(side * 51, -14, 10, 14, skin)
        h.oval(side * 53, -14, 5, 9, dark)
    h.limb(0, -30, 48, 0, 8, 34, skin)
    h.limb(0, 37, 7, 3, 54, 1, hair)                     # a beard, nearly
    yield
    for x, y in ((-36, 8), (-29, 13), (-39, 16), (36, 8), (29, 13), (39, 16)):
        h.dot(x, y, 1.6, dark)
    if lift <= 1:
        h.strands(((-24, -52, 10, -38, -34, 1), (-6, -54, 10, -9, -38, 1), (20, -54, 10, 28, -37, 1)), hair)
    else:
        h.strands(((-28, -66, 14, -42, -38, 1), (0, -70, 14, -9, -42, 1), (26, -66, 14, 32, -40, 1)), hair)
    yield
    if what != "shades" or not 1.3 < t < 4.1:            # otherwise they are covered
        yield from _glasses(h, look, what, t)
    _face(h, look, what, t, hair, dark)
    yield
    _cap(h, look, lift, turn, dx)
    if lift <= 1:
        h.limb(-52, -52, 1.6, -61, -58, 1, shine)
    yield
    if what == "bottle":
        _bottle(h, t, skin)
    elif what == "shades":
        _shades(h, t)
    elif what == "gum":
        _gum(h, t)
    elif what == "reboot" and t < 1:                     # picture disturbance
        for i in range(5):
            n = (now // 70 * 7 + i * 13) % 23
            h.box(-66 + n * 3, -86 + i * 27 + n % 7, 38 + n * 2, 5, 0, (0x30E0E8, 0xF040C0, look.col)[(n + i) % 3])


def _glasses(h, look, what, t):
    """Thick lenses: the eyes behind them are huge. They also serve as screens."""
    now, mood = look.now, look.mood
    screen = {"code": GREEN, "reboot": 0x5AB4FF}.get(what) if (0.5 if what == "code" else 1) < t < 4.1 else look.col if mood == THINK else None
    high = 1.35 if what == "bottle" and t > 2.9 else 1.15 if mood == LISTEN else 1
    h.limb(-46, -20, 2.5, -55, -22, 2.5, FRAME)
    h.limb(46, -20, 2.5, 55, -22, 2.5, FRAME)
    h.arc(0, -15, 6, 4, 200, 340, FRAME)
    for side in (-1, 1):
        x, y = side * 24, -16
        h.dot(x, y, 23.5, FRAME)
        if screen is not None:
            h.dot(x, y, 19.5, mix(0x080C10, screen, 0.12))
            if what == "reboot":                         # starts again: a wheel that turns, then ready
                a = now // 4 % 360
                if t < 3.4:
                    for i in range(5):
                        b = math.radians(a - i * 38)
                        h.dot(x + 10 * math.cos(b), y + 10 * math.sin(b), 2.8, mix(screen, 0x080C10, i * 0.2))
                else:
                    h.limb(x - 8, y, 2, x - 2, y + 6, 2, GREEN)
                    h.limb(x - 2, y + 6, 2, x + 9, y - 6, 2, GREEN)
            elif what == "code":                         # signs that fall
                for i in range(4):
                    for k in range(3):
                        yy = (now // 45 + i * 13 + k * 13) % 38 - 19
                        if (i * 9 - 13.5) ** 2 + yy * yy < 270:
                            h.box(x + i * 9 - 16, y + yy - 2, 3 if (i + k + now // 200) % 2 else 5, 5, 0, mix(screen, 0, k * 0.28))
            else:                                        # lines of a program
                for i in range(5):
                    yy = i * 8 - (now // 40) % 8 - 14
                    n = (now // 320 + i) * 7 % 11
                    h.box(x - 11 + n % 3 * 3, y + yy, 6 + n, 3, 1, mix(0x080C10, screen, 0.45 + 0.5 * (i % 2)))
            h.limb(x - 11, y - 12, 1.3, x - 6, y - 15, 1.3, mix(screen, WHITE, 0.6))
            yield
            continue
        if look.blink and not what or what == "gum" and 2.7 < t < 3.1:
            h.dot(x, y, 19.5, mix(look.skin, WHITE, 0.12))
            h.arc(x, y - 4, 12, 3.5, 25, 155, INK)
            continue
        h.dot(x, y, 19.5, LENS)
        gx, gy = look.x * 1.3, look.y
        if what == "silly" and 0.3 < t < 4.2:            # each eye on its own way
            gx, gy = 9 * math.cos(t * 6 * side), 9 * math.sin(t * 6 * side)
        elif what == "duck" and 0.7 < t < 3.9:
            gx, gy = 9, 5
        elif what == "cap" and 0.5 < t < 3.4:
            gx, gy = 0, -10
        elif what == "gum" and t < 2.7:
            gx, gy = -side * 8, 6
        elif what == "bottle" and t < 2.9:
            gx, gy = (6, 7) if t < 2.4 else (0, 0)
        r = 9.5 * (0.6 if high > 1.3 else high)
        h.dot(x + gx, y + gy, r, mix(look.iris, 0, 0.3))
        h.dot(x + gx, y + gy, r * 0.8, look.iris)
        h.dot(x + gx, y + gy, r * 0.48, 0x14101A)
        h.dot(x + gx + r * 0.35, y + gy - r * 0.4, max(1.2, r * 0.27), WHITE)
        if look.happy and not what:                      # content: the lower lids push up
            h.arc(x, y + 21, 14, 7, 215, 325, look.skin)
        if mood == ERROR and side > 0:                   # a crack
            h.limb(x - 2, y - 17, 0.9, x + 4, y - 6, 0.9, FRAME)
            h.limb(x + 4, y - 6, 0.9, x - 3, y + 2, 0.9, FRAME)
            h.limb(x + 4, y - 6, 0.9, x + 14, y - 2, 0.9, FRAME)
        yield


def _face(h, look, what, t, hair, dark):
    """Brows, nose, mouth"""
    mood = look.mood
    up = [0, 0]
    if mood == SPEAK:
        up = [-4 * look.open, -7 * look.open]
    elif mood == THINK:
        up = [0, -5]
    elif mood == LISTEN:
        up = [-4, -4]
    elif what == "shades" and 1.8 < t < 3.8:
        up = [0, -5 * abs(math.sin(t * 6))]
    elif what in ("cap", "duck", "bottle"):
        up = [-4, -4]
    for i, side in enumerate((-1, 1)):
        inner = -4 if mood == ERROR else 3 if what == "code" else 0
        h.limb(side * 13, -42 + up[i] + inner, 3.2, side * 34, -43 + up[i] - inner, 2.2, mix(hair, INK, 0.45))
    h.oval(0, 3, 6, 5, dark)
    h.oval(-1, 1, 4.5, 4, mix(look.skin, WHITE, 0.2))
    y = 18
    if mood in (LISTEN, THINK, ERROR) or mood == SPEAK and look.open > 0.06:
        figures._mouth(h, look, y + 3, 14)
        if mood == SPEAK and look.open > 0.3:
            h.box(1, y - 5 - 3 * look.open, 1.6, 4, 0, MOUTH)       # the gap
    elif what == "silly" and 0.3 < t < 4.2:
        h.oval(0, y + 3, 15, 8, MOUTH)
        w = 3 * math.sin(t * 14)
        h.limb(0, y + 5, 7, w, y + 19, 7.5, TONGUE)
        h.limb(0, y + 6, 0.8, w, y + 17, 0.8, mix(TONGUE, MOUTH, 0.4))
    elif what == "bottle" and t < 2.9 or what == "gum" and t < 2.7:
        h.oval(0, y + 2, 5, 4, MOUTH)
    elif what == "bottle" and t < 4.2:                    # wide awake
        h.box(-17, y - 5, 34, 14, 6, MOUTH)
        h.box(-15, y - 3, 30, 10, 4, WHITE)
        for x in (-9, -3, 3, 9):
            h.box(x - 0.6, y - 3, 1.4, 10, 0, mix(WHITE, INK, 0.3))
        h.box(-15, y + 1.4, 30, 1.4, 0, mix(WHITE, INK, 0.3))
    elif what == "cap" and 0.5 < t < 3.5 or what == "reboot":
        h.oval(0, y + 4, 6, 7 if what == "cap" else 2, MOUTH)
    elif what == "shades" and t > 1.3:                    # cool
        h.limb(-8, y + 5, 1.7, 5, y + 5, 1.7, MOUTH)
        h.limb(5, y + 5, 1.7, 14, y - 1, 1.5, MOUTH)
    else:                                                 # grin with a gap between the teeth
        h.arc(0, y - 9, 3, 15, 25, 155, MOUTH)
        h.box(-8, y - 3, 7, 7, 1.5, WHITE)
        h.box(1.5, y - 3, 7, 7, 1.5, WHITE)


def _cap(h, look, lift, turn, dx):
    y = -54 - lift
    for a0, a1, c in ((180, 230, RED), (230, 310, YELLOW), (310, 360, BLUE)):
        h.arc(0, y, 1, 47, a0, a1, c)
    h.arc(0, y, 40, 3, 200, 235, mix(RED, WHITE, 0.45))
    h.oval(0, y, 53, 5.5, mix(BLUE, 0, 0.35))
    h.box(-3, y - 54, 6, 10, 2, FRAME)
    droop = 6 if look.mood == ERROR else 0
    w = 30 * math.cos(turn)
    for side, c in ((-1, RED), (1, BLUE)):
        n = side * w
        if abs(n) > 4:
            h.limb(0, y - 54, 2, n, y - 55 + droop, 4.5, mix(c, WHITE, 0.15 if n * side > 0 else 0))
    h.dot(0, y - 54, 4, YELLOW)


def _bottle(h, t, skin):
    """Cold tea with much caffeine"""
    k = _ramp(t, 0, 0.8) * (1 - _ramp(t, 2.4, 2.9))
    if k < 0.02:
        return
    a = math.radians(30 - 48 * k + (3 * math.sin(t * 16) if k > 0.98 else 0))
    x, y, c, s = 9 + 165 * (1 - k), 20 + 30 * (1 - k), math.cos(a), math.sin(a)

    def at(n):
        return x + n * c, y + n * s
    glass = 0x9A5A22
    h.limb(*at(3), 4, *at(26), 5, glass)
    h.limb(*at(26), 5, *at(36), 11, glass)
    h.limb(*at(37), 11, *at(66), 11, glass)
    h.limb(*at(43), 11.3, *at(58), 11.3, YELLOW)
    h.dot(*at(50), 6, BLUE)
    left = 1 - _ramp(t, 0.9, 2.4)                        # what is still in it
    if left < 0.95:
        h.limb(*at(63), 6, *at(66), 6, mix(glass, WHITE, 0.5 * (1 - left)))
    h.dot(x, y, 3.5, mix(glass, WHITE, 0.3))
    hx, hy = at(48)
    h.limb(hx + 14 * c, hy + 11, 9, hx + 24, 86, 13, mix(FRAME, WHITE, 0.12))
    for i in range(4):                                   # fingers
        fx, fy = at(39 + i * 6)
        h.limb(fx - 5 * s, fy + 5 * c, 3.7, fx - 11 * s, fy + 11 * c, 3.7, skin)


def _shades(h, t):
    """Sunglasses made of large pixels come down from above"""
    y = -128 + 90 * _ramp(t, 0, 1.3) - 94 * _ramp(t, 4.1, 4.6)
    h.box(-56, y, 112, 7, 0, 0x08090C)
    for x in (-48, 4):
        h.box(x, y, 44, 26, 0, 0x08090C)
        h.box(x + 5, y + 26, 34, 8, 0, 0x08090C)
        h.box(x + 11, y + 34, 22, 7, 0, 0x08090C)
        for i in range(4):
            h.box(x + 8 + i * 6, y + 5 + i * 6, 6, 6, 0, 0xD8E2EC)
    if 1.5 < t < 2.3:                                    # a flash
        r = 15 * math.sin((t - 1.5) / 0.8 * math.pi)
        for ax, ay in ((1, 0), (0, 1)):
            h.limb(44, y + 2, 3, 44 + ax * r, y + 2 + ay * r, 0.5, WHITE)
            h.limb(44, y + 2, 3, 44 - ax * r, y + 2 - ay * r, 0.5, WHITE)


def _duck(p, t):
    """The adviser of all programmers"""
    k = _ramp(t, 0.1, 0.6) * (1 - _ramp(t, 4.1, 4.6))
    if k < 0.05:
        return
    p = figures.Pen(p.d, p.cx + 106 * (1 - k) * p.s, p.cy + 88 * (1 - k) * p.s, p.s * k)       # grows from its place on the ground
    y = 52 + 2 * math.sin(t * 6)
    quack = 1.3 < t < 1.6 or 1.9 < t < 2.2 or 2.9 < t < 3.3
    p.oval(106, y + 20, 30, 18, YELLOW)
    p.tri(126, y + 14, 144, y - 4, 137, y + 24, YELLOW)
    p.oval(110, y + 19, 15, 8, mix(YELLOW, 0xC06A10, 0.35))
    p.dot(94, y - 8, 18, YELLOW)
    p.limb(80, y - 6 - (3 if quack else 0), 4.5, 68, y - 7 - (5 if quack else 0), 2.5, 0xF08030)
    p.limb(80, y - 1 + (3 if quack else 0), 4, 70, y - 1 + (6 if quack else 0), 2, 0xD86A20)
    p.dot(90, y - 13, 4, INK)
    p.dot(89, y - 14.5, 1.4, WHITE)
    if quack:
        for i in range(3):
            a = math.radians(205 + i * 28)
            p.limb(94 + 25 * math.cos(a), y - 8 + 25 * math.sin(a), 1.4, 94 + 33 * math.cos(a), y - 8 + 33 * math.sin(a), 1.4, WHITE)


def _gum(h, t):
    if t < 2.7:
        r = 3 + 31 * _ramp(t, 0.3, 2.6) + math.sin(t * 9)
        h.dot(0, 21 + r * 0.35, r, GUM)
        h.dot(-r * 0.35, 21 - r * 0.05, r * 0.22, mix(GUM, WHITE, 0.7))
    elif t < 3:                                          # bang
        for i in range(10):
            a = i * 0.628
            h.limb(34 * math.cos(a), 28 + 34 * math.sin(a), 2.6, 54 * math.cos(a), 28 + 54 * math.sin(a), 1, GUM)
    elif t < 4.4:                                        # it sticks and runs down
        n = 9 * _ramp(t, 3, 4.4)
        h.limb(-20, 22, 6, -17, 30 + n, 4, GUM)
        h.limb(6, 6, 7, 9, 13 + n, 3.5, GUM)
        h.limb(31, -26, 7, 33, -17 + n, 4, GUM)
        h.limb(14, 27, 6, 22, 33 + n, 3, GUM)


figures.FIGURES["nerd"] = _nerd
