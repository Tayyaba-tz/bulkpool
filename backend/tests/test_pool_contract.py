"""Tests for the exact frontend multipart pool contract and pool workflows."""
from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import settings
from app.database import SessionLocal
from app.models import Membership, PoolAttachment, PoolTier


def png_bytes(color: str = "red") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), color).save(buf, format="PNG")
    return buf.getvalue()


def frontend_fields(**overrides) -> dict:
    """Mirrors `base` built by js/data.js:243 from the Post a request form."""
    fields = {
        "name": "Mechanical Keyboards",
        "description": "Hot-swappable 75% wireless mechanical keyboards with brown switches.",
        "subtitle": "Hot-swappable 75% wireless mechanical keyboards with brown switches.".split(".", 1)[0][:90],
        "link": "https://example.com/keychron-k8-pro",
        "cat": "Electronics",
        "qty": 5,
        "moqRange": "100-249",
        "goal": 100,
        "tiers": [
            {"minQty": 50, "unitPrice": 72},
            {"minQty": 100, "unitPrice": 64},
        ],
        "locationLabel": "Gulshan-e-Iqbal, Karachi",
        "city": "Gulshan-e-Iqbal",
        "lat": 24.9215,
        "lng": 67.0932,
        "deadlineDate": "2099-12-31",
        "tracking": "Community updates",
    }
    fields.update(overrides)
    return fields


def multipart(fields: dict | str, files: list[tuple[str, bytes, str]] | None = None):
    raw = fields if isinstance(fields, str) else json.dumps(fields)
    parts = [("data", (None, raw, "application/json"))]
    parts += [("files", (name, content, ctype)) for name, content, ctype in (files or [])]
    return {"files": parts}


def attachment_content(client: TestClient, headers: dict, pool: dict, name: str) -> bytes:
    att = next(a for a in pool["attachments"] if a["name"] == name)
    res = client.get(f"/pools/{pool['id']}/attachments/{att['id']}", headers=headers)
    assert res.status_code == 200
    return res.content


def test_multipart_create_persists_all_fields_and_files(client: TestClient, auth_headers):
    headers, owner = auth_headers("Ayesha", "ayesha@example.com")
    image = png_bytes()
    pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
    note = b"Reference notes for the supplier"
    files = [
        ("keyboard.png", image, "image/png"),
        ("spec.pdf", pdf, "application/pdf"),
        ("notes.txt", note, "text/plain"),
    ]
    res = client.post("/pools", headers=headers, data=None, **multipart(frontend_fields(), files))
    assert res.status_code == 200, res.text
    pool = res.json()

    assert pool["name"] == "Mechanical Keyboards"
    assert pool["link"] == "https://example.com/keychron-k8-pro"
    assert pool["moqRange"] == "100-249"
    assert pool["tracking"] == "Community updates"
    assert pool["tiers"] == [{"minQty": 50, "unitPrice": 72}, {"minQty": 100, "unitPrice": 64}]
    assert pool["qty"] == 5  # owner's requested quantity from the form
    assert pool["goal"] == 100
    assert pool["status"] == "Gathering"
    assert pool["locationLabel"] == "Gulshan-e-Iqbal, Karachi"
    assert pool["lat"] == 24.9215 and pool["lng"] == 67.0932
    assert pool["deadlineDate"] == "2099-12-31"
    assert pool["ownerId"] == str(owner["id"])
    assert pool["thumb"].startswith("data:image/jpeg;base64,")
    assert [a["name"] for a in pool["attachments"]] == ["keyboard.png", "spec.pdf", "notes.txt"]
    assert pool["attachments"][0]["size"] == len(image)
    assert pool["attachments"][0]["type"] == "image/png"

    # Simulate frontend D.refresh() reading the pool and orders back.
    listed = client.get("/pools", headers=headers).json()["items"]
    assert len(listed) == 1
    assert listed[0]["tiers"] == pool["tiers"]
    assert listed[0]["attachments"] == pool["attachments"]
    assert listed[0]["thumb"] == pool["thumb"]
    orders = client.get("/orders", headers=headers).json()["items"]
    assert len(orders) == 1 and orders[0]["quantity"] == 5

    # Attachment download requires pool membership.
    other_headers, _ = auth_headers("Bob", "bob@example.com")
    att_id = pool["attachments"][0]["id"]
    assert client.get(f"/pools/{pool['id']}/attachments/{att_id}", headers=other_headers).status_code == 403
    assert attachment_content(client, headers, pool, "keyboard.png") == image
    assert attachment_content(client, headers, pool, "spec.pdf") == pdf
    assert attachment_content(client, headers, pool, "notes.txt") == note

    # Joining grants access to reference files.
    assert client.post(f"/pools/{pool['id']}/join", headers=other_headers, json={"quantity": 10}).status_code == 200
    assert client.get(f"/pools/{pool['id']}/attachments/{att_id}", headers=other_headers).status_code == 200


def test_multipart_edit_updates_fields_and_replaces_attachments(client: TestClient, auth_headers):
    headers, _ = auth_headers("Owner", "owner@example.com")
    created = client.post(
        "/pools",
        headers=headers,
        **multipart(frontend_fields(), [("first.png", png_bytes("red"), "image/png")]),
    ).json()
    old_att = created["attachments"][0]
    with SessionLocal() as db:
        old_row = db.get(PoolAttachment, old_att["id"])
        old_storage_path = settings.upload_dir / created["id"] / old_row.storage_name
    assert old_storage_path.is_file()

    edited = client.patch(
        f"/pools/{created['id']}",
        headers=headers,
        **multipart(
            frontend_fields(
                name="Updated keyboards",
                link="https://supplier.example/k8",
                tracking="Organizer updates",
                moqRange="250-499",
                tiers=[{"minQty": 100, "unitPrice": 60}],
            ),
            [("second.png", png_bytes("blue"), "image/png")],
        ),
    )
    assert edited.status_code == 200, edited.text
    pool = edited.json()
    assert pool["name"] == "Updated keyboards"
    assert pool["link"] == "https://supplier.example/k8"
    assert pool["tracking"] == "Organizer updates"
    assert pool["moqRange"] == "250-499"
    assert pool["tiers"] == [{"minQty": 100, "unitPrice": 60}]
    assert [a["name"] for a in pool["attachments"]] == ["second.png"]
    assert pool["qty"] == 5  # PATCH never alters membership totals
    assert attachment_content(client, headers, pool, "second.png") == png_bytes("blue")
    assert not old_storage_path.exists()  # old file removed from disk
    with SessionLocal() as db:
        rows = db.query(PoolAttachment).filter_by(pool_id=int(pool["id"])).all()
        assert len(rows) == 1 and rows[0].filename == "second.png"
        assert db.query(PoolTier).filter_by(pool_id=int(pool["id"])).count() == 1

    # PATCH without files leaves attachments intact.
    no_files = client.patch(
        f"/pools/{pool['id']}", headers=headers, **multipart(frontend_fields(name="Renamed only"))
    )
    assert no_files.status_code == 200
    assert [a["name"] for a in no_files.json()["attachments"]] == ["second.png"]


def test_multipart_validation_errors_are_readable_strings(client: TestClient, auth_headers):
    headers, _ = auth_headers("Owner", "owner@example.com")
    no_data = client.post("/pools", headers=headers, files=[("files", ("a.txt", b"hello", "text/plain"))])
    assert no_data.status_code == 422
    assert isinstance(no_data.json()["detail"], str)

    bad_json = client.post("/pools", headers=headers, **multipart("{not-json"))
    assert bad_json.status_code == 422
    assert isinstance(bad_json.json()["detail"], str)

    invalid_fields = [
        {"link": "javascript:alert(1)"},
        {"cat": "Unknown"},
        {"deadlineDate": "not-a-date"},
        {"tiers": [{"minQty": 50, "unitPrice": 10}, {"minQty": 100, "unitPrice": 12}]},
        {"tiers": [{"minQty": 50, "unitPrice": 10}, {"minQty": 50, "unitPrice": 8}]},
        {"lng": None},  # unpaired coordinates
        {"goal": 0},
        {"name": "ab"},
    ]
    for patch in invalid_fields:
        res = client.post("/pools", headers=headers, **multipart(frontend_fields(**patch)))
        assert res.status_code == 422, (patch, res.text)
        assert isinstance(res.json()["detail"], str) and res.json()["detail"]

    unsupported = client.post(
        "/pools", headers={**headers, "Content-Type": "text/plain"}, content=b"hello"
    )
    assert unsupported.status_code == 415
    assert client.post("/pools", **multipart(frontend_fields())).status_code == 401


def test_safe_file_handling(client: TestClient, auth_headers):
    headers, _ = auth_headers("Owner", "owner@example.com")

    bad_cases = [
        [("virus.exe", b"MZ", "application/octet-stream")],  # disallowed extension
        [("empty.txt", b"", "text/plain")],  # empty file
        [("fake.png", b"<html>not a png</html>", "image/png")],  # content mismatch
        [("fake.pdf", b"not a pdf", "application/pdf")],  # content mismatch
        [("huge.txt", b"x" * (settings.max_upload_mb * 1024 * 1024 + 1), "text/plain")],  # too big
        [(f"f{i}.txt", b"ok", "text/plain") for i in range(settings.max_upload_files + 1)],  # too many
    ]
    for files in bad_cases:
        res = client.post("/pools", headers=headers, **multipart(frontend_fields(), files))
        assert res.status_code == 400, (files[0][0], res.text)
        assert isinstance(res.json()["detail"], str)
    assert client.get("/pools").json()["items"] == []  # no partial pool rows created

    # Path traversal in filename is neutralized and file is stored under a random name.
    res = client.post(
        "/pools",
        headers=headers,
        **multipart(frontend_fields(), [("../../evil.txt", b"safe content", "text/plain")]),
    )
    assert res.status_code == 200, res.text
    pool = res.json()
    assert pool["attachments"][0]["name"] == "evil.txt"
    assert ".." not in pool["attachments"][0]["name"]
    with SessionLocal() as db:
        row = db.query(PoolAttachment).filter_by(pool_id=int(pool["id"])).one()
        assert "/" not in row.storage_name and "\\" not in row.storage_name
        assert (settings.upload_dir / pool["id"] / row.storage_name).read_bytes() == b"safe content"


def test_join_leave_consent_and_orders_preserved(client: TestClient, auth_headers):
    owner_headers, _ = auth_headers("Owner", "owner@example.com")
    joiner_headers, _ = auth_headers("Joiner", "joiner@example.com")
    pool = client.post("/pools", headers=owner_headers, **multipart(frontend_fields(qty=10))).json()
    pool_id = pool["id"]
    assert pool["qty"] == 10

    joined = client.post(
        f"/pools/{pool_id}/join",
        headers=joiner_headers,
        json={"quantity": 70, "note": "Brown switches", "consent": False},
    )
    assert joined.status_code == 200
    assert joined.json()["qty"] == 80 and joined.json()["status"] == "Almost There"
    with SessionLocal() as db:
        m = db.query(Membership).filter_by(pool_id=int(pool_id), consent=False).one()
        assert m.note == "Brown switches"

    updated = client.post(f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 90})
    assert updated.status_code == 200
    assert updated.json()["qty"] == 100 and updated.json()["status"] == "MOQ Reached"
    assert client.delete(f"/pools/{pool_id}/membership", headers=joiner_headers).status_code == 409
    assert client.get("/orders", headers=joiner_headers).json()["items"][0]["quantity"] == 90

    # Non-owner cannot edit via multipart.
    assert client.patch(f"/pools/{pool_id}", headers=joiner_headers, **multipart(frontend_fields())).status_code == 403

    # Leave before MOQ still works and updates demand.
    other = client.post("/pools", headers=owner_headers, **multipart(frontend_fields(qty=1))).json()
    assert client.post(f"/pools/{other['id']}/join", headers=joiner_headers, json={"quantity": 5}).status_code == 200
    assert client.delete(f"/pools/{other['id']}/membership", headers=joiner_headers).status_code == 200
    assert client.get(f"/pools/{other['id']}").json()["qty"] == 1
