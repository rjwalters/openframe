"""Load device configuration from device.toml (falling back to device.example.toml)."""

from __future__ import annotations

import ipaddress
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    try:
        import tomli as tomllib  # type: ignore
    except ModuleNotFoundError:
        sys.exit("Python 3.11+ or `pip install tomli` required to read device.toml")

REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Device:
    name: str
    host: str
    model: str
    uuid: str
    rest_port: int
    remote_port: int
    devmode_port: int
    wifi_mac: str
    client_name: str
    token_path: Path
    upnp_port: int = 9197
    timeout: float = 5.0
    broadcast: str = ""
    apps: dict[str, str] = field(default_factory=dict)
    macros: dict[str, list[str]] = field(default_factory=dict)

    @property
    def rest_url(self) -> str:
        return f"http://{self.host}:{self.rest_port}/api/v2/"

    @property
    def upnp_url(self) -> str:
        return f"http://{self.host}:{self.upnp_port}"

    @property
    def wol_broadcast(self) -> str:
        """Broadcast IP for Wake-on-LAN (explicit config or /24 subnet broadcast)."""
        if self.broadcast:
            return self.broadcast
        try:
            net = ipaddress.IPv4Network(f"{self.host}/24", strict=False)
            return str(net.broadcast_address)
        except ValueError:
            return "255.255.255.255"


def load(path: str | Path | None = None) -> Device:
    """Load device.toml (or OPENFRAME_CONFIG), falling back to device.example.toml."""
    env_path = os.environ.get("OPENFRAME_CONFIG")
    if path is not None:
        cfg_path = Path(path).expanduser()
    elif env_path:
        cfg_path = Path(env_path).expanduser()
    else:
        real = REPO_ROOT / "device.toml"
        cfg_path = real if real.exists() else REPO_ROOT / "device.example.toml"

    if not cfg_path.exists():
        sys.exit(f"No device config found at {cfg_path}")

    with cfg_path.open("rb") as fh:
        data = tomllib.load(fh)

    tv = data.get("tv", {})
    ports = data.get("ports", {})
    client = data.get("client", {})
    token_file = Path(client.get("token_file", ".token"))
    token_path = token_file if token_file.is_absolute() else (cfg_path.parent / token_file)

    raw_apps = data.get("apps", {})
    apps = {str(k).lower(): str(v) for k, v in raw_apps.items()}

    raw_macros = data.get("macros", {})
    macros = {str(k): [str(step) for step in v] for k, v in raw_macros.items()}

    return Device(
        name=tv.get("name", "The Frame"),
        host=tv["host"],
        model=tv.get("model", ""),
        uuid=tv.get("uuid", ""),
        rest_port=int(ports.get("rest", 8001)),
        remote_port=int(ports.get("remote", 8002)),
        devmode_port=int(ports.get("devmode", 8080)),
        upnp_port=int(ports.get("upnp", 9197)),
        wifi_mac=tv.get("wifi_mac", ""),
        broadcast=tv.get("broadcast", ""),
        client_name=client.get("name", "openframe"),
        token_path=token_path,
        timeout=float(client.get("timeout", 5.0)),
        apps=apps,
        macros=macros,
    )
