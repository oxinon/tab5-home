# Changes

## 0.16.0 (2027-01-01)

- New tile Castaway (`tiles_fun.py`, `island.py`, `island_art.py`): the story of a man on a very small island, a homage to a story-telling screen saver of 1992 with our own
  pictures. Eleven days with a mermaid, a raft and Suzy, 22 scenes of everyday life and incidents, night, tide and four holidays. A day of the story lasts a day,
  an hour or ten minutes. A touch on the picture shows the next piece, a touch on the line below it the next day.

## 0.15.0 (2026-12-31)

- AI-Bot: a seventh figure, the nerd, with propeller cap and thick glasses. While nothing is going on it plays the fool every few seconds: drinks something with much
  caffeine, asks its rubber duck, blows bubble gum, loses its cap, needs a restart and more. A touch ends it at once.

## 0.14.0 (2026-12-31)

- Page AI-Bot: choose the figure from pictures and set the colours of the bot, independent of the colour scheme of the display. Schemes to start from ("As the display" is
  the default), a colour for every part, a preview, and the tile follows while a colour is being dragged. The red sign for the microphone cannot be changed.
- There is one figure for all AI-Bot tiles; it is no longer a setting of the tile. The figure chosen before is taken over.
- Small tiles: no remains of the red sign or of a longer status text.

## 0.13.0 (2026-12-31)

- AI-Bot tile (`tiles_bot.py`, `bot*.py`, page AI-Bot): the assistant of our CoreP4X bot. Touch the figure and speak; it listens, thinks and answers aloud and in a
  speech bubble. Six figures, all sizes of tiles, conversation without touching again. Pairing with a number that is compared on both sides.
- The microphone is only on after a touch and only while the tile can be seen; a red sign shows it. When a timer rings, the conversation ends.
- The bot uses the cable first when cable and WiFi are both connected, and WiFi if the server does not answer there.
- Tiles can move: `live` in `TYPES`. The tile editor shows names instead of values for choices (`names`).

## 0.12.0 (2026-12-30)

- Timer and alarm clock (`timers.py`, page Timer and alarm): up to eight timers, started by a tap, and four alarms with days of the week. When
  the time is up, a picture with Snooze and Stop covers every page. Running timers survive a restart. The volume can be set.
- Second room sensor. The room monitor on the CoreS3 is recognised automatically and also shows noise, vibration, motion and its alarms.
  The tile Room sensor has the setting Station. `/api/sensor` now returns both stations.
- Scenes tile (`scenes.py`): one tap sets several lights and relays; it shows which scene is active. Set up on the page Home server.
- Rain tile (`rain.py`): from when or until when it rains, with bars for the next 6 hours.
- Sun and moon tile (`astro.py`): rise and set, length of the day, phase, next full and new moon, calculated on the device.

## 0.11.0 (2026-12-30)

- Switches tile (`atom_switch.py`): up to two M5Stack Atom boards with two relays each, switched by touch; addresses and names on the page
  Home server. The board can only change over, so its state is read right before switching and nothing is sent twice.

## 0.10.5 (2026-12-29)

- Status bar: clock, percentage and the other texts are in the middle of the bar, at the same height as the symbols.

## 0.10.4 (2026-12-29)

- Status bar: the symbols keep their places. Before, they moved when the percentage of the battery changed its number of digits.

## 0.10.3 (2026-12-28)

- First public version, MIT licence. README rewritten, pictures with invented data (`pc/screens_demo.py`).
- All comments and the messages of `copy_to_tab5.sh` are in English.
- The addresses of the home server are empty by default; stored settings stay as they are.
- The firmware is no longer part of this project: https://github.com/oxinon/tab5-firmware
- The default access points of our earlier projects are no longer converted.

## 0.10.2 (2026-12-27)

- Server tile, two or more cells high: list of all containers with a dot in front (green = running, amber = not running,
  red = keeps restarting or is dead). Containers that are not running come first (with their state if it fits); the list turns pages when space is short.

## 0.10.1 (2026-12-27)

- Water level: only one connection per fetch (setting it up stalls the Tab5 for ~0.5 s), the history is continued locally.
- Note and quote: font size is determined faster.

## 0.10.0 (2026-12-27)

- Note tile: own text of up to 500 characters with a heading, multi-line in the editor, drawn as large as possible.
- Water level tile (`gauge.py`): PEGELONLINE station with history, change per hour, high and low water.
  Default Hamburg St. Pauli, search on the page Online.
- Quote of the day tile (`quotes.py`): zenquotes.io or your own quotes from the Magic Mirror.
- A tap in the middle of a refresh could leave tiles half drawn: the page is now rebuilt.
- DEFCON and early warning (EWS) tiles via the Magic Mirror. Old data is shown with its date and fades.

## 0.9.0 (2026-12-27)

- Up to six dashboards instead of four.

## 0.8.1 (2026-12-27)

- The example in the AI source field is now port 5035 instead of 5036.

## 0.8.0 (2026-12-27)

- Shopping list and to-do list: a tap ticks an item off, another tap reopens it. Ticked items stay in place for 5 s.
  The list is read again before writing; all other items are sent back byte for byte unchanged. Larger rows.
- Outdoor air quality tile (`air.py`): European index, particulates, NO2, ozone, UV, pollen for the weather place, every 30 min.
- Lights tile (`wled.py`): switch up to four WLED lights and dim them in steps, addresses on the page Home server.
- Tile types can handle touches (`touch` in `tiles.TYPES`).
- `PLAN.md`: what is still to come.

## 0.7.0 (2026-12-27)

- Shopping list and to-do list tiles from the Magic Mirror, display only: open items first, done items faded with a tick
  (`homeserver.py`, `tiles_home.py`, every 20 s).
- Server tile: load and temperature of CPU and GPU (AIDA service, every 10 s), running Docker containers and those that
  are not running (Magic Mirror, every 30 s). Containers can be hidden in the tile.
- Web: page Home server with both addresses and the state of the sources.

## 0.6.0 (2026-12-27)

- Calendar tile: events of the next 30 days from up to 3 Google calendars, including recurring, moved and
  multi-day events (`cal_google.py`, `ics.py`, every 30 min). Series the parser cannot handle are counted, not guessed.
- The private address is treated as a secret: never in responses or messages, transferred only with a verified certificate
  (`httpc.stream`, `ca_google.py`). The calendar is read in pieces and not collected in memory.
- Home AI tile: source address directly in the tile editor, showing whether it answers. The field on the page
  System is the same setting. Other tiles link to the page with their source.
- Weather tile: temperatures with one decimal place.

## 0.5.0 (2026-12-27)

- News tile: up to 4 RSS/Atom feeds, latest items first (`news.py`, every 15 min). A large tile shows a list
  or one item with text, small tiles change every 15 s.
- Official warnings tile: warnings from warnung.bund.de (as in NINA) for the district of the weather place, with period and
  colour by level (`warnings_de.py`, every 5 min). "No warnings" is only shown if the service has just answered.
- Both sources are only queried if a tile shows them.
- `httpc.get_bytes`: redirects and early end, only the beginning of a feed is loaded.
- Web: the page Weather and markets is now called Online, with feeds and warnings.
- Default for new devices: third dashboard "News".

## 0.4.0 (2026-12-27)

- Weather tile: temperature, conditions with icon, feels-like temperature, humidity, wind and up to 5 days (`weather.py`,
  open-meteo.com, every 15 min).
- Markets tile: up to 8 stocks, indices, currencies or crypto assets with price, change, intraday chart and time of the
  price (`markets.py`, Yahoo Finance, every 5 min).
- If a service fails, the last values stay in grey (weather 3 h, prices 6 h), then "--". Retry after
  1, 2, 4, 8, 15 min.
- Web: page Weather and markets with a search for places and securities.
- `httpc.py`: HTTPS without blocking the loop. Certificates are not verified, so only for public data.
- Default for new devices: second dashboard "Online" with both tiles.

## 0.3.0 (2026-12-27)

- Web: tile editor on the page Dashboards. Drag tiles (mouse or finger), resize them at the corner, add them on
  free cells, delete them, move them to another dashboard; create, name and delete dashboards.
  Keyboard: arrows move, Shift+arrows resize, Del deletes. Only "Save" changes the display.
- `pc/web_flow.py`: runs through the editor in a real browser.

## 0.2.0 (2026-12-27)

- Room sensor tile: temperature, humidity, air pressure, air quality of a BME688 station in the network (`sensor.py`, every 10 s).
  If it does not answer, the last values stay in grey with their age for 15 min, then "--". While the station is
  calibrating, the air quality is not rated.
- Home AI tile: traffic-light level, headline and text from the same source as the clock page (address: page System).
- Web: page Room sensor with address, name and current values.
- Default for new devices: clock, room sensor and home AI on one dashboard.

## 0.1.0 (2026-12-27)

- New project: system from an earlier project of ours, without field level, alarms, trends, schedules and plant graphics.
- Dashboards: 1–4 pages with tiles on a 4 × 3 grid (`tiles.py`), navigation follows the settings.
- Clock tile. If the time is not set it shows "Time not set" instead of a wrong time.
- An error in a tile is shown only in that tile, the others keep running.
- Web: page Dashboards (view), `GET`/`POST /api/app`. The start screen is chosen by name.
- LAN self-healing: the sign of life comes from the data sources (`httpc`) instead of the field level.
- A `config.json` of the earlier project is accepted: network, colours, clock and AI source are kept.
- PC preview (`M5_PIL=1`): Montserrat in the real sizes of the device instead of DejaVu.
- Fixed: with the German interface, "System" could not be chosen as start screen
  because the browser translated the page name as well.
