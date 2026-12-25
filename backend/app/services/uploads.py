"""Per-user storage quota, two-step uploads and attaching files to pools.

Usage = attachments on the user's pools + unexpired uploads not yet attached.
It is computed from the rows themselves, so it cannot drift.
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.storage import storage
from ..core.upload import (IMAGE_EXTS, check_name_and_size, content_type_for, extension,
                           make_thumbnail, safe_filename, validate_and_process)
from ..models import Pool, PoolAttachment, Upload, User
from .activity import record_event

READY_SECONDS = 24 * 3600  # a finished upload must be attached within a day
MAX_OPEN_UPLOADS = 24
_locks_guard = threading.Lock()
_locks: dict[int, threading.Lock] = {}


@contextmanager
def user_lock(db: Session, user_id: int):
    """One quota-changing request per user at a time. The caller commits inside the block."""
    with _locks_guard:
        lock = _locks.setdefault(user_id, threading.Lock())
    with lock:
        # FOR NO KEY UPDATE on PostgreSQL (ignored by SQLite): does not block foreign keys.
        db.query(User.id).filter(User.id == user_id).with_for_update(key_share=True).first()
        try:
            yield
        except BaseException:
            db.rollback()
            raise


def limit_bytes(user: User) -> int:
    mb = user.storage_limit_mb if user.storage_limit_mb is not None else settings.user_storage_limit_mb
    return mb * 1024 * 1024


def used_bytes(db: Session, user_id: int) -> int:
    db.flush()
    attached = db.query(func.coalesce(func.sum(PoolAttachment.size), 0)).join(
        Pool, Pool.id == PoolAttachment.pool_id).filter(Pool.owner_id == user_id).scalar()
    waiting = db.query(func.coalesce(func.sum(Upload.size), 0)).filter(
        Upload.user_id == user_id, Upload.expires_at > int(time.time())).scalar()
    return int(attached) + int(waiting)


def _require_room(db: Session, user: User, extra: int) -> None:
    if used_bytes(db, user.id) + extra > limit_bytes(user):
        raise HTTPException(413, f"Storage limit of {limit_bytes(user) // (1024 * 1024)} MB reached. "
                                 "Remove some files and try again.")


def delete_objects(keys: list[str]) -> None:
    """Best effort: a storage error must not undo a finished database change."""
    for key in keys:
        try:
            storage.delete(key)
        except Exception:
            logging.getLogger(__name__).exception("Could not delete %s", key)


def object_key(attachment: PoolAttachment) -> str:
    name = attachment.storage_name
    return name if "/" in name else f"{attachment.pool_id}/{name}"  # older uploads


def create_upload(db: Session, user: User, filename: str, size: int) -> Upload:
    filename = safe_filename(filename)
    ext = check_name_and_size(filename, size)
    with user_lock(db, user.id):
        now = int(time.time())
        stale = db.query(Upload).filter(Upload.user_id == user.id, Upload.expires_at <= now).all()
        stale_keys = [row.key for row in stale]
        for row in stale:
            db.delete(row)
        if db.query(Upload).filter(Upload.user_id == user.id,
                                   Upload.expires_at > now).count() >= MAX_OPEN_UPLOADS:
            raise HTTPException(429, "Too many unfinished uploads. Try again in a few minutes.")
        _require_room(db, user, size)
        upload_id = uuid.uuid4().hex
        upload = Upload(id=upload_id, user_id=user.id, filename=filename, size=size,
                        content_type=content_type_for(ext), key=f"staging/{upload_id}",
                        status="pending", expires_at=now + settings.signed_url_seconds)
        db.add(upload)
        db.commit()
    delete_objects(stale_keys)
    return upload


def own_upload(db: Session, user: User, upload_id: str) -> Upload:
    upload = db.get(Upload, upload_id, populate_existing=True)
    if not upload or upload.user_id != user.id or upload.expires_at <= time.time():
        raise HTTPException(404, "Upload not found or expired. Choose the file again.")
    return upload


def discard_upload(db: Session, user: User, upload_id: str) -> None:
    with user_lock(db, user.id):
        upload = own_upload(db, user, upload_id)
        key = upload.key
        db.delete(upload)
        db.commit()
    delete_objects([key])


def complete_upload(db: Session, user: User, upload_id: str) -> Upload:
    """Check what really arrived, then copy it to a key the upload link cannot overwrite."""
    with user_lock(db, user.id):
        upload = own_upload(db, user, upload_id)
        if upload.status == "ready":
            return upload
        staging = upload.key
        data = storage.get(staging, upload.size + 1)
        if data is None:
            raise HTTPException(409, "The file has not been received yet.")
        try:
            if len(data) != upload.size:
                raise HTTPException(400, f"{upload.filename}: the upload was incomplete.")
            ext = extension(upload.filename)
            data = validate_and_process(ext, data)
            _require_room(db, user, len(data) - upload.size)
        except HTTPException:
            db.delete(upload)
            db.commit()
            delete_objects([staging])
            raise
        upload.key = f"files/{upload.id}.{ext}"
        upload.size = len(data)
        upload.status = "ready"
        upload.expires_at = int(time.time()) + READY_SECONDS
        storage.put(upload.key, data, upload.content_type)
        record_event(db, "file.uploaded", user_id=user.id, size=upload.size, type=ext)
        db.commit()
    delete_objects([staging])
    return upload


def set_thumbnail(pool: Pool, attachments: list[PoolAttachment]) -> None:
    image = next((a for a in attachments if extension(a.filename) in IMAGE_EXTS), None)
    data = storage.get(object_key(image)) if image else None
    pool.thumb = make_thumbnail(data) if data else None


def attach_files(db: Session, user: User, pool: Pool, upload_ids: list[str],
                 direct: list[tuple[str, bytes]]) -> tuple[list[str], list[str]]:
    """Replace the pool's attachments. Call inside user_lock.

    Returns (keys written now: delete if the commit fails,
             keys no longer used: delete after the commit succeeds).
    """
    if not upload_ids and not direct:
        return [], []
    if len(upload_ids) + len(direct) > settings.max_upload_files:
        raise HTTPException(400, f"You can attach up to {settings.max_upload_files} files.")
    uploads = [own_upload(db, user, upload_id) for upload_id in upload_ids]
    if any(u.status != "ready" for u in uploads):
        raise HTTPException(409, "A file has not finished uploading.")

    checked = []
    for name, data in direct:
        filename = safe_filename(name)
        ext = check_name_and_size(filename, len(data))
        checked.append((filename, ext, validate_and_process(ext, data)))

    old = db.query(PoolAttachment).filter(PoolAttachment.pool_id == pool.id).all()
    obsolete = [object_key(row) for row in old]
    freed = sum(row.size for row in old)
    _require_room(db, user, sum(len(data) for _, _, data in checked) - freed)
    for row in old:
        db.delete(row)

    written: list[str] = []
    rows = [PoolAttachment(pool_id=pool.id, filename=u.filename, size=u.size,
                           content_type=u.content_type, storage_name=u.key) for u in uploads]
    try:
        for filename, ext, data in checked:
            key = f"files/{uuid.uuid4().hex}.{ext}"
            storage.put(key, data, content_type_for(ext))
            written.append(key)
            rows.append(PoolAttachment(pool_id=pool.id, filename=filename, size=len(data),
                                       content_type=content_type_for(ext), storage_name=key))
        db.add_all(rows)
        for upload in uploads:
            db.delete(upload)
        set_thumbnail(pool, rows)
    except Exception:
        delete_objects(written)
        raise
    return written, obsolete
