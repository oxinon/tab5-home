"""Tiles note, water level, quote, DEFCON, EWS: sources, old data, settings, drawing."""
import asyncio
import json

import pytest

import M5
import app
import display as disp
import gauge
import homeserver as hs
import ntp_clock
import quotes
import screens
import tiles
from conftest import session_cookie
from feed import unix
from helpers import request
from test_online import SIZES, ret

NOW = unix(2026, 12, 27, 11, 35)
MIRROR = {"quote": {"ok": True, "quote": {"text": "Der Weg ist das Ziel, " * 6, "author": "Konfuzius"}},
          "defcon": {"ok": True, "updated": "2026-12-25T03:02:30Z", "regions": [{"name": n, "value": v} for n, v in (("United States", 1.8), ("Europa", 3.2), ("Süd", 4.5), ("Asia", 2.5), ("Africa", 3.5), ("leer", None))]},
          "ews": {"ok": True, "alertLevel": "normal", "asOf": "2026-12-27T11:29:30+00:00", "baselineMean": 456.4, "concurrentCount": 461, "emergencyLevel": 1}}


def station(value=192.0, eq=15, t="2026-12-27T12:30:00+01:00", state="normal", unit="cm"):
    return {"longname": "SCHÖNA", "water": {"longname": "ELBE"}, "timeseries": [{"shortname": "Q"}, {"shortname": "W", "unit": unit, "equidistance": eq,
            "currentMeasurement": {"timestamp": t, "value": value, "stateMnwMhw": state}}]}


def curve(n, eq, end=12 * 60 + 30, rise=1.0):
    return [{"timestamp": "2026-12-%02dT%02d:%02d:00+01:00" % (27 if m >= 0 else 26, m % 1440 // 60, m % 60), "value": 100 + rise * i}
            for i, m in enumerate(end - eq * (n - 1 - k) for k in range(n))]


def pegel(st, cu):
    async def f(url, *a):
        r = cu if "/W/" in url else st
        if isinstance(r, Exception):
            raise r
        return r
    return f


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    def reset():
        for f in list(hs.FEEDS.values()) + [gauge.FEED, quotes.FEED]:
            f._reset(None)
    reset()
    monkeypatch.setattr(ntp_clock, "is_synced", lambda: True)
    monkeypatch.setattr(ntp_clock, "unix_time", lambda: NOW)
    monkeypatch.setattr("tiles_more._turn", lambda n: 0)
    yield
    reset()


def _setup(cfg, kind, w, h, opt=None, **a):
    cfg["app"].update(boards=[{"name": "A", "tiles": [{"type": kind, "x": 0, "y": 0, "w": w, "h": h, "opt": opt or {}}]}],
                      server={"host": "s:1", "pc": ""}, gauge={"name": "Schöna", "uuid": "u"}, **a)
    app.apply_config(cfg)


def _draw(cfg, d, full=False):
    d.raise_errors = True
    M5.Lcd.texts = []
    screens.draw_screen(d, "board1", cfg, full)
    return list(M5.Lcd.texts)


def _mirror(src, x=None):
    asyncio.run(hs.fetch("s:1", src, ret(x if isinstance(x, Exception) else json.dumps(x or MIRROR[src]).encode())))


def _gauge(st, cu):
    asyncio.run(gauge.fetch("u", pegel(st, cu)))
    return gauge.FEED.view("u")["data"]


def test_gauge_source():
    d = _gauge(station(143.5), curve(96, 15, rise=0.5))
    assert (d["v"], d["chg"], d["hours"], d["state"], d["water"], len(d["pts"])) == (143.5, -2.0, 24, "Normal", "ELBE", 96)
    gauge.FEED._reset(None)
    d = _gauge(station(459, eq=1, state="unknown"), curve(360, 1))
    assert (d["chg"], d["hours"], d["state"], len(d["pts"]), d["pts"][-1]) == (60.0, 6, "", 24, 459)
    gauge.FEED._reset(None)
    gap = curve(96, 15)
    del gap[-6:-1]                                               # gap: no invented change per hour
    assert _gauge(station(), gap)["chg"] is None
    gauge.FEED._reset(None)
    d = _gauge(station(), OSError(110))
    assert gauge.FEED.view("u")["kind"] == "ok" and d["pts"] == [192.0] and d["chg"] is None


def test_gauge_history_is_continued_without_a_second_request():
    _gauge(station(200), curve(96, 15))
    boom = AssertionError("Verlauf noch einmal geholt")
    d = _gauge(station(210, t="2026-12-27T12:45:00+01:00"), boom)
    assert d["pts"][-2:] == [195, 210] and len(d["pts"]) == 97 and d["hours"] == 24
    d = _gauge(station(211, t="2026-12-27T12:50:00+01:00"), boom)               # too close: only as the end point
    assert d["pts"][-2:] == [210, 211] and len(d["hist"]) <= 97
    d = _gauge(station(212, t="2026-12-27T13:00:00+01:00"), boom)
    assert d["pts"][-3:] == [195, 210, 212] and d["chg"] == 212 - 193
    d = _gauge(station(50, t="2026-12-27T18:00:00+01:00"), curve(8, 15, end=18 * 60))     # long gap: fetch again
    assert len(d["pts"]) == 8


def test_gauge_rejects_bad_answers():
    for bad in ({}, [], {"timeseries": []}, station(value=None)):
        with pytest.raises(ValueError):
            gauge.parse(bad)


def test_gauge_settings_and_search(demo, monkeypatch):
    ck = session_cookie()
    good = {"name": "Dresden", "uuid": "70272185-B2B3-4178-96b8-43bea330dcae"}
    st, _, body = request("POST", "/api/app", ck, {"gauge": good})
    assert st == 200 and json.loads(body)["gauge"]["uuid"] == good["uuid"].lower()
    for bad in ("x", {"uuid": "../x", "name": "a"}, {"uuid": good["uuid"], "name": ""}, {"uuid": "z" * 36, "name": "a"}):
        assert request("POST", "/api/app", ck, {"gauge": bad})[0] == 400, bad
    seen = []

    async def f(url, *a):
        seen.append(url)
        return [{"longname": "KÖLN", "uuid": "u1", "water": {"longname": "RHEIN"}}, {"uuid": "x"}]
    monkeypatch.setattr("httpc.get_json", f)
    r = json.loads(request("GET", "/api/online/gauge?q=k%C3%B6ln", ck)[2])
    assert r["results"] == [{"name": "KÖLN", "uuid": "u1", "area": "RHEIN"}] and seen[0].endswith("fuzzyId=k%C3%B6ln")
    assert "gauge" in json.loads(request("GET", "/api/online", ck)[2])
    assert request("POST", "/api/app", ck, {"gauge": {"uuid": ""}})[0] == 200 and gauge.view(app.CFG)["kind"] == "none"


@pytest.mark.parametrize("w,h", SIZES)
def test_gauge_tile(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "gauge", w, h)
    d = disp.Display()
    assert "Loading ..." in _draw(cfg, d, True)
    asyncio.run(gauge.fetch("u", pegel(station(state="high"), curve(96, 15))))
    t = _draw(cfg, d)
    assert "192 cm" in t and any(x.startswith("High water") for x in t) and _draw(cfg, d) == []
    asyncio.run(gauge.fetch("u", pegel(station(t="2026-12-27T06:00:00+01:00"), [])))              # the station has delivered nothing for hours
    assert any(x.startswith("Old data") for x in _draw(cfg, d))
    asyncio.run(gauge.fetch("u", pegel(station(unit="m+NN", value=12.345), [])))
    assert any("12.3" in x for x in _draw(cfg, d))
    cfg["app"]["gauge"] = {"name": "", "uuid": ""}
    assert any(x.startswith("No station") for x in _draw(cfg, d))


@pytest.mark.parametrize("w,h", SIZES)
def test_note_tile(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "note", w, h)
    d = disp.Display()
    assert any(x.startswith("No text") for x in _draw(cfg, d, True))
    _setup(cfg, "note", w, h, {"heading": "Müll", "text": "Gelbe Tonne\nam Montag"})
    t = _draw(cfg, d, True)
    assert "MUELL" in t and "Gelbe" in " ".join(t) and "Montag" in " ".join(t) and _draw(cfg, d) == []


def test_note_is_limited_and_kept(demo):
    ck = session_cookie()
    b = [{"name": "A", "tiles": [{"type": "note", "x": x, "y": y, "w": 1, "h": 1, "opt": {"heading": "h" * 100, "text": "Zeile\n" + "a" * 600}} for x in range(4) for y in range(3)]}] * 6
    st, _, body = request("POST", "/api/app", ck, {"boards": b})
    o = json.loads(body)["boards"][0]["tiles"][0]["opt"]
    assert st == 200 and len(o["text"]) == 500 and o["text"].startswith("Zeile\n") and len(o["heading"]) == 80
    ty = [k for k in json.loads(request("GET", "/api/app", ck)[2])["types"] if k["type"] == "note"][0]
    assert ty["long"] == {"text": 500}


@pytest.mark.parametrize("w,h", SIZES)
def test_quote_tile(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "quote", w, h)
    d = disp.Display()
    assert not app._server_shown("quote") and app._quote_shown(False)
    asyncio.run(quotes.fetch(ret([{"q": "Be  brave.", "a": "Someone"}])))
    t = _draw(cfg, d, True)
    assert "Be brave." in t and "- Someone" in t and _draw(cfg, d) == []
    _setup(cfg, "quote", w, h, {"own": True})
    assert app._server_shown("quote") and not app._quote_shown(False)
    _mirror("quote")
    assert "Der Weg" in " ".join(_draw(cfg, d, True))


def test_quote_errors():
    for bad in ([], {}, [{"q": "Too many requests. Obtain an auth key for unlimited access.", "a": "zenquotes.io"}], [{"q": ""}]):
        with pytest.raises(ValueError):
            quotes.parse(bad)


@pytest.mark.parametrize("w,h", SIZES)
def test_defcon_tile(demo, monkeypatch, w, h):
    cfg, _ = demo
    _setup(cfg, "defcon", w, h)
    d = disp.Display()
    _mirror("defcon")
    t = _draw(cfg, d, True)
    assert "DEFCON" in t and "1.8" in t and "Europa" in t and "leer" not in t and _draw(cfg, d) == []
    monkeypatch.setattr(ntp_clock, "unix_time", lambda: NOW + 20 * 86400)                       # source has not been updated for weeks
    assert any("25.12." in x for x in _draw(cfg, d))
    _setup(cfg, "defcon", w, h)
    hs.FEEDS["defcon"]._reset(None)
    _mirror("defcon", {"ok": False, "msg": "Keine Quelladresse konfiguriert."})
    assert "No answer" in " ".join(_draw(cfg, d, True))


@pytest.mark.parametrize("w,h", SIZES)
def test_ews_tile(demo, monkeypatch, w, h):
    cfg, _ = demo
    _setup(cfg, "ews", w, h)
    d = disp.Display()
    _mirror("ews")
    t = _draw(cfg, d, True)
    assert "Normal" in t and any("461" in x for x in t) and "Level 1" in t and _draw(cfg, d) == []
    monkeypatch.setattr(ntp_clock, "unix_time", lambda: NOW + 7 * 3600)
    assert any(x.startswith("Old data") for x in _draw(cfg, d))


@pytest.mark.parametrize("kind", ["note", "gauge", "quote", "defcon", "ews"])
@pytest.mark.parametrize("w,h", SIZES)
def test_drawing_stays_inside(demo, monkeypatch, kind, w, h):
    cfg, _ = demo
    opt = {"note": {"heading": "Ueberschrift " * 6, "text": "Ein langer Text mit Donaudampfschifffahrtsgesellschaftskapitaen " * 7 + "\n\nEnde"}, "quote": {"own": True}}.get(kind)
    for err in (False, True):
        _setup(cfg, kind, w, h, opt)
        for f in list(hs.FEEDS.values()) + [gauge.FEED]:
            f._reset(None)
        if err:
            asyncio.run(gauge.fetch("u", ret(ValueError("sehr lange Meldung " * 10))))
        else:
            asyncio.run(gauge.fetch("u", pegel(station(value=12345, state="high"), curve(96, 15, rise=-90))))
        for s in ("quote", "defcon", "ews"):
            _mirror(s, ValueError("sehr lange Meldung " * 10) if err else None)
        bx, by, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
        bad = []

        def rect(what, x, y, ww, hh):
            if ww < 0 or hh < 0 or x < bx or y < by or x + ww > bx + bw or y + hh > by + bh:
                bad.append((what, x, y, ww, hh))
        d = disp.Display()
        d.raise_errors = True
        lh = {"small": 27, "medium": 44, "large": 52, None: 27}
        with monkeypatch.context() as m:
            clear, text, line = d.clear_rect, d.text, d.line
            m.setattr(d, "clear_rect", lambda x, y, ww, hh, c=disp.BLACK: (rect("c", x, y, ww, hh), clear(x, y, ww, hh, c)))
            m.setattr(d, "line", lambda x, y, x1, y1, *a: (rect("l", min(x, x1), min(y, y1), abs(x - x1), abs(y - y1)), line(x, y, x1, y1, *a)))
            m.setattr(d, "text", lambda s, x, y, *a, **k: (rect(s, x, y, d.text_width(s, k.get("size")), lh[k.get("size")]), text(s, x, y, *a, **k)))
            for _ in tiles.TYPES[kind]["draw"](d, (bx, by, bw, bh), app.BOARDS[0]["tiles"][0]["opt"], cfg, {}):
                pass
        assert not bad, err
