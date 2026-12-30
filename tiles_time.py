"""Tiles timer and alarm clock (timers.py), sun and moon (astro.py). They add themselves to tiles.TYPES."""

import astro
import display as disp
import gfx
import ntp_clock
import timers
import weather
from tiles import CELL_H, CELL_W, TYPES, slot
from tiles_home import look, row_hit, rows
from tiles_online import MOON


def draw_timer(d, bx, opt, cfg, st):
    out = []
    for e in timers.timers(cfg):
        s = timers.left("t:" + e["name"])
        run = s is not None
        out.append((e["name"], e["name"], "", disp.FG, disp.UP if run else disp.FG_FAINT, timers.left_text(s) if run else "{} min".format(e["min"])) + look(run))
    yield from rows(d, bx, st, "TIMER", out, "No timer set", 112)


def touch_timer(x, y, cfg, st):
    k = row_hit(x, y, st)
    return k is not None and timers.tap_timer(cfg, k)


def draw_alarm(d, bx, opt, cfg, st):
    out = []
    for a in timers.alarms(cfg):
        k = timers.alarm_key(a)
        s = timers.left(k)
        out.append((k, a["time"], "  " + ", ".join(p for p in (a["name"], timers.days_text(a["days"])) if p), disp.FG if a["on"] or s is not None else disp.FG_DIM,
                    disp.UP if a["on"] else disp.FG_FAINT, timers.left_text(s) if s is not None else ("ON" if a["on"] else "OFF")) + look(a["on"] or s is not None))
    yield from rows(d, bx, st, "ALARM CLOCK", out, "No alarm set", 84)


def touch_alarm(x, y, cfg, st):
    k = row_hit(x, y, st)
    return k is not None and timers.tap_alarm(cfg, k)


# ---------------------------------------------------------------------
# Tile: sun and moon
# ---------------------------------------------------------------------
_DAY = {}                        # result of the current day: key (date, place, time zone) -> values


def _local(cfg):
    g = cfg.get("general") or {}
    return lambda u: ntp_clock.local_time_from_epoch(u - ntp_clock._EPOCH_OFFSET, g)


def _astro(cfg):
    """Generator: calculates in pieces, returns {"sun": (rise, set), "moon": (rise, set), "e": elongation, "full", "new"} or None"""
    k = weather.key(cfg)
    if k is None or not ntp_clock.is_synced():
        return None
    now, local = int(ntp_clock.unix_time()), _local(cfg)
    lt = local(now)
    key = (tuple(lt[:3]), k, (cfg.get("general") or {}).get("utc_offset"), (cfg.get("general") or {}).get("dst_auto"))
    r = _DAY.get("r")
    if _DAY.get("key") != key:
        t0 = astro.day_start(now, local)
        t1 = astro.day_start(t0 + 26 * 3600, local)
        r = {}
        for b in ("sun", "moon"):
            r[b] = astro.rise_set(b, t0, t1, k[0], k[1])
            yield
        r["full"], r["new"] = astro.next_phase(now, 180), astro.next_phase(now, 0)
        _DAY.update(key=key, r=r, hour=None)
        yield
    if _DAY["hour"] != now // 3600:
        _DAY["hour"], r["e"] = now // 3600, astro.elongation(now)
    return r


def moon(d, cx, cy, r, e, south=False):
    """Generator: disc with the lit part, e = elongation in degrees; seen from the southern half of the earth it is mirrored"""
    c = astro.cos(e * astro.RAD)
    d.circle_fill(cx, cy, r, gfx.CARD_LINE)
    for dy in range(-r + 1, r):
        hw = int((r * r - dy * dy) ** 0.5)
        a, b = (int(hw * c), hw) if e < 180 else (-hw, -int(hw * c))        # waxing: the right side is lit
        if south:
            a, b = -b, -a
        if b > a:
            d.rect(cx + a, cy + dy, b - a, 1, MOON, fill=True)
        if dy % 16 == 0:
            yield
    yield


def draw_sunmoon(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    wide, high = w >= 2 * CELL_W, h >= 2 * CELL_H
    v = yield from _astro(cfg)
    local = _local(cfg)

    def hm(u):
        return "--" if u is None else "{:02d}:{:02d}".format(*local(u + 30)[3:5])

    def date(u):
        return "{:02d}.{:02d}.".format(local(u)[2], local(u)[1])
    if slot(d, st, "name", "SUN AND MOON", ix, y + 14, iw // 2 if wide else iw, disp.ACCENT):
        yield
    note = "" if v else ("No place set" if weather.key(cfg) is None else "Time not set")
    if st.get("note") != note:
        st.clear()
        st["note"], st["card"] = note, True
        slot(d, st, "name", "SUN AND MOON", ix, y + 14, iw // 2 if wide else iw, disp.ACCENT)
        for y0 in range(y + 46, y + h - 8, 80):
            d.clear_rect(ix, y0, iw, min(80, y + h - 8 - y0), gfx.CARD)
            yield
        if note:
            d.text(note, ix, y + 54, disp.FG_DIM, size="small", bg=gfx.CARD)
            yield
    if not v:
        return
    (sr, ss), (mr, ms), e = v["sun"], v["moon"], v["e"]
    phase = astro.phase_name(e)
    day = "" if sr is None or ss is None else "{}:{:02d} h".format((ss - sr) // 3600, (ss - sr) // 60 % 60)
    if not wide and not high:
        r, cx, cy = 20, x + w - 42, y + 142
        for i, (label, val) in enumerate((("Sun", hm(sr) + " - " + hm(ss)), ("Moon", hm(mr) + " - " + hm(ms)))):
            if slot(d, st, "l%d" % i, label, ix, y + 50 + i * 34, 76, disp.FG_DIM) | slot(d, st, "v%d" % i, val, ix + 80, y + 50 + i * 34, iw - 80, disp.FG):
                yield
        if slot(d, st, "phase", phase, ix, y + h - 45, iw - 50, disp.FG_DIM):
            yield
    else:
        sun, mn = [("Sunrise", hm(sr)), ("Sunset", hm(ss))], [("Moonrise", hm(mr)), ("Moonset", hm(ms))]
        full, new = ("Full moon", date(v["full"])), ("New moon", date(v["new"]))
        if wide and high:
            r, cx, cy = 66, ix + 70, y + 126
            if slot(d, st, "phase", phase, ix + 165, y + 82, iw - 165, disp.FG, "medium"):
                yield
            if slot(d, st, "lit", "{:.0f} % lit".format(astro.lit(e)), ix + 165, y + 134, iw - 165, disp.FG_DIM):
                yield
            cells, cols, top, step, cw = (sun + [("Day", day)], mn + [full], ), 2, y + 216, 36, iw // 2
            cells = (cells[0] + [("", "")], cells[1] + [new])
        elif wide:
            r, cx, cy = 48, ix + iw - 50, y + 106
            if slot(d, st, "phase", phase, ix + iw // 2 + 10, y + 14, iw - iw // 2 - 10, disp.FG_DIM):
                yield
            cells, cols, top, step, cw = (sun + [("Day", day)], mn + [full]), 2, y + 54, 36, (iw - 116) // 2
        else:
            r, cx, cy = 42, x + w // 2, y + 96
            if slot(d, st, "phase", phase, ix, y + 146, iw, disp.FG_DIM, center=True):
                yield
            cells, cols, top, step, cw = (sun + mn + [full],), 1, y + 184, 32, iw + 12
        for c in range(cols):
            for i, (label, val) in enumerate(cells[c]):
                k = "%d_%d" % (c, i)
                if slot(d, st, "l" + k, label, ix + c * cw, top + i * step, cw - 98, disp.FG_DIM):
                    yield
                if slot(d, st, "v" + k, val, ix + (c + 1) * cw - 96, top + i * step, 86, disp.FG):
                    yield
    if st.get("moon") != int(e):
        st["moon"] = int(e)
        yield from moon(d, cx, cy, r, e, weather.key(cfg)[0] < 0)


TYPES["timer"] = {"title": "Timer", "draw": draw_timer, "size": (1, 2), "opts": {}, "source": "/timer", "touch": touch_timer, "ticks": lambda: bool(timers.RUN)}
TYPES["alarm"] = {"title": "Alarm clock", "draw": draw_alarm, "size": (2, 1), "opts": {}, "source": "/timer", "touch": touch_alarm, "ticks": lambda: bool(timers.RUN)}
TYPES["sunmoon"] = {"title": "Sun and moon", "draw": draw_sunmoon, "size": (2, 1), "opts": {}, "source": "/online"}
