"""Pages and settings under real MicroPython (unix port): finds calls that only exist in CPython, which pytest
does not see.  Usage:  micropython -X heapsize=64M pc/mpy_flow.py   (how to build the unix port: README)"""
import os
import sys
HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
sys.path.insert(0, HERE)
sys.path.insert(0, HERE + "/..")
try:
    import ssl  # noqa: F401
except ImportError:                      # this unix build has no TLS; nothing is fetched here
    sys.modules["ssl"] = object()
import config_store
try:
    os.mkdir("/tmp/tab5_home_mpy")
except OSError:
    pass
config_store.set_data_dir("/tmp/tab5_home_mpy")
import app
import display as disp
import screens
import tiles

cfg = config_store.load_config()
app.setup(cfg, lambda: config_store.save_config(cfg))
d = disp.Display()
d.raise_errors = True
cfg["app"]["boards"] = [
    {"name": "Küche", "tiles": [{"type": "clock", "x": 0, "y": 0, "w": 1, "h": 1},
                                {"type": "clock", "x": 1, "y": 0, "w": 2, "h": 1, "opt": {"seconds": False}},
                                {"type": "clock", "x": 0, "y": 1, "w": 2, "h": 2}]},
    {"name": "Leer", "tiles": []}]
app.validate(cfg)
app.apply_config(cfg)
config_store.save_config(cfg)
assert config_store.load_config()["app"]["boards"] == app.BOARDS
assert screens.title("board1") == "Kueche", screens.title("board1")
for n in screens.active_screens():
    screens.draw_all(d, n, cfg)
    screens.draw_screen(d, n, cfg, False)
    print(n, "ok")
for bad in ([], [{"tiles": [{"type": "x"}]}], [{"tiles": [{"type": "clock", "x": True, "y": 0, "w": 1, "h": 1}]}]):
    try:
        tiles.check_boards(bad)
    except ValueError as e:
        print("rejected:", e)
    else:
        raise AssertionError(bad)
# sensor and AI tile in all sizes: without an address, with values, after a failure
import ai_widget
import asyncio
import hal
import air
import cal_google
import homeserver
import gauge
import json
import quotes
import wled
import atom_switch
import hal
import ntp_clock
import rain
import scenes
import timers
import ics
import markets
import ntp_clock
import news
import warnings_de
import sensor
import weather
RAW = {"device_name": "Büro", "bme680": {"ok": True, "temperature": 21.4, "humidity": 45, "pressure": 1013.2},
       "iaq": {"ok": True, "score": 82, "confidence": 100.0}}


async def good(*a):
    return RAW


async def bad(*a):
    raise OSError(116)

for step in ("empty", "values", "outage"):
    if step == "values":
        cfg["app"]["sensor"]["host"] = sensor.normalize_host("http://192.0.2.30/api/status")
        cfg["ai"]["url"] = "192.0.2.10:5036"
        asyncio.run(sensor.fetch("192.0.2.30", good))
        ai_widget.STATE.update(url=ai_widget.url(cfg), ok=True, mono=hal.ticks_ms(), error="", data=ai_widget.parse(
            {"level": 1, "headline": "Büro trocken", "summary": "Lüften hilft kaum. " * 20, "data_age_s": 5}))
    elif step == "outage":
        asyncio.run(sensor.fetch("192.0.2.30", bad))
        ai_widget.STATE.update(ok=False, data=None, error="timed out")
    if step == "values":
        cfg["app"]["weather"] = weather.check({"place": "Köln", "lat": 50.94, "lon": 6.96})
        cfg["app"]["markets"] = markets.check([{"symbol": "^gdaxi", "name": "DAX"}, {"symbol": "X", "name": ""}])

        async def wx(*a):
            return {"utc_offset_seconds": 3600, "current": {"temperature_2m": -3.6, "weather_code": 71, "is_day": 0},
                    "daily": {"time": [1798326000], "weather_code": [95], "temperature_2m_max": [1], "temperature_2m_min": [-5],
                              "precipitation_probability_max": [None]}}

        async def mk(*a):
            return {"chart": {"result": [{"meta": {"regularMarketPrice": 26306.1, "previousClose": 26000, "regularMarketTime": 1798043729},
                                          "indicators": {"quote": [{"close": [1, None, 2.5, 2]}]}}]}}
        asyncio.run(weather.fetch(weather.key(cfg), wx))
        asyncio.run(markets.fetch("^GDAXI", mk))
        asyncio.run(markets.fetch("X", bad))
        assert weather.view(cfg)["kind"] == "ok" and markets.view("^GDAXI")["kind"] == "ok" and markets.view("X")["kind"] == "error"
        cfg["app"]["news"] = news.check([{"name": "Süd", "url": "https://example.org/rss"}])

        async def rss(*a):
            return ('<item><title>Süd &amp; &#252;ber</title><description><![CDATA[<b>Text</b> &uuml;]]></description>'
                    '<pubDate>Sun, 27 Dec 2026 10:14:39 +0100</pubDate></item>').encode() + b"<item><title>\xfc</title></item><item><title>ab"

        async def nina(url, *a):
            if "brightsky" in url:
                return {"location": {"warn_cell_id": 705315101, "district": "Köln"}}
            return [{"payload": {"data": {"headline": "WARNUNG vor STURMBÖEN", "severity": "Severe"}}, "expires": "2030-12-27T12:00:00+01:00"}]
        asyncio.run(news.fetch("https://example.org/rss", rss))
        asyncio.run(warnings_de.fetch(warnings_de.key(cfg), nina))
        assert [n["title"] for n in news.merged(cfg)[0]] == ["Sued & ueber", "ue"], news.merged(cfg)
        assert warnings_de.view(cfg)["data"][0]["title"] == "WARNUNG vor STURMBOEEN", warnings_de.view(cfg)
        # calendar at a fixed time (27 Dec 2026 10:00 CET)
        ntp_clock.unix_time = lambda: 1798362000
        ntp_clock.is_synced = lambda: True
        cu = "https://calendar.google.com/calendar/ical/x/private-1/basic.ics"
        cfg["app"]["calendars"] = cal_google.check([{"name": "P", "ical_url": cu}])
        ICS = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;TZID=Europe/Berlin:20240101T180000\r\nDTEND;TZID=Europe/Berlin:20240101T190000\r\n"
               "RRULE:FREQ=WEEKLY;COUNT=400;BYDAY=MO\r\nEXDATE;TZID=Europe/Berlin:20270104T180000\r\nUID:1\r\nSUMMARY:Süd\\, Kurs\r\nEND:VEVENT\r\n"
               "BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20261227\r\nSUMMARY:heute\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n").encode()

        async def google(url, sink, roots):
            assert len(roots) == 4 and roots[0][0] == 0x30
            for i in range(0, len(ICS), 37):
                await sink(ICS[i:i + 37])
        asyncio.run(cal_google.fetch(cu, cfg["general"], google))
        ev = cal_google.merged(cfg)
        assert ev[1] == "ok" and [(e["title"], ics.civil(e["a"] if e["allday"] else e["a"] // 86400)) for e in ev[0]] == [
            ("heute", (2026, 12, 27)), ("Sued, Kurs", (2026, 12, 28)), ("Sued, Kurs", (2027, 1, 11)), ("Sued, Kurs", (2027, 1, 18)), ("Sued, Kurs", (2027, 1, 25))], ev
        cfg["app"]["server"] = homeserver.check({"host": "http://192.0.2.13/", "pc": "192.0.2.13"})
        HS = {"/api/shopping-list": '{"ok":true,"items":[{"text":"Möhren","done":true},{"text":"Butter","done":false}]}',
              "/api/todo-list": '{"ok":true,"items":[]}',
              "/api/server-status": '{"ok":true,"containers":[{"name":"a","status":"running"},{"name":"b","status":"exited"}]}',
              "/api/quote": '{"ok":true,"quote":{"text":"Grün ist gut","author":"Ich"}}',
              "/api/defcon": '{"ok":true,"updated":"2026-11-21T03:02:30Z","regions":[{"name":"Germany","value":2.5}]}',
              "/api/ews": '{"ok":true,"alertLevel":"normal","asOf":"2026-12-27T08:59:30+00:00","baselineMean":456.4,"concurrentCount":461,"emergencyLevel":1}',
              "/sse": "data: Page0|{|}Simple1|CPU usage 8^{|}Simple3|CPU temp 37^{|}Simple5|^{|}Simple7|GPU temp 0^{|}"}

        async def hs(url, *a):
            return HS["/" + url.split("/", 3)[3]].encode()
        for src in homeserver.SOURCES:
            asyncio.run(homeserver.fetch(homeserver.host(cfg, src), src, hs))
        assert [e[:2] for e in homeserver.view(cfg, "shopping")["data"]] == [("Butter", False), ("Moehren", True)], homeserver.view(cfg, "shopping")
        assert homeserver.view(cfg, "pc")["data"] == {"cpu": 8.0, "cpu_t": 37.0, "gpu": None, "gpu_t": None}
        # ticking off: everything else stays byte by byte, also emojis as surrogate pairs
        SRV = [b'{"items":[{"done":false,"text":"Pizza \\ud83c\\udf55 [x], \\"a\\""},{"done":false,"text":"M\xc3\xb6hren \xf0\x9f\xa5\x95"}],"ok":true}']

        async def lget(url, *a):
            return SRV[0]

        async def lpost(h, path, body, *a):
            SRV[0] = body[:-1] + b',"ok":true}'
            return b'{"ok":true}'
        H = homeserver.host(cfg, "todo")
        asyncio.run(homeserver.fetch(H, "todo", lget))
        assert homeserver.toggle(cfg, "todo", homeserver.view(cfg, "todo")["data"][1])
        asyncio.run(homeserver.write(*homeserver.PENDING.pop(0), get=lget, post=lpost))
        assert SRV[0] == b'{"items":[{"done":false,"text":"Pizza \\ud83c\\udf55 [x], \\"a\\""},{"done":false,"text":"M\xc3\xb6hren \xf0\x9f\xa5\x95","done":true}],"ok":true}', SRV
        assert json.loads(SRV[0])["items"][1]["done"] is True and homeserver.view(cfg, "todo")["data"][1][1] is True
        cfg["app"]["wled"] = wled.check([{"name": "Süd", "host": "http://192.0.2.40/"}, {"name": "", "host": "192.0.2.41"}])

        async def lamp(*a):
            return {"on": True, "bri": 128, "seg": [{"col": [[255, 160, 0], []]}]}
        asyncio.run(wled.fetch("192.0.2.40:80", lamp))
        asyncio.run(wled.fetch("192.0.2.41:80", bad))
        assert wled.command(cfg, "192.0.2.40:80", "up") and wled.view("192.0.2.40:80")["data"]["bri"] == 75
        asyncio.run(wled.send("192.0.2.40:80", lamp, lamp))
        assert not wled.COMMANDS and wled.view("192.0.2.40:80")["data"] == {"on": True, "bri": 50, "rgb": 0xFFA000}, wled.view("192.0.2.40:80")

        cfg["app"]["atom"] = atom_switch.check([{"host": "192.0.2.50", "names": ["Süd", ""]}, {"host": "192.0.2.51"}])
        REL = [True, False]

        async def rget(*a):
            return {"relay1_state": REL[0], "relay2_state": REL[1]}

        async def rpost(h, path, *a):
            REL[int(path[-1]) - 1] ^= True
        asyncio.run(atom_switch.fetch("192.0.2.50:80", rget))
        asyncio.run(atom_switch.fetch("192.0.2.51:80", bad))
        assert atom_switch.command(cfg, "192.0.2.50:80", 1) and not atom_switch.command(cfg, "192.0.2.50:80", 2)
        asyncio.run(atom_switch.send("192.0.2.50:80", 1, rpost, rget))
        assert not atom_switch.COMMANDS and not any(REL) and atom_switch.view("192.0.2.50:80", 1)["data"] is False

        cfg["app"]["scenes"] = scenes.check([{"name": "Aus", "do": [{"host": "192.0.2.40", "on": False}, {"host": "192.0.2.50", "relay": 1, "on": True}]}])
        assert scenes.command(cfg, "Aus") and scenes.state(cfg, cfg["app"]["scenes"][0]) == "run"
        wled.COMMANDS.clear()
        atom_switch.COMMANDS.clear()
        cfg["app"]["alarms"] = timers.check_alarms([{"name": "Früh", "time": "6:30", "days": [0, 1], "on": True}])

        async def monitor(url, *a):
            if url.endswith("/api/status"):
                raise sensor.httpc.HTTPError("HTTP 401")
            return {"sensors": [{"slot": 1, "name": "Room", "ok": True, "temp_c": 22.6, "humidity": 48.6}], "noise": {"ok": True, "db": 36.2}, "alarms": {"shock": {"active": True}}}
        cfg["app"]["sensor2"]["host"] = "192.0.2.31"
        asyncio.run(sensor.fetch("192.0.2.31", monitor, 1))
        assert sensor.view(cfg, 1)["data"]["alarm"] == "Shock" and sensor.view(cfg, 1)["data"]["db"] == 36.2
        NOW = int(ntp_clock.unix_time())

        async def rn(*a):
            return {"minutely_15": {"time": [NOW + 900 * (i + 1) for i in range(26)], "precipitation": [0, 0.3] * 13, "snowfall": [0] * 26}}
        asyncio.run(rain.fetch(weather.key(cfg), rn))
        assert rain.summary(rain.ahead(rain.view(cfg)["data"], NOW))[0] == "dry"
        synced, ntp_clock.is_synced = ntp_clock.is_synced, lambda: True
        with open(config_store.path(timers.FILE), "w") as f:         # nothing left over from the last run
            f.write("[]")
        timers.load()
        timers.restore()
        timers.tap_timer(cfg, "Pizza")
        timers.store()
        timers.RUN.clear()
        timers.load()
        timers.restore()
        assert 715 < timers.left("t:Pizza") <= 721, timers.RUN
        for full in (True, False):
            for kind in ("timer", "sunmoon", "rain", "alarm"):
                cfg["app"]["boards"] = [{"name": "Z", "tiles": [{"type": kind, "x": 0, "y": 0, "w": 2, "h": 2}, {"type": kind, "x": 2, "y": 0, "w": 1, "h": 2}, {"type": kind, "x": 3, "y": 0, "w": 1, "h": 1}]}]
                app.apply_config(cfg)
                screens.draw_screen(d, "board1", cfg, full)
        timers.start("t:x", "Ei", 0, "Timer")
        timers.tick(cfg)
        TAPS = []
        assert screens.ring(d, TAPS) == "on"
        screens._RING[1] = hal.ticks_add(hal.ticks_ms(), -1000)
        TAPS.append((900, 500))
        assert screens.ring(d, TAPS) == "on" and screens.ring(d, TAPS) == "end" and not timers.RINGING
        timers.RUN.clear()
        ntp_clock.is_synced = synced

        async def aq(*a):
            return {"current": {"european_aqi": 38, "pm2_5": 9.1, "pm10": None, "birch_pollen": 12.0, "grass_pollen": 0.0}}
        asyncio.run(air.fetch(weather.key(cfg), aq))
        async def pg(url, *a):
            if "/W/" in url:
                return [{"timestamp": "2026-12-27T%02d:%02d:00+01:00" % (7 + i // 4, i % 4 * 15), "value": 190 + i} for i in range(10)]
            return {"water": {"longname": "ELBE"}, "timeseries": [{"shortname": "W", "unit": "cm", "equidistance": 15,
                    "currentMeasurement": {"timestamp": "2026-12-27T09:15:00+01:00", "value": 199.0, "stateMnwMhw": "normal"}}]}

        async def zq(*a):
            return [{"q": "It's your life.", "a": "Eleanor"}]
        asyncio.run(gauge.fetch(gauge.setting(cfg)["uuid"], pg))
        asyncio.run(quotes.fetch(zq))
        gd = gauge.view(cfg)["data"]
        assert gd["chg"] == 4 and len(gd["pts"]) == 10 and homeserver.view(cfg, "quote")["data"]["text"] == "Gruen ist gut", gd
        assert air.view(cfg)["data"]["pollen"][0] == ("Birch", 12.0), air.view(cfg)
    for kind in ("sensor", "ai", "weather", "markets", "news", "warnings", "calendar", "shopping", "todo", "server", "lights", "switches", "scenes", "timer", "alarm", "sunmoon", "rain", "air", "note", "gauge", "quote", "defcon", "ews", "bot"):
        for w, h in ((1, 1), (2, 1), (1, 2), (2, 2), (4, 3)):
            cfg["app"]["boards"] = [{"name": "T", "tiles": [{"type": kind, "x": 0, "y": 0, "w": w, "h": h}]}]
            app.apply_config(cfg)
            screens.draw_screen(d, "board1", cfg)
            screens.draw_screen(d, "board1", cfg, False)
    print(step, sensor.view(cfg)["kind"], app.state())
print("OK")
