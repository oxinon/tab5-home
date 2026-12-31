"""
Timers and alarm clock. Settings: app.timers = [{"name", "min"}, ...], app.alarms = [{"name", "time": "HH:MM", "days": [0 = Monday, ...],
"on"}, ...] (no days = once, then it switches itself off), app.alarm_volume in percent.

RUN: what is counting down, RINGING: what rings right now (screens.ring draws it over every page). Counting uses the ticks of the
device, setting the clock changes nothing. Running timers are also stored in timers.json with their end, so that they
survive a restart; what ended meanwhile (at most LATE_S ago) rings after the start.
"""

import json
import os

import config_store
import hal
import ntp_clock

MAX_TIMERS, MAX_ALARMS = 8, 4
NAME_MAX = 12
MAX_MIN = 1440
SNOOZE_S = 300
SOUND_S = 600                    # after that it is silent, the picture stays until somebody taps
LATE_S = 3600
TONES = ((1760, 500), (2200, 500))
TONE_EVERY_MS = 900
FILE = "timers.json"
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

RUN = {}                         # key -> {"name", "end": ticks, "text"}; key "t:<name>" timer, "a:<time> <name>" alarm (snoozing)
RINGING = []                     # [{"key", "name", "text", "since": ticks}]
ON_CHANGE = []                   # f(): draw again
WAIT = [None]                    # f() -> True: somebody else uses the sound right now, the next tone waits (app.py)
SAVE = [None]                    # f(): save the settings (app.py)
_ST = {"minute": None, "tone": None, "tones": 0, "save": False, "store": False, "stored": None}


def _reset():
    RUN.clear()
    RINGING[:] = []
    _ST.update(minute=None, tone=None, tones=0, save=False, store=False, stored=None)


# ---------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------
def check_timers(lst):
    if not isinstance(lst, list) or len(lst) > MAX_TIMERS:
        raise ValueError("timers: a list with up to {} entries is needed".format(MAX_TIMERS))
    out = []
    for e in lst:
        name = str(e.get("name") or "").strip()[:NAME_MAX].strip() if isinstance(e, dict) else ""
        if not name:
            raise ValueError("timers: name missing")
        if any(x["name"] == name for x in out):
            raise ValueError("timers: name used twice")
        if type(e.get("min")) is not int or not 1 <= e["min"] <= MAX_MIN:
            raise ValueError("timers: minutes must be a whole number 1-1440")
        out.append({"name": name, "min": e["min"]})
    return out


def _minute(s):
    p = str(s or "").split(":")
    if len(p) != 2 or not (p[0].isdigit() and p[1].isdigit()) or int(p[0]) > 23 or int(p[1]) > 59:
        raise ValueError("alarms: time as HH:MM expected")
    return int(p[0]) * 60 + int(p[1])


def check_alarms(lst):
    if not isinstance(lst, list) or len(lst) > MAX_ALARMS:
        raise ValueError("alarms: a list with up to {} entries is needed".format(MAX_ALARMS))
    out = []
    for e in lst:
        if not isinstance(e, dict) or not isinstance(e.get("on"), bool) or not isinstance(e.get("days"), list) \
                or any(type(x) is not int or not 0 <= x <= 6 for x in e["days"]):
            raise ValueError("alarms: object expected")
        m = _minute(e.get("time"))
        a = {"name": str(e.get("name") or "").strip()[:NAME_MAX].strip(), "time": "{:02d}:{:02d}".format(m // 60, m % 60),
             "days": sorted(set(e["days"])), "on": e["on"]}
        if any(alarm_key(x) == alarm_key(a) for x in out):
            raise ValueError("alarms: entered twice")
        out.append(a)
    return out


def check_volume(v):
    if type(v) is not int or not 5 <= v <= 100:
        raise ValueError("alarm volume: 5-100 %")
    return v


def _app(cfg):
    return (cfg or {}).get("app") or {}


def timers(cfg):
    return _app(cfg).get("timers") or []


def alarms(cfg):
    return _app(cfg).get("alarms") or []


def alarm_key(a):
    return "a:{} {}".format(a["time"], a["name"])


def days_text(days):
    days = list(days)
    if days in ([], [0, 1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4], [5, 6]):
        return {0: "once", 7: "daily", 5: "Mon-Fri", 2: "Sat-Sun"}[len(days)]
    return " ".join(DAY_NAMES[i][:2] for i in days)


# ---------------------------------------------------------------------
# Start, stop
# ---------------------------------------------------------------------
def _changed(store=True):
    if store:
        _ST["store"] = True
    for f in ON_CHANGE:
        f()


def start(key, name, seconds, text):
    RUN[key] = {"name": name, "end": hal.ticks_add(hal.ticks_ms(), int(seconds) * 1000), "text": text}
    _changed()


def left(key):
    """Remaining seconds, rounded up, or None if it is not running"""
    r = RUN.get(key)
    return None if r is None else max(0, (hal.ticks_diff(r["end"], hal.ticks_ms()) + 999) // 1000)


def left_text(s):
    return "{}:{:02d}:{:02d}".format(s // 3600, s // 60 % 60, s % 60) if s >= 3600 else "{}:{:02d}".format(s // 60, s % 60)


def tap_timer(cfg, name):
    key = "t:" + name
    if key in RUN:
        del RUN[key]
        _changed()
        return True
    for e in timers(cfg):
        if e["name"] == name:
            start(key, name, e["min"] * 60, "Timer {} min".format(e["min"]))
            return True
    return False


def tap_alarm(cfg, key):
    """On/off; while it is snoozing: do not ring again"""
    if key in RUN:
        del RUN[key]
        _changed()
        return True
    for a in alarms(cfg):
        if alarm_key(a) == key:
            a["on"] = not a["on"]
            _ST["save"] = True
            return True
    return False


def answer(snooze):
    """Tap while it rings"""
    if RINGING:
        r = RINGING.pop(0)
        _ST["tone"] = None
        if RINGING:
            RINGING[0]["since"] = hal.ticks_ms()
        if snooze:
            start(r["key"], r["name"], SNOOZE_S, r["text"])
        _changed(False)


def _ring(key, name, text):
    if not any(r["key"] == key for r in RINGING):
        RINGING.append({"key": key, "name": name, "text": text, "since": hal.ticks_ms()})
        _changed(False)


# ---------------------------------------------------------------------
# Every 200 ms
# ---------------------------------------------------------------------
def _clock(cfg):
    if not ntp_clock.is_synced():
        _ST["minute"] = None
        return
    lt = ntp_clock.local_time(cfg)[0]
    now = lt[3] * 60 + lt[4]
    last = _ST["minute"]
    if now == last:
        return
    _ST["minute"] = now
    gap = 1 if last is None else (now - last) % 1440
    if gap > 5:                                          # the clock was set: do not catch up
        gap = 1
    for m in range(now - gap + 1, now + 1):
        wd = lt[6] if m >= 0 else (lt[6] - 1) % 7
        for a in alarms(cfg):
            if a["on"] and _minute(a["time"]) == m % 1440 and (not a["days"] or wd in a["days"]):
                if not a["days"]:
                    a["on"] = False
                    _ST["save"] = True
                RUN.pop(alarm_key(a), None)
                _ring(alarm_key(a), a["name"] or "Alarm", "Alarm " + a["time"])


def tick(cfg):
    now = hal.ticks_ms()
    for k in [k for k, r in RUN.items() if hal.ticks_diff(r["end"], now) <= 0]:
        r = RUN.pop(k)
        _ST["store"] = True
        _ring(k, r["name"], r["text"])
    _clock(cfg)
    if RINGING and hal.ticks_diff(now, RINGING[0]["since"]) < SOUND_S * 1000 \
            and not (WAIT[0] and WAIT[0]()) and (_ST["tone"] is None or hal.ticks_diff(now, _ST["tone"]) >= TONE_EVERY_MS):
        _ST["tone"] = now
        _ST["tones"] += 1
        f, ms = TONES[_ST["tones"] % len(TONES)]
        hal.beep(f, ms, volume(cfg))


def volume(cfg):
    return (_app(cfg).get("alarm_volume") or 60) * 255 // 100


# ---------------------------------------------------------------------
# File for a restart
# ---------------------------------------------------------------------
def load():
    """Read the file; the timers go on as soon as the clock is right (restore)."""
    try:
        with open(config_store.path(FILE)) as f:
            d = json.load(f)
        _ST["stored"] = [e for e in d if isinstance(e, dict) and isinstance(e.get("key"), str) and type(e.get("end")) is int]
    except (OSError, ValueError, TypeError):
        _ST["stored"] = []


def restore():
    now = int(ntp_clock.unix_time())
    for e in _ST["stored"]:
        name, text = str(e.get("name") or "Timer"), str(e.get("text") or "")
        if e["key"] in RUN:
            continue
        if now < e["end"] <= now + MAX_MIN * 60:
            start(e["key"], name, e["end"] - now, text)
        elif 0 <= now - e["end"] <= LATE_S:
            _ST["store"] = True
            _ring(e["key"], name, text + ", some time ago")
    _ST["stored"] = None


def store():
    now, t = int(ntp_clock.unix_time()), hal.ticks_ms()
    lst = [{"key": k, "name": r["name"], "text": r["text"], "end": now + hal.ticks_diff(r["end"], t) // 1000} for k, r in RUN.items()]
    p = config_store.path(FILE)
    try:
        with open(p + ".tmp", "w") as f:
            json.dump(lst, f)
        os.rename(p + ".tmp", p)
    except OSError as e:
        print("timers not stored:", e)


async def run(get_cfg):
    load()
    while True:
        if ntp_clock.is_synced():
            if _ST["stored"] is not None:
                restore()
            if _ST["store"]:
                _ST["store"] = False
                store()
        if _ST["save"]:
            _ST["save"] = False
            try:
                SAVE[0]()
            except OSError as e:
                print("alarms not saved:", e)
        try:
            tick(get_cfg())
        except Exception as e:                           # the alarm clock must go on in any case
            print("timers:", repr(e))
        await hal.sleep_ms(200)
