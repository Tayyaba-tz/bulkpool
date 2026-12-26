"""Signed two-step upload/download endpoints for the frontend."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..core import config
from ..core.upload import sign_url, verify_signature
from ..database import get_db
from ..models import Membership, Pool, PoolAttachment, Upload
from ..schemas import UploadIn
from ..security import current_user
from ..services import uploads as service

router = APIRouter(tags=["File Uploads"])


def public_url(request: Request, path: str) -> str:
    return (config.settings.public_api_url or str(request.base_url)).rstrip("/") + path


@router.get("/me/storage")
def my_storage(user=Depends(current_user), db: Session = Depends(get_db)):
    return {"used": service.used_bytes(db, user.id), "limit": service.limit_bytes(user)}


@router.post("/uploads", status_code=201)
def request_upload(data: UploadIn, request: Request, user=Depends(current_user), db: Session = Depends(get_db)):
    upload = service.create_upload(db, user, data.filename, data.size)
    path = f"/uploads/{upload.id}/content"
    expires = upload.expires_at
    signature = sign_url("PUT", path, expires)
    return {
        "id": upload.id,
        "uploadUrl": public_url(request, f"{path}?expires={expires}&signature={signature}"),
        "method": "PUT",
        "headers": {"Content-Type": upload.content_type},
        "expiresIn": expires - int(time.time()),
    }


@router.put("/uploads/{upload_id}/content", status_code=204)
async def receive_content(upload_id: str, expires: int, signature: str, request: Request,
                          db: Session = Depends(get_db)):
    """Signed URL is the permission; no bearer header is sent by the browser's PUT."""
    verify_signature("PUT", f"/uploads/{upload_id}/content", expires, signature)
    upload = db.get(Upload, upload_id)
    if not upload or upload.status != "pending" or upload.expires_at < int(time.time()):
        raise HTTPException(409, "This upload is no longer open.")
    body = await request.body()
    if len(body) > upload.size:
        raise HTTPException(413, "The file is larger than announced.")
    service.receive_content(db, upload, body)
    return Response(status_code=204)


@router.post("/uploads/{upload_id}/complete")
def complete_upload(upload_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    upload = service.complete_upload(db, user, upload_id)
    return {"id": upload.id, "name": upload.filename, "size": upload.size, "type": upload.content_type}


@router.delete("/uploads/{upload_id}", status_code=204)
def cancel_upload(upload_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    service.discard_upload(db, user, upload_id)
    return Response(status_code=204)


@router.get("/files/{attachment_id}")
def signed_download(attachment_id: int, expires: int, signature: str, db: Session = Depends(get_db)):
    verify_signature("GET", f"/files/{attachment_id}", expires, signature)
    attachment = db.get(PoolAttachment, attachment_id)
    if not attachment:
        raise HTTPException(404, "Attachment not found")
    path = service.attachment_file(attachment)
    if not path.is_file():
        raise HTTPException(404, "Attachment file is missing")
    return FileResponse(path, media_type=attachment.content_type, filename=attachment.filename,
                        headers={"X-Content-Type-Options": "nosniff"})


@router.get("/pools/{pool_id}/attachments/{attachment_id}/link")
def attachment_link(pool_id: int, attachment_id: int, request: Request,
                    user=Depends(current_user), db: Session = Depends(get_db)):
    pool = db.get(Pool, pool_id)
    if not pool:
        raise HTTPException(404, "Pool not found")
    is_member = db.query(Membership).filter_by(pool_id=pool_id, user_id=user.id).first() is not None
    if pool.owner_id != user.id and not is_member:
        raise HTTPException(403, "Only pool members can download its attachments")
    attachment = db.query(PoolAttachment).filter_by(id=attachment_id, pool_id=pool_id).first()
    if not attachment:
        raise HTTPException(404, "Attachment not found")
    path = f"/files/{attachment_id}"
    expires = int(time.time()) + config.settings.signed_url_seconds
    signature = sign_url("GET", path, expires)
    return {"url": public_url(request, f"{path}?expires={expires}&signature={signature}"),
            "method": "GET", "expiresIn": expires - int(time.time())}


@router.delete("/pools/{pool_id}/attachments/{attachment_id}", status_code=204)
def remove_attachment(pool_id: int, attachment_id: int,
                      user=Depends(current_user), db: Session = Depends(get_db)):
    pool = db.get(Pool, pool_id)
    if not pool or pool.owner_id != user.id:
        raise HTTPException(403, "Only the pool owner can remove attachments")
    attachment = db.query(PoolAttachment).filter_by(id=attachment_id, pool_id=pool_id).first()
    if not attachment:
        raise HTTPException(404, "Attachment not found")
    path = service.attachment_file(attachment)
    db.delete(attachment)
    db.commit()
    path.unlink(missing_ok=True)
    return Response(status_code=204)
