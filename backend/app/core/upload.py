"""Validation and processing of uploaded files (type, size, content, image resizing)."""
from __future__ import annotations

import base64
import io
import mimetypes
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import settings

IMAGE_EXTS = frozenset({"jpg", "jpeg", "png", "webp", "gif"})
IMAGE_FORMATS = {
    "JPEG": {"jpg", "jpeg"},
    "PNG": {"png"},
    "WEBP": {"webp"},
    "GIF": {"gif"},
}
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_SIDE = 2048
THUMB_SIZE = 112
CONTENT_TYPES = {
    "webp": "image/webp",
    "webm": "video/webm",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def safe_filename(name: str | None) -> str:
    cleaned = Path((name or "").replace("\\", "/")).name.strip()
    cleaned = "".join(ch for ch in cleaned if ch.isprintable() and ch not in '<>:"|?*\x00')
    if len(cleaned) > 255:  # shorten the stem, keep the extension
        suffix = Path(cleaned).suffix[:20]
        cleaned = cleaned[: 255 - len(suffix)] + suffix
    return cleaned or "reference-file"


def extension(filename: str) -> str:
    return Path(filename).suffix.lower().lstrip(".")


def content_type_for(ext: str) -> str:
    """Decided by the server from the extension; the client's claim is never trusted."""
    return CONTENT_TYPES.get(ext) or mimetypes.types_map.get(f".{ext}", "application/octet-stream")


def check_name_and_size(filename: str, size: int) -> str:
    ext = extension(filename)
    if ext not in settings.allowed_upload_ext:
        raise HTTPException(400, f"{filename}: this file type is not supported.")
    if size <= 0:
        raise HTTPException(400, f"{filename}: file is empty.")
    if size > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(400, f"{filename}: larger than {settings.max_upload_mb} MB.")
    return ext


def _validate_content(ext: str, data: bytes) -> None:
    if ext in IMAGE_EXTS:
        try:
            with Image.open(io.BytesIO(data)) as img:
                fmt = (img.format or "").upper()
                if fmt not in IMAGE_FORMATS or ext not in IMAGE_FORMATS[fmt]:
                    raise HTTPException(400, f"File content does not match the .{ext} extension.")
                if img.width * img.height > MAX_IMAGE_PIXELS:
                    raise HTTPException(400, "Image is too large to process.")
                img.verify()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError,
                SyntaxError) as exc:
            raise HTTPException(400, f"File content is not a valid .{ext} image.") from exc
    elif ext == "pdf" and not data.startswith(b"%PDF-"):
        raise HTTPException(400, "File content is not a valid PDF.")
    elif ext == "docx" and not data.startswith(b"PK\x03\x04"):
        raise HTTPException(400, "File content is not a valid DOCX document.")
    elif ext == "doc" and not data.startswith(b"\xd0\xcf\x11\xe0"):
        raise HTTPException(400, "File content is not a valid DOC document.")
    elif ext == "mp4" and data[4:8] != b"ftyp":
        raise HTTPException(400, "File content is not a valid MP4 video.")
    elif ext == "webm" and not data.startswith(b"\x1a\x45\xdf\xa3"):
        raise HTTPException(400, "File content is not a valid WebM video.")
    elif ext == "txt" and b"\x00" in data:
        raise HTTPException(400, "Text file appears to contain binary data.")


def validate_and_process(ext: str, data: bytes) -> bytes:
    """Check the content; shrink large photos and strip EXIF (it can contain GPS position)."""
    _validate_content(ext, data)
    if ext not in IMAGE_EXTS or ext == "gif":
        return data
    try:
        with Image.open(io.BytesIO(data)) as source:
            if max(source.size) <= MAX_IMAGE_SIDE and not source.getexif():
                return data
            fmt = source.format
            img = ImageOps.exif_transpose(source)
            img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE), Image.Resampling.LANCZOS)
            img.info.pop("exif", None)
            out = io.BytesIO()
            img.save(out, format=fmt, **({"quality": 85} if fmt in ("JPEG", "WEBP") else {}))
    except (OSError, ValueError, SyntaxError) as exc:
        raise HTTPException(400, f"File content is not a valid .{ext} image.") from exc
    return out.getvalue()


def make_thumbnail(data: bytes) -> str | None:
    """Create a small JPEG data URI (no auth needed to render, no EXIF leaked)."""
    try:
        with Image.open(io.BytesIO(data)) as source:
            img = ImageOps.exif_transpose(source).convert("RGB")
            img = ImageOps.fit(img, (THUMB_SIZE, THUMB_SIZE), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=70)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        return None
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")
