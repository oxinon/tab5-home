"""Tile AI-Bot: an animated figure that listens and answers (bot.py). It adds itself to tiles.TYPES.

The figure is drawn into a small canvas and pushed in one go, so it does not flash; title, label and speech bubble are drawn directly and only
where they change. The red sign "Microphone on" has a fixed colour, whatever the colour scheme."""
import bot
import bot_face
import bot_link
import bot_nerd
import bot_theme
import display as disp
import gfx
import hal
from bot import ERROR, IDLE, LISTEN, SPEAK, THINK
from bot_text import DOTS, UMLAUT, ascii_of
from bot_theme import C
from display import raw
from M5 import Lcd
from tiles import CELL_H, CELL_W, TYPES, slot

RED = 0xE0322F
LINE = {24: 30, 40: 48}
PAD = 12
S_MAX = 1.28                                 # canvas 414 x 336: pushing it takes ~15 ms (s = 1.6: 23 ms)
CHARS_S = 15                                 # so fast the voices speak; long answers move on with it
FAST_MS, ACT_MS, SLOW_MS = 45, 70, 120       # between two pictures: in a conversation, while the nerd plays the fool, otherwise


class Pen:
    """The canvas with the shapes the figures are made of"""

    def __init__(self, w, h):
        self.w, self.h, self.t = w, h, Lcd.newCanvas(w, h, 16, True)

    def circle(self, x, y, r, color):
        self.t.fillCircle(int(x), int(y), max(1, int(r)), color)

    def round(self, x, y, w, h, r, color):
        if w > 0 and h > 0:
            self.t.fillRoundRect(int(x), int(y), int(w), int(h), int(min(r, w // 2, h // 2)), color)

    def arc(self, x, y, r0, r1, a0, a1, color):
        self.t.fillArc(int(x), int(y), r0, r1, a0, a1, color)

    def triangle(self, x0, y0, x1, y1, x2, y2, color):
        self.t.fillTriangle(int(x0), int(y0), int(x1), int(y1), int(x2), int(y2), color)


_PENS = []


def _pen(w, h):
    """One canvas for each size, at most two"""
    for p in _PENS:
        if p.w == w and p.h == h:
            return p
    while len(_PENS) > 1:
        _PENS.pop(0).t.delete()
    _PENS.append(Pen(w, h))
    return _PENS[-1]


def layout(bx, text):
    """-> {"title": bool, "fig": (cx, cy, s), "label": (x, y, w), "mic": where the red sign stands, "bubble": (x, y, w, h) or None, "side": bool}"""
    x, y, w, h = bx
    high, wide = h >= 2 * CELL_H, w >= 2 * CELL_W
    top = y + (56 if high else 8)
    end = y + h - 12

    def fit(fw, fh):
        return min(S_MAX, fw / (2 * bot_face.HALF_W), fh / (2 * bot_face.HALF_H))
    if not high:
        if not wide:                                     # one cell: figure and one line
            s = fit(w - 16, h - 46)
            return {"title": False, "fig": (x + w // 2, top + int(bot_face.HALF_H * s), s), "label": (x + 10, y + h - 36, w - 20), "mic": "label", "bubble": None, "side": False}
        s = fit(w * 0.4, h - 16)
        rx = x + int(2 * bot_face.HALF_W * s) + 32
        return {"title": False, "fig": (x + 12 + int(bot_face.HALF_W * s), y + h // 2, s), "label": (rx, y + 12, x + w - 16 - rx), "mic": "label",
                "bubble": (rx, y + 48, x + w - 16 - rx, h - 58), "side": True}
    mic = "right" if wide else "title"
    room = end - top - 34                                # above the label
    if text and w > 1.4 * h:                             # figure on the left, bubble on the right
        fw = w * 0.42
        s = fit(fw - 16, room)
        fh = int(2 * bot_face.HALF_H * s)
        y0 = top + (room - fh) // 2
        rx = x + int(fw) + 12
        return {"title": True, "fig": (x + int(fw) // 2, y0 + fh // 2, s), "label": (x + 12, y0 + fh + 4, int(fw) - 24), "mic": mic,
                "bubble": (rx, top + 4, x + w - 18 - rx, end - top - 8), "side": True}
    s = fit(w - 16, room * ((0.46 if h < 3 * CELL_H else 0.52) if text else 1))
    fh = int(2 * bot_face.HALF_H * s)
    y0 = top if text else top + (room - fh) // 2
    yb = y0 + fh + 46
    return {"title": True, "fig": (x + w // 2, y0 + fh // 2, s), "label": (x + 12, y0 + fh + 4, w - 24), "mic": mic,
            "bubble": (x + 16, yb, w - 32, end - yb) if text else None, "side": False}


# ---------------------------------------------------------------------
# What is shown
# ---------------------------------------------------------------------
def _model():
    """-> (label, colour, text, is it the question?)"""
    a, mode = bot.S, bot.S["mode"]
    p = bot_link.PAIR
    text = a["answer"] or a["question"]
    mine = bool(text) and not a["answer"]
    col = C.LABEL[bot_face.ROLE[mode]]
    if not bot_link.paired():
        if p["state"] == "waiting":
            return "Number {} {}".format(p["code"][:3], p["code"][3:]), col, "", False
        return "Set up: page AI-Bot", C.DIM, "", False
    if mode == LISTEN:
        return "Listening ...", col, text, mine
    if mode == THINK:
        return a["step"] or "Thinking ...", col, text, mine
    if mode == SPEAK:
        return a["step"], col, text, mine
    if mode == ERROR:
        return a["note"] or "That did not work", col, text, mine
    if not bot_link.STATE["online"] and bot_link.STATE["text"] not in ("connected", "not paired"):
        return bot_link.STATE["text"], C.WARN, text, mine
    return a["note"] or ("" if text else "Touch me and speak"), C.DIM, text, mine


def _wrap(d, text, size, room):
    """Generator, returns the lines; a word that is too long is divided"""
    lines, n = [], 0
    for part in text.split("\n"):
        cur = ""
        for word in part.split():
            n += 1
            if n % 12 == 0:
                yield
            t = cur + " " + word if cur else word
            if d.text_width(ascii_of(t), size) <= room:
                cur = t
                continue
            if cur:
                lines.append(cur)
            while d.text_width(ascii_of(word), size) > room:
                k = len(word) - 1
                while k > 1 and d.text_width(ascii_of(word[:k]), size) > room:
                    k -= 1
                lines.append(word[:k])
                word = word[k:]
            cur = word
        if cur:
            lines.append(cur)
    return lines


def _text(d, s, x, y, size, color, bg):
    """Text of the bubble; the fonts have no umlauts, so the dots are drawn"""
    a = ascii_of(s)
    d.text(a, x, y, color, size=size, bg=bg)
    if a == s:
        return
    low, cap, dot, half = DOTS[size]
    for i, ch in enumerate(s):
        b = UMLAUT.get(ch)
        if b:
            mid = x + d.text_width(a[:i + 1], size) - d.text_width(b, size) // 2
            yy = y + (cap if b < "a" else low)
            d.rect(mid - half, yy, dot, dot, color, fill=True)
            d.rect(mid + half - dot + 1, yy, dot, dot, color, fill=True)


# ---------------------------------------------------------------------
# Speech bubble
# ---------------------------------------------------------------------
def _bubble(d, st, box, side, text, mine):
    card, ink = raw(C.BG), raw(C.MINE_INK if mine else C.BUBBLE_INK)
    x, y, w, h = box
    size = 24
    key = (text, mine)
    if st.get("wrapped") != key:
        lines = None
        if w >= 500 and h >= 250 and len(text) < 400:
            lines = yield from _wrap(d, text, 40, w - 2 * PAD - 12)
            size = 40
        if lines is None or len(lines) * LINE[40] + 2 * PAD > h:
            lines = yield from _wrap(d, text, 24, w - 2 * PAD - 12)
            size = 24
        st["wrapped"], st["lines"], st["size"] = key, lines, size
        st["page"] = 0
    lines, size = st["lines"], st["size"]
    step = LINE[size]
    room = max(1, (h - 2 * PAD) // step)
    first = 0
    st["more"] = len(lines) > room
    if st["more"]:
        if bot.S["mode"] == SPEAK and bot.S["spoken"] is not None:
            said, n = hal.ticks_diff(hal.ticks_ms(), bot.S["spoken"]) * CHARS_S // 1000, 0
            for first, line in enumerate(lines):
                n += len(line) + 1
                if n > said:
                    break
            first = max(0, min(first - 1, len(lines) - room))
        else:                                            # a touch on the bubble shows the next part
            first = st["page"] * room
            if first >= len(lines):
                first = st["page"] = 0
    part = lines[first:first + room]
    fill, bh = raw(C.MINE if mine else C.BUBBLE), len(part) * step + 2 * PAD
    if st["more"]:
        bh = room * step + 2 * PAD
    shown = st.get("shown")
    old = st.get("bh") or 0
    if shown is None or st.get("fill") != (fill, size) or bh < old:
        if old:
            for y0 in range(y - 12, y + old + 1, 80):
                d.clear_rect(x - 14, y0, w + 14, min(80, y + old + 1 - y0), card)
                yield
        shown = st["shown"] = []
        st["fill"], old = (fill, size), 0
        if not mine:                                     # tail to the figure
            if side:
                d.triangle(x + 2, y + 22, x + 2, y + 46, x - 13, y + 28, fill)
            else:
                d.triangle(x + 44, y + 2, x + 70, y + 2, x + 62, y - 11, fill)
    if bh != old:                                        # it only grows downwards, what is there stays
        d.round_rect(x, max(y, y + old - 40), x + w - 1, y + bh - 1, 16, fill)
        st["bh"] = bh
        for i in range(len(shown)):
            if y + PAD + (i + 1) * step > y + old - 40:
                shown[i] = None
        yield
    tx, tw = x + PAD + 6, w - 2 * PAD - 12
    for i in range((bh - 2 * PAD) // step):
        line = part[i] if i < len(part) else ""
        if i < len(shown) and shown[i] == line:
            continue
        yy = y + PAD + i * step
        n = 0
        if line:
            _text(d, line, tx, yy, size, ink, fill)
            n = d.text_width(ascii_of(line), size)
        if n < tw:
            d.clear_rect(tx + n, yy, tw - n, step, fill)
        if i < len(shown):
            shown[i] = line
        else:
            shown.append(line)
        yield


# ---------------------------------------------------------------------
# The tile
# ---------------------------------------------------------------------
def _look(cfg):
    bot_theme.apply(bot_link.conf()["look"], (cfg.get("display") or {}).get("theme"))


def card_bot(cfg):
    """Colour of the tile"""
    _look(cfg)
    return raw(C.BG)


def draw_bot(d, bx, opt, cfg, st):
    x, y, w, h = bx
    bot.SEEN[0] = hal.ticks_ms()
    mode = bot.S["mode"]
    _look(cfg)
    card, dim = raw(C.BG), raw(C.DIM)
    if st.get("look", C.PLAIN) != C.PLAIN:               # other colours: only this tile is built again
        st.clear()
        st["card"] = True
        d.round_rect(x, y, x + w, y + h, 16, card)
        yield
    st["look"] = C.PLAIN
    label, col, text, mine = _model()
    has = bool(text)
    if st.get("has") != has or "lay" not in st:
        if "lay" in st:                                  # other places: clear them once
            for k in [k for k in st if k not in ("card", "look")]:
                del st[k]
            for y0 in range(y + 8, y + h - 8, 60):
                d.clear_rect(x + 3, y0, w - 6, min(60, y + h - 8 - y0), card)
                yield
            d.clear_rect(x + 16, y + h - 8, w - 32, 7, card)     # the red sign of a small tile reaches down to here
        st["has"], st["lay"] = has, layout(bx, has)
    lay = st["lay"]
    # the sign comes first: it may never be missing while the microphone is on
    on = mode == LISTEN
    if st.get("mic", False) != on:
        st["mic"] = on
        mw = d.text_width("Microphone on", "small") + 52
        if lay["mic"] == "label":                        # clears the whole line it stands in
            lx, my, lw = lay["label"]
            mx, my = (lx if lay["side"] else lx + (lw - mw) // 2), my - 3
        else:
            lx, lw, my = x + (w - mw - 16 if lay["mic"] == "right" else 12), mw + 1 if lay["mic"] == "right" else w - 24, y + 12
            mx = lx if lay["mic"] == "right" else x + (w - mw) // 2
        d.clear_rect(lx, my, lw, 35, card)
        for k in ("name", "label", "new"):
            st.pop(k, None)
        if on:
            t = d.target                                 # not through disp.themed: always white on red
            t.fillRoundRect(mx, my, mw, 34, 16, RED)
            t.fillCircle(mx + 20, my + 17, 6, 0xFFFFFF)
            f = d._font("small")[1]
            t.setFont(f)
            t.setTextColor(0xFFFFFF, RED)
            t.drawString("Microphone on", mx + 34, my + 5, f)
        yield
    # figure
    cx, cy, s = lay["fig"]
    fw, fh = int(2 * bot_face.HALF_W * s) & ~1, int(2 * bot_face.HALF_H * s) & ~1
    pen = _pen(fw, fh)
    pen.t.fillScreen(C.BG)
    yield from bot_face.draw(pen, fw // 2, fh // 2, s, mode, bot.S["level"], hal.ticks_ms() & 0xFFFFFFF, bool(bot.S["answer"]), C.FIGURE)
    yield
    pen.t.push(cx - fw // 2, cy - fh // 2)
    yield
    # title and button for a new conversation
    new = lay["title"] and mode in (IDLE, ERROR) and has
    if lay["title"] and not (on and lay["mic"] == "title") and slot(d, st, "name", "AI-BOT", x + 20, y + 14, 110, raw(C.ACCENT), bg=card):
        yield
    if st.get("new", False) != new:
        st["new"] = new
        if new:
            d.round_rect(x + w - 144, y + 10, x + w - 16, y + 47, 12, raw(C.LINE))
            d.text_middle("New chat", x + w - 80, y + 29, dim, size="small")
        elif not (on and lay["mic"] == "right"):
            d.clear_rect(x + w - 144, y + 10, 130, 38, card)
        yield
    if not (on and lay["mic"] == "label"):
        lx, ly, lw = lay["label"]
        size = "small" if d.text_width(label, "small") <= lw else "tiny"
        if st.get("lsize", size) != size:                 # nothing of the larger font may remain
            d.clear_rect(lx, ly, lw, 30, card)
            st.pop("label", None)
        st["lsize"] = size
        if slot(d, st, "label", label, lx, ly, lw, raw(col), size, 30, not lay["side"] or lay["title"], card):
            yield
    if lay["bubble"]:
        if has:
            yield from _bubble(d, st, lay["bubble"], lay["side"], text, mine)
        elif st.get("hint") is None:                     # flat tile without a conversation
            st["hint"] = True
            bxx, byy, bw, _ = lay["bubble"]
            for i, line in enumerate(gfx.wrap(d, "Ask me something. A short pause ends your question.", "small", bw, 3)):
                d.text(line, bxx, byy + 6 + i * 30, raw(C.FAINT), size="small", bg=card)
                yield
    st["box"] = bx


def touch_bot(x, y, cfg, st):
    if "box" not in st:
        return False
    bx, by, bw, bh = st["box"]
    if st.get("new") and x >= bx + bw - 160 and y < by + 58:
        bot.new_chat()
        return True
    b = st["lay"]["bubble"]
    if st.get("more") and bot.S["mode"] in (IDLE, ERROR) and b and b[0] <= x < b[0] + b[2] and b[1] <= y < b[1] + b[3]:
        st["page"] += 1
        return True
    bot.touch()
    return True


def live_bot():
    """ms until the next picture"""
    if C.FIGURE == "nerd" and bot.S["mode"] == IDLE and bot_nerd.acting(hal.ticks_ms() & 0xFFFFFFF):
        return ACT_MS
    return SLOW_MS if bot.S["mode"] in (IDLE, ERROR) else FAST_MS


TYPES["bot"] = {"title": "AI-Bot", "draw": draw_bot, "touch": touch_bot, "live": live_bot, "card": card_bot, "size": (2, 2), "opts": {}, "source": "/bot"}
