"""
Data source official warnings (Germany): warnung.bund.de, the same messages as in the app NINA (weather service,
floods, civil protection) for the district or city of the weather place. The district comes once per place from
api.brightsky.dev (warning cell of the weather service; digits 2-6 are the key of the district).
Every 5 min, only if a tile shows it. "No warnings" only counts with kind "ok" -- never conclude it from old data.
"""

import ai_widget
import hal
import httpc
import ntp_clock
import perf
import weather
from feed import Feed, parse_time

EVERY_S = 300
HOLD_S = 3600
MAX = 12
FEED = Feed()
REGION = {}                      # {(lat, lon): (district key, name)} -- only the current place
LEVELS = {"minor": 1, "moderate": 1, "severe": 2, "extreme": 3}
key = weather.key


def ascii_caps(s):
    """like to_ascii, but STURMBÖEN -> STURMBOEEN instead of STURMBOeEN"""
    return ai_widget.to_ascii(" ".join(w.replace("Ä", "AE").replace("Ö", "OE").replace("Ü", "UE") if w.upper() == w else w
                                       for w in str(s or "").split()))


def parse_region(raw):
    loc = raw.get("location") if isinstance(raw, dict) else None
    cell = str(loc.get("warn_cell_id") or "") if isinstance(loc, dict) else ""
    if len(cell) != 9 or not cell.isdigit() or not "01" <= cell[1:3] <= "16":
        raise ValueError("no district found for this place")
    return cell[1:6], ai_widget.to_ascii(loc.get("district") or loc.get("name"))[:40]


def parse(raw):
    if not isinstance(raw, list):
        raise ValueError("answer without a list of warnings")
    out = []
    for e in raw:
        p = (e.get("payload") or {}).get("data") if isinstance(e, dict) else None
        if not isinstance(p, dict) or p.get("valid") is False:
            continue
        clear = p.get("msgType") == "Cancel"             # all-clear: show it, but without a warning level
        out.append({"title": ascii_caps(p.get("headline")) or "Warnung",
                    "level": 0 if clear else LEVELS.get(str(p.get("severity") or "").lower(), 1),
                    "from": parse_time(e.get("onset") or e.get("effective") or e.get("sent")), "to": parse_time(e.get("expires"))})
    out.sort(key=lambda w: (-w["level"], w["from"] or 0))
    return out[:MAX]


def view(cfg):
    """like Feed.view, plus "region"; expired warnings are left out. kind also: none (no place)."""
    k = key(cfg)
    if k is None:
        return {"kind": "none", "data": None, "age_s": None, "error": "", "region": ""}
    v = FEED.view(k)
    v["region"] = REGION[k][1] if k in REGION else ""
    if v["data"] and ntp_clock.is_synced():
        now = ntp_clock.unix_time()
        v["data"] = [w for w in v["data"] if w["to"] is None or w["to"] > now]
    return v


async def fetch(k, fetcher=None):
    f = fetcher or httpc.get_json

    async def get():
        if k not in REGION:
            try:
                r = parse_region(await f("https://api.brightsky.dev/alerts?lat={:.2f}&lon={:.2f}".format(k[0], k[1]), 12000, 32768))
            except httpc.HTTPError as e:
                if str(e) == "HTTP 404":
                    raise ValueError("warnings: only for places in Germany")
                raise
            REGION.clear()
            REGION[k] = r
        return parse(await f("https://warnung.bund.de/api31/dashboard/{}0000000.json".format(REGION[k][0]), 12000, 32768))
    await FEED.load(k, get, EVERY_S, HOLD_S)


async def run(get_cfg, wanted):
    while True:
        k = key(get_cfg())
        if k is not None and wanted() and FEED.due(k):
            perf.begin("warnings_fetch")
            await fetch(k)
        await hal.sleep_ms(1000)
