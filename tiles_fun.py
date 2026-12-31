"""Tile Castaway: the story of a man on a small island (island.py, pictures: island_art.py). It adds itself to tiles.TYPES.

The picture is drawn in stripes into one small canvas; a stripe is only drawn and pushed when its shapes have changed. So nothing flashes and the
sky costs nothing. A touch on the picture shows the next piece, a touch on the line below it the next day of the story."""
import display as disp
import hal
import island
import ntp_clock
from island_art import Pen
from M5 import Lcd
from tiles import CELL_H, CELL_W, TYPES, slot

PIXELS = 72000                               # of a stripe: pushing it takes ~8 ms
PICTURE_MS = 100                             # at least; a large tile gets fewer pictures, so the rest of the program has its time
EDGE = 7
LINE = 34
PACE = {"day": 1440, "hour": 60, "fast": 10}  # minutes that a day of the story takes
SHOW = island.Show()
SHIFT = [0]                                  # days skipped by touch
_CANVAS = [None, 0, 0]
COST = [0]                                   # ms for one picture


def _canvas(w, h):
    if _CANVAS[1:] != [w, h]:
        if _CANVAS[0] is not None:
            _CANVAS[0].delete()
        _CANVAS[:] = [Lcd.newCanvas(w, h, 16, True), w, h]
    return _CANVAS[0]


def story_day(lt, pace):
    """Day 1-11 of the story; the first of January 2027 is a day 1"""
    y, m, d = lt[0], lt[1], lt[2]
    if m < 3:
        y, m = y - 1, m + 12
    n = 365 * y + y // 4 - y // 100 + y // 400 + (153 * m - 457) // 5 + d - 740013       # days
    return (n * 1440 + lt[3] * 60 + lt[4]) // PACE.get(pace, 1440) % island.DAYS


def _stripe(d, t, shapes, y0):
    """One stripe of the canvas; y0: its upper edge in the picture"""
    for e in shapes:
        kind, c = e[2], e[-1]
        if kind == 0:
            t.fillCircle(e[3], e[4] - y0, e[5], c)
        elif kind == 1:
            if e[7] > 1:
                t.fillRoundRect(e[3], e[4] - y0, e[5], e[6], e[7], c)
            else:
                t.fillRect(e[3], e[4] - y0, e[5], e[6], c)
        elif kind == 2:
            t.fillTriangle(e[3], e[4] - y0, e[5], e[6] - y0, e[7], e[8] - y0, c)
        elif kind == 4:
            t.fillEllipse(e[3], e[4] - y0, e[5], e[6], c)
        else:
            size = "large" if e[6] else "small"
            f = d._font(size)[1]
            t.setFont(f)
            t.setTextColor(c, c)
            t.drawString(e[5], e[3] - d.text_width(e[5], size) // 2, e[4] - (26 if e[6] else 13) - y0, f)


def draw_castaway(d, bx, opt, cfg, st):
    began = hal.ticks_ms()
    x, y, w, h = bx
    lt = ntp_clock.local_time(cfg)[0]
    synced = ntp_clock.is_synced()
    now = hal.ticks_ms() & 0xFFFFFFF
    day = ((story_day(lt, opt.get("pace")) if synced else 0) + SHIFT[0]) % island.DAYS + 1
    SHOW.set_day(day, now)
    wide = w >= 2 * CELL_W
    line = LINE if wide else 2 * LINE if h >= 2 * CELL_H else 0
    pw, ph = w - 2 * EDGE, h - 2 * EDGE - line
    n = (pw * ph + PIXELS - 1) // PIXELS
    sh = ph // n
    s = min(ph / 200, pw / 300)
    q = island.Q()
    q.night = synced and not 7 <= lt[3] < 20
    q.holiday = island.holiday(lt[1], lt[2]) if synced else ""
    q.left = pw / 2 / s
    p = Pen([], pw // 2, n * sh - 200 * s, s, t=(now % 600000) / 1000)
    p.top = -(n * sh - 200 * s) / s
    yield from island.picture(p, SHOW, now, q)
    yield
    old = st.get("stripes") or [None] * n
    new = []
    t = _canvas(pw, sh)
    for i in range(n):
        a = i * sh
        shapes = [e for e in p.out if e[0] <= a + sh and e[1] >= a]
        new.append(shapes)
        if shapes != old[i]:
            yield
            _stripe(d, t, shapes, a)
            yield
            t.push(x + EDGE, y + EDGE + a)
    st["stripes"], st["box"] = new, (y + h - line - EDGE if line else y + h)
    if line:
        yield
        name = "Day {}".format(day)
        if slot(d, st, "day", name, x + 18, y + h - line - 1, 90, disp.ACCENT):
            yield
        if slot(d, st, "text", island.SCENES[SHOW.name][4], x + (112 if wide else 18), y + h - LINE - 1, w - (130 if wide else 30), disp.FG_DIM):
            yield
    COST[0] = (3 * COST[0] + min(300, max(0, hal.ticks_diff(hal.ticks_ms(), began)))) // 4


def touch_castaway(x, y, cfg, st):
    if "box" not in st:
        return False
    if y >= st["box"]:
        SHIFT[0] = (SHIFT[0] + 1) % island.DAYS
    else:
        SHOW.next(hal.ticks_ms() & 0xFFFFFFF)
    return True


def live_castaway():
    return max(PICTURE_MS, min(300, COST[0] * 8 // 5))


TYPES["castaway"] = {"title": "Castaway", "draw": draw_castaway, "touch": touch_castaway, "live": live_castaway, "size": (2, 2), "opts": {"pace": "day"},
                     "choices": {"pace": tuple(PACE)}, "labels": {"pace": "A day of the story lasts: a day, an hour or ten minutes (fast)"}}
