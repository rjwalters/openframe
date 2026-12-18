#!/usr/bin/env python3
"""Zero-dependency reachability + info probe. Runs with plain python3, no pip install.

    python3 scripts/probe.py [host]

Reads `host` from `device.toml` if omitted. Prints the REST info payload (including
Wi-Fi MAC and UUID for setting up `device.toml`) and open local control ports.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import urllib.request
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


def _host_from_config() -> str | None:
    if tomllib is None:
        return None
    xdg = os.environ.get("XDG_CONFIG_HOME")
    xdg_cfg = (Path(xdg).expanduser() if xdg else Path.home() / ".config") / "openframe" / "device.toml"
    candidates = [
        Path.cwd() / "device.toml",
        Path(__file__).resolve().parent.parent / "device.toml",
        xdg_cfg,
    ]
    for cfg in candidates:
        if cfg.exists():
            with cfg.open("rb") as fh:
                data = tomllib.load(fh)
            host = data.get("tv", {}).get("host")
            if host:
                return host
    return None


def port_open(host: str, port: int, timeout: float = 2.0) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, port)) == 0


def main() -> int:
    host = sys.argv[1] if len(sys.argv) > 1 else _host_from_config()
    if not host:
        print("Usage: python3 scripts/probe.py <tv-ip>  (or configure device.toml)", file=sys.stderr)
        return 2

    url = f"http://{host}:8001/api/v2/"
    print(f"== {host} ==")
    try:
        with urllib.request.urlopen(url, timeout=4) as r:  # noqa: S310
            info = json.loads(r.read().decode())
        d = info.get("device", {})
        print(f"  name     {d.get('name')}")
        print(f"  model    {d.get('modelName')}  ({d.get('model')})")
        print(f"  power    {d.get('PowerState')}")
        print(f"  frame    {d.get('FrameTVSupport')}")
        print(f"  wifi_mac {d.get('wifiMac')}")
        print(f"  uuid     {d.get('id')}")
    except Exception as e:  # noqa: BLE001
        print(f"  REST :8001 unreachable: {e}")
        return 1

    for port, label in [
        (8001, "rest"),
        (8002, "remote/art"),
        (9197, "upnp"),
        (8080, "devmode"),
    ]:
        print(f"  port {port:<5} {label:<10} {'OPEN' if port_open(host, port) else 'closed'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
