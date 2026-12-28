"""AI assessment for the clock page.

Source: GET http://<host>:5036/api/widget of an AI/status service (format: README). The answer is read
tolerantly: level 0-3 (or "status" instead), status_text, health/score, headline/title, summary/text,
summary_source (ki = AI, regel = rule), summary_age_s, data_age_s, rack.

Without an address the clock page shows the state of the device on the right (screens._right_model).
Only asked while the split clock page or an AI tile needs it and an address is set.
"""

import hal
import httpc

POLL_MS = 25000
TIMEOUT_MS = 5000
MAX_BYTES = 24576
STALE_S = 300            # older than 5 min -> grey ("out of date")

# last request: url, ok, data (parsed), error, mono (ticks_ms of the fetch)
STATE = {"url": "", "ok": None, "data": None, "error": "", "mono": None, "version": 0}

TEXT = {
    "de": {"levels": ("Normal", "Beobachten", "Warnung", "Kritisch"), "unknown": "Unbekannt",
           "own_levels": ("Normal", "Hinweis", "Warnung", "Alarm"),
           "title": "KI-Status", "text": "KI-Einschaetzung", "error": "KI-Quelle nicht erreichbar",
           "wait": "Warte auf die KI-Quelle ...", "nodata": "Keine Einschaetzung in der Antwort",
           "source": {"ki": "KI", "ki-analyse": "KI-Analyse", "regel": "Regel (ohne KI)"},
           "stale": "veraltet", "ago": "vor {}", "now": "gerade eben", "own": "Zustand (ohne KI)",
           "no_alarms": "Keine aktiven Alarme oder Warnungen."},
    "en": {"levels": ("Normal", "Watch", "Warning", "Critical"), "unknown": "Unknown",
           "own_levels": ("Normal", "Notice", "Warning", "Alarm"),
           "title": "AI status", "text": "AI assessment", "error": "AI source not reachable",
           "wait": "Waiting for the AI source ...", "nodata": "No assessment in the answer",
           "source": {"ki": "AI", "ki-analyse": "AI analysis", "regel": "Rule (no AI)"},
           "stale": "stale", "ago": "{} ago", "now": "just now", "own": "Device state (no AI)",
           "no_alarms": "No active alarms or warnings."},
}

COLORS = {0: 0x3FB950, 1: 0xF5B942, 2: 0xF0883E, 3: 0xFF5555}
WANTED = []              # further users: f(cfg) -> True if the AI data is needed (AI tile)

_STATUS_LEVELS = {"ok": 0, "normal": 0, "good": 0, "green": 0,
                  "watch": 1, "notice": 1, "info": 1, "hint": 1, "yellow": 1,
                  "warn": 2, "warning": 2, "orange": 2,
                  "critical": 3, "crit": 3, "alarm": 3, "error": 3, "red": 3}


# Fonts of the display are ASCII only (0x20-0x7E): rewrite the texts of the source
_TRANSLIT = {
    "ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss",
    "é": "e", "è": "e", "ê": "e", "á": "a", "à": "a", "ó": "o", "ú": "u", "ç": "c", "ñ": "n",
    "’": "'", "‘": "'", "“": '"', "”": '"', "„": '"', "–": "-", "—": "-", "…": "...",
    "·": "-", "•": "-", "Ω": "Ohm", "↑": "+", "↓": "-", "→": "->", "←": "<-",
    "°": "", "³": "3", "²": "2", "µ": "u", "×": "x", "≥": ">=", "≤": "<=", "≈": "~", "±": "+/-",
    "\u00a0": " ", "\u202f": " ",
}


def to_ascii(s):
    s = str(s or "")
    if len(s.encode()) == len(s):
        return s
    for k, v in _TRANSLIT.items():
        if k in s:
            s = s.replace(k, v)
    return "".join(ch if ord(ch) < 128 else "?" for ch in s)


def texts(cfg):
    return TEXT.get(((cfg or {}).get("ai") or {}).get("lang"), TEXT["de"])


def level_text(cfg, level):
    t = texts(cfg)
    return t["levels"][level] if level is not None and 0 <= level <= 3 else t["unknown"]


def ago(sec, cfg=None):
    """'5 min ago' (German: 'vor 5 min')."""
    if sec is None:
        return ""
    t = texts(cfg)
    sec = max(0, int(sec))
    if sec < 90:
        return t["now"]
    if sec < 5400:
        v = "{} min".format(sec // 60)
    elif sec < 172800:
        v = "{} h".format(sec // 3600)
    else:
        v = "{} d".format(sec // 86400)
    return t["ago"].format(v)


def normalize_url(u):
    """'192.168.1.10:5036' -> 'http://192.168.1.10:5036/api/widget'; '' stays ''."""
    u = str(u or "").strip()
    if not u:
        return ""
    if "://" not in u:
        u = "http://" + u
    if not u.startswith("http://"):
        raise ValueError("only http:// is supported")
    rest = u[7:]
    if "/" not in rest.rstrip("/"):
        u = "http://" + rest.rstrip("/") + "/api/widget"
    host = u[7:].split("/", 1)[0]
    if not host or " " in u:
        raise ValueError("invalid address")
    return u


def url(cfg):
    try:
        return normalize_url(((cfg or {}).get("ai") or {}).get("url"))
    except ValueError:
        return ""


def clock_split(cfg):
    """Split clock page (logo + time on the left, light + text on the right)?"""
    return bool((((cfg or {}).get("widgets") or {}).get("clock") or {}).get("ai", True))


def wanted(cfg):
    return clock_split(cfg) or any(f(cfg) for f in WANTED)


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _first(*vals):
    for v in vals:
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def parse(data):
    """Answer -> dict for the display. Raises ValueError if there is nothing usable in it."""
    if not isinstance(data, dict):
        raise ValueError("answer is not a JSON object")
    advice = data.get("advice") if isinstance(data.get("advice"), dict) else {}
    level = None
    lv = _num(data.get("level"))
    if lv is not None:
        level = int(lv)
    if level is None:
        level = _STATUS_LEVELS.get(str(data.get("status") or "").strip().lower())
    headline = _first(data.get("headline"), data.get("title"), advice.get("title"))
    summary = _first(data.get("summary"), data.get("text"), data.get("message"), advice.get("text"))
    if level is None and not headline and not summary:
        raise ValueError("answer without level/status/headline/summary")
    if level is not None:
        level = max(0, min(3, level))
    health = _num(data.get("health"))
    if health is None:
        health = _num(data.get("score"))
    src = str(data.get("summary_source") or "").strip().lower() or None
    return {"level": level, "status_text": to_ascii(_first(data.get("status_text"), data.get("level_text"))),
            "health": health, "headline": to_ascii(headline), "summary": to_ascii(summary), "summary_source": src,
            "summary_age_s": _num(data.get("summary_age_s")), "data_age_s": _num(data.get("data_age_s")),
            "rack": to_ascii(_first(data.get("rack"), data.get("name")))}


def view(cfg):
    """State for the clock page -> {"kind": nourl|wait|error|ok|stale, "level", "data", "age_s", "error"}.
    Age of the data = age according to the source + time since the fetch."""
    u = url(cfg)
    if not u:
        return {"kind": "nourl", "level": None}
    if STATE["url"] != u or STATE["ok"] is None:
        return {"kind": "wait", "level": None}
    if not STATE["ok"]:
        return {"kind": "error", "level": None, "error": STATE["error"]}
    since = hal.ticks_diff(hal.ticks_ms(), STATE["mono"]) / 1000.0
    d = dict(STATE["data"])
    for k in ("summary_age_s", "data_age_s"):
        if d.get(k) is not None:
            d[k] = d[k] + since
    age = d["data_age_s"] if d.get("data_age_s") is not None else since
    try:
        limit = float(((cfg or {}).get("ai") or {}).get("stale_s") or STALE_S)
    except (TypeError, ValueError):
        limit = STALE_S
    if age > limit:
        return {"kind": "stale", "level": None, "data": d, "age_s": age}
    return {"kind": "ok", "level": d.get("level"), "data": d, "age_s": age}


async def fetch(u, fetcher=None):
    """Ask once -> update STATE."""
    try:
        raw = await (fetcher or httpc.get_json)(u, TIMEOUT_MS, MAX_BYTES)
        STATE.update(url=u, ok=True, data=parse(raw), error="", mono=hal.ticks_ms())
    except Exception as e:
        msg = str(e) or e.__class__.__name__
        try:
            msg = httpc.describe(e) if not isinstance(e, ValueError) else msg
        except Exception:
            pass
        STATE.update(url=u, ok=False, data=None, error=msg[:120], mono=hal.ticks_ms())
    STATE["version"] += 1


async def run(cfg):
    """Only asks while the split clock page or an AI tile needs the data and an address is set."""
    while True:
        u = url(cfg)
        if u and wanted(cfg):
            try:
                import perf
                perf.begin("ai_fetch")
            except ImportError:
                pass
            await fetch(u)
            for _ in range(POLL_MS // 1000):      # new address in the web interface -> ask at once
                await hal.sleep_ms(1000)
                if url(cfg) != u:
                    break
        else:
            if STATE["url"]:
                STATE.update(url="", ok=None, data=None, error="", mono=None)
                STATE["version"] += 1
            await hal.sleep_ms(5000)
