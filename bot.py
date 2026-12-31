"""AI-Bot: the conversation. Listen, ask the server, show and speak the answer; the tile (tiles_bot.py) only reads S. From our CoreP4X bot.

The microphone is only on while the tile can be seen (SEEN): on another page or while a timer rings the conversation ends. Recordings are never stored."""
import gc
import json

import bot_audio as audio
import bot_link as server
import hal
from bot_link import conf
from bot_text import clean, shown

IDLE, LISTEN, THINK, SPEAK, ERROR = "idle", "listen", "think", "speak", "error"
S = {"mode": IDLE, "note": "", "level": 0, "question": "", "answer": "", "step": "", "version": 0, "spoken": None}      # spoken: ticks when the voice began
_task = None
_finish = [False]
_skip = [False]                             # the answer has been touched: only this answer ends, not the conversation
NEW = [False]                               # the next question starts a new conversation
SEEN = [None]                               # ticks of the last picture of the tile
HIDDEN_MS = 2500
MAX_TEXT = 6000
MAX_ROUNDS = 30                             # without a touch: a television must not talk to the assistant all night
STEPS = {"find_devices": ("Searching the network", "devices found"), "read_modbus": ("Reading Modbus values", "Values read"),
         "search_documents": ("Searching the documents", "passages found")}


def _set(**kw):
    S.update(kw)
    S["version"] += 1


class Hidden(Exception):
    """Nobody can see any more that the microphone is on"""


def visible():
    return SEEN[0] is not None and hal.ticks_diff(hal.ticks_ms(), SEEN[0]) < HIDDEN_MS


def busy():
    return _task is not None and not _task.done()


def _heard(v):
    if not visible():
        raise Hidden
    S["level"] = v


def touch():
    """The face has been touched: start, finish the question, or stop the answer (then it is your turn, if the conversation goes on)."""
    global _task
    if S["mode"] == LISTEN:
        _finish[0] = True
    elif S["mode"] in (THINK, SPEAK):
        _skip[0] = S["mode"] == SPEAK and conf()["go_on"]
        if _task is not None and not _task.done():
            _task.cancel()
    elif not server.paired():
        _set(mode=ERROR, note="Not paired yet, see page AI-Bot")
    elif _task is None or _task.done():
        _task = hal.asyncio.create_task(_talk())


def stop():
    _skip[0] = False
    if _task is not None and not _task.done():
        _task.cancel()


def new_chat():
    stop()
    NEW[0] = True
    _set(mode=IDLE, note="New conversation", question="", answer="", step="")


async def _talk():
    """The conversation: one round after the other until nobody answers, somebody says goodbye, touches the display, or something fails."""
    missed = 0
    try:
        for n in range(MAX_ROUNDS):
            if n:
                if not visible():
                    raise Hidden
                gc.collect()
                await audio.chime()
            heard = await _round(n > 0)
            missed = 0 if heard else missed + 1
            if heard is None or missed > 1 or not conf()["go_on"]:
                return
        _set(mode=IDLE, note="Touch to go on", level=0)
    except hal.asyncio.CancelledError:
        _set(mode=IDLE, note="Stopped", level=0)
        raise
    except Hidden:
        _set(mode=IDLE, note="Touch to go on", level=0)
    except (OSError, ValueError) as e:
        _set(mode=ERROR, note=str(e) or "Error", level=0)
    except Exception as e:
        print("bot:", repr(e))
        _set(mode=ERROR, note="Internal error", level=0)


async def _round(more):
    """One question and its answer. more: the last answer stays visible while it listens. -> True, False (nothing understood), None (end)"""
    c = player = playing = None
    _finish[0] = _skip[0] = False
    try:
        if more:
            _set(mode=LISTEN, note="", level=0, step="")
        else:
            _set(mode=LISTEN, note="", level=0, question="", answer="", step="", spoken=None)
        blocks = await audio.record(_heard, lambda: _finish[0], audio.WAIT_MORE_S if more else audio.WAIT_S)
        if not blocks:
            _set(mode=IDLE, note="Touch to go on" if more else "I did not hear anything", level=0)
            return None
        _set(mode=THINK, level=0, question="", answer="", spoken=None)
        c = await server.talk(blocks, NEW[0])
        blocks = None                       # the recording is not needed any more
        NEW[0] = False
        player = audio.Player()
        playing = hal.asyncio.create_task(player.run())
        error, bye = "", False
        while True:
            kind, data = await c.frame()
            if kind == "Z":
                break
            if kind == "A":
                player.feed(data)
                if player.playing and S["mode"] != SPEAK:
                    _set(mode=SPEAK, spoken=hal.ticks_ms())
                while len(player.queue) > 100:               # 20 s ahead is enough, the server waits
                    await hal.sleep_ms(50)
            elif kind == "R":
                player.rate = max(8000, min(48000, int(data)))
            elif kind == "Q":
                _set(question=shown(clean(data.decode())))
            elif kind == "T":
                if len(S["answer"]) < MAX_TEXT:
                    _set(answer=S["answer"] + "".join(ch for ch in shown(data.decode()) if ch == "\n" or ord(ch) >= 32))
            elif kind == "S":
                _step(json.loads(data))
            elif kind == "B":
                bye = True
            elif kind == "E":
                error = shown(clean(data.decode()))
        c.close()
        player.end()
        while not playing.done():
            if player.playing and S["mode"] != SPEAK:
                _set(mode=SPEAK, spoken=hal.ticks_ms())
            S["level"] = player.level
            await hal.sleep_ms(30)
        if error:
            _set(mode=ERROR, note=error)
            return None
        heard = bool(S["question"])
        _set(mode=IDLE, note="" if heard else "I did not understand anything", level=0)
        return None if bye else heard
    except hal.asyncio.CancelledError:
        if not _skip[0]:
            raise
        _skip[0] = False
        return True
    finally:
        if c is not None:
            c.close()
        if playing is not None and not playing.done():
            playing.cancel()
            while not playing.done():       # the speaker has to be off before the microphone goes on
                await hal.sleep_ms(5)


def _step(d):
    names = STEPS.get(d.get("name"), ("Looking it up", "Done"))
    if d.get("state") == "running":
        text = names[0] + " ..."
    elif not d.get("ok"):
        text = "That did not work"
    else:
        text = ("{} ".format(d["count"]) if isinstance(d.get("count"), int) else "") + names[1]
    _set(step=text)
