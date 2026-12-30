"""
Data source rain: open-meteo.com (no key) for the place of the weather, precipitation of the next 6 hours in steps of 15 minutes.
A forecast, not a radar picture. Every value is the sum of the 15 minutes before its time.
"""

import hal
import httpc
import perf
import weather
from feed import Feed, num

EVERY_S = 900
HOLD_S = 2 * 3600
STEP = 900
WET = 0.1                        # mm in 15 min from which it counts as rain
URL = ("https://api.open-meteo.com/v1/forecast?latitude={:.2f}&longitude={:.2f}&minutely_15=precipitation,snowfall"
       "&forecast_minutely_15=26&timezone=auto&timeformat=unixtime")
FEED = Feed()


def parse(raw):
    m = raw.get("minutely_15") if isinstance(raw, dict) else None
    if not isinstance(m, dict) or not isinstance(m.get("time"), list) or not isinstance(m.get("precipitation"), list):
        raise ValueError("answer without rain values")
    snow = m["snowfall"] if isinstance(m.get("snowfall"), list) else [None] * len(m["time"])
    out = []
    for t, mm, sn in zip(m["time"], m["precipitation"], snow):
        if num(t, 0, 1 << 40) is not None and num(mm, 0, 500) is not None:
            out.append((int(t), mm, bool(num(sn, 0, 500))))
    if not out:
        raise ValueError("answer without rain values")
    return out


def view(cfg):
    k = weather.key(cfg)
    return FEED.view(k) if k else {"kind": "none", "data": None, "age_s": None, "error": ""}


def ahead(data, now):
    """What is still to come: at most 24 steps"""
    return [p for p in data if p[0] > now][:24]


def summary(steps):
    """-> (state, Unix time or None, snow): "wet" until, "dry" and then rain from, time None = no change within the steps"""
    wet = steps[0][1] >= WET
    for t, mm, snow in steps:
        if (mm >= WET) != wet:
            return "wet" if wet else "dry", t - STEP, steps[0][2] if wet else snow
    return "wet" if wet else "dry", None, steps[0][2]


async def fetch(k, fetcher=None):
    async def get():
        return parse(await (fetcher or httpc.get_json)(URL.format(k[0], k[1]), 12000, 16384))
    await FEED.load(k, get, EVERY_S, HOLD_S)


async def run(get_cfg, shown):
    while True:
        k = weather.key(get_cfg())
        if k and shown() and FEED.due(k):
            perf.begin("rain_fetch")
            await fetch(k)
        await hal.sleep_ms(1000)
