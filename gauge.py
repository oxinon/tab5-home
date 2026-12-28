"""
Data source water level: PEGELONLINE of the German waterways administration (no key), setting
app.gauge {name, uuid}. One station, every 15 min. Setting up the connection to this server holds up the Tab5 for ~0.5 s
(RSA 4096, measured; http redirects to https). So only ONE connection per fetch: the history is only loaded by the first
fetch (6 to 24 h depending on the interval of the station, less than 32 KB), afterwards every new value is added to it.
"""

import hal
import httpc
import perf
from ai_widget import to_ascii
from feed import Feed, num, parse_time, search_text

EVERY_S = 900
HOLD_S = 6 * 3600
OLD_S = 3 * 3600                 # the reading itself is older: mark it as old (the station does not deliver)
BASE = "https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations"
STEP_S, GAP_S, DAY_S = 840, 5400, 86400        # distance of the points; larger gap: load the history again
FEED = Feed()


def check(g):
    if not isinstance(g, dict):
        raise ValueError("gauge: object expected")
    uuid, name = str(g.get("uuid") or "").strip().lower(), str(g.get("name") or "").strip()[:40]
    if not uuid:
        return {"name": "", "uuid": ""}
    if len(uuid) != 36 or any(c not in "0123456789abcdef-" for c in uuid) or not name:
        raise ValueError("gauge: station with name and uuid expected")
    return {"name": name, "uuid": uuid}


def setting(cfg):
    return ((cfg or {}).get("app") or {}).get("gauge") or {}


def parse(raw):
    ser = [s for s in raw.get("timeseries") or () if isinstance(s, dict) and s.get("shortname") == "W"] if isinstance(raw, dict) else []
    cur = (ser[0].get("currentMeasurement") if ser else None) or {}
    v = num(cur.get("value"), -100000, 100000)
    if v is None:
        raise ValueError("this station has no current water level")
    return {"v": v, "unit": to_ascii(ser[0].get("unit") or "cm")[:8], "time": parse_time(cur.get("timestamp")), "eq": num(ser[0].get("equidistance"), 1, 1440) or 15,
            "state": {"low": "Low water", "normal": "Normal", "high": "High water"}.get(cur.get("stateMnwMhw"), ""),
            "water": to_ascii((raw.get("water") or {}).get("longname"))[:24], "pts": [], "hist": [], "hours": 0, "chg": None}


def points(lst, eq):
    """History -> [(Unix time, value)] about every 15 min"""
    lst = lst if isinstance(lst, list) else []
    out = []
    for p in lst[::-max(1, 15 // int(eq))]:
        v, t = (num(p.get("value"), -100000, 100000), parse_time(p.get("timestamp"))) if isinstance(p, dict) else (None, None)
        if v is not None and t is not None:
            out.append((t, v))
    return out[::-1]


def extend(d, hist):
    """History up to the new reading; chg = change in the last hour (only with a value from ~1 h ago)"""
    t = d["time"]
    hist = [p for p in hist if t - DAY_S <= p[0] <= t]
    if not hist or t - hist[-1][0] >= STEP_S:
        hist.append((t, d["v"]))
    d["hist"] = hist
    d["pts"] = [p[1] for p in hist] + ([d["v"]] if hist[-1][0] < t else [])
    d["hours"] = int((t - hist[0][0]) / 3600 + .5)
    best = min(hist, key=lambda p: abs(t - 3600 - p[0]))
    d["chg"] = d["v"] - best[1] if abs(t - 3600 - best[0]) <= 600 else None


def view(cfg):
    k = setting(cfg).get("uuid")
    return FEED.view(k) if k else {"kind": "none", "data": None, "age_s": None, "error": ""}


async def fetch(uuid, fetcher=None):
    f = fetcher or httpc.get_json

    async def get():
        d = parse(await f("{}/{}.json?includeTimeseries=true&includeCurrentMeasurement=true&prettyprint=false".format(BASE, uuid), 12000, 16384))
        if d["time"] is None:
            return d
        old = (FEED.data or {}).get("hist") if FEED.key == uuid else None
        if old and 0 <= d["time"] - old[-1][0] <= GAP_S:
            hist = old
        else:
            hours = max(3, min(24, 6 * int(d["eq"])))
            try:
                hist = points(await f("{}/{}/W/measurements.json?start=PT{}H&prettyprint=false".format(BASE, uuid, hours), 12000, 32768), d["eq"])
            except (OSError, ValueError) as e:                  # the level counts, the history is an extra
                print("gauge: no history:", httpc.describe(e))
                hist = []
        extend(d, hist)
        return d
    await FEED.load(uuid, get, EVERY_S, HOLD_S)


async def search(q, fetcher=None):
    """Stations for a search text (already %-encoded) -> [{"name", "area", "uuid"}]"""
    raw = await (fetcher or httpc.get_json)(BASE + ".json?prettyprint=false&fuzzyId=" + search_text(q), 12000, 32768)
    return [{"name": s["longname"], "uuid": s["uuid"], "area": str((s.get("water") or {}).get("longname") or "")}
            for s in (raw if isinstance(raw, list) else ()) if isinstance(s, dict) and s.get("longname") and s.get("uuid")][:8]


async def run(get_cfg, shown):
    while True:
        k = setting(get_cfg()).get("uuid")
        if k and shown() and FEED.due(k):
            perf.begin("gauge_fetch")
            await fetch(k)
        await hal.sleep_ms(1000)
