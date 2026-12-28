"""
Data sources on the home server, setting app.server = {"host", "pc"}:
  host  Magic Mirror (port 5031): /api/shopping-list, /api/todo-list, /api/server-status (Docker containers),
        /api/quote (own quotes), /api/defcon, /api/ews (the source itself sends 600 KB, too much for the Tab5)
  pc    AIDA service (port 81):   /sse -- one line "data: Page0|{|}Simple1|CPU usage 8^{|}..." per request, fixed places
Every source is only asked if a tile shows it.

Writing happens only when an item is ticked off (toggle -> write): the Magic Mirror only accepts complete lists. So the list
is read again right before and sent back byte by byte unchanged, only the one item gets a new "done".
Never encode it again: json.dumps of MicroPython destroys emojis (surrogate pairs \\ud83c\\udf55).
"""

import json

import ai_widget
import hal
import httpc
import perf
import quotes
from feed import Feed, num, parse_time

ITEMS_MAX = 60
_SLOTS = {1: ("cpu", 0, 100), 3: ("cpu_t", 1, 130), 5: ("gpu", 0, 100), 7: ("gpu_t", 1, 130)}     # temperature 0 = no sensor


def normalize_host(v, port):
    """'http://192.168.1.10:5031/x' -> '192.168.1.10:5031'; without a port, port counts; '' stays ''. Raises ValueError."""
    s = str(v or "").strip()
    if not s:
        return ""
    if s.lower().startswith("https:"):
        raise ValueError("server address: only http:// is supported")
    host = httpc.clean_host(s)
    name, colon, p = host.partition(":")
    if not name or len(host) > 64 or any(not ("a" <= c.lower() <= "z" or c.isdigit() or c in ".-_") for c in name) \
            or colon and not (p.isdigit() and 0 < int(p) < 65536):
        raise ValueError("server address: IP address or host name expected")
    return host if colon else "{}:{}".format(name, port)


def check(s):
    if not isinstance(s, dict):
        raise ValueError("server: object expected")
    return {"host": normalize_host(s.get("host"), 5031), "pc": normalize_host(s.get("pc"), 81)}


def _json(b):
    try:
        d = json.loads(b)
    except ValueError:
        raise ValueError("answer is not JSON - wrong address?")
    if not isinstance(d, dict):
        raise ValueError("answer is not JSON - wrong address?")
    if d.get("ok") is False:
        raise ValueError(ai_widget.to_ascii(d.get("msg") or "server reports an error")[:100])
    return d


def parse_list(b):
    """-> [(text, done, section, place, original text, being saved)], open items first, otherwise the order of the list.
    Section = done when read: what was just ticked off stays in its place until the list is read again."""
    lst = _json(b).get("items")
    if not isinstance(lst, list):
        raise ValueError("answer without a list")
    out = [(ai_widget.to_ascii(" ".join(str(e.get("text") or "").split()))[:80], bool(e.get("done")), bool(e.get("done")), i, str(e.get("text")), False)
           for i, e in enumerate(lst[:ITEMS_MAX]) if isinstance(e, dict) and str(e.get("text") or "").strip()]
    return [e for e in out if not e[1]] + [e for e in out if e[1]]


def parse_docker(b):
    lst = _json(b).get("containers")
    if not isinstance(lst, list):
        raise ValueError("answer without a list of containers")
    return [(ai_widget.to_ascii(e.get("name"))[:40], ai_widget.to_ascii(e.get("status"))[:16]) for e in lst if isinstance(e, dict) and e.get("name")]


def parse_pc(b):
    """-> {"cpu", "cpu_t", "gpu", "gpu_t"}; missing values None"""
    out = {"cpu": None, "cpu_t": None, "gpu": None, "gpu_t": None}
    text = b.decode()
    if "Simple1|" not in text:
        raise ValueError("answer without PC values - wrong address?")
    for seg in text.split("{|}"):
        slot, bar, val = seg.strip().partition("|")
        try:
            name, lo, hi = _SLOTS[int(slot[6:])]
            out[name] = num(float(val.rstrip("^").split()[-1]), lo, hi)
        except (ValueError, KeyError, IndexError):
            pass                                     # empty place or text like "TRIAL"
    return out


DEFCON_OLD_S, EWS_OLD_S = 7 * 86400, 6 * 3600


def parse_quote(b):
    q = _json(b).get("quote")
    if not isinstance(q, dict):
        raise ValueError("answer without a quote")
    return quotes.clean(q.get("text"), q.get("author"))


def parse_defcon(b):
    """Private assessment (source: setting in the Magic Mirror), 1 = critical ... 5 = calm"""
    d = _json(b)
    lst = [(ai_widget.to_ascii(r.get("name"))[:24], num(r.get("value"), 0, 9)) for r in d.get("regions") or () if isinstance(r, dict) and r.get("name")]
    lst = [r for r in lst if r[1] is not None]
    if not lst:
        raise ValueError("answer without DEFCON values")
    return {"regions": lst[:24], "time": parse_time(d.get("updated"))}


def parse_ews(b):
    d = _json(b)
    if not d.get("alertLevel"):
        raise ValueError("answer without EWS values")
    return {"alert": ai_widget.to_ascii(d["alertLevel"])[:16], "level": num(d.get("emergencyLevel"), 0, 99), "n": num(d.get("concurrentCount"), 0, 1000000),
            "mean": num(d.get("baselineMean"), 0, 1000000), "time": parse_time(d.get("asOf"))}


# source -> (setting, path, evaluation, every s, last value stays s)
SOURCES = {"shopping": ("host", "/api/shopping-list", parse_list, 20, 86400), "todo": ("host", "/api/todo-list", parse_list, 20, 86400),
           "docker": ("host", "/api/server-status", parse_docker, 30, 300), "pc": ("pc", "/sse", parse_pc, 10, 60),
           "quote": ("host", "/api/quote", parse_quote, 1800, 86400), "defcon": ("host", "/api/defcon", parse_defcon, 900, 86400),
           "ews": ("host", "/api/ews", parse_ews, 300, 21600)}
FEEDS = {k: Feed() for k in SOURCES}


def host(cfg, src):
    return (((cfg or {}).get("app") or {}).get("server") or {}).get(SOURCES[src][0]) or ""


def view(cfg, src):
    """like Feed.view, plus kind "none" without an address"""
    h = host(cfg, src)
    return FEEDS[src].view(h) if h else {"kind": "none", "data": None, "age_s": None, "error": ""}


async def fetch(h, src, fetcher=None):
    _, path, parse, every, hold = SOURCES[src]
    f = FEEDS[src]

    async def get():
        return parse(await (fetcher or httpc.get_bytes)("http://" + h + path, 5000, 24576))
    await f.load(h, get, every, hold)
    for h2, s2, e in PENDING:                        # tapped while reading
        if (h2, s2) == (h, src):
            _mark(f, e, e[1], True)
    if not f.ok:                                     # do not wait 15 min in the home network: the server was only restarted
        f.next = hal.ticks_add(hal.ticks_ms(), 60000)


# ---------------------------------------------------------------------
# Ticking off
# ---------------------------------------------------------------------
PENDING = []                     # (address, source, item with its new state), run() works through them in order
FAILED = {}                      # source -> ticks_ms until when "not saved" is shown
ON_CHANGE = []                   # f() after saving: refresh the display
RESORT_MS = 5000


def _mark(f, e, done, pend):
    for i, x in enumerate(f.data or ()):
        if x[3:5] == e[3:5]:
            f.data[i] = (x[0], done, x[2], x[3], x[4], pend)


def toggle(cfg, src, e):
    """Tick off item e (from view) or open it again. -> True = queued"""
    h, f = host(cfg, src), FEEDS[src]
    if not h or f.key != h or e[5] or len(PENDING) >= 20 or not any(x[3:5] == e[3:5] and x[1] == e[1] and not x[5] for x in f.data or ()):
        return False
    e = (e[0], not e[1], e[2], e[3], e[4], True)
    _mark(f, e, e[1], True)
    PENDING.append((h, src, e))
    return True


def failed(src):
    t = FAILED.get(src)
    return t is not None and hal.ticks_diff(t, hal.ticks_ms()) > 0


async def split_items(b):
    """Answer {"items": [{...}, ...]} -> bytes of every item, unchanged. Raises ValueError."""
    k = b.find(b'"items"')
    a = b.find(b"[", k)
    if k < 0 or a < 0:
        raise ValueError("answer without a list")
    out, depth, text, esc, start = [], 0, False, False, a + 1
    for i in range(a + 1, len(b)):
        c = b[i]
        if not i & 2047:
            await hal.sleep_ms(1)
        if text:
            if esc:
                esc = False
            elif c == 0x5C:
                esc = True
            elif c == 0x22:
                text = False
        elif c == 0x22:
            text = True
        elif c in (0x7B, 0x5B):
            depth += 1
        elif depth and c in (0x7D, 0x5D):
            depth -= 1
        elif not depth and c in (0x2C, 0x5D):
            part = b[start:i].strip()
            if part:
                out.append(part)
            if c == 0x5D:
                return out
            start = i + 1
    raise ValueError("answer without a list")


async def post_bytes(h, path, body, timeout_ms=5000):
    name, port, p = httpc.split_url("http://" + h + path)
    status, ans = await httpc.request("POST", name, port, p, body, {"Content-Type": "application/json"}, timeout_ms, 24576)
    if status != 200:
        raise httpc.HTTPError("HTTP {}".format(status))
    return ans


async def _write(h, path, e, get, post):
    b = await get("http://" + h + path, 5000, 24576)
    items = _json(b).get("items")
    parts = await split_items(b)
    if not isinstance(items, list) or len(items) != len(parts):
        raise ValueError("answer without a list")

    def fits(k, done):
        x = items[k]
        return isinstance(x, dict) and str(x.get("text")) == e[4] and bool(x.get("done")) == done
    if e[3] < len(items) and fits(e[3], e[1]):
        return                                       # somebody else has already done it in the meantime
    k = e[3] if e[3] < len(items) and fits(e[3], not e[1]) else None
    if k is None:                                    # the list has moved: find the item again by its text
        for i in range(len(items)):
            if fits(i, not e[1]):
                k = i
                break
        else:
            if any(fits(i, e[1]) for i in range(len(items))):
                return
            raise ValueError("entry is no longer on the list")
    # duplicate key: the last one counts (Python and JavaScript); everything else stays byte by byte
    parts[k] = parts[k][:-1].rstrip() + b',"done":' + (b"true" if e[1] else b"false") + b"}"
    _json(await post(h, path, b'{"items":[' + b",".join(parts) + b"]}"))


async def write(h, src, e, get=None, post=None):
    f = FEEDS[src]
    try:
        await _write(h, SOURCES[src][1], e, get or httpc.get_bytes, post or post_bytes)
        ok = True
        FAILED.pop(src, None)
    except Exception as x:
        print("list", src, "not saved:", str(x) if isinstance(x, ValueError) else httpc.describe(x))
        ok = False
        FAILED[src] = hal.ticks_add(hal.ticks_ms(), 8000)
    if f.key == h:
        _mark(f, e, e[1] if ok else not e[1], False)
        f.next = hal.ticks_add(hal.ticks_ms(), RESORT_MS if ok else 0)      # afterwards the state of the server is shown again
    for g in ON_CHANGE:
        g()


async def run(get_cfg, shown):
    """shown(src) -> True if a tile shows the source"""
    while True:
        for src in SOURCES:
            while PENDING:
                perf.begin("list_write")
                await write(*PENDING[0])
                PENDING.pop(0)
            h = host(get_cfg(), src)
            if h and shown(src) and FEEDS[src].due(h):
                perf.begin("server_fetch")
                await fetch(h, src)
                await hal.sleep_ms(50)
        for _ in range(20):
            if PENDING:
                break
            await hal.sleep_ms(50)
