"""High-level Art Mode control, image preparation, and declarative folder sync.

Built for Samsung Frame Art Mode API v4/v5 (verified on 2024 LS03D / API 5.0.1.0).
"""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .client import connect
from .config import Device, load

FRAME_SIZE = (3840, 2160)
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

CATEGORY_ALIASES: dict[str, str] = {
    "my": "MY-C0002",
    "photos": "MY-C0002",
    "uploads": "MY-C0002",
    "favorites": "MY-C0004",
    "favourites": "MY-C0004",
    "favs": "MY-C0004",
    "store": "MY-C0008",
    "recents": "MY-C0008",
}

VALID_MOTION_TIMERS = ("off", "5", "15", "30", "60", "120", "240")


def resolve_category(category: str | None) -> str | None:
    """Resolve friendly category aliases ('my', 'favorites', 'store') to MY-C000x."""
    if not category:
        return None
    key = category.strip().lower()
    return CATEGORY_ALIASES.get(key, category.strip())


def parse_artmode_bool(raw: Any) -> bool:
    """Normalize Samsung's get_artmode() response ('on'/'off' or bool) to bool."""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        return raw.strip().lower() in ("on", "true", "1")
    return bool(raw)


def parse_settings_payload(payload: Any) -> dict[str, dict[str, Any]]:
    """Parse get_artmode_settings() nested JSON payload into a keyed dictionary."""
    if not isinstance(payload, dict):
        return {}
    nested = payload.get("data")
    items: list[dict[str, Any]] = []
    if isinstance(nested, str):
        try:
            parsed = json.loads(nested)
            if isinstance(parsed, list):
                items = parsed
        except json.JSONDecodeError:
            return {}
    elif isinstance(nested, list):
        items = nested

    result: dict[str, dict[str, Any]] = {}
    for entry in items:
        if not isinstance(entry, dict) or "item" not in entry:
            continue
        name = str(entry["item"])
        clean: dict[str, Any] = {"value": entry.get("value")}
        if "min" in entry:
            clean["min"] = entry["min"]
        if "max" in entry:
            clean["max"] = entry["max"]
        if "valid_values" in entry:
            vv = entry["valid_values"]
            if isinstance(vv, str):
                try:
                    vv = json.loads(vv)
                except json.JSONDecodeError:
                    pass
            clean["valid_values"] = vv
        result[name] = clean
    return result


def prepare_image(
    path: str | Path,
    *,
    fit: str = "cover",
    size: tuple[int, int] = FRAME_SIZE,
    quality: int = 92,
) -> tuple[bytes, str]:
    """Prepare a local image for Frame Art Mode upload.

    fit modes:
      - 'none':    send raw bytes untouched (JPEG/PNG only)
      - 'cover':   EXIF-orient, center-crop & scale to fill `size` (3840x2160)
      - 'contain': EXIF-orient & scale to fit within `size` preserving aspect ratio

    Returns (image_bytes, file_type) where file_type is 'JPEG' or 'PNG'.
    """
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Image not found: {src}")

    if fit == "none":
        raw = src.read_bytes()
        ftype = "PNG" if src.suffix.lower() == ".png" else "JPEG"
        return raw, ftype

    if fit not in ("cover", "contain"):
        raise ValueError(f"Invalid fit mode {fit!r}; expected 'cover', 'contain', or 'none'")

    from PIL import Image, ImageOps

    with Image.open(src) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[-1])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")

        if fit == "cover":
            img = ImageOps.fit(img, size, method=Image.Resampling.LANCZOS)
        else:
            img.thumbnail(size, Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, subsampling=0, optimize=True)
        return buf.getvalue(), "JPEG"


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class SyncResult:
    uploaded: list[tuple[str, str]] = field(default_factory=list)
    replaced: list[tuple[str, str, str]] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    pruned: list[tuple[str, str]] = field(default_factory=list)
    dry_run: bool = False


class ArtController:
    """Context-managed wrapper over SamsungTVArt with 2024/Y2025 API helpers."""

    def __init__(self, dev: Device | None = None, *, timeout: float | None = None) -> None:
        self.dev = dev or load()
        self.timeout = timeout
        self._cm = None
        self._art = None

    def __enter__(self) -> ArtController:
        self._cm = connect(self.dev, art=True, timeout=self.timeout)
        self._art = self._cm.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._cm is not None:
            self._cm.__exit__(exc_type, exc, tb)
            self._cm = None
            self._art = None

    @property
    def raw(self):
        if self._art is None:
            raise RuntimeError("ArtController must be used inside a `with` block")
        return self._art

    # -- Status & Info -----------------------------------------------------

    def api_version(self) -> str:
        return str(self.raw.get_api_version())

    def is_art_mode(self) -> bool:
        return parse_artmode_bool(self.raw.get_artmode())

    def set_art_mode(self, enabled: bool) -> Any:
        return self.raw.set_artmode("on" if enabled else "off")

    def current(self) -> dict[str, Any]:
        return self.raw.get_current() or {}

    def list_art(self, category: str | None = None) -> list[dict[str, Any]]:
        cat_id = resolve_category(category)
        return list(self.raw.available(category=cat_id) or [])

    def select(
        self, content_id: str, *, category: str | None = None, show: bool = True
    ) -> Any:
        cat_id = resolve_category(category)
        return self.raw.select_image(content_id, category=cat_id, show=show)

    def delete(self, content_ids: list[str]) -> bool:
        if not content_ids:
            return True
        return bool(self.raw.delete_list(content_ids))

    def set_favourite(self, content_id: str, enabled: bool = True) -> Any:
        return self.raw.set_favourite(content_id, "on" if enabled else "off")

    # -- Settings & Sensors ------------------------------------------------

    def settings(self) -> dict[str, dict[str, Any]]:
        return parse_settings_payload(self.raw.get_artmode_settings())

    def get_brightness(self) -> int:
        return int(self.raw.get_brightness())

    def set_brightness(self, value: int) -> Any:
        clamped = max(0, min(10, int(value)))
        return self.raw.set_brightness(clamped)

    def get_color_temperature(self) -> int:
        return int(self.raw.get_color_temperature())

    def set_color_temperature(self, value: int) -> Any:
        clamped = max(-5, min(5, int(value)))
        return self.raw.set_color_temperature(clamped)

    def set_motion_timer(self, value: str) -> Any:
        val = str(value).strip().lower()
        if val not in VALID_MOTION_TIMERS:
            raise ValueError(
                f"Invalid motion timer {value!r}; valid values: {', '.join(VALID_MOTION_TIMERS)}"
            )
        return self.raw.set_motion_timer(val)

    def set_motion_sensitivity(self, level: int) -> Any:
        val = max(1, min(3, int(level)))
        return self.raw.set_motion_sensitivity(str(val))

    def set_brightness_sensor(self, enabled: bool) -> Any:
        return self.raw.set_brightness_sensor_setting("on" if enabled else "off")

    # -- Mattes, Filters, Slideshow, Thumbnails ----------------------------

    def mattes(self) -> dict[str, Any]:
        return self.raw.get_matte_list() or {}

    def set_matte(
        self,
        content_id: str,
        matte_id: str,
        *,
        portrait_matte: str | None = None,
    ) -> Any:
        return self.raw.change_matte(
            content_id, matte_id=matte_id, portrait_matte=portrait_matte
        )

    def filters(self) -> list[str]:
        raw_filters = self.raw.get_photo_filter_list() or []
        return [str(f.get("filter_id", f)) for f in raw_filters]

    def set_filter(self, content_id: str, filter_id: str) -> Any:
        return self.raw.set_photo_filter(content_id, filter_id)

    def slideshow_status(self) -> dict[str, Any]:
        return self.raw.get_slideshow_status() or {}

    def set_slideshow(
        self,
        minutes: int = 0,
        *,
        shuffle: bool = True,
        category: str = "my",
    ) -> Any:
        cat_id = resolve_category(category) or "MY-C0002"
        return self.raw.set_slideshow_status(
            duration=max(0, int(minutes)),
            type=bool(shuffle),
            category_id=cat_id,
        )

    def download_thumbnails(
        self, content_ids: list[str], out_dir: str | Path
    ) -> list[Path]:
        dest = Path(out_dir).expanduser().resolve()
        dest.mkdir(parents=True, exist_ok=True)
        thumbs = self.raw.get_thumbnail_list(content_ids) or {}
        written: list[Path] = []
        for name, data in thumbs.items():
            out_path = dest / name
            out_path.write_bytes(bytes(data))
            written.append(out_path)
        return written

    # -- Upload & Folder Sync ----------------------------------------------

    def upload(
        self,
        path: str | Path,
        *,
        matte: str = "none",
        portrait_matte: str | None = None,
        filter_id: str | None = None,
        fit: str = "cover",
        quality: int = 92,
        select: bool = False,
    ) -> str:
        """Prepare and upload an image to My Photos, returning its new content_id."""
        data, ftype = prepare_image(path, fit=fit, quality=quality)
        content_id = self.raw.upload(
            data,
            matte=matte,
            portrait_matte=portrait_matte or matte,
            file_type=ftype,
        )
        if filter_id and filter_id.lower() != "none":
            self.set_filter(content_id, filter_id)
        if select:
            self.select(content_id, show=True)
        return content_id

    def sync_folder(
        self,
        folder: str | Path,
        *,
        manifest_path: str | Path | None = None,
        matte: str = "none",
        fit: str = "cover",
        quality: int = 92,
        prune: bool = False,
        dry_run: bool = False,
    ) -> SyncResult:
        """Idempotently sync a local folder of images to the TV's Art Mode.

        Tracks `{filename: {sha256, content_id, matte, fit}}` in a local JSON manifest.
        """
        root = Path(folder).expanduser().resolve()
        if not root.is_dir():
            raise NotADirectoryError(f"Not a directory: {root}")

        manifest_file = (
            Path(manifest_path).expanduser().resolve()
            if manifest_path
            else (root / ".openframe-sync.json")
        )
        manifest: dict[str, dict[str, Any]] = {}
        if manifest_file.exists():
            try:
                manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                manifest = {}

        # Cross-check what's currently on the TV so deleted-on-TV files get re-uploaded.
        tv_ids = {item.get("content_id") for item in self.list_art()}

        local_files = sorted(
            p
            for p in root.iterdir()
            if p.is_file()
            and not p.name.startswith(".")
            and p.suffix.lower() in IMAGE_EXTENSIONS
        )
        local_names = {p.name for p in local_files}
        res = SyncResult(dry_run=dry_run)

        for img_path in local_files:
            digest = _file_sha256(img_path)
            prev = manifest.get(img_path.name)
            prev_cid = prev.get("content_id") if prev else None
            unchanged = (
                prev is not None
                and prev.get("sha256") == digest
                and prev.get("matte") == matte
                and prev.get("fit") == fit
                and prev_cid in tv_ids
            )
            if unchanged:
                res.skipped.append(img_path.name)
                continue

            if dry_run:
                if prev_cid and prev_cid in tv_ids:
                    res.replaced.append((img_path.name, prev_cid, "<dry-run>"))
                else:
                    res.uploaded.append((img_path.name, "<dry-run>"))
                continue

            new_cid = self.upload(img_path, matte=matte, fit=fit, quality=quality)
            if prev_cid and prev_cid in tv_ids:
                try:
                    self.delete([prev_cid])
                except Exception:
                    pass
                res.replaced.append((img_path.name, prev_cid, new_cid))
            else:
                res.uploaded.append((img_path.name, new_cid))

            manifest[img_path.name] = {
                "sha256": digest,
                "content_id": new_cid,
                "matte": matte,
                "fit": fit,
            }

        if prune:
            removed = [name for name in list(manifest.keys()) if name not in local_names]
            for name in removed:
                cid = manifest[name].get("content_id")
                if not cid:
                    manifest.pop(name, None)
                    continue
                if dry_run:
                    res.pruned.append((name, cid))
                    continue
                if cid in tv_ids:
                    self.delete([cid])
                manifest.pop(name, None)
                res.pruned.append((name, cid))

        if not dry_run:
            manifest_file.write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

        return res
