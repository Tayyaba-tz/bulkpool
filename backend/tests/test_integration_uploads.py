"""Integration tests for the frontend's signed two-step upload contract."""
from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient
from PIL import Image

from .test_pool_contract import frontend_fields


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), "blue").save(buf, format="PNG")
    return buf.getvalue()


def test_signed_upload_attach_download_and_remove(client: TestClient, auth_headers):
    headers, _ = auth_headers("Ayesha", "ayesha@example.com")
    data = png_bytes()

    created = client.post("/uploads", headers=headers, json={"filename": "keyboard.png", "size": len(data)})
    assert created.status_code == 201, created.text
    t = created.json()
    assert t["method"] == "PUT" and t["uploadUrl"].startswith("http://")
    assert "signature=" in t["uploadUrl"] and "expires=" in t["uploadUrl"]

    # Browser PUT does not send Authorization; the signature is the permission.
    put = client.put(t["uploadUrl"], content=data)
    assert put.status_code == 204, put.text
    assert client.put(t["uploadUrl"], content=b"tampered").status_code == 400

    done = client.post(f"/uploads/{t['id']}/complete", headers=headers)
    assert done.status_code == 200 and done.json()["name"] == "keyboard.png"

    usage = client.get("/me/storage", headers=headers).json()
    assert usage["used"] == len(data) and usage["limit"] > 0

    base = frontend_fields()
    base["uploadIds"] = [t["id"]]
    pool = client.post("/pools", headers=headers, files={"data": (None, json.dumps(base), "application/json")})
    assert pool.status_code == 200, pool.text
    p = pool.json()
    assert len(p["attachments"]) == 1 and p["attachments"][0]["name"] == "keyboard.png"
    assert p["thumb"].startswith("data:image/jpeg;base64,")

    att_id = p["attachments"][0]["id"]
    link = client.get(f"/pools/{p['id']}/attachments/{att_id}/link", headers=headers)
    assert link.status_code == 200 and link.json()["url"].startswith("http://")
    from urllib.parse import urlparse
    path = urlparse(link.json()["url"]).path + "?" + urlparse(link.json()["url"]).query
    download = client.get(path)
    assert download.status_code == 200 and download.content == data

    assert client.delete(f"/pools/{p['id']}/attachments/{att_id}", headers=headers).status_code == 204
    assert client.get(f"/pools/{p['id']}/attachments/{att_id}/link", headers=headers).status_code == 404
