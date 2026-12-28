"""Google Calendar: ics.py against dateutil as a reference, verified certificate, secrecy of the address, tile, AI source."""
import asyncio
import datetime as dt
import http.server
import json
import random
import ssl
import subprocess
import threading
from zoneinfo import ZoneInfo

import pytest

import M5
import app
import ca_google
import cal_google
import display as disp
import httpc
import ics
import ntp_clock
import screens
import tiles
from conftest import session_cookie
from helpers import request
from test_online import SIZES, ret, weather, WRAW

G = {"utc_offset": 1, "dst_auto": True}
BER = ZoneInfo("Europe/Berlin")
NOW = int(dt.datetime(2026, 12, 27, 10, 0, tzinfo=BER).timestamp())
URL = "https://calendar.google.com/calendar/ical/x%40gmail.com/private-0123geheim/basic.ics"
TZB = """BEGIN:VTIMEZONE
TZID:Europe/Berlin
BEGIN:DAYLIGHT
TZOFFSETFROM:+0100
TZOFFSETTO:+0200
DTSTART:19700329T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
DTSTART:19701025T030000
RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU
END:STANDARD
END:VTIMEZONE
BEGIN:VTIMEZONE
TZID:America/New_York
BEGIN:DAYLIGHT
TZOFFSETFROM:-0500
TZOFFSETTO:-0400
DTSTART:19700308T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:-0400
TZOFFSETTO:-0500
DTSTART:19701101T020000
RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU
END:STANDARD
END:VTIMEZONE
"""


def cal(*events, tz=TZB):
    return ("BEGIN:VCALENDAR\nVERSION:2.0\n" + tz + "".join("BEGIN:VEVENT\n" + e.strip() + "\nEND:VEVENT\n" for e in events) + "END:VCALENDAR\n").replace("\n", "\r\n").encode()


def parse(b, now=NOW, step=1000):
    async def go():
        p = ics.Parser(now, G)
        for i in range(0, len(b), step):
            await p.feed(b[i:i + step])
        return await p.result()
    return asyncio.run(go())


def ts(*a, tz=BER):
    return int(dt.datetime(*a, tzinfo=tz).timestamp())


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    cal_google.FEEDS.clear()
    monkeypatch.setattr(ntp_clock, "unix_time", lambda: NOW)
    monkeypatch.setattr(ntp_clock, "is_synced", lambda: True)
    yield
    cal_google.FEEDS.clear()


def test_single_events():
    b = cal("DTSTART:20261228T090000Z\nDTEND:20261228T100000Z\nSUMMARY:Zahn\\, Arzt \\n Süd\nDESCRIPTION:lang\n  DTSTART:19990101\nBEGIN:VALARM\nSUMMARY:nein\nEND:VALARM",
            "DTSTART;TZID=America/New_York:20270104T080000\nDURATION:PT1H30M\nSUMMARY:NY",
            "DTSTART;VALUE=DATE:20261224\nDTEND;VALUE=DATE:20270103\nSUMMARY:Url\n aub",
            'DTSTART;TZID="(UTC+01:00) Bern":20261227T080000\nDTEND;TZID="(UTC+01:00) Bern":20261227T120000\nSUMMARY:läuft',
            "DTSTART:20261227T070000Z\nDTEND:20261227T080000Z\nSUMMARY:vorbei", "DTSTART:20270301T070000Z\nSUMMARY:fern",
            "DTSTART:20261229T070000Z\nSTATUS:CANCELLED\nSUMMARY:abgesagt", "SUMMARY:kaputt", "DTSTART:2026\nSUMMARY:kaputt")
    for step in (1, 7, 100000):
        r = parse(b, step=step)
        assert [e["title"] for e in r["events"]] == ["Urlaub", "laeuft", "Zahn, Arzt Sued", "NY"] and r["skipped"] == 2
    e = r["events"]
    assert e[1]["a"] == ts(2026, 12, 27, 8) and e[2]["b"] - e[2]["a"] == 3600
    assert e[3]["a"] == ts(2027, 1, 4, 8, tz=ZoneInfo("America/New_York")) and e[3]["b"] - e[3]["a"] == 5400
    assert e[0]["allday"] and ics.civil(e[0]["b"]) == (2027, 1, 3)


def test_changed_and_cancelled_occurrences():
    serie = "UID:a\nDTSTART;TZID=Europe/Berlin:20261201T180000\nDTEND;TZID=Europe/Berlin:20261201T190000\nRRULE:FREQ=WEEKLY;UNTIL=20270119T225959Z\nEXDATE;TZID=Europe/Berlin:20270105T180000\nSUMMARY:Sport"
    neu = "UID:a\nRECURRENCE-ID;TZID=Europe/Berlin:20261229T180000\nDTSTART;TZID=Europe/Berlin:20261230T200000\nSUMMARY:verlegt"
    weg = "UID:a\nRECURRENCE-ID;TZID=Europe/Berlin:20270112T180000\nDTSTART;TZID=Europe/Berlin:20270112T180000\nSTATUS:CANCELLED\nSUMMARY:x"
    want = [("verlegt", ts(2026, 12, 30, 20)), ("Sport", ts(2027, 1, 19, 18))]
    for order in ((serie, neu, weg), (weg, neu, serie)):
        assert [(e["title"], e["a"]) for e in parse(cal(*order))["events"]] == want


def test_incomplete_or_wrong_answer():
    b = cal("DTSTART:20261228T090000Z\nSUMMARY:x")
    assert len(parse(b.rstrip())["events"]) == 1
    for bad, msg in ((b[:-20], "incomplete"), (b"<html>Login</html>", "not a calendar"), (b"", "not a calendar")):
        with pytest.raises(ValueError, match=msg):
            parse(bad)


def test_unsupported_rules_are_counted_not_guessed():
    r = parse(cal("DTSTART:20261201T090000Z\nRRULE:FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1\nSUMMARY:x", "DTSTART:20261201T090000Z\nRRULE:FREQ=HOURLY\nSUMMARY:y",
                  "DTSTART:20261201T090000Z\nRRULE:FREQ=MONTHLY;BYDAY=MO;BYSETPOS=2\nSUMMARY:zweiter Montag"))
    assert r["skipped"] == 2 and [ics.civil(e["a"] // 86400) for e in r["events"]] == [(2027, 1, 11)]


def test_zone_offsets_match_zoneinfo():
    p = ics.Parser(NOW, G)

    async def go():
        await p.feed(cal())
        await p.result()
    asyncio.run(go())
    for name in ("Europe/Berlin", "America/New_York"):
        z = ZoneInfo(name)
        for day in range(ics.days_of(2025, 1, 1), ics.days_of(2028, 1, 1)):
            for h in (0, 1, 4, 13):
                want = int(dt.datetime(*ics.civil(day), h, tzinfo=z).timestamp())
                assert p._unix(day, h * 3600, False, name) == want, (name, ics.civil(day), h)
                if name == "Europe/Berlin":
                    assert ics.from_local(day * 86400 + h * 3600, G) == want


@pytest.mark.parametrize("seed", range(6))
def test_rules_against_dateutil(seed):
    """Random rules: the same events as dateutil."""
    from dateutil.rrule import rrulestr
    rnd = random.Random(seed)
    names = list(ics._WD)
    for _ in range(150):
        f = rnd.choice(["DAILY", "WEEKLY", "MONTHLY", "YEARLY"])
        s = dt.datetime(rnd.randint(2019, 2027), rnd.randint(1, 12), rnd.randint(1, 28), rnd.randint(0, 23), 30)
        r = "FREQ=" + f
        if rnd.random() < .5:
            r += ";INTERVAL=%d" % rnd.randint(1, 5)
        if f == "WEEKLY" and rnd.random() < .7:
            r += ";BYDAY=" + ",".join(rnd.sample(names, rnd.randint(1, 4)))
            r += rnd.choice(["", ";WKST=SU", ";WKST=MO"])
        elif f == "DAILY" and rnd.random() < .3:
            r += ";BYDAY=MO,TU,WE,TH,FR"
        elif f == "MONTHLY":
            r += rnd.choice(["", ";BYDAY=%s%s" % (rnd.choice(["1", "2", "4", "-1", "-2", ""]), rnd.choice(names)), ";BYMONTHDAY=%s" % rnd.choice(["31", "-1", "1,15", "30"])])
        elif f == "YEARLY" and rnd.random() < .4:
            r += ";BYMONTH=%s;BYDAY=%s" % (rnd.choice(["1", "12", "1,6"]), rnd.choice(["-1SU", "2TH", "1MO"]))
        end = rnd.random()
        if end < .35:
            r += ";COUNT=%d" % rnd.choice([1, 3, 10, 60, 400, 1500])
        elif end < .6:
            r += ";UNTIL=" + rnd.choice(["20270105T120000Z", "20261231T225959Z", "20250101T000000Z", "20300101T000000Z"])
        rule = rrulestr(r.replace("Z", ""), dtstart=s) if "UNTIL" not in r else None
        if rule is None:                                   # UNTIL in UTC: calculate with the zone
            rule = rrulestr(r, dtstart=s.replace(tzinfo=BER))
        want = []
        for o in rule:
            u = int((o if o.tzinfo else o.replace(tzinfo=BER)).timestamp())
            if u > NOW + 30 * 86400:
                break
            if u + 3600 > NOW:
                want.append(u)
        t = s.strftime("%Y%m%dT%H%M%S")
        got = parse(cal("UID:1\nDTSTART;TZID=Europe/Berlin:%s\nDURATION:PT1H\nRRULE:%s\nSUMMARY:x" % (t, r)))
        assert got["skipped"] == 0 and [e["a"] for e in got["events"]] == want[:ics.KEEP], (t, r)


def test_memory_stays_bounded():
    many = cal(*("UID:%d\nDTSTART;TZID=Europe/Berlin:20200101T%02d0000\nRRULE:FREQ=DAILY\nSUMMARY:Serie %d" % (i, i % 24, i) for i in range(60)))
    p = ics.Parser(NOW, G)

    async def go():
        for i in range(0, len(many), 1000):
            await p.feed(many[i:i + 1000])
            assert len(p.out) <= 7 * ics.KEEP
        return await p.result()
    e = asyncio.run(go())["events"]
    assert len(e) == ics.KEEP and e[-1]["a"] < NOW + 2 * 86400


# ---- verified certificate ----
@pytest.fixture(scope="module")
def pki(tmp_path_factory):
    d = tmp_path_factory.mktemp("pki")

    def run(*a):
        subprocess.run(["openssl", *a], check=True, capture_output=True, cwd=d)
    for ca in ("ca", "fremd"):
        run("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "3", "-subj", "/CN=" + ca, "-keyout", ca + ".key", "-out", ca + ".pem",
            "-addext", "keyUsage=critical,keyCertSign")
        run("x509", "-in", ca + ".pem", "-outform", "der", "-out", ca + ".der")
    seen = []
    servers = []

    def serve(names, body):
        (d / "ext").write_text("subjectAltName=" + names)
        run("req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-subj", "/CN=srv", "-keyout", "s.key", "-out", "s.csr")
        run("x509", "-req", "-in", "s.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-days", "2", "-extfile", "ext", "-out", "s.pem")

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(200 if "404" not in self.path else 404)
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(d / "s.pem"), str(d / "s.key"))
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return "https://127.0.0.1:%d" % srv.server_port
    yield serve, (d / "ca.der").read_bytes(), (d / "fremd.der").read_bytes(), seen
    for s in servers:
        s.shutdown()


def test_stream_checks_the_certificate(pki):
    serve, ca, fremd, seen = pki
    body = cal(*["DTSTART:20261228T090000Z\nSUMMARY:x\nDESCRIPTION:" + "y" * 500] * 400)
    good, wrong = serve("IP:127.0.0.1", body), serve("DNS:example.org", body)
    got = []

    async def sink(b):
        got.append(len(b))
    asyncio.run(httpc.stream(good + "/a.ics", sink, [fremd, ca]))
    assert sum(got) == len(body) > 200000 and max(got) <= 1024
    del seen[:]
    for url, roots in ((good, [fremd]), (wrong, [ca]), (good, ca_google.roots())):
        with pytest.raises(OSError) as e:
            asyncio.run(httpc.stream(url + "/geheim", sink, roots, timeout_ms=4000))
        assert httpc.describe(e.value) == "certificate of the server is not valid"
    assert not seen                                                      # the address was never sent
    with pytest.raises(httpc.HTTPError, match="HTTP 404"):
        asyncio.run(httpc.stream(good + "/404", sink, [ca]))
    with pytest.raises(ValueError, match="too large"):
        asyncio.run(httpc.stream(good + "/a", sink, [ca], max_bytes=5000))
    for url, roots in (("http://127.0.0.1/x", [ca]), (good, None)):
        with pytest.raises(ValueError):
            asyncio.run(httpc.stream(url, sink, roots))


def test_google_roots():
    out = subprocess.run(["openssl", "x509", "-inform", "der", "-noout", "-subject"], input=ca_google.roots()[0], capture_output=True, check=True).stdout
    assert b"GTS Root R1" in out and len(ca_google.roots()) == 4


# ---- settings, secrecy ----
def test_address_stays_secret(demo):
    cfg, _ = demo
    ck = session_cookie()

    def post(o):
        return request("POST", "/api/app", ck, o)
    st, _, body = post({"calendars": [{"name": "Privat", "ical_url": URL}]})
    text = body if isinstance(body, str) else bytes(body).decode()
    assert st == 200 and "geheim" not in text and app.CFG["app"]["calendars"][0]["ical_url"] == URL
    asyncio.run(cal_google.fetch(URL, G, ret(None)))                     # empty answer -> error without the address
    assert cal_google.view(URL)["kind"] == "error"
    for path in ("/api/app", "/api/online", "/api/config", "/api/status", "/api/data", "/api/config/export"):
        _, _, body = request("GET", path, ck)
        assert "0123geheim" not in (body if isinstance(body, str) else bytes(body).decode("utf-8", "replace")), path
    assert json.loads(request("GET", "/api/online", ck)[2])["calendars"][0]["name"] == "Privat"
    # second calendar: the first one keeps its address, also when the whole configuration is saved
    assert post({"calendars": [{"name": "Privat"}, {"name": "", "ical_url": URL.replace("0123", "77")}]})[0] == 200
    assert [c["name"] for c in app.CFG["app"]["calendars"]] == ["Privat", "Google"] and app.CFG["app"]["calendars"][0]["ical_url"] == URL
    c = json.loads(request("GET", "/api/config", ck)[2])
    assert request("POST", "/api/config", ck, c)[0] == 200 and app.CFG["app"]["calendars"][0]["ical_url"] == URL
    for bad in ([{"name": "neu"}], [{"ical_url": "http://calendar.google.com/calendar/ical/x/basic.ics"}], [{"ical_url": "https://calendar.google.com.evil.org/calendar/ical/x.ics"}],
                [{"ical_url": "https://calendar.google.com/calendar/embed?src=x"}], [{"name": "Privat"}, {"name": "Privat"}], "x", [1]):
        st, _, body = post({"calendars": bad})
        assert st == 400 and "evil" not in str(body), bad
    assert post({"calendars": []})[0] == 200 and app.CFG["app"]["calendars"] == []


def test_ai_source(demo):
    cfg, saved = demo
    ck = session_cookie()
    st, _, body = request("POST", "/api/app", ck, {"ai": {"url": "192.168.1.10:5036"}})
    assert st == 200 and json.loads(body)["ai"]["url"] == "http://192.168.1.10:5036/api/widget" == app.CFG["ai"]["url"]
    assert app.CFG["ai"]["lang"] == "de" and json.loads(request("GET", "/api/app", ck)[2])["ai"]["url"] == app.CFG["ai"]["url"]
    for bad in ({"url": "https://x.de"}, "x", {"url": "a b"}):
        assert request("POST", "/api/app", ck, {"ai": bad})[0] == 400
    assert app.CFG["ai"]["url"].startswith("http://192") and request("POST", "/api/app", ck, {"ai": {"url": ""}})[0] == 200 and app.CFG["ai"]["url"] == ""
    assert {t["type"]: t["source"] for t in tiles.catalog()}["ai"] == "ai"


# ---- tile ----
def _setup(cfg, w, h):
    cfg["app"].update(boards=[{"name": "A", "tiles": [{"type": "calendar", "x": 0, "y": 0, "w": w, "h": h}]}], calendars=[{"name": "P", "ical_url": URL}])
    app.apply_config(cfg)


def _draw(cfg, d, full=True):
    d.raise_errors = True
    M5.Lcd.texts = []
    screens.draw_screen(d, "board1", cfg, full)
    return list(M5.Lcd.texts)


def feeder(b):
    async def f(url, sink, roots):
        assert url == URL and len(roots) == 4
        for i in range(0, len(b), 500):
            await sink(b[i:i + 500])
    return f


@pytest.mark.parametrize("w,h", SIZES)
def test_tile(demo, monkeypatch, w, h):
    cfg, _ = demo
    _setup(cfg, w, h)
    d = disp.Display()
    assert "Loading ..." in _draw(cfg, d)
    long = "Wort mit Laenge " * 9
    b = cal("DTSTART:20261227T130000Z\nDTEND:20261227T140000Z\nSUMMARY:Kaffee", "DTSTART;VALUE=DATE:20261228\nDTEND;VALUE=DATE:20270104\nSUMMARY:" + long,
            *("DTSTART:202701%02dT130000Z\nSUMMARY:%s" % (i, long) for i in range(1, 9)))
    asyncio.run(cal_google.fetch(URL, G, feeder(b)))
    bx, by, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
    bad = []
    text = d.text
    monkeypatch.setattr(d, "text", lambda s, x, y, *a, **k: (y > by and y < by + bh and (x + d.text_width(s, k.get("size")) > bx + bw or y + 27 > by + bh) and bad.append(s), text(s, x, y, *a, **k)))
    t = _draw(cfg, d, False)
    assert "Kaffee" in t and any("14:00" in x for x in t) and not bad and _draw(cfg, d, False) == []
    if w > 1 and h > 1:
        assert {"Today", "14:00 - 15:00", "Tomorrow", "until 03.01."} <= set(t)
    asyncio.run(cal_google.fetch(URL, G, feeder(b"kaputt")))
    assert any("OLD DATA" in x for x in _draw(cfg, d, False))
    asyncio.run(cal_google.fetch(URL, G, feeder(cal())))
    assert "No events" in " ".join(_draw(cfg, d, False))
    cfg["app"]["calendars"] = []
    assert "No calendar" in " ".join(_draw(cfg, d, False))


def test_past_events_disappear(demo, monkeypatch):
    cfg, _ = demo
    _setup(cfg, 2, 2)
    asyncio.run(cal_google.fetch(URL, G, feeder(cal("DTSTART:20261227T130000Z\nDTEND:20261227T140000Z\nSUMMARY:x", "DTSTART;VALUE=DATE:20261227\nSUMMARY:heute"))))
    assert len(cal_google.merged(cfg)[0]) == 2
    monkeypatch.setattr(ntp_clock, "unix_time", lambda: ts(2026, 12, 27, 15, 1))
    assert [e["title"] for e in cal_google.merged(cfg)[0]] == ["heute"]
    monkeypatch.setattr(ntp_clock, "unix_time", lambda: ts(2026, 12, 28, 0, 1))
    assert cal_google.merged(cfg)[0] == []


@pytest.mark.parametrize("w,h", SIZES)
def test_weather_with_one_decimal(demo, w, h):
    cfg, _ = demo
    cfg["app"].update(boards=[{"name": "A", "tiles": [{"type": "weather", "x": 0, "y": 0, "w": w, "h": h}]}], weather={"place": "Köln", "lat": 50.9, "lon": 6.9})
    app.apply_config(cfg)
    weather.FEED._reset(None)
    for v, want in ((6.7, "6.7 C"), (-10.54, "-10.5 C"), (-0.04, "0.0 C")):
        asyncio.run(weather.fetch(weather.key(cfg), ret(dict(WRAW, current=dict(WRAW["current"], temperature_2m=v)))))
        assert want in _draw(cfg, disp.Display())
    weather.FEED._reset(None)
