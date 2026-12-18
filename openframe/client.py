"""Connection, REST, and Wake-on-LAN primitives over our Device config."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from typing import Any

from .config import Device, load


def rest_request(
    dev: Device,
    path: str = "",
    *,
    method: str = "GET",
    timeout: float | None = None,
) -> tuple[int, Any]:
    """Call the local HTTP REST API on dev.rest_port (default :8001).

    Returns (status_code, decoded_json_or_text).
    """
    url = dev.rest_url + path.lstrip("/")
    req = urllib.request.Request(url, method=method)
    effective_timeout = dev.timeout if timeout is None else timeout
    try:
        with urllib.request.urlopen(req, timeout=effective_timeout) as resp:  # noqa: S310
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return err.code, raw


def fetch_info(dev: Device, timeout: float = 4.0) -> dict[str, Any]:
    """Hit the unauthenticated REST info endpoint. No pairing required."""
    status, data = rest_request(dev, "", timeout=timeout)
    if status != 200 or not isinstance(data, dict):
        raise OSError(f"Unexpected REST response ({status}): {data}")
    return data


def is_reachable(dev: Device, timeout: float = 2.0) -> bool:
    """Return True if the TV answers the REST info endpoint."""
    try:
        fetch_info(dev, timeout=timeout)
        return True
    except OSError:
        return False


def wake(
    dev: Device | None = None,
    *,
    wait: bool = False,
    timeout: float = 20.0,
    poll_interval: float = 1.5,
) -> bool:
    """Send Wake-on-LAN magic packets to the TV's Wi-Fi MAC.

    If `wait=True`, poll `:8001` until the TV answers or `timeout` elapses.
    Returns True if the TV is reachable (or always True when wait=False).
    """
    import wakeonlan

    dev = dev or load()
    if not dev.wifi_mac:
        raise ValueError("No wifi_mac configured in device.toml; cannot send Wake-on-LAN.")

    send_fn = getattr(wakeonlan, "wake", None) or wakeonlan.send_magic_packet
    # Send to both the global broadcast and the TV's subnet broadcast for reliability.
    targets = list(dict.fromkeys(["255.255.255.255", dev.wol_broadcast]))
    for ip_addr in targets:
        send_fn(dev.wifi_mac, ip_address=ip_addr)

    if not wait:
        return True

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_reachable(dev, timeout=min(2.0, max(0.5, deadline - time.monotonic()))):
            return True
        time.sleep(poll_interval)
    return False


@contextmanager
def connect(
    dev: Device | None = None,
    *,
    art: bool = False,
    timeout: float | None = None,
    key_press_delay: float = 0.35,
):
    """Yield a connected SamsungTVWS (or SamsungTVArt when art=True) client.

    First use pops an Allow/Deny prompt on the TV. Accept it; the returned
    token is written to dev.token_path and reused on later connects.
    """
    # Imported lazily so `openframe info` works before deps are installed.
    from samsungtvws import SamsungTVWS

    dev = dev or load()
    effective_timeout = dev.timeout if timeout is None else timeout
    tv = SamsungTVWS(
        host=dev.host,
        port=dev.remote_port,
        token_file=str(dev.token_path),
        name=dev.client_name,
        timeout=effective_timeout,
        key_press_delay=key_press_delay,
    )
    if art:
        art_client = tv.art()
        try:
            yield art_client
        finally:
            for obj in (art_client, tv):
                try:
                    obj.close()
                except Exception:
                    pass
    else:
        try:
            yield tv
        finally:
            try:
                tv.close()
            except Exception:
                pass
