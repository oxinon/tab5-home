"""News (feeds, also cut ones) and official warnings; tiles in all sizes."""
import asyncio
import http.server
import json
import threading

import pytest

import M5
import app
import display as disp
import feed
import httpc
import news
import ntp_clock
import screens
import tiles
import warnings_de
from conftest import session_cookie
from helpers import request
from test_online import SIZES, ret

RSS = """<?xml version='1.0'?><rss><channel><title>Kanal</title><item><title>Erste &amp;amp; Süd</title><description><![CDATA[<img src="a>b"/>Text &#252;ber
 alles&nbsp;mehr]]></description><pubDate>Sun, 27 Dec 2026 10:14:39 +0100</pubDate></item><item><title><![CDATA[Zweite]]></title>
<content:encoded>nicht das</content:encoded><description>Zweite</description><dc:date>2026-12-27T08:00:00Z</dc:date></item><item><title>Abgeschn"""
ATOM = """<feed><title>x</title><entry><title type="html"><![CDATA[Atom 1]]></title><updated>2026-12-26T16:02:00+01:00</updated>
<content type="html">lang</content><summary type="html">kurz</summary></entry></feed>"""
URL = "https://example.org/rss"


def warn(title="Amtliche WARNUNG vor STURMBÖEN", sev="Moderate", **k):
    data = {"headline": title, "severity": sev, "msgType": k.pop("msg", "Alert"), "valid": True}
    return dict({"payload": {"data": data}, "onset": "2026-12-20T02:00:00+01:00", "expires": "2099-12-27T12:00:00+01:00"}, **k)


@pytest.fixture(autouse=True)
def _fresh():
    def reset():
        news.FEEDS.clear()
        warnings_de.FEED._reset(None)
        warnings_de.REGION.clear()
    reset()
    yield
    reset()


def test_parse_time():
    p = feed.parse_time
    assert p("2026-12-27T10:10:11+01:00") == p("Sun, 27 Dec 2026 10:10:11 +0100") == p("2026-12-27T09:10:11Z") == p("27 Dec 26 09:10:11 GMT") == 1798362611
    assert p("2026-12-27T04:10:11-0500") == 1798362611 and p("1970-01-01") is None and feed.unix(1970, 1, 1) == 0 and feed.unix(2000, 2, 29) == 951782400
    assert p("Sun, 27 Dec 2026 10:14 +0100") == 1798362840
    for bad in (None, "", "gestern", "2026-13-01T00:00:00Z", "Sun, 27 Foo 2026 10:00:00 GMT", "2026-12-27", 5):
        assert p(bad) is None, bad


def test_feed_formats():
    a = asyncio.run(news.parse(RSS.encode()))
    assert [n["title"] for n in a] == ["Erste & Sued", "Zweite"]                      # the cut one is missing
    assert a[0]["text"].endswith("Text ueber alles mehr") and a[1]["text"] == "" and a[0]["time"] == 1798362879
    b = asyncio.run(news.parse(ATOM.encode()))
    assert b == [{"title": "Atom 1", "text": "kurz", "time": 1798297320}]
    assert asyncio.run(news.parse("<rss><item><title>Süd</title></item>".encode("latin-1")))[0]["title"] == "Sued"
    assert len(asyncio.run(news.parse(b"<item><title>a</title></item>" * 30))) == news.ITEMS
    for bad in (b"", b"<html></html>", b"<item></item>"):
        with pytest.raises(ValueError):
            asyncio.run(news.parse(bad))
    assert news.text(b"&#x1F600; &#9999999999; &#; a&b", 50).endswith("a&b")
    assert news.text(b"wort " * 100, 40).endswith("...") and len(news.text(b"wort " * 100, 40)) <= 43


def test_news_settings():
    ok = news.check([{"name": "", "url": " https://www.example.org/a.rss "}])
    assert ok == [{"name": "www.example.org", "url": "https://www.example.org/a.rss"}]
    for bad in (None, [{}], ["x"], [{"url": "ftp://example.org/x"}], [{"url": "https://a b.de/x"}], [{"url": "https://ä.de/xxx"}],
                [{"url": "https://e.de/" + "x" * 200}], [{"url": "https:///pfad"}], ok * 2, [{"url": "https://e.de/%d" % i} for i in range(5)]):
        with pytest.raises(ValueError):
            news.check(bad)


def test_get_bytes_stops_early_and_follows_redirects():
    sent = [0]

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/feed":
                self.send_response(302)
                self.send_header("Location", "/loop" if self.path == "/loop" else "/feed")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            try:
                for _ in range(4000):
                    self.wfile.write(b"<item><title>a</title></item>" + b" " * 1000)
                    sent[0] += 1
            except OSError:
                pass

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    b = "http://127.0.0.1:%d" % srv.server_port
    body = asyncio.run(httpc.get_bytes(b + "/alt", until=(b"</item>", b"</entry>", 8), max_bytes=30720))
    assert 8 <= body.count(b"</item>") <= 10 and len(body) < 11000
    body = asyncio.run(httpc.get_bytes(b + "/feed", until=(b"nie", 8), max_bytes=5000))
    assert 4000 < len(body) < 6100                                    # upper limit: cut instead of an error
    with pytest.raises(httpc.HTTPError):
        asyncio.run(httpc.get_bytes(b + "/loop"))
    srv.shutdown()


def test_region_and_warnings():
    assert warnings_de.parse_region({"location": {"warn_cell_id": 809180117, "district": "Garmisch"}}) == ("09180", "Garmisch")
    for bad in ({}, {"location": None}, {"location": {"warn_cell_id": 5}}, {"location": {"warn_cell_id": 999000000}}):
        with pytest.raises(ValueError):
            warnings_de.parse_region(bad)
    d = warnings_de.parse([warn(), warn("Schwer", "Severe"), warn("Entwarnung: X", "Severe", msg="Cancel"), warn(sev="?"), {"id": 1}])
    assert [w["level"] for w in d] == [2, 1, 1, 0] and d[1]["title"] == "Amtliche WARNUNG vor STURMBOEEN"
    with pytest.raises(ValueError):
        warnings_de.parse({"error": 1})


def _run(cfg, answer, region=None):
    urls = []

    async def f(url, *a):
        urls.append(url)
        r = (region or {"location": {"warn_cell_id": 705315101, "district": "Köln"}}) if "brightsky" in url else answer
        if isinstance(r, Exception):
            raise r
        return r
    asyncio.run(warnings_de.fetch(warnings_de.key(cfg), f))
    return urls


def _setup(cfg, kind, w, h, opt=None):
    cfg["app"].update(boards=[{"name": "A", "tiles": [{"type": kind, "x": 0, "y": 0, "w": w, "h": h, "opt": opt or {}}]}],
                      weather={"place": "Köln", "lat": 50.94, "lon": 6.96}, news=[{"name": "Süd", "url": URL}])
    app.apply_config(cfg)


def _draw(cfg, d, full=True):
    d.raise_errors = True
    M5.Lcd.texts = []
    screens.draw_screen(d, "board1", cfg, full)
    return list(M5.Lcd.texts)


@pytest.mark.parametrize("w,h", SIZES)
def test_warning_tile_never_claims_safety(demo, monkeypatch, w, h):
    cfg, _ = demo
    _setup(cfg, "warnings", w, h)
    d = disp.Display()
    safe = lambda t: "No warnings" in t                                     # noqa: E731
    assert not safe(_draw(cfg, d))
    urls = _run(cfg, [])
    assert "053150000000" in urls[1] and "lat=50.94&lon=6.96" in urls[0] and safe(_draw(cfg, d, False))
    assert len(_run(cfg, OSError(110))) == 1                                # district only requested once
    t = _draw(cfg, d, False)
    assert not safe(t) and "Unknown" in " ".join(t)                         # an old "no warnings" does not count
    monkeypatch.setattr(ntp_clock, "is_synced", lambda: True)
    _run(cfg, [warn()])
    t = " ".join(_draw(cfg, d, False))
    assert "WARNUNG" in t and "until" in t and _draw(cfg, d, False) == []
    _run(cfg, OSError(110))
    assert any("OLD DATA" in x for x in _draw(cfg, d, False))
    _run(cfg, [warn(expires="2020-01-01T00:00:00Z")])
    assert safe(_draw(cfg, d, False))                                       # expired
    cfg["app"]["weather"] = {"place": "Wien", "lat": 48.2, "lon": 16.4}
    _run(cfg, [], httpc.HTTPError("HTTP 404"))
    t = " ".join(_draw(cfg, d, False))
    assert "Germany" in t and "No warnings" not in t


def test_region_error_is_not_safe(demo):
    cfg, _ = demo
    _setup(cfg, "warnings", 2, 1)
    _run(cfg, httpc.HTTPError("HTTP 404"))
    assert warnings_de.view(cfg)["kind"] == "error"


@pytest.mark.parametrize("lst", [True, False])
@pytest.mark.parametrize("w,h", SIZES)
def test_news_tile(demo, monkeypatch, w, h, lst):
    cfg, _ = demo
    _setup(cfg, "news", w, h, {"list": lst})
    monkeypatch.setattr("tiles_online._turn", lambda n: 0)
    d = disp.Display()
    assert "Loading ..." in _draw(cfg, d)
    asyncio.run(news.fetch(URL, ret(RSS.encode())))
    t = _draw(cfg, d, False)
    assert "Erste & Sued" in t and _draw(cfg, d, False) == []
    assert ("Zweite" in t) == (lst and w > 1 and h > 1)
    asyncio.run(news.fetch(URL, ret(OSError(110))))
    assert news.merged(cfg)[1] == "stale" and _draw(cfg, d, False)
    cfg["app"]["news"] = []
    assert "No feed set" in " ".join(_draw(cfg, d, False))


@pytest.mark.parametrize("kind", ["news", "warnings"])
@pytest.mark.parametrize("w,h", SIZES)
def test_drawing_stays_inside(demo, monkeypatch, kind, w, h):
    cfg, _ = demo
    _setup(cfg, kind, w, h)
    long = "Wort mit Laenge " * 12
    item = "<item><title>%s</title><description>%s</description><pubDate>Sun, 27 Dec 2026 10:14:39 +0100</pubDate></item>" % (long, long * 3)
    asyncio.run(news.fetch(URL, ret((item * 8).encode())))
    _run(cfg, [warn(long, "Extreme") for _ in range(9)])
    bx, by, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
    bad = []

    def rect(x, y, ww, hh):
        if ww < 0 or hh < 0 or x < bx or y < by or x + ww > bx + bw or y + hh > by + bh:
            bad.append((x, y, ww, hh))
    d = disp.Display()
    clear, text = d.clear_rect, d.text
    monkeypatch.setattr(d, "clear_rect", lambda x, y, ww, hh, c=disp.BLACK: (rect(x, y, ww, hh), clear(x, y, ww, hh, c)))
    monkeypatch.setattr(d, "text", lambda s, x, y, *a, **k: (rect(x, y, d.text_width(s, k.get("size")), 27), text(s, x, y, *a, **k)))
    for lst in (True, False):
        for _ in tiles.TYPES[kind]["draw"](d, (bx, by, bw, bh), {"list": lst}, cfg, {}):
            pass
    assert not bad


def test_only_loaded_when_shown(demo, monkeypatch):
    cfg, _ = demo
    _setup(cfg, "clock", 1, 1)
    calls = []

    async def f(*a):
        calls.append(a)
        return RSS.encode()
    monkeypatch.setattr(httpc, "get_bytes", f)

    async def go():
        t = asyncio.create_task(news.run(lambda: cfg, lambda: app._shown("news")))
        await asyncio.sleep(0.05)
        t.cancel()
    asyncio.run(go())
    assert not calls
    _setup(cfg, "news", 1, 1)
    asyncio.run(go())
    assert len(calls) == 1


def test_api(demo):
    cfg, _ = demo
    ck = session_cookie()
    st, _, body = request("POST", "/api/app", ck, {"news": [{"name": "A", "url": URL}]})
    assert st == 200 and json.loads(body)["news"] == [{"name": "A", "url": URL}]
    assert request("POST", "/api/app", ck, {"news": [{"url": "x"}]})[0] == 400
    asyncio.run(news.fetch(URL, ret(RSS.encode())))
    d = json.loads(request("GET", "/api/online", ck)[2])
    assert d["news"][0]["first"] == "Erste & Sued" and d["news"][0]["count"] == 2 and d["warnings"]["kind"] == "none"
