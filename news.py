"""
Data source news: RSS and Atom feeds, setting app.news = [{"name": "Tagesschau", "url": "https://..."}, ...].
Only the beginning of a feed is loaded (the first ITEMS entries), every 15 min, one feed after the other and only
if a tile shows them. Everything is read as bytes; only headline, short text and time become text.
"""

import ai_widget
import hal
import httpc
import perf
from feed import Feed, parse_time

EVERY_S = 900
HOLD_S = 6 * 3600
MAX = 4
ITEMS = 8
TEXT_MAX = 300
MAX_BYTES = 30720
FEEDS = {}
_ENT = (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&nbsp;", " "), ("&auml;", "ä"), ("&ouml;", "ö"),
        ("&uuml;", "ü"), ("&Auml;", "Ä"), ("&Ouml;", "Ö"), ("&Uuml;", "Ü"), ("&szlig;", "ß"), ("&ndash;", "-"), ("&mdash;", "-"),
        ("&hellip;", "..."), ("&bdquo;", '"'), ("&ldquo;", '"'), ("&rdquo;", '"'), ("&lsquo;", "'"), ("&rsquo;", "'"),
        ("&euro;", "EUR"), ("&amp;", "&"))


def items(cfg):
    v = ((cfg or {}).get("app") or {}).get("news")
    return v if isinstance(v, list) else []


def check(lst):
    if not isinstance(lst, list) or len(lst) > MAX:
        raise ValueError("news: at most {} feeds".format(MAX))
    out = []
    for e in lst:
        u = str(e.get("url") or "").strip() if isinstance(e, dict) else ""
        if not 10 < len(u) <= 200 or not u.startswith(("http://", "https://")) or any(not "!" <= c <= "~" for c in u):
            raise ValueError("news: feed address must start with http:// or https://")
        try:
            host = httpc.split_url("http://" + u.split("://", 1)[1])[0]
        except ValueError:
            host = ""
        if not host:
            raise ValueError("news: feed address must start with http:// or https://")
        if any(o["url"] == u for o in out):
            raise ValueError("news: a feed is in the list twice")
        out.append({"name": str(e.get("name") or "").strip()[:16] or host[:16], "url": u})
    return out


def _tag(b, name):
    """Content of the first <name ...>...</name> in bytes, otherwise b''."""
    i = b.find(b"<" + name)
    while i >= 0 and b[i + 1 + len(name):i + 2 + len(name)] not in (b">", b" ", b"\n", b"\r", b"\t"):
        i = b.find(b"<" + name, i + 1)              # <content> is not <content:encoded>
    j = b.find(b">", i) if i >= 0 else -1
    k = b.find(b"</" + name + b">", j) if j >= 0 else -1
    return b[j + 1:k].strip() if k >= 0 else b""


def _decode(b):
    try:
        return b.decode()
    except ValueError:                              # old feed in ISO-8859-1 (or cut in the middle of a character)
        return "".join(chr(c) for c in b)


def _untag(s):
    out, i = [], 0
    while True:
        j = s.find("<", i)
        if j < 0:
            out.append(s[i:])
            return "".join(out)
        out.append(s[i:j])
        i = s.find(">", j) + 1
        if not i:
            return "".join(out)
        out.append(" ")


def _entities(s):
    if "&" not in s:
        return s
    for k, v in _ENT:
        s = s.replace(k, v)
    i = s.find("&#")
    while i >= 0:
        k = s.find(";", i)
        try:
            if not 0 < k - i <= 9:
                raise ValueError
            n = s[i + 2:k]
            s = s[:i] + chr(int(n[1:], 16) if n[0] in "xX" else int(n)) + s[k + 1:]
        except (ValueError, IndexError, OverflowError):
            i += 1
        i = s.find("&#", i)
    return s


def text(b, limit):
    """Field of a feed -> one line of ASCII without markup, at most limit characters."""
    if b.startswith(b"<![CDATA["):
        b = b[9:]
        if b.endswith(b"]]>"):
            b = b[:-3]
    s = _entities(_untag(_entities(_untag(_decode(b[:3000])))))         # the markup itself may be escaped
    s = ai_widget.to_ascii(" ".join(s.split()))
    if len(s) > limit:
        cut = s.rfind(" ", 0, limit)
        s = s[:cut if cut > limit // 2 else limit] + "..."
    return s


async def parse(b):
    """Feed (also a cut one) -> [{"title", "text", "time"}], newest first as in the feed."""
    atom = b.find(b"<item") < 0
    start, end = (b"<entry", b"</entry>") if atom else (b"<item", b"</item>")
    out, pos = [], b.find(start)
    while pos >= 0 and len(out) < ITEMS:
        stop = b.find(end, pos)
        if stop < 0:
            break
        e = b[pos:stop]
        title = text(_tag(e, b"title"), 160)
        await hal.sleep_ms(0)
        if title:
            body = text(_tag(e, b"summary") or _tag(e, b"content") if atom else _tag(e, b"description"), TEXT_MAX)
            when = (_tag(e, b"published") or _tag(e, b"updated")) if atom else (_tag(e, b"pubDate") or _tag(e, b"dc:date"))
            out.append({"title": title, "text": "" if body == title else body, "time": parse_time(_decode(when[:40]))})
            await hal.sleep_ms(0)
        pos = b.find(start, stop)
    if not out:
        raise ValueError("no news in the answer - not a feed?")
    return out


def view(url):
    f = FEEDS.get(url)
    return f.view(url) if f else {"kind": "wait", "data": None, "age_s": None, "error": ""}


def merged(cfg):
    """Items of all feeds, newest first -> ([{..., "src", "ok"}], worst state of all feeds)"""
    out, kinds = [], []
    for e in items(cfg):
        v = view(e["url"])
        kinds.append(v["kind"])
        for n in v["data"] or ():
            out.append(dict(n, src=ai_widget.to_ascii(e["name"]), ok=v["kind"] == "ok"))
    out.sort(key=lambda n: -(n["time"] or 0))
    kind = "none" if not kinds else ("ok" if "ok" in kinds else ("stale" if out else ("wait" if "wait" in kinds else "error")))
    return out, kind


async def fetch(url, fetcher=None):
    f = FEEDS.get(url)
    if f is None:
        f = FEEDS[url] = Feed()

    async def get():
        return await parse(await (fetcher or httpc.get_bytes)(url, 15000, MAX_BYTES, {"User-Agent": "Mozilla/5.0", "Accept": "*/*"},
                                                              (b"</item>", b"</entry>", ITEMS)))
    await f.load(url, get, EVERY_S, HOLD_S)


async def run(get_cfg, wanted):
    while True:
        lst = [e["url"] for e in items(get_cfg())]
        for u in [u for u in FEEDS if u not in lst]:
            del FEEDS[u]
        for u in lst if wanted() else ():
            f = FEEDS.get(u)
            if f is None or f.due(u):
                perf.begin("news_fetch")
                await fetch(u)
                await hal.sleep_ms(300)
        await hal.sleep_ms(1000)
