"""Safe validation, local storage and thumbnail generation for pool reference files.

Uploads are validated by extension, size and content signature before being written
under a randomized name. User-supplied filenames are never used as filesystem paths.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import os
import time
import uuid
from pathlib import Path

from fastapi import HTTPException
from starlette.datastructures import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import settings

CONTENT_TYPES = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp",
    "gif": "image/gif", "mp4": "video/mp4", "webm": "video/webm", "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
}


def content_type_for(ext: str) -> str:
    return CONTENT_TYPES.get(ext.lower(), "application/octet-stream")


def sign_url(method: str, path: str, expires: int) -> str:
    message = f"{method.upper()}:{path}:{expires}".encode("utf-8")
    return hmac.new(settings.secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_signature(method: str, path: str, expires: int, signature: str) -> None:
    if expires < int(time.time()):
        raise HTTPException(403, "Link has expired.")
    expected = sign_url(method, path, expires)
    if not hmac.compare_digest(expected, signature or ""):
        raise HTTPException(403, "Invalid link signature.")


def validate_file_bytes(filename: str, data: bytes) -> tuple[str, str, str]:
    """Return (safe filename, ext, content_type) after validating real content."""
    safe = safe_filename(filename)
    ext = Path(safe).suffix.lower().lstrip(".")
    if ext not in settings.allowed_upload_ext:
        raise HTTPException(400, f"{safe}: this file type is not supported.")
    if not data or len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(400, f"{safe}: file is empty or larger than {settings.max_upload_mb} MB.")
    _validate_content(ext, data)
    return safe, ext, content_type_for(ext)

IMAGE_EXTS = frozenset({"jpg", "jpeg", "png", "webp", "gif"})
IMAGE_FORMATS = {
    "JPEG": {"jpg", "jpeg"},
    "PNG": {"png"},
    "WEBP": {"webp"},
    "GIF": {"gif"},
}
MAX_IMAGE_PIXELS = 25_000_000
THUMB_SIZE = 112


def safe_filename(name: str | None) -> str:
    cleaned = Path((name or "").replace("\\", "/")).name.strip()
    cleaned = "".join(ch for ch in cleaned if ch.isprintable() and ch not in '<>:"|?*\x00')
    return cleaned[:255] or "reference-file"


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
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise HTTPException(400, f"File content is not a valid .{ext} image.") from exc
    elif ext == "pdf" and not data.startswith(b"%PDF-"):
        raise HTTPException(400, "File content is not a valid PDF.")
    elif ext == "docx" and not data.startswith(b"PK\x03\x04"):
        raise HTTPException(400, "File content is not a valid DOCX document.")
    elif ext == "doc" and not data.startswith(b"\xd0\xcf\x11\xe0"):
        raise HTTPException(400, "File content is not a valid DOC document.")
    elif ext == "txt" and b"\x00" in data:
        raise HTTPException(400, "Text file appears to contain binary data.")


def make_thumbnail(data: bytes) -> str | None:
    """Create a small JPEG data URI (no auth needed to render, no EXIF leaked)."""
    try:
        with Image.open(io.BytesIO(data)) as source:
            img = ImageOps.exif_transpose(source).convert("RGB")
            w, h = img.size
            scale = max(THUMB_SIZE / w, THUMB_SIZE / h)
            nw, nh = max(THUMB_SIZE, round(w * scale)), max(THUMB_SIZE, round(h * scale))
            img = img.resize((nw, nh), Image.Resampling.LANCZOS)
            left, top = (nw - THUMB_SIZE) // 2, (nh - THUMB_SIZE) // 2
            img = img.crop((left, top, left + THUMB_SIZE, top + THUMB_SIZE))
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=70)
    except (UnidentifiedImageError, OSError, ValueError):
        return None
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def pool_upload_dir(pool_id: int) -> Path:
    return settings.upload_dir / str(int(pool_id))


def stored_path(pool_id: int, storage_name: str) -> Path:
    if not storage_name or Path(storage_name).name != storage_name or "/" in storage_name or "\\" in storage_name:
        raise HTTPException(404, "Attachment not found")
    return pool_upload_dir(pool_id) / storage_name


async def validate_and_store(pool_id: int, files: list[UploadFile]) -> tuple[list[dict], str | None]:
    """Validate and persist uploads; remove newly written files if anything fails."""
    if len(files) > settings.max_upload_files:
        raise HTTPException(400, f"You can attach up to {settings.max_upload_files} files.")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    folder = pool_upload_dir(pool_id)
    folder.mkdir(parents=True, exist_ok=True)

    metadata: list[dict] = []
    written: list[Path] = []
    thumb: str | None = None
    try:
        for upload in files:
            filename = safe_filename(upload.filename)
            ext = Path(filename).suffix.lower().lstrip(".")
            if ext not in settings.allowed_upload_ext:
                raise HTTPException(400, f"{filename}: this file type is not supported.")
            data = await upload.read(max_bytes + 1)
            if not data:
                raise HTTPException(400, f"{filename}: file is empty.")
            if len(data) > max_bytes:
                raise HTTPException(400, f"{filename}: larger than {settings.max_upload_mb} MB.")
            _validate_content(ext, data)

            storage_name = f"{uuid.uuid4().hex}.{ext}"
            target = folder / storage_name
            tmp = target.with_name(storage_name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, target)
            written.append(target)

            metadata.append(
                {
                    "filename": filename,
                    "size": len(data),
                    "content_type": upload.content_type or "application/octet-stream",
                    "storage_name": storage_name,
                }
            )
            if thumb is None and ext in IMAGE_EXTS:
                thumb = make_thumbnail(data)
    except Exception:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    finally:
        for upload in files:
            await upload.close()
    return metadata, thumb


def remove_stored(pool_id: int, storage_names: list[str]) -> None:
    for name in storage_names:
        try:
            stored_path(pool_id, name).unlink(missing_ok=True)
        except HTTPException:
            continue
