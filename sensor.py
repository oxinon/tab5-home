"""
Data source room sensors: up to two stations, settings app.sensor and app.sensor2 {"host", "name"}. Two kinds, recognised by themselves:

1. Station with BME688 (https://github.com/oxinon/c6-bme688 and relatives), GET http://<host>/api/status.

Answer: {"device_name", "bme680": {ok, temperature, humidity, pressure, gas, msg},
         "iaq": {ok, score 0-100 (higher = better), confidence %, mode}, ...}
If the station reports bme680.ok = false, the old readings are still there -- they do not count.

2. Room monitor on the CoreS3, GET http://<host>/api/data (no login), schema core2-sensorhub.data/1: sensors[slot 1], and also
   noise {ok, db}, motion.vibration {rms_mg}, camera {ok, motion}, alarms {level, noise, vibration, shock}.

If the station fails, the last value stays for HOLD_S, marked as out of date, afterwards there is no value any more.
"""

import ai_widget
import hal
import httpc
import perf

POLL_S = 10
TIMEOUT_MS = 5000
MAX_BYTES = 16384
HOLD_S = 900
CALIBRATED = 50          # rate the air only from this confidence (%) on (the station is still learning)

# host = address the state belongs to; mono = ticks_ms of the last good fetch
STATE = {"host": "", "ok": None, "data": None, "error": "", "mono": None}
STATES = [STATE, dict(STATE)]            # station 1 and 2; also "path" (kind of the station) and "next" (next fetch)
KEYS = ("sensor", "sensor2")
PATHS = ("/api/status", "/api/data")


def normalize_host(v):
    """'http://192.168.1.20/api/status' -> '192.168.1.20' (the port stays); '' stays ''. Raises ValueError."""
    s = str(v or "").strip()
    if not s:
        return ""
    if s.lower().startswith("https:"):
        raise ValueError("Sensor address: only http:// is supported")
    host = httpc.clean_host(s)
    name, colon, port = host.partition(":")
    if not name or " " in host or len(host) > 64 or (colon and not (port.isdigit() and 0 < int(port) < 65536)):
        raise ValueError("Sensor address: IP address or host name expected")
    return host


def _num(v, lo, hi):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        return None                      # also NaN
    return v


def _part(o, key):
    v = o.get(key)
    return v if isinstance(v, dict) else {}


def _monitor(raw):
    """Answer of the room monitor -> same form as parse, with noise, vibration, motion and its alarm."""
    s = [x for x in raw["sensors"] if isinstance(x, dict) and x.get("slot") == 1]
    if not s:
        raise ValueError("answer without sensor values - is this the sensor station?")
    s = s[0]
    ok = bool(s.get("ok"))
    nz, vib, cam, al = _part(raw, "noise"), _part(_part(raw, "motion"), "vibration"), _part(raw, "camera"), _part(raw, "alarms")
    d = {"name": ai_widget.to_ascii(s.get("name") or raw.get("device"))[:32], "ok": ok,
         "msg": "" if ok else ai_widget.to_ascii(s.get("msg") or "sensor not ready")[:80],
         "t": _num(s.get("temp_c"), -60, 100), "h": _num(s.get("humidity"), 0, 100), "p": _num(s.get("pressure_hpa"), 300, 1200),
         "iaq": _num(s.get("iaq_score"), 0, 100), "conf": _num(s.get("iaq_confidence"), 0, 100),
         "db": _num(nz.get("db"), -200, 200) if nz.get("ok") else None, "vib": _num(vib.get("rms_mg"), 0, 100000),
         "motion": cam["motion"] if cam.get("enabled") and cam.get("ok") and isinstance(cam.get("motion"), bool) else None,
         "level": 0, "alarm": ""}
    if not ok:
        d.update(t=None, h=None, p=None, iaq=None, conf=None)
    for key, name in (("noise", "Noise"), ("vibration", "Vibration")):
        lvl = _num(_part(al, key).get("level"), 0, 2) or 0
        if lvl > d["level"]:
            d["level"], d["alarm"] = lvl, "{}: {}".format(name, "alarm" if lvl == 2 else "warning")
    if _part(al, "shock").get("active"):
        d["level"], d["alarm"] = 2, "Shock"
    return d


def parse(raw):
    """Answer -> {"name", "ok", "msg", "t", "h", "p", "iaq", "conf", "db", "vib", "motion", "level", "alarm"}. ValueError for other content."""
    if isinstance(raw, dict) and isinstance(raw.get("sensors"), list):
        return _monitor(raw)
    b = raw.get("bme680") if isinstance(raw, dict) else None
    if not isinstance(b, dict):
        raise ValueError("answer without sensor values - is this the sensor station?")
    q = raw.get("iaq") if isinstance(raw.get("iaq"), dict) else {}
    ok = bool(b.get("ok"))
    d = {"name": ai_widget.to_ascii(raw.get("device_name"))[:32], "ok": ok, "t": None, "h": None, "p": None,
         "iaq": None, "conf": None, "db": None, "vib": None, "motion": None, "level": 0, "alarm": "", "msg": "" if ok else ai_widget.to_ascii(b.get("msg") or "sensor not ready")[:80]}
    if ok:
        d["t"] = _num(b.get("temperature"), -60, 100)
        d["h"] = _num(b.get("humidity"), 0, 100)
        d["p"] = _num(b.get("pressure"), 300, 1200)
        if q.get("ok"):
            d["iaq"] = _num(q.get("score"), 0, 100)
            d["conf"] = _num(q.get("confidence"), 0, 100)
    return d


def rating(score):
    """Levels as on the station (iaq.py)."""
    for lim, text in ((80, "Excellent"), (60, "Good"), (40, "Moderate"), (20, "Poor")):
        if score >= lim:
            return text
    return "Very poor"


def setting(cfg, n=0):
    return (((cfg or {}).get("app") or {}).get(KEYS[n])) or {}


def host(cfg, n=0):
    return setting(cfg, n).get("host") or ""


def view(cfg, n=0):
    """-> {"kind": nohost|wait|ok|fault|stale|error, "data", "age_s", "error"}.
    fault = the station answers, but its sensor does not; stale = last value, the station does not answer at the moment."""
    h = host(cfg, n)
    if not h:
        return {"kind": "nohost", "data": None, "age_s": None, "error": ""}
    s = STATES[n]
    if s["host"] != h or s["ok"] is None:
        return {"kind": "wait", "data": None, "age_s": None, "error": ""}
    age = None if s["mono"] is None else hal.ticks_diff(hal.ticks_ms(), s["mono"]) // 1000
    if s["ok"]:
        return {"kind": "ok" if s["data"]["ok"] else "fault", "data": s["data"], "age_s": age, "error": s["data"]["msg"]}
    if s["data"] is not None and s["data"]["ok"]:
        return {"kind": "stale", "data": s["data"], "age_s": age, "error": s["error"]}
    return {"kind": "error", "data": None, "age_s": None, "error": s["error"]}


async def _ask(h, s, get):
    """The path that worked last time first; if the station has another one (or wants a login there), the other kind."""
    first = s.get("path") or PATHS[0]
    try:
        return parse(await get("http://" + h + first, TIMEOUT_MS, MAX_BYTES))
    except (httpc.HTTPError, ValueError) as e:
        other = PATHS[1 - PATHS.index(first)]
        try:
            d = parse(await get("http://" + h + other, TIMEOUT_MS, MAX_BYTES))
        except (OSError, ValueError):
            raise e
        if s["host"] == h:
            s["path"] = other
        return d


async def fetch(h, fetcher=None, n=0):
    """Ask once -> STATES[n]."""
    s = STATES[n]
    if s["host"] != h:
        s.update(host=h, ok=None, data=None, error="", mono=None, path=PATHS[0])
    try:
        d = await _ask(h, s, fetcher or httpc.get_json)
    except Exception as e:
        s["error"] = (httpc.describe(e) if not isinstance(e, ValueError) else str(e))[:120]
        s["ok"] = False
        if s["mono"] is not None and hal.ticks_diff(hal.ticks_ms(), s["mono"]) > HOLD_S * 1000:
            s["data"] = s["mono"] = None
        return
    s.update(ok=True, data=d, error="", mono=hal.ticks_ms())


async def run(get_cfg):
    while True:
        for n, s in enumerate(STATES):
            h = host(get_cfg(), n)
            now = hal.ticks_ms()
            if h and (s["host"] != h or s.get("next") is None or hal.ticks_diff(now, s["next"]) >= 0):     # new address: at once
                perf.begin("sensor_fetch")
                await fetch(h, n=n)
                s["next"] = hal.ticks_add(hal.ticks_ms(), POLL_S * 1000)
        await hal.sleep_ms(1000)
