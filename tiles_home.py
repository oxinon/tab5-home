"""Tiles from the home network: shopping list, to-do list (a tap ticks off), server (homeserver.py), lights (wled.py).
They add themselves to tiles.TYPES. st["hits"] remembers for touch() what is drawn where."""

import ai_widget
import display as disp
import gfx
import homeserver
import wled
from ai_widget import to_ascii
from tiles import CELL_H, CELL_W, TYPES, slot
from tiles_online import _block, _deg, _i, _turn

ROW = 56                 # row of a list: large enough to tap
LAMP = 56                # at least per light
CROW = 34                # row of the list of containers


def _note(kind, wide):
    """Hint instead of content -> (text, colour) or ("", None)"""
    if kind == "none":
        return "No address set (web UI)" if wide else "No address set", disp.FG_DIM
    if kind == "wait":
        return "Loading ...", disp.FG_DIM
    if kind == "error":
        return "Home server: no answer" if wide else "No answer", disp.ALERT_RED
    return "", None


def _head(d, st, text, stale, x, y, w):
    return slot(d, st, "name", text + (" - OLD DATA" if stale and w > CELL_W else ""), x, y + 14, w, disp.AMBER if stale else disp.ACCENT)


def _swap_note(d, st, note, col, x, y, w, h):
    """Change between hint and content: clear the area, forget what was remembered."""
    if st.get("note") != note:
        for k in list(st):
            if k == "body" or k[:2] == "r_":
                del st[k]
        st["note"] = note
        yield from _block(d, st, "body", [(note, "small", 30, col, 3)] if note else [], x, y, w, h)


def _box(d, x, y, done, col):
    """Box 28 x 28, with a tick when done"""
    d.rect(x, y, 28, 28, col, fill=True)
    d.rect(x + 2, y + 2, 24, 24, gfx.CARD, fill=True)
    if done:
        for o in (0, 1, 2):
            d.line(x + 6, y + 13 + o, x + 11, y + 18 + o, col)
            d.line(x + 11, y + 18 + o, x + 21, y + 7 + o, col)


def _list_tile(src, title, empty):
    def draw(d, bx, opt, cfg, st):
        x, y, w, h = bx
        ix, iw = x + 20, w - 40
        v = homeserver.view(cfg, src)
        lst, stale = v["data"], v["kind"] == "stale"
        wide = w >= 2 * CELL_W
        note, ncol = _note(v["kind"], wide)
        if not note and not lst:
            note, ncol = empty, disp.FG_DIM
        n_open = sum(1 for e in lst or () if not e[1])
        n_first = sum(1 for e in lst or () if not e[2])                    # what was just ticked off keeps its place
        top, avail = y + 54, h - 60
        rows = avail // ROW
        cols = w // CELL_W if n_first > rows else 1                        # more columns only if the open items need them
        # open items come first: pages only turn if not all open items have room
        per = rows * cols
        pages = (n_first + per - 1) // per if n_first > per else 1
        page = _turn(pages)
        head, bad = title + (" " + str(n_open) if n_open else ""), homeserver.failed(src)
        if slot(d, st, "name", "NOT SAVED" if bad else head + (" - OLD DATA" if stale and wide else ""), ix, y + 14, iw - 60,
                disp.ALERT_RED if bad else (disp.AMBER if stale else disp.ACCENT)):
            yield
        if slot(d, st, "page", "{}/{}".format(page + 1, pages) if pages > 1 else "", ix + iw - 55, y + 14, 55, disp.FG_DIM):
            yield
        if note or st.get("cols") != cols:
            st["hits"] = {}
        yield from _swap_note(d, st, note, ncol, ix, top, iw, avail)
        if note:
            return
        if st.get("cols") != cols:                                          # other column width: everything again
            st["cols"] = cols
            for k in list(st):
                if k[:2] == "r_":
                    del st[k]
            for y0 in range(top, top + avail, 80):
                d.clear_rect(ix, y0, iw, min(80, top + avail - y0), gfx.CARD)
                yield
        show = lst[:n_first] if pages > 1 else lst
        cw = iw // cols
        for i in range(per):
            k = page * per + i
            e = show[k] if k < len(show) else None
            cx, cy = ix + (i // rows) * cw, top + (i % rows) * ROW
            st["hits"][i] = (cx - 20, cy - 4, cw, ROW, e)                   # exactly what is shown here
            sig = (e[0], e[1], e[5], stale) if e else None
            if st.get("r_%d" % i, 0) == sig:
                continue
            old = st.get("r_%d" % i)
            st["r_%d" % i] = sig
            if e is None:
                if old:
                    d.clear_rect(cx, cy, cw - 8, 34, gfx.CARD)
                    yield
                continue
            _box(d, cx, cy + 2, e[1], disp.ACCENT if e[5] else (disp.FG_FAINT if e[1] else disp.FG_DIM))
            slot(d, {}, "t", e[0], cx + 42, cy + 3, cw - 54, disp.FG_FAINT if e[1] or stale else disp.FG)
            yield
    return draw


def _list_touch(src):
    def touch(x, y, cfg, st):
        for hx, hy, hw, hh, e in (st.get("hits") or {}).values():
            if e and hx <= x < hx + hw and hy <= y < hy + hh:
                return homeserver.toggle(cfg, src, e)
        return False
    return touch


def _load_color(v, warn, bad):
    return disp.ALERT_RED if v >= bad else (disp.AMBER if v >= warn else disp.FG)


def draw_server(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    wide, high = w >= 2 * CELL_W, h >= 2 * CELL_H
    pc, dk = homeserver.view(cfg, "pc"), homeserver.view(cfg, "docker")
    skip = [s.strip() for s in ai_widget.to_ascii(opt.get("ignore")).split(",")]
    lst = None if dk["data"] is None else [c for c in dk["data"] if c[0] not in skip]
    if _head(d, st, "SERVER", dk["kind"] == "stale" or pc["kind"] == "stale", ix, y, iw):
        yield
    p = pc["data"] or {"cpu": None, "cpu_t": None, "gpu": None, "gpu_t": None}
    live = pc["kind"] == "ok"
    cells = []
    for label, key, warn, bad, fmt in (("CPU %", "cpu", 80, 95, _i), ("CPU C", "cpu_t", 80, 92, _deg), ("GPU %", "gpu", 101, 101, _i), ("GPU C", "gpu_t", 80, 92, _deg)):
        val = p[key]
        if live and val is None:                                            # the computer does not report this
            cells.append(("", "", disp.FG_FAINT))
            continue
        cells.append((label, fmt(val), disp.FG_FAINT if val is None or not live else _load_color(val, warn, bad)))
    if lst is None:
        line, lcol = _note(dk["kind"], wide)
        off = []
    else:
        off = [c for c in lst if c[1] != "running"]
        n = len(lst) - len(off)
        line = ("{} of {} containers running" if wide else "{}/{} running").format(n, len(lst))
        lcol = disp.FG_FAINT if dk["kind"] != "ok" else (disp.UP if not off else disp.AMBER)
    if wide:
        cw = iw // 4
        for i, (label, val, col) in enumerate(cells):
            if slot(d, st, "l%d" % i, label, ix + i * cw, y + 50, cw - 10, disp.FG_DIM):
                yield
            if slot(d, st, "v%d" % i, val, ix + i * cw, y + 80, cw - 10, col, "large"):
                yield
        yy = y + 146 if high else y + h - 38
    else:
        for i, (label, val, col) in enumerate(cells if high else cells[:2]):
            if slot(d, st, "l%d" % i, label, ix, y + 50 + i * 36, 110, disp.FG_DIM):
                yield
            if slot(d, st, "v%d" % i, val, ix + 120, y + 50 + i * 36, iw - 120, col):
                yield
        yy = y + 204 if high else y + h - 38
    if slot(d, st, "line", line, ix, yy, iw - 60 if high else iw, lcol):
        yield
    if high:
        yield from _containers(d, st, lst or [], dk["kind"] == "ok", ix, yy + 38, iw, y + h - 10, w // CELL_W)


def _short(d, s, w):
    """Shorten names that are too long in the middle: the end tells them apart (pubweb-keycloak-db, -init)."""
    if d.text_width(s, "small") <= w:
        return s
    tail, n = s[-5:], len(s) - 6
    while n > 1 and d.text_width(s[:n] + "..." + tail, "small") > w:
        n -= 1
    return s[:n] + "..." + tail


def _containers(d, st, lst, live, x, y, w, bottom, cols):
    """Containers with a dot in front: green = running, yellow = not running, red = crashing, pale = old data.
    What is not running comes first, with its state. If not everything fits, the pages turn."""
    rows, cw = (bottom - y) // CROW, w // cols
    per = rows * cols
    pages = max(1, (len(lst) + per - 1) // per)
    page = _turn(pages)
    if slot(d, st, "page", "{}/{}".format(page + 1, pages) if pages > 1 else "", x + w - 55, y - 38, 55, disp.FG_DIM):
        yield
    show = [c for c in lst if c[1] != "running"] + [c for c in lst if c[1] == "running"]
    for i in range(per):
        k = page * per + i
        cx, cy = x + (i // rows) * cw, y + (i % rows) * CROW
        text, col, dot = "", disp.FG_FAINT, None
        if k < len(show):
            name, status = show[k]
            sig = (name, status)
            if st.get("n%d" % i, (None,))[0] != sig:                        # measure widths only on changes
                text = name if status == "running" else "{}: {}".format(name, status)
                if d.text_width(text, "small") > cw - 28:                   # the dot already shows the state
                    text = _short(d, name, cw - 28)
                st["n%d" % i] = (sig, text)
            text = st["n%d" % i][1]
            dot = disp.FG_FAINT
            if live:
                col = disp.FG
                dot = disp.UP if status == "running" else (disp.ALERT_RED if status in ("restarting", "dead") else disp.AMBER)
        if st.get("d%d" % i) != dot:
            st["d%d" % i] = dot
            if dot is None:
                d.clear_rect(cx, cy + 6, 17, 17, gfx.CARD)
            else:
                d.circle_fill(cx + 8, cy + 14, 7, dot)
            yield
        if slot(d, st, "o%d" % i, text, cx + 22, cy, cw - 28, col):
            yield


# ---------------------------------------------------------------------
# Lights
# ---------------------------------------------------------------------
def _button(d, bx, label, col, ink):
    x, y, w, h = bx
    d.round_rect(x, y, x + w, y + h, 12, col)
    if label:
        d.text_middle(label, x + w // 2, y + h // 2, ink, size="small")


def draw_lights(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    lamps = wled.items(cfg)
    wide = w >= 2 * CELL_W
    top, avail = y + 50, h - 58
    n = min(len(lamps), avail // LAMP)
    hidden = len(lamps) - n
    if _head(d, st, "LIGHTS" + (" (+{} HIDDEN)".format(hidden) if hidden else ""), False, ix, y, iw):
        yield
    if st.get("lamps") != [e["host"] for e in lamps]:
        st["lamps"], st["hits"] = [e["host"] for e in lamps], {}
        st.pop("note", None)
        for k in list(st):
            if k[:2] == "r_":
                del st[k]
        for y0 in range(top, top + avail, 80):
            d.clear_rect(ix, y0, iw, min(80, top + avail - y0), gfx.CARD)
            yield
    yield from _swap_note(d, st, "" if lamps else ("No lamp set (web UI)" if wide else "No lamp set"), disp.FG_DIM, ix, top, iw, avail)
    if not n:
        return
    rh = min(80, avail // n)
    bh = min(54, rh - 8)
    for i, e in enumerate(lamps[:n]):
        v = wled.view(e["host"])
        dd, cy = v["data"], top + i * rh
        by = cy + (rh - bh) // 2
        live = v["kind"] == "ok"
        on = bool(dd and dd["on"])
        rgb = dd["rgb"] if on and live and dd["rgb"] else disp.FG_FAINT
        xr = ix + iw - 84                                                   # switch on the right, before it - percent +
        xl = xr - 218 if wide else xr
        ty = cy + (rh - 28) // 2
        st["hits"][i] = (cy, rh, e["host"], ((xr - 6, 200, "toggle"), (xl - 6, 70, "down"), (xl + 136, 70, "up")) if wide else ((xr - 6, 200, "toggle"),))
        if st.get("r_d%d" % i) != rgb:
            st["r_d%d" % i] = rgb
            d.circle_fill(ix + 11, cy + rh // 2, 11, rgb)
            yield
        name = to_ascii(e["name"])
        bad = v["failed"] or v["kind"] in ("error", "stale")
        if slot(d, st, "r_n%d" % i, name + (": offline" if v["kind"] in ("error", "stale") and wide else ""), ix + 34, ty, xl - ix - 44,
                disp.ALERT_RED if bad else (disp.FG if live else disp.FG_DIM)):
            yield
        label = "--" if dd is None else ("ON" if on else "OFF")
        sig = (label, live, v["pending"])
        if st.get("r_b%d" % i) != sig:
            st["r_b%d" % i] = sig
            fill = disp.ACCENT if on and live and not v["pending"] else gfx.CARD_LINE
            _button(d, (xr, by, 84, bh), label, fill, gfx.ink(fill) if fill == disp.ACCENT else (disp.ACCENT if v["pending"] else disp.FG_DIM))
            yield
        if wide:
            if st.get("r_p%d" % i) != (on and live):
                st["r_p%d" % i] = on and live
                for bx0, sign in ((xl, "-"), (xl + 142, "+")):
                    _button(d, (bx0, by, 58, bh), sign, gfx.CARD_LINE, disp.FG if on and live else disp.FG_FAINT)
                    yield
            if slot(d, st, "r_v%d" % i, "{} %".format(dd["bri"]) if on else "", xl + 62, ty, 76, disp.FG if live else disp.FG_FAINT, center=True):
                yield


def touch_lights(x, y, cfg, st):
    for cy, rh, host, zones in (st.get("hits") or {}).values():
        if cy <= y < cy + rh:
            for zx, zw, what in zones:
                if zx <= x < zx + zw:
                    return wled.command(cfg, host, what)
    return False


TYPES["shopping"] = {"title": "Shopping list", "draw": _list_tile("shopping", "SHOPPING", "Nothing to buy"), "size": (1, 2), "opts": {}, "source": "/server", "touch": _list_touch("shopping")}
TYPES["todo"] = {"title": "To-do list", "draw": _list_tile("todo", "TO DO", "Nothing to do"), "size": (2, 2), "opts": {}, "source": "/server", "touch": _list_touch("todo")}
TYPES["server"] = {"title": "Server", "draw": draw_server, "size": (2, 1), "opts": {"ignore": ""},
                   "labels": {"ignore": "Containers not to show (separated by commas)"}, "source": "/server"}
TYPES["lights"] = {"title": "Lights (WLED)", "draw": draw_lights, "size": (2, 1), "opts": {}, "source": "/server", "touch": touch_lights}
