# CLAUDE.md — openframe

Context for any contributor or coding agent working on this repo.

## What this is

Local-network control + automation for Samsung "The Frame" TVs (Tizen). Three goals,
in priority order: **(1) Art Mode automation** (schedule/upload/sync art and photos),
**(2) remote, UPnP audio/casting, and app control**, **(3) dev mode / sideloading**
custom Tizen apps.

## What this is NOT

Not a hardware repair tool. Panel/backlight flicker on Frame TVs is usually a hardware
fault (One Connect cable/box, backlight/LED driver, or T-con). No software or
service-menu trick fixes hardware faults — don't go down that road or imply the repo
can. See `docs/flicker.md`.

## Reference TV profile

Real per-device values live in `device.toml` (gitignored); `device.example.toml` holds
placeholders only. Tested on:

- Model `QN65LS03DAFXZA`, model code `24_PTM_FTV_T09` (2024 LS03D, Tizen `Y2025` firmware)
- REST API `:8001` (v2.0.25), secure remote + Art Mode WebSocket `:8002` (`TokenAuthSupport: true`, Art Mode API `5.0.1.0`), UPnP MediaRenderer `:9197`
- `developerMode: 0` by default — dev mode is OFF and must be enabled from the TV UI

> Keep real IPs, MACs, UUIDs, and tokens out of git — `.token` and `device.toml` are ignored.

## Pairing model (important)

First connect on `:8002` pops an **"Allow / Deny" prompt on the TV screen**. Accepting
returns a token that must be reused on every later connect, or you re-prompt each time.
`openframe pair` captures it to `.token`. Unattended remote/Art Mode calls require that
one-time on-screen acceptance first. (REST `:8001`, UPnP `:9197`, and WoL need no pairing.)

## Enabling developer mode (manual, on the TV)

Not automatable from off-device. On the TV: Apps → press `1 2 3 4 5` on the remote →
toggle **Developer mode On** → enter your dev machine's LAN IP → reboot TV. See
`docs/devmode.md`.

## Conventions

- Python 3.11+, `samsungtvws` for the WebSocket/Art API, `Pillow` for 4K image prep, stdlib for REST/UPnP. Keep deps in `requirements.txt` and `pyproject.toml`.
- Config via `device.toml` (TOML), read by `openframe/config.py`. No hardcoded IPs in code.
- Standalone one-offs go in `scripts/` and must run without installing the package.
- Local-LAN only — never send TV identifiers, tokens, or owner details to any external service.
