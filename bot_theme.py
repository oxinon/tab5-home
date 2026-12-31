"""Look of the AI-Bot tile: figure and colours, independent of the colour scheme of the display.

Settings app.bot.look: "preset" ("display" = as the display, or a scheme of its own), "figure", and a colour for each role; empty = by the preset, for the
colours of the figure by the figure. Everybody who draws looks the colour up in C at that moment. Not adjustable: the sign "Microphone on"."""
import display as disp
import gfx

FACE = ("background", "text", "accent")
BOT = ("shell", "eyes", "listen", "think", "bubble", "question")
FIGURE = ("skin", "hair", "clothes", "iris")             # of all figures but the robot; of the cat: belly, fur, collar, iris
ROLES = FACE + BOT + FIGURE
ORDER = ("robot", "woman", "man", "anime_woman", "anime_man", "cat", "nerd")
FIGURES = {
    "robot": (0xF2C6A0, 0x5A3522, 0x3E7CB1, 0xF2C063),
    "woman": (0xF3C8A6, 0x7A4526, 0x2F8F8B, 0x5B8C5A),
    "man": (0xE5B28C, 0x4A3427, 0x3F5F8A, 0x4F86B8),
    "anime_woman": (0xFFE2D3, 0x8C78F0, 0x2F3A66, 0x4FA8FF),
    "anime_man": (0xFBD9C2, 0x3F78D8, 0x2B2E3D, 0xE8923A),
    "cat": (0xFFF0DE, 0xF09A4A, 0xD9485F, 0x6CC86A),
    "nerd": (0xF6CDAE, 0xD8642C, 0x2C313C, 0x3FA66B),
}
# scheme -> shell, eyes, listen, think; background, text and accent are those of display.THEME_PRESETS
LIGHTS = {
    "standard": (0xE6E1D6, 0xF2C063, 0x4FD8C4, 0x7FAAFF),
    "light": (0xFFFFFF, 0xF2B544, 0x4FD8C4, 0x7FAAFF),
    "night": (0xC9D8EC, 0x7CC4FF, 0x4FD8C4, 0xB79CFF),
    "terminal": (0x2E4A38, 0x3DDC84, 0x7CF5FF, 0xE5D14A),
    "contrast": (0xFFFFFF, 0xFFD400, 0x00E5FF, 0x8AB4FF),
    "oxinon": (0xDDE6F0, 0x8AB5E3, 0x5EE0B5, 0xC7A6FF),
}
PRESETS = ("display", "standard", "light", "night", "terminal", "contrast", "oxinon")
DEFAULT = dict([("preset", "display"), ("figure", "robot")] + [(r, "") for r in ROLES])


class C:
    """BG FG ACCENT DIM FAINT LINE; SHELL SHADE SHINE CHEEK, MOOD (by role), LABEL (the same, readable on the tile), WARN; BUBBLE BUBBLE_INK MINE MINE_INK;
    FIGURE (name), FIGURE_COLOURS; PLAIN = everything that is not in the canvas of the figure"""
    KEY = None


def mix(a, b, k):
    """k 0: a, 1: b"""
    out = 0
    for shift in (16, 8, 0):
        x, y = a >> shift & 255, b >> shift & 255
        out |= int(x + (y - x) * k) << shift
    return out


def figure(name):
    """Own colours only belong to the figure that has been chosen"""
    return C.FIGURE_COLOURS if name == C.FIGURE else FIGURES[name]


def ink(c, wish):
    """Colour of a text on c: the wish if it can be read, otherwise black or white"""
    if disp.contrast(wish, c) >= 4.5:
        return wish
    return 0x000000 if disp.contrast(0, c) >= disp.contrast(0xFFFFFF, c) else 0xFFFFFF


def readable(c, bg, fg):
    """c, moved towards the text colour until it stands out from the background"""
    for k in (0, 0.2, 0.4, 0.6, 0.8):
        m = mix(c, fg, k)
        if disp.contrast(m, bg) >= 3.5:
            return m
    return fg


def check(new, old):
    """-> cleaned look, what is missing stays as it is; another figure begins with its own colours. ValueError"""
    if not isinstance(new, dict):
        raise ValueError("look: object expected")
    out = dict(DEFAULT)
    out.update({k: old[k] for k in DEFAULT if k in old})
    for k in DEFAULT:
        if k not in new:
            continue
        v = new[k]
        if k in ("preset", "figure"):
            if v not in (PRESETS if k == "preset" else ORDER):
                raise ValueError("look: unknown " + k)
        elif v != "":
            c = disp.parse_color(v) if isinstance(v, str) and len(v) == 7 else None
            if c is None:
                raise ValueError("look: colour as #RRGGBB expected")
            v = "#{:06X}".format(c)
        out[k] = v
    if out["figure"] != old.get("figure", out["figure"]):
        for k in FIGURE:
            if k not in new:
                out[k] = ""
    return out


def colours(look, scheme=None):
    """All roles as numbers. scheme: colour scheme of the display ("display" -> "theme" of the settings)"""
    name = look["preset"]
    own = [disp.parse_color(look[r]) if look[r] else None for r in ROLES]
    if name == "display":                                # the tile looks like the others
        out = [disp.themed(gfx.CARD), disp.themed(disp.FG), disp.themed(disp.ACCENT)]
        name = (scheme or {}).get("preset")
    else:
        p = disp.THEME_PRESETS[name]
        text = disp.parse_color(p["text"])
        out = [mix(disp.parse_color(p["background"]), text, 0.1), text, disp.parse_color(p["accent"])]
    out += LIGHTS.get(name) or LIGHTS["standard"]
    bg, fg, accent = [a if b is None else b for a, b in zip(out, own)][:3]
    out += [mix(bg, fg, 0.11), mix(bg, accent, 0.28)]
    out += FIGURES[look["figure"]]
    return {r: a if b is None else b for r, a, b in zip(ROLES, out, own)}


def apply(look, scheme=None):
    """Before every picture; calculates only after a change"""
    key = (tuple(look[k] for k in DEFAULT), disp.themed(gfx.CARD), disp.themed(disp.FG), disp.themed(disp.ACCENT), (scheme or {}).get("preset"))
    if C.KEY == key:
        return
    r = colours(look, scheme)
    bg, fg = C.BG, C.FG = r["background"], r["text"]
    C.ACCENT, C.DIM, C.FAINT, C.LINE = readable(r["accent"], bg, fg), mix(bg, fg, 0.6), mix(bg, fg, 0.35), mix(bg, fg, 0.1)
    C.SHELL = r["shell"]
    C.SHADE, C.SHINE = mix(C.SHELL, 0, 0.24), mix(C.SHELL, 0xFFFFFF, 0.72)
    C.CHEEK = mix(0x0E121B, 0xFF7A8C, 0.32)
    C.MOOD = {"eyes": r["eyes"], "listen": r["listen"], "think": r["think"], "error": 0xFF7A5C}
    C.LABEL = {k: readable(v, bg, fg) for k, v in C.MOOD.items()}
    C.WARN = readable(disp.AMBER, bg, fg)
    C.BUBBLE, C.MINE = r["bubble"], r["question"]
    C.BUBBLE_INK, C.MINE_INK = ink(C.BUBBLE, fg), ink(C.MINE, fg)
    C.FIGURE, C.FIGURE_COLOURS = look["figure"], [r[k] for k in FIGURE]
    C.PLAIN = (bg, fg, C.ACCENT, C.BUBBLE, C.MINE)
    C.KEY = key
