"""
State of a data source on the internet (weather, markets): last good value, error, next fetch.

After an error it tries again after 1, 2, 4, 8, 15 min. The last good value stays for hold_s, marked as
out of date (kind "stale"), afterwards there is no value any more. If the key changes (another place),
the state starts again -- old values never appear under a new name.
"""

import hal
import httpc


class Feed:
    def __init__(self):
        self._reset(None)

    def _reset(self, key):
        self.key = key
        self.ok = None
        self.data = None
        self.error = ""
        self.mono = None             # ticks_ms of the last good fetch
        self.next = None
        self.fails = 0

    def due(self, key):
        if key != self.key:
            self._reset(key)
        return self.next is None or hal.ticks_diff(hal.ticks_ms(), self.next) >= 0

    async def load(self, key, get, every_s, hold_s):
        """Wait for get() -> state. get returns finished data or raises OSError/ValueError."""
        if key != self.key:
            self._reset(key)
        try:
            data = await get()
        except Exception as e:
            if key != self.key:
                return
            self.ok = False
            self.fails += 1
            self.error = (str(e) if isinstance(e, ValueError) else httpc.describe(e))[:120]
            now = hal.ticks_ms()
            if self.mono is not None and hal.ticks_diff(now, self.mono) > hold_s * 1000:
                self.data = self.mono = None
            self.next = hal.ticks_add(now, min(60 << min(self.fails - 1, 4), 900) * 1000)
            return
        if key != self.key:          # changed during the fetch: the answer belongs to the old place
            return
        now = hal.ticks_ms()
        self.ok, self.data, self.error, self.mono, self.fails = True, data, "", now, 0
        self.next = hal.ticks_add(now, every_s * 1000)

    def view(self, key):
        """-> {"kind": wait|ok|stale|error, "data", "age_s", "error"}"""
        if key != self.key or self.ok is None:
            return {"kind": "wait", "data": None, "age_s": None, "error": ""}
        age = None if self.mono is None else hal.ticks_diff(hal.ticks_ms(), self.mono) // 1000
        kind = "ok" if self.ok else ("stale" if self.data is not None else "error")
        return {"kind": kind, "data": self.data, "age_s": age, "error": self.error}


def num(v, lo, hi):
    """Number in the allowed range, otherwise None (also NaN, text, bool)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        return None
    return v


_SAFE = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~"


def quote(s):
    return "".join(chr(b) if chr(b) in _SAFE else "%{:02X}".format(b) for b in str(s).encode())


def search_text(q):
    """Check the search text from the address line (still %-encoded); it goes to the service unchanged."""
    q = str(q or "")
    if not q or len(q) > 90 or any(c not in _SAFE and c not in "%+" for c in q):
        raise ValueError("search: 1-30 characters")
    return q


_MON = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def unix(y, mo, d, h=0, mi=0, s=0):
    """UTC date -> Unix time, independent of the epoch of the device."""
    y2, m2 = (y - 1, mo + 9) if mo < 3 else (y, mo - 3)
    days = 365 * y2 + y2 // 4 - y2 // 100 + y2 // 400 + (153 * m2 + 2) // 5 + d - 719469
    return days * 86400 + h * 3600 + mi * 60 + s


def parse_time(s):
    """"2026-12-27T10:10:11+01:00" (ISO) or "Sun, 27 Dec 2026 10:14:39 +0100" (RSS) -> Unix time or None."""
    s = str(s or "").strip()
    try:
        if s[4:5] == "-":
            t, y, mo, d = s[11:], int(s[:4]), int(s[5:7]), int(s[8:10])
        else:
            p = s.replace(",", " ").split()
            if not p[0].isdigit():
                p = p[1:]
            t, y, mo, d = " ".join(p[3:]), int(p[2]), _MON.index(p[1][:3].lower()) + 1, int(p[0])
            y += 2000 if y < 100 else 0
        if not (2000 <= y < 2100 and 1 <= mo <= 12 and 1 <= d <= 31):
            return None
        sec = int(t[6:8]) if t[5:6] == ":" else 0
        r = unix(y, mo, d, int(t[:2]), int(t[3:5]), sec)
        for sign in "+-":
            if sign in t[5:]:
                z = t[t.rfind(sign) + 1:].replace(":", "")
                off = int(z[:2]) * 3600 + int(z[2:4] or 0) * 60
                return r - off if sign == "+" else r + off
        return r
    except (ValueError, IndexError):
        return None
