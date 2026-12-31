"""AI-Bot: microphone and speaker of the Tab5. They share one connection to the sound chips: either listening or speaking.

Tried on the device on 2026-12-31: after Mic.end() + Speaker.begin() the speaker can be heard again (firmware bms7), five changes in a row; begin() takes 11 ms.
While BUSY nobody else may use the sound (hal.beep, timers.py)."""
import array
import math

from M5 import Mic, Speaker

import hal
from bot_link import conf

RATE = 16000
BUSY = [False]
BLOCK = RATE // 5 * 2                       # 0.2 s
MAX_S = 30
WAIT_S = 6                                  # nobody speaks: stop
WAIT_MORE_S = 8                             # the same after an answer
BEFORE = 3                                  # quiet blocks that are kept before the first word
PAUSE = 6                                   # blocks of silence that end the question (1.2 s)
LOUD = 110                                  # as on the CoreP4X, same microphone chip: the quiet room had 9 to 19, a voice at 30 cm 150 to 900


def level(block):
    """Loudness (mean of the values); every 8th value is enough and takes about 1 ms."""
    a = array.array("h", block)
    n = total = 0
    for i in range(0, len(a), 8):
        v = a[i]
        total += v if v >= 0 else -v
        n += 1
    return total // n


_tone = [None]


async def chime():
    """Short tone: the microphone is about to go on. It returns when the room is quiet again."""
    if _tone[0] is None:
        n, a = RATE * 14 // 100, array.array("h")
        for i in range(n):
            a.append(int(6000 * math.sin(i * 2 * math.pi * 880 / RATE) * min(1, i / 160, (n - i) / 800)))
            if i % 400 == 0:
                await hal.sleep_ms(0)
        _tone[0] = bytes(a)
    BUSY[0] = True
    try:
        Mic.end()
        Speaker.begin()
        Speaker.setVolume(conf()["volume"] * 255 // 100)
        Speaker.playRaw(_tone[0], RATE, False, 1, 0, False)
        for _ in range(60):
            await hal.sleep_ms(10)
            if not Speaker.isPlaying(0):
                break
    finally:
        Speaker.end()
        BUSY[0] = False
    await hal.sleep_ms(120)


async def record(on_level, finished, wait_s=WAIT_S):
    """Until a pause, or until finished() says so. -> list of blocks, [] if nobody has spoken"""
    blocks, spoken, quiet, loud, waited = [], False, 0, 0, 0
    BUSY[0] = True
    try:
        Speaker.end()
        Mic.setSampleRate(RATE)
        if not Mic.begin():
            raise OSError("The microphone does not start")
        queue = [bytearray(BLOCK), bytearray(BLOCK)]
        for b in queue:
            Mic.record(b, RATE, False)
        first = True
        while len(blocks) < MAX_S * 5:
            await hal.sleep_ms(8)
            if finished():
                break
            if int(Mic.isRecording()) >= 2:
                continue
            done = queue.pop(0)
            queue.append(bytearray(BLOCK))
            Mic.record(queue[-1], RATE, False)
            if first:                       # the microphone needs a moment, the first block contains a crack
                first = False
                continue
            blocks.append(done)
            v = level(done)
            on_level(v)
            if v > LOUD:
                loud, quiet = loud + 1, 0
                spoken = loud > 1           # a single loud block is a knock, not a word
            elif spoken:
                quiet += 1
                if quiet >= PAUSE:
                    break
            if not spoken:
                waited += 1
                if waited >= wait_s * 5:
                    break
                if v <= LOUD and len(blocks) > BEFORE:
                    blocks.pop(0)
                    loud = 0
        return blocks if spoken else []
    finally:
        Mic.end()
        BUSY[0] = False


class Player:
    """feed() pieces as they arrive; run() plays them without gaps."""

    def __init__(self):
        self.rate, self.queue, self.cur, self.ended, self.level, self.playing = 22050, [], bytearray(), False, 0, False

    def feed(self, data):
        self.cur += data
        if len(self.cur) >= self.rate // 5 * 2:
            self.queue.append(bytes(self.cur))
            self.cur = bytearray()

    def end(self):
        if len(self.cur) > 1:
            self.queue.append(bytes(self.cur))
        self.ended = True

    async def run(self):
        keep = []                           # the firmware plays from this memory: it has to stay
        try:
            while True:
                if self.queue and (self.playing or self.ended or len(self.queue) >= 2):
                    if not self.playing:
                        BUSY[0] = True
                        Mic.end()
                        Speaker.begin()
                        self.playing = True
                    if int(Speaker.isPlaying(0)) < 2:
                        b = self.queue.pop(0)
                        keep.append(b)
                        if len(keep) > 4:
                            keep.pop(0)
                        Speaker.setVolume(conf()["volume"] * 255 // 100)
                        Speaker.playRaw(b, self.rate, False, 1, 0, False)
                        self.level = level(b)
                elif self.ended and not self.queue and (not self.playing or not Speaker.isPlaying(0)):
                    return
                await hal.sleep_ms(8)
        finally:
            if self.playing:
                Speaker.stop()
                Speaker.end()
                BUSY[0] = False
