"""Quote of the day from zenquotes.io (English, no key, new once a day). Own quotes: homeserver.py, source "quote"."""

import hal
import httpc
import perf
from ai_widget import to_ascii
from feed import Feed

URL = "https://zenquotes.io/api/today"
FEED = Feed()


def clean(text, author):
    text = to_ascii(" ".join(str(text or "").split()))[:400]
    if not text:
        raise ValueError("answer without a quote")
    return {"text": text, "author": to_ascii(author)[:60]}


def parse(raw):
    e = raw[0] if isinstance(raw, list) and raw and isinstance(raw[0], dict) else {}
    if "zenquotes" in str(e.get("a")).lower():                  # hint about too many requests, not a quote
        raise ValueError("answer without a quote")
    return clean(e.get("q"), e.get("a"))


async def fetch(fetcher=None):
    async def get():
        return parse(await (fetcher or httpc.get_json)(URL, 12000, 8192))
    await FEED.load(URL, get, 3600, 2 * 86400)


async def run(shown):
    while True:
        if shown() and FEED.due(URL):
            perf.begin("quote_fetch")
            await fetch()
        await hal.sleep_ms(1000)
