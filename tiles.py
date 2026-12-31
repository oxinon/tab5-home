"""
Tiles of the dashboards: grid, tile types, check of the settings, drawing.

A dashboard has 4 x 3 cells (1280x572 content, 303x174 px per cell). A tile:
  {"type": "clock", "x": 0, "y": 0, "w": 2, "h": 1, "opt": {"seconds": true}}
  x/y = top left cell, w/h = size in cells, opt = settings of the tile type.

New tile type: write a drawing function and enter it in TYPES.
  draw(d, box, opt, cfg, st)   generator (yield after a few drawing calls). box = (x, y, w, h) in pixels,
                               st = dictionary of the tile for "drawn last": empty after the page was built,
                               otherwise draw only what has changed (clear nothing -> no flicker)
  touch(x, y, cfg, st)         optional: touch in the tile -> True = handled (draw the values again)
  opts                         defaults of the settings; the type of the default is checked (bool, int, str)
  choices                      {setting: (values)} to choose from a list
  ticks                        optional: function -> True = draw the values again every second
  live                         optional: function -> ms until the next picture of a tile that moves (draw is called that often)
  card                         optional: function(cfg) -> colour of the tile instead of CARD
  long                         {setting: characters} for long texts (several lines in the editor), otherwise at most STR_MAX
draw_board draws the area of the tile (CARD). Fonts on the device: ASCII only (ai_widget.to_ascii).
"""

import ai_widget
import display as disp
import gfx
import ntp_clock
import sensor

COLS, ROWS = 4, 3
MAX_BOARDS = 6           # with clock and system 8 fields in the navigation, 150 px each
NAME_MAX = 12
STR_MAX = 80
MX, MY, GAP = 16, 13, 12
CELL_W = (1280 - 2 * MX - (COLS - 1) * GAP) // COLS        # 303
CELL_H = (572 - 2 * MY - (ROWS - 1) * GAP) // ROWS         # 174


def box(tile, y0):
    """Pixels (x, y, w, h) of a tile; y0 = upper edge of the content."""
    w, h = tile["w"], tile["h"]
    return (MX + tile["x"] * (CELL_W + GAP), y0 + MY + tile["y"] * (CELL_H + GAP),
            w * CELL_W + (w - 1) * GAP, h * CELL_H + (h - 1) * GAP)


# ---------------------------------------------------------------------
# Tile: clock
# ---------------------------------------------------------------------
# Real heights of the fonts on the device (Montserrat): "large" 52 px, baseline 43; "huge" = twice that
_LINE = {"large": 52, "huge": 104}
_BASE = {"large": 43, "huge": 86}


def draw_clock(d, bx, opt, cfg, st):
    x, y, w, h = bx
    general = cfg.get("general") or {}
    lt, _dst = ntp_clock.local_time(cfg)
    year, month, mday, hour, minute, second, wd = lt[:7]
    synced = ntp_clock.is_synced()
    ampm = ""
    if not general.get("hour24", True):
        ampm = "AM  " if hour < 12 else "PM  "
        hour = hour % 12 or 12
    hm = "{:02d}:{:02d}".format(hour, minute) if synced else "--:--"
    sec = ":{:02d}".format(second) if synced and opt.get("seconds", True) else ""
    size = "huge" if w >= 2 * CELL_W else "large"
    dsize = "medium" if size == "huge" and h >= 2 * CELL_H else "small"
    lh = _LINE[size]
    gap = 24 if dsize == "medium" else 8
    top = y + (h - lh - gap - d.line_height(dsize)) // 2
    cx = x + w // 2
    if st.get("hm") != hm or st.get("synced") != synced:
        st["hm"], st["sec"] = hm, None
        tw, sw = gfx.tab_sum(d, hm, size), gfx.tab_sum(d, sec, "large") if sec else 0
        st["x0"], st["tw"], st["sw"] = cx - (tw + sw) // 2, tw, sw
        if st.get("synced") is not None and st["synced"] != synced:       # the width changes: clear the line
            d.clear_rect(x + 8, top, w - 16, lh, gfx.CARD)
            yield
        st["synced"] = synced
        cxx = st["x0"]
        ws = gfx.tab_widths(d, hm, size)
        old = st.get("drawn") or ""
        same = len(old) == len(hm) and st.get("dx") == cxx
        for i, ch in enumerate(hm):
            if not same or old[i] != ch:                   # only changed digits (large: ~15 ms each)
                gfx.draw_tabular(d, ch, cxx + ws[i] // 2, top, disp.FG if synced else disp.FG_FAINT, size,
                                 bg=gfx.CARD, clear_h=lh)
                yield
            cxx += ws[i]
        st["drawn"], st["dx"] = hm, st["x0"]
    if sec and st.get("sec") != sec:
        st["sec"] = sec
        gfx.draw_tabular(d, sec, st["x0"] + st["tw"] + st["sw"] // 2, top + _BASE[size] - _BASE["large"],
                         disp.FG_DIM, "large", bg=gfx.CARD, clear_h=_LINE["large"])
        yield
    if synced:
        day = gfx.WEEKDAYS[wd % 7]
        date = "{}{}, {:02d}.{:02d}.{:04d}".format(ampm, day if w >= 2 * CELL_W else day[:3], mday, month, year)
    else:
        date = "Time not set"
    if st.get("date") != date:
        st["date"] = date
        dy = top + lh + gap
        d.clear_rect(x + 8, dy, w - 16, d.line_height(dsize), gfx.CARD)
        d.text_centered(gfx.fit(d, date, dsize, w - 24), cx, dy, disp.FG_DIM if synced else disp.ALERT_RED,
                        size=dsize, bg=gfx.CARD)
        yield


# ---------------------------------------------------------------------
# Shared: text field that is only drawn again when it changes
# ---------------------------------------------------------------------
def slot(d, st, key, text, x, y, w, color, size="small", lh=None, center=False, bg=gfx.CARD):
    """Text in a fixed field (w wide). Unchanged -> nothing; otherwise clear the rest of the field and
    overwrite with the background colour. -> True = drawn."""
    if st.get(key) == (text, color):
        return False
    st[key] = (text, color)
    s = gfx.fit(d, text, size, w)
    tw = d.text_width(s, size) if s else 0
    lh = lh or _LINE.get(size) or d.line_height(size)
    x0 = x + (w - tw) // 2 if center else x
    if x0 > x:
        d.clear_rect(x, y, x0 - x, lh, bg)
    if x0 + tw < x + w:
        d.clear_rect(x0 + tw, y, x + w - x0 - tw, lh, bg)
    if s:
        d.text(s, x0, y, color, size=size, bg=bg)
    return True


# ---------------------------------------------------------------------
# Tile: room sensor (sensor.py)
# ---------------------------------------------------------------------
_SENSOR_TEXT = {"nohost": "No address set (web UI)", "wait": "Waiting for the station ..."}


def _v(x, fmt):
    return "--" if x is None else fmt.format(x)


def _sensor_foot(v, dd):
    """Line at the bottom: fault or age, otherwise the air quality in words. -> (text, colour)"""
    kind = v["kind"]
    if kind in _SENSOR_TEXT:
        return _SENSOR_TEXT[kind], disp.FG_DIM
    if kind == "stale":
        return "No answer ({} min)".format(max(1, (v["age_s"] or 0) // 60)), disp.AMBER
    if kind == "error":
        return "Station does not answer", disp.ALERT_RED
    if kind == "fault":
        return "Sensor: " + v["error"], disp.ALERT_RED
    if dd.get("alarm"):                                  # the room monitor reports noise, vibration or a shock
        return dd["alarm"], disp.ALERT_RED if dd["level"] >= 2 else disp.AMBER
    q = dd["iaq"]
    if q is None:
        return "", disp.FG_DIM
    if not calibrated(dd):
        return "Air: calibrating {:.0f} %".format(dd["conf"] or 0), disp.FG_DIM
    return "Air: " + sensor.rating(q), _air_color(q)


def calibrated(dd):
    return dd["iaq"] is not None and dd["conf"] is not None and dd["conf"] >= sensor.CALIBRATED


def _air_color(q):
    return disp.UP if q >= 60 else (disp.AMBER if q >= 40 else disp.ALERT_RED)


def _extras(dd):
    """What only the room monitor measures -> [(label, value)]"""
    m = dd.get("motion")
    return [e for e in (("Noise dB", None if dd.get("db") is None else _v(dd["db"], "{:.0f}")), ("Vibr. mg", None if dd.get("vib") is None else _v(dd["vib"], "{:.0f}")),
                        ("Motion", None if m is None else ("yes" if m else "no"))) if e[1] is not None]


def draw_sensor(d, bx, opt, cfg, st):
    x, y, w, h = bx
    n = 1 if opt.get("station") == 2 else 0
    v = sensor.view(cfg, n)
    dd = v["data"] or {"name": "", "t": None, "h": None, "p": None, "iaq": None, "conf": None}
    name = ai_widget.to_ascii(sensor.setting(cfg, n).get("name")) or dd["name"] or "Room"
    fg = disp.FG if v["kind"] == "ok" else disp.FG_FAINT
    air = _air_color(dd["iaq"]) if v["kind"] == "ok" and calibrated(dd) else disp.FG_FAINT
    ix, iw = x + 20, w - 40
    if slot(d, st, "name", name.upper(), ix, y + 14, iw, disp.ACCENT):
        yield
    foot, fcol = _sensor_foot(v, dd)
    more = _extras(dd)
    t, hum = _v(dd["t"], "{:.1f}"), _v(dd["h"], "{:.0f}")
    p, q = _v(dd["p"], "{:.0f}"), _v(dd["iaq"], "{:.0f}")
    cells = (("Humidity %", hum, fg), ("Pressure hPa", p, fg), ("Air 0-100", q, air))
    if w >= 2 * CELL_W and h >= 2 * CELL_H:              # large: temperature at the top, three values below
        tw = d.text_width(t, "huge")
        rx = ix + 340                                    # on the right of the temperature: noise, vibration, motion
        for i in range(3):
            label, val = more[i] if i < len(more) else ("", "")
            if slot(d, st, "xl%d" % i, label, rx, y + 62 + i * 36, 130, disp.FG_DIM):
                yield
            if slot(d, st, "xv%d" % i, val, rx + 135, y + 62 + i * 36, ix + iw - rx - 135, fg):
                yield
        if slot(d, st, "t", t, ix, y + 58, tw, fg, "huge"):
            d.clear_rect(ix + tw, y + 58, rx - ix - tw, _LINE["huge"], gfx.CARD)
            d.text("C", ix + tw + 14, y + 68, disp.FG_DIM, size="medium", bg=gfx.CARD)
            yield
        cw = iw // 3
        yy = y + h - 150
        for i, (label, val, col) in enumerate(cells):
            if slot(d, st, "l%d" % i, label, ix + i * cw, yy, cw - 10, disp.FG_DIM):
                yield
            if slot(d, st, "v%d" % i, val, ix + i * cw, yy + 32, cw - 10, col, "large"):
                yield
    elif w >= 2 * CELL_W:                                # flat: four values side by side
        cw = iw // 4
        for i, (label, val, col) in enumerate((("Temp. C", t, fg), ("Hum. %", hum, fg), ("hPa", p, fg), ("Air", q, air))):
            if slot(d, st, "l%d" % i, label, ix + i * cw, y + 50, cw - 10, disp.FG_DIM):
                yield
            if slot(d, st, "v%d" % i, val, ix + i * cw, y + 80, cw - 10, col, "large"):
                yield
    else:
        if slot(d, st, "t", t + " C" if dd["t"] is not None else t, ix, y + 48, iw, fg, "large"):
            yield
        if h >= 2 * CELL_H:                              # tall: values below each other
            step = 36 if more else 44
            if st.get("step") != step:                   # other rows: clear them once
                st["step"] = step
                for k in [k for k in st if k[:1] in "lv" and k[1:].isdigit()]:
                    del st[k]
                for y0 in range(y + 130, y + h - 40, 80):
                    d.clear_rect(ix, y0, iw, min(80, y + h - 40 - y0), gfx.CARD)
                    yield
            for i, (label, val, col) in enumerate(cells + tuple((a, b, fg) for a, b in more[:2])):
                yy = y + 130 + i * step
                if slot(d, st, "l%d" % i, label, ix, yy, iw - 80, disp.FG_DIM):
                    yield
                if slot(d, st, "v%d" % i, val, x + w - 90, yy, 70, col):
                    yield
        elif slot(d, st, "h", "Humidity {} %".format(hum) if dd["h"] is not None else "", ix, y + 106, iw, disp.FG_DIM if fg == disp.FG else fg):
            yield
    fw = iw
    if w >= 2 * CELL_W and h < 2 * CELL_H and more:      # flat: the additional values at the bottom right
        fw = iw // 2 - 10
        if slot(d, st, "more", "   ".join("{} {}".format(*e) for e in more[:2]), ix + iw // 2, y + h - 38, iw - iw // 2, fg if v["kind"] != "ok" else disp.FG_DIM):
            yield
    elif st.pop("more", None):
        st.pop("foot", None)
    if slot(d, st, "foot", foot, ix, y + h - 38, fw, fcol):
        yield


# ---------------------------------------------------------------------
# Tile: home AI (ai_widget.py; address and language: page System)
# ---------------------------------------------------------------------
def _ai_model(cfg):
    """-> (title, colour, level, headline, text, foot line)"""
    t = ai_widget.texts(cfg)
    v = ai_widget.view(cfg)
    kind = v["kind"]
    if kind == "nourl":
        return t["title"], disp.FG_FAINT, "--", "", "No address set (web UI, page Dashboards)", ""
    if kind == "wait":
        return t["title"], disp.FG_FAINT, "--", "", t["wait"], ""
    if kind == "error":
        return t["title"], disp.ALERT_RED, "--", t["error"], ai_widget.to_ascii(v.get("error")), ""
    dd = v["data"]
    lvl = v.get("level")
    age = ai_widget.ago(v.get("age_s"), cfg)
    if kind == "stale":
        return t["title"], disp.AMBER, t["stale"], dd["headline"], dd["summary"], age
    src = dd["summary_source"]
    foot = " | ".join(p for p in ((t["source"].get(src) or ai_widget.to_ascii(src)) if src else "", age) if p)
    return (t["title"], ai_widget.COLORS.get(lvl, disp.FG_FAINT), dd["status_text"] or ai_widget.level_text(cfg, lvl),
            dd["headline"], dd["summary"], foot)


def draw_ai(d, bx, opt, cfg, st):
    x, y, w, h = bx
    title, col, label, head, text, foot = _ai_model(cfg)
    ix, iw = x + 28, w - 48
    if st.get("col") != col:                             # colour of the light as a bar on the left
        st["col"] = col
        d.round_rect(x, y + 14, x + 6, y + h - 14, 3, col)
        yield
    if slot(d, st, "title", title.upper(), ix, y + 14, iw, disp.ACCENT):
        yield
    lsize = d.fit_size(label, "large", iw)
    if st.get("lsize") != lsize:
        st["lsize"], st["label"] = lsize, None
        d.clear_rect(ix, y + 48, iw, _LINE["large"], gfx.CARD)
    if slot(d, st, "label", label, ix, y + 48, iw, col, lsize, lh=_LINE["large"]):
        yield
    fy = y + h - 38
    if h < 2 * CELL_H:                                   # flat: headline (otherwise the text) in one line
        if slot(d, st, "head", head or text, ix, y + 106, iw, disp.FG_DIM):
            yield
    elif st.get("body") != (head, text):
        st["body"] = (head, text)
        yy = y + 116
        for y0 in range(yy, fy, 80):                     # clear in strips
            d.clear_rect(ix, y0, iw, min(80, fy - y0), gfx.CARD)
            yield
        for ln in gfx.wrap(d, head, "medium", iw, 2):
            d.text(ln, ix, yy, disp.FG, size="medium", bg=gfx.CARD)
            yy += 48
            yield
        yy += 8 if head else 0
        n = (fy - 8 - yy) // 32
        lines = gfx.wrap(d, text, "small", iw, n) if n > 0 else ()
        yield
        for ln in lines:
            d.text(ln, ix, yy, disp.FG_DIM, size="small", bg=gfx.CARD)
            yy += 32
            yield
    if slot(d, st, "foot", foot, ix, fy, iw, disp.FG_FAINT):
        yield


# type -> title (web interface, English), drawing function, size when added, settings with defaults and
# labels (English) for the editor; source = page where the source is set ("ai": field in the editor)
TYPES = {
    "clock": {"title": "Clock", "draw": draw_clock, "size": (2, 1), "opts": {"seconds": True},
              "labels": {"seconds": "Show seconds"}},
    "sensor": {"title": "Room sensor", "draw": draw_sensor, "size": (2, 2), "opts": {"station": 1},
               "labels": {"station": "Station"}, "choices": {"station": (1, 2)}, "source": "/sensor"},
    "ai": {"title": "Home AI", "draw": draw_ai, "size": (2, 2), "opts": {}, "source": "ai"},
}


def catalog():
    """Tile types for the web interface (without functions)."""
    return [{"type": k, "title": v["title"], "size": v.get("size", (1, 1)), "opts": dict(v["opts"]),
             "labels": v.get("labels", {}), "choices": v.get("choices", {}), "long": v.get("long", {}), "source": v.get("source", "")} for k, v in sorted(TYPES.items())]


# ---------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------
def _whole(tile, key, lo, hi, what):
    v = tile.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError("{}: {} must be a whole number {}-{}".format(what, key, lo, hi))
    return v


def _check_opts(kind, opt, what):
    if opt is None:
        opt = {}
    if not isinstance(opt, dict):
        raise ValueError("{}: options must be an object".format(what))
    out = {}
    for k, dflt in TYPES[kind]["opts"].items():
        v = opt.get(k, dflt)
        if type(v) is not type(dflt):
            raise ValueError("{}: option {} has the wrong type".format(what, k))
        if k in TYPES[kind].get("choices", {}) and v not in TYPES[kind]["choices"][k]:
            raise ValueError("{}: option {} is out of range".format(what, k))
        out[k] = v.strip()[:TYPES[kind].get("long", {}).get(k, STR_MAX)] if isinstance(v, str) else v
    return out


def check_boards(boards):
    """Check the dashboards -> cleaned copy (unknown keys are dropped). Raises ValueError."""
    if not isinstance(boards, list) or not 1 <= len(boards) <= MAX_BOARDS:
        raise ValueError("dashboards: a list with 1-{} entries is needed".format(MAX_BOARDS))
    out = []
    for n, b in enumerate(boards):
        if not isinstance(b, dict) or not isinstance(b.get("tiles", []), list):
            raise ValueError("dashboard {}: object with tiles expected".format(n + 1))
        name = str(b.get("name") or "").strip()[:NAME_MAX].strip() or "Home {}".format(n + 1)
        used = set()
        lst = []
        for i, t in enumerate(b.get("tiles", [])):
            what = "dashboard {}, tile {}".format(n + 1, i + 1)
            if not isinstance(t, dict) or t.get("type") not in TYPES:
                raise ValueError("{}: unknown tile type".format(what))
            x, y = _whole(t, "x", 0, COLS - 1, what), _whole(t, "y", 0, ROWS - 1, what)
            w, h = _whole(t, "w", 1, COLS, what), _whole(t, "h", 1, ROWS, what)
            if x + w > COLS or y + h > ROWS:
                raise ValueError("{}: does not fit into the {} x {} grid".format(what, COLS, ROWS))
            for cx in range(x, x + w):
                for cy in range(y, y + h):
                    if (cx, cy) in used:
                        raise ValueError("{}: overlaps another tile".format(what))
                    used.add((cx, cy))
            lst.append({"type": t["type"], "x": x, "y": y, "w": w, "h": h,
                        "opt": _check_opts(t["type"], t.get("opt"), what)})
        out.append({"name": name, "tiles": lst})
    return out


# ---------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------
_ST = {"board": None, "tiles": []}        # dashboard drawn last: one state per tile


def draw_board(d, index, board, cfg, y0, full=True):
    """Draw a dashboard (generator). full=False: only changed values. An error in a tile is shown
    in that tile, the others go on."""
    lst = board["tiles"]
    if full or _ST["board"] != index or len(_ST["tiles"]) != len(lst):
        _ST["board"], _ST["tiles"] = index, [{} for _ in lst]
    if not lst:
        if full:
            d.text_centered("No tiles on this dashboard yet", 640, y0 + 270, disp.FG_DIM, size="small", bg=disp.BLACK)
        return
    states = _ST["tiles"]                 # own reference: a change of the page replaces the list
    for i, t in enumerate(lst):
        st = states[i]
        if st.get("error"):
            continue
        bx = box(t, y0)
        x, y, w, h = bx
        if not st.get("card"):
            f = TYPES[t["type"]].get("card")
            d.round_rect(x, y, x + w, y + h, 16, f(cfg) if f else gfx.CARD)
            st["card"] = True
            yield
        yield from _draw_tile(d, t, bx, cfg, st)


def _draw_tile(d, t, bx, cfg, st):
    x, y, w, h = bx
    try:
        yield from TYPES[t["type"]]["draw"](d, bx, t["opt"], cfg, st)
    except Exception as e:
        if getattr(d, "raise_errors", False):
            raise
        st["error"] = True
        print("tile", t["type"], repr(e))
        d.round_rect(x, y, x + w, y + h, 16, gfx.CARD)
        d.text(gfx.fit(d, "Tile error: " + t["type"], "small", w - 40), x + 20, y + 20, disp.ALERT_RED,
               size="small", bg=gfx.CARD)
        d.text(gfx.fit(d, ai_widget.to_ascii(e), "small", w - 40), x + 20, y + 56, disp.FG_DIM,
               size="small", bg=gfx.CARD)
        yield


def live_ms(board):
    """ms until the next picture of the tiles that move, 0 = there are none"""
    out = 0
    for t in board["tiles"]:
        f = TYPES[t["type"]].get("live")
        if f:
            out = min(out or 60000, f())
    return out


def draw_live(d, index, board, cfg, y0):
    """Only the tiles that move (generator); nothing before draw_board has built the page"""
    if _ST["board"] != index or len(_ST["tiles"]) != len(board["tiles"]):
        return
    for t, st in zip(board["tiles"], _ST["tiles"]):
        if TYPES[t["type"]].get("live") and st.get("card") and not st.get("error"):
            yield from _draw_tile(d, t, box(t, y0), cfg, st)


def touch_board(index, board, cfg, y0, x, y):
    if _ST["board"] != index:
        return False
    for t, st in zip(board["tiles"], _ST["tiles"]):
        bx, by, bw, bh = box(t, y0)
        if bx <= x < bx + bw and by <= y < by + bh:
            f = TYPES[t["type"]].get("touch")
            return bool(f and not st.get("error") and f(x, y, cfg, st))
    return False


def shows_seconds(board):
    for t in board["tiles"]:
        f = TYPES[t["type"]].get("ticks")
        if f() if f else (t["type"] == "clock" and t["opt"].get("seconds", True)):
            return True
    return False
