"""App discovery, status, launch, and close via Samsung's local REST API (:8001).

On 2022-2025 Samsung Tizen TVs, WebSocket `ed.installedApp.get` is disabled and times
out. Probing `/api/v2/applications/<appId>` over local HTTP `:8001` is fast (<0.3s
concurrently) and returns live installed/running/visible status.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any

from .client import connect, rest_request
from .config import Device, load

# Well-known Samsung Tizen app IDs (merged with any [apps] entries in device.toml).
KNOWN_APPS: dict[str, str] = {
    "youtube": "111299001912",
    "youtube-tv": "3201707014489",
    "netflix": "3201907018807",
    "apple-tv": "3201807016597",
    "prime-video": "3201910019365",
    "disney+": "3201901017640",
    "plex": "3201512006963",
    "spotify": "3201606009684",
    "max": "3202301029760",
    "hulu": "3201601007625",
    "paramount+": "3201710014981",
    "peacock": "3202006020991",
    "tubi": "3201504001965",
    "twitch": "3202203026841",
    "espn": "3201708014618",
    "apple-music": "3201908019041",
    "samsung-tv-plus": "3201710015037",
    "gallery": "3201710015016",
    "smartthings": "3201910019378",
    "steam-link": "3201702011851",
    "browser": "org.tizen.browser",
}

# Friendly shorthand aliases pointing to keys in KNOWN_APPS.
APP_ALIASES: dict[str, str] = {
    "yt": "youtube",
    "yttv": "youtube-tv",
    "appletv": "apple-tv",
    "prime": "prime-video",
    "amazon": "prime-video",
    "disney": "disney+",
    "disneyplus": "disney+",
    "hbo": "max",
    "hbomax": "max",
    "paramount": "paramount+",
    "tvplus": "samsung-tv-plus",
    "web": "browser",
}


@dataclass
class AppStatus:
    alias: str
    app_id: str
    name: str
    version: str
    running: bool
    visible: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "alias": self.alias,
            "id": self.app_id,
            "name": self.name,
            "version": self.version,
            "running": self.running,
            "visible": self.visible,
        }


def catalog(dev: Device | None = None) -> dict[str, str]:
    """Return merged alias -> app_id catalog (built-in + device.toml [apps])."""
    dev = dev or load()
    merged = dict(KNOWN_APPS)
    merged.update(dev.apps)
    return merged


def resolve_app_id(name_or_id: str, dev: Device | None = None) -> str:
    """Resolve a friendly name/alias (e.g. 'youtube', 'appletv') or pass through an app ID."""
    dev = dev or load()
    key = name_or_id.strip().lower()
    merged = catalog(dev)
    if key in merged:
        return merged[key]
    canonical = APP_ALIASES.get(key)
    if canonical and canonical in merged:
        return merged[canonical]
    # Also match stripping dashes/spaces/pluses (e.g. "prime video" -> "prime-video")
    normalized = key.replace(" ", "-")
    if normalized in merged:
        return merged[normalized]
    return name_or_id.strip()


def app_status(name_or_id: str, dev: Device | None = None) -> AppStatus | None:
    """Query a single app via REST `:8001/api/v2/applications/<appId>`.

    Returns None if the app is not installed (HTTP 404).
    """
    dev = dev or load()
    app_id = resolve_app_id(name_or_id, dev)
    status, data = rest_request(dev, f"applications/{app_id}", timeout=min(dev.timeout, 3.0))
    if status != 200 or not isinstance(data, dict) or "id" not in data:
        return None
    # Reverse lookup alias if present
    alias = next((k for k, v in catalog(dev).items() if v == app_id), "")
    return AppStatus(
        alias=alias,
        app_id=str(data["id"]),
        name=str(data.get("name", "")),
        version=str(data.get("version", "")),
        running=bool(data.get("running", False)),
        visible=bool(data.get("visible", False)),
    )


def scan_apps(
    dev: Device | None = None,
    *,
    only_running: bool = False,
    max_workers: int = 8,
) -> list[AppStatus]:
    """Concurrently probe all cataloged apps via REST `:8001` and return installed ones."""
    dev = dev or load()
    entries = list(catalog(dev).items())
    found: list[AppStatus] = []

    def _probe(item: tuple[str, str]) -> AppStatus | None:
        alias, app_id = item
        status, data = rest_request(
            dev, f"applications/{app_id}", timeout=min(dev.timeout, 3.0)
        )
        if status != 200 or not isinstance(data, dict) or "id" not in data:
            return None
        return AppStatus(
            alias=alias,
            app_id=str(data["id"]),
            name=str(data.get("name", "")),
            version=str(data.get("version", "")),
            running=bool(data.get("running", False)),
            visible=bool(data.get("visible", False)),
        )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_probe, entry) for entry in entries]
        for fut in as_completed(futures):
            try:
                st = fut.result()
            except OSError:
                continue
            if st is None:
                continue
            if only_running and not st.running:
                continue
            found.append(st)

    found.sort(key=lambda s: (not s.visible, not s.running, s.name.lower()))
    return found


def launch_app(name_or_id: str, dev: Device | None = None, *, meta_tag: str = "") -> str:
    """Launch an app by friendly name or app ID. Returns the resolved app ID."""
    dev = dev or load()
    app_id = resolve_app_id(name_or_id, dev)
    if not meta_tag:
        status, _ = rest_request(dev, f"applications/{app_id}", method="POST")
        if 200 <= status < 300:
            return app_id
    # Fallback to WebSocket launch (also needed for deep-link meta_tag)
    with connect(dev) as tv:
        tv.run_app(app_id, meta_tag=meta_tag)
    return app_id


def close_app(name_or_id: str, dev: Device | None = None) -> bool:
    """Close a running app via REST DELETE `/api/v2/applications/<appId>`."""
    dev = dev or load()
    app_id = resolve_app_id(name_or_id, dev)
    status, _ = rest_request(dev, f"applications/{app_id}", method="DELETE")
    return 200 <= status < 300


def open_url(url: str, dev: Device | None = None) -> None:
    """Open a URL in the TV's web browser."""
    dev = dev or load()
    with connect(dev) as tv:
        tv.open_browser(url)
