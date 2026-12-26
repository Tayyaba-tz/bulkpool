"""Local two-step upload sessions compatible with the frontend's signed-link flow."""
from __future__ import annotations

import shutil
import time
import uuid
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core import config
from ..core.upload import (
    make_thumbnail,
    safe_filename,
    stored_path,
    validate_file_bytes,
)
from ..models import Pool, PoolAttachment, Upload, User

READY_SECONDS = 24 * 3600


def limit_bytes(user: User) -> int:
    mb = user.storage_limit_mb if user.storage_limit_mb is not None else config.settings.user_storage_limit_mb
    return mb * 1024 * 1024


def used_bytes(db: Session, user_id: int) -> int:
    db.flush()
    attached = (
        db.query(func.coalesce(func.sum(PoolAttachment.size), 0))
        .join(Pool, Pool.id == PoolAttachment.pool_id)
        .filter(Pool.owner_id == user_id)
        .scalar()
        or 0
    )
    pending = (
        db.query(func.coalesce(func.sum(Upload.size), 0))
        .filter(Upload.user_id == user_id, Upload.expires_at > int(time.time()))
        .scalar()
        or 0
    )
    return int(attached) + int(pending)


def _staging_dir() -> Path:
    p = config.settings.upload_dir / "staging"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _files_dir() -> Path:
    p = config.settings.upload_dir / "files"
    p.mkdir(parents=True, exist_ok=True)
    return p


def create_upload(db: Session, user: User, filename: str, size: int) -> Upload:
    safe = safe_filename(filename)
    ext = Path(safe).suffix.lower().lstrip(".")
    if ext not in config.settings.allowed_upload_ext:
        raise HTTPException(400, f"{safe}: this file type is not supported.")
    if not isinstance(size, int) or size < 1 or size > config.settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(400, f"{safe}: invalid file size.")
    if used_bytes(db, user.id) + size > limit_bytes(user):
        raise HTTPException(413, "Storage limit reached. Remove some files and try again.")
    now = int(time.time())
    upload = Upload(
        id=uuid.uuid4().hex[:32],
        user_id=user.id,
        filename=safe,
        size=size,
        content_type="application/octet-stream",
        key=f"staging/{uuid.uuid4().hex}",
        status="pending",
        expires_at=now + config.settings.signed_url_seconds,
    )
    db.add(upload)
    db.commit()
    return upload


def own_upload(db: Session, user: User, upload_id: str) -> Upload:
    upload = db.get(Upload, upload_id)
    if not upload or upload.user_id != user.id or upload.expires_at <= int(time.time()):
        raise HTTPException(404, "Upload not found or expired.")
    return upload


def receive_content(db: Session, upload: Upload, data: bytes) -> None:
    if len(data) != upload.size:
        raise HTTPException(400, "Upload size does not match the announced size.")
    safe, ext, ctype = validate_file_bytes(upload.filename, data)
    target = _staging_dir() / upload.key.split("/", 1)[1]
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(target)
    upload.filename = safe
    upload.content_type = ctype
    db.commit()


def complete_upload(db: Session, user: User, upload_id: str) -> Upload:
    upload = own_upload(db, user, upload_id)
    if upload.status == "ready":
        return upload
    source = _staging_dir() / upload.key.split("/", 1)[1]
    if not source.is_file():
        raise HTTPException(409, "The file has not been received yet.")
    data = source.read_bytes()
    safe, ext, ctype = validate_file_bytes(upload.filename, data)
    if used_bytes(db, user.id) + (len(data) - upload.size) > limit_bytes(user):
        raise HTTPException(413, "Storage limit reached.")
    final_name = f"{uuid.uuid4().hex}.{ext}"
    shutil.move(str(source), str(_files_dir() / final_name))
    upload.filename = safe
    upload.content_type = ctype
    upload.size = len(data)
    upload.key = f"files/{final_name}"
    upload.status = "ready"
    upload.expires_at = int(time.time()) + READY_SECONDS
    db.commit()
    return upload


def discard_upload(db: Session, user: User, upload_id: str) -> None:
    upload = own_upload(db, user, upload_id)
    path = (_staging_dir() if upload.key.startswith("staging/") else _files_dir()) / upload.key.split("/", 1)[1]
    db.delete(upload)
    db.commit()
    path.unlink(missing_ok=True)


def consume_uploads(db: Session, user: User, pool_id: int, upload_ids: list[str]) -> tuple[list[dict], str | None]:
    """Move ready uploads into the pool folder; returns (metadata, thumbnail)."""
    if not upload_ids:
        return [], None
    if len(upload_ids) > config.settings.max_upload_files:
        raise HTTPException(400, f"You can attach up to {config.settings.max_upload_files} files.")
    uploads = [own_upload(db, user, uid) for uid in upload_ids]
    if any(u.status != "ready" for u in uploads):
        raise HTTPException(409, "A file has not finished uploading.")
    folder = config.settings.upload_dir / str(pool_id)
    folder.mkdir(parents=True, exist_ok=True)

    metadata: list[dict] = []
    copied: list[Path] = []
    thumb: str | None = None
    try:
        for upload in uploads:
            ext = Path(upload.filename).suffix.lower().lstrip(".")
            storage_name = f"{uuid.uuid4().hex}.{ext}"
            target = folder / storage_name
            shutil.copy2(_files_dir() / upload.key.split("/", 1)[1], target)
            copied.append(target)
            metadata.append(
                {
                    "filename": upload.filename,
                    "size": upload.size,
                    "content_type": upload.content_type,
                    "storage_name": storage_name,
                }
            )
            if thumb is None and ext in ("jpg", "jpeg", "png", "webp", "gif"):
                thumb = make_thumbnail(target.read_bytes())
        for upload in uploads:
            (_files_dir() / upload.key.split("/", 1)[1]).unlink(missing_ok=True)
            db.delete(upload)
        db.commit()
    except Exception:
        for path in copied:
            path.unlink(missing_ok=True)
        db.rollback()
        raise
    return metadata, thumb


def attachment_file(attachment: PoolAttachment) -> Path:
    return stored_path(attachment.pool_id, attachment.storage_name)
