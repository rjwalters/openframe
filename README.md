# openframe

Local-network control and automation for Samsung "The Frame" TVs (Tizen) — Art Mode
automation & folder sync, remote control & macros, exact UPnP audio & media casting,
app management, and optional developer-mode sideloading.

> **Scope note:** This repo is for *controlling* the TV, not repairing it. The flicker
> on the reference unit is a hardware fault (One Connect cable / box / backlight) that
> software cannot fix. See `docs/flicker.md`.

## Control surfaces

| Surface | Transport | What it does | Auth needed |
|---|---|---|---|
| Device info & Apps | `http://<ip>:8001/api/v2/` | Model, power state, installed/running apps, launch & close | None |
| Audio & Media | `http://<ip>:9197` (UPnP/DLNA) | Exact volume (0–100), mute, play/pause/stop/seek, cast URLs & local files | None |
| Wake-on-LAN | UDP magic packet | Wake the TV from network standby over Wi-Fi | None |
| Remote control | `wss://<ip>:8002` (TLS) | Keys, key aliases, press-and-hold (full power off), text entry, macros | One-time pairing token (`.token`) |
| Art Mode | `wss://<ip>:8002` (`com.samsung.art-app`) | On/off, list/select/upload/delete, 4K auto-prep, mattes, filters, brightness, sensors, slideshow, folder sync | Pairing token |
| Developer mode | `sdb` / `:26101` | Sideload custom Tizen `.wgt` apps (`docs/devmode.md`) | Dev mode enabled on TV |

## Quick start

```bash
git clone https://github.com/rjwalters/openframe.git
cd openframe
uv venv --python 3.13 .venv && source .venv/bin/activate
uv pip install -r requirements.txt
uv pip install --no-deps -e .

# Discover your TV's model, UUID, and Wi-Fi MAC (no pairing needed):
python3 scripts/probe.py <your-tv-ip>

cp device.example.toml device.toml   # or ~/.config/openframe/device.toml (fill in IP & wifi_mac)

# 1. Wake if in standby, then check live status:
openframe wake --wait
openframe status

# 2. Pair once — ACCEPT THE ALLOW PROMPT ON THE TV SCREEN (writes .token):
openframe pair

# 3. Full control:
openframe volume 25                  # exact volume via UPnP
openframe volume +5                  # relative delta
openframe mute toggle
openframe apps                       # installed + running apps
openframe launch youtube             # launch by friendly alias
openframe key home right ok          # remote key aliases
openframe off                        # full power off (holds KEY_POWER)

# 4. Art Mode & folder sync:
openframe art on
openframe art settings
openframe art brightness 5
openframe art sensors --brightness-sensor off --motion-timer off
openframe art upload photo.jpg --matte modern_warm --select
openframe art sync ~/Pictures/frame --matte modern_warm --prune
```

Pass `--json` to any read command (`openframe --json status`, `openframe --json art list`,
etc.) for scriptable output, or `-c path/to/other.toml` (or `OPENFRAME_CONFIG`) to target
another TV.

## Layout

- `openframe/config.py` — TOML device config (`device.toml`)
- `openframe/client.py` — REST `:8001`, Wake-on-LAN, and WebSocket `:8002` connection helpers
- `openframe/upnp.py` — zero-dependency UPnP `RenderingControl` & `AVTransport` client (volume, mute, local casting)
- `openframe/apps.py` — concurrent REST app scanner, launch, close, browser URL open
- `openframe/remote.py` — key aliases, hold-to-power-off, text typing, macros
- `openframe/art.py` — Art Mode v5 controller, Pillow 4K image prep, idempotent folder sync
- `openframe/cli.py` — `openframe` CLI entrypoint
- `scripts/` — standalone zero-dep diagnostic scripts
- `docs/` — verified 2024/Y2025 API notes (`docs/api.md`), dev mode (`docs/devmode.md`), flicker notes (`docs/flicker.md`)
- `tests/` — offline pytest suite
- [`ROADMAP.md`](ROADMAP.md) — long-term architecture for complete local control (daemon, HDMI-CEC, Ex-Link, dynamic Art Mode canvas, MCP server, web UI, Tizen `.wgt` companion)
