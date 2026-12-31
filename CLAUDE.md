# Notes for Claude (Tab5 Home)

Home dashboard on the M5Stack Tab5. The system part (network, web server, login, display) is
shared with our other Tab5 programs: fix bugs there as well. Firmware: https://github.com/oxinon/tab5-firmware

## Structure

- `tiles.py`: grid, tile types (`TYPES`), validation (`check_boards`), drawing. New tile: see the head of the file.
- `web/static/boards.js`: tile editor. Settings of a tile type (`opts`, `labels`) appear there automatically.
- `app.py`: settings, API, data sources (`tasks`). `app_screens.py`: pages `board1`–`board6`.
- `weather.py`, `markets.py`, `news.py`, `warnings_de.py`: internet sources via `feed.py` (`Feed`: last value, error, next fetch); their tiles are in
  `tiles_online.py`. HTTPS only with `httpc.get_json("https://...")`: the certificate is not verified (never send credentials), at most
  32 KB per response (more than 64 KB over TLS froze the Tab5).
- `cal_google.py` + `ics.py`: calendar. Secret addresses only with `httpc.stream(url, sink, roots)` (verified certificate, in pieces)
  and never in responses, messages or logs. Measured on the Tab5: 203 KB in 0.9 s, longest step 95 ms (handshake).
- Measuring via raw REPL: after `asyncio.new_event_loop()` also recreate `httpc._TLS_LOCK`, otherwise HTTPS waits forever for a
  fetch that Ctrl+C has aborted (looks like a freeze).
- `homeserver.py`, `wled.py`, `atom_switch.py` + `tiles_home.py`: lists, server, lights, relays in the home network. Write only after a touch. Never re-encode lists with
  `json.dumps` (MicroPython destroys emojis), use `split_items`. Never change the real list for testing: use a stub.
- `gauge.py`, `quotes.py` + `tiles_more.py`: water level, quote, note, DEFCON, EWS. EWS only via the Magic Mirror (600 KB directly).
- `sensor.py`: two stations, two kinds (`/api/status`, room monitor `/api/data`). `rain.py`: open-meteo in 15 min steps.
- `timers.py`: timers and alarm clock, `tick()` every 200 ms. `screens.ring` draws the picture while something rings, called first in every round of
  `main.display_task`. `scenes.py` only sets targets in `wled.COMMANDS` and `atom_switch.COMMANDS`.
- AI-Bot: `bot.py` (conversation), `bot_link.py` (HTTPS with the own certificate authority, pairing), `bot_audio.py`, `bot_text.py`, `bot_face.py`/`bot_figures.py`/`bot_nerd.py`/`bot_theme.py`
  (figures; colours only from `bot_theme.C`, setting `app.bot.look`, page AI-Bot), `tiles_bot.py`. Taken from the CoreP4X bot: fix bugs there as well; the protocol belongs to the stack there (`devices.py`). Token and certificate come only
  from pairing and never leave the device in an answer. Never log or return what was said. The red sign and "not seen = microphone off" (`bot.SEEN`) must stay.
- Castaway: `island.py` (scenes, `Show` = what comes next), `island_art.py` (pen, figures), `tiles_fun.py` (stripes: only what has changed is pushed). A new scene: function + entry in
  `SCENES` + `ISLAND` or `INCIDENTS`. Only our own drawings: the pictures and files of the original screen saver are not free, also no code of its GPL rebuilds.
- Sound: microphone and speaker share one connection. While `bot_audio.BUSY` nobody else may use it (`timers.WAIT`).
- Tiles that move: `live` in `TYPES`; `main.animate` draws only them. Figures go into a small canvas that is pushed in one go.
- `astro.py`: sun and moon. The device calculates with 32 bit floats: never multiply days since 2000 by large factors, use `_lin`.
- Tiles made of rows with a button: `tiles_home.rows` and `row_hit`. Tiles that count: `ticks` in `TYPES`.
- Touch: `touch(x, y, cfg, st)` in `TYPES`; `st["hits"]` records what is drawn where. Tappable items at least ~54 px high.
- `PLAN.md`: roadmap, update it with every tile.
- `sensor.py`: room sensor data source, pattern for further sources (`STATE`, `view`, `fetch`, `run`).
- `pc/screens_demo.py`: pictures for the README, invented data only.
- All other modules are system. Shared drawing helpers are in `gfx.py`.

## Rules

- **Everything in the repository is written in English**: code, comments, docstrings, tests, README,
  docs, `CHANGES.md`, commit messages. Exceptions:
  the German language files and test texts with umlauts.
- The repository is public: no real names, addresses, passwords or pictures with real data. The setting for a home address is empty by default.
- One asyncio loop for everything: **nothing blocks longer than ~20 ms at a time**. Drawing is a
  generator with `yield`. Imports at module level.
- Display: M5GFX directly, no LVGL, no full-screen canvas. Tiles remember in `st` what is drawn
  and overwrite only what changed, using the background colour.
- Fonts on the device: ASCII only (`ai_widget.to_ascii`). "DejaVu72" is Montserrat 48 there, so "huge" is 96 px.
- Displays show real values: no demo values; mark old or missing data as such.
- **Every new setting** goes into `DEFAULT_CONFIG` or the `opts` of the tile type first, with range checks.
  Secrets go into `SECRET_KEYS`. `/api/data` is readable without login: no settings there.
- Interface in English, German via `lang/de.js` (system) and `lang/de-app.js` (application).
- After every change: `python3 -m pytest pc/tests -q` and `pc/mpy_flow.py`; for interface changes also `pc/web_flow.py`, and check in the
  browser (`pc/run_pc.py`) and as an image (`M5_PIL=1`).
- Version in `app_info.py`, changes in `CHANGES.md`.

## Device

- Sound on the Tab5 (bms7, 2026-12-31): changing between `Mic` and `Speaker` with `end()`/`begin()` works, checked five times with a second device listening.
- Runs on the Tab5 since 2026-12-27. Installing on a Tab5 (`bash copy_to_tab5.sh`) needs the permission of its owner.
  Never overwrite `config.json`, `auth.json`, `tls/`, `logo.bmp` without asking. Never log in with the user's account.
- HTTPS measured on the device (non-blocking: `wrap_socket(..., do_handshake_on_connect=False)`, WiFi, responses < 3 KB,
  4 fetches each): longest step open-meteo 27 ms, Yahoo 33 ms, **CoinGecko 290 ms** (so crypto prices come from Yahoo).
  Preferably make `connect` non-blocking too. Certificates were not verified in these measurements.
- Keep TLS responses small (limit 32 KB): more than 64 KB has frozen the Tab5
  completely (reset button needed). Never start such a test without announcing it.
- `lan_guard.py`: responses of the data sources (`httpc.last_ok_age_s`) count as a sign of life. Without a source,
  a silent router (~3 min) is enough for a W5500 restart and then a restart of the Tab5 (at most once per hour).
- Must also run without the LAN module (WiFi only).
