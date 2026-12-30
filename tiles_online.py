"""Tiles with data from the internet: weather (weather.py), markets (markets.py), news
(news.py), official warnings (warnings_de.py), Google Calendar (cal_google.py), outdoor air (air.py), rain (rain.py). They add themselves to tiles.TYPES."""

import air
import cal_google
import display as disp
import gfx
import hal
import ics
import markets
import news
import ntp_clock
import rain
import warnings_de
import weather
from ai_widget import to_ascii
from tiles import CELL_H, CELL_W, TYPES, slot

SUN, MOON, CLOUD, DROP, SNOW, BOLT = 0xF5B942, 0xD8DCE4, 0x8B8F96, 0x5AA9E6, 0xEEF0F2, 0xF5D142


def _i(x, unit=""):
    return "--" if x is None else "{:.0f}{}".format(x, unit)


def _deg(x, unit=""):
    """Temperature with one decimal, never "-0.0"."""
    return "--" if x is None else "{:.1f}{}".format(0.0 if -0.05 <= x < 0 else x, unit)


# ---------------------------------------------------------------------
# weather symbols from circles and lines, s = edge length
# ---------------------------------------------------------------------
def _cloud(d, x, y, s, col):
    r = s // 5
    d.circle_fill(x + s * 3 // 10, y + s // 2, r, col)
    d.circle_fill(x + s * 11 // 20, y + s * 2 // 5, s // 4, col)
    d.circle_fill(x + s * 15 // 20, y + s * 11 // 20, r - s // 40, col)
    d.rect(x + s * 3 // 10, y + s // 2, s * 9 // 20, r, col, fill=True)


def _sun(d, cx, cy, r, col):
    d.circle_fill(cx, cy, r, col)
    a, b = r * 13 // 10, r * 17 // 10
    for dx, dy in ((10, 0), (7, 7), (0, 10), (-7, 7), (-10, 0), (-7, -7), (0, -10), (7, -7)):
        for o in (0, 1):                                   # two lines = 2 px wide
            d.line(cx + dx * a // 10 + o, cy + dy * a // 10, cx + dx * b // 10 + o, cy + dy * b // 10, col)


def icon(d, name, x, y, s):
    """Generator; the area has to be empty."""
    c = s // 2
    if name == "clear":
        _sun(d, x + c, y + c, s // 4, SUN)
    elif name == "clear_night":
        d.circle_fill(x + c, y + c, s * 3 // 10, MOON)
        d.circle_fill(x + c + s // 7, y + c - s // 10, s // 4, gfx.CARD)
    elif name == "fog":
        for i in range(4):
            d.rect(x + s // 8 + (i % 2) * s // 10, y + s // 4 + i * s // 7, s * 13 // 20, max(2, s // 20), CLOUD, fill=True)
    else:
        if name == "partly":
            _sun(d, x + s * 13 // 20, y + s * 7 // 20, s // 6, SUN)
            yield
        _cloud(d, x, y + (s // 10 if name in ("partly", "cloudy") else -s // 20), s, CLOUD)
        yield
        yy = y + s * 14 // 20
        if name == "rain":
            for i in range(3):
                x0 = x + s * (6 + 4 * i) // 20
                for o in (0, 1):
                    d.line(x0 + o, yy, x0 - s // 12 + o, yy + s // 5, DROP)
        elif name == "snow":
            for i in range(3):
                d.circle_fill(x + s * (6 + 4 * i) // 20, yy + s // 20 + (i % 2) * s // 10, max(2, s // 24), SNOW)
        elif name == "thunder":
            d.triangle(x + s * 11 // 20, yy - s // 20, x + s * 8 // 20, yy + s // 8, x + s * 10 // 20, yy + s // 8, BOLT)
            d.triangle(x + s * 10 // 20, yy + s // 14, x + s * 12 // 20, yy + s // 14, x + s * 9 // 20, yy + s // 4, BOLT)
    yield


def _icon_slot(d, st, key, name, x, y, s):
    if st.get(key) != name:
        st[key] = name
        d.clear_rect(x, y, s, s, gfx.CARD)
        yield
        if name:
            yield from icon(d, name, x, y, s)


# ---------------------------------------------------------------------
# Tile: weather
# ---------------------------------------------------------------------
def _days(d, st, days, x, y, w, n, small_icon, fg):
    """n days side by side: weekday, (symbol), highest/lowest temperature."""
    cw = w // n
    for i in range(n):
        dd = days[i] if i < len(days) else None
        cx = x + i * cw
        name = "" if dd is None else ("Today" if i == 0 else gfx.WEEKDAYS[dd["wd"]][:3])
        yy = y
        if slot(d, st, "dn%d" % i, name, cx, yy, cw - 6, disp.FG_DIM, center=True):
            yield
        yy += 32
        if small_icon:
            yield from _icon_slot(d, st, "di%d" % i, weather.describe(dd["code"])[1] if dd else "", cx + (cw - 6 - 52) // 2, yy, 52)
            yy += 58
        if slot(d, st, "dh%d" % i, _deg(dd["hi"]) if dd else "", cx, yy, cw - 6, fg, center=True):
            yield
        if slot(d, st, "dl%d" % i, _deg(dd["lo"]) if dd else "", cx, yy + 32, cw - 6, disp.FG_DIM, center=True):
            yield
        if small_icon:                                      # chance of rain
            if slot(d, st, "dp%d" % i, _i(dd["pop"], " %") if dd else "", cx, yy + 64, cw - 6, DROP if fg == disp.FG else fg, center=True):
                yield


def draw_weather(d, bx, opt, cfg, st):
    x, y, w, h = bx
    v = weather.view(cfg)
    kind, dd = v["kind"], v["data"]
    ix, iw = x + 20, w - 40
    fg = disp.FG if kind == "ok" else disp.FG_FAINT
    if slot(d, st, "name", (weather.place(cfg) or "Weather").upper(), ix, y + 14, iw, disp.ACCENT):
        yield
    text, ic = weather.describe(dd["code"], dd["day"]) if dd else ("", "")
    if kind == "none":
        foot, fcol = "No place set (web UI)" if w >= 2 * CELL_W else "No place set", disp.FG_DIM
    elif kind == "wait":
        foot, fcol = "Loading ...", disp.FG_DIM
    elif kind == "error":
        foot, fcol = "Weather service: no answer", disp.ALERT_RED
    elif kind == "stale":
        foot, fcol = "Old data ({} min)".format((v["age_s"] or 0) // 60), disp.AMBER
    else:
        foot, fcol = text, disp.FG_DIM
    t = "--" if dd is None else _deg(dd["t"], " C")
    days = dd["days"] if dd else ()
    wide, high = w >= 2 * CELL_W, h >= 2 * CELL_H
    if wide and high:
        yield from _icon_slot(d, st, "icon", ic, ix, y + 48, 116)
        tw = iw - 140
        if slot(d, st, "t", t, ix + 140, y + 54, tw, fg, "huge"):
            yield
        if slot(d, st, "foot", foot, ix, y + 170, iw, fcol):
            yield
        extra = "" if dd is None else "Feels {}   Humidity {}   Wind {}".format(_deg(dd["feels"], " C"), _i(dd["h"], " %"), _i(dd["wind"], " km/h"))
        if slot(d, st, "extra", extra, ix, y + 202, iw, disp.FG_DIM if fg == disp.FG else fg):
            yield
        big = h >= 3 * CELL_H
        yield from _days(d, st, days, ix, y + h - (200 if big else 104), iw, min(5, iw // 110), big, fg)
    elif wide:
        half = iw // 2
        yield from _icon_slot(d, st, "icon", ic, ix, y + 46, 84)
        if slot(d, st, "t", t, ix + 100, y + 62, half - 110, fg, "large"):
            yield
        if slot(d, st, "foot", foot, ix, y + h - 38, half - 10, fcol):
            yield
        yield from _days(d, st, days, ix + half, y + 46, iw - half, max(3, (iw - half) // 100), False, fg)
    else:
        if slot(d, st, "t", t, ix, y + 58, iw - 90, fg, "large"):
            yield
        yield from _icon_slot(d, st, "icon", ic, x + w - 104, y + 44, 84)
        if high:
            rows = (("Feels", _deg(dd and dd["feels"], " C")), ("Humidity", _i(dd and dd["h"], " %")), ("Wind", _i(dd and dd["wind"], " km/h")))
            for i, (label, val) in enumerate(rows):
                yy = y + 146 + i * 44
                if slot(d, st, "l%d" % i, label, ix, yy, 120, disp.FG_DIM):
                    yield
                if slot(d, st, "v%d" % i, val, ix + 125, yy, iw - 125, fg):
                    yield
        if slot(d, st, "foot", foot, ix, y + h - 38, iw, fcol):
            yield


# ---------------------------------------------------------------------
# Tile: markets
# ---------------------------------------------------------------------
def price_text(p):
    return ("{:.0f}" if p >= 10000 else ("{:.2f}" if p >= 10 else "{:.4f}")).format(p)


def _when(unix, cfg):
    """Time of the price, on another day the date."""
    if unix is None or not ntp_clock.is_synced():
        return ""
    lt = ntp_clock.local_time_from_epoch(unix - getattr(ntp_clock, "_EPOCH_OFFSET", 0), cfg.get("general") or {})
    now = ntp_clock.local_time(cfg)[0]
    return "{:02d}:{:02d}".format(lt[3], lt[4]) if lt[:3] == now[:3] else "{:02d}.{:02d}.".format(lt[2], lt[1])


def _curve(d, st, key, pts, x, y, w, h, col):
    """Course of the day as a line; only again if the points change."""
    sig = (len(pts), pts[-1] if pts else None, pts[0] if pts else None, col)
    if st.get(key) == sig:
        return
    st[key] = sig
    d.clear_rect(x, y, w, h, gfx.CARD)
    yield
    if len(pts) < 2:
        return
    lo, hi = min(pts), max(pts)
    span = (hi - lo) or 1
    n = len(pts) - 1
    px, py = x + 1, y + h - 3 - int((pts[0] - lo) * (h - 6) / span)
    for i in range(1, n + 1):
        qx, qy = x + 1 + (w - 4) * i // n, y + h - 3 - int((pts[i] - lo) * (h - 6) / span)
        d.line(px, py, qx, qy, col)
        d.line(px, py + 1, qx, qy + 1, col)
        px, py = qx, qy
        if i % 8 == 0:
            yield
    yield


def draw_markets(d, bx, opt, cfg, st):
    x, y, w, h = bx
    lst = markets.items(cfg)
    ix, iw = x + 20, w - 40
    top, avail = y + 50, h - 58
    n = min(len(lst), avail // 38)
    sig = [e["symbol"] for e in lst]
    if st.get("list") != sig:                               # the list has changed: the rows are in other places -> clear everything
        for k in list(st):
            if k != "card":
                del st[k]
        st["list"] = sig
        for yy in range(top - 2, y + h - 8, 80):
            d.clear_rect(ix, yy, iw, min(80, y + h - 8 - yy), gfx.CARD)
            yield
    if slot(d, st, "name", "MARKETS" + (" {}/{}".format(n, len(lst)) if n < len(lst) else ""), ix, y + 14, iw, disp.ACCENT):
        yield
    if not lst:
        if slot(d, st, "empty", "No symbols set (web UI)" if w >= 2 * CELL_W else "No symbols set", ix, top + 10, iw, disp.FG_DIM):
            yield
        return
    rh = min(84, avail // n)
    wide = w >= 2 * CELL_W
    size = "medium" if wide and rh >= 62 else "small"
    lh = 44 if size == "medium" else 27
    for i in range(n):
        e = lst[i]
        v = markets.view(e["symbol"])
        dd, ok = v["data"], v["kind"] == "ok"
        yy = top + i * rh + (rh - lh) // 2
        sy = yy + (lh - 27) // 2 + (3 if size == "medium" else 0)          # small font onto the middle
        fg = disp.FG if ok else disp.FG_FAINT
        chg = dd["chg"] if dd else None
        col = disp.FG_FAINT if chg is None or not ok else (disp.UP if chg >= 0 else disp.DOWN)
        ctext = "{:+.1f} %".format(chg) if chg is not None else ("..." if v["kind"] == "wait" else "--")
        if wide and size == "medium":                       # name, below it currency and time | course | price | change
            ty = top + i * rh + (rh - 58) // 2
            c1, c3, c4 = 165, 170, 105
            c2 = iw - c1 - c3 - c4
            if slot(d, st, "n%d" % i, to_ascii(e["name"]), ix, ty, c1 - 8, fg):
                yield
            if slot(d, st, "w%d" % i, "{} {}".format(dd["cur"], _when(dd["time"], cfg)).strip() if dd else "", ix, ty + 30, c1 - 8, disp.FG_FAINT):
                yield
            yield from _curve(d, st, "c%d" % i, dd["curve"] if dd else (), ix + c1, top + i * rh + 5, c2 - 14, rh - 10, col)
            xp = ix + iw - c4 - c3
            if slot(d, st, "p%d" % i, price_text(dd["price"]) if dd else (v["error"] or "--"), xp, yy if dd else sy, c3 - 8, fg,
                    size if dd else "small", lh=lh if dd else 27):
                yield
            if slot(d, st, "g%d" % i, ctext, ix + iw - c4, sy, c4, col):
                yield
        elif wide:                                          # name | course | price | change | time
            c1 = 165
            c5, c4 = 80, 105
            c3 = 165
            c2 = iw - c1 - c3 - c4 - c5
            ptxt = (price_text(dd["price"]) + (" " + dd["cur"] if dd["cur"] else "")) if dd else (v["error"] or "--")
            if slot(d, st, "n%d" % i, to_ascii(e["name"]), ix, sy, c1 - 8, disp.FG_DIM):
                yield
            if c2 >= 60:
                yield from _curve(d, st, "c%d" % i, dd["curve"] if dd else (), ix + c1, top + i * rh + 3, min(c2, 260) - 12, rh - 6, col)
            xp = ix + iw - c5 - c4 - c3
            if slot(d, st, "p%d" % i, ptxt, xp, yy, c3 - 8, fg):
                yield
            if slot(d, st, "g%d" % i, ctext, ix + iw - c5 - c4, sy, c4 - 6, col):
                yield
            if slot(d, st, "w%d" % i, _when(dd["time"], cfg) if dd else "", ix + iw - c5, sy, c5, disp.FG_FAINT):
                yield
        else:
            if slot(d, st, "n%d" % i, to_ascii(e["name"]), ix, yy, iw - 108, fg):
                yield
            if slot(d, st, "g%d" % i, ctext, ix + iw - 100, yy, 100, col):
                yield


# ---------------------------------------------------------------------
# Tiles: news and warnings
# ---------------------------------------------------------------------
TURN_MS = 15000                  # an entry stays for this long if not all of them have room


def _turn(n):
    return (hal.ticks_ms() // TURN_MS) % n if n > 1 else 0


def _block(d, st, key, parts, x, y, w, h):
    """Paragraphs [(text, font, line height, colour, max. lines)] in an area; again only on changes."""
    if st.get(key) == parts:
        return
    st[key] = parts
    for y0 in range(y, y + h, 80):                          # clear in strips
        d.clear_rect(x, y0, w, min(80, y + h - y0), gfx.CARD)
        yield
    yy = y
    for text, size, lh, col, most in parts:
        lines = gfx.wrap(d, text, size, w, min(most, (y + h - yy) // lh)) if yy + lh <= y + h else ()
        yield
        for ln in lines:
            d.text(gfx.fit(d, ln, size, w), x, yy, col, size=size, bg=gfx.CARD)      # fit: a word wider than the area
            yy += lh
            yield
        yy += 8 if size == "medium" else 0


def draw_news(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    lst, kind = news.merged(cfg)
    top, avail = y + 50, h - 62
    if not lst:
        note, col = {"none": ("No feed set (web UI)", disp.FG_DIM), "wait": ("Loading ...", disp.FG_DIM)}.get(
            kind, ("News: no answer", disp.ALERT_RED))
        if slot(d, st, "name", "NEWS", ix, y + 14, iw, disp.ACCENT):
            yield
        yield from _block(d, st, "body", [(note, "small", 30, col, 2)], ix, top, iw, avail)
        return
    if opt.get("list", True) and w >= 2 * CELL_W and h >= 2 * CELL_H:       # list: time and source | headline
        if slot(d, st, "name", "NEWS" if kind == "ok" else "NEWS - OLD DATA", ix, y + 14, iw, disp.ACCENT if kind == "ok" else disp.AMBER):
            yield
        if st.get("mode") != "list":
            st["mode"] = "list"
            st.pop("body", None)
        n = avail // 74
        cw = 145 if w < 3 * CELL_W else 215                                  # column time/source
        for i in range(n):
            e = lst[i] if i < len(lst) else None
            yy = top + i * 74
            yield from _block(d, st, "s%d" % i, [(_when(e["time"], cfg) or "-", "small", 30, disp.FG_DIM, 1),
                                                 (e["src"], "small", 30, disp.FG_FAINT, 1)] if e else [], ix, yy, cw, 66)
            yield from _block(d, st, "h%d" % i, [(e["title"], "small", 30, disp.FG if e["ok"] else disp.FG_FAINT, 2)] if e else [],
                              ix + cw + 12, yy, iw - cw - 12, 66)
        return
    e = lst[_turn(len(lst))]                                                # one entry after the other
    head = e["src"].upper()
    when = _when(e["time"], cfg)
    if slot(d, st, "name", head, ix, y + 14, iw - 75, disp.ACCENT if e["ok"] else disp.AMBER):
        yield
    if slot(d, st, "when", when, ix + iw - 70, y + 14, 70, disp.FG_DIM):
        yield
    fg = disp.FG if e["ok"] else disp.FG_FAINT
    if h >= 2 * CELL_H:
        big = w >= 2 * CELL_W
        parts = [(e["title"], "medium" if big else "small", 46 if big else 30, fg, 4 if big else 6), (e["text"], "small", 30, disp.FG_DIM, 12)]
    else:
        parts = [(e["title"], "small", 30, fg, 3), (e["text"], "small", 30, disp.FG_DIM, 3)]
    yield from _block(d, st, "body", parts, ix, top, iw, avail)


def _span(w, cfg, short):
    """Period of a warning: "from 27.12. 02:00 until 28.12. 12:00" (today without a date). short: without the start, unless it
    is still to come -- then only the start (narrow tile)."""
    def stamp(u):
        day = _when(u, cfg)
        if not day or ":" in day:
            return day
        lt = ntp_clock.local_time_from_epoch(u - ntp_clock._EPOCH_OFFSET, cfg.get("general") or {})
        return "{} {:02d}:{:02d}".format(day, lt[3], lt[4])
    a, b = stamp(w["from"]), stamp(w["to"])
    future = w["from"] is not None and ntp_clock.is_synced() and w["from"] > ntp_clock.unix_time()
    if short and future and a:
        b = ""
    return " ".join(p for p in (("from " + a) if a and (future or not b) else "", ("until " + b) if b else "") if p)


# ---------------------------------------------------------------------
# Tile: calendar
# ---------------------------------------------------------------------
def _day_name(n, today):
    if n <= today:
        return "Today"
    if n == today + 1:
        return "Tomorrow"
    _, m, d = ics.civil(n)
    return "{} {:02d}.{:02d}.".format(gfx.WEEKDAYS[(n + 3) % 7][:3], d, m)


def _event_when(e, cfg, today):
    """-> (day, time or "until ..." for several days)"""
    g = cfg.get("general") or {}

    def until(n):
        return "until " + _day_name(n, today).split()[-1]   # without the weekday: the column is narrow

    def hm(u):
        lt = ntp_clock.local_time_from_epoch(u - ntp_clock._EPOCH_OFFSET, g)
        return "{:02d}:{:02d}".format(lt[3], lt[4])
    if e["allday"]:
        last = e["b"] - 1
        return _day_name(e["a"], today), until(last) if last > max(e["a"], today) else "all day"
    a, b = ics.local_day(e["a"], g), ics.local_day(e["b"], g)
    if a < today:                                           # has been running since an earlier day
        return "Today", "until " + hm(e["b"]) if b <= today else until(b)
    return _day_name(a, today), hm(e["a"]) + (" - " + hm(e["b"]) if e["b"] > e["a"] and b == a else "")


def draw_calendar(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    synced = ntp_clock.is_synced()
    lst, kind = cal_google.merged(cfg) if synced else ((), "none" if not cal_google.items(cfg) else "clock")
    head, hcol, note, ncol = "CALENDAR", disp.ACCENT, "", disp.FG_DIM
    if kind == "none":
        note = "No calendar set (web UI)"
    elif kind == "clock":
        note = "Time not set"
    elif not lst:
        if kind == "ok":
            note = "No events in the next {} days".format(ics.DAYS)
        elif kind == "wait":
            note = "Loading ..."
        else:
            note, ncol = "Calendar: no answer", disp.ALERT_RED
    elif kind in ("stale", "error"):                        # at least one calendar is missing or old
        head, hcol = "CALENDAR - OLD DATA" if w >= 2 * CELL_W else "OLD DATA", disp.AMBER
    if slot(d, st, "name", head, ix, y + 14, iw, hcol):
        yield
    top, avail = y + 50, h - 62
    if st.get("note") != note:
        for k in list(st):
            if k == "body" or k[0] == "e":
                del st[k]
        st["note"] = note
        yield from _block(d, st, "body", [(note, "small", 30, ncol, 3)] if note else [], ix, top, iw, avail)
    if note:
        return
    today = ics.local_day(ntp_clock.unix_time(), cfg.get("general") or {})
    wide = w >= 2 * CELL_W
    rh = 74 if wide or h < 2 * CELL_H else 104              # narrow: time above the title
    cw = 190
    for i in range(max(1, avail // rh)):
        e = lst[i] if i < len(lst) else None
        yy = top + i * rh
        fg = disp.FG if e and e["ok"] else disp.FG_FAINT
        day, when = _event_when(e, cfg, today) if e else ("", "")
        dcol = disp.ACCENT if day == "Today" else disp.FG_DIM
        if wide:
            yield from _block(d, st, "ea%d" % i, [(day, "small", 30, dcol, 1), (when, "small", 30, disp.FG_DIM, 1)] if e else [], ix, yy, cw, 66)
            yield from _block(d, st, "eb%d" % i, [(e["title"], "small", 30, fg, 2)] if e else [], ix + cw + 12, yy, iw - cw - 12, 66)
        else:
            t = when if day == "Today" and when != "all day" else day + ("" if when == "all day" or when.startswith("until") else " " + when[:5])
            yield from _block(d, st, "ea%d" % i, [(t, "small", 30, dcol, 1), (e["title"], "small", 30, fg, (rh - 14) // 30 - 1)] if e else [],
                              ix, yy, iw, rh - 8)


_WCOL = {0: disp.FG_DIM, 1: disp.AMBER, 2: 0xF0883E, 3: disp.ALERT_RED}


def draw_warnings(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 28, w - 48
    v = warnings_de.view(cfg)
    kind, lst = v["kind"], v["data"]
    col, note = disp.FG_FAINT, ""
    if kind == "none":
        note = "No place set (web UI)"
    elif kind == "wait":
        note = "Loading ..."
    elif lst is None or (kind == "stale" and not lst):       # never "no warnings" from old data
        germany = "only for places" in v["error"]
        note, col = ("Only for places in Germany", col) if germany else ("Unknown - no answer from the warning service", disp.ALERT_RED)
    elif not lst:
        note, col = "No warnings", disp.UP
    else:
        col = _WCOL[lst[0]["level"]]
    if st.get("col") != col:
        st["col"] = col
        d.round_rect(x, y + 14, x + 6, y + h - 14, 3, col)
        yield
    top, avail = y + 50, h - 62
    rows = max(1, avail // 100)
    pages = (len(lst or ()) + rows - 1) // rows
    page = _turn(pages)
    head = "WARNINGS" + (" " + v["region"].upper() if v["region"] else "") if w >= 2 * CELL_W else (v["region"].upper() or "WARNINGS")
    if kind == "stale" and lst:
        head = "OLD DATA ({} MIN)".format((v["age_s"] or 0) // 60)
    if slot(d, st, "name", head, ix, y + 14, iw - 60, disp.AMBER if kind == "stale" else disp.ACCENT):
        yield
    if slot(d, st, "page", "{}/{}".format(page + 1, pages) if pages > 1 else "", ix + iw - 55, y + 14, 55, disp.FG_DIM):
        yield
    if st.get("note") != note:                              # change between hint and list: area again
        for k in list(st):
            if k == "body" or k[0] == "r":
                del st[k]
        st["note"] = note
        yield from _block(d, st, "body", [(note, "small", 30, disp.FG_DIM if col == disp.FG_FAINT else col, 3)] if note else [], ix, top, iw, avail)
    if note:
        return
    for i in range(rows):
        k = page * rows + i
        e = lst[k] if k < len(lst) else None
        yield from _block(d, st, "r%d" % i, [(e["title"], "small", 30, _WCOL[e["level"]] if kind == "ok" else disp.FG_FAINT, 2),
                                             (_span(e, cfg, w < 2 * CELL_W), "small", 30, disp.FG_DIM, 1)] if e else [], ix, top + i * 100, iw, 94)


TYPES["news"] = {"title": "News", "draw": draw_news, "size": (2, 2), "opts": {"list": True},
                 "labels": {"list": "Large tile: list of headlines (off: one story with text)"}, "source": "/online"}
TYPES["calendar"] = {"title": "Calendar", "draw": draw_calendar, "size": (2, 2), "opts": {}, "source": "/online"}
TYPES["warnings"] = {"title": "Official warnings", "draw": draw_warnings, "size": (2, 1), "opts": {}, "source": "/online"}
# ---------------------------------------------------------------------
# Tile: outdoor air
# ---------------------------------------------------------------------
def _aqi_color(q):
    return disp.UP if q <= 40 else (disp.AMBER if q <= 60 else disp.ALERT_RED)


def draw_air(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    wide, high = w >= 2 * CELL_W, h >= 2 * CELL_H
    v = air.view(cfg)
    dd, kind = v["data"], v["kind"]
    if slot(d, st, "name", "AIR " + weather.place(cfg).upper(), ix, y + 14, iw, disp.ACCENT):
        yield
    fg = disp.FG if kind == "ok" else disp.FG_FAINT
    col = _aqi_color(dd["aqi"]) if kind == "ok" else disp.FG_FAINT
    if dd is None:
        foot = {"none": "No place set (web UI)" if wide else "No place set", "wait": "Loading ..."}.get(kind) or \
            (("No values for this place" if wide else "No values") if "no air" in v["error"] else "No answer")
        fcol = disp.ALERT_RED if kind == "error" else disp.FG_DIM
    elif kind == "stale":
        foot, fcol = "Old data ({} min)".format((v["age_s"] or 0) // 60), disp.AMBER
    else:
        foot, fcol = air.rating(dd["aqi"]), col
    g = dd or {"aqi": None, "pm25": None, "pm10": None, "no2": None, "o3": None, "uv": None, "pollen": []}
    if wide and not high:                                       # flat: four values side by side
        cw = iw // 4
        for i, (label, val, c) in enumerate((("Index", g["aqi"], col), ("PM2.5", g["pm25"], fg), ("PM10", g["pm10"], fg), ("Ozone", g["o3"], fg))):
            if slot(d, st, "l%d" % i, label, ix + i * cw, y + 50, cw - 10, disp.FG_DIM):
                yield
            if slot(d, st, "v%d" % i, _i(val), ix + i * cw, y + 80, cw - 10, c, "large"):
                yield
        if g["pollen"]:
            foot += "  |  " + ("Pollen: {} {:.0f}".format(*g["pollen"][0]) if g["pollen"][0][1] >= 1 else "No pollen")
        if slot(d, st, "foot", foot, ix, y + h - 38, iw, fcol):
            yield
        return
    if slot(d, st, "aqi", _i(g["aqi"]), ix, y + 48, iw, col, "large"):
        yield
    if slot(d, st, "foot", foot, ix, y + 106, iw, fcol):
        yield
    if not high:
        return
    cells = [("PM2.5", _i(g["pm25"], " ug/m3")), ("PM10", _i(g["pm10"], " ug/m3")), ("NO2", _i(g["no2"], " ug/m3")), ("Ozone", _i(g["o3"], " ug/m3"))] if dd else []
    if g["pollen"]:
        cells += [(n, "{:.0f} /m3".format(p)) for n, p in g["pollen"] if p >= 1] or [("Pollen", "none")]
    if dd:
        cells.append(("UV index", _i(g["uv"])))
    rows, cols = (h - 156) // 38, 2 if wide else 1
    cw = iw // cols
    for i in range(rows * cols):
        label, val = cells[i] if i < len(cells) else ("", "")
        cx, cy = ix + (i // rows) * cw, y + 150 + (i % rows) * 38
        if slot(d, st, "l%d" % i, label, cx, cy, 116, disp.FG_DIM):
            yield
        if slot(d, st, "v%d" % i, val, cx + 120, cy, cw - 130, fg):
            yield


TYPES["air"] = {"title": "Air quality outdoors", "draw": draw_air, "size": (2, 1), "opts": {}, "source": "/online"}
TYPES["weather"] = {"title": "Weather", "draw": draw_weather, "size": (2, 2), "opts": {}, "source": "/online"}
TYPES["markets"] = {"title": "Markets", "draw": draw_markets, "size": (2, 2), "opts": {}, "source": "/online"}


# ---------------------------------------------------------------------
# Tile: rain of the next hours
# ---------------------------------------------------------------------
def _rain_text(v, cfg):
    """-> (label, large text, colour, line at the bottom, its colour, steps)"""
    kind = v["kind"]
    if kind != "ok" and v["data"] is None:
        t = {"none": ("No place set (web UI)", disp.FG_DIM), "wait": ("Loading ...", disp.FG_DIM)}.get(kind, ("Weather service: no answer", disp.ALERT_RED))
        return t[0], "--", disp.FG_FAINT, "", disp.FG_DIM, []
    steps = rain.ahead(v["data"], ntp_clock.unix_time())
    if not steps:
        return "Old data", "--", disp.FG_FAINT, "", disp.FG_DIM, []
    state, at, snow = rain.summary(steps)
    what = "Snow" if snow else "Rain"
    hours = max(1, len(steps) * rain.STEP // 3600)
    foot = ("Old data ({} min)".format((v["age_s"] or 0) // 60), disp.AMBER) if kind == "stale" else ("{:.1f} mm in {} h".format(sum(p[1] for p in steps), hours), disp.FG_DIM)
    fg = disp.FG if kind == "ok" else disp.FG_FAINT
    wet = DROP if kind == "ok" else fg
    if at is None:
        return ("{} for at least".format(what), "{} h".format(hours), wet) + foot + (steps,) if state == "wet" else ("No rain for", "{} h".format(hours), fg) + foot + (steps,)
    return ("{} {}".format(what, "until" if state == "wet" else "from"), _when(at, cfg)[:5], wet) + foot + (steps,)


def draw_rain(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    label, big, col, foot, fcol, steps = _rain_text(rain.view(cfg), cfg)
    wide, high = w >= 2 * CELL_W, h >= 2 * CELL_H
    if slot(d, st, "name", "RAIN", ix, y + 14, iw, disp.ACCENT):
        yield
    tw = iw // 2 - 20 if wide and not high else iw
    if slot(d, st, "label", label, ix, y + 46, tw, disp.FG_DIM):
        yield
    if slot(d, st, "big", big, ix, y + 74, tw, col, "large"):
        yield
    if wide and not high:
        gx, gy, gw, gh = ix + iw // 2, y + 50, iw - iw // 2, h - 92
    else:
        gx, gy, gw, gh = ix, y + (168 if high else 130), iw, h - (208 if high else 144)
    if (wide or high) and slot(d, st, "foot", foot, ix, y + (h - 38 if not high else 130), tw, fcol):
        yield
    gw -= gw % 24
    sig = (steps[0][0], steps[-1][0], sum(p[1] for p in steps), len(steps), col) if steps else None
    if st.get("bars") != sig:
        st["bars"] = sig
        for y0 in range(gy, gy + gh, 80):
            d.clear_rect(gx, y0, gw, min(80, gy + gh - y0), gfx.CARD)
            yield
        if steps:
            top = max(1.0, max(p[1] for p in steps))                        # full height = at least 1 mm in 15 min
            bw = gw // 24
            for i, (_t, mm, snow) in enumerate(steps):
                bh = int((gh - 3) * mm / top + .5) if mm >= rain.WET else 0
                if bh:
                    d.rect(gx + i * bw, gy + gh - 3 - max(2, bh), bw - 2, max(2, bh), (SNOW if snow else DROP) if fcol != disp.AMBER else disp.FG_FAINT, fill=True)
                if i % 8 == 7:
                    yield
            d.rect(gx, gy + gh - 2, bw * 24 - 2, 2, gfx.CARD_LINE, fill=True)
            yield
    if wide or high:                                                        # start and end under the bars
        a, b = (_when(steps[0][0] - rain.STEP, cfg)[:5], _when(steps[-1][0], cfg)[:5]) if steps else ("", "")
        ew = d.text_width(b, "small") if b else 0
        if slot(d, st, "from", a, gx, y + h - 38, 90, disp.FG_FAINT):
            yield
        if st.get("to") != b:
            st["to"] = b
            d.clear_rect(gx + gw - 100, y + h - 38, 100, 32, gfx.CARD)
            if b:
                d.text(b, gx + gw - ew, y + h - 38, disp.FG_FAINT, size="small", bg=gfx.CARD)
            yield


TYPES["rain"] = {"title": "Rain", "draw": draw_rain, "size": (2, 1), "opts": {}, "source": "/online"}
