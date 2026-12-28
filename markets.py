"""
Data source markets: Yahoo Finance (unofficial interface, no key): shares, indices, currencies, crypto.
Setting app.markets = [{"symbol": "^GDAXI", "name": "DAX"}, ...]. Every 5 min, one value after the other.
"""

import ai_widget
import hal
import httpc
import perf
from feed import Feed, num, quote, search_text

EVERY_S = 300
HOLD_S = 6 * 3600
MAX = 8
NAME_MAX = 16
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}?range=1d&interval=30m"
UA = {"User-Agent": "Mozilla/5.0"}          # without this name the service refuses
_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789^.-=&"
FEEDS = {}


def items(cfg):
    v = ((cfg or {}).get("app") or {}).get("markets")
    return v if isinstance(v, list) else []


def check(lst):
    if not isinstance(lst, list) or len(lst) > MAX:
        raise ValueError("markets: at most {} symbols".format(MAX))
    out, seen = [], set()
    for e in lst:
        s = str(e.get("symbol") or "").strip().upper() if isinstance(e, dict) else ""
        if not s or len(s) > 20 or any(c not in _CHARS for c in s):
            raise ValueError("markets: symbol not valid")
        if s in seen:
            raise ValueError("markets: {} is in the list twice".format(s))
        seen.add(s)
        out.append({"symbol": s, "name": str(e.get("name") or "").strip()[:NAME_MAX] or s[:NAME_MAX]})
    return out


def parse(raw):
    ch = raw.get("chart") if isinstance(raw, dict) else None
    res = ch.get("result") if isinstance(ch, dict) else None
    if not res or not isinstance(res[0], dict):
        raise ValueError("answer without a price")
    m = res[0].get("meta") or {}
    price = num(m.get("regularMarketPrice"), 0, 1e12)
    if price is None:
        raise ValueError("answer without a price")
    prev = num(m.get("previousClose"), 1e-9, 1e12) or num(m.get("chartPreviousClose"), 1e-9, 1e12)
    chg = num(m.get("regularMarketChangePercent"), -100, 1e6)
    if chg is None and prev:
        chg = (price - prev) / prev * 100
    try:
        curve = res[0]["indicators"]["quote"][0]["close"]
    except (KeyError, IndexError, TypeError):
        curve = None
    return {"price": price, "chg": chg, "time": num(m.get("regularMarketTime"), 0, 1 << 40),
            "cur": "" if m.get("instrumentType") == "INDEX" else ai_widget.to_ascii(m.get("currency"))[:4],
            "curve": [x for x in curve or () if num(x, 0, 1e12) is not None][-64:]}


def view(symbol):
    f = FEEDS.get(symbol)
    return f.view(symbol) if f else {"kind": "wait", "data": None, "age_s": None, "error": ""}


async def fetch(symbol, fetcher=None):
    f = FEEDS.get(symbol)
    if f is None:
        f = FEEDS[symbol] = Feed()

    async def get():
        try:
            return parse(await (fetcher or httpc.get_json)(URL.format(quote(symbol)), 12000, 24576, UA))
        except httpc.HTTPError as e:
            if str(e) == "HTTP 404":
                raise ValueError("unknown symbol")
            raise
    await f.load(symbol, get, EVERY_S, HOLD_S)


async def search(q, fetcher=None):
    """Securities for a search text (already %-encoded) -> [{"symbol", "name", "area"}]"""
    raw = await (fetcher or httpc.get_json)("https://query1.finance.yahoo.com/v1/finance/search?quotesCount=6&newsCount=0&listsCount=0&q="
                                            + search_text(q), 12000, 24576, UA)
    out = []
    for r in (raw.get("quotes") if isinstance(raw, dict) else None) or ():
        s = str(r.get("symbol") or "")
        if s and all(c in _CHARS for c in s):
            out.append({"symbol": s, "name": r.get("longname") or " ".join(str(r.get("shortname") or s).split()),
                        "area": " - ".join(x for x in (r.get("typeDisp"), r.get("exchDisp")) if x)})
    return out


async def run(get_cfg):
    while True:
        lst = [e["symbol"] for e in items(get_cfg())]
        for s in [s for s in FEEDS if s not in lst]:
            del FEEDS[s]
        for s in lst:
            f = FEEDS.get(s)
            if f is None or f.due(s):
                perf.begin("markets_fetch")
                await fetch(s)
                await hal.sleep_ms(300)      # let display and web have their turn
        await hal.sleep_ms(1000)
