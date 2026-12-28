"""
Data source Google Calendar: "Secret address in iCal format", setting app.calendars = [{"name", "ical_url"}, ...].
The address is secret (whoever knows it reads everything): SECRET_KEYS, never in messages, sent only over a connection with
a verified certificate (ca_google.py). Google always sends the whole calendar; it is read in pieces (ics.py) and only the
events of the next days stay in memory. Every 30 min, only if a tile shows it and the clock is set.
"""

import ai_widget
import ca_google
import hal
import httpc
import ics
import ntp_clock
import perf
from feed import Feed

EVERY_S = 1800
HOLD_S = 24 * 3600
MAX = 3
NAME_MAX = 16
HOST = "https://calendar.google.com/calendar/ical/"
FEEDS = {}


def items(cfg):
    v = ((cfg or {}).get("app") or {}).get("calendars")
    return v if isinstance(v, list) else []


def check(lst, old=()):
    """Check the list; if ical_url is missing, the stored one of the same name counts."""
    if not isinstance(lst, list) or len(lst) > MAX:
        raise ValueError("calendar: at most {} calendars".format(MAX))
    have = {e["name"]: e["ical_url"] for e in old}
    out = []
    for e in lst:
        if not isinstance(e, dict):
            raise ValueError("calendar: paste the secret address in iCal format from the Google Calendar settings")
        name = str(e.get("name") or "").strip()[:NAME_MAX] or "Google"
        u = str(e.get("ical_url") or have.get(name) or "").strip()
        if u.startswith("https://www.google.com/calendar/ical/"):          # old spelling, only redirects
            u = HOST + u[len("https://www.google.com/calendar/ical/"):]
        if not u.startswith(HOST) or not u.endswith(".ics") or len(u) > 400 or any(not "!" <= c <= "~" for c in u):
            raise ValueError("calendar: paste the secret address in iCal format from the Google Calendar settings")
        if any(o["name"] == name for o in out):
            raise ValueError("calendar: every calendar needs its own name")
        out.append({"name": name, "ical_url": u})
    return out


def view(url):
    f = FEEDS.get(url)
    return f.view(url) if f else {"kind": "wait", "data": None, "age_s": None, "error": ""}


def merged(cfg):
    """Current and coming events of all calendars -> ([{"title", "allday", "a", "b", "sort", "cal", "ok"}], state).
    If one of the calendars is missing, the state is not "ok"."""
    now = ntp_clock.unix_time()
    today = ics.local_day(now, cfg.get("general") or {})
    out, kinds = [], []
    for e in items(cfg):
        v = view(e["ical_url"])
        kinds.append(v["kind"])
        for n in (v["data"] or {}).get("events", ()):
            if (n["b"] > today) if n["allday"] else (max(n["b"], n["a"] + 60) > now):
                out.append(dict(n, cal=ai_widget.to_ascii(e["name"]), ok=v["kind"] == "ok"))
    out.sort(key=lambda n: n["sort"])
    for k in ("error", "stale", "wait", "ok"):
        if k in kinds:
            return out, k
    return out, "none"


async def fetch(url, general, streamer=None):
    f = FEEDS.get(url)
    if f is None:
        f = FEEDS[url] = Feed()

    async def get():
        p = ics.Parser(ntp_clock.unix_time(), general)
        await (streamer or httpc.stream)(url, p.feed, ca_google.roots())
        return await p.result()
    await f.load(url, get, EVERY_S, HOLD_S)


async def run(get_cfg, wanted):
    while True:
        cfg = get_cfg()
        lst = [e["ical_url"] for e in items(cfg)]
        for u in [u for u in FEEDS if u not in lst]:
            del FEEDS[u]
        for u in lst if wanted() and ntp_clock.is_synced() else ():
            f = FEEDS.get(u)
            if f is None or f.due(u):
                perf.begin("calendar_fetch")
                await fetch(u, cfg.get("general") or {})
                await hal.sleep_ms(300)
        await hal.sleep_ms(1000)
