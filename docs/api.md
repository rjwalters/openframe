# Local API Notes — 2024 Samsung The Frame (`QN65LS03DAFXZA`, Tizen `Y2025`)

Empirically verified against a 2024 65" Samsung The Frame (`QN65LS03DAFXZA`, firmware `Y2025`,
REST API `2.0.25`, Art Mode API `5.0.1.0`).

## Open Local Ports

| Port | Protocol | Purpose | Auth |
|---|---|---|---|
| `8001` | HTTP REST | `/api/v2/` device info & `/api/v2/applications/<appId>` status/launch/close | None |
| `8002` | HTTPS / WSS | Secure remote control (`samsung.remote.control`) & Art Mode (`com.samsung.art-app`) | One-time on-screen pairing token (`.token`) |
| `9197` | HTTP SOAP (UPnP) | MediaRenderer (`/dmr`): `RenderingControl1` (volume/mute/captions) & `AVTransport1` (play/pause/stop/seek/cast) | None |
| `7678` | HTTP | DIAL receiver (`/nservice/`) | None |
| `7000` | RTSP/HTTP | AirPlay | AirPlay pairing |
| `26101` / `8080` | SDB / HTTP | Developer mode sideloading (only active when enabled on the TV; see `docs/devmode.md`) | Dev mode IP allowlist |

## Power States & Wake-on-LAN

- **Standby / Off**: The Frame drops off `:8001`/`:8002` in deep network standby, though
  its Wi-Fi MAC (`wifi_mac` in `device.toml`) stays responsive to **Wake-on-LAN** magic
  packets (`openframe wake --wait`).
- **Art Mode vs Full Power Off**:
  - Short press `KEY_POWER` toggles between active TV and Art Mode.
  - Long press `KEY_POWER` (~3.5s, `openframe off`) fully powers the TV off.

## 2024 / Y2025 Quirks Handled by `openframe`

1. **WebSocket `ed.installedApp.get` (`app_list()`) is disabled**:
   Calling `tv.app_list()` over `:8002` never receives a reply on 2024/Y2025 Tizen and
   will hang forever if no socket timeout is configured. `openframe` sets an explicit
   socket timeout and discovers installed/running/visible apps via concurrent HTTP GETs
   to `http://<host>:8001/api/v2/applications/<appId>`.
2. **Art Mode `get_artmode` returns `'on'` / `'off'` strings**:
   Do not test truthiness directly (`bool("off")` is `True`!). `openframe/art.py`
   normalizes this via `parse_artmode_bool()`.
3. **Art Mode category IDs (`API 5.0.1.0`)**:
   - `MY-C0002` — My Photos (user uploads, `MY_F*` content IDs)
   - `MY-C0004` — Favorites
   - `MY-C0008` — Art Store / Recents (`SAM-S*` content IDs)
4. **Art Mode slideshow vs legacy auto-rotation**:
   `get_auto_rotation_status` times out on `5.0.1.0`; use `get_slideshow_status` /
   `set_slideshow_status` instead.
5. **Art Mode settings (`get_artmode_settings`)**:
   Returns a nested JSON array inside `data` covering:
   - `brightness`: `0..10`
   - `color_temperature`: `-5..5`
   - `motion_sensitivity`: `1..3`
   - `motion_timer`: `off`, `5`, `15`, `30`, `60`, `120`, `240` (minutes)
   - `brightness_sensor_setting`: `on` / `off`
6. **Exact Volume & Mute**:
   WebSocket `KEY_VOLUP`/`KEY_VOLDOWN` can only step blindly. UPnP `RenderingControl1`
   on `:9197` provides exact `GetVolume`/`SetVolume` (`0..100`) and `GetMute`/`SetMute`
   without needing pairing.
