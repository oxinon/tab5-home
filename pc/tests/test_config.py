"""Settings: defaults, taking over an old config.json, atomic saving."""
import json

import app
import app_info
import config_store


def test_defaults_contain_app_section():
    c = config_store.defaults()
    assert c["app"] == app.DEFAULT_CONFIG and c["ap"]["ssid"] == app_info.AP_SSID
    assert c["general"]["start_screen"] == "clock" and c["web"]["https"] is True


def test_old_config_keeps_network_and_access(tmp_path, monkeypatch):
    """config.json of another program: network, access point and colours stay, unknown sections are dropped."""
    monkeypatch.setattr(config_store, "_data_dir", str(tmp_path))
    (tmp_path / "config.json").write_text(json.dumps({
        "wifi": {"mode": "sta", "ssid": "net", "password": "pw"},
        "lan": {"timeout_s": 40, "static": {"enabled": True, "ip": "192.168.1.50", "netmask": "255.255.255.0",
                                            "gateway": "192.168.1.1", "dns": ""}},
        "ap": {"ssid": "Other", "password": "other12345"},
        "display": {"theme": {"preset": "night"}},
        "ai": {"url": "http://192.0.2.10:5036/api/widget"},
        "app": {"site": "x", "limits": {"x": {"hi": 1}}},
        "comm": {"modbus": {"port": 502}},
    }))
    c = config_store.load_config()
    assert c["wifi"]["ssid"] == "net" and c["lan"]["timeout_s"] == 40 and c["lan"]["static"]["ip"] == "192.168.1.50"
    assert c["ap"]["ssid"] == "Other" and c["ai"]["url"].endswith("/api/widget")
    assert c["display"]["theme"]["preset"] == "night"
    assert c["app"] == app.DEFAULT_CONFIG and "comm" not in c


def test_save_is_atomic_and_filtered(tmp_path, monkeypatch):
    monkeypatch.setattr(config_store, "_data_dir", str(tmp_path))
    c = config_store.defaults()
    c["app"]["boards"][0]["name"] = "Flur"
    c["app"]["unbekannt"] = 1
    clean = config_store.save_config(c)
    assert "unbekannt" not in clean["app"]
    assert not (tmp_path / "config.json.tmp").exists()
    assert config_store.load_config()["app"]["boards"][0]["name"] == "Flur"
