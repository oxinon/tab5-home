"""Split clock page: logo + time on the left, AI light + AI text or the state of the device on the right."""
import asyncio

import pytest

import ai_widget
import display as disp
import hal
import M5
import screens
import webserver


@pytest.fixture(autouse=True)
def _fresh_ai_state():
    ai_widget.STATE.update(url="", ok=None, data=None, error="", mono=None)
    yield
    ai_widget.STATE.update(url="", ok=None, data=None, error="", mono=None)


def test_normalize_url():
    assert ai_widget.normalize_url("") == ""
    assert ai_widget.normalize_url("192.168.1.10:5036") == "http://192.168.1.10:5036/api/widget"
    assert ai_widget.normalize_url("http://h:5036/") == "http://h:5036/api/widget"
    assert ai_widget.normalize_url("http://h/x/widget?ascii=1") == "http://h/x/widget?ascii=1"
    with pytest.raises(ValueError):
        ai_widget.normalize_url("https://h/api/widget")


def test_parse_is_tolerant_and_ascii():
    p = ai_widget.parse({"status": "warning", "title": "Zuluft 31 °C – zu warm", "text": "Kühlung prüfen …",
                         "score": 40, "summary_source": "KI"})
    assert p["level"] == 2 and p["health"] == 40 and p["summary_source"] == "ki"
    assert p["headline"] == "Zuluft 31 C - zu warm" and p["summary"] == "Kuehlung pruefen ..."
    assert ai_widget.parse({"level": 9})["level"] == 3
    with pytest.raises(ValueError):
        ai_widget.parse({"foo": 1})
    with pytest.raises(ValueError):
        ai_widget.parse([1, 2])


def test_view_states_and_ages(demo):
    cfg, _ = demo
    assert ai_widget.view(cfg)["kind"] == "nourl"
    cfg["ai"]["url"] = "192.0.2.10:5036"

    async def ok(url, *a):
        return {"level": 1, "headline": "H", "data_age_s": 30, "summary_age_s": 60}

    async def bad(url, *a):
        raise OSError("connection refused")

    assert ai_widget.view(cfg)["kind"] == "wait"
    asyncio.run(ai_widget.fetch(ai_widget.url(cfg), ok))
    v = ai_widget.view(cfg)
    assert v["kind"] == "ok" and v["level"] == 1 and v["data"]["summary_age_s"] >= 60
    cfg["ai"]["stale_s"] = 10
    assert ai_widget.view(cfg)["kind"] == "stale"
    asyncio.run(ai_widget.fetch(ai_widget.url(cfg), bad))
    v = ai_widget.view(cfg)
    assert v["kind"] == "error" and "refused" in v["error"]


def test_config_validation(demo):
    cfg, _ = demo
    c = {"ai": {"url": "192.168.1.10:5036", "lang": "de", "stale_s": 5}}
    webserver.validate_config(c)
    assert c["ai"]["url"] == "http://192.168.1.10:5036/api/widget" and c["ai"]["stale_s"] == 30
    for bad in ({"ai": {"url": "https://x"}}, {"ai": {"lang": "fr"}}, {"ai": {"stale_s": "x"}}):
        with pytest.raises(ValueError):
            webserver.validate_config(bad)


def _texts(d, cfg, full=True):
    M5.Lcd.texts = []
    screens.draw_screen(d, "clock", cfg, full)
    return " | ".join(M5.Lcd.texts)


def test_split_clock_all_states(demo):
    cfg, _ = demo
    d = disp.Display()
    d.raise_errors = True
    tx = _texts(d, cfg)
    assert "ZUSTAND (OHNE KI)" in tx                      # without an address: state of the device
    cfg["ai"]["url"] = "192.0.2.10:5036"
    u = ai_widget.url(cfg)
    assert "Warte auf die KI-Quelle" in _texts(d, cfg)
    for data, want in (({"level": 0, "health": 95, "data_age_s": 5, "headline": "Alles gut"}, "Normal"),
                       ({"level": 3, "health": 20, "data_age_s": 5, "headline": "Zu warm"}, "Kritisch")):
        ai_widget.STATE.update(url=u, ok=True, data=ai_widget.parse(data), error="", mono=hal.ticks_ms())
        tx = _texts(d, cfg)
        assert want in tx and data["headline"] in tx and "Health" in tx
        assert _texts(d, cfg, full=False) == ""                 # same second: nothing new
        screens._TIME["sec"] = ":99"                            # new second: only the seconds
        tx = _texts(d, cfg, full=False)
        assert tx.count(":") == 1 and "Health" not in tx
    ai_widget.STATE.update(url=u, ok=False, data=None, error="timed out", mono=hal.ticks_ms())
    tx = _texts(d, cfg)
    assert "KI-Quelle nicht erreichbar" in tx and "timed out" in tx
    cfg["widgets"]["clock"]["ai"] = False                       # classic clock
    assert "KI-STATUS" not in _texts(d, cfg)


def test_logo_is_scaled_by_firmware(demo, tmp_path):
    import logo
    import struct
    w, h = 800, 180
    rb = (w * 3 + 3) & ~3
    b = bytearray(54 + rb * h)
    struct.pack_into("<2sIHHI", b, 0, b"BM", len(b), 0, 0, 54)
    struct.pack_into("<IiiHHIIiiII", b, 14, 40, w, h, 1, 24, 0, rb * h, 2835, 2835, 0, 0)
    with open(logo.PATH, "wb") as f:
        f.write(bytes(b))
    logo.changed()
    cfg, _ = demo
    d = disp.Display()
    M5.Lcd.bmp_calls = []
    screens.draw_screen(d, "clock", cfg)
    x, y, sx, sy = M5.Lcd.bmp_calls[-1]
    assert sx == sy and abs(sx - 0.7) < 0.01                    # 800 -> 560 px wide (left column)


def test_logo_blend_in_small_steps(tmp_path, monkeypatch):
    """Colour scheme with a background that is not black: the logo is converted line by line (Tab5: 1.7 s in one go)."""
    import logo
    w, h = 40, 12
    rb = logo._row_bytes(w)
    import struct
    b = bytearray(logo.HEADER + rb * h)
    struct.pack_into("<2sIHHI", b, 0, b"BM", len(b), 0, 0, logo.HEADER)
    struct.pack_into("<IiiHHIIiiII", b, 14, 40, w, h, 1, 24, 0, rb * h, 2835, 2835, 0, 0)
    p = tmp_path / "logo.bmp"
    p.write_bytes(bytes(b))
    monkeypatch.setattr(logo, "PATH", str(p))
    monkeypatch.setattr(logo, "_cache_blend", None)
    monkeypatch.setattr(logo, "_cache_bytes", None)
    inf = logo.info(str(p))
    steps = list(logo.blend_steps(inf, 0x101418))
    assert len(steps) == h + 1 and logo.blended_ready(0x101418)          # 1 reading step (16 KB) + 1 per line
    assert list(logo.blend_steps(inf, 0x101418)) == []             # afterwards from the cache
    out = logo._blended_bytes(inf, 0x101418)
    assert out[logo.HEADER:logo.HEADER + 3] == bytes((0x18, 0x14, 0x10))   # black -> background (B, G, R)
    assert logo.blended_ready(0)
