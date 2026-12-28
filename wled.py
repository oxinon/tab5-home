"""
Lights with WLED in the home network, setting app.wled = [{"name", "host"}, ...] (at most MAX).
GET /json/state -> {"on", "bri" 0-255, "seg": [{"col": [[r, g, b], ...]}]}; switching: POST with {"on", "bri"} to the same address.
Only read if a tile shows the lights; only written after a touch and only to addresses that were entered.
"""

import json

import ai_widget
import hal
import homeserver
import httpc
import perf
from feed import Feed, num

MAX = 4
NAME_MAX = 16
EVERY_S, HOLD_S, RETRY_S = 10, 60, 30
STEPS = (5, 25, 50, 75, 100)
FEEDS = {}
COMMANDS = {}                    # address -> {"on", "bri"} (target in %) until the light has answered
FAILED = {}                      # address -> ticks_ms until when the failure is shown
ON_CHANGE = []


def check(lst):
    if not isinstance(lst, list) or len(lst) > MAX:
        raise ValueError("lights: a list with up to {} entries is needed".format(MAX))
    out = []
    for e in lst:
        if not isinstance(e, dict):
            raise ValueError("lights: object expected")
        host = homeserver.normalize_host(e.get("host"), 80)
        if not host:
            raise ValueError("lights: address missing")
        if any(x["host"] == host for x in out):
            raise ValueError("lights: address entered twice")
        out.append({"name": str(e.get("name") or "").strip()[:NAME_MAX] or host.split(":")[0][:NAME_MAX], "host": host})
    return out


def items(cfg):
    return ((cfg or {}).get("app") or {}).get("wled") or []


def parse(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("on"), bool) or num(raw.get("bri"), 0, 255) is None:
        raise ValueError("answer is not from WLED - wrong address?")
    rgb = None
    for s in raw.get("seg") if isinstance(raw.get("seg"), list) else ():
        c = s.get("col") if isinstance(s, dict) else None
        if c and isinstance(c, list) and isinstance(c[0], list) and len(c[0]) >= 3 and all(num(v, 0, 255) is not None for v in c[0][:3]):
            rgb = int(c[0][0]) << 16 | int(c[0][1]) << 8 | int(c[0][2])
            break
    return {"on": raw["on"], "bri": max(1, int(raw["bri"] * 100 / 255 + .5)) if raw["bri"] else 0, "rgb": rgb}


def view(host):
    """like Feed.view, plus "pending" (target not confirmed yet) and "failed" """
    f = FEEDS.get(host)
    v = f.view(host) if f else {"kind": "wait", "data": None, "age_s": None, "error": ""}
    c = COMMANDS.get(host)
    if c and v["data"]:
        v["data"] = dict(v["data"], **c)
    v["pending"] = bool(c)
    t = FAILED.get(host)
    v["failed"] = t is not None and hal.ticks_diff(t, hal.ticks_ms()) > 0
    return v


def command(cfg, host, what):
    """what = "toggle", "up", "down". -> True = queued. A target instead of toggling: sending it twice does no harm."""
    d = view(host)["data"]
    if d is None or not any(e["host"] == host for e in items(cfg)):
        return False
    if what == "toggle":
        c = {"on": not d["on"]}
    else:
        if not d["on"]:
            return False
        new = [s for s in STEPS if (s > d["bri"] if what == "up" else s < d["bri"])]
        if not new:
            return False
        c = {"on": True, "bri": new[0] if what == "up" else new[-1]}
    COMMANDS[host] = dict(COMMANDS.get(host) or {}, **c)
    return True


async def fetch(host, fetcher=None):
    f = FEEDS.setdefault(host, Feed())

    async def get():
        return parse(await (fetcher or httpc.get_json)("http://" + host + "/json/state", 2500, 24576))
    await f.load(host, get, EVERY_S, HOLD_S)
    if not f.ok:
        f.next = hal.ticks_add(hal.ticks_ms(), RETRY_S * 1000)


async def send(host, post=None, fetcher=None):
    c = COMMANDS[host]
    body = {"on": c["on"]}
    if "bri" in c:
        body["bri"] = c["bri"] * 255 // 100
    try:
        await (post or homeserver.post_bytes)(host, "/json/state", json.dumps(body), 2500)
        FAILED.pop(host, None)
    except Exception as e:
        print("light not switched:", str(e) if isinstance(e, ValueError) else httpc.describe(e))
        FAILED[host] = hal.ticks_add(hal.ticks_ms(), 8000)
    await fetch(host, fetcher)                       # shown is what the light itself reports
    if COMMANDS.get(host) is c:                      # otherwise tapped again in the meantime: once more right away
        del COMMANDS[host]
    for g in ON_CHANGE:
        g()


async def run(get_cfg, shown):
    while True:
        hosts = [e["host"] for e in items(get_cfg())]
        for d in (FEEDS, COMMANDS, FAILED):
            for h in [h for h in d if h not in hosts]:
                del d[h]
        for h in hosts:
            for h2 in list(COMMANDS):
                perf.begin("wled_send")
                await send(h2)
            if shown() and (h not in FEEDS or FEEDS[h].due(h)):
                perf.begin("wled_fetch")
                await fetch(h)
        for _ in range(20):
            if COMMANDS:
                break
            await hal.sleep_ms(50)
