"""Unit tests for openframe core modules (offline, no live TV required)."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from openframe import apps, art, cli, config, remote, upnp


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------


def test_config_load_custom_toml(tmp_path: Path):
    cfg = tmp_path / "tv.toml"
    cfg.write_text(
        """
[tv]
name = "Living Room Frame"
host = "192.168.50.20"
model = "QN65LS03DAFXZA"
wifi_mac = "AA:BB:CC:DD:EE:FF"

[ports]
rest = 8001
remote = 8002
upnp = 9197

[client]
name = "testclient"
token_file = "my.token"
timeout = 7.5

[apps]
jellyfin = "999999999"

[macros]
netflix_home = ["home", "sleep:0.5", "ok"]
""",
        encoding="utf-8",
    )
    dev = config.load(cfg)
    assert dev.name == "Living Room Frame"
    assert dev.host == "192.168.50.20"
    assert dev.wol_broadcast == "192.168.50.255"
    assert dev.token_path == tmp_path / "my.token"
    assert dev.timeout == 7.5
    assert dev.apps["jellyfin"] == "999999999"
    assert dev.macros["netflix_home"] == ["home", "sleep:0.5", "ok"]


def test_config_load_xdg_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    xdg_dir = tmp_path / "xdg"
    cfg_dir = xdg_dir / "openframe"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "device.toml").write_text(
        '[tv]\nname = "XDG Frame"\nhost = "192.0.2.42"\n[client]\ntoken_file = ".token"\n',
        encoding="utf-8",
    )
    monkeypatch.delenv("OPENFRAME_CONFIG", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_dir))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "REPO_ROOT", tmp_path)

    dev = config.load()
    assert dev.name == "XDG Frame"
    assert dev.host == "192.0.2.42"
    assert dev.token_path == cfg_dir / ".token"


# ---------------------------------------------------------------------------
# remote
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("home", "KEY_HOME"),
        ("OK", "KEY_ENTER"),
        ("vol+", "KEY_VOLUP"),
        ("back", "KEY_RETURN"),
        ("0", "KEY_0"),
        ("KEY_HDMI1", "KEY_HDMI1"),
        ("hdmi2", "KEY_HDMI2"),
        ("custom_key", "KEY_CUSTOM_KEY"),
    ],
)
def test_normalize_key(raw: str, expected: str):
    assert remote.normalize_key(raw) == expected


def test_run_macro_executes_mixed_steps():
    fake_tv = MagicMock()
    cm = MagicMock()
    cm.__enter__.return_value = fake_tv
    cm.__exit__.return_value = None

    with patch.object(remote, "connect", return_value=cm), patch.object(remote.time, "sleep") as slp:
        executed = remote.run_macro(
            ["home", "sleep:0.25", "hold:power:2.0", "text:hello", "ok"],
            dev=config.load(),
        )

    assert executed == ["KEY_HOME", "sleep:0.25", "hold:KEY_POWER:2.0", "text:hello", "KEY_ENTER"]
    fake_tv.send_key.assert_any_call("KEY_HOME")
    fake_tv.send_key.assert_any_call("KEY_ENTER")
    fake_tv.hold_key.assert_called_once_with("KEY_POWER", 2.0)
    fake_tv.send_text.assert_called_once_with("hello")
    fake_tv.end_text.assert_called_once()
    slp.assert_called_once_with(0.25)


# ---------------------------------------------------------------------------
# apps
# ---------------------------------------------------------------------------


def test_resolve_app_id():
    dev = config.load()
    assert apps.resolve_app_id("youtube", dev) == "111299001912"
    assert apps.resolve_app_id("YT", dev) == "111299001912"
    assert apps.resolve_app_id("Apple TV", dev) == "3201807016597"
    assert apps.resolve_app_id("3201907018807", dev) == "3201907018807"


# ---------------------------------------------------------------------------
# upnp
# ---------------------------------------------------------------------------


def test_upnp_volume_and_mute_parsing():
    dev = config.load()

    vol_xml = (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
        b"<s:Body>"
        b'<u:GetVolumeResponse xmlns:u="urn:schemas-upnp-org:service:RenderingControl:1">'
        b"<CurrentVolume>27</CurrentVolume>"
        b"</u:GetVolumeResponse>"
        b"</s:Body></s:Envelope>"
    )
    mute_xml = (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
        b"<s:Body>"
        b'<u:GetMuteResponse xmlns:u="urn:schemas-upnp-org:service:RenderingControl:1">'
        b"<CurrentMute>1</CurrentMute>"
        b"</u:GetMuteResponse>"
        b"</s:Body></s:Envelope>"
    )

    class _Resp:
        def __init__(self, body: bytes):
            self._body = body

        def read(self) -> bytes:
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return None

    with patch("urllib.request.urlopen", return_value=_Resp(vol_xml)):
        assert upnp.get_volume(dev) == 27

    with patch("urllib.request.urlopen", return_value=_Resp(mute_xml)):
        assert upnp.get_mute(dev) is True


def test_upnp_didl_metadata():
    xml = upnp._build_didl_metadata("http://192.0.2.10:8123/test.jpg", "A & B", "image/jpeg")
    assert "object.item.imageItem.photo" in xml
    assert "A &amp; B" in xml
    assert "http-get:*:image/jpeg:*" in xml


# ---------------------------------------------------------------------------
# art
# ---------------------------------------------------------------------------


def test_parse_artmode_bool():
    assert art.parse_artmode_bool("on") is True
    assert art.parse_artmode_bool("ON") is True
    assert art.parse_artmode_bool("off") is False
    assert art.parse_artmode_bool("OFF") is False
    assert art.parse_artmode_bool(True) is True
    assert art.parse_artmode_bool(False) is False


def test_parse_settings_payload():
    payload = {
        "event": "get_artmode_settings",
        "data": json.dumps(
            [
                {"item": "brightness", "value": "4", "min": "0", "max": "10"},
                {"item": "motion_timer", "value": "5", "valid_values": '["off", "5", "15"]'},
            ]
        ),
    }
    parsed = art.parse_settings_payload(payload)
    assert parsed["brightness"] == {"value": "4", "min": "0", "max": "10"}
    assert parsed["motion_timer"] == {"value": "5", "valid_values": ["off", "5", "15"]}


def test_prepare_image_cover_and_contain(tmp_path: Path):
    src = tmp_path / "portrait.png"
    Image.new("RGBA", (1000, 2000), (20, 40, 60, 255)).save(src)

    cover_bytes, ftype = art.prepare_image(src, fit="cover")
    assert ftype == "JPEG"
    with Image.open(BytesIO(cover_bytes)) as out:
        assert out.size == (3840, 2160)
        assert out.mode == "RGB"

    contain_bytes, ftype2 = art.prepare_image(src, fit="contain")
    assert ftype2 == "JPEG"
    with Image.open(BytesIO(contain_bytes)) as out2:
        assert out2.size == (1000, 2000)

    raw_bytes, ftype3 = art.prepare_image(src, fit="none")
    assert ftype3 == "PNG"
    assert raw_bytes == src.read_bytes()


def test_sync_folder_idempotent_replace_and_prune(tmp_path: Path):
    img_a = tmp_path / "a.jpg"
    img_b = tmp_path / "b.jpg"
    Image.new("RGB", (64, 36), (255, 0, 0)).save(img_a)
    Image.new("RGB", (64, 36), (0, 255, 0)).save(img_b)

    tv_store: dict[str, bytes] = {}
    counter = 0

    class _FakeRawArt:
        def available(self, category=None):
            return [{"content_id": cid, "category_id": "MY-C0002"} for cid in tv_store]

        def upload(self, data, matte="none", portrait_matte="none", file_type="JPEG"):
            nonlocal counter
            counter += 1
            cid = f"MY_F{counter:04d}"
            tv_store[cid] = data
            return cid

        def delete_list(self, content_ids):
            for cid in content_ids:
                tv_store.pop(cid, None)
            return True

    ctrl = art.ArtController(dev=config.load())
    ctrl._art = _FakeRawArt()

    # Initial sync: uploads both
    r1 = ctrl.sync_folder(tmp_path, fit="none")
    assert len(r1.uploaded) == 2
    assert len(tv_store) == 2

    # Second sync with no changes: skips both
    r2 = ctrl.sync_folder(tmp_path, fit="none")
    assert r2.uploaded == []
    assert r2.skipped == ["a.jpg", "b.jpg"]

    # Modify a.jpg and remove b.jpg with prune=True
    Image.new("RGB", (64, 36), (0, 0, 255)).save(img_a)
    img_b.unlink()

    r3 = ctrl.sync_folder(tmp_path, fit="none", prune=True)
    assert len(r3.replaced) == 1
    assert r3.replaced[0][0] == "a.jpg"
    assert len(r3.pruned) == 1
    assert r3.pruned[0][0] == "b.jpg"
    assert len(tv_store) == 1


# ---------------------------------------------------------------------------
# cli parser
# ---------------------------------------------------------------------------


def test_cli_parser_smoke():
    p = cli.build_parser()
    assert p.parse_args(["status"]).cmd == "status"
    assert p.parse_args(["--json", "volume"]).json is True
    assert p.parse_args(["volume", "+5"]).level == "+5"
    assert p.parse_args(["art", "upload", "foo.jpg", "--matte", "modern_warm", "--select"]).select is True
    assert p.parse_args(["art", "sync", "./photos", "--prune", "--dry-run"]).dry_run is True
    assert p.parse_args(["art", "sensors", "--brightness-sensor", "off", "--motion-timer", "off"]).motion_timer == "off"
