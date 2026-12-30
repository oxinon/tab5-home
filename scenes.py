"""
Scenes: one tap sets several lights (wled.py) and switches (atom_switch.py). Setting app.scenes =
[{"name", "do": [{"host", "relay": 0 = light, 1/2 = relay, "on", "bri": % or 0 = leave as it is}]}, ...] (at most MAX).
A scene only gives targets to the two modules; sending, checking and errors are handled there. Devices that are not set up any more are skipped.
"""

import atom_switch
import homeserver
import wled

MAX = 6
MAX_DO = 8
NAME_MAX = 16


def check(lst):
    if not isinstance(lst, list) or len(lst) > MAX:
        raise ValueError("scenes: a list with up to {} entries is needed".format(MAX))
    out = []
    for e in lst:
        if not isinstance(e, dict) or not isinstance(e.get("do"), list) or len(e["do"]) > MAX_DO:
            raise ValueError("scenes: object expected")
        name = str(e.get("name") or "").strip()[:NAME_MAX].strip()
        if not name:
            raise ValueError("scenes: name missing")
        if any(x["name"] == name for x in out):
            raise ValueError("scenes: name used twice")
        do = []
        for a in e["do"]:
            host = homeserver.normalize_host(a.get("host"), 80) if isinstance(a, dict) else ""
            if not host or not isinstance(a.get("on"), bool):
                raise ValueError("scenes: object expected")
            relay, bri = a.get("relay", 0), a.get("bri", 0)
            if type(relay) is not int or type(bri) is not int or not 0 <= relay <= 2 or not 0 <= bri <= 100:
                raise ValueError("scenes: object expected")
            if any(x["host"] == host and x["relay"] == relay for x in do):
                raise ValueError("scenes: device used twice")
            do.append({"host": host, "relay": relay, "on": a["on"], "bri": bri if a["on"] and not relay else 0})
        if not do:
            raise ValueError("scenes: choose at least one device")
        out.append({"name": name, "do": do})
    return out


def items(cfg):
    return ((cfg or {}).get("app") or {}).get("scenes") or []


def _known(cfg, scene):
    lamps = [e["host"] for e in wled.items(cfg)]
    rel = [(h, r) for _n, h, r in atom_switch.relays(cfg)]
    return [a for a in scene["do"] if (((a["host"], a["relay"]) in rel) if a["relay"] else a["host"] in lamps)]


def state(cfg, scene):
    """-> "none" (no device left), "run" (being switched), "bad" (something did not switch), "on" (everything is like this), "off" """
    do = _known(cfg, scene)
    if not do:
        return "none"
    on = True
    bad = run = False
    for a in do:
        v = atom_switch.view(a["host"], a["relay"]) if a["relay"] else wled.view(a["host"])
        run, bad = run or v["pending"], bad or v["failed"]
        x = v["data"]
        if v["kind"] != "ok":
            on = False
        elif a["relay"]:
            on = on and x == a["on"]
        else:
            on = on and x["on"] == a["on"] and (not a["bri"] or abs(x["bri"] - a["bri"]) <= 1)
    return "run" if run else ("bad" if bad else ("on" if on else "off"))


def command(cfg, name):
    """Tap: give all targets. -> True = queued"""
    for s in items(cfg):
        if s["name"] == name:
            do = _known(cfg, s)
            for a in do:
                if a["relay"]:
                    atom_switch.COMMANDS[(a["host"], a["relay"])] = a["on"]
                else:
                    wled.COMMANDS[a["host"]] = {"on": a["on"], "bri": a["bri"]} if a["bri"] else {"on": a["on"]}
            return bool(do)
    return False
