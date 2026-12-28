"""
Data source room sensor: station with BME688 (https://github.com/oxinon/c6-bme688 and relatives), GET http://<host>/api/status.

Answer: {"device_name", "bme680": {ok, temperature, humidity, pressure, gas, msg},
         "iaq": {ok, score 0-100 (higher = better), confidence %, mode}, ...}
If the station reports bme680.ok = false, the old readings are still there -- they do not count.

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


def parse(raw):
    """Answer -> {"name", "ok", "msg", "t", "h", "p", "iaq", "conf"}. Raises ValueError for other content."""
    b = raw.get("bme680") if isinstance(raw, dict) else None
    if not isinstance(b, dict):
        raise ValueError("answer without sensor values - is this the sensor station?")
    q = raw.get("iaq") if isinstance(raw.get("iaq"), dict) else {}
    ok = bool(b.get("ok"))
    d = {"name": ai_widget.to_ascii(raw.get("device_name"))[:32], "ok": ok, "t": None, "h": None, "p": None,
         "iaq": None, "conf": None, "msg": "" if ok else ai_widget.to_ascii(b.get("msg") or "sensor not ready")[:80]}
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


def host(cfg):
    return ((((cfg or {}).get("app") or {}).get("sensor")) or {}).get("host") or ""


def view(cfg):
    """-> {"kind": nohost|wait|ok|fault|stale|error, "data", "age_s", "error"}.
    fault = the station answers, but its sensor does not; stale = last value, the station does not answer at the moment."""
    h = host(cfg)
    if not h:
        return {"kind": "nohost", "data": None, "age_s": None, "error": ""}
    s = STATE
    if s["host"] != h or s["ok"] is None:
        return {"kind": "wait", "data": None, "age_s": None, "error": ""}
    age = None if s["mono"] is None else hal.ticks_diff(hal.ticks_ms(), s["mono"]) // 1000
    if s["ok"]:
        return {"kind": "ok" if s["data"]["ok"] else "fault", "data": s["data"], "age_s": age, "error": s["data"]["msg"]}
    if s["data"] is not None and s["data"]["ok"]:
        return {"kind": "stale", "data": s["data"], "age_s": age, "error": s["error"]}
    return {"kind": "error", "data": None, "age_s": None, "error": s["error"]}


async def fetch(h, fetcher=None):
    """Ask once -> STATE."""
    s = STATE
    if s["host"] != h:
        s.update(host=h, ok=None, data=None, error="", mono=None)
    try:
        d = parse(await (fetcher or httpc.get_json)("http://" + h + "/api/status", TIMEOUT_MS, MAX_BYTES))
    except Exception as e:
        s["error"] = (httpc.describe(e) if not isinstance(e, ValueError) else str(e))[:120]
        s["ok"] = False
        if s["mono"] is not None and hal.ticks_diff(hal.ticks_ms(), s["mono"]) > HOLD_S * 1000:
            s["data"] = s["mono"] = None
        return
    s.update(ok=True, data=d, error="", mono=hal.ticks_ms())


async def run(get_cfg):
    while True:
        h = host(get_cfg())
        if not h:
            await hal.sleep_ms(2000)
            continue
        perf.begin("sensor_fetch")
        await fetch(h)
        for _ in range(POLL_S):               # new address in the web interface -> ask at once
            await hal.sleep_ms(1000)
            if host(get_cfg()) != h:
                break
