"""Pictures of the display pages with invented data:  M5_PIL=1 python3 pc/screens_demo.py FOLDER"""
import asyncio
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]

import config_store  # noqa: E402
config_store.set_data_dir(tempfile.mkdtemp())
import M5  # noqa: E402
import ai_widget  # noqa: E402
import air  # noqa: E402
import app  # noqa: E402
import atom_switch  # noqa: E402
import bot  # noqa: E402
import bot_link  # noqa: E402
import cal_google  # noqa: E402
import display as disp  # noqa: E402
import gauge  # noqa: E402
import hal  # noqa: E402
import homeserver  # noqa: E402
import live_state  # noqa: E402
import markets  # noqa: E402
import news  # noqa: E402
import ntp_clock  # noqa: E402
import quotes  # noqa: E402
import rain  # noqa: E402
import timers  # noqa: E402
import screens  # noqa: E402
import sensor  # noqa: E402
import tiles_home  # noqa: E402
import tiles_more  # noqa: E402
import tiles_online  # noqa: E402
import warnings_de  # noqa: E402
import weather  # noqa: E402
import wled  # noqa: E402

OUT = sys.argv[1]
NOW = 1798450560                     # 28 Dec 2026 10:36 (Berlin)
HOUR, DAY = 3600, 86400
DAY0 = NOW // DAY


def tile(kind, x, y, w, h, **opt):
    return {"type": kind, "x": x, "y": y, "w": w, "h": h, "opt": opt}


BOARDS = [
    {"name": "Home", "tiles": [tile("clock", 0, 0, 2, 1), tile("weather", 2, 0, 2, 2), tile("calendar", 0, 1, 2, 2), tile("sensor", 2, 2, 1, 1),
                               tile("shopping", 3, 2, 1, 1)]},
    {"name": "News", "tiles": [tile("news", 0, 0, 2, 2), tile("markets", 2, 0, 2, 2), tile("warnings", 0, 2, 2, 1), tile("air", 2, 2, 2, 1)]},
    {"name": "House", "tiles": [tile("todo", 0, 0, 1, 2), tile("lights", 1, 0, 2, 1), tile("server", 1, 1, 2, 2), tile("sensor", 3, 0, 1, 2),
                                tile("note", 0, 2, 1, 1, heading="Bins", text="Paper on Thursday"), tile("gauge", 3, 2, 1, 1)]},
    {"name": "More", "tiles": [tile("quote", 0, 0, 2, 2), tile("ai", 2, 0, 2, 2), tile("gauge", 0, 2, 2, 1), tile("switches", 2, 2, 2, 1)]},
    {"name": "Kitchen", "tiles": [tile("timer", 0, 0, 1, 2), tile("rain", 1, 0, 2, 1), tile("scenes", 3, 0, 1, 2), tile("sensor", 1, 1, 2, 1, station=2), tile("alarm", 0, 2, 2, 1), tile("sunmoon", 2, 2, 2, 1)]},
    {"name": "Bot", "tiles": [tile("bot", 0, 0, 2, 2, figure="anime_woman"), tile("clock", 2, 0, 2, 1), tile("bot", 2, 1, 1, 2, figure="cat"), tile("sensor", 3, 1, 1, 2), tile("bot", 0, 2, 2, 1)]},
]
PLACE = {"place": "Hamburg", "lat": 53.55, "lon": 9.99}


async def put(feed, key, data):
    async def get():
        return data
    await feed.load(key, get, HOUR, DAY)


async def fill(cfg):
    a = cfg["app"]
    k = weather.key(cfg)
    days = [(0, 3, 6, 1, 20), (1, 61, 7, 3, 80), (2, 2, 5, 0, 10), (3, 71, 1, -3, 60), (4, 0, 2, -5, 0)]
    await put(weather.FEED, k, {"t": 4.6, "feels": 1.8, "h": 78, "wind": 14, "code": 2, "day": True,
                                "days": [{"wd": d, "code": c, "hi": hi, "lo": lo, "pop": p} for d, c, hi, lo, p in days]})
    await put(air.FEED, k, {"aqi": 27, "pm25": 6.2, "pm10": 11.0, "no2": 14.0, "o3": 41.0, "uv": 0.4, "pollen": []})
    warnings_de.REGION[k] = ("00000", "Hamburg")
    await put(warnings_de.FEED, k, [{"title": "Gale-force gusts", "level": 1, "from": NOW - HOUR, "to": NOW + 7 * HOUR}])
    wave = (0, 3, 1, 5, 4, 8, 6, 9, 12, 10, 13, 11, 15, 14, 17, 16)
    for e, (price, chg, cur) in zip(a["markets"], ((24310.55, .62, ""), (6890.1, -.21, ""), (1.1742, .08, "USD"), (88120.0, 1.94, "USD"))):
        f = markets.FEEDS[e["symbol"]] = markets.Feed()
        await put(f, e["symbol"], {"price": price, "chg": chg, "time": NOW - 300, "cur": cur, "curve": [price * (1 + (v if chg > 0 else -v) / 3000) for v in wave]})
    texts = ("City library opens on Sundays from January", "New cycle path along the harbour finished", "Museum shows 200 years of model railways",
             "Volunteers plant 3,000 trees in the park", "Local bakery wins prize for rye bread", "Winter market extended by one week")
    f = news.FEEDS[a["news"][0]["url"]] = news.Feed()
    await put(f, a["news"][0]["url"], [{"title": t, "text": "", "time": NOW - 1500 * (i + 1)} for i, t in enumerate(texts)])
    f = cal_google.FEEDS[a["calendars"][0]["ical_url"]] = cal_google.Feed()
    t0 = NOW - 36 * 60
    ev = [("Dentist", t0 + 4 * HOUR, t0 + 5 * HOUR), ("Choir practice", t0 + 9 * HOUR, t0 + 11 * HOUR), ("Lunch with Alex", t0 + 26 * HOUR, t0 + 27 * HOUR),
          ("Parcel arrives", t0 + 29 * HOUR, t0 + 30 * HOUR)]
    events = [{"title": t, "allday": False, "a": b, "b": e, "sort": b} for t, b, e in ev]
    events += [{"title": "New Year's Day", "allday": True, "a": DAY0 + 4, "b": DAY0 + 5, "sort": (DAY0 + 4) * DAY}]
    await put(f, a["calendars"][0]["ical_url"], {"events": events, "skipped": 0})

    def lst(*items):
        return [(t, d, d, i, t, False) for i, (t, d) in enumerate(items)]
    h = a["server"]["host"]
    F = homeserver.FEEDS
    await put(F["shopping"], h, lst(("Milk", False), ("Apples", False), ("Coffee", False), ("Bread", True)))
    await put(F["todo"], h, lst(("Water the plants", False), ("Back up photos", False), ("Call the plumber", False), ("Return books", False), ("Clean filter", True)))
    await put(F["docker"], h, [("web", "running"), ("database", "running"), ("photos", "running"), ("backup", "exited"), ("music", "running"), ("dns", "running")])
    await put(F["pc"], a["server"]["pc"], {"cpu": 12.0, "cpu_t": 41.0, "gpu": 5.0, "gpu_t": 38.0})
    for e, (on, bri, rgb) in zip(a["wled"], ((True, 60, 0xFFB060), (False, 40, 0x4080FF))):
        await put(wled.FEEDS.setdefault(e["host"], wled.Feed()), e["host"], {"on": on, "bri": bri, "rgb": rgb})
    for e, on in zip(a["atom"], ([True, False], [False, True])):
        await put(atom_switch.FEEDS.setdefault(e["host"], atom_switch.Feed()), e["host"], on)
    await put(rain.FEED, k, [(NOW - NOW % 900 + 900 * i, mm, False) for i, mm in enumerate((0, 0, 0, 0, 0, .2, .4, .9, 1.4, 1.1, .6, .3, .1, 0, 0, 0, 0, .1, .3, .2, 0, 0, 0, 0, 0, 0))])
    timers.start("t:Pizza", "Pizza", 521, "")
    hist = [(NOW - (48 - i) * 900, 420 + abs(24 - i) * 9) for i in range(48)]
    d = {"v": 640, "unit": "cm", "time": NOW - 120, "eq": 1, "state": "Normal", "water": "ELBE", "pts": [], "hist": [], "hours": 0, "chg": None}
    gauge.extend(d, hist)
    await put(gauge.FEED, a["gauge"]["uuid"], d)
    await put(quotes.FEED, quotes.URL, {"text": "Well begun is half done.", "author": "Proverb"})
    sensor.STATE.update(host=a["sensor"]["host"], ok=True, error="", mono=hal.ticks_ms(),
                        data={"name": "Living room", "ok": True, "msg": "", "t": 21.4, "h": 46.0, "p": 1013.2, "iaq": 84, "conf": 100})
    sensor.STATES[1].update(host=a["sensor2"]["host"], ok=True, error="", mono=hal.ticks_ms(), data={
        "name": "Office", "ok": True, "msg": "", "t": 22.6, "h": 48.0, "p": 1012.9, "iaq": 91, "conf": 100, "db": 36, "vib": 3, "motion": False, "level": 0, "alarm": ""})
    ai_widget.STATE.update(url=cfg["ai"]["url"], ok=True, error="", mono=hal.ticks_ms(), data=ai_widget.parse(
        {"level": 0, "status_text": "Normal", "health": 96, "headline": "Everything is fine", "summary_source": "ki", "data_age_s": 20,
         "summary": "All rooms are between 20 and 22 degrees. The air in the living room is good. The backup container has stopped since last night; nothing else needs attention."}))


async def main():
    os.makedirs(OUT, exist_ok=True)
    ntp_clock._source, ntp_clock._ntp_ok = "pc", True
    ntp_clock.unix_time = lambda: NOW
    ntp_clock.is_synced = lambda: True
    tiles_home._turn = tiles_more._turn = tiles_online._turn = lambda n: 0       # always the first page of a list
    ntp_clock.local_time = lambda c=None: (ntp_clock.local_time_from_epoch(NOW, (c or {}).get("general") or {}), False)
    live_state.STATE["net"] = {"mode": "sta", "ip": "192.0.2.40", "ssid": "Home", "sta_ok": True}
    cfg = config_store.load_config()
    cfg["ai"]["lang"] = "en"
    cfg["ai"]["url"] = "http://192.0.2.10:5036/api/widget"
    cfg["app"].update(
        boards=BOARDS, weather=PLACE, server={"host": "192.0.2.10:5031", "pc": "192.0.2.10:81"}, sensor=dict(cfg["app"]["sensor"], host="192.0.2.20"),
        markets=[{"symbol": s, "name": n} for s, n in (("^GDAXI", "DAX"), ("^GSPC", "S&P 500"), ("EURUSD=X", "Euro"), ("BTC-USD", "Bitcoin"))],
        news=[{"name": "Town news", "url": "https://example.org/rss"}], calendars=[{"name": "Family", "ical_url": "https://example.org/private.ics"}],
        wled=[{"name": n, "host": "192.0.2.3{}:80".format(i)} for i, n in enumerate(("Shelf", "Desk"))],
        atom=[{"host": "192.0.2.50:80", "names": ["Desk lamp", "Printer"]}, {"host": "192.0.2.51:80", "names": ["Fan", "Christmas tree"]}],
        sensor2={"host": "192.0.2.21", "name": ""}, alarms=[{"name": "Work", "time": "06:30", "days": [0, 1, 2, 3, 4], "on": True}, {"name": "Weekend", "time": "09:00", "days": [5, 6], "on": False}],
        scenes=[{"name": n, "do": [{"host": "192.0.2.50:80", "relay": 1, "on": on, "bri": 0}]} for n, on in (("All off", False), ("Movie", True), ("Good night", False))],
        gauge={"name": "Hamburg St. Pauli", "uuid": "d488c5cc-4de9-4631-8ce1-0db0e700b546"})
    cfg["app"]["bot"].update(host="192.0.2.10:8450", token="demo", ca="demo")
    d = disp.Display()
    d.raise_errors = True
    app.setup(cfg, lambda: None)
    await fill(cfg)
    bot_link.STATE.update(online=True, text="connected")
    bot.S.update(question="What does the sun weigh?", answer="About 333,000 times as much as the earth.")
    for page in screens.active_screens():
        screens.draw_all(d, page, cfg)
        M5.Lcd.save_ppm("{}/{}.ppm".format(OUT, page))
    timers.RINGING.append({"key": "t:Pizza", "name": "Pizza", "text": "Timer 12 min", "since": hal.ticks_ms()})
    screens.ring(d, [])
    M5.Lcd.save_ppm("{}/ring.ppm".format(OUT))
    print("OK", OUT)

asyncio.run(main())
