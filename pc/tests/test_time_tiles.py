"""Timer, alarm clock, sun and moon, rain, scenes: logic, tiles, settings and the picture while something rings."""
import asyncio
import calendar
import json

import pytest

import M5
import app
import astro
import atom_switch
import display as disp
import hal
import ntp_clock
import rain
import scenes
import screens
import tiles
import tiles_time
import timers
import weather
import wled
from conftest import session_cookie
from helpers import request
from test_online import SIZES, ret
from test_touch_tiles import _draw, _fresh, _setup  # noqa: F401


def utc(*a):
    return calendar.timegm(a + (0,) * (6 - len(a)))


@pytest.fixture
def clock(demo, monkeypatch):
    """Adjustable clock: c.t = Unix time, c.go(s) lets time pass; tones are counted"""
    class C:
        t = utc(2026, 12, 30, 5, 0)                  # Wednesday, 06:00 in Berlin
        ms = 1000
        tones = []
        cfg, saved = demo

        def go(self, s):
            for _ in range(s):
                self.t += 1
                self.ms += 1000
                timers.tick(self.cfg)
    c = C()
    c.tones = []
    monkeypatch.setattr(hal, "ticks_ms", lambda: c.ms)
    monkeypatch.setattr(hal, "beep", lambda *a: c.tones.append(a))
    monkeypatch.setattr(ntp_clock, "unix_time", lambda: c.t)
    monkeypatch.setattr(ntp_clock, "is_synced", lambda: True)
    monkeypatch.setattr(ntp_clock, "local_time", lambda g=None: (ntp_clock.local_time_from_epoch(c.t, (g or {}).get("general") or {}), False))
    timers._reset()
    screens._RING[:] = [None, 0]
    tiles_time._DAY.clear()
    rain.FEED._reset(None)
    yield c
    timers._reset()
    rain.FEED._reset(None)


def _hit(i):
    x, y, w, h = tiles._ST["tiles"][0]["hits"][i][:4]
    assert w >= 54 and h >= 54
    return x + w // 2, y + h // 2


# ---- timer ----
@pytest.mark.parametrize("w,h", SIZES)
def test_timer_tile(clock, w, h):
    cfg = clock.cfg
    _setup(cfg, "timer", w, h, timers=[])
    d = disp.Display()
    assert "No timer set" in " ".join(_draw(cfg, d, True))
    _setup(cfg, "timer", w, h, timers=[{"name": "Tee", "min": 4}, {"name": "Lang", "min": 90}])
    assert "4 min" in _draw(cfg, d, True) and not screens.shows_seconds("board1", cfg)
    assert screens.touch("board1", *_hit(0), cfg) and _draw(cfg, d) == ["4:00"] and screens.shows_seconds("board1", cfg)
    clock.go(1)
    assert _draw(cfg, d) == ["3:59"]
    assert screens.touch("board1", *_hit(1), cfg) and _draw(cfg, d) == ["1:30:00"]
    assert screens.touch("board1", *_hit(0), cfg) and _draw(cfg, d) == ["4 min"]                  # second tap stops it
    clock.go(300)
    assert not timers.RINGING


def test_ring_and_snooze(clock):
    cfg = clock.cfg
    timers.tap_timer(cfg, "Tea")
    clock.go(239)
    assert not timers.RINGING and not clock.tones
    clock.go(1)
    assert [r["name"] for r in timers.RINGING] == ["Tea"] and clock.tones[0][2] == 153
    d, taps = disp.Display(), [(900, 500)]
    d.raise_errors = True
    M5.Lcd.texts = []
    assert screens.ring(d, taps) == "on" and not taps and {"Tea", "Timer 4 min", "STOP", "SNOOZE 5 MIN"} <= set(M5.Lcd.texts)
    taps.append((900, 500))
    assert screens.ring(d, taps) == "on" and timers.RINGING                                      # too early: meant for the page before
    clock.go(1)
    taps.append((640, 200))
    assert screens.ring(d, taps) == "on" and timers.RINGING                                      # next to the buttons
    taps.append((300, 500))
    assert screens.ring(d, taps) == "on" and not timers.RINGING and timers.left("t:Tea") == 300
    assert screens.ring(d, taps) == "end" and screens.ring(d, taps) is None
    clock.go(300)
    n = len(clock.tones)
    clock.go(timers.SOUND_S + 50)
    assert timers.RINGING and len(clock.tones) - n <= timers.SOUND_S                              # silent after 10 min, the picture stays
    screens.ring(d, taps)
    clock.go(1)
    taps.append((900, 500))
    screens.ring(d, taps)
    assert not timers.RINGING and not timers.RUN and screens.ring(d, taps) == "end"


def test_two_at_once(clock):
    timers.start("t:A", "A", 5, "")
    timers.start("t:B", "B", 5, "")
    clock.go(5)
    assert [r["name"] for r in timers.RINGING] == ["A", "B"]
    timers.answer(False)
    assert [r["name"] for r in timers.RINGING] == ["B"]


def test_restart(clock, monkeypatch):
    cfg = clock.cfg
    timers.start("t:Pizza", "Pizza", 720, "Timer 12 min")
    timers.start("t:Tee", "Tee", 60, "Timer 1 min")
    timers.start("t:Alt", "Alt", 10, "")
    timers.store()
    timers._reset()
    clock.t += 100                                                                              # restart, new ticks
    clock.ms = 5
    timers.load()
    timers.restore()
    assert timers.left("t:Pizza") == 620 and sorted(r["name"] for r in timers.RINGING) == ["Alt", "Tee"]
    timers._reset()
    clock.t += timers.LATE_S + 1000
    timers.load()
    timers.restore()
    assert not timers.RUN and not timers.RINGING                                                 # much too late
    import config_store
    open(config_store.path(timers.FILE), "w").write("{broken")
    timers.load()
    assert timers._ST["stored"] == []
    assert cfg


# ---- alarm clock ----
def _alarm(cfg, **a):
    cfg["app"]["alarms"] = timers.check_alarms([dict({"name": "Work", "time": "06:30", "days": [0, 1, 2, 3, 4], "on": True}, **a)])


def test_alarm(clock):
    cfg = clock.cfg
    _alarm(cfg)
    clock.go(1799)
    assert not timers.RINGING
    clock.go(1)
    assert [(r["name"], r["text"]) for r in timers.RINGING] == [("Work", "Alarm 06:30")]
    timers.answer(False)
    clock.go(120)
    assert not timers.RINGING and cfg["app"]["alarms"][0]["on"]                                  # only once a day
    clock.t = utc(2027, 1, 2, 5, 29, 50)                                                         # Saturday
    clock.go(30)
    assert not timers.RINGING
    _alarm(cfg, days=[], time="06:31")
    clock.go(60)
    assert timers.RINGING and not cfg["app"]["alarms"][0]["on"] and timers._ST["save"]            # once: switches itself off
    timers._reset()
    _alarm(cfg, on=False)
    clock.t = utc(2027, 1, 4, 5, 29, 50)
    clock.go(30)
    assert not timers.RINGING


def test_alarm_midnight_and_gaps(clock):
    cfg = clock.cfg
    _alarm(cfg, time="23:59", days=[2])
    clock.t = utc(2026, 12, 30, 22, 58, 30)
    clock.go(1)
    clock.t += 120                                                                              # held up for two minutes over midnight
    clock.go(1)
    assert timers.RINGING
    timers._reset()
    clock.go(1)
    _alarm(cfg, time="03:00", days=[])
    clock.t += 6 * 3600                                                                         # clock set: nothing is caught up
    clock.go(1)
    assert not timers.RINGING


@pytest.mark.parametrize("w,h", SIZES)
def test_alarm_tile(clock, w, h):
    cfg = clock.cfg
    _setup(cfg, "alarm", w, h, alarms=[])
    d = disp.Display()
    assert "No alarm set" in " ".join(_draw(cfg, d, True))
    _setup(cfg, "alarm", w, h, alarms=timers.check_alarms([{"name": "Work", "time": "6:30", "days": [4, 0, 1, 2, 3], "on": True}]))
    t = _draw(cfg, d, True)
    assert ("06:30" if w == 1 else "06:30  Work, Mon-Fri") in t and "ON" in t
    assert screens.touch("board1", *_hit(0), cfg) and not cfg["app"]["alarms"][0]["on"] and "OFF" in _draw(cfg, d)


def test_days_text():
    f = timers.days_text
    assert [f(x) for x in ([], range(7), range(5), [5, 6], [0, 2], [0, 1, 2, 3, 5])] == ["once", "daily", "Mon-Fri", "Sat-Sun", "Mo We", "Mo Tu We Th Sa"]


def test_time_settings(demo):
    ck = session_cookie()
    ok = {"timers": [{"name": " Ei ", "min": 6}], "alarms": [{"name": "", "time": "7:05", "days": [6, 0, 0], "on": True}], "alarm_volume": 30}
    st, _, body = request("POST", "/api/app", ck, ok)
    d = json.loads(body)
    assert st == 200 and d["timers"] == [{"name": "Ei", "min": 6}] and d["alarms"] == [{"name": "", "time": "07:05", "days": [0, 6], "on": True}] and d["alarm_volume"] == 30
    e = {"name": "a", "min": 1}
    for bad in ({"timers": "x"}, {"timers": [1]}, {"timers": [{"name": "", "min": 1}]}, {"timers": [{"name": "a", "min": 0}]}, {"timers": [{"name": "a", "min": 1.5}]},
                {"timers": [e, e]}, {"timers": [{"name": str(i), "min": 1} for i in range(9)]}, {"alarm_volume": 0}, {"alarm_volume": "50"},
                {"alarms": [{"time": "24:00", "days": [], "on": True}]}, {"alarms": [{"time": "6", "days": [], "on": True}]}, {"alarms": [{"time": "06:00", "days": [7], "on": True}]},
                {"alarms": [{"time": "06:00", "days": [], "on": 1}]}, {"alarms": [{"time": "06:00", "days": [], "on": True}] * 2}):
        assert request("POST", "/api/app", ck, bad)[0] == 400, bad
    assert request("POST", "/api/timers", ck, {"volume": 40})[0] == 200 and request("POST", "/api/timers", ck, {"volume": 400})[0] == 400
    assert json.loads(request("GET", "/api/timers", ck)[2]) == {"running": [], "ringing": []}
    assert request("GET", "/api/timers")[0] == 401


# ---- sun and moon: reference values of the US Naval Observatory (UTC) ----
REF = [((53.55, 9.99), (2026, 12, 30), "07:37", "15:09", None, "10:27", 53), ((53.55, 9.99), (2027, 3, 28), "05:04", "17:48", "00:49", "07:06", 65),
       ((-33.87, 151.21), (2026, 6, 15), "20:59", "06:53", "22:09", "06:40", 0), ((40.71, -74.01), (2027, 9, 10), "10:32", "23:14", "20:42", "05:08", 75)]


@pytest.mark.parametrize("place,day,sr,ss,mr,ms,lit", REF)
def test_rise_and_set(place, day, sr, ss, mr, ms, lit):
    t0 = utc(*day)
    got = astro.rise_set("sun", t0, t0 + 86400, *place) + astro.rise_set("moon", t0, t0 + 86400, *place)
    for u, ref in zip(got, (sr, ss, mr, ms)):
        assert (u is None) == (ref is None)
        if ref:
            assert abs((u - t0) / 60 - int(ref[:2]) * 60 - int(ref[3:])) <= 2, (ref, u)
    assert abs(astro.lit(astro.elongation(t0 + 43200)) - lit) <= 1


def test_phases():
    now = utc(2026, 12, 30, 12)
    assert abs(astro.next_phase(now, 0) - utc(2027, 1, 7, 20, 24)) < 1200 and abs(astro.next_phase(now, 180) - utc(2027, 1, 22, 12, 17)) < 1200
    assert [astro.phase_name(e) for e in (0, 359, 45, 90, 135, 180, 225, 270, 315)] == ["New moon", "New moon"] + list(astro.PHASES[1:])


def test_day_start_when_the_clock_changes():
    def local(u):
        return ntp_clock.local_time_from_epoch(u, {"utc_offset": 1, "dst_auto": True})
    for d, h0 in (((2027, 3, 28), 23), ((2027, 10, 31), 22), ((2027, 6, 1), 22)):
        for h in (1, 9, 20):
            want = utc(*d) - (24 - h0) * 3600
            assert astro.day_start(utc(*d, h), local) == want


@pytest.mark.parametrize("w,h", SIZES)
def test_sunmoon_tile(clock, w, h):
    cfg = clock.cfg
    _setup(cfg, "sunmoon", w, h, weather={"place": "", "lat": None, "lon": None})
    d = disp.Display()
    assert "No place set" in _draw(cfg, d, True)
    cfg["app"]["weather"] = {"place": "Hamburg", "lat": 53.55, "lon": 9.99}
    t = " ".join(_draw(cfg, d))
    assert "08:37" in t and "16:0" in t and "Waning gibbous" in t and "--" in t and _draw(cfg, d) == []
    clock.t += 86400
    t = " ".join(_draw(cfg, d))
    assert "01:07" in t and "Last quarter" in t


# ---- rain ----
def _steps(t0, *mm):
    return {"minutely_15": {"time": [t0 + 900 * i for i in range(len(mm))], "precipitation": list(mm), "snowfall": [0] * len(mm)}}


def test_rain_summary():
    t = 1798644600
    f = rain.summary
    assert f([(t, 0, False), (t + 900, .3, False)]) == ("dry", t, False) and f([(t, .2, False), (t + 900, .05, False)]) == ("wet", t, False)
    assert f([(t, 0, False)]) == ("dry", None, False) and f([(t, 0, False), (t + 900, 1, True)])[2] is True
    for bad in ({}, [], {"minutely_15": {}}, {"minutely_15": {"time": [], "precipitation": []}}, {"minutely_15": {"time": [1], "precipitation": [None]}}):
        with pytest.raises(ValueError):
            rain.parse(bad)


@pytest.mark.parametrize("w,h", SIZES)
def test_rain_tile(clock, w, h):
    cfg = clock.cfg
    clock.t = utc(2026, 12, 30, 15, 40)
    _setup(cfg, "rain", w, h, weather={"place": "", "lat": None, "lon": None})
    d = disp.Display()
    assert "No place set" in " ".join(_draw(cfg, d, True))
    cfg["app"]["weather"] = {"place": "Hamburg", "lat": 53.55, "lon": 9.99}
    k, t0 = weather.key(cfg), utc(2026, 12, 30, 15, 30)
    asyncio.run(rain.fetch(k, ret(_steps(t0, *([0, 0, 0, .4] + [1] * 22)))))
    t = _draw(cfg, d)
    assert "Rain from" in t and "17:00" in t and _draw(cfg, d) == []
    asyncio.run(rain.fetch(k, ret(_steps(t0, *([0, 1.0, .5] + [0] * 23)))))
    t = _draw(cfg, d)
    assert "Rain until" in t
    asyncio.run(rain.fetch(k, ret(_steps(t0, *[0] * 26))))
    t = _draw(cfg, d)
    assert "No rain for" in t and "6 h" in t
    asyncio.run(rain.fetch(k, ret(OSError(110))))
    clock.t += 7200
    clock.ms += 7200000
    _draw(cfg, d)
    clock.t += 7 * 3600                                                                         # everything is in the past
    assert "Old data" in _draw(cfg, d)


# ---- scenes ----
LAMP, ATOM = {"name": "L", "host": "l:80"}, {"host": "a:80", "names": ["R1", ""]}
FILM = {"name": "Film", "do": [{"host": "l:80", "relay": 0, "on": True, "bri": 25}, {"host": "a:80", "relay": 1, "on": False, "bri": 0}]}


@pytest.mark.parametrize("w,h", SIZES)
def test_scene(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "scenes", w, h, scenes=[])
    d = disp.Display()
    assert "No scene set" in " ".join(_draw(cfg, d, True))
    _setup(cfg, "scenes", w, h, scenes=scenes.check([FILM]), wled=[LAMP], atom=[ATOM])
    assert "SET" in _draw(cfg, d, True) and scenes.state(cfg, FILM) == "off"
    light, rel = {"on": False, "bri": 255}, {"relay1_state": True, "relay2_state": True}
    asyncio.run(wled.fetch("l:80", ret(light)))
    asyncio.run(atom_switch.fetch("a:80", ret(rel)))
    assert screens.touch("board1", *_hit(0), cfg) and _draw(cfg, d) == ["..."]
    assert wled.COMMANDS == {"l:80": {"on": True, "bri": 25}} and atom_switch.COMMANDS == {("a:80", 1): False}

    async def post(h, path, body, *a):
        if "json" in path:
            light.update(json.loads(body))
        else:
            rel["relay1_state"] = not rel["relay1_state"]
    asyncio.run(wled.send("l:80", post, ret(light)))
    asyncio.run(atom_switch.send("a:80", 1, post, ret(rel)))
    assert light == {"on": True, "bri": 63} and rel == {"relay1_state": False, "relay2_state": True}
    assert scenes.state(cfg, FILM) == "on" and "ON" in _draw(cfg, d)
    scenes.command(cfg, "Film")
    asyncio.run(wled.send("l:80", ret(OSError(110)), ret(OSError(110))))
    asyncio.run(atom_switch.send("a:80", 1, post, ret(rel)))
    assert scenes.state(cfg, FILM) == "bad" and rel["relay1_state"] is False
    _setup(cfg, "scenes", w, h, wled=[], atom=[])                                                # devices removed: nothing is sent any more
    wled.COMMANDS.clear()
    assert scenes.state(cfg, FILM) == "none" and not scenes.command(cfg, "Film") and not wled.COMMANDS


def test_scene_settings(demo):
    ck = session_cookie()
    st, _, body = request("POST", "/api/app", ck, {"scenes": [{"name": " Film ", "do": [{"host": "http://l/", "on": False, "bri": 30}]}]})
    assert st == 200 and json.loads(body)["scenes"] == [{"name": "Film", "do": [{"host": "l:80", "relay": 0, "on": False, "bri": 0}]}]
    a = FILM["do"][0]
    for bad in ("x", [1], [{"name": "a"}], [{"name": "", "do": [a]}], [{"name": "a", "do": []}], [{"name": "a", "do": [a, a]}], [{"name": "a", "do": [1]}], [FILM, FILM],
                [{"name": "a", "do": [dict(a, relay=3)]}], [{"name": "a", "do": [dict(a, bri=101)]}], [{"name": "a", "do": [dict(a, on=1)]}]):
        assert request("POST", "/api/app", ck, {"scenes": bad})[0] == 400, bad


# ---- nothing is drawn outside of the tile ----
@pytest.mark.parametrize("kind", ["timer", "alarm", "sunmoon", "rain", "scenes", "sensor"])
@pytest.mark.parametrize("w,h", SIZES)
def test_stays_inside(clock, monkeypatch, kind, w, h):
    import sensor
    from test_sensor import MONITOR
    cfg = clock.cfg
    _setup(cfg, kind, w, h, weather={"place": "Hamburg", "lat": 53.55, "lon": 9.99}, timers=[{"name": "Waschmaschine"[:12], "min": 1440}] + [{"name": "T%d" % i, "min": 9} for i in range(7)],
           alarms=timers.check_alarms([{"name": "Wochenende x", "time": "10:0%d" % i, "days": [0, 2, 3, 5], "on": True} for i in range(4)]),
           scenes=[dict(FILM, name="Weihnachten %d" % i) for i in range(6)], wled=[LAMP], atom=[ATOM], sensor2={"host": "m", "name": "Wohnzimmer oben links"})
    timers.tap_timer(cfg, "Waschmaschin")
    asyncio.run(sensor.fetch("m", ret(MONITOR), 1))
    asyncio.run(rain.fetch(weather.key(cfg), ret(_steps(clock.t, *[30 + i for i in range(26)]))))
    bx, by, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
    bad = []

    def rect(what, x, y, ww, hh):
        if ww < 0 or hh < 0 or x < bx or y < by or x + ww > bx + bw or y + hh > by + bh:
            bad.append((what, x, y, ww, hh))
    d = disp.Display()
    o = {n: getattr(d, n) for n in ("clear_rect", "rect", "round_rect", "circle_fill", "text")}
    monkeypatch.setattr(d, "clear_rect", lambda x, y, ww, hh, c=disp.BLACK: (rect("c", x, y, ww, hh), o["clear_rect"](x, y, ww, hh, c)))
    monkeypatch.setattr(d, "rect", lambda x, y, ww, hh, *a, **k: (rect("r", x, y, ww, hh), o["rect"](x, y, ww, hh, *a, **k)))
    monkeypatch.setattr(d, "round_rect", lambda x, y, x1, y1, *a: (rect("rr", x, y, x1 - x, y1 - y), o["round_rect"](x, y, x1, y1, *a)))
    monkeypatch.setattr(d, "circle_fill", lambda x, y, r, c: (rect("o", x - r, y - r, 2 * r, 2 * r), o["circle_fill"](x, y, r, c)))
    monkeypatch.setattr(d, "text", lambda s, x, y, *a, **k: (rect(s, x, y, d.text_width(s, k.get("size")), 27), o["text"](s, x, y, *a, **k)))
    for _ in tiles.TYPES[kind]["draw"](d, (bx, by, bw, bh), {"station": 2}, cfg, {}):
        pass
    assert not bad
    assert app.BOARDS
