"""openframe command-line interface.

Control a Samsung "The Frame" TV over the local network:
  status, info, wake, off, pair,
  key, hold, type, macro,
  volume, mute, media (status/play/pause/stop/seek/cast),
  apps, launch, close, open-url,
  art (status/on/off/current/list/select/upload/delete/matte/mattes/
       filter/filters/settings/brightness/color-temp/sensors/slideshow/thumbs/sync).
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import time
from pathlib import Path
from typing import Any

from . import __version__, apps, remote, upnp
from .art import VALID_MOTION_TIMERS, ArtController
from .client import connect, fetch_info, wake
from .config import Device, load


def _dev(args: argparse.Namespace) -> Device:
    return load(getattr(args, "config", None))


def _dump_json(data: Any) -> int:
    print(json.dumps(data, indent=2, sort_keys=True))
    return 0


# ---------------------------------------------------------------------------
# Power, status, info, pairing
# ---------------------------------------------------------------------------


def cmd_info(args: argparse.Namespace) -> int:
    dev = _dev(args)
    try:
        data = fetch_info(dev)
    except OSError as e:
        print(
            f"{dev.name} at {dev.host}:{dev.rest_port} did not answer ({e}).\n"
            "Try `openframe wake --wait` if the TV is in network standby.",
            file=sys.stderr,
        )
        return 1
    if args.json:
        return _dump_json(data)
    d = data.get("device", {})
    name = html.unescape(str(d.get("name", dev.name)))
    print(f"{name}  [{d.get('modelName', dev.model)}]")
    print(f"  host        {d.get('ip', dev.host)}")
    print(f"  power       {d.get('PowerState', '?')}")
    print(f"  resolution  {d.get('resolution', '?')}")
    print(f"  frame tv    {d.get('FrameTVSupport', '?')}")
    print(f"  token auth  {d.get('TokenAuthSupport', '?')}")
    print(f"  dev mode    {d.get('developerMode', '?')} (ip={d.get('developerIP', '?')})")
    print(f"  api version {data.get('version', '?')}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Unified live snapshot: REST info, UPnP volume/mute, Art Mode, and running apps."""
    dev = _dev(args)
    snapshot: dict[str, Any] = {
        "host": dev.host,
        "reachable": False,
        "paired": dev.token_path.exists(),
    }
    try:
        info = fetch_info(dev, timeout=3.0)
    except OSError as e:
        snapshot["error"] = str(e)
        if args.json:
            return _dump_json(snapshot)
        print(f"{dev.name} ({dev.host}): unreachable ({e})")
        print("Hint: run `openframe wake --wait` to wake via Wake-on-LAN.")
        return 1

    d = info.get("device", {})
    snapshot["reachable"] = True
    snapshot["name"] = html.unescape(str(d.get("name", dev.name)))
    snapshot["model"] = d.get("modelName", dev.model)
    snapshot["power"] = d.get("PowerState", "?")
    snapshot["developer_mode"] = d.get("developerMode") == "1"

    # UPnP audio (no pairing required)
    try:
        snapshot["volume"] = upnp.get_volume(dev)
        snapshot["mute"] = upnp.get_mute(dev)
    except Exception:
        snapshot["volume"] = None
        snapshot["mute"] = None

    # Running apps via REST (no pairing required)
    try:
        running = apps.scan_apps(dev, only_running=True)
        snapshot["running_apps"] = [a.to_dict() for a in running]
    except Exception:
        snapshot["running_apps"] = []

    # Art Mode via WS (only if paired)
    if dev.token_path.exists():
        try:
            with ArtController(dev, timeout=4.0) as art:
                art_on = art.is_art_mode()
                cur = art.current()
                settings = art.settings()
                snapshot["art"] = {
                    "mode": "on" if art_on else "off",
                    "api_version": art.api_version(),
                    "current": {
                        "content_id": cur.get("content_id"),
                        "category_id": cur.get("category_id"),
                        "matte_id": cur.get("matte_id"),
                    },
                    "settings": {k: v.get("value") for k, v in settings.items()},
                }
        except Exception as e:
            snapshot["art"] = {"error": str(e)}

    if args.json:
        return _dump_json(snapshot)

    print(f"{snapshot['name']}  [{snapshot['model']}]  ({dev.host})")
    print(f"  power     {snapshot['power']}")
    if snapshot["volume"] is not None:
        mute_str = " (muted)" if snapshot["mute"] else ""
        print(f"  audio     volume {snapshot['volume']}{mute_str}")
    art_info = snapshot.get("art")
    if isinstance(art_info, dict) and "mode" in art_info:
        cur = art_info["current"]
        st = art_info["settings"]
        print(f"  art mode  {art_info['mode']}  (api {art_info['api_version']})")
        print(f"  artwork   {cur.get('content_id')}  matte={cur.get('matte_id')}")
        if st:
            print(
                f"  art cfg   brightness={st.get('brightness')} "
                f"temp={st.get('color_temperature')} "
                f"sensor={st.get('brightness_sensor_setting')} "
                f"motion_timer={st.get('motion_timer')}"
            )
    elif not snapshot["paired"]:
        print("  art mode  (not paired — run `openframe pair`)")
    if snapshot["running_apps"]:
        names = ", ".join(
            f"{a['name']}{'*' if a['visible'] else ''}" for a in snapshot["running_apps"]
        )
        print(f"  apps      {names}")
    return 0


def cmd_wake(args: argparse.Namespace) -> int:
    dev = _dev(args)
    print(f"Sending Wake-on-LAN to {dev.name} ({dev.wifi_mac}) ...")
    ok = wake(dev, wait=args.wait, timeout=args.timeout)
    if args.wait:
        if ok:
            print(f"{dev.name} is awake at {dev.host}.")
            return 0
        print(f"Timed out waiting for {dev.host} after {args.timeout}s.", file=sys.stderr)
        return 1
    print("Magic packet sent.")
    return 0


def cmd_off(args: argparse.Namespace) -> int:
    dev = _dev(args)
    remote.power_off(dev, hold_seconds=args.hold)
    print(f"Sent full power-off (held KEY_POWER for {args.hold:.1f}s).")
    return 0


def cmd_pair(args: argparse.Namespace) -> int:
    dev = _dev(args)
    print(f"Connecting to {dev.name} at {dev.host}:{dev.remote_port} ...")
    print(">>> ACCEPT the Allow/Deny prompt on the TV screen now. <<<")
    with connect(dev, timeout=30.0) as tv:
        tv.send_key("KEY_HOME")
    if dev.token_path.exists():
        print(f"Paired. Token saved to {dev.token_path}")
        return 0
    print("No token written — prompt may have been declined or timed out.", file=sys.stderr)
    return 1


# ---------------------------------------------------------------------------
# Remote control, keys, text, macros
# ---------------------------------------------------------------------------


def cmd_key(args: argparse.Namespace) -> int:
    dev = _dev(args)
    sent = remote.send_keys(args.keys, dev=dev, delay=args.delay)
    for k in sent:
        print(f"sent {k}")
    return 0


def cmd_hold(args: argparse.Namespace) -> int:
    dev = _dev(args)
    norm = remote.hold_key(args.key, seconds=args.seconds, dev=dev)
    print(f"held {norm} for {args.seconds:.1f}s")
    return 0


def cmd_type(args: argparse.Namespace) -> int:
    dev = _dev(args)
    remote.send_text(args.text, dev=dev, end=not args.no_end)
    print(f"typed {args.text!r}")
    return 0


def cmd_macro(args: argparse.Namespace) -> int:
    dev = _dev(args)
    if args.name == "list":
        if not dev.macros:
            print("No macros defined in device.toml ([macros]).")
            return 0
        for name, steps in sorted(dev.macros.items()):
            print(f"{name:20} {' '.join(steps)}")
        return 0
    steps = dev.macros.get(args.name)
    if not steps:
        print(f"Unknown macro {args.name!r}. Define it under [macros] in device.toml.", file=sys.stderr)
        return 1
    executed = remote.run_macro(steps, dev=dev, delay=args.delay)
    print(f"macro {args.name}: {' -> '.join(executed)}")
    return 0


# ---------------------------------------------------------------------------
# Audio & Media (UPnP :9197)
# ---------------------------------------------------------------------------


def cmd_volume(args: argparse.Namespace) -> int:
    dev = _dev(args)
    if args.level is None:
        vol = upnp.get_volume(dev)
        if args.json:
            return _dump_json({"volume": vol})
        print(vol)
        return 0

    raw = args.level.strip()
    if raw.startswith(("+", "-")):
        vol = upnp.adjust_volume(int(raw), dev=dev)
    else:
        vol = upnp.set_volume(int(raw), dev=dev)
    if args.json:
        return _dump_json({"volume": vol})
    print(f"volume: {vol}")
    return 0


def cmd_mute(args: argparse.Namespace) -> int:
    dev = _dev(args)
    state = args.state
    if state is None:
        muted = upnp.get_mute(dev)
    elif state == "on":
        muted = upnp.set_mute(True, dev=dev)
    elif state == "off":
        muted = upnp.set_mute(False, dev=dev)
    else:
        muted = upnp.toggle_mute(dev=dev)
    if args.json:
        return _dump_json({"mute": muted})
    print("mute:", "on" if muted else "off")
    return 0


def cmd_media(args: argparse.Namespace) -> int:
    dev = _dev(args)
    sub = args.media_cmd
    if sub == "status":
        data = {
            "transport": upnp.get_transport_info(dev),
            "position": upnp.get_position_info(dev),
            "media": upnp.get_media_info(dev),
        }
        if args.json:
            return _dump_json(data)
        print("state:   ", data["transport"].get("CurrentTransportState", "?"))
        print("position:", data["position"].get("RelTime", "?"), "/", data["position"].get("TrackDuration", "?"))
        uri = data["media"].get("CurrentURI", "")
        if uri:
            print("uri:     ", uri)
        return 0
    if sub == "play":
        upnp.play(dev)
        print("playing")
        return 0
    if sub == "pause":
        upnp.pause(dev)
        print("paused")
        return 0
    if sub == "stop":
        upnp.stop(dev)
        print("stopped")
        return 0
    if sub == "seek":
        upnp.seek(args.target, dev=dev)
        print(f"seeked to {args.target}")
        return 0
    if sub == "cast":
        target = args.target
        if target.startswith(("http://", "https://")):
            upnp.cast_url(target, dev=dev, title=args.title)
            print(f"casting {target}")
            return 0
        server, url = upnp.serve_and_cast_file(target, dev=dev, title=args.title)
        print(f"casting local file via {url}")
        print("Serving until playback stops (press Ctrl+C to stop) ...")
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            print("\nStopping local media server.")
        finally:
            server.shutdown()
            server.server_close()
        return 0
    return 2


# ---------------------------------------------------------------------------
# Apps (REST :8001)
# ---------------------------------------------------------------------------


def cmd_apps(args: argparse.Namespace) -> int:
    dev = _dev(args)
    found = apps.scan_apps(dev, only_running=args.running)
    if args.json:
        return _dump_json([a.to_dict() for a in found])
    if not found:
        print("No matching apps found.")
        return 0
    for a in found:
        state = "VISIBLE" if a.visible else ("running" if a.running else "installed")
        print(f"{a.alias:16} {a.app_id:18} {state:10} {a.name} ({a.version})")
    return 0


def cmd_launch(args: argparse.Namespace) -> int:
    dev = _dev(args)
    app_id = apps.launch_app(args.app, dev=dev, meta_tag=args.meta or "")
    print(f"launched {args.app} ({app_id})")
    return 0


def cmd_close(args: argparse.Namespace) -> int:
    dev = _dev(args)
    ok = apps.close_app(args.app, dev=dev)
    if ok:
        print(f"closed {args.app}")
        return 0
    print(f"could not close {args.app} (may not be running)", file=sys.stderr)
    return 1


def cmd_open_url(args: argparse.Namespace) -> int:
    dev = _dev(args)
    apps.open_url(args.url, dev=dev)
    print(f"opened {args.url}")
    return 0


# ---------------------------------------------------------------------------
# Art Mode
# ---------------------------------------------------------------------------


def cmd_art(args: argparse.Namespace) -> int:
    dev = _dev(args)
    sub = args.art_cmd

    with ArtController(dev) as art:
        if sub == "status":
            on = art.is_art_mode()
            ver = art.api_version()
            if args.json:
                return _dump_json({"art_mode": on, "api_version": ver})
            print(f"art mode: {'on' if on else 'off'} (api {ver})")
            return 0

        if sub == "on":
            art.set_art_mode(True)
            print("art mode: on")
            return 0

        if sub == "off":
            art.set_art_mode(False)
            print("art mode: off")
            return 0

        if sub == "current":
            cur = art.current()
            if args.json:
                return _dump_json(cur)
            print(f"content_id:        {cur.get('content_id', '?')}")
            print(f"category_id:       {cur.get('category_id', '?')}")
            print(f"matte_id:          {cur.get('matte_id', '?')}")
            print(f"portrait_matte_id: {cur.get('portrait_matte_id', '?')}")
            print(f"content_type:      {cur.get('content_type', '?')}")
            return 0

        if sub == "list":
            items = art.list_art(category=args.category)
            if args.json:
                return _dump_json(items)
            for item in items:
                dims = f"{item.get('width', 0)}x{item.get('height', 0)}"
                print(
                    f"{item.get('content_id', '?'):18} "
                    f"{item.get('category_id', ''):10} "
                    f"{dims:11} "
                    f"matte={item.get('matte_id', '')}"
                )
            print(f"({len(items)} items)")
            return 0

        if sub == "select":
            art.select(args.content_id, category=args.category, show=not args.no_show)
            print(f"selected {args.content_id}")
            return 0

        if sub == "upload":
            cid = art.upload(
                args.file,
                matte=args.matte,
                portrait_matte=args.portrait_matte,
                filter_id=args.filter,
                fit=args.fit,
                quality=args.quality,
                select=args.select,
            )
            if args.json:
                return _dump_json({"content_id": cid})
            print(f"uploaded as {cid}")
            return 0

        if sub == "delete":
            ok = art.delete(args.content_ids)
            if ok:
                print(f"deleted {len(args.content_ids)} item(s)")
                return 0
            print("delete reported failure", file=sys.stderr)
            return 1

        if sub == "mattes":
            m = art.mattes()
            if args.json:
                return _dump_json(m)
            types = [t.get("matte_type", t) for t in m.get("matte_types", [])]
            colors = [c.get("color", c) for c in m.get("matte_colors", [])]
            print("types: ", ", ".join(types))
            print("colors:", ", ".join(colors))
            print("format: <type>_<color> (e.g. modern_warm, shadowbox_polar) or none")
            return 0

        if sub == "matte":
            cid = args.content_id or art.current().get("content_id")
            if not cid:
                print("Could not determine current artwork content_id.", file=sys.stderr)
                return 1
            art.set_matte(cid, args.matte_id, portrait_matte=args.portrait_matte)
            print(f"set matte on {cid} -> {args.matte_id}")
            return 0

        if sub == "filters":
            flist = art.filters()
            if args.json:
                return _dump_json(flist)
            print("filters:", ", ".join(flist))
            return 0

        if sub == "filter":
            cid = args.content_id or art.current().get("content_id")
            if not cid:
                print("Could not determine current artwork content_id.", file=sys.stderr)
                return 1
            art.set_filter(cid, args.filter_id)
            print(f"set filter on {cid} -> {args.filter_id}")
            return 0

        if sub == "settings":
            st = art.settings()
            if args.json:
                return _dump_json(st)
            for name, meta in st.items():
                extra = ""
                if "min" in meta and "max" in meta:
                    extra = f"  ({meta['min']}..{meta['max']})"
                elif "valid_values" in meta:
                    extra = f"  ({', '.join(map(str, meta['valid_values']))})"
                print(f"{name:28} {meta.get('value')}{extra}")
            return 0

        if sub == "brightness":
            if args.value is None:
                val = art.get_brightness()
                if args.json:
                    return _dump_json({"brightness": val})
                print(val)
                return 0
            art.set_brightness(args.value)
            print(f"brightness: {max(0, min(10, args.value))}")
            return 0

        if sub == "color-temp":
            if args.value is None:
                val = art.get_color_temperature()
                if args.json:
                    return _dump_json({"color_temperature": val})
                print(val)
                return 0
            art.set_color_temperature(args.value)
            print(f"color temperature: {max(-5, min(5, args.value))}")
            return 0

        if sub == "sensors":
            changed = False
            if args.brightness_sensor is not None:
                art.set_brightness_sensor(args.brightness_sensor == "on")
                print(f"brightness sensor: {args.brightness_sensor}")
                changed = True
            if args.motion_timer is not None:
                art.set_motion_timer(args.motion_timer)
                print(f"motion timer: {args.motion_timer}")
                changed = True
            if args.motion_sensitivity is not None:
                art.set_motion_sensitivity(args.motion_sensitivity)
                print(f"motion sensitivity: {args.motion_sensitivity}")
                changed = True
            if not changed:
                st = art.settings()
                sensor_keys = (
                    "brightness_sensor_setting",
                    "motion_timer",
                    "motion_sensitivity",
                )
                out = {k: st[k] for k in sensor_keys if k in st}
                if args.json:
                    return _dump_json(out)
                for k, meta in out.items():
                    print(f"{k:28} {meta.get('value')}")
            return 0

        if sub == "slideshow":
            if args.minutes is None and not args.off:
                st = art.slideshow_status()
                if args.json:
                    return _dump_json(st)
                print(f"value:       {st.get('value', '?')}")
                print(f"type:        {st.get('type', '?')}")
                print(f"category_id: {st.get('category_id', '?')}")
                return 0
            minutes = 0 if args.off else args.minutes
            art.set_slideshow(
                minutes=minutes,
                shuffle=not args.ordered,
                category=args.category,
            )
            if minutes == 0:
                print("slideshow: off")
            else:
                mode = "ordered" if args.ordered else "shuffle"
                print(f"slideshow: every {minutes}m ({mode}, category={args.category})")
            return 0

        if sub == "thumbs":
            cids = args.content_ids
            if not cids:
                cids = [i["content_id"] for i in art.list_art(category=args.category) if "content_id" in i]
            written = art.download_thumbnails(cids, args.out)
            print(f"saved {len(written)} thumbnail(s) to {Path(args.out).resolve()}")
            return 0

        if sub == "sync":
            res = art.sync_folder(
                args.folder,
                manifest_path=args.manifest,
                matte=args.matte,
                fit=args.fit,
                quality=args.quality,
                prune=args.prune,
                dry_run=args.dry_run,
            )
            prefix = "[dry-run] " if res.dry_run else ""
            for name, cid in res.uploaded:
                print(f"{prefix}+ uploaded {name} -> {cid}")
            for name, old_cid, new_cid in res.replaced:
                print(f"{prefix}~ replaced {name}: {old_cid} -> {new_cid}")
            for name, cid in res.pruned:
                print(f"{prefix}- pruned   {name} ({cid})")
            print(
                f"{prefix}sync summary: {len(res.uploaded)} uploaded, "
                f"{len(res.replaced)} replaced, {len(res.skipped)} unchanged, "
                f"{len(res.pruned)} pruned"
            )
            return 0

    return 2


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="openframe", description=__doc__)
    p.add_argument("--version", action="version", version=f"openframe {__version__}")
    p.add_argument("-c", "--config", help="Path to device.toml (or set OPENFRAME_CONFIG)")
    p.add_argument("--json", action="store_true", help="Output JSON where supported")

    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="unified live TV status dashboard").set_defaults(fn=cmd_status)
    sub.add_parser("info", help="device REST info (no pairing)").set_defaults(fn=cmd_info)
    sub.add_parser("pair", help="pair with the TV and save .token").set_defaults(fn=cmd_pair)

    pw = sub.add_parser("wake", help="wake TV via Wake-on-LAN")
    pw.add_argument("-w", "--wait", action="store_true", help="wait until TV answers :8001")
    pw.add_argument("--timeout", type=float, default=20.0, help="wait timeout in seconds")
    pw.set_defaults(fn=cmd_wake)

    po = sub.add_parser("off", help="fully power off The Frame (hold KEY_POWER)")
    po.add_argument("--hold", type=float, default=3.5, help="hold duration in seconds")
    po.set_defaults(fn=cmd_off)

    pk = sub.add_parser("key", help="send remote key(s) or aliases (e.g. home, ok, vol+)")
    pk.add_argument("keys", nargs="+", help="key aliases or KEY_* names")
    pk.add_argument("--delay", type=float, default=0.35, help="delay between keys (seconds)")
    pk.set_defaults(fn=cmd_key)

    ph = sub.add_parser("hold", help="press and hold a remote key")
    ph.add_argument("key", help="key alias or KEY_* name")
    ph.add_argument("-s", "--seconds", type=float, default=3.0, help="hold duration in seconds")
    ph.set_defaults(fn=cmd_hold)

    pt = sub.add_parser("type", help="type text into the active TV input field")
    pt.add_argument("text")
    pt.add_argument("--no-end", action="store_true", help="do not send SendInputEnd after typing")
    pt.set_defaults(fn=cmd_type)

    pm = sub.add_parser("macro", help="run a named macro from device.toml [macros] (or `list`)")
    pm.add_argument("name", help="macro name, or 'list'")
    pm.add_argument("--delay", type=float, default=0.35)
    pm.set_defaults(fn=cmd_macro)

    pv = sub.add_parser("volume", help="get or set exact volume via UPnP (0-100, +N, -N)")
    pv.add_argument("level", nargs="?", help="target volume (0-100) or relative delta (+5, -5)")
    pv.set_defaults(fn=cmd_volume)

    pmute = sub.add_parser("mute", help="get, set, or toggle mute via UPnP")
    pmute.add_argument("state", nargs="?", choices=["on", "off", "toggle"])
    pmute.set_defaults(fn=cmd_mute)

    pmed = sub.add_parser("media", help="UPnP media playback and local file/URL casting")
    msub = pmed.add_subparsers(dest="media_cmd", required=True)
    msub.add_parser("status", help="current UPnP transport & position")
    msub.add_parser("play", help="resume playback")
    msub.add_parser("pause", help="pause playback")
    msub.add_parser("stop", help="stop playback")
    mseek = msub.add_parser("seek", help="seek to HH:MM:SS")
    mseek.add_argument("target", help="e.g. 00:05:00")
    mcast = msub.add_parser("cast", help="cast a URL or local audio/video/image file")
    mcast.add_argument("target", help="http(s):// URL or local file path")
    mcast.add_argument("--title", help="display title shown on TV")
    pmed.set_defaults(fn=cmd_media)

    papps = sub.add_parser("apps", help="list installed apps via REST probe")
    papps.add_argument("--running", action="store_true", help="only show running apps")
    papps.set_defaults(fn=cmd_apps)

    pl = sub.add_parser("launch", help="launch an app by name (youtube, plex, ...) or ID")
    pl.add_argument("app", help="app alias or numeric ID")
    pl.add_argument("--meta", help="optional deep-link meta tag")
    pl.set_defaults(fn=cmd_launch)

    pc = sub.add_parser("close", help="close a running app by name or ID")
    pc.add_argument("app", help="app alias or numeric ID")
    pc.set_defaults(fn=cmd_close)

    pu = sub.add_parser("open-url", help="open a URL in the TV browser")
    pu.add_argument("url")
    pu.set_defaults(fn=cmd_open_url)

    pa = sub.add_parser("art", help="Art Mode controls")
    asub = pa.add_subparsers(dest="art_cmd", required=True)
    asub.add_parser("status", help="show whether Art Mode is on or off")
    asub.add_parser("on", help="enter Art Mode")
    asub.add_parser("off", help="exit Art Mode")
    asub.add_parser("current", help="show currently displayed artwork")

    alist = asub.add_parser("list", help="list artworks (filter by my, favorites, store)")
    alist.add_argument("-c", "--category", help="my, favorites, store, or MY-C000x")

    asel = asub.add_parser("select", help="select an artwork by content_id")
    asel.add_argument("content_id")
    asel.add_argument("-c", "--category")
    asel.add_argument("--no-show", action="store_true", help="select without switching to Art Mode")

    au = asub.add_parser("upload", help="upload an image to My Photos")
    au.add_argument("file")
    au.add_argument("--matte", default="none", help="matte id (e.g. none, modern_warm, shadowbox_polar)")
    au.add_argument("--portrait-matte", help="optional portrait matte id")
    au.add_argument("--filter", help="photo filter id (None, Aqua, ArtDeco, Ink, Wash, Pastel, Feuve)")
    au.add_argument("--fit", choices=["cover", "contain", "none"], default="cover",
                    help="4K image prep: cover (crop 16:9), contain (fit), or none (raw bytes)")
    au.add_argument("--quality", type=int, default=92, help="JPEG quality (default 92)")
    au.add_argument("--select", action="store_true", help="display immediately after upload")

    adel = asub.add_parser("delete", help="delete uploaded artwork(s) by content_id")
    adel.add_argument("content_ids", nargs="+")

    asub.add_parser("mattes", help="list available matte styles and colors")
    amat = asub.add_parser("matte", help="change matte on current (or specified) artwork")
    amat.add_argument("matte_id", help="e.g. none, modern_warm, shadowbox_polar")
    amat.add_argument("--id", dest="content_id", help="target content_id (defaults to current)")
    amat.add_argument("--portrait-matte")

    asub.add_parser("filters", help="list available photo filters")
    afil = asub.add_parser("filter", help="apply photo filter to current (or specified) artwork")
    afil.add_argument("filter_id", help="e.g. None, Ink, Wash, Pastel")
    afil.add_argument("--id", dest="content_id", help="target content_id (defaults to current)")

    asub.add_parser("settings", help="show all Art Mode settings and valid ranges")

    abr = asub.add_parser("brightness", help="get or set Art Mode brightness (0-10)")
    abr.add_argument("value", nargs="?", type=int)

    act = asub.add_parser("color-temp", help="get or set Art Mode color temperature (-5..5)")
    act.add_argument("value", nargs="?", type=int)

    asen = asub.add_parser("sensors", help="get or configure Art Mode brightness/motion sensors")
    asen.add_argument("--brightness-sensor", choices=["on", "off"])
    asen.add_argument("--motion-timer", choices=list(VALID_MOTION_TIMERS))
    asen.add_argument("--motion-sensitivity", type=int, choices=[1, 2, 3])

    ass = asub.add_parser("slideshow", help="get or configure Art Mode slideshow rotation")
    ass.add_argument("minutes", nargs="?", type=int, help="rotation interval in minutes")
    ass.add_argument("--off", action="store_true", help="disable slideshow")
    ass.add_argument("--ordered", action="store_true", help="play in order instead of shuffle")
    ass.add_argument("-c", "--category", default="my", help="category (my, favorites, store)")

    ath = asub.add_parser("thumbs", help="download artwork thumbnails")
    ath.add_argument("content_ids", nargs="*", help="content IDs (omit to download all in category)")
    ath.add_argument("-c", "--category", default="my")
    ath.add_argument("-o", "--out", default="art_cache/thumbs")

    asy = asub.add_parser("sync", help="idempotently sync a local image folder to Art Mode")
    asy.add_argument("folder", help="local directory of images")
    asy.add_argument("--matte", default="none")
    asy.add_argument("--fit", choices=["cover", "contain", "none"], default="cover")
    asy.add_argument("--quality", type=int, default=92)
    asy.add_argument("--prune", action="store_true", help="delete TV uploads removed from folder")
    asy.add_argument("--dry-run", action="store_true", help="show planned actions without changing TV")
    asy.add_argument("--manifest", help="custom manifest JSON path")

    pa.set_defaults(fn=cmd_art)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
