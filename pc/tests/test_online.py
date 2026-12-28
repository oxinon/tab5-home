"""Internet sources: HTTPS fetch against a real local TLS server, weather, markets, state (Feed), API, tiles."""
import asyncio
import http.server
import json
import ssl
import subprocess
import threading

import pytest

import M5
import app
import display as disp
import feed
import hal
import httpc
import markets
import screens
import tiles
import weather
from conftest import session_cookie
from helpers import request

WRAW = {"utc_offset_seconds": 3600, "current": {"temperature_2m": 6.7, "apparent_temperature": 2.7, "relative_humidity_2m": 73,
        "wind_speed_10m": 15.7, "weather_code": 61, "is_day": 1},
        "daily": {"time": [1798326000 + 86400 * i for i in range(5)], "weather_code": [61, 0, 71, 95, 45], "temperature_2m_max": [9.1, 8, 7, 6, 5],
                  "temperature_2m_min": [3.7, 3, -2.4, 1, 0], "precipitation_probability_max": [15, None, 52, 82, 81]}}


def yraw(price=189.72, **m):
    meta = dict({"currency": "EUR", "symbol": "SAP.DE", "instrumentType": "EQUITY", "regularMarketPrice": price, "previousClose": 187.48,
                 "regularMarketTime": 1798043729, "regularMarketChangePercent": 1.195}, **m)
    return {"chart": {"result": [{"meta": meta, "indicators": {"quote": [{"close": [187.0, None, 188.5, 189.72]}]}}]}}


@pytest.fixture(autouse=True)
def _fresh():
    def reset():
        weather.FEED._reset(None)
        markets.FEEDS.clear()
    reset()
    yield
    reset()


def ret(x):
    async def f(*a):
        if isinstance(x, Exception):
            raise x
        return x
    return f


# ---- HTTPS ----
@pytest.fixture(scope="module")
def tls_server(tmp_path_factory):
    d = tmp_path_factory.mktemp("tls")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "2",
                    "-subj", "/CN=localhost", "-keyout", str(d / "k.pem"), "-out", str(d / "c.pem")], check=True, capture_output=True)
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, dict(self.headers)))
            body = {"/ok": b'{"a": 1}', "/big": b'"' + b"x" * 60000 + b'"'}.get(self.path)
            if self.path == "/slow":
                threading.Event().wait(1.5)
                body = b"{}"
            self.send_response(200 if body else 404)
            self.end_headers()
            try:
                self.wfile.write(body or b"no")
            except OSError:
                pass

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(d / "c.pem"), str(d / "k.pem"))
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "https://127.0.0.1:{}".format(srv.server_port), seen
    srv.shutdown()


def test_https_get(tls_server):
    base, seen = tls_server
    assert asyncio.run(httpc.get_json(base + "/ok", headers={"User-Agent": "Mozilla/5.0"})) == {"a": 1}
    h = seen[-1][1]
    assert h["User-Agent"] == "Mozilla/5.0" and h["Accept"] == "application/json"
    with pytest.raises(httpc.HTTPError, match="HTTP 404"):
        asyncio.run(httpc.get_json(base + "/none"))
    with pytest.raises(ValueError, match="too large"):                  # never more than 32 KB over TLS
        asyncio.run(httpc.get_json(base + "/big", max_bytes=1 << 20))
    with pytest.raises(OSError) as e:
        asyncio.run(httpc.get_json(base + "/slow", timeout_ms=400))
    assert "timeout" in httpc.describe(e.value)


def test_https_does_not_block_the_loop(tls_server):
    """While waiting for a slow answer the loop goes on."""
    async def go():
        n = [0]

        async def tick():
            while True:
                n[0] += 1
                await asyncio.sleep(0.01)
        t = asyncio.create_task(tick())
        await httpc.get_json(tls_server[0] + "/slow", timeout_ms=4000)
        t.cancel()
        return n[0]
    assert asyncio.run(go()) > 60


def test_https_to_a_plain_server_fails_cleanly():
    srv = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with pytest.raises(OSError):
        asyncio.run(httpc.get_json("https://127.0.0.1:{}/".format(srv.server_port), timeout_ms=1500))
    srv.shutdown()


# ---- Feed ----
def test_feed_backoff_and_hold(monkeypatch):
    now = [0]
    monkeypatch.setattr(hal, "ticks_ms", lambda: now[0])
    monkeypatch.setattr(hal, "ticks_diff", lambda a, b: a - b)
    monkeypatch.setattr(hal, "ticks_add", lambda a, b: a + b)
    f = feed.Feed()
    assert f.due("a") and f.view("a")["kind"] == "wait"
    asyncio.run(f.load("a", ret(1), 900, 3600))
    assert not f.due("a") and f.view("a") == {"kind": "ok", "data": 1, "age_s": 0, "error": ""}
    now[0] = 900000
    waits = []
    for _ in range(6):
        asyncio.run(f.load("a", ret(OSError(110)), 900, 3600))
        waits.append((f.next - now[0]) // 1000)
        now[0] += 1000
    assert waits == [60, 120, 240, 480, 900, 900] and f.view("a")["kind"] == "stale" and f.view("a")["data"] == 1
    now[0] += 3600000
    asyncio.run(f.load("a", ret(OSError(110)), 900, 3600))
    assert f.view("a")["kind"] == "error" and f.view("a")["data"] is None
    assert f.view("b")["kind"] == "wait" and f.due("b") and f.fails == 0


def test_feed_drops_answer_for_the_old_place():
    f = feed.Feed()

    async def switched():
        f.due("neu")
        return "alt"
    asyncio.run(f.load("alt", switched, 900, 3600))
    assert f.view("neu")["kind"] == "wait"


def test_search_text():
    assert feed.search_text("K%C3%B6ln+S%C3%BCd") and feed.quote("^GDAXI") == "%5EGDAXI" and feed.quote("ö") == "%C3%B6"
    for bad in ("", None, "a&b=c", "x y", "a\r\nHost: b", "x" * 91):
        with pytest.raises(ValueError):
            feed.search_text(bad)


# ---- weather ----
def test_weather_parse():
    d = weather.parse(WRAW)
    assert d["t"] == 6.7 and len(d["days"]) == 5 and d["days"][0]["wd"] == 6 and d["days"][1]["wd"] == 0      # 27 Dec 2026: Sunday
    assert d["days"][1]["pop"] is None and weather.describe(0, False) == ("Clear", "clear_night")
    assert weather.describe(None) == ("Unknown", "cloudy")
    for bad in ([], {}, {"current": {"temperature_2m": None}}):
        with pytest.raises(ValueError):
            weather.parse(bad)
    assert weather.parse({"current": {"temperature_2m": 1}})["days"] == []


def test_weather_sends_rounded_place():
    urls = []

    async def f(url, *a):
        urls.append(url)
        return WRAW
    asyncio.run(weather.fetch((52.51234, 13.40567), f))
    assert "latitude=52.51&longitude=13.41&" in urls[0]


# ---- markets ----
def test_market_parse():
    d = markets.parse(yraw())
    assert d["price"] == 189.72 and d["chg"] == 1.195 and d["cur"] == "EUR" and d["curve"] == [187.0, 188.5, 189.72]
    assert markets.parse(yraw(instrumentType="INDEX"))["cur"] == ""
    assert abs(markets.parse(yraw(regularMarketChangePercent=None))["chg"] - 1.1948) < 0.001
    for bad in ({}, {"chart": {"result": None}}, yraw(None)):
        with pytest.raises(ValueError):
            markets.parse(bad)


def test_unknown_symbol_is_named():
    asyncio.run(markets.fetch("NOPE", ret(httpc.HTTPError("HTTP 404"))))
    assert markets.view("NOPE")["error"] == "unknown symbol" and markets.view("NOPE")["kind"] == "error"


def test_settings(demo):
    cfg, _ = demo
    ck = session_cookie()
    st, _, body = request("POST", "/api/app", ck, {"weather": {"place": "Köln", "lat": 50.93333, "lon": 6.95}})
    assert st == 200 and json.loads(body)["weather"] == {"place": "Köln", "lat": 50.9333, "lon": 6.95}
    st, _, body = request("POST", "/api/app", ck, {"markets": [{"symbol": "sap.de", "name": ""}, {"symbol": "^GDAXI", "name": "Dax"}]})
    assert st == 200 and json.loads(body)["markets"] == [{"symbol": "SAP.DE", "name": "SAP.DE"}, {"symbol": "^GDAXI", "name": "Dax"}]
    for bad in ({"weather": {"place": "x", "lat": 91, "lon": 0}}, {"weather": {"place": "", "lat": 1, "lon": 1}}, {"weather": 1},
                {"markets": [{"symbol": "a b"}]}, {"markets": [{"symbol": "A"}, {"symbol": "a"}]}, {"markets": ["A"]},
                {"markets": [{"symbol": str(i)} for i in range(9)]}):
        assert request("POST", "/api/app", ck, bad)[0] == 400, bad
    import config_store
    a = config_store.load_config()["app"]
    assert a["weather"]["lat"] == 50.9333 and len(a["markets"]) == 2
    asyncio.run(markets.fetch("SAP.DE", ret(yraw())))
    d = json.loads(request("GET", "/api/online", ck)[2])
    assert d["markets"][0]["price"] == 189.72 and d["markets"][1]["kind"] == "wait" and d["weather"]["place"] == "Köln"
    st, _, body = request("GET", "/api/online/place?q=a%26b&x=1", ck)
    assert st in (200, 502)


def test_search_api(demo, monkeypatch):
    ck = session_cookie()
    urls = []

    async def fake(url, *a):
        urls.append(url)
        if "geocoding" in url:
            return {"results": [{"name": "Köln", "latitude": 50.9, "longitude": 6.9, "admin1": "NRW", "country": "Deutschland"}, {"name": "x"}]}
        return {"quotes": [{"symbol": "SIE.DE", "shortname": "SIEMENS AG    N", "exchDisp": "XETRA", "typeDisp": "Equity"}, {"symbol": "a/b"}]}
    monkeypatch.setattr(httpc, "get_json", fake)
    d = json.loads(request("GET", "/api/online/place?q=K%C3%B6ln", ck)[2])
    assert d["results"] == [{"name": "Köln", "area": "NRW, Deutschland", "lat": 50.9, "lon": 6.9}] and urls[0].endswith("name=K%C3%B6ln")
    d = json.loads(request("GET", "/api/online/symbol?q=siemens", ck)[2])
    assert d["results"] == [{"symbol": "SIE.DE", "name": "SIEMENS AG N", "area": "Equity - XETRA"}]
    assert request("GET", "/api/online/symbol?q=", ck)[0] == 502
    assert request("GET", "/api/online/symbol?q=x")[0] == 401


# ---- tiles ----
SIZES = [(1, 1), (2, 1), (3, 1), (4, 1), (1, 2), (1, 3), (2, 2), (2, 3), (4, 3)]


def _setup(cfg, kind, w, h):
    cfg["app"].update(boards=[{"name": "A", "tiles": [{"type": kind, "x": 0, "y": 0, "w": w, "h": h}]}],
                      weather={"place": "Köln", "lat": 50.9, "lon": 6.9}, markets=[{"symbol": "SAP.DE", "name": "Süd"}, {"symbol": "X", "name": "X"}])
    app.apply_config(cfg)


def _draw(cfg, d, full=True):
    d.raise_errors = True
    M5.Lcd.texts = []
    screens.draw_screen(d, "board1", cfg, full)
    return list(M5.Lcd.texts)


@pytest.mark.parametrize("w,h", SIZES)
def test_weather_tile(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "weather", w, h)
    d = disp.Display()
    assert "Loading ..." in _draw(cfg, d)
    asyncio.run(weather.fetch(weather.key(cfg), ret(WRAW)))
    tx = _draw(cfg, d, False)
    assert "6.7 C" in tx and "Light rain" in tx and _draw(cfg, d, False) == []
    if w > 1:
        assert {"Today", "Mon", "Tue", "-2.4"} <= set(tx)
    asyncio.run(weather.fetch(weather.key(cfg), ret(OSError(110))))
    assert any(t.startswith("Old data") for t in _draw(cfg, d, False))
    cfg["app"]["weather"] = {"place": "", "lat": None, "lon": None}
    tx = _draw(cfg, d, False)
    assert any(t.startswith("No place set") for t in tx) and "--" in tx and "KOELN" not in tx


@pytest.mark.parametrize("w,h", SIZES)
def test_markets_tile(demo, w, h):
    cfg, _ = demo
    _setup(cfg, "markets", w, h)
    d = disp.Display()
    assert "..." in _draw(cfg, d)
    asyncio.run(markets.fetch("SAP.DE", ret(yraw())))
    asyncio.run(markets.fetch("X", ret(httpc.HTTPError("HTTP 404"))))
    tx = _draw(cfg, d, False)
    assert "+1.2 %" in tx and _draw(cfg, d, False) == [] and "--" in tx
    if w > 1:
        assert "189.72" in tx or "189.72 EUR" in tx
    cfg["app"]["markets"] = []
    assert any(t.startswith("No symbols set") for t in _draw(cfg, d, False))


@pytest.mark.parametrize("kind", ["weather", "markets"])
@pytest.mark.parametrize("w,h", SIZES)
def test_drawing_stays_inside(demo, monkeypatch, kind, w, h):
    cfg, _ = demo
    _setup(cfg, kind, w, h)
    cfg["app"]["markets"] = [{"symbol": "S%d" % i, "name": "Name lang lang"} for i in range(8)]
    for i in range(8):
        asyncio.run(markets.fetch("S%d" % i, ret(yraw(12345678.0 if i else 0.00012, regularMarketChangePercent=-1234.5))))
    bx, by, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
    bad = []

    def pt(*xy):
        for x, y in zip(xy[::2], xy[1::2]):
            if not (bx <= x <= bx + bw and by <= y <= by + bh):
                bad.append((x, y))
    d = disp.Display()
    for name, pts in (("circle_fill", lambda x, y, r, *a: (x - r, y - r, x + r, y + r)), ("line", lambda a, b, c, e, *z: (a, b, c, e)),
                      ("triangle", lambda *a: a[:6]), ("rect", lambda x, y, ww, hh, *a, **k: (x, y, x + ww, y + hh))):
        orig = getattr(d, name)
        monkeypatch.setattr(d, name, lambda *a, _o=orig, _p=pts, **k: (pt(*_p(*a, **k)), _o(*a, **k)))
    clear, text = d.clear_rect, d.text
    monkeypatch.setattr(d, "clear_rect", lambda x, y, ww, hh, c=disp.BLACK: (c == tiles.gfx.CARD and (pt(x, y, x + ww, y + hh), ww < 0 and bad.append("w")), clear(x, y, ww, hh, c)))
    monkeypatch.setattr(d, "text", lambda s, x, y, *a, **k: (pt(x, y, x + d.text_width(s, k.get("size")), y + 27), text(s, x, y, *a, **k)))
    for code in (0, 2, 3, 45, 61, 71, 95):
        raw = dict(WRAW, current=dict(WRAW["current"], weather_code=code, temperature_2m=-28.4))
        asyncio.run(weather.fetch(weather.key(cfg), ret(raw)))
        for _ in tiles.TYPES[kind]["draw"](d, (bx, by, bw, bh), {}, cfg, {}):
            pass
    assert not bad
