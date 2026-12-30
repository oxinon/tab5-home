"""
Pages of the Tab5 (1280x720): frame, system pages and distribution to the application.

Layout:
  0 .. TOP          status bar: name, page, LAN, battery, time (drawn again only on changes)
  TOP .. NAV_Y      content of the page
  NAV_Y .. HEIGHT   navigation: one touch field per page

Pages (active_screens):
  clock        clock with logo, start page
  ...          pages of the application (app_screens.ORDER)
  system       network on the left (LAN, WiFi, HTTPS, clock/NTP), device on the right (firmware, running time,
               memory, delay of the loop, battery, login), address of the web interface at the bottom

draw_gen(d, name, cfg, full) draws the content in pieces (generator; full=False = only refresh values
without clearing), touch(name, x, y, cfg) passes a touch to the page.
Texts on the device: English (fonts of the firmware are ASCII only).
"""

import auth
import display as disp
import eth
import gfx
import hal
import perf
import live_state
import ntp_clock
import timers
import app
import ai_widget
import app_info
import app_screens

try:
    import logo as logo_mod
except Exception:  # pragma: no cover
    logo_mod = None

W, H = 1280, 720
TOP = 64                 # height of the status bar
BAR_TEXT, BAR_CHIP = 18, 12     # status bar: y of texts and chips, so that their middle is the one of the symbols
NAV_H = 84
NAV_Y = H - NAV_H        # 636
CONTENT_H = NAV_Y - TOP  # 572
CLEAR_STRIPS = 4         # clear the content in 4 strips (~5 ms each instead of 25 ms in one go)
# Position of the clock (also for the logo preview of the web interface, /api/logo)
CLOCK = {"zone_y0": TOP, "time_px": 144, "time_y": 296, "date_px": 40, "date_y": 470}

SYSTEM_TAIL = ("system",)
TITLES = {"clock": "Clock", "system": "System"}


def active_screens():
    """Pages in the order of the navigation."""
    return ["clock"] + list(app_screens.ORDER) + list(SYSTEM_TAIL)


def shows_seconds(name, cfg):
    """Does the page show seconds? Then main.py refreshes it every second."""
    if name == "clock":
        return bool((cfg.get("general") or {}).get("show_seconds", True))
    return name not in SYSTEM_TAIL and app_screens.shows_seconds(name)


def title(name):
    return TITLES.get(name) or getattr(app_screens, "TITLES", {}).get(name) or name.title()


# ---------------------------------------------------------------------
# Status bar
# ---------------------------------------------------------------------
_BAR = {"key": None}


def wifi_state(net):
    """State for the WiFi symbol: 'sta' (connected), 'wait' (station connects again), 'ap' or 'off'."""
    mode = net.get("mode")
    if mode == "sta":
        return "sta" if net.get("sta_ok") and net.get("ip") else "wait"
    if mode == "ap" or net.get("fallback"):
        return "ap"
    return "off"


def lan_state():
    """State for the LAN symbol: 'up' (IP), 'link' (cable, no IP) or 'off';
    None without LAN module (not found at the start) or LAN switched off -> no symbol."""
    return eth.lan_state()


# Symbols of the status bar,
# pixels without magnification, (x, y) = upper left.
def battery_icon(d, x, y, level, charging):
    """Battery 32x16 with fill level; flash while charging."""
    d.rect(x, y, 30, 16, disp.FG_DIM)
    d.rect(x + 30, y + 5, 3, 6, disp.FG_DIM, fill=True)
    if level is None:
        d.text_centered("?", x + 15, y - 1, disp.FG_DIM, size="small")
        return
    col = disp.UP if level > 50 else (disp.AMBER if level > 20 else disp.ALERT_RED)
    w = max(1, 26 * min(100, max(0, level)) // 100)
    d.rect(x + 2, y + 2, w, 12, col, fill=True)
    if charging:
        d.triangle(x + 17, y + 1, x + 10, y + 9, x + 15, y + 9, disp.INK)
        d.triangle(x + 13, y + 15, x + 20, y + 7, x + 15, y + 7, disp.INK)


def wifi_icon(d, x, y, state):
    """WiFi arcs 26x20. state: 'sta' green | 'wait' yellow (the Tab5 is reconnecting) | 'ap' | 'off'."""
    col = disp.UP if state == "sta" else (disp.AMBER if state == "wait" else
                                          (disp.ACCENT if state == "ap" else disp.FG_FAINT))
    cx, cy = x + 13, y + 19
    d.circle_fill(cx, cy - 2, 3, col)
    for r0, r1 in ((8, 11), (15, 18)):
        d.arc(cx, cy, r0, r1, 225, 315, col)
    if state == "off":
        d.line(x + 2, y + 2, x + 24, y + 20, disp.ALERT_RED)


def lan_icon(d, x, y, state):
    """Network socket 24x18. state: 'up' (IP) | 'link' (cable, no IP) | 'off'."""
    col = disp.UP if state == "up" else (disp.AMBER if state == "link" else disp.FG_FAINT)
    d.rect(x, y + 4, 24, 14, col, fill=True)
    d.rect(x + 6, y, 12, 5, col, fill=True)
    for i in range(4):
        d.rect(x + 4 + i * 5, y + 7, 2, 5, disp.INK, fill=True)
    if state == "off":
        d.line(x, y, x + 24, y + 18, disp.ALERT_RED)


_CHG = [None, False]        # ticks_ms of the last request, charging (ask the PMIC at most every 10 s)


def _charging():
    now = hal.ticks_ms()
    if _CHG[0] is None or hal.ticks_diff(now, _CHG[0]) >= 10000:
        _CHG[0] = now
        _CHG[1] = hal.charging()
    return _CHG[1]


def status_bar(d, cfg, name, force=False):
    """Draw the status bar if something has changed (or force). -> True = drawn."""
    general = cfg.get("general") or {}
    lt, _dst = ntp_clock.local_time(cfg)
    hh, mm = lt[3], lt[4]
    if not general.get("hour24", True):
        hh = hh % 12 or 12
    clock = "{:02d}:{:02d}".format(hh, mm) if ntp_clock.is_synced() else "--:--"
    f, w = app.alarm_counts()
    lan = lan_state()
    bat = hal.battery()[0]
    chg = _charging() if bat is not None else False
    wifi = wifi_state(live_state.STATE.get("net") or {})
    key = (name, clock, f, w, lan, bat, chg, wifi, disp.themed(disp.BLACK))
    if key == _BAR["key"] and not force:
        return False
    _BAR["key"] = key
    d.clear_rect(0, 0, W, TOP - 2)
    d.text(app_info.TITLE, 28, BAR_TEXT, disp.ACCENT, size="small", bg=disp.BLACK)
    x = 28 + d.text_width(app_info.TITLE, "small") + 20
    site = general.get("name") or ""
    d.text((site + "  /  " if site else "") + title(name), x, BAR_TEXT, disp.FG_DIM, size="small", bg=disp.BLACK)
    # right: time, then from the right battery with percent, WiFi, LAN
    xr = W - 28
    d.text_right(clock, xr, BAR_TEXT, disp.FG, size="small", bg=disp.BLACK)
    xr -= d.text_width("00:00", "small") + 32  # fixed widths: the symbols stay where they are when the numbers change
    yc = (TOP - 2) // 2                        # middle of the bar; symbols around the middle
    xr -= d.text_width("100%", "small")
    if bat is not None:
        d.text("{}%".format(bat), xr, BAR_TEXT, disp.FG_DIM, size="small", bg=disp.BLACK)
    xr -= 6 + 34
    battery_icon(d, xr, yc - 8, bat, chg)
    xr -= 40
    wifi_icon(d, xr, yc - 11, wifi)
    if wifi == "ap":
        d.text_right("AP", xr - 8, BAR_TEXT, disp.ACCENT, size="small", bg=disp.BLACK)
        xr -= 8 + d.text_width("AP", "small")
    if lan is not None:
        xr -= 38
        lan_icon(d, xr, yc - 9, lan)
    xr -= 32
    # alarms
    if f or w:
        parts = []
        if f:
            parts.append("{} fault{}".format(f, "s" if f != 1 else ""))
        if w:
            parts.append("{} warning{}".format(w, "s" if w != 1 else ""))
        gfx.chip(d, xr, BAR_CHIP, " / ".join(parts), disp.ALERT_RED if f else disp.AMBER)
    d.hline(0, TOP - 1, W, disp.ACCENT_DIM)
    return True


# ---------------------------------------------------------------------
# Navigation at the bottom
# ---------------------------------------------------------------------
def _tabs():
    names = active_screens()
    n = len(names)
    tw = (W - 16) // n
    return [(nm, (8 + i * tw + 4, NAV_Y + 10, tw - 8, NAV_H - 18)) for i, nm in enumerate(names)]


def nav_bar(d, active):
    """Draw the navigation (at every change of the page, ~10-20 ms)."""
    d.clear_rect(0, NAV_Y, W, NAV_H)
    d.hline(0, NAV_Y, W, disp.FG_FAINT)
    # button area in a colour of its own (role "button"), text in the text colour; the active page
    # in the accent colour with dark text
    for nm, box in _tabs():
        x, y, w, h = box
        label = _fit(d, title(nm), "small", w - 16)
        if nm == active:
            d.round_rect(x, y, x + w, y + h, 12, disp.ACCENT)
            d.text_middle(label, x + w // 2, y + h // 2, gfx.ink(disp.ACCENT), size="small")
        else:
            d.round_rect(x, y, x + w, y + h, 12, disp.BUTTON)
            d.text_middle(label, x + w // 2, y + h // 2, disp.FG, size="small")


def on_nav(name):
    """Page chosen in the navigation: the application may close its sub-pages."""
    f = getattr(app_screens, "on_nav", None)
    if f is not None:
        f(name)


def nav_hit(x, y):
    """Name of the page under the touch point in the navigation or None."""
    if y < NAV_Y:
        return None
    for nm, box in _tabs():
        if gfx.hit(box, x, y, pad=4):
            return nm
    return None


# ---------------------------------------------------------------------
# Clock with logo (start page)
# ---------------------------------------------------------------------
_tab_widths, _tab_sum, _draw_tabular = gfx.tab_widths, gfx.tab_sum, gfx.draw_tabular
_wrap, _fit = gfx.wrap, gfx.fit
WEEKDAYS = gfx.WEEKDAYS

def _clock(d, cfg, full):
    if ai_widget.clock_split(cfg):
        yield from _clock_split(d, cfg, full)
    else:
        yield from _clock_full(d, cfg, full)


# ---- Clock page split: logo and time on the left, AI light and AI text on the right (ai_widget.py) ----
CARD, CARD_LINE = gfx.CARD, gfx.CARD_LINE
BASE72 = 43               # baseline of the font "DejaVu72" below its upper edge: on the Tab5 it is in fact
                          # Montserrat 48 (font table of UIFlow2, line_height 52 - base_line 9); the digits sit on it
SEC_DY = 62               # seconds (72 px) this far below the upper edge of the large time
LEFT_BG = disp.BLACK      # left tile (logo + time): background of the colour scheme
HOUSING = 0x0E0F12        # housing of the light
AI_COLORS = ai_widget.COLORS
SPLIT = {"lx": 24, "lw": 600, "rx": 648, "rw": 608, "y0": TOP + 16, "y1": NAV_Y - 16,
         "logo_h": 150, "sh": 236}
_RIGHT = {"sig": None, "lamp": None}
_TIME = {"hm": None, "sec": None}       # drawn last: only what has changed is drawn again (144 px digits ~15 ms each)


def _mix(c, f):
    """Colour c mixed onto the tile with the share f (off = dark glass)."""
    out = 0
    for sh in (16, 8, 0):
        a, b = (c >> sh) & 255, (CARD >> sh) & 255
        out |= int(b + (a - b) * f) << sh
    return out


def _clock_split(d, cfg, full):
    S = SPLIT
    lx, lw, y0, y1 = S["lx"], S["lw"], S["y0"], S["y1"]
    cx = lx + lw // 2
    clk = (cfg.get("widgets") or {}).get("clock") or {}
    inf = logo_mod.info_cached() if (logo_mod is not None and clk.get("show_logo", True)) else None
    time_y = y0 + 210 if inf else y0 + 150
    if full:
        _RIGHT["sig"] = _RIGHT["lamp"] = None
        _TIME["hm"] = _TIME["sec"] = None
        # left tile with a black ground and a fine frame: the firmware draws the logo (on black)
        # directly -- on a grey ground Python would have to convert every picture first (800x180: seconds)
        d.round_rect(lx + 2, y0 + 2, lx + lw - 2, y1 - 2, 14, LEFT_BG)
        yield
        d.round_frame(lx, y0, lx + lw, y1, 16, CARD_LINE)       # only the frame (filling the area: +17 ms)
        yield
        if inf:
            k = min(1.0, (lw - 40) / inf["w"], S["logo_h"] / inf["h"])
            w_, h_ = int(inf["w"] * k), int(inf["h"] * k)
            yield from logo_mod.blend_steps(inf, disp.themed(LEFT_BG))   # colour scheme: one line per step
            logo_mod.draw(d.target, lx + (lw - w_) // 2, y0 + 16 + (S["logo_h"] - h_) // 2,
                          clk.get("logo_mode", "auto"), inf, bg=disp.themed(LEFT_BG), scale=k)
            yield
            d.hline(lx + 40, y0 + 186, lw - 80, CARD_LINE)
            yield
    # time: HH:MM large, seconds smaller next to it
    general = cfg.get("general") or {}
    lt, dst = ntp_clock.local_time(cfg)
    year, month, mday, hour, minute, second, weekday = lt[:7]
    ampm = ""
    hh = hour
    if not general.get("hour24", True):
        ampm = "AM" if hour < 12 else "PM"
        hh = hour % 12 or 12
    hm = "{:02d}:{:02d}".format(hh, minute)
    sec = ":{:02d}".format(second) if general.get("show_seconds", True) else ""
    tw = _tab_sum(d, hm, "huge")
    sw = _tab_sum(d, sec, "large") if sec else 0
    x0 = cx - (tw + sw) // 2
    # HH:MM and seconds on one baseline: HH:MM scaled twice (baseline 2 * BASE72 below the
    # upper edge), seconds once and SEC_DY lower -> HH:MM down by SEC_DY - BASE72
    hm_y = time_y + SEC_DY - BASE72
    if hm != _TIME["hm"] or bool(sec) != bool(_TIME["sec"]):
        old = _TIME["hm"]
        if old is None or len(old) != len(hm) or bool(sec) != bool(_TIME["sec"]):
            if old is not None:
                d.clear_rect(lx + 16, time_y, lw - 32, 150, LEFT_BG)
            _draw_tabular(d, hm, x0 + tw // 2, hm_y, disp.FG, "huge", bg=LEFT_BG)
            yield
        else:
            # only the changed digits (fixed boxes -> same positions)
            ws = _tab_widths(d, hm, "huge")
            x = x0
            for i, ch in enumerate(hm):
                if ch != old[i]:
                    _draw_tabular(d, ch, x + ws[i] // 2, hm_y, disp.FG, "huge", bg=LEFT_BG)
                    yield
                x += ws[i]
        _TIME["hm"] = hm
        _TIME["sec"] = None
    if sec and sec != _TIME["sec"]:
        _draw_tabular(d, sec, x0 + tw + sw // 2, time_y + SEC_DY, disp.FG_DIM, "large", bg=LEFT_BG)
        _TIME["sec"] = sec
    _TIME["sec"] = sec
    yield
    if full or (hour == 0 and minute == 0 and second < 2):
        dy = time_y + 168
        d.clear_rect(lx + 16, dy, lw - 32, y1 - dy - 8, LEFT_BG)
        if ampm:
            d.text_centered(ampm, cx, dy - 12, disp.FG_DIM, size="small", bg=LEFT_BG)
            dy += 20
        d.text_centered("{}, {:02d}.{:02d}.{:04d}".format(WEEKDAYS[weekday % 7], mday, month, year), cx, dy,
                        disp.FG_DIM, size="medium", bg=LEFT_BG)
        if not ntp_clock.is_synced():
            d.text_centered("Time not set - open the web UI or use NTP", cx, dy + 60, disp.ALERT_RED,
                            size="small", bg=LEFT_BG)
        elif dst:
            d.text_centered("Daylight Saving Time", cx, dy + 60, disp.ACCENT, size="small", bg=LEFT_BG)
        yield
    yield from _clock_right(d, cfg, full)


def _right_model(cfg):
    """What is on the right: AI source or (without an address) the state of the device. -> dict"""
    t = ai_widget.texts(cfg)
    v = ai_widget.view(cfg)
    kind = v["kind"]
    if kind == "nourl":
        st, text = app.state()
        lvl = {"ok": 0, "info": 1, "warn": 2, "bad": 3}.get(st, 1)
        f, w = app.alarm_counts()                   # active alarms set the level
        if f:
            lvl = 3
        elif w and lvl < 2:
            lvl = 2
        items = []
        for a in app.alarm_list()[:6]:
            items.append(ai_widget.to_ascii("{} {}: {}".format(a.get("dev_code") or "", a.get("dev_name") or "",
                                                               a.get("text") or a.get("id") or "")))
        return {"title": t["own"], "level": lvl, "label": t["own_levels"][lvl], "info": text,
                "sub": "", "headline": text,
                "lines": items or [t["no_alarms"]], "meta": t["own"], "accent_meta": False, "grey": False}
    if kind in ("wait", "error"):
        return {"title": t["title"], "level": None, "label": t["error"] if kind == "error" else t["wait"],
                "info": "", "sub": ai_widget.url(cfg)[7:].split("/", 1)[0], "headline": "",
                "lines": [v.get("error") or ""] if kind == "error" else [], "meta": "", "accent_meta": False,
                "grey": True}
    dd = v.get("data") or {}
    stale = kind == "stale"
    lvl = dd.get("level")
    hv = dd.get("health")
    src = dd.get("summary_source")
    meta = " | ".join(p for p in ((t["source"].get(src) or src) if src else "",
                                   ai_widget.ago(dd.get("summary_age_s"), cfg)) if p)
    sub = ((t["stale"] + " - ") if stale else "") + ai_widget.ago(v.get("age_s"), cfg)
    if dd.get("rack") and not stale:
        sub = dd["rack"] + " | " + sub
    return {"title": t["title"], "level": None if stale else lvl,
            "label": dd.get("status_text") or ai_widget.level_text(cfg, lvl),
            "info": "Health {:.0f} %".format(hv) if hv is not None else "", "sub": sub,
            "headline": dd.get("headline") or "", "lines": [dd.get("summary") or ""], "meta": meta,
            "accent_meta": src in ("ki", "ki-analyse") and not stale, "grey": stale or lvl is None}


_RM = [None, None, None, None]     # AI version, state of the application, 5 s step, model


def _right_model_cached(cfg):
    """_right_model builds dicts, lists and texts: only again if the AI data or the state of the
    application change, otherwise at most every 5 s (ages)."""
    r = _RM
    v, st, tb = ai_widget.STATE["version"], app.state(), hal.ticks_ms() // 5000
    if r[3] is None or r[0] != v or r[1] != st or r[2] != tb:
        r[0], r[1], r[2] = v, st, tb
        r[3] = _right_model(cfg)
    return r[3]


def _clock_right(d, cfg, full):
    S = SPLIT
    rx, rw, y0, y1, sh = S["rx"], S["rw"], S["y0"], S["y1"], S["sh"]
    if full:
        _RM[3] = None                     # page changed: build the model again
    m = _right_model_cached(cfg)
    lvl = m["level"]
    col = disp.FG_FAINT if (m["grey"] or lvl is None) else AI_COLORS.get(lvl, disp.FG_FAINT)
    pulse = (lvl == 3) and (hal.ticks_ms() % 1000) < 550
    if _RIGHT.get("m") is not m:          # new model: compare the signature (otherwise unchanged, without a tuple)
        _RIGHT["m"] = m
        sig = (m["title"], lvl, m["label"], m["info"], m["sub"], m["headline"], tuple(m["lines"]), m["meta"],
               m["grey"])
    else:
        sig = _RIGHT["sig"]
    if sig != _RIGHT["sig"]:
        _RIGHT["sig"] = sig
        # ---- Status tile: light on the left, level + health on the right
        d.round_rect(rx, y0, rx + rw, y0 + sh, 16, CARD)
        if lvl is not None and not m["grey"]:
            d.round_rect(rx, y0 + 14, rx + 6, y0 + sh - 14, 3, col)
        hx, hw = rx + 28, 84
        d.round_rect(hx, y0 + 16, hx + hw, y0 + sh - 16, 22, HOUSING)
        _RIGHT["lamp"] = None
        yield
        tx = hx + hw + 32
        tmax = rx + rw - tx - 24
        d.text(_fit(d, m["title"].upper(), "small", tmax), tx, y0 + 24, disp.ACCENT, size="small", bg=CARD)
        yield
        d.text(_fit(d, m["label"], d.fit_size(m["label"], "large", tmax), tmax), tx, y0 + 64, col,
               size=d.fit_size(m["label"], "large", tmax), bg=CARD)
        yield
        if m["info"]:
            d.text(_fit(d, m["info"], "medium", tmax), tx, y0 + 146, disp.FG_DIM, size="medium", bg=CARD)
            yield
        if m["sub"]:
            d.text(_fit(d, m["sub"], "small", tmax), tx, y0 + 196, disp.AMBER if m["grey"] and m["meta"] else
                   disp.FG_FAINT, size="small", bg=CARD)
        yield
        # ---- Text tile
        by = y0 + sh + 16
        d.round_rect(rx, by, rx + rw, y1, 16, CARD)
        yield
        iw = rw - 56
        y = by + 22
        fg = disp.FG_FAINT if m["grey"] else disp.FG
        for ln in _wrap(d, m["headline"], "medium", iw, 2):
            yield
            d.text(ln, rx + 28, y, fg, size="medium", bg=CARD)
            y += 48
        if m["headline"]:
            y += 8
        meta_y = y1 - 46
        n = max(0, (meta_y - 8 - y) // 32)
        out = []
        for para in m["lines"]:
            yield                                   # wrapping measures word by word: one step per paragraph
            out += _wrap(d, para, "small", iw, max(1, n - len(out)))
            if len(out) >= n:
                break
        for ln in out[:n]:
            yield
            d.text(ln, rx + 28, y, disp.FG_FAINT if m["grey"] else disp.FG_DIM, size="small", bg=CARD)
            y += 32
        yield
        if m["meta"]:
            d.text(_fit(d, m["meta"], "small", iw), rx + 28, meta_y,
                   disp.ACCENT if m["accent_meta"] else disp.FG_FAINT, size="small", bg=CARD)
            yield
    # ---- lights (flash when critical: only the light again, every second)
    lamp = (lvl if not m["grey"] else None, pulse)
    if lamp != _RIGHT["lamp"]:
        _RIGHT["lamp"] = lamp
        hx, hw = rx + 28, 84
        cxl = hx + hw // 2
        top, bot = y0 + 16, y0 + sh - 16
        step = (bot - top) / 3.0
        lit = {0: 2, 1: 1, 2: 0, 3: 0}.get(lamp[0])
        r = 26
        for i, base in enumerate((AI_COLORS[3], AI_COLORS[1], AI_COLORS[0])):
            cy = int(top + step * (i + 0.5))
            d.circle_fill(cxl, cy, r + 6, HOUSING)
            if i == lit:
                c = base if (lamp[0] != 3 or not pulse) else _mix(base, 0.45)
                d.circle_fill(cxl, cy, r + 5, _mix(c, 0.3))
                d.circle_fill(cxl, cy, r, c)
            else:
                d.circle_fill(cxl, cy, r, _mix(base, 0.16))
            yield
        yield


def _clock_full(d, cfg, full):
    cx = W // 2
    general = cfg.get("general") or {}
    clk = (cfg.get("widgets") or {}).get("clock") or {}
    if full and logo_mod is not None and clk.get("show_logo", True):
        # info_cached(): logo.info() (os.stat + open) is expensive -- read again only on changes
        inf = logo_mod.info_cached()
        if inf:
            x, y = logo_mod.position(inf, W)
            yield from logo_mod.blend_steps(inf, disp.themed(disp.BLACK))
            logo_mod.draw(d.target, x, y, clk.get("logo_mode", "auto"), inf, bg=disp.themed(disp.BLACK))
        yield
    lt, dst = ntp_clock.local_time(cfg)
    year, month, mday, hour, minute, second, weekday = lt[:7]
    ampm = ""
    hh = hour
    if not general.get("hour24", True):
        ampm = "AM" if hour < 12 else "PM"
        hh = hour % 12 or 12
    if general.get("show_seconds", True):
        ts = "{:02d}:{:02d}:{:02d}".format(hh, minute, second)
    else:
        ts = "{:02d}:{:02d}".format(hh, minute)
    _draw_tabular(d, ts, cx, CLOCK["time_y"], disp.FG, CLOCK["time_px"])
    if ampm:
        d.text(ampm, W - 200, CLOCK["time_y"] + 20, disp.FG_DIM, size="medium", bg=disp.BLACK)
    yield
    ds = "{}, {:02d}.{:02d}.{:04d}".format(WEEKDAYS[weekday % 7], mday, month, year)
    if full or (hour, minute, second) < (0, 0, 2):
        d.clear_rect(0, CLOCK["date_y"], W, 110)
        d.text_centered(ds, cx, CLOCK["date_y"], disp.FG_DIM, size="medium", bg=disp.BLACK)
        if not ntp_clock.is_synced():
            d.text_centered("Time not set - open the web UI or use NTP", cx, CLOCK["date_y"] + 64,
                            disp.ALERT_RED, size="small", bg=disp.BLACK)
        elif dst:
            d.text_centered("Daylight Saving Time", cx, CLOCK["date_y"] + 64, disp.ACCENT, size="small",
                            bg=disp.BLACK)


# ---------------------------------------------------------------------
# Network
# ---------------------------------------------------------------------
def _scheme():
    try:
        import webserver
        return "https" if webserver.HTTPS.get("active") else "http"
    except Exception:
        return "http"


C1, C2, CW = 40, 680, 560     # two columns for kv()


# ---------------------------------------------------------------------
# Device
# ---------------------------------------------------------------------
def _uptime_txt(s):
    if s < 3600:
        return "{} min".format(s // 60)
    if s < 172800:
        return "{:.1f} h".format(s / 3600.0)
    return "{} days".format(s // 86400)


def _system(d, cfg, full):
    """Network (left) and device (right) on one page, address of the web interface at the bottom."""
    net = live_state.STATE.get("net") or {}
    if full:
        gfx.header(d, TOP, "System", "v" + app_info.fw_version(), disp.FG_FAINT)
    yield
    y = TOP + 88
    L = gfx.LINE
    li = eth.info()
    lan = li.get("ip")
    gfx.kv(d, C1, y, "LAN", lan or (li.get("msg") or "-"), CW, disp.UP if lan else disp.AMBER)
    gfx.kv(d, C1, y + L, "Netmask", li.get("netmask") or "-", CW)
    gfx.kv(d, C1, y + 2 * L, "Gateway", li.get("gateway") or "-", CW)
    gfx.kv(d, C1, y + 3 * L, "DNS", li.get("dns") or "-", CW)
    gfx.kv(d, C1, y + 4 * L, "Address", "static" if li.get("static") else "DHCP", CW)
    yield
    mode = net.get("mode")
    if mode == "sta":
        wifi, col = "{} ({})".format(net.get("ip") or "-", net.get("ssid") or ""), None
    elif mode == "ap":
        wifi = "AP {} ({})".format(net.get("ip") or "-", net.get("ssid") or "")
        col = disp.AMBER if net.get("fallback") else None
    else:
        wifi, col = "off", disp.FG_DIM
    gfx.kv(d, C1, y + 5 * L, "WiFi", wifi, CW, col)
    sch = _scheme()
    gfx.kv(d, C1, y + 6 * L, "HTTPS", "on" if sch == "https" else "off", CW,
           disp.UP if sch == "https" else disp.AMBER)
    src = ntp_clock.source() or "not set"
    gfx.kv(d, C1, y + 7 * L, "Clock", "{}{}".format(src, " (NTP ok)" if ntp_clock.ntp_ok() else ""), CW,
           disp.UP if ntp_clock.ntp_ok() else (disp.FG if ntp_clock.is_synced() else disp.ALERT_RED))
    gfx.kv(d, C1, y + 8 * L, "NTP server", ntp_clock.server(cfg), CW)
    yield
    gfx.kv(d, C2, y, "Firmware", hal.firmware_name().replace(" with ESP32P4", ""), CW)
    gfx.kv(d, C2, y + L, "Host name", hal.hostname(), CW)
    gfx.kv(d, C2, y + 2 * L, "Network sockets", "56 (tab5-firmware)" if hal.IS_BMS_FW else "10 (UIFlow2)", CW,
           None if hal.IS_BMS_FW else disp.AMBER)
    gfx.kv(d, C2, y + 3 * L, "Running for", _uptime_txt(live_state.uptime_s()), CW)
    mf = hal.mem_free()
    gfx.kv(d, C2, y + 4 * L, "Free RAM", "{} KB".format(mf // 1024) if mf is not None else "-", CW)
    yield
    try:
        p = perf.summary()
        gfx.kv(d, C2, y + 5 * L, "Loop lag avg / max", "{:.1f} / {} ms".format(p["lag_avg_ms"], p["lag_max_ms"]),
               CW, disp.AMBER if p["lag_max_ms"] > 200 else None)
    except Exception:
        pass
    pct, volt = hal.battery()
    gfx.kv(d, C2, y + 6 * L, "Battery", "{} % ({:.2f} V)".format(pct, volt) if pct is not None and volt
           else "-", CW)
    pw = auth.initial_password()
    if pw:
        gfx.kv(d, C2, y + 7 * L, "Login (initial)", "{} / {}".format(auth.user(), pw), CW, disp.AMBER)
    else:
        gfx.kv(d, C2, y + 7 * L, "Login", auth.user(), CW)
    yield
    if full:
        ip = lan or net.get("ip")
        url = "{}://{}".format(sch, ip) if ip else "-"
        yy = y + 9 * L + 4
        d.hline(32, yy, W - 64, disp.FG_FAINT)
        d.text("Web UI", C1, yy + 22, disp.FG_DIM, size="small", bg=disp.BLACK)
        d.text_middle(url, W // 2, yy + 34, disp.ACCENT, size="medium")


# ---------------------------------------------------------------------
REDRAW = [False]        # True: the application wants the current page to be drawn completely again (main.py)
REFRESH_AT = [None]     # time (ticks_ms) for a partial redraw (e.g. button back to normal)


def draw_gen(d, name, cfg, full=True):
    """Draw the content of a page in pieces: yield after every piece (a 24 px text ~2 ms,
    40 px ~3 ms). full=True: clear the area first (change of the page), False: refresh values."""
    try:
        if full:
            sh = CONTENT_H // CLEAR_STRIPS + 1
            for i in range(CLEAR_STRIPS):
                d.clear_rect(0, TOP + i * sh, W, min(sh, NAV_Y - TOP - i * sh))
                yield
        if name == "clock":
            g = _clock(d, cfg, full)
        elif name == "system":
            g = _system(d, cfg, full)
        else:
            g = app_screens.draw(d, name, cfg, full)
        if g is not None:
            for _ in g:
                yield
    except Exception as e:
        if getattr(d, "raise_errors", False):
            raise
        d.clear_rect(0, TOP, W, CONTENT_H)
        d.text("Screen error ({})".format(name), 40, TOP + 30, disp.ALERT_RED, size="small")
        d.text(str(e)[:80], 40, TOP + 80, disp.FG_DIM, size="small")
        print("screen", name, repr(e))
    d.show()


def draw_screen(d, name, cfg, full=True):
    """Draw a page in one go (tests, PC)."""
    for _ in draw_gen(d, name, cfg, full):
        pass


def draw_all(d, name, cfg):
    """Status bar, content and navigation in one go (tests, pictures on the PC)."""
    status_bar(d, cfg, name, force=True)
    draw_screen(d, name, cfg)
    nav_bar(d, name)


# ---------------------------------------------------------------------
# Timer or alarm rings: picture over every page
# ---------------------------------------------------------------------
RING_BUTTONS = (("SNOOZE 5 MIN", (60, 400, 560, 260)), ("STOP", (660, 400, 560, 260)))
RING_BLIND_MS = 600                  # a touch meant for the page before does not stop the alarm
_RING = [None, 0]                    # what is drawn, since when


def ring(d, taps):
    """Every round of the display loop. -> "on" while something rings, "end" once afterwards (draw the page again), None"""
    r = timers.RINGING[0] if timers.RINGING else None
    if r is not None and r is _RING[0]:
        while taps:
            x, y = taps.pop(0)
            if hal.ticks_diff(hal.ticks_ms(), _RING[1]) < RING_BLIND_MS:
                continue
            for label, b in RING_BUTTONS:
                if gfx.hit(b, x, y, pad=0):
                    timers.answer(label != "STOP")
                    taps[:] = []
                    break
        return "on"
    if r is None:
        if _RING[0] is None:
            return None
        _RING[0] = None
        return "end"
    del taps[:]
    _RING[0], _RING[1] = r, hal.ticks_ms()
    d.clear(disp.BLACK)
    name = ai_widget.to_ascii(r["name"])
    size = "huge" if d.text_width(name, "huge") <= 1200 else "large"
    d.text_centered(name, W // 2, 110, disp.ACCENT, size=size, bg=disp.BLACK)
    d.text_centered(_fit(d, ai_widget.to_ascii(r["text"]), "medium", 1200), W // 2, 260, disp.FG, size="medium", bg=disp.BLACK)
    for label, (x, y, w, h) in RING_BUTTONS:
        fill = disp.ACCENT if label == "STOP" else disp.BUTTON
        d.round_rect(x, y, x + w, y + h, 24, fill)
        d.text_middle(label, x + w // 2, y + h // 2, gfx.ink(fill) if label == "STOP" else disp.FG, size="medium")
    return "on"


def touch(name, x, y, cfg):
    """Touch in the content of a page. True = handled (draw values again), "full" = draw the page
    again, ("goto", page) = change to another page, False = nothing."""
    if name in ("clock",) + SYSTEM_TAIL:
        return False
    try:
        r = app_screens.touch(name, x, y, cfg)
        return r if r == "full" or isinstance(r, tuple) else bool(r)
    except Exception as e:
        print("touch", name, repr(e))
        return False
