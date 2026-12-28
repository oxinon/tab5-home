"""Dashboards and tiles: grid, check of the settings, API, drawing (only changes), errors per tile."""
import json

import pytest

import M5
import app
import app_screens
import config_store
import display as disp
import ntp_clock
import screens
import tiles
from conftest import session_cookie
from helpers import request


def clock(x=0, y=0, w=1, h=1, **opt):
    return {"type": "clock", "x": x, "y": y, "w": w, "h": h, "opt": opt}


@pytest.fixture
def now(monkeypatch):
    """Fixed time -> (time as a list, [set?]); both can be changed in the test."""
    t = [2026, 9, 30, 12, 34, 56, 2]                    # Wednesday
    synced = [True]
    monkeypatch.setattr(ntp_clock, "local_time", lambda cfg=None: (tuple(t) + (0,), False))
    monkeypatch.setattr(ntp_clock, "is_synced", lambda: synced[0])
    return t, synced


def _draw(d, name, cfg, full=True):
    M5.Lcd.texts = []
    screens.draw_screen(d, name, cfg, full)
    return list(M5.Lcd.texts)


def _display():
    d = disp.Display()
    d.raise_errors = True
    return d


def test_grid_fits_between_bars():
    for x in range(tiles.COLS):
        for y in range(tiles.ROWS):
            bx, by, w, h = tiles.box(clock(x, y), screens.TOP)
            assert bx >= 0 and bx + w <= screens.W and by >= screens.TOP and by + h <= screens.NAV_Y
    a, b = tiles.box(clock(0, 0, 2, 3), 0), tiles.box(clock(2, 0), 0)
    assert a[0] + a[2] + tiles.GAP == b[0]
    assert tiles.box(clock(0, 0, 4, 3), 0)[2:] == (4 * tiles.CELL_W + 36, 3 * tiles.CELL_H + 24)


@pytest.mark.parametrize("boards,part", [
    ([], "1-6"), (None, "1-6"), ([{"tiles": []}] * 7, "1-6"), (["x"], "object"), ([{"tiles": "x"}], "object"),
    ([{"tiles": [{"type": "nope", "x": 0, "y": 0, "w": 1, "h": 1}]}], "unknown"),
    ([{"tiles": [clock(3, 0, 2, 1)]}], "fit"), ([{"tiles": [clock(0, 2, 1, 2)]}], "fit"),
    ([{"tiles": [clock(0, 0, 2, 2), clock(1, 1)]}], "overlaps"),
    ([{"tiles": [clock(-1)]}], "x must"), ([{"tiles": [clock("0")]}], "x must"), ([{"tiles": [clock(True)]}], "x must"),
    ([{"tiles": [clock(w=0)]}], "w must"), ([{"tiles": [clock(seconds="yes")]}], "wrong type"),
])
def test_bad_boards_are_rejected(boards, part):
    with pytest.raises(ValueError) as e:
        tiles.check_boards(boards)
    assert part in str(e.value)


def test_boards_are_cleaned():
    out = tiles.check_boards([{"name": "  Wohnzimmer unten  ", "x": 1, "tiles": [dict(clock(junk=1), foo=2)]}, {}])
    assert out[0]["name"] == "Wohnzimmer u" and out[1] == {"name": "Home 2", "tiles": []}
    assert out[0]["tiles"] == [clock(seconds=True)]


def test_api_saves_and_navigation_follows(demo):
    cfg, saved = demo
    ck = session_cookie()
    screens.REDRAW[0] = False
    boards = [{"name": "Küche", "tiles": [clock(1, 1, 2, 2, seconds=False)]}, {"name": "Büro", "tiles": []}]
    st, _, body = request("POST", "/api/app", ck, {"boards": boards})
    assert st == 200 and json.loads(body)["boards"] == boards and saved
    assert screens.active_screens() == ["clock", "board1", "board2", "system"] and screens.REDRAW[0]
    assert screens.title("board1") == "Kueche"                          # font on the device: ASCII only
    assert config_store.load_config()["app"]["boards"] == boards
    d = json.loads(request("GET", "/api/app", ck)[2])
    assert d["boards"] == boards and d["grid"]["cols"] == 4 and {t["type"] for t in d["types"]} == set(tiles.TYPES)
    st = json.loads(request("GET", "/api/status", ck)[2])
    assert st["screen_titles"]["board2"] == "Buero"
    st, _, body = request("POST", "/api/app", ck, {"boards": [{"tiles": [clock(4)]}]})
    assert st == 400 and "x must" in json.loads(body)["msg"] and app.BOARDS == boards
    screens.REDRAW[0] = False


def test_failed_save_changes_nothing(demo, monkeypatch):
    before = json.dumps(app.BOARDS)
    monkeypatch.setattr(app, "_save_now", lambda: (_ for _ in ()).throw(OSError(28)))
    st, _, body = request("POST", "/api/app", session_cookie(), {"boards": [{"name": "x", "tiles": []}]})
    assert st == 500 and json.dumps(app.BOARDS) == before and json.dumps(app.CFG["app"]["boards"]) == before


def test_broken_config_file_falls_back(demo):
    cfg, _ = demo
    cfg["app"]["boards"] = [{"name": "x", "tiles": [clock(9)]}]
    app.apply_config(cfg)
    assert app.BOARDS == tiles.check_boards(app.DEFAULT_CONFIG["boards"])


@pytest.mark.parametrize("w,h,day", [(1, 1, "Wed,"), (2, 1, "Wednesday,"), (2, 2, "Wednesday,"), (4, 3, "Wednesday,")])
def test_clock_stays_inside_its_tile(demo, now, w, h, day, monkeypatch):
    cfg, _ = demo
    cfg["app"]["boards"] = [{"name": "A", "tiles": [clock(0, 0, w, h)]}]
    app.apply_config(cfg)
    d = _display()
    bx, by, bw, bh = tiles.box(clock(0, 0, w, h), screens.TOP)
    rects = []
    orig = d.clear_rect
    monkeypatch.setattr(d, "clear_rect", lambda x, y, rw, rh, c=disp.BLACK: (rects.append((x, y, rw, rh, c)), orig(x, y, rw, rh, c)))
    tx = _draw(d, "board1", cfg)
    assert any(t == day + " 30.09.2026" for t in tx) and tx.count(":") == 2
    own = [r for r in rects if r[4] == tiles.gfx.CARD]
    assert own and all(r[0] >= bx and r[1] >= by and r[0] + r[2] <= bx + bw and r[1] + r[3] <= by + bh for r in own)


def test_clock_redraws_only_changes(demo, now):
    cfg, _ = demo
    t, synced = now
    d = _display()
    _draw(d, "board1", cfg)
    assert _draw(d, "board1", cfg, False) == []
    t[5] = 57
    assert _draw(d, "board1", cfg, False) == [":", "5", "7"]
    t[4], t[5] = 35, 0
    assert _draw(d, "board1", cfg, False) == ["5", ":", "0", "0"]      # minute: one digit, then the seconds
    synced[0] = False
    tx = _draw(d, "board1", cfg, False)
    assert "Time not set" in tx and "3" not in tx                       # no invented time
    synced[0] = True
    assert "Wednesday, 30.09.2026" in _draw(d, "board1", cfg, False)


def test_clock_12_hours(demo, now):
    cfg, _ = demo
    now[0][3] = 15
    cfg["general"]["hour24"] = False
    tx = _draw(_display(), "board1", cfg)
    assert tx[:2] == ["0", "3"]
    assert any(x.startswith("PM  Wednesday") for x in tx)


def test_seconds_control_the_refresh(demo):
    cfg, _ = demo
    assert screens.shows_seconds("board1", cfg) and screens.shows_seconds("clock", cfg)
    assert not screens.shows_seconds("system", cfg)
    cfg["app"]["boards"] = [{"name": "A", "tiles": [clock(seconds=False)]}]
    app.apply_config(cfg)
    assert not screens.shows_seconds("board1", cfg)


def test_error_stays_in_its_tile(demo, monkeypatch):
    cfg, _ = demo

    def broken(*a):
        raise ValueError("kaputt")
        yield

    monkeypatch.setitem(tiles.TYPES, "bad", {"title": "Bad", "draw": broken, "opts": {}})
    cfg["app"]["boards"] = [{"name": "A", "tiles": [dict(clock(), type="bad"), clock(1)]}]
    app.apply_config(cfg)
    d = disp.Display()
    tx = _draw(d, "board1", cfg)
    assert "Tile error: bad" in tx and "kaputt" in tx and ":" in tx
    assert "Tile error: bad" not in _draw(d, "board1", cfg, False)       # not again every 2 s


def test_empty_board_and_removed_page(demo):
    cfg, _ = demo
    cfg["app"]["boards"] = [{"name": "A", "tiles": []}]
    app.apply_config(cfg)
    d = _display()
    assert "No tiles on this dashboard yet" in _draw(d, "board1", cfg)
    assert _draw(d, "board4", cfg) == []                                # the page does not exist any more
    assert app_screens.ORDER == ["board1"]


def test_six_boards_in_the_navigation(demo):
    cfg, _ = demo
    cfg["app"]["boards"] = [{"name": "Seite Nr. %d" % i, "tiles": [{"type": "clock", "x": 0, "y": 0, "w": 1, "h": 1}]} for i in range(6)]
    app.apply_config(cfg)
    tabs = screens._tabs()
    assert [n for n, _ in tabs] == ["clock"] + ["board%d" % i for i in range(1, 7)] + ["system"]
    for n, (x, y, w, h) in tabs:
        assert w >= 140 and x >= 0 and x + w <= 1280 and screens.nav_hit(x + w // 2, y + h // 2) == n
    d = disp.Display()
    d.raise_errors = True
    screens.draw_all(d, "board6", cfg)
