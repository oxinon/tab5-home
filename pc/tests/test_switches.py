"""Tile switches: M5Stack Atom with two relays, against an imitated board over real HTTP."""
import asyncio
import http.server
import json
import threading

import pytest

import atom_switch as at
import display as disp
import screens
import tiles
from conftest import session_cookie
from helpers import request
from test_online import SIZES
from test_touch_tiles import _draw, _fresh, _setup  # noqa: F401


@pytest.fixture
def board():
    class S:
        on = [False, False]
        posts = []
        mode = ""                    # "refuse" = error, nothing switched; "lost" = switched, but the answer is an error
    S.on, S.posts = [False, False], []

    class H(http.server.BaseHTTPRequestHandler):
        def _send(self, o, code=200):
            b = json.dumps(o).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _state(self, code=200):
            self._send({"relay1_state": S.on[0], "relay2_state": S.on[1], "name": "atom"}, code)

        def do_GET(self):
            self._state() if self.path == "/api/status" else self._send({}, 404)

        def do_POST(self):
            S.posts.append(self.path)
            if S.mode != "refuse":
                S.on[int(self.path[-1]) - 1] ^= True
            self._state(500 if S.mode else 200)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
    S.host = "127.0.0.1:%d" % srv.server_port
    yield S
    srv.shutdown()


def _cfg(demo, board, w=1, h=1):
    cfg, _ = demo
    _setup(cfg, "switches", w, h, atom=[{"host": board.host, "names": ["Lampe", "Drucker"]}])
    asyncio.run(at.fetch(board.host))
    return cfg


def test_settings(demo):
    ck = session_cookie()
    st, _, body = request("POST", "/api/app", ck, {"atom": [{"host": "http://192.168.1.22/", "names": [" Lampe ", ""]}, {"host": "b:81"}]})
    want = [{"host": "192.168.1.22:80", "names": ["Lampe", ""]}, {"host": "b:81", "names": ["Relay 1", "Relay 2"]}]
    assert st == 200 and json.loads(body)["atom"] == want
    assert json.loads(request("GET", "/api/app", ck)[2])["atom"] == want
    sw = json.loads(request("GET", "/api/server", ck)[2])["switches"]
    assert [e["data"] for e in sw] == [[None, None]] * 2
    assert [r[0] for r in at.relays(demo[0])] == ["Lampe", "Relay 1", "Relay 2"]
    for bad in ("x", ["x"], [{"names": ["a", "b"]}], [{"host": "a", "names": ["a"]}], [{"host": "a", "names": "ab"}], [{"host": "a"}, {"host": "a:80"}],
                [{"host": "a%d" % i} for i in range(3)], [{"host": "https://a"}]):
        assert request("POST", "/api/app", ck, {"atom": bad})[0] == 400, bad


def test_parse():
    assert at.parse({"relay1_state": True, "relay2_state": 0}) == [True, False]
    for bad in ([], {}, None, {"relay1_state": True}, {"relay1_state": "on", "relay2_state": "off"}):
        with pytest.raises(ValueError):
            at.parse(bad)


@pytest.mark.parametrize("w,h", SIZES)
def test_switch(demo, board, w, h):
    cfg, _ = demo
    _setup(cfg, "switches", w, h, atom=[])
    d = disp.Display()
    assert "No switch set" in " ".join(_draw(cfg, d, True))
    _setup(cfg, "switches", w, h, atom=[{"host": board.host, "names": ["Lampe", "Drucker"]}])
    t = _draw(cfg, d, True)
    hits = tiles._ST["tiles"][0]["hits"]

    def tap(i):
        x, y, ww, hh = hits[i][:4]
        assert ww >= 54 and hh >= 54
        return screens.touch("board1", x + ww // 2, y + hh // 2, cfg)
    assert t.count("--") == 2 and not tap(0)                                     # state unknown: do not switch
    asyncio.run(at.fetch(board.host))
    assert _draw(cfg, d).count("OFF") == 2 and _draw(cfg, d) == []
    assert not screens.touch("board1", 60, hits[0][1] + 20, cfg)                 # on the name: nothing
    assert tap(1) and not board.posts and _draw(cfg, d) == ["ON"]
    screens.REFRESH_AT[0] = None
    asyncio.run(at.send(board.host, 2))
    assert board.posts == ["/api/toggle/2"] and board.on == [False, True] and not at.COMMANDS and screens.REFRESH_AT[0] is not None


def test_never_changes_over_twice(demo, board):
    cfg = _cfg(demo, board)
    at.command(cfg, board.host, 1)
    board.on[0] = True                                                           # button on the board in the meantime
    asyncio.run(at.send(board.host, 1))
    assert not board.posts and board.on[0] and not at.view(board.host, 1)["failed"]
    board.mode = "lost"
    at.command(cfg, board.host, 1)
    asyncio.run(at.send(board.host, 1))                                          # switched although the answer was an error
    assert len(board.posts) == 1 and not board.on[0] and not at.view(board.host, 1)["failed"]


def test_failures(demo, board):
    cfg = _cfg(demo, board)
    board.mode = "refuse"
    at.command(cfg, board.host, 1)
    asyncio.run(at.send(board.host, 1))
    v = at.view(board.host, 1)
    assert v["failed"] and v["data"] is False and not at.COMMANDS and len(board.posts) == 1

    async def dead(*a):
        raise OSError(110)
    at.command(cfg, board.host, 2)
    asyncio.run(at.send(board.host, 2, fetcher=dead))                            # not reachable: nothing is sent, not later either
    assert len(board.posts) == 1 and at.view(board.host, 2)["failed"] and not at.COMMANDS
    assert at.view(board.host, 2)["kind"] == "stale"


def test_tap_while_sending(demo, board):
    cfg = _cfg(demo, board)
    at.command(cfg, board.host, 1)

    async def post(h, path, body, *a):
        at.command(cfg, h, 1)
        return await at.homeserver.post_bytes(h, path, body)
    asyncio.run(at.send(board.host, 1, post))
    assert at.COMMANDS == {(board.host, 1): False}
    asyncio.run(at.send(board.host, 1))
    assert board.on == [False, False] and not at.COMMANDS and len(board.posts) == 2
