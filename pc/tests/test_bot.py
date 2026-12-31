"""AI-Bot: pairing and conversation against a small HTTPS server that speaks the protocol of the stack; tile in all sizes, settings, sound."""
import asyncio
import hashlib
import json
import os
import ssl
import struct
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import M5
import app
import bot
import bot_audio
import bot_face
import bot_figures
import bot_link
import bot_text
import bot_theme
import display as disp
import hal
import screens
import tiles
import tiles_bot
import timers
from conftest import session_cookie
from helpers import request
from test_online import SIZES
from test_touch_tiles import _setup

VOICE = struct.pack("<h", 3000) * 16000                  # one second
TOKEN = "t" * 43


@pytest.fixture(scope="session")
def certs(tmp_path_factory):
    d = tmp_path_factory.mktemp("bot-certs")

    def run(*a):
        subprocess.run(("openssl",) + a, cwd=d, check=True, capture_output=True)
    (d / "ext").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:127.0.0.1\n")
    for n in ("ca", "other"):
        run("req", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "2", "-keyout", n + ".key", "-out", n + ".crt", "-subj", "/CN=Test " + n,
            "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        run("req", "-nodes", "-newkey", "rsa:2048", "-keyout", n + "-s.key", "-out", "s.csr", "-subj", "/CN=127.0.0.1")
        run("x509", "-req", "-in", "s.csr", "-CA", n + ".crt", "-CAkey", n + ".key", "-CAcreateserial", "-days", "2", "-extfile", "ext", "-out", n + "-s.crt")
    return d


def frame(kind, data=b""):
    data = data.encode() if isinstance(data, str) else data
    return kind.encode() + struct.pack("<I", len(data)) + data


@pytest.fixture
def server(certs):
    class S:
        allow, waiting, new, sound, known = "waiting", {}, [], [], True
        frames = [frame("Q", "Wie heißt du?"), frame("S", '{"name": "find_devices", "state": "running"}'), frame("T", "Ich heiße Bot. "), frame("R", "16000"),
                  frame("A", VOICE), frame("T", "Schönen Tag!"), frame("B"), frame("Z")]

    class H(BaseHTTPRequestHandler):
        def _out(self, data, status=200):
            data = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _known(self):
            if S.known and self.headers.get("Authorization") == "Bearer " + TOKEN:
                return True
            self._out({"msg": "no"}, 401)

        def do_GET(self):
            if self.path == "/ca.crt":
                self._out((certs / "ca.crt").read_bytes())
            elif self._known():
                self._out({"name": "Kitchen", "time": 0})

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path.startswith("/api/device/talk"):
                if self._known():
                    S.sound.append(body)
                    S.new.append(self.path.endswith("?new=1"))
                    self._out(b"".join(S.frames))
            elif self.path == "/api/device/pair":
                S.waiting = dict(json.loads(body), nonce="ab" * 32)
                self._out({"id": "77", "nonce": S.waiting["nonce"]})
            else:
                mine = bytes.fromhex(json.loads(body)["nonce"])
                assert hashlib.sha256(mine).hexdigest() == S.waiting["commit"]
                S.code = bot_link.digits(ssl.PEM_cert_to_DER_cert((certs / "ca.crt").read_text()), mine, bytes.fromhex(S.waiting["nonce"]))
                self._out({"state": S.allow, "token": TOKEN} if S.allow == "allowed" else {"state": S.allow})

        def log_message(self, *a):
            pass
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    S.start = None

    def start(name="ca"):
        ctx.load_cert_chain(certs / (name + "-s.crt"), certs / (name + "-s.key"))
        S.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        S.srv.socket = ctx.wrap_socket(S.srv.socket, server_side=True)
        threading.Thread(target=S.srv.serve_forever, args=(0.02,), daemon=True).start()
        S.host = "127.0.0.1:%d" % S.srv.server_port
    S.start = staticmethod(start)
    S.srv = None
    S.new, S.sound = [], []
    yield S
    if S.srv:
        S.srv.shutdown()


@pytest.fixture(autouse=True)
def _fresh():
    def reset():
        bot._task = None
        bot.S.update(mode="idle", note="", level=0, question="", answer="", step="", spoken=None)
        bot.SEEN[0], bot.NEW[0], bot_audio.BUSY[0] = None, False, False
        bot_link.STATE.update(online=False, text="not paired", name="")
        bot_link.PAIR.update(state="", code="", text="")
        M5.Mic.sound, M5.Mic.on, M5.Speaker.on = b"", False, False
        tiles_bot._PENS[:] = []
        timers._reset()
    reset()
    yield
    reset()


def _ready(cfg, certs, host="127.0.0.1:1"):
    import base64
    der = ssl.PEM_cert_to_DER_cert((certs / "ca.crt").read_text())
    cfg["app"]["bot"].update(host=host, token=TOKEN, ca=base64.b64encode(der).decode())


async def _until(what, limit=6):
    for _ in range(int(limit / 0.02)):
        if what():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("not reached: {} {}".format(bot.S, bot_link.PAIR))


def _draw(cfg, d, full=False):
    d.raise_errors = True
    M5.Lcd.texts = []
    screens.draw_screen(d, "board1", cfg, full) if not full else screens.draw_all(d, "board1", cfg)
    return [t[0] if isinstance(t, tuple) else t for t in M5.Lcd.texts]


async def _show(cfg, d):
    """What main.animate does"""
    while True:
        for _ in app_live(d, cfg):
            pass
        await asyncio.sleep(0.03)


def app_live(d, cfg):
    import app_screens
    return app_screens.draw_live(d, "board1", cfg)


# ---- pairing ----
def test_pairing_and_api(demo, server, monkeypatch):
    cfg, saved = demo
    server.start()
    real = hal.sleep_ms
    monkeypatch.setattr(hal, "sleep_ms", lambda ms: real(min(ms, 20)))
    st, _, b = request("GET", "/api/bot", session_cookie())
    assert st == 200 and json.loads(b)["paired"] is False
    assert request("GET", "/api/bot")[0] in (302, 401)
    for bad in ({"host": "bot.local"}, {"host": "1.2.3.4:99999"}, {"host": 5000 * "1"}, {"volume": 101}, {"volume": True}, {"go_on": 1}, {"action": "x"}, {"action": "pair"}):
        assert request("POST", "/api/bot", session_cookie(), bad)[0] == 400, bad
    assert request("POST", "/api/bot", session_cookie(), {"host": server.host, "volume": 45, "go_on": False, "token": "evil", "ca": "evil"})[0] == 200
    assert cfg["app"]["bot"] == {"host": server.host, "token": "", "ca": "", "volume": 45, "go_on": False, "look": bot_theme.DEFAULT} and saved

    async def go():
        job = asyncio.create_task(bot_link.pair(app._save_now))
        await _until(lambda: bot_link.PAIR["state"] == "waiting")
        await _until(lambda: getattr(server, "code", None))
        assert bot_link.PAIR["code"] == server.code and len(server.code) == 6
        with pytest.raises(ValueError):
            app._bot_post({"host": "1.2.3.4"})
        server.allow = "allowed"
        await job
    asyncio.run(go())
    assert bot_link.PAIR["state"] == "done" and bot_link.paired() and bot_link.STATE["online"] and cfg["app"]["bot"]["token"] == TOKEN
    ca = cfg["app"]["bot"]["ca"]
    for path in ("/api/bot", "/api/config", "/api/app", "/api/data", "/api/status"):
        b = request("GET", path, session_cookie())[2]
        assert TOKEN.encode() not in b and ca[:40].encode() not in b, path
    # saving the whole settings keeps the pairing, another address ends it
    conf = json.loads(request("GET", "/api/config", session_cookie())[2])
    assert request("POST", "/api/config", session_cookie(), conf)[0] == 200 and bot_link.paired()
    conf["app"]["bot"].update(host="192.0.2.1:8450", token="stolen")
    assert request("POST", "/api/config", session_cookie(), conf)[0] == 200
    assert not bot_link.paired() and bot_link.conf()["token"] == "" and bot_link.conf()["ca"] == ""


def test_refused(demo, server, monkeypatch):
    cfg, _ = demo
    server.start()
    real = hal.sleep_ms
    monkeypatch.setattr(hal, "sleep_ms", lambda ms: real(min(ms, 20)))
    server.allow = "refused"
    cfg["app"]["bot"]["host"] = server.host
    asyncio.run(bot_link.pair(app._save_now))
    assert bot_link.PAIR["state"] == "failed" and bot_link.PAIR["text"] == "Refused" and not bot_link.paired()


def test_other_certificate_gets_nothing(demo, server, certs):
    cfg, _ = demo
    server.start("other")
    _ready(cfg, certs, server.host)
    assert asyncio.run(bot_link.check()) is False and "certificate" in bot_link.STATE["text"]
    with pytest.raises(OSError):
        asyncio.run(bot_link.talk([VOICE], False))
    assert not server.sound


# ---- conversation ----
def test_talk(demo, server, certs):
    cfg, _ = demo
    server.start()
    _setup(cfg, "bot", 4, 3)
    _ready(cfg, certs, server.host)
    d = disp.Display()
    d.raise_errors = True
    M5.Mic.sound = VOICE
    seen = set()

    async def go():
        assert await bot_link.check()
        assert "Touch me and speak" in _draw(cfg, d, True)
        asyncio.create_task(_show(cfg, d))
        assert screens.touch("board1", 400, 300, cfg)
        await _until(lambda: bot.S["mode"] == "listen")
        await asyncio.sleep(0.1)
        assert "Microphone on" in M5.Lcd.texts
        assert bot_audio.BUSY[0] and M5.Mic.on
        while bot.busy():
            seen.add(bot.S["mode"])
            await asyncio.sleep(0.01)
    asyncio.run(go())
    assert {"listen", "think", "speak"} <= seen and bot.S["mode"] == "idle"
    assert bot.S["question"] == "Wie heisst du?" and bot.S["answer"] == "Ich heisse Bot. Schönen Tag!"
    assert M5.Speaker.played == VOICE and M5.Speaker.gaps == 0 and not M5.Speaker.on and not M5.Mic.on and not bot_audio.BUSY[0]
    assert server.sound[0][:4] == b"RIFF" and struct.pack("<h", 3000) * 100 in server.sound[0] and server.new == [False]
    texts = _draw(cfg, d, True)
    assert any("Schonen Tag!" in t for t in texts) and "Microphone on" not in texts and "New chat" in texts
    assert screens.touch("board1", 1200, screens.TOP + 40, cfg) and bot.NEW[0] and not bot.S["answer"]


@pytest.mark.parametrize("why", ["page", "ring"])
def test_microphone_goes_off(demo, certs, monkeypatch, why):
    """Nobody sees the sign any more: another page, or the picture of a timer"""
    cfg, _ = demo
    _setup(cfg, "bot", 2, 2)
    _ready(cfg, certs)
    monkeypatch.setattr(bot, "HIDDEN_MS", 700)
    d = disp.Display()
    tones = []
    monkeypatch.setattr(hal, "beep", lambda *a: tones.append(M5.Mic.on))

    async def go():
        _draw(cfg, d, True)
        show = asyncio.create_task(_show(cfg, d))
        bot.touch()
        await _until(lambda: M5.Mic.on)
        await asyncio.sleep(0.8)
        assert M5.Mic.on
        if why == "page":
            show.cancel()
        else:
            timers.start("t:Tea", "Tea", 0, "")
            timers.tick(cfg)
            assert not tones or tones == [False]
        await _until(lambda: not M5.Mic.on and not bot.busy(), 2)
        if why == "ring":
            timers.tick(cfg)
            assert tones == [False]
        show.cancel()
    asyncio.run(go())
    assert bot.S["mode"] == "idle"


def test_errors(demo, server, certs):
    cfg, _ = demo
    _setup(cfg, "bot", 2, 2)
    bot.touch()
    assert bot.S["mode"] == "error" and "AI-Bot" in bot.S["note"]
    server.start()
    server.known = False
    _ready(cfg, certs, server.host)
    M5.Mic.sound = VOICE
    bot.S["mode"] = "idle"

    async def go():
        bot.SEEN[0] = hal.ticks_ms() + 60000
        bot.touch()
        await _until(lambda: bot.S["mode"] == "error", 8)
    asyncio.run(go())
    assert bot.S["note"] == "This device is not paired any more" and not M5.Mic.on
    assert asyncio.run(bot_link.check()) is False and bot_link.STATE["text"] == "not paired"


def test_sound_of_the_test_button_waits(demo):
    bot_audio.BUSY[0] = True
    assert request("POST", "/api/timers", session_cookie(), {"volume": 50})[0] == 409


# ---- tile ----
LONG = "Das ist eine lange Antwort über Gebäude und Geräte im Haus. " * 25


@pytest.mark.parametrize("w,h", sorted(set(SIZES) | {(4, 1), (1, 3), (3, 3), (2, 3)}))
def test_tile(demo, certs, w, h):
    cfg, _ = demo
    _setup(cfg, "bot", w, h)
    d = disp.Display()
    x0, y0, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
    M5.Lcd.fillScreen(0)
    assert "Set up: page AI-Bot" in _draw(cfg, d, True)
    bot_link.PAIR.update(state="waiting", code="012345")
    assert "Number 012 345" in _draw(cfg, d)
    _ready(cfg, certs)
    bot_link.STATE.update(online=True, text="connected")
    assert "Touch me and speak" in _draw(cfg, d)
    for name in bot_theme.ORDER:
        cfg["app"]["bot"]["look"]["figure"] = name
        for mode, kw in (("listen", {"level": 700, "question": "", "answer": ""}), ("think", {"question": "Wie groß?", "step": "Searching the network ..."}),
                         ("speak", {"answer": "Größe 5.", "step": ""}), ("speak", {"answer": LONG, "spoken": hal.ticks_ms() - 60000}), ("idle", {"note": ""}), ("error", {"note": "Oh"})):
            bot._set(mode=mode, **kw)
            texts = _draw(cfg, d)
            assert ("Microphone on" in texts) == (mode == "listen"), (name, mode, texts)
            assert not _draw(cfg, d) or bot.S["spoken"] is not None, "drawn again without a change"
        bot._set(mode="idle", note="", spoken=None)
    # nothing outside of the tile
    pix = M5.Lcd.pix

    def black(x, y):
        i = (y * 1280 + x) * 3
        return not any(pix[i:i + 3])
    assert all(black(x, y0 - 3) and (y0 + bh + 3 >= 636 or black(x, y0 + bh + 3)) for x in range(0, 1280, 7))
    assert x0 + bw + 4 >= 1280 or all(black(x0 + bw + 4, y) for y in range(y0, y0 + bh, 5))
    st = tiles._ST["tiles"][0]
    bot._set(mode="idle", answer=LONG, spoken=None)
    before = _draw(cfg, d, True)
    if st and tiles._ST["tiles"][0]["lay"]["bubble"]:
        bx, by, ww, hh = tiles._ST["tiles"][0]["lay"]["bubble"]
        assert bw < 1000 or tiles._ST["tiles"][0]["more"] or h == 3
        if tiles._ST["tiles"][0]["more"]:
            assert screens.touch("board1", bx + ww // 2, by + hh // 2, cfg)
            after = _draw(cfg, d)
            assert after and after != before and not bot.busy()


def test_layout_stays_inside():
    for w in range(1, 5):
        for h in range(1, 4):
            bx = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, 64)
            for text in (False, True):
                lay = tiles_bot.layout(bx, text)
                cx, cy, s = lay["fig"]
                hw, hh = bot_face.HALF_W * s, bot_face.HALF_H * s
                top = bx[1] + (48 if lay["title"] else 0)
                assert bx[0] <= cx - hw and cx + hw <= bx[0] + bx[2] and top <= cy - hh and cy + hh <= bx[1] + bx[3], (w, h, text)
                lx, ly, lw = lay["label"]
                assert bx[0] <= lx and lx + lw <= bx[0] + bx[2] and ly + 28 <= bx[1] + bx[3]
                assert lay["side"] and not lay["title"] or cy + hh <= ly + 5
                if lay["bubble"]:
                    x, y, ww, hh2 = lay["bubble"]
                    assert hh2 >= 2 * tiles_bot.PAD + 2 * 30 and ww >= 200 and x + ww <= bx[0] + bx[2] and y + hh2 <= bx[1] + bx[3], (w, h, text, lay)
                    assert x >= cx + hw or y >= ly + 28


def test_options_and_text(demo):
    e = [t for t in tiles.catalog() if t["type"] == "bot"][0]
    assert e["title"] == "AI-Bot" and not e["opts"] and set(bot_theme.ORDER) == set(bot_theme.FIGURES) == set(bot_figures.FIGURES) | {"robot"}
    assert bot_text.shown("Größe 5 € – ok 😀") == "Grösse 5 EUR - ok :D" and bot_text.ascii_of("Grösse") == "Grosse"
    assert "\u202e" not in bot_text.clean("a\u202eb")
    assert os.path.exists(os.path.join(os.path.dirname(__file__), "..", "..", "web", "bot.html"))


def test_look():
    std = bot_theme.DEFAULT
    for bad in ({"figure": "dragon"}, {"preset": "pink"}, {"eyes": "red"}, {"eyes": 5}, {"eyes": None}, {"eyes": "#12"}, []):
        with pytest.raises(ValueError):
            bot_theme.check(bad, std)
    a = bot_theme.check({"figure": "cat", "skin": "#aabbcc", "eyes": "#123456", "other": 1}, std)
    assert (a["figure"], a["skin"], a["eyes"], a["preset"]) == ("cat", "#AABBCC", "#123456", "display") and set(a) == set(std)
    b = bot_theme.check({"figure": "man"}, a)                 # another figure has its own colours, the light stays
    assert b["skin"] == "" and b["eyes"] == "#123456"
    assert bot_theme.check({}, a) == a and std["figure"] == "robot"
    with pytest.raises(ValueError):
        bot_link.check_settings({"look": {"figure": "dragon"}}, app.DEFAULT_CONFIG["bot"])
    for p in bot_theme.PRESETS:                               # every scheme can be read, also on odd backgrounds
        for bg in ("", "#808080", "#FFFF00"):
            bot_theme.apply(bot_theme.check({"preset": p, "background": bg}, std))
            C = bot_theme.C
            assert disp.contrast(C.BUBBLE_INK, C.BUBBLE) >= 4.5 and disp.contrast(C.MINE_INK, C.MINE) >= 4.5
            assert bg or min(disp.contrast(v, C.BG) for v in list(C.LABEL.values()) + [C.ACCENT, C.WARN]) >= 3.5, p
    bot_theme.apply(std)


def test_look_of_the_tile(demo, certs):
    """Colours of the bot do not depend on those of the display, and a change builds only this tile again"""
    cfg, _ = demo
    _setup(cfg, "bot", 2, 2)
    _ready(cfg, certs)
    d = disp.Display()
    x, y, w, h = tiles.box({"x": 0, "y": 0, "w": 2, "h": 2}, screens.TOP)

    def at(px, py):
        i = (py * 1280 + px) * 3
        return tuple(M5.Lcd.pix[i:i + 3])
    bot._set(mode="idle", answer="Hello", question="", note="", spoken=None)
    try:
        cfg["app"]["bot"]["look"] = bot_theme.check({"background": "#102030", "bubble": "#405060"}, bot_theme.DEFAULT)
        for scheme in ("standard", "light"):
            disp.set_theme({"preset": scheme})
            _draw(cfg, d, True)
            assert at(x + 30, y + 6) == at(x + 4, y + h // 2) == (0x10, 0x20, 0x30), scheme
            bx, by, bw, bh = tiles._ST["tiles"][0]["lay"]["bubble"]
            assert any(at(px, py) == (0x40, 0x50, 0x60) for px in range(bx, bx + bw, 9) for py in range(by, by + bh, 9))
        cfg["app"]["bot"]["look"] = bot_theme.check({"preset": "night"}, bot_theme.DEFAULT)
        assert "Hello" in _draw(cfg, d)                       # without drawing the whole page
        c = bot_theme.C.BG
        assert at(x + 30, y + 6) == at(x + 4, y + h // 2) == (c >> 16, c >> 8 & 255, c & 255) != (0x10, 0x20, 0x30)
        assert not _draw(cfg, d)
        bot._set(mode="listen", level=100)                    # the sign stays red
        assert "Microphone on" in _draw(cfg, d)
        r = tiles_bot.RED
        assert any(at(px, py) == (r >> 16, r >> 8 & 255, r & 255) for px in range(x, x + w, 5) for py in range(y, y + h, 5))
    finally:
        disp.set_theme({"preset": "standard"})
        bot._set(mode="idle", answer="", level=0)


def _pixels(bx):
    x, y, w, h = bx
    return [bytes(M5.Lcd.pix[((yy * 1280 + x) * 3):((yy * 1280 + x + w) * 3)]) for yy in range(y, y + h)]


@pytest.mark.parametrize("w,h", [(1, 1), (2, 1), (1, 2), (2, 2)])
def test_nothing_remains(demo, certs, w, h, monkeypatch):
    """After every change the tile looks as if it had been drawn from the beginning"""
    cfg, _ = demo
    _setup(cfg, "bot", w, h)
    _ready(cfg, certs)
    bot_link.STATE.update(online=True, text="connected")
    monkeypatch.setattr(hal, "ticks_ms", lambda: 2700)
    d, bx = disp.Display(), tiles.box({"x": 0, "y": 0, "w": w, "h": h}, screens.TOP)
    none = {"question": "", "answer": "", "step": "", "note": "", "spoken": None, "level": 0}
    states = [dict(none, mode="idle"), dict(none, mode="listen"), dict(none, mode="think", question="How big?", step="Searching the network ..."), dict(none, mode="speak", answer="Yes."),
              dict(none, mode="listen"), dict(none, mode="idle", answer=LONG, note="Touch to go on"), dict(none, mode="error", question="How big?", note="The server cannot be reached"),
              dict(none, mode="idle")]
    bot._set(**states[0])
    _draw(cfg, d, True)
    for s in states:
        bot._set(**s)
        _draw(cfg, d)
        changed = _pixels(bx)
        _draw(cfg, d, True)
        assert changed == _pixels(bx), s
    bot._set(**states[0])


def test_look_api(demo):
    cfg, saved = demo
    assert request("GET", "/api/bot/look")[0] in (302, 401) and request("GET", "/api/bot/figures")[0] in (302, 401)
    n = len(saved)
    st, _, b = request("POST", "/api/bot", session_cookie(), {"look": {"figure": "cat", "eyes": "#010203"}, "try": True})
    b = json.loads(b)
    assert st == 200 and b["look"]["figure"] == "cat" and b["colors"]["eyes"] == "#010203" and len(saved) == n, "a try is not saved"
    assert request("POST", "/api/bot", session_cookie(), {"look": {"preset": "pink"}})[0] == 400 and cfg["app"]["bot"]["look"]["figure"] == "cat"
    assert request("POST", "/api/bot", session_cookie(), {"look": {"figure": "man"}})[0] == 200 and len(saved) == n + 1
    st, _, b = request("GET", "/api/bot/figures", session_cookie())
    assert st == 200 and list(json.loads(b)) == ["man"] and len(json.loads(b)["man"]) > 12
    assert set(json.loads(request("GET", "/api/bot/figures?all=1", session_cookie())[2])) == set(bot_theme.ORDER)
    d = json.loads(request("GET", "/api/bot/look", session_cookie())[2])
    assert set(d["presets"]) == set(bot_theme.PRESETS) and set(d["colors"]) == set(bot_theme.ROLES) and "token" not in d


def test_figure_of_the_tile_is_taken_over():
    def saved(**bot):
        return {"app": {"bot": dict({"host": ""}, **bot), "boards": [{"tiles": [{"type": "clock"}, {"type": "bot", "opt": {"figure": "cat"}}]}]}}
    s = saved()
    app.migrate(s)
    assert s["app"]["bot"]["look"]["figure"] == "cat"
    s = saved(look={"figure": "man"})
    app.migrate(s)
    assert s["app"]["bot"]["look"]["figure"] == "man"
    for odd in ({}, {"app": None}, {"app": {"bot": {}}}):
        app.migrate(odd)


def test_cable_goes_first(demo, server, certs, monkeypatch):
    """Cable and WiFi are both there: the connection comes from the address of the cable; without an answer there the WiFi is tried"""
    import eth
    import live_state
    cfg, _ = demo
    server.start()
    _ready(cfg, certs, server.host)
    used, real = [], bot_link.Connection._connect

    async def note(self, address, own):
        r = await real(self, address, own)
        used.append((own, r, self.s.getsockname()[0] if r else None))
        return r
    monkeypatch.setattr(bot_link.Connection, "_connect", note)
    monkeypatch.setitem(live_state.STATE, "net", {"sta_ok": True})
    for lan, want in (("127.0.0.2", [("127.0.0.2", True, "127.0.0.2")]), ("192.0.2.77", [("192.0.2.77", False, None), (None, True, "127.0.0.1")]), (None, [(None, True, "127.0.0.1")])):
        monkeypatch.setitem(eth._state, "ip", lan)
        used.clear()
        assert asyncio.run(bot_link.check()) and used == want, used
    live_state.STATE["net"]["sta_ok"] = False
    monkeypatch.setitem(eth._state, "ip", "127.0.0.2")
    assert bot_link.ways() == (None,)
