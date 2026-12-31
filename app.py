"""
Application Tab5 Home: settings, API, data sources of the tiles.

Interface to the system (main, webserver, screens, config_store):
  DEFAULT_CONFIG, FREE_KEYS, SECRET_KEYS, PAGES, OPEN_GET, QUICK_LINKS, MAX_BODY, OPERATOR_POST, migrate(saved),
  boot_lines(cfg), setup(cfg, save_now), tasks(cfg), state(), status(), data(), alarm_counts(),
  validate(new_cfg), apply_config(cfg), to_config(cfg), route(...)

Rule: nothing blocks longer than ~20 ms at a time (one asyncio loop for display, web server and data sources).
"""

import ai_widget
import air
import atom_switch
import bot
import bot_audio
import bot_face
import bot_link
import bot_theme
import cal_google
import hal
import homeserver
import gauge
import httpc
import markets
import news
import ntp_clock
import quotes
import rain
import scenes
import sensor
import tiles
import tiles_bot  # noqa: F401  (AI-Bot)
import tiles_fun  # noqa: F401  (Castaway)
import tiles_home  # noqa: F401  (shopping list, to-do, server)
import tiles_more  # noqa: F401  (note, water level, quote, DEFCON, EWS)
import tiles_time  # noqa: F401  (timer, alarm clock, sun and moon)
import tiles_online  # noqa: F401  (adds weather and markets to tiles.TYPES)
import timers
import warnings_de
import weather
import wled

DEFAULT_CONFIG = {
    "boards": [                   # 1-6 dashboards; structure and limits: tiles.check_boards
        {"name": "Home", "tiles": [{"type": "clock", "x": 0, "y": 0, "w": 2, "h": 1, "opt": {"seconds": True}},
                                   {"type": "sensor", "x": 0, "y": 1, "w": 2, "h": 2, "opt": {"station": 1}},
                                   {"type": "ai", "x": 2, "y": 0, "w": 2, "h": 3, "opt": {}}]},
        {"name": "Online", "tiles": [{"type": "weather", "x": 0, "y": 0, "w": 2, "h": 3, "opt": {}},
                                     {"type": "markets", "x": 2, "y": 0, "w": 2, "h": 3, "opt": {}}]},
        {"name": "News", "tiles": [{"type": "news", "x": 0, "y": 0, "w": 4, "h": 2, "opt": {"list": True}},
                                   {"type": "warnings", "x": 0, "y": 2, "w": 4, "h": 1, "opt": {}}]},
    ],
    "weather": {"place": "", "lat": None, "lon": None},      # weather.py; no request without a place
    "markets": [{"symbol": "^GDAXI", "name": "DAX"}, {"symbol": "BTC-EUR", "name": "Bitcoin"}],     # markets.py
    "news": [{"name": "Tagesschau", "url": "https://www.tagesschau.de/infoservices/alle-meldungen-100~rss2.xml"}],   # news.py
    "calendars": [],                          # cal_google.py: [{"name", "ical_url"}], the address is secret
    "server": {"host": "", "pc": ""},     # homeserver.py: Magic Mirror, AIDA service; empty = off
    "wled": [],                               # wled.py: lights [{"name", "host"}]
    "atom": [],                               # atom_switch.py: boards with two relays [{"host", "names": [2]}]
    "gauge": {"name": "Hamburg St. Pauli", "uuid": "d488c5cc-4de9-4631-8ce1-0db0e700b546"},      # gauge.py: measuring station; empty = off
    "scenes": [],                             # scenes.py: [{"name", "do": [...]}]
    "timers": [{"name": "Tea", "min": 4}, {"name": "Eggs", "min": 6}, {"name": "Pizza", "min": 12}, {"name": "Laundry", "min": 90}],     # timers.py
    "alarms": [],                             # timers.py: [{"name", "time", "days", "on"}]
    "alarm_volume": 60,                       # percent
    # bot_link.py: Docker stack of the CoreP4X bot; token and certificate come from pairing; go_on = listen again after an answer
    "bot": {"host": "", "token": "", "ca": "", "volume": 60, "go_on": True, "look": dict(bot_theme.DEFAULT)},
    "sensor": {"host": "", "name": ""},      # station with BME688 or room monitor (sensor.py); empty host = no sensor
    "sensor2": {"host": "", "name": ""},     # second station
}
FREE_KEYS = ()
SECRET_KEYS = ("ical_url", "ca")
OPEN_GET = ()
OPERATOR_POST = ()
QUICK_LINKS = (("/api/app", "Application (JSON)"),)
MAX_BODY = {"/api/app": 98304}          # many notes do not fit into the usual 16 KB

PAGES = [
    {"key": "HOME", "path": "/", "aliases": ("/index.html",), "file": "home.html", "assets": ("boards.js",),
     "title": "Dashboards", "sub": "Dashboards and tiles of the display", "menu_sub": "Dashboards and tiles",
     "icon": '<rect x="3.5" y="3.5" width="7" height="7" rx="1.2"/><rect x="13.5" y="3.5" width="7" height="4.5" rx="1.2"/>'
             '<rect x="13.5" y="11" width="7" height="9.5" rx="1.2"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.2"/>'},
    {"key": "SENSOR", "path": "/sensor", "file": "sensor.html",
     "title": "Room sensors", "sub": "Up to two stations in the network", "menu_sub": "Addresses and values",
     "icon": '<path d="M10 13.5V5a2 2 0 0 1 4 0v8.5a4 4 0 1 1-4 0z"/><path d="M12 9v7"/><circle cx="12" cy="17" r="1.2"/>'},
    {"key": "SERVER", "path": "/server", "file": "server.html",
     "title": "Home server", "sub": "Lists, server, lights, switches, scenes", "menu_sub": "Lists, lights, scenes",
     "icon": '<rect x="4" y="4.5" width="16" height="6" rx="1.2"/><rect x="4" y="13.5" width="16" height="6" rx="1.2"/><path d="M7.5 7.5h.01M7.5 16.5h.01"/>'},
    {"key": "TIMER", "path": "/timer", "file": "timer.html",
     "title": "Timer and alarm", "sub": "Kitchen timers and alarm clock", "menu_sub": "Kitchen timers, alarm clock",
     "icon": '<circle cx="12" cy="13" r="7.5"/><path d="M12 9v4l2.5 2M4 5.5 6.5 3.5M20 5.5 17.5 3.5"/>'},
    {"key": "BOT", "path": "/bot", "file": "bot.html",
     "title": "AI-Bot", "sub": "Assistant that listens and answers", "menu_sub": "Connection, voice",
     "icon": '<rect x="4.5" y="7.5" width="15" height="11" rx="4"/><path d="M12 7.5V4M9 12.5v1M15 12.5v1M2.5 12v3M21.5 12v3"/><circle cx="12" cy="3.5" r=".8"/>'},
    {"key": "ONLINE", "path": "/online", "file": "online.html",
     "title": "Online", "sub": "Weather, air, warnings, calendar, markets and news", "menu_sub": "Weather, calendar, news",
     "icon": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c3 2.6 3 14.4 0 17M12 3.5c-3 2.6-3 14.4 0 17"/>'},
]

CFG = None
BOARDS = []                       # checked; change only through _load_boards()
ON_BOARDS = []                    # f() after every change (app_screens: navigation, redraw)
_save_now = None


def migrate(saved):
    a = saved.get("app")
    if isinstance(a, dict) and isinstance(a.get("bot"), dict) and "look" not in a["bot"]:      # 0.13.0: the figure was a setting of the tile
        for b in a.get("boards") or ():
            for t in b.get("tiles") or ():
                f = (t.get("opt") or {}).get("figure")
                if t.get("type") == "bot" and f in bot_theme.ORDER:
                    a["bot"]["look"] = dict(bot_theme.DEFAULT, figure=f)
                    return


def _load_boards():
    """BOARDS from the settings. Something unusable (file changed by hand) -> default, only in memory."""
    try:
        new = tiles.check_boards(((CFG or {}).get("app") or {}).get("boards"))
    except ValueError as e:
        print("dashboards:", e, "- using the default")
        new = tiles.check_boards(DEFAULT_CONFIG["boards"])
    if new != BOARDS:
        BOARDS[:] = new
        for f in ON_BOARDS:
            f()


def boot_lines(cfg):
    n = len((cfg.get("app") or {}).get("boards") or ())
    return [("{} dashboard{}".format(n, "" if n == 1 else "s"), None)]


def setup(cfg, save_now):
    global CFG, _save_now
    CFG = cfg
    _save_now = timers.SAVE[0] = save_now
    bot_link.GET[0] = lambda: CFG["app"]["bot"]
    timers.WAIT[0] = lambda: bot_audio.BUSY[0]
    _load_boards()


def _quiet():
    """A timer or the alarm clock rings: the bot ends, it does not listen under that picture"""
    if timers.RINGING:
        bot.stop()


timers.ON_CHANGE.append(_quiet)


def tasks(cfg):
    def get():
        return CFG or cfg
    return [sensor.run(get), weather.run(get), markets.run(get),      # Data sources of the tiles
            news.run(get, lambda: _shown("news")), warnings_de.run(get, lambda: _shown("warnings")),
            cal_google.run(get, lambda: _shown("calendar")), homeserver.run(get, _server_shown),
            air.run(get, lambda: _shown("air")), wled.run(get, lambda: _shown("lights") or _shown("scenes")),
            atom_switch.run(get, lambda: _shown("switches") or _shown("scenes")),
            rain.run(get, lambda: _shown("rain")), timers.run(get),
            bot_link.run(lambda: _shown("bot"), bot.busy),
            gauge.run(get, lambda: _shown("gauge")), quotes.run(lambda: _quote_shown(False))]


def _shown(kind):
    """Is there a tile of this type on any dashboard?"""
    return any(t["type"] == kind for b in BOARDS for t in b["tiles"])


def _quote_shown(own):
    return any(t["type"] == "quote" and bool(t["opt"].get("own")) == own for b in BOARDS for t in b["tiles"])


def _server_shown(src):
    if src == "quote":
        return _quote_shown(True)
    return _shown("server" if src in ("docker", "pc") else src)


def _ai_tile(cfg):
    return _shown("ai")


ai_widget.WANTED.append(_ai_tile)


# ---------------------------------------------------------------------
# State for web interface, API, display
# ---------------------------------------------------------------------
def alarm_counts():
    return 0, 0


def alarm_list():
    return []


def state():
    """(kind, text) for the header (web) and the clock page (display); kind = ok | warn | bad | info."""
    if not ntp_clock.is_synced():
        return "warn", "Time not set"
    kinds = [sensor.view(CFG, n)["kind"] for n in (0, 1)]
    if "stale" in kinds or "error" in kinds:
        return "warn", "Room sensor does not answer"
    if "fault" in kinds:
        return "warn", "Room sensor reports a fault"
    return "ok", "Ready"


def status():
    kind, text = state()
    return {"state": {"kind": kind, "text": text}}


def data():
    """Open read API (/api/data, no login): only the state, no settings."""
    return status()


# ---------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------
def validate(new_cfg):
    a = new_cfg.get("app")
    if not isinstance(a, dict):
        return
    if "boards" in a:
        a["boards"] = tiles.check_boards(a["boards"])
    if "weather" in a:
        a["weather"] = weather.check(a["weather"])
    if "markets" in a:
        a["markets"] = markets.check(a["markets"])
    if "news" in a:
        a["news"] = news.check(a["news"])
    if "calendars" in a:
        a["calendars"] = cal_google.check(a["calendars"], cal_google.items(CFG))
    if "server" in a:
        a["server"] = homeserver.check(a["server"])
    if "wled" in a:
        a["wled"] = wled.check(a["wled"])
    if "atom" in a:
        a["atom"] = atom_switch.check(a["atom"])
    if "gauge" in a:
        a["gauge"] = gauge.check(a["gauge"])
    if "scenes" in a:
        a["scenes"] = scenes.check(a["scenes"])
    if "timers" in a:
        a["timers"] = timers.check_timers(a["timers"])
    if "alarms" in a:
        a["alarms"] = timers.check_alarms(a["alarms"])
    if "bot" in a:
        a["bot"] = bot_link.check_settings(a["bot"], CFG["app"]["bot"])
    if "alarm_volume" in a:
        a["alarm_volume"] = timers.check_volume(a["alarm_volume"])
    for k in sensor.KEYS:
        if k not in a:
            continue
        s = a[k]
        if not isinstance(s, dict):
            raise ValueError("sensor: object expected")
        a[k] = {"host": sensor.normalize_host(s.get("host")), "name": str(s.get("name") or "").strip()[:20]}


def apply_config(cfg):
    global CFG
    CFG = cfg
    bot_link.refresh()
    _load_boards()


def to_config(cfg):
    pass


def _hex(d):
    return {k: "#{:06X}".format(v) for k, v in d.items()}


def _bot_post(d):
    """{host, volume, go_on, look} = settings, {action: "pair" | "forget" | "new"}. ValueError, OSError (not saved)"""
    what = d.get("action")
    if what is None or what == "forget":
        old = CFG["app"]["bot"]
        new = bot_link.check_settings(d if what is None else {}, old)
        if what == "forget":
            new.update(token="", ca="")
        CFG["app"]["bot"] = new
        try:
            if d.get("try") is not True:                   # "try": show it (a colour is being dragged), but do not write it to the flash
                _save_now()
        except OSError:
            CFG["app"]["bot"] = old
            raise
        if not new["token"]:
            bot.stop()
        bot_link.refresh()
    elif what == "pair":
        if not CFG["app"]["bot"]["host"]:
            raise ValueError(bot_link.NEED)
        if bot_link.PAIR["state"] not in ("busy", "waiting"):
            bot_link.PAIR.update(state="busy", code="", text="")
            hal.asyncio.create_task(bot_link.pair(_save_now))
    elif what == "new":
        bot.new_chat()
    else:
        raise ValueError("bot: unknown action")


# ---------------------------------------------------------------------
# API of the application (after the login check of the web server)
# ---------------------------------------------------------------------
async def route(method, route, q, body, writer, headers):
    import webserver as ws            # own module, only a name lookup
    if method == "GET" and route == "/api/sensor":
        out = []
        for n in (0, 1):
            v = sensor.view(CFG, n)
            d = v["data"]
            v["calibrated"] = bool(d and tiles.calibrated(d))
            v["rating"] = sensor.rating(d["iaq"]) if v["calibrated"] else None
            out.append(v)
        await ws.json_response(writer, {"stations": out})
        return True
    if route == "/api/timers":
        if method == "POST":                                # "Test sound" with the volume that is set in the browser
            try:
                vol = timers.check_volume(ws.json_body(body).get("volume"))
            except ValueError as e:
                await ws.json_response(writer, {"ok": False, "msg": str(e)}, status=400)
                return True
            if bot_audio.BUSY[0]:
                await ws.json_response(writer, {"ok": False, "msg": "the AI-Bot is using the sound"}, status=409)
                return True
            hal.beep(timers.TONES[0][0], 800, vol * 255 // 100)
            await ws.json_response(writer, {"ok": True})
            return True
        await ws.json_response(writer, {"running": [{"name": r["name"], "left": timers.left(k)} for k, r in timers.RUN.items()],
                                        "ringing": [r["name"] for r in timers.RINGING]})
        return True
    if method == "GET" and route == "/api/bot/look":
        look, scheme = CFG["app"]["bot"]["look"], CFG["display"].get("theme")
        presets = {}
        for p in bot_theme.PRESETS:
            presets[p] = _hex(bot_theme.colours(dict(bot_theme.DEFAULT, preset=p, figure=look["figure"]), scheme))
            await hal.sleep_ms(0)
        await ws.json_response(writer, {"look": look, "colors": _hex(bot_theme.colours(look, scheme)), "presets": presets, "face": bot_theme.FACE,
                                        "bot": bot_theme.BOT, "figure": bot_theme.FIGURE, "figures": bot_theme.ORDER})
        return True
    if method == "GET" and route == "/api/bot/figures":     # the shapes of the same drawing as on the display
        bot_theme.apply(CFG["app"]["bot"]["look"], CFG["display"].get("theme"))
        out = {}
        for name in (bot_theme.ORDER if q.get("all") else (bot_theme.C.FIGURE,)):
            r = bot_face.Recorder()
            for _ in bot_face.draw(r, 162, 132, 1, bot.IDLE, 0, 2600, figure=name):
                await hal.sleep_ms(0)
            out[name] = r.shapes
        await ws.json_response(writer, out)
        return True
    if route == "/api/bot":
        status, out = 200, {"ok": True}
        if method == "POST":
            try:
                d = ws.json_body(body)
                _bot_post(d)
                if "look" in d:
                    b = CFG["app"]["bot"]["look"]
                    out.update(look=b, colors=_hex(bot_theme.colours(b, CFG["display"].get("theme"))))
            except ValueError as e:
                status, out = 400, {"ok": False, "msg": str(e)}
            except OSError as e:
                status, out = 500, {"ok": False, "msg": "could not be saved ({})".format(e)}
        b = CFG["app"]["bot"]                              # never the token, the certificate or anything that was said
        out.update(host=b["host"], volume=b["volume"], go_on=b["go_on"], paired=bot_link.paired(), online=bot_link.STATE["online"], text=bot_link.STATE["text"],
                   name=bot_link.STATE["name"], pair=bot_link.PAIR, tile=_shown("bot"), mode=bot.S["mode"])
        await ws.json_response(writer, out, status=status)
        return True
    if method == "GET" and route == "/api/server":
        out = {}
        for src in homeserver.SOURCES:
            v = homeserver.view(CFG, src)
            r = {"kind": v["kind"], "error": v["error"], "age_s": v["age_s"], "tile": _server_shown(src)}
            x = v["data"]
            if x is not None and src == "docker":
                r["info"], r["n"] = "{n} of {m} running", {"n": sum(1 for c in x if c[1] == "running"), "m": len(x)}
            elif x is not None and src in ("shopping", "todo"):
                r["info"], r["n"] = "{n} open, {m} done", {"n": sum(1 for e in x if not e[1]), "m": sum(1 for e in x if e[1])}
            out[src] = r
        out["lights"], out["lights_tile"] = [], _shown("lights")
        for e in wled.items(CFG):
            v = wled.view(e["host"])
            out["lights"].append({"name": e["name"], "host": e["host"], "kind": v["kind"], "error": v["error"], "data": v["data"]})
        out["switches"], out["switches_tile"] = [], _shown("switches")
        for e in atom_switch.items(CFG):
            v = [atom_switch.view(e["host"], i) for i in (1, 2)]
            out["switches"].append({"host": e["host"], "names": e["names"], "kind": v[0]["kind"], "error": v[0]["error"], "data": [x["data"] for x in v]})
        await ws.json_response(writer, out)
        return True
    if method == "GET" and route == "/api/online":
        w = weather.view(CFG)
        if w["data"]:
            w["text"] = weather.describe(w["data"]["code"])[0]
        aq = air.view(CFG)
        aq["text"], aq["tile"] = air.rating(aq["data"]["aqi"]) if aq["data"] else "", _shown("air")
        gw = gauge.view(CFG)
        gw["name"], gw["tile"] = gauge.setting(CFG).get("name", ""), _shown("gauge")
        if gw["data"]:
            gw["data"] = {k: gw["data"][k] for k in ("v", "unit", "time", "state", "water", "chg")}
        out = []
        for e in markets.items(CFG):
            v = markets.view(e["symbol"])
            d = v["data"] or {}
            out.append({"symbol": e["symbol"], "name": e["name"], "kind": v["kind"], "error": v["error"], "price": d.get("price"),
                        "chg": d.get("chg"), "cur": d.get("cur", ""), "time": d.get("time")})
        nw = []
        for e in news.items(CFG):
            v = news.view(e["url"])
            nw.append({"name": e["name"], "url": e["url"], "kind": v["kind"], "error": v["error"], "count": len(v["data"] or ()),
                       "first": v["data"][0]["title"] if v["data"] else ""})
        cals = []
        for e in cal_google.items(CFG):                    # never return the address
            v = cal_google.view(e["ical_url"])
            r = v["data"] or {}
            cals.append({"name": e["name"], "kind": v["kind"], "error": v["error"], "age_s": v["age_s"],
                         "count": len(r.get("events", ())), "skipped": r.get("skipped", 0)})
        await ws.json_response(writer, {"calendars": cals, "cal_max": cal_google.MAX, "cal_tile": _shown("calendar"), "news": nw, "news_max": news.MAX, "news_tile": _shown("news"),
                                        "warnings": dict(warnings_de.view(CFG), tile=_shown("warnings")), "air": aq, "gauge": gw, "weather": dict(w, place=CFG["app"]["weather"]["place"]), "markets": out,
                                        "max": markets.MAX, "name_max": markets.NAME_MAX})
        return True
    if method == "GET" and route in ("/api/online/place", "/api/online/symbol", "/api/online/gauge"):
        try:
            res = await {"place": weather, "gauge": gauge}.get(route.split("/")[-1], markets).search(q.get("q"))
        except (OSError, ValueError) as e:
            await ws.json_response(writer, {"ok": False, "msg": str(e) if isinstance(e, ValueError) else httpc.describe(e)}, status=502)
            return True
        await ws.json_response(writer, {"ok": True, "results": res})
        return True
    if route != "/api/app":
        return False
    if method == "GET":
        await ws.json_response(writer, {"boards": BOARDS, "sensor": CFG["app"]["sensor"], "sensor2": CFG["app"]["sensor2"], "scenes": CFG["app"]["scenes"],
                                        "timers": CFG["app"]["timers"], "alarms": CFG["app"]["alarms"], "alarm_volume": CFG["app"]["alarm_volume"],
                                        "server": CFG["app"]["server"], "wled": CFG["app"]["wled"], "atom": CFG["app"]["atom"], "ai": {"url": (CFG.get("ai") or {}).get("url", "")}, "types": tiles.catalog(),
                                        "grid": {"cols": tiles.COLS, "rows": tiles.ROWS,
                                                 "max_boards": tiles.MAX_BOARDS, "name_max": tiles.NAME_MAX}})
        return True
    if method == "POST":
        d = ws.json_body(body)            # change only the sections that were sent
        new = {"app": {k: d[k] for k in ("boards", "sensor", "sensor2", "scenes", "timers", "alarms", "alarm_volume", "weather", "markets", "news", "calendars", "server", "wled", "atom", "gauge") if k in d}}
        try:
            validate(new)
            ai = None
            if "ai" in d:                 # source of the AI tile (section "ai" of the system settings)
                if not isinstance(d["ai"], dict):
                    raise ValueError("ai: object expected")
                ai = ai_widget.normalize_url(d["ai"].get("url"))[:200]
        except ValueError as e:
            await ws.json_response(writer, {"ok": False, "msg": str(e)}, status=400)
            return True
        a = CFG.setdefault("app", {})
        old = dict(a)
        a.update(new["app"])
        sys_ai = CFG.setdefault("ai", {})
        old_url = sys_ai.get("url", "")
        if ai is not None:
            sys_ai["url"] = ai
        try:
            _save_now()
        except OSError as e:          # flash full or similar: do not accept what would be gone after a restart
            a.update(old)
            sys_ai["url"] = old_url
            await ws.json_response(writer, {"ok": False, "msg": "could not be saved ({})".format(e)}, status=500)
            return True
        _load_boards()
        await ws.json_response(writer, {"ok": True, "boards": BOARDS, "sensor": a["sensor"], "sensor2": a["sensor2"], "scenes": a["scenes"], "timers": a["timers"],
                                        "alarms": a["alarms"], "alarm_volume": a["alarm_volume"], "server": a["server"], "wled": a["wled"], "atom": a["atom"], "gauge": a["gauge"], "weather": a["weather"],
                                        "markets": a["markets"], "news": a["news"],
                                        "calendars": [{"name": e["name"]} for e in a["calendars"]], "ai": {"url": sys_ai.get("url", "")}})
        return True
    return False
