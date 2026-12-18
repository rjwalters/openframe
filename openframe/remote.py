"""Remote control keys, friendly aliases, hold-to-power-off, text entry, and macros."""

from __future__ import annotations

import time
from collections.abc import Sequence

from .client import connect
from .config import Device, load

# Friendly lowercase names -> Samsung KEY_* codes.
KEY_ALIASES: dict[str, str] = {
    # Power / Art
    "power": "KEY_POWER",
    "poweroff": "KEY_POWEROFF",
    "art": "KEY_AMBIENT",
    "ambient": "KEY_AMBIENT",
    # Navigation
    "up": "KEY_UP",
    "down": "KEY_DOWN",
    "left": "KEY_LEFT",
    "right": "KEY_RIGHT",
    "ok": "KEY_ENTER",
    "enter": "KEY_ENTER",
    "select": "KEY_ENTER",
    "back": "KEY_RETURN",
    "return": "KEY_RETURN",
    "exit": "KEY_EXIT",
    "home": "KEY_HOME",
    "menu": "KEY_MENU",
    "settings": "KEY_MENU",
    "tools": "KEY_TOOLS",
    "info": "KEY_INFO",
    "guide": "KEY_GUIDE",
    # Sources / Inputs
    "source": "KEY_SOURCE",
    "hdmi": "KEY_HDMI",
    "hdmi1": "KEY_HDMI1",
    "hdmi2": "KEY_HDMI2",
    "hdmi3": "KEY_HDMI3",
    "hdmi4": "KEY_HDMI4",
    "tv": "KEY_DTV",
    # Volume / Channels
    "volup": "KEY_VOLUP",
    "vol+": "KEY_VOLUP",
    "voldown": "KEY_VOLDOWN",
    "vol-": "KEY_VOLDOWN",
    "mute": "KEY_MUTE",
    "chup": "KEY_CHUP",
    "ch+": "KEY_CHUP",
    "chdown": "KEY_CHDOWN",
    "ch-": "KEY_CHDOWN",
    "chlist": "KEY_CH_LIST",
    "prech": "KEY_PRECH",
    # Playback
    "play": "KEY_PLAY",
    "pause": "KEY_PAUSE",
    "playpause": "KEY_PLAY_BACK",
    "stop": "KEY_STOP",
    "ff": "KEY_FF",
    "rewind": "KEY_REWIND",
    "rw": "KEY_REWIND",
    "record": "KEY_REC",
    # Colors / Digits
    "red": "KEY_RED",
    "green": "KEY_GREEN",
    "yellow": "KEY_YELLOW",
    "blue": "KEY_BLUE",
    **{str(d): f"KEY_{d}" for d in range(10)},
}


def normalize_key(key: str) -> str:
    """Resolve a friendly alias (e.g. 'home', 'vol+') or normalize a KEY_* code."""
    raw = key.strip()
    lower = raw.lower()
    if lower in KEY_ALIASES:
        return KEY_ALIASES[lower]
    upper = raw.upper()
    if upper.startswith("KEY_"):
        return upper
    return f"KEY_{upper}"


def send_keys(
    keys: Sequence[str],
    dev: Device | None = None,
    *,
    delay: float = 0.35,
) -> list[str]:
    """Send one or more remote keys over a single WebSocket session."""
    dev = dev or load()
    normalized = [normalize_key(k) for k in keys]
    with connect(dev, key_press_delay=delay) as tv:
        for k in normalized:
            tv.send_key(k)
    return normalized


def hold_key(
    key: str,
    seconds: float = 3.0,
    dev: Device | None = None,
) -> str:
    """Press and hold a remote key for `seconds` (e.g. hold KEY_POWER to fully power off)."""
    dev = dev or load()
    norm = normalize_key(key)
    with connect(dev, timeout=max(dev.timeout, seconds + 5.0)) as tv:
        tv.hold_key(norm, seconds)
    return norm


def power_off(dev: Device | None = None, *, hold_seconds: float = 3.5) -> None:
    """Fully power off The Frame (long-press KEY_POWER instead of entering Art Mode)."""
    hold_key("KEY_POWER", seconds=hold_seconds, dev=dev)


def power_toggle(dev: Device | None = None) -> None:
    """Short-press KEY_POWER (on The Frame this toggles between TV and Art Mode)."""
    send_keys(["KEY_POWER"], dev=dev)


def send_text(text: str, dev: Device | None = None, *, end: bool = True) -> None:
    """Type text into the currently focused TV input field."""
    dev = dev or load()
    with connect(dev) as tv:
        tv.send_text(text)
        if end:
            tv.end_text()


def run_macro(
    steps: Sequence[str],
    dev: Device | None = None,
    *,
    delay: float = 0.35,
) -> list[str]:
    """Execute a sequence of steps over one WebSocket session.

    Supported step syntax:
      - `sleep:<seconds>`       pause locally
      - `hold:<key>:<seconds>`  press and hold a key
      - `text:<string>`         type text into the active IME
      - `<key>`                 key alias or KEY_* code
    """
    dev = dev or load()
    executed: list[str] = []
    with connect(dev, key_press_delay=delay) as tv:
        for raw in steps:
            step = raw.strip()
            if not step:
                continue
            if step.startswith("sleep:"):
                secs = float(step.split(":", 1)[1])
                time.sleep(secs)
                executed.append(f"sleep:{secs}")
            elif step.startswith("hold:"):
                parts = step.split(":", 2)
                if len(parts) != 3:
                    raise ValueError(f"Invalid hold step (expected hold:<key>:<sec>): {step}")
                k = normalize_key(parts[1])
                secs = float(parts[2])
                tv.hold_key(k, secs)
                executed.append(f"hold:{k}:{secs}")
            elif step.startswith("text:"):
                txt = step.split(":", 1)[1]
                tv.send_text(txt)
                tv.end_text()
                executed.append(f"text:{txt}")
            else:
                k = normalize_key(step)
                tv.send_key(k)
                executed.append(k)
    return executed
