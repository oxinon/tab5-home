"""Tile editor in a real browser (needs playwright and chromium), starts the web interface itself.
Usage:  python3 pc/web_flow.py [folder for pictures]   (must end with OK)"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = sys.argv[1] if len(sys.argv) > 1 else ""
B = "https://127.0.0.1:8459"


async def online(c, g, dialogs, errs):
    """Page weather and markets with the real services (needs the internet)."""
    await g.goto(B + "/online")
    await g.fill("#q_place", "Köln")
    await g.press("#q_place", "Enter")
    await g.click('#r_place [data-pick="0"]', timeout=20000)
    await g.wait_for_function("document.querySelector('#w_place').textContent === 'Köln' && document.querySelector('#w_vals').textContent", timeout=25000)
    await g.fill("#q_gauge", "dresden")
    await g.press("#q_gauge", "Enter")
    await g.click('#r_gauge [data-pick="0"]', timeout=20000)
    await g.wait_for_function("document.querySelector('#g_name').textContent === 'DRESDEN'")
    boards = await (await c.request.get(B + "/api/app")).json()
    await c.request.post(B + "/api/app", data={"boards": [{"name": "N", "tiles": [{"type": "news", "x": 0, "y": 0, "w": 2, "h": 2},
                                                                                {"type": "warnings", "x": 2, "y": 0, "w": 2, "h": 1},
                                                                                {"type": "gauge", "x": 2, "y": 1, "w": 2, "h": 1}]}]})
    await g.reload()
    await g.wait_for_function("/cm/.test(document.querySelector('#g_vals').textContent)", timeout=25000)
    await g.click('[data-feed="Heise"]')
    await g.wait_for_function("document.querySelectorAll('#n_tab [data-nrm]').length === 2")
    await g.wait_for_function("document.querySelectorAll('#n_tab td span').length === 2 && /Köln|Koeln/.test(document.querySelector('#a_list').textContent)", timeout=40000)
    await g.click('[data-nrm="0"]')
    await g.wait_for_function("document.querySelectorAll('#n_tab [data-nrm]').length === 1")
    await c.request.post(B + "/api/app", data={"boards": boards["boards"]})
    for q, want in (("siemens", 1), ("bitcoin", 2)):
        await g.fill("#q_symbol", q)
        await g.press("#q_symbol", "Enter")
        await g.click('#r_symbol [data-pick="0"]', timeout=20000)
        await g.wait_for_selector('#m_tab input[data-i="%d"]' % (want - 1))
    await g.wait_for_function("document.querySelectorAll('#m_tab .up, #m_tab .down').length === 2 && !/geladen/.test(document.querySelector('#m_tab').textContent)", timeout=25000)
    await g.fill('#m_tab input[data-i="1"]', "Krypto")
    await g.click("#m_save")
    await g.wait_for_function("document.querySelector('#m_save').disabled")
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "online.png"), full_page=True)
    await g.click('[data-up="1"]')
    await g.wait_for_function("document.querySelector('#m_tab input').value === 'Krypto'")
    a = await (await c.request.get(B + "/api/online")).json()
    assert a["markets"][0]["name"] == "Krypto" and a["weather"]["place"] == "Köln", a
    await g.set_viewport_size({"width": 390, "height": 840})
    assert await g.evaluate("document.documentElement.scrollWidth") <= 391
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "online_m.png"), full_page=True)
    await g.set_viewport_size({"width": 1300, "height": 950})
    await g.click('[data-rm="0"]')
    await g.wait_for_function("document.querySelectorAll('#m_tab input').length === 1")
    await g.click("#w_del")
    await g.wait_for_function("document.querySelector('#w_place').textContent === ''")


async def homeserver(c, g):
    """Page Home server against a small imitated server."""
    async def answer(r, w):
        path = (await r.readline()).split()[1].decode()
        body = {"/json/state": '{"on":true,"bri":128}', "/api/status": '{"relay1_state":true,"relay2_state":false}', "/api/shopping-list": '{"ok":true,"items":[{"text":"Butter","done":false},{"text":"Brot","done":true}]}'}.get(path, "<html>")
        w.write(("HTTP/1.0 200 OK\r\n\r\n" + body).encode())
        await w.drain()
        w.close()
    srv = await asyncio.start_server(answer, "127.0.0.1", 0)
    old = await (await c.request.get(B + "/api/app")).json()
    await c.request.post(B + "/api/app", data={"boards": [{"name": "N", "tiles": [{"type": "shopping", "x": 0, "y": 0, "w": 1, "h": 1}, {"type": "todo", "x": 1, "y": 0, "w": 1, "h": 1}, {"type": "lights", "x": 2, "y": 0, "w": 1, "h": 1}, {"type": "switches", "x": 3, "y": 0, "w": 1, "h": 1}]}]})
    await g.goto(B + "/server")
    await g.fill("#h_host", "http://127.0.0.1:%d/x" % srv.sockets[0].getsockname()[1])
    await g.fill("#h_pc", "")
    await g.click("button[onclick='save()']")
    await g.fill("#l_n0", "Regal")
    await g.fill("#l_h0", "127.0.0.1:%d" % srv.sockets[0].getsockname()[1])
    await g.click("button[onclick='saveLights()']")
    await g.fill("#a_h0", "127.0.0.1:%d" % srv.sockets[0].getsockname()[1])
    await g.fill("#a_n00", "Lampe")
    await g.fill("#a_n01", "Drucker")
    await g.click("button[onclick='saveSwitches()']")
    await g.wait_for_function("/Lampe an · Drucker aus/.test(document.getElementById('a_s0').textContent)", timeout=15000)
    await g.wait_for_function("/an 50 %/.test(document.getElementById('l_s0').textContent)", timeout=15000)
    await g.wait_for_function("/1 offen, 1 erledigt/.test(document.querySelector('[data-src=shopping]').textContent)", timeout=15000)
    await g.wait_for_function("/kein JSON/.test(document.querySelector('[data-src=todo]').textContent)", timeout=15000)
    assert "Keine Adresse" in await g.inner_text("[data-src=pc]")
    await g.click("#z_add")
    await g.fill("#z_n0", "Alles aus")
    await g.select_option("#z_0_0", "b25")
    await g.select_option("#z_0_2", "0")
    await g.click("button[onclick='saveScenes()']")
    await g.wait_for_function("/Gespeichert/.test(document.getElementById('z_msg').textContent)")
    do = (await (await c.request.get(B + "/api/app")).json())["scenes"][0]["do"]
    assert [(a["relay"], a["on"], a["bri"]) for a in do] == [(0, True, 25), (2, False, 0)], do
    await g.click("#z_add")
    await g.click("button[onclick='saveScenes()']")
    await g.wait_for_function("/Name fehlt/.test(document.getElementById('z_msg').textContent)")
    await g.click("button[onclick='delScene(1)']")
    assert await g.input_value("#z_n0") == "Alles aus" and await g.input_value("#z_0_0") == "b25"
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "server.png"), full_page=True)
    await c.request.post(B + "/api/app", data={"boards": old["boards"], "server": {"host": "", "pc": ""}, "wled": [], "atom": [], "scenes": []})
    srv.close()


async def times(c, g):
    """Pages Timer and Room sensors."""
    await g.goto(B + "/timer")
    await g.wait_for_function("document.getElementById('t_n0').value !== ''")
    await g.fill("#t_n4", "Brot")
    await g.fill("#t_m4", "45")
    await g.click("button[onclick='saveTimers()']")
    await g.wait_for_function("/Gespeichert/.test(document.getElementById('t_msg').textContent)")
    await g.fill("#a_t0", "06:30")
    await g.fill("#a_n0", "Arbeit")
    for k in range(5):
        await g.check("#a_d0%d" % k)
    await g.click("button[onclick='saveAlarms()']")
    await g.wait_for_function("/Gespeichert/.test(document.getElementById('a_msg').textContent)")
    a = await (await c.request.get(B + "/api/app")).json()
    assert a["timers"][4] == {"name": "Brot", "min": 45} and a["alarms"] == [{"name": "Arbeit", "time": "06:30", "days": [0, 1, 2, 3, 4], "on": True}], a["alarms"]
    await g.fill("#t_m4", "0")
    await g.click("button[onclick='saveTimers()']")
    await g.wait_for_function("/ganze Zahl/.test(document.getElementById('t_msg').textContent)")
    await g.click("button[onclick='testSound()']")
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "timer.png"), full_page=True)
    await g.set_viewport_size({"width": 390, "height": 840})
    assert await g.evaluate("document.documentElement.scrollWidth") <= 391
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "timer_m.png"), full_page=True)
    await g.set_viewport_size({"width": 1300, "height": 950})
    await c.request.post(B + "/api/app", data={"alarms": []})

    async def answer(r, w):
        path = (await r.readline()).split()[1].decode()
        body = ('200 OK', '{"sensors":[{"slot":1,"name":"Room","ok":true,"temp_c":22.6,"humidity":48}],"noise":{"ok":true,"db":36.2},"motion":{"vibration":{"rms_mg":9.6}},"camera":{"enabled":true,"ok":true,"motion":false}}') \
            if path == "/api/data" else ("401 Unauthorized", "{}")
        w.write("HTTP/1.0 {}\r\n\r\n{}".format(*body).encode())
        await w.drain()
        w.close()
    srv = await asyncio.start_server(answer, "127.0.0.1", 0)
    await g.goto(B + "/sensor")
    await g.fill("#s_host1", "127.0.0.1:%d" % srv.sockets[0].getsockname()[1])
    await g.click("button[onclick='save(1)']")
    await g.wait_for_function("/22,6/.test(document.getElementById('s_vals1').textContent) && /Lärm/.test(document.getElementById('s_vals1').textContent)", timeout=15000)
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "sensor.png"), full_page=True)
    await c.request.post(B + "/api/app", data={"sensor2": {"host": "", "name": ""}})
    srv.close()


async def assistant(c, g):
    """Page AI-Bot without a server: connection, figure and colours"""
    await g.goto(B + "/bot")
    await g.wait_for_function("/Noch nicht gekoppelt/.test(document.getElementById('b_state').textContent)")
    await g.fill("#b_host", "bot.local")
    await g.click("#b_pair")
    await g.wait_for_function("/Adresse wie/.test(document.getElementById('b_msg').textContent)")
    await g.fill("#b_host", "127.0.0.1:9")
    await g.click("#b_pair")
    await g.wait_for_function("/nicht erreichbar/.test(document.getElementById('b_state').textContent)", timeout=9000)
    await g.evaluate("document.getElementById('b_vol').value = 35; vol()")
    await g.uncheck("#b_go")
    await g.click("button[onclick='save()']")
    await g.wait_for_function("/Gespeichert/.test(document.getElementById('b_msg2').textContent)")
    b = await (await c.request.get(B + "/api/bot")).json()
    assert (b["host"], b["volume"], b["go_on"], b["paired"]) == ("127.0.0.1:9", 35, False, False), b
    look = lambda: c.request.get(B + "/api/bot/look")
    wait = "(L.look.%s === '%s' && !busy && $('l_view').querySelectorAll('circle, rect, path').length > 12)"
    await g.wait_for_function("document.querySelectorAll('#l_figures svg > *').length > 60")
    assert "Anime-Frau" in await g.inner_text("#l_figures") and not await g.is_visible("#r_skin") and await g.is_visible("#r_shell")
    await g.click("#f_cat")
    await g.wait_for_function(wait % ("figure", "cat"))
    assert await g.inner_text("#r_hair label") == "Fell" and not await g.is_visible("#r_shell")
    await g.click("#p_night")
    await g.wait_for_function(wait % ("preset", "night"))
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "bot_look.png"), full_page=True)
    drag = "(v) => { const e = $('c_hair'); e.value = v; e.dispatchEvent(new Event('input')); }"
    for v in ("#102030", "#203040", "#304050"):
        await g.evaluate(drag, v)
    await g.evaluate("$('c_hair').dispatchEvent(new Event('change'))")
    await g.wait_for_function(wait % ("hair", "#304050"))
    l = await (await look()).json()
    assert (l["look"]["figure"], l["look"]["preset"], l["look"]["hair"], l["colors"]["hair"]) == ("cat", "night", "#304050", "#304050"), l["look"]
    await g.click("#r_hair button")
    await g.wait_for_function(wait % ("hair", ""))
    await g.click("#f_anime_woman")
    await g.wait_for_function(wait % ("figure", "anime_woman"))
    r = await c.request.post(B + "/api/bot", data={"look": {"figure": "dragon"}})
    assert r.status == 400 and (await (await look()).json())["look"]["figure"] == "anime_woman"
    if SHOTS:
        await g.evaluate("show(Object.assign({}, %s, {pair: {state: 'waiting', code: '123456', text: ''}}))" % json.dumps(b))
        await g.screenshot(path=os.path.join(SHOTS, "bot.png"), full_page=True)
    await g.set_viewport_size({"width": 390, "height": 840})
    assert await g.evaluate("document.documentElement.scrollWidth") <= 391
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "bot_phone.png"), full_page=True)
    await g.set_viewport_size({"width": 1300, "height": 950})
    await c.request.post(B + "/api/app", data={"boards": [{"name": "N", "tiles": [{"type": "bot", "x": 0, "y": 0, "w": 2, "h": 2}]}]})
    await g.goto(B + "/")
    await g.click('[data-tile="0"]')
    assert not await g.query_selector("#p_o_figure")
    a = await (await c.request.get(B + "/api/app")).json()
    assert a["boards"][0]["tiles"][0]["opt"] == {}, a["boards"]
    if SHOTS:
        await g.click('[data-tile="0"]')
        await g.screenshot(path=os.path.join(SHOTS, "bot_tile.png"), full_page=True)


async def sources(c, g):
    """AI source in the tile editor, calendars on the page Online (real fetch with verified certificate, needs the internet)."""
    await c.request.post(B + "/api/app", data={"boards": [{"name": "N", "tiles": [{"type": "ai", "x": 0, "y": 0, "w": 2, "h": 2}, {"type": "calendar", "x": 2, "y": 0, "w": 2, "h": 2}]}]})
    await g.goto(B + "/")
    await g.click('[data-tile="0"]')
    await g.fill("#p_ai", "127.0.0.1:9")
    await g.press("#p_ai", "Enter")
    await g.wait_for_function("/antwortet nicht/.test(document.querySelector('#p_ai_note').textContent)", timeout=20000)
    assert await g.input_value("#p_ai") == "http://127.0.0.1:9/api/widget"
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "ai.png"), full_page=True)
    await g.fill("#p_ai", "")
    await g.click("[data-ai]")
    await g.wait_for_function("/Keine Adresse/.test(document.querySelector('#p_ai_note').textContent)")
    await homeserver(c, g)
    await times(c, g)
    await g.goto(B + "/")
    await g.click('[data-tile="1"]')
    await g.click('.bpanel a[href="/online"]')
    await g.wait_for_selector("#c_tab td")
    await g.fill("#c_name", "Feiertage")
    await g.fill("#c_url", "https://calendar.google.com/calendar/ical/de.german%23holiday%40group.v.calendar.google.com/public/basic.ics")
    await g.click("#c_form button")
    await g.wait_for_function("/[1-9][0-9]* Termine/.test(document.querySelector('#c_tab').textContent)", timeout=30000)
    assert "german%23" not in await g.content() and await g.input_value("#c_url") == ""
    if SHOTS:
        await g.screenshot(path=os.path.join(SHOTS, "cal.png"), full_page=True)
    await g.click('[data-crm="0"]')
    await g.wait_for_function("!document.querySelector('#c_tab [data-crm]')")


async def flow(pw):
    async with async_playwright() as p:
        br = await p.chromium.launch(executable_path=shutil.which("chromium"))
        c = await br.new_context(ignore_https_errors=True, viewport={"width": 1300, "height": 950}, locale="de-DE")
        await c.request.post(B + "/api/login", data={"user": "admin", "password": pw})
        await c.request.post(B + "/api/password", data={"current": pw, "user": "admin", "password": "pc-test-pw-1"})
        g = await c.new_page()
        g.set_default_timeout(4000)
        errs, dialogs = [], []
        g.on("pageerror", lambda e: errs.append(str(e)))
        g.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

        async def on_dialog(d):
            dialogs.append(d.message)
            await d.accept()
        g.on("dialog", on_dialog)

        async def server():
            return (await (await c.request.get(B + "/api/app")).json())["boards"]

        def geo(bs, b=0):
            return [(k["type"], k["x"], k["y"], k["w"], k["h"]) for k in bs[b]["tiles"]]

        async def drag(sel, dx, dy):
            """drag by dx/dy cells"""
            r = await g.locator(sel).bounding_box()
            f = await g.locator('[data-board="0"] .bgrid').bounding_box()
            x, y = r["x"] + r["width"] / 2, r["y"] + r["height"] / 2
            await g.mouse.move(x, y)
            await g.mouse.down()
            await g.mouse.move(x + dx * f["width"] / 8, y + dy * f["height"] / 6)
            await g.mouse.move(x + dx * f["width"] / 4, y + dy * f["height"] / 3)
            await g.mouse.up()

        T = '[data-board="0"] [data-tile="{}"]'
        await assistant(c, g)
        await sources(c, g)
        one = [{"name": "Home", "tiles": [{"type": "clock", "x": 0, "y": 0, "w": 2, "h": 1}, {"type": "sensor", "x": 0, "y": 1, "w": 2, "h": 2},
                                          {"type": "ai", "x": 2, "y": 0, "w": 2, "h": 3}]}]
        await c.request.post(B + "/api/app", data={"boards": one, "markets": []})
        await online(c, g, dialogs, errs)
        await g.goto(B + "/")
        await g.wait_for_selector(T.format(2))
        assert await g.is_disabled("#b_save")
        start = await server()
        assert geo(start) == [("clock", 0, 0, 2, 1), ("sensor", 0, 1, 2, 2), ("ai", 2, 0, 2, 3)], start
        await drag(T.format(0), 2, 0)                                   # onto the AI tile: not possible
        assert await g.is_disabled("#b_save")
        await drag(T.format(2) + " [data-size]", 0, -1)                 # AI lower: 2 x 2
        await drag(T.format(2), 0, 1)                                   # and downwards
        assert geo(await server()) == geo(start), "vor dem Speichern darf sich nichts aendern"
        await g.click('[data-cell="2,0"]')
        await g.click('[data-add="clock"]')
        await g.uncheck("#p_o_seconds")
        await g.select_option("#p_w", "3")                              # only two cells free
        assert "kein Platz" in await g.inner_text("#status")
        await g.keyboard.press("Escape")
        if SHOTS:
            await g.screenshot(path=SHOTS + "/editor.png")
        await g.click("#b_save")
        await g.wait_for_function("document.getElementById('status').textContent.startsWith('Gespeichert')")
        s = await server()
        assert geo(s) == [("clock", 0, 0, 2, 1), ("sensor", 0, 1, 2, 2), ("ai", 2, 1, 2, 2), ("clock", 2, 0, 2, 1)], geo(s)
        assert s[0]["tiles"][3]["opt"] == {"seconds": False}
        # second dashboard, name with umlaut and special characters, move a tile there
        await g.click("#b_add")
        await g.keyboard.press("Control+A")
        await g.keyboard.type('Büro <b>"')
        await g.click(T.format(3))
        await g.select_option("#p_b", "1")
        assert await g.input_value('[data-board="1"] [data-name]') == 'Büro <b>"'
        await g.focus('[data-board="1"] [data-tile="0"]')
        await g.keyboard.press("ArrowRight")                            # keyboard: move, enlarge
        await g.keyboard.press("Shift+ArrowDown")
        await g.click("#b_save")
        await g.wait_for_function("document.getElementById('status').textContent.startsWith('Gespeichert')")
        s = await server()
        assert s[1]["name"] == 'Büro <b>"' and geo(s, 1) == [("clock", 1, 0, 2, 2)] and len(s[0]["tiles"]) == 3, s
        # delete and discard; then really delete
        await g.click(T.format(0))
        await g.click("[data-del]")
        await g.click("#b_undo")
        await g.wait_for_selector(T.format(2))
        assert await server() == s and await g.is_disabled("#b_save")
        await g.click('[data-board="1"] [data-delboard]')
        await g.click("#b_save")
        await g.wait_for_function("document.getElementById('status').textContent.startsWith('Gespeichert')")
        assert len(await server()) == 1 and len(dialogs) == 1 and "Büro" in dialogs[0], dialogs
        # phone: drag with a finger, nothing runs out of the picture
        await g.close()
        m = await br.new_context(ignore_https_errors=True, viewport={"width": 390, "height": 800}, has_touch=True,
                                 is_mobile=True, locale="de-DE", storage_state=await c.storage_state())
        g = await m.new_page()
        g.on("pageerror", lambda e: errs.append(str(e)))
        await g.goto(B + "/")
        await g.wait_for_selector(T.format(2))
        assert await g.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Seite breiter als das Handy"
        r = await g.locator(T.format(2)).bounding_box()
        f = await g.locator('[data-board="0"] .bgrid').bounding_box()
        cdp = await m.new_cdp_session(g)
        x, y = r["x"] + 40, r["y"] + 30
        await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        for i in (1, 2, 3):
            await cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y - i * f["height"] / 9}]})
        await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        assert await g.input_value("#p_y") == "1", "Ziehen mit dem Finger"
        s = await g.locator("#b_save").bounding_box()
        assert 0 <= s["y"] and s["y"] + s["height"] <= 800, "Speichern ist nicht im Bild"
        if SHOTS:
            await g.screenshot(path=SHOTS + "/editor_phone.png")
        assert len(errs) == 3 and all("400" in e for e in errs), errs        # the wrong inputs in assistant(), homeserver() and times()
        await br.close()


def main():
    data = tempfile.mkdtemp(prefix="tab5-home-web-")
    log = os.path.join(data, "run.log")
    with open(log, "w") as f:
        srv = subprocess.Popen([sys.executable, "-u", HERE + "/run_pc.py", "--port", "8119", "--https-port", "8459",
                                "--data", data], stdout=f, stderr=subprocess.STDOUT)
    try:
        m = None
        for _ in range(60):
            time.sleep(0.1)
            m = re.search(r"Login: admin / (\S+)", open(log).read())
            if m:
                break
        assert m, open(log).read()
        asyncio.run(asyncio.wait_for(flow(m.group(1)), 70))
        print("OK")
    finally:
        srv.terminate()
        srv.wait()
        shutil.rmtree(data)


main()
