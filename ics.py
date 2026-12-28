"""
Read iCalendar (RFC 5545) in pieces: Parser.feed(bytes) as often as needed, then result(). Only events of the next
DAYS days are kept; the memory needed does not depend on the size of the file.

Can do: all day, UTC, time zones from VTIMEZONE (otherwise the zone of the device counts), DTEND/DURATION, RRULE DAILY/WEEKLY/
MONTHLY/YEARLY with INTERVAL, COUNT, UNTIL, BYDAY (also 2MO, -1FR), BYMONTHDAY, BYMONTH, WKST, and EXDATE, not RDATE, single
changed or cancelled events (RECURRENCE-ID). Other rules are counted ("skipped"), not guessed.
Times: days since 1970 and seconds since midnight in the zone of the event, from these the Unix time.
"""

import ai_widget
import hal
import ntp_clock
from feed import unix

DAYS = 30
KEEP = 60
_WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_WANT = (b"DTSTART", b"DTEND", b"DURATION", b"RRULE", b"EXDATE", b"RECURRENCE-ID", b"UID", b"SUMMARY", b"STATUS")
_TZ = (b"TZID", b"DTSTART", b"TZOFFSETFROM", b"TZOFFSETTO", b"RRULE")


def days_of(y, m, d):
    return unix(y, m, d) // 86400


def civil(n):
    """Days since 1970 -> (year, month, day)"""
    n += 719468
    era = n // 146097
    doe = n - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    m = mp + 3 if mp < 10 else mp - 9
    return yoe + era * 400 + (1 if m <= 2 else 0), m, doy - (153 * mp + 2) // 5 + 1


def _month_len(y, m):
    return days_of(y + m // 12, m % 12 + 1, 1) - days_of(y, m, 1)


def _naive(u, general):
    lt = ntp_clock.local_time_from_epoch(u - ntp_clock._EPOCH_OFFSET, general)
    return unix(lt[0], lt[1], lt[2], lt[3], lt[4], lt[5])


def local_day(u, general):
    """Unix time -> day (since 1970) by the clock of the device"""
    return _naive(u, general) // 86400


def from_local(t, general):
    """Local time of the device (as if it were UTC) -> Unix time"""
    u = t - int(general.get("utc_offset", 1) * 3600)
    return u - (_naive(u, general) - t)


def _date(v):
    """20261227 / 20261227T101500 / ...Z -> (day, second or None, UTC?)"""
    day = days_of(int(v[:4]), int(v[4:6]), int(v[6:8]))
    if len(v) < 15:
        return day, None, False
    return day, int(v[9:11]) * 3600 + int(v[11:13]) * 60 + int(v[13:15]), v[15:16] == "Z"


def _duration(v):
    """P1DT2H30M / PT15M / P2W -> seconds"""
    n, s = "", 0
    for c in v:
        if c.isdigit():
            n += c
        elif c in "WDHMS":
            s += int(n or 0) * {"W": 604800, "D": 86400, "H": 3600, "M": 60, "S": 1}[c]
            n = ""
    return 0 if v.startswith("-") else s


def _nth(day, y, m, d):
    """(n from the start, n from the end) of the weekday in the month"""
    return (d - 1) // 7 + 1, -((_month_len(y, m) - d) // 7 + 1)


class Rule:
    """RRULE; ok=False: contains something that is not implemented here."""

    def __init__(self, text):
        p = dict(x.split("=", 1) for x in text.upper().split(";") if "=" in x)
        self.freq = p.get("FREQ")
        self.iv = max(1, int(p.get("INTERVAL", 1)))
        self.count = int(p["COUNT"]) if "COUNT" in p else None
        self.until = _date(p["UNTIL"]) if "UNTIL" in p else None
        self.wkst = _WD[p.get("WKST", "MO")]
        self.month = [int(x) for x in p["BYMONTH"].split(",")] if "BYMONTH" in p else None
        self.mday = [int(x) for x in p["BYMONTHDAY"].split(",")] if "BYMONTHDAY" in p else None
        self.wd = [(int(x[:-2] or 0), _WD[x[-2:]]) for x in p["BYDAY"].split(",")] if "BYDAY" in p else None
        known = ("FREQ", "INTERVAL", "COUNT", "UNTIL", "WKST", "BYMONTH", "BYMONTHDAY", "BYDAY")
        self.ok = self.freq in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY") and all(k in known for k in p)
        if self.freq == "MONTHLY" and "BYSETPOS" in p and self.wd and len(self.wd) == 1 and not self.wd[0][0] and not self.mday \
                and "," not in p["BYSETPOS"]:
            self.wd = [(int(p["BYSETPOS"]), self.wd[0][1])]                 # "the 2nd Monday" as Outlook writes it
            self.ok = all(k in known or k == "BYSETPOS" for k in p)
        if self.freq == "YEARLY" and self.wd and not self.month:
            self.ok = False                                                 # n-th weekday of the year

    def match(self, d, s, sy, sm, sd):
        """Does day d match the rule? s = first day, (sy, sm, sd) the same as a date"""
        f, wd = self.freq, (d + 3) % 7
        if f == "DAILY" and (d - s) % self.iv:
            return False
        if f == "WEEKLY":
            sw = (s + 3) % 7
            if ((d - (wd - self.wkst) % 7) - (s - (sw - self.wkst) % 7)) // 7 % self.iv:
                return False
            if not (any(w == wd for _, w in self.wd) if self.wd else wd == sw):
                return False
            return not self.month or civil(d)[1] in self.month
        if f == "DAILY" and not (self.wd or self.mday or self.month):
            return True
        y, m, dd = civil(d)
        if self.month and m not in self.month:
            return False
        if f == "MONTHLY" and ((y - sy) * 12 + m - sm) % self.iv:
            return False
        if f == "YEARLY" and ((y - sy) % self.iv or not self.month and m != sm):
            return False
        if self.mday and dd not in self.mday and dd - _month_len(y, m) - 1 not in self.mday:
            return False
        if self.wd:
            a, b = _nth(d, y, m, dd)
            return any(w == wd and n in (0, a, b) for n, w in self.wd)
        return bool(self.mday) or f == "DAILY" or dd == sd

    def over(self, s, lo):
        """With COUNT, certainly over before day lo? (rough upper limit)"""
        n = self.count * self.iv
        if self.month or self.mday or self.freq == "DAILY" and self.wd:
            return False
        return s + (n if self.freq == "DAILY" else (n + 1) * 7 if self.freq == "WEEKLY" else (n + 1) * 62 if self.freq == "MONTHLY"
                    else (n + 1) * 366 * 4) < lo


class Parser:
    def __init__(self, now, general):
        self.now, self.general = now, general
        self.d0 = local_day(now, general)
        self.d1 = self.d0 + DAYS
        self.buf = b""
        self.line = None                 # line that has begun (may go on in the next one)
        self.ev = self.tz = self.sub = None
        self.depth = 0
        self.zones = {}
        self.out = []
        self.moved = set()               # (UID, original start) of single changed events
        self.skipped = 0
        self.seen = self.ended = False

    async def feed(self, chunk):
        parts = (self.buf + chunk).split(b"\n")
        self.buf = parts.pop()
        if len(self.buf) > 4096:
            self.buf = self.buf[:4096]
        for ln in parts:
            if ln[:1] in (b" ", b"\t"):
                if self.line is not None and len(self.line) < 2000:
                    self.line += ln[1:].rstrip(b"\r")
                continue
            if self.line is not None:
                await self._line(self.line)
            self.line = ln.rstrip(b"\r")
            if self.ev is not None and not self.line.startswith(_WANT) and not self.line.startswith((b"BEGIN:", b"END:")):
                self.line = None         # description, attendees ...: do not even collect them

    async def _line(self, ln):
        if ln.startswith(b"BEGIN:"):
            what = ln[6:].strip()
            if self.ev is not None:
                self.depth += 1          # VALARM inside the event
            elif what == b"VEVENT":
                self.ev, self.depth = {}, 0
            elif what == b"VTIMEZONE":
                self.tz = {"id": "", "rules": []}
            elif self.tz is not None:
                self.sub = {}
            elif what == b"VCALENDAR":
                self.seen = True
            return
        if ln.startswith(b"END:"):
            what = ln[4:].strip()
            if self.ev is not None and self.depth:
                self.depth -= 1
            elif self.ev is not None:
                ev, self.ev = self.ev, None
                try:
                    await self._event(ev)
                except (ValueError, KeyError, IndexError):
                    self.skipped += 1
            elif self.sub is not None:
                try:
                    self.tz["rules"].append(self._tz_rule(self.sub))
                except (ValueError, KeyError, IndexError):
                    pass
                self.sub = None
            elif self.tz is not None and what == b"VTIMEZONE":
                if self.tz["rules"]:
                    self.zones[self.tz["id"]] = self.tz["rules"]
                self.tz = None
            elif what == b"VCALENDAR":
                self.ended = True
            return
        box = self.ev if self.ev is not None and not self.depth else self.sub if self.sub is not None else self.tz
        if box is None or self.ev is not None and self.depth:
            return
        i, quoted = 0, False
        for i in range(len(ln)):         # first colon outside of "..."
            c = ln[i]
            if c == 34:
                quoted = not quoted
            elif c == 58 and not quoted:
                break
        else:
            return
        head = ln[:i].decode().split(";")
        name = head[0].upper().encode()
        if name not in (_WANT if self.ev is not None else _TZ):
            return
        par = {}
        for p in head[1:]:
            if "=" in p:
                k, v = p.split("=", 1)
                par[k.upper()] = v.strip('"')
        if name == b"SUMMARY":
            val = ln[i + 1:i + 400]
        else:
            val = ln[i + 1:].decode().strip()
        if name == b"TZID" and self.sub is None and self.ev is None:
            self.tz["id"] = val
        elif name == b"EXDATE":
            box.setdefault(name, []).append((val, par))
        else:
            box[name] = (val, par)

    # -- Time zones -----------------------------------------------------
    def _tz_rule(self, sub):
        def off(v):
            s = int(v[1:3]) * 3600 + int(v[3:5]) * 60
            return -s if v[0] == "-" else s
        day, sec, _ = _date(sub[b"DTSTART"][0])
        r = Rule(sub[b"RRULE"][0]) if b"RRULE" in sub else None
        if r and not (r.freq == "YEARLY" and r.month and r.wd):
            r = None
        return {"from": day * 86400 + (sec or 0), "to": off(sub[b"TZOFFSETTO"][0]), "rule": r, "sec": sec or 0}

    def _offset(self, rules, t):
        """UTC offset for local time t (as if it were UTC): the last change before it counts."""
        best, res = None, rules[0]["to"]
        y = civil(t // 86400)[0]
        for z in rules:
            cand = [z["from"]]
            r = z["rule"]
            if r:
                n, w = r.wd[0]
                for yy in (y - 1, y):
                    first, ln = days_of(yy, r.month[0], 1), _month_len(yy, r.month[0])
                    if n < 0:
                        last = first + ln - 1
                        d = last - ((last + 3) % 7 - w) % 7 + (n + 1) * 7
                    else:
                        d = first + (w - (first + 3) % 7) % 7 + (max(n, 1) - 1) * 7
                    if not r.until or d <= r.until[0]:
                        cand.append(d * 86400 + z["sec"])
            for c in cand:
                if z["from"] <= c <= t and (best is None or c > best):
                    best, res = c, z["to"]
        return res

    def _unix(self, day, sec, utc, tzid):
        t = day * 86400 + sec
        if utc or tzid in ("UTC", "Etc/UTC", "GMT"):
            return t
        rules = self.zones.get(tzid)
        return t - self._offset(rules, t) if rules else from_local(t, self.general)

    # -- Events ---------------------------------------------------------
    async def _event(self, ev):
        val, par = ev[b"DTSTART"]
        day, sec, utc = _date(val)
        tzid = par.get("TZID", "")
        allday = sec is None
        # duration: in days if all day, otherwise in seconds
        if b"DTEND" in ev:
            v, p = ev[b"DTEND"]
            e = _date(v)
            dur = e[0] - day if allday else self._unix(e[0], e[1] or 0, e[2], p.get("TZID", "")) - self._unix(day, sec, utc, tzid)
        else:
            dur = _duration(ev[b"DURATION"][0]) if b"DURATION" in ev else 0
            dur = dur // 86400 if allday else dur
        dur = max(1 if allday else 0, dur)
        uid = ev.get(b"UID", ("", None))[0]
        gone = ev.get(b"STATUS", ("", None))[0].upper() == "CANCELLED"

        def key(d, s, u, z):
            return d if s is None else self._unix(d, s, u, z)

        def add(d, single):
            a = d if allday else self._unix(d, sec, utc, tzid)
            if allday:
                if d + dur <= self.d0 or d > self.d1:
                    return
            elif max(a + dur, a + 60) <= self.now or a > self.now + DAYS * 86400:
                return
            self.out.append((from_local(d * 86400, self.general) if allday else a, None if single else (uid, a), allday, a, a + dur, title))

        def title_text():
            b = ev.get(b"SUMMARY", (b"", None))[0]
            try:
                t = b.decode()
            except ValueError:           # cut in the middle of a character
                t = "".join(chr(c) for c in b if c < 128)
            for x, y in (("\\n", " "), ("\\N", " "), ("\\,", ","), ("\\;", ";"), ("\\\\", "\\")):
                t = t.replace(x, y)
            return ai_widget.to_ascii(" ".join(t.split()))[:120] or "(no title)"
        if b"RECURRENCE-ID" in ev:
            v, p = ev[b"RECURRENCE-ID"]
            r = _date(v)
            if self.d0 - 60 <= r[0] <= self.d1 + 2:
                self.moved.add((uid, key(r[0], r[1], r[2], p.get("TZID", ""))))
        if gone:
            return
        dur_days = dur if allday else dur // 86400 + 1
        lo, hi = max(day, self.d0 - dur_days - 1), self.d1 + 1
        if b"RRULE" not in ev or b"RECURRENCE-ID" in ev:
            if day + dur_days + 1 >= self.d0 and day <= hi:
                title = title_text()
                add(day, True)
            return
        if day > hi:
            return
        r = Rule(ev[b"RRULE"][0])
        if r.until and r.until[0] + 1 < lo or r.ok and r.count is not None and r.over(day, lo):
            return
        if not r.ok:
            self.skipped += 1
            return
        title = title_text()
        ex = set()
        for v, p in ev.get(b"EXDATE", ()):
            for x in v.split(","):
                q = _date(x.strip())
                if q[0] >= lo - 1:
                    ex.add(key(q[0], q[1], q[2], p.get("TZID", "")))
        first = civil(day)
        n = 0
        d = day if r.count is not None else lo
        while d <= hi:
            if r.match(d, day, *first):
                n += 1
                if r.count is not None and n > r.count:
                    break
                if d >= lo:
                    k = key(d, sec, utc, tzid)
                    if r.until and (d > r.until[0] if allday or r.until[1] is None else k > self._unix(r.until[0], r.until[1], r.until[2], tzid)):
                        break
                    if k not in ex:
                        add(d, False)
            d += 1
            if (d - lo) % 40 == 0:
                await hal.sleep_ms(0)
        if len(self.out) > 6 * KEEP:     # reserve for changes that are reported later (moved)
            self.out.sort(key=lambda o: o[0])
            del self.out[3 * KEEP:]

    async def result(self):
        """-> {"events": [{"title", "allday", "a", "b", "sort"}], "skipped"}; a/b: days or Unix time, b exclusive"""
        if self.line is not None:
            await self._line(self.line)
            self.line = None
        if self.buf.strip():
            await self._line(self.buf.strip())
        if not self.seen:
            raise ValueError("answer is not a calendar")
        if not self.ended:
            raise ValueError("calendar is incomplete")
        lst = sorted((o for o in self.out if o[1] is None or o[1] not in self.moved), key=lambda o: o[0])[:KEEP]
        return {"events": [{"title": o[5], "allday": o[2], "a": o[3], "b": o[4], "sort": o[0]} for o in lst], "skipped": self.skipped}
