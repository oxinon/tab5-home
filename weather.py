"""
Data source weather: open-meteo.com (no key), now and 5 days. Setting app.weather {place, lat, lon}.
The coordinates go to the service rounded to 2 places (~1 km). Nothing is requested without a place.
"""

import ai_widget
import hal
import httpc
import perf
from feed import Feed, num, search_text

EVERY_S = 900
HOLD_S = 3 * 3600
DAYS = 5
URL = ("https://api.open-meteo.com/v1/forecast?latitude={:.2f}&longitude={:.2f}&current=temperature_2m,apparent_temperature,"
       "relative_humidity_2m,wind_speed_10m,weather_code,is_day&daily=weather_code,temperature_2m_max,temperature_2m_min,"
       "precipitation_probability_max&timezone=auto&timeformat=unixtime&forecast_days=5")
FEED = Feed()

# WMO code -> (text, symbol)
CODES = {0: ("Clear", "clear"), 1: ("Mostly clear", "clear"), 2: ("Partly cloudy", "partly"), 3: ("Overcast", "cloudy"),
         45: ("Fog", "fog"), 48: ("Rime fog", "fog"), 51: ("Light drizzle", "rain"), 53: ("Drizzle", "rain"),
         55: ("Heavy drizzle", "rain"), 56: ("Freezing drizzle", "rain"), 57: ("Freezing drizzle", "rain"),
         61: ("Light rain", "rain"), 63: ("Rain", "rain"), 65: ("Heavy rain", "rain"), 66: ("Freezing rain", "rain"),
         67: ("Freezing rain", "rain"), 71: ("Light snow", "snow"), 73: ("Snow", "snow"), 75: ("Heavy snow", "snow"),
         77: ("Snow grains", "snow"), 80: ("Light showers", "rain"), 81: ("Showers", "rain"), 82: ("Heavy showers", "rain"),
         85: ("Snow showers", "snow"), 86: ("Heavy snow showers", "snow"), 95: ("Thunderstorm", "thunder"),
         96: ("Thunderstorm, hail", "thunder"), 99: ("Thunderstorm, hail", "thunder")}


def describe(code, is_day=True):
    text, icon = CODES.get(code, ("Unknown", "cloudy"))
    return text, ("clear_night" if icon == "clear" and not is_day else icon)


def key(cfg):
    """(lat, lon) or None without a place."""
    w = ((cfg or {}).get("app") or {}).get("weather") or {}
    return None if w.get("lat") is None or w.get("lon") is None else (w["lat"], w["lon"])


def place(cfg):
    return ai_widget.to_ascii((((cfg or {}).get("app") or {}).get("weather") or {}).get("place"))


def check(w):
    if not isinstance(w, dict):
        raise ValueError("weather: object expected")
    name = str(w.get("place") or "").strip()[:40]
    if w.get("lat") is None and w.get("lon") is None:
        return {"place": "", "lat": None, "lon": None}
    lat, lon = num(w.get("lat"), -90, 90), num(w.get("lon"), -180, 180)
    if lat is None or lon is None or not name:
        raise ValueError("weather: place with latitude and longitude expected")
    return {"place": name, "lat": round(lat, 4), "lon": round(lon, 4)}


def parse(raw):
    c = raw.get("current") if isinstance(raw, dict) else None
    if not isinstance(c, dict) or num(c.get("temperature_2m"), -90, 70) is None:
        raise ValueError("answer without weather values")
    off = num(raw.get("utc_offset_seconds"), -50400, 50400) or 0
    dd = raw.get("daily") if isinstance(raw.get("daily"), dict) else {}

    def col(name):
        v = dd.get(name)
        return v if isinstance(v, list) else ()
    days = []
    for t, code, hi, lo, pop in zip(col("time"), col("weather_code"), col("temperature_2m_max"), col("temperature_2m_min"),
                                    col("precipitation_probability_max")):
        if num(t, 0, 1 << 40) is not None:
            days.append({"wd": (int(t + off) // 86400 + 3) % 7, "code": code, "hi": num(hi, -90, 70),
                         "lo": num(lo, -90, 70), "pop": num(pop, 0, 100)})
    return {"t": c["temperature_2m"], "feels": num(c.get("apparent_temperature"), -110, 90),
            "h": num(c.get("relative_humidity_2m"), 0, 100), "wind": num(c.get("wind_speed_10m"), 0, 500),
            "code": c.get("weather_code"), "day": bool(c.get("is_day", 1)), "days": days[:DAYS]}


def view(cfg):
    k = key(cfg)
    if k is None:
        return {"kind": "none", "data": None, "age_s": None, "error": ""}
    return FEED.view(k)


async def fetch(k, fetcher=None):
    async def get():
        return parse(await (fetcher or httpc.get_json)(URL.format(k[0], k[1]), 12000, 16384))
    await FEED.load(k, get, EVERY_S, HOLD_S)


async def search(q, fetcher=None):
    """Places for a search text (already %-encoded) -> [{"name", "area", "lat", "lon"}]"""
    raw = await (fetcher or httpc.get_json)("https://geocoding-api.open-meteo.com/v1/search?count=6&language=de&format=json&name="
                                            + search_text(q), 12000, 16384)
    out = []
    for r in (raw.get("results") if isinstance(raw, dict) else None) or ():
        lat, lon = num(r.get("latitude"), -90, 90), num(r.get("longitude"), -180, 180)
        if r.get("name") and lat is not None and lon is not None:
            out.append({"name": r["name"], "area": ", ".join(x for x in (r.get("admin1"), r.get("country")) if x),
                        "lat": lat, "lon": lon})
    return out


async def run(get_cfg):
    while True:
        k = key(get_cfg())
        if k is not None and FEED.due(k):
            perf.begin("weather_fetch")
            await fetch(k)
        await hal.sleep_ms(1000)
