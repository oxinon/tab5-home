"""
Display pages of Tab5 Home: one page "board1" ... "board6" per dashboard (tiles: tiles.py).

ORDER and TITLES follow the settings (app.BOARDS); sync() builds them again after every change.
draw(d, name, cfg, full) is a generator (yield after some drawing calls); full=False only refreshes
the values. touch() -> True if the page handles the tap; "full" = draw the page again,
("goto", page) = change the page.
"""

import ai_widget
import app
import atom_switch
import hal
import homeserver
import screens
import tiles
import timers
import wled

ORDER = []
TITLES = {}


def sync():
    ORDER[:] = ["board{}".format(i + 1) for i in range(len(app.BOARDS))]
    TITLES.clear()
    for n, b in zip(ORDER, app.BOARDS):
        TITLES[n] = ai_widget.to_ascii(b["name"])
    screens.REDRAW[0] = True


def _index(name):
    return ORDER.index(name) if name in ORDER else None


def draw(d, name, cfg, full=True):
    i = _index(name)
    if i is not None:
        yield from tiles.draw_board(d, i, app.BOARDS[i], cfg, screens.TOP, full)


def touch(name, x, y, cfg):
    i = _index(name)
    return i is not None and tiles.touch_board(i, app.BOARDS[i], cfg, screens.TOP, x, y)


def _refresh():
    screens.REFRESH_AT[0] = hal.ticks_ms()


def shows_seconds(name):
    i = _index(name)
    return i is not None and tiles.shows_seconds(app.BOARDS[i])


def live_ms(name):
    i = _index(name)
    return 0 if i is None else tiles.live_ms(app.BOARDS[i])


def draw_live(d, name, cfg):
    i = _index(name)
    if i is not None:
        yield from tiles.draw_live(d, i, app.BOARDS[i], cfg, screens.TOP)


app.ON_BOARDS.append(sync)
homeserver.ON_CHANGE.append(_refresh)
wled.ON_CHANGE.append(_refresh)
atom_switch.ON_CHANGE.append(_refresh)
timers.ON_CHANGE.append(_refresh)
