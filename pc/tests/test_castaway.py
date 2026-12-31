"""Tile Castaway: every scene in every size, the order of the story, touch."""
import random

import display as disp
import hal
import island
import M5
import ntp_clock
import pytest
import tiles
import tiles_fun
from island_art import Pen

CFG = {"general": {"utc_offset": 1}, "display": {}}


@pytest.fixture
def clock(monkeypatch):
    t = [1000]
    monkeypatch.setattr(hal, "ticks_ms", lambda: t[0])
    monkeypatch.setattr(ntp_clock, "is_synced", lambda: True)
    monkeypatch.setattr(ntp_clock, "local_time", lambda cfg: ((2027, 1, 1, 12, 0, 0, 4, 1), False))
    monkeypatch.setattr(tiles_fun, "SHOW", island.Show())
    monkeypatch.setattr(tiles_fun, "SHIFT", [0])
    random.seed(1)
    return t


def _draw(w, h, st, pace="day"):
    d = disp.Display()
    d.raise_errors = True
    M5.Lcd.texts[:] = []
    for _ in tiles_fun.draw_castaway(d, tiles.box({"x": 0, "y": 0, "w": w, "h": h}, 64), {"pace": pace}, CFG, st):
        pass
    return " ".join(M5.Lcd.texts)


@pytest.mark.parametrize("night", (False, True))
def test_every_scene(night):
    q = island.Q()
    for name, (f, seconds, a, b, text) in island.SCENES.items():
        assert 8 <= seconds <= 20 and 0 < len(text) < 45 and text.isascii()
        pictures = set()
        for n in (0, 1, 2, 3):
            q.n = n
            for i in range(seconds * 4):
                p = Pen([], 300, 0, 1.5, night)
                p.top, q.left, q.back = -5, 200, False
                f(p, i / 4, q)
                assert all(isinstance(v, int) for e in p.out for v in e[:5]) and len(p.out) < 260, name
                pictures.add(str(p.out))
        assert len(pictures) > 3, name


@pytest.mark.parametrize("w,h", [(w, h) for w in range(1, 5) for h in range(1, 4)])
def test_sizes(clock, w, h):
    st = {}
    M5.Lcd.fillScreen(0)
    text = _draw(w, h, st)
    assert ("Day 1" in text) == (w > 1 or h > 1)
    x, y, bw, bh = tiles.box({"x": 0, "y": 0, "w": w, "h": h}, 64)
    pix = M5.Lcd.pix

    def black(xx, yy):
        i = (yy * 1280 + xx) * 3
        return not any(pix[i:i + 3])
    assert all(black(xx, y + 2) and black(xx, y + bh - 2) for xx in range(x, x + bw, 5)) and all(black(x + 2, yy) for yy in range(y, y + bh, 5))
    clock[0] += 1500
    _draw(w, h, st)
    assert not black(x + bw // 2, y + bh // 3)
    assert tiles_fun._CANVAS[1] * tiles_fun._CANVAS[2] <= tiles_fun.PIXELS + 1300


def test_only_what_changes(clock):
    st = {}
    _draw(2, 2, st)
    before = M5.Lcd.pushes
    _draw(2, 2, st)
    assert M5.Lcd.pushes == before
    clock[0] += 100
    _draw(2, 2, st)
    assert 0 < M5.Lcd.pushes - before <= len(st["stripes"])


def test_story():
    """All days: the scene of the day comes soon and again and again, he walks to the places, everything is seen"""
    seen, walked = set(), 0
    for day in range(1, 12):
        s, now, own = island.Show(), 0, []
        s.set_day(day, now)
        while now < 1500000:
            name, t, walk = s.tick(now)
            walked += walk is not None
            assert 0 <= t <= island.SCENES[name][1]
            if not own or own[-1] != name:
                own.append(name)
            now += 500
        story = "day%d" % day
        assert story in own[:3] and own.count(story) >= 3 and not any(n[:3] == "day" and n != story for n in own)
        assert set(own) <= {"adrift", story} if day == 9 else set(own) <= {"office", story} if day == 10 else len(own) > 20
        assert ("building" in own) <= (day < 7)
        seen |= set(own)
    assert seen == set(island.SCENES) and walked > 100
    s = island.Show()                                        # nobody has looked for an hour: it goes on where it was
    s.set_day(3, 0)
    s.tick(1500)
    name = s.name
    assert s.tick(3601500)[:2] == (name, 1.5)


def test_days_and_holidays():
    at = tiles_fun.story_day
    assert [at((2027, 1, d, 5, 0), "day") for d in (1, 2, 11, 12)] == [0, 1, 10, 0]
    assert at((2027, 3, 1, 0, 0), "day") == (at((2027, 2, 28, 0, 0), "day") + 1) % 11 and at((2028, 3, 1, 0, 0), "day") == (at((2028, 2, 28, 0, 0), "day") + 2) % 11
    assert at((2027, 5, 5, 8, 59), "hour") == (at((2027, 5, 5, 9, 0), "hour") - 1) % 11 and at((2027, 5, 5, 8, 9), "fast") == (at((2027, 5, 5, 8, 10), "fast") - 1) % 11
    h = island.holiday
    assert (h(1, 1), h(12, 31), h(12, 24), h(10, 31), h(3, 17), h(7, 1)) == ("newyear", "newyear", "christmas", "halloween", "clover", "")
    for name in ("newyear", "christmas", "halloween", "clover"):
        p, plain = Pen([], 300, 0, 1.5), Pen([], 300, 0, 1.5)
        island.art.island(p, 0, name)
        island.art.island(plain, 0, "")
        assert len(p.out) > len(plain.out)


def test_touch(clock):
    st = {}
    assert not tiles_fun.touch_castaway(100, 100, CFG, st)
    _draw(2, 2, st)
    t0 = tiles_fun.SHOW.t0
    clock[0] += 1000
    assert tiles_fun.touch_castaway(100, 100, CFG, st) and tiles_fun.SHOW.t0 == t0 + 1000
    assert tiles_fun.touch_castaway(100, st["box"] + 5, CFG, st)
    assert "Day 2" in _draw(2, 2, st)
    for _ in range(10):
        tiles_fun.touch_castaway(100, st["box"] + 5, CFG, st)
    assert "Day 1" in _draw(2, 2, st)


def test_never_black():
    """From one scene to the next without a fade, and he does not jump over the island"""
    for day in (2, 8, 9, 11):
        s, q, now = island.Show(), island.Q(), 0
        s.set_day(day, 0)
        while now < 200000:
            p = Pen([], 300, 0, 1.5)
            p.top, q.night = 0, False
            for _ in island.picture(p, s, now, q):
                pass
            assert not [e for e in p.out if e[2] == 1 and e[-1] == 0]
            now += 400
    s = island.Show()
    s.set_day(2, 0)
    for name, (_, _, a, b, _) in island.SCENES.items():
        if a is not None:
            s.x, s.queue = a + 30, [name]
            s.next(0, False)
            assert s.walk and s.walk[1] == a, name


def test_type():
    e = [t for t in tiles.catalog() if t["type"] == "castaway"][0]
    assert e["opts"] == {"pace": "day"} and set(e["choices"]["pace"]) == {"day", "hour", "fast"}
