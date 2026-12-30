"""Room sensor (source, API, tile) and home AI tile: all states, only changes are redrawn, nothing is invented."""
import asyncio
import json

import pytest

import M5
import ai_widget
import app
import display as disp
import hal
import screens
import sensor
import tiles
from conftest import session_cookie
from helpers import request

RAW = {"device_name": "Büro", "bme680": {"ok": True, "temperature": 21.44, "humidity": 45.4, "pressure": 1013.2, "gas": 90000},
       "iaq": {"ok": True, "score": 82.3, "confidence": 100.0, "mode": "fixed"}}


@pytest.fixture(autouse=True)
def _fresh():
    def reset():
        for s in sensor.STATES:
            s.update(host="", ok=None, data=None, error="", mono=None, path=None)
        ai_widget.STATE.update(url="", ok=None, data=None, error="", mono=None)
    reset()
    yield
    reset()


def _fetch(raw, host="192.0.2.30"):
    async def f(url, *a):
        assert url == "http://" + host + "/api/status"
        if isinstance(raw, Exception):
            raise raw
        return raw
    asyncio.run(sensor.fetch(host, f))


def _board(cfg, kind, w, h):
    cfg["app"]["boards"] = [{"name": "A", "tiles": [{"type": kind, "x": 0, "y": 0, "w": w, "h": h}]}]
    app.apply_config(cfg)


def _draw(cfg, full=True, d=None):
    d = d or disp.Display()
    d.raise_errors = True
    M5.Lcd.texts = []
    screens.draw_screen(d, "board1", cfg, full)
    return list(M5.Lcd.texts)


def test_normalize_host():
    n = sensor.normalize_host
    assert n(" http://192.168.1.20/api/status ") == "192.168.1.20" and n("bme:8080") == "bme:8080" and n(None) == ""
    for bad in ("https://x", "a b", "x:", "x:abc", "x:70000", "http://", ":80"):
        with pytest.raises(ValueError):
            n(bad)


def test_parse():
    d = sensor.parse(RAW)
    assert (d["t"], d["h"], d["iaq"], d["conf"], d["name"]) == (21.44, 45.4, 82.3, 100.0, "Buero")
    # sensor failed: the station keeps sending the old values -> do not take them
    d = sensor.parse(dict(RAW, bme680=dict(RAW["bme680"], ok=False, msg="no answer")))
    assert d["t"] is None and d["iaq"] is None and d["msg"] == "no answer"
    d = sensor.parse({"bme680": {"ok": True, "temperature": float("nan"), "humidity": "45", "pressure": True}})
    assert d["t"] is None and d["h"] is None and d["p"] is None
    for bad in ([], {}, {"bme680": 1}):
        with pytest.raises(ValueError):
            sensor.parse(bad)


def test_states_over_time(demo, monkeypatch):
    cfg, _ = demo
    now = [1000]
    monkeypatch.setattr(hal, "ticks_ms", lambda: now[0])
    monkeypatch.setattr(hal, "ticks_diff", lambda a, b: a - b)
    assert sensor.view(cfg)["kind"] == "nohost" and app.state()[1] in ("Ready", "Time not set")
    cfg["app"]["sensor"]["host"] = "192.0.2.30"
    assert sensor.view(cfg)["kind"] == "wait"
    _fetch(RAW)
    assert sensor.view(cfg)["kind"] == "ok"
    now[0] += 120000
    _fetch(OSError(110))
    v = sensor.view(cfg)
    assert v["kind"] == "stale" and v["data"]["t"] == 21.44 and v["age_s"] == 120 and "timeout" in v["error"]
    now[0] += sensor.HOLD_S * 1000
    _fetch(OSError(110))
    assert sensor.view(cfg)["kind"] == "error" and sensor.view(cfg)["data"] is None
    cfg["app"]["sensor"]["host"] = "192.0.2.31"                     # another station: never show the old values
    assert sensor.view(cfg)["kind"] == "wait"


def test_sensor_api(demo):
    cfg, saved = demo
    ck = session_cookie()
    before = json.dumps(app.BOARDS)
    st, _, body = request("POST", "/api/app", ck, {"sensor": {"host": "http://192.0.2.30/", "name": " Küche "}})
    assert st == 200 and json.loads(body)["sensor"] == {"host": "192.0.2.30", "name": "Küche"} and saved
    assert json.dumps(app.BOARDS) == before
    _fetch(RAW)
    d = json.loads(request("GET", "/api/sensor", ck)[2])["stations"][0]
    assert d["kind"] == "ok" and d["calibrated"] is True and d["rating"] == "Excellent"
    _fetch(dict(RAW, iaq=dict(RAW["iaq"], confidence=12.0)))
    d = json.loads(request("GET", "/api/sensor", ck)[2])["stations"][0]
    assert d["calibrated"] is False and d["rating"] is None            # still learning: no rating
    assert request("POST", "/api/app", ck, {"sensor": {"host": "https://x"}})[0] == 400
    assert request("GET", "/api/sensor", secure=True)[0] == 401
    assert cfg["app"]["sensor"]["host"] == "192.0.2.30"


SIZES = [(1, 1), (2, 1), (1, 2), (2, 2), (4, 3)]


@pytest.mark.parametrize("w,h", SIZES)
def test_sensor_tile(demo, w, h):
    cfg, _ = demo
    _board(cfg, "sensor", w, h)
    assert any("No address" in t for t in _draw(cfg))
    cfg["app"]["sensor"]["host"] = "192.0.2.30"
    _fetch(RAW)
    d = disp.Display()
    tx = _draw(cfg, d=d)
    assert "BUERO" in tx and "Air: Excellent" in tx and any(t.startswith("21.4") for t in tx)
    assert _draw(cfg, False, d) == []
    _fetch(dict(RAW, bme680=dict(RAW["bme680"], temperature=21.61)))
    tx = _draw(cfg, False, d)
    assert [t for t in tx if t != "C"] == [t for t in tx if t.startswith("21.6")] and tx
    _fetch(OSError(110))
    assert any("No answer (1 min)" == t for t in _draw(cfg, False, d))
    _fetch(dict(RAW, bme680={"ok": False, "msg": "x"}))
    tx = _draw(cfg, False, d)
    assert any(t.startswith("--") for t in tx) and "Sensor: x" in tx


@pytest.mark.parametrize("w,h", SIZES)
def test_ai_tile(demo, w, h):
    cfg, _ = demo
    _board(cfg, "ai", w, h)
    assert "KI-STATUS" in _draw(cfg)
    cfg["ai"]["url"] = "192.0.2.10:5036"
    u = ai_widget.url(cfg)
    d = disp.Display()
    ai_widget.STATE.update(url=u, ok=True, mono=hal.ticks_ms(), error="", data=ai_widget.parse(
        {"level": 2, "headline": "Fenster offen", "summary": "Lange Erklaerung " * 60, "summary_source": "ki", "data_age_s": 5}))
    tx = _draw(cfg, d=d)
    assert "Warnung" in tx and any("Fenster" in t for t in tx) and any(t.startswith("KI | ") for t in tx)
    assert _draw(cfg, False, d) == []
    ai_widget.STATE.update(ok=False, data=None, error="timed out")
    tx = _draw(cfg, False, d)
    assert "Warnung" not in tx and any("nicht erreichbar" in t or "KI-Quelle" in t for t in tx)


def test_ai_is_polled_only_when_needed(demo):
    cfg, _ = demo
    cfg["widgets"]["clock"]["ai"] = False
    _board(cfg, "clock", 1, 1)
    assert not ai_widget.wanted(cfg)
    _board(cfg, "ai", 1, 1)
    assert ai_widget.wanted(cfg)


@pytest.mark.parametrize("kind", sorted(tiles.TYPES))
@pytest.mark.parametrize("w,h", SIZES + [(3, 1), (1, 3)])
def test_tiles_stay_inside(demo, monkeypatch, kind, w, h):
    """No tile draws beyond its edge (text and clearing)."""
    cfg, _ = demo
    _board(cfg, kind, w, h)
    cfg["app"]["sensor"]["host"] = "192.0.2.30"
    _fetch(RAW)
    d = disp.Display()
    bx, by, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
    bad = []

    def chk(x, y, ww, hh):
        if ww < 0 or hh < 0 or x < bx or y < by or x + ww > bx + bw or y + hh > by + bh:
            bad.append((x, y, ww, hh))
    clear, text = d.clear_rect, d.text
    monkeypatch.setattr(d, "clear_rect", lambda x, y, ww, hh, c=disp.BLACK: (c == tiles.gfx.CARD and chk(x, y, ww, hh), clear(x, y, ww, hh, c)))
    monkeypatch.setattr(d, "text", lambda s, x, y, *a, **k: (chk(x, y, 1, tiles._LINE.get(k.get("size"), 24)), text(s, x, y, *a, **k)))
    _draw(cfg, d=d)
    assert not bad


MONITOR = {"schema": "core2-sensorhub.data/1", "device": "Room Monitor",
           "sensors": [{"slot": 1, "name": "Room", "ok": True, "temp_c": 22.62, "humidity": 48.6, "pressure_hpa": 997.7, "iaq_score": 84.8, "iaq_confidence": 100.0},
                       {"slot": 2, "name": "Outdoor", "ok": True, "temp_c": 3.0}],
           "noise": {"ok": True, "db": 36.2}, "motion": {"vibration": {"rms_mg": 9.66}}, "camera": {"enabled": True, "ok": True, "motion": False},
           "alarms": {"level": 0, "noise": {"level": 0}, "vibration": {"level": 0}, "shock": {"active": False}}}


def test_parse_monitor():
    d = sensor.parse(MONITOR)
    assert (d["t"], d["h"], d["p"], d["iaq"], d["db"], d["vib"], d["motion"], d["alarm"]) == (22.62, 48.6, 997.7, 84.8, 36.2, 9.66, False, "")
    d = sensor.parse(dict(MONITOR, alarms={"noise": {"level": 1}, "vibration": {"level": 2}}, camera={"enabled": False, "motion": None}, noise=None))
    assert (d["level"], d["alarm"], d["motion"], d["db"]) == (2, "Vibration: alarm", None, None)
    assert sensor.parse(dict(MONITOR, alarms={"shock": {"active": True}}))["alarm"] == "Shock"
    bad = dict(MONITOR, sensors=[dict(MONITOR["sensors"][0], ok=False, msg="gone")])
    assert sensor.parse(bad)["t"] is None and sensor.parse(bad)["msg"] == "gone" and sensor.parse(bad)["db"] == 36.2
    for x in ({"sensors": []}, {"sensors": [{"slot": 2}]}):
        with pytest.raises(ValueError):
            sensor.parse(x)


def test_kind_is_recognised(demo):
    """The monitor wants a login on /api/status: the other address is found and remembered, station 1 is not touched"""
    cfg, _ = demo
    cfg["app"]["sensor2"]["host"] = "192.0.2.31"
    asked = []

    async def get(url, *a):
        asked.append(url[17:])
        if url.endswith("/api/status"):
            raise sensor.httpc.HTTPError("HTTP 401")
        return MONITOR
    for _ in range(2):
        asyncio.run(sensor.fetch("192.0.2.31", get, 1))
    assert asked == ["/api/status", "/api/data", "/api/data"]
    assert sensor.view(cfg, 1)["data"]["db"] == 36.2 and sensor.view(cfg)["kind"] == "nohost"

    async def none(url, *a):
        raise sensor.httpc.HTTPError("HTTP 404 " + url[-5:])
    asyncio.run(sensor.fetch("192.0.2.31", none, 1))
    assert sensor.view(cfg, 1)["kind"] == "stale" and app.state()[0] == "warn"


@pytest.mark.parametrize("w,h", SIZES)
def test_monitor_tile(demo, w, h):
    cfg, _ = demo
    cfg["app"]["sensor2"]["host"] = "192.0.2.31"
    cfg["app"]["boards"] = [{"name": "A", "tiles": [{"type": "sensor", "x": 0, "y": 0, "w": w, "h": h, "opt": {"station": 2}}]}]
    app.apply_config(cfg)

    async def get(url, *a):
        return dict(MONITOR, noise={"ok": True, "db": db})
    db = 36.2
    d = disp.Display()
    _draw(cfg, d=d)
    asyncio.run(sensor.fetch("192.0.2.31", get, 1))
    tx = " ".join(_draw(cfg, False, d))
    assert "22.6" in tx and ("36" in tx) == ((w, h) != (1, 1)) and _draw(cfg, False, d) == []
    db = 71
    asyncio.run(sensor.fetch("192.0.2.31", get, 1))
    tx = _draw(cfg, False, d)
    assert len(tx) == (0 if (w, h) == (1, 1) else 1), tx


def test_station_choice(demo):
    t = {"type": "sensor", "x": 0, "y": 0, "w": 1, "h": 1}
    assert tiles.check_boards([{"tiles": [t]}])[0]["tiles"][0]["opt"] == {"station": 1}
    with pytest.raises(ValueError):
        tiles.check_boards([{"tiles": [dict(t, opt={"station": 3})]}])
