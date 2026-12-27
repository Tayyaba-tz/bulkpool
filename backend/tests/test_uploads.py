"""Signed uploads, content checks, storage quota and download links."""
import io
from urllib.parse import urlsplit

import pytest
from PIL import Image

from app.core.config import settings
from app.database import SessionLocal
from app.models import Upload, User


def local(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.path}?{parts.query}"


def start(client, headers, name, size):
    return client.post("/uploads", headers=headers, json={"filename": name, "size": size})


def upload(client, headers, name, data):
    ticket = start(client, headers, name, len(data)).json()
    put = client.put(local(ticket["uploadUrl"]), content=data, headers=ticket["headers"])
    assert put.status_code == 204, put.text
    done = client.post(f"/uploads/{ticket['id']}/complete", headers=headers)
    assert done.status_code == 200, done.text
    return done.json()


def used(client, headers):
    return client.get("/me/storage", headers=headers).json()["used"]


def set_limit(email, mb):
    with SessionLocal() as db:
        db.query(User).filter_by(email=email).one().storage_limit_mb = mb
        db.commit()


@pytest.fixture()
def owner(client, auth_headers):
    return auth_headers("Owner One", "owner@example.com")[0]


def test_upload_attach_download_and_remove(client, owner, auth_headers, pool_payload):
    item = upload(client, owner, "notes.txt", b"hello")
    assert used(client, owner) == 5
    pool = client.post("/pools", headers=owner,
                       json={**pool_payload, "uploadIds": [item["id"]]}).json()
    attachment = pool["attachments"][0]
    assert attachment["name"] == "notes.txt" and used(client, owner) == 5

    base = f"/pools/{pool['id']}/attachments/{attachment['id']}"
    stranger = auth_headers("Stranger", "stranger@example.com")[0]
    assert client.get(base + "/link", headers=stranger).status_code == 403
    assert client.delete(base, headers=stranger).status_code == 403
    link = local(client.get(base + "/link", headers=owner).json()["url"])
    response = client.get(link)
    assert response.content == b"hello"
    assert response.headers["content-disposition"].startswith("attachment")
    assert client.get(link + "0").status_code == 403  # tampered signature

    assert client.delete(base, headers=owner).json()["attachments"] == []
    assert used(client, owner) == 0 and client.get(link).status_code == 404


def test_rejects_bad_type_size_and_content(client, owner):
    assert start(client, owner, "run.exe", 5).status_code == 400
    assert start(client, owner, "a.txt", 0).status_code == 400
    assert start(client, owner, "a.txt", settings.max_upload_mb * 1024 * 1024 + 1).status_code == 400
    ticket = start(client, owner, "fake.mp4", 9).json()
    assert client.post(f"/uploads/{ticket['id']}/complete", headers=owner).status_code == 409
    client.put(local(ticket["uploadUrl"]), content=b"not video")
    assert client.post(f"/uploads/{ticket['id']}/complete", headers=owner).status_code == 400
    assert used(client, owner) == 0  # a rejected file frees its reservation


def test_link_is_limited(client, owner, monkeypatch):
    ticket = start(client, owner, "a.txt", 3).json()
    url = local(ticket["uploadUrl"])
    assert client.put(url, content=b"abcd").status_code == 413
    assert client.put(url, content=b"ab").status_code == 400
    assert client.put(url.replace("signature=", "signature=0"), content=b"abc").status_code == 403
    assert client.put(url, content=b"abc").status_code == 204
    client.post(f"/uploads/{ticket['id']}/complete", headers=owner)
    assert client.put(url, content=b"xyz").status_code == 409  # cannot swap a checked file
    import app.core.storage as storage_module
    later = storage_module.time.time() + settings.signed_url_seconds + 5
    monkeypatch.setattr(storage_module.time, "time", lambda: later)
    assert client.put(url, content=b"abc").status_code == 403


def test_quota_is_per_user(client, owner, auth_headers, pool_payload):
    other = auth_headers("Other", "other@example.com")[0]
    set_limit("owner@example.com", 1)
    big = b"x" * 700_000
    item = upload(client, owner, "one.txt", big)
    assert start(client, owner, "two.txt", len(big)).status_code == 413
    assert start(client, other, "two.txt", len(big)).status_code == 201
    direct = client.post("/pools", headers=owner, data={"data": __import__("json").dumps(pool_payload)},
                         files=[("files", ("three.txt", big, "text/plain"))])
    assert direct.status_code == 413  # the multipart route obeys the same limit
    assert client.get("/pools").json()["items"] == []
    assert client.delete(f"/uploads/{item['id']}", headers=owner).status_code == 204
    assert used(client, owner) == 0


def test_cannot_use_someone_elses_or_expired_upload(client, owner, auth_headers, pool_payload):
    item = upload(client, owner, "mine.txt", b"mine")
    thief = auth_headers("Thief", "thief@example.com")[0]
    body = {**pool_payload, "uploadIds": [item["id"]]}
    assert client.post("/pools", headers=thief, json=body).status_code == 404
    with SessionLocal() as db:
        db.get(Upload, item["id"]).expires_at = 0
        db.commit()
    assert client.post("/pools", headers=owner, json=body).status_code == 404
    assert used(client, owner) == 0


def test_large_photo_is_resized(client, owner):
    out = io.BytesIO()
    Image.new("RGB", (3000, 1000), "red").save(out, "JPEG")
    item = upload(client, owner, "wide.jpg", out.getvalue())
    with SessionLocal() as db:
        key = db.get(Upload, item["id"]).key
    assert Image.open(settings.upload_dir / key).size == (2048, 683)
