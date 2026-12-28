"""Home server: lists, containers, PC values (also the LF answer of the AIDA service) and their tiles."""
import asyncio
import json
import socket
import threading

import pytest

import M5
import app
import display as disp
import hal
import homeserver as hs
import httpc
import screens
import tiles
import tiles_home
from conftest import session_cookie
from helpers import request
from test_online import SIZES, ret

SSE = (b"HTTP/1.1 200 OK\nContent-Type: text/event-stream\n\ndata: Page0|{|}Simple1|CPU usage 8^{|}Simple2|CPU freq 971^{|}Simple3|CPU temp 37^{|}"
       b"Simple4|CPU fan 0^{|}Simple5|GPU usage 100^{|}Simple6|^{|}Simple7|GPU temp TRIAL^{|}Simple8|GPU fan 0^{|}\n\n")


def lst(*items):
    return json.dumps({"ok": True, "items": [{"text": t, "done": d} for t, d in items]}).encode()


def docker(**c):
    return json.dumps({"ok": True, "containers": [{"name": k, "status": v} for k, v in c.items()]}).encode()


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    def reset():
        for f in hs.FEEDS.values():
            f._reset(None)
        hs.PENDING.clear()
        hs.FAILED.clear()
    reset()
    monkeypatch.setattr("tiles_home._turn", lambda n: 0)
    yield
    reset()


def test_parsers():
    assert [e[:2] for e in hs.parse_list(lst(("Süß", True), ("Butter", False), (" ", False), ("Brot", True)))] == [("Butter", False), ("Suess", True), ("Brot", True)]
    assert hs.parse_pc(SSE) == {"cpu": 8.0, "cpu_t": 37.0, "gpu": 100.0, "gpu_t": None}
    for f, bad in ((hs.parse_list, b"<html>"), (hs.parse_list, b"[]"), (hs.parse_list, b'{"ok":true}'), (hs.parse_docker, b'{"ok":false,"msg":"Docker aus"}'),
                   (hs.parse_pc, b"data: nichts")):
        with pytest.raises(ValueError):
            f(bad)


def test_answer_with_bare_linefeeds():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)

    def serve():
        c, _ = s.accept()
        c.recv(1000)
        c.sendall(SSE)
        c.close()
    threading.Thread(target=serve, daemon=True).start()
    h = "127.0.0.1:%d" % s.getsockname()[1]
    asyncio.run(hs.fetch(h, "pc"))
    assert hs.FEEDS["pc"].view(h)["data"]["cpu"] == 8.0
    s.close()


def test_settings(demo):
    ck = session_cookie()
    st, _, body = request("POST", "/api/app", ck, {"server": {"host": "http://192.168.1.10/x", "pc": "pc:8181"}})
    assert st == 200 and json.loads(body)["server"] == {"host": "192.168.1.10:5031", "pc": "pc:8181"}
    for bad in ("x", {"host": "https://a"}, {"host": "a b"}, {"pc": "a:99999"}, {"host": "a?b"}):
        assert request("POST", "/api/app", ck, {"server": bad})[0] == 400, bad
    asyncio.run(hs.fetch("192.168.1.10:5031", "shopping", ret(lst(("a", False), ("b", True)))))
    d = json.loads(request("GET", "/api/server", ck)[2])
    assert d["shopping"]["n"] == {"n": 1, "m": 1} and d["todo"]["kind"] == "wait" and request("GET", "/api/server")[0] == 401


def test_retry_within_a_minute():
    for _ in range(6):
        asyncio.run(hs.fetch("h:1", "todo", ret(OSError(111))))
    assert hal.ticks_diff(hs.FEEDS["todo"].next, hal.ticks_ms()) <= 60000


def _setup(cfg, kind, w, h, opt=None):
    cfg["app"].update(boards=[{"name": "A", "tiles": [{"type": kind, "x": 0, "y": 0, "w": w, "h": h, "opt": opt or {}}]}], server={"host": "s:1", "pc": "s:2"})
    app.apply_config(cfg)


def _draw(cfg, d, full=True):
    d.raise_errors = True
    M5.Lcd.texts = []
    screens.draw_screen(d, "board1", cfg, full)
    return list(M5.Lcd.texts)


@pytest.mark.parametrize("w,h", SIZES)
def test_list_tile(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "shopping", w, h)
    d = disp.Display()
    assert "Loading ..." in _draw(cfg, d)
    asyncio.run(hs.fetch("s:1", "shopping", ret(lst(("Brot", True), ("Butter", False)))))
    t = _draw(cfg, d, False)
    assert "SHOPPING 1" in t and t.index("Butter") < t.index("Brot") and _draw(cfg, d, False) == []
    asyncio.run(hs.fetch("s:1", "shopping", ret(lst(("Brot", True), ("Butter", True)))))           # ticked off
    assert "SHOPPING" in _draw(cfg, d, False)
    many = [("Artikel %d" % i, i % 5 == 0) for i in range(60)]
    asyncio.run(hs.fetch("s:1", "shopping", ret(lst(*many))))
    t = _draw(cfg, d, False)
    assert "Artikel 1" in t and "SHOPPING 48" in t and ("Artikel 0" in t or any(x.startswith("1/") for x in t))
    asyncio.run(hs.fetch("s:1", "shopping", ret(OSError(111))))
    assert "Artikel 1" in _draw(cfg, d, False)
    asyncio.run(hs.fetch("s:1", "shopping", ret(lst())))
    assert "Nothing to buy" in _draw(cfg, d, False)
    cfg["app"]["server"] = {"host": "", "pc": ""}
    assert "No address set" in " ".join(_draw(cfg, d, False))


@pytest.mark.parametrize("w,h", SIZES)
def test_server_tile(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "server", w, h, {"ignore": "init, alt"})
    d = disp.Display()
    _draw(cfg, d)
    asyncio.run(hs.fetch("s:2", "pc", ret(SSE)))
    asyncio.run(hs.fetch("s:1", "docker", ret(docker(a="running", web="exited", init="exited"))))
    t = _draw(cfg, d, False)
    assert ("1 of 2 containers running" if w > 1 else "1/2 running") in t and "37.0" in t and "8" in t and ("web: exited" in t) == ("a" in t) == (h > 1)
    assert _draw(cfg, d, False) == []
    asyncio.run(hs.fetch("s:1", "docker", ret(docker(**{"c%d" % i: "exited" for i in range(30)}))))
    t = _draw(cfg, d, False)
    assert h == 1 or any(x.startswith("c") and x.endswith(": exited") for x in t)
    for s, k in (("s:2", "pc"), ("s:1", "docker")):
        hs.FEEDS[k]._reset(None)
        asyncio.run(hs.fetch(s, k, ret(OSError(111))))
    t = _draw(cfg, d, False)
    assert any("o answer" in x for x in t) and "37.0" not in t


def test_container_dots(demo, monkeypatch):
    cfg, _ = demo
    _setup(cfg, "server", 2, 3, {"ignore": ""})
    d, dots = disp.Display(), []
    circle = d.circle_fill
    monkeypatch.setattr(d, "circle_fill", lambda x, y, r, c: (dots.append(c), circle(x, y, r, c)))
    asyncio.run(hs.fetch("s:1", "docker", ret(docker(a="running", b="created", c="restarting"))))
    t = _draw(cfg, d)
    assert dots == [disp.AMBER, disp.ALERT_RED, disp.UP]
    assert t.index("b: created") < t.index("c: restarting") < t.index("a")
    dots.clear()
    asyncio.run(hs.fetch("s:1", "docker", ret(docker(a="running", b="running", c="restarting"))))
    t = _draw(cfg, d, False)
    assert dots == [disp.ALERT_RED, disp.UP] and "b" in t                    # only what changes
    dots.clear()
    asyncio.run(hs.fetch("s:1", "docker", ret(docker(a="running"))))         # what was removed disappears
    _draw(cfg, d, False)
    assert dots == [disp.UP] and _draw(cfg, d, False) == []


def test_long_names_keep_their_end():
    d = disp.Display()
    s = tiles_home._short(d, "pubweb-keycloak-sehr-lang-init", 200)
    assert s.startswith("pubweb") and s.endswith("...-init") and d.text_width(s, "small") <= 200
    assert tiles_home._short(d, "web", 200) == "web"


def test_container_pages(demo, monkeypatch):
    cfg, _ = demo
    _setup(cfg, "server", 2, 2, {"ignore": ""})
    asyncio.run(hs.fetch("s:1", "docker", ret(docker(**{"c%d" % i: "running" for i in range(40)}))))
    d, seen = disp.Display(), set()
    for k in range(5):
        monkeypatch.setattr("tiles_home._turn", lambda n: k % n)
        seen |= {x for x in _draw(cfg, d, k == 0) if x[:1] == "c"}
    assert len(seen) == 40


@pytest.mark.parametrize("kind", ["shopping", "todo", "server"])
@pytest.mark.parametrize("w,h", SIZES)
def test_drawing_stays_inside(demo, monkeypatch, kind, w, h):
    cfg, _ = demo
    _setup(cfg, kind, w, h)
    for k in ("shopping", "todo"):
        asyncio.run(hs.fetch("s:1", k, ret(lst(*[("Langer Eintrag " * 6, i > 25) for i in range(40)]))))
    asyncio.run(hs.fetch("s:2", "pc", ret(SSE.replace(b"usage 8^", b"usage 100^").replace(b"temp 37", b"temp 105.5"))))
    asyncio.run(hs.fetch("s:1", "docker", ret(docker(**{"container-mit-langem-namen-%d" % i: "restarting" for i in range(20)}))))
    bx, by, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
    bad = []

    def rect(x, y, ww, hh):
        if ww < 0 or hh < 0 or x < bx or y < by or x + ww > bx + bw or y + hh > by + bh:
            bad.append((x, y, ww, hh))
    d = disp.Display()
    clear, text, r = d.clear_rect, d.text, d.rect
    monkeypatch.setattr(d, "clear_rect", lambda x, y, ww, hh, c=disp.BLACK: (rect(x, y, ww, hh), clear(x, y, ww, hh, c)))
    monkeypatch.setattr(d, "rect", lambda x, y, ww, hh, *a, **k: (rect(x, y, ww, hh), r(x, y, ww, hh, *a, **k)))
    monkeypatch.setattr(d, "text", lambda s, x, y, *a, **k: (rect(x, y, d.text_width(s, k.get("size")), 27), text(s, x, y, *a, **k)))
    for _ in tiles.TYPES[kind]["draw"](d, (bx, by, bw, bh), {"ignore": ""}, cfg, {}):
        pass
    assert not bad


def test_only_read_when_shown(demo, monkeypatch):
    cfg, _ = demo
    urls = []

    async def f(url, *a):
        urls.append(url)
        return lst()
    monkeypatch.setattr(httpc, "get_bytes", f)

    async def go():
        t = asyncio.create_task(hs.run(lambda: cfg, app._server_shown))
        await asyncio.sleep(0.3)
        t.cancel()
    _setup(cfg, "clock", 1, 1)
    asyncio.run(go())
    assert not urls
    _setup(cfg, "todo", 1, 1)
    asyncio.run(go())
    assert urls == ["http://s:1/api/todo-list"]
