"""Signed upload and download links, and storage usage."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.storage import signed_path, storage, verify_signature
from ..database import get_db
from ..models import PoolAttachment, Upload
from ..schemas import UploadIn
from ..security import current_user
from ..services import uploads as service

router = APIRouter(tags=["File Uploads"])


def public_url(request: Request, path: str) -> str:
    return (settings.public_api_url or str(request.base_url)).rstrip("/") + path


@router.get("/me/storage")
def my_storage(user=Depends(current_user), db: Session = Depends(get_db)):
    return {"used": service.used_bytes(db, user.id), "limit": service.limit_bytes(user)}


@router.post("/uploads", status_code=201)
def request_upload(data: UploadIn, request: Request, user=Depends(current_user),
                   db: Session = Depends(get_db)):
    upload = service.create_upload(db, user, data.filename, data.size)
    if storage.is_s3:
        url = storage.presign_put(upload.key, upload.size, upload.content_type)
    else:
        url = public_url(request, signed_path("PUT", f"/uploads/{upload.id}/content"))
    return {"id": upload.id, "uploadUrl": url, "method": "PUT",
            "headers": {"Content-Type": upload.content_type},
            "expiresIn": settings.signed_url_seconds}


@router.put("/uploads/{upload_id}/content", status_code=204)
async def receive_content(upload_id: str, expires: int, signature: str, request: Request,
                          db: Session = Depends(get_db)):
    """Local storage only. The signature is the permission, so no bearer token is needed."""
    verify_signature("PUT", f"/uploads/{upload_id}/content", expires, signature)
    upload = db.get(Upload, upload_id)
    if storage.is_s3 or not upload or upload.status != "pending":
        raise HTTPException(409, "This upload is no longer open.")
    key, size = upload.key, upload.size
    db.close()  # do not hold a connection while the file is sent
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > size:
            raise HTTPException(413, "The file is larger than announced.")
    if len(body) != size:
        raise HTTPException(400, "The file is smaller than announced.")
    await run_in_threadpool(storage.put, key, bytes(body))


@router.post("/uploads/{upload_id}/complete")
def complete(upload_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    upload = service.complete_upload(db, user, upload_id)
    return {"id": upload.id, "name": upload.filename, "size": upload.size,
            "type": upload.content_type}


@router.delete("/uploads/{upload_id}", status_code=204)
def cancel(upload_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    service.discard_upload(db, user, upload_id)


@router.get("/files/{attachment_id}")
def signed_download(attachment_id: int, expires: int, signature: str,
                    db: Session = Depends(get_db)):
    """Local storage only (S3 links point at the bucket)."""
    verify_signature("GET", f"/files/{attachment_id}", expires, signature)
    attachment = db.get(PoolAttachment, attachment_id)
    if storage.is_s3 or not attachment:
        raise HTTPException(404, "Attachment not found")
    path = storage.path(service.object_key(attachment))
    if not path.is_file():
        raise HTTPException(404, "Attachment file is missing")
    return FileResponse(path, media_type=attachment.content_type, filename=attachment.filename,
                        headers={"X-Content-Type-Options": "nosniff"})
