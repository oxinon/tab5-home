"""AI-Bot: connection to the Docker stack of our CoreP4X bot: HTTPS with the certificate authority of the stack, pairing, state, and the stream of an answer.
The voice data is paced by the server; it is read in small pieces (large TLS answers in one go have frozen the Tab5)."""
import binascii
import errno
import hashlib
import json
import os
import socket
import ssl

import app_info
import bot_theme
import eth
import hal
import httpc
import live_state


_AGAIN = (11, getattr(errno, "EAGAIN", 11))
_WANT = tuple(getattr(ssl, n) for n in ("SSLWantReadError", "SSLWantWriteError") if hasattr(ssl, n))     # CPython
GET = [None]                                # f() -> settings of the bot (app.py)
AGAIN = [False]                             # check at once
NEED = "Address like 192.168.1.10:8450 needed"
STATE = {"online": False, "text": "not paired", "name": ""}
PAIR = {"state": "", "code": "", "text": ""}                 # state: "", busy, waiting, done, failed


class Refused(OSError):
    """The server does not know the token (any more)."""


def split(host):
    """"192.168.1.10:8450" -> (address, port). Only IP addresses: the certificate is made for one. ValueError"""
    a, _, p = host.partition(":")
    parts = a.split(".")
    if len(parts) != 4 or not all(x.isdigit() and int(x) < 256 for x in parts) or (p and not (p.isdigit() and 0 < int(p) < 65536)):
        raise ValueError(NEED)
    return a, int(p or 8450)


def conf():
    """Section "bot" of the settings (always the current one: saving replaces it)"""
    return GET[0]()


def check_settings(new, old):
    """-> cleaned section. Token and certificate never come from outside; they are only meant for the server that gave them. ValueError"""
    if not isinstance(new, dict):
        raise ValueError("bot: object expected")
    host = str(new.get("host", old["host"]) or "").strip()
    if len(host) > 21:
        raise ValueError(NEED)
    if host:
        split(host)
    volume, go_on = new.get("volume", old["volume"]), new.get("go_on", old["go_on"])
    if type(volume) is not int or not 5 <= volume <= 100:
        raise ValueError("bot: volume 5-100 %")
    if not isinstance(go_on, bool):
        raise ValueError("bot: go_on must be true or false")
    look = bot_theme.check(new.get("look", {}), old.get("look") or {})
    same = host == old["host"]
    if not same and PAIR["state"] in ("busy", "waiting"):
        raise ValueError("Pairing is still running")
    return {"host": host, "token": old["token"] if same else "", "ca": old["ca"] if same else "", "volume": volume, "go_on": go_on, "look": look}


def refresh():
    """After a change of the settings"""
    if not paired():
        STATE.update(online=False, text="not paired")
        if PAIR["state"] in ("done", "failed"):
            PAIR.update(state="", code="", text="")


def ways():
    """Own addresses in the order to try. With cable and WiFi the firmware may take the WiFi, and an access point can keep its devices apart:
    the cable goes first, WiFi is the second try."""
    lan = eth.ip()
    return (lan, None) if lan and (live_state.STATE.get("net") or {}).get("sta_ok") else (None,)


class Connection:
    """One request. Reading and writing never block; close() always."""

    def __init__(self, limit_ms=15000):
        self.s = self.w = None
        self.buf, self.limit = b"", limit_ms

    async def _step(self, f, *args):
        t0 = hal.ticks_ms()
        while True:
            try:
                r = f(*args)
            except _WANT:
                r = None
            except (OSError, ValueError) as e:
                if "cert" in str(e).lower():                 # MicroPython: ValueError or OSError with a long text
                    raise OSError("The certificate is wrong")
                if not e.args or e.args[0] not in _AGAIN:
                    raise OSError("The connection broke off")
                r = None
            if r is not None:
                return r
            if hal.ticks_diff(hal.ticks_ms(), t0) > self.limit:
                raise OSError("The server does not answer")
            await hal.sleep_ms(4)

    async def _connect(self, address, own):
        """own: address of the connection to use, None = the firmware chooses. -> does it stand?"""
        if self.s is not None:
            self.s.close()
        self.s = socket.socket()
        self.s.setblocking(False)
        t0, limit = hal.ticks_ms(), 2500 if own else 4000
        try:
            if own:
                self.s.bind((own, 0))
        except OSError:
            return False
        while hal.ticks_diff(hal.ticks_ms(), t0) <= limit:   # connect again until it stands: works with every version of the firmware
            try:
                self.s.connect(address)
                return True
            except OSError as e:
                if e.args[0] in (127, 106, 56, getattr(errno, "EISCONN", 106)):
                    return True
                if e.args[0] not in (11, 115, 114, 119, 120, errno.EINPROGRESS, getattr(errno, "EALREADY", 114)):
                    return False
            await hal.sleep_ms(10)
        return False

    async def open(self, ca):
        """ca None: not checked, only to fetch the certificate authority for pairing"""
        host, port = split(conf()["host"])
        address = socket.getaddrinfo(host, port)[0][-1]
        for own in ways():
            if await self._connect(address, own):
                break
        else:
            raise OSError("The server cannot be reached")
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        if ca:
            c.verify_mode = ssl.CERT_REQUIRED
            try:
                c.load_verify_locations(cadata=ca)
            except (OSError, ValueError):
                raise OSError("The certificate is wrong")
        else:
            if hasattr(c, "check_hostname"):
                c.check_hostname = False
            c.verify_mode = ssl.CERT_NONE
        self.w = c.wrap_socket(self.s, server_hostname=host, do_handshake_on_connect=False)
        if hasattr(self.w, "do_handshake"):                  # CPython; MicroPython does it while writing
            await self._step(lambda: self.w.do_handshake() or True)

    async def request(self, method, path, body=(), head=""):
        """body: list of bytes. -> status"""
        head = "{} {} HTTP/1.0\r\nHost: {}\r\nContent-Length: {}\r\n{}\r\n".format(method, path, conf()["host"], sum(len(b) for b in body), head)
        for block in [head.encode()] + list(body):
            m = memoryview(block)
            while len(m):
                n = await self._step(self.w.write, m[:2048])
                m = m[n:]
                await hal.sleep_ms(0)
        while b"\r\n\r\n" not in self.buf:
            if len(self.buf) > 8192 or not await self._more():
                raise OSError("The server answers in an unknown way")
        top, _, self.buf = self.buf.partition(b"\r\n\r\n")
        try:
            return int(top.split(None, 2)[1])
        except (ValueError, IndexError):
            raise OSError("The server answers in an unknown way")

    def _read(self):
        return self.w.read(4096)

    async def _more(self):
        part = await self._step(self._read)
        self.buf += part
        return len(part)

    async def exactly(self, n):
        while len(self.buf) < n:
            if not await self._more():
                raise OSError("The connection broke off")
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    async def rest(self, most=16384):
        while len(self.buf) <= most and await self._more():
            pass
        return self.buf

    async def frame(self):
        """-> (kind, content), see stack/web/app/devices.py"""
        head = await self.exactly(5)
        n = int.from_bytes(head[1:5], "little")
        if n > 65536:
            raise OSError("The server answers in an unknown way")
        return chr(head[0]), await self.exactly(n) if n else b""

    def close(self):
        for x in (self.w, self.s):
            try:
                x.close()
            except Exception:
                pass


def _ca():
    return binascii.a2b_base64(conf()["ca"]) if conf()["ca"] else None


def paired():
    return bool(conf()["host"] and conf()["token"] and conf()["ca"])


def _head():
    return "Authorization: Bearer {}\r\n".format(conf()["token"])


async def _json(method, path, ca, body=None, head=""):
    c = Connection(8000)
    try:
        await c.open(ca)
        status = await c.request(method, path, [json.dumps(body).encode()] if body is not None else (), "Content-Type: application/json\r\n" + head)
        data = await c.rest()
        if status == 401:
            raise Refused("not paired")
        try:
            found = json.loads(data)
        except ValueError:
            found = None
        if status != 200 or not isinstance(found, dict):
            raise OSError((found or {}).get("msg") or "The server reports error {}".format(status))
        return found
    finally:
        c.close()


async def check():
    """Every 20 s: is the server there, does it still know this device?"""
    if not paired():
        STATE.update(online=False, text="not paired")
        return False
    try:
        d = await _json("GET", "/api/device/state", _ca(), None, _head())
        STATE.update(online=True, text="connected", name=str(d.get("name") or ""))
        httpc.LAST_OK[0] = httpc.ticks_ms()                  # sign of life for lan_guard
        return True
    except Refused:
        STATE.update(online=False, text="not paired")
    except (OSError, ValueError) as e:
        STATE.update(online=False, text=str(e) or "no connection")
    return False


async def talk(recording, new):
    """Sends the question. -> Connection from which frames can be read; the caller closes it."""
    c = Connection(100000)                                   # a tool and a slow model need their time
    try:
        await c.open(_ca())
        size = sum(len(b) for b in recording)
        wav = (b"RIFF" + (36 + size).to_bytes(4, "little") + b"WAVEfmt \x10\0\0\0\x01\0\x01\0" + (16000).to_bytes(4, "little") +
               (32000).to_bytes(4, "little") + b"\x02\0\x10\0data" + size.to_bytes(4, "little"))
        status = await c.request("POST", "/api/device/talk" + ("?new=1" if new else ""), [wav] + recording, "Content-Type: audio/wav\r\n" + _head())
        if status == 401:
            raise Refused("This device is not paired any more")
        if status != 200:
            raise OSError("The server reports error {}".format(status))
        return c
    except BaseException:
        c.close()
        raise


def digits(ca, mine, theirs):
    """The number that display and page show, see stack/web/app/devices.py"""
    raw = hashlib.sha256(ca + mine + theirs).digest()
    return "{:06d}".format(int.from_bytes(raw[:4], "big") % 1000000)


async def pair(save):
    PAIR.update(state="busy", code="", text="Connecting ...")
    host = conf()["host"]
    try:
        split(host)
        c = Connection(8000)
        try:
            await c.open(None)
            if await c.request("GET", "/ca.crt") != 200:
                raise OSError("This is not a CoreP4X Bot server")
            lines = (await c.rest()).decode().split("-----")
            ca = binascii.a2b_base64(lines[2].replace("\n", "").replace("\r", ""))
        except (IndexError, ValueError):
            raise OSError("This is not a CoreP4X Bot server")
        finally:
            c.close()
        # from here on every connection is checked with this certificate; the number shows whether it is the right one
        mine = os.urandom(32)
        r = await _json("POST", "/api/device/pair", ca, {"commit": binascii.hexlify(hashlib.sha256(mine).digest()).decode(), "name": hal.hostname(),
                                                         "version": app_info.VERSION})
        shown = {"nonce": binascii.hexlify(mine).decode()}
        path = "/api/device/pair/" + r["id"]
        await _json("POST", path, ca, shown)
        PAIR.update(state="waiting", code=digits(ca, mine, binascii.unhexlify(r["nonce"])), text="")
        for _ in range(300):
            await hal.sleep_ms(2000)
            try:
                d = await _json("POST", path, ca, shown)
            except OSError:
                continue
            if d.get("state") == "allowed":
                if conf()["host"] != host:
                    raise OSError("The address has been changed")
                conf().update(token=d["token"], ca=binascii.b2a_base64(ca).decode().strip())
                save()
                PAIR.update(state="done", code="", text="Paired")
                await check()
                return
            if d.get("state") != "waiting":
                raise OSError("Refused" if d.get("state") == "refused" else "The request has expired")
        raise OSError("Nobody has confirmed")
    except (OSError, ValueError, KeyError) as e:
        PAIR.update(state="failed", code="", text=str(e) or "Failed")


async def run(wanted, busy):
    """wanted(): is there a tile? busy(): the bot is talking, it knows by itself whether the server is there"""
    while True:
        if wanted() and not busy():
            await check()
        for _ in range(20):
            await hal.sleep_ms(1000)
            if AGAIN[0]:
                AGAIN[0] = False
                break
