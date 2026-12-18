# Roadmap — Complete Local Control of Samsung "The Frame"

**Vision:** Turn Samsung's *The Frame* from a locked-down SmartThings appliance into a
**fully programmable, local-first living-room display and media hub** — controllable
from the terminal, household phones, Home Assistant, ambient household AI agents, and
attached HDMI appliances, with zero cloud lock-in.

This roadmap is organized by architectural layer and maturity (**Shipped**, **Next**,
**Horizon**, **Exploratory**) rather than artificial dates. Every capability stays
**local-LAN first** and respects Samsung's real hardware/firmware boundaries (see
[`docs/api.md`](docs/api.md) and [`docs/flicker.md`](docs/flicker.md)).

---

## Shipped (`v0.2`)

- **Core local transports:** REST `:8001` (device info + fast concurrent app discovery),
  TLS WebSocket `:8002` (remote keys, hold-to-power-off, text entry, macros, Art Mode
  API `5.0.1.0`), zero-dependency UPnP `:9197` (`RenderingControl` exact volume/mute +
  `AVTransport` URL & local-file casting), and Wi-Fi Wake-on-LAN (`wake --wait`).
- **Full Art Mode CLI:** `on`/`off`, `current`, `list`, `select`, `delete`, Pillow 4K
  image preparation (`cover`/`contain`/`none` + EXIF orientation), mattes & photo
  filters, brightness (`0–10`), color temperature (`-5..+5`), brightness & motion
  sensors, slideshow rotation, thumbnail downloads, and idempotent folder sync with
  SHA-256 manifest + `--prune`.
- **Scriptable CLI & Python package:** `--json` output, multi-TV `-c`/`OPENFRAME_CONFIG`,
  offline unit tests, and verified 2024/Tizen `Y2025` API documentation.

---

## Phase 1 — Persistent State Daemon & Async Core (`Next`)

Right now every CLI call opens a fresh WebSocket/HTTP connection. Real-time automation,
companion apps, and living-room appliances need a **persistent, event-driven TV
controller**.

- **Async WebSocket & Art Mode engine:** evaluate migrating/supporting
  `samsungframetv` (`SamsungTVAsyncArt`, the actively maintained Frame-focused fork of
  `samsungtvws`) for resilient async reconnects and broader 2020–2026 firmware coverage
  (Art Mode API `0.97`, `4.x`, and `5.x`).
- **Local Control Daemon (`openframe daemon` / `openframe serve`):**
  - Maintains persistent subscriptions to Art Mode events (`artwork_changed`,
    `art_mode_changed`), UPnP `RenderingControl`/`AVTransport` state, and REST power/app
    polling with clean sleep/wake reconnection.
  - Exposes a **versioned local HTTP + WebSocket/SSE API** so any client — Python,
    Rust, Go, mobile browsers, Home Assistant, or a dedicated living-room portal
    appliance — can query state and issue commands without re-implementing Samsung's
    quirky protocols.
- **Unified TV State Machine:** normalize Samsung's fragmented signals into one clear
  state: `off` (deep standby), `art` (Art Mode), `app` (named native Tizen app), or
  `hdmi` (external source), with timestamps and last-verified evidence.
- **Apple TV / External Device "Art Mode Guardian":** solve the infamous Frame TV bug
  where putting an Apple TV, game console, or mini-PC to sleep leaves the TV on a
  "No Signal" screen or fully powers it off instead of gliding smoothly back into Art
  Mode.

---

## Phase 2 — Multi-Channel Hardware Control (CEC, DIAL, Ex-Link)

Samsung deliberately restricts some capabilities over `:8002` (such as reliable HDMI
input switching, live active-source notifications, and remote-button forwarding). Total
control means fusing **every** local channel into one coherent interface.

- **HDMI-CEC (`Anynet+`) Backend (`openframe/cec.py`):**
  - Pluggable support for Linux native `/dev/cec*` and **Pulse-Eight USB-CEC**
    (`libcec` / `cec-client`).
  - Unlocks deterministic **wake + active-source switching** to an attached HDMI host,
    **real-time input-change events** (knowing immediately when someone switches away to
    a console or native app), and **forwarded Samsung remote key presses** (letting the
    physical TV remote steer an attached mini-PC or living-room UI directly).
  - **Yield-and-return orchestration:** seamlessly wake the TV and claim HDMI input when
    an attached appliance needs the screen, monitor when the user switches away, and
    hand the screen back to Art Mode (or standby) when idle.
- **DIAL (`:7678`) Deep-Link Control:** leverage the TV's already-open DIAL receiver for
  deep-linking into video apps (e.g., launching a specific YouTube video URL cleanly
  without UI key-mashing).
- **Ex-Link (RS-232 Serial) Adapter (Optional Hardware Track):**
  - Support discrete serial commands (9600 8N1) via USB-serial or an **ESP32/ESPHome
    serial proxy** wired to the One Connect box's Ex-Link port.
  - Provides rock-solid, zero-auth discrete `Power On`, `Power Off`, `HDMI 1–4`, and
    `Art Mode` control even when Wi-Fi drops in deep standby or firmware updates break
    WebSocket tokens.
- **Opt-in SmartThings / OCF Bridge:** strictly optional fallback for querying or
  toggling capabilities Samsung exposes only through OCF/SmartThings (such as picture
  mode, sound mode, or named HDMI inputs on setups without CEC), keeping tokens local
  and never required for core operation.

---

## Phase 3 — Living-Room Ambient Canvas & Programmable Art Mode

The Frame's matte 4K display is uniquely suited to be a **calm, living household
canvas** — not just a static slideshow of stock art.

- **Photo Library & Museum Sync Providers:**
  - **Self-hosted & personal libraries:** declarative sync adapters for **Immich**
    albums, **Apple Photos / iCloud Shared Albums**, and local/NAS photography folders
    (automatically handling 4K 16:9 crop/fit, EXIF orientation, and Samsung's upload
    size limits).
  - **Open museum collections:** curated feeds from The Met, Art Institute of Chicago,
    Rijksmuseum, and Wikimedia Commons, with optional auto-selected complementary mattes.
- **Dynamic Rendered Art & Quiet Ambient Boards (`openframe art render`):**
  - Generate crisp, gallery-grade 4K matte-framed images on the fly (Pillow / headless
    HTML-to-image) and push them straight into Art Mode — no extra HDMI box required:
    - **Morning board:** subtle weather, forecast icon, and today's family calendar
      composited tastefully in the matte margin around artwork.
    - **Instant family photobooth / phone push:** snap a photo on a phone or room camera
      and frame it on the living-room wall in seconds.
    - **Mood & weather-reactive art:** shift displayed art or palette subtly with local
      weather, season, or time of day.
- **Circadian & Routine Scheduling (`openframe schedule`):**
  - Declarative time-of-day and sunset/sunrise schedules (installable via `launchd` on
    macOS or `systemd` on Linux):
    - Warm & dim Art Mode (`brightness` down, `color_temperature` warm) automatically
      during evening / bedtime routines, and brighten cleanly in the morning.
    - Rotate art collections on schedule (weekdays vs. weekends, seasons, holidays).
    - **Presence-gated power:** hook external room-presence signals (mmWave radar, Home
      Assistant, or local vision sensors) so Art Mode glows only when someone is in the
      room and drops to full `openframe off` when empty.

---

## Phase 4 — Human, Phone & AI Agent Interfaces

Make every capability effortlessly reachable from wherever people (and agents) already
are.

- **MCP Server (`openframe mcp`):**
  - First-class **Model Context Protocol** server exposing TV status, Art Mode
    curation/upload/render, circadian lighting, volume/mute, app launching, media
    casting, and macros as structured tools.
  - Allows desktop/coding agents (Claude, Gemini, Codex) and **ambient household AI
    agents** to steer the living-room TV natively, safely, and with explicit state
    feedback.
- **Mobile-First Web Remote & Art Manager (`openframe serve`):**
  - Zero-install, responsive web app served on the LAN so any household phone works as
    an instant remote and art curator — D-pad & playback pad, exact volume slider,
    one-tap app tiles, live Art Mode gallery with thumbnails, drag-and-drop photo
    uploader with matte/filter preview, and routine editor.
- **Home Assistant & MQTT Auto-Discovery:**
  - Optional MQTT bridge advertising the TV (power, Art Mode, brightness, color temp,
    sensors, volume, active app, current artwork) for zero-config Home Assistant
    integration alongside local automation scripts.

---

## Phase 5 — On-TV Sideloading & Custom Tizen Companion (`.wgt`)

Push past the ceiling of Samsung's external network APIs by running our own code
directly on Tizen when Developer Mode is enabled (see [`docs/devmode.md`](docs/devmode.md)).

- **`openframe dev` CLI:** ergonomic wrappers around Tizen's `sdb` (`connect`,
  `devices`, `install`, `launch`, `logs`, `shell`) plus a clean guide for Tizen
  Studio / certificate signing and handling dev-mode expiration.
- **Sideloadable Tizen Companion Widget (`tizen-companion/`):**
  - Lightweight `.wgt` app leveraging Tizen Web APIs (`tizen.tvwindow`,
    `tizen.tvaudiocontrol`, `tizen.systeminfo`, `tizen.power`) to surface native source
    lists, input switching, and telemetry over a local WebSocket back to `openframe`.
  - **Fullscreen Web Receiver / Ambient Kiosk Mode:** optionally render live local web
    dashboards, stories, visual timers, or interactive family displays directly on the
    TV's built-in browser engine — enabling ambient living-room display apps even
    without a dedicated HDMI mini-PC.

---

## Phase 6 — Compatibility, Reliability & Hardware Diagnostics

- **Multi-Model & Firmware Matrix:** community-tested profiles across Frame generations
  (2020 LS03T through 2025/2026 LS03D/LS03F, Tizen 6–9) with automatic capability
  probing (`openframe doctor`) so unsupported endpoints degrade gracefully instead of
  hanging.
- **Multi-TV Fleet Support:** target multiple TVs by name (`openframe --tv bedroom ...`)
  from a single config file, plus synchronized multi-room art updates.
- **Non-Invasive Visual Diagnostics (`scripts/flicker-probe.py`):** optional local
  webcam luminance/quadrant probe that normalizes screen brightness against the
  adjacent wall to objectively log intermittent flicker, dimming-sensor hunting, or
  thermal backlight faults over time.
- **Packaging & Distribution:** publish clean wheels to PyPI (`pip install openframe` /
  `uv tool install openframe`), add CI (lint + pytest), and keep the zero-dep
  diagnostic scripts runnable anywhere.

---

## Guiding Principles

1. **Local-first, privacy-preserving:** never ship TV tokens, LAN topology, photos, or
   household state to third-party clouds.
2. **Evidence over blind toggles:** prefer deterministic state queries (REST, UPnP,
   Art Mode API, CEC, Ex-Link) over firing blind IR/key toggles and hoping.
3. **Composable building blocks:** the CLI, Python library, local daemon protocol, and
   MCP server should all share one clean core so `openframe` works equally well standalone
   or embedded inside a larger smart-home / living-room companion system.
