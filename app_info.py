"""
Identity of the application - the only place where a project sets its name and version.

The system modules (main, webserver, hal, wifi_manager, config_store, display) read:
  NAME      name in the web interface, on the login page and in the browser title
  TITLE     heading on the display (boot log) and in the header of the web interface (capitals)
  SLUG      technical name: fallback host name, certificate file tls/<SLUG>.crt, JSON schema
  TAGLINE   second line in the header and on the login page (English, translated by de-app.js)
  VERSION   version shown everywhere
  AP_SSID / AP_PASSWORD   default of the device's own WiFi access point (can be changed on the page System)
"""

NAME = "Tab5 Home"
TITLE = "TAB5 HOME"
SLUG = "tab5-home"
TAGLINE = "Home dashboard"
VERSION = "0.12.0"
AP_SSID = "Tab5-Home"
AP_PASSWORD = "tab5home12345"
COPYRIGHT = "© 2026 oxinon.com"


def fw_version():
    """Version as shown on the display, in the web interface and in /api/status."""
    return VERSION
