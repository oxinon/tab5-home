"""Texts for the display. The fonts of the firmware only contain ASCII: umlauts are drawn as letter plus two dots (tiles_bot.py), everything else is
replaced by something readable. Texts of the server and of the model are foreign input: always through shown()."""

_PLAIN = {
    "ß": "ss", "ẞ": "SS", "–": "-", "—": "-", "‐": "-", "‑": "-", "−": "-", "’": "'", "‘": "'", "‚": ",", "´": "'", "`": "'",
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"', "‹": "<", "›": ">", "…": "...", "•": "*", "·": "-", "°": " deg",
    "€": "EUR", "£": "GBP", "µ": "u", "μ": "u", "²": "2", "³": "3", "½": "1/2", "¼": "1/4", "¾": "3/4", "×": "x", "÷": "/",
    "±": "+/-", "≈": "~", "≤": "<=", "≥": ">=", "→": "->", "←": "<-", "↑": "^", "↓": "v", "↔": "<->", "§": "Par.", "©": "(c)", "®": "(r)",
    "™": "(tm)", "✓": "(ok)", "✔": "(ok)", "✗": "(x)", "\u00a0": " ", "\u202f": " ", "\u2009": " ",
    "æ": "ae", "Æ": "AE", "ø": "o", "Ø": "O", "œ": "oe", "Œ": "OE", "đ": "d", "ł": "l", "Ł": "L", "ı": "i",
    "👍": "(+1)", "👎": "(-1)", "👋": "(hi)", "🙏": "(thanks)", "👌": "(ok)", "✅": "(ok)", "❌": "(x)", "❤": "<3", "💚": "<3", "💙": "<3",
    "😀": ":D", "😃": ":D", "😄": ":D", "😁": ":D", "😆": ":D", "😂": ":'D", "🤣": ":'D", "😅": ":D", "🙂": ":)", "😊": ":)", "☺": ":)",
    "😉": ";)", "😎": "B)", "😍": "<3", "😘": ":*", "😜": ";P", "😛": ":P", "🙁": ":(", "☹": ":(", "😢": ":'(", "😭": ":'(", "😮": ":O",
    "😱": ":O", "😡": ">:(", "🤔": "(hmm)", "🤷": "(shrug)", "🎉": "(party)", "🔥": "(fire)", "☀": "(sun)", "🌞": "(sun)", "🌧": "(rain)",
    "❄": "(snow)", "⚡": "(flash)", "⚠": "(!)", "📡": "(antenna)", "🏠": "(home)", "🚗": "(car)", "🔋": "(battery)",
}
_BASE = (("AÀÁÂÃÅĀĂĄ", "A"), ("CÇĆČ", "C"), ("DĎ", "D"), ("EÈÉÊËĒĖĘĚ", "E"), ("GĞĢ", "G"), ("IÌÍÎÏĪĮİ", "I"), ("NÑŃŇ", "N"),
         ("OÒÓÔÕŌŐ", "O"), ("RŘ", "R"), ("SŚŠŞȘ", "S"), ("TŤȚŢ", "T"), ("UÙÚÛŪŮŰŲ", "U"), ("YÝŸ", "Y"), ("ZŹŻŽ", "Z"),
         ("aàáâãåāăą", "a"), ("cçćč", "c"), ("dď", "d"), ("eèéêëēėęě", "e"), ("gğģ", "g"), ("iìíîïīį", "i"), ("nñńň", "n"),
         ("oòóôõōő", "o"), ("rř", "r"), ("sśšşș", "s"), ("tťțţ", "t"), ("uùúûūůűų", "u"), ("yýÿ", "y"), ("zźżž", "z"))
for _from, _to in _BASE:
    for _c in _from:
        if ord(_c) > 127:
            _PLAIN[_c] = _to
UMLAUT = {"ä": "a", "ö": "o", "ü": "u", "Ä": "A", "Ö": "O", "Ü": "U"}
_COMBINED = {"a": "ä", "o": "ö", "u": "ü", "A": "Ä", "O": "Ö", "U": "Ü"}

# size in px -> (y of the dots over small letters, over capitals, size of a dot, half the distance between the dots), from the glyph tables of the firmware
DOTS = {24: (4, 1, 3, 4), 40: (6, 2, 4, 6)}


def clean(text):
    """A single line without control characters and without characters that reverse the text direction."""
    text = str(text or "")
    for ch in text:
        c = ord(ch)
        if c < 32 or 127 <= c < 160 or c >= 0x200B:
            break
    else:
        return text.strip()
    out = []
    for ch in text.replace("\r\n", "\n"):
        c = ord(ch)
        if c < 32 or 127 <= c < 160 or c in (0x2028, 0x2029):
            out.append(" ")
        elif c in (0x200B, 0x200E, 0x200F, 0xFEFF) or 0x202A <= c <= 0x202E or 0x2060 <= c <= 0x206F or 0xD800 <= c < 0xE000:
            continue
        else:
            out.append(ch)
    return "".join(out).strip()


def shown(text):
    """What the display can draw of a text: ASCII and umlauts."""
    text = str(text or "")
    if len(text.encode()) == len(text):
        return text
    out = []
    for ch in text:
        c = ord(ch)
        if c < 128 or ch in UMLAUT:
            out.append(ch)
        elif ch in _PLAIN:
            out.append(_PLAIN[ch])
        elif c == 0x308:                                     # combining dots, as sent by macOS and iOS
            if out and out[-1] in _COMBINED:
                out[-1] = _COMBINED[out[-1]]
        elif 0x300 <= c < 0x370 or c in (0x200C, 0x200D) or 0xFE00 <= c < 0xFE10 or 0x1F3FB <= c < 0x1F400 or c >= 0xE0000:
            continue                                         # accents and parts of emoji sequences
        elif c >= 0x2190 and not 0x2E80 <= c < 0xFE00:
            if not (out and out[-1] == "(*)"):
                out.append("(*)")                            # some other emoji or symbol
        elif not (out and out[-1] == "?"):
            out.append("?")
    return "".join(out)


def ascii_of(s):
    """The letters of a shown() text without the dots, for measuring and drawing."""
    if len(s.encode()) == len(s):
        return s
    return "".join(UMLAUT.get(ch, ch) for ch in s)
