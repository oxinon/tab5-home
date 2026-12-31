# Tab5 Home

Home dashboard for the M5Stack Tab5 (1280×720, touch): up to six pages with tiles that you arrange freely on a 4 × 3 grid, plus a clock page
and a system page. Operated on the display, set up in the browser.

| | |
|---|---|
| ![Page with clock, weather, calendar, room sensor and shopping list](docs/home.png) | ![Page with news, markets, warnings and air quality](docs/news.png) |
| ![Page with to-do list, lights, server, room sensor, note and water level](docs/house.png) | ![Clock page with AI status](docs/clock.png) |
| ![Tile editor in the browser](docs/editor.png) | ![Page with timer, rain, scenes, second sensor, alarm clock, sun and moon](docs/kitchen.png) |

(All data in the pictures is made up.)

It replaces our older project [tab5-magic-mirror](https://github.com/oxinon/tab5-magic-mirror) and was written from scratch. This is a private
project, not an official one of M5Stack.

## Tiles

Every tile can have any size from 1 × 1 to 4 × 3 cells and shows more when it is larger.

| Tile | Shows | Source |
|---|---|---|
| Clock | time and date | NTP |
| Weather | now and up to 5 days | [open-meteo.com](https://open-meteo.com/) |
| Air quality outdoors | European index, particulates, NO2, ozone, UV, pollen | [open-meteo.com](https://open-meteo.com/) |
| News | up to 4 RSS or Atom feeds | addresses of your choice |
| Markets | up to 8 shares, indices, currencies or crypto assets with the course of the day | Yahoo Finance (unofficial interface) |
| Calendar | events of the next 30 days from up to 3 calendars | Google Calendar, secret address in iCal format |
| Official warnings | weather, floods, civil protection for your district | [warnung.bund.de](https://warnung.bund.de/), Germany only |
| Water level | level, change, history of one station | [PEGELONLINE](https://www.pegelonline.wsv.de/), Germany only |
| Quote of the day | in English, or your own quotes | [zenquotes.io](https://zenquotes.io/) or home server |
| Note | your own text, as large as possible | tile editor |
| Rain | from when or until when it rains, the next 6 hours | [open-meteo.com](https://open-meteo.com/) |
| Sun and moon | rise and set, phase, next full and new moon | calculated on the device |
| Timer | up to 8 kitchen timers, started by touch | page Timer and alarm |
| Alarm clock | up to 4 alarms with days of the week, on and off by touch | page Timer and alarm |
| Room sensor | temperature, humidity, pressure, air quality; also noise, vibration and motion from the room monitor | up to two stations: BME688, see [c6-bme688](https://github.com/oxinon/c6-bme688), or our room monitor on the CoreS3 |
| Lights | switch and dim up to 4 lights by touch | [WLED](https://kno.wled.ge/) |
| Switches | switch up to 4 relays by touch | M5Stack Atom with 2 relays, see below |
| Scenes | set several lights and relays with one tap | page Home server |
| Shopping list, To-do list | a tap ticks an item off | home server, see below |
| Server | load and temperature, Docker containers | home server, see below |
| AI-Bot | an animated figure (robot, woman, man, two anime figures, cat, a nerd who plays the fool now and then): touch it, ask, and it answers aloud and in a speech bubble | our bot server, not published, see page AI-Bot |
| Castaway | the story of a man on a very small island, told in eleven days: fishing, pirates, a mermaid, a raft; touch it for the next piece | drawn on the device, a homage to a screen saver of 1992 |
| Home AI | traffic light, headline and text | home server, see below |
| DEFCON, Early warning (EWS) | private assessments, not official warnings | home server, see below |

No source needs a key. A source is only asked while a tile shows it. Old values are shown in grey with their age and disappear after a while; the
tiles never show made-up values.

## Good to know

- **Weather, news and market data are fetched without checking the certificate**. Only public data
  is loaded this way. The calendar address is secret, so that connection is checked.
- **Microphone:** only the tile AI-Bot uses it, only after a touch and only while the tile can be seen; a red sign shows it. The recording goes to your own bot server over a
  connection with a checked certificate and is not stored on the Tab5.
- The services see your IP address and what you ask for: the place (rounded to about 1 km), the symbols and the feeds.
- The web interface has a login and uses HTTPS. Settings and passwords are stored **without encryption** on the Tab5; whoever has it in their hands
  can read them over USB.
- Timers and alarms ring over every page until somebody taps; the sound stops after 10 minutes. Do not rely on them for anything important: without
  power or while the Tab5 restarts nothing rings.
- The texts on the display are in English, the fonts have no umlauts (ä becomes ae). The web interface is in English and German.

## Firmware

The Tab5 needs the firmware from **[oxinon/tab5-firmware](https://github.com/oxinon/tab5-firmware)**: UIFlow2 2.5.6 from M5Stack with a few changes
that we made for programs like this one:

- 56 network connections instead of 10, because the web interface and all sources share them
- an area in the flash (ROMFS) from which the program runs directly, so that the memory stays free and there are fewer pauses
- 6 MB of memory for Python right from the start
- a fix for sound that stopped the USB connection
- no connection to the M5Stack cloud

Download, installation and updates are described there. Installing it for the first time **erases everything on the Tab5**. It is built for Tab5
devices whose ESP32-P4 chip has revision 1.x or lower; the installation script checks this. The original UIFlow2 firmware has not been tried
with this program.

## Setting up

1. Install the firmware, see above.
2. On a Linux PC: `pip install --user pyserial mpremote mpy-cross cryptography`, connect the Tab5 by USB-C and run `bash copy_to_tab5.sh`
   (`DRY=1` only lists the files). It replaces the program that is on the Tab5; settings, login, certificate and logo are kept.
3. The display shows the web address and the initial password (user `admin`) on startup. Without a known network the Tab5 opens the WiFi
   `Tab5-Home`, the web interface is then at `https://192.168.4.1/`. The default password of this WiFi is `tab5home12345`. It is public, so change
   it on the page System.
4. In the web interface:
   - **System:** WiFi or LAN (LAN Module PoE, optional), time, colours, logo
   - **Dashboards:** arrange the tiles: drag them, pull the corner for the size, tap a free cell to add one
   - **Online:** place, securities, news feeds, calendars, water level
   - **Room sensors** and **Home server:** addresses in your home network, scenes
   - **Timer and alarm:** names, times and volume
   - **AI-Bot:** pairing with the bot server, volume of the voice, figure and colours of the bot

The browser warns about the certificate, because it is self-signed.

**Together with [Tab5 MeshCore](https://github.com/oxinon/tab5-meshcore)** (messenger for the same device): run `bash copy_to_tab5.sh` in the
folder of the program you want. Each keeps its own settings; login, certificate and logo are shared by both.

## Home server

Lists, containers, PC values and the AI text come from small services in our own network that are not published. Every program that
answers in this form over `http://` will do. Leave the addresses empty if you have none, the other tiles work without them.

| Setting | Request | Answer |
|---|---|---|
| Magic Mirror | `GET /api/shopping-list`, `GET /api/todo-list` | `{"ok": true, "items": [{"text": "Milk", "done": false}]}` |
| | `POST` to the same address after a tap | the complete list, `{"items": [...]}` |
| | `GET /api/server-status` | `{"ok": true, "containers": [{"name": "web", "status": "running"}]}` |
| | `GET /api/quote` | `{"ok": true, "quote": {"text": "...", "author": "..."}}` |
| | `GET /api/defcon` | `{"ok": true, "updated": "2026-12-27T10:00:00Z", "regions": [{"name": "Europe", "value": 3.2}]}` |
| | `GET /api/ews` | `{"ok": true, "alertLevel": "normal", "emergencyLevel": 1, "concurrentCount": 461, "baselineMean": 456.4, "asOf": "..."}` |
| PC values | `GET /sse` | remote sensor page of AIDA64, see `parse_pc` in [homeserver.py](homeserver.py) |
| Switches (Atom) | `GET /api/status` | `{"relay1_state": true, "relay2_state": false}` |
| | `POST /api/toggle/1` or `/2` after a tap | changes the relay over, status 200 |
| AI source (tile Home AI) | `GET /api/widget` | `{"level": 0, "headline": "All fine", "summary": "...", "health": 96}`, level 0 to 3, all others optional |

## On the PC

```bash
python3 pc/run_pc.py --port 8112 --https-port 8452 --data /tmp/tab5-home     # web interface without a Tab5
M5_PIL=1 python3 pc/screens_demo.py /tmp/screens                             # pictures of all display pages, invented data
```

`M5_PIL=1` needs Pillow and the package `fonts-montserrat`.

Checks, all four must pass:

```bash
python3 -m pytest pc/tests -q
micropython -X heapsize=64M pc/mpy_flow.py                # MicroPython for the PC (unix port), ends with OK
python3 pc/web_flow.py                                    # in a browser (playwright, chromium, internet), ends with OK
DRY=1 bash copy_to_tab5.sh
```

How to write a new tile: see the head of [tiles.py](tiles.py). What is planned: [PLAN.md](PLAN.md).

## Licence

MIT, see [LICENSE](LICENSE). The fonts of the web interface have their own licences, which are next to them. The "THE TECHNICIAN" and
oxinon.com logos are not covered by the MIT licence; please replace them if you publish your own version.
