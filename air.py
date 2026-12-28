"""
Data source outdoor air: open-meteo.com (Copernicus/CAMS, no key) for the place of the weather. Calculated values per hour,
not a measuring station. Index: European air quality index (EAQI, small = good). Pollen only in Europe and in season.
"""

import hal
import httpc
import perf
import weather
from feed import Feed, num

EVERY_S = 1800
HOLD_S = 3 * 3600
POLLEN = (("alder_pollen", "Alder"), ("birch_pollen", "Birch"), ("grass_pollen", "Grass"), ("mugwort_pollen", "Mugwort"), ("ragweed_pollen", "Ragweed"))
URL = ("https://air-quality-api.open-meteo.com/v1/air-quality?latitude={:.2f}&longitude={:.2f}&current=european_aqi,pm2_5,pm10,"
       "nitrogen_dioxide,ozone,uv_index," + ",".join(p[0] for p in POLLEN) + "&timezone=auto&timeformat=unixtime")
BANDS = ((20, "Good"), (40, "Fair"), (60, "Moderate"), (80, "Poor"), (100, "Very poor"))
FEED = Feed()


def rating(aqi):
    for top, name in BANDS:
        if aqi <= top:
            return name
    return "Extremely poor"


def parse(raw):
    c = raw.get("current") if isinstance(raw, dict) else None
    if not isinstance(c, dict) or num(c.get("european_aqi"), 0, 5000) is None:
        raise ValueError("no air quality values for this place")
    pollen = [(name, num(c.get(k), 0, 100000)) for k, name in POLLEN]
    return {"aqi": c["european_aqi"], "pm25": num(c.get("pm2_5"), 0, 10000), "pm10": num(c.get("pm10"), 0, 10000),
            "no2": num(c.get("nitrogen_dioxide"), 0, 10000), "o3": num(c.get("ozone"), 0, 10000), "uv": num(c.get("uv_index"), 0, 30),
            "pollen": sorted([p for p in pollen if p[1] is not None], key=lambda p: -p[1])}      # empty = no information


def view(cfg):
    k = weather.key(cfg)
    return FEED.view(k) if k else {"kind": "none", "data": None, "age_s": None, "error": ""}


async def fetch(k, fetcher=None):
    async def get():
        return parse(await (fetcher or httpc.get_json)(URL.format(k[0], k[1]), 12000, 16384))
    await FEED.load(k, get, EVERY_S, HOLD_S)


async def run(get_cfg, shown):
    while True:
        k = weather.key(get_cfg())
        if k and shown() and FEED.due(k):
            perf.begin("air_fetch")
            await fetch(k)
        await hal.sleep_ms(1000)
