"""Touch: tick off lists (against a copy of the Magic Mirror over real HTTP), switch lights; tile air quality."""
import asyncio
import http.server
import json
import threading

import pytest

import M5
import air
import app
import atom_switch
import display as disp
import hal
import homeserver as hs
import screens
import tiles
import weather
import wled
from conftest import session_cookie
from helpers import request
from test_online import SIZES, ret

ITEMS = [{"done": False, "text": "Butter"}, {"done": False, "text": "Pizza 🍕 [x], \"a\\b\" }"}, {"done": True, "text": "Müsli"}, {"done": False, "text": "Butter"}]


@pytest.fixture
def server():
    """Magic Mirror (lists like Flask: ASCII escapes) and light in one"""
    class S:
        items = [dict(e) for e in ITEMS]
        lamp = {"on": False, "bri": 128, "seg": [{"col": [[255, 160, 0]]}]}
        posts = []
        fail = False
    S.posts = []

    class H(http.server.BaseHTTPRequestHandler):
        def _send(self, o, code=200):
            b = json.dumps(o).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            self._send(S.lamp if "json" in self.path else {"items": S.items, "ok": True})

        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            S.posts.append((self.path, d))
            if S.fail:
                return self._send({"ok": False, "msg": "voll"}, 400)
            if "json" in self.path:
                S.lamp.update(d)
                return self._send({"success": True})
            S.items = d["items"]
            self._send({"ok": True, "items": S.items})

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
    S.host = "127.0.0.1:%d" % srv.server_port
    yield S
    srv.shutdown()


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    def reset():
        for f in hs.FEEDS.values():
            f._reset(None)
        for d in (hs.PENDING, hs.FAILED, wled.FEEDS, wled.COMMANDS, wled.FAILED, atom_switch.FEEDS, atom_switch.COMMANDS, atom_switch.FAILED):
            d.clear()
        air.FEED._reset(None)
    reset()
    monkeypatch.setattr("tiles_home._turn", lambda n: 0)
    yield
    reset()


def _setup(cfg, kind, w, h, **a):
    cfg["app"].update(boards=[{"name": "A", "tiles": [{"type": kind, "x": 0, "y": 0, "w": w, "h": h, "opt": {}}]}], **a)
    app.apply_config(cfg)


def _draw(cfg, d, full=False):
    d.raise_errors = True
    M5.Lcd.texts = []
    screens.draw_screen(d, "board1", cfg, full)
    return list(M5.Lcd.texts)


def _row(cfg, i):
    """Middle of the i-th drawn row"""
    x, y, w, h, e = tiles._ST["tiles"][0]["hits"][i]
    return x + w // 2, y + h // 2


@pytest.mark.parametrize("w,h", SIZES)
def test_tick_off(demo, server, w, h):
    cfg, _ = demo
    _setup(cfg, "shopping", w, h, server={"host": server.host, "pc": ""})
    d = disp.Display()
    _draw(cfg, d, True)
    assert not screens.touch("board1", 100, screens.TOP + 100, cfg)              # nothing there yet
    asyncio.run(hs.fetch(server.host, "shopping"))
    assert "SHOPPING 3" in _draw(cfg, d)
    x, y = _row(cfg, 1)
    assert screens.touch("board1", x, y, cfg) is True and not server.posts       # only queued
    assert "SHOPPING 2" in _draw(cfg, d)
    assert not screens.touch("board1", x, y, cfg)                                # still running: no duplicate
    screens.REFRESH_AT[0] = None
    asyncio.run(hs.write(*hs.PENDING.pop(0)))
    want = [dict(e) for e in ITEMS]
    want[1]["done"] = True
    assert server.items == want and screens.REFRESH_AT[0] is not None
    _draw(cfg, d)
    e = hs.view(cfg, "shopping")["data"][1]
    assert e[1] and not e[5] and _row(cfg, 1) == (x, y)                          # stays in its place
    assert hal.ticks_diff(hs.FEEDS["shopping"].next, hal.ticks_ms()) <= 5000
    assert screens.touch("board1", x, y, cfg) is True                            # undone
    asyncio.run(hs.write(*hs.PENDING.pop(0)))
    assert server.items == ITEMS
    assert not screens.touch("board1", x, screens.TOP + 20, cfg) and not screens.touch("clock", x, y, cfg)


def _toggle(cfg, i):
    assert hs.toggle(cfg, "todo", hs.view(cfg, "todo")["data"][i])
    asyncio.run(hs.write(*hs.PENDING.pop(0)))


def test_list_changed_meanwhile(demo, server):
    cfg, _ = demo
    _setup(cfg, "todo", 2, 2, server={"host": server.host, "pc": ""})
    asyncio.run(hs.fetch(server.host, "todo"))
    server.items.insert(0, {"done": False, "text": "neu vom Handy"})
    _toggle(cfg, 1)
    assert [e["done"] for e in server.items] == [False, False, True, True, False] and server.items[0]["text"] == "neu vom Handy"
    n = len(server.posts)
    server.items[1]["done"] = True                          # butter was ticked off on the phone; the second butter stays open
    asyncio.run(hs.fetch(server.host, "todo"))
    e = [x for x in hs.view(cfg, "todo")["data"] if not x[1]][0]
    server.items = [x for x in server.items if x["text"] != e[4]]                # item deleted in the meantime
    before = list(server.items)
    assert hs.toggle(cfg, "todo", e)
    asyncio.run(hs.write(*hs.PENDING.pop(0)))
    assert server.items == before and len(server.posts) == n and hs.failed("todo")


def test_not_saved(demo, server):
    cfg, _ = demo
    _setup(cfg, "todo", 2, 2, server={"host": server.host, "pc": ""})
    d = disp.Display()
    asyncio.run(hs.fetch(server.host, "todo"))
    _draw(cfg, d, True)
    server.fail = True
    _toggle(cfg, 0)
    assert server.items == ITEMS and "NOT SAVED" in _draw(cfg, d) and not hs.view(cfg, "todo")["data"][0][1]
    assert hs.FEEDS["todo"].due(server.host)


def test_poll_during_tap_keeps_the_mark(demo, server):
    cfg, _ = demo
    _setup(cfg, "todo", 2, 2, server={"host": server.host, "pc": ""})
    asyncio.run(hs.fetch(server.host, "todo"))
    hs.toggle(cfg, "todo", hs.view(cfg, "todo")["data"][0])
    asyncio.run(hs.fetch(server.host, "todo"))
    e = hs.view(cfg, "todo")["data"][0]
    assert e[1] and e[5]


def test_split_items():
    def f(b):
        return asyncio.run(hs.split_items(b))
    assert f(b'{"items": [ {"a":[1,{"b":"]}"}]} , {"t":"x\\\\"},{"t":"\\""} ],"ok":true}') == [b'{"a":[1,{"b":"]}"}]}', b'{"t":"x\\\\"}', b'{"t":"\\""}']
    assert f(b'{"items":[]}') == []
    for bad in (b"{}", b'{"items":[{"a":1}', b'{"items":[{"a":"]}'):
        with pytest.raises(ValueError):
            f(bad)


def test_run_writes_quickly(demo, server):
    cfg, _ = demo
    _setup(cfg, "todo", 2, 2, server={"host": server.host, "pc": ""})

    async def go():
        t = asyncio.create_task(hs.run(lambda: cfg, app._server_shown))
        await asyncio.sleep(0.4)
        data = hs.view(cfg, "todo")["data"]
        assert hs.toggle(cfg, "todo", data[0]) and hs.toggle(cfg, "todo", data[1])
        await asyncio.sleep(0.6)
        t.cancel()
    asyncio.run(go())
    assert [e["done"] for e in server.items] == [True, True, True, False] and not hs.PENDING


# ---- lights ----
def test_wled_settings(demo):
    ck = session_cookie()
    st, _, body = request("POST", "/api/app", ck, {"wled": [{"name": " Regal ", "host": "http://192.168.1.21/"}, {"name": "", "host": "lampe:81"}]})
    assert st == 200 and json.loads(body)["wled"] == [{"name": "Regal", "host": "192.168.1.21:80"}, {"name": "lampe", "host": "lampe:81"}]
    assert len(json.loads(request("GET", "/api/server", ck)[2])["lights"]) == 2
    for bad in ("x", ["x"], [{"name": "a"}], [{"host": "a"}, {"host": "a:80"}], [{"host": "a%d" % i} for i in range(5)], [{"host": "https://a"}]):
        assert request("POST", "/api/app", ck, {"wled": bad})[0] == 400, bad


def test_wled_parse():
    assert wled.parse({"on": True, "bri": 255, "seg": [{"col": [[1, 2, 3, 0]]}]}) == {"on": True, "bri": 100, "rgb": 0x010203}
    assert wled.parse({"on": False, "bri": 1, "seg": [{"col": ["FF0000"]}]}) == {"on": False, "bri": 1, "rgb": None}
    for bad in ([], {}, {"on": 1, "bri": 3}, {"on": True, "bri": "x"}):
        with pytest.raises(ValueError):
            wled.parse(bad)


@pytest.mark.parametrize("w,h", SIZES)
def test_switch_lamp(demo, server, w, h):
    cfg, _ = demo
    _setup(cfg, "lights", w, h, wled=[])
    d = disp.Display()
    assert "No lamp set" in " ".join(_draw(cfg, d, True))
    _setup(cfg, "lights", w, h, wled=[{"name": "Regal", "host": server.host}, {"name": "Aus", "host": "127.0.0.1:1"}])
    t = _draw(cfg, d, True)
    assert "--" in t and not screens.touch("board1", w * 303 - 60, screens.TOP + 100, cfg)
    asyncio.run(wled.fetch(server.host))
    asyncio.run(wled.fetch("127.0.0.1:1"))
    assert "OFF" in _draw(cfg, d) and _draw(cfg, d) == []
    cy, rh, host, zones = tiles._ST["tiles"][0]["hits"][0]

    def tap(what):
        z = [z for z in zones if z[2] == what][0]
        return screens.touch("board1", z[0] + 30, cy + rh // 2, cfg)
    assert not screens.touch("board1", 60, cy + rh // 2, cfg)                    # on the name: nothing
    assert tap("toggle") and not server.posts and "ON" in _draw(cfg, d)
    asyncio.run(wled.send(host))
    assert server.posts == [("/json/state", {"on": True})] and not wled.COMMANDS
    _draw(cfg, d)
    if w > 1:
        assert tap("up") and tap("up") and "100 %" in _draw(cfg, d) and not tap("up")
        asyncio.run(wled.send(host))
        assert server.posts[-1][1] == {"on": True, "bri": 255}
        assert tap("down")
        asyncio.run(wled.send(host))
        assert "75 %" in " ".join(_draw(cfg, d)) and server.lamp["bri"] == 191
        assert tap("toggle")
        asyncio.run(wled.send(host))
        assert _draw(cfg, d) and not server.lamp["on"] and not tap("up")
    server.fail = True
    n = server.lamp["on"]
    assert tap("toggle")
    asyncio.run(wled.send(host))
    assert wled.view(host)["failed"] and wled.view(host)["data"]["on"] == n


def test_tap_while_sending(demo, server):
    cfg, _ = demo
    _setup(cfg, "lights", 2, 1, wled=[{"name": "A", "host": server.host}])
    asyncio.run(wled.fetch(server.host))
    wled.command(cfg, server.host, "toggle")

    async def post(h, path, body, *a):
        wled.command(cfg, h, "toggle")                       # switched off again in the meantime
        return await hs.post_bytes(h, path, body)
    asyncio.run(wled.send(server.host, post))
    assert wled.COMMANDS == {server.host: {"on": False}}
    asyncio.run(wled.send(server.host))
    assert not server.lamp["on"] and not wled.COMMANDS


# ---- air ----
AQ = {"current": {"european_aqi": 38, "pm2_5": 9.1, "pm10": 15.4, "nitrogen_dioxide": 22, "ozone": 41, "uv_index": 0.3, "birch_pollen": 12.0,
                  "alder_pollen": 0.0, "grass_pollen": None}}


@pytest.mark.parametrize("w,h", SIZES)
def test_air_tile(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "air", w, h, weather={"place": "", "lat": None, "lon": None})
    d = disp.Display()
    assert "No place set" in " ".join(_draw(cfg, d, True))
    cfg["app"]["weather"] = {"place": "Köln", "lat": 50.94, "lon": 6.96}
    k = weather.key(cfg)
    asyncio.run(air.fetch(k, ret(AQ)))
    t = _draw(cfg, d)
    assert "AIR KOELN" in t and "38" in t and any(x.startswith("Fair") for x in t) and _draw(cfg, d) == []
    assert (w, h) == (1, 1) or any("Birch" in x for x in t)
    asyncio.run(air.fetch(k, ret(OSError(110))))
    assert any("Old data" in x for x in _draw(cfg, d))
    air.FEED._reset(None)
    asyncio.run(air.fetch(k, ret({"current": {"european_aqi": None}})))
    assert any(x.startswith("No values") for x in _draw(cfg, d))


def test_air_rating():
    assert [air.rating(q) for q in (0, 20, 21, 60, 61, 100, 101)] == ["Good", "Good", "Fair", "Moderate", "Poor", "Very poor", "Extremely poor"]


@pytest.mark.parametrize("kind", ["shopping", "lights", "switches", "air"])
@pytest.mark.parametrize("w,h", SIZES)
def test_drawing_stays_inside(demo, monkeypatch, kind, w, h):
    cfg, _ = demo
    _setup(cfg, kind, w, h, server={"host": "s:1", "pc": ""}, wled=[{"name": "Lampe im Zimmer", "host": "l%d:80" % i} for i in range(4)],
           atom=[{"host": "a%d:80" % i, "names": ["Schalter im Flur", "Mitternachtslamp"]} for i in range(2)],
           weather={"place": "Neustadt an der Weinstrasse und mehr", "lat": 50, "lon": 7})
    raw = json.dumps({"ok": True, "items": [{"text": "Langer Eintrag " * 6, "done": i > 25} for i in range(40)]}).encode()
    asyncio.run(hs.fetch("s:1", "shopping", ret(raw)))
    for i in range(3):
        asyncio.run(wled.fetch("l%d:80" % i, ret({"on": i < 2, "bri": 255}) if i else ret(OSError(110))))
    asyncio.run(atom_switch.fetch("a0:80", ret({"relay1_state": True, "relay2_state": False})))
    asyncio.run(atom_switch.fetch("a1:80", ret(OSError(110))))
    asyncio.run(air.fetch(weather.key(cfg), ret({"current": dict(AQ["current"], european_aqi=1234, pm2_5=1234, pm10=1234, ozone=1234)})))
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
    for _ in tiles.TYPES[kind]["draw"](d, (bx, by, bw, bh), {}, cfg, {}):
        pass
    assert not bad
