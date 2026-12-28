"""Tiles note, water level (gauge.py), quote (quotes.py), DEFCON and EWS (homeserver.py). They add themselves to tiles.TYPES."""

import display as disp
import gauge
import gfx
import homeserver
import ntp_clock
import quotes
from ai_widget import to_ascii
from tiles import CELL_H, CELL_W, TYPES, slot
from tiles_online import _block, _curve, _i, _turn, _when

STEP = 38


def _problem(v, none="No address set (web UI)"):
    """Hint as long as there is no data -> (text, colour) or ("", None)"""
    if v["kind"] == "none":
        return none, disp.FG_DIM
    if v["kind"] == "wait":
        return "Loading ...", disp.FG_DIM
    if v["data"] is None:
        return "No answer: " + to_ascii(v["error"]), disp.ALERT_RED
    return "", None


def _swap(d, st, note, col, x, y, w, h):
    """Change between hint and content: clear the area, forget everything but the title."""
    if st.get("note") != note:
        for k in list(st):
            if k not in ("card", "name", "page"):
                del st[k]
        st["note"] = note
        yield from _block(d, st, "body", [(note, "small", 30, col, 4)] if note else [], x, y, w, h)


def _age(unix):
    """Age in s or None (time unknown)"""
    if unix is None or not ntp_clock.is_synced():
        return None
    return ntp_clock.unix_time() - unix


def _fitting(d, paras, w, h, extra=0):
    """Largest font in which all paragraphs fit into the area -> (font, line height). extra = room for the footer"""
    chars = sum(len(p) for p in paras)
    for size, lh, least in (("large", 56, 16), ("medium", 48, 13)):
        if chars * least > w * (h // lh):                      # certainly does not fit: measuring exactly takes ~30 ms on the device
            continue
        n = 0
        for p in paras:
            if any(d.text_width(word, size) > w for word in p.split()):
                n = 1000
                break
            n += max(1, len(gfx.wrap(d, p, size, w, 40)))
        if n * lh + extra <= h:
            return size, lh
    return "small", 32


def _text(d, st, paras, foot, x, y, w, h):
    """Paragraphs as large as possible, foot small below them; only on changes."""
    if st.get("text") == (paras, foot):
        return
    st["text"] = (paras, foot)
    size, lh = _fitting(d, paras, w, h, 34 if foot else 0)
    yield
    room = h - (34 if foot else 0)
    parts = []
    for p in paras:
        n = max(1, len(gfx.wrap(d, p, size, w, 40)))
        n = min(n, room // lh)
        if n <= 0:
            break
        parts.append((p or " ", size, lh, disp.FG, n))
        room -= n * lh
    if foot:
        parts.append((foot, "small", 30, disp.FG_DIM, 1))
    # _block leaves 8 px after paragraphs in "medium": do not leave the area because of that
    yield from _block(d, st, "body", parts, x, y, w, h)


def draw_note(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    head = to_ascii(opt.get("heading"))
    if slot(d, st, "name", head.upper(), ix, y + 14, iw, disp.ACCENT):
        yield
    top = y + (50 if head else 16)
    raw = opt.get("text") or ""
    if st.get("raw") != raw:
        st["raw"] = raw
        paras = [to_ascii(" ".join(p.split())) for p in raw.replace("\r", "").split("\n")]
        yield from _text(d, st, paras if raw.strip() else ["No text yet (web UI, page Dashboards)"], "", ix, top, iw, y + h - 12 - top)


def draw_gauge(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    wide, high = w >= 2 * CELL_W, h >= 2 * CELL_H
    v = gauge.view(cfg)
    dd = v["data"]
    if slot(d, st, "name", to_ascii(gauge.setting(cfg).get("name") or "Water level").upper(), ix, y + 14, iw, disp.ACCENT):
        yield
    note, ncol = _problem(v, "No station set (web UI)")
    yield from _swap(d, st, note, ncol, ix, y + 50, iw, h - 62)
    if note:
        return
    age = _age(dd["time"])
    old = v["kind"] != "ok" or age is not None and age > gauge.OLD_S
    fg = disp.FG_FAINT if old else disp.FG
    val = ("{:.0f} {}" if dd["unit"] == "cm" else "{:.2f} {}").format(dd["v"], dd["unit"])
    vw = 220 if wide else iw
    if slot(d, st, "v", val, ix, y + 48, vw, fg, "large"):
        yield
    chg = "" if dd["chg"] is None or old else ("steady" if abs(dd["chg"]) < 0.5 and dd["unit"] == "cm" else "{:+.0f} cm/h".format(dd["chg"]) if dd["unit"] == "cm" else "")
    scol = disp.ALERT_RED if dd["state"] == "High water" else (disp.AMBER if dd["state"] == "Low water" else disp.FG_DIM)
    when = _when(dd["time"], cfg)
    if old:
        info, icol = "Old data " + when, disp.AMBER
    else:
        info, icol = "  ".join(p for p in (dd["state"], chg) if p) or when, scol
    if wide and not high:                                            # flat: values on the left, history on the right
        if slot(d, st, "i", info, ix, y + 104, vw, icol):
            yield
        if slot(d, st, "f", dd["water"] + " " + when, ix, y + 134, vw, disp.FG_FAINT):
            yield
        cx, cy, cw, ch = ix + vw + 20, y + 50, iw - vw - 20, h - 92
    else:
        if slot(d, st, "i", info, ix, y + 106, iw, icol):
            yield
        if not high:
            return
        if slot(d, st, "f", dd["water"] + " " + when, ix, y + 138, iw, disp.FG_FAINT):
            yield
        cx, cy, cw, ch = ix, y + 176, iw, h - 218
    yield from _curve(d, st, "c", dd["pts"], cx, cy, cw, ch, disp.FG_FAINT if old else 0x5AA9E6)
    span = ""
    if len(dd["pts"]) > 1:
        span = ("{} h: {:.0f} - {:.0f}" if dd["unit"] == "cm" else "{} h: {:.2f} - {:.2f}").format(dd["hours"], min(dd["pts"]), max(dd["pts"]))
    if slot(d, st, "s", span, cx, cy + ch + 4, cw, disp.FG_FAINT):
        yield


def draw_quote(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    v = homeserver.view(cfg, "quote") if opt.get("own") else quotes.FEED.view(quotes.URL)
    if slot(d, st, "name", "QUOTE OF THE DAY" if w >= 2 * CELL_W else "QUOTE", ix, y + 14, iw, disp.ACCENT):
        yield
    note, ncol = _problem(v)
    yield from _swap(d, st, note, ncol, ix, y + 50, iw, h - 62)
    if not note:
        q = v["data"]
        yield from _text(d, st, [q["text"]], "- " + q["author"] if q["author"] else "", ix, y + 50, iw, h - 62)


def draw_defcon(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    v = homeserver.view(cfg, "defcon")
    dd = v["data"]
    age = _age(dd["time"]) if dd else None
    old = bool(dd) and (v["kind"] != "ok" or age is None or age > homeserver.DEFCON_OLD_S)
    top, avail = y + 52, h - 60
    cols = 2 if w >= 2 * CELL_W else 1
    rows = avail // STEP
    lst = dd["regions"] if dd else []
    pages = (len(lst) + rows * cols - 1) // (rows * cols)
    page = _turn(pages)
    head = "DEFCON"
    if old:                                                          # the source is rarely updated: date instead of "current"
        when = _when(dd["time"], cfg)
        head = ("DEFCON - OLD DATA" if cols > 1 else "DEFCON") + (" FROM " + when if when and cols > 1 else " " + when)
    if slot(d, st, "name", head, ix, y + 14, iw - 60, disp.AMBER if old else disp.ACCENT):
        yield
    if slot(d, st, "page", "{}/{}".format(page + 1, pages) if pages > 1 else "", ix + iw - 55, y + 14, 55, disp.FG_DIM):
        yield
    note, ncol = _problem(v)
    yield from _swap(d, st, note, ncol, ix, top, iw, avail)
    if note:
        return
    cw = iw // cols
    for i in range(rows * cols):
        k = page * rows * cols + i
        r = lst[k] if k < len(lst) else None
        cx, cy = ix + (i // rows) * cw, top + (i % rows) * STEP
        if slot(d, st, "n%d" % i, r[0] if r else "", cx, cy, cw - 80, disp.FG_FAINT if old else disp.FG_DIM):
            yield
        col = disp.FG_FAINT if old or not r else (disp.ALERT_RED if r[1] <= 2 else (disp.AMBER if r[1] <= 3.5 else disp.UP))
        if slot(d, st, "v%d" % i, "{:.1f}".format(r[1]) if r else "", cx + cw - 72, cy, 56, col):
            yield


def draw_ews(d, bx, opt, cfg, st):
    x, y, w, h = bx
    ix, iw = x + 20, w - 40
    v = homeserver.view(cfg, "ews")
    dd = v["data"]
    age = _age(dd["time"]) if dd else None
    old = bool(dd) and (v["kind"] != "ok" or age is not None and age > homeserver.EWS_OLD_S)
    if slot(d, st, "name", "EARLY WARNING (EWS)" if w >= 2 * CELL_W else "EWS", ix, y + 14, iw, disp.ACCENT):
        yield
    note, ncol = _problem(v)
    yield from _swap(d, st, note, ncol, ix, y + 50, iw, h - 62)
    if note:
        return
    calm = dd["alert"].lower() == "normal"
    col = disp.FG_FAINT if old else (disp.UP if calm else disp.AMBER)
    word = dd["alert"][:1].upper() + dd["alert"][1:]
    if slot(d, st, "a", word, ix, y + 50, iw, col, "large"):
        yield
    wide = w >= 2 * CELL_W
    jets = "" if dd["n"] is None else ("Private jets in the air: {}{}" if wide else "Jets {}{}").format(
        dd["n"], "" if dd["mean"] is None else (" (usual {})" if wide else " / {}").format(_i(dd["mean"])))
    if slot(d, st, "j", jets, ix, y + 106, iw, disp.FG_FAINT if old else disp.FG_DIM):
        yield
    last = "Old data " + _when(dd["time"], cfg) if old else ("Level {}".format(dd["level"]) if dd["level"] is not None else "")
    if slot(d, st, "l", last, ix, y + 136, iw, disp.AMBER if old else disp.FG_FAINT):
        yield


TYPES["note"] = {"title": "Note", "draw": draw_note, "size": (2, 1), "opts": {"heading": "", "text": ""}, "long": {"text": 500},
                 "labels": {"heading": "Heading", "text": "Text"}}
TYPES["gauge"] = {"title": "Water level", "draw": draw_gauge, "size": (2, 1), "opts": {}, "source": "/online"}
TYPES["quote"] = {"title": "Quote of the day", "draw": draw_quote, "size": (2, 1), "opts": {"own": False},
                  "labels": {"own": "Quotes from the Magic Mirror (otherwise zenquotes.io, English)"}}
TYPES["defcon"] = {"title": "DEFCON", "draw": draw_defcon, "size": (2, 1), "opts": {}, "source": "/server"}
TYPES["ews"] = {"title": "Early warning (EWS)", "draw": draw_ews, "size": (2, 1), "opts": {}, "source": "/server"}
