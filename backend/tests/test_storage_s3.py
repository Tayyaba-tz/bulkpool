"""The S3 backend against a local S3 server (moto): real presigned PUT and GET requests."""
import httpx
import pytest
from moto.server import ThreadedMotoServer

from app.core import config, storage


@pytest.fixture()
def s3(monkeypatch):
    server = ThreadedMotoServer(port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    settings = config.settings
    for name, value in {"s3_bucket": "bulkpool", "s3_region": "us-east-1",
                        "s3_endpoint_url": f"http://127.0.0.1:{port}"}.items():
        object.__setattr__(settings, name, value)
    backend = storage.S3Storage()
    backend.client.create_bucket(Bucket="bulkpool")
    yield backend
    server.stop()


def test_presigned_round_trip(s3):
    url = s3.presign_put("staging/abc", 5, "text/plain")
    assert "X-Amz-Signature" in url and "content-length" in url
    assert httpx.put(url, content=b"hello", headers={"Content-Type": "text/plain"}).status_code == 200
    assert s3.get("staging/abc", 100) == b"hello"
    s3.put("files/abc.txt", b"hello", "text/plain")
    got = httpx.get(s3.presign_get("files/abc.txt", "my notes.txt", "text/plain"))
    assert got.content == b"hello"
    assert "my%20notes.txt" in got.headers["content-disposition"]
    s3.delete("staging/abc")
    assert s3.get("staging/abc") is None
