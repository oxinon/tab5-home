"""
Switches: M5Stack Atom boards with two relays in the home network, setting app.atom = [{"host", "names": [relay 1, relay 2]}, ...]
(at most MAX boards; a relay without a name is not shown).
GET /api/status -> {"relay1_state": bool, "relay2_state": bool, ...}; POST /api/toggle/<1|2> changes one relay over.
The board can only change over, not switch on or off. So the state is read right before, and the relay is only changed over
if it is not yet where it should be; nothing is ever sent twice. Read only if a tile shows the switches, written only after a touch.
"""

import hal
import homeserver
import httpc
import perf
from feed import Feed

MAX = 2
NAME_MAX = 16
EVERY_S, HOLD_S, RETRY_S = 5, 60, 30
FEEDS = {}
COMMANDS = {}                    # (address, relay) -> target True/False until the board has answered
FAILED = {}                      # (address, relay) -> ticks_ms until when the failure is shown
ON_CHANGE = []


def check(lst):
    if not isinstance(lst, list) or len(lst) > MAX:
        raise ValueError("switches: a list with up to {} boards is needed".format(MAX))
    out = []
    for e in lst:
        if not isinstance(e, dict):
            raise ValueError("switches: object expected")
        host = homeserver.normalize_host(e.get("host"), 80)
        if not host:
            raise ValueError("switches: address missing")
        if any(x["host"] == host for x in out):
            raise ValueError("switches: address entered twice")
        names = e.get("names") or ["", ""]
        if not isinstance(names, list) or len(names) != 2:
            raise ValueError("switches: two names expected")
        names = [str(n or "").strip()[:NAME_MAX] for n in names]
        out.append({"host": host, "names": names if any(names) else ["Relay 1", "Relay 2"]})
    return out


def items(cfg):
    return ((cfg or {}).get("app") or {}).get("atom") or []


def relays(cfg):
    """What the tile shows: [(name, address, relay 1/2), ...]"""
    return [(n, e["host"], i + 1) for e in items(cfg) for i, n in enumerate(e["names"]) if n]


def parse(raw):
    s = [raw.get("relay{}_state".format(i)) for i in (1, 2)] if isinstance(raw, dict) else [None]
    if any(v not in (True, False) for v in s):
        raise ValueError("answer is not from an Atom switch - wrong address?")
    return [bool(v) for v in s]


def view(host, relay):
    """like Feed.view with data = True/False/None, plus "pending" (target not confirmed yet) and "failed" """
    f, k = FEEDS.get(host), (host, relay)
    v = f.view(host) if f else {"kind": "wait", "data": None, "age_s": None, "error": ""}
    if v["data"] is not None:
        v["data"] = COMMANDS.get(k, v["data"][relay - 1])
    v["pending"] = k in COMMANDS
    t = FAILED.get(k)
    v["failed"] = t is not None and hal.ticks_diff(t, hal.ticks_ms()) > 0
    return v


def command(cfg, host, relay):
    """Touch: the opposite of what is shown. -> True = queued"""
    on = view(host, relay)["data"]
    if on is None or not any(h == host and r == relay for _n, h, r in relays(cfg)):
        return False
    COMMANDS[(host, relay)] = not on
    return True


async def fetch(host, fetcher=None):
    f = FEEDS.setdefault(host, Feed())

    async def get():
        return parse(await (fetcher or httpc.get_json)("http://" + host + "/api/status", 2500, 8192))
    await f.load(host, get, EVERY_S, HOLD_S)
    if not f.ok:
        f.next = hal.ticks_add(hal.ticks_ms(), RETRY_S * 1000)
    return f.data if f.ok else None


async def send(host, relay, post=None, fetcher=None):
    k = (host, relay)
    want = COMMANDS[k]
    now = await fetch(host, fetcher)
    if now and now[relay - 1] != want:
        try:
            await (post or homeserver.post_bytes)(host, "/api/toggle/{}".format(relay), "", 2500)
        except Exception as e:                       # it may have switched all the same: the state read next decides
            print("relay:", str(e) if isinstance(e, ValueError) else httpc.describe(e))
        now = await fetch(host, fetcher)
    if now and now[relay - 1] == want:
        FAILED.pop(k, None)
    else:
        FAILED[k] = hal.ticks_add(hal.ticks_ms(), 8000)
    if COMMANDS.get(k) == want:                      # otherwise tapped again in the meantime: once more right away
        del COMMANDS[k]
    for g in ON_CHANGE:
        g()


async def run(get_cfg, shown):
    while True:
        known = [(h, r) for _n, h, r in relays(get_cfg())]
        hosts = [e["host"] for e in items(get_cfg())]
        for d in (COMMANDS, FAILED):
            for k in [k for k in d if k not in known]:
                del d[k]
        for h in [h for h in FEEDS if h not in hosts]:
            del FEEDS[h]
        for h in hosts:
            for k in list(COMMANDS):
                perf.begin("atom_send")
                await send(*k)
            if shown() and (h not in FEEDS or FEEDS[h].due(h)):
                perf.begin("atom_fetch")
                await fetch(h)
        for _ in range(20):
            if COMMANDS:
                break
            await hal.sleep_ms(50)
