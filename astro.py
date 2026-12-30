"""
Sun and moon, calculated on the device (no internet): rise and set for a place, phase, next full and new moon.

Short series (Astronomical Almanac, Meeus): sun about 0.01 degrees, moon about 0.2 degrees, so rise and set are within a few minutes.
The device calculates with 32 bit numbers: the days since 2000 are a whole number and only the rest is a fraction, whole
turns are removed before anything is added (lin). All times are Unix time in whole seconds.
"""

from math import asin, atan2, cos, pi, sin

RAD = pi / 180
PHASES = ("New moon", "Waxing crescent", "First quarter", "Waxing gibbous", "Full moon", "Waning gibbous", "Last quarter", "Waning crescent")
MONTH_DEG = 12.19075             # moon against sun, degrees per day


def _days(u):
    """Unix time -> whole days and rest since 2000-01-01 12:00 UTC"""
    return u // 86400 - 10957, (u % 86400) / 86400 - 0.5


def _lin(c, whole, rest, n, f):
    """(c + (whole + rest) * days) in 0..360, whole = whole degrees per day"""
    return (c + (whole * n) % 360 + rest * n + (whole + rest) * f) % 360


def _sun_lon(n, f):
    g = _lin(357.528, 0, 0.9856003, n, f) * RAD
    return (_lin(280.460, 0, 0.9856474, n, f) + 1.915 * sin(g) + 0.020 * sin(2 * g)) % 360


def _moon(n, f):
    """-> ecliptic longitude, latitude, horizontal parallax (degrees)"""
    lo = _lin(218.316, 13, 0.176396, n, f)
    m = _lin(134.963, 13, 0.064993, n, f) * RAD                 # anomaly of the moon
    ms = _lin(357.528, 0, 0.9856003, n, f) * RAD                # anomaly of the sun
    a = _lin(93.272, 13, 0.229350, n, f) * RAD                  # distance from the node
    e = 2 * _lin(297.850, 12, 0.190749, n, f) * RAD             # twice the elongation
    lon = (lo + 6.289 * sin(m) + 1.274 * sin(e - m) + 0.658 * sin(e) + 0.214 * sin(2 * m) - 0.186 * sin(ms) - 0.114 * sin(2 * a)
           + 0.059 * sin(e - 2 * m) + 0.057 * sin(e - m - ms) + 0.053 * sin(e + m) + 0.046 * sin(e - ms) - 0.041 * sin(ms - m)
           - 0.035 * sin(e / 2) - 0.030 * sin(m + ms)) % 360
    lat = 5.128 * sin(a) + 0.281 * sin(m + a) + 0.278 * sin(m - a) + 0.173 * sin(e - a) + 0.055 * sin(e - m + a) + 0.046 * sin(e - m - a)
    return lon, lat, 0.9508 + 0.0518 * cos(m) + 0.0095 * cos(e - m) + 0.0078 * cos(e)


def height(body, u, lat, lon):
    """Height above the horizon in degrees, counted so that 0 = rise or set of the upper edge. body = "sun" or "moon" """
    n, f = _days(u)
    if body == "sun":
        el, eb, h0 = _sun_lon(n, f), 0.0, -0.833
    else:
        el, eb, par = _moon(n, f)
        h0 = 0.7275 * par - 0.5667
    el, eb, ob = el * RAD, eb * RAD, 23.437 * RAD
    x, y, z = cos(eb) * cos(el), cos(eb) * sin(el), sin(eb)
    y, z = y * cos(ob) - z * sin(ob), y * sin(ob) + z * cos(ob)
    ha = (_lin(280.4606, 0, 0.98564737, n, 0) + 360.98564737 * f + lon) * RAD - atan2(y, x)
    s = sin(lat * RAD) * z + cos(lat * RAD) * (1 - z * z) ** 0.5 * cos(ha)
    return asin(max(-1.0, min(1.0, s))) / RAD - h0


def rise_set(body, t0, t1, lat, lon):
    """First rise and first set between two times -> (Unix time or None, Unix time or None)"""
    out = [None, None]
    a, ha = t0, height(body, t0, lat, lon)
    while a < t1:
        b = min(a + 3600, t1)
        hb = height(body, b, lat, lon)
        i = 0 if ha < 0 <= hb else (1 if hb < 0 <= ha else None)
        if i is not None and out[i] is None:
            lo, hi = a, b
            while hi - lo > 20:
                mid = (lo + hi) // 2
                if (height(body, mid, lat, lon) >= 0) == (i == 0):
                    hi = mid
                else:
                    lo = mid
            out[i] = hi
        a, ha = b, hb
    return out[0], out[1]


def elongation(u):
    """Angle between moon and sun: 0 = new moon, 90 = first quarter, 180 = full moon"""
    n, f = _days(u)
    return (_moon(n, f)[0] - _sun_lon(n, f)) % 360


def lit(e):
    """Lit part of the disc in percent"""
    return 50 * (1 - cos(e * RAD))


def phase_name(e):
    q = (e + 6) % 90                                            # the four main phases: 6 degrees = half a day around them
    return PHASES[int((e + 6) % 360 // 90) * 2 + (0 if q < 12 else 1)]


def next_phase(u, target):
    """Time of the next new (0) or full moon (180)"""
    t = u + int((target - elongation(u)) % 360 / MONTH_DEG * 86400)
    for _ in range(4):
        t += int(((target - elongation(t) + 180) % 360 - 180) / MONTH_DEG * 86400)
    return t


def day_start(u, local):
    """Start of the local day; local(Unix time) -> time tuple. Also right on the days when the clock changes."""
    lt = local(u)
    s = u - lt[3] * 3600 - lt[4] * 60 - lt[5]
    h = local(s)[3]
    return s + 3600 if h == 23 else s - h * 3600
