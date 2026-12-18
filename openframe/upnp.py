"""Zero-dependency UPnP/DLNA client for Samsung TV MediaRenderer (:9197).

Provides exact volume/mute control (RenderingControl1) and media transport/casting
(AVTransport1) without requiring WebSocket pairing.
"""

from __future__ import annotations

import functools
import http.server
import mimetypes
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from .config import Device, load

RENDERING_SERVICE = "urn:schemas-upnp-org:service:RenderingControl:1"
RENDERING_PATH = "/upnp/control/RenderingControl1"

AVTRANSPORT_SERVICE = "urn:schemas-upnp-org:service:AVTransport:1"
AVTRANSPORT_PATH = "/upnp/control/AVTransport1"


class UPnPError(RuntimeError):
    """Raised when a UPnP SOAP action fails."""


def _soap_call(
    dev: Device,
    control_path: str,
    service: str,
    action: str,
    params: dict[str, Any],
    *,
    timeout: float | None = None,
) -> dict[str, str]:
    inner = "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in params.items())
    envelope = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        "<s:Body>"
        f'<u:{action} xmlns:u="{service}">{inner}</u:{action}>'
        "</s:Body>"
        "</s:Envelope>"
    )
    url = f"{dev.upnp_url}{control_path}"
    req = urllib.request.Request(
        url,
        data=envelope.encode("utf-8"),
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{service}#{action}"',
        },
        method="POST",
    )
    effective_timeout = dev.timeout if timeout is None else timeout
    try:
        with urllib.request.urlopen(req, timeout=effective_timeout) as resp:  # noqa: S310
            raw = resp.read()
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        raise UPnPError(f"UPnP {action} failed ({err.code}): {body.strip()}") from err
    except OSError as err:
        raise UPnPError(f"UPnP {action} connection failed: {err}") from err

    root = ET.fromstring(raw)
    result: dict[str, str] = {}
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag == f"{action}Response":
            for child in elem:
                child_tag = child.tag.rsplit("}", 1)[-1]
                result[child_tag] = (child.text or "").strip()
            break
    return result


# ---------------------------------------------------------------------------
# RenderingControl: volume, mute, captions, aspect ratio
# ---------------------------------------------------------------------------


def get_volume(dev: Device | None = None) -> int:
    """Return current TV volume (0-100)."""
    dev = dev or load()
    res = _soap_call(
        dev,
        RENDERING_PATH,
        RENDERING_SERVICE,
        "GetVolume",
        {"InstanceID": 0, "Channel": "Master"},
    )
    return int(res["CurrentVolume"])


def set_volume(level: int, dev: Device | None = None) -> int:
    """Set exact TV volume (clamped to 0-100). Returns the applied level."""
    dev = dev or load()
    clamped = max(0, min(100, int(level)))
    _soap_call(
        dev,
        RENDERING_PATH,
        RENDERING_SERVICE,
        "SetVolume",
        {"InstanceID": 0, "Channel": "Master", "DesiredVolume": clamped},
    )
    return clamped


def adjust_volume(delta: int, dev: Device | None = None) -> int:
    """Adjust TV volume by a signed delta (e.g. +5 or -10). Returns the new level."""
    dev = dev or load()
    current = get_volume(dev)
    return set_volume(current + delta, dev)


def get_mute(dev: Device | None = None) -> bool:
    """Return True if TV audio is muted."""
    dev = dev or load()
    res = _soap_call(
        dev,
        RENDERING_PATH,
        RENDERING_SERVICE,
        "GetMute",
        {"InstanceID": 0, "Channel": "Master"},
    )
    return res.get("CurrentMute", "0").lower() in ("1", "true")


def set_mute(muted: bool, dev: Device | None = None) -> bool:
    """Mute or unmute TV audio. Returns the applied state."""
    dev = dev or load()
    _soap_call(
        dev,
        RENDERING_PATH,
        RENDERING_SERVICE,
        "SetMute",
        {"InstanceID": 0, "Channel": "Master", "DesiredMute": 1 if muted else 0},
    )
    return bool(muted)


def toggle_mute(dev: Device | None = None) -> bool:
    """Toggle mute state and return the new state."""
    dev = dev or load()
    return set_mute(not get_mute(dev), dev)


def get_caption_state(dev: Device | None = None) -> dict[str, str]:
    """Return Samsung closed-caption state via X_GetCaptionState."""
    dev = dev or load()
    return _soap_call(
        dev,
        RENDERING_PATH,
        RENDERING_SERVICE,
        "X_GetCaptionState",
        {"InstanceID": 0},
    )


def get_aspect_ratio(dev: Device | None = None) -> dict[str, str]:
    """Return current display aspect ratio via X_GetAspectRatio."""
    dev = dev or load()
    return _soap_call(
        dev,
        RENDERING_PATH,
        RENDERING_SERVICE,
        "X_GetAspectRatio",
        {"InstanceID": 0},
    )


# ---------------------------------------------------------------------------
# AVTransport: playback control and casting
# ---------------------------------------------------------------------------


def get_transport_info(dev: Device | None = None) -> dict[str, str]:
    dev = dev or load()
    return _soap_call(
        dev, AVTRANSPORT_PATH, AVTRANSPORT_SERVICE, "GetTransportInfo", {"InstanceID": 0}
    )


def get_media_info(dev: Device | None = None) -> dict[str, str]:
    dev = dev or load()
    return _soap_call(
        dev, AVTRANSPORT_PATH, AVTRANSPORT_SERVICE, "GetMediaInfo", {"InstanceID": 0}
    )


def get_position_info(dev: Device | None = None) -> dict[str, str]:
    dev = dev or load()
    return _soap_call(
        dev, AVTRANSPORT_PATH, AVTRANSPORT_SERVICE, "GetPositionInfo", {"InstanceID": 0}
    )


def play(dev: Device | None = None, speed: str = "1") -> None:
    dev = dev or load()
    _soap_call(
        dev,
        AVTRANSPORT_PATH,
        AVTRANSPORT_SERVICE,
        "Play",
        {"InstanceID": 0, "Speed": speed},
    )


def pause(dev: Device | None = None) -> None:
    dev = dev or load()
    _soap_call(dev, AVTRANSPORT_PATH, AVTRANSPORT_SERVICE, "Pause", {"InstanceID": 0})


def stop(dev: Device | None = None) -> None:
    dev = dev or load()
    _soap_call(dev, AVTRANSPORT_PATH, AVTRANSPORT_SERVICE, "Stop", {"InstanceID": 0})


def seek(target: str, dev: Device | None = None, unit: str = "REL_TIME") -> None:
    """Seek playback to a position (e.g. '00:01:30' for REL_TIME)."""
    dev = dev or load()
    _soap_call(
        dev,
        AVTRANSPORT_PATH,
        AVTRANSPORT_SERVICE,
        "Seek",
        {"InstanceID": 0, "Unit": unit, "Target": target},
    )


def _upnp_class_for_mime(mime_type: str) -> str:
    if mime_type.startswith("image/"):
        return "object.item.imageItem.photo"
    if mime_type.startswith("audio/"):
        return "object.item.audioItem.musicTrack"
    return "object.item.videoItem.movie"


def _build_didl_metadata(url: str, title: str, mime_type: str) -> str:
    upnp_class = _upnp_class_for_mime(mime_type)
    return (
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
        '<item id="0" parentID="-1" restricted="1">'
        f"<dc:title>{escape(title)}</dc:title>"
        f"<upnp:class>{upnp_class}</upnp:class>"
        f'<res protocolInfo="http-get:*:{escape(mime_type)}:*">{escape(url)}</res>'
        "</item>"
        "</DIDL-Lite>"
    )


def cast_url(
    url: str,
    dev: Device | None = None,
    *,
    title: str | None = None,
    mime_type: str | None = None,
) -> None:
    """Cast an HTTP(S) media URL (video, audio, or image) to the TV and start playback."""
    dev = dev or load()
    guessed_mime, _ = mimetypes.guess_type(url)
    mime = mime_type or guessed_mime or "video/mp4"
    display_title = title or Path(urllib.parse.urlparse(url).path).name or "openframe"
    metadata = _build_didl_metadata(url, display_title, mime)

    _soap_call(
        dev,
        AVTRANSPORT_PATH,
        AVTRANSPORT_SERVICE,
        "SetAVTransportURI",
        {
            "InstanceID": 0,
            "CurrentURI": url,
            "CurrentURIMetaData": metadata,
        },
    )
    play(dev)


def _local_ip_for(host: str) -> str:
    """Discover the local LAN interface IP used to reach `host`."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((host, 80))
        return s.getsockname()[0]


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def serve_and_cast_file(
    file_path: str | Path,
    dev: Device | None = None,
    *,
    title: str | None = None,
) -> tuple[http.server.ThreadingHTTPServer, str]:
    """Start an ephemeral local HTTP server for `file_path` and cast it to the TV.

    Returns (server, url). Caller is responsible for keeping the process alive while
    the TV streams the file and calling server.shutdown() when done.
    """
    dev = dev or load()
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    local_ip = _local_ip_for(dev.host)
    handler = functools.partial(_QuietHandler, directory=str(path.parent))
    server = http.server.ThreadingHTTPServer((local_ip, 0), handler)
    port = server.server_address[1]

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    encoded_name = urllib.parse.quote(path.name)
    url = f"http://{local_ip}:{port}/{encoded_name}"
    mime, _ = mimetypes.guess_type(str(path))
    cast_url(url, dev, title=title or path.stem, mime_type=mime)
    return server, url
